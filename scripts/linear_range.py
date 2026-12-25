"""How far the straight line of a derivative carries: chamber modes whose flame grows and shrinks by 10 %.

Random chambers with a flame of finite length. The first tangential mode is followed in small steps to
90 and 110 % of the flame length, and the change of its growth rate is compared with the derivative at
100 %. The same chambers are computed without absorbers and with tubes tuned to that mode. The results
stand in ``verification/linear_range.json``.

Run: ``python -m scripts.linear_range [--cases 60] [--jobs N] [--write]``
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import random
from collections.abc import Mapping
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

from rocket_propulsion.acoustics.chamber_modes import AcousticChamber, chamber_modes, follow_mode
from rocket_propulsion.acoustics.sensitivity import mode_derivatives
from rocket_propulsion.api import acoustics_routes
from rocket_propulsion.core.errors import RocketPropulsionError
from scripts.grid_error_calibration import random_chamber

OUTPUT = Path(__file__).resolve().parents[1] / "verification" / "linear_range.json"
KINDS = ("without absorbers", "tubes tuned to the mode")
#: Change of the flame length, and the number of steps in which the mode is followed.
CHANGE, STEPS = 0.10, 20


def compare(request: dict[str, Any]) -> list[dict[str, float]]:
    """Change of the growth rate and what the derivative makes of it, for a longer and for a shorter flame."""
    length = request["combustion_length_m"]

    def build(values: Mapping[str, float]) -> tuple[AcousticChamber, Any]:
        problem = acoustics_routes._problem({**request, "combustion_length_m": values["length_m"]})
        return problem.damped or problem.bare, problem.complete(problem.answer.propellant)

    chamber, response = build({"length_m": length})
    top = 1.15 * chamber.rigid_frequency_hz(1, 1, 0)
    modes = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=top, response=response)
    mode = min(modes, key=lambda item: abs(item.frequency_hz - request["reference_frequency_hz"]))
    slope = mode_derivatives(build, {"length_m": length}, mode)
    found = []
    for sign in (1.0, -1.0):
        followed = mode
        for step in range(1, STEPS + 1):
            changed = build({"length_m": length * (1.0 + sign * CHANGE * step / STEPS)})
            s = follow_mode(changed[0], followed, response=changed[1])
            followed = replace(followed, growth_rate_s=s.real, frequency_hz=s.imag / (2.0 * math.pi))
        true = followed.growth_rate_s - mode.growth_rate_s
        line = slope.derivatives[0].growth_rate * sign * CHANGE * length
        # A change of less than 1e-3 of the angular frequency decides nothing and is not divided by.
        found.append({"missed": abs(line - true) / max(abs(true), 2.0e-3 * math.pi * mode.frequency_hz)})
    return found


def case(index: int) -> dict[str, list[dict[str, float]] | None]:
    """One random chamber, without absorbers and with tubes."""
    rng, first = random.Random(f"linear range {index}"), None
    while first is None:  # some random contours do not close, and some chambers have no first tangential mode
        request = {**random_chamber(rng), "combustion_distribution": "uniform"}
        with contextlib.suppress(RocketPropulsionError):
            first = next((mode for mode in acoustics_routes.chamber_modes_route(request)["modes"] if mode["name"] == "1T"), None)
    request["reference_frequency_hz"] = first["frequency_hz"]
    radius = request["chamber_radius_m"]
    bore = radius * rng.uniform(0.02, 0.08)
    tubes = {"absorber_type": "quarter_wave", "absorber_count": rng.randint(4, 30), "absorber_diameter_m": bore,
             "absorber_slot_width_m": bore, "absorber_position_m": 0.1 * radius,
             "absorber_tuning_frequency_hz": first["frequency_hz"]}
    results: dict[str, list[dict[str, float]] | None] = {}
    for kind, extra in zip(KINDS, ({}, tubes)):
        try:
            results[kind] = compare({**request, **extra})
        except (RocketPropulsionError, ValueError):
            results[kind] = None
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cases", type=int, default=60)
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--write", action="store_true", help=f"store the result in {OUTPUT.name}")
    arguments = parser.parse_args()
    with Pool(arguments.jobs) as pool:
        cases = pool.map(case, range(arguments.cases), chunksize=1)
    result: dict[str, Any] = {"cases": arguments.cases, "change_of_the_flame_length": CHANGE}
    for kind in KINDS:
        missed = sorted(item["missed"] for found in cases if found[kind] is not None for item in found[kind] or ())
        result[kind] = {"changes": len(missed), "lost": sum(found[kind] is None for found in cases),
                        "median": float(f"{missed[len(missed) // 2]:.3g}"),
                        "size_90_percent": float(f"{missed[int(0.9 * len(missed))]:.3g}"),
                        "largest": float(f"{missed[-1]:.3g}")}
    print(json.dumps(result, indent=1))
    if arguments.write:
        OUTPUT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
