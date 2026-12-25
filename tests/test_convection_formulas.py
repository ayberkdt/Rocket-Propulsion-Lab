"""Every correlation of the heat transfer module against its formula, written here a second time, and at the ends of its range.

The examples of the textbooks in ``test_heat_convection.py`` use one or two points of a correlation and tolerate the
rounding of printed numbers. A wrong exponent or a wrong branch can stay within them. Here each formula is evaluated at
random points of its range, within a relative difference of 1e-12. The equation numbers are those of the guide
``docs/HEAT_CONVECTION.md``.
"""

from __future__ import annotations

import math
import random
import unittest
from collections.abc import Callable
from typing import Any

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.heat_transfer import convection as cv
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid_model

LOW, HIGH = "uniform_temperature", "uniform_heat_flux"
PSI = 0.45359237 * 9.80665 / 0.0254**2
#: Name, fixed arguments, ranges of the others (drawn evenly in the logarithm) and the formula.
FORMULAS: list[tuple[str, dict[str, Any], dict[str, tuple[float, float]], Callable[..., float]]] = [
    ("reynolds_number", {}, {"density_kg_m3": (1, 900), "velocity_m_s": (1, 90), "length_m": (0.01, 2), "viscosity_pa_s": (1e-5, 1e-3)},
     lambda density_kg_m3, velocity_m_s, length_m, viscosity_pa_s: density_kg_m3 * velocity_m_s * length_m / viscosity_pa_s),
    ("mass_flux_reynolds_number", {}, {"mass_flux_kg_m2_s": (1, 900), "diameter_m": (0.01, 2), "viscosity_pa_s": (1e-5, 1e-3)},
     lambda mass_flux_kg_m2_s, diameter_m, viscosity_pa_s: mass_flux_kg_m2_s * diameter_m / viscosity_pa_s),
    ("prandtl_number", {}, {"cp_j_kg_k": (1e3, 2e4), "viscosity_pa_s": (1e-6, 1e-3), "conductivity_w_m_k": (0.02, 2)},
     lambda cp_j_kg_k, viscosity_pa_s, conductivity_w_m_k: cp_j_kg_k * viscosity_pa_s / conductivity_w_m_k),
    ("peclet_number", {}, {"reynolds": (10, 1e6), "prandtl": (0.01, 9)}, lambda reynolds, prandtl: reynolds * prandtl),
    ("graetz_number", {}, {"reynolds": (10, 1e6), "prandtl": (0.01, 9), "diameter_m": (0.01, 1), "distance_m": (0.1, 9)},
     lambda reynolds, prandtl, diameter_m, distance_m: reynolds * prandtl * diameter_m / distance_m),
    ("rayleigh_number", {}, {"expansion_coefficient_1_k": (1e-4, 1e-2), "temperature_difference_k": (1, 90), "length_m": (0.1, 2),
                             "kinematic_viscosity_m2_s": (1e-7, 1e-5), "thermal_diffusivity_m2_s": (1e-7, 1e-5), "gravity_m_s2": (1, 20)},
     lambda expansion_coefficient_1_k, temperature_difference_k, length_m, kinematic_viscosity_m2_s, thermal_diffusivity_m2_s, gravity_m_s2:
     gravity_m_s2 * expansion_coefficient_1_k * temperature_difference_k * length_m**3 / (kinematic_viscosity_m2_s * thermal_diffusivity_m2_s)),
    ("nusselt_number", {}, {"heat_transfer_coefficient_w_m2_k": (10, 1e5), "length_m": (0.01, 2), "conductivity_w_m_k": (0.02, 2)},
     lambda heat_transfer_coefficient_w_m2_k, length_m, conductivity_w_m_k: heat_transfer_coefficient_w_m2_k * length_m / conductivity_w_m_k),
    ("heat_transfer_coefficient", {}, {"nusselt": (4, 900), "conductivity_w_m_k": (0.02, 2), "length_m": (0.01, 2)},
     lambda nusselt, conductivity_w_m_k, length_m: nusselt * conductivity_w_m_k / length_m),
    ("stanton_number", {}, {"nusselt": (4, 900), "reynolds": (10, 1e6), "prandtl": (0.01, 9)},
     lambda nusselt, reynolds, prandtl: nusselt / reynolds / prandtl),
    ("hydraulic_diameter", {}, {"flow_area_m2": (1e-4, 1), "wetted_perimeter_m": (0.1, 9)},
     lambda flow_area_m2, wetted_perimeter_m: 4 * flow_area_m2 / wetted_perimeter_m),
    ("rectangular_duct_hydraulic_diameter", {}, {"width_m": (1e-3, 1), "height_m": (1e-3, 1)},
     lambda width_m, height_m: 4 * width_m * height_m / (2 * width_m + 2 * height_m)),
    ("roughness_reynolds_number", {}, {"reynolds": (1e4, 1e6), "relative_roughness": (1e-4, 0.05), "darcy_friction_factor": (0.01, 0.1)},
     lambda reynolds, relative_roughness, darcy_friction_factor: reynolds * relative_roughness * math.sqrt(darcy_friction_factor / 8)),
    ("laminar_darcy_friction_factor", {}, {"reynolds": (1, 2300)}, lambda reynolds: 64 / reynolds),
    ("filonenko_friction_factor", {}, {"reynolds": (2300, 5e6)}, lambda reynolds: (1.82 * math.log10(reynolds) - 1.64) ** -2.0),
    ("haaland_friction_factor", {}, {"reynolds": (4e3, 1e8), "relative_roughness": (1e-6, 0.05)},
     lambda reynolds, relative_roughness: 1 / (1.8 * math.log10(6.9 / reynolds + (relative_roughness / 3.7) ** 1.11)) ** 2),
    ("blasius_pipe_friction_factor", {}, {"reynolds": (3e3, 1e5)}, lambda reynolds: 0.3164 * reynolds**-0.25),
    ("chen_friction_factor", {}, {"reynolds": (4e3, 1e8), "relative_roughness": (1e-6, 0.05)},
     lambda reynolds, relative_roughness: 0.25 / math.log10(relative_roughness / 3.7065 - 5.0452 / reynolds * math.log10(
         relative_roughness**1.1098 / 2.8257 + 5.8506 * reynolds**-0.8981)) ** 2),
    ("ito_curvature_friction_factor", {}, {"reynolds": (1e4, 1e6), "tube_radius_m": (1e-3, 0.01), "radius_of_curvature_m": (0.02, 1)},
     lambda reynolds, tube_radius_m, radius_of_curvature_m: reynolds**0.05 * (tube_radius_m / radius_of_curvature_m) ** 0.1),
    *[("laminar_thermal_entry_length", {"wall": wall}, {"reynolds": (1, 2300), "prandtl": (0.1, 9), "diameter_m": (0.01, 1)},
       lambda reynolds, prandtl, diameter_m, factor=factor, **_: factor * reynolds * prandtl * diameter_m) for wall, factor in ((LOW, 0.034), (HIGH, 0.043))],
    ("laminar_entry_nusselt", {"wall": LOW}, {"graetz": (1, 1000)}, lambda graetz, **_: 3.657 + 0.2362 * graetz**0.488 / math.exp(57.2 / graetz)),
    ("laminar_entry_nusselt", {"wall": LOW}, {"graetz": (1001, 1e6)}, lambda graetz, **_: 1.077 * graetz ** (1 / 3) - 0.7),
    ("laminar_entry_nusselt", {"wall": LOW, "average": True}, {"graetz": (0.1, 1e6)}, lambda graetz, **_:
     3.657 / math.tanh(2.264 / graetz ** (1 / 3) + 1.7 / graetz ** (2 / 3)) + 0.0499 * graetz * math.tanh(1 / graetz)),
    ("laminar_entry_nusselt", {"wall": HIGH}, {"graetz": (1, 667)}, lambda graetz, **_: 4.364 + 0.263 * graetz**0.506 / math.exp(41 / graetz)),
    ("laminar_entry_nusselt", {"wall": HIGH}, {"graetz": (668, 2e4)}, lambda graetz, **_: 1.302 * graetz ** (1 / 3) - 0.5),
    ("laminar_entry_nusselt", {"wall": HIGH}, {"graetz": (20001, 1e6)}, lambda graetz, **_: 1.302 * graetz ** (1 / 3) - 1),
    *[(name, {}, {"reynolds": (2301, 5e6), "prandtl": (0.7, 1e5), "darcy_friction_factor": (0.008, 0.05)},
       lambda reynolds, prandtl, darcy_friction_factor, less=less: (reynolds - less) * prandtl * (darcy_friction_factor / 8) / (
           1 + 12.7 * (prandtl ** (2 / 3) - 1) * math.sqrt(darcy_friction_factor / 8)))
      for name, less in (("gnielinski_nusselt", 1000), ("smooth_pipe_analogy_nusselt", 0))],
    *[("power_law_nusselt", {"form": form}, {"reynolds": (1e4, 1e7), "prandtl": (0.67, 100)},
       lambda reynolds, prandtl, factor=factor, power=power, **_: factor * reynolds**0.8 * prandtl**power)
      for form, factor, power in (("colburn", 0.023, 1 / 3), ("dittus_boelter", 0.0243, 0.4), ("mcadams", 0.0225, 0.4))],
    ("sieder_tate_nusselt", {}, {"reynolds": (1e4, 1e7), "prandtl": (0.67, 100), "bulk_to_wall_viscosity_ratio": (0.1, 10)},
     lambda reynolds, prandtl, bulk_to_wall_viscosity_ratio: 0.023 * reynolds**0.8 * prandtl ** (1 / 3) * bulk_to_wall_viscosity_ratio**0.14),
    ("gnielinski_power_law_nusselt", {}, {"reynolds": (2300, 5e6), "prandtl": (0.6, 1.5)},
     lambda reynolds, prandtl: 0.0214 * (reynolds**0.8 - 100) * prandtl**0.4),
    ("gnielinski_power_law_nusselt", {}, {"reynolds": (2300, 5e6), "prandtl": (1.501, 500)},
     lambda reynolds, prandtl: 0.012 * (reynolds**0.87 - 280) * prandtl**0.4),
    *[("property_ratio_nusselt_factor", {"fluid": fluid, "heating": heating}, {"ratio": ends}, lambda ratio, power=power, **_: ratio**power)
      for fluid, heating, ends, power in (("liquid", True, (0.025, 12.5), 0.11), ("liquid", False, (0.025, 12.5), 0.25),
                                          ("gas", True, (0.27, 2.7), 0.47), ("gas", False, (0.27, 2.7), 0.0))],
    ("property_ratio_friction_factor", {"fluid": "liquid", "heating": True}, {"ratio": (0.5, 1.0)}, lambda ratio, **_: (7 - ratio) / 6),
    ("property_ratio_friction_factor", {"fluid": "liquid", "heating": False}, {"ratio": (1.0, 2.0)}, lambda ratio, **_: ratio**-0.24),
    *[("property_ratio_friction_factor", {"fluid": "gas", "heating": heating}, {"ratio": (0.14, 3.3)}, lambda ratio, **_: ratio**0.23)
      for heating in (True, False)],
    *[("turbulent_entry_nusselt_ratio", {"inlet": inlet}, {"length_to_diameter": (3.01, 200)},
       lambda length_to_diameter, factor=factor, power=power, **_: 1 + factor * length_to_diameter**-power)
      for inlet, factor, power in (("long_straight_pipe", 0.9756, 0.76), ("square_edged_inlet", 2.4254, 0.676), ("bend_180_deg", 0.9759, 0.7),
                                   ("bend_90_deg", 1.0517, 0.629), ("sharp_elbow_90_deg", 2.0152, 0.614))],
    ("rough_pipe_nusselt", {}, {"reynolds": (1e6, 1e7), "prandtl": (0.5, 10), "relative_roughness": (0.002, 0.05), "darcy_friction_factor": (0.03, 0.08)},
     lambda reynolds, prandtl, relative_roughness, darcy_friction_factor: reynolds * prandtl * darcy_friction_factor / 8 / (
         1 + math.sqrt(darcy_friction_factor / 8) * (4.5 * (reynolds * relative_roughness * math.sqrt(darcy_friction_factor / 8)) ** 0.2
                                                     * math.sqrt(prandtl) - 8.48))),
    ("liquid_metal_nusselt", {"wall": HIGH}, {"peclet": (101, 1e4)}, lambda peclet, **_: 4.82 + 0.0185 * peclet**0.827),
    ("liquid_metal_nusselt", {"wall": LOW}, {"peclet": (1, 1e4)}, lambda peclet, **_: 5 + 0.025 * peclet**0.8),
    ("taylor_hydrogen_nusselt", {}, {"reynolds_bulk": (7500, 1.38e7), "prandtl_bulk": (0.5, 2), "wall_to_bulk_temperature_ratio": (1.1, 27.6),
                                     "distance_to_diameter": (2, 252)},
     lambda reynolds_bulk, prandtl_bulk, wall_to_bulk_temperature_ratio, distance_to_diameter:
     0.023 * reynolds_bulk**0.8 * prandtl_bulk**0.4 / wall_to_bulk_temperature_ratio ** (0.57 - 1.59 / distance_to_diameter)),
    ("hess_kunz_nusselt", {}, {"reynolds_film": (1e4, 1e7), "prandtl_film": (0.5, 2), "wall_to_bulk_kinematic_viscosity_ratio": (1, 50), "cl_factor": (0.5, 2)},
     lambda reynolds_film, prandtl_film, wall_to_bulk_kinematic_viscosity_ratio, cl_factor:
     cl_factor * 0.0208 * reynolds_film**0.8 * prandtl_film**0.4 * (1 + 0.01457 * wall_to_bulk_kinematic_viscosity_ratio)),
    ("sp125_sieder_tate_nusselt", {}, {"reynolds": (1e4, 1e7), "prandtl": (0.5, 9), "bulk_to_wall_viscosity_ratio": (0.1, 10), "coefficient": (0.01, 0.03)},
     lambda reynolds, prandtl, bulk_to_wall_viscosity_ratio, coefficient:
     coefficient * reynolds**0.8 * prandtl**0.4 * bulk_to_wall_viscosity_ratio**0.14),
    ("sp125_supercritical_film_coefficient", {}, {
        "specific_heat_j_kg_k": (1e3, 2e4), "viscosity_pa_s": (1e-6, 1e-4), "prandtl": (0.5, 2), "mass_flux_kg_m2_s": (1e2, 1e5), "hydraulic_diameter_m": (1e-3, 0.02),
        "bulk_temperature_k": (100, 400), "wall_temperature_k": (400, 1200)},
     lambda specific_heat_j_kg_k, viscosity_pa_s, prandtl, mass_flux_kg_m2_s, hydraulic_diameter_m, bulk_temperature_k, wall_temperature_k:
     0.029 * specific_heat_j_kg_k * viscosity_pa_s**0.2 * prandtl ** (-2 / 3) * mass_flux_kg_m2_s**0.8 * hydraulic_diameter_m**-0.2
     * (bulk_temperature_k / wall_temperature_k) ** 0.55),
    *[("curvature_heat_transfer_factor", {"side": side, "coolant_state": "gas"}, {
        "reynolds": (1e4, 1e7), "hydraulic_radius_m": (1e-3, 0.01), "radius_of_curvature_m": (0.02, 1)},
       lambda reynolds, hydraulic_radius_m, radius_of_curvature_m, power=power, **_: (reynolds * (hydraulic_radius_m / radius_of_curvature_m) ** 2) ** power)
      for side, power in (("concave", 0.05), ("convex", -0.05))],
    ("rte_coolant_nusselt", {}, {"reynolds": (1e4, 1e7), "prandtl": (0.5, 9), "coefficient": (0.01, 0.03), "curvature_factor": (0.5, 2), "entrance_factor": (1, 2)},
     lambda reynolds, prandtl, coefficient, curvature_factor, entrance_factor:
     coefficient * curvature_factor * entrance_factor * reynolds**0.8 * prandtl**0.4),
    *[("flat_plate_laminar_nusselt", {"average": average}, {"reynolds_x": (10, 1e5), "prandtl": (0.6, 99)},
       lambda reynolds_x, prandtl, factor=factor, **_: factor * reynolds_x**0.5 * prandtl ** (1 / 3)) for average, factor in ((False, 0.332), (True, 0.664))],
    ("flat_plate_turbulent_nusselt", {}, {"reynolds_x": (1e5, 1e9), "prandtl": (0.5, 99)}, lambda reynolds_x, prandtl:
     reynolds_x * prandtl * 0.2275 / (math.log(0.06 * reynolds_x) ** 2 + 12.7 * (prandtl ** (2 / 3) - 1) * math.sqrt(0.2275) * math.log(0.06 * reynolds_x))),
    *[("churchill_bernstein_cylinder_nusselt", {"form": form}, {"reynolds": ends, "prandtl": (0.5, 99)},
       lambda reynolds, prandtl, factor=factor, **_: 0.3 + 0.62 * reynolds**0.5 * prandtl ** (1 / 3) * (1 + (0.4 / prandtl) ** (2 / 3)) ** -0.25 * factor(reynolds))
      for form, ends, factor in (("full", (1, 1e7), lambda reynolds: (1 + (reynolds / 282000) ** (5 / 8)) ** (4 / 5)), ("low_re", (1, 3999), lambda reynolds: 1.0),
                                 ("mid_re", (40001, 399999), lambda reynolds: 1 + (reynolds / 282000) ** 0.5))],
    ("churchill_chu_vertical_plate_nusselt", {"form": "laminar"}, {"rayleigh": (1, 1e9), "prandtl": (0.01, 99)},
     lambda rayleigh, prandtl, **_: 0.68 + 0.67 * rayleigh**0.25 * (1 + (0.492 / prandtl) ** (9 / 16)) ** (-4 / 9)),
    ("churchill_chu_vertical_plate_nusselt", {"form": "all_range"}, {"rayleigh": (1, 1e12), "prandtl": (0.01, 99)},
     lambda rayleigh, prandtl, **_: (0.825 + 0.387 * rayleigh ** (1 / 6) * (1 + (0.492 / prandtl) ** (9 / 16)) ** (-8 / 27)) ** 2),
    ("taylor_wavelength", {}, {"liquid_density_kg_m3": (500, 1000), "vapor_density_kg_m3": (0.5, 50), "surface_tension_n_m": (0.01, 0.07), "gravity_m_s2": (1, 20)},
     lambda liquid_density_kg_m3, vapor_density_kg_m3, surface_tension_n_m, gravity_m_s2:
     2 * math.pi * math.sqrt(3 * surface_tension_n_m / gravity_m_s2 / (liquid_density_kg_m3 - vapor_density_kg_m3))),
    *[("peak_pool_boiling_heat_flux", {"form": form}, {"vapor_density_kg_m3": (0.5, 50), "latent_heat_j_kg": (1e5, 2e6), "surface_tension_n_m": (0.01, 0.07),
                                                       "liquid_density_kg_m3": (500, 1000), "gravity_m_s2": (1, 20)},
       lambda vapor_density_kg_m3, latent_heat_j_kg, surface_tension_n_m, liquid_density_kg_m3, gravity_m_s2, factor=factor, **_:
       factor * vapor_density_kg_m3**0.5 * latent_heat_j_kg * (gravity_m_s2 * (liquid_density_kg_m3 - vapor_density_kg_m3) * surface_tension_n_m) ** (1 / 4))
      for form, factor in (("flat_plate", 0.149), ("zuber", 0.131))],
    ("burnout_margin_screen", {}, {"heat_flux_w_m2": (1e5, 1e7), "burnout_heat_flux_w_m2": (1e6, 1e7)},
     lambda heat_flux_w_m2, burnout_heat_flux_w_m2: heat_flux_w_m2 / burnout_heat_flux_w_m2),
    ("corrected_latent_heat", {}, {"latent_heat_j_kg": (1e5, 2e6), "liquid_specific_heat_j_kg_k": (1e3, 5e3), "saturation_minus_wall_k": (1, 50), "liquid_prandtl": (0.6, 99)},
     lambda latent_heat_j_kg, liquid_specific_heat_j_kg_k, saturation_minus_wall_k, liquid_prandtl:
     latent_heat_j_kg + (0.683 - 0.228 / liquid_prandtl) * liquid_specific_heat_j_kg_k * saturation_minus_wall_k),
    ("film_condensation_vertical_plate_nusselt", {}, {
        "length_m": (0.01, 1), "liquid_density_kg_m3": (500, 1000), "vapor_density_kg_m3": (0.5, 50), "corrected_latent_heat_j_kg": (1e5, 2e6),
        "liquid_kinematic_viscosity_m2_s": (1e-7, 1e-5), "liquid_conductivity_w_m_k": (0.1, 1), "saturation_minus_wall_k": (1, 50), "gravity_m_s2": (1, 20)},
     lambda length_m, liquid_density_kg_m3, vapor_density_kg_m3, corrected_latent_heat_j_kg, liquid_kinematic_viscosity_m2_s, liquid_conductivity_w_m_k,
     saturation_minus_wall_k, gravity_m_s2: 0.9428 * (gravity_m_s2 * (liquid_density_kg_m3 - vapor_density_kg_m3) * corrected_latent_heat_j_kg * length_m**3
                                                      / (liquid_kinematic_viscosity_m2_s * liquid_conductivity_w_m_k * saturation_minus_wall_k)) ** 0.25),
    ("hatch_papell_velocity_ratio_function", {}, {"gas_to_coolant_velocity_ratio": (1, 9)},
     lambda gas_to_coolant_velocity_ratio: 1 + 0.4 * math.atan(gas_to_coolant_velocity_ratio - 1)),
    ("hatch_papell_velocity_ratio_function", {}, {"gas_to_coolant_velocity_ratio": (0.2, 0.99)},
     lambda gas_to_coolant_velocity_ratio: gas_to_coolant_velocity_ratio ** (-1.5 * (1 / gas_to_coolant_velocity_ratio - 1))),
]
#: Name, valid arguments, the one that changes, its lowest and highest value, and which of them do not belong to the range.
RANGES: list[tuple[str, dict[str, Any], str, float | None, float | None, str]] = [
    ("laminar_darcy_friction_factor", {}, "reynolds", None, 2300.0, ""),
    ("filonenko_friction_factor", {}, "reynolds", 2300.0, 5e6, ""),
    ("haaland_friction_factor", {"relative_roughness": 0.01}, "reynolds", 4000.0, 1e8, ""),
    ("haaland_friction_factor", {"reynolds": 1e5}, "relative_roughness", 0.0, 0.05, ""),
    ("blasius_pipe_friction_factor", {}, "reynolds", 3000.0, 1e5, ""),
    ("colebrook_friction_factor", {"relative_roughness": 0.01}, "reynolds", 3000.0, 1e8, ""),
    ("colebrook_friction_factor", {"reynolds": 1e5}, "relative_roughness", 0.0, 0.05, ""),
    ("laminar_thermal_entry_length", {"prandtl": 1.0, "diameter_m": 0.1, "wall": LOW}, "reynolds", None, 2300.0, ""),
    ("gnielinski_nusselt", {"prandtl": 1.0}, "reynolds", 2300.0, 5e6, ""),
    ("gnielinski_nusselt", {"reynolds": 1e5}, "prandtl", 0.6, 1e5, ""),
    ("smooth_pipe_analogy_nusselt", {"prandtl": 1.0, "darcy_friction_factor": 0.02}, "reynolds", 2300.0, None, "low"),
    ("smooth_pipe_analogy_nusselt", {"reynolds": 1e5}, "prandtl", 0.7, None, ""),
    ("power_law_nusselt", {"prandtl": 1.0}, "reynolds", 1e4, None, ""),
    ("power_law_nusselt", {"reynolds": 1e5}, "prandtl", 0.67, 100.0, ""),
    ("gnielinski_power_law_nusselt", {"prandtl": 1.0}, "reynolds", 2300.0, 5e6, ""),
    ("gnielinski_power_law_nusselt", {"reynolds": 1e5}, "prandtl", 0.6, 500.0, ""),
    ("property_ratio_nusselt_factor", {"fluid": "liquid", "heating": True}, "ratio", 0.025, 12.5, ""),
    ("property_ratio_nusselt_factor", {"fluid": "gas", "heating": True}, "ratio", 0.27, 2.7, ""),
    ("property_ratio_friction_factor", {"fluid": "gas", "heating": True}, "ratio", 0.14, 3.3, ""),
    ("turbulent_entry_nusselt_ratio", {"inlet": "square_edged_inlet"}, "length_to_diameter", 3.0, None, "low"),
    ("rough_pipe_nusselt", {"prandtl": 1.0, "relative_roughness": 0.05, "darcy_friction_factor": 0.3}, "reynolds", 1e4, None, ""),
    ("rough_pipe_nusselt", {"reynolds": 1e6, "relative_roughness": 0.01, "darcy_friction_factor": 0.04}, "prandtl", 0.5, 10.0, ""),
    ("rough_pipe_nusselt", {"reynolds": 1e6, "prandtl": 1.0, "darcy_friction_factor": 0.04}, "relative_roughness", 0.002, 0.05, ""),
    # The friction factor at which Re e/D sqrt(f/8) is 70, the start of the fully rough regime.
    ("rough_pipe_nusselt", {"reynolds": 1e5, "prandtl": 1.0, "relative_roughness": 0.01}, "darcy_friction_factor", 0.0392, None, "low"),
    ("liquid_metal_nusselt", {"wall": HIGH}, "peclet", 100.0, None, "low"),
    ("taylor_hydrogen_nusselt", {"reynolds_bulk": 1e6, "prandtl_bulk": 1.0, "wall_to_bulk_temperature_ratio": 3.0}, "distance_to_diameter", 2.0, 252.0, ""),
    ("taylor_hydrogen_nusselt", {"reynolds_bulk": 1e6, "prandtl_bulk": 1.0, "distance_to_diameter": 50.0}, "wall_to_bulk_temperature_ratio", 1.1, 27.6, ""),
    ("taylor_hydrogen_nusselt", {"distance_to_diameter": 50.0, "prandtl_bulk": 1.0, "wall_to_bulk_temperature_ratio": 3.0}, "reynolds_bulk", 7500.0, 1.38e7, ""),
    ("flat_plate_laminar_nusselt", {"reynolds_x": 1e4}, "prandtl", 0.6, None, ""),
    ("flat_plate_turbulent_nusselt", {"reynolds_x": 1e6}, "prandtl", 0.5, None, ""),
    ("flat_plate_turbulent_power_law_nusselt", {"reynolds_x": 1e6, "fluid": "nonmetallic_liquid"}, "prandtl", None, 85.0, ""),
    ("churchill_bernstein_cylinder_nusselt", {"reynolds": 1.0}, "prandtl", 0.2, None, ""),
    ("churchill_bernstein_cylinder_nusselt", {"prandtl": 1.0, "form": "low_re"}, "reynolds", None, 4000.0, "high"),
    ("churchill_bernstein_cylinder_nusselt", {"prandtl": 1.0, "form": "mid_re"}, "reynolds", 40000.0, 400000.0, "low high"),
    ("churchill_chu_vertical_plate_nusselt", {"prandtl": 1.0}, "rayleigh", None, 1e9, ""),
    ("hess_kunz_cl_factor", {"geometry": "straight"}, "bulk_temperature_k", 50 / 1.8, 85 / 1.8, ""),
    ("hess_kunz_cl_factor", {"geometry": "curved"}, "bulk_temperature_k", 60 / 1.8, 85 / 1.8, ""),
    ("peak_pool_boiling_heat_flux", {"vapor_density_kg_m3": 0.6, "latent_heat_j_kg": 2.26e6, "surface_tension_n_m": 0.0589, "liquid_density_kg_m3": 958.0,
                                     "gravity_m_s2": 9.8}, "heater_width_m",
     3 * 2 * math.pi * math.sqrt(3 * 0.0589 / 9.8 / 957.4), None, ""),
    ("ethanol_burnout_heat_flux", {"subcooling_k": 100 / 1.8}, "velocity_m_s", 6.67 * 0.3048, 242.3 * 0.3048, ""),
    ("ethanol_burnout_heat_flux", {"subcooling_k": 100 / 1.8, "velocity_m_s": 10.0}, "pressure_pa", 144 * PSI, 703 * PSI, ""),
    ("mmh_burnout_heat_flux", {"subcooling_k": 100 / 1.8}, "velocity_m_s", 10 * 0.3048, 56 * 0.3048, ""),
    ("corrected_latent_heat", {"latent_heat_j_kg": 2e6, "liquid_specific_heat_j_kg_k": 4e3, "saturation_minus_wall_k": 10.0}, "liquid_prandtl", 0.6, None, ""),
]


def number(answer: Any) -> float:
    return float(getattr(answer, "value", answer))


class Formulas(unittest.TestCase):
    def test_random_points(self) -> None:
        for name, fixed, ranges, formula in FORMULAS:
            chance = random.Random(f"{name} {fixed}")
            for _ in range(12):
                values = {key: low * (high / low) ** chance.random() for key, (low, high) in ranges.items()}
                found, expected = number(getattr(cv, name)(**fixed, **values)), formula(**fixed, **values)
                self.assertTrue(math.isclose(found, expected, rel_tol=1e-12), f"{name} {fixed} {values}: {found}, {expected}")

    def test_colebrook_from_its_equation(self) -> None:
        chance = random.Random(6)
        for _ in range(40):
            reynolds, roughness = 3e3 * (1e8 / 3e3) ** chance.random(), chance.choice((0.0, 0.05 * 10 ** (-4 * chance.random())))
            root = cv.colebrook_friction_factor(reynolds, roughness).value ** -0.5
            self.assertAlmostEqual(root / (-2 * math.log10(roughness / 3.71 + 2.51 * root / reynolds)), 1.0, places=11)

    def test_the_branch_changes_at_the_stated_value(self) -> None:
        for wall, switch, before, after in (
                (LOW, 1000.0, lambda gz: 3.657 + 0.2362 * gz**0.488 * math.exp(-57.2 / gz), lambda gz: 1.077 * gz ** (1 / 3) - 0.7),
                (HIGH, 667.0, lambda gz: 4.364 + 0.263 * gz**0.506 * math.exp(-41 / gz), lambda gz: 1.302 * gz ** (1 / 3) - 0.5),
                (HIGH, 2e4, lambda gz: 1.302 * gz ** (1 / 3) - 0.5, lambda gz: 1.302 * gz ** (1 / 3) - 1.0)):
            for graetz, formula in ((switch, before), (1.001 * switch, after)):
                self.assertAlmostEqual(cv.laminar_entry_nusselt(graetz, wall).value / formula(graetz), 1.0, places=12)
        for prandtl, value in ((1.5, 0.0214 * (1e5**0.8 - 100) * 1.5**0.4), (1.501, 0.012 * (1e5**0.87 - 280) * 1.501**0.4)):
            self.assertAlmostEqual(cv.gnielinski_power_law_nusselt(1e5, prandtl).value / value, 1.0, places=12)
        self.assertAlmostEqual(cv.hatch_papell_velocity_ratio_function(1.01), 1.0 + 0.4 * math.atan(0.01), places=12)

    def test_hatch_papell_film_and_what_it_warns_of(self) -> None:
        case = {"heat_transfer_coefficient_w_m2_k": 100.0, "slot_length_m": 0.5, "coolant_specific_heat_j_kg_k": 1000.0, "slot_height_m": 0.002,
                "gas_velocity_m_s": 200.0, "coolant_velocity_m_s": 100.0, "coolant_thermal_diffusivity_m2_s": 2e-5}
        rate = (0.002 * 200.0 / 2e-5) ** 0.125 * (1.0 + 0.4 * math.atan(1.0))
        for wanted, warned in ((0.999, False), (0.5, False), (0.2003, False), (0.1997, True)):
            distance = (0.04 - math.log(wanted) / rate) * 0.05 * 1000.0 / 50.0
            found = cv.hatch_papell_effectiveness(**case, distance_m=distance, coolant_mass_flow_kg_s=0.05)
            self.assertAlmostEqual(found.value, wanted, places=12)
            self.assertEqual("below_validated_effectiveness" in {item.code for item in found.warnings}, warned)
            back = cv.hatch_papell_required_coolant_flow(**case, distance_m=distance, effectiveness=wanted)
            self.assertAlmostEqual(back.value, 0.05, places=12)
        self.assertEqual(cv.hatch_papell_effectiveness(**case, distance_m=0.0399, coolant_mass_flow_kg_s=0.05).value, 1.0)
        self.assertLess(cv.hatch_papell_effectiveness(**case, distance_m=0.0401, coolant_mass_flow_kg_s=0.05).value, 1.0)

    def test_regimes_that_only_give_a_note(self) -> None:
        def codes(answer: Any) -> set[str]:
            return {item.code for item in answer.warnings}

        for group, noted in ((0.99, True), (1.01, False)):
            answer = cv.curvature_heat_transfer_factor(1e4 * group, 0.01, 1.0, "concave", "gas")
            self.assertEqual("curvature_group_below_one" in codes(answer), noted)
        for pressure, speed, noted in ((249.0, 59.0, False), (251.0, 59.0, True), (249.0, 61.0, True)):
            answer = cv.ethanol_burnout_heat_flux(speed * 0.3048, 50.0, pressure_pa=pressure * PSI)
            self.assertEqual("mild_transition_regime" in codes(answer), noted)

    def test_hydrogen_near_the_critical_point(self) -> None:
        """Taylor's region: from 45 R to the peak of the heat capacity, below 530 psia."""
        for temperature, pressure, inside in ((25.1, 2e6, True), (24.9, 2e6, False), (30.0, 529 * PSI, True), (30.0, 531 * PSI, False)):
            self.assertEqual(cv.taylor_near_critical_region(temperature, pressure).in_region, inside, (temperature, pressure))

    def test_the_peak_of_the_heat_capacity_is_sought_up_to_three_critical_temperatures(self) -> None:
        critical = reference_fluid_model("helium")
        self.assertLess(cv.pseudocritical_temperature("helium", 14.4 * critical.p_crit_pa), 3.0 * critical.t_crit_k)
        with self.assertRaises(DomainError):  # it lies at 3.05
            cv.pseudocritical_temperature("helium", 15.0 * critical.p_crit_pa)

    def test_nusselt_number_of_the_supercritical_film(self) -> None:
        answer = cv.sp125_supercritical_film_heat_transfer(fluid="parahydrogen", bulk_temperature_k=80.0, wall_temperature_k=600.0, pressure_pa=8e6,
                                                           mass_flux_kg_m2_s=3000.0, hydraulic_diameter_m=0.002, viscosity_pa_s=5e-6, conductivity_w_m_k=0.1)
        self.assertAlmostEqual(answer.nusselt / (answer.heat_transfer_coefficient_w_m2_k * 0.002 / 0.1), 1.0, places=12)

    def test_every_correlation_has_an_entry(self) -> None:
        """A new correlation needs its formula here, or a test of its own that is named here."""
        elsewhere = {"roughness_regime", "colebrook_friction_factor", "laminar_fully_developed_nusselt",
                     "taylor_temperature_ratio_exponent", "hess_kunz_cl_factor", "pseudocritical_temperature", "taylor_near_critical_region",
                     "taylor_hydrogen_coefficient", "hess_kunz_coefficient", "sp125_supercritical_film_heat_transfer",
                     "flat_plate_turbulent_power_law_nusselt", "rohsenow_heat_flux", "rohsenow_wall_superheat", "ethanol_burnout_heat_flux",
                     "mmh_burnout_heat_flux", "hatch_papell_effectiveness", "hatch_papell_required_coolant_flow", "film_cooled_wall_temperature"}
        functions = {name for name in cv.__all__ if callable(getattr(cv, name)) and not isinstance(getattr(cv, name), type)}
        self.assertEqual(functions - {entry[0] for entry in FORMULAS} - elsewhere, set())


class Ranges(unittest.TestCase):
    def test_the_ends_belong_to_the_range_and_what_lies_beyond_is_refused(self) -> None:
        for name, fixed, key, low, high, excluded in RANGES:
            function = getattr(cv, name)
            for end, side in ((low, "low"), (high, "high")):
                if end is None:
                    continue
                inward, outward = (1e-6, -1e-6) if side == "low" else (-1e-6, 1e-6)
                with self.subTest(name, field=key, end=end):
                    if end:
                        function(**fixed, **{key: end * (1.0 + inward)})
                    if side in excluded:
                        with self.assertRaises(DomainError):
                            function(**fixed, **{key: end})
                    else:
                        function(**fixed, **{key: end})
                        with self.assertRaises(DomainError):
                            function(**fixed, **{key: end * (1.0 + outward) if end else -1e-6})


if __name__ == "__main__":
    unittest.main()
