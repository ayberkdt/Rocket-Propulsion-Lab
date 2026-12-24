"""Replay the published KIT water runs with a prescribed-heat tube model."""

from __future__ import annotations

import argparse
import json
from bisect import bisect_right
from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import pairwise
from math import fsum, hypot, isfinite, pi, sqrt
from pathlib import Path
from statistics import mean

from rocket_propulsion.heat_transfer.convection import (
    filonenko_friction_factor,
    gnielinski_nusselt,
    heat_transfer_coefficient,
    property_ratio_friction_factor,
    property_ratio_nusselt_factor,
)

REFERENCE = Path(__file__).resolve().parents[1] / "tests/reference_data/thermal_experiment"


@dataclass(frozen=True)
class Geometry:
    diameter_m: float
    heated_length_m: float
    pm9_x_from_heat_start_m: float
    pressure_from_heat_start_m: float
    pressure_to_heat_start_m: float
    azimuth_angles_deg: tuple[int, ...]


@dataclass(frozen=True)
class Inputs:
    mass_flow_kg_s: float
    inlet_temperature_k: float
    heat_flux_w_m2: float


@dataclass(frozen=True)
class Prediction:
    outlet_temperature_k: float
    bulk_pm9_k: float
    inner_wall_pm9_k: float
    pressure_drop_pa: float
    friction_pressure_drop_pa: float
    acceleration_pressure_drop_pa: float
    heat_input_w: float


class WaterProperties:
    """Interpolate one independently tabulated liquid-water isobar."""

    def __init__(self, states: list[list[float]]) -> None:
        if len(states) < 2 or any(
            len(row) != 6 or not all(isfinite(value) and value > 0 for value in row)
            for row in states
        ):
            raise ValueError("The water-property table requires finite positive six-column rows.")
        self.rows = tuple(tuple(row) for row in states)
        self.temperatures = tuple(row[0] for row in self.rows)
        self.enthalpies = tuple(row[1] for row in self.rows)
        for series in (self.temperatures, self.enthalpies):
            if not all(first < second for first, second in pairwise(series)):
                raise ValueError("Water temperatures and enthalpies must increase strictly.")

    def at_temperature(self, temperature: float) -> tuple[float, ...]:
        return self._interpolate(temperature, self.temperatures)

    def at_enthalpy(self, enthalpy: float) -> tuple[float, ...]:
        return self._interpolate(enthalpy, self.enthalpies)

    def _interpolate(self, target: float, axis: tuple[float, ...]) -> tuple[float, ...]:
        if not axis[0] <= target <= axis[-1]:
            raise ValueError("Predicted state is outside the published liquid-water property table.")
        lower = min(bisect_right(axis, target) - 1, len(axis) - 2)
        fraction = (target - axis[lower]) / (axis[lower + 1] - axis[lower])
        return tuple(
            a + fraction * (b - a) for a, b in zip(self.rows[lower], self.rows[lower + 1], strict=True)
        )


def predict(
    geometry: Geometry, water: WaterProperties, inputs: Inputs, *, cells: int = 48,
    correct_wall_viscosity: bool = False,
) -> Prediction:
    """Predict at the outlet, PM9 and the endpoints of the heated pressure span."""
    if not isinstance(cells, int) or cells < 1:
        raise ValueError("Pressure integration requires a positive integer cell count.")
    if not all(isfinite(value) and value > 0 for value in (
        geometry.diameter_m, geometry.heated_length_m, inputs.mass_flow_kg_s,
    )) or not isfinite(inputs.heat_flux_w_m2) or inputs.heat_flux_w_m2 < 0:
        raise ValueError("Tube geometry and flow must be positive and heat flux nonnegative.")
    if not 0 <= geometry.pressure_from_heat_start_m < geometry.pressure_to_heat_start_m <= (
        geometry.heated_length_m
    ) or not 0 < geometry.pm9_x_from_heat_start_m < geometry.heated_length_m:
        raise ValueError("The measurement positions must lie inside the heated length.")

    diameter = geometry.diameter_m
    heat_per_m = inputs.heat_flux_w_m2 * pi * diameter
    enthalpy_in = water.at_temperature(inputs.inlet_temperature_k)[1]
    mass_flux = inputs.mass_flow_kg_s / (pi * diameter**2 / 4)

    def bulk(x_m: float) -> tuple[float, ...]:
        return water.at_enthalpy(enthalpy_in + heat_per_m * x_m / inputs.mass_flow_kg_s)

    apply_wall_correction = correct_wall_viscosity and inputs.heat_flux_w_m2 > 0.0

    def wall_state(state: tuple[float, ...]) -> tuple[float, float]:
        t_bulk, _, _, cp, viscosity, conductivity = state
        reynolds = mass_flux * diameter / viscosity
        nusselt = gnielinski_nusselt(reynolds, cp * viscosity / conductivity)
        coefficient = heat_transfer_coefficient(nusselt.value, conductivity, diameter)
        bulk_property_rise = inputs.heat_flux_w_m2 / coefficient
        wall_temperature = t_bulk + bulk_property_rise
        if not apply_wall_correction:
            return wall_temperature, 1.0

        # For heated water the bulk-property estimate bounds the corrected wall temperature above.
        wall_temperature = min(wall_temperature, water.temperatures[-1])
        for _ in range(30):
            viscosity_ratio = viscosity / water.at_temperature(wall_temperature)[4]
            factor = property_ratio_nusselt_factor("liquid", viscosity_ratio, heating=True).value
            updated_wall = t_bulk + bulk_property_rise / factor
            if abs(updated_wall - wall_temperature) <= 1e-9:
                return wall_temperature, viscosity_ratio
            wall_temperature = updated_wall
        raise ValueError("The wall-temperature iteration did not converge.")

    x1, x2 = geometry.pressure_from_heat_start_m, geometry.pressure_to_heat_start_m
    dx = (x2 - x1) / cells
    gradients = []
    for i in range(cells):
        state = bulk(x1 + (i + 0.5) * dx)
        _, _, density, _, viscosity, _ = state
        friction = filonenko_friction_factor(mass_flux * diameter / viscosity).value
        if apply_wall_correction:
            _, ratio = wall_state(state)
            friction *= property_ratio_friction_factor("liquid", ratio, heating=True).value
        gradients.append(friction * mass_flux**2 / (2.0 * density * diameter))
    friction_drop = dx * fsum(gradients)
    momentum_drop = mass_flux**2 * (1.0 / bulk(x2)[2] - 1.0 / bulk(x1)[2])

    pm9_bulk = bulk(geometry.pm9_x_from_heat_start_m)
    wall_temperature, _ = wall_state(pm9_bulk)
    return Prediction(
        outlet_temperature_k=bulk(geometry.heated_length_m)[0],
        bulk_pm9_k=pm9_bulk[0],
        inner_wall_pm9_k=wall_temperature,
        pressure_drop_pa=friction_drop + momentum_drop,
        friction_pressure_drop_pa=friction_drop,
        acceleration_pressure_drop_pa=momentum_drop,
        heat_input_w=heat_per_m * geometry.heated_length_m,
    )


def _compare(predicted: float, measured: float, published_u: float | None) -> dict:
    if published_u is not None and (not isfinite(published_u) or published_u <= 0):
        raise ValueError("Published expanded uncertainties must be positive and finite.")
    error = predicted - measured
    return {
        "predicted": predicted,
        "reference": measured,
        "signed_error": error,
        "published_expanded_uncertainty": published_u,
        "error_over_published_uncertainty": error / published_u if published_u is not None else None,
    }


def _observations(run: dict, geometry: Geometry, result: Prediction) -> dict:
    wall_mean = run["inner_wall_mean_k"]
    wall_rise = wall_mean - run["reconstructed_bulk_pm9_k"]
    return {
        "outlet_temperature_k": _compare(
            result.outlet_temperature_k, run["outlet_temperature_k"],
            run["outlet_temperature_expanded_uncertainty_k"],
        ),
        **_wall_and_pressure(run, result),
        "wall_azimuth_pm9": [
            {
                "x_from_heat_start_m": geometry.pm9_x_from_heat_start_m,
                "azimuth_deg": angle,
                "inner_wall_temperature_k": _compare(
                    result.inner_wall_pm9_k, run["reconstructed_bulk_pm9_k"] + theta * wall_rise,
                    None,
                ),
                "normalized_wall_temperature": _compare(1.0, theta, u_theta),
            }
            for angle, theta, u_theta in zip(
                geometry.azimuth_angles_deg, run["wall_theta"],
                run["wall_theta_expanded_uncertainty"], strict=True,
            )
        ],
    }


def _wall_and_pressure(run: dict, result: Prediction) -> dict:
    return {
        "inner_wall_mean_pm9_k": _compare(result.inner_wall_pm9_k, run["inner_wall_mean_k"], None),
        "pressure_drop_pa": _compare(
            result.pressure_drop_pa, run["pressure_drop_pa"], run["pressure_drop_expanded_uncertainty_pa"],
        ),
    }


def evaluate_run(run: dict, geometry: Geometry, water: WaterProperties) -> dict:
    """Run a blind nominal replay and a separately labelled calorimetric comparison."""
    flow, inlet = run["mass_flow_kg_s"], run["inlet_temperature_k"]
    heat = run["nominal_flux_w_m2"]
    nominal = Inputs(flow, inlet, heat)
    result = predict(geometry, water, nominal)
    refined = predict(geometry, water, nominal, cells=96)
    flow_u = run["mass_flow_expanded_uncertainty_kg_s"]
    inlet_u = run["inlet_temperature_expanded_uncertainty_k"]
    flow_hi = predict(geometry, water, Inputs(flow + flow_u, inlet, heat))
    flow_lo = predict(geometry, water, Inputs(flow - flow_u, inlet, heat))
    inlet_hi = predict(geometry, water, Inputs(flow, inlet + inlet_u, heat))
    inlet_lo = predict(geometry, water, Inputs(flow, inlet - inlet_u, heat))
    sensitivity = {
        key: hypot(
            (getattr(flow_hi, key) - getattr(flow_lo, key)) / 2.0,
            (getattr(inlet_hi, key) - getattr(inlet_lo, key)) / 2.0,
        )
        for key in ("outlet_temperature_k", "inner_wall_pm9_k", "pressure_drop_pa")
    }
    calorimetric_inputs = Inputs(flow, inlet, run["calorimetric_flux_w_m2"])
    calorimetric = predict(geometry, water, calorimetric_inputs)
    corrected_nominal = predict(geometry, water, nominal, correct_wall_viscosity=True)
    corrected_refined = predict(geometry, water, nominal, cells=96, correct_wall_viscosity=True)
    corrected_calorimetric = predict(geometry, water, calorimetric_inputs, correct_wall_viscosity=True)
    return {
        "source_workbook_row": run["row"],
        "nominal_inlet_c": run["nominal_inlet_c"],
        "reference_reynolds": run["reference_reynolds"],
        "model_inputs": asdict(nominal),
        "input_expanded_uncertainties": {
            "mass_flow_kg_s": flow_u, "inlet_temperature_k": inlet_u, "nominal_heat_flux_w_m2": None,
        },
        "nominal_prediction": asdict(result),
        "nominal_comparisons": _observations(run, geometry, result),
        "two_input_sensitivity": sensitivity,
        "pressure_drop_mesh_change_pa": refined.pressure_drop_pa - result.pressure_drop_pa,
        "calorimetric_comparison": {
            "heat_flux_w_m2": run["calorimetric_flux_w_m2"],
            "outlet_temperature_used_in_heat_inference": True,
            **_wall_and_pressure(run, calorimetric),
        },
        "wall_viscosity_correction": {
            "nominal_prediction": asdict(corrected_nominal),
            "nominal_comparisons": _observations(run, geometry, corrected_nominal),
            "nominal_pressure_mesh_change_pa": corrected_refined.pressure_drop_pa - corrected_nominal.pressure_drop_pa,
            "calorimetric_comparison": _wall_and_pressure(run, corrected_calorimetric),
        },
    }


def _statistics(comparisons: list[dict]) -> dict:
    errors = [item["signed_error"] for item in comparisons]
    bands = [item["published_expanded_uncertainty"] for item in comparisons
             if item["published_expanded_uncertainty"] is not None]
    return {
        "count": len(errors),
        "mean_signed_error": mean(errors),
        "mae": mean(map(abs, errors)),
        "rmse": sqrt(mean(error**2 for error in errors)),
        "max_abs_error": max(map(abs, errors)),
        "published_expanded_uncertainty_range": [min(bands), max(bands)] if bands else None,
        "within_published_expanded_uncertainty": sum(
            abs(item["signed_error"]) <= item["published_expanded_uncertainty"]
            for item in comparisons if item["published_expanded_uncertainty"] is not None
        ) if bands else None,
    }


def _pressure_error_percent(pressure: list[dict]) -> float:
    return 100 * mean(abs(item["signed_error"]) / item["reference"] for item in pressure)


def load_inputs() -> tuple[dict, dict, Geometry, WaterProperties, dict[str, str]]:
    paths = [REFERENCE / f for f in ("kit_water.json", "nist_water_properties.json")]
    data, properties = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    geometry = Geometry(**(data["geometry"] | {
        "azimuth_angles_deg": tuple(data["geometry"]["azimuth_angles_deg"]),
    }))
    return data, properties, geometry, WaterProperties(properties["states"]), {
        path.name: sha256(path.read_bytes()).hexdigest() for path in paths
    }


def run_experiment() -> dict:
    data, properties, geometry, water, digests = load_inputs()
    results = [evaluate_run(run, geometry, water) for run in data["runs"]]
    metrics = ("outlet_temperature_k", "inner_wall_mean_pm9_k", "pressure_drop_pa")
    pressure = [row["nominal_comparisons"]["pressure_drop_pa"] for row in results]
    azimuths = [point for row in results for point in row["nominal_comparisons"]["wall_azimuth_pm9"]]
    calorimetric_pressure = [row["calorimetric_comparison"]["pressure_drop_pa"] for row in results]
    corrected = [row["wall_viscosity_correction"] for row in results]
    corrected_pressure = [row["nominal_comparisons"]["pressure_drop_pa"] for row in corrected]
    corrected_calorimetric_pressure = [row["calorimetric_comparison"]["pressure_drop_pa"] for row in corrected]
    return {
        "schema_version": 2,
        "source": data["source"],
        "properties": {key: value for key, value in properties.items() if key != "states"},
        "fixture_sha256": digests,
        "geometry": asdict(geometry),
        "measurement_uncertainty": data["reported_uncertainty"],
        "comparison_scope": {
            "outlet_temperature": "Published bulk-temperature observation downstream of the heated tube.",
            "pm9_temperature": "Published thermocouple-based reduction to the inner surface.",
            "pressure_drop": "Published differential pressure corrected by the authors to the heated span.",
            "sensitivity": "Half-range RSS for inlet temperature and mass flow, treated as independent. "
            "No heat-flux uncertainty was published for the nominal setting.",
        },
        "nominal_statistics": {
            key: _statistics([row["nominal_comparisons"][key] for row in results]) for key in metrics
        },
        "pressure_mean_absolute_relative_error_percent": _pressure_error_percent(pressure),
        "pressure_maximum_mesh_change_pa": max(abs(row["pressure_drop_mesh_change_pa"]) for row in results),
        "pm9_azimuth_statistics": {
            key: _statistics([point[key] for point in azimuths])
            for key in ("inner_wall_temperature_k", "normalized_wall_temperature")
        },
        "calorimetric_wall_statistics": _statistics([
            row["calorimetric_comparison"]["inner_wall_mean_pm9_k"] for row in results
        ]),
        "calorimetric_pressure_mean_absolute_relative_error_percent": _pressure_error_percent(calorimetric_pressure),
        "wall_viscosity_correction": {
            "method": "Lienhard and Lienhard, A Heat Transfer Textbook, 6th ed., Eqs. (7.44) and (7.46).",
            "source_url": "https://ahtt.mit.edu/",
            "nominal_statistics": {
                key: _statistics([row["nominal_comparisons"][key] for row in corrected]) for key in metrics
            },
            "pressure_mean_absolute_relative_error_percent": _pressure_error_percent(corrected_pressure),
            "pressure_maximum_mesh_change_pa": max(abs(row["nominal_pressure_mesh_change_pa"]) for row in corrected),
            "calorimetric_wall_statistics": _statistics([
                row["calorimetric_comparison"]["inner_wall_mean_pm9_k"] for row in corrected
            ]),
            "calorimetric_pressure_mean_absolute_relative_error_percent": _pressure_error_percent(
                corrected_calorimetric_pressure
            ),
        },
        "runs": results,
    }


def format_summary(report: dict) -> str:
    source = report["source"]
    rows = [
        "# KIT heated-tube experimental replay", "",
        (f"{len(report['runs'])} published water runs with uniform circumferential heating. "
         f"[KIT dataset]({source['url']})"), "",
        ("The nominal replay uses the reported inlet temperature, mass flow and nominal heat-flux setting. "
         "Mean error is calculated minus reference."), "",
        "| Observable | Mean error | MAE | RMSE | Maximum absolute error | Published U range | Inside published U |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    stats = report["nominal_statistics"]
    correction = report["wall_viscosity_correction"]
    corrected_stats = correction["nominal_statistics"]
    corrected_pressure = corrected_stats["pressure_drop_pa"]
    for label, stat in (
        ("Outlet bulk temperature (K)", stats["outlet_temperature_k"]),
        ("PM9 inner-wall mean (K)", stats["inner_wall_mean_pm9_k"]),
        ("Heated-span pressure drop (Pa)", stats["pressure_drop_pa"]),
        ("PM9 inner wall by azimuth (K)", report["pm9_azimuth_statistics"]["inner_wall_temperature_k"]),
        ("PM9 normalized temperature by azimuth", report["pm9_azimuth_statistics"]["normalized_wall_temperature"]),
    ):
        inside = stat["within_published_expanded_uncertainty"]
        count = f"{inside}/{stat['count']}" if inside is not None else "—"
        band = stat["published_expanded_uncertainty_range"]
        uncertainty = "Unpublished"
        if band:
            uncertainty = f"{band[0]:.4g}" if band[0] == band[1] else f"{band[0]:.4g}–{band[1]:.4g}"
        rows.append(
            f"| {label} | {stat['mean_signed_error']:.3f} | {stat['mae']:.3f} | "
            f"{stat['rmse']:.3f} | {stat['max_abs_error']:.3f} | {uncertainty} | {count} |"
        )
    rows.extend([
        "",
        (f"Pressure drop had a mean absolute relative error of {report['pressure_mean_absolute_relative_error_percent']:.2f}%. "
         f"Refining pressure integration from 48 to 96 cells changed the result by at most "
         f"{report['pressure_maximum_mesh_change_pa']:.4f} Pa."),
        "",
        ("Published expanded uncertainties use coverage factor 2 (approximately 95%). The fraction inside U compares "
         "each residual with the measurement band alone. Wall temperature in K at PM9 is based on thermocouple data "
         "reduced to the inner surface. The uniform model predicts the same temperature at all azimuths."),
        "",
        "## Effect of wall-viscosity corrections",
        "",
        ("The correction uses the predicted local wall temperature and existing heat-transfer and friction multipliers. "
         f"[Lienhard and Lienhard, Eqs. (7.44) and (7.46)]({correction['source_url']})"),
        "",
        "| Heat input | Wall-viscosity correction | PM9 mean-wall MAE (K) | Pressure mean absolute relative error |",
        "|---|---|---:|---:|",
        (f"| Nominal | Off | {stats['inner_wall_mean_pm9_k']['mae']:.3f} | "
         f"{report['pressure_mean_absolute_relative_error_percent']:.2f}% |"),
        (f"| Nominal | On | {corrected_stats['inner_wall_mean_pm9_k']['mae']:.3f} | "
         f"{correction['pressure_mean_absolute_relative_error_percent']:.2f}% |"),
        (f"| Calorimetric | Off | {report['calorimetric_wall_statistics']['mae']:.3f} | "
         f"{report['calorimetric_pressure_mean_absolute_relative_error_percent']:.2f}% |"),
        (f"| Calorimetric | On | {correction['calorimetric_wall_statistics']['mae']:.3f} | "
         f"{correction['calorimetric_pressure_mean_absolute_relative_error_percent']:.2f}% |"),
        "",
        (f"With nominal heat input and the correction, {corrected_pressure['within_published_expanded_uncertainty']} "
         f"of {corrected_pressure['count']} pressure predictions fall inside the published measurement band. "
         f"Doubling the pressure cells changes the corrected drop by at most "
         f"{correction['pressure_maximum_mesh_change_pa']:.4f} Pa. Outlet temperature follows the prescribed energy balance. "
         "The calorimetric heat input uses the measured outlet temperature."),
        "",
        "See the [method and coverage](../../docs/THERMAL_EXPERIMENT_VALIDATION.md) and [run-level JSON](evidence.json).",
        "",
    ])
    rows.extend([
        "## Nominal results by run",
        "",
        ("| Workbook row | Heat flux (kW/m²) | Outlet measured ± U (K) | Outlet computed (K) | "
         "PM9 wall reference (K) | PM9 baseline (K) | PM9 corrected (K) | Δp measured ± U (Pa) | "
         "Δp baseline (Pa) | Δp corrected (Pa) |"),
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for run in report["runs"]:
        comparisons = run["nominal_comparisons"]
        temp = comparisons["outlet_temperature_k"]
        wall = comparisons["inner_wall_mean_pm9_k"]
        drop = comparisons["pressure_drop_pa"]
        corrected_run = run["wall_viscosity_correction"]["nominal_prediction"]
        rows.append(
            f"| {run['source_workbook_row']} | {run['model_inputs']['heat_flux_w_m2'] / 1000:g} | "
            f"{temp['reference']:.3f} ± {temp['published_expanded_uncertainty']:.3f} | "
            f"{temp['predicted']:.3f} | {wall['reference']:.3f} | {wall['predicted']:.3f} | "
            f"{corrected_run['inner_wall_pm9_k']:.3f} | "
            f"{drop['reference']:.2f} ± {drop['published_expanded_uncertainty']:.2f} | "
            f"{drop['predicted']:.2f} | {corrected_run['pressure_drop_pa']:.2f} |"
        )
    return "\n".join(rows) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, help="Write the full comparisons and uncertainty data.")
    parser.add_argument("--markdown", type=Path, help="Write the readable run table.")
    args = parser.parse_args()
    report = run_experiment()
    summary = format_summary(report)
    for path, contents in (
        (args.json, json.dumps(report, indent=2, allow_nan=False) + "\n"), (args.markdown, summary),
    ):
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(contents, encoding="utf-8")
    if args.json is None and args.markdown is None:
        print(summary, end="")
    else:
        print(f"Compared {len(report['runs'])} published water runs.")


if __name__ == "__main__":
    main()
