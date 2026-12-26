"""States on an isentrope: closed relations of a perfect gas, the searches as a second way, and the work that is saved."""

from __future__ import annotations

import math
import random
import unittest
from typing import NamedTuple

from rocket_propulsion.compressible.isentropic import mach_from_isentropic
from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.thermochemistry.equilibrium import (
    EquilibriumProblem,
    LocalEquilibriumProvider,
)
from rocket_propulsion.thermochemistry.isentrope import (
    Isentrope,
    equilibrium_state,
    isentropic_exponent,
)
from rocket_propulsion.thermochemistry.rocket_equilibrium import (
    get_propellant_pair,
    reactants_for_mass_ratio,
)


class Perfect(NamedTuple):
    """A gas with constant heat capacity."""

    temperature_k: float
    pressure_pa: float
    density_kg_m3: float
    enthalpy_j_kg: float
    entropy_j_kg_k: float
    cp_j_kg_k: float
    volume_per_temperature: float = 1.0
    volume_per_pressure: float = -1.0


def perfect(gamma: float, constant: float, lowest: float = 0.0):
    cp = gamma * constant / (gamma - 1.0)

    def state(temperature: float, pressure: float) -> Perfect:
        if temperature < lowest:
            raise DomainError("No data.", code="no_data")
        return Perfect(temperature, pressure, pressure / (constant * temperature), cp * temperature,
                       cp * math.log(temperature) - constant * math.log(pressure) + 1e4, cp)

    return state


def equilibrium(reactants, count):
    provider = LocalEquilibriumProvider()

    def state(temperature: float, pressure: float):
        count.append(temperature)
        return equilibrium_state(provider.solve(EquilibriumProblem.tp(reactants, temperature_k=temperature, pressure_pa=pressure)))

    return state, lambda pressure: equilibrium_state(provider.solve(EquilibriumProblem.hp(reactants, pressure_pa=pressure)))


class PerfectGas(unittest.TestCase):
    def test_against_the_closed_relations(self) -> None:
        rng = random.Random(11)
        for _ in range(60):
            gamma, constant, hot, high = rng.uniform(1.08, 1.6), rng.uniform(200.0, 4000.0), rng.uniform(1500.0, 4000.0), 10.0 ** rng.uniform(5.0, 7.5)
            state = perfect(gamma, constant)
            path = Isentrope(state, state(hot, high))
            half, power = 0.5 * (gamma - 1.0), gamma / (gamma - 1.0)
            throat = path.throat()
            self.assertAlmostEqual(throat.pressure_pa / (high * (1.0 + half) ** -power), 1.0, delta=1e-10)
            self.assertAlmostEqual(throat.temperature_k / (hot / (1.0 + half)), 1.0, delta=1e-11)
            for supersonic in (True, False):
                ratio = 1.0 + 10.0 ** rng.uniform(-4.0, 1.5)
                mach = mach_from_isentropic("area_ratio_supersonic" if supersonic else "area_ratio_subsonic", ratio, gamma)
                found = path.at_flux(path.flux(throat) / ratio, supersonic=supersonic)
                with self.subTest(gamma=gamma, ratio=ratio, supersonic=supersonic):
                    # Next to the throat the area hardly depends on the pressure, so its last digits are lost.
                    lost = 1e-11 / abs(mach * mach - 1.0)
                    self.assertAlmostEqual(found.temperature_k * (1.0 + half * mach * mach) / hot, 1.0, delta=1e-10 + lost)
                    self.assertAlmostEqual(path.velocity(found) / (mach * math.sqrt(gamma * constant * found.temperature_k)), 1.0, delta=1e-10 + lost)
            self.assertEqual(path.searched, 0)

    def test_a_gap_in_the_data_is_named_by_the_search(self) -> None:
        state = perfect(1.3, 400.0, lowest=900.0)
        path = Isentrope(state, state(3000.0, 1e6))
        path.throat()
        self.assertEqual(path.searched, 0)
        with self.assertRaises(DomainError) as raised:
            path.at_flux(1e-3 * path.flux(path.throat()), supersonic=True)
        self.assertEqual(raised.exception.code, "no_data")
        self.assertGreater(path.searched, 0)

    def test_a_flux_above_that_of_the_throat_has_no_state(self) -> None:
        state = perfect(1.2, 350.0)
        for derivatives in (True, False):
            path = Isentrope(state, state(3000.0, 1e6), derivatives=derivatives)
            for supersonic in (True, False):
                with self.assertRaises(DomainError) as raised:
                    path.at_flux(1.01 * path.flux(path.throat()), supersonic=supersonic)
                self.assertEqual(raised.exception.code, "rocket_station_not_bracketed")

    def test_known_states_are_not_solved_again(self) -> None:
        count = []
        gas = perfect(1.2, 350.0)

        def state(temperature: float, pressure: float) -> Perfect:
            count.append(temperature)
            return gas(temperature, pressure)

        path = Isentrope(state, gas(3000.0, 1e6))
        first, throat = path.at_pressure(2e5), path.throat()
        before = len(count)
        self.assertIs(path.at_pressure(2e5), first)
        self.assertIs(path.throat(), throat)
        self.assertIs(path.at_pressure(1e6), path.origin)
        self.assertEqual(len(count), before)


class ReactingGas(unittest.TestCase):
    def test_both_ways_give_the_same_states_and_one_needs_a_tenth_of_the_work(self) -> None:
        rng = random.Random(3)
        total = [0, 0]
        for key, low, high in (("LOX_LH2", 3.0, 9.0), ("LOX_CH4", 2.0, 5.0), ("LOX_RP1", 1.6, 4.0)):
            for _ in range(3):
                ratio, pressure = rng.uniform(low, high), 10.0 ** rng.uniform(5.0, 7.4)
                reactants, area = reactants_for_mass_ratio(get_propellant_pair(key), ratio), 10.0 ** rng.uniform(0.05, 2.0)
                found = []
                for k, derivatives in enumerate((True, False)):
                    count: list[float] = []
                    state, chamber = equilibrium(reactants, count)
                    path = Isentrope(state, chamber(pressure), derivatives=derivatives)
                    throat = path.throat()
                    found.append((throat, path.at_flux(path.flux(throat) / area, supersonic=True), path.at_flux(path.flux(throat) / 3.0, supersonic=False),
                                  path.at_pressure(0.3 * pressure), path.flux(throat)))
                    total[k] += len(count)
                    self.assertEqual(path.searched == 0, derivatives)
                with self.subTest(pair=key, ratio=ratio, pressure=pressure, area=area):
                    self.assertAlmostEqual(found[0][4] / found[1][4], 1.0, delta=1e-10)
                    # A search for a maximum finds its place only to the root of the rounding.
                    self.assertAlmostEqual(found[0][0].pressure_pa / found[1][0].pressure_pa, 1.0, delta=2e-5)
                    for one, two in zip(found[0][1:4], found[1][1:4], strict=True):
                        self.assertAlmostEqual(one.pressure_pa / two.pressure_pa, 1.0, delta=2e-9)
                        self.assertAlmostEqual(one.temperature_k / two.temperature_k, 1.0, delta=1e-9)
        self.assertLess(total[0], 9 * 4 * 7)
        self.assertLess(8 * total[0], total[1])

    def test_the_throat_moves_at_the_speed_of_sound(self) -> None:
        state, chamber = equilibrium(reactants_for_mass_ratio(get_propellant_pair("LOX_LH2"), 6.0), [])
        path = Isentrope(state, chamber(7e6))
        throat = path.throat()
        response = throat.result.thermal_response
        self.assertAlmostEqual(path.velocity(throat) / response.speed_of_sound_m_s, 1.0, delta=1e-10)
        self.assertAlmostEqual(isentropic_exponent(throat) / response.isentropic_exponent, 1.0, delta=1e-12)
        self.assertAlmostEqual(throat.entropy_j_kg_k / path.entropy, 1.0, delta=1e-11)


if __name__ == "__main__":
    unittest.main()
