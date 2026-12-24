"""How often the interval of a hot-fire calibration holds an engine that was not tested.

    PYTHONPATH=src python -m scripts.calibration_coverage
    PYTHONPATH=src python -m scripts.calibration_coverage --write

Campaigns are drawn from the statistical model that the calibration assumes: engines differ by one
standard deviation, burns of an engine by another, and each measurement has a stated error. The truth
is known, so the share of new engines inside the interval of
:meth:`~rocket_propulsion.propulsion.burns.HotFireScaleCalibration.predict` can be counted, and the
same for the distribution that is handed to an ensemble. ``--write`` stores the table in
``verification/calibration_coverage.json``.

The first rows repeat the finding that led to this interval: a normal distribution with the estimated
variances, cut at three standard deviations, as the package handed it over until version 0.10.
"""

from __future__ import annotations

import argparse
import json
import os
import random
from math import sqrt
from multiprocessing import Pool
from pathlib import Path
from statistics import NormalDist, median
from typing import Any

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.propulsion.burns import (
    CalibrationScope,
    HotFireScaleCalibration,
    HotFireScaleMeasurement,
    calibrate_hot_fire_scale,
)

OUTPUT = Path(__file__).resolve().parents[1] / "verification" / "calibration_coverage.json"

#: Standard deviations between engines, between burns and of a measurement.
SPREADS = ((0.010, 0.004, 0.001), (0.004, 0.010, 0.003))
ENGINES = (2, 3, 4, 5, 6, 8, 10, 20)
MEAN = 1.008


def campaign(rng: random.Random, engines: int, spread: tuple[float, float, float], burns: int = 3) -> tuple[
        HotFireScaleCalibration, list[float]]:
    """A calibration and the true effects of its engines."""
    between, within, measured = spread
    effects = [MEAN + rng.gauss(0.0, between) for _ in range(engines)]
    rows = tuple(HotFireScaleMeasurement(
        f"E{engine}", f"R{burn}", "synthetic", effect + rng.gauss(0.0, within) + rng.gauss(0.0, measured), measured,
        "synthetic campaign") for engine, effect in enumerate(effects) for burn in range(burns))
    return calibrate_hot_fire_scale("thrust_scale", rows, source="synthetic campaign", rationale="known truth"), effects


def row(task: tuple[int, tuple[float, float, float], int, int]) -> dict[str, Any]:
    """Shares of new values inside the intervals for one number of engines and one pair of spreads."""
    engines, spread, campaigns, seed = task
    rng = random.Random(f"calibration {seed} {engines} {spread}")
    between, within, _ = spread
    ideal = NormalDist().inv_cdf(0.975) * sqrt(between ** 2 + within ** 2)
    # Quantile of a standard normal distribution that is cut at three standard deviations.
    beyond = NormalDist().cdf(-3.0)
    normal = NormalDist().inv_cdf(beyond + 0.975 * (1.0 - 2.0 * beyond))
    counts = {"former": 0, "population": 0, "same_engine": 0, "handed_over": 0}
    widths, drawn = [], 0
    for _ in range(campaigns):
        result, effects = campaign(rng, engines, spread)
        new = MEAN + rng.gauss(0.0, between) + rng.gauss(0.0, within)
        former = normal * sqrt(result.population_process_variance)
        counts["former"] += abs(new - result.consensus_scale) <= former
        again = result.predict(scope=CalibrationScope.SAME_ENGINE, engine_id="E0")
        counts["same_engine"] += again.lower <= effects[0] + rng.gauss(0.0, within) <= again.upper
        if engines == 2:
            continue
        found = result.predict()
        counts["population"] += found.lower <= new <= found.upper
        widths.append(0.5 * (found.upper - found.lower) / ideal)
        if drawn < 400 and result.population_process_variance > 0.0:
            try:
                parameter = result.residual_uncertain_parameter()
            except DomainError:
                continue  # three engines that differ much more than their burns
            drawn += 1
            low, high = (parameter.value_at_probability(p) for p in (0.025, 0.975))
            counts["handed_over"] += low <= new / result.consensus_scale <= high
    return {"engines": engines, "burns_each": 3, "spread_between_engines": between, "spread_between_burns": within,
            "campaigns": campaigns, "former_distribution": round(counts["former"] / campaigns, 4),
            "new_engine": None if engines == 2 else round(counts["population"] / campaigns, 4),
            "median_width_over_known_spread": None if not widths else round(median(widths), 2),
            "handed_over": None if drawn < 200 else round(counts["handed_over"] / drawn, 4),
            "another_burn_of_an_engine": round(counts["same_engine"] / campaigns, 4)}


def two_engines() -> str:
    """The reason that a calibration of two engines gives instead of an interval."""
    result, _ = campaign(random.Random(1), 2, SPREADS[0])
    try:
        result.predict()
    except DomainError as error:
        return str(error)
    raise RuntimeError("two engines gave an interval")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--campaigns", type=int, default=3000)
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--write", action="store_true", help=f"store the table in {OUTPUT.name}")
    arguments = parser.parse_args()
    tasks = [(engines, spread, arguments.campaigns, 8) for spread in SPREADS for engines in ENGINES]
    with Pool(arguments.jobs) as pool:
        rows = pool.map(row, tasks, chunksize=1)
    result = {"coverage": 0.95, "two_engines": two_engines(), "rows": rows}
    print(json.dumps(result, indent=1))
    if arguments.write:
        OUTPUT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
