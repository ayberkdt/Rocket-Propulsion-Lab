"""State of a propellant at the injector: phase, source of the numbers, refusals."""

from __future__ import annotations

import unittest

from rocket_propulsion.core.errors import RocketPropulsionError
from rocket_propulsion.injection.injected_state import (
    INJECTED_FLUIDS,
    PROPELLANT_FLUIDS,
    injected_state,
    vapor_state,
)
from rocket_propulsion.thermochemistry import PROPELLANT_PAIRS
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid


class InjectedStates(unittest.TestCase):
    def test_phase(self) -> None:
        for fluid, temperature, pressure, phase in (
                ("oxygen", 95.0, 7.0e6, "liquid"), ("oxygen", 200.0, 7.0e6, "gas"), ("methane", 111.0, 7.0e6, "liquid"),
                ("methane", 250.0, 7.0e6, "gas"), ("methane", 150.0, 2.0e5, "gas"), ("parahydrogen", 25.0, 7.0e6, "liquid"),
                ("parahydrogen", 100.0, 7.0e6, "gas"), ("nitrous_oxide", 290.0, 7.0e6, "liquid")):
            with self.subTest(fluid=fluid, temperature=temperature):
                self.assertEqual(injected_state(fluid, temperature_k=temperature, pressure_pa=pressure).phase, phase)

    def test_numbers_are_those_of_the_equation_of_state(self) -> None:
        state = injected_state("methane", temperature_k=250.0, pressure_pa=7.0e6)
        reference = reference_fluid("methane").state_tp(250.0, 7.0e6)
        self.assertEqual((state.density_kg_m3, state.sound_speed_m_s, state.model),
                         (reference.density_kg_m3, reference.speed_of_sound_m_s, "equation_of_state"))
        self.assertAlmostEqual(state.gamma, reference.density_kg_m3 * reference.speed_of_sound_m_s ** 2 / 7.0e6, places=12)

    def test_hot_oxygen_continues_as_an_ideal_gas(self) -> None:
        for pressure, tolerance in ((2.0e6, 0.02), (7.0e6, 0.05), (1.5e7, 0.07)):
            below = injected_state("oxygen", temperature_k=299.9, pressure_pa=pressure)
            above = injected_state("oxygen", temperature_k=300.1, pressure_pa=pressure)
            with self.subTest(pressure=pressure):
                self.assertEqual((below.model, above.model), ("equation_of_state", "ideal_gas"))
                self.assertAlmostEqual(above.density_kg_m3 / below.density_kg_m3, 1.0, delta=tolerance)
                self.assertAlmostEqual(above.sound_speed_m_s / below.sound_speed_m_s, 1.0, delta=tolerance)
        hot = injected_state("oxygen", temperature_k=700.0, pressure_pa=7.0e6)
        self.assertAlmostEqual(hot.density_kg_m3, 7.0e6 * 0.0319988 / (8.314462618 * 700.0), places=2)
        self.assertAlmostEqual(hot.gamma, 1.337, delta=1e-3)

    def test_enthalpy_of_hot_oxygen_is_the_integral_of_its_heat_capacity(self) -> None:
        gas_constant, pressure, steps = 8.314462618 / 0.0319988, 7.0e6, 40
        states = [injected_state("oxygen", temperature_k=300.0 + 1e-6 + 10.0 * k, pressure_pa=pressure) for k in range(steps + 1)]
        capacities = [gas_constant * state.gamma / (state.gamma - 1.0) for state in states]
        integral = 10.0 / 3.0 * sum(weight * value for weight, value in zip([1, *[4, 2] * (steps // 2 - 1), 4, 1], capacities, strict=True))
        # The polynomials were made with a gas constant that is 5.7e-6 larger.
        self.assertAlmostEqual((states[-1].enthalpy_j_kg - states[0].enthalpy_j_kg) / integral, 1.0, delta=1e-5)
        below = injected_state("oxygen", temperature_k=299.9, pressure_pa=pressure)
        # The dense gas below the seam has a heat capacity that is 13 % larger.
        self.assertAlmostEqual(states[0].enthalpy_j_kg - below.enthalpy_j_kg, 0.1 * capacities[0], delta=0.02 * capacities[0])

    def test_viscosity_and_vapor_pressure(self) -> None:
        oxygen = injected_state("oxygen", temperature_k=90.0, pressure_pa=7.0e6)
        self.assertAlmostEqual(oxygen.vapor_pressure_pa, reference_fluid("oxygen").saturation_t(90.0).pressure_pa, places=6)
        self.assertAlmostEqual(oxygen.viscosity_pa_s, 2.09e-4, delta=2e-6)
        self.assertIsNone(injected_state("oxygen", temperature_k=700.0, pressure_pa=7.0e6).viscosity_pa_s)
        self.assertIsNone(injected_state("methane", temperature_k=250.0, pressure_pa=7.0e6).vapor_pressure_pa)
        self.assertIsNone(injected_state("nitrous_oxide", temperature_k=290.0, pressure_pa=7.0e6).viscosity_pa_s)

    def test_vapor_of_a_boiling_liquid(self) -> None:
        saturated = reference_fluid("methane").saturation_p(3.0e6).vapor
        vapor = vapor_state("methane", pressure_pa=3.0e6)
        self.assertEqual((vapor.phase, vapor.temperature_k, vapor.density_kg_m3),
                         ("gas", saturated.temperature_k, saturated.density_kg_m3))
        self.assertAlmostEqual(vapor.temperature_k, 177.3, delta=0.1)
        # The same state just above the saturation temperature.
        near = injected_state("methane", temperature_k=vapor.temperature_k + 0.02, pressure_pa=3.0e6)
        self.assertAlmostEqual(near.density_kg_m3 / vapor.density_kg_m3, 1.0, delta=2e-3)
        self.assertAlmostEqual(near.sound_speed_m_s / vapor.sound_speed_m_s, 1.0, delta=2e-3)

    def test_nothing_boils_above_the_critical_pressure(self) -> None:
        for fluid in INJECTED_FLUIDS:
            critical = vapor_state(fluid, pressure_pa=8.0e6)
            with self.subTest(fluid=fluid):
                self.assertEqual(critical, injected_state(fluid, temperature_k=critical.temperature_k, pressure_pa=8.0e6))
                self.assertEqual(critical.phase, "gas")
        self.assertAlmostEqual(vapor_state("methane", pressure_pa=8.0e6).temperature_k, 1.1 * 190.564, delta=1e-9)

    def test_every_preset_has_an_entry(self) -> None:
        self.assertEqual(set(PROPELLANT_FLUIDS), set(PROPELLANT_PAIRS))
        named = {fluid for pair in PROPELLANT_FLUIDS.values() for fluid in pair if fluid}
        self.assertLessEqual(named, set(INJECTED_FLUIDS))

    def test_refusals(self) -> None:
        for fluid, temperature, pressure in (("kerosene", 300.0, 1e6), (None, 300.0, 1e6), ("methane", 900.0, 1e6),
                                             ("oxygen", 40.0, 1e6), ("oxygen", 7000.0, 1e6), ("oxygen", 90.0, -1.0)):
            with self.subTest(fluid=fluid, temperature=temperature), self.assertRaises(RocketPropulsionError):
                injected_state(fluid, temperature_k=temperature, pressure_pa=pressure)
        for fluid, pressure in (("kerosene", 1e6), ("methane", 0.0), ("methane", True)):
            with self.subTest(vapor=fluid, pressure=pressure), self.assertRaises(RocketPropulsionError):
                vapor_state(fluid, pressure_pa=pressure)


if __name__ == "__main__":
    unittest.main()
