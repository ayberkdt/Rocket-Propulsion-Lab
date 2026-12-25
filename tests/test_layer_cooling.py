"""Cooling channels under a solved boundary layer, and factors on the film coefficient of the gas."""

from __future__ import annotations

import math
import unittest
from functools import cache
from itertools import pairwise

from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.heat_transfer.cooling_sensitivity import cooling_derivatives
from rocket_propulsion.heat_transfer.layer_cooling import solve_layer_cooling
from rocket_propulsion.heat_transfer.layer_gas import equilibrium_layer_gas
from rocket_propulsion.heat_transfer.nozzle_layer import solve_nozzle_layer
from rocket_propulsion.heat_transfer.regen_chamber import (
    Coolant,
    CoolingChannels,
    HotGas,
    cooling_grid_error,
    hot_gas_from_reactants,
    solve_regen_chamber,
)

PRESSURE, REACTANTS = 7.0e6, {"H2": 1.0, "O2": 0.36}


@cache
def arguments() -> dict:
    """Chamber with hydrogen, 41 stations."""
    gas: HotGas = hot_gas_from_reactants(reactants=REACTANTS, chamber_pressure_pa=PRESSURE, throat_radius_of_curvature_m=0.05)
    contour = generate_nozzle_contour(contour="conical", throat_area_m2=0.01, area_ratio=8.0, gamma=gas.gamma,
                                      chamber_radius_ratio=2.0, station_count=41)
    return {"contour": contour, "gas": gas, "wall_material": "grcop-84",
            "channels": CoolingChannels(count=100, width_m=1.5e-3, height_m=4.0e-3, hot_wall_thickness_m=1.0e-3, roughness_m=1.0e-6),
            "coolant": Coolant(fluid="parahydrogen", inlet_temperature_k=60.0, inlet_pressure_pa=1.6e7, mass_flow_kg_s=3.0)}


@cache
def layer_gas():
    return equilibrium_layer_gas(REACTANTS, chamber_pressure_pa=PRESSURE, lowest_pressure_pa=PRESSURE / 1000.0)


@cache
def coupled():
    return solve_layer_cooling(layer_gas(), arguments())


@cache
def bartz():
    return solve_regen_chamber(**arguments())


class Factors(unittest.TestCase):
    def test_a_factor_of_one_changes_no_bit(self):
        self.assertEqual(solve_regen_chamber(**arguments(), film_factors=1.0).stations, bartz().stations)

    def test_one_number_is_the_same_as_one_for_every_station(self):
        one = solve_regen_chamber(**arguments(), film_factors=0.8)
        many = solve_regen_chamber(**arguments(), film_factors=[0.8] * 41)
        self.assertEqual(one.stations, many.stations)
        self.assertEqual([note.code for note in one.warnings if note.code == "film_factors"], ["film_factors"])

    def test_the_factor_stands_in_front_of_the_coefficient(self):
        changed = solve_regen_chamber(**arguments(), film_factors=[0.5 + 0.02 * k for k in range(41)])
        for k, (item, free) in enumerate(zip(changed.stations, bartz().stations, strict=True)):
            self.assertAlmostEqual(item.adiabatic_wall_temperature_k, free.adiabatic_wall_temperature_k, delta=1e-9)
            self.assertAlmostEqual(item.heat_flux_w_m2, item.gas_side_coefficient_w_m2_k
                                   * (item.adiabatic_wall_temperature_k - item.hot_wall_temperature_k), delta=1e-6 * item.heat_flux_w_m2)
            if k < 20:
                self.assertLess(item.heat_flux_w_m2, free.heat_flux_w_m2)

    def test_derivative_with_respect_to_the_factor(self):
        """The slope of the march at a factor of 0.8 against two marches beside it."""
        def build(values):
            return {**arguments(), "film_factors": values["factor"]}

        slope = cooling_derivatives(build, {"factor": 0.8})[0]
        above, below = (solve_regen_chamber(**build({"factor": value})) for value in (0.8008, 0.7992))
        rate = (above.total_heat_load_w - below.total_heat_load_w) / 0.0016
        self.assertAlmostEqual(slope.total_heat_load_w / rate, 1.0, delta=1e-4)
        self.assertGreater(slope.maximum_hot_wall_temperature_k, 0.0)

    def test_every_march_knows_the_factors(self):
        """Coarser grid, axial conduction and the wall in two dimensions."""
        fine = solve_regen_chamber(**arguments(), film_factors=coupled().film_factors)
        error = cooling_grid_error(fine, **arguments(), film_factors=coupled().film_factors)
        self.assertLess(error.total_heat_load_w, 0.05 * fine.total_heat_load_w)
        bare = cooling_grid_error(bartz(), **arguments())
        self.assertLess(error.total_heat_load_w, 2.0 * bare.total_heat_load_w)
        along = solve_regen_chamber(**arguments(), film_factors=0.7, axial_conduction=True)
        self.assertAlmostEqual(along.total_heat_load_w / solve_regen_chamber(**arguments(), film_factors=0.7).total_heat_load_w, 1.0,
                               delta=0.02)
        flat = solve_regen_chamber(**arguments(), film_factors=0.7, wall_model="2d")
        self.assertLess(flat.total_heat_load_w, 0.9 * solve_regen_chamber(**arguments(), wall_model="2d").total_heat_load_w)

    def test_refusals(self):
        for wrong in ([1.0] * 40, 0.0, -1.0, [0.0] + [1.0] * 40):
            with self.assertRaises(DomainError):
                solve_regen_chamber(**arguments(), film_factors=wrong)


class Coupled(unittest.TestCase):
    def test_wall_and_layer_belong_to_each_other(self):
        """The heat that the march takes is that of a layer solved anew on the wall of the result."""
        found = coupled()
        walls = [(item.x_m, max(item.hot_wall_mean_temperature_k, max(table.temperature_k[0] for table in layer_gas().tables)))
                 for item in found.cooling.stations]
        again = solve_nozzle_layer(layer_gas(), found.edge, walls)
        for item in found.cooling.stations:
            if item.hot_wall_mean_temperature_k > 400.0:
                self.assertAlmostEqual(item.heat_flux_w_m2 / again.along(item.x_m, "heat_flux_w_m2"), 1.0, delta=2e-3)
        self.assertLessEqual(found.last_change_k, 0.2)
        self.assertLess(found.rounds, 12)

    def test_heat_goes_into_the_coolant(self):
        """Heat of the layer, by the trapezoidal rule over the stations, against the rise of the enthalpy of the coolant."""
        items = coupled().cooling.stations
        load = math.fsum(math.pi * math.hypot(two.x_m - one.x_m, two.radius_m - one.radius_m)
                         * (one.radius_m * one.heat_flux_w_m2 + two.radius_m * two.heat_flux_w_m2) for one, two in pairwise(items))
        self.assertAlmostEqual(coupled().cooling.total_heat_load_w / load, 1.0, delta=0.03)
        self.assertLess(abs(coupled().cooling.energy_balance_residual_w), 1e-6 * load)

    def test_it_is_not_the_formula(self):
        """Bartz's formula gives 36 % more heat than measured in the air tests, the layer does not: here it takes a fourth less."""
        ratio = coupled().cooling.total_heat_load_w / bartz().total_heat_load_w
        self.assertTrue(0.55 < ratio < 0.9, ratio)
        self.assertLess(coupled().cooling.maximum_hot_wall_temperature_k, bartz().maximum_hot_wall_temperature_k)

    def test_notes(self):
        codes = [note.code for note in coupled().cooling.warnings]
        self.assertIn("boundary_layer_gas_side", codes)
        self.assertNotIn("film_factors", codes)
        if min(item.hot_wall_mean_temperature_k for item in coupled().cooling.stations) < 380.0:
            self.assertIn("wall_colder_than_the_gas_table", codes)

    def test_refusals(self):
        with self.assertRaises(InputError):
            solve_layer_cooling(layer_gas(), {**arguments(), "film_factors": 1.0})
        with self.assertRaises(InputError):
            solve_layer_cooling(3.0, arguments())  # type: ignore[arg-type]
        with self.assertRaises(DomainError):
            solve_layer_cooling(layer_gas(), arguments(), tolerance_k=0.0)
        with self.assertRaises(ConvergenceError):
            solve_layer_cooling(layer_gas(), arguments(), tolerance_k=1e-6, maximum_rounds=2)


if __name__ == "__main__":
    unittest.main()
