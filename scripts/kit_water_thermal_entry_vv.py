"""Compare thermal entrance modes with a published pipe benchmark and KIT PM9."""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable, Sequence
from dataclasses import replace
from math import cos, fsum, pi, radians, sin
from pathlib import Path
from statistics import mean

from rocket_propulsion.examples.kit_water.rig import (
    KITGeometry,
    kit_heater_fluxes,
    kit_water_geometry,
)
from rocket_propulsion.examples.kit_water.tube_angular_film import _cess_pipe_eddy_viscosity_ratio
from rocket_propulsion.examples.kit_water.tube_thermal_entry import (
    TubeThermalEntryPoint,
    tube_thermal_entry_step,
)
from rocket_propulsion.heat_transfer.annular_wall import SectorHeatedWall
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar
from scripts.kit_water_angular_film_vv import (
    BASELINE,
    DNS_FIXTURE,
    HIGH_RE,
    EddyLaw,
    _dns_ratio_law,
    _friction_reynolds,
    _metrics,
    _wall_layer_law,
)
from scripts.kit_water_pressure_vv import FIXTURES, ROOT
from scripts.neuhauser_conjugate_pipe_vv import REFERENCE as CHT_FIXTURE
from scripts.neuhauser_conjugate_pipe_vv import _published_prandtl_law
from scripts.straub_pipe_angular_film_vv import DOI as STRAUB_DOI
from scripts.straub_pipe_angular_film_vv import SHA256 as STRAUB_SHA256
from scripts.straub_pipe_angular_film_vv import _diffusivity_law, _open_archive, _read_table

REFERENCE = FIXTURES / "neuhauser_tube_entry.json"
OUTPUT = ROOT / "verification/kit_water_angular_film/thermal_entry_evidence.json"
OBSERVATION_OUTPUT = OUTPUT.with_name("thermal_entry_observation_evidence.json")
COUNT = 32


def _local_nusselt(point: TubeThermalEntryPoint, order: int) -> float:
    return 2.0 / (point.wall_temperature_per_outer_flux_m2_k_w[order]
                  - point.flow_weighted_temperature_per_outer_flux_m2_k_w[order])


def _one_percent_entry(points: tuple[TubeThermalEntryPoint, ...], order: int) -> float:
    asymptote = _local_nusselt(points[-1], order)
    errors = tuple(abs(_local_nusselt(point, order) / asymptote - 1.0) for point in points)
    last = max((i for i, error in enumerate(errors) if error > 0.01), default=-1)
    if last < 0:
        return points[0].distance_m
    weight = (errors[last] - 0.01) / (errors[last] - errors[last + 1])
    return points[last].distance_m + weight * (points[last + 1].distance_m - points[last].distance_m)


def _straub_fields(archive: Path) -> dict[int, EddyLaw]:
    fields = {}
    with _open_archive(archive) as source:
        for reynolds, folder in ((5300, "Reb5300_DNS"), (19000, "Reb19000")):
            rows = ((0.0, 0.0, 0.0), *_read_table(source, f"{folder}/halfsin071/alphat_avg.dat")[1:])
            fields[reynolds] = _diffusivity_law(rows, rows)
    return fields


def _external(reference: dict, thermal_profiles: dict, straub_fields: dict[int, EddyLaw]) -> list[dict]:
    cases = []
    for case in reference["cases"]:
        reynolds, prandtl, re_tau = (case[key] for key in ("bulk_reynolds", "prandtl", "nominal_friction_reynolds"))
        locations = (*range(1, 501), 800, 1500)
        variants: dict[str, tuple[EddyLaw | None, Callable[[int, float, float, float], tuple[float, float]] | None]] = {
            "cess_kays": (None, None),
        }
        if prandtl == 0.71:
            variants["cess_straub_developed_diffusivity"] = (straub_fields[reynolds], None)
        if reynolds == 5300 and prandtl == 0.71:
            def cess(radius: float, y_plus: float, tau: float = re_tau) -> float:
                return _cess_pipe_eddy_viscosity_ratio(radius, y_plus, tau)

            variants["cess_published_angular_prandtl"] = (None, _published_prandtl_law(thermal_profiles, re_tau, viscosity_law=cess))
        solutions = {
            name: tube_thermal_entry_step(
                1.0, 1.0, prandtl, reynolds, re_tau, locations, harmonics=2, radial_cells=192, momentum_model="cess",
                eddy_diffusivity_law=law, harmonic_eddy_diffusivity_law=modal_law,
            )
            for name, (law, modal_law) in variants.items()
        }
        modes = []
        for mode in case["modes"]:
            order = mode["order"]
            records = {}
            for name, profile in solutions.items():
                samples = [(x, nu, _local_nusselt(profile[x - 1], order)) for x, nu in mode["z_over_r_and_local_nusselt"]]
                records[name] = {
                    "samples": samples,
                    "mean_absolute_relative_nusselt_error": mean(abs(predicted / observed - 1.0)
                                                                  for _, observed, predicted in samples),
                    "one_percent_entry_z_over_r": _one_percent_entry(profile, order),
                    "asymptotic_nusselt": _local_nusselt(profile[-1], order),
                }
            modes.append({"order": order, "reference_one_percent_entry_z_over_r": mode["reference_one_percent_entry_z_over_r"],
                          "models": records})
        cases.append({"bulk_reynolds": reynolds, "prandtl": prandtl, "modes": modes})
    return cases


def _angular_temperature(response: tuple[float, ...], coefficients: tuple[tuple[float, float], ...],
                         angles: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(
        fsum((a * cos(order * angle) + b * sin(order * angle)) * response[order]
             for order, (a, b) in enumerate(coefficients, 1))
        for angle in angles
    )


def _profile(point: TubeThermalEntryPoint, mean_flux: float, coefficients: tuple[tuple[float, float], ...],
             angles: tuple[float, ...]) -> tuple[float, ...]:
    wall = point.wall_temperature_per_outer_flux_m2_k_w
    mean_excess = mean_flux * (wall[0] - point.flow_weighted_temperature_per_outer_flux_m2_k_w[0])
    return tuple(1.0 + value / mean_excess for value in _angular_temperature(wall, coefficients, angles))


def _profile_error(predicted: tuple[float, ...], measured: Sequence[float], index: int) -> dict:
    error = tuple(a - b for a, b in zip(predicted, measured, strict=True))
    bias = mean(error)
    return {"profile_mae": mean(map(abs, error)),
            "centered_profile_mae": mean(abs(value - bias) for value in error), "midpoint": predicted[index]}


def _reduced_profile(reducer: SectorHeatedWall, radius: float, depth: float, junction: tuple[float, ...],
                     bulk: float, *, modes: int = 5) -> tuple[float, ...]:
    inner = reducer.reduce_uniform_sensor_ring(radius, depth, junction, modes=modes).inner_surfaces_k
    excess = mean(inner) - bulk
    return tuple((temperature - bulk) / excess for temperature in inner)


def _virtual_junction(point: TubeThermalEntryPoint, wall: SectorHeatedWall, bulk: float,
                      angles: tuple[float, ...]) -> tuple[float, ...]:
    probe = point.probe_temperature_per_outer_flux_m2_k_w
    assert probe is not None
    excess = wall.mean_applied_flux_w_m2 * (probe[0] - point.flow_weighted_temperature_per_outer_flux_m2_k_w[0])
    return tuple(bulk + excess + value for value in
                 _angular_temperature(probe, wall.applied_flux_modes(len(probe) - 1), angles))


def _observation(point: TubeThermalEntryPoint, wall: SectorHeatedWall, radius: float, depth: float, source: dict,
                 bulk: float, angles: tuple[float, ...], direct: tuple[float, ...], midpoint: int) -> dict:
    mean_flux = wall.mean_applied_flux_w_m2
    junction = _virtual_junction(point, wall, bulk, angles)
    nominal = source["nominal_flux_w_m2"]
    calorimetric = source["calorimetric_flux_w_m2"]
    scale = calorimetric / mean_flux
    half = (nominal, 0.0) if source["layout"] == "top" else (0.0, nominal)
    two_edges = replace(wall, sector_heat_flux_inner_reference_w_m2=half)
    two_edges_calorimetry = replace(two_edges, sector_heat_flux_inner_reference_w_m2=tuple(q * scale for q in half))
    profiles = {
        "direct": direct,
        "direct_two_edges": _profile(point, mean_flux, two_edges.applied_flux_modes(COUNT), angles),
        "matched_geometry_five_modes": _reduced_profile(wall, radius, depth, junction, bulk),
        "two_edges_nominal_flux": _reduced_profile(two_edges, radius, depth, junction, bulk),
        "two_edges_calorimetric_flux": _reduced_profile(two_edges_calorimetry, radius, depth, junction, bulk),
    }
    nominal_midpoint = profiles["two_edges_nominal_flux"][midpoint]
    excess = mean_flux * (point.wall_temperature_per_outer_flux_m2_k_w[0]
                          - point.flow_weighted_temperature_per_outer_flux_m2_k_w[0])
    return {
        "nominal_mean_flux_w_m2": mean_flux,
        "calorimetric_mean_flux_w_m2": calorimetric,
        "virtual_junction_k": junction,
        "mean_bore_excess_k": excess,
        "observed_mean_bore_excess_k": source["inner_wall_mean_k"] - source["reconstructed_bulk_pm9_k"],
        "calorimetric_forward_mean_bore_excess_k": scale * excess,
        "reduction_geometry_midpoint_shift": nominal_midpoint - profiles["matched_geometry_five_modes"][midpoint],
        "reduction_calorimetric_midpoint_shift": profiles["two_edges_calorimetric_flux"][midpoint] - nominal_midpoint,
        "profiles": {
            name: {**_profile_error(profile, source["wall_theta"], midpoint),
                   "mean_absolute_shift_from_direct": mean(abs(a - b) for a, b in zip(profile, direct, strict=True)),
                   "midpoint_shift_from_direct": profile[midpoint] - direct[midpoint]}
            for name, profile in profiles.items()
        },
    }


def _kit_inputs(reference: dict, geometry: KITGeometry) -> list[tuple]:
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    old = {(row["layout"], row["source_row"]): row for row in baseline["runs"]}
    radius = geometry.inner_diameter_m / 2.0
    water = wall_fluid_isobar("water", baseline["inlet_pressure_assumption_pa"])
    inputs = []
    for reference_row in reference["runs"]:
        prior = old[reference_row["layout"], reference_row["row"]]
        fluid = water.at_temperature(prior["pm9_model_bulk_temperature_k"])
        reynolds = 2.0 * reference_row["mass_flow_kg_s"] / (pi * radius * fluid.viscosity_pa_s)
        if reynolds >= HIGH_RE:
            inputs.append((reynolds, fluid, reference_row, prior))
    return inputs


def _kit(ratio: EddyLaw, *, observation_only: bool = False) -> dict:
    reference = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))
    geometry = kit_water_geometry()
    radius = geometry.inner_diameter_m / 2.0
    pm9 = geometry.wall_planes[8].from_heating_start_m
    depth = geometry.nominal_thermocouple_depth_from_inner_m
    far = 1600.0 * radius
    inputs = _kit_inputs(reference, geometry)
    by_flow = sorted(inputs, key=lambda item: item[0])
    refinement_cases = {(item[2]["layout"], item[2]["row"]) for item in (*by_flow[:2], *by_flow[-2:])}
    records = []
    for reynolds, fluid, source, prior in inputs:
        re_tau = _friction_reynolds(reynolds)
        law = _wall_layer_law(re_tau, ratio)
        wall = SectorHeatedWall(
            geometry.wall_thickness_m, prior["pm9_wall_conductivity_w_m_k"], kit_heater_fluxes(source["layout"], source["nominal_flux_w_m2"]),
            sector_gap_degrees=geometry.nominal_heater_gap_degrees,
        )
        stations = (pm9,) if observation_only else (pm9, far)
        args = radius, fluid.conductivity_w_m_k, fluid.prandtl_number, reynolds, re_tau, stations
        options = {"momentum_model": "cess", "wall_thickness_m": wall.thickness_m,
                   "wall_conductivity_w_m_k": wall.conductivity_w_m_k, "eddy_diffusivity_law": law,
                   "wall_probe_depth_m": depth if observation_only else None}
        points = tube_thermal_entry_step(*args, **options, harmonics=COUNT)
        angles = tuple(radians(point["angle_deg"]) for point in prior["angles"])
        modes = wall.applied_flux_modes(COUNT)
        mean_flux = wall.mean_applied_flux_w_m2
        profiles = tuple(_profile(point, mean_flux, modes, angles) for point in points)
        index = 9 if source["layout"] == "top" else 3
        measured = source["wall_theta"]
        if observation_only:
            record = _observation(points[0], wall, radius, depth, source, prior["pm9_model_bulk_temperature_k"],
                                  angles, profiles[0], index)
            records.append({"layout": source["layout"], "row": source["row"], "local_re": reynolds,
                            "observed_midpoint": measured[index],
                            "observed_midpoint_band": source["wall_theta_expanded_uncertainty"][index], **record})
            continue
        developing, fully_developed = points
        from_key = source["layout"], source["row"]
        row = {
            "layout": from_key[0], "row": from_key[1], "local_re": reynolds, "local_pr": fluid.prandtl_number,
            "first_wall_harmonic_fraction_of_developed": developing.wall_temperature_per_outer_flux_m2_k_w[1]
            / fully_developed.wall_temperature_per_outer_flux_m2_k_w[1],
            "relative_bulk_energy_residual": abs(developing.flow_weighted_temperature_per_outer_flux_m2_k_w[0]
                                                 * fluid.conductivity_w_m_k * reynolds * fluid.prandtl_number / (4.0 * pm9) - 1.0),
            "observed_midpoint": measured[index], "observed_midpoint_band": source["wall_theta_expanded_uncertainty"][index],
        }
        for key, predicted in zip(("developing", "fully_developed"), profiles, strict=True):
            row[key] = _profile_error(predicted, measured, index)
        if from_key in refinement_cases:
            refined = tube_thermal_entry_step(*args, **options, harmonics=COUNT * 2, radial_cells=256)[0]
            profile = _profile(refined, mean_flux, wall.applied_flux_modes(COUNT * 2), angles)
            row["maximum_refined_profile_change"] = max(abs(a - b) for a, b in zip(profile, profiles[0], strict=True))
        records.append(row)
    if observation_only:
        return _observation_summary(records, depth, reference["source"])
    fractions = [row["first_wall_harmonic_fraction_of_developed"] for row in records]
    return {
        "source": reference["source"]["doi"], "pm9_distance_over_radius": pm9 / radius, "asymptote_distance_over_radius": far / radius,
        "first_wall_harmonic_fraction_range": [min(fractions), max(fractions)],
        "developing": _metrics(records, "developing"), "fully_developed": _metrics(records, "fully_developed"),
        "maximum_relative_bulk_energy_residual": max(row["relative_bulk_energy_residual"] for row in records),
        "maximum_refined_profile_change": max(row.get("maximum_refined_profile_change", 0.0) for row in records),
        "runs": records,
    }


def _observation_summary(records: list[dict], depth: float, source: dict) -> dict:
    profiles = records[0]["profiles"]
    flux_changes = [row["calorimetric_mean_flux_w_m2"] / row["nominal_mean_flux_w_m2"] - 1.0 for row in records]
    return {
        "source": source["doi"],
        "workbook_sha256": source["workbook_sha256"],
        "probe_depth_m": depth,
        "fourier_reduction_order": 5,
        "calorimetric_relative_to_nominal_flux_change_range": [min(flux_changes), max(flux_changes)],
        "maximum_reduction_midpoint_shift": {
            key: max(abs(row[key]) for row in records)
            for key in ("reduction_geometry_midpoint_shift", "reduction_calorimetric_midpoint_shift")
        },
        "mean_bore_excess_mae_k": {
            key: mean(abs(row[key] - row["observed_mean_bore_excess_k"]) for row in records)
            for key in ("mean_bore_excess_k", "calorimetric_forward_mean_bore_excess_k")
        },
        "profiles": {
            name: {
                **_metrics([{**row, name: row["profiles"][name]} for row in records], name),
                "mean_absolute_shift_from_direct": mean(row["profiles"][name]["mean_absolute_shift_from_direct"]
                                                        for row in records),
                "maximum_absolute_midpoint_shift_from_direct": max(
                    abs(row["profiles"][name]["midpoint_shift_from_direct"]) for row in records),
            }
            for name in profiles
        },
        "runs": records,
    }


def verify(straub_archive: Path) -> dict:
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    thermal = json.loads(CHT_FIXTURE.read_text(encoding="utf-8"))["figure_7_isoflux_turbulent_prandtl_radial_and_tangential"]
    ratio = _dns_ratio_law(json.loads(DNS_FIXTURE.read_text(encoding="utf-8")))
    return {
        "reference": reference["source"], "developed_diffusivity_source": STRAUB_DOI, "straub_archive_sha256": STRAUB_SHA256,
        "external": _external(reference, thermal, _straub_fields(straub_archive)), "kit": _kit(ratio),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("straub_archive", type=Path, nargs="?", help="original Straub et al. RADAR tar archive")
    modes.add_argument("--kit-observation", action="store_true", help="evaluate the PM9 virtual thermocouple reduction")
    args = parser.parse_args()
    if args.kit_observation:
        ratio = _dns_ratio_law(json.loads(DNS_FIXTURE.read_text(encoding="utf-8")))
        result = _kit(ratio, observation_only=True)
        output, summary = OBSERVATION_OUTPUT, result
    else:
        result = verify(args.straub_archive)
        output, summary = OUTPUT, result["kit"]
    output.write_text(json.dumps(result, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: val for key, val in summary.items() if key != "runs"}, indent=2))
