"""Distributions and scores of predictions against integrals, exact cases, SciPy, and the package from which some of them came."""

from __future__ import annotations

import math
import random

import pytest

from rocket_propulsion.core import predictive
from rocket_propulsion.core.errors import DomainError, RocketPropulsionError


def _integral(function, low: float, high: float, count: int = 4000) -> float:  # type: ignore[no-untyped-def]
    """Simpson's rule."""
    step = (high - low) / count
    return step / 3.0 * math.fsum((1 if k in (0, count) else 4 if k % 2 else 2) * function(low + k * step) for k in range(count + 1))


def test_student_distribution_in_closed_form_and_as_an_integral() -> None:
    for t in (-30.0, -2.0, -0.3, 0.0, 0.4, 1.7, 12.0):
        assert math.isclose(predictive.student_cdf(t, 1.0), 0.5 + math.atan(t) / math.pi, rel_tol=1e-13)
        assert math.isclose(predictive.student_cdf(t, 2.0), 0.5 * (1.0 + t / math.sqrt(2.0 + t * t)), rel_tol=1e-12)
    for nu in (3.5, 9.0, 40.0):
        front = math.exp(math.lgamma(0.5 * (nu + 1.0)) - math.lgamma(0.5 * nu)) / math.sqrt(nu * math.pi)
        between = _integral(lambda z, nu=nu, front=front: front * (1.0 + z * z / nu) ** (-0.5 * (nu + 1.0)), -1.3, 2.1)
        assert math.isclose(predictive.student_cdf(2.1, nu) - predictive.student_cdf(-1.3, nu), between, rel_tol=1e-10)
    assert math.isclose(predictive.student_cdf(1.96, 1e7), 0.5 * (1.0 + math.erf(1.96 / math.sqrt(2.0))), rel_tol=1e-7)
    assert predictive.student_cdf(-1e200, 5.0) == 0.0 and predictive.student_cdf(1e200, 5.0) == 1.0


def test_student_distribution_against_scipy() -> None:
    stats = pytest.importorskip("scipy.stats")
    draw = random.Random(3)
    for _ in range(300):
        nu, t = 10.0 ** draw.uniform(-0.5, 3.5), draw.gauss(0.0, 4.0)
        assert math.isclose(predictive.student_cdf(t, nu), float(stats.t.cdf(t, nu)), rel_tol=1e-9)


def test_correlation_of_a_smooth_curve() -> None:
    assert predictive.matern_five_halves(0.0) == 1.0
    # Twice differentiable: the slope at zero vanishes and the curvature is -5/3.
    assert math.isclose((predictive.matern_five_halves(1e-3) - 1.0) / 1e-6, -5.0 / 6.0, rel_tol=1e-3)
    assert predictive.matern_five_halves(3.0) == predictive.matern_five_halves(-3.0) < predictive.matern_five_halves(1.0)


def test_interval_score_asks_for_the_true_interval() -> None:
    """Of all intervals around a uniform variable the one from 5 to 95 % has the smallest expected score for a coverage of 90 %."""
    def expected(margin: float) -> float:
        return _integral(lambda y: predictive.interval_score(margin, 1.0 - margin, y, 0.9), 0.0, 1.0, 2000)

    assert expected(0.05) < min(expected(0.03), expected(0.07))
    assert predictive.interval_score(1.0, 3.0, 2.0, 0.9) == 2.0
    assert math.isclose(predictive.interval_score(1.0, 3.0, 3.5, 0.9), 2.0 + 20.0 * 0.5)


def test_stacking_finds_the_shares_of_a_mixture() -> None:
    """Two predictions of which each describes a part of the observations: the best share solves an equation that can be written down."""
    ratio = 9.0
    rows = [[math.log(ratio), 0.0]] * 70 + [[0.0, math.log(ratio)]] * 30
    found = predictive.stacking_weights(rows)
    # Stationarity: 0.7 (r - 1)/(1 + (r - 1) w) = 0.3 (r - 1)/(r - (r - 1) w).
    expected = (0.7 * ratio - 0.3) / (ratio - 1.0)
    assert math.isclose(found.weights[0], expected, rel_tol=1e-6) and found.gap <= 1e-9
    share = found.weights[0]
    assert math.isclose(found.log_score, 0.7 * math.log(share * ratio + 1.0 - share) + 0.3 * math.log(share + ratio * (1.0 - share)), rel_tol=1e-12)
    assert predictive.stacking_weights([[-math.inf, 0.0], [-1.0, 0.0]]).weights[1] > 0.999


def test_mixture_of_students() -> None:
    parts = ((0.2, -1.0, 0.5), (0.5, 0.3, 1.0), (0.3, 2.0, 3.0))
    mixture = predictive.StudentMixture(*(tuple(part[k] for part in parts) for k in range(3)), 7.0)
    for level in (0.001, 0.1, 0.5, 0.9, 0.9999):
        assert math.isclose(mixture.cdf(mixture.quantile(level)), level, rel_tol=1e-8)
    low, high = mixture.interval(0.8)
    assert math.isclose(mixture.cdf(high) - mixture.cdf(low), 0.8, rel_tol=1e-8) and mixture.median == mixture.quantile(0.5)
    density = _integral(lambda z: math.exp(mixture.log_density(z)), low, high)
    assert math.isclose(density, 0.8, rel_tol=1e-8)
    for seen in (-8.0, 0.4, 5.0, 60.0):
        exact = (_integral(lambda z: mixture.cdf(z) ** 2, min(seen, -200.0), seen, 20000)
                 + _integral(lambda z: (1.0 - mixture.cdf(z)) ** 2, seen, max(seen, 200.0), 20000))
        assert math.isclose(mixture.crps(seen), exact, rel_tol=4e-3)


def test_joining_components_keeps_the_distribution() -> None:
    draw = random.Random(8)
    count = 400
    weights = [draw.random() for _ in range(count)]
    total = math.fsum(weights)
    scales = [math.exp(draw.uniform(-1.0, 1.5)) for _ in range(count)]
    centres = [0.1 * math.log(scale) + draw.gauss(0.0, 0.05) for scale in scales]
    mixture = predictive.StudentMixture(tuple(w / total for w in weights), tuple(centres), tuple(scales), 12.0)
    assert len(mixture._parts) <= 20
    for value in (-6.0, -1.0, 0.0, 0.7, 3.0):
        exact = math.fsum(w / total * predictive.student_cdf((value - c) / s, 12.0) for w, c, s in zip(weights, centres, scales, strict=True))
        assert math.isclose(mixture.cdf(value), exact, abs_tol=1e-3)


@pytest.mark.parametrize("wrong", [
    lambda: predictive.student_cdf(1.0, 0.0), lambda: predictive.interval_score(2.0, 1.0, 0.0, 0.9),
    lambda: predictive.interval_score(0.0, 1.0, 0.0, 1.0), lambda: predictive.stacking_weights([[0.0]]), lambda: predictive.stacking_weights([]),
    lambda: predictive.stacking_weights([[0.0, 1.0], [0.0]]), lambda: predictive.stacking_weights([[-math.inf, -math.inf]]),
    lambda: predictive.stacking_weights([[math.nan, 0.0]]), lambda: predictive.StudentMixture((1.0,), (0.0,), (1.0,), 5.0).quantile(1.0)])
def test_what_is_refused(wrong) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises((DomainError, RocketPropulsionError)):
        wrong()
