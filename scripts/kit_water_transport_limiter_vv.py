"""Compare centered and Superbee remaps on water transients and measured outlets."""

from __future__ import annotations

import json
import platform
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from os import environ
from pathlib import Path
from statistics import median
from time import perf_counter

from rocket_propulsion.api.routes import dispatch_calculation
from scripts.kit_water_outlet_observation_vv import _coupled, _passive, _ulg_case
from scripts.kit_water_performance import _scenarios
from scripts.water_pipe_ulg_vv import DATA

OUTPUT = Path(__file__).resolve().parents[1] / "verification/kit_water_transport_limiter"
SCHEMES = ("limited_remap", "superbee_remap")
REPEATS = 3


def _passive_comparison() -> dict:
    results = {}
    for scheme in SCHEMES:
        cases = {}
        for shape in ("step", "ramp", "smooth"):
            for cells, dt in ((24, 0.125), (64, 0.0625)):
                run = _passive(shape, cells, dt, superbee=scheme == "superbee_remap")
                states = [row[mode] for row in run.pop("signals") for mode in ("cell_average", "advected_face")]
                assert min(states) >= 291.0 - 1e-10 and max(states) <= 296.0 + 1e-10
                cases[f"{shape}_{cells}"] = {"nominal_axial_cells": cells, "time_step_s": dt, "shape": shape, **run}
        results[scheme] = cases
    return results


def _measured(task: tuple[str, str]) -> tuple[str, str, dict]:
    scheme, case = task
    _, result = _ulg_case(case, superbee=scheme == "superbee_remap")
    return scheme, case, {key: result[key] for key in ("scores", "maximum_energy_residual_j")}


def _timings() -> dict:
    scenarios = _scenarios()
    results = {}
    for name in ("direct_upwind", "electrical_replay_remap"):
        endpoint, payload = scenarios[name]
        payloads = {scheme: payload | {"advection_scheme": scheme} for scheme in SCHEMES}
        expected = {scheme: dispatch_calculation(endpoint, inputs) for scheme, inputs in payloads.items()}
        durations: dict[str, list[float]] = {scheme: [] for scheme in SCHEMES}
        for repeat in range(REPEATS):
            for scheme in SCHEMES if repeat % 2 == 0 else reversed(SCHEMES):
                start = perf_counter()
                actual = dispatch_calculation(endpoint, payloads[scheme])
                durations[scheme].append(perf_counter() - start)
                assert actual == expected[scheme]
        assert expected[SCHEMES[0]]["integration_steps"] == expected[SCHEMES[1]]["integration_steps"]
        results[name] = {scheme: {"seconds": times, "median_seconds": median(times),
                                  "steps": expected[scheme]["integration_steps"]}
                         for scheme, times in durations.items()}
    return {
        "runs": results, "python": platform.python_version(), "numpy": version("numpy"), "scipy": version("scipy"),
        "platform": platform.platform(), "repeats": REPEATS,
        "threads": {name: environ.get(name) for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS")},
    }


def verify() -> dict:
    cases = {scheme: {} for scheme in SCHEMES}
    with ProcessPoolExecutor(max_workers=2) as pool:
        for scheme, case, result in pool.map(_measured, [(s, case) for s in SCHEMES for case in DATA]):
            cases[scheme][case] = result
    coupled = {}
    for scheme in SCHEMES:
        run = _coupled(scheme)
        coupled[scheme] = {
            "sensitivity_k": run["sensitivity_k"],
            "maximum_energy_residual_j": max(row["maximum_energy_residual_j"] for row in run["runs"].values()),
        }
    return {"passive": _passive_comparison(), "coupled": coupled, "liege": cases, "timing": _timings()}


def _markdown(report: dict) -> str:
    baseline, superbee = SCHEMES
    lines = [
        "# KIT Superbee water remap verification", "",
        ("Both variants integrate a bounded linear enthalpy reconstruction over displaced water mass. "
         "The Superbee variant selects a steeper slope on monotone data and caps it against neighboring averages "
         "in each nonuniform cell. The advection stages, wall solver and energy budget are shared."), "",
        ("The passive plug-flow tests advect a step, a linear ramp and a smooth half-cosine rise. Each input "
         "has a 5 K excursion. The ramps take 1 s. The exact curves use the geometric water-inventory delay. "
         "The table scores the nickel outlet's last-cell observation against that reference."), "",
        "| Input | Nominal cells | Centered RMSE | Superbee RMSE | Centered 10–90% width | Superbee 10–90% width |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for key, before in report["passive"][baseline].items():
        left = before["metrics"]["cell_average"]
        right = report["passive"][superbee][key]["metrics"]["cell_average"]
        lines.append(f"| {before['shape']} | {before['nominal_axial_cells']} | {left['rmse_k']:.3f} K | "
                     f"{right['rmse_k']:.3f} K | {left['front_width_s']:.3f} s | {right['front_width_s']:.3f} s |")
    lines.extend([
        "", ("The coupled KIT 5 K inlet step compares 24 × 4 cells at 0.125 s and 64 × 8 cells at 0.0625 s. "
             "Heaters are off. The table compares the largest outlet difference over identical output times."), "",
        "| Mesh and time step sensitivity | Centered | Superbee |",
        "| --- | ---: | ---: |",
    ])
    for mode in ("cell_average", "advected_face"):
        left, right = (report["coupled"][scheme]["sensitivity_k"]["space_and_time"][mode] for scheme in SCHEMES)
        lines.append(f"| {mode.replace('_', ' ')} | {left:.3f} K | {right:.3f} K |")
    residual = max(row["maximum_energy_residual_j"] for row in report["coupled"].values())
    lines.extend([
        "", f"The coupled runs close the energy balance to {residual:.2e} J.", "",
        ("The independent Liège runs use all 2,471 archived water outlet samples, 64 axial cells and a 2 s "
         "maximum step. Both variants share the same boundary data and wall model."), "",
        "| Experiment | Centered cell RMSE | Superbee cell RMSE | Centered advected face RMSE | Superbee advected face RMSE |",
        "| --- | ---: | ---: | ---: | ---: |",
    ])
    for case in DATA:
        left, right = (report["liege"][scheme][case]["scores"] for scheme in SCHEMES)
        lines.append(f"| {case} | {left['cell_average']['rmse_k']:.3f} K | {right['cell_average']['rmse_k']:.3f} K | "
                     f"{left['advected_face']['rmse_k']:.3f} K | {right['advected_face']['rmse_k']:.3f} K |")
    lines.extend([
        "", ("Both workloads run in the same process with one warm-up per variant and three timed calls "
             "in alternating order. The timings include API argument parsing and response construction."), "",
        "| Workload | Centered median | Superbee median |",
        "| --- | ---: | ---: |",
    ])
    names = {"direct_upwind": "Direct heating", "electrical_replay_remap": "Instrumented electrical replay"}
    for name, row in report["timing"]["runs"].items():
        lines.append(f"| {names[name]} | {row[baseline]['median_seconds']:.3f} s | {row[superbee]['median_seconds']:.3f} s |")
    lines.extend([
        "", ("Superbee is available for sharp driven changes. The independent measurements show small, mixed "
             "differences, and either limiter can remain sensitive to the outlet observation and mesh."), "",
        ("[Sweby, high-resolution limiters](https://doi.org/10.1137/0721062) · "
         "[Measured steel-pipe experiments](https://orbi.uliege.be/handle/2268/222961) · [Recorded metrics](evidence.json)"),
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    evidence = verify()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(evidence, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (OUTPUT / "summary.md").write_text(_markdown(evidence), encoding="utf-8")
