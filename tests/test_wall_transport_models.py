"""V&V for the NIST transport grid and the variable-property wall solvers."""

from __future__ import annotations

import json
import unittest
from dataclasses import astuple
from importlib.util import find_spec
from math import pi, sqrt
from pathlib import Path

import pytest

from rocket_propulsion.api.routes import ROUTE_METADATA, dispatch_calculation
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.heat_transfer.wall_layer import (
    catalog_laminar_wall_layer,
    solve_laminar_wall_layer,
)
from rocket_propulsion.heat_transfer.wall_tube import (
    TubeHeatFlux,
    TubeWallResistance,
    TubeWallTemperature,
    solve_wall_tube,
)
from rocket_propulsion.thermodynamics.real_fluids import (
    WallFluidProperties,
    wall_fluid_isobar,
    wall_transport_catalog,
    wall_transport_tp,
)

FIXTURES = Path(__file__).parent / "reference_data"
HAS_SCIPY = find_spec("scipy") is not None


class WallTransportTableTests(unittest.TestCase):
    def test_off_grid_nist_states(self) -> None:
        data = json.loads((FIXTURES / "wall_transport_nist_holdout.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data["cases"]), 86)
        self.assertEqual({case["fluid"] for case in data["cases"]},
                         {entry.fluid for entry in wall_transport_catalog()})
        # Relative interpolation limits for rho, h, cp, mu, k and sound speed.
        tolerances = (0.009, 0.0005, 0.006, 0.001, 0.0025, 0.001)
        for case in data["cases"]:
            with self.subTest(fluid=case["fluid"], temperature=case["temperature_k"], pressure=case["pressure_pa"]):
                isobar = wall_fluid_isobar(case["fluid"], case["pressure_pa"])
                actual = isobar.at_temperature(case["temperature_k"])
                self.assertEqual(isobar.enthalpy_at_temperature(case["temperature_k"]), actual.enthalpy_j_kg)
                self.assertEqual(isobar.viscosity_at_temperature(case["temperature_k"]), actual.viscosity_pa_s)
                for value, reference, tolerance in zip(astuple(actual), case["values"], tolerances, strict=True):
                    self.assertAlmostEqual(value / reference, 1, delta=tolerance)
                self.assertAlmostEqual(isobar.temperature_at_enthalpy(actual.enthalpy_j_kg), case["temperature_k"])

    def test_bounds_and_pressure_viscosity_effect(self) -> None:
        catalog = wall_transport_catalog()
        self.assertEqual(sum(entry.temperature_count * entry.pressure_count for entry in catalog), 1526)
        for entry in catalog:
            self.assertEqual(len(entry.sources), entry.pressure_count)
            self.assertTrue(all(len(source.sha256) == 64 for source in entry.sources))
        self.assertGreater(wall_transport_tp("carbon dioxide", 300.0, 2e6).viscosity_pa_s,
                           wall_transport_tp("carbon_dioxide", 300.0, 1e5).viscosity_pa_s)
        with self.assertRaises(DomainError):
            wall_transport_tp("water", 370.1, 1e5)
        isobar = wall_fluid_isobar("water", 95_000.0)
        self.assertEqual(isobar.info.pressure_bounds_pa, (95_000.0, 2_000_000.0))
        for temperature in isobar.info.temperature_bounds_k:
            state = isobar.at_temperature(temperature)
            self.assertEqual(isobar.enthalpy_at_temperature(temperature), state.enthalpy_j_kg)
            self.assertEqual(isobar.viscosity_at_temperature(temperature), state.viscosity_pa_s)
        with self.assertRaises(DomainError):
            wall_transport_tp("water", 300.0, 94_999.0)
        with self.assertRaises(InputError):
            wall_transport_tp("unknown", 300.0, 1e5)

    def test_against_published_viscometer_observations(self) -> None:
        data = json.loads((FIXTURES / "wall_viscosity_measurements.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data["cases"]), 56)
        self.assertEqual({case["fluid"] for case in data["cases"]}, {"water", "carbon_dioxide", "argon"})
        for case in data["cases"]:
            with self.subTest(source=case["source_id"], source_row=case["source_row"]):
                state = wall_transport_tp(case["fluid"], case["temperature_k"], case["pressure_pa"])
                self.assertAlmostEqual(state.viscosity_pa_s / case["viscosity_pa_s"], 1.0, delta=0.007)


@unittest.skipUnless(HAS_SCIPY, "the wall-layers extra is unavailable")
class VariableWallLayerTests(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.variable_wall_layer#similarity_solutions", scope={"case": {"set": ["constant properties, Prandtl number one"]}},
                           oracle={"kind": "exact_solution", "revision": "Blasius' boundary layer"})
    def test_prandtl_one_recovers_blasius_and_equal_diffusion_profiles(self) -> None:
        props = WallFluidProperties(1.0, 0.0, 1000.0, 2e-5, 0.02, 340.0)
        result = solve_laminar_wall_layer(
            lambda _: props, temperature_bounds_k=(250, 400), distance_along_wall_m=0.4,
            edge_velocity_m_s=5.0, edge_temperature_k=300.0, wall_temperature_k=340.0,
        )
        scaled_cf = result.skin_friction_coefficient * sqrt(result.reynolds_x)
        self.assertAlmostEqual(scaled_cf, 0.6641146724, delta=2e-7)
        self.assertIsNotNone(result.heat_transfer_coefficient_w_m2_k)
        for point in result.profile:
            self.assertAlmostEqual(point.velocity_m_s / 5.0 + (point.temperature_k - 300.0) / 40.0, 1.0, places=7)
        self.assertAlmostEqual(result.velocity_layer_thickness_m, result.thermal_layer_thickness_m, places=8)

    @pytest.mark.ykn_claim("rpl.variable_wall_layer#similarity_solutions", scope={"case": {"set": ["air of variable properties, NACA TM 1275"]}}, oracle={"kind": "hand_derivation", "revision": "table 2"})
    def test_naca_tm_1275_table_2_variable_air_reference(self) -> None:
        # Temperature-dependent air laws and normalized outputs from NACA TM 1275, sec. IV, Table 2.
        def properties(temperature: float) -> WallFluidProperties:
            ratio = temperature / 293.15
            return WallFluidProperties(1.2 / ratio, 0.0, 1000.0, 1.8e-5 * ratio**0.78,
                                       0.018 / 0.7 * ratio**0.821, 343.0 * sqrt(ratio))

        edge = properties(293.15)
        options = {"temperature_bounds_k": (250, 500), "distance_along_wall_m": 0.3,
                   "edge_velocity_m_s": 3.0, "edge_temperature_k": 293.15}
        for heating, shear_derivative, temperature_derivative in ((0.25, 0.575, 0.490), (0.50, 0.514, 0.420)):
            with self.subTest(heating=heating):
                wall_temperature = 293.15 * (1.0 + heating)
                result = solve_laminar_wall_layer(properties, wall_temperature_k=wall_temperature, **options)
                fixed = solve_laminar_wall_layer(lambda _: edge, wall_temperature_k=wall_temperature, **options)
                wall = properties(wall_temperature)
                dy = sqrt(edge.kinematic_viscosity_m2_s * 0.3 / 3.0)
                gradient = 2 * result.wall_shear_pa * dy / (wall.viscosity_pa_s * 3.0)
                heat_gradient = 2 * result.heat_flux_into_fluid_w_m2 * dy / (
                    wall.conductivity_w_m_k * (wall_temperature - 293.15)
                )
                self.assertAlmostEqual(gradient / shear_derivative, 1.0, delta=0.09)
                self.assertAlmostEqual(heat_gradient / temperature_derivative, 1.0, delta=0.03)
                self.assertAlmostEqual(result.wall_shear_pa / fixed.wall_shear_pa, 1.0, delta=0.03)
                self.assertAlmostEqual(result.heat_flux_into_fluid_w_m2 / fixed.heat_flux_into_fluid_w_m2, 1.0, delta=0.04)

    def test_catalog_water_wall_profile_and_collocation_refinement(self) -> None:
        inputs = {"distance_along_wall_m": 0.2, "edge_velocity_m_s": 0.25,
                  "edge_temperature_k": 300.0, "wall_temperature_k": 345.0}
        baseline = catalog_laminar_wall_layer("water", 150000.0, **inputs)
        refined = catalog_laminar_wall_layer("water", 150000.0, tolerance=1e-8, similarity_extent=18.0, **inputs)
        self.assertAlmostEqual(refined.wall_shear_pa / baseline.wall_shear_pa, 1.0, delta=2e-5)
        self.assertAlmostEqual(refined.heat_flux_into_fluid_w_m2 / baseline.heat_flux_into_fluid_w_m2, 1.0, delta=2e-5)
        self.assertLess(refined.profile[0].properties.viscosity_pa_s, refined.profile[-1].properties.viscosity_pa_s)
        self.assertAlmostEqual(refined.profile[0].velocity_m_s, 0.0)
        self.assertAlmostEqual(refined.profile[-1].velocity_m_s, 0.25)
        self.assertAlmostEqual(refined.profile[0].temperature_k, 345.0)
        self.assertAlmostEqual(refined.profile[-1].temperature_k, 300.0)

    def test_viscous_dissipation_heats_isothermal_layer_interior(self) -> None:
        result = catalog_laminar_wall_layer(
            "nitrogen", 150000.0, distance_along_wall_m=0.02, edge_velocity_m_s=25.0,
            edge_temperature_k=300.0, wall_temperature_k=300.0, viscous_dissipation=True,
        )
        self.assertGreater(max(point.temperature_k for point in result.profile), 300.0)
        self.assertLess(result.heat_flux_into_fluid_w_m2, 0.0)
        self.assertIsNone(result.heat_transfer_coefficient_w_m2_k)


class VariableWallTubeTests(unittest.TestCase):
    def test_heated_gas_expansion_and_pressure_refinement(self) -> None:
        inputs = {"inlet_temperature_k": 320.0, "inlet_pressure_pa": 500000.0,
                  "mass_flow_kg_s": 0.015, "inner_diameter_m": 0.025, "length_m": 1.0,
                  "boundary": TubeHeatFlux(5000.0)}
        coarse = solve_wall_tube("nitrogen", cells=16, **inputs)
        refined = solve_wall_tube("nitrogen", cells=32, **inputs)
        self.assertLess(refined.outlet.properties.density_kg_m3, refined.inlet.properties.density_kg_m3)
        self.assertGreater(refined.acceleration_pressure_drop_pa, 0.0)
        self.assertGreater(refined.outlet.properties.viscosity_pa_s, refined.inlet.properties.viscosity_pa_s)
        self.assertAlmostEqual(refined.energy_residual_w, 0.0, delta=1e-6)
        self.assertAlmostEqual(refined.momentum_residual_pa, 0.0, delta=1e-5)
        self.assertAlmostEqual(coarse.pressure_drop_pa, refined.pressure_drop_pa, delta=1e-3)

    def test_wall_boundaries_and_control_volume_balances(self) -> None:
        for boundary in (TubeHeatFlux(46000.0), TubeHeatFlux(-10000.0), TubeHeatFlux(0.0),
                         TubeWallTemperature(315.0), TubeWallResistance(340.0, 0.0002)):
            with self.subTest(boundary=boundary):
                result = solve_wall_tube(
                    "water", inlet_temperature_k=290, inlet_pressure_pa=150000.0, mass_flow_kg_s=0.2,
                    inner_diameter_m=0.0171, length_m=1.51, cells=16, boundary=boundary,
                    sample_positions_m=(1.12, 0.0, 1.51),
                )
                self.assertAlmostEqual(result.energy_residual_w, 0, delta=1e-6)
                self.assertAlmostEqual(result.momentum_residual_pa, 0, delta=1e-5)
                self.assertEqual(tuple(item.x_m for item in result.observations), (1.12, 0.0, 1.51))
                self.assertEqual(result.observations[-1].bulk, result.outlet)
                self.assertGreater(result.friction_pressure_drop_pa, 0)
                for item in result.observations:
                    self.assertAlmostEqual(item.heat_flux_into_fluid_w_m2,
                                           item.heat_transfer_coefficient_w_m2_k *
                                           (item.wall_temperature_k - item.bulk.temperature_k), delta=1e-5)
                    wall = item.wall_properties
                    self.assertAlmostEqual(item.viscous_length_m * item.friction_velocity_m_s,
                                           wall.viscosity_pa_s / wall.density_kg_m3)
                    if isinstance(boundary, TubeWallResistance):
                        self.assertAlmostEqual((boundary.external_temperature_k - item.wall_temperature_k)
                                               / boundary.resistance_k_m2_w, item.heat_flux_into_fluid_w_m2, delta=1e-5)
                if isinstance(boundary, TubeHeatFlux):
                    self.assertAlmostEqual(result.heat_input_w, boundary.heat_flux_into_fluid_w_m2 * pi * 0.0171 * 1.51)

    def test_transport_routes_serialize_and_validate_payloads(self) -> None:
        cases = {
            "wall-transport": {"fluid": "water", "temperature_k": 300, "pressure_pa": 150000},
            "variable-wall-tube": {"cells": 8, "sample_positions_m": [1.12]},
        }
        if HAS_SCIPY:
            cases["variable-wall-layer"] = {"samples": 25}
        for name, payload in cases.items():
            with self.subTest(route=name):
                path = f"/api/v1/{name}"
                self.assertIn(path, ROUTE_METADATA)
                json.dumps(dispatch_calculation(path, payload), allow_nan=False)
        with self.assertRaises(InputError):
            dispatch_calculation("/api/v1/variable-wall-tube", {"boundary": {"wall_temperature_k": 300,
                                                                          "heat_flux_into_fluid_w_m2": 0}})


if __name__ == "__main__":
    unittest.main()
