"""Tests for shared units, metadata, errors, and numerical evidence."""

import math
import random
import unittest

from scipy.optimize import fminbound

from rocket_propulsion.core import (
    ConvergenceError,
    DomainError,
    InputError,
    from_si,
    get_unit,
    solve_bisect_monotonic,
    solve_bracketed_newton,
    to_si,
)
from rocket_propulsion.core.numerics import minimize_bounded


class UnitTests(unittest.TestCase):
    def test_pressure_and_temperature_round_trip(self) -> None:
        self.assertAlmostEqual(to_si(1.0, "bar", quantity="pressure"), 100_000.0)
        temperature_k = to_si(68.0, "degF", quantity="temperature")
        self.assertAlmostEqual(temperature_k, 293.15, places=10)
        self.assertAlmostEqual(
            from_si(temperature_k, "degF", quantity="temperature"), 68.0
        )

    def test_quantity_mismatch_is_structured(self) -> None:
        with self.assertRaises(InputError) as context:
            get_unit("MPa", quantity="temperature")
        self.assertEqual(context.exception.code, "unit_quantity_mismatch")
        self.assertEqual(context.exception.field, "unit")


class NumericalEvidenceTests(unittest.TestCase):
    def test_bisection_returns_convergence_evidence(self) -> None:
        result = solve_bisect_monotonic(lambda value: value**2, 2.0, 0.0, 2.0)
        self.assertAlmostEqual(result.value**2, 2.0, places=11)
        self.assertGreater(result.iterations, 0)
        self.assertLessEqual(result.residual, result.tolerance * 2.0)
        self.assertEqual(result.method, "bisection")

    def test_iteration_limit_raises_typed_error_with_report(self) -> None:
        with self.assertRaises(ConvergenceError) as context:
            solve_bisect_monotonic(
                lambda value: value**2,
                2.0,
                0.0,
                2.0,
                tolerance=1.0e-30,
                max_iterations=1,
            )
        error = context.exception
        self.assertEqual(error.code, "non_convergence")
        self.assertEqual(error.details["iterations"], 1)
        self.assertIn("residual", error.details)

    def test_bracketed_newton_handles_decreasing_function_and_endpoint(self) -> None:
        root = solve_bracketed_newton(lambda x: (2.0 - x**2, -2.0 * x), 0.0, 2.0)
        self.assertAlmostEqual(root.value**2, 2.0, places=11)
        self.assertEqual(root.method, "bracketed-newton")
        endpoint = solve_bracketed_newton(lambda x: (x - 4.0, 1.0), 0.0, 4.0)
        self.assertEqual(endpoint.value, 4.0)
        self.assertEqual(endpoint.iterations, 0)

    def test_bracketed_newton_falls_back_if_derivative_is_unusable(self) -> None:
        root = solve_bracketed_newton(lambda x: (x**2 - 2.0, float("nan")), 0.0, 2.0)
        self.assertAlmostEqual(root.value**2, 2.0, places=11)
        self.assertGreater(root.iterations, 20)

    def test_bracketed_newton_reports_unsafe_bracket_and_iteration_limit(self) -> None:
        with self.assertRaises(DomainError) as missing:
            solve_bracketed_newton(lambda x: (x**2 + 1, 2 * x), 0.0, 2.0)
        self.assertEqual(missing.exception.code, "target_not_bracketed")
        with self.assertRaises(ConvergenceError) as limited:
            solve_bracketed_newton(lambda x: (x**2 - 2.0, 2 * x), 0.0, 2.0, max_iterations=1)
        self.assertEqual(limited.exception.details["iterations"], 1)


class BoundedMinimum(unittest.TestCase):
    @staticmethod
    def recorded(function):
        """A function that notes where it was asked, and its notes."""
        places = []

        def answer(x):
            places.append(float(x))
            return function(x)

        return answer, places

    def test_it_takes_the_steps_of_scipy(self) -> None:
        numbers = random.Random(6)
        for name, function in (("parabola", lambda x: (x - 0.3) ** 2), ("cosine", lambda x: -math.cos(x - 0.1)), ("falling", lambda x: -x),
                               ("skewed", lambda x: math.exp(x) - 1.7 * x), ("corner", lambda x: abs(x - 0.45)), ("flat", lambda x: (x - 0.2) ** 4)):
            for tolerance in (1e-3, 1e-6, 1e-10):
                low, high = numbers.uniform(-2.0, 0.0), numbers.uniform(0.6, 3.0)
                (ours, our_places), (theirs, their_places) = self.recorded(function), self.recorded(function)
                place, value = minimize_bounded(ours, low, high, tolerance)
                found = fminbound(theirs, low, high, xtol=tolerance, full_output=True)
                with self.subTest(name, low=low, high=high, tolerance=tolerance):
                    self.assertEqual(our_places, their_places)
                    self.assertEqual((place, value), (found[0], found[1]))

    def test_a_smooth_minimum_takes_few_evaluations(self) -> None:
        function, places = self.recorded(lambda x: math.cosh(x - 0.7))
        self.assertAlmostEqual(minimize_bounded(function, -1.0, 4.0, 1e-8)[0], 0.7, delta=1e-7)
        self.assertLess(len(places), 20)

    def test_a_value_that_is_not_finite_is_refused(self) -> None:
        with self.assertRaises(ConvergenceError) as context:
            minimize_bounded(lambda x: math.nan if x > 0.5 else x * x, -1.0, 1.0, 1e-6)
        self.assertEqual(context.exception.code, "non_finite_objective")


if __name__ == "__main__":
    unittest.main()
