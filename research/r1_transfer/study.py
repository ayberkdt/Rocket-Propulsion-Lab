"""Run study R-1 as declared, and check the stored result.

    PYTHONPATH=src python -m research.r1_transfer.study run [--cache FILE]
    PYTHONPATH=src python -m research.r1_transfer.study check

``run`` takes about 40 minutes on two cores: four for the modes of 535 080 parameter sets at five lengths, ten for the
calibrations, the rest for the synthetic combustors. ``check`` compares the declaration, the data and the code with what
the stored result names and repeats the decision from its numbers.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections.abc import Mapping, Sequence
from functools import cache, partial
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import map_coordinates, spline_filter

from rocket_propulsion.api.routes import dispatch_calculation
from validation.cvrc import comparison as cvrc

from . import inference as inf
from . import model

HERE = Path(__file__).resolve().parent
RESULT = HERE / "result.json"
SOURCES = ("research/r1_transfer/declaration.json", "research/r1_transfer/inference.py", "research/r1_transfer/model.py",
           "tests/reference_data/injector_chamber_acoustics.json", "src/rocket_propulsion/acoustics/chamber_modes.py",
           "validation/cvrc/comparison.py")
NAMES = ("interaction_index", "lag_s", "temperature_k")
VALUES = np.linspace(-1500.0, 2000.0, 7001)
SEED = 20261224

Array = NDArray[np.float64]


def declaration() -> dict[str, Any]:
    return dict(json.loads((HERE / "declaration.json").read_text("utf-8")))


def digests() -> dict[str, str]:
    return {name: hashlib.sha256((model.ROOT / name).read_bytes()).hexdigest() for name in SOURCES}


# ------------------------------------------------------------------ parameters
@cache
def axes() -> tuple[Array, Array, Array]:
    """Values of the three parameters at which the modes are stored."""
    text = declaration()["model"]
    one, two, three = (np.linspace(*text["unknown"][name], count) for name, count in zip(NAMES, text["grid"], strict=True))
    return one, two, three


def _modes(job: tuple[float, float], coefficients: Mapping[float, NDArray[np.complex128]]) -> tuple[Array, Array]:
    length, temperature = job
    index, lag, _ = axes()
    first, second = (item.ravel() for item in np.meshgrid(index, lag, indexing="ij"))
    return model.least_damped(model.section(coefficients[length], temperature), first, second)


Models = dict[str, dict[float, Array]]


class Grid:
    """Frequencies and growth rates over the whole range of the parameters, with cubic interpolation between."""

    def __init__(self, cache: Path | None) -> None:
        self.lengths = sorted(cvrc.measured(model.source()), reverse=True)
        self.shape = tuple(axis.size for axis in axes())
        if cache is not None and cache.exists():
            stored = np.load(cache)
        else:
            with Pool() as pool:
                coefficients = dict(zip(self.lengths, pool.map(model.tabulate, self.lengths), strict=True))
                rows = pool.map(partial(_modes, coefficients=coefficients), list(product(self.lengths, axes()[2])), chunksize=1)
            stored = {}
            for k, name in enumerate(("frequency", "rate")):
                block = np.array([row[k] for row in rows]).reshape(len(self.lengths), self.shape[2], *self.shape[:2])
                stored[name] = np.moveaxis(block, 1, 3)  # length, index, lag, temperature
            if cache is not None:
                np.savez(cache, **stored)
        self.values = {name: dict(zip(self.lengths, stored[name], strict=True)) for name in ("frequency", "rate")}
        self.splines = {name: {length: spline_filter(np.where(np.isfinite(item), item, 0.0), order=3) for length, item in part.items()}
                        for name, part in self.values.items()}
        self.missing = {length: np.isnan(item).astype(float) for length, item in self.values["rate"].items()}

    def models(self, points: Sequence[Array]) -> Models:
        """Computed values for the parameter sets ``points``, one array per parameter; NaN where no mode was found."""
        place = np.array([(item - axis[0]) / (axis[1] - axis[0]) for item, axis in zip(points, axes(), strict=True)])
        found: Models = {}
        for name, part in self.splines.items():
            found[name] = {length: map_coordinates(item, place, order=3, prefilter=False, mode="nearest") for length, item in part.items()}
        for length, item in self.missing.items():
            gone = map_coordinates(item, place, order=1, mode="nearest") > 0.0
            for name in found:
                found[name][length][gone] = np.nan
        return found


class Posterior:
    """Weights of the parameter sets on a box that is narrowed to where they lie."""

    def __init__(self, grid: Grid, tests: Mapping[str, inf.Tests], laws: Mapping[str, inf.Law], *, rounds: int,
                 counts: tuple[int, int, int] = (60, 90, 40)) -> None:
        box = [axis[::2] for axis in axes()]
        for left in range(rounds, -1, -1):
            columns = [item.ravel() for item in np.meshgrid(*box, indexing="ij")]
            lines = [np.ones(axis.size) for axis in box]
            for line in lines:
                line[[0, -1]] = 0.5
            prior = np.multiply.outer(np.multiply.outer(lines[0], lines[1]), lines[2]).ravel()
            models = grid.models(columns)
            weights = inf.posterior(tests, models, laws, prior)
            if left:
                block = weights.reshape([axis.size for axis in box])
                box = [_narrow(axis, block.sum(axis=tuple(other for other in range(3) if other != k)), count)
                       for k, (axis, count) in enumerate(zip(box, counts, strict=True))]
        self.columns, self.models, self.weights = columns, models, weights


def _narrow(axis: Array, weights: Array, count: int) -> Array:
    """Even points over the part of the axis that holds all but 1e-4 of the weights, and one step more on each side."""
    total = np.cumsum(weights) / weights.sum()
    first = int(np.searchsorted(total, 5e-5))
    last = int(np.searchsorted(total, 1.0 - 5e-5))
    return np.linspace(axis[max(first - 1, 0)], axis[min(last + 1, axis.size - 1)], count)


# ------------------------------------------------------------------ calibration
ROUNDS = {"without": 2, "with": 1}


def experiment() -> dict[str, inf.Tests]:
    """Tests of the source; at 190.5 mm the growth rate is empty."""
    tests = cvrc.measured(model.source())
    return {"frequency": inf.Tests({length: values for length, (values, _) in tests.items()}),
            "rate": inf.Tests({length: tuple(value for value in rates if value) for length, (_, rates) in tests.items()})}


def laws(width: float = 1.0, scatter: float | None = None, cells: tuple[int, int] = inf.CELLS) -> dict[str, dict[str, inf.Law]]:
    return {"without": {"frequency": inf.Law.none(), "rate": inf.Law.none(scatter)},
            "with": {"frequency": inf.Law.smooth(width, cells=cells), "rate": inf.Law.smooth(width, scatter, cells)}}


def leave_one_out(grid: Grid, tests: Mapping[str, inf.Tests], chosen: Mapping[str, Mapping[str, inf.Law]],
                  counts: tuple[int, int, int] = (60, 90, 40)) -> dict[str, list[dict[str, Any]]]:
    """Prediction of the growth rate at every length from the tests at the others."""
    found: dict[str, list[dict[str, Any]]] = {name: [] for name in chosen}
    for length, observed in tests["rate"].values.items():
        rest = {name: item.without(length) for name, item in tests.items()}
        for name, law in chosen.items():
            fitted = Posterior(grid, rest, law, rounds=ROUNDS[name], counts=counts)
            prediction = inf.predict(rest["rate"], fitted.models["rate"], law["rate"], fitted.weights, length, VALUES)
            found[name].append({"post_length_mm": round(1e3 * length, 1), **inf.record(prediction, observed)})
    return found


def rivals(tests: inf.Tests, width: float = 1.0, scatter: float | None = None) -> dict[str, list[dict[str, Any]]]:
    found: dict[str, list[dict[str, Any]]] = {"mean": [], "interpolation": [], "line": []}
    for length, observed in tests.values.items():
        rest = tests.without(length)
        for name, law in (("mean", inf.Law.independent(width, scatter)), ("interpolation", inf.Law.smooth(width, scatter))):
            found[name].append({"post_length_mm": round(1e3 * length, 1),
                                **inf.record(inf.constant(rest, law, length, VALUES), observed)})
        near = sorted(rest.measured, key=lambda other: abs(other - length))[:2]
        one, two = (math.fsum(rest.values[item]) / len(rest.values[item]) for item in near)
        found["line"].append({"post_length_mm": round(1e3 * length, 1),
                              "median": one + (two - one) * (length - near[0]) / (near[1] - near[0])})
    return found


def decide(found: Mapping[str, Sequence[Mapping[str, Any]]]) -> dict[str, Any]:
    """The rule of the declaration."""
    covered = {name: sum(row["covered"] for row in found[name]) for name in ("without", "with")}
    return {"covered_without": covered["without"], "covered_with": covered["with"],
            "supported": covered["without"] <= 3 and covered["with"] >= 4}


def mean_score(rows: Sequence[Mapping[str, Any]]) -> float:
    return math.fsum(row["score"] for row in rows) / len(rows)


def profile(tests: Mapping[str, inf.Tests], fitted: Posterior, law: Mapping[str, inf.Law]) -> dict[str, list[float]]:
    """Range of each parameter in which twice the logarithm of the likelihood falls by less than 3.84."""
    total = sum(inf.log_likelihood(item, fitted.models[name], law[name]) for name, item in tests.items())
    near = np.asarray(2.0 * (np.max(total) - total) < 3.84)
    return {name: [float(column[near].min()), float(column[near].max())] for name, column in zip(NAMES, fitted.columns, strict=True)}


def parameters(grid: Grid, tests: Mapping[str, inf.Tests]) -> list[dict[str, Any]]:
    """What all tests, and all but one length, say about the parameters."""
    rows = []
    for left in (None, *tests["rate"].values):
        rest = tests if left is None else {name: item.without(left) for name, item in tests.items()}
        row: dict[str, Any] = {"left_out_mm": None if left is None else round(1e3 * left, 1)}
        for name, law in laws().items():
            fitted = Posterior(grid, rest, law, rounds=ROUNDS[name])
            row[name] = {key: list(inf.interval(column, fitted.weights)) for key, column in zip(NAMES, fitted.columns, strict=True)}
            if name == "without":
                row["profile"] = profile(rest, fitted, law)
        rows.append(row)
    return rows


# ------------------------------------------------------------------ synthetic combustors
class Synthetic:
    """Calibrations of combustors whose parameters are known."""

    def __init__(self, grid: Grid) -> None:
        self.grid = grid
        self.columns = [item.ravel() for item in np.meshgrid(*axes(), indexing="ij")]
        self.counts = {length: len(values) for length, values in experiment()["frequency"].values.items()}
        inside = np.ones(self.columns[0].size, dtype=bool)
        for column, (low, high) in zip(self.columns, ((1.0, 4.0), (1.5e-4, 4.5e-4), (1700.0, 2700.0)), strict=True):
            inside &= (column >= low) & (column <= high)
        self.rates = np.array([grid.values["rate"][length].ravel() for length in grid.lengths])
        self.usable = inside & np.isfinite(self.rates).all(axis=0)

    def draw(self, source: np.random.Generator, scatter: float, error: float) -> tuple[int, dict[str, inf.Tests]]:
        lengths = self.grid.lengths
        choices = np.flatnonzero(self.usable & ((self.rates > 2.0 * scatter).sum(axis=0) >= 4))
        factor = np.linalg.cholesky(inf.correlation(lengths, lengths, 0.03) + 1e-10 * np.eye(len(lengths)))
        while True:
            truth = int(source.choice(choices))
            values: dict[str, dict[float, tuple[float, ...]]] = {}
            for name, spread, size in (("frequency", 24.0, 30.0 * (error > 0.0)), ("rate", scatter, error)):
                shift = size * factor @ source.standard_normal(len(lengths))
                values[name] = {length: tuple(float(self.grid.values[name][length].ravel()[truth] + shift[k] + spread * source.standard_normal())
                                              for _ in range(self.counts[length])) for k, length in enumerate(lengths)}
            silent = [length for length, tests in values["rate"].items() if max(tests) <= 0.0]
            if len(silent) <= 1:
                for length in silent:
                    values["rate"][length] = ()
                return truth, {name: inf.Tests(item) for name, item in values.items()}

    def one(self, job: tuple[int, int]) -> dict[str, Any]:
        case, number = job
        text = declaration()["synthetic"]["cases"][case]
        truth, tests = self.draw(np.random.default_rng([SEED, case, number]), text["scatter_1_s"], text["error_1_s"])
        coarse = laws(cells=(8, 3))
        outcome = decide(leave_one_out(self.grid, tests, coarse, (40, 60, 30)))
        fitted = Posterior(self.grid, tests, coarse["without"], rounds=2)
        held = []
        for column, exact in zip(fitted.columns, self.columns, strict=True):
            low, high = inf.interval(column, fitted.weights)
            held.append(bool(low <= exact[truth] <= high))
        return {**outcome, "held": held}


_SYNTHETIC: Synthetic | None = None


def _start(cache: Path) -> None:
    global _SYNTHETIC
    _SYNTHETIC = Synthetic(Grid(cache))


def _one(job: tuple[int, int]) -> dict[str, Any]:
    assert _SYNTHETIC is not None
    return _SYNTHETIC.one(job)


def synthetic(cache: Path, count: int) -> list[dict[str, Any]]:
    cases = declaration()["synthetic"]["cases"]
    with Pool(initializer=_start, initargs=(cache,)) as pool:
        rows = pool.map(_one, [(case, number) for case in range(len(cases)) for number in range(count)], chunksize=2)
    found = []
    for k, case in enumerate(cases):
        part = rows[k * count:(k + 1) * count]
        found.append({"name": case["name"], "combustors": count,
                      "parameters_held": {name: sum(row["held"][n] for row in part) for n, name in enumerate(NAMES)},
                      "covered_without": sum(row["covered_without"] for row in part) / (5.0 * count),
                      "covered_with": sum(row["covered_with"] for row in part) / (5.0 * count),
                      "supported": sum(row["supported"] for row in part)})
    return found


# ------------------------------------------------------------------ everything
def against_the_library(grid: Grid, count: int = 40) -> dict[str, float]:
    """Largest difference of the interpolated modes from :func:`chamber_modes` near the fitted parameters."""
    source = np.random.default_rng(SEED)
    points = [source.uniform(low, high, count) for low, high in ((1.0, 4.0), (1.5e-4, 4.5e-4), (1700.0, 2700.0))]
    found, largest = grid.models(points), [0.0, 0.0]
    for n in range(count):
        length = grid.lengths[n % len(grid.lengths)]
        if not abs(found["rate"][length][n]) < 900.0:
            continue
        exact = cvrc.mode(model.source(), length, **{name: float(item[n]) for name, item in zip(NAMES, points, strict=True)})
        largest = [max(largest[0], abs(exact.frequency_hz - found["frequency"][length][n])),
                   max(largest[1], abs(exact.growth_rate_s - found["rate"][length][n]))]
    return {"parameter_sets": count, "frequency_hz": float(largest[0]), "growth_rate_1_s": float(largest[1])}


def third_combustor() -> dict[str, Any]:
    """First tangential mode of the chambers of NASA with the flame length that the BKD needs with natural gas."""
    inch, radius = 0.0254, 0.5 * 5.66 * 0.0254
    share = json.loads((model.ROOT / "validation" / "bkd" / "result.json").read_text("utf-8"))["extra"]["calibrations"][
        "flame from test C"]["parameters"]["flame_length_over_chamber_length"]
    length, bore = 0.4, 0.08  # of the BKD in these tests
    ways = {"share of the length": lambda chamber: share * chamber, "millimetres": lambda _: share * length,
            "chamber radii": lambda chamber: min(share * length / (0.5 * bore) * radius, chamber)}
    found: dict[str, list[float]] = {name: [] for name in (*ways, "uniform gas")}
    for ratio, pressure, contraction, distance in product((2.6, 3.0, 3.4), (2e6, 4e6, 7e6), (2.5, 4.0), (21.0, 25.0)):
        request = {"propellant_pair": "LOX_CH4", "fuel_state": "vapor", "chamber_pressure_pa": pressure, "oxidizer_fuel_ratio": ratio,
                   "chamber_radius_m": radius, "chamber_length_m": distance * inch, "contraction_ratio": contraction, "combustion_planes": 24,
                   "maximum_tangential_order": 1, "maximum_frequency_hz": 7500.0}
        layered = {name: {"gas_profile": "layered", "combustion_length_m": way(distance * inch)} for name, way in ways.items()}
        for name, gas in ({"uniform gas": {}} | layered).items():
            modes = dispatch_calculation("/api/v1/acoustics/chamber-modes", {**request, **gas})["modes"]
            found[name].append(next(mode["frequency_hz"] for mode in modes if mode["name"] == "1T"))
    return {"flame_of_test_c": {"share_of_the_length": share, "millimetres": 1e3 * share * length, "chamber_radii": share * length / (0.5 * bore)},
            "bands_hz": {name: [min(values), max(values)] for name, values in found.items()},
            "carries_over": {name: min(found[name]) <= 4500.0 <= max(found[name]) for name in ways}}


def run(cache: Path, combustors: int = 100) -> dict[str, Any]:
    grid, tests = Grid(cache), experiment()
    main = {**leave_one_out(grid, tests, laws()), **rivals(tests["rate"])}
    coarse = leave_one_out(grid, tests, laws(), (30, 45, 20))
    moved = max(max(abs(a["low"] - b["low"]), abs(a["high"] - b["high"])) / (a["high"] - a["low"])
                for name in coarse for a, b in zip(main[name], coarse[name], strict=True))
    sweep = []
    for scatter in (5.0, 10.0, 15.0, 20.0, 30.0, 40.0, 60.0, 80.0, 100.0, 150.0):
        found = leave_one_out(grid, tests, laws(scatter=scatter))
        sweep.append({"scatter_1_s": scatter, **decide(found), "score_without": mean_score(found["without"]),
                      "score_with": mean_score(found["with"]),
                      "score_interpolation": mean_score(rivals(tests["rate"], scatter=scatter)["interpolation"])})
    wide = {**leave_one_out(grid, tests, laws(3.0)), **rivals(tests["rate"], 3.0)}
    return {
        "digests": digests(), "against_the_library": against_the_library(grid),
        "left_out": main, "decision": decide(main),
        "scores": {name: mean_score(main[name]) for name in ("without", "with", "mean", "interpolation")},
        "parameters": parameters(grid, tests), "scatter_given": sweep,
        "wider_prior": {"decision": decide(wide), "scores": {name: mean_score(wide[name]) for name in ("with", "mean", "interpolation")}},
        "half_the_points_move_an_end_by": moved, "third_combustor": third_combustor(), "synthetic": synthetic(cache, combustors)}


def problems() -> list[str]:
    """What no longer agrees with the stored result."""
    if not RESULT.exists():
        return ["r1_transfer has not been calculated"]
    stored = json.loads(RESULT.read_text("utf-8"))
    found = [f"{name} has changed since the calculation" for name, value in digests().items() if stored["digests"][name] != value]
    if decide(stored["left_out"]) != stored["decision"]:
        found.append("the stored decision does not follow from the stored predictions")
    return found


def _rounded(value: Any) -> Any:
    if isinstance(value, float):
        return float(f"{value:.6g}")
    if isinstance(value, dict):
        return {key: _rounded(item) for key, item in value.items()}
    return [_rounded(item) for item in value] if isinstance(value, list | tuple) else value


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m research.r1_transfer.study", description=(__doc__ or "").splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="compare the stored result with declaration, data and code")
    order = commands.add_parser("run", help="calculate the study")
    order.add_argument("--cache", type=Path, default=Path("/tmp/r1_transfer_modes.npz"), help="file for the modes of all parameter sets")
    order.add_argument("--combustors", type=int, default=100)
    arguments = parser.parse_args()
    if arguments.command == "check":
        found = problems()
        print("\n".join(found) if found else "Declaration, data, code and result agree.")
        sys.exit(1 if found else 0)
    result = _rounded(run(arguments.cache, arguments.combustors))
    RESULT.write_text(json.dumps(result, indent=1) + "\n", "utf-8")
    print(json.dumps({key: result[key] for key in ("decision", "scores", "half_the_points_move_an_end_by")}, indent=1))


if __name__ == "__main__":
    main()
