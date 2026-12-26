"""Length of a coaxial flame against the laboratory flames that give its constant, and against its own derivation."""

from __future__ import annotations

import json
import math
import statistics
import unittest
from dataclasses import replace
from pathlib import Path

import pytest

from rocket_propulsion.core.constants import MOLAR_GAS_CONSTANT_J_MOL_K
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.injection.coaxial_flame import (
    LENGTH_CONSTANT,
    LENGTH_CONSTANT_RANGE,
    CoaxialElement,
    CoaxialStream,
    coaxial_flame,
    gas_stream,
    injected_stream,
)
from rocket_propulsion.injection.injected_state import injected_state, vapor_state
from rocket_propulsion.thermochemistry.equilibrium import (
    EquilibriumProblem,
    LocalEquilibriumProvider,
)
from rocket_propulsion.thermochemistry.species import get_species

FLAMES = json.loads((Path(__file__).parent / "reference_data" / "coaxial_flames_2008.json").read_text("utf-8"))
GASES = {"H2": {"H2": 1.0}, "O2": {"O2": 1.0}, "Air": {"N2": 0.79, "O2": 0.21}}
ELEMENT = CoaxialElement(3.6e-3, 4.0e-3, 4.5e-3)


def laboratory(name: str) -> list[tuple[float, float]]:
    """Computed and measured length over the inner diameter for the flames of one group."""
    group = FLAMES["groups"][name]
    pressure, temperature = group["pressure_atm"] * 101325.0, FLAMES["temperature_k"]
    inner, outer = (gas_stream(GASES[group[key]], temperature_k=temperature, pressure_pa=pressure) for key in ("inner", "outer"))
    post = group["inner_diameter_mm"] + 2.0 * group["post_wall_mm"]
    element = CoaxialElement(1e-3 * group["inner_diameter_mm"], 1e-3 * post, 1e-3 * group["annulus_diameter_mm"])
    found = []
    for place, length in group["points"]:
        momentum = (place * group["stoichiometric_mole_fraction"]) ** -2
        ratio = math.sqrt(momentum * inner.density_kg_m3 / outer.density_kg_m3)
        flame = coaxial_flame(element, inner, outer, pressure_pa=pressure,
                              inner_mass_flow_kg_s=50.0 * inner.density_kg_m3 * element.inner_area_m2,
                              outer_mass_flow_kg_s=50.0 * ratio * outer.density_kg_m3 * element.outer_area_m2)
        found.append((flame.length_m / element.inner_diameter_m, length))
    return found


def rocket(**changes):
    """Liquid oxygen inside cold hydrogen at 70 bar."""
    inner = injected_stream(injected_state("oxygen", temperature_k=112.0, pressure_pa=7.0e6))
    outer = injected_stream(injected_state("parahydrogen", temperature_k=94.0, pressure_pa=7.0e6))
    given = {"inner_mass_flow_kg_s": 0.1057, "outer_mass_flow_kg_s": 0.0264, "pressure_pa": 7.0e6, **changes}
    return coaxial_flame(ELEMENT, inner, outer, **given)


class Laboratory(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.coaxial_flame#by_hand", scope={"case": {"set": ["constant of the length"]}}, oracle={"kind": "experimental", "revision": "twelve laboratory flames of the source"})
    def test_the_constant(self):
        """Mean and extremes over the flames of groups 3, 4 and 5 are the constants of the module."""
        constants = [LENGTH_CONSTANT * measured / length for name in ("G3", "G4", "G5") for length, measured in laboratory(name)]
        self.assertEqual(len(constants), 12)
        self.assertAlmostEqual(statistics.mean(constants), LENGTH_CONSTANT, delta=0.05)
        self.assertAlmostEqual(min(constants), LENGTH_CONSTANT_RANGE[0], delta=0.05)
        self.assertAlmostEqual(max(constants), LENGTH_CONSTANT_RANGE[1], delta=0.05)
        self.assertLess(statistics.stdev(constants) / statistics.mean(constants), 0.13)

    def test_slower_flames_are_shorter(self):
        """Group 9 burns at 1 atm with a tenth of the Reynolds number. The model has none and is 1.3 to 2.1 times too long."""
        ratios = [length / measured for length, measured in laboratory("G9")]
        self.assertGreater(min(ratios), 1.3)
        self.assertLess(max(ratios), 2.15)

    def test_without_flame(self):
        """Mixing without combustion obeys the same law with a constant of 2 to 5, lower than that of the flames."""
        for name in ("G1", "G2", "G6", "G7", "G8"):
            constants = [length / place for place, length in FLAMES["groups"][name]["points"]]
            self.assertTrue(2.0 < min(constants) and max(constants) < 5.1, name)


class Model(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.coaxial_flame#by_hand", scope={"case": {"set": ["liquid oxygen in hydrogen"]}}, oracle={"kind": "hand_derivation", "revision": "relations of the source"})
    def test_by_hand(self):
        """Every step for liquid oxygen in hydrogen, written out with the densities that the module returns."""
        flame = rocket()
        oxygen = injected_state("oxygen", temperature_k=112.0, pressure_pa=7.0e6).density_kg_m3
        hydrogen = injected_state("parahydrogen", temperature_k=94.0, pressure_pa=7.0e6).density_kg_m3
        slow = 0.1057 / (oxygen * math.pi * 3.6e-3**2 / 4.0)
        fast = 0.0264 / (hydrogen * math.pi * (4.5e-3**2 - 4.0e-3**2) / 4.0)
        self.assertAlmostEqual(flame.inner_velocity_m_s, slow, delta=1e-9 * slow)
        self.assertAlmostEqual(flame.outer_velocity_m_s, fast, delta=1e-9 * fast)
        share = (31.9988 / oxygen) / (31.9988 / oxygen + 2.0 * 2.01588 / hydrogen)
        self.assertAlmostEqual(flame.stoichiometric_volume_fraction, share, delta=1e-5)
        self.assertAlmostEqual(flame.stoichiometric_mole_fraction, 1.0 / 3.0, delta=1e-12)
        burned = LocalEquilibriumProvider().solve(EquilibriumProblem.tp({"H2": 2.0, "O2": 1.0}, pressure_pa=7.0e6,
                                                                       temperature_k=flame.flame_temperature_k))
        temperature = 112.0 + 1.5 * (flame.flame_temperature_k - 112.0)
        mass = 0.0319988 + 1.5 * (burned.molecular_mass_kg_mol - 0.0319988)
        density = 7.0e6 * mass / (MOLAR_GAS_CONSTANT_J_MOL_K * temperature)
        self.assertAlmostEqual(flame.effective_density_kg_m3 / density, 1.0, delta=1e-5)
        momentum = density * fast**2 / (oxygen * slow**2)
        self.assertAlmostEqual(flame.effective_momentum_flux_ratio / momentum, 1.0, delta=1e-5)
        self.assertAlmostEqual(flame.momentum_flux_ratio / (hydrogen * fast**2 / (oxygen * slow**2)), 1.0, delta=1e-9)
        self.assertAlmostEqual(flame.inner_excess, (0.1057 / 0.0264) / (31.9988 / (2.0 * 2.01588)), delta=1e-5)
        self.assertAlmostEqual(flame.length_m / (5.4 * 3.6e-3 / (share * math.sqrt(momentum))), 1.0, delta=1e-5)

    def test_the_equivalent_stream_reaches_the_flame(self):
        """Mixed without reaction, with equal heat capacities, inner and equivalent outer fluid give the stoichiometric state."""
        flame = rocket()
        x = flame.stoichiometric_mole_fraction
        burned = LocalEquilibriumProvider().solve(EquilibriumProblem.tp({"H2": 2.0, "O2": 1.0}, pressure_pa=7.0e6,
                                                                       temperature_k=flame.flame_temperature_k))
        mass = (burned.molecular_mass_kg_mol - x * 0.0319988) / (1.0 - x)
        temperature = (flame.flame_temperature_k - x * 112.0) / (1.0 - x)
        self.assertAlmostEqual(7.0e6 * mass / (MOLAR_GAS_CONSTANT_J_MOL_K * temperature) / flame.effective_density_kg_m3, 1.0, delta=1e-5)

    def test_similarity(self):
        """The length grows with the element and falls with the velocity of the outer stream."""
        flame = rocket()
        wide = CoaxialElement(7.2e-3, 8.0e-3, 9.0e-3)
        inner = injected_stream(injected_state("oxygen", temperature_k=112.0, pressure_pa=7.0e6))
        outer = injected_stream(injected_state("parahydrogen", temperature_k=94.0, pressure_pa=7.0e6))
        double = coaxial_flame(wide, inner, outer, inner_mass_flow_kg_s=4 * 0.1057, outer_mass_flow_kg_s=4 * 0.0264, pressure_pa=7.0e6)
        self.assertAlmostEqual(double.length_m / flame.length_m, 2.0, delta=1e-9)
        faster = rocket(outer_mass_flow_kg_s=2 * 0.0264)
        self.assertAlmostEqual(flame.length_m / faster.length_m, 2.0, delta=1e-9)
        self.assertAlmostEqual(flame.longest_m / flame.shortest_m, 6.5 / 4.6, delta=1e-12)

    def test_injection_enthalpy(self):
        """A dilute gas carries the enthalpy of the polynomials, whichever way it is described."""
        real = injected_stream(injected_state("methane", temperature_k=320.0, pressure_pa=1.0e4))
        ideal = gas_stream({"CH4": 2.0}, temperature_k=320.0, pressure_pa=1.0e4)
        self.assertAlmostEqual(real.enthalpy_j_mol, ideal.enthalpy_j_mol, delta=15.0)
        self.assertAlmostEqual(real.density_kg_m3 / ideal.density_kg_m3, 1.0, delta=5e-4)
        # Liquid oxygen at its boiling point lies 12.98 kJ/mol below the gas (NASA CEA, thermo.inp).
        liquid = injected_stream(injected_state("oxygen", temperature_k=90.17, pressure_pa=1.1e5))
        self.assertAlmostEqual(liquid.enthalpy_j_mol, -12979.0, delta=60.0)

    def test_mixed_oxidizer(self):
        """Steam in the oxidizer burns nothing: it needs less fuel and makes the flame colder."""
        fuel = gas_stream({"CH4": 1.0}, temperature_k=300.0, pressure_pa=1.0e6)
        common = {"pressure_pa": 1.0e6, "inner_mass_flow_kg_s": 0.02, "outer_mass_flow_kg_s": 0.02}
        pure = coaxial_flame(ELEMENT, gas_stream({"O2": 1.0}, temperature_k=1000.0, pressure_pa=1.0e6), fuel, **common)
        wet = coaxial_flame(ELEMENT, gas_stream({"O2": 1.0, "H2O": 1.0}, temperature_k=1000.0, pressure_pa=1.0e6), fuel, **common)
        self.assertAlmostEqual(pure.stoichiometric_mole_fraction, 2.0 / 3.0, delta=1e-12)
        self.assertAlmostEqual(wet.stoichiometric_mole_fraction, 0.8, delta=1e-12)
        self.assertLess(wet.flame_temperature_k, pure.flame_temperature_k - 200.0)

    def test_molar_mass(self):
        stream = gas_stream({"N2": 79.0, "O2": 21.0}, temperature_k=300.0, pressure_pa=1.0e5)
        self.assertAlmostEqual(stream.molar_mass_kg_mol, 0.79 * get_species("N2").molecular_mass_kg_mol
                               + 0.21 * get_species("O2").molecular_mass_kg_mol, delta=1e-12)
        self.assertAlmostEqual(stream.valence_per_mole, -0.84, delta=1e-12)

    def test_notes(self):
        self.assertEqual([note.code for note in rocket().warnings], ["flame_length_from_gases", "outside_measured_flames"])

    def test_the_range_of_the_measured_flames(self):
        """Gases at five atmospheres, the outer one four times as fast, are inside. A change of one quantity names that quantity alone."""
        wide, slow = CoaxialElement(3.6e-3, 4.0e-3, 8.0e-3), 20.0  # enough hydrogen for all the oxygen
        inside = 0.25 * math.pi * wide.inner_diameter_m**2
        around = 0.25 * math.pi * (wide.annulus_outer_diameter_m**2 - wide.annulus_inner_diameter_m**2)
        for speeds, pressure, temperature, name in ((4.0, 5.0, 300.0, None), (10.0, 5.0, 300.0, "velocity ratio 10 "), (1.5, 5.0, 300.0, "velocity ratio 1.5 "),
                                                    (4.0, 10.0, 300.0, "pressure 1.01e+06 "), (4.0, 5.0, 1000.0, "density ratio 0.21 ")):
            with self.subTest(name):
                pressure *= 101325.0
                oxygen = gas_stream({"O2": 1.0}, temperature_k=temperature, pressure_pa=pressure)
                hydrogen = gas_stream({"H2": 1.0}, temperature_k=300.0, pressure_pa=pressure)
                flame = coaxial_flame(wide, oxygen, hydrogen, pressure_pa=pressure, inner_mass_flow_kg_s=oxygen.density_kg_m3 * inside * slow,
                                      outer_mass_flow_kg_s=hydrogen.density_kg_m3 * around * speeds * slow)
                told = [note.message for note in flame.warnings if note.code == "outside_measured_flames"]
                self.assertEqual(len(told), 0 if name is None else 1)
                for quantity in ("velocity ratio", "density ratio", "pressure"):
                    self.assertEqual(any(quantity in message for message in told), name is not None and name.startswith(quantity), quantity)
                if name is not None:
                    self.assertIn(name, told[0])


class Refusals(unittest.TestCase):
    def test_flames_that_the_model_does_not_know(self):
        for code, change in (("open_flame", {"inner_mass_flow_kg_s": 0.25}),
                             ("slow_annulus", {"inner_mass_flow_kg_s": 1.0e-2, "outer_mass_flow_kg_s": 2.0e-5})):
            with self.subTest(code), self.assertRaises(DomainError) as caught:
                hot = gas_stream({"H2": 1.0}, temperature_k=300.0, pressure_pa=1.0e6)
                lean = gas_stream({"N2": 0.9999, "O2": 0.0001}, temperature_k=300.0, pressure_pa=1.0e6)
                if code == "open_flame":
                    rocket(**change)
                else:
                    coaxial_flame(ELEMENT, lean, hot, pressure_pa=1.0e6, **change)
            self.assertEqual(caught.exception.code, code)
        fuel = gas_stream({"H2": 1.0}, temperature_k=300.0, pressure_pa=1.0e6)
        with self.assertRaises(DomainError) as caught:
            coaxial_flame(ELEMENT, fuel, fuel, inner_mass_flow_kg_s=0.01, outer_mass_flow_kg_s=0.01, pressure_pa=1.0e6)
        self.assertEqual(caught.exception.code, "nothing_to_burn")

    def test_inputs(self):
        fuel = gas_stream({"H2": 1.0}, temperature_k=300.0, pressure_pa=1.0e6)
        helium = injected_state("helium", temperature_k=300.0, pressure_pa=1.0e6)
        for wrong, kind in ((lambda: CoaxialElement(4e-3, 3e-3, 5e-3), DomainError), (lambda: CoaxialElement(4e-3, 4e-3, 4e-3), DomainError),
                            (lambda: CoaxialStream((("H2", 0.5),), 300.0, 1.0, 0.0), DomainError),
                            (lambda: gas_stream({}, temperature_k=300.0, pressure_pa=1.0e5), InputError),
                            (lambda: injected_stream(helium), InputError), (lambda: injected_stream(3.0), InputError),
                            (lambda: gas_stream({"AR": 1.0}, temperature_k=300.0, pressure_pa=1e5).valence_per_mole, InputError),
                            (lambda: coaxial_flame(ELEMENT, 1.0, fuel, inner_mass_flow_kg_s=1.0, outer_mass_flow_kg_s=1.0,
                                                   pressure_pa=1.0), InputError)):
            with self.assertRaises(kind):
                wrong()

    def test_vapor(self):
        """A stream may come from ``vapor_state`` too; a state without an enthalpy is refused."""
        cold = vapor_state("methane", pressure_pa=2.0e6)
        self.assertGreater(injected_stream(cold).density_kg_m3, 20.0)
        with self.assertRaises(InputError):
            injected_stream(replace(cold, enthalpy_j_kg=None))


if __name__ == "__main__":
    unittest.main()
