"""Quantify unheated end exchange and the remaining KIT wall-profile residuals."""

from __future__ import annotations

import json
from math import sqrt
from statistics import mean

from rocket_propulsion.heat_transfer.kit_water_rig import (
    KITWaterRigResult,
    kit_heater_fluxes,
    solve_kit_water_rig,
)
from scripts.kit_water_pressure_vv import FIXTURES, INLET_PRESSURE_PA, ROOT, _condition_on_outlet

OUTPUT = ROOT / "verification/kit_water_unheated_exterior"
END_COEFFICIENTS = (40.0, 40.0)
AMBIENT_TEMPERATURE_K = 293.15
REYNOLDS_LIMIT = 10_000


def _wall_metrics(run: KITWaterRigResult, reference: list[float]) -> dict:
    temperatures = [point.temperature_k for point in run.planes[8].inner_surface]
    residual = [a - b for a, b in zip(temperatures, reference, strict=True)]
    bias = mean(residual)
    return {"mean_error_k": bias, "angular_shape_rmse_k": sqrt(mean((value - bias)**2 for value in residual))}

def _reference_pm9(row: dict) -> list[float]:
    bulk = row["reconstructed_bulk_pm9_k"]
    mean_rise = row["inner_wall_mean_k"] - bulk
    return [bulk + theta * mean_rise for theta in row["wall_theta"]]


def _compare(row: dict) -> dict:
    inlet, flow, outlet = (row[key] for key in ("inlet_temperature_k", "mass_flow_kg_s", "outlet_temperature_k"))
    layout, flux = row["layout"], row["nominal_flux_w_m2"]
    controls = {
        "inlet_temperature_k": inlet, "mass_flow_kg_s": flow, "inlet_pressure_pa": INLET_PRESSURE_PA,
        "heater_fluxes_w_m2": kit_heater_fluxes(layout, flux), "cells": 24, "harmonics": 8,
        "ambient_temperature_k": AMBIENT_TEMPERATURE_K,
    }
    nominal = solve_kit_water_rig(**controls)
    ends = solve_kit_water_rig(**controls, unheated_ambient_heat_transfer_coefficients_w_m2_k=END_COEFFICIENTS)
    conditioned = _condition_on_outlet(inlet, flow, outlet, layout, 24)
    fixed_mixing = solve_kit_water_rig(**controls, outlet_calorimetry_temperature_k=outlet)
    ref = _reference_pm9(row)
    results = {}
    for name, run in (("nominal", nominal), ("end_exchange", ends), ("outlet_conditioned", conditioned),
                      ("conditioned_fixed_mixing", fixed_mixing)):
        results[name] = {
            "outlet_error_k": run.downstream_unheated.outlet.temperature_k - outlet,
            **_wall_metrics(run, ref),
            "heater_input_w": run.heater_input_w,
            "applied_mixing_ratio": run.planes[8].angular_fluid_mixing_ratio,
        }
    return {"layout": layout, "source_row": row["row"], "reynolds": row["reference_reynolds"], "results": results,
            "unheated_exchange_w": ends.unheated_ambient_heat_loss_w,
            "outlet_change_from_end_exchange_k": results["end_exchange"]["outlet_error_k"] - results["nominal"]["outlet_error_k"],
            "power_change_from_conditioning_w": conditioned.heater_input_w - nominal.heater_input_w,
            "nickel_span_balance_residual_w": ends.heater_input_w - ends.ambient_heat_loss_w
            - sum(ends.unheated_ambient_heat_loss_w) - ends.nickel_span_heat_to_water_w}


def _scores(rows: list[dict]) -> dict:
    fields = ("outlet_error_k", "mean_error_k", "angular_shape_rmse_k")
    return {name: {metric: mean(abs(row["results"][name][metric]) for row in rows) for metric in fields}
            for name in ("nominal", "end_exchange", "outlet_conditioned", "conditioned_fixed_mixing")}


def verify() -> dict:
    source = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))
    runs = [_compare(row) for row in source["runs"] if row["reference_reynolds"] < REYNOLDS_LIMIT]
    top = [row for row in runs if row["layout"] == "top"]
    bottom = [row for row in runs if row["layout"] == "bottom"]
    return {"source": source["source"], "ambient_temperature_k": AMBIENT_TEMPERATURE_K,
            "trial_unheated_coefficients_w_m2_k": END_COEFFICIENTS, "reynolds_limit": REYNOLDS_LIMIT,
            "counts": {"top": len(top), "bottom": len(bottom)},
            "scores": {"top": _scores(top), "bottom": _scores(bottom)}, "runs": runs}


def _markdown(report: dict) -> str:
    lines = [
        "# KIT unheated end exchange and low-flow wall residuals", "",
        ("The 48 water runs use measured inlet temperature and flow at Reynolds numbers below 10,000. "
         "The first solve uses nominal heater flux. The second adds a trial exterior coefficient of 40 W/(m²·K) "
         "on each unheated end and assumes 293.15 K ambient. The third infers heating from measured inlet and "
         "outlet temperatures and flow with the otherwise standard adiabatic ends. A fourth solve keeps the "
         "angular mixing coefficient applied at nominal heater power while inferring the heat."), "",
        ("PM9 inner-wall temperatures are reconstructed from the archived normalized profiles. Each angular "
         "shape error removes its own cross-sectional mean residual before computing RMSE. Published PM9 "
         "reduction and the inferred heat both use water calorimetry. PM9 wall measurements are kept out "
         "of the heat inference."), "",
        "| Heating | Runs | Boundary | Outlet MAE | PM9 mean MAE | Average PM9 shape RMSE |",
        "| --- | ---: | --- | ---: | ---: | ---: |",
    ]
    for layout, group in report["scores"].items():
        for model, row in group.items():
            lines.append(f"| {layout} | {report['counts'][layout]} | {model.replace('_', ' ')} | "
                         f"{row['outlet_error_k']:.3f} K | {row['mean_error_k']:.3f} K | {row['angular_shape_rmse_k']:.3f} K |")
    runs = report["runs"]
    largest = max(runs, key=lambda row: abs(row["results"]["nominal"]["mean_error_k"]))
    initial, corrected = (largest["results"][name]["mean_error_k"] for name in ("nominal", "outlet_conditioned"))
    trial_end_net = sum(largest["unheated_exchange_w"])
    greatest_shift = max(abs(row["outlet_change_from_end_exchange_k"]) for row in runs)
    residual = max(abs(row["nickel_span_balance_residual_w"]) for row in runs)
    changed_mixing = sum(row["results"]["nominal"]["applied_mixing_ratio"]
                         != row["results"]["outlet_conditioned"]["applied_mixing_ratio"] for row in runs)
    lines.extend([
        "", (f"For the strongest initial PM9 mean error ({largest['layout']} worksheet row {largest['source_row']}), "
             f"conditioning changes the residual from {initial:+.2f} K to {corrected:+.2f} K. The inferred heater "
             f"power changes by {largest['power_change_from_conditioning_w']:+.1f} W. The end-exchange trial for "
             f"that run gives {trial_end_net:+.1f} W of net exterior loss."), "",
        (f"The automatic angular calibration changes coefficient in {changed_mixing} of {len(runs)} runs as "
         "the inferred heating crosses the nominal calibration envelope. Holding the nominal coefficient "
         "isolates the change in heat input when comparing the PM9 shape."), "",
        (f"The end trial shifts outlet temperature by up to {greatest_shift:.3f} K. "
         f"The steady nickel heat budget closes to {residual:.2e} W. "
         "The installed end coefficients and run-by-run ambient temperatures are unavailable. "
         "The inferred heating can absorb errors in nominal electrical input, heat losses elsewhere and the "
         "outlet measurement boundary. The residual angular shape also depends on power distribution, "
         "water-side mixing and the wall-temperature reduction."), "",
        ("[KIT thesis, apparatus and sections E.2 and 3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136) "
         "· [Published water workbook](https://doi.org/10.35097/1421) · [Run-level metrics](evidence.json)"),
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    evidence = verify()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(evidence, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (OUTPUT / "summary.md").write_text(_markdown(evidence), encoding="utf-8")
