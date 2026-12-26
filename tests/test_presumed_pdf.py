"""Averages over a presumed distribution of the mixture, against numerical integration and exact cases."""

from __future__ import annotations

import math
import random
import unittest
from itertools import pairwise

import pytest

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.predictive import regularized_incomplete_beta
from rocket_propulsion.thermochemistry.presumed_pdf import MixtureDistribution


def simpson(function, low: float, high: float, count: int = 4000) -> float:
    step = (high - low) / count
    return step / 3.0 * math.fsum((1.0 if k in (0, count) else 4.0 if k % 2 else 2.0) * function(low + k * step) for k in range(count + 1))


class Distribution(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.presumed_mixture_distribution#moments", scope={"case": {"set": ["smooth distributions"]}},
                           oracle={"kind": "independent_implementation", "revision": "Simpson's rule on the density"})
    def test_against_simpson(self) -> None:
        """Shapes above two, so that the density is smooth and a second integration is simple."""
        places = [0.0, 0.02, 0.05, 0.11, 0.3, 0.7, 1.0]
        values = [300.0, 1500.0, 2900.0, 3400.0, 2500.0, 900.0, 250.0]
        for mean, variance in ((0.3, 0.02), (0.1, 0.002), (0.6, 0.05)):
            distribution = MixtureDistribution(mean, variance)
            a, b = distribution.shapes
            constant = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)

            def density(z: float, a: float = a, b: float = b, constant: float = constant) -> float:
                return math.exp(constant + (a - 1.0) * math.log(z) + (b - 1.0) * math.log1p(-z)) if 0.0 < z < 1.0 else 0.0

            wanted = 0.0
            for k in range(1, len(places)):
                left, right = places[k - 1], places[k]
                wanted += simpson(lambda z, k=k, left=left, right=right: density(z) * (values[k - 1] + (values[k] - values[k - 1]) * (z - left) / (right - left)), left, right)
            with self.subTest(mean=mean):
                self.assertAlmostEqual(distribution.average(places, values) / wanted, 1.0, delta=1e-7)
                self.assertAlmostEqual(distribution.probability_below(0.3), simpson(density, 0.0, 0.3), delta=1e-7)

    @pytest.mark.ykn_claim("rpl.presumed_mixture_distribution#moments", scope={"case": {"set": ["40 random distributions"]}},
                           oracle={"kind": "hand_derivation", "revision": "moments of the distribution"})
    def test_mean_and_variance_come_back(self) -> None:
        chance = random.Random(3)
        for _ in range(40):
            mean = chance.uniform(0.001, 0.999)
            variance = mean * (1.0 - mean) * 10.0 ** chance.uniform(-8.0, -0.001)
            places = sorted({0.0, 1.0, *(chance.random() for _ in range(30))})
            weights = MixtureDistribution(mean, variance).weights(places)
            with self.subTest(mean=mean, variance=variance):
                self.assertAlmostEqual(math.fsum(weights), 1.0, delta=1e-12)
                self.assertAlmostEqual(math.fsum(w * z for w, z in zip(weights, places, strict=True)), mean, delta=1e-12)
                self.assertGreater(min(weights), -1e-12)
                square = math.fsum(w * z * z for w, z in zip(weights, places, strict=True))
                widest = max(b - a for a, b in pairwise(places))
                self.assertGreaterEqual(square - mean * mean - variance, -1e-12)  # a chord lies above a parabola
                self.assertLessEqual(square - mean * mean - variance, 0.25 * widest ** 2 + 1e-12)

    def test_the_two_ends(self) -> None:
        places, values = [0.0, 0.25, 1.0], [1.0, 5.0, 3.0]
        self.assertAlmostEqual(MixtureDistribution(0.1, 0.0).average(places, values), 1.0 + 0.4 * 4.0, delta=1e-14)
        self.assertAlmostEqual(MixtureDistribution(0.1, 0.09).average(places, values), 0.9 * 1.0 + 0.1 * 3.0, delta=1e-14)
        self.assertEqual(MixtureDistribution(0.0, 0.0).average(places, values), 1.0)
        self.assertEqual(MixtureDistribution(1.0, 0.0).average(places, values), 3.0)
        self.assertEqual(MixtureDistribution(0.1, 0.09).probability_below(0.5), 0.9)
        # Between them the average changes without a jump.
        for share, end in ((1e-9, 0.0), (1.0 - 1e-7, 0.09)):
            self.assertAlmostEqual(MixtureDistribution(0.1, 0.09 * share).average(places, values), MixtureDistribution(0.1, end).average(places, values), delta=1e-4)

    def test_mean_and_deviation(self) -> None:
        places = [k / 400.0 for k in range(401)]
        mean, deviation = MixtureDistribution(0.4, 0.01).mean_and_deviation(places, places)
        self.assertAlmostEqual(mean, 0.4, delta=1e-13)
        self.assertAlmostEqual(deviation, 0.1, delta=2e-5)

    def test_what_is_refused(self) -> None:
        for mean, variance in ((-0.1, 0.0), (1.1, 0.0), (0.5, 0.26), (0.5, -0.01), (math.nan, 0.0)):
            with self.subTest(mean=mean, variance=variance), self.assertRaises(DomainError):
                MixtureDistribution(mean, variance)
        for places in ([0.0, 0.5], [0.1, 1.0], [0.0, 0.5, 0.5, 1.0], [0.0]):
            with self.subTest(places=places), self.assertRaises(DomainError):
                MixtureDistribution(0.3, 0.01).weights(places)
        with self.assertRaises(DomainError):
            MixtureDistribution(0.3, 0.01).average([0.0, 1.0], [1.0])


class IncompleteBeta(unittest.TestCase):
    def test_closed_forms(self) -> None:
        for x in (0.0, 1e-9, 0.2, 0.7, 1.0):
            self.assertAlmostEqual(regularized_incomplete_beta(x, 1.0, 3.0), 1.0 - (1.0 - x) ** 3, delta=1e-14)
            self.assertAlmostEqual(regularized_incomplete_beta(x, 2.5, 1.0), x ** 2.5, delta=1e-14)
            self.assertAlmostEqual(regularized_incomplete_beta(x, 0.5, 0.5), 2.0 / math.pi * math.asin(math.sqrt(x)), delta=1e-14)

    def test_large_shapes(self) -> None:
        """Half of a symmetric distribution lies on each side, however narrow it is."""
        for shape in (1e2, 1e5, 1e7):
            self.assertAlmostEqual(regularized_incomplete_beta(0.5, shape, shape), 0.5, delta=1e-8)


if __name__ == "__main__":
    unittest.main()
