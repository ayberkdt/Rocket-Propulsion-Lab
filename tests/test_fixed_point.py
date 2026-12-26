"""Anderson's mixing: linear maps end after as many rounds as they have dimensions, others settle in fewer than without it."""

from __future__ import annotations

import math
import random
import unittest

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.fixed_point import Mixing


def rounds(function, start, depth, tolerance=1e-11, limit=2000):
    """Fixed point and the rounds it took; a depth of zero is the plain iteration."""
    guess, mixing = list(start), Mixing(depth) if depth else None
    for count in range(1, limit):
        answer = function(guess)
        if max(abs(a - b) for a, b in zip(answer, guess, strict=True)) < tolerance:
            return answer, count
        guess = mixing.next(guess, answer) if mixing else answer
    raise AssertionError("did not settle")


class LinearMaps(unittest.TestCase):
    def test_as_many_rounds_as_dimensions(self) -> None:
        """For a linear map the residual vanishes once the changes span the space: that is GMRES without a restart."""
        source = random.Random(2)
        for size in (1, 2, 3, 4, 5):
            for _ in range(20):
                matrix = [[source.uniform(-1.5, 1.5) for _ in range(size)] for _ in range(size)]
                shift = [source.uniform(-10.0, 10.0) for _ in range(size)]
                # The map need not be a contraction, only have one fixed point that is not too badly determined.
                if any(abs(sum(row) - 1.0) < 0.05 for row in matrix):
                    continue

                def step(x, matrix=matrix, shift=shift):
                    return [math.fsum(a * b for a, b in zip(row, x, strict=True)) + c for row, c in zip(matrix, shift, strict=True)]

                guess, mixing, residuals = [0.0] * size, Mixing(size), []
                for _ in range(size + 2):
                    answer = step(guess)
                    residuals.append(max(abs(a - b) for a, b in zip(answer, guess, strict=True)))
                    guess = mixing.next(guess, answer)
                with self.subTest(size=size, matrix=matrix):
                    self.assertLess(residuals[-1], 1e-6 * max(residuals))


class OtherMaps(unittest.TestCase):
    @staticmethod
    def coupled(x):
        return [0.9 * math.cos(x[0]) + 0.1 * x[1], 0.5 * math.sin(x[0]) - 0.6 * x[1], 0.3 * x[2] + 0.2 * x[0] + 1.0]

    def test_fewer_rounds_to_the_same_point(self) -> None:
        plain, many = rounds(self.coupled, [0.0, 0.0, 0.0], 0)
        self.assertGreater(many, 90)
        for depth, most in ((1, 40), (2, 30), (3, 12)):
            found, count = rounds(self.coupled, [0.0, 0.0, 0.0], depth)
            with self.subTest(depth):
                self.assertLess(count, most)
                for a, b in zip(found, plain, strict=True):
                    self.assertAlmostEqual(a, b, delta=1e-10)

    def test_a_change_that_repeats_an_earlier_one_is_left_out(self) -> None:
        mixing = Mixing(3)
        self.assertEqual(mixing.next([0.0, 0.0], [1.0, 1.0]), [1.0, 1.0])
        # The residual falls along one line: the second change says nothing new.
        self.assertEqual(mixing.next([1.0, 1.0], [1.5, 1.5]), [2.0, 2.0])
        for value in mixing.next([1.5, 1.5], [1.75, 1.75]):
            self.assertAlmostEqual(value, 2.0, places=14)

    def test_nothing_happens_at_the_fixed_point(self) -> None:
        mixing = Mixing()
        for _ in range(3):
            self.assertEqual(mixing.next([2.0, 3.0], [2.0, 3.0]), [2.0, 3.0])

    def test_a_large_share_leads_to_a_plain_step(self) -> None:
        bold, careful = Mixing(1), Mixing(1, largest_share=5.0)
        for mixing in (bold, careful):
            mixing.next([0.0], [1.0])
        self.assertAlmostEqual(bold.next([1.0], [1.95])[0], 20.0, places=9)
        self.assertEqual(careful.next([1.0], [1.95]), [1.95])

    def test_a_depth_of_zero_is_refused(self) -> None:
        with self.assertRaises(DomainError):
            Mixing(0)


if __name__ == "__main__":
    unittest.main()
