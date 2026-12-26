"""Exact linear bounds and the errors of parts that explain a whole."""

from __future__ import annotations

import random
import unittest
from fractions import Fraction

import numpy as np
import pytest
from scipy.optimize import linprog

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.linear_bounds import LinearRow, largest
from rocket_propulsion.studies.consistency import PartError, WholeResult, explain, reach


class LinearBoundTests(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.consistency_of_parts#largest_value", scope={"case": {"set": ["60 random sets of inequalities"]}},
                           oracle={"kind": "independent_implementation", "revision": "HiGHS in SciPy"})
    def test_against_another_solver(self) -> None:
        numbers = random.Random(7)
        answers = 0
        for _ in range(60):
            n, m = numbers.randint(1, 5), numbers.randint(3, 14)
            matrix = [[numbers.randint(-5, 5) for _ in range(n)] for _ in range(m)]
            bounds, goal = [numbers.randint(-4, 12) for _ in range(m)], [numbers.randint(-3, 3) for _ in range(n)]
            rows = [LinearRow({f"x{k}": Fraction(value) for k, value in enumerate(line)}, Fraction(bound)) for line, bound in zip(matrix, bounds, strict=True)]
            other = linprog([-value for value in goal], np.array(matrix), np.array(bounds), bounds=[(None, None)] * n, method="highs")
            try:
                found = largest(rows, {f"x{k}": Fraction(value) for k, value in enumerate(goal)})
            except DomainError:
                self.assertIn(other.status, (2, 3))  # without bound, which may also mean without a point
                continue
            if found.bound is None:
                self.assertEqual(other.status, 2)
                continue
            answers += 1
            self.assertEqual(other.status, 0)
            self.assertAlmostEqual(float(found.bound), -other.fun, places=7)
        self.assertGreater(answers, 10)

    def test_a_contradiction_names_its_rows(self) -> None:
        rows = [LinearRow({"a": Fraction(1)}, Fraction(1)), LinearRow({"b": Fraction(1)}, Fraction(5)), LinearRow({"a": Fraction(-1)}, Fraction(-2))]
        found = largest(rows, {"b": Fraction(1)})
        self.assertIsNone(found.bound)
        self.assertEqual({index for index, times in found.multipliers.items() if times}, {0, 2})


class ConsistencyTests(unittest.TestCase):
    PARTS = (PartError("a", -0.1, 0.1), PartError("b", -0.2, 0.1))

    @pytest.mark.ykn_claim("rpl.consistency_of_parts#largest_value", scope={"case": {"set": ["one part and one measurement"]}},
                           oracle={"kind": "hand_derivation", "revision": "one part and one measurement"})
    def test_the_smallest_share_can_be_written_down(self) -> None:
        """``y = 10 (1 + a)`` measured as 10.5 needs ``a = 0.05``, half of what is allowed; a tolerance of 1 % saves a part of it."""
        for tolerance, share in ((0.0, 0.5), (0.01, 0.395)):
            found = explain(self.PARTS, [WholeResult("y", 10.0, {"a": 1.0}, 10.5, tolerance)])
            self.assertAlmostEqual(found.share or 0.0, share, places=5)
            self.assertAlmostEqual((found.errors or {})["a"], 0.1 * share, places=6)

    def test_what_the_known_errors_do_not_explain(self) -> None:
        results = [WholeResult("y", 10.0, {"a": 1.0, "b": 0.5}, 11.0, 0.01), WholeResult("z", 5.0, {"a": -1.0, "b": 0.5}, 5.2, 0.0)]
        found = explain(self.PARTS, results)
        self.assertGreater(found.share or 0.0, 1.0)
        self.assertEqual({name for name, _ in found.decisive}, {"b at most +10 %", "y not below the measured value", "z not below the measured value"})
        without = explain(self.PARTS, [WholeResult("y", 10.0, {"a": 1.0}, 11.0, 0.01), WholeResult("z", 5.0, {"a": -1.0}, 5.2, 0.0)])
        self.assertIsNone(without.share)

    def test_a_known_set_of_errors_is_found_again(self) -> None:
        numbers = random.Random(3)
        parts = [PartError(f"p{k}", -0.1, 0.1) for k in range(6)]
        true = {part.name: numbers.uniform(-0.08, 0.08) for part in parts}
        results = []
        for k in range(20):
            slopes = {name: numbers.gauss(0.0, 1.0) for name in true}
            results.append(WholeResult(f"r{k}", 2.0, slopes, 2.0 * (1.0 + sum(slopes[name] * true[name] for name in true)), 1e-5))
        found = explain(parts, results)
        for name, value in true.items():
            self.assertAlmostEqual((found.errors or {})[name], value, places=3)
        self.assertLess(found.share or 9.0, 1.0)

    def test_the_reach_of_a_result(self) -> None:
        low, high = reach(self.PARTS, [WholeResult("y", 10.0, {"a": 1.0, "b": -0.5})])["y"]
        self.assertAlmostEqual(low, 10.0 * (1.0 - 0.1 - 0.05), places=12)
        self.assertAlmostEqual(high, 10.0 * (1.0 + 0.1 + 0.1), places=12)

    def test_bad_questions_are_refused(self) -> None:
        for ask in (lambda: PartError("a", 0.1, 0.2), lambda: PartError("a", 0.0, 0.0), lambda: explain(self.PARTS, [WholeResult("y", 1.0, {"c": 1.0}, 1.0)]), lambda: explain(self.PARTS, [WholeResult("y", 1.0, {"a": 1.0})]),
                    lambda: explain(self.PARTS, []), lambda: explain(self.PARTS, [WholeResult("y", 0.0, {"a": 1.0}, 1.0)]), lambda: explain((self.PARTS[0], self.PARTS[0]), [WholeResult("y", 1.0, {"a": 1.0}, 1.0)])):
            with self.assertRaises(DomainError):
                ask()


if __name__ == "__main__":
    unittest.main()
