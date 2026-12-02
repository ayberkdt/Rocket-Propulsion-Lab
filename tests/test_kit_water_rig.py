"""Geometry, annular conduction and API verification for the drawn KIT rig."""

from __future__ import annotations

import json
import unittest
from math import cos, cosh, log, log10, pi, sin, sinh, sqrt
from pathlib import Path
from statistics import mean

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.heat_transfer.annular_wall import LinearWallConductivity, SectorHeatedWall
from rocket_propulsion.heat_transfer.convection import colebrook_friction_factor
from rocket_propulsion.heat_transfer.kit_water_rig import (
    kit_heater_fluxes,
    kit_water_geometry,
    solve_kit_water_rig,
)
from scripts.kit_copper_water_vv import verify as verify_copper_water
from scripts.kit_water_axial_nusselt_vv import verify as verify_axial_nusselt
from scripts.kit_water_heat_budget_vv import _fit as fit_heat_budget
from scripts.kit_water_pressure_transfer_vv import verify as verify_pressure_transfer

FIXTURES = Path(__file__).parent / "reference_data" / "thermal_experiment"


class KITWaterExperimentalValidationTests(unittest.TestCase):
    def test_axial_entry_effect_with_published_nickel_water_measurements(self) -> None:
        report = verify_axial_nusselt()
        self.assertEqual(len(report["results"]), 24)
        self.assertEqual({row["plane"] for row in report["results"]},
                         {"PM1", "PM2", "PM3", "PM4", "PM5", "PM7", "PM9", "PM10"})
        inlet = report["scores"]["x_over_d_below_10"]
        self.assertLess(inlet["kit_steady"]["mae"], 0.5 * inlet["fully_developed"]["mae"])
        self.assertLess(report["scores"]["all"]["kit_steady"]["mae"], 0.04)

    def test_isothermal_residual_transfers_partly_to_heated_pressure(self) -> None:
        report = verify_pressure_transfer()
        self.assertEqual(len(report["isothermal_points"]), 4)
        self.assertLess(report["isothermal_ratio"], 1.0)
        in_range = report["groups"]["within_isothermal_range"]
        self.assertEqual(in_range["runs"], 11)
        nominal = in_range["scores"]["nominal_pressure_pa"]
        transferred = in_range["scores"]["isothermal_ratio_pressure_pa"]
        self.assertLess(transferred["mae_pa"], 0.5 * nominal["mae_pa"])
        self.assertLess(report["groups"]["all_high"]["maximum_flow_verification_residual_pa"], 3.0)


class AnnularWallTests(unittest.TestCase):
    def test_heat_budget_fit_recovers_gain_and_enforces_passive_exterior_loss(self) -> None:
        calibration_rows = [(1800.0, 1.5, 340.0), (3200.0, 4.0, 520.0), (2750.0, 6.0, 680.0)]
        for loss in (29.0, -15.0):
            training = [
                {"nominal_power_w": power, "ambient_sensitivity_m2_k": sensitivity,
                 "capacity_rate_w_k": rate, "reference": {"heat_to_water_w": 0.975 * power - loss * sensitivity}}
                for power, sensitivity, rate in calibration_rows
            ]
            result = fit_heat_budget(training)
            gain, coefficient = result["gain_and_loss"]
            if loss > 0:
                self.assertAlmostEqual(gain, 0.975, places=12)
                self.assertAlmostEqual(coefficient, loss, places=10)
            else:
                self.assertEqual((gain, coefficient), result["gain"])
                self.assertEqual(coefficient, 0.0)

    def test_nickel_mixing_improves_the_held_out_copper_water_profiles(self) -> None:
        report = verify_copper_water()
        self.assertEqual(len(report["results"]), 16)
        profiles = [row for row in report["results"] if "profile" in row]
        self.assertEqual(len(profiles), 4)
        for row in profiles:
            with self.subTest(reynolds=row["reynolds"]):
                profile = row["profile"]
                self.assertEqual(len(profile["reference_theta"]), 10)
                error = profile["mae_theta"]
                resolution = max(profile["digitization_tolerance_theta"])
                self.assertLess(error["nickel_mixing"] + resolution, error["uniform_film"])
                self.assertLess(error["observed_mean_nickel_mixing"] + resolution, error["observed_mean_uniform_film"])
                self.assertLessEqual(profile["symmetry_mae_floor_theta"], error["nickel_mixing"])
                trial = profile["sector_imbalance_holdout"]
                self.assertGreater(trial["outer_sector_fraction"], 0.0)
                self.assertLess(trial["heated_mae_theta"]["unequal"], trial["heated_mae_theta"]["equal"])
                self.assertLess(trial["unheated_mae_theta"]["unequal"], trial["unheated_mae_theta"]["equal"])

    def test_uniform_annulus_matches_exact_radial_resistance(self) -> None:
        wall = SectorHeatedWall(0.00125, 75.6, (46000.0,) * 6, 290.0, 16.0)
        ri, bulk, hi = 0.00855, 313.0, 1800.0
        ro = ri + wall.thickness_m
        radial_resistance = log(ro / ri) / (2.0 * pi * wall.conductivity_w_m_k)
        film_resistance = 1.0 / (2.0 * pi * ri * hi)
        applied_w_m = 46000.0 * 2.0 * pi * ri
        outside_conductance = 16.0 * 2.0 * pi * ro
        expected_q = (applied_w_m - outside_conductance * (bulk - 290.0)) / (
            1.0 + outside_conductance * (radial_resistance + film_resistance)
        )
        surface = wall.mean_state(ri, bulk, hi)
        self.assertAlmostEqual(surface.inner_temperature_k, bulk + expected_q * film_resistance, places=10)
        self.assertAlmostEqual(surface.outer_temperature_k, bulk + expected_q * (radial_resistance + film_resistance))
        self.assertAlmostEqual(surface.ambient_heat_loss_w_per_m + expected_q, applied_w_m)
        junction = wall.temperatures_at(ri, bulk, hi, (0, 90, 270), depth_from_inner_surface_m=0.0008)
        for point in junction:
            self.assertAlmostEqual(point.temperature_k, surface.inner_temperature_k + expected_q *
                                   log((ri + 0.0008) / ri) / (2.0 * pi * wall.conductivity_w_m_k))

    def test_sector_heating_rotates_and_preserves_mean(self) -> None:
        angles = tuple(range(0, 360, 2))
        top = SectorHeatedWall(0.00125, 75.6, kit_heater_fluxes("top", 65000.0))
        bottom = SectorHeatedWall(0.00125, 75.6, kit_heater_fluxes("bottom", 65000.0))
        top_points = top.temperatures_at(0.00855, 300.0, 2200.0, angles, depth_from_inner_surface_m=0.0)
        bottom_points = bottom.temperatures_at(0.00855, 300.0, 2200.0, angles, depth_from_inner_surface_m=0.0)
        temp = [point.temperature_k for point in top_points]
        self.assertGreater(temp[45], temp[135])
        self.assertAlmostEqual(mean(temp), top.mean_state(0.00855, 300.0, 2200.0).inner_temperature_k)
        for a, b in zip(top_points, bottom_points[90:] + bottom_points[:90], strict=True):
            self.assertAlmostEqual(a.temperature_k, b.temperature_k, places=10)

    def test_contact_gaps_preserve_sector_power_and_create_sixfold_pattern(self) -> None:
        solid = SectorHeatedWall(0.00125, 75.6, (46000.0,) * 6, sector_gap_degrees=12.0)
        self.assertEqual(solid.mean_applied_flux_w_m2, 46000.0)
        modes = solid.applied_flux_modes(6)
        for cosine, sine in modes[:5]:
            self.assertAlmostEqual(cosine, 0.0, places=8)
            self.assertAlmostEqual(sine, 0.0, places=8)
        self.assertAlmostEqual(modes[5][0], -2 * 46000 * sin(0.8 * pi) / (0.8 * pi))
        peaks = solid.temperatures_at(0.00855, 293.15, 2200.0, (0, 30, 60), depth_from_inner_surface_m=0.0)
        self.assertGreater(peaks[1].temperature_k, peaks[0].temperature_k)
        self.assertAlmostEqual(peaks[0].temperature_k, peaks[2].temperature_k)

    def test_sensor_reduction_recovers_exact_adiabatic_outer_mode(self) -> None:
        radius, depth, thickness, conductivity = 0.00855, 0.0008, 0.00125, 75.6
        solid = SectorHeatedWall(thickness, conductivity, (0.0,))
        angles = [2.0 * pi * i / 12 for i in range(12)]
        outer_log = log((radius + thickness) / radius)
        sensor_log = log((radius + thickness) / (radius + depth))
        temperatures = [300.0 + 2.0 * cosh(sensor_log) * cos(angle) for angle in angles]
        reconstructed = solid.reduce_uniform_sensor_ring(radius, depth, temperatures, modes=5)
        for angle, inner, flux in zip(angles, reconstructed.inner_surfaces_k, reconstructed.inner_heat_fluxes_w_m2, strict=True):
            self.assertAlmostEqual(inner, 300.0 + 2.0 * cosh(outer_log) * cos(angle), places=10)
            self.assertAlmostEqual(flux, -2.0 * conductivity / radius * sinh(outer_log) * cos(angle), places=7)

    def test_angular_fluid_mixing_conserves_cross_section_heat_and_reduces_temperature_range(self) -> None:
        radius, bulk, film = 0.00855, 293.15, 2200.0
        flux = kit_heater_fluxes("top", 65000.0)
        uniform = SectorHeatedWall(0.00125, 75.6, flux, sector_gap_degrees=12.0)
        mixed = SectorHeatedWall(0.00125, 75.6, flux, sector_gap_degrees=12.0, angular_fluid_mixing_ratio=0.38)
        angles = tuple(range(360))
        unmixed_t = [point.temperature_k for point in uniform.temperatures_at(
            radius, bulk, film, angles, depth_from_inner_surface_m=0.0,
        )]
        mixed_t = [point.temperature_k for point in mixed.temperatures_at(
            radius, bulk, film, angles, depth_from_inner_surface_m=0.0,
        )]
        mixed_flux = mixed.inner_heat_fluxes_at(radius, bulk, film, angles)
        self.assertLess(max(mixed_t) - min(mixed_t), max(unmixed_t) - min(unmixed_t))
        self.assertAlmostEqual(mean(mixed_t), mean(unmixed_t), places=10)
        self.assertAlmostEqual(mean(mixed_flux), mixed.mean_applied_flux_w_m2, places=7)

    def test_nickel_conductivity_interpolates_and_reports_envelope(self) -> None:
        measured = LinearWallConductivity(94.651, -0.065, (283.15, 333.15))
        solid = SectorHeatedWall(0.00125, 75.6, (46000.0,) * 6, conductivity_curve=measured)
        state = solid.mean_state(0.00855, 293.15, 2200.0)
        mid_wall = mean((state.inner_temperature_k, state.outer_temperature_k))
        self.assertTrue(state.conductivity_inside_measured_range)
        self.assertAlmostEqual(state.conductivity_w_m_k, 94.651 - 0.065 * mid_wall)
        high = solid.mean_state(0.00855, 340.0, 2200.0)
        self.assertFalse(high.conductivity_inside_measured_range)
        self.assertAlmostEqual(high.conductivity_w_m_k, 94.651 - 0.065 * 333.15)


class KitWaterRigTests(unittest.TestCase):
    def test_geometry_and_primary_source_cases(self) -> None:
        geometry = kit_water_geometry()
        self.assertEqual(geometry.nickel_length_m, 2.233)
        self.assertEqual(geometry.wall_thickness_m, 0.00125)
        self.assertEqual(geometry.inner_diameter_m, 0.0171)
        self.assertAlmostEqual(geometry.nickel_outlet_unheated_length_m, 0.083)
        self.assertEqual(geometry.mechanical_heater_seat_length_m, 1.513)
        self.assertEqual(geometry.effective_heated_length_m, 1.510)
        self.assertEqual(geometry.heater_separator_thickness_m, 0.002)
        self.assertEqual(geometry.nominal_heater_gap_degrees, 12.0)
        self.assertEqual(sum(len(plane.azimuths_deg) for plane in geometry.wall_planes), 70)
        self.assertEqual([plane.from_nickel_inlet_m for plane in geometry.wall_planes],
                         [0.72, 0.8, 0.88, 0.96, 1.12, 1.28, 1.44, 1.60, 1.76, 1.92])
        fixture = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))
        self.assertEqual(sum(case["layout"] == "top" for case in fixture["runs"]), 68)
        self.assertEqual(sum(case["layout"] == "bottom" for case in fixture["runs"]), 58)
        for case in fixture["runs"]:
            self.assertEqual(len(case["wall_theta"]), 12)
            self.assertEqual(len(case["wall_theta_expanded_uncertainty"]), 12)

    def test_connected_segment_results_observe_junctions_and_conserve_energy(self) -> None:
        rig = solve_kit_water_rig(
            inlet_temperature_k=290.0, inlet_pressure_pa=150000.0, mass_flow_kg_s=0.2,
            heater_fluxes_w_m2=kit_heater_fluxes("top", 46000.0), ambient_heat_transfer_coefficient_w_m2_k=20.0,
            cells=16,
        )
        self.assertAlmostEqual(rig.heated_section.inlet.pressure_pa, rig.upstream_unheated.outlet.pressure_pa)
        self.assertAlmostEqual(rig.downstream_unheated.inlet.pressure_pa, rig.heated_section.outlet.pressure_pa)
        self.assertAlmostEqual(rig.heater_wall_energy_residual_w, 0.0, delta=1e-6)
        self.assertGreater(rig.ambient_heat_loss_w, 0.0)
        self.assertAlmostEqual(rig.heat_to_water_w + rig.ambient_heat_loss_w, rig.heater_input_w, places=5)
        self.assertGreater(rig.nickel_span_pressure_drop_pa, rig.heated_span_pressure_drop_pa)
        pm9 = rig.planes[8]
        self.assertEqual(pm9.fluid.x_m, 1.12)
        self.assertGreater(pm9.inner_surface[3].temperature_k, pm9.inner_surface[9].temperature_k)
        self.assertEqual(len(pm9.inner_wall_heat_flux_w_m2), len(pm9.inner_surface))
        self.assertGreater(pm9.inner_wall_heat_flux_w_m2[3], pm9.inner_wall_heat_flux_w_m2[9])
        self.assertGreater(pm9.embedded_thermocouples[3].temperature_k, pm9.inner_surface[3].temperature_k)
        self.assertEqual(pm9.embedded_thermocouples[3].depth_from_inner_surface_m, 0.0008)

    def test_api_accepts_individual_heaters_and_refuses_two_controls(self) -> None:
        response = dispatch_calculation("/api/v1/kit-water-rig", {"heater_fluxes_w_m2": [46000, 0, 0, 0, 0, 0], "cells": 8})
        self.assertEqual(len(response["planes"][8]["embedded_thermocouples"]), 12)
        self.assertIsNone(response["pressure_taps"])
        json.dumps(response, allow_nan=False)
        with self.assertRaises(InputError):
            dispatch_calculation("/api/v1/kit-water-rig", {"heater_layout": "top", "heater_fluxes_w_m2": [0] * 6})

    def test_kit_mixing_selection_and_experimental_envelope(self) -> None:
        endpoint = "/api/v1/kit-water-rig"
        controls = {"heater_layout": "top", "heater_flux_w_m2": 65000, "inlet_temperature_k": 291, "cells": 8}
        calibrated = dispatch_calculation(endpoint, controls)
        uniform = dispatch_calculation(endpoint, controls | {"angular_mixing_model": "uniform_film"})
        fallback = dispatch_calculation(endpoint, controls | {"inlet_temperature_k": 301})
        self.assertGreater(calibrated["angular_fluid_mixing_ratio"], 0.0)
        self.assertEqual(uniform["angular_fluid_mixing_ratio"], 0.0)
        self.assertEqual(fallback["angular_fluid_mixing_ratio"], 0.0)
        self.assertEqual(calibrated["heated_span_pressure_drop_pa"], uniform["heated_span_pressure_drop_pa"])
        self.assertEqual(calibrated["heat_to_water_w"], uniform["heat_to_water_w"])
        self.assertLess(calibrated["planes"][8]["max_inner_temperature_k"], uniform["planes"][8]["max_inner_temperature_k"])
        with self.assertRaises(InputError):
            dispatch_calculation(endpoint, controls | {"angular_mixing_model": "unknown"})

    def test_supplied_mixing_and_unequal_sector_powers_preserve_the_mean_balance(self) -> None:
        endpoint = "/api/v1/kit-water-rig"
        controls = {"heater_powers_w": [1080, 1000, 920, 0, 0, 0], "cells": 8}
        configured = {"angular_mixing_model": "specified_ratio", "angular_fluid_mixing_ratio": "0.38"}
        baseline = dispatch_calculation(endpoint, controls)
        mixed = dispatch_calculation(endpoint, controls | configured)
        self.assertAlmostEqual(mixed["heater_input_w"], 3000.0)
        for key in ("heater_input_w", "heat_to_water_w", "heated_span_pressure_drop_pa"):
            self.assertEqual(mixed[key], baseline[key])
        self.assertAlmostEqual(mixed["heater_wall_energy_residual_w"], 0.0, delta=1e-6)
        pm9 = mixed["planes"][8]
        self.assertEqual(pm9["angular_fluid_mixing_ratio"], 0.38)
        self.assertIsNone(pm9["buoyancy_rayleigh_to_threshold_ratio"])
        self.assertLess(pm9["max_inner_temperature_k"], baseline["planes"][8]["max_inner_temperature_k"])
        self.assertGreater(pm9["inner_surface"][1]["temperature_k"], pm9["inner_surface"][5]["temperature_k"])
        for invalid in (
            {"angular_mixing_model": "specified_ratio"},
            {"angular_fluid_mixing_ratio": 0.38},
            configured | {"angular_fluid_mixing_ratio": -0.01},
            configured | {"angular_fluid_mixing_ratio": 1.01},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(InputError) as raised:
                dispatch_calculation(endpoint, controls | invalid)
            self.assertEqual(raised.exception.field, "angular_fluid_mixing_ratio")

    def test_bottom_heating_applies_buoyancy_only_in_the_water_regime(self) -> None:
        endpoint = "/api/v1/kit-water-rig"
        controls = {
            "heater_layout": "bottom", "heater_flux_w_m2": 92000,
            "inlet_temperature_k": 298.0, "mass_flow_kg_s": 0.056, "cells": 16,
        }
        baseline = dispatch_calculation(endpoint, controls)
        mode = {"angular_mixing_model": "kit_buoyancy"}
        buoyant = dispatch_calculation(endpoint, controls | mode)
        pm9 = buoyant["planes"][8]
        self.assertGreater(pm9["buoyancy_rayleigh_to_threshold_ratio"], 1.0)
        self.assertGreater(pm9["angular_fluid_mixing_ratio"], baseline["angular_fluid_mixing_ratio"])
        self.assertLess(pm9["max_inner_temperature_k"], baseline["planes"][8]["max_inner_temperature_k"])
        self.assertEqual(buoyant["heated_span_pressure_drop_pa"], baseline["heated_span_pressure_drop_pa"])
        self.assertEqual(buoyant["heat_to_water_w"], baseline["heat_to_water_w"])
        self.assertAlmostEqual(buoyant["heater_wall_energy_residual_w"], 0.0, delta=1e-6)

        for case in ({"heater_layout": "top"}, {"mass_flow_kg_s": 0.25}):
            with self.subTest(case=case):
                forced = dispatch_calculation(endpoint, controls | case)
                candidate = dispatch_calculation(endpoint, controls | case | mode)
                self.assertEqual(candidate["planes"], forced["planes"])

    def test_power_channels_and_distinct_pressure_observation_spans(self) -> None:
        response = dispatch_calculation("/api/v1/kit-water-rig", {
            "heater_powers_w": [100, 200, 300, 400, 500, 600], "cells": 8,
            "pressure_taps": {
                "upstream_adapter": {"tap_bore_diameter_m": 0.022, "straight_length_m": 0.12,
                                     "absolute_roughness_m": 0.00004, "local_loss_coefficient": 0.4},
                "downstream_adapter": {"tap_bore_diameter_m": 0.022, "straight_length_m": 0.05,
                                       "local_loss_coefficient": 0.25},
            },
        })
        self.assertAlmostEqual(response["heater_input_w"], 2100.0)
        self.assertLess(response["heated_span_pressure_drop_pa"], response["nickel_span_pressure_drop_pa"])
        taps = response["pressure_taps"]
        self.assertGreater(taps["upstream"]["velocity_head_change_pa"], 0.0)
        self.assertLess(taps["downstream"]["velocity_head_change_pa"], 0.0)
        adapter_sum = sum(sum(taps[side].values()) for side in ("upstream", "downstream"))
        self.assertAlmostEqual(taps["predicted_raw_differential_pa"], response["nickel_span_pressure_drop_pa"] + adapter_sum)
        reduced = response["pressure_reduction"]
        self.assertGreater(reduced["nickel_straight_subtraction_pa"], 0)
        self.assertGreater(reduced["stainless_straight_subtraction_pa"], 0)
        self.assertAlmostEqual(reduced["predicted_reduced_tap_differential_pa"], taps["predicted_raw_differential_pa"]
                               - reduced["nickel_straight_subtraction_pa"] - reduced["stainless_straight_subtraction_pa"])

    def test_isothermal_pressure_closure_and_virtual_nickel_reduction(self) -> None:
        api = "/api/v1/kit-water-rig"
        controls = {"heater_flux_w_m2": 0, "inlet_temperature_k": 293.15, "mass_flow_kg_s": 0.48, "cells": 12,
                    "pressure_friction_model": "colebrook"}
        roughness = 1.5e-6
        rough = dispatch_calculation(api, controls | {"nickel_absolute_roughness_m": roughness})
        smooth = dispatch_calculation(api, controls)
        self.assertGreater(rough["heated_span_pressure_drop_pa"], smooth["heated_span_pressure_drop_pa"])
        thermal = rough["heated_section"]
        self.assertAlmostEqual(thermal["momentum_residual_pa"], 0.0, delta=1e-4)
        self.assertAlmostEqual(thermal["outlet"]["temperature_k"], 293.15, delta=0.004)
        reduction = rough["pressure_reduction"]
        self.assertIsNone(reduction["predicted_reduced_tap_differential_pa"])
        self.assertAlmostEqual(rough["heated_span_pressure_drop_pa"], reduction["nickel_only_reduced_differential_pa"], delta=0.2)
        re = thermal["stations"][0]["reynolds"]
        rel = roughness / rough["geometry"]["inner_diameter_m"]
        factor = colebrook_friction_factor(re, rel).value
        root_inverse = 1.0 / sqrt(factor)
        self.assertAlmostEqual(root_inverse, -2.0 * log10(rel / 3.71 + 2.51 * root_inverse / re), places=11)
        self.assertAlmostEqual(factor, thermal["stations"][0]["darcy_friction_factor"], delta=1e-7)

    def test_measured_nickel_dimensions_preserve_power_and_archival_pressure_reduction(self) -> None:
        api = "/api/v1/kit-water-rig"
        controls = {"heater_powers_w": [100, 200, 300, 400, 500, 600], "mass_flow_kg_s": 0.48,
                    "cells": 8, "harmonics": 8}
        nominal = dispatch_calculation(api, controls)
        self.assertEqual(nominal, dispatch_calculation(api, controls | {
            "nickel_dimensions": {"inner_diameter_m": 0.0171, "outer_diameter_m": 0.0196},
        }))
        measured = dispatch_calculation(api, controls | {
            "nickel_dimensions": {"inner_diameter_m": 0.0173, "outer_diameter_m": 0.0195},
        })
        self.assertAlmostEqual(measured["geometry"]["wall_thickness_m"], 0.0011)
        self.assertAlmostEqual(measured["planes"][8]["embedded_thermocouples"][0]["depth_from_inner_surface_m"], 0.00065)
        self.assertAlmostEqual(measured["heater_input_w"], 2100.0)
        self.assertLess(measured["nickel_span_pressure_drop_pa"], nominal["nickel_span_pressure_drop_pa"])
        self.assertAlmostEqual(measured["pressure_reduction"]["nickel_straight_subtraction_pa"],
                               nominal["pressure_reduction"]["nickel_straight_subtraction_pa"], delta=0.01)
        for bad_dimensions in ({}, {"inner_diameter_m": 0.019}, {"inner_diameter_m": True},
                               {"inner_diameter_m": 0.017, "extra": 1}):
            with self.subTest(bad_dimensions=bad_dimensions), self.assertRaises(InputError):
                dispatch_calculation(api, controls | {"nickel_dimensions": bad_dimensions})

    def test_unheated_exterior_boundary_can_add_and_remove_heat_in_the_same_run(self) -> None:
        api = "/api/v1/kit-water-rig"
        args = {"inlet_temperature_k": 290.0, "ambient_temperature_k": 293.15, "mass_flow_kg_s": 0.12,
                "heater_flux_w_m2": 46000.0, "cells": 12, "harmonics": 8}
        name = "unheated_ambient_heat_transfer_coefficients_w_m2_k"
        baseline = dispatch_calculation(api, args)
        self.assertEqual(baseline, dispatch_calculation(api, args | {name: [0.0, 0.0]}))
        config = dispatch_calculation(api, args | {name: [30.0, 45.0]})
        upstream, downstream = config["unheated_ambient_heat_loss_w"]
        self.assertLess(upstream, 0.0)
        self.assertGreater(downstream, 0.0)
        self.assertAlmostEqual(config["heater_input_w"], config["nickel_span_heat_to_water_w"] + upstream + downstream,
                               delta=1e-6)
        self.assertGreater(config["heated_section"]["inlet"]["temperature_k"], baseline["heated_section"]["inlet"]["temperature_k"])
        for invalid in ([], [1.0], [10.0, -1.0], "10,20"):
            with self.subTest(coefficient=invalid), self.assertRaises(InputError):
                dispatch_calculation(api, args | {name: invalid})

    def test_outlet_calorimetry_recovers_the_heater_gain_with_known_end_exchange(self) -> None:
        api = "/api/v1/kit-water-rig"
        common = {"inlet_temperature_k": 291.0, "mass_flow_kg_s": 0.12, "heater_layout": "top",
                  "unheated_ambient_heat_transfer_coefficients_w_m2_k": [25.0, 45.0],
                  "cells": 16, "harmonics": 8}
        nominal = dispatch_calculation(api, common | {"heater_flux_w_m2": 46000.0})
        expected = dispatch_calculation(api, common | {
            "heater_flux_w_m2": 0.8 * 46000.0, "angular_mixing_model": "specified_ratio",
            "angular_fluid_mixing_ratio": nominal["angular_fluid_mixing_ratio"],
        })
        target = expected["downstream_unheated"]["outlet"]["temperature_k"]
        fitted = dispatch_calculation(api, common | {
            "heater_flux_w_m2": 46000.0, "outlet_calorimetry_temperature_k": target,
        })
        self.assertIsNone(nominal["outlet_calorimetry"])
        fit = fitted["outlet_calorimetry"]
        self.assertAlmostEqual(fit["applied_heater_gain"], 0.8, delta=2e-7)
        self.assertAlmostEqual(fit["residual_k"], 0.0, delta=2e-6)
        self.assertEqual(fit["nominal_heater_input_w"], nominal["heater_input_w"])
        self.assertEqual(fitted["angular_fluid_mixing_ratio"], 0.38)
        self.assertAlmostEqual(fitted["heater_input_w"], expected["heater_input_w"], delta=1e-3)
        self.assertEqual(fitted["heater_fluxes_w_m2"][3:], [0.0, 0.0, 0.0])
        self.assertAlmostEqual(fitted["planes"][8]["inner_surface"][3]["temperature_k"],
                               expected["planes"][8]["inner_surface"][3]["temperature_k"], delta=3e-6)
        applied = dispatch_calculation(api, common | {"heater_flux_w_m2": 46000.0,
                                                      "heater_input_gain": fit["applied_heater_gain"]})
        self.assertEqual(applied["planes"], fitted["planes"])
        self.assertEqual(applied["heater_input_w"], fitted["heater_input_w"])
        self.assertIsNone(applied["outlet_calorimetry"])

    def test_outlet_calorimetry_rejects_unreachable_or_unidentifiable_targets(self) -> None:
        api = "/api/v1/kit-water-rig"
        name = "outlet_calorimetry_temperature_k"
        controls = {"heater_flux_w_m2": 46000.0, "inlet_temperature_k": 292.0, "cells": 8, "harmonics": 8}
        for updates, error in (({name: 285.0}, InputError), ({name: 500.0}, DomainError),
                               ({name: 292.0, "heater_flux_w_m2": 0.0}, InputError)):
            with self.subTest(updates=updates), self.assertRaises(error) as raised:
                dispatch_calculation(api, controls | updates)
            self.assertEqual(raised.exception.field, name)
        unheated = dispatch_calculation(api, controls | {"heater_flux_w_m2": 0.0})
        target = unheated["downstream_unheated"]["outlet"]["temperature_k"]
        fit = dispatch_calculation(api, controls | {name: target})
        self.assertEqual(fit["heater_input_w"], 0.0)
        self.assertEqual(fit["outlet_calorimetry"]["applied_heater_gain"], 0.0)
        for gain_options in ({"heater_input_gain": -0.1}, {"heater_input_gain": 1.0, name: target}):
            with self.subTest(options=gain_options), self.assertRaises(InputError):
                dispatch_calculation(api, controls | gain_options)

    def test_isothermal_chart_fixture_has_resolved_water_points(self) -> None:
        fixture = json.loads((FIXTURES / "kit_isothermal_friction.json").read_text(encoding="utf-8"))
        points = fixture["observations"]
        self.assertEqual(len(points), 17)
        self.assertAlmostEqual(points[0]["reynolds"], 4214.0, delta=10.0)
        self.assertAlmostEqual(points[-1]["reynolds"], 36597.0, delta=10.0)
        self.assertTrue(all(0 < point["plotted_half_interval"] < point["experimental_darcy_factor"] for point in points))


if __name__ == "__main__":
    unittest.main()
