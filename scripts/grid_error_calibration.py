"""Check the numerical errors that grid-based results state, on random cases and a much finer grid.

    PYTHONPATH=src python -m scripts.grid_error_calibration contour
    PYTHONPATH=src python -m scripts.grid_error_calibration contour --write

A result that comes from a grid states an error computed from two grids. That is an
estimate. Here every estimate is held against the change to a grid four times finer than
the default, on seeded random cases, and the share of cases in which the estimate is
large enough is counted. ``--write`` stores the summary in ``verification/grid_error.json``;
``tests/test_grid_error.py`` repeats a small part of it.
"""

from __future__ import annotations

import argparse
import json
import math
import random
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rocket_propulsion.core.errors import RocketPropulsionError
from rocket_propulsion.geometry import (
    generate_moc_nozzle,
    generate_nozzle_contour,
    generate_rao_contour,
)
from rocket_propulsion.geometry.contour_flow import solve_contour_flow

OUTPUT = Path(__file__).resolve().parents[1] / "verification" / "grid_error.json"


def summarize(errors: list[float], stated: list[float]) -> dict[str, float | int]:
    """Quantiles of the true relative errors and the share that the stated errors hold."""
    ordered = sorted(errors)

    def quantile(share: float) -> float:
        return float(f"{ordered[min(len(ordered) - 1, int(share * len(ordered)))]:.3g}")

    return {"values": len(errors), "median_error": quantile(0.5), "error_95_percent": quantile(0.95),
            "largest_error": float(f"{ordered[-1]:.3g}"),
            "median_stated_error": float(f"{sorted(stated)[len(stated) // 2]:.3g}"),
            "held_by_stated_error": round(sum(e <= s for e, s in zip(errors, stated)) / len(errors), 4)}


def random_contour(rng: random.Random) -> tuple[Any, float]:
    """Bell, cone or characteristic nozzle of area ratio 3 to 100."""
    gamma, ratio = rng.uniform(1.12, 1.4), math.exp(rng.uniform(math.log(3.0), math.log(100.0)))
    kind = rng.choice(("rao", "rao", "rao", "conical", "preliminary", "moc"))
    common = {"throat_area_m2": 0.01, "area_ratio": ratio, "gamma": gamma}
    if kind == "rao":
        return generate_rao_contour(**common, length_fraction=rng.uniform(0.65, 0.95),
                                    throat_angle_deg=rng.uniform(22.0, 40.0),
                                    exit_angle_deg=rng.uniform(3.0, 14.0)), gamma
    if kind == "conical":
        return generate_nozzle_contour(**common, contour="conical", half_angle_deg=rng.uniform(6.0, 20.0)), gamma
    if kind == "preliminary":
        return generate_nozzle_contour(**common, contour="preliminary",
                                       bell_length_fraction=rng.uniform(0.7, 0.95)), gamma
    return generate_moc_nozzle(**common).contour, gamma


def contour(cases: int = 200, seed: int = 101) -> dict[str, Any]:
    """Exit values of :func:`solve_contour_flow` against 128 cells over the radius (default 32)."""
    rng = random.Random(seed)
    found: dict[str, tuple[list[float], list[float]]] = {
        name: ([], []) for name in ("divergence_efficiency", "mean_exit_mach", "local_mach", "wall_pressure")}
    refused = done = 0
    while done < cases:
        try:
            shape, gamma = random_contour(rng)
            result, fine = solve_contour_flow(shape, gamma), solve_contour_flow(shape, gamma, radial_cells=128)
        except RocketPropulsionError:
            refused += 1
            continue
        done += 1
        for name in ("divergence_efficiency", "mean_exit_mach"):
            value = getattr(result, name)
            found[name][0].append(abs(value / getattr(fine, name) - 1.0))
            found[name][1].append(getattr(result, f"{name}_error") / value)
        for sample, reference in zip(result.exit_samples, fine.exit_samples, strict=True):
            found["local_mach"][0].append(abs(sample.mach / reference.mach - 1.0))
            found["local_mach"][1].append(sample.mach_error / sample.mach)
        for sample, reference in zip(result.wall_samples, fine.wall_samples, strict=True):
            found["wall_pressure"][0].append(abs(sample.pressure_total_ratio / reference.pressure_total_ratio - 1.0))
            found["wall_pressure"][1].append(sample.pressure_total_ratio_error / sample.pressure_total_ratio)
    return {"cases": cases, "refused": refused, "seed": seed, "reference": "128 cells over the radius",
            "quantities": {name: summarize(*values) for name, values in found.items()}}


CHECKS: dict[str, Callable[..., dict[str, Any]]] = {"contour": contour}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("check", choices=[*CHECKS, "all"])
    parser.add_argument("--cases", type=int, default=200)
    parser.add_argument("--write", action="store_true", help=f"store the summary in {OUTPUT.name}")
    arguments = parser.parse_args()
    names = list(CHECKS) if arguments.check == "all" else [arguments.check]
    results = {name: CHECKS[name](arguments.cases) for name in names}
    print(json.dumps(results, indent=1))
    if arguments.write:
        stored = json.loads(OUTPUT.read_text("utf-8")) if OUTPUT.exists() else {}
        OUTPUT.write_text(json.dumps({**stored, **results}, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
