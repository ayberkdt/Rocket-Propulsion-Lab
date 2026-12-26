"""Cooling channels under a solved boundary layer, and factors on the film coefficient of the gas."""

from __future__ import annotations

import math
import unittest
from functools import cache
from itertools import pairwise

import pytest

from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.heat_transfer.cooling_sensitivity import cooling_derivatives
from rocket_propulsion.heat_transfer.layer_cooling import solve_layer_cooling
from rocket_propulsion.heat_transfer.layer_gas import equilibrium_layer_gas
from rocket_propulsion.heat_transfer.nozzle_layer import CLOSURES, solve_nozzle_layer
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
def coupled(closure: str = "two_layer_wall"):
    """The contour begins behind a cylinder, so the layer has a thickness there."""
    return solve_layer_cooling(layer_gas(), arguments(), closure=closure, inlet_momentum_thickness_m=1e-4)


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
        self.assertLess(error.total_heat_load_w, 3.0 * bare.total_heat_load_w)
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
    @pytest.mark.ykn_claim("rpl.regen_chamber#layer", scope={"case": {"set": ["cooled chamber with oxygen and hydrogen"]}}, oracle={"kind": "hand_derivation", "revision": "one heat flux on both sides of the hot face"})
    def test_wall_and_layer_belong_to_each_other(self):
        """The heat that the march takes is that of a layer solved anew on the wall of the result."""
        found = coupled()
        walls = [(item.x_m, max(item.hot_wall_mean_temperature_k, max(table.temperature_k[0] for table in layer_gas().tables)))
                 for item in found.cooling.stations]
        again = solve_nozzle_layer(layer_gas(), found.edge, walls, inlet_momentum_thickness_m=1e-4)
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

    def test_the_level_belongs_to_the_closure(self):
        """The default closure takes as much heat as Bartz's formula here, more in front of the throat and less behind it. The two closures with a
        local viscosity in the sublayer take a fifth and more than a third less, the more so the colder the wall."""
        loads = {closure: coupled(closure).cooling.total_heat_load_w / bartz().total_heat_load_w for closure in CLOSURES[:3]}
        self.assertTrue(0.95 < loads["two_layer_wall"] < 1.05, loads)
        self.assertTrue(0.72 < loads["two_layer"] < 0.85, loads)
        self.assertTrue(0.55 < loads["mixing_length"] < 0.68, loads)
        factors = coupled().film_factors
        self.assertGreater(factors[0], 1.3)
        self.assertLess(factors[-1], 0.9)

    def test_a_true_heat_flux_beside_that_of_the_layer(self):
        """A factor on the heat flux makes the wall hotter; to begin with the factors of a similar case saves rounds and changes nothing."""
        hot = solve_layer_cooling(layer_gas(), arguments(), inlet_momentum_thickness_m=1e-4, heat_flux_factor=1.2)
        short = solve_layer_cooling(layer_gas(), arguments(), inlet_momentum_thickness_m=1e-4, heat_flux_factor=1.2, first_factors=hot.film_factors)
        self.assertLess(short.rounds, hot.rounds)
        self.assertAlmostEqual(short.cooling.maximum_hot_wall_temperature_k, hot.cooling.maximum_hot_wall_temperature_k, delta=0.3)
        self.assertGreater(hot.cooling.maximum_hot_wall_temperature_k, coupled().cooling.maximum_hot_wall_temperature_k + 60.0)
        for one, two in zip(hot.film_factors, coupled().film_factors, strict=True):
            self.assertTrue(1.1 < one / two < 1.3)

    def test_notes(self):
        codes = [note.code for note in coupled().cooling.warnings]
        self.assertIn("boundary_layer_gas_side", codes)
        self.assertNotIn("layer_begins_at_the_first_station", codes)
        self.assertNotIn("closure_at_a_cold_wall", codes)
        self.assertIn("closure_at_a_cold_wall", [note.code for note in coupled("mixing_length").cooling.warnings])
        bare = solve_layer_cooling(layer_gas(), arguments())
        self.assertIn("layer_begins_at_the_first_station", [note.code for note in bare.cooling.warnings])
        self.assertNotIn("film_factors", codes)
        if min(item.hot_wall_mean_temperature_k for item in coupled().cooling.stations) < 380.0:
            self.assertIn("wall_colder_than_the_gas_table", codes)

    def test_refusals(self):
        with self.assertRaises(InputError):
            solve_layer_cooling(layer_gas(), {**arguments(), "film_factors": 1.0})
        with self.assertRaises(InputError):
            solve_layer_cooling(3.0, arguments())  # type: ignore[arg-type]
        for wrong in ({"tolerance_k": 0.0}, {"heat_flux_factor": 0.0}, {"maximum_rounds": 1}):
            with self.assertRaises(DomainError):
                solve_layer_cooling(layer_gas(), arguments(), **wrong)
        with self.assertRaises(ConvergenceError):
            solve_layer_cooling(layer_gas(), arguments(), tolerance_k=1e-6, maximum_rounds=2)


if __name__ == "__main__":
    unittest.main()
