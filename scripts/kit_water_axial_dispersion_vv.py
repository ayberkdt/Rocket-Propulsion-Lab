"""Verify conservative axial heat dispersion and test its water-pipe scale."""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from math import exp, pi
from pathlib import Path

import numpy as np
from scipy.linalg import solve_banded

from rocket_propulsion.heat_transfer.kit_water_rig import kit_water_geometry
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientStage,
    _axial_dispersion_links,
    _grid,
    _mean_system,
    _taylor_diffusivity,
    _wall_bands,
    solve_kit_water_transient,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar
from scripts.water_pipe_ulg_vv import DATA, _front_width, _scores, _solve, read_experiment

OUTPUT = Path(__file__).resolve().parents[1] / "verification/kit_water_axial_dispersion"
FLOW = 0.12
MODELS = ("zero", "constant", "taylor")
TAYLOR_DEVELOPMENT_SOURCE = "https://doi.org/10.1017/S0022112077001682"


def _closed_diffusion(cells: int, dt: float) -> dict:
    duration, diffusivity = 0.5, 0.02
    grid = _grid(np, cells, 2, 998.0, diameter=0.0171, thickness=0.00125, span=1.0,
                 heated_start=0.0, heated_length=1.0, thermal_entry=False, wall_volumetric_capacity=8890.0 * 456.0)
    initial = 290.0 + 5.0 * np.cos(pi * grid.x) * np.sinc(grid.dx / 2.0)
    exact = 290.0 + (initial - 290.0) * exp(-diffusivity * pi**2 * duration)
    state = np.full(cells * grid.order, 290.0)
    state[grid.bulk_nodes] = initial
    cp = np.full_like(initial, 4180.0)
    zero = np.zeros_like(initial)
    bands = _wall_bands(np, grid, np.full_like(cp, 75.0), dt, zero)
    links = _axial_dispersion_links(np, grid, diffusivity)
    max_residual = 0.0
    for _ in range(round(duration / dt)):
        bulk = state[grid.bulk_nodes]
        enthalpy = cp * bulk
        matrix, rhs = _mean_system(
            np, grid, state, enthalpy, bulk, enthalpy, cp, zero, bands, dt, 0.0, 0.0,
            zero, 290.0, axial_dispersion_links=links,
        )
        state = solve_banded((grid.order, grid.order), matrix, rhs)
        max_residual = max(max_residual, abs(float(grid.mass @ (cp * (state[grid.bulk_nodes] - initial)))))
    return {"cells": cells, "time_step_s": dt, "duration_s": duration, "diffusivity_m2_s": diffusivity,
            "max_temperature_error_k": float(np.max(np.abs(state[grid.bulk_nodes] - exact))),
            "max_energy_residual_j": max_residual}


def _kit_comparison() -> dict:
    geometry = kit_water_geometry()
    fluid = wall_fluid_isobar("water", 150000.0).at_temperature(291.0)
    diameter = geometry.inner_diameter_m
    coefficient = _taylor_diffusivity(fluid, FLOW, diameter)
    velocity = FLOW / (fluid.density_kg_m3 * pi * (diameter / 2.0)**2)
    shear_velocity = coefficient / (10.1 * diameter / 2.0)
    residence_s = geometry.nickel_length_m / velocity
    shear_reynolds = shear_velocity * diameter / fluid.kinematic_viscosity_m2_s
    options = {"zero": {}, "constant": {"axial_thermal_diffusivity_m2_s": coefficient},
               "taylor": {"axial_dispersion_model": "taylor"}}
    stages = [KITTransientStage(time, temperature, FLOW, (0.0,) * 6)
              for time, temperature in ((0.0, 291.0), (2.0, 296.0))]
    runs = {}
    for mesh, (axial, radial, dt) in {"base": (24, 4, 0.125), "fine": (64, 8, 0.0625)}.items():
        results = {}
        for name in MODELS:
            run = solve_kit_water_transient(
                stages, duration_s=18.0, time_step_s=dt, sample_interval_s=0.25, axial_cells=axial,
                radial_cells=radial, harmonics=8, advection_scheme="superbee_remap", **options[name],
            )
            times = [point.time_s for point in run.frames]
            outlet = [point.outlet_temperature_k for point in run.frames]
            coefficients = [point.applied_axial_diffusivity_m2_s for point in run.frames]
            results[name] = {"time_s": times, "outlet_k": outlet,
                             "diffusivity_range_m2_s": [min(coefficients), max(coefficients)],
                             "maximum_energy_residual_j": run.largest_absolute_energy_residual_j}
        for row in results.values():
            rise = _front_width(row["time_s"], row["outlet_k"], results["zero"]["outlet_k"])
            assert rise is not None
            row["relative_front_width_s"] = rise
        runs[mesh] = results
    return {
        "reference_flow_kg_s": FLOW, "residence_s": residence_s, "shear_reynolds": shear_reynolds,
        "nondimensional_residence": residence_s * shear_velocity / diameter,
        "published_development_order": 1e5 / shear_reynolds, "initial_taylor_diffusivity_m2_s": coefficient,
        "long_pipe_source": TAYLOR_DEVELOPMENT_SOURCE, "runs": runs,
    }


def _liege_case(name: str) -> tuple[str, dict]:
    rows = read_experiment(name)
    reference = [row.outlet_water_k for row in rows]
    times = [row.time_s for row in rows]
    results = {}
    for model, taylor in (("zero", False), ("taylor", True)):
        run = _solve(rows, 64, 2.0, True, use_taylor_dispersion=taylor, couple_taylor=True, capture_advected_face=True)
        assert run.advected_temperature_k is not None
        results[model] = {
            "last_cell": _scores([pred - ref for pred, ref in zip(run.cell_temperature_k, reference, strict=True)]),
            "advected_face": _scores([pred - ref for pred, ref in zip(run.advected_temperature_k, reference, strict=True)]),
            "advected_face_rise_s": _front_width(times, run.advected_temperature_k, reference),
            "diffusivity_range_m2_s": run.dispersion_range_m2_s,
            "maximum_energy_residual_j": run.maximum_energy_residual_j,
        }
    return name, {"measured_rise_s": _front_width(times, reference, reference), "results": results}


def _markdown(evidence: dict) -> str:
    lines = [
        "# KIT axial water heat dispersion", "",
        ("Each interior water face exchanges specific enthalpy through a symmetric conductance proportional to "
         "the fixed water mass per metre and thermal diffusivity. The exchange is part of the implicit bulk "
         "energy solve. The inlet and outlet have zero dispersive flux."), "",
        ("The closed one metre diffusion test starts from a cosine field, uses 0.02 m²/s diffusivity and "
         "compares finite-volume averages at 0.5 s with the analytic insulated-end solution."), "",
        "| Cells | Time step | Maximum temperature error | Maximum energy residual |",
        "| ---: | ---: | ---: | ---: |",
    ]
    for row in evidence["analytical"]:
        lines.append(
            f"| {row['cells']} | {row['time_step_s']:g} s | {row['max_temperature_error_k']:.5f} K | "
            f"{row['max_energy_residual_j']:.2e} J |",
        )
    kit = evidence["kit"]
    lines.extend([
        "", (f"The KIT 5 K inlet step at 0.12 kg/s compares zero dispersion, a constant "
             f"{kit['initial_taylor_diffusivity_m2_s']:.5f} m²/s and the Taylor tracer scale updated from the bulk state. "
             f"The residence time is {kit['residence_s']:.2f} s. The dimensionless residence is "
             f"{kit['nondimensional_residence']:.1f}, compared with the reported development order of "
             f"{kit['published_development_order']:.0f}. The Taylor run is a short-rig sensitivity case."), "",
        ("The base grid uses 24 nominal axial cells, four radial cells and a 0.125 s maximum step. "
         "The fine grid uses 64 axial cells, eight radial cells and a 0.0625 s maximum step. "
         "Rise times use the 10–90% thresholds of each resolution's zero-dispersion outlet trace."), "",
        "| Resolution | Zero-diffusion rise | Constant-diffusivity rise | Taylor rise |",
        "| --- | ---: | ---: | ---: |",
    ])
    for mesh, row in kit["runs"].items():
        rises = " | ".join(f"{row[name]['relative_front_width_s']:.3f} s" for name in MODELS)
        lines.append(f"| {mesh} | {rises} |")
    lines.extend([
        "", ("The independent Liège comparison uses 64 cells, a maximum 2 s step and all 2,471 measured "
             "outlet temperatures. The same implicit thermal kernel applies Taylor dispersion in the shared "
             "water solve. The added diffusivity uses the original Taylor coefficient with no fit."), "",
        "| Experiment | Advected-face RMSE, zero | Advected-face RMSE, Taylor |",
        "| --- | ---: | ---: |",
    ])
    for name, case in evidence["liege"].items():
        before, after = (case["results"][model]["advected_face"]["rmse_k"] for model in ("zero", "taylor"))
        lines.append(f"| {name} | {before:.3f} K | {after:.3f} K |")
    lines.extend([
        "", ("The KIT model defaults to zero added axial diffusivity. The constant-coefficient setting accepts "
             "independent thermal dispersion measurements. The Taylor scale characterizes the sensitivity of "
             "transient fronts to an asymptotic tracer closure."), "",
        ("[Taylor's tracer study](https://doi.org/10.1098/rspa.1954.0130) · "
         f"[Measured development time]({TAYLOR_DEVELOPMENT_SOURCE}) · "
         "[Liège water tests](https://orbi.uliege.be/handle/2268/222961) · [Recorded metrics](evidence.json)"),
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    evidence = {"analytical": [_closed_diffusion(cells, dt) for cells, dt in ((24, 0.05), (48, 0.0125), (96, 0.003125))],
                "kit": _kit_comparison()}
    with ProcessPoolExecutor(max_workers=2) as pool:
        evidence["liege"] = dict(pool.map(_liege_case, DATA))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(evidence, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (OUTPUT / "summary.md").write_text(_markdown(evidence), encoding="utf-8")
