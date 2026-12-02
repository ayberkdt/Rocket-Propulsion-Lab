"""Verify KIT outlet-constrained heat input on the published water workbook."""

from __future__ import annotations

import json
from itertools import product
from statistics import mean, median

from rocket_propulsion.heat_transfer.kit_water_rig import kit_heater_fluxes, solve_kit_water_rig
from scripts.kit_water_pressure_vv import FIXTURES, INLET_PRESSURE_PA, ROOT
from scripts.kit_water_unheated_exterior_vv import _reference_pm9, _wall_metrics

OUTPUT = ROOT / "verification/kit_water_outlet_calorimetry"
MEASURED_INPUTS = ("inlet_temperature_k", "outlet_temperature_k", "mass_flow_kg_s")
EXPANDED_BANDS = ("inlet_temperature_expanded_uncertainty_k", "outlet_temperature_expanded_uncertainty_k",
                  "mass_flow_expanded_uncertainty_kg_s")


def _controls(row: dict) -> dict:
    return {
        "inlet_temperature_k": row["inlet_temperature_k"], "inlet_pressure_pa": INLET_PRESSURE_PA,
        "mass_flow_kg_s": row["mass_flow_kg_s"], "cells": 24, "harmonics": 8,
        "heater_fluxes_w_m2": kit_heater_fluxes(row.get("layout", "all"), row["nominal_flux_w_m2"]),
    }


def _compare(row: dict) -> dict:
    controls = _controls(row)
    nominal = solve_kit_water_rig(**controls)
    fitted = solve_kit_water_rig(**controls, outlet_calorimetry_temperature_k=row["outlet_temperature_k"])
    fit = fitted.outlet_calorimetry
    assert fit is not None
    assert nominal.angular_fluid_mixing_ratio == fitted.angular_fluid_mixing_ratio
    reference = _reference_pm9(row)
    return {
        "worksheet_row": row["row"], "layout": row.get("layout", "all"), "reynolds": row["reference_reynolds"],
        "nominal_inlet_c": row["nominal_inlet_c"],
        "nominal_outlet_error_k": nominal.downstream_unheated.outlet.temperature_k - row["outlet_temperature_k"],
        "outlet_fit_residual_k": fit.residual_k, "applied_heater_gain": fit.applied_heater_gain,
        "forward_evaluations": fit.forward_evaluations,
        "nominal_power_w": fit.nominal_heater_input_w, "fitted_power_w": fitted.heater_input_w,
        "nominal": {**_wall_metrics(nominal, reference),
                    "pressure_error_pa": nominal.heated_span_pressure_drop_pa - row["pressure_drop_pa"]},
        "conditioned": {**_wall_metrics(fitted, reference),
                        "pressure_error_pa": fitted.heated_span_pressure_drop_pa - row["pressure_drop_pa"]},
    }


def _power_sensitivity(row: dict) -> dict:
    samples = []
    for direction in product((-1, 1), repeat=3):
        varied = {field: row[field] + sign * row[band] for field, band, sign in
                  zip(MEASURED_INPUTS, EXPANDED_BANDS, direction, strict=True)}
        model_run = solve_kit_water_rig(**_controls(row | varied),
                                         outlet_calorimetry_temperature_k=varied["outlet_temperature_k"])
        samples.append({"directions": direction, "power_w": model_run.heater_input_w, **varied})
    powers = [row["power_w"] for row in samples]
    return {"minimum_power_w": min(powers), "maximum_power_w": max(powers), "corners": samples}


def _summarize(rows: list[dict]) -> dict:
    metrics = ("mean_error_k", "angular_shape_rmse_k", "pressure_error_pa")
    scores = {variant: {key: mean(abs(row[variant][key]) for row in rows) for key in metrics}
              for variant in ("nominal", "conditioned")}
    return {"runs": len(rows), "scores": scores, "mean_forward_evaluations": mean(row["forward_evaluations"] for row in rows)}


def _inlet_holdouts(inputs: list[dict], fits: list[dict]) -> list[dict]:
    groups = sorted({row["nominal_inlet_c"] for row in inputs})
    results = []
    for group in groups:
        gain = median(row["applied_heater_gain"] for row in fits if row["nominal_inlet_c"] != group)
        cases = []
        for row, baseline in zip(inputs, fits, strict=True):
            if row["nominal_inlet_c"] != group:
                continue
            forecast = solve_kit_water_rig(**_controls(row), heater_input_gain=gain)
            modeled_wall = _wall_metrics(forecast, _reference_pm9(row))
            cases.append({"nominal_outlet_error_k": baseline["nominal_outlet_error_k"],
                          "held_out_outlet_error_k": forecast.downstream_unheated.outlet.temperature_k - row["outlet_temperature_k"],
                          "nominal_wall_error_k": baseline["nominal"]["mean_error_k"],
                          "held_out_wall_error_k": modeled_wall["mean_error_k"]})
        results.append({"nominal_inlet_c": group, "heater_input_gain": gain, "runs": len(cases),
                        **{key.replace("_error_k", "_mae_k"): mean(abs(case[key]) for case in cases) for key in cases[0]}})
    return results


def verify() -> dict:
    full = json.loads((FIXTURES / "kit_water.json").read_text(encoding="utf-8"))["runs"]
    sector = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))["runs"]
    inputs = full + sector
    runs = [_compare(row) for row in inputs]
    groups = {layout: _summarize([row for row in runs if row["layout"] == layout]) for layout in ("all", "top", "bottom")}
    largest = max(runs, key=lambda row: abs(row["nominal"]["mean_error_k"]))
    impactful = next(row for row in inputs
                     if row.get("layout", "all") == largest["layout"] and row["row"] == largest["worksheet_row"])
    return {"groups": groups, "runs": runs, "largest_nominal_pm9_error": largest,
            "largest_pm9_case_power_sensitivity": _power_sensitivity(impactful),
            "inlet_group_holdouts": _inlet_holdouts(inputs, runs)}


def _markdown(report: dict) -> str:
    lines = [
        "# KIT outlet calorimetry", "",
        ("The steady KIT solver infers a common multiplier for the nominal six-sector allocation. It holds the "
         "nominal angular calibration, solves the coupled thermal and pressure states, and matches the supplied "
         "nickel outlet temperature. Pressure and wall readings are excluded from the inference. The calibrated "
         "heat is effective power at the nickel boundary."), "",
        ("All 185 published water runs use their measured inlet state and flow. The archived outlet comes from "
         "the post-mixer station. The comparison assumes it equals the nickel outlet and uses 150 kPa inlet "
         "pressure, adiabatic ends, and no prescribed ambient loss. The archived PM9 inner-wall reduction "
         "shares the water calorimetry."), "",
        "| Heater layout | Runs | PM9 mean MAE | Average PM9 shape RMSE | Heated pressure MAE |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for name, group in report["groups"].items():
        left, right = (group["scores"][key] for key in ("nominal", "conditioned"))
        lines.append(
            f"| {name} | {group['runs']} | {left['mean_error_k']:.3f} → {right['mean_error_k']:.3f} K | "
            f"{left['angular_shape_rmse_k']:.3f} → {right['angular_shape_rmse_k']:.3f} K | "
            f"{left['pressure_error_pa']:.1f} → {right['pressure_error_pa']:.1f} Pa |",
        )
    runs = report["runs"]
    residual = max(abs(row["outlet_fit_residual_k"]) for row in runs)
    evaluations = max(row["forward_evaluations"] for row in runs)
    peak = report["largest_nominal_pm9_error"]
    sensitivity = report["largest_pm9_case_power_sensitivity"]
    lines.extend([
        "", (f"The largest outlet fit residual is {residual:.2e} K. Each inversion uses at most {evaluations} "
             "forward marches, including the passive baseline. The outlet residual is the inversion convergence metric."), "",
        (f"The largest nominal PM9 error is in the {peak['layout']} worksheet row {peak['worksheet_row']}. "
         f"Its effective heater power is {peak['fitted_power_w']:.1f} W at the recorded conditions, compared "
         f"with a {peak['nominal_power_w']:.1f} W nominal setting. Sweeping the eight corners of the published "
         f"inlet temperature, outlet temperature and flow bands gives {sensitivity['minimum_power_w']:.1f}–"
         f"{sensitivity['maximum_power_w']:.1f} W. Those corners allow simultaneous extremes of all three "
         "inputs. The interval reflects sensitivity to those measurements."), "",
        "## Predicting a withheld inlet group", "",
        ("The median gain from the other nominal inlet groups is applied in one forward solve per withheld run. "
         "Only the withheld inlet temperature, flow and nominal heater settings drive those solves. "
         "The groups share the same installed apparatus."), "",
        "| Withheld inlet group | Runs | Applied gain | Outlet MAE | PM9 mean MAE |",
        "| --- | ---: | ---: | ---: | ---: |",
    ])
    for group in report["inlet_group_holdouts"]:
        lines.append(
            f"| {group['nominal_inlet_c']} °C | {group['runs']} | {group['heater_input_gain']:.4f} | "
            f"{group['nominal_outlet_mae_k']:.3f} → {group['held_out_outlet_mae_k']:.3f} K | "
            f"{group['nominal_wall_mae_k']:.3f} → {group['held_out_wall_mae_k']:.3f} K |",
        )
    lines.extend([
        "", ("[KIT sensor layout and water calorimetry, §3.1 and §3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136) "
         "· [Published water workbook](https://doi.org/10.35097/1421) · [Run-level metrics](evidence.json)"),
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    evidence = verify()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(evidence, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (OUTPUT / "summary.md").write_text(_markdown(evidence), encoding="utf-8")
