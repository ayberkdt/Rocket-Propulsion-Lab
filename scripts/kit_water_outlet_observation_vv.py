"""Test KIT outlet observations against passive plug flow and a coupled inlet step."""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from itertools import pairwise
from math import acos, cos, pi, sqrt
from pathlib import Path
from statistics import mean

import numpy as np

from rocket_propulsion.heat_transfer.kit_water_rig import kit_water_geometry
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientStage,
    _grid,
    _OutletParcel,
    _translate_enthalpy,
    solve_kit_water_transient,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar
from scripts.water_pipe_ulg_vv import DATA, _scores, _solve, read_experiment

OUTPUT = Path(__file__).resolve().parents[1] / "verification/kit_water_outlet_observation"
MODES = ("cell_average", "advected_face")
MESHES = {"base": (24, 4, 0.125), "time_only": (24, 4, 0.0625), "space_only": (64, 8, 0.125),
          "space_and_time": (64, 8, 0.0625)}
FLOW = 0.12
ULG_CELLS = 64
ULG_TIME_STEP_S = 2.0


def _inlet(time_s: float, case: str) -> float:
    if case == "step":
        return 296.0 if time_s >= 2.0 else 291.0
    fraction = min(1.0, max(0.0, time_s - 2.0))
    if case == "smooth":
        fraction = 0.5 * (1.0 - cos(pi * fraction))
    return 291.0 + 5.0 * fraction


def _crossing(trace: list[dict], key: str, threshold: float) -> float:
    for left, right in pairwise(trace):
        if left[key] < threshold <= right[key]:
            weight = (threshold - left[key]) / (right[key] - left[key])
            return left["time_s"] + weight * (right["time_s"] - left["time_s"])
    raise ValueError(f"{key} did not reach {threshold:g} K.")


def _passive(case: str, axial_cells: int, dt: float, *, superbee: bool = False) -> dict:
    geometry = kit_water_geometry()
    density = wall_fluid_isobar("water", 150000).at_temperature(291.0).density_kg_m3
    grid = _grid(
        np, axial_cells, 4, density, diameter=geometry.inner_diameter_m, thickness=geometry.wall_thickness_m,
        span=geometry.nickel_length_m, heated_start=geometry.heating_start_m,
        heated_length=geometry.effective_heated_length_m, wall_volumetric_capacity=8890 * 456,
        outer_diameter_spans=geometry.drawn_outer_diameter_spans_m,
    )
    travel_s = float(grid.mass_faces[-1]) / FLOW
    exact_width_s = {"step": 0.0, "ramp": 0.8, "smooth": 1.0 - 2.0 * acos(0.8) / pi}[case]
    current = np.full(len(grid.mass), 291.0)
    shift = FLOW * dt / 2.0
    trace = [{"time_s": 0.0, "cell_average": 291.0, "advected_face": 291.0, "exact_k": 291.0}]
    parcel_residual = state_residual = 0.0
    for half_step in range(round(24.0 / dt)):
        time = (half_step + 1) * dt / 2.0
        inlet = _inlet(time - dt / 4.0, case)
        outgoing: list[_OutletParcel] = []
        shifted, net_export = _translate_enthalpy(
            np, grid.mass, grid.mass_faces, current, inlet, shift, outgoing=outgoing, superbee=superbee,
        )
        total_export = sum(parcel.mass_kg * (
            (parcel.start_enthalpy_j_kg + parcel.end_enthalpy_j_kg) / 2.0 - inlet
        ) for parcel in outgoing)
        parcel_residual = max(parcel_residual, abs(total_export - net_export))
        state_residual = max(state_residual, abs(float(grid.mass @ (shifted - current)) + net_export))
        current = shifted
        if half_step % 2 == 1:
            trace.append({"time_s": time, "cell_average": float(current[-1]),
                          "advected_face": outgoing[-1].end_enthalpy_j_kg,
                          "exact_k": _inlet(time - travel_s, case)})
    exact_midpoint = 2.0 + travel_s + (0.0 if case == "step" else 0.5)
    metrics = {}
    for mode in MODES:
        metrics[mode] = {
            "rmse_k": sqrt(mean((row[mode] - row["exact_k"])**2 for row in trace)),
            "midpoint_error_s": _crossing(trace, mode, 293.5) - exact_midpoint,
            "front_width_s": _crossing(trace, mode, 295.5) - _crossing(trace, mode, 291.5),
        }
    return {"travel_time_s": travel_s, "analytic_front_width_s": exact_width_s, "metrics": metrics,
            "maximum_parcel_export_residual_kg_k": parcel_residual,
            "maximum_state_export_residual_kg_k": state_residual, "signals": trace}


def _coupled(advection_scheme: str = "limited_remap") -> dict:
    stages = [KITTransientStage(time, _inlet(time, "step"), FLOW, (0.0,) * 6) for time in (0.0, 2.0)]
    runs = {}
    for name, (axial, radial, dt) in MESHES.items():
        controls = {"duration_s": 18.0, "time_step_s": dt, "sample_interval_s": 0.25,
                    "axial_cells": axial, "radial_cells": radial, "harmonics": 8, "advection_scheme": advection_scheme}
        cell = solve_kit_water_transient(stages, **controls)
        face = solve_kit_water_transient(stages, outlet_temperature_model="advected_face", **controls)
        pairs = list(zip(cell.frames, face.frames, strict=True))
        assert all(a == replace(b, outlet_temperature_k=a.outlet_temperature_k) for a, b in pairs)
        runs[name] = {
            "maximum_energy_residual_j": face.largest_absolute_energy_residual_j,
            "maximum_observation_difference_k": max(abs(a.outlet_temperature_k - b.outlet_temperature_k) for a, b in pairs),
            "signals": [{"time_s": a.time_s, "cell_average": a.outlet_temperature_k,
                         "advected_face": b.outlet_temperature_k} for a, b in pairs],
        }
    sensitivity = {
        name: {mode: max(abs(a[mode] - b[mode]) for a, b in zip(runs["base"]["signals"], run["signals"], strict=True))
               for mode in MODES}
        for name, run in runs.items() if name != "base"
    }
    return {"runs": runs, "sensitivity_k": sensitivity}


def _ulg_case(name: str, *, superbee: bool = False) -> tuple[str, dict]:
    rows = read_experiment(name)
    trace = _solve(rows, ULG_CELLS, ULG_TIME_STEP_S, True, capture_advected_face=True, superbee=superbee)
    assert trace.advected_temperature_k is not None
    signals = [{
        "time_s": row.time_s, "measured_k": row.outlet_water_k, "cell_average": cell,
        "one_sided_face": extrapolated, "advected_face": advected,
    } for row, cell, extrapolated, advected in zip(
        rows, trace.cell_temperature_k, trace.face_temperature_k, trace.advected_temperature_k, strict=True,
    )]
    return name, {
        "scores": {mode: _scores([row[mode] - row["measured_k"] for row in signals])
                   for mode in ("cell_average", "one_sided_face", "advected_face")},
        "maximum_energy_residual_j": trace.maximum_energy_residual_j, "signals": signals,
    }


def _markdown(result: dict) -> str:
    lines = [
        "# KIT outlet observation and transport", "",
        ("The face observation samples the departing characteristic of the same piecewise-linear final-half-step "
         "remap used for advection. Across either half-step, the exiting mass intervals can also feed the post-mixer "
         "plug delay. Their mass-weighted parcel integrals equal the remap export."), "",
        ("The passive checks use the KIT bore and drawn axial mesh at 0.12 kg/s with constant density and an isolated "
         "scalar. The imposed 5 K step or 1 s ramp travels by the analytic fluid-inventory delay. A crossing difference "
         "is measured relative to the exact midpoint. The exact 10–90% widths are 0 s and 0.8 s."), "",
        "| Input | Axial cells | Observation | RMSE | Midpoint error | 10–90% width |",
        "| --- | ---: | --- | ---: | ---: | ---: |",
    ]
    for case, levels in result["passive"].items():
        for cells, report in levels.items():
            for mode, score in report["metrics"].items():
                lines.append(f"| {case} | {cells} | {mode} | {score['rmse_k']:.3f} K | "
                             f"{score['midpoint_error_s']:+.3f} s | {score['front_width_s']:.3f} s |")
    coupled = result["coupled"]
    lines.extend([
        "", ("The coupled inlet step includes the drawn nickel wall and its thermal exchange, with heaters off. "
             "All saved frame quantities outside outlet temperature agree exactly between observation modes."), "",
        "| Change from 24 × 4 cells, 0.125 s | Last cell | Advected face |",
        "| --- | ---: | ---: |",
    ])
    labels = {"time_only": "Time step to 0.0625 s", "space_only": "Sixty-four by eight cells",
              "space_and_time": "Both refinements"}
    for name, row in coupled["sensitivity_k"].items():
        lines.append(f"| {labels[name]} | {row['cell_average']:.3f} K | {row['advected_face']:.3f} K |")
    lines.extend([
        "", ("The passive tests quantify front spreading from the remap. The coupled comparison also includes wall "
             "heat exchange and split time integration. Choosing the face observable affects the sample and the "
             "mixer stream. The cell-average model remains the default."), "",
        "## Measured outlets in the Liège steel pipe", "",
        ("The shared transport kernel compares all archived outlet samples across four independent water tests. "
         "Each observation uses the same 64-cell solution with a 2 s maximum step, no added dispersion or sensor "
         "filter, and the original measured inlet temperatures and flows. The one-sided face uses the previous "
         "verification script's spatial extrapolation. The advected face samples the outgoing remap parcel."), "",
        "| Experiment | Measured points | Last-cell RMSE | One-sided face RMSE | Advected face RMSE |",
        "| --- | ---: | ---: | ---: | ---: |",
    ])
    for name, row in result["liege"].items():
        scores = row["scores"]
        lines.append(f"| {name} | {scores['cell_average']['count']} | {scores['cell_average']['rmse_k']:.3f} K | "
                     f"{scores['one_sided_face']['rmse_k']:.3f} K | {scores['advected_face']['rmse_k']:.3f} K |")
    lines.extend([
        "", ("[Finite-volume reconstruction and advection](https://www.clawpack.org/fvmhp_materials/) "
             "· [Liège experiment](https://doi.org/10.1016/j.enconman.2017.08.072) · [Run histories](evidence.json)"),
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    evidence = {
        "passive": {case: {cells: _passive(case, cells, dt) for cells, dt in ((24, 0.125), (64, 0.0625))}
                    for case in ("step", "ramp")},
        "coupled": _coupled(),
    }
    with ProcessPoolExecutor(max_workers=2) as pool:
        evidence["liege"] = dict(pool.map(_ulg_case, DATA))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(evidence, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (OUTPUT / "summary.md").write_text(_markdown(evidence), encoding="utf-8")
