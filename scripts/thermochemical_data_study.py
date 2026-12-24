"""What the choice of the thermodynamic data does to the results of the package.

    PYTHONPATH=src python -m scripts.thermochemical_data_study
    PYTHONPATH=src python -m scripts.thermochemical_data_study --write

Random chambers are computed twice: with the NASA Glenn coefficients that the package uses, and with the
coefficients that NASA published in 1993 (``thermochemical_data``). Both are fits to the same functions from
different generations of spectroscopic data. The change of a result is the part of its uncertainty that comes from the
data. ``--write`` stores the quantiles in ``verification/thermochemical_data.json``; the descriptions of the models take
their numbers from there.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
from collections.abc import Callable
from multiprocessing import Pool
from pathlib import Path
from typing import Any

from rocket_propulsion.api import acoustics_routes
from rocket_propulsion.core.errors import RocketPropulsionError
from rocket_propulsion.heat_transfer import regen_chamber
from rocket_propulsion.thermochemistry import (
    get_propellant_pair,
    reactants_for_mass_ratio,
    solve_rocket_performance,
)
from rocket_propulsion.thermochemistry.species import THERMOCHEMICAL_DATA, thermochemical_data
from scripts.grid_error_calibration import random_chamber, random_cooling

OUTPUT = Path(__file__).resolve().parents[1] / "verification" / "thermochemical_data.json"


def performance(rng: random.Random) -> Callable[[], dict[str, float]]:
    """Chamber, characteristic velocity and vacuum impulse of an ideal engine."""
    pair = get_propellant_pair(rng.choice(("LOX_LH2", "LOX_CH4", "LOX_RP1")))
    ratio = pair.reference_oxidizer_fuel_ratio * rng.uniform(0.7, 1.3)
    pressure, area = rng.uniform(1.0e6, 2.0e7), math.exp(rng.uniform(math.log(5.0), math.log(200.0)))

    def solve() -> dict[str, float]:
        result = solve_rocket_performance(reactants=reactants_for_mass_ratio(pair, ratio), chamber_pressure_pa=pressure,
                                          area_ratios=(area,))
        return {"chamber_temperature_k": result.chamber.temperature_k,
                "characteristic_velocity_m_s": result.characteristic_velocity_m_s,
                "vacuum_specific_impulse_s": result.exits[0].vacuum_specific_impulse_s}

    return solve


def modes(rng: random.Random) -> Callable[[], dict[str, float]]:
    """Frequency and growth rate of the least stable mode of the first set, over its angular frequency."""
    request = {**random_chamber(rng), "combustion_planes": 10}
    named: list[str] = []

    def solve() -> dict[str, float]:
        answer = acoustics_routes.chamber_modes_route(request)
        if not named:
            named.append(answer["least_stable"]["name"])
        mode = next(item for item in answer["modes"] if item["name"] == named[0])
        return {"mode_frequency_hz": mode["frequency_hz"],
                "growth_rate_over_angular_frequency": mode["growth_rate_s"] / (2.0 * math.pi * mode["frequency_hz"])}

    return solve


def cooling(rng: random.Random) -> Callable[[], dict[str, float]]:
    """Heat load and highest wall temperature. The hot gas is computed again with each set."""
    state = rng.getstate()

    def solve() -> dict[str, float]:
        rng.setstate(state)
        case = random_cooling(rng)
        halved = regen_chamber.every_second_station
        case["contour"] = halved(halved(regen_chamber.snapshot_thermal_contour(case["contour"])))
        result = regen_chamber.solve_regen_chamber(**{**case, "axial_conduction": False})
        return {"heat_load_w": result.total_heat_load_w,
                "highest_wall_temperature_k": result.maximum_hot_wall_temperature_k}

    return solve


STUDIES = {"performance": performance, "modes": modes, "cooling": cooling}


def one_case(task: tuple[str, int]) -> dict[str, float] | None:
    """Relative changes of one case, growth rates as they are; None if a calculation refuses it."""
    name, index = task
    solve = STUDIES[name](random.Random(f"data {name} {index}"))
    try:
        results = []
        for data in THERMOCHEMICAL_DATA:
            with thermochemical_data(data):
                results.append(solve())
    except (RocketPropulsionError, StopIteration):
        return None
    first, second = results
    changes = {key: second[key] - first[key] if key.startswith("growth") else second[key] / first[key] - 1.0
               for key in first}
    if name == "performance":
        changes["chamber_temperature_change_k"] = second["chamber_temperature_k"] - first["chamber_temperature_k"]
    return changes


def run(name: str, cases: int, jobs: int) -> dict[str, Any]:
    """Quantiles of the changes over ``cases`` random cases."""
    found: list[dict[str, float]] = []
    tried = 0
    with Pool(jobs) as pool:
        while len(found) < cases:
            batch = [(name, index) for index in range(tried, tried + cases - len(found))]
            tried += len(batch)
            found += [item for item in pool.map(one_case, batch, chunksize=1) if item is not None]
    quantities = {}
    for key in found[0]:
        values = sorted(item[key] for item in found)
        sizes = sorted(map(abs, values))

        def digits(value: float) -> float:
            return float(f"{value:.3g}")

        quantities[key] = {"median": digits(values[len(values) // 2]), "lowest": digits(values[0]),
                           "highest": digits(values[-1]), "size_95_percent": digits(sizes[int(0.95 * len(sizes))])}
    return {"cases": cases, "refused": tried - cases, "changes": quantities}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cases", type=int, default=200)
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--write", action="store_true", help=f"store the table in {OUTPUT.name}")
    arguments = parser.parse_args()
    result = {"first": THERMOCHEMICAL_DATA[0], "second": THERMOCHEMICAL_DATA[1],
              **{name: run(name, arguments.cases, arguments.jobs) for name in STUDIES}}
    print(json.dumps(result, indent=1))
    if arguments.write:
        OUTPUT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
