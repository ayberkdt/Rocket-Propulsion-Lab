"""Error of a model over experiments: dense algebra, invented campaigns, and the stored statements from real comparisons."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pytest

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.linalg import factor
from rocket_propulsion.core.predictive import matern_five_halves
from rocket_propulsion.studies import model_error as me
from rocket_propulsion.thermodynamics.critical_flow import critical_flow
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

ROOT = Path(__file__).resolve().parents[1]


def _campaign(draw: random.Random, experiments: int, readings: int, between: float, scatter: float, *, bias: float = 0.2) -> list[me.ComparedValue]:
    return [me.ComparedValue(str(k), 2.0, 2.0 * math.exp(bias + level + draw.gauss(0.0, scatter)))
            for k in range(experiments) for level in [draw.gauss(0.0, between)] for _ in range(readings)]


def _curved(draw: random.Random, experiments: int = 4, readings: int = 9) -> list[me.ComparedValue]:
    found = []
    for k in range(experiments):
        level, tilt = draw.gauss(0.0, 0.03), draw.gauss(0.0, 0.03)
        for j in range(readings):
            x = (j + draw.random()) / readings
            found.append(me.ComparedValue(f"rig {k}", 1.0, math.exp(0.3 * x * x + level + tilt * x + draw.gauss(0.0, 0.02)), x))
    return found


@pytest.mark.ykn_claim("rpl.model_error#new_experiments", scope={"case": {"set": ["three rigs with a curve"]}},
                       oracle={"kind": "hand_derivation", "revision": "covariance matrix of all readings"})
def test_elimination_of_the_experiments_against_dense_algebra() -> None:
    """Likelihood, centre and spread of every candidate from the full covariance matrix of all readings.

    With the covariance ``V`` of the readings in units of their scatter and the flat level ``m``, the likelihood with the scatter integrated is
    ``|V|^-1/2 (1'V^-1 1)^-1/2 S^-(n-1)/2``. The curves are part of ``V`` here; in the library they are unknowns of the normal equations.
    """
    values = _curved(random.Random(5), 3, 4)
    model = me.fit_model_error(values, varying=True, knots=4)
    assert model.places is not None
    rows = [me._hats(item.place or 0.0, *model.places, 4) for item in values]
    logs = [math.log(item.measured / item.computed) for item in values]
    count, place = len(values), 0.37
    assert model.factor(place).logarithm.degrees_of_freedom == count - 1  # the exponent of the likelihood below
    at = me._hats(place, *model.places, 4)
    errors = [1.0 / 4.0] * 3

    def smooth(a: list[float], b: list[float], matrix: list[list[float]]) -> float:
        return math.fsum(a[1 + i] * matrix[i][j] * b[1 + j] for i in range(4) for j in range(4))

    grids: dict[int, list[float]] = {}
    logarithms = []
    chosen = sorted(model._candidates, key=lambda item: -item.weight)[:12]
    for item in chosen:
        matrix = model._correlations[item.length]
        # The variance of the common curve is not kept with a candidate; it follows from the matrix of its normal equations. Try every value of the grid.
        best = None
        for common in grids.setdefault(0, me._spaced(0.1 * math.sqrt(0.25), 30.0 * max(1.0, math.sqrt(4 * 0.25)))):
            covariance = [[float(i == j) + (item.level ** 2 + item.own_curve ** 2 * smooth(rows[i], rows[j], matrix) if values[i].experiment == values[j].experiment else 0.0)
                           + common ** 2 * smooth(rows[i], rows[j], matrix) for j in range(count)] for i in range(count)]
            factors = factor(covariance)
            assert factors is not None
            ones = factors.solve([1.0] * count)
            weighted = factors.solve(logs)
            information = math.fsum(ones)
            centre = math.fsum(weighted) / information
            rest = math.fsum(y * w for y, w in zip(logs, weighted, strict=True)) - centre ** 2 * information
            link = [common ** 2 * smooth(at, row, matrix) for row in rows]
            solved = factors.solve(link)
            mean = centre + math.fsum(s * (y - centre) for s, y in zip(solved, logs, strict=True))
            spread = common ** 2 * smooth(at, at, matrix) - math.fsum(a * b for a, b in zip(link, solved, strict=True)) \
                + (1.0 - math.fsum(solved)) ** 2 / information
            if math.isclose(rest / (count - 1), item.variance, rel_tol=1e-6):
                half = me._forward(item.factor, at)
                assert math.isclose(mean, math.fsum(a * b for a, b in zip(at, item.centre, strict=True)), rel_tol=1e-6)
                assert math.isclose(spread, math.fsum(value * value for value in half), rel_tol=1e-5)
                logarithm = -0.5 * (math.log(factors.determinant()) + math.log(information)) - 0.5 * (count - 1) * math.log(rest)
                prior = me._log_prior(item.level, errors) + me._log_prior(item.own_curve, [4 * error for error in errors]) + me._log_prior(common, [4 / count] * 4)
                best = logarithm + prior
        assert best is not None
        logarithms.append(best)
    for item, value in zip(chosen, logarithms, strict=True):
        assert math.isclose(math.log(item.weight / chosen[0].weight), value - logarithms[0], abs_tol=1e-5)


def test_many_readings_give_the_interval_of_the_means() -> None:
    """With negligible scatter every experiment is one number, and Student's interval for a further one is known for the prior ``1/t``."""
    means = [0.05, -0.08, 0.11, 0.01, -0.02, 0.07]
    draw = random.Random(2)
    values = [me.ComparedValue(str(k), 1.0, math.exp(mean + draw.gauss(0.0, 1e-5))) for k, mean in enumerate(means) for _ in range(5)]
    found = me.fit_model_error(values).factor(coverage=0.9)
    centre = math.fsum(means) / 6
    deviation = math.sqrt(math.fsum((mean - centre) ** 2 for mean in means) / 5)
    # Quantile 0.95 of Student's distribution with five degrees of freedom: 2.0150 (any table).
    half = 2.0150 * deviation * math.sqrt(1.0 + 1.0 / 6.0)
    assert math.isclose(math.log(found.median), centre, abs_tol=1e-4)
    assert math.isclose(0.5 * math.log(found.upper / found.lower), half, rel_tol=0.02)


@pytest.mark.ykn_claim("rpl.model_error#new_experiments", scope={"case": {"set": ["five kinds of invented campaigns"]}},
                       oracle={"kind": "manufactured_universe", "revision": "campaigns with a known error"})
@pytest.mark.parametrize(("experiments", "between", "scatter"), [(3, 0.1, 0.05), (4, 0.1, 1e-4), (4, 0.05, 0.1), (8, 0.1, 0.05), (6, 0.0, 0.1)])
def test_intervals_hold_new_experiments_of_invented_campaigns(experiments: int, between: float, scatter: float) -> None:
    """300 campaigns each: 90 % asked, and between 86 and 99 % found, where chance alone allows 87 to 93 % for an exact interval."""
    draw = random.Random(1000 * experiments + int(1000 * between))
    held = 0
    for _ in range(300):
        found = me.fit_model_error(_campaign(draw, experiments, 5, between, scatter)).factor(coverage=0.9)
        new = math.exp(0.2 + draw.gauss(0.0, between) + draw.gauss(0.0, scatter))
        held += found.lower <= new <= found.upper
    assert 0.86 <= held / 300 <= 0.99


@pytest.mark.parametrize(("experiments", "between", "most"), [(6, 0.0, 5e-4), (8, 0.1, 5e-4), (3, 0.1, 2e-3)])
def test_what_lies_beyond_the_grid_of_deviations_does_not_count(monkeypatch: pytest.MonkeyPatch, experiments: int, between: float, most: float) -> None:
    """Ten times wider at both ends, the grid moves the interval by a two-thousandth of its width, with three experiments by a five-hundredth."""
    values = _campaign(random.Random(4), experiments, 5, between, 0.05 if between else 0.1)
    found, spaced = me.fit_model_error(values).factor(coverage=0.9), me._spaced
    monkeypatch.setattr(me, "_spaced", lambda low, high: spaced(0.1 * low, 10.0 * high))
    wider = me.fit_model_error(values).factor(coverage=0.9)
    width = math.log(found.upper / found.lower)
    assert abs(math.log(wider.lower / found.lower)) < most * width and abs(math.log(wider.upper / found.upper)) < most * width


def test_error_that_changes_over_the_domain_is_found_and_predicted() -> None:
    values = _curved(random.Random(11), 5, 8)
    constant, varying = me.leave_one_experiment_out(values, coverage=0.9), me.leave_one_experiment_out(values, varying=True, knots=5, coverage=0.9)
    count = sum(item.count for item in varying)
    assert sum(item.inside for item in varying) >= 0.85 * count
    # Predicting the curve lowers the score of a constant factor by a third.
    assert math.fsum(item.score for item in varying) < 0.7 * math.fsum(item.score for item in constant)
    model = me.fit_model_error(values, varying=True, knots=5)
    for x in (0.2, 0.5, 0.9):
        assert math.isclose(math.log(model.factor(x).median), 0.3 * x * x, abs_tol=0.05)
    assert model.factor(0.5, reading=False).upper < model.factor(0.5).upper
    if all(item.outside_places == 0 for item in varying):
        assert me.weigh_descriptions(constant, varying).weights[1] > 0.9


def test_weights_count_every_experiment_once() -> None:
    def test(name: str, count: int, value: float) -> me.UnseenExperiment:
        return me.UnseenExperiment(name, count, count, 0.0, 0.0, 0.0, 1.0, 0, (value,) * count)

    first = (test("a", 100, 0.0), test("b", 2, 0.0), test("c", 2, 0.0))
    second = (test("a", 100, 2.0), test("b", 2, -2.0), test("c", 2, -2.0))
    assert me.weigh_descriptions(first, second).weights[0] > 0.5
    with pytest.raises(DomainError):
        me.weigh_descriptions(first)
    with pytest.raises(DomainError):
        me.weigh_descriptions(first, first[:2])


def test_no_statement_outside_the_evidence() -> None:
    values = _curved(random.Random(1), 3, 5)
    model = me.fit_model_error(values, varying=True, knots=4)
    assert model.places is not None
    with pytest.raises(DomainError) as caught:
        model.factor(model.places[1] + 0.1)
    assert caught.value.code == "outside_compared_places"
    for wrong in (lambda: model.factor(), lambda: model.factor(0.5, coverage=1.0), lambda: me.fit_model_error(values[:10]), lambda: me.fit_model_error([]),
                  lambda: me.fit_model_error([me.ComparedValue(str(k), 1.0, 1.0) for k in range(4)]), lambda: me.fit_model_error(values, varying=True, knots=2),
                  lambda: me.fit_model_error([*values, me.ComparedValue("x", 1.0, 1.1)]), lambda: me.fit_model_error([*values, me.ComparedValue("x", 0.0, 1.1, 0.5)]),
                  lambda: me.fit_model_error([me.ComparedValue(str(k), 1.0, 1.0 + 0.1 * k) for k in range(3) for _ in range(3)]),
                  lambda: me.fit_model_error(values).factor(0.5), lambda: me.leave_one_experiment_out(values), lambda: me.fit_model_error([1.0])):  # type: ignore[list-item]
        with pytest.raises(DomainError):
            wrong()


def test_smooth_curve_is_the_same_whichever_way_it_runs() -> None:
    values = _curved(random.Random(4), 3, 5)
    there = me.fit_model_error(values, varying=True, knots=4)
    back = me.fit_model_error([me.ComparedValue(item.experiment, item.computed, item.measured, 1.0 - (item.place or 0.0)) for item in values], varying=True, knots=4)
    assert math.isclose(there.factor(0.4).upper, back.factor(0.6).upper, rel_tol=1e-9)
    assert matern_five_halves(0.3) < 1.0


def test_range_of_the_critical_flow_is_the_stored_statement() -> None:
    stored = json.loads((ROOT / "verification" / "model_errors.json").read_text("utf-8"))["liquid_critical_flow"]
    fluid = reference_fluid("nitrogen")
    found = critical_flow(fluid, temperature_k=100.0, pressure_pa=3.0e6)
    assert found.measured_range is not None and found.saturation_pressure_pa is not None and found.delayed_boiling is not None
    place = found.saturation_pressure_pa / 3.0e6
    below, above = max(item["place"] for item in stored["varying"] if item["place"] <= place), min(item["place"] for item in stored["varying"] if item["place"] > place)
    ends = sorted(item["median"] * 0.97 * found.delayed_boiling.mass_flux_kg_m2_s for item in stored["varying"] if item["place"] in (below, above))
    assert ends[0] * (1.0 - 1e-6) <= found.measured_range.median <= ends[1] * (1.0 + 1e-6)
    assert found.measured_range.lower < found.measured_range.median < found.measured_range.upper and found.measured_range.coverage == 0.9
    assert critical_flow(fluid, temperature_k=140.0, pressure_pa=4.0e6).measured_range is None
    # The statement was tested on fluids that were left out: 90 % asked.
    unseen = stored["unseen"]["varying"]
    assert unseen["inside"] >= 0.9 * unseen["values"] and unseen["score"] < 0.6 * unseen["score_of_the_model_alone"]
