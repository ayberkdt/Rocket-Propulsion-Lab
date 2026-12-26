"""Flames over the mixture fraction: conserved quantities, limits, extinction from two sides, and the answer to bad input."""

from __future__ import annotations

import math
import unittest

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.thermochemistry.flamelets import (
    GasStreams,
    MixtureProfile,
    _Flamelet,
    equilibrium_profile,
    extinction,
    flamelet,
    flamelet_history,
    mixed_profile,
)
from rocket_propulsion.thermochemistry.kinetics_mechanisms import gri30_h2o2_mechanism
from rocket_propulsion.thermochemistry.presumed_pdf import MixtureDistribution
from rocket_propulsion.thermochemistry.species import get_species

AIR = {"O2": 0.21, "N2": 0.79}
COLD = GasStreams({"H2": 1.0}, 300.0, AIR, 300.0, 101325.0)
ROCKET = GasStreams({"H2": 1.0}, 300.0, {"O2": 1.0}, 300.0, 7e6)
#: Hydrogen in hot, wet air with some hydroxyl, which ignites by itself.
HOT = GasStreams({"H2": 1.0}, 545.0, {"O2": 0.201, "N2": 0.543, "H2O": 0.255, "OH": 0.001}, 1250.0, 107e3)


def largest_error_of_the_elements(profile: MixtureProfile) -> float:
    """Largest distance of the atoms per kilogram from the straight line between the streams, over the larger end."""
    worst = 0.0
    for element in {name for species in (*profile.streams.fuel, *profile.streams.oxidizer) for name, _ in get_species(species).formula}:
        atoms = [math.fsum(dict(get_species(name).formula).get(element, 0.0) * mole for name, mole in zip(profile.species, row, strict=True)) for row in profile.moles_per_kg]
        worst = max(worst, max(abs(value - (atoms[0] + place * (atoms[-1] - atoms[0]))) for place, value in zip(profile.mixture_fractions, atoms, strict=True)) / max(atoms[0], atoms[-1]))
    return worst


class MixingTests(unittest.TestCase):
    def test_mixing_is_half_the_dissipation_times_the_curvature(self) -> None:
        """Hydrogen and air of 500 K do not react. A parabola ``c Z^2`` laid over one species then changes by ``chi c`` everywhere, on an uneven grid too, and the rest stays."""
        warm, places = GasStreams({"H2": 1.0}, 500.0, AIR, 500.0, 101325.0), [0.0, 0.1, 0.25, 0.45, 0.7, 1.0]
        system = _Flamelet(warm, places, lambda place: 1.0 + place)
        species = gri30_h2o2_mechanism(True).species.index("O2")
        state = [list(warm.moles_per_kg(place)[:-1]) for place in places]
        for row, place in zip(state, places, strict=True):
            row[species] += 0.3 * place * place
        for place, row in zip(places[1:-1], system.rates(state, 40.0), strict=True):
            for k, value in enumerate(row):
                self.assertAlmostEqual(value, 40.0 * (1.0 + place) * 0.3 if k == species else 0.0, delta=1e-8)


class StreamTests(unittest.TestCase):
    def test_the_stoichiometric_mixture_fraction_follows_from_the_masses(self) -> None:
        hydrogen, oxygen, nitrogen = (get_species(name).molecular_mass_kg_mol for name in ("H2", "O2", "N2"))
        air = 0.5 * oxygen * (1.0 + 0.79 * nitrogen / (0.21 * oxygen))
        self.assertAlmostEqual(COLD.stoichiometric_mixture_fraction, hydrogen / (hydrogen + air), places=14)
        self.assertAlmostEqual(ROCKET.stoichiometric_mixture_fraction, hydrogen / (hydrogen + 0.5 * oxygen), places=14)

    def test_the_unreacted_mixture_keeps_streams_and_enthalpy(self) -> None:
        profile = mixed_profile(HOT)
        for found, given in ((profile.temperatures_k[0], 1250.0), (profile.temperatures_k[-1], 545.0)):
            self.assertAlmostEqual(found, given, delta=1e-9)
        self.assertLess(largest_error_of_the_elements(profile), 1e-14)
        for place, temperature, row in zip(profile.mixture_fractions, profile.temperatures_k, profile.moles_per_kg, strict=True):
            enthalpy = math.fsum(mole * get_species(name).properties(temperature).enthalpy_molar_j_mol for name, mole in zip(profile.species, row, strict=True) if mole > 0.0)
            self.assertLess(abs(enthalpy - HOT.enthalpy_j_kg(place)), 1e-2)

    def test_bad_streams_are_refused(self) -> None:
        for change in ({"fuel_temperature_k": 250.0}, {"pressure_pa": 0.0}, {"fuel": {"CH4": 1.0}}, {"fuel": {}}, {"fuel": {"H2": -1.0}}, {"oxidizer": {"H2": 1.0}}):
            given = {"fuel": {"H2": 1.0}, "fuel_temperature_k": 300.0, "oxidizer": AIR, "oxidizer_temperature_k": 300.0, "pressure_pa": 1e5} | change
            with self.subTest(change=change), self.assertRaises(DomainError):
                GasStreams(**given)


class SteadyFlameletTests(unittest.TestCase):
    def test_slow_mixing_gives_the_equilibrium(self) -> None:
        equilibrium = equilibrium_profile(ROCKET).highest_temperature_k
        short = []
        for dissipation in (1e5, 1e3):
            found = flamelet(ROCKET, dissipation, count=41)
            short.append(equilibrium - found.highest_temperature_k)
            self.assertLess(largest_error_of_the_elements(found), 1e-9)
            self.assertLess(found.temperature_error_k, 2.0)
        self.assertGreater(short[0], 50.0)
        self.assertTrue(0.0 < short[1] < 4.0, short)

    def test_the_state_the_program_continues_to_and_the_one_it_settles_to_end_together(self) -> None:
        """The turning point comes from states with a given temperature; just below it a flame settles in time, just above it goes out."""
        end = extinction(COLD, count=41)
        self.assertGreater(end.temperature_k, 1200.0)
        rates = [rate for rate, _ in end.states]
        self.assertGreaterEqual(end.stoichiometric_dissipation_1_s, max(rates))
        self.assertLess(end.stoichiometric_dissipation_1_s, 1.01 * max(rates))
        # The parabola through the three highest states has its top there.
        top = rates.index(max(rates))
        three = [(temperature, math.log(rate)) for rate, temperature in end.states[top - 1:top + 2]]

        def parabola(at: float) -> float:
            return math.fsum(value * math.prod((at - other) / (here - other) for other, _ in three if other != here) for here, value in three)

        self.assertAlmostEqual(math.exp(parabola(end.temperature_k)), end.stoichiometric_dissipation_1_s, delta=1e-9 * max(rates))
        self.assertGreater(parabola(end.temperature_k), max(parabola(end.temperature_k - 1.0), parabola(end.temperature_k + 1.0)))
        burning = flamelet(COLD, 0.97 * end.stoichiometric_dissipation_1_s, count=41)
        self.assertGreater(burning.highest_temperature_k, end.temperature_k)
        with self.assertRaises(ConvergenceError) as caught:
            flamelet(COLD, 1.03 * end.stoichiometric_dissipation_1_s, count=41)
        self.assertEqual(caught.exception.code, "flame_out")

    def test_air_that_ignites_the_fuel_has_no_extinction(self) -> None:
        with self.assertRaises(ConvergenceError) as caught:
            extinction(GasStreams({"H2": 1.0}, 300.0, AIR, 1700.0, 101325.0), count=31, temperature_step_k=50.0)
        self.assertEqual(caught.exception.code, "no_extinction")

    def test_bad_numbers_are_refused(self) -> None:
        for call in (lambda: flamelet(COLD, 0.0), lambda: flamelet(COLD, -1.0), lambda: flamelet(COLD, math.nan), lambda: flamelet(COLD, 1.0, count=5), lambda: extinction(COLD, temperature_step_k=0.0),
                     lambda: flamelet(COLD, 1.0, shape=lambda place: -1.0), lambda: mixed_profile(COLD, [0.0, 0.5, 1.0]), lambda: mixed_profile(COLD, [0.0, 0.6, 0.5, 0.9, 1.0])):
            with self.assertRaises(DomainError):
                call()


class FlameletInTimeTests(unittest.TestCase):
    def test_after_long_enough_it_is_the_steady_flamelet(self) -> None:
        dissipation = 50.0
        (early, late) = flamelet_history(HOT, dissipation, (1e-5, 3e-3), count=41, tolerance=0.03)
        steady = flamelet(HOT, dissipation, count=41)
        self.assertLess(early.highest_temperature_k, 1300.0)
        self.assertLess(abs(late.highest_temperature_k - steady.highest_temperature_k), 8.0)
        for profile in (early, late):
            self.assertLess(largest_error_of_the_elements(profile), 1e-6)

    def test_cold_gas_stays_unreacted(self) -> None:
        (found,) = flamelet_history(COLD, 1.0, (1.0,), count=21)
        self.assertEqual(found.kind, "history")
        self.assertLess(found.highest_temperature_k, 300.001)

    def test_bad_times_are_refused(self) -> None:
        for times in ((), (0.0,), (1.0, 1.0), (2.0, 1.0), (101.0,), (math.nan,)):
            with self.subTest(times=times), self.assertRaises(DomainError):
                flamelet_history(HOT, 1.0, times)
        with self.assertRaises(DomainError):
            flamelet_history(HOT, 1.0, (1e-6,), tolerance=0.5)


class AverageTests(unittest.TestCase):
    def test_a_fluctuating_mixture_is_colder_and_a_steady_one_is_the_profile(self) -> None:
        profile = equilibrium_profile(COLD)
        hottest = max(range(len(profile.temperatures_k)), key=profile.temperatures_k.__getitem__)
        steady, moving = (profile.average(MixtureDistribution(profile.mixture_fractions[hottest], variance)) for variance in (0.0, 1e-4))
        self.assertAlmostEqual(steady["temperature_k"], profile.highest_temperature_k, delta=1e-9)
        self.assertLess(moving["temperature_k"], steady["temperature_k"] - 200.0)
        self.assertGreater(moving["H2"], steady["H2"])
        self.assertAlmostEqual(math.fsum(value for name, value in moving.items() if name != "temperature_k"), 1.0, delta=1e-9)


if __name__ == "__main__":
    unittest.main()
