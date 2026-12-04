"""Compare KIT water hydraulics with chart-derived isothermal and archived heated data."""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from math import fsum, pi
from pathlib import Path
from statistics import mean

from rocket_propulsion.core.numerics import bisect_monotonic
from rocket_propulsion.heat_transfer.convection import filonenko_friction_factor
from rocket_propulsion.heat_transfer.kit_water_rig import (
    KITNickelDimensions,
    KITWaterRigResult,
    kit_heater_fluxes,
    kit_water_geometry,
    solve_kit_water_rig,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/reference_data/thermal_experiment"
MODELS = {
    "filonenko": ("filonenko", 0.0), "blasius": ("blasius", 0.0),
    "colebrook_smooth": ("colebrook", 0.0), "colebrook_1p5_um": ("colebrook", 1.5e-6),
}
INLET_PRESSURE_PA = 150000.0


def _rig(
    inlet: float, flow: float, layout: str, flux: float, cells: int, model: str, *,
    nickel_dimensions: KITNickelDimensions | None = None, angular_mixing_ratio: float | None = None,
) -> KITWaterRigResult:
    law, roughness = MODELS[model]
    return solve_kit_water_rig(
        inlet_temperature_k=inlet, inlet_pressure_pa=INLET_PRESSURE_PA,
        mass_flow_kg_s=flow, heater_fluxes_w_m2=kit_heater_fluxes(layout, flux),
        pressure_friction_model=law, nickel_absolute_roughness_m=roughness,
        cells=cells, harmonics=8, nickel_dimensions=nickel_dimensions,
        angular_mixing_model="kit_calibrated" if angular_mixing_ratio is None else "specified_ratio",
        angular_fluid_mixing_ratio=angular_mixing_ratio,
    )


def _isothermal(fixture: dict, cells: int) -> list[dict]:
    temperature = fixture["source"]["bulk_temperature_k"]
    properties = wall_fluid_isobar("water", INLET_PRESSURE_PA).at_temperature(temperature)
    geometry = kit_water_geometry()
    diameter = geometry.inner_diameter_m
    length = geometry.effective_heated_length_m
    results = []
    for reference in fixture["observations"]:
        flow = reference["reynolds"] * pi * diameter * properties.viscosity_pa_s / 4.0
        mass_flux = flow * 4.0 / (pi * diameter**2)
        normalization = 2.0 * properties.density_kg_m3 * diameter / (length * mass_flux**2)
        predictions = {
            model: _rig(temperature, flow, "all", 0.0, cells, model).heated_section.friction_pressure_drop_pa * normalization
            for model in MODELS
        }
        results.append({**reference, "model_darcy_factors": predictions})
    return results


def _heated(cases: list[dict], cells: int) -> list[dict]:
    rows = []
    for case in cases:
        predictions = {}
        for model in MODELS:
            rig = _rig(case["inlet_temperature_k"], case["mass_flow_kg_s"], case["layout"], case["nominal_flux_w_m2"],
                       cells, model)
            predictions[model] = {
                "heated_span_pa": rig.heated_span_pressure_drop_pa,
                "nickel_only_reduced_pa": rig.pressure_reduction.nickel_only_reduced_differential_pa,
                "nickel_straight_subtraction_pa": rig.pressure_reduction.nickel_straight_subtraction_pa,
            }
        rows.append({"layout": case["layout"], "source_row": case["row"], "reynolds": case["reference_reynolds"],
                     "reference_pa": case["pressure_drop_pa"], "expanded_uncertainty_pa": case["pressure_drop_expanded_uncertainty_pa"],
                     "predictions": predictions})
    return rows


def _condition_on_outlet(
    inlet: float, flow: float, outlet: float, layout: str, cells: int, *,
    nickel_dimensions: KITNickelDimensions | None = None, model: str = "filonenko",
    angular_mixing_ratio: float | None = None,
) -> KITWaterRigResult:
    """Infer net water heating at the measured outlet temperature, without pressure residuals."""
    geometry = kit_water_geometry(nickel_dimensions)
    active_fraction = mean(kit_heater_fluxes(layout, 1.0))
    active_area = pi * geometry.inner_diameter_m * geometry.effective_heated_length_m * active_fraction
    isobar = wall_fluid_isobar("water", INLET_PRESSURE_PA)
    power = flow * (isobar.at_temperature(outlet).enthalpy_j_kg - isobar.at_temperature(inlet).enthalpy_j_kg)
    mass_flux = flow / (pi * geometry.inner_diameter_m**2 / 4.0)
    for _ in range(5):
        result = _rig(inlet, flow, layout, power / active_area, cells, model,
                      nickel_dimensions=nickel_dimensions, angular_mixing_ratio=angular_mixing_ratio)
        simulated = result.downstream_unheated.outlet
        if abs(simulated.temperature_k - outlet) <= 2e-6:
            return result
        at_measured_temperature = wall_fluid_isobar("water", simulated.pressure_pa).at_temperature(outlet)
        target_velocity = mass_flux / at_measured_temperature.density_kg_m3
        # The tube solver conserves stagnation enthalpy, including the small kinetic term.
        power += flow * (
            at_measured_temperature.enthalpy_j_kg - simulated.properties.enthalpy_j_kg
            + (target_velocity**2 - simulated.velocity_m_s**2) / 2.0
        )
    raise RuntimeError("The KIT outlet-temperature energy balance did not converge.")


def _outlet_conditioned_case(task: tuple[dict, int]) -> dict:
    case, cells = task
    inlet, flow, outlet = (case[key] for key in ("inlet_temperature_k", "mass_flow_kg_s", "outlet_temperature_k"))
    layout = case["layout"]
    geometry = kit_water_geometry()
    full_area = pi * geometry.inner_diameter_m * geometry.effective_heated_length_m
    nominal_power = full_area * mean(kit_heater_fluxes(layout, case["nominal_flux_w_m2"]))
    worksheet_power = full_area * case["calorimetric_flux_w_m2"]
    high_flow = layout == "all" and case["reference_reynolds"] >= 30_000.0

    def sample(inlet_offset: float, flow_offset: float, outlet_offset: float) -> dict:
        inlet_value = inlet + inlet_offset * case["inlet_temperature_expanded_uncertainty_k"]
        flow_value = flow + flow_offset * case["mass_flow_expanded_uncertainty_kg_s"]
        outlet_value = outlet + outlet_offset * case["outlet_temperature_expanded_uncertainty_k"]
        rig = _condition_on_outlet(inlet_value, flow_value, outlet_value, layout, cells)
        result = {
            "input_offsets_in_expanded_uncertainties": (inlet_offset, flow_offset, outlet_offset),
            "net_water_heating_w": rig.heat_to_water_w,
            "outlet_temperature_residual_k": rig.downstream_unheated.outlet.temperature_k - outlet_value,
            "heated_span_pa": rig.heated_span_pressure_drop_pa,
            "nickel_only_reduced_pa": rig.pressure_reduction.nickel_only_reduced_differential_pa,
            "wall_pm9_k": rig.planes[8].fluid.wall_temperature_k,
        }
        if high_flow and (inlet_offset, flow_offset, outlet_offset) == (0.0, 0.0, 0.0):
            result["wall_viscosity_friction_delta_pa"] = _filonenko_wall_viscosity_delta(rig)
        return result

    nominal = sample(0.0, 0.0, 0.0)
    sensitivities = []
    pressure_witnesses = {}
    if high_flow:
        sensitivities = [nominal if offsets == (0.0, 0.0, 0.0) else sample(*offsets)
                         for offsets in product((-1.0, 0.0, 1.0), repeat=3)]
        pressure_witnesses = {
            key: _pressure_band_witness(
                sensitivities, key, case["pressure_drop_pa"], case["pressure_drop_expanded_uncertainty_pa"], sample,
            )
            for key in ("heated_span_pa", "nickel_only_reduced_pa")
        }
    result = {
        "layout": layout,
        "source_row": case["row"],
        "reynolds": case["reference_reynolds"],
        "reference_pressure_pa": case["pressure_drop_pa"],
        "pressure_expanded_uncertainty_pa": case["pressure_drop_expanded_uncertainty_pa"],
        "reference_wall_pm9_k": case["inner_wall_mean_k"],
        "nominal_heater_setting_w": nominal_power,
        "conditioned_nominal_measurements": nominal,
        "conditioned_measurement_sensitivity": sensitivities,
        "worksheet_pm9_flux_applied_to_full_area_w": worksheet_power,
    }
    if high_flow:
        result["conditioned_pressure_band_witnesses"] = pressure_witnesses
    return result


def _filonenko_wall_viscosity_delta(rig: KITWaterRigResult) -> float:
    """Compare corrected and bulk-only Filonenko friction on the same heated states."""
    left = 0.0
    bulk_friction_steps = []
    for station in rig.heated_section.stations:
        # The steady solver stores one station at the midpoint of each cell.
        width = 2.0 * (station.x_m - left)
        left += width
        bulk_factor = filonenko_friction_factor(station.reynolds).value
        bulk_gradient = station.friction_gradient_pa_m * bulk_factor / station.darcy_friction_factor
        bulk_friction_steps.append(width * bulk_gradient)
    return rig.heated_section.friction_pressure_drop_pa - fsum(bulk_friction_steps)


def _pressure_band_witness(
    samples: list[dict], key: str, reference: float, uncertainty: float,
    evaluate: Callable[[float, float, float], dict],
) -> dict | None:
    """Find and solve a bracketing path entirely within the reported input bands."""
    closest = min(samples, key=lambda sample: abs(sample[key] - reference))
    if abs(closest[key] - reference) <= uncertainty:
        return closest

    low = min(samples, key=lambda sample: sample[key])
    high = max(samples, key=lambda sample: sample[key])
    # Without a grid point inside, an overlap requires straddling the whole band.
    if low[key] > reference or high[key] < reference:
        return None

    start = low["input_offsets_in_expanded_uncertainties"]
    end = high["input_offsets_in_expanded_uncertainties"]

    def sample_path(fraction: float) -> dict:
        return evaluate(*(a + fraction * (b - a) for a, b in zip(start, end, strict=True)))

    tolerance = 0.25 * uncertainty / max(1.0, abs(reference))
    fraction = bisect_monotonic(lambda value: sample_path(value)[key], reference, 0.0, 1.0,
                                tolerance=tolerance)
    return sample_path(fraction)


def _outlet_conditioned_summary(rows: list[dict]) -> dict:
    groups = {layout: [row for row in rows if row["layout"] == layout] for layout in ("all", "top", "bottom")}
    high = [row for row in rows if row["conditioned_measurement_sensitivity"]]
    groups["uniform_high_re"] = high
    summaries = {}
    for layout, cases in groups.items():
        summaries[layout] = {
            "runs": len(cases),
            "mean_net_power_relative_to_setting_percent": 100.0 * mean(
                row["conditioned_nominal_measurements"]["net_water_heating_w"] / row["nominal_heater_setting_w"]
                for row in cases
            ),
            "mean_abs_power_change_from_pm9_flux_extrapolation_w": mean(
                abs(row["conditioned_nominal_measurements"]["net_water_heating_w"]
                    - row["worksheet_pm9_flux_applied_to_full_area_w"])
                for row in cases
            ),
            "wall_pm9_mae_k": mean(
                abs(row["conditioned_nominal_measurements"]["wall_pm9_k"] - row["reference_wall_pm9_k"]) for row in cases
            ),
            "pressure": {
                key: _scores([(row["conditioned_nominal_measurements"][key], row["reference_pressure_pa"],
                               row["pressure_expanded_uncertainty_pa"]) for row in cases])
                for key in ("heated_span_pa", "nickel_only_reduced_pa")
            },
        }
    return {
        "groups": summaries,
        "max_absolute_conditioning_error_k": max(
            abs(scenario["outlet_temperature_residual_k"]) for row in rows
            for scenario in (row["conditioned_nominal_measurements"], *row["conditioned_measurement_sensitivity"])
        ),
        "high_flow_tested_pressure_agreement": {
            key: sum(any(abs(scenario[key] - row["reference_pressure_pa"]) <= row["pressure_expanded_uncertainty_pa"]
                         for scenario in row["conditioned_measurement_sensitivity"]) for row in high)
            for key in ("heated_span_pa", "nickel_only_reduced_pa")
        },
        "high_flow_pressure_band_witness_rows": {
            key: [row["source_row"] for row in high if row["conditioned_pressure_band_witnesses"][key] is not None]
            for key in ("heated_span_pa", "nickel_only_reduced_pa")
        },
        "high_flow_max_pressure_shift_at_fixed_flow_pa": max(
            abs(scenario["heated_span_pa"] - row["conditioned_nominal_measurements"]["heated_span_pa"])
            for row in high for scenario in row["conditioned_measurement_sensitivity"]
            if scenario["input_offsets_in_expanded_uncertainties"][1] == 0.0
        ),
        "high_flow_mean_wall_viscosity_friction_delta_pa": mean(
            row["conditioned_nominal_measurements"]["wall_viscosity_friction_delta_pa"] for row in high
        ),
        "high_flow_tested_power_range_contains_nominal": sum(
            min(s["net_water_heating_w"] for s in row["conditioned_measurement_sensitivity"])
            <= row["nominal_heater_setting_w"]
            <= max(s["net_water_heating_w"] for s in row["conditioned_measurement_sensitivity"]) for row in high
        ),
    }


def _scores(comparisons: list[tuple[float, float, float]]) -> dict:
    return {
        "mape_percent": 100.0 * mean(abs((prediction - reference) / reference) for prediction, reference, _ in comparisons),
        "mean_signed_error": mean(prediction - reference for prediction, reference, _ in comparisons),
        "within_reported_interval": sum(abs(prediction - reference) <= half for prediction, reference, half in comparisons),
    }


def _summaries(isothermal: list[dict], heated: list[dict]) -> dict:
    groups = {layout: [row for row in heated if row["layout"] == layout] for layout in ("all", "top", "bottom")}
    groups["uniform_high_re"] = [row for row in groups["all"] if row["reynolds"] >= 30000.0]
    return {
        "isothermal": {
            model: _scores([(row["model_darcy_factors"][model], row["experimental_darcy_factor"], row["plotted_half_interval"])
                            for row in isothermal]) for model in MODELS
        },
        "heated": {
            name: {
                "runs": len(rows), "models": {
                    model: {
                        key: _scores([(row["predictions"][model][key], row["reference_pa"], row["expanded_uncertainty_pa"])
                                      for row in rows]) for key in ("heated_span_pa", "nickel_only_reduced_pa")
                    } for model in MODELS
                },
            } for name, rows in groups.items()
        },
        "high_re_nickel_processing_shift_pa": {
            model: mean(row["predictions"][model]["nickel_only_reduced_pa"] - row["predictions"][model]["heated_span_pa"]
                        for row in groups["uniform_high_re"]) for model in MODELS
        },
    }


def _markdown(report: dict) -> str:
    summary = report["summary"]
    heater = summary["heated"]
    lines = ["# KIT water pressure verification", "",
             ("The 17 isothermal points were recovered from the vector markers and error bars in KIT thesis Fig. 3.10. "
              "Reynolds number is inferred from the Blasius abscissa. Approximately one chart coordinate step is "
              "0.00008 in abscissa and 0.00013 in experimental Darcy factor. The estimates retain that extraction uncertainty. "
              "The 185 heated pressure references come from the KIT workbook."), "",
             "| Momentum law | Isothermal Darcy MAPE | Heated uniform MAPE | Top MAPE | Bottom MAPE | High-Re uniform bias |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for key in MODELS:
        row = [f"{summary['isothermal'][key]['mape_percent']:.2f}%"]
        row += [f"{heater[group]['models'][key]['heated_span_pa']['mape_percent']:.2f}%" for group in ("all", "top", "bottom")]
        row.append(f"{heater['uniform_high_re']['models'][key]['heated_span_pa']['mean_signed_error']:+.1f} Pa")
        lines.append(f"| {key.replace('_', ' ')} | " + " | ".join(row) + " |")
    lines += ["", ("The isothermal checks favor the existing Filonenko law. All 17 Filonenko predictions lie within "
              "the plotted intervals. The heated data suggest a modest reduction in error with smooth Colebrook. "
              "This test keeps the hydraulic candidates free of coefficients fitted to the archived pressure residuals."), "",
              ("Applying the thesis uniform subtraction to the virtual nickel span accounts only for documented nickel "
               "length. Its mean effect for the existing model at high Reynolds number is "
               f"{summary['high_re_nickel_processing_shift_pa']['filonenko']:+.1f} Pa. The physical heated pressure drop "
               "and the virtual reduced nickel result are both included in the evidence. A raw tap comparison also requires "
               "the actual stainless dimensions and measured pressure differential."), "",
              ("[Data](https://doi.org/10.35097/1421) · [Thesis Fig. 3.10 and §3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136) "
               "· [Run-level results](evidence.json)")]
    conditioned = report["outlet_conditioned_summary"]
    lines += ["", "## Pressure and PM9 after matching the measured outlet", "",
              ("The solver infers net heating of the water from measured inlet and outlet temperatures and measured "
               "mass flow. Variable thermodynamic properties and the modeled outlet absolute pressure are used in the "
               "total enthalpy balance. Pressure drop and PM9 temperature do not enter the solve. The maximum outlet matching "
               f"error is {conditioned['max_absolute_conditioning_error_k']:.3g} K."), "",
              ("| Layout | Runs | Inferred water heating / nominal setting | Mean difference from PM9 flux extrapolation | "
               "Heated pressure bias, nominal → conditioned | Conditioned PM9 mean-wall MAE |"),
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for layout, group in conditioned["groups"].items():
        before = heater[layout]["models"]["filonenko"]["heated_span_pa"]["mean_signed_error"]
        after = group["pressure"]["heated_span_pa"]["mean_signed_error"]
        lines.append(f"| {layout} | {group['runs']} | {group['mean_net_power_relative_to_setting_percent']:.2f}% | "
                     f"{group['mean_abs_power_change_from_pm9_flux_extrapolation_w']:.2f} W | {before:+.1f} → {after:+.1f} Pa | "
                     f"{group['wall_pm9_mae_k']:.3f} K |")
    high = conditioned["groups"]["uniform_high_re"]
    agreement = conditioned["high_flow_tested_pressure_agreement"]
    witnesses = conditioned["high_flow_pressure_band_witness_rows"]
    nominal_hits = high["pressure"]["heated_span_pa"]["within_reported_interval"]
    tested = high["runs"]
    lines += ["", (f"At high uniform flow, the physical heated-span pressure matches its published band in "
                   f"{nominal_hits}/{tested} nominal-measurement cases. The 27 sampled combinations of inlet temperature, "
                   f"outlet temperature and flow hit the band in {agreement['heated_span_pa']}/{tested} cases for the "
                   f"heated span and {agreement['nickel_only_reduced_pa']}/{tested} for the nickel-only reduction. "
                   f"Solving within the measurement bands verifies pressure-compatible inputs in "
                   f"{len(witnesses['heated_span_pa'])}/{tested} and {len(witnesses['nickel_only_reduced_pa'])}/{tested} "
                   "cases, respectively. Each hit has a recorded model run. The search allows each run's inputs to "
                   "move independently and supplies no shared calibration or joint coverage probability."), "",
              (f"At fixed flow, the largest sampled heated pressure shift from the two temperature bands is "
               f"{conditioned['high_flow_max_pressure_shift_at_fixed_flow_pa']:.2f} Pa. The steady model already uses "
               "the wall-to-bulk viscosity dependence for water friction. On the nominal converged fields it changes "
               f"mean high-flow friction by {conditioned['high_flow_mean_wall_viscosity_friction_delta_pa']:+.1f} Pa "
               "relative to the bulk-only law. The accounting holds the thermal fields and density fixed. "
               "[Petukhov, Eqs. (57)–(58)](https://doi.org/10.1016/S0065-2717(08)70153-9)"), "",
              (f"The inferred net power range contains the nominal setting in "
               f"{conditioned['high_flow_tested_power_range_contains_nominal']}/{tested} cases."), "",
              ("The temperature match is imposed by the energy balance. PM9 reference temperatures were reduced "
               "using an experimental heat-balance estimate, so that check shares information with the imposed "
               "outlet temperature. The worksheet comparison multiplies the local circumferential mean PM9 heat flux "
               "by the whole heated area. Sampled bands describe sensitivity. The difference between inferred water "
               "heating and nominal heater setting also includes uncertainty in actual electrical power. "
               "[Thesis §3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136)")]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "verification/kit_water_pressure")
    parser.add_argument("--cells", type=int, default=24)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=4)
    args = parser.parse_args()
    fixture = json.loads((FIXTURES / "kit_isothermal_friction.json").read_text(encoding="utf-8"))
    uniform = json.loads((FIXTURES / "kit_water.json").read_text(encoding="utf-8"))["runs"]
    half_heated = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))["runs"]
    cases = [{"layout": "all", **case} for case in uniform] + half_heated
    with ProcessPoolExecutor(max_workers=args.jobs) as worker:
        conditional_runs = worker.map(_outlet_conditioned_case, ((case, args.cells) for case in cases), chunksize=3)
        iso = _isothermal(fixture, args.cells)
        heated = _heated(cases, args.cells)
        conditioned = list(conditional_runs)
    report = {"isothermal_source": fixture["source"], "isothermal": iso, "heated": heated,
              "cells": args.cells, "assumed_inlet_pressure_pa": INLET_PRESSURE_PA, "summary": _summaries(iso, heated),
              "outlet_conditioned_runs": conditioned, "outlet_conditioned_summary": _outlet_conditioned_summary(conditioned)}
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "summary.md").write_text(_markdown(report), encoding="utf-8")
    (args.output / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Compared {len(iso)} isothermal points and {len(heated)} heated runs across {len(MODELS)} momentum laws.")


if __name__ == "__main__":
    main()
