"""Compare radial fluid-mode transfer with independent forced-flow evidence and KIT PM9."""

from __future__ import annotations

import json
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import replace
from math import cos, exp, fsum, log, pi, radians, sin, sqrt
from statistics import mean

from rocket_propulsion.heat_transfer.annular_wall import SectorHeatedWall
from rocket_propulsion.heat_transfer.convection import filonenko_friction_factor
from rocket_propulsion.heat_transfer.kit_water_rig import kit_heater_fluxes, kit_water_geometry
from rocket_propulsion.heat_transfer.tube_angular_film import (
    TubeAngularFilm,
    _kays_eddy_diffusivity_ratio,
    _pipe_eddy_viscosity_ratio,
    _pipe_wall_layer_eddy_diffusivity_ratio,
    fully_developed_tube_angular_film,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar
from scripts.kit_water_pressure_vv import FIXTURES, ROOT

OUTPUT = ROOT / "verification/kit_water_angular_film/evidence.json"
BASELINE = ROOT / "verification/kit_water_rig/evidence.json"
DNS_FIXTURE = FIXTURES / "antoranz_pipe_dns.json"
CHF_FIXTURE = FIXTURES / "pirozzoli_wei_pipe_chf.json"
SCHMIDT = "https://doi.org/10.1115/1.3450822"
HIGH_RE = 10_000.0
HARMONICS = 128
EddyLaw = Callable[[float, float, float], tuple[float, float]]


def _linear_interval(points: tuple, x: float) -> tuple[tuple, tuple, float]:
    index = min(len(points) - 1, max(1, bisect_right(points, x, key=lambda row: row[0])))
    left, right = points[index - 1:index + 1]
    weight = (x - left[0]) / (right[0] - left[0])
    return left, right, weight


def _dns_ratio_law(reference: dict) -> EddyLaw:
    ratios = tuple((log(y), log(ratio)) for y, ratio in
                   (*reference["figure_9_wall_units_and_tangential_to_radial_eddy_diffusivity_ratio"], (180.0, 1.0)))

    def law(_radius: float, y_plus: float, scalar_eddy: float) -> tuple[float, float]:
        distance = log(y_plus)
        if distance <= ratios[0][0]:
            ratio = exp(ratios[0][1] + ratios[0][0] - distance)
        else:
            left, right, weight = _linear_interval(ratios, min(distance, ratios[-1][0]))
            ratio = exp(left[1] + weight * (right[1] - left[1]))
        return scalar_eddy, scalar_eddy * ratio

    return law


def _dns_absolute_law(reference: dict) -> EddyLaw:
    re_tau = reference["friction_reynolds"]
    points = tuple((x, re_tau * radial, re_tau * tangent) for x, radial, tangent in
                   reference["figure_8_radius_and_radial_and_tangential_diffusivity_over_wall_velocity_times_radius"])
    common_at_axis = mean(points[0][1:])
    points = ((0.0, common_at_axis, common_at_axis), *points[1:])

    def law(radius: float, _distance: float, _scalar_eddy: float) -> tuple[float, float]:
        edge, radial, tangent = points[-1]
        if radius > edge:
            distance_ratio = (1.0 - radius) / (1.0 - edge)
            return radial * distance_ratio**2, tangent * distance_ratio
        left, right, weight = _linear_interval(points, radius)
        return left[1] + weight * (right[1] - left[1]), left[2] + weight * (right[2] - left[2])

    return law


def _wall_layer_law(re_tau: float, ratio_law: EddyLaw | None = None) -> EddyLaw:
    def law(radius: float, y_plus: float, _scalar: float) -> tuple[float, float]:
        radial = _pipe_wall_layer_eddy_diffusivity_ratio(y_plus, re_tau)
        if ratio_law is None:
            return radial, radial
        return ratio_law(radius, y_plus, radial)

    return law


def _pipe_chf_check(reference: dict) -> dict:
    results = []
    for case in reference["cases"]:
        re_tau, pr = case["friction_reynolds"], case["prandtl"]
        rows = []
        for y_plus, turbulent_flux, molecular_flux in case["rows"]:
            radius = 1.0 - y_plus / re_tau
            reference_eddy = turbulent_flux / (pr * molecular_flux)
            viscosity = _pipe_eddy_viscosity_ratio(radius, y_plus)
            rows.append({
                "y_plus": y_plus,
                "reference_radial_eddy_over_nu": reference_eddy,
                "kays": _kays_eddy_diffusivity_ratio(viscosity, pr),
                "wall_layer": _pipe_wall_layer_eddy_diffusivity_ratio(y_plus, re_tau),
            })
        metrics = {}
        for name, law in (("kays", None), ("wall_layer", _wall_layer_law(re_tau))):
            args = 1.0, 1.0, pr, re_tau, 1
            coarse, fine = (
                2.0 * fully_developed_tube_angular_film(
                    *args, radial_cells=cells, eddy_diffusivity_law=law,
                ).mean_w_m2_k
                for cells in (128, 256)
            )
            metrics[name] = {
                "mean_nusselt": fine,
                "nusselt_relative_error": fine / case["nusselt"] - 1.0,
                "nusselt_radial_refinement_change": abs(fine - coarse),
                "near_wall_log_mae": mean(
                    abs(log(row[name] / row["reference_radial_eddy_over_nu"]))
                    for row in rows if row["y_plus"] <= 25.0
                ),
                "core_log_mae": mean(
                    abs(log(row[name] / row["reference_radial_eddy_over_nu"]))
                    for row in rows if row["y_plus"] >= 0.2 * re_tau
                ),
            }
        results.append({
            "bulk_reynolds": case["bulk_reynolds"], "friction_reynolds": re_tau, "prandtl": pr,
            "reference_nusselt": case["nusselt"], "model_results": metrics, "radial_samples": rows,
        })
    return {"doi": reference["doi"], "cases": results}


def _dns_wall_temperature(film: TubeAngularFilm, angle: float, temperature_scale: float) -> float:
    # The wall flux has mean one and equals pi sin(theta) on the heated half.
    # This gives one sine mode and an even cosine spectrum.
    cosine = fsum(
        2.0 * cos(n * angle) / ((n**2 - 1.0) * film.harmonic_w_m2_k[n - 1])
        for n in range(2, len(film.harmonic_w_m2_k) + 1, 2)
    )
    delta = 1.0 / film.mean_w_m2_k + pi / 2.0 * sin(angle) / film.harmonic_w_m2_k[0] - cosine
    return temperature_scale * delta


def _dns_check(reference: dict, ratio_law: EddyLaw) -> dict:
    re_tau, prandtl = reference["friction_reynolds"], reference["molecular_prandtl"]
    data = reference["figure_5_angle_index_of_16_and_wall_temperature_over_friction_temperature"]
    angles = tuple(index * pi / 8.0 for index, _ in data)
    observed = tuple(value for _, value in data)
    absolute_law = _dns_absolute_law(reference)
    edge = reference["figure_8_radius_and_radial_and_tangential_diffusivity_over_wall_velocity_times_radius"][-1][0]
    distance = (1.0 - edge) * re_tau
    radial_edge, tangential_edge = absolute_law(edge, distance, 0.0)
    _, plotted_ratio = ratio_law(edge, distance, 1.0)

    def radial_profile_only(radius: float, y_plus: float, scalar: float) -> tuple[float, float]:
        radial, _ = absolute_law(radius, y_plus, scalar)
        return radial, radial

    cases = {}
    for name, law in (
        ("scalar_kays", None), ("dns_ratio_on_kays", ratio_law),
        ("dns_radial_profile_only", radial_profile_only), ("dns_directional_profiles", absolute_law),
        ("wall_layer", _wall_layer_law(re_tau)), ("dns_ratio_on_wall_layer", _wall_layer_law(re_tau, ratio_law)),
    ):
        traces = []
        for cells in (128, 256):
            film = fully_developed_tube_angular_film(
                1.0, 1.0, prandtl, re_tau, HARMONICS, radial_cells=cells, eddy_diffusivity_law=law,
            )
            traces.append(tuple(_dns_wall_temperature(film, angle, re_tau * prandtl) for angle in angles))
        fine = traces[-1]
        errors = tuple(a - b for a, b in zip(fine, observed, strict=True))
        bias = mean(errors)
        cases[name] = {"predicted_wall_temperature_over_friction_temperature": fine,
                       "wall_mae_over_friction_temperature": mean(map(abs, errors)),
                       "wall_mean_bias_over_friction_temperature": bias,
                       "centered_profile_mae_over_friction_temperature": mean(abs(error - bias) for error in errors),
                       "heated_midpoint": fine[4], "unheated_midpoint": fine[12],
                       "max_radial_refinement_change": max(abs(a - b) for a, b in zip(*traces, strict=True))}
    return {"source": reference["doi"], "case": reference["case"], "friction_reynolds": re_tau, "prandtl": prandtl,
            "observed_wall_temperature_over_friction_temperature": observed,
            "near_wall_curve_crosscheck": {
                "wall_distance_plus": distance, "ratio_from_figure_8": tangential_edge / radial_edge,
                "ratio_from_figure_9": plotted_ratio,
            },
            "model_results": cases}


def _friction_reynolds(reynolds: float) -> float:
    return 0.5 * reynolds * sqrt(filonenko_friction_factor(reynolds).value / 8.0)


def _schmidt_forced(ratio_law: EddyLaw) -> list[dict]:
    radius, prandtl = 0.0307 / 2.0, 3.6
    # Use unit molecular conductivity and unit heat flux on the hot half:
    # both cancel in the normalized temperature and Nusselt number.
    half_arc = radians(80.0)
    records = []
    for reynolds in (10_300.0, 20_600.0, 43_000.0):
        re_tau = _friction_reynolds(reynolds)
        results = []
        for cells, law in ((128, None), (256, None), (256, ratio_law)):
            film = fully_developed_tube_angular_film(radius, 1.0, prandtl, re_tau, HARMONICS, radial_cells=cells,
                                                    eddy_diffusivity_law=law)
            mean_delta = 0.5 / film.mean_w_m2_k
            modes = tuple(2.0 * sin(n * pi / 2.0) / (pi * n * h)
                          for n, h in enumerate(film.harmonic_w_m2_k, 1))
            heated_delta = mean_delta + fsum(term * sin(n * half_arc) / (n * half_arc) for n, term in enumerate(modes, 1))
            opposing_delta = mean_delta + fsum((-1)**n * term for n, term in enumerate(modes, 1))
            results.append((opposing_delta / heated_delta, 2.0 * radius / heated_delta))
        records.append({"re": reynolds, "pr": prandtl, "predicted_opposing_midpoint_ratio": results[1][0],
                        "predicted_heated_arc_nusselt": results[1][1],
                        "radial_refinement_max_midpoint_change": abs(results[0][0] - results[1][0]),
                        "dns_ratio_opposing_midpoint_ratio": results[2][0], "dns_ratio_heated_arc_nusselt": results[2][1]})
    return records


def _metrics(rows: list[dict], key: str) -> dict:
    return {
        "runs": len(rows),
        "profile_mae": mean(row[key]["profile_mae"] for row in rows),
        "centered_profile_mae": mean(row[key]["centered_profile_mae"] for row in rows),
        "opposing_midpoint_mae": mean(abs(row[key]["midpoint"] - row["observed_midpoint"]) for row in rows),
        "midpoint_below_bulk": sum(row[key]["midpoint"] < 0.0 for row in rows),
        "midpoint_inside_reported_band": sum(
            abs(row[key]["midpoint"] - row["observed_midpoint"]) <= row["observed_midpoint_band"] for row in rows
        ),
    }


def _kit(ratio_law: EddyLaw) -> dict:
    fixture = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    archived = {(row["layout"], row["source_row"]): row for row in baseline["runs"]}
    geometry = kit_water_geometry()
    diameter = geometry.inner_diameter_m
    radius = diameter / 2.0
    isobar = wall_fluid_isobar("water", baseline["inlet_pressure_assumption_pa"])
    records, midpoint_margins, refinement_changes = [], [], []
    for source in fixture["runs"]:
        layout = source["layout"]
        previous = archived[layout, source["row"]]
        bulk = previous["pm9_model_bulk_temperature_k"]
        water = isobar.at_temperature(bulk)
        reynolds = 4.0 * source["mass_flow_kg_s"] / (pi * diameter * water.viscosity_pa_s)
        observed = source["wall_theta"]
        index = 9 if layout == "top" else 3
        margin = observed[index] - source["wall_theta_expanded_uncertainty"][index]
        midpoint_margins.append(margin)
        if reynolds < HIGH_RE:
            continue
        re_tau = _friction_reynolds(reynolds)
        arguments = radius, water.conductivity_w_m_k, water.prandtl_number, re_tau, HARMONICS
        film = fully_developed_tube_angular_film(*arguments)
        wall = SectorHeatedWall(
            geometry.wall_thickness_m, previous["pm9_wall_conductivity_w_m_k"],
            kit_heater_fluxes(layout, source["nominal_flux_w_m2"]),
            sector_gap_degrees=geometry.nominal_heater_gap_degrees,
            angular_film_coefficients_w_m2_k=film.harmonic_w_m2_k,
        )
        angles = tuple(point["angle_deg"] for point in previous["angles"])
        prior = tuple(point["normalized_temperature"]["prediction"] for point in previous["angles"])

        def normalized_profile(closure: SectorHeatedWall, mean_film: float, harmonics: int,
                               angles: tuple[float, ...] = angles, bulk: float = bulk) -> tuple[float, ...]:
            profile = closure.temperatures_at(
                radius, bulk, mean_film, angles, depth_from_inner_surface_m=0.0, harmonics=harmonics,
            )
            delta = closure.mean_applied_flux_w_m2 / mean_film
            return tuple((point.temperature_k - bulk) / delta for point in profile)

        radial = normalized_profile(wall, film.mean_w_m2_k, HARMONICS)
        held_mean = normalized_profile(wall, previous["pm9_mean_film_w_m2_k"], HARMONICS)
        mean_delta = wall.mean_applied_flux_w_m2 / film.mean_w_m2_k
        fine = fully_developed_tube_angular_film(*arguments, radial_cells=256)
        fine_wall = replace(wall, angular_film_coefficients_w_m2_k=fine.harmonic_w_m2_k)
        refined_radial = normalized_profile(fine_wall, fine.mean_w_m2_k, HARMONICS)
        directional = fully_developed_tube_angular_film(*arguments, eddy_diffusivity_law=ratio_law)
        directional_wall = replace(wall, angular_film_coefficients_w_m2_k=directional.harmonic_w_m2_k)
        directional_profile = normalized_profile(directional_wall, directional.mean_w_m2_k, HARMONICS)
        directional_held_mean = normalized_profile(directional_wall, previous["pm9_mean_film_w_m2_k"], HARMONICS)
        directional_fine = fully_developed_tube_angular_film(*arguments, radial_cells=256, eddy_diffusivity_law=ratio_law)
        directional_fine_wall = replace(wall, angular_film_coefficients_w_m2_k=directional_fine.harmonic_w_m2_k)
        refined_directional = normalized_profile(directional_fine_wall, directional_fine.mean_w_m2_k, HARMONICS)
        wall_layer = fully_developed_tube_angular_film(*arguments, eddy_diffusivity_law=_wall_layer_law(re_tau))
        wall_layer_wall = replace(wall, angular_film_coefficients_w_m2_k=wall_layer.harmonic_w_m2_k)
        combined_law = _wall_layer_law(re_tau, ratio_law)
        combined = fully_developed_tube_angular_film(*arguments, eddy_diffusivity_law=combined_law)
        combined_wall = replace(wall, angular_film_coefficients_w_m2_k=combined.harmonic_w_m2_k)
        combined_fine = fully_developed_tube_angular_film(*arguments, radial_cells=256, eddy_diffusivity_law=combined_law)
        combined_fine_wall = replace(wall, angular_film_coefficients_w_m2_k=combined_fine.harmonic_w_m2_k)
        combined_profile = normalized_profile(combined_wall, combined.mean_w_m2_k, HARMONICS)
        refined_combined = normalized_profile(combined_fine_wall, combined_fine.mean_w_m2_k, HARMONICS)
        cess_directional = fully_developed_tube_angular_film(
            *arguments, eddy_diffusivity_law=ratio_law, momentum_model="cess",
        )
        cess_directional_wall = replace(wall, angular_film_coefficients_w_m2_k=cess_directional.harmonic_w_m2_k)
        cess_combined = fully_developed_tube_angular_film(*arguments, eddy_diffusivity_law=combined_law, momentum_model="cess")
        cess_combined_wall = replace(wall, angular_film_coefficients_w_m2_k=cess_combined.harmonic_w_m2_k)
        coarse_angular = normalized_profile(wall, film.mean_w_m2_k, HARMONICS // 2)
        wall_layer_change = max(abs(a - b) for a, b in zip(combined_profile, refined_combined, strict=True))
        refinement_changes.append((max(abs(a - b) for a, b in zip(radial, refined_radial, strict=True)),
                                   max(abs(a - b) for a, b in zip(radial, coarse_angular, strict=True)),
                                   max(abs(a - b) for a, b in zip(directional_profile, refined_directional, strict=True)),
                                   wall_layer_change))
        bare_modes = wall.applied_flux_modes(HARMONICS)
        theta = radians(angles[index])
        bare_at_midpoint = 1.0 + fsum((a * cos(n * theta) + b * sin(n * theta)) / h / mean_delta
                                     for n, ((a, b), h) in enumerate(zip(bare_modes, film.harmonic_w_m2_k, strict=True), 1))
        record = {"layout": layout, "row": source["row"], "local_re": reynolds, "local_pr": water.prandtl_number,
                  "local_friction_re": re_tau, "observed_midpoint": observed[index],
                  "observed_midpoint_band": source["wall_theta_expanded_uncertainty"][index],
                  "radial_model_without_wall_midpoint": bare_at_midpoint,
                  "wall_layer_relative_mean_film_change_from_cess": cess_combined.mean_w_m2_k / combined.mean_w_m2_k - 1.0,
                  "wall_layer_relative_harmonic_film_change_from_cess": max(
                      abs(a / b - 1.0) for a, b in zip(cess_combined.harmonic_w_m2_k, combined.harmonic_w_m2_k, strict=True)
                  )}
        for tag, model in (("existing", prior), ("radial_model", radial), ("radial_modes_held_mean", held_mean),
                           ("dns_ratio_model", directional_profile), ("dns_ratio_held_mean", directional_held_mean),
                           ("wall_layer_model", normalized_profile(wall_layer_wall, wall_layer.mean_w_m2_k, HARMONICS)),
                           ("wall_layer_dns_ratio_model", combined_profile),
                           ("cess_kays_dns_ratio_model", normalized_profile(
                               cess_directional_wall, cess_directional.mean_w_m2_k, HARMONICS,
                           )),
                           ("cess_wall_layer_dns_ratio_model", normalized_profile(
                               cess_combined_wall, cess_combined.mean_w_m2_k, HARMONICS,
                           )),
                           ("wall_layer_dns_ratio_held_mean", normalized_profile(
                               combined_wall, previous["pm9_mean_film_w_m2_k"], HARMONICS,
                           ))):
            errors = tuple(a - b for a, b in zip(model, observed, strict=True))
            bias = mean(errors)
            record[tag] = {"profile_mae": mean(map(abs, errors)),
                           "centered_profile_mae": mean(abs(error - bias) for error in errors), "midpoint": model[index]}
        records.append(record)
    return {
        "source": fixture["source"]["doi"], "minimum_local_re_for_forced_comparison": HIGH_RE,
        "all_half_heated_runs": len(midpoint_margins),
        "midpoints_above_bulk_outside_band": sum(margin > 0.0 for margin in midpoint_margins),
        "minimum_midpoint_lower_bound": min(midpoint_margins),
        "existing": _metrics(records, "existing"), "radial_model": _metrics(records, "radial_model"),
        "radial_modes_held_mean": _metrics(records, "radial_modes_held_mean"),
        "dns_ratio_model": _metrics(records, "dns_ratio_model"),
        "dns_ratio_held_mean": _metrics(records, "dns_ratio_held_mean"),
        "wall_layer_model": _metrics(records, "wall_layer_model"),
        "wall_layer_dns_ratio_model": _metrics(records, "wall_layer_dns_ratio_model"),
        "wall_layer_dns_ratio_held_mean": _metrics(records, "wall_layer_dns_ratio_held_mean"),
        "cess_kays_dns_ratio_model": _metrics(records, "cess_kays_dns_ratio_model"),
        "cess_wall_layer_dns_ratio_model": _metrics(records, "cess_wall_layer_dns_ratio_model"),
        "wall_layer_maximum_relative_mean_film_change_from_cess": max(
            abs(row["wall_layer_relative_mean_film_change_from_cess"]) for row in records
        ),
        "wall_layer_maximum_relative_harmonic_film_change_from_cess": max(
            row["wall_layer_relative_harmonic_film_change_from_cess"] for row in records
        ),
        "local_pr_range": [min(row["local_pr"] for row in records), max(row["local_pr"] for row in records)],
        "local_friction_re_range": [min(row["local_friction_re"] for row in records), max(row["local_friction_re"] for row in records)],
        "radial_model_without_wall_midpoints_below_bulk": sum(row["radial_model_without_wall_midpoint"] < 0.0 for row in records),
        "largest_normalized_change_from_radial_refinement": max(row[0] for row in refinement_changes),
        "largest_normalized_change_from_angular_refinement": max(row[1] for row in refinement_changes),
        "dns_ratio_largest_normalized_change_from_radial_refinement": max(row[2] for row in refinement_changes),
        "wall_layer_ratio_largest_normalized_change_from_radial_refinement": max(row[3] for row in refinement_changes),
        "runs": records,
    }


def verify() -> dict:
    reference = json.loads(DNS_FIXTURE.read_text(encoding="utf-8"))
    uniform_flux = json.loads(CHF_FIXTURE.read_text(encoding="utf-8"))
    ratio_law = _dns_ratio_law(reference)
    return {"uniform_flux_dns_check": _pipe_chf_check(uniform_flux),
            "schmidt_sparrow_experiment": SCHMIDT, "forced_inner_flux_comparison": _schmidt_forced(ratio_law),
            "dns_check": _dns_check(reference, ratio_law), "kit": _kit(ratio_law)}


if __name__ == "__main__":
    report = verify()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report["kit"].items() if key != "runs"}, indent=2))
