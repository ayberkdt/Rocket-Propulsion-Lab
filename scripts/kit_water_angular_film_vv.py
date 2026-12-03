"""Compare radial fluid-mode transfer with independent forced-flow evidence and KIT PM9."""

from __future__ import annotations

import json
from dataclasses import replace
from math import cos, fsum, pi, radians, sin, sqrt
from statistics import mean

from rocket_propulsion.heat_transfer.annular_wall import SectorHeatedWall
from rocket_propulsion.heat_transfer.convection import filonenko_friction_factor
from rocket_propulsion.heat_transfer.kit_water_rig import kit_heater_fluxes, kit_water_geometry
from rocket_propulsion.heat_transfer.tube_angular_film import fully_developed_tube_angular_film
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar
from scripts.kit_water_pressure_vv import FIXTURES, ROOT

OUTPUT = ROOT / "verification/kit_water_angular_film/evidence.json"
BASELINE = ROOT / "verification/kit_water_rig/evidence.json"
SCHMIDT = "https://doi.org/10.1115/1.3450822"
HIGH_RE = 10_000.0
HARMONICS = 128


def _friction_reynolds(reynolds: float) -> float:
    return 0.5 * reynolds * sqrt(filonenko_friction_factor(reynolds).value / 8.0)


def _schmidt_forced() -> list[dict]:
    radius, prandtl = 0.0307 / 2.0, 3.6
    # Use unit molecular conductivity and unit heat flux on the hot half:
    # both cancel in the normalized temperature and Nusselt number.
    half_arc = radians(80.0)
    records = []
    for reynolds in (10_300.0, 20_600.0, 43_000.0):
        re_tau = _friction_reynolds(reynolds)
        results = []
        for cells in (128, 256):
            film = fully_developed_tube_angular_film(radius, 1.0, prandtl, re_tau, HARMONICS, radial_cells=cells)
            mean_delta = 0.5 / film.mean_w_m2_k
            modes = tuple(2.0 * sin(n * pi / 2.0) / (pi * n * h)
                          for n, h in enumerate(film.harmonic_w_m2_k, 1))
            heated_delta = mean_delta + fsum(term * sin(n * half_arc) / (n * half_arc) for n, term in enumerate(modes, 1))
            opposing_delta = mean_delta + fsum((-1)**n * term for n, term in enumerate(modes, 1))
            results.append((opposing_delta / heated_delta, 2.0 * radius / heated_delta))
        records.append({"re": reynolds, "pr": prandtl, "predicted_opposing_midpoint_ratio": results[-1][0],
                        "predicted_heated_arc_nusselt": results[-1][1],
                        "radial_refinement_max_midpoint_change": abs(results[0][0] - results[1][0])})
    return records


def _metrics(rows: list[dict], key: str) -> dict:
    return {
        "runs": len(rows),
        "profile_mae": mean(row[key]["profile_mae"] for row in rows),
        "opposing_midpoint_mae": mean(abs(row[key]["midpoint"] - row["observed_midpoint"]) for row in rows),
        "midpoint_below_bulk": sum(row[key]["midpoint"] < 0.0 for row in rows),
        "midpoint_inside_reported_band": sum(
            abs(row[key]["midpoint"] - row["observed_midpoint"]) <= row["observed_midpoint_band"] for row in rows
        ),
    }


def _kit() -> dict:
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
        film = fully_developed_tube_angular_film(
            radius, water.conductivity_w_m_k, water.prandtl_number, _friction_reynolds(reynolds), HARMONICS,
        )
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
        fine = fully_developed_tube_angular_film(
            radius, water.conductivity_w_m_k, water.prandtl_number, _friction_reynolds(reynolds), HARMONICS, radial_cells=256,
        )
        fine_wall = replace(wall, angular_film_coefficients_w_m2_k=fine.harmonic_w_m2_k)
        refined_radial = normalized_profile(fine_wall, fine.mean_w_m2_k, HARMONICS)
        coarse_angular = normalized_profile(wall, film.mean_w_m2_k, HARMONICS // 2)
        refinement_changes.append((max(abs(a - b) for a, b in zip(radial, refined_radial, strict=True)),
                                   max(abs(a - b) for a, b in zip(radial, coarse_angular, strict=True))))
        bare_modes = wall.applied_flux_modes(HARMONICS)
        theta = radians(angles[index])
        bare_at_midpoint = 1.0 + fsum((a * cos(n * theta) + b * sin(n * theta)) / h / mean_delta
                                     for n, ((a, b), h) in enumerate(zip(bare_modes, film.harmonic_w_m2_k, strict=True), 1))
        record = {"layout": layout, "row": source["row"], "local_re": reynolds, "observed_midpoint": observed[index],
                  "observed_midpoint_band": source["wall_theta_expanded_uncertainty"][index],
                  "radial_model_without_wall_midpoint": bare_at_midpoint}
        for tag, model in (("existing", prior), ("radial_model", radial), ("radial_modes_held_mean", held_mean)):
            record[tag] = {"profile_mae": mean(abs(a - b) for a, b in zip(model, observed, strict=True)),
                           "midpoint": model[index]}
        records.append(record)
    return {
        "source": fixture["source"]["doi"], "minimum_local_re_for_forced_comparison": HIGH_RE,
        "all_half_heated_runs": len(midpoint_margins),
        "midpoints_above_bulk_outside_band": sum(margin > 0.0 for margin in midpoint_margins),
        "minimum_midpoint_lower_bound": min(midpoint_margins),
        "existing": _metrics(records, "existing"), "radial_model": _metrics(records, "radial_model"),
        "radial_modes_held_mean": _metrics(records, "radial_modes_held_mean"),
        "radial_model_without_wall_midpoints_below_bulk": sum(row["radial_model_without_wall_midpoint"] < 0.0 for row in records),
        "largest_normalized_change_from_radial_refinement": max(row[0] for row in refinement_changes),
        "largest_normalized_change_from_angular_refinement": max(row[1] for row in refinement_changes),
        "runs": records,
    }


def verify() -> dict:
    return {"schmidt_sparrow_experiment": SCHMIDT, "forced_inner_flux_comparison": _schmidt_forced(), "kit": _kit()}


if __name__ == "__main__":
    report = verify()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report["kit"].items() if key != "runs"}, indent=2))
