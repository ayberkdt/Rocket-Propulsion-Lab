"""Evaluate weak gravity-driven transverse water transport at KIT PM9."""

from __future__ import annotations

import json
from dataclasses import replace
from math import cos, fsum, sin
from statistics import mean

import numpy as np

from rocket_propulsion.examples.kit_water.rig import (
    KITGeometry,
    kit_heater_fluxes,
    kit_water_geometry,
)
from rocket_propulsion.examples.kit_water.tube_angular_film import (
    _cess_pipe_eddy_viscosity_ratio,
    tube_constant_wall_flux_radial_diffusivity,
)
from rocket_propulsion.examples.kit_water.tube_secondary_flow import (
    tube_local_secondary_temperature_shift,
    tube_secondary_stokes_flow,
)
from rocket_propulsion.examples.kit_water.tube_thermal_entry import (
    TubeThermalEntryPoint,
    tube_thermal_entry_step,
)
from rocket_propulsion.heat_transfer.annular_wall import SectorHeatedWall
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar
from rocket_propulsion.thermodynamics.real_fluids.wall_transport import (
    WallFluidIsobar,
    WallFluidProperties,
)
from scripts.kit_water_angular_film_vv import _friction_reynolds, _metrics
from scripts.kit_water_directional_transfer_vv import (
    ANGULAR_STATIONS,
    VARIANCE_FIXTURE,
    RatioProfiles,
    _heated_cosine_modes,
    _variance_profiles,
    _velocity_variance_law,
)
from scripts.kit_water_pressure_orientation_vv import _paired_cases
from scripts.kit_water_pressure_vv import FIXTURES, ROOT
from scripts.kit_water_radial_flux_vv import _radial_law
from scripts.kit_water_thermal_entry_vv import (
    COUNT,
    _kit_inputs,
    _profile_error,
    _reduced_profile,
    _virtual_junction,
)

OUTPUT = ROOT / "verification/kit_water_angular_film/secondary_flow_evidence.json"
GRAVITY_M_S2 = 9.80665


def _temperature_field(point: TubeThermalEntryPoint, wall: SectorHeatedWall, bulk: float) -> tuple:
    field = point.fluid_field
    assert field is not None
    order = len(point.wall_temperature_per_outer_flux_m2_k_w) - 1
    mean_q = wall.mean_applied_flux_w_m2
    amplitudes = np.asarray(((mean_q, 0.0), *wall.applied_flux_modes(order)))
    solution = np.asarray(field.temperature_per_outer_flux_m2_k_w)
    fluid_modes = np.c_[np.zeros(len(solution)), solution, point.wall_temperature_per_outer_flux_m2_k_w]
    fluid_modes[0, 0] = solution[0, 0]
    fluid_modes[0] -= point.flow_weighted_temperature_per_outer_flux_m2_k_w[0]
    fluid_modes[0] *= mean_q
    fluid_modes[0] += bulk
    polar_nodes = np.array((0.0, *field.radius_centres, 1.0))
    nonzero_upper_bound = np.hypot(amplitudes[1:, 0], amplitudes[1:, 1]) @ np.abs(fluid_modes[1:])
    lo = float(np.min(fluid_modes[0] - nonzero_upper_bound))
    hi = float(np.max(fluid_modes[0] + nonzero_upper_bound))

    def evaluate(radii: np.ndarray, azimuth: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        modes = np.array([np.interp(radii, polar_nodes, values) for values in fluid_modes])
        angles = np.outer(np.arange(1, order + 1), azimuth)
        weighting = amplitudes[1:, :1] * np.cos(angles) + amplitudes[1:, 1:] * np.sin(angles)
        return modes[0], modes[0, :, None] + modes[1:].T @ weighting

    return evaluate, lo, hi


def _forced_kit_field(geometry: KITGeometry, fluid: WallFluidProperties, re: float, source: dict, prior: dict,
                      variance: RatioProfiles, harmonics: int, radial_cells: int) -> tuple[SectorHeatedWall, TubeThermalEntryPoint]:
    radius = geometry.inner_diameter_m / 2.0
    re_tau = _friction_reynolds(re)
    pr = fluid.prandtl_number
    wall = SectorHeatedWall(
        geometry.wall_thickness_m, prior["pm9_wall_conductivity_w_m_k"],
        kit_heater_fluxes(source["layout"], source["nominal_flux_w_m2"]),
        sector_gap_degrees=geometry.nominal_heater_gap_degrees,
    )
    radial = tube_constant_wall_flux_radial_diffusivity(re_tau, pr)
    law = _radial_law(radial, _velocity_variance_law(re_tau, variance))
    point, = tube_thermal_entry_step(
        radius, fluid.conductivity_w_m_k, pr, re, re_tau, (geometry.wall_planes[8].from_heating_start_m,),
        harmonics=harmonics, radial_cells=radial_cells, momentum_model="cess",
        wall_thickness_m=wall.thickness_m, wall_conductivity_w_m_k=wall.conductivity_w_m_k,
        wall_probe_depth_m=geometry.nominal_thermocouple_depth_from_inner_m, eddy_diffusivity_law=law, include_fluid_field=True,
    )
    return wall, point


def _run(geometry: KITGeometry, water: WallFluidIsobar, fluid: WallFluidProperties, re: float, source: dict, prior: dict,
         variance: RatioProfiles, refined: bool = False) -> dict:
    radius = geometry.inner_diameter_m / 2.0
    depth = geometry.nominal_thermocouple_depth_from_inner_m
    bulk = prior["pm9_model_bulk_temperature_k"]
    nu, pr = fluid.kinematic_viscosity_m2_s, fluid.prandtl_number
    re_tau = _friction_reynolds(re)
    active_q = source["nominal_flux_w_m2"]
    layout = source["layout"]
    harmonics, radial_cells = (COUNT * 2, 256) if refined else (COUNT, 128)
    wall, point = _forced_kit_field(geometry, fluid, re, source, prior, variance, harmonics, radial_cells)
    reduction = replace(wall, sector_heat_flux_inner_reference_w_m2=(active_q, 0.0) if layout == "top" else (0.0, active_q))
    temperatures, lo, hi = _temperature_field(point, wall, bulk)
    t_samples = np.linspace(lo, hi, 80)
    properties = [water.at_temperature(float(temp)) for temp in t_samples]
    rho_samples = np.array([item.density_kg_m3 for item in properties])
    nu_samples = np.array([item.viscosity_pa_s / item.density_kg_m3 for item in properties])
    density = fluid.density_kg_m3
    nominal_junction = _virtual_junction(point, wall, bulk, ANGULAR_STATIONS)
    profiles = {"forced": _reduced_profile(reduction, radius, depth, nominal_junction, bulk)}
    diagnostics = {}
    mean_heat = wall.mean_applied_flux_w_m2
    nominal_bore_excess = mean_heat * (point.wall_temperature_per_outer_flux_m2_k_w[0]
                                       - point.flow_weighted_temperature_per_outer_flux_m2_k_w[0])

    def acceleration(r: np.ndarray, angles: np.ndarray) -> np.ndarray:
        _, thermal = temperatures(r, angles)
        return GRAVITY_M_S2 * (density - np.interp(thermal, t_samples, rho_samples)) / density

    def viscosity(r: np.ndarray, variable: bool) -> np.ndarray:
        turbulent = nu * np.array([_cess_pipe_eddy_viscosity_ratio(x, (1.0 - x) * re_tau, re_tau) for x in r])
        if not variable:
            return turbulent + nu
        mean_temperature, _ = temperatures(r, np.empty(0))
        return turbulent + np.interp(mean_temperature, t_samples, nu_samples)

    for name, variable in (("buoyancy", False), ("buoyancy_radial_molecular_viscosity", True)):
        flow = tube_secondary_stokes_flow(
            radius, lambda r, v=variable: viscosity(r, v), acceleration,
            harmonics=12 if refined else 8, radial_order=11 if refined else 7,
            radial_quadrature=112 if refined else 80,
        )
        shift = tube_local_secondary_temperature_shift(
            point, flow, mean_heat, wall.applied_flux_modes(harmonics), nu / pr,
            wall_probe_depth_m=depth, angular_cells=288 if refined else 144,
        )
        correction = tuple(fsum(a * cos(n * angle) + b * sin(n * angle) for n, (a, b) in enumerate(shift.probe_modes_k))
                           for angle in ANGULAR_STATIONS)
        junction = tuple(t + dt for t, dt in zip(nominal_junction, correction, strict=True))
        profiles[name] = _reduced_profile(reduction, radius, depth, junction, bulk)
        sample_radii = np.linspace(0.0, 1.0, 97)
        sample_angles = np.linspace(0.0, 2.0 * np.pi, 72, endpoint=False)
        _, radial_vel, tangential_vel = flow.sample(sample_radii, sample_angles)
        speed = float(np.max(np.hypot(radial_vel, tangential_vel)))
        bulk_velocity = re * nu / (2.0 * radius)
        diagnostics[name] = {
            "maximum_secondary_speed_m_s": speed,
            "maximum_secondary_speed_over_bulk_speed": speed / bulk_velocity,
            "maximum_wall_mode_change_over_bore_excess": max(abs(value) for mode in shift.wall_modes_k for value in mode)
            / nominal_bore_excess,
            "source_balance": shift.cross_plane_source_balance,
        }
    return {"profiles": profiles, "diagnostics": diagnostics}


def verify() -> dict:
    fixture = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))
    source = json.loads(VARIANCE_FIXTURE.read_text(encoding="utf-8"))
    variance = _variance_profiles(source)
    geometry = kit_water_geometry()
    water = wall_fluid_isobar("water", 150000.0)
    runs = []
    refinement = []
    inputs = sorted(_kit_inputs(fixture, geometry), key=lambda row: row[0])
    for idx, (re, fluid, case, prior) in enumerate(inputs):
        result = _run(geometry, water, fluid, re, case, prior, variance)
        midpoint = 9 if case["layout"] == "top" else 3
        observed = case["wall_theta"]
        models = {
            name: {**_profile_error(profile, observed, midpoint), "first_mode": _heated_cosine_modes(profile, midpoint)[0]}
            for name, profile in result["profiles"].items()
        }
        runs.append({"layout": case["layout"], "source_row": case["row"], "local_re": re,
                     "observed_midpoint": observed[midpoint], "observed_midpoint_band": case["wall_theta_expanded_uncertainty"][midpoint],
                     "observed_first_mode": _heated_cosine_modes(observed, midpoint)[0], **models,
                     "diagnostics": result["diagnostics"]})
        if idx in (0, len(inputs) - 1):
            fine = _run(geometry, water, fluid, re, case, prior, variance, refined=True)
            forced = result["profiles"]["forced"]
            forced_fine = fine["profiles"]["forced"]
            for name in result["diagnostics"]:
                change = max(abs((a - b) - (c - d)) for a, b, c, d in
                             zip(result["profiles"][name], forced, fine["profiles"][name], forced_fine, strict=True))
                refinement.append({"row": case["row"], "layout": case["layout"], "model": name,
                                   "maximum_temperature_correction_change": change})
    named = tuple(runs[0]["diagnostics"])
    indexed = {(row["layout"], row["source_row"]): row for row in runs}
    pairs = []
    for _, top, bottom in _paired_cases(fixture["runs"]):
        hot_top, hot_bottom = indexed.get(("top", top["row"])), indexed.get(("bottom", bottom["row"]))
        if hot_top is None or hot_bottom is None:
            continue
        pairs.append({name: hot_bottom[name]["first_mode"] - hot_top[name]["first_mode"] for name in ("forced", *named)}
                     | {"observed": hot_bottom["observed_first_mode"] - hot_top["observed_first_mode"]})
    return {"reference": fixture["source"]["doi"], "runs": runs,
            "scores": {name: {**_metrics(runs, name), "first_mode": mean(row[name]["first_mode"] for row in runs),
                               "midpoint_shift_relative_to_forced": mean(row[name]["midpoint"] - row["forced"]["midpoint"] for row in runs),
                               "maximum_abs_midpoint_shift": max(abs(row[name]["midpoint"] - row["forced"]["midpoint"]) for row in runs)}
                       for name in ("forced", *named)},
            "mean_bottom_minus_top_first_mode": {name: mean(row[name] for row in pairs) for name in pairs[0]},
            "number_of_orientation_pairs": len(pairs), "refinement": refinement,
            "max_diagnostic_by_variant": {
                name: {field: max(row["diagnostics"][name][field] for row in runs) for field in runs[0]["diagnostics"][name]}
                for name in named
            }}


if __name__ == "__main__":
    result = verify()
    OUTPUT.write_text(json.dumps(result, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "runs"}, indent=2))
