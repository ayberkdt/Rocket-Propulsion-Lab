"""Verify the transient KIT solver against refinement and archived steady limits."""

from __future__ import annotations

import json
from pathlib import Path
from statistics import mean

from rocket_propulsion.heat_transfer.kit_water_rig import (
    KITPressureAdapter,
    KITPressureTaps,
    kit_heater_fluxes,
    kit_heater_fluxes_from_power,
    solve_kit_water_rig,
)
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientRun,
    KITTransientStage,
    solve_kit_water_transient,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/reference_data/thermal_experiment"
OUTPUT = ROOT / "verification/kit_water_transient"


def _histories() -> tuple[dict, dict]:
    stages = [KITTransientStage(0.0, 291.0, 0.12, (0.0,) * 6),
              KITTransientStage(2.0, 291.0, 0.12, kit_heater_fluxes("top", 65000)),
              KITTransientStage(16.0, 292.0, 0.16, kit_heater_fluxes("bottom", 65000))]
    runs = {}
    for name, (dt, axial, radial) in {"time_coarse": (0.5, 32, 4), "base": (0.25, 32, 4), "time_fine": (0.125, 32, 4),
                                      "time_finer": (0.0625, 32, 4),
                                      "mesh_coarse": (0.125, 16, 2), "mesh_fine": (0.125, 64, 8)}.items():
        runs[name] = solve_kit_water_transient(stages, duration_s=32, time_step_s=dt, sample_interval_s=1.0,
                                               axial_cells=axial, radial_cells=radial)

    def difference(a: KITTransientRun, b: KITTransientRun) -> dict:
        paired = list(zip(a.frames, b.frames, strict=True))
        return {"maximum_outlet_delta_k": max(abs(x.outlet_temperature_k - y.outlet_temperature_k) for x, y in paired),
                "maximum_pm9_junction_delta_k": max(abs(c - d) for x, y in paired for c, d in zip(
                    x.planes[8].junction_temperature_k, y.planes[8].junction_temperature_k, strict=True,
                ))}

    convergence = {
        "time_0p5_vs_0p25": difference(runs["time_coarse"], runs["base"]),
        "time_0p25_vs_0p125": difference(runs["base"], runs["time_fine"]),
        "time_0p125_vs_0p0625": difference(runs["time_fine"], runs["time_finer"]),
        "mesh_16x2_vs_32x4": difference(runs["mesh_coarse"], runs["time_fine"]),
        "mesh_32x4_vs_64x8": difference(runs["time_fine"], runs["mesh_fine"]),
        "maximum_energy_balance_error_j": max(run.largest_absolute_energy_residual_j for run in runs.values()),
    }
    trace = {name: [{"time_s": frame.time_s, "outlet_temperature_k": frame.outlet_temperature_k,
                     "upper_junction_k": frame.planes[8].junction_temperature_k[3],
                     "lower_junction_k": frame.planes[8].junction_temperature_k[9],
                     "heater_power_w": frame.heater_power_w, "heated_span_pressure_drop_pa": frame.heated_span_pressure_drop_pa,
                     "stored_wall_energy_j": frame.stored_wall_energy_j, "stored_fluid_energy_j": frame.stored_fluid_energy_j,
                     "energy_residual_j": frame.energy_residual_j} for frame in run.frames] for name, run in runs.items()}
    return convergence, trace


def _steady_limits() -> list[dict]:
    full = json.loads((FIXTURES / "kit_water.json").read_text(encoding="utf-8"))["runs"]
    half = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))["runs"]
    grouped = {"all": full, **{layout: [row for row in half if row["layout"] == layout] for layout in ("top", "bottom")}}
    output = []
    for layout, runs in grouped.items():
        for edge in (min, max):
            case = edge(runs, key=lambda row: row["mass_flow_kg_s"])
            inlet = case["inlet_temperature_k"]
            flow = case["mass_flow_kg_s"]
            fluxes = kit_heater_fluxes(layout, case["nominal_flux_w_m2"])
            cold = KITTransientStage(0.0, inlet, flow, (0.0,) * 6)
            hot = KITTransientStage(2.0, inlet, flow, fluxes)
            run = solve_kit_water_transient([cold, hot], duration_s=80, sample_interval_s=10, axial_cells=36, time_step_s=0.5)
            target = solve_kit_water_rig(inlet_temperature_k=inlet, inlet_pressure_pa=150000, mass_flow_kg_s=flow,
                                         heater_fluxes_w_m2=fluxes)
            terminal = run.frames[-1]
            output.append({"layout": layout, "flow_edge": edge.__name__, "source_row": case["row"], "mass_flow_kg_s": flow,
                           "difference_outlet_from_steady_solver_k": terminal.outlet_temperature_k - target.downstream_unheated.outlet.temperature_k,
                           "difference_outlet_from_experiment_k": terminal.outlet_temperature_k - case["outlet_temperature_k"],
                           "difference_pm9_mean_from_experiment_k": mean(terminal.planes[8].inner_temperature_k) - case["inner_wall_mean_k"],
                           "maximum_pm9_difference_from_steady_solver_k": max(abs(a - b.temperature_k) for a, b in zip(
                               terminal.planes[8].inner_temperature_k, target.planes[8].inner_surface, strict=True,
                           )), "maximum_energy_balance_error_j": run.largest_absolute_energy_residual_j})
    return output


def _entrance_grid() -> dict:
    cases = json.loads((FIXTURES / "kit_water.json").read_text(encoding="utf-8"))["runs"]
    case = next(row for row in cases if row["row"] == 10)
    inlet, flow = case["inlet_temperature_k"], case["mass_flow_kg_s"]
    fluxes = kit_heater_fluxes("all", case["calorimetric_flux_w_m2"])
    stage = KITTransientStage(0.0, inlet, flow, fluxes)
    steady = solve_kit_water_rig(inlet_temperature_k=inlet, inlet_pressure_pa=150000.0,
                                 mass_flow_kg_s=flow, heater_fluxes_w_m2=fluxes, harmonics=8)
    steady_wall = [mean(point.temperature_k for point in plane.inner_surface) for plane in steady.planes[:2]]
    results = []
    for cells in (12, 36, 96, 144):
        run = solve_kit_water_transient((stage,), duration_s=44.0, time_step_s=0.5, sample_interval_s=22,
                                        axial_cells=cells, radial_cells=4, harmonics=8)
        final = run.frames[-1]
        wall = [mean(plane.inner_temperature_k) for plane in final.planes[:2]]
        results.append({
            "nominal_axial_cells": cells, "mean_sampled_inner_wall_k": wall,
            "inner_wall_difference_from_steady_k": [a - b for a, b in zip(wall, steady_wall, strict=True)],
            "outlet_temperature_k": final.outlet_temperature_k,
            "maximum_energy_residual_j": run.largest_absolute_energy_residual_j,
        })
    return {"source_row": case["row"], "reference_reynolds": case["reference_reynolds"],
            "steady_mean_sampled_inner_wall_k": steady_wall, "results": results}


def _directional_buoyancy() -> dict:
    rows = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))["runs"]
    keyed = {(row["design_reynolds"], row["nominal_inlet_c"], row["nominal_flux_w_m2"], row["layout"]): row for row in rows}
    keys = {key[:3] for key in keyed if (*key[:3], "top") in keyed and (*key[:3], "bottom") in keyed}
    key = max(sorted(keys), key=lambda k: max(keyed[(*k, "top")]["wall_theta"]) / max(keyed[(*k, "bottom")]["wall_theta"]))
    pair = {layout: keyed[(*key, layout)] for layout in ("top", "bottom")}
    observed = max(pair["top"]["wall_theta"]) / max(pair["bottom"]["wall_theta"])

    def peak(values: tuple[float, ...], bulk: float) -> float:
        return (max(values) - bulk) / (mean(values) - bulk)

    stage_by_layout = {
        layout: KITTransientStage(0.0, row["inlet_temperature_k"], row["mass_flow_kg_s"],
                                  kit_heater_fluxes(layout, row["nominal_flux_w_m2"]))
        for layout, row in pair.items()
    }
    runs = {}
    for name, (dt, cells, radial, model) in {
        "calibrated": (0.5, 16, 4, "kit_calibrated"),
        "directional": (0.5, 16, 4, "kit_buoyancy"),
        "directional_refined": (0.25, 32, 6, "kit_buoyancy"),
    }.items():
        results = {layout: solve_kit_water_transient([stage], duration_s=80, time_step_s=dt, sample_interval_s=0.5,
                                                    axial_cells=cells, radial_cells=radial, harmonics=18,
                                                    angular_mixing_model=model)
                   for layout, stage in stage_by_layout.items()}
        top = results["top"].frames[-1].planes[8]
        bottom = results["bottom"].frames[-1].planes[8]
        trace = [{"time_s": frame.time_s, "screen": frame.planes[8].buoyancy_rayleigh_to_threshold_ratio,
                  "mixing_ratio": frame.planes[8].angular_fluid_mixing_ratio,
                  "peak_pm9_temperature_k": max(frame.planes[8].inner_temperature_k)} for frame in results["bottom"].frames]
        runs[name] = {"peak_ratio": peak(top.inner_temperature_k, top.bulk_temperature_k)
                      / peak(bottom.inner_temperature_k, bottom.bulk_temperature_k),
                      "maximum_energy_balance_error_j": max(r.largest_absolute_energy_residual_j for r in results.values()),
                      "first_sampled_supercritical_time_s": next((x["time_s"] for x in trace if x["screen"] is not None and x["screen"] > 1), None),
                      "bottom_heat_up_trace": trace}
    steady_results = {
        layout: solve_kit_water_rig(inlet_temperature_k=stage.inlet_temperature_k, inlet_pressure_pa=150000,
                                    mass_flow_kg_s=stage.mass_flow_kg_s, heater_fluxes_w_m2=stage.heater_fluxes_w_m2,
                                    angular_mixing_model="kit_buoyancy").planes[8]
        for layout, stage in stage_by_layout.items()
    }
    steady_peaks = {layout: peak(tuple(value.temperature_k for value in pm9.inner_surface), pm9.fluid.bulk.temperature_k)
                    for layout, pm9 in steady_results.items()}
    return {"source_rows": {layout: row["row"] for layout, row in pair.items()}, "published_peak_ratio": observed,
            "directional_steady_peak_ratio": steady_peaks["top"] / steady_peaks["bottom"], "runs": runs}


def _flow_ramp() -> dict:
    stages = [KITTransientStage(t, 291.0, flow, kit_heater_fluxes("all", 52000.0))
              for t, flow in ((0.0, 0.12), (2.0, 0.22), (4.0, 0.12))]
    adapter = KITPressureAdapter(0.022, 0.12)
    results = {}
    for scheme in ("implicit_upwind", "limited_remap"):
        run = solve_kit_water_transient(
            stages, duration_s=5.0, time_step_s=0.25, axial_cells=16,
            pressure_taps=KITPressureTaps(adapter, adapter), advection_scheme=scheme, mass_flow_interpolation="linear",
        )
        trace = []
        for frame in run.frames:
            assert frame.flow_inertia is not None and frame.pressure_taps is not None
            transient = frame.flow_inertia
            assert transient.raw_taps_pa is not None
            steady = frame.pressure_taps.predicted_raw_differential_pa
            trace.append({
                "time_s": frame.time_s, "mass_flow_kg_s": transient.mass_flow_kg_s,
                "mass_flow_derivative_kg_s2": transient.mass_flow_derivative_kg_s2,
                "raw_quasi_steady_pa": steady, "raw_inertia_pa": transient.raw_taps_pa,
                "raw_with_inertia_pa": steady + transient.raw_taps_pa, "energy_residual_j": frame.energy_residual_j,
            })
        results[scheme] = {"trace": trace, "largest_energy_residual_j": run.largest_absolute_energy_residual_j}
    return results


def _unequal_sector_steady_limit() -> dict:
    powers = (1080, 1000, 920, 0, 0, 0)
    fluxes = kit_heater_fluxes_from_power(powers)
    inlet, pressure, flow = 291.0, 150000.0, 0.20
    options = {"angular_mixing_model": "specified_ratio", "angular_fluid_mixing_ratio": 0.38}
    steady = solve_kit_water_rig(inlet_temperature_k=inlet, inlet_pressure_pa=pressure, mass_flow_kg_s=flow,
                                 heater_fluxes_w_m2=fluxes, cells=48, harmonics=18, **options)
    stage = KITTransientStage(0.0, inlet, flow, fluxes)
    results = []
    for axial in (24, 48):
        run = solve_kit_water_transient(
            (stage,), duration_s=240, inlet_pressure_pa=pressure, time_step_s=1.5, sample_interval_s=120,
            axial_cells=axial, radial_cells=6, harmonics=18, **options,
        )
        terminal = run.frames[-1]
        profile_difference = max(abs(a - b.temperature_k) for a, b in zip(
            terminal.planes[8].inner_temperature_k, steady.planes[8].inner_surface, strict=True,
        ))
        results.append({
            "axial_cells": axial,
            "outlet_difference_k": terminal.outlet_temperature_k - steady.downstream_unheated.outlet.temperature_k,
            "maximum_pm9_difference_k": profile_difference,
            "maximum_energy_residual_j": run.largest_absolute_energy_residual_j,
        })
    stations = {reading.angle_deg: reading.temperature_k for reading in steady.planes[8].inner_surface}
    return {"sector_powers_w": powers, **options, "steady_pm9_30_minus_150_deg_k": stations[30] - stations[150],
            "results": results}


def main() -> None:
    convergence, traces = _histories()
    limits = _steady_limits()
    directional = _directional_buoyancy()
    unequal = _unequal_sector_steady_limit()
    report = {"numerical_convergence": convergence, "trace": traces, "late_time_cases": limits,
              "entrance_grid": _entrance_grid(), "directional_buoyancy": directional,
              "flow_ramp": _flow_ramp(), "unequal_sector_steady_limit": unequal}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    lines = ["# KIT water transient verification", "",
             ("The numerical test starts from an unheated isothermal tube, turns on upper-half heating at 2 s, "
              "then switches heating direction and changes inlet flow and temperature at 16 s. The temperature "
              "deltas compare predictions at identical timestamps."), "",
             "| Refinement | Maximum outlet delta | Maximum PM9 junction delta |", "| --- | ---: | ---: |"]
    for key, error in convergence.items():
        if isinstance(error, dict):
            lines.append(f"| {key.replace('_', ' ')} | {error['maximum_outlet_delta_k']:.4f} K | "
                         f"{error['maximum_pm9_junction_delta_k']:.4f} K |")
    lines += ["", f"The largest energy discrepancy over all transient integration steps was {convergence['maximum_energy_balance_error_j']:.3g} J.", "",
              ("A separate comparison starts six published low/high-flow cases cold and holds their steady operating "
               "boundary for 78 s. References from the workbook describe equilibrated conditions."), "",
              "| Layout | Flow edge | Outlet delta to steady solver | Outlet error to KIT | PM9 mean error to KIT |",
              "| --- | --- | ---: | ---: | ---: |"]
    for case in limits:
        lines.append(f"| {case['layout']} | {case['flow_edge']} | "
                     f"{case['difference_outlet_from_steady_solver_k']:+.4f} K | "
                     f"{case['difference_outlet_from_experiment_k']:+.3f} K | {case['difference_pm9_mean_from_experiment_k']:+.3f} K |")
    lines += ["", "## Axial resolution at the heating entrance", "",
              ("For uniform water run 10, both models use the archived inlet temperature and flow and apply the "
               "reported calorimetric flux uniformly as the comparison boundary. The transient wall predictions "
               "at the first two sensor planes are averaged over the same sampled angles as "
               "the steady baseline. The axial cell count is nominal. The entry region is resolved in cells no wider than "
               "one bore diameter when the nominal mesh would be coarser. The finite volumes integrate the local "
               "Gnielinski multiplier across their full length."),
              "",
              "| Nominal axial cells | PM1 inner wall | PM2 inner wall | PM1 delta to steady | PM2 delta to steady | Maximum energy residual |",
              "| ---: | ---: | ---: | ---: | ---: | ---: |"]
    for row in report["entrance_grid"]["results"]:
        pm1, pm2 = row["mean_sampled_inner_wall_k"]
        delta1, delta2 = row["inner_wall_difference_from_steady_k"]
        lines.append(f"| {row['nominal_axial_cells']} | {pm1:.4f} K | {pm2:.4f} K | "
                     f"{delta1:+.4f} K | {delta2:+.4f} K | {row['maximum_energy_residual_j']:.3g} J |")
    lines += ["", ("This is a model-to-model comparison. The published axial "
                    "Nusselt reference retains the entrance discrepancy in the steady closure."), "",
              "[Axial experiment comparison](../kit_water_axial_nusselt/summary.md)"]
    lines += ["", "## Directional buoyancy", "",
              ("The strongest observed top-to-bottom PM9 normalized peak ratio identifies the archived pair "
               f"(top row {directional['source_rows']['top']}, bottom row {directional['source_rows']['bottom']}). "
               f"The observed ratio is {directional['published_peak_ratio']:.3f}. The independent steady solver "
               f"gives {directional['directional_steady_peak_ratio']:.3f} with directional mixing."), "",
              "| Transient run | Ratio at 80 s | First sampled supercritical time at PM9 | Maximum energy residual |",
              "| --- | ---: | ---: | ---: |"]
    for name, run in directional["runs"].items():
        onset = run["first_sampled_supercritical_time_s"]
        onset_text = "—" if onset is None else f"{onset:g} s"
        lines.append(f"| {name.replace('_', ' ')} | {run['peak_ratio']:.3f} | {onset_text} | {run['maximum_energy_balance_error_j']:.3g} J |")
    lines += ["", ("Each case starts at its measured inlet temperature. The source data constrain the final steady "
                   "comparison. The heat-up time and the calculated onset require synchronized apparatus histories."), "",
              "## Prescribed mass flow ramp", "",
              ("In this synthetic case flow rises from 0.12 to 0.22 kg/s in 2 s, falls back over the next 2 s "
               "and then holds. Two straight pressure adapters each have a 22 mm bore and a 120 mm span. "
               "These geometry values define the verification case."), "",
              "| Advection scheme | Time | Flow | Raw quasi-steady pressure | Inertial contribution | Raw total |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name, scenario in report["flow_ramp"].items():
        for frame in scenario["trace"]:
            if frame["time_s"] in (1.0, 3.0, 5.0):
                lines.append(f"| {name.replace('_', ' ')} | {frame['time_s']:g} s | {frame['mass_flow_kg_s']:.3f} kg/s | "
                             f"{frame['raw_quasi_steady_pa']:.1f} Pa | {frame['raw_inertia_pa']:+.1f} Pa | "
                             f"{frame['raw_with_inertia_pa']:.1f} Pa |")
    lines += ["",
              "## Unequal sector power with a supplied mixing ratio", "",
              ("The synthetic case assigns 1080, 1000 and 920 W to the upper three sectors with a fixed "
               "mixing coefficient of 0.38. It compares the nickel-side transient at 240 s with the coupled "
               "steady solver under the same inputs. The steady PM9 temperatures at 30° and 150° differ "
               f"by {unequal['steady_pm9_30_minus_150_deg_k']:.3f} K."), "",
              "| Axial cells | Outlet delta | Maximum PM9 temperature delta | Maximum energy residual |",
              "| ---: | ---: | ---: | ---: |"]
    for row in unequal["results"]:
        lines.append(f"| {row['axial_cells']} | {row['outlet_difference_k']:+.6f} K | "
                     f"{row['maximum_pm9_difference_k']:.4f} K | {row['maximum_energy_residual_j']:.3g} J |")
    lines += ["",
              "[Evidence](evidence.json) · [KIT steady archive](https://doi.org/10.35097/1421)"]
    (OUTPUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Verified transient refinement and {len(limits)} late-time KIT comparisons.")


if __name__ == "__main__":
    main()
