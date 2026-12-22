"""Completeness of the zero search: known counts, multiple zeros, poles and budgets."""

from __future__ import annotations

import cmath
import math
import random
import unittest
from itertools import pairwise

from rocket_propulsion.acoustics.contour_roots import Rectangle, count_zeros, zeros_in_rectangle
from rocket_propulsion.core.errors import ConvergenceError, DomainError


class Counting(unittest.TestCase):
    def test_transcendental_function_with_known_zeros(self) -> None:
        """``exp(z) = -a`` has ``z = ln a + (2 k + 1) pi i``."""
        for a in (0.2, 1.0, 7.0):
            found = zeros_in_rectangle(lambda z, a=a: cmath.exp(z) + a, Rectangle(-3.0, 3.0, 0.5, 40.0))
            expected = [complex(math.log(a), (2 * k + 1) * math.pi) for k in range(6)]
            self.assertEqual(len(found), len(expected))
            for zero, exact in zip(found, expected):
                self.assertEqual(zero.multiplicity, 1)
                self.assertLess(abs(zero.value - exact), 1e-11)

    def test_random_polynomials(self) -> None:
        generator = random.Random(5)
        window = Rectangle(-1.0, 1.0, -1.0, 1.0)
        for case in range(40):
            roots = [complex(generator.uniform(-2, 2), generator.uniform(-2, 2)) for _ in range(12)]
            if any(min(abs(abs(root.real) - 1.0), abs(abs(root.imag) - 1.0)) < 0.02 for root in roots):
                continue
            inside = sorted((root for root in roots if window.contains(root)), key=lambda z: (z.imag, z.real))

            def function(z: complex, roots: list[complex] = roots) -> complex:
                return math.prod((z - root for root in roots), start=1.0 + 0j)

            with self.subTest(case=case, inside=len(inside)):
                self.assertEqual(count_zeros(function, window), len(inside))
                found = zeros_in_rectangle(function, window)
                self.assertEqual(len(found), len(inside))
                for zero, exact in zip(found, inside):
                    self.assertLess(abs(zero.value - exact), 1e-8)

    def test_multiple_and_close_zeros(self) -> None:
        window = Rectangle(-1.0, 1.0, -1.0, 1.0)
        triple = zeros_in_rectangle(lambda z: (z - 0.3) ** 3 * (z + 0.4j), window)
        self.assertEqual(sorted(zero.multiplicity for zero in triple), [1, 3])
        close = zeros_in_rectangle(lambda z: (z - 0.2) * (z - 0.2001) * (z + 0.5), window)
        self.assertEqual([zero.multiplicity for zero in close], [1, 1, 1])
        self.assertAlmostEqual(max(zero.value.real for zero in close), 0.2001, places=9)

    def test_delays_are_not_lost_between_the_samples(self) -> None:
        """Terms ``exp(-z tau)`` turn by whole turns between coarse samples.

        Reference: the phase followed in steps of at most 0.05 rad. With values alone about a
        third of the cases with these delays were miscounted.
        """
        generator = random.Random(11)
        window = Rectangle(-0.3, 0.3, -1.0, 1.0)
        for case in range(60):
            terms = [(cmath.rect(generator.uniform(0.05, 2.0), generator.uniform(0.0, 6.28)),
                      generator.uniform(0.5, 90.0)) for _ in range(generator.randint(1, 5))]

            def function(z: complex, terms: list[tuple[complex, float]] = terms) -> complex:
                return 1.0 + sum(a * cmath.exp(-z * delay) for a, delay in terms)

            turns = 0.0
            corners = window.corners
            for a, b in zip(corners, corners[1:] + corners[:1]):
                steps = int(abs(b - a) * 90.0 / 0.05)
                values = [function(a + (b - a) * k / steps) for k in range(steps + 1)]
                turns += sum(cmath.phase(after / before) for before, after in pairwise(values))
            expected = turns / (2.0 * math.pi)
            self.assertAlmostEqual(expected, round(expected), places=6)
            with self.subTest(case=case, zeros=round(expected)):
                self.assertEqual(count_zeros(function, window), round(expected))

    def test_no_zero(self) -> None:
        self.assertEqual(zeros_in_rectangle(cmath.exp, Rectangle(-1.0, 1.0, -9.0, 9.0)), ())


class Refusals(unittest.TestCase):
    def test_zero_on_the_contour(self) -> None:
        with self.assertRaises(ConvergenceError) as caught:
            count_zeros(lambda z: z - 1.0, Rectangle(-1.0, 1.0, -1.0, 1.0))
        self.assertEqual(caught.exception.code, "zero_on_contour")

    def test_pole_is_not_mistaken_for_an_empty_window(self) -> None:
        with self.assertRaises(ConvergenceError) as caught:
            zeros_in_rectangle(lambda z: 1.0 / (z - 0.1), Rectangle(-1.0, 1.0, -1.0, 1.0))
        self.assertEqual(caught.exception.code, "contour_winding")

    def test_budget(self) -> None:
        with self.assertRaises(ConvergenceError) as caught:
            zeros_in_rectangle(lambda z: cmath.sin(40.0 * z), Rectangle(-5.0, 5.0, -1.0, 1.1),
                               maximum_evaluations=300)
        self.assertEqual(caught.exception.code, "contour_budget")

    def test_non_finite_response_and_empty_rectangle(self) -> None:
        with self.assertRaises(ConvergenceError) as caught:
            count_zeros(lambda z: complex("nan"), Rectangle(-1.0, 1.0, -1.0, 1.0))
        self.assertEqual(caught.exception.code, "contour_response")
        for corners in ((1.0, 1.0, 0.0, 1.0), (0.0, 1.0, 2.0, 1.0), (0.0, float("nan"), 0.0, 1.0)):
            with self.assertRaises(DomainError):
                Rectangle(*corners)


if __name__ == "__main__":
    unittest.main()
