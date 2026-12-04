"""Test mean-wall-flux radial heat transport on DNS and the KIT water rigs."""

from __future__ import annotations

import json
from collections.abc import Callable
from math import exp, log
from statistics import mean

from rocket_propulsion.heat_transfer.kit_water_rig import kit_water_geometry
from rocket_propulsion.heat_transfer.tube_angular_film import (
    fully_developed_tube_angular_film,
    tube_constant_wall_flux_radial_diffusivity,
    tube_radial_diffusivity_from_fluxes,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar
from scripts.kit_water_angular_film_vv import EddyLaw, _linear_interval, _wall_layer_law
from scripts.kit_water_directional_transfer_vv import (
    VARIANCE_FIXTURE,
    _copper,
    _nickel,
    _variance_profiles,
    _velocity_variance_law,
)
from scripts.kit_water_pressure_vv import FIXTURES, ROOT
from scripts.kit_water_thermal_entry_vv import _kit_inputs

FIXTURE = FIXTURES / "pirozzoli_wei_pipe_chf_transfer.json"
OUTPUT = ROOT / "verification/kit_water_angular_film/radial_flux_transfer_evidence.json"
RadialProfile = Callable[[float], float]
RadialTable = tuple[tuple[float, tuple[tuple[float, RadialProfile], ...]], ...]


def _tabulate(cases: list[dict]) -> RadialTable:
    by_pr: dict[float, list[tuple[float, RadialProfile]]] = {}
    for case in cases:
        tau, pr = case["friction_reynolds"], case["prandtl"]
        fields = tuple((y / tau, turbulent, molecular) for y, turbulent, molecular in case["rows"])
        by_pr.setdefault(log(pr), []).append((log(tau), tube_radial_diffusivity_from_fluxes(pr, fields)))
    return tuple((log_pr, tuple(sorted(profiles, key=lambda row: row[0]))) for log_pr, profiles in sorted(by_pr.items()))


def _blend(a: RadialProfile, b: RadialProfile, weight: float) -> RadialProfile:
    def profile(distance: float) -> float:
        if distance == 0.0:
            return 0.0
        return exp((1.0 - weight) * log(a(distance)) + weight * log(b(distance)))

    return profile


def _interpolate_re(profiles: tuple[tuple[float, RadialProfile], ...], tau: float, *, wall_scaled: bool) -> RadialProfile:
    left, right, weight = _linear_interval(profiles, log(tau))
    if not 0.0 <= weight <= 1.0:
        raise ValueError("Friction Reynolds number lies outside the radial flux profiles.")
    geometric = _blend(left[1], right[1], weight)
    if not wall_scaled:
        return geometric
    source_scaling_left, source_scaling_right = tau / exp(left[0]), tau / exp(right[0])
    # Eq. 4.3 sets the inner damping scale. The measured core collapse
    # begins near y/R = 0.2 (Pirozzoli and Wei, section 4.2).
    inner_edge, outer_edge = (10.0 / 0.459) / tau, 0.20

    def profile(distance: float) -> float:
        if distance == 0.0 or distance >= outer_edge:
            return geometric(distance)
        a = left[1](min(distance * source_scaling_left, 1.0))
        b = right[1](min(distance * source_scaling_right, 1.0))
        inner = (1.0 - weight) * log(a) + weight * log(b)
        progress = max(0.0, (distance - inner_edge) / (outer_edge - inner_edge))
        outer_weight = progress**2 * (3.0 - 2.0 * progress)
        return exp((1.0 - outer_weight) * inner + outer_weight * log(geometric(distance)))

    return profile


def _interpolate_flux(table: RadialTable, tau: float, pr: float, *, wall_scaled: bool) -> RadialProfile:
    left, right, weight = _linear_interval(table, log(pr))
    if weight == 0.0:
        return _interpolate_re(left[1], tau, wall_scaled=wall_scaled)
    if weight == 1.0:
        return _interpolate_re(right[1], tau, wall_scaled=wall_scaled)
    if not 0.0 < weight < 1.0:
        raise ValueError("Molecular Prandtl number lies outside the radial flux profiles.")
    return _blend(_interpolate_re(left[1], tau, wall_scaled=wall_scaled),
                  _interpolate_re(right[1], tau, wall_scaled=wall_scaled), weight)


def _radial_law(profile: RadialProfile, directional_ratio: EddyLaw | None = None) -> EddyLaw:
    def law(radius: float, y_plus: float, _kays_scalar: float) -> tuple[float, float]:
        radial = profile(1.0 - radius)
        if directional_ratio is None:
            return radial, radial
        return directional_ratio(radius, y_plus, radial)

    return law


def _uniform_heat_flux(cases: list[dict]) -> dict:
    endpoints = _tabulate([case for case in cases if case["nominal_friction_reynolds"] != 500])
    results = []
    for case in cases:
        tau, pr = case["friction_reynolds"], case["prandtl"]
        field = [(y, turbulent / (pr * molecular)) for y, turbulent, molecular in case["rows"]]
        colocated_flux = tuple((y / tau, turbulent, molecular) for y, turbulent, molecular in case["rows"])
        variants = {
            "uniform_source_core": _wall_layer_law(tau),
            "constant_wall_flux_core": _radial_law(tube_constant_wall_flux_radial_diffusivity(tau, pr)),
            "same_condition_radial_flux": _radial_law(tube_radial_diffusivity_from_fluxes(pr, colocated_flux)),
        }
        if case["nominal_friction_reynolds"] == 500:
            variants["geometric_flux_interpolation"] = _radial_law(_interpolate_flux(endpoints, tau, pr, wall_scaled=False))
            variants["inner_outer_flux_interpolation"] = _radial_law(_interpolate_flux(endpoints, tau, pr, wall_scaled=True))
        comparison = {}
        for name, law in variants.items():
            errors = [(y, abs(log(law(1.0 - y / tau, y, 0.0)[0] / alpha))) for y, alpha in field]
            coarse, fine = (
                fully_developed_tube_angular_film(1.0, 1.0, pr, tau, 1, radial_cells=cells,
                                                 momentum_model="cess", eddy_diffusivity_law=law)
                for cells in (128, 256)
            )
            comparison[name] = {
                "nusselt": 2.0 * fine.mean_w_m2_k,
                "nusselt_relative_error": 2.0 * fine.mean_w_m2_k / case["nusselt"] - 1.0,
                "nusselt_refinement_change": 2.0 * abs(fine.mean_w_m2_k - coarse.mean_w_m2_k),
                "near_wall_alpha_log_mae": mean(error for y, error in errors if y <= 25.0),
                "core_alpha_log_mae": mean(error for y, error in errors if y >= 0.2 * tau),
            }
        results.append({"friction_reynolds": tau, "bulk_reynolds": case["bulk_reynolds"], "prandtl": pr,
                        "reference_nusselt": case["nusselt"],
                        "nusselt_from_archived_temperatures": case["nusselt_from_archived_temperatures"],
                        "models": comparison})
    return {"radial_interpolation_holdout_nominal_friction_reynolds": 500, "runs": results}


def _property_variation() -> dict:
    source = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))
    geometry = kit_water_geometry()
    fluid = wall_fluid_isobar("water", 150000.0)
    values = []
    for reynolds, _, case, _ in _kit_inputs(source, geometry):
        bulk = case["reconstructed_bulk_pm9_k"]
        rise = case["inner_wall_mean_k"] - bulk
        wall_temperatures = [bulk + value * rise for value in case["wall_theta"]]
        # This is a property-range diagnostic using the published reduced
        # bore temperatures. These temperatures do not drive the replay.
        cool, hot = (fluid.at_temperature(value) for value in (min(wall_temperatures), max(wall_temperatures)))
        viscosity_ratio = (hot.viscosity_pa_s / hot.density_kg_m3) / (cool.viscosity_pa_s / cool.density_kg_m3)
        diffusivity_ratio = (hot.conductivity_w_m_k / (hot.density_kg_m3 * hot.cp_j_kg_k)
                             / (cool.conductivity_w_m_k / (cool.density_kg_m3 * cool.cp_j_kg_k)))
        values.append({"layout": case["layout"], "row": case["row"], "local_re": reynolds,
                       "wall_temperature_span_k": max(wall_temperatures) - min(wall_temperatures),
                       "hot_to_cool_kinematic_viscosity_ratio": viscosity_ratio,
                       "hot_to_cool_thermal_diffusivity_ratio": diffusivity_ratio})
    names = ("wall_temperature_span_k", "hot_to_cool_kinematic_viscosity_ratio", "hot_to_cool_thermal_diffusivity_ratio")
    return {"inlet_pressure_assumption_pa": 150000.0,
            "ranges": {key: [min(row[key] for row in values), max(row[key] for row in values)] for key in names},
            "runs": values}


def verify() -> dict:
    source = json.loads(FIXTURE.read_text(encoding="utf-8"))
    variance = _variance_profiles(json.loads(VARIANCE_FIXTURE.read_text(encoding="utf-8")))
    table = _tabulate(source["cases"])

    def closures(tau: float, pr: float) -> dict[str, EddyLaw]:
        directional = _velocity_variance_law(tau, variance)
        return {
            "uniform_source_core": _wall_layer_law(tau, directional),
            "constant_wall_flux_core": _radial_law(tube_constant_wall_flux_radial_diffusivity(tau, pr), directional),
            "geometric_flux_interpolation": _radial_law(_interpolate_flux(table, tau, pr, wall_scaled=False), directional),
            "inner_outer_flux_interpolation": _radial_law(_interpolate_flux(table, tau, pr, wall_scaled=True), directional),
        }

    return {"radial_flux_reference": source["doi"], "uniform_wall_flux_dns": _uniform_heat_flux(source["cases"]),
            "copper": _copper(closures), "nickel": _nickel(closures), "measured_wall_property_range": _property_variation()}


if __name__ == "__main__":
    results = verify()
    OUTPUT.write_text(json.dumps(results, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"nickel": results["nickel"]["scores"], "property_range": results["measured_wall_property_range"]["ranges"]},
                     indent=2))
