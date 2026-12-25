"""Test a velocity-variance heat closure against nonuniformly heated pipe data."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from math import cos, exp, log, pi, radians
from statistics import mean

from rocket_propulsion.examples.kit_water.rig import kit_heater_fluxes, kit_water_geometry
from rocket_propulsion.examples.kit_water.tube_angular_film import (
    fully_developed_tube_angular_film,
    tube_transverse_variance_ratio,
)
from rocket_propulsion.examples.kit_water.tube_thermal_entry import tube_thermal_entry_step
from rocket_propulsion.heat_transfer.annular_wall import SectorHeatedWall
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar
from scripts.kit_copper_water_vv import COPPER_CONDUCTIVITY, RING_ANGLES
from scripts.kit_copper_water_vv import FIXTURE as COPPER_FIXTURE
from scripts.kit_copper_water_vv import OUTPUT as COPPER_BASELINE
from scripts.kit_water_angular_film_vv import (
    DNS_FIXTURE,
    EddyLaw,
    _dns_absolute_law,
    _dns_ratio_law,
    _dns_wall_temperature,
    _friction_reynolds,
    _linear_interval,
    _metrics,
    _wall_layer_law,
)
from scripts.kit_water_pressure_vv import FIXTURES, ROOT
from scripts.kit_water_thermal_entry_vv import (
    COUNT,
    _kit_inputs,
    _profile,
    _profile_error,
    _reduced_profile,
    _virtual_junction,
)

VARIANCE_FIXTURE = FIXTURES / "pirozzoli_wei_pipe_transverse_variance.json"
OUTPUT = ROOT / "verification/kit_water_angular_film/directional_water_transfer_evidence.json"
ANGULAR_STATIONS = tuple(map(radians, RING_ANGLES))
RatioProfiles = tuple[tuple[float, Callable[[float], float]], ...]
ClosureSet = Callable[[float, float], dict[str, EddyLaw]]


def _velocity_variance_law(re_tau: float, profiles: RatioProfiles) -> EddyLaw:
    left, right, weight = _linear_interval(profiles, log(re_tau))
    if not 0.0 <= weight <= 1.0:
        raise ValueError("The wall shear is outside the velocity-variance reference range.")

    def ratio(radius: float, _y_plus: float, radial: float) -> tuple[float, float]:
        d = 1.0 - radius
        # Blend at fixed geometric position in log Re_tau and log variance ratio.
        multiplier = exp((1.0 - weight) * log(left[1](d)) + weight * log(right[1](d)))
        return radial, multiplier * radial

    return ratio


def _closures(re_tau: float, profiles: RatioProfiles, thermal_ratio: EddyLaw) -> dict[str, EddyLaw]:
    return {
        "radial_only": _wall_layer_law(re_tau),
        "thermal_ratio": _wall_layer_law(re_tau, thermal_ratio),
        "velocity_variance_ratio": _wall_layer_law(re_tau, _velocity_variance_law(re_tau, profiles)),
    }


def _reference_dns(reference: dict, thermal_ratio: EddyLaw, profiles: RatioProfiles) -> dict:
    re_tau, prandtl = reference["friction_reynolds"], reference["molecular_prandtl"]
    data = reference["figure_5_angle_index_of_16_and_wall_temperature_over_friction_temperature"]
    observed = tuple(value for _, value in data)
    variance = _velocity_variance_law(re_tau, profiles)
    ratios = {}
    for y in (1.0, 3.0, 5.0, 10.0, 20.0, 40.0, 90.0):
        r = 1.0 - y / re_tau
        ratios[y] = {"velocity_variance": variance(r, y, 1.0)[1], "thermal_dns": thermal_ratio(r, y, 1.0)[1]}
    absolute = _dns_absolute_law(reference)

    def dns_radial_with_velocity_variance(r: float, y: float, scalar: float) -> tuple[float, float]:
        radial, _ = absolute(r, y, scalar)
        return variance(r, y, radial)

    variants = {**_closures(re_tau, profiles, thermal_ratio),
                "dns_radial_with_velocity_variance": dns_radial_with_velocity_variance,
                "both_thermal_dns_fields": absolute}
    predictions = {}
    for name, law in variants.items():
        film = fully_developed_tube_angular_film(1.0, 1.0, prandtl, re_tau, 64, radial_cells=256,
                                                momentum_model="cess", eddy_diffusivity_law=law)
        wall = tuple(_dns_wall_temperature(film, idx * pi / 8.0, re_tau * prandtl) for idx, _ in data)
        predictions[name] = {**_profile_error(wall, observed, 12), "wall_temperature_plus": wall}
    return {"source": reference["doi"], "reference_wall_temperature_plus": observed,
            "eddy_diffusivity_ratios_by_y_plus": ratios, "models": predictions}


def _rig_predictions(radius: float, distance: float, depth: float, re: float, pr: float, bulk: float,
                     conductivity: float, wall: SectorHeatedWall, reducer: SectorHeatedWall, order: int,
                     closures: ClosureSet, cells: int = 128, harmonics: int = COUNT) -> dict:
    re_tau = _friction_reynolds(re)
    predictions = {}
    for name, law in closures(re_tau, pr).items():
        point, = tube_thermal_entry_step(
            radius, conductivity, pr, re, re_tau, (distance,), harmonics=harmonics, radial_cells=cells,
            momentum_model="cess", wall_thickness_m=wall.thickness_m, wall_conductivity_w_m_k=wall.conductivity_w_m_k,
            wall_probe_depth_m=depth, eddy_diffusivity_law=law,
        )
        mean_flux = wall.mean_applied_flux_w_m2
        wall_rise = point.wall_temperature_per_outer_flux_m2_k_w[0] - point.flow_weighted_temperature_per_outer_flux_m2_k_w[0]
        junctions = _virtual_junction(point, wall, bulk, ANGULAR_STATIONS)
        predictions[name] = {
            "nusselt": 2.0 * radius / (conductivity * wall_rise),
            "direct": _profile(point, mean_flux, wall.applied_flux_modes(harmonics), ANGULAR_STATIONS),
            "reduced": _reduced_profile(reducer, radius, depth, junctions, bulk, modes=order),
        }
    return predictions


def _copper(closures: ClosureSet) -> dict:
    fixture = json.loads(COPPER_FIXTURE.read_text(encoding="utf-8"))
    base = json.loads((COPPER_BASELINE / "evidence.json").read_text(encoding="utf-8"))
    radius = fixture["inner_diameter_m"] / 2.0
    distance = 2.0 * radius * fixture["observation_distance_to_diameter"]
    depth = fixture["junction_depth_m"]
    gap = kit_water_geometry().nominal_heater_gap_degrees
    water = wall_fluid_isobar("water", base["property_pressure_pa"])
    runs = []
    for row in (row for row in base["results"] if "profile" in row):
        obs = row["profile"]
        bulk = row["property_temperature_k"]
        fluid = water.at_temperature(bulk)
        wall = SectorHeatedWall(
            fixture["wall_thickness_m"], COPPER_CONDUCTIVITY.at_temperature(bulk)[0],
            kit_heater_fluxes("top", row["nominal_active_flux_w_m2"]), sector_gap_degrees=gap,
        )
        reducer = replace(wall, sector_gap_degrees=0.0)
        inputs = (radius, distance, depth, row["reynolds"], row["prandtl"], bulk, fluid.conductivity_w_m_k,
                  wall, reducer, 4, closures)
        predictions = _rig_predictions(*inputs)
        refined = _rig_predictions(*inputs, cells=256, harmonics=COUNT * 2)
        indices = tuple(angle // 30 for angle in obs["model_angles_deg"])
        scores = {}
        for name, prediction in predictions.items():
            scores[name] = {"nusselt": prediction["nusselt"]}
            for kind in ("direct", "reduced"):
                trace = tuple(prediction[kind][i] for i in indices)
                scores[name][kind] = {**_profile_error(trace, obs["reference_theta"], indices.index(9)), "profile": trace}
        runs.append({"reynolds": row["reynolds"], "prandtl": row["prandtl"], "reference_nusselt": row["reference_nusselt"],
                     "reference_theta": obs["reference_theta"], "reference_angles_deg": obs["model_angles_deg"],
                     "reference_midpoint": obs["reference_theta"][indices.index(9)], "models": scores,
                     "maximum_refinement_profile_change": max(
                         abs(a - b) for name in scores for kind in ("direct", "reduced")
                         for a, b in zip(predictions[name][kind], refined[name][kind], strict=True))})
    return {"source": fixture["source"]["paper"], "runs": runs,
            "mae_against_reference": {name: {kind: mean(run["models"][name][kind]["profile_mae"] for run in runs)
                                            for kind in ("direct", "reduced")} for name in runs[0]["models"]}}


def _heated_cosine_modes(temperatures: tuple[float, ...] | list[float], midpoint: int) -> tuple[float, ...]:
    heated = ANGULAR_STATIONS[(midpoint + 6) % 12]
    return tuple(2.0 * mean(value * cos(n * (angle - heated))
                            for value, angle in zip(temperatures, ANGULAR_STATIONS, strict=True)) for n in (1, 2, 3))


def _nickel(closures: ClosureSet) -> dict:
    fixture = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))
    geometry = kit_water_geometry()
    radius = geometry.inner_diameter_m / 2.0
    distance = geometry.wall_planes[8].from_heating_start_m
    depth = geometry.nominal_thermocouple_depth_from_inner_m
    runs = []
    refinement = []
    inputs = sorted(_kit_inputs(fixture, geometry), key=lambda row: row[0])
    for index, (re, fluid, source, prior) in enumerate(inputs):
        nominal = source["nominal_flux_w_m2"]
        layout = source["layout"]
        wall = SectorHeatedWall(
            geometry.wall_thickness_m, prior["pm9_wall_conductivity_w_m_k"], kit_heater_fluxes(layout, nominal),
            sector_gap_degrees=geometry.nominal_heater_gap_degrees,
        )
        two_halves = (nominal, 0.0) if layout == "top" else (0.0, nominal)
        reducer = replace(wall, sector_heat_flux_inner_reference_w_m2=two_halves)
        args = (radius, distance, depth, re, fluid.prandtl_number, prior["pm9_model_bulk_temperature_k"],
                fluid.conductivity_w_m_k, wall, reducer, 5, closures)
        predictions = _rig_predictions(*args)
        if index in (0, len(inputs) - 1):
            fine = _rig_predictions(*args, cells=256, harmonics=COUNT * 2)
            refinement.append(max(abs(a - b) for name in predictions for kind in ("direct", "reduced")
                                  for a, b in zip(predictions[name][kind], fine[name][kind], strict=True)))
        midpoint = 9 if layout == "top" else 3
        measured = source["wall_theta"]
        runs.append({"layout": layout, "source_row": source["row"], "local_re": re, "local_pr": fluid.prandtl_number,
                     "observed_midpoint": measured[midpoint], "observed_midpoint_band": source["wall_theta_expanded_uncertainty"][midpoint],
                     "observed_heated_cosine_modes": _heated_cosine_modes(measured, midpoint),
                     "models": {
                         name: {
                             **{kind: _profile_error(values[kind], measured, midpoint) for kind in ("direct", "reduced")},
                             "reduced_heated_cosine_modes": _heated_cosine_modes(values["reduced"], midpoint),
                         }
                         for name, values in predictions.items()
                     }})
    names = runs[0]["models"]
    return {"source": fixture["source"]["doi"], "runs": runs,
            "maximum_refinement_profile_change": max(refinement),
            "mean_heated_cosine_modes": {
                "observed": tuple(map(mean, zip(*(run["observed_heated_cosine_modes"] for run in runs), strict=True))),
                **{name: tuple(map(mean, zip(*(run["models"][name]["reduced_heated_cosine_modes"] for run in runs),
                                               strict=True))) for name in names},
            },
            "scores": {name: {kind: _metrics([{**run, kind: run["models"][name][kind]} for run in runs], kind)
                              for kind in ("direct", "reduced")} for name in names}}


def _variance_profiles(reference: dict) -> RatioProfiles:
    return tuple((log(case["friction_reynolds"]), tube_transverse_variance_ratio(
        tuple((y / case["friction_reynolds"], radial, tangential) for y, radial, tangential in case["samples"]),
    )) for case in reference["cases"])


def verify() -> dict:
    variances = json.loads(VARIANCE_FIXTURE.read_text(encoding="utf-8"))
    profiles = _variance_profiles(variances)
    thermal_dns = json.loads(DNS_FIXTURE.read_text(encoding="utf-8"))
    thermal_ratio = _dns_ratio_law(thermal_dns)

    def closures(re_tau: float, _pr: float) -> dict[str, EddyLaw]:
        return _closures(re_tau, profiles, thermal_ratio)

    return {"velocity_variance_source": variances["source"], "variance_scaling_source": "https://doi.org/10.1115/1.3246661",
            "thermal_dns": _reference_dns(thermal_dns, thermal_ratio, profiles),
            "copper": _copper(closures), "nickel": _nickel(closures)}


if __name__ == "__main__":
    report = verify()
    OUTPUT.write_text(json.dumps(report, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"copper": report["copper"]["mae_against_reference"], "nickel": report["nickel"]["scores"]}, indent=2))
