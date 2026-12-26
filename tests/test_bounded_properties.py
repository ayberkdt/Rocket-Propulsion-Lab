"""The evaluation of a species record in whole numbers gives the bits of the exact one or hands over to it."""

from __future__ import annotations

import random
import unittest
from math import inf, nextafter
from unittest import mock

import mpmath

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.thermochemistry import nasa_polynomials, species
from rocket_propulsion.thermochemistry.species import (
    _exact_species_properties,
    _species_properties,
    species_catalog,
)

EVALUATE = _species_properties.__wrapped__  # without the cache


def temperatures(item, rng: random.Random, count: int) -> list[float]:
    """Random states, whole numbers and the neighbours of the interval bounds."""
    low, high = item.minimum_temperature_k, item.maximum_temperature_k
    found = [rng.uniform(low, high) for _ in range(count)] + [float(rng.randint(int(low) + 1, int(high))) for _ in range(count // 3)]
    for interval in item.intervals:
        for bound in (interval.minimum_temperature_k, interval.maximum_temperature_k):
            found += [bound, nextafter(bound, inf), nextafter(bound, 0.0)]
    return [value for value in found if low <= value <= high]


class SameBits(unittest.TestCase):
    def test_every_species(self):
        """The large run with a million states is stored in ``benchmarks/bounded_properties.json``."""
        rng = random.Random(20261224)
        for key, item in species_catalog().items():
            with self.subTest(key):
                for temperature in temperatures(item, rng, 45):
                    self.assertEqual(EVALUATE(item, temperature), _exact_species_properties(item, temperature), temperature)

    def test_a_radius_that_decides_nothing_hands_over(self):
        item = species_catalog()["H2O"]
        nasa_polynomials._whole_coefficients.cache_clear()
        try:
            with mock.patch.object(nasa_polynomials, "_UNITS", 1 << 80):
                self.assertIsNone(nasa_polynomials._bounded_properties(item.intervals[0].coefficients, 517.3,
                                                                       item.molecular_mass_kg_mol))
                self.assertEqual(EVALUATE(item, 517.3), _exact_species_properties(item, 517.3))
        finally:
            nasa_polynomials._whole_coefficients.cache_clear()

    def test_coefficients_with_more_places_hand_over(self):
        item = species_catalog()["H2O"]
        for place in range(9):
            coefficients = [*item.intervals[0].coefficients]
            coefficients[place] = 2.0 ** -(nasa_polynomials._PLACES[place] + 1)
            with self.subTest(place):
                self.assertIsNone(nasa_polynomials._whole_coefficients(tuple(coefficients)))
                self.assertIsNone(nasa_polynomials._bounded_properties(tuple(coefficients), 517.3, item.molecular_mass_kg_mol))

    def test_the_radius_covers_every_term(self):
        """Powers and logarithm of the temperature against ninety digits. The radius is their largest error times the sum of the coefficients."""
        rng = random.Random(7)
        unit = nasa_polynomials._SUM_PLACES
        places = nasa_polynomials._PLACES
        worst = 0.0
        for case in range(1500):
            t = rng.choice((rng.uniform(200.0, 20000.0), rng.uniform(1e-2, 200.0), float(rng.randint(1, 20000)), 2.0 ** rng.randint(-6, 14),
                            nextafter(2.0 ** rng.randint(0, 14), rng.choice((0.0, inf)))))
            with mpmath.workdps(90):
                x = mpmath.mpf(t)
                ln = mpmath.log(x)
                true = ((x**-2, 1 / x, 1, x, x**2, x**3, x**4), (1 / x, ln, x, x**2 / 2, x**3 / 3, x**4 / 4, x**5 / 5, 1),
                        (x**-2 / 2, 1 / x, ln, x, x**2 / 2, x**3 / 3, x**4 / 4, 1))
                order = (range(7), (*range(7), 7), (*range(7), 8))
                for terms, whole, which in zip(true, nasa_polynomials._whole_powers(t), order, strict=True):
                    for value, found, place in zip(terms, whole, which, strict=True):
                        worst = max(worst, float(abs(found - mpmath.mpf(value) * mpmath.mpf(2) ** (unit - places[place]))))
        self.assertLess(worst, nasa_polynomials._UNITS)
        self.assertGreater(worst, 0.9)  # a floor division leaves up to one unit
        coefficients = species_catalog()["H2O"].intervals[1].coefficients
        whole, cp, enthalpy, entropy = nasa_polynomials._whole_coefficients(coefficients)
        self.assertEqual([float(value) / 2.0**k for value, k in zip(whole, places, strict=True)], list(coefficients))
        size = nasa_polynomials._UNITS * sum(map(abs, whole[:7]))
        self.assertEqual((cp, enthalpy, entropy), (size, size + nasa_polynomials._UNITS * abs(whole[7]), size + nasa_polynomials._UNITS * abs(whole[8])))

    def test_the_context_of_the_caller_is_restored(self):
        from decimal import getcontext

        before = getcontext().prec
        EVALUATE(species_catalog()["CO2"], 731.25)
        self.assertEqual(getcontext().prec, before)

    def test_a_heat_capacity_near_the_gas_constant_is_left_to_the_exact_evaluation(self):
        """``cv = 0``: the evaluation in whole numbers gives no sign, and the exact one refuses."""
        interval = nasa_polynomials.NasaPolynomialInterval(200.0, 1000.0, (0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
        self.assertIsNone(nasa_polynomials._bounded_properties(interval.coefficients, 300.0, 0.03))
        item = species.Species("X", "test", (("X", 1.0),), 0.03, 0.0, (interval,), "test", "https://example.org")
        with self.assertRaises(DomainError):
            item.properties(300.0)


if __name__ == "__main__":
    unittest.main()
