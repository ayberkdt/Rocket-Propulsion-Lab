"""Evaluate the KIT nickel wall and junction response over specified frequencies."""

from __future__ import annotations

import json
from cmath import phase, sqrt
from collections.abc import Iterable
from math import degrees, pi

from rocket_propulsion.heat_transfer.kit_water_rig import (
    _KIT_CONDUCTIVITY,
    _NICKEL_VOLUMETRIC_HEAT_CAPACITY,
    kit_water_geometry,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar
from scripts.kit_water_angular_film_vv import BASELINE
from scripts.kit_water_angular_film_vv import OUTPUT as ANGULAR_EVIDENCE
from scripts.kit_water_pressure_vv import ROOT

OUTPUT = ROOT / "verification/kit_water_angular_film/wall_frequency_evidence.json"
FREQUENCIES_HZ = (0.1, 1.0, 10.0, 100.0)
COMPARISON_OUTSIDE_W_M2_K = 30_000.0
MODE_WAVELENGTH_PLUS = 100.0


def _range(values: Iterable[float]) -> list[float]:
    values = tuple(values)
    return [min(values), max(values)]


def verify() -> dict:
    steady = json.loads(BASELINE.read_text(encoding="utf-8"))
    angular = json.loads(ANGULAR_EVIDENCE.read_text(encoding="utf-8"))
    lookup = {(row["layout"], row["source_row"]): row for row in steady["runs"]}
    water = wall_fluid_isobar("water", steady["inlet_pressure_assumption_pa"])
    geometry = kit_water_geometry()
    radius = geometry.inner_diameter_m / 2.0
    cases = []
    for row in angular["kit"]["runs"]:
        key = row["layout"], row["row"]
        reference = lookup[key]
        temperature = reference["wall_mean_pm9_k"]["prediction"]
        fluid = water.at_temperature(reference["pm9_model_bulk_temperature_k"])
        conductivity, _ = _KIT_CONDUCTIVITY.at_temperature(temperature)
        solid_alpha = conductivity / _NICKEL_VOLUMETRIC_HEAT_CAPACITY
        fluid_capacity = fluid.density_kg_m3 * fluid.cp_j_kg_k
        fluid_alpha = fluid.conductivity_w_m_k / fluid_capacity
        re_tau = row["local_friction_re"]
        order = round(2.0 * pi * re_tau / MODE_WAVELENGTH_PLUS)
        responses = {}
        for mode_name, mode in (("uniform", 0), ("short_circumferential_wave", order)):
            modes = []
            for f in FREQUENCIES_HZ:
                kwargs = {"angular_order": mode}
                response = geometry.thermocouple_wall_response(temperature, f, **kwargs)
                refined = geometry.thermocouple_wall_response(temperature, f, radial_cells=256, **kwargs)
                attached = geometry.thermocouple_wall_response(
                    temperature, f, outside_heat_transfer_w_m2_k=COMPARISON_OUTSIDE_W_M2_K, **kwargs,
                )
                solid_response = response.heat_flux_into_wall_per_inner_temperature_w_m2_k
                probe = response.sample_temperature_per_inner_temperature
                # The same imposed interfacial flux splits into conductive
                # half-space water and finite nickel. There is no turbulent source model.
                fluid_response = fluid.conductivity_w_m_k * sqrt(complex((mode / radius)**2, 2.0 * pi * f / fluid_alpha))
                modes.append({
                    "frequency_hz": f,
                    "wall_admittance_w_m2_k": abs(solid_response),
                    "junction_over_bore_amplitude": abs(probe),
                    "junction_relative_phase_deg": degrees(phase(probe)),
                    "conductive_bore_over_fluid_only_amplitude": abs(fluid_response / (fluid_response + solid_response)),
                    "outer_coefficient_probe_amplitude_change": abs(abs(probe) - abs(attached.sample_temperature_per_inner_temperature)),
                    "radial_refinement_relative_admittance_change": abs(1.0 - refined.heat_flux_into_wall_per_inner_temperature_w_m2_k
                                                                       / solid_response),
                    "radial_refinement_absolute_amplitude_change": abs(abs(refined.sample_temperature_per_inner_temperature) - abs(probe)),
                })
            responses[mode_name] = modes
        cases.append({
            "layout": key[0], "source_row": key[1], "friction_reynolds": re_tau, "short_wave_angular_order": order,
            "water_over_nickel_effusivity": ((fluid_capacity * fluid.conductivity_w_m_k)
                                            / (_NICKEL_VOLUMETRIC_HEAT_CAPACITY * conductivity))**0.5,
            "diffusivity_adjusted_wall_thickness": (geometry.wall_thickness_m / radius) * re_tau * (fluid_alpha / solid_alpha)**0.5,
            "responses": responses,
        })

    metrics = (
        "junction_over_bore_amplitude", "conductive_bore_over_fluid_only_amplitude", "outer_coefficient_probe_amplitude_change",
        "radial_refinement_relative_admittance_change", "radial_refinement_absolute_amplitude_change",
    )
    envelope = {}
    for name in cases[0]["responses"]:
        envelope[name] = [
            {"frequency_hz": f, **{metric: _range(case["responses"][name][index][metric] for case in cases) for metric in metrics}}
            for index, f in enumerate(FREQUENCIES_HZ)
        ]
    return {
        "geometry_source": geometry.drawing_source,
        "water_run_source": geometry.dataset_source,
        "conjugate_channel_reference": "https://doi.org/10.1115/1.1389060",
        "scope": "Harmonic wall conduction with specified modal inputs and a molecular water half-space comparison",
        "water_runs": len(cases), "wall_thickness_m": geometry.wall_thickness_m,
        "junction_depth_m": geometry.nominal_thermocouple_depth_from_inner_m,
        "short_wave_target_wavelength_plus": MODE_WAVELENGTH_PLUS,
        "comparison_outside_coefficient_w_m2_k": COMPARISON_OUTSIDE_W_M2_K,
        "thermal_activity_ratio_range": _range(case["water_over_nickel_effusivity"] for case in cases),
        "diffusivity_adjusted_wall_thickness_range": _range(case["diffusivity_adjusted_wall_thickness"] for case in cases),
        "response_envelope": envelope,
        "representative_run": sorted(cases, key=lambda case: case["friction_reynolds"])[len(cases) // 2],
    }


if __name__ == "__main__":
    report = verify()
    OUTPUT.write_text(json.dumps(report, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("thermal_activity_ratio_range", "diffusivity_adjusted_wall_thickness_range",
                                                  "response_envelope")}, indent=2))
