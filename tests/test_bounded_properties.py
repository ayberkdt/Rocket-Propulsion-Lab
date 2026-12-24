"""The 50-digit evaluation of a species record gives the bits of the exact one or hands over to it."""

from __future__ import annotations

import random
import unittest
from decimal import Decimal
from math import inf, nextafter
from unittest import mock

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
        with mock.patch.object(nasa_polynomials, "_BOUNDED_RADIUS", Decimal("1e-12")):
            self.assertIsNone(nasa_polynomials._bounded_properties(item.intervals[0].coefficients, 517.3,
                                                                   item.molecular_mass_kg_mol))
            self.assertEqual(EVALUATE(item, 517.3), _exact_species_properties(item, 517.3))

    def test_the_context_of_the_caller_is_restored(self):
        from decimal import getcontext

        before = getcontext().prec
        EVALUATE(species_catalog()["CO2"], 731.25)
        self.assertEqual(getcontext().prec, before)

    def test_a_heat_capacity_near_the_gas_constant_is_left_to_the_exact_evaluation(self):
        """``cv = 0``: the bounded evaluation gives no sign, and the exact one refuses."""
        interval = nasa_polynomials.NasaPolynomialInterval(200.0, 1000.0, (0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
        self.assertIsNone(nasa_polynomials._bounded_properties(interval.coefficients, 300.0, 0.03))
        item = species.Species("X", "test", (("X", 1.0),), 0.03, 0.0, (interval,), "test", "https://example.org")
        with self.assertRaises(DomainError):
            item.properties(300.0)


if __name__ == "__main__":
    unittest.main()
