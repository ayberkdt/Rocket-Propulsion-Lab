"""Replay independent NIST states and the KIT water-tube experiment."""

from __future__ import annotations

import argparse
import json
from dataclasses import astuple
from pathlib import Path
from statistics import mean

from rocket_propulsion.heat_transfer.wall_tube import TubeHeatFlux, solve_wall_tube
from rocket_propulsion.thermodynamics.real_fluids import wall_transport_catalog, wall_transport_tp

FIXTURES = Path(__file__).resolve().parents[1] / "tests/reference_data"
PROPERTY_NAMES = ("density_kg_m3", "enthalpy_j_kg", "cp_j_kg_k", "viscosity_pa_s",
                  "conductivity_w_m_k", "sound_speed_m_s")
METRICS = ("outlet_temperature_k", "pm9_inner_wall_temperature_k", "pressure_drop_pa")


def _compare(prediction: float, reference: float, uncertainty: float | None) -> dict:
    return {"predicted": prediction, "reference": reference, "error": prediction - reference,
            "published_expanded_uncertainty": uncertainty}


def _results() -> dict:
    reference = json.loads((FIXTURES / "wall_transport_nist_holdout.json").read_text(encoding="utf-8"))
    states = []
    for case in reference["cases"]:
        value = wall_transport_tp(case["fluid"], case["temperature_k"], case["pressure_pa"])
        errors = {
            key: 100 * abs(actual / observed - 1)
            for key, actual, observed in zip(PROPERTY_NAMES, astuple(value), case["values"], strict=True)
        }
        states.append({**case, "relative_error_percent": errors})

    measurements = json.loads((FIXTURES / "wall_viscosity_measurements.json").read_text(encoding="utf-8"))
    viscosity_results = []
    for case in measurements["cases"]:
        viscosity = wall_transport_tp(case["fluid"], case["temperature_k"], case["pressure_pa"]).viscosity_pa_s
        viscosity_results.append({**case, **_compare(viscosity, case["viscosity_pa_s"], case["expanded_uncertainty_pa_s"])})

    experiment = json.loads((FIXTURES / "thermal_experiment/kit_water.json").read_text(encoding="utf-8"))
    geometry = experiment["geometry"]
    pm9 = geometry["pm9_x_from_heat_start_m"]
    def predict(measurement: dict, pressure: float, cells: int):
        return solve_wall_tube(
            "water", inlet_temperature_k=measurement["inlet_temperature_k"], inlet_pressure_pa=pressure,
            mass_flow_kg_s=measurement["mass_flow_kg_s"], inner_diameter_m=geometry["diameter_m"],
            length_m=geometry["heated_length_m"], boundary=TubeHeatFlux(measurement["nominal_flux_w_m2"]),
            sample_positions_m=(pm9,), cells=cells,
        )

    runs = []
    for measurement in experiment["runs"]:
        baseline = predict(measurement, 150000.0, 48)
        refined = predict(measurement, 150000.0, 96)
        pressure_perturbed = predict(measurement, 500000.0, 48)
        runs.append({
            "workbook_row": measurement["row"], "pm9_position_m": pm9,
            "outlet_temperature_k": _compare(
                baseline.outlet.temperature_k, measurement["outlet_temperature_k"],
                measurement["outlet_temperature_expanded_uncertainty_k"],
            ),
            "pm9_inner_wall_temperature_k": _compare(
                baseline.observations[0].wall_temperature_k, measurement["inner_wall_mean_k"], None,
            ),
            "pressure_drop_pa": _compare(baseline.pressure_drop_pa, measurement["pressure_drop_pa"],
                                         measurement["pressure_drop_expanded_uncertainty_pa"]),
            "outlet_temperature_change_with_500kpa_inlet_k": (
                pressure_perturbed.outlet.temperature_k - baseline.outlet.temperature_k
            ),
            "pm9_temperature_change_with_500kpa_inlet_k": (
                pressure_perturbed.observations[0].wall_temperature_k - baseline.observations[0].wall_temperature_k
            ),
            "pressure_drop_change_with_500kpa_inlet_pa": pressure_perturbed.pressure_drop_pa - baseline.pressure_drop_pa,
            "pressure_drop_change_with_96_cells_pa": refined.pressure_drop_pa - baseline.pressure_drop_pa,
            "energy_residual_w": baseline.energy_residual_w,
            "momentum_residual_pa": baseline.momentum_residual_pa,
        })

    metrics = {}
    for key in METRICS:
        rows = [case[key] for case in runs]
        missing_band = rows[0]["published_expanded_uncertainty"] is None
        metrics[key] = {"mean_absolute_error": mean(abs(row["error"]) for row in rows),
                        "mean_error": mean(row["error"] for row in rows),
                        "inside_measurement_uncertainty": None if missing_band else sum(
                            abs(row["error"]) <= row["published_expanded_uncertainty"] for row in rows
                        )}
    return {
        "nist_states": states,
        "viscometer_sources": measurements["sources"], "viscometer_observations": viscosity_results,
        "maximum_nist_error_percent": {
            entry.fluid: {
                prop: max(state["relative_error_percent"][prop] for state in states if state["fluid"] == entry.fluid)
                for prop in PROPERTY_NAMES
            } for entry in wall_transport_catalog()
        },
        "kit_source": experiment["source"], "kit_runs": runs, "kit_metrics": metrics,
        "kit_pressure_error_percent": 100 * mean(
            abs(case["pressure_drop_pa"]["error"]) / case["pressure_drop_pa"]["reference"] for case in runs
        ),
        "kit_diagnostics": {
            key: max(abs(run[key]) for run in runs)
            for key in ("outlet_temperature_change_with_500kpa_inlet_k", "pm9_temperature_change_with_500kpa_inlet_k",
                        "pressure_drop_change_with_500kpa_inlet_pa", "pressure_drop_change_with_96_cells_pa",
                        "energy_residual_w", "momentum_residual_pa")
        },
    }


def _summary(report: dict) -> str:
    lines = ["# Variable-property wall transport verification", "", "## NIST off-grid checks", "",
             f"The comparison uses {len(report['nist_states'])} states outside the tabulated grid.", "",
             "| Fluid | Density max error | Enthalpy | Heat capacity | Viscosity | Conductivity | Sound speed |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for fluid, errors in report["maximum_nist_error_percent"].items():
        columns = [f"{errors[key]:.4f}%" for key in PROPERTY_NAMES]
        lines.append("| " + " | ".join((fluid.replace("_", " "), *columns)) + " |")
    lines.extend(["", "## Published viscometer observations", "",
                  "| Fluid and source | Observations | Maximum relative error | Inside reported uncertainty |",
                  "| --- | ---: | ---: | ---: |"])
    for source, detail in report["viscometer_sources"].items():
        points = [row for row in report["viscometer_observations"] if row["source_id"] == source]
        maximum = max(100 * abs(point["error"] / point["reference"]) for point in points)
        bands = [point for point in points if point["published_expanded_uncertainty"] is not None]
        count = sum(abs(point["error"]) <= point["published_expanded_uncertainty"] for point in bands)
        uncertainty = f"{count}/{len(bands)}" if bands else "Unpublished"
        lines.append(f"| {points[0]['fluid'].replace('_', ' ')} [{source}]({detail['source']}) | "
                     f"{len(points)} | {maximum:.3f}% | {uncertainty} |")
    lines.extend([
        "", "## KIT heated-water tube", "",
        ("The tube model uses measured flow and inlet temperature, nominal heat flux and the published geometry. "
         "The workbook does not supply absolute inlet pressure for each run. The replay uses 150 kPa and repeats "
         "the same conditions at 500 kPa to show sensitivity."), "",
        "| Observation | Mean absolute error | Mean signed error | Inside measurement uncertainty |",
        "| --- | ---: | ---: | ---: |",
    ])
    cases = len(report["kit_runs"])
    for key, label, unit in zip(METRICS, ("Outlet bulk temperature", "PM9 mean inner-wall temperature", "Pressure drop"),
                                ("K", "K", "Pa"), strict=True):
        values = report["kit_metrics"][key]
        count = values["inside_measurement_uncertainty"]
        inside = f"{count}/{cases}" if count is not None else "Unpublished"
        lines.append(f"| {label} | {values['mean_absolute_error']:.3f} {unit} | "
                     f"{values['mean_error']:.3f} {unit} | {inside} |")
    metrics = report["kit_diagnostics"]
    lines.extend([
        "",
        f"Pressure mean absolute relative error is {report['kit_pressure_error_percent']:.2f}%.",
        (f"The maximum pressure change from 48 to 96 cells is {metrics['pressure_drop_change_with_96_cells_pa']:.5g} Pa. "
         "Raising inlet pressure from 150 to 500 kPa changes the predicted pressure drop by at most "
         f"{metrics['pressure_drop_change_with_500kpa_inlet_pa']:.3g} Pa and PM9 temperature by at most "
         f"{metrics['pm9_temperature_change_with_500kpa_inlet_k']:.3g} K."),
        (f"The maximum absolute energy residual is {metrics['energy_residual_w']:.3g} W and the maximum axial "
         f"momentum residual is {metrics['momentum_residual_pa']:.3g} Pa."), "",
        ("[Verification method](../../docs/WALL_TRANSPORT.md) · [Run-level evidence](evidence.json) · "
         "[KIT dataset](https://doi.org/10.35097/1421)"),
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("verification/wall_transport"))
    args = parser.parse_args()
    report = _results()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (args.output / "summary.md").write_text(_summary(report), encoding="utf-8")
    print(f"Compared {len(report['nist_states'])} NIST states and {len(report['kit_runs'])} published tube runs.")


if __name__ == "__main__":
    main()
