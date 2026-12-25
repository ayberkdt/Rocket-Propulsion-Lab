"""Exact arithmetic with one rounding at the end: every value is compared with rational numbers or with sixty digits."""

from __future__ import annotations

import math
import random
import unittest
from decimal import Decimal
from fractions import Fraction
from sys import float_info

import mpmath

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.exact import (
    Intervals,
    exact_fraction,
    finite_ratio,
    finite_rational,
    integer_root,
    log_interval,
    positive_enclosed_output,
    sqrt_output,
)

LEAST = 5e-324


def random_fraction(numbers: random.Random, low: int = -40, high: int = 40) -> Fraction:
    return Fraction(numbers.randint(1, 10**20), numbers.randint(1, 10**20)) * Fraction(10) ** numbers.randint(low, high)


class SquareRoot(unittest.TestCase):
    def holds(self, value: Fraction, root: float) -> None:
        """Half a step to either side encloses the root; a tie goes to the even neighbour."""
        here, below, above = Fraction(root), math.nextafter(root, 0.0), math.nextafter(root, math.inf)
        low, high = ((here + Fraction(below)) / 2) ** 2, ((here + Fraction(above)) / 2) ** 2
        self.assertTrue(low <= value <= high, (value, root))
        if value in (low, high):
            self.assertEqual(math.frexp(root)[0] * 2**53 % 2 if root >= float_info.min else root / LEAST % 2, 0, (value, root))

    def test_random_values_are_rounded_once(self) -> None:
        numbers = random.Random(1)
        for _ in range(400):
            value = random_fraction(numbers, -300, 300)
            self.holds(value, sqrt_output(value, "x"))

    def test_squares_and_ties(self) -> None:
        numbers = random.Random(2)
        for _ in range(200):
            root = numbers.uniform(1.0, 2.0) * 2.0 ** numbers.randint(-500, 500)
            self.assertEqual(sqrt_output(Fraction(root) ** 2, "x"), root)
            between = (Fraction(root) + Fraction(math.nextafter(root, math.inf))) / 2
            self.holds(between**2, sqrt_output(between**2, "x"))
            self.assertLess(sqrt_output(between**2 * (1 - Fraction(1, 10**60)), "x"), sqrt_output(between**2 * (1 + Fraction(1, 10**60)), "x"))

    def test_the_ends_of_the_range(self) -> None:
        for steps in (1, 2, 3, 1000):
            self.assertEqual(sqrt_output(Fraction(steps * LEAST) ** 2, "x"), steps * LEAST)
            self.holds((Fraction(LEAST) * (steps + Fraction(1, 2))) ** 2, sqrt_output((Fraction(LEAST) * (steps + Fraction(1, 2))) ** 2, "x"))
        self.assertEqual(sqrt_output(Fraction(float_info.max) ** 2, "x"), float_info.max)
        self.assertEqual(sqrt_output(Fraction(0), "x"), 0.0)
        for refused in (Fraction(-1), Fraction(float_info.max) ** 2 * 2, (Fraction(LEAST) / 3) ** 2):
            with self.assertRaises(DomainError):
                sqrt_output(refused, "x")


class Outputs(unittest.TestCase):
    def test_one_rounding_and_no_silent_zero(self) -> None:
        self.assertEqual(finite_rational(Fraction(1, 3), "x"), 1.0 / 3.0)
        self.assertEqual(finite_ratio(10**400, 3 * 10**400, "x"), 1.0 / 3.0)
        self.assertEqual((finite_rational(Fraction(0), "x"), finite_ratio(0, 7, "x")), (0.0, 0.0))
        for refused in (Fraction(10) ** 400, Fraction(1, 10**400)):
            with self.assertRaises(DomainError):
                finite_rational(refused, "x")
            with self.assertRaises(DomainError):
                finite_ratio(refused.numerator, refused.denominator, "x")
        with self.assertRaises(DomainError):
            finite_ratio(1, 0, "x")
        self.assertEqual(exact_fraction(0.1), Fraction(3602879701896397, 36028797018963968))
        with self.assertRaises(DomainError):
            exact_fraction(math.nan)

    def test_integer_roots(self) -> None:
        for degree in range(1, 12):
            for root in (1, 2, 3, 10, 12345, 2**70 + 1):
                self.assertEqual(integer_root(root**degree, degree), root)
                if degree > 1 and root > 1:
                    self.assertIsNone(integer_root(root**degree - 1, degree))
                    self.assertIsNone(integer_root(root**degree + 1, degree))


class Enclosures(unittest.TestCase):
    def test_every_operation_encloses_the_rational_result_tightly(self) -> None:
        numbers = random.Random(3)
        for precision in (8, 48):
            arithmetic = Intervals(precision)
            for _ in range(150):
                a, b = (random_fraction(numbers, -5, 5) * numbers.choice((-1, 1)) for _ in range(2))
                for name, left, right, exact in (("add", a, b, a + b), ("sub", a, b, a - b), ("mul", a, b, a * b), ("div", a, abs(b), a / abs(b))):
                    low, high = getattr(arithmetic, name)(arithmetic.rational(left), arithmetic.rational(right))
                    with self.subTest(name, a=a, b=b, precision=precision):
                        self.assertTrue(Fraction(low) <= exact <= Fraction(high))
                        self.assertLess(Fraction(high) - Fraction(low), (abs(a) + abs(b) + abs(exact)) * Fraction(10) ** (3 - precision))
        with self.assertRaises(ConvergenceError):
            arithmetic.div(arithmetic.rational(1), (Decimal(0), Decimal(1)))

    def test_logarithm(self) -> None:
        numbers = random.Random(4)
        with mpmath.workdps(80):
            for value in (Fraction(1), Fraction(10**30 + 1, 10**30), *(random_fraction(numbers) for _ in range(60))):
                exact = mpmath.log(mpmath.mpf(value.numerator) / value.denominator)
                low, high = log_interval(value, 48)
                with self.subTest(value=value):
                    self.assertTrue(mpmath.mpf(str(low)) <= exact <= mpmath.mpf(str(high)))
                    self.assertLessEqual(high - low, Decimal(10) ** -45 * max(1, abs(high)))

    def test_the_output_waits_until_both_ends_agree(self) -> None:
        asked = []

        def next_to_a_tie(precision: int) -> tuple[Decimal, Decimal]:
            asked.append(precision)
            value = Fraction(1) + Fraction(1, 2**53) + Fraction(1, 10**70)  # just above the middle of two numbers
            return Intervals(precision).rational(value)

        self.assertEqual(positive_enclosed_output(next_to_a_tie, "x"), math.nextafter(1.0, 2.0))
        self.assertEqual(asked, [48, 96])
        with self.assertRaises(ConvergenceError):
            positive_enclosed_output(lambda _: (Decimal(1), Decimal(2)), "x")
        for low, high, error in ((Decimal("1e400"), Decimal("1e401"), DomainError), (Decimal("1e-400"), Decimal("1e-399"), DomainError),
                                 (Decimal(2), Decimal(1), ConvergenceError), (Decimal(-1), Decimal(0), ConvergenceError)):
            with self.assertRaises(error):
                positive_enclosed_output(lambda _, low=low, high=high: (low, high), "x")


if __name__ == "__main__":
    unittest.main()
