"""Compare the shared water and wall kernel with Jackson's measured thermal ramp."""

from __future__ import annotations

import argparse
import json
from itertools import pairwise
from math import ceil, log, pi, sqrt
from pathlib import Path
from statistics import mean

from rocket_propulsion.heat_transfer.convection import filonenko_friction_factor
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientStage,
    _first_order_response_step,
    _grid,
    _step_mean,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/reference_data/thermal_experiment/jackson_water_ramp.json"
OUTPUT = ROOT / "verification/jackson_water_ramp"
DIAMETER_M = 0.04834
THICKNESS_M = 0.00129
LENGTH_M = 3.0
PROBE_M = 2.25
POWER_W_M = 1330.0
INLET_K = 292.25
PRESSURE_PA = 101325.0
RAMP_S = 5.0
FLOW_START, FLOW_END = 0.278, 2.22
STEEL_RHO_CP = 7900.0 * 500.0
STEEL_K = 15.0
STEEL_SOURCE = "https://www.outokumpu.com/-/media/files/products/core/outokumpu-core-range-datasheet.pdf#page=10"
TURBULENCE_SOURCE = "https://doi.org/10.1017/S0022112099007016"


def _crossing(times: list[float], levels: list[float], target: float) -> float | None:
    for (t0, a), (t1, b) in pairwise(zip(times, levels, strict=True)):
        if a < target <= b:
            return t0 + (t1 - t0) * (target - a) / (b - a)
    return None


def _metrics(times: list[float], measured: list[float], calculated: list[float]) -> dict:
    errors = [prediction - observation for prediction, observation in zip(calculated, measured, strict=True)]
    cooling = [calculated[0] - prediction for prediction in calculated]
    observed_cooling = [measured[0] - observation for observation in measured]
    return {
        "absolute_rmse_k": sqrt(mean(error**2 for error in errors)),
        "cooling_rmse_k": sqrt(mean((error - errors[0])**2 for error in errors)),
        "cooling_first_5_s_rmse_k": sqrt(mean((error - errors[0])**2 for t, error in zip(times, errors, strict=True) if t <= 5.0)),
        "time_to_one_kelvin_s": _crossing(times, cooling, 1.0),
        "time_to_half_measured_cooling_s": _crossing(times, cooling, observed_cooling[-1] / 2.0),
    }


def verify(cells: int = 40, max_dt: float = 0.125, radial_cells: int = 4, *, include_flow_sensitivity: bool = True) -> dict:
    import numpy as np
    from scipy.linalg import solve_banded

    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    times = [row[0] for row in fixture["observations_s_c"]]
    observations = [273.15 + row[1] for row in fixture["observations_s_c"]]
    isobar = wall_fluid_isobar("water", PRESSURE_PA)
    inlet = isobar.at_temperature(INLET_K)
    radius = DIAMETER_M / 2.0
    outer = radius + THICKNESS_M
    area = pi * radius**2

    def compare(flow_scale: float, named_models: dict) -> dict:
        initial_flow, final_flow = FLOW_START * flow_scale, FLOW_END * flow_scale
        grid = _grid(np, cells, radial_cells, inlet.density_kg_m3,
                     diameter=DIAMETER_M, thickness=THICKNESS_M, span=LENGTH_M, heated_start=0.0,
                     heated_length=LENGTH_M, wall_volumetric_capacity=STEEL_RHO_CP)
        outside = np.zeros_like(grid.dx)
        heat_density = POWER_W_M / (pi * (outer**2 - radius**2))
        wall_heating = heat_density * grid.dx[:, None] * grid.radial_volumes[None, :]
        r = float(grid.radial_centers[-1])
        to_outer_surface = heat_density / STEEL_K * (0.5 * outer**2 * log(outer / r) - (outer**2 - r**2) / 4.0)

        def step(state, flow, dt, film_flow=None):
            stage = KITTransientStage(0.0, INLET_K, flow, (0.0,) * 6)
            return _step_mean(np, solve_banded, grid, isobar, state, stage, dt, outside, outside, INLET_K,
                              conductivity_override=STEEL_K, film_mass_flow_kg_s=film_flow,
                              volumetric_wall_heating_w=wall_heating)

        equilibrium = np.full(len(grid.dx) * grid.order, INLET_K)
        for _ in range(25):
            settled, _, _, _, _, initial_h = step(equilibrium, initial_flow, 60.0)
            initialization_error = float(np.max(np.abs(equilibrium - settled)))
            equilibrium = settled
            if initialization_error < 1e-7:
                break
        else:
            raise RuntimeError("Failed to establish the pre-ramp thermal equilibrium.")

        def outer_wall(state) -> float:
            return float(np.interp(PROBE_M, grid.x, state[grid.wall_nodes[:, -1]])) + to_outer_surface

        def driver(time: float) -> float:
            return initial_flow + (final_flow - initial_flow) * min(max(time, 0.0) / RAMP_S, 1.0)

        speed = initial_flow / (area * inlet.density_kg_m3)
        reynolds = speed * DIAMETER_M / inlet.kinematic_viscosity_m2_s
        friction_speed = speed * sqrt(filonenko_friction_factor(reynolds).value / 8.0)
        radial_time = sqrt(2.0) * radius / friction_speed
        cases = {}
        for name, (model, radial_fraction) in named_models.items():
            state = equilibrium.copy()
            effective_flow = initial_flow
            time_scale = radial_fraction * radial_time
            maximum_residual = advected = energy_in = 0.0
            trace = [outer_wall(state)]
            for start, stop in pairwise(times):
                steps = ceil((stop - start) / max_dt)
                dt = (stop - start) / steps
                for index in range(steps):
                    left = start + index * dt
                    mid = left + 0.5 * dt
                    flow = driver(mid)
                    if model == "relaxation":
                        film_flow = _first_order_response_step(effective_flow, driver(left), flow, dt / 2, time_scale)
                        effective_flow = _first_order_response_step(effective_flow, driver(left), driver(left + dt), dt, time_scale)
                    elif model == "delay":
                        film_flow = driver(mid - time_scale)
                    else:
                        film_flow = flow
                    state, _, _, water, _, enthalpy = step(state, flow, dt, film_flow)
                    advected += dt * water
                    energy_in += dt * POWER_W_M * LENGTH_M
                    wall_storage = float(np.sum(grid.capacity * (state[grid.wall_nodes] - equilibrium[grid.wall_nodes])))
                    water_storage = float(grid.mass @ (enthalpy - initial_h))
                    maximum_residual = max(maximum_residual, abs(energy_in - advected - wall_storage - water_storage))
                trace.append(outer_wall(state))
            cases[name] = {"time_scale_s": time_scale, "trace_wall_k": trace, "maximum_energy_residual_j": maximum_residual,
                           "metrics": _metrics(times, observations, trace)}
        return {"initial_flow_kg_s": initial_flow, "final_flow_kg_s": final_flow,
                "initial_reynolds": reynolds, "core_propagation_scale_s": radial_time,
                "actual_axial_cells": len(grid.dx), "results": cases}

    candidates = {"instantaneous": ("instantaneous", 0.0), "near_wall_relaxation": ("relaxation", 0.25),
                  "near_wall_delay": ("delay", 0.25), "core_relaxation": ("relaxation", 1.0)}
    return {
        "source": fixture["source"], "cells": cells, "radial_cells": radial_cells, "maximum_time_step_s": max_dt,
        "geometry": {"bore_m": DIAMETER_M, "wall_m": THICKNESS_M, "heated_length_m": LENGTH_M, "wall_probe_m": PROBE_M},
        "boundary": {"inlet_k": INLET_K, "assumed_pressure_pa": PRESSURE_PA, "generated_heat_w_m": POWER_W_M,
                     "ramp_s": RAMP_S, "steel_conductivity_w_m_k": STEEL_K, "steel_volumetric_capacity_j_m3_k": STEEL_RHO_CP},
        "seconds": times, "observed_wall_k": observations, "observed_metrics": _metrics(times, observations, observations),
        "nominal": compare(1.0, candidates),
        "flow_scale_sensitivity": [compare(scale, candidates) for scale in (0.9, 1.1)] if include_flow_sensitivity else [],
    }


def _markdown(report: dict) -> str:
    nominal = report["nominal"]
    observed = report["observed_metrics"]
    lines = [
        "# Measured water-pipe flow ramp", "",
        ("Figure 1 supplies 29 digitized outer-wall temperatures at 2.25 m from the start of the 3 m heated test "
         "section. The finite-volume calculation uses an insulated 48.34 mm bore with a 1.29 mm steel wall. Electric "
         "power of 1.33 kW/m is generated throughout the wall. Each calculation starts at its own converged steady state."),
        "",
        ("The printed mass-flow statement gives a common factor of 10³ with kg/s units. The implied velocities and "
         "steady temperature rise are inconsistent with this water test. The interpretation of 0.278 to 2.22 kg/s "
         "uses the printed mantissas directly. These flows are assumptions, with a ±10% diagnostic sensitivity and "
         "no identified calibration tolerance. The stainless grade is represented by a 304 property set at room "
         "temperature. The insulation is treated as adiabatic and the experimental thermocouple response is unavailable."),
        "",
        (f"The digitized wall first cools by 1 K at {observed['time_to_one_kelvin_s']:.2f} s. Thermal advection "
         "always uses the actual imposed flow. The diagnostic delay and relaxation apply to the Reynolds number "
         "entering the convection film only. Their scales are fixed before comparison at 0.25 and 1.0 times the "
         f"initial core turbulence propagation scale of {nominal['core_propagation_scale_s']:.2f} s. The 0.25 "
         "fraction is a sensitivity choice. Neither scale is a measured thermal-film constant."),
        "",
        "| Film closure | Time scale | Absolute RMSE | Cooling RMSE | Cooling RMSE to 5 s | Time to 1 K cooling |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, case in nominal["results"].items():
        metrics = case["metrics"]
        lines.append(f"| {name.replace('_', ' ')} | {case['time_scale_s']:.2f} s | {metrics['absolute_rmse_k']:.3f} K | "
                     f"{metrics['cooling_rmse_k']:.3f} K | {metrics['cooling_first_5_s_rmse_k']:.3f} K | "
                     f"{metrics['time_to_one_kelvin_s']:.2f} s |")
    lines += ["", "Cooling RMSE compares the drop from each trace's initial value.", "",
              "| Flow scale | Instantaneous absolute RMSE | Near-wall relaxation absolute RMSE | Core relaxation absolute RMSE |",
              "| ---: | ---: | ---: | ---: |"]
    for scenario in [*report["flow_scale_sensitivity"][:1], nominal, *report["flow_scale_sensitivity"][1:]]:
        results = scenario["results"]
        values = [results[name]["metrics"]["absolute_rmse_k"]
                  for name in ("instantaneous", "near_wall_relaxation", "core_relaxation")]
        lines.append(f"| {scenario['initial_flow_kg_s'] / FLOW_START:.0%} | " +
                     " | ".join(f"{value:.3f} K" for value in values) + " |")
    if "refinement" in report:
        fine = report["refinement"]
        max_difference = max(
            abs(nominal["results"][name]["metrics"]["absolute_rmse_k"] - case["metrics"]["absolute_rmse_k"])
            for name, case in fine["nominal"]["results"].items()
        )
        lines += ["", (f"Joint refinement to {fine['cells']} nominal axial cells, {fine['radial_cells']} wall cells "
                       f"and {fine['maximum_time_step_s']:g} s changes the nominal absolute RMSE by "
                       f"at most {max_difference:.3f} K across the four closures.")]
    lines += ["", ("The stainless test shows that film dynamics matter during a fast ramp. The larger "
                   "time scale is sensitive to the inferred flow and can increase the absolute error. "
                   "A KIT time constant requires its own synchronized thermal and flow measurements."), "",
              (f"[Wall measurements]({report['source']['url']}#page=4) · [Water turbulence measurements]({TURBULENCE_SOURCE}) "
               f"· [Assumed steel properties]({STEEL_SOURCE})")]
    return "\n".join(lines) + "\n"


def _plot(report: dict, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, (top, bottom) = plt.subplots(2, 1, figsize=(8.2, 6.3), layout="constrained", sharex=True)
    times = report["seconds"]
    measured = report["observed_wall_k"]
    curves = report["nominal"]["results"]
    for name, color in (
        ("instantaneous", "#a6403a"),
        ("near_wall_relaxation", "#526a9e"),
        ("core_relaxation", "#00786d"),
    ):
        prediction = curves[name]["trace_wall_k"]
        tau = curves[name]["time_scale_s"]
        label = "Instantaneous film" if tau == 0.0 else f"{tau:.2f} s relaxation"
        top.plot(times, [value - 273.15 for value in prediction], color=color, label=label)
        bottom.plot(times, [prediction[0] - value for value in prediction], color=color)
    top.scatter(times, [value - 273.15 for value in measured], s=13, color="#20232d", label="Digitized wall measurement", zorder=4)
    bottom.scatter(times, [measured[0] - value for value in measured], s=13, color="#20232d", zorder=4)
    for axis in (top, bottom):
        axis.axvspan(0.0, RAMP_S, color="#d8e2e9", alpha=0.45, linewidth=0.0)
        axis.grid(axis="y", color="#e5e7ed")
        axis.set_axisbelow(True)
        axis.spines[["top", "right"]].set_visible(False)
    top.set(title="Wall temperature during a five-second water-flow ramp", ylabel="Outer wall (°C)")
    top.legend(frameon=False, fontsize=8)
    bottom.set(xlabel="Time from start of ramp (s)", ylabel="Cooling from initial value (K)", xlim=(-0.12, times[-1] + 0.12))
    figure.savefig(path, dpi=160)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells", type=int, default=40)
    parser.add_argument("--radial-cells", type=int, default=4)
    parser.add_argument("--max-dt", type=float, default=0.125)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--refine", action="store_true", help="Repeat the nominal comparison on a finer mesh and time step.")
    parser.add_argument("--plot", action="store_true", help="Write the comparison plot using Matplotlib.")
    args = parser.parse_args()
    report = verify(args.cells, args.max_dt, args.radial_cells)
    if args.refine:
        refined = verify(2 * args.cells, args.max_dt / 2.0, 2 * args.radial_cells, include_flow_sensitivity=False)
        report["refinement"] = {key: refined[key] for key in ("cells", "radial_cells", "maximum_time_step_s", "nominal")}
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (args.output / "summary.md").write_text(_markdown(report), encoding="utf-8")
    if args.plot:
        _plot(report, args.output / "outer-wall.png")


if __name__ == "__main__":
    main()
