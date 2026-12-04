"""Verify smooth-tube water pressure drop against Haine's independent heated runs."""

from __future__ import annotations

import argparse
import csv
import json
from math import pi
from pathlib import Path
from statistics import mean

from rocket_propulsion.heat_transfer.wall_tube import TubeHeatFlux, solve_wall_tube

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/reference_data/thermal_experiment/haine_smooth_water.csv"
OUTPUT = ROOT / "verification/haine_water_pressure"
SOURCE = "https://mspace.lib.umanitoba.ca/server/api/core/bitstreams/a88e79a5-c29f-4c04-9c34-6ef905eec75b/content"
DIAMETER_M = 0.0159
HEATED_SPAN_M = 2.25
INLET_PRESSURE_PA = 101_325.0
LAWS = ("filonenko", "blasius", "colebrook")


def _run(row: dict[str, str], cells: int, inlet_pressure_pa: float) -> dict:
    run = int(row["run"])
    mass_flow = float(row["mass_flow_kg_h"]) / 3600.0
    inlet = float(row["inlet_c"]) + 273.15
    outlet = float(row["outlet_c"]) + 273.15
    power = float(row["power_to_water_w"])
    reference = float(row["pressure_drop_pa"])
    reynolds = float(row["reynolds"])
    balance = float(row["heat_balance_error_percent"]) if row["heat_balance_error_percent"] else None
    result = {
        "run": run,
        "source_pdf_page": 131 + run,
        "mass_flow_kg_s": mass_flow,
        "inlet_temperature_k": inlet,
        "outlet_temperature_k": outlet,
        "power_to_water_w": power,
        "pressure_drop_pa": reference,
        "reported_mean_reynolds": reynolds,
        "reported_heat_balance_error_percent": balance,
    }
    if balance is None or balance > 8.0:
        return {**result, "exclusion": "Fails the source heat-balance screen"}
    if not 4800.0 <= reynolds <= 15_000.0:
        return {**result, "exclusion": "Outside the comparison Reynolds band from Fig. 4.1"}

    predictions = {}
    for law in LAWS:
        rig = solve_wall_tube(
            "water", inlet_temperature_k=inlet, inlet_pressure_pa=inlet_pressure_pa,
            mass_flow_kg_s=mass_flow, inner_diameter_m=DIAMETER_M, length_m=HEATED_SPAN_M,
            boundary=TubeHeatFlux(power / (pi * DIAMETER_M * HEATED_SPAN_M)),
            pressure_friction_model=law, thermal_development=True, cells=cells,
        )
        predictions[law] = {
            "pressure_drop_pa": rig.pressure_drop_pa,
            "pressure_error_pa": rig.pressure_drop_pa - reference,
            "pressure_error_percent": 100.0 * (rig.pressure_drop_pa / reference - 1.0),
            "acceleration_pressure_drop_pa": rig.acceleration_pressure_drop_pa,
            "outlet_pressure_pa": rig.outlet.pressure_pa,
            "outlet_error_k": rig.outlet.temperature_k - outlet,
            "energy_residual_w": rig.energy_residual_w,
            "momentum_residual_pa": rig.momentum_residual_pa,
        }
    return {**result, "predictions": predictions}


def verify(cells: int = 48, inlet_pressure_pa: float = INLET_PRESSURE_PA) -> dict:
    with FIXTURE.open(encoding="utf-8", newline="") as stream:
        runs = [_run(row, cells, inlet_pressure_pa) for row in csv.DictReader(stream)]
    accepted = [run for run in runs if "predictions" in run]
    scores = {}
    for law in LAWS:
        predictions = [run["predictions"][law] for run in accepted]
        scores[law] = {
            "mean_signed_error_pa": mean(p["pressure_error_pa"] for p in predictions),
            "mean_absolute_error_pa": mean(abs(p["pressure_error_pa"]) for p in predictions),
            "mean_absolute_error_percent": mean(abs(p["pressure_error_percent"]) for p in predictions),
            "underpredictions": sum(p["pressure_error_pa"] < 0 for p in predictions),
            "max_outlet_error_k": max(abs(p["outlet_error_k"]) for p in predictions),
        }
    return {
        "source": SOURCE,
        "inner_diameter_m": DIAMETER_M,
        "heated_pressure_span_m": HEATED_SPAN_M,
        "assumed_inlet_pressure_pa": inlet_pressure_pa,
        "cells": cells,
        "scored_runs": len(accepted),
        "scores": scores,
        "runs": runs,
    }


def _markdown(report: dict) -> str:
    accepted = [run for run in report["runs"] if "predictions" in run]
    lines = [
        "# Independent heated-water pipe pressure verification", "",
        ("Haine (1984) measured water pressure drop in a smooth copper tube. Table 1 gives a 15.9 mm bore, "
         "and the smooth-tube discussion in §4.1.1 gives a 2.25 m pressure span, matching the heated length "
         "in Figure 3.2(a). Appendix C provides the run headers used in the fixture."), "",
        (f"The benchmark scores {report['scored_runs']} of the {len(report['runs'])} appendix runs. It applies "
         "the source's 8% heat-balance screen and a Reynolds range of 4,800–15,000 based on the series drawn "
         "in Figure 4.1 and the heat-balance note in Table 2. Several lower-Reynolds appendix runs report "
         "about 559 Pa at 125.1 kg/h and have no corresponding points in Figure 4.1. The header values and "
         "all exclusion reasons remain in the evidence."), "",
        ("The solver receives recorded flow, inlet temperature and calorimetric heating as uniform wall flux. "
         f"It assumes {report['assumed_inlet_pressure_pa'] / 1000:g} kPa absolute at the inlet and compares "
         "the predicted static differential with the measured differential. The reported outlet temperature "
         "shares information with the calorimetric input. This is a transfer check across apparatus geometries "
         "and the published smooth-tube data contain no pointwise pressure uncertainty bands."), "",
        "| Momentum law | Mean signed error | MAE | MAPE | Underpredictions |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for law, score in report["scores"].items():
        lines.append(
            f"| {law} | {score['mean_signed_error_pa']:+.1f} Pa | {score['mean_absolute_error_pa']:.1f} Pa | "
            f"{score['mean_absolute_error_percent']:.2f}% | {score['underpredictions']}/{len(accepted)} |"
        )
    last = max(accepted, key=lambda run: run["reported_mean_reynolds"])
    maximum_error = report["scores"]["filonenko"]["max_outlet_error_k"]
    last_prediction = last["predictions"]["filonenko"]
    lines.extend(("", (
        f"The largest Filonenko outlet temperature discrepancy is {maximum_error:.3f} K. At the "
        f"highest scored mean Reynolds number, {last['reported_mean_reynolds']:,.0f}, it predicts "
        f"a pressure residual of {last_prediction['pressure_error_pa']:+.1f} Pa and an absolute outlet "
        f"pressure of {last_prediction['outlet_pressure_pa'] / 1000:.3f} kPa. The Reynolds range is below "
        "the KIT high-flow group. Its pressure comparison shows how the error behaves on a longer, narrower copper tube "
        "with its own directly measured heated-span pressure."
    ), "", (
        f"[Haine, Chapter 3]({SOURCE}#page=32) · [Pressure series]({SOURCE}#page=53) · "
        f"[Appendix C]({SOURCE}#page=131) · [Run-level results](evidence.json)"
    )))
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells", type=int, default=48)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    report = verify(args.cells)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "summary.md").write_text(_markdown(report), encoding="utf-8")
    (args.output / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Compared {report['scored_runs']} independent water pressure runs.")


if __name__ == "__main__":
    main()
