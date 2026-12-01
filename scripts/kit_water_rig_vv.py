"""Compare the drawn KIT test rig against uniform and half-heated experiments."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations, product
from math import pi
from pathlib import Path
from statistics import mean, median

from rocket_propulsion.heat_transfer.annular_wall import SectorHeatedWall
from rocket_propulsion.heat_transfer.kit_water_rig import (
    KIT_BUOYANCY_GAIN,
    KIT_CALIBRATED_ANGULAR_MIXING_RATIO,
    KITWaterRigResult,
    _kit_buoyancy_ratio,
    kit_heater_fluxes,
    kit_water_geometry,
    solve_kit_water_rig,
)

FIXTURES = Path(__file__).resolve().parents[1] / "tests/reference_data/thermal_experiment"
LAYOUTS = ("all", "top", "bottom")
COMPARISONS = ("outlet_temperature_k", "wall_mean_pm9_k", "heated_pressure_drop_pa")
WITH_PUBLISHED_OUTPUT_BANDS = ("outlet_temperature_k", "heated_pressure_drop_pa")


def _comparison(prediction: float, reference: float, uncertainty: float | None = None) -> dict:
    return {"prediction": prediction, "reference": reference, "residual": prediction - reference,
            "expanded_uncertainty": uncertainty}


def _solve_case(case: dict, cells: int, harmonics: int, angular_mixing_model: str = "kit_calibrated") -> KITWaterRigResult:
    return solve_kit_water_rig(
        inlet_temperature_k=case["inlet_temperature_k"], inlet_pressure_pa=150000,
        mass_flow_kg_s=case["mass_flow_kg_s"], heater_fluxes_w_m2=kit_heater_fluxes(case["layout"], case["nominal_flux_w_m2"]),
        cells=cells, harmonics=harmonics, angular_mixing_model=angular_mixing_model,
    )


def _evaluate(case: dict, cells: int, harmonics: int, angular_mixing_model: str = "kit_calibrated") -> dict:
    result = _solve_case(case, cells, harmonics, angular_mixing_model)
    pm9 = result.planes[8]
    predicted_wall_mean = pm9.fluid.wall_temperature_k
    predicted_bulk = pm9.fluid.bulk.temperature_k
    observed_bulk = case["reconstructed_bulk_pm9_k"]
    observed_wall_rise = case["inner_wall_mean_k"] - observed_bulk
    predicted_wall_rise = predicted_wall_mean - predicted_bulk
    source_flux = case["nominal_flux_w_m2"]
    # Appendix B.4 models the two heated/unheated boundaries; physical seams also separate adjacent same-power sectors.
    reduction_fluxes = {"all": (source_flux,), "top": (source_flux, 0.0), "bottom": (0.0, source_flux)}
    reducer = SectorHeatedWall(
        result.geometry.wall_thickness_m, pm9.wall_conductivity_w_m_k, reduction_fluxes[case["layout"]],
        sector_gap_degrees=result.geometry.nominal_heater_gap_degrees if case["layout"] != "all" else 0.0,
    )
    radius = result.geometry.inner_diameter_m / 2.0
    reduced = reducer.reduce_uniform_sensor_ring(
        radius, result.geometry.nominal_thermocouple_depth_from_inner_m,
        [point.temperature_k for point in pm9.embedded_thermocouples], modes=5,
    )
    continuous_contact_wall = SectorHeatedWall(
        result.geometry.wall_thickness_m, pm9.wall_conductivity_w_m_k, result.heater_fluxes_w_m2,
    )
    continuous_contact = continuous_contact_wall.temperatures_at(
        radius, predicted_bulk, pm9.fluid.heat_transfer_coefficient_w_m2_k,
        pm9.geometry.azimuths_deg, depth_from_inner_surface_m=0.0, harmonics=harmonics,
    )
    uniform_film_wall = SectorHeatedWall(
        result.geometry.wall_thickness_m, pm9.wall_conductivity_w_m_k, result.heater_fluxes_w_m2,
        sector_gap_degrees=result.geometry.nominal_heater_gap_degrees,
    )
    uniform_film = uniform_film_wall.temperatures_at(
        radius, predicted_bulk, pm9.fluid.heat_transfer_coefficient_w_m2_k,
        pm9.geometry.azimuths_deg, depth_from_inner_surface_m=0.0, harmonics=harmonics,
    )
    angles = []
    for inner, junction, ungapped, baseline, reconstructed, theta, uncertainty in zip(
        pm9.inner_surface, pm9.embedded_thermocouples, continuous_contact, uniform_film, reduced.inner_surfaces_k,
        case["wall_theta"], case["wall_theta_expanded_uncertainty"], strict=True,
    ):
        inner_reference = observed_bulk + theta * observed_wall_rise
        angles.append({
            "angle_deg": inner.angle_deg,
            "inner_temperature_k": _comparison(inner.temperature_k, inner_reference),
            "axisymmetric_inner_temperature_k": _comparison(predicted_wall_mean, inner_reference),
            "continuous_contact_temperature_k": _comparison(ungapped.temperature_k, inner_reference),
            "uniform_film_temperature_k": _comparison(baseline.temperature_k, inner_reference),
            "reduced_virtual_sensor_temperature_k": _comparison(reconstructed, inner_reference),
            "normalized_temperature": _comparison((inner.temperature_k - predicted_bulk) / predicted_wall_rise,
                                                  theta, uncertainty),
            "embedded_junction_temperature_k": junction.temperature_k,
        })
    refs = [angle["inner_temperature_k"]["reference"] for angle in angles]
    predicted = [angle["inner_temperature_k"]["prediction"] for angle in angles]
    crown = None
    if case["layout"] in ("top", "bottom"):
        index = 3 if case["layout"] == "top" else 9
        local_film = pm9.inner_wall_heat_flux_w_m2[index] / (pm9.inner_surface[index].temperature_k - predicted_bulk)
        crown = {
            "angle_deg": pm9.inner_surface[index].angle_deg,
            "heat_flux_w_m2": _comparison(pm9.inner_wall_heat_flux_w_m2[index], case["heated_crown_flux_w_m2"]),
            "reduced_virtual_sensor_heat_flux_w_m2": _comparison(reduced.inner_heat_fluxes_w_m2[index],
                                                                 case["heated_crown_flux_w_m2"]),
            "film_w_m2_k": _comparison(local_film, case["heated_crown_film_w_m2_k"],
                                       case["heated_crown_film_expanded_uncertainty_w_m2_k"]),
            "reference_film_to_circumferential_mean": case["heated_crown_film_w_m2_k"] / case["reference_mean_film_w_m2_k"],
        }
    return {
        "layout": case["layout"], "source_row": case["row"], "design_reynolds": case.get("design_reynolds"),
        "nominal_inlet_c": case["nominal_inlet_c"], "heater_flux_w_m2": case["nominal_flux_w_m2"],
        "reference_reynolds": case["reference_reynolds"],
        "pm9_model_bulk_temperature_k": predicted_bulk,
        "pm9_mean_film_w_m2_k": pm9.fluid.heat_transfer_coefficient_w_m2_k,
        "pm9_wall_conductivity_w_m_k": pm9.wall_conductivity_w_m_k,
        "angular_fluid_mixing_ratio": result.angular_fluid_mixing_ratio,
        "pm9_applied_angular_mixing_ratio": pm9.angular_fluid_mixing_ratio,
        "pm9_buoyancy_rayleigh_to_threshold_ratio": pm9.buoyancy_rayleigh_to_threshold_ratio,
        "outlet_temperature_k": _comparison(result.downstream_unheated.outlet.temperature_k, case["outlet_temperature_k"],
                                           case["outlet_temperature_expanded_uncertainty_k"]),
        "wall_mean_pm9_k": _comparison(predicted_wall_mean, case["inner_wall_mean_k"]),
        "heated_pressure_drop_pa": _comparison(result.heated_span_pressure_drop_pa, case["pressure_drop_pa"],
                                                case["pressure_drop_expanded_uncertainty_pa"]),
        "nickel_pressure_drop_pa": result.nickel_span_pressure_drop_pa,
        "unheated_nickel_pressure_drop_pa": result.nickel_span_pressure_drop_pa - result.heated_span_pressure_drop_pa,
        "mass_flow_relative_expanded_uncertainty": case["mass_flow_expanded_uncertainty_kg_s"] / case["mass_flow_kg_s"],
        "nominal_average_flux_w_m2": result.heater_input_w / (pi * result.geometry.inner_diameter_m *
                                                            result.geometry.effective_heated_length_m),
        "worksheet_pm9_average_flux_w_m2": case["calorimetric_flux_w_m2"],
        "wall_energy_residual_w": result.heater_wall_energy_residual_w,
        "fluid_energy_residual_w": result.heated_section.energy_residual_w,
        "all_wall_planes_in_transport_range": all(plane.inner_wall_within_catalogue_temperature_range for plane in result.planes),
        "all_wall_planes_in_material_range": all(plane.conductivity_temperature_in_measured_range for plane in result.planes),
        "observed_angular_range_k": max(refs) - min(refs),
        "predicted_angular_range_k": max(predicted) - min(predicted),
        "heated_crown": crown,
        "angles": angles,
    }


def _errors(comparisons: list[dict]) -> dict:
    errors = [entry["residual"] for entry in comparisons]
    has_band = all(entry["expanded_uncertainty"] is not None for entry in comparisons)
    return {"count": len(errors), "mae": mean(map(abs, errors)), "bias": mean(errors),
            "max_absolute_error": max(map(abs, errors)), "inside_published_band": sum(
                abs(entry["residual"]) <= entry["expanded_uncertainty"] for entry in comparisons
            ) if has_band else None}


def _group(cases: list[dict]) -> dict:
    angles = [angle for case in cases for angle in case["angles"]]
    pressure = [case["heated_pressure_drop_pa"] for case in cases]
    q_ratios = [case["worksheet_pm9_average_flux_w_m2"] / case["nominal_average_flux_w_m2"] for case in cases]
    crowns = [case["heated_crown"] for case in cases if case["heated_crown"] is not None]
    return {
        "runs": len(cases), **{metric: _errors([case[metric] for case in cases]) for metric in COMPARISONS},
        "pressure_mape_percent": 100.0 * mean(abs(entry["residual"] / entry["reference"]) for entry in pressure),
        "azimuthal_temperature_k": _errors([angle["inner_temperature_k"] for angle in angles]),
        "axisymmetric_angle_temperature_k": _errors([angle["axisymmetric_inner_temperature_k"] for angle in angles]),
        "continuous_contact_temperature_k": _errors([angle["continuous_contact_temperature_k"] for angle in angles]),
        "uniform_film_temperature_k": _errors([angle["uniform_film_temperature_k"] for angle in angles]),
        "reduced_virtual_sensor_temperature_k": _errors([angle["reduced_virtual_sensor_temperature_k"] for angle in angles]),
        "mean_virtual_reduction_shift_k": mean(abs(angle["reduced_virtual_sensor_temperature_k"]["prediction"]
                                                     - angle["inner_temperature_k"]["prediction"]) for angle in angles),
        "normalized_theta": _errors([angle["normalized_temperature"] for angle in angles]),
        "observed_median_angular_range_k": median(case["observed_angular_range_k"] for case in cases),
        "predicted_median_angular_range_k": median(case["predicted_angular_range_k"] for case in cases),
        "median_reference_crown_film_to_circumferential_mean": (
            median(crown["reference_film_to_circumferential_mean"] for crown in crowns) if crowns else None
        ),
        "worksheet_pm9_flux_over_nominal_flux_range": [min(q_ratios), max(q_ratios)],
        "max_wall_and_fluid_energy_residual_w": max(
            max(abs(case["wall_energy_residual_w"]), abs(case["fluid_energy_residual_w"])) for case in cases
        ),
        "wall_transport_range_flags": sum(not case["all_wall_planes_in_transport_range"] for case in cases),
        "wall_material_range_flags": sum(not case["all_wall_planes_in_material_range"] for case in cases),
    }


def _mixing_calibration(cases: list[dict], harmonics: int) -> dict:
    geometry = kit_water_geometry()
    cases = [case for case in cases if case["layout"] in ("top", "bottom")]
    grid = tuple(i / 50.0 for i in range(51))
    per_case_errors = []
    for case in cases:
        points = case["angles"]
        azimuths = tuple(point["angle_deg"] for point in points)
        references = tuple(point["inner_temperature_k"]["reference"] for point in points)
        fluxes = kit_heater_fluxes(case["layout"], case["heater_flux_w_m2"])
        errors = []
        for ratio in grid:
            wall = SectorHeatedWall(
                geometry.wall_thickness_m, case["pm9_wall_conductivity_w_m_k"], fluxes,
                sector_gap_degrees=geometry.nominal_heater_gap_degrees, angular_fluid_mixing_ratio=ratio,
            )
            prediction = wall.temperatures_at(
                geometry.inner_diameter_m / 2.0, case["pm9_model_bulk_temperature_k"], case["pm9_mean_film_w_m2_k"],
                azimuths, depth_from_inner_surface_m=0.0, harmonics=harmonics,
            )
            errors.append(mean(abs(point.temperature_k - ref) for point, ref in zip(prediction, references, strict=True)))
        per_case_errors.append(errors)

    def best_index(indices: list[int]) -> int:
        return min(range(len(grid)), key=lambda j: mean(per_case_errors[i][j] for i in indices))

    folds = {}
    for key in ("nominal_inlet_c", "design_reynolds", "heater_flux_w_m2", "layout"):
        groups = []
        for value in sorted({case[key] for case in cases}):
            training = [i for i, case in enumerate(cases) if case[key] != value]
            held_out = [i for i, case in enumerate(cases) if case[key] == value]
            index = best_index(training)
            groups.append({"held_out_condition": value, "training_runs": len(training), "test_runs": len(held_out),
                           "fitted_ratio": grid[index],
                           "uniform_film_test_mae_k": mean(per_case_errors[i][0] for i in held_out),
                           "fitted_test_mae_k": mean(per_case_errors[i][index] for i in held_out)})
        folds[key] = groups
    return {"production_ratio": KIT_CALIBRATED_ANGULAR_MIXING_RATIO,
            "full_sample_fit_ratio": grid[best_index(list(range(len(cases))))],
            "grid_step": 0.02, "grouped_folds": folds}


def _intersection_of_output_bands(bands: list[tuple[float, float, float]]) -> tuple[float, float] | None:
    """Find an input pair whose affine residuals fit all unit-width bands."""
    # Each half-plane is a * mass_offset + b * inlet_offset <= c.
    limits = [(1.0, 0.0, 1.0), (-1.0, 0.0, 1.0), (0.0, 1.0, 1.0), (0.0, -1.0, 1.0)]
    for residual, flow_effect, inlet_effect in bands:
        limits.extend(((flow_effect, inlet_effect, 1.0 - residual),
                       (-flow_effect, -inlet_effect, 1.0 + residual)))
    vertices = []
    for (a, b, c), (d, e, f) in combinations(limits, 2):
        determinant = a * e - b * d
        if abs(determinant) <= 1e-14 * (abs(a * e) + abs(b * d)):
            continue
        flow = (c * e - b * f) / determinant
        inlet = (a * f - c * d) / determinant
        if all(g * flow + h * inlet <= bound + 1e-10 for g, h, bound in limits):
            vertices.append((flow, inlet))
    return (mean(flow for flow, _ in vertices), mean(inlet for _, inlet in vertices)) if vertices else None


def _mean_outputs(case: dict, cells: int, harmonics: int) -> dict[str, float]:
    result = _solve_case(case, cells, harmonics)
    return {
        "outlet_temperature_k": result.downstream_unheated.outlet.temperature_k,
        "wall_mean_pm9_k": result.planes[8].fluid.wall_temperature_k,
        "heated_pressure_drop_pa": result.heated_span_pressure_drop_pa,
    }


def _input_sensitivity(task: tuple[dict, dict, int, int]) -> dict:
    source, baseline, cells, harmonics = task
    flow_u = source["mass_flow_expanded_uncertainty_kg_s"]
    inlet_u = source["inlet_temperature_expanded_uncertainty_k"]

    def solve(flow_offset: float, inlet_offset: float) -> dict[str, float]:
        return _mean_outputs({
            **source,
            "mass_flow_kg_s": source["mass_flow_kg_s"] + flow_offset * flow_u,
            "inlet_temperature_k": source["inlet_temperature_k"] + inlet_offset * inlet_u,
        }, cells, harmonics)

    center = {key: baseline[key]["prediction"] for key in COMPARISONS}
    samples = {(flow, inlet): center if (flow, inlet) == (0.0, 0.0) else solve(flow, inlet)
               for flow, inlet in product((-1.0, 0.0, 1.0), repeat=2)}
    bounds = {key: (min(entry[key] for entry in samples.values()), max(entry[key] for entry in samples.values()))
              for key in COMPARISONS}
    pressure_and_outlet = []
    metrics = {}
    for key in COMPARISONS:
        observed = baseline[key]["reference"]
        uncertainty = baseline[key]["expanded_uncertainty"]
        lower, upper = bounds[key]
        distance_to_range = max(lower - observed, observed - upper, 0.0)
        metrics[key] = {
            "reference": observed, "published_output_expanded_uncertainty": uncertainty, "tested_range": (lower, upper),
            "distance_from_reference_to_tested_range": distance_to_range,
            "nominal_within_output_band": None if uncertainty is None else abs(center[key] - observed) <= uncertainty,
            "range_overlaps_output_band": None if uncertainty is None else distance_to_range <= uncertainty,
        }
        if key in WITH_PUBLISHED_OUTPUT_BANDS:
            flow_effect = (samples[(1.0, 0.0)][key] - samples[(-1.0, 0.0)][key]) / 2.0
            inlet_effect = (samples[(0.0, 1.0)][key] - samples[(0.0, -1.0)][key]) / 2.0
            pressure_and_outlet.append(((center[key] - observed) / uncertainty, flow_effect / uncertainty, inlet_effect / uncertainty))

    def in_both_bands(values: dict[str, float]) -> bool:
        return all(abs(values[key] - baseline[key]["reference"]) <= baseline[key]["expanded_uncertainty"]
                   for key in WITH_PUBLISHED_OUTPUT_BANDS)

    joint = next((offset for offset, values in samples.items() if in_both_bands(values)), None)
    if joint is None:
        candidate = _intersection_of_output_bands(pressure_and_outlet)
        if candidate is not None and in_both_bands(solve(*candidate)):
            joint = candidate
    active_fraction = mean(kit_heater_fluxes(source["layout"], 1.0))
    worksheet_active_flux = source["calorimetric_flux_w_m2"] / active_fraction
    conditional = _mean_outputs({**source, "nominal_flux_w_m2": worksheet_active_flux}, cells, harmonics)
    return {
        "layout": source["layout"], "source_row": source["row"], "reference_reynolds": source["reference_reynolds"],
        "inlet_uncertainty_k": inlet_u, "mass_flow_uncertainty_kg_s": flow_u, "outputs": metrics,
        "joint_confirmed_offsets_in_expanded_uncertainties": joint,
        "worksheet_pm9_flux_wall_residual_k": conditional["wall_mean_pm9_k"] - baseline["wall_mean_pm9_k"]["reference"],
    }


def _run(cells: int, harmonics: int, jobs: int) -> dict:
    uniform = json.loads((FIXTURES / "kit_water.json").read_text(encoding="utf-8"))
    sectors = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))
    reference = [{"layout": "all", **case} for case in uniform["runs"]] + sectors["runs"]
    cases = [_evaluate(case, cells, harmonics) for case in reference]
    grouped = {name: _group([case for case in cases if case["layout"] == name]) for name in LAYOUTS}

    # Changes after numerical refinement are compared on the lowest/highest input flow of every layout.
    indices = []
    for layout in LAYOUTS:
        candidates = [i for i, case in enumerate(reference) if case["layout"] == layout]
        for select in (min, max):
            indices.append(select(candidates, key=lambda i: reference[i]["mass_flow_kg_s"]))
    refinement = []
    for i in indices:
        fine = _evaluate(reference[i], 2 * cells, 2 * harmonics)
        coarse = cases[i]
        refinement.append({
            "layout": fine["layout"], "source_row": fine["source_row"],
            **{key: fine[key]["prediction"] - coarse[key]["prediction"] for key in COMPARISONS},
            "max_angular_temperature_delta_k": max(abs(
                a["inner_temperature_k"]["prediction"] - b["inner_temperature_k"]["prediction"]
            ) for a, b in zip(fine["angles"], coarse["angles"], strict=True)),
        })

    high_indices = [i for i, case in enumerate(reference) if case["layout"] == "all" and case["reference_reynolds"] >= 30000]
    high_flow = [cases[i] for i in high_indices]
    high_flow_sensitivity = []
    for i in high_indices:
        case = reference[i]
        flow = case["mass_flow_kg_s"]
        uncertainty = case["mass_flow_expanded_uncertainty_kg_s"]
        low, high = (
            _evaluate({**case, "mass_flow_kg_s": flow + shift}, cells, harmonics)["heated_pressure_drop_pa"]["prediction"]
            for shift in (-uncertainty, uncertainty)
        )
        worksheet_flux = _evaluate({**case, "nominal_flux_w_m2": case["calorimetric_flux_w_m2"]}, cells, harmonics)
        high_flow_sensitivity.append({
            "source_row": case["row"], "mass_relative_expanded_uncertainty": uncertainty / flow,
            "pressure_flow_perturbation_half_range_pa": abs(high - low) / 2.0,
            "pressure_reference_within_flow_perturbation_range": low <= case["pressure_drop_pa"] <= high,
            "worksheet_pm9_flux_pressure_residual_pa": worksheet_flux["heated_pressure_drop_pa"]["residual"],
        })

    base_pairs = _orientation_pairs(cases)
    buoyancy_cases = [
        _evaluate(source, cells, harmonics, "kit_buoyancy") if source["layout"] == "bottom" else baseline
        for source, baseline in zip(reference, cases, strict=True)
    ]
    buoyancy = _buoyancy_validation(base_pairs, buoyancy_cases, harmonics)
    base_index = max((i for i, case in enumerate(buoyancy_cases) if case["layout"] == "bottom"),
                     key=lambda i: buoyancy_cases[i]["pm9_buoyancy_rayleigh_to_threshold_ratio"] or 0.0)
    fine = _evaluate(reference[base_index], 2 * cells, 2 * harmonics, "kit_buoyancy")
    coarse = buoyancy_cases[base_index]
    buoyancy["refinement"] = {
        "source_row": coarse["source_row"],
        "pm9_rayleigh_to_threshold_delta": (fine["pm9_buoyancy_rayleigh_to_threshold_ratio"]
                                            - coarse["pm9_buoyancy_rayleigh_to_threshold_ratio"]),
        "max_pm9_temperature_delta_k": max(abs(a["inner_temperature_k"]["prediction"] - b["inner_temperature_k"]["prediction"])
                                          for a, b in zip(fine["angles"], coarse["angles"], strict=True)),
    }
    tasks = ((source_row, baseline, cells, harmonics) for source_row, baseline in zip(reference, cases, strict=True))
    with ProcessPoolExecutor(max_workers=jobs) as worker:
        sensitivity = list(worker.map(_input_sensitivity, tasks, chunksize=4))
    return {
        "source": uniform["source"], "heated_cells": cells, "harmonics": harmonics,
        "inlet_pressure_assumption_pa": 150000.0, "ambient_loss_coefficient_assumption_w_m2_k": 0.0,
        "groups": grouped, "refinement": refinement, "angular_mixing_calibration": _mixing_calibration(cases, harmonics),
        "high_flow_uniform": {"runs": len(high_flow),
                              "pressure": _errors([case["heated_pressure_drop_pa"] for case in high_flow]),
                              "mean_unheated_nickel_pressure_pa": mean(case["unheated_nickel_pressure_drop_pa"] for case in high_flow),
                              "flow_and_heat_sensitivity": high_flow_sensitivity},
        "half_heated_nominal_pairs": base_pairs,
        "buoyancy_validation": buoyancy,
        "input_sensitivity": sensitivity,
        "runs": cases,
    }


def _orientation_pairs(cases: list[dict]) -> list[dict]:
    pair_key = ("design_reynolds", "nominal_inlet_c", "heater_flux_w_m2")
    by_layout = {
        layout: {tuple(case[field] for field in pair_key): case for case in cases if case["layout"] == layout}
        for layout in ("top", "bottom")
    }
    paired = []
    for key in sorted(by_layout["top"].keys() & by_layout["bottom"].keys()):
        top = by_layout["top"][key]
        bottom = by_layout["bottom"][key]
        top_theta = [angle["normalized_temperature"] for angle in top["angles"]]
        bottom_theta = [angle["normalized_temperature"] for angle in bottom["angles"]]
        ratios = {
            kind: max(point[kind] for point in top_theta) / max(point[kind] for point in bottom_theta)
            for kind in ("reference", "prediction")
        }
        paired.append({
            "nominal_match": key,
            "top_and_bottom_measured_reynolds": [top["reference_reynolds"], bottom["reference_reynolds"]],
            "normalized_hot_axis_top_minus_bottom": top_theta[3]["reference"] - bottom_theta[9]["reference"],
            "max_sampled_normalized_temperature_top_over_bottom": ratios,
        })
    return paired


def _buoyancy_validation(base_pairs: list[dict], cases: list[dict], harmonics: int) -> dict:
    gain_grid = (0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 16.0)
    by_gain: dict[float, dict[tuple, float]] = {gain: {} for gain in gain_grid}
    corrected = _orientation_pairs(cases)
    geometry = kit_water_geometry()
    radius = geometry.inner_diameter_m / 2
    pair_fields = ("design_reynolds", "nominal_inlet_c", "heater_flux_w_m2")
    top = {tuple(case[field] for field in pair_fields): case for case in cases if case["layout"] == "top"}
    bottom = {tuple(case[field] for field in pair_fields): case for case in cases if case["layout"] == "bottom"}
    low_keys = [pair["nominal_match"] for pair in base_pairs if mean(pair["top_and_bottom_measured_reynolds"]) < 10000]
    for pair in base_pairs:
        key = pair["nominal_match"]
        case = bottom[key]
        top_peak = max(point["normalized_temperature"]["prediction"] for point in top[key]["angles"])
        screen = case["pm9_buoyancy_rayleigh_to_threshold_ratio"]
        base = case["angular_fluid_mixing_ratio"]
        bulk = case["pm9_model_bulk_temperature_k"]
        rise = case["wall_mean_pm9_k"]["prediction"] - bulk
        reference = pair["max_sampled_normalized_temperature_top_over_bottom"]["reference"]
        baseline_error = abs(pair["max_sampled_normalized_temperature_top_over_bottom"]["prediction"] - reference)
        for gain in gain_grid:
            if gain == 0.0 or screen is None or screen <= 1.0:
                by_gain[gain][key] = baseline_error
                continue
            wall = SectorHeatedWall(
                geometry.wall_thickness_m, case["pm9_wall_conductivity_w_m_k"],
                kit_heater_fluxes("bottom", case["heater_flux_w_m2"]),
                sector_gap_degrees=geometry.nominal_heater_gap_degrees,
                angular_fluid_mixing_ratio=_kit_buoyancy_ratio(base, screen, gain),
            )
            prediction = wall.temperatures_at(
                radius, bulk, case["pm9_mean_film_w_m2_k"], tuple(point["angle_deg"] for point in case["angles"]),
                depth_from_inner_surface_m=0.0, harmonics=harmonics,
            )
            bottom_peak = (max(point.temperature_k for point in prediction) - bulk) / rise
            by_gain[gain][key] = abs(top_peak / bottom_peak - reference)

    def loss(keys: list[tuple], gain: float) -> float:
        return mean(by_gain[gain][key] for key in keys)

    folds = {}
    for index, field in enumerate(pair_fields):
        rows = []
        for value in sorted({key[index] for key in low_keys}):
            training = [key for key in low_keys if key[index] != value]
            testing = [key for key in low_keys if key[index] == value]
            gain = min(gain_grid, key=lambda trial: loss(training, trial))
            rows.append({"held_out_condition": value, "pairs": len(testing), "training_gain": gain,
                         "baseline_mae": loss(testing, 0.0), "held_out_mae": loss(testing, gain)})
        folds[field] = rows
    peak_index = max(range(len(base_pairs)),
                     key=lambda i: base_pairs[i]["max_sampled_normalized_temperature_top_over_bottom"]["reference"])
    comparison_ratios = [pair["max_sampled_normalized_temperature_top_over_bottom"] for pair in corrected]
    return {
        "gain": KIT_BUOYANCY_GAIN, "gain_grid": gain_grid,
        "full_low_flow_fit_gain": min(gain_grid, key=lambda trial: loss(low_keys, trial)),
        "low_flow_pairs": len(low_keys), "low_flow_boundary": 10000,
        "baseline_low_flow_mae": loss(low_keys, 0.0), "candidate_low_flow_mae": loss(low_keys, KIT_BUOYANCY_GAIN),
        "baseline_all_flow_mae": loss(list(by_gain[0.0]), 0.0),
        "candidate_all_flow_mae": loss(list(by_gain[0.0]), KIT_BUOYANCY_GAIN),
        "baseline_peak": base_pairs[peak_index]["max_sampled_normalized_temperature_top_over_bottom"],
        "candidate_peak": corrected[peak_index]["max_sampled_normalized_temperature_top_over_bottom"],
        "candidate_true_exceedances": sum(
            row["prediction"] > 1.03 and row["reference"] > 1.03 for row in comparison_ratios
        ),
        "candidate_false_exceedances": sum(
            row["prediction"] > 1.03 and row["reference"] <= 1.03 for row in comparison_ratios
        ),
        "groups": folds, "pairs": corrected,
    }


def _markdown(report: dict) -> str:
    lines = ["# KIT drawn water rig verification", "",
             ("Nominal heater flux drives each selected heater sector. The inlet absolute pressure is assumed to be "
              "150 kPa and the ambient loss coefficient is set to zero for the published replay. The workbook does "
              "not provide measured power or the raw tap-to-tap differential for each run."), "",
             "| Layout | Runs | Outlet mean absolute error | PM9 mean-wall MAE | PM9 angular MAE (axisymmetric → rig model) | Pressure MAPE |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for layout, results in report["groups"].items():
        lines.append(f"| {layout} | {results['runs']} | {results['outlet_temperature_k']['mae']:.3f} K | "
                     f"{results['wall_mean_pm9_k']['mae']:.3f} K | {results['axisymmetric_angle_temperature_k']['mae']:.3f} "
                     f"→ {results['azimuthal_temperature_k']['mae']:.3f} K | {results['pressure_mape_percent']:.2f}% |")
    lines.extend(["", "| Layout | Continuous contact, uniform film | Six seams, uniform film | Rig model | Virtual junctions reduced by Appendix B.4 | Mean absolute reduction shift |",
                  "| --- | ---: | ---: | ---: | ---: | ---: |"])
    for layout, results in report["groups"].items():
        lines.append(f"| {layout} | {results['continuous_contact_temperature_k']['mae']:.3f} K | "
                     f"{results['uniform_film_temperature_k']['mae']:.3f} K | "
                     f"{results['azimuthal_temperature_k']['mae']:.3f} K | "
                     f"{results['reduced_virtual_sensor_temperature_k']['mae']:.3f} K | "
                     f"{results['mean_virtual_reduction_shift_k']:.3f} K |")
    calibration = report["angular_mixing_calibration"]
    lines += ["", (f"The production half-heating mixing ratio is {calibration['production_ratio']:.2f}. "
                   f"The best grid ratio fitted to all 126 half-heated runs is {calibration['full_sample_fit_ratio']:.2f}. "
                   "Each hold-out test below refits the ratio using only the other groups from the same apparatus."), "",
              "| Held-out factor | Groups improved | Baseline MAE | Held-out MAE |", "| --- | ---: | ---: | ---: |"]
    for key, folds in calibration["grouped_folds"].items():
        total = sum(fold["test_runs"] for fold in folds)
        baseline = sum(fold["test_runs"] * fold["uniform_film_test_mae_k"] for fold in folds) / total
        calibrated = sum(fold["test_runs"] * fold["fitted_test_mae_k"] for fold in folds) / total
        improved = sum(fold["fitted_test_mae_k"] < fold["uniform_film_test_mae_k"] for fold in folds)
        lines.append(f"| {key.replace('_', ' ')} | {improved}/{len(folds)} | {baseline:.3f} K | {calibrated:.3f} K |")
    maximum = max(entry["max_angular_temperature_delta_k"] for entry in report["refinement"])
    pressure = max(abs(entry["heated_pressure_drop_pa"]) for entry in report["refinement"])
    high = report["high_flow_uniform"]
    flow_sensitivity = high["flow_and_heat_sensitivity"]
    flow_change = mean(case["pressure_flow_perturbation_half_range_pa"] for case in flow_sensitivity)
    conditional_bias = mean(case["worksheet_pm9_flux_pressure_residual_pa"] for case in flow_sensitivity)
    inside_flow = sum(case["pressure_reference_within_flow_perturbation_range"] for case in flow_sensitivity)
    paired = report["half_heated_nominal_pairs"]
    midpoint_difference = median(abs(pair["normalized_hot_axis_top_minus_bottom"]) for pair in paired)
    # Laube §4.2.1 adjusts the nominal 5% criterion for the nickel rig's high-flow offset.
    ratios = [pair["max_sampled_normalized_temperature_top_over_bottom"] for pair in paired]
    reference_exceedances = sum(row["reference"] > 1.03 for row in ratios)
    predicted_exceedances = sum(row["prediction"] > 1.03 for row in ratios)
    peak = max(paired, key=lambda pair: pair["max_sampled_normalized_temperature_top_over_bottom"]["reference"])
    peak_ratio = peak["max_sampled_normalized_temperature_top_over_bottom"]
    peak_reynolds = mean(peak["top_and_bottom_measured_reynolds"])
    crown_ratios = [report["groups"][layout]["median_reference_crown_film_to_circumferential_mean"]
                    for layout in ("top", "bottom")]
    lines.extend(["",
                  (f"For {high['runs']} uniform runs with published Reynolds number at least 30,000, the heated pressure "
                   f"bias is {high['pressure']['bias']:.1f} Pa. The unheated nickel sections contribute "
                   f"{high['mean_unheated_nickel_pressure_pa']:.1f} Pa on average in the same runs."), "",
                  (f"Using the published mass-flow uncertainty as an input perturbation produces an average pressure "
                   f"half-range of {flow_change:.1f} Pa. The reference falls in that input-perturbation interval for "
                   f"{inside_flow}/{high['runs']} high-flow runs. This is a sensitivity check on one input. "
                   f"Applying the worksheet PM9 heat flux along the heated span changes their pressure bias to {conditional_bias:.1f} Pa."), "",
                  (f"At the heated crown, the median absolute difference in measured normalized temperature for "
                   f"{len(paired)} nominally paired top/bottom cases is {midpoint_difference:.3f}. "
                   f"The median reduced local-to-mean film ratio is {crown_ratios[0]:.2f} for upper heating and "
                   f"{crown_ratios[1]:.2f} for lower heating. The fluid-side model uses the mean film plus "
                   "calibrated angular diffusion for half heating."), "",
                  (f"Using the maximum of the twelve sampled normalized temperatures on each side, the top-to-bottom "
                   f"ratio exceeds the thesis screening threshold of 1.03 in {reference_exceedances}/{len(paired)} "
                   f"measured pairs and {predicted_exceedances}/{len(paired)} modeled pairs. The strongest pair has "
                   f"mean Reynolds number {peak_reynolds:,.0f} and ratios {peak_ratio['reference']:.3f} measured and "
                   f"{peak_ratio['prediction']:.4f} modeled. The angular diffusion closure has no directional "
                   "buoyancy term. The thesis also reports a systematic thermocouple offset at high flow. "
                   "[Thesis §4.2.1, Fig. 4.15](https://publikationen.bibliothek.kit.edu/1000171445/153051136)"), "",
                  (f"In six low/high-flow cases, doubling axial cells and angular harmonics changed PM9 angular "
                   f"temperature by at most {maximum:.5g} K and heated pressure drop by at most {pressure:.5g} Pa."), "",
                  ("The virtual observation applies Appendix B.4 to the simulated embedded junction readings, with "
                   "a fifth-order Fourier expansion and the published reconstruction boundary. It uses the same "
                   "nominal total power as the forward solve. Raw junction readings remain unavailable."), "",
                  ("[Rig geometry and methods](../../docs/KIT_WATER_RIG.md) · [Run-level evidence](evidence.json) · "
                   "[KIT data](https://doi.org/10.35097/1421)")])
    buoyancy = report["buoyancy_validation"]
    lines += ["", "## Directional buoyancy sensitivity", "",
              (f"The selectable closure uses the published regime boundary and a fitted gain of {buoyancy['gain']:g}. "
               f"Across the {buoyancy['low_flow_pairs']} pairs below mean Re {buoyancy['low_flow_boundary']:,}, "
               f"the ratio MAE changes from {buoyancy['baseline_low_flow_mae']:.4f} to "
               f"{buoyancy['candidate_low_flow_mae']:.4f}. It changes from {buoyancy['baseline_all_flow_mae']:.4f} to "
               f"{buoyancy['candidate_all_flow_mae']:.4f} across all pairs. "
               f"The largest measured ratio is {buoyancy['baseline_peak']['reference']:.3f}. The baseline predicts "
               f"{buoyancy['baseline_peak']['prediction']:.4f} and the candidate predicts {buoyancy['candidate_peak']['prediction']:.3f}. "
               f"The candidate detects {buoyancy['candidate_true_exceedances']}/{reference_exceedances} measured "
               f"threshold exceedances and adds {buoyancy['candidate_false_exceedances']} false exceedances."), "",
              (f"Doubling axial cells and angular harmonics in the most supercritical PM9 case changes the "
               f"sampled PM9 temperatures by at most {buoyancy['refinement']['max_pm9_temperature_delta_k']:.5g} K."), "",
              ("Each fold refits the directional gain on the remaining low-flow pairs. The pre-existing 0.38 "
               "coefficient remains fixed in both predictions and was calibrated with this apparatus."), "",
              "| Held-out factor | Baseline ratio MAE | Held-out ratio MAE |",
              "| --- | ---: | ---: |"]
    for field, rows in buoyancy["groups"].items():
        baseline = sum(row["pairs"] * row["baseline_mae"] for row in rows) / buoyancy["low_flow_pairs"]
        candidate = sum(row["pairs"] * row["held_out_mae"] for row in rows) / buoyancy["low_flow_pairs"]
        lines.append(f"| {field.replace('_', ' ')} | {baseline:.4f} | {candidate:.4f} |")
    sensitivity = report["input_sensitivity"]
    layouts = {layout: [row for row in sensitivity if row["layout"] == layout] for layout in LAYOUTS}
    high_uniform = [row for row in layouts["all"] if row["reference_reynolds"] >= 30000]
    lines += ["", "## Published input ranges and joint output agreement", "",
              ("Nine combinations vary measured mass flow and inlet temperature by −1, 0 or +1 times their published "
               "expanded uncertainty, with the nominal heat input fixed. A local affine intersection can propose "
               "a shared input pair when no grid point meets both bands. A joint match is counted "
               "only when the nonlinear solver confirms the same pair against both published output bands."), "",
              ("| Layout | Runs | Outlet in band, nominal → range overlaps | Pressure in band, nominal → range overlaps | "
               "Both ranges overlap separately | Confirmed joint matches |"),
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for layout, rows in [*layouts.items(), ("Uniform, Re ≥ 30,000", high_uniform), ("Total", sensitivity)]:
        coverage = [
            (sum(row["outputs"][key]["nominal_within_output_band"] for row in rows),
             sum(row["outputs"][key]["range_overlaps_output_band"] for row in rows))
            for key in WITH_PUBLISHED_OUTPUT_BANDS
        ]
        overlap = sum(all(row["outputs"][key]["range_overlaps_output_band"] for key in WITH_PUBLISHED_OUTPUT_BANDS)
                      for row in rows)
        confirmed = sum(row["joint_confirmed_offsets_in_expanded_uncertainties"] is not None for row in rows)
        lines.append(f"| {layout} | {len(rows)} | {coverage[0][0]} → {coverage[0][1]} | "
                     f"{coverage[1][0]} → {coverage[1][1]} | {overlap} | {confirmed} |")
    lines += ["", ("The sampled ranges and confirmed matches are deterministic sensitivity results. Input and output "
                   "covariances for these records are unavailable, so these counts have no joint coverage probability. "
                   "A failed search leaves open agreement between tested points. "
                   "[JCGM 100:2008, §5.2](https://doi.org/10.59161/JCGM100-2008E)"), "",
              "| Layout | Nominal PM9 mean-wall MAE | Mean distance to tested PM9 range | Worksheet PM9 flux applied along tube MAE |",
              "| --- | ---: | ---: | ---: |"]
    for layout, rows in layouts.items():
        wall_distance = mean(row["outputs"]["wall_mean_pm9_k"]["distance_from_reference_to_tested_range"] for row in rows)
        worksheet_mae = mean(abs(row["worksheet_pm9_flux_wall_residual_k"]) for row in rows)
        nominal = report["groups"][layout]["wall_mean_pm9_k"]["mae"]
        lines.append(f"| {layout} | {nominal:.3f} K | {wall_distance:.3f} K | {worksheet_mae:.3f} K |")
    lines += ["", ("The workbook gives no expanded band for the absolute PM9 mean-wall temperature. "
                   "The final column extends the worksheet's local circumferential mean PM9 heat flux over the heating "
                   "length. The pressure report separately infers total water heating directly from measured inlet "
                   "and outlet states. [Outlet-conditioned pressure and PM9](../kit_water_pressure/summary.md#pressure-and-pm9-after-matching-the-measured-outlet)")]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("verification/kit_water_rig"))
    parser.add_argument("--cells", type=int, default=48, choices=range(4, 501), metavar="4–500")
    parser.add_argument("--harmonics", type=int, default=72, choices=range(8, 129), metavar="8–128")
    parser.add_argument("--jobs", type=int, default=4, choices=range(1, 5))
    args = parser.parse_args()
    report = _run(args.cells, args.harmonics, args.jobs)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (args.output / "summary.md").write_text(_markdown(report), encoding="utf-8")
    print(f"Compared {len(report['runs'])} published KIT runs across three heating conditions.")


if __name__ == "__main__":
    main()
