"""Test the axial effect of temperature-dependent viscosity in the KIT bore."""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from math import cos, fsum, pi, sin
from statistics import mean

import numpy as np

from rocket_propulsion.examples.kit_water.rig import KITGeometry, kit_water_geometry
from rocket_propulsion.examples.kit_water.tube_angular_film import _cess_pipe_eddy_viscosity_ratio
from rocket_propulsion.examples.kit_water.tube_axial_momentum import (
    TubeAxialMomentum,
    tube_axial_momentum,
)
from rocket_propulsion.examples.kit_water.tube_developed_energy import (
    TubeDevelopedEnergy,
    tube_developed_energy,
)
from rocket_propulsion.examples.kit_water.tube_thermal_entry import tube_thermal_entry_step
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
)
from scripts.kit_water_pressure_vv import FIXTURES, ROOT
from scripts.kit_water_secondary_flow_vv import _forced_kit_field, _temperature_field
from scripts.kit_water_thermal_entry_vv import (
    COUNT,
    _kit_inputs,
    _profile_error,
    _reduced_profile,
    _virtual_junction,
)

OUTPUT = ROOT / "verification/kit_water_angular_film/viscosity_momentum_evidence.json"
ENERGY_OUTPUT = OUTPUT.with_name("viscosity_energy_evidence.json")


def _eddy_viscosity(radii: np.ndarray, reference_viscosity: float, re_tau: float) -> np.ndarray:
    return reference_viscosity * np.array([_cess_pipe_eddy_viscosity_ratio(r, (1.0 - r) * re_tau, re_tau) for r in radii])


def _shear_at(angles: tuple[float, ...], stresses: tuple[float, ...], angle: float) -> float:
    return float(np.interp(angle, angles, stresses, period=2.0 * pi))


def _friction_velocity_change(result: TubeAxialMomentum, angle: float, reference_wall_shear: float) -> float:
    shear = _shear_at(result.angles_rad, result.wall_shear_pa, angle)
    return (shear / reference_wall_shear)**0.5 - 1.0


def _probe_excess(result: TubeDevelopedEnergy) -> tuple[float, ...]:
    return tuple(fsum(a * cos(n * theta) + b * sin(n * theta) for n, (a, b) in enumerate(result.probe_modes_k))
                 for theta in ANGULAR_STATIONS)


def _published_dns_check() -> dict:
    """Compare the frozen-turbulence response to cases 2–4 of Antoranz et al."""
    re_tau, pr = 180.0, 0.7
    pressure = 2.0 * re_tau**2
    harmonic = pi * re_tau * pr
    point, = tube_thermal_entry_step(
        1.0, 1.0, pr, 5260.0, re_tau, (1800.0,), harmonics=1, radial_cells=192,
        momentum_model="cess", include_fluid_field=True,
    )
    field = point.fluid_field
    assert field is not None
    coordinates = (0.0, *field.radius_centres, 1.0)
    wall_amplitude = harmonic * point.wall_temperature_per_outer_flux_m2_k_w[1]
    temperature = (0.0, *(harmonic * t for t in field.temperature_per_outer_flux_m2_k_w[1]), wall_amplitude)
    cases = []
    for ref_temperature, hot_reference, cool_reference in ((1000.0, -0.025, 0.025), (500.0, -0.06, 0.06), (250.0, -0.12, 0.14)):
        def viscosity(r: np.ndarray, theta: np.ndarray, tref: float = ref_temperature) -> np.ndarray:
            ratios = 1.0 + np.interp(r, coordinates, temperature)[:, None] * np.sin(theta) / tref
            return ratios**-3.0 + _eddy_viscosity(r, 1.0, re_tau)[:, None]

        result = tube_axial_momentum(1.0, viscosity, pressure_gradient_pa_m=pressure)
        fine = tube_axial_momentum(1.0, viscosity, pressure_gradient_pa_m=pressure, radial_cells=192, angular_cells=96)
        hot, cool = (_friction_velocity_change(result, angle, re_tau**2) for angle in (pi / 2.0, 3.0 * pi / 2.0))
        fine_hot, fine_cool = (_friction_velocity_change(fine, angle, re_tau**2) for angle in (pi / 2.0, 3.0 * pi / 2.0))
        cases.append({"reference_temperature_ratio": ref_temperature, "reported_hot_friction_velocity_change": hot_reference,
                      "reported_cool_friction_velocity_change": cool_reference, "predicted_hot_friction_velocity_change": hot,
                      "predicted_cool_friction_velocity_change": cool,
                      "maximum_refinement_change": max(abs(hot - fine_hot), abs(cool - fine_cool))})
    return {"source": "https://doi.org/10.1016/j.ijheatfluidflow.2025.109791", "source_marker": "Table 1, Eq. 7 and Figure 4(a)",
            "reported_constant_properties_wall_amplitude_approximate": 65.0,
            "modeled_constant_properties_wall_amplitude": wall_amplitude, "cases": cases}


def _case(geometry: KITGeometry, fluid: WallFluidProperties, water: WallFluidIsobar, re: float, source: dict, prior: dict,
          variance: RatioProfiles, cells: int = 96, sectors: int = 48, *, energy_check: bool = False) -> dict:
    wall, field = _forced_kit_field(geometry, fluid, re, source, prior, variance, COUNT, cells if energy_check else 128)
    radius, depth = geometry.inner_diameter_m / 2.0, geometry.nominal_thermocouple_depth_from_inner_m
    bulk_temperature = prior["pm9_model_bulk_temperature_k"]
    temperatures, lo, hi = _temperature_field(field, wall, bulk_temperature)
    mu = fluid.viscosity_pa_s
    re_tau = _friction_reynolds(re)
    temperature_samples = np.linspace(lo, hi, 80)
    viscosities = tuple(water.at_temperature(float(value)).viscosity_pa_s for value in temperature_samples)

    def constant(r: np.ndarray, _theta: np.ndarray) -> np.ndarray:
        return (mu + _eddy_viscosity(r, mu, re_tau))[:, None]

    def variable(r: np.ndarray, theta: np.ndarray) -> np.ndarray:
        _, thermal = temperatures(r, theta)
        return np.interp(thermal, temperature_samples, viscosities) + _eddy_viscosity(r, mu, re_tau)[:, None]

    def radial_average(r: np.ndarray, theta: np.ndarray) -> np.ndarray:
        return np.mean(variable(r, theta), axis=1, keepdims=True)

    bulk_speed = re * fluid.kinematic_viscosity_m2_s / (2.0 * radius)
    options = {"bulk_velocity_m_s": bulk_speed, "radial_cells": cells, "angular_cells": sectors}
    fixed = tube_axial_momentum(radius, constant, **options)
    radial = tube_axial_momentum(radius, radial_average, **options)
    adjusted = tube_axial_momentum(radius, variable, **options)
    fixed_field = np.asarray(fixed.velocity_m_s)
    difference = np.asarray(adjusted.velocity_m_s) - fixed_field
    _, thermal = temperatures(np.asarray(fixed.radius_centres), np.asarray(fixed.angles_rad))
    areas = np.asarray(fixed.ring_area_fractions)
    bulk_shift = float(areas @ np.mean(difference * (thermal - bulk_temperature), axis=1) / bulk_speed)
    mean_shear = mean(adjusted.wall_shear_pa)
    heated_angle = pi / 2.0 if source["layout"] == "top" else 3.0 * pi / 2.0
    hot_shear, cool_shear = (_shear_at(adjusted.angles_rad, adjusted.wall_shear_pa, angle)
                             for angle in (heated_angle, heated_angle + pi))
    nominal = source["nominal_flux_w_m2"]
    boundary = (nominal, 0.0) if source["layout"] == "top" else (0.0, nominal)
    reduction = replace(wall, sector_heat_flux_inner_reference_w_m2=boundary)
    virtual_probes = _virtual_junction(field, wall, bulk_temperature, ANGULAR_STATIONS)
    fixed_profile = _reduced_profile(reduction, radius, depth, virtual_probes, bulk_temperature)
    reweighted = _reduced_profile(reduction, radius, depth, virtual_probes, bulk_temperature + bulk_shift)
    mid = 9 if source["layout"] == "top" else 3
    observed = source["wall_theta"]
    results = {
        "relative_pressure_gradient_change": adjusted.pressure_gradient_pa_m / fixed.pressure_gradient_pa_m - 1.0,
        "relative_pressure_gradient_change_radial_average": radial.pressure_gradient_pa_m / fixed.pressure_gradient_pa_m - 1.0,
        "relative_pressure_change_from_angular_viscosity": adjusted.pressure_gradient_pa_m / radial.pressure_gradient_pa_m - 1.0,
        "relative_peak_velocity_change": float(np.max(np.abs(difference))) / bulk_speed,
        "relative_wall_shear_span": (max(adjusted.wall_shear_pa) - min(adjusted.wall_shear_pa)) / mean_shear,
        "heated_minus_unheated_relative_wall_shear": (hot_shear - cool_shear) / mean_shear,
        "mixed_temperature_shift_for_fixed_thermal_field_k": bulk_shift,
        "axial_force_relative_residual": max(result.relative_axial_force_residual for result in (fixed, radial, adjusted)),
        "observed_midpoint": observed[mid], "observed_midpoint_band": source["wall_theta_expanded_uncertainty"][mid],
        "fixed": {**_profile_error(fixed_profile, observed, mid), "first_mode": _heated_cosine_modes(fixed_profile, mid)[0]},
        "reweighted": {**_profile_error(reweighted, observed, mid), "first_mode": _heated_cosine_modes(reweighted, mid)[0]},
    }
    if energy_check:
        thermal = field.fluid_field
        assert thermal is not None
        energy_results = {
            name: tube_developed_energy(
                thermal, momentum.velocity_m_s, wall.mean_applied_flux_w_m2, wall.applied_flux_modes(COUNT),
                fluid.conductivity_w_m_k, wall_probe_depth_m=depth,
            )
            for name, momentum in (("developed_fixed", fixed), ("developed_coupled", adjusted))
        }
        probes = {name: _probe_excess(result) for name, result in energy_results.items()}
        fixed_probes, coupled_probes = probes["developed_fixed"], probes["developed_coupled"]
        # Apply the matched developed difference to the finite-entry result.
        probes["entry_with_developed_difference"] = tuple(
            probe - bulk_temperature + coupled - control
            for probe, coupled, control in zip(virtual_probes, coupled_probes, fixed_probes, strict=True)
        )
        for name, probe_excess in probes.items():
            profile = _reduced_profile(reduction, radius, depth, tuple(bulk_temperature + t for t in probe_excess), bulk_temperature)
            results[name] = {**_profile_error(profile, observed, mid), "first_mode": _heated_cosine_modes(profile, mid)[0]}
        results["maximum_energy_residual"] = max(result.relative_heat_balance_residual for result in energy_results.values())
        results["developed_mean_bore_excess_change_k"] = (
            energy_results["developed_coupled"].wall_modes_k[0][0] - energy_results["developed_fixed"].wall_modes_k[0][0]
        )
    return results


def verify(*, energy_check: bool = False) -> dict:
    reference = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))
    variance = _variance_profiles(json.loads(VARIANCE_FIXTURE.read_text(encoding="utf-8")))
    geometry = kit_water_geometry()
    water = wall_fluid_isobar("water", 150000.0)
    inputs = sorted(_kit_inputs(reference, geometry), key=lambda row: row[0])
    records = []
    mesh_comparison = []
    for i, (re, fluid, source, prior) in enumerate(inputs):
        args = geometry, fluid, water, re, source, prior, variance
        row = _case(*args, cells=128, sectors=72, energy_check=True) if energy_check else _case(*args)
        record = {"layout": source["layout"], "source_row": source["row"], "local_re": re, **row}
        records.append(record)
        if i in (0, len(inputs) - 1):
            fine = _case(*args, cells=192, sectors=144 if energy_check else 96, energy_check=energy_check)
            changes = {key: abs(fine[key] - row[key]) for key in (
                "relative_pressure_gradient_change", "relative_wall_shear_span", "mixed_temperature_shift_for_fixed_thermal_field_k",
            )}
            if energy_check:
                name = "entry_with_developed_difference"
                changes["corrected_midpoint"] = abs(fine[name]["midpoint"] - row[name]["midpoint"])
            mesh_comparison.append({"layout": source["layout"], "source_row": source["row"], "absolute_changes": changes})
    fields = ("relative_pressure_gradient_change", "relative_pressure_gradient_change_radial_average",
              "relative_pressure_change_from_angular_viscosity", "relative_peak_velocity_change", "relative_wall_shear_span",
              "heated_minus_unheated_relative_wall_shear", "mixed_temperature_shift_for_fixed_thermal_field_k")
    names = ("fixed", "reweighted")
    report = {"kit_source": reference["source"]["doi"], "directional_velocity_reference": _published_dns_check(),
              "ranges": {key: [min(row[key] for row in records), max(row[key] for row in records)] for key in fields},
              "maximum_axial_force_residual": max(row["axial_force_relative_residual"] for row in records)}
    if energy_check:
        names += ("developed_fixed", "developed_coupled", "entry_with_developed_difference")
        report["maximum_relative_heat_balance_residual"] = max(row["maximum_energy_residual"] for row in records)
        bore_change = [row["developed_mean_bore_excess_change_k"] for row in records]
        report["developed_mean_bore_excess_change_range_k"] = (min(bore_change), max(bore_change))
    return {**report,
            "temperature_scores": {name: {**_metrics(records, name), "mean_first_mode": mean(row[name]["first_mode"] for row in records)}
                                   for name in names},
            "mesh_refinement": mesh_comparison, "runs": records}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--energy-check", action="store_true", help="include conservative axial energy coupling at PM9")
    energy_check = parser.parse_args().energy_check
    report = verify(energy_check=energy_check)
    output = ENERGY_OUTPUT if energy_check else OUTPUT
    output.write_text(json.dumps(report, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "runs"}, indent=2))
