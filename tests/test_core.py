"""Tests for shared units, metadata, errors, and numerical evidence."""

import math
import random
import unittest

from scipy.interpolate import PchipInterpolator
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
from rocket_propulsion.core.errors import FeatureUnavailableError, fields_named
from rocket_propulsion.core.numerics import (
    bracketed_zero,
    minimize_bounded,
    monotone_slopes,
)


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


class FieldNames(unittest.TestCase):
    """Errors of a function in the words of its caller."""

    def raised(self, error: Exception, names: dict[str, str], **options: str) -> Exception:
        with self.assertRaises(type(error)) as caught, fields_named(names, **options):
            raise error
        return caught.exception

    def test_the_field_changes_and_the_rest_stays(self) -> None:
        first = ConvergenceError("no root", code="slow", field="radius_m", details={"steps": 3})
        found = self.raised(first, {"radius_m": "chamber_radius_m"}, prefix="Chamber: ")
        assert isinstance(found, ConvergenceError)
        self.assertEqual((found.message, found.code, found.field, found.details), ("Chamber: no root", "slow", "chamber_radius_m", {"steps": 3}))
        self.assertIs(found.__cause__, first)

    def test_the_code_goes_before_the_field(self) -> None:
        found = self.raised(DomainError("open", code="open_flame", field="ratio"), {"ratio": "wrong", "open_flame": "oxidizer_fuel_ratio"})
        assert isinstance(found, DomainError)
        self.assertEqual(found.field, "oxidizer_fuel_ratio")

    def test_what_the_caller_does_not_name_passes_unchanged(self) -> None:
        for error in (DomainError("other", field="length_m"), FeatureUnavailableError("missing"), KeyError("radius_m")):
            self.assertIs(self.raised(error, {"radius_m": "chamber_radius_m"}, prefix="Chamber: "), error)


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


#: Continuous functions of the distance from the zero that interpolation likes, dislikes or cannot use at all, and one with a jump.
ZERO_SHAPES = {
    "smooth": lambda t: math.expm1(0.7 * t) + 0.2 * t,
    "ninth power": lambda t: t**9,
    "cube root": lambda t: math.copysign(abs(t)**(1.0 / 3.0), t),
    "two slopes": lambda t: 1.0e-6 * t if t < 0.0 else 1.0e6 * t,
    "steep and flat": lambda t: math.atan(1.0e4 * t),
    "jump": lambda t: -1.0 if t < 0.0 else 3.0,
}


class MonotoneSlopes(unittest.TestCase):
    def test_between_the_ends_they_are_those_of_scipy(self) -> None:
        """Random tables that rise, fall, stand still and turn. At the ends SciPy uses three points and this function the last step."""
        draw = random.Random(20261226)
        for _ in range(200):
            x, y = [draw.uniform(-5.0, 5.0)], [draw.uniform(-5.0, 5.0)]
            for _ in range(draw.randint(2, 12)):
                x.append(x[-1] + draw.uniform(0.01, 2.0))
                y.append(y[-1] + draw.choice((0.0, draw.uniform(-1.0, 1.0), draw.uniform(0.0, 3.0))))
            slopes = monotone_slopes(x, y)
            for ours, theirs in zip(slopes[1:-1], PchipInterpolator(x, y).derivative()(x)[1:-1], strict=True):
                self.assertAlmostEqual(ours, theirs, delta=1e-10 * (1.0 + abs(theirs)))
            for k, a, b in ((0, 0, 1), (-1, -2, -1)):
                self.assertEqual(slopes[k], (y[b] - y[a]) / (x[b] - x[a]))


class BracketedZero(unittest.TestCase):
    """The search by inverse quadratic interpolation and bisection against zeros that are known."""

    @staticmethod
    def search(shape, zero, low, high, **options):
        """Place that the search returns and how often it asked for a value."""
        asked = []

        def function(x):
            asked.append(x)
            return shape(x - zero)

        return bracketed_zero(function, low, high, shape(low - zero), shape(high - zero), **options), len(asked)

    def test_it_stays_within_its_tolerance_for_every_shape(self) -> None:
        draw = random.Random(20261226)
        for name, shape in ZERO_SHAPES.items():
            for _ in range(200):
                zero = draw.uniform(-3.0, 7.0)
                low, high = zero - draw.uniform(1.0e-3, 50.0), zero + draw.uniform(1.0e-3, 50.0)
                found, asked = self.search(shape, zero, low, high, absolute_tolerance=1.0e-12)
                with self.subTest(shape=name, zero=zero, low=low, high=high):
                    # the ninth power is zero in binary64 over a range that is wider than the tolerance
                    self.assertLessEqual(abs(found - zero), 1.0e-10 if name == "ninth power" else 2.0 * 1.0e-12 * (1.0 + abs(zero)) + 4e-15)
                    self.assertLessEqual(asked, 13 if name == "smooth" else 80)

    def test_the_order_of_the_ends_and_the_sign_do_not_matter(self) -> None:
        for sign in (1.0, -1.0):
            for ends in ((0.0, 3.0), (3.0, 0.0)):
                with self.subTest(sign=sign, ends=ends):
                    found, _ = self.search(lambda t, sign=sign: sign * (t + 0.1 * t**3), 1.25, *ends)
                    self.assertAlmostEqual(found, 1.25, delta=3.0e-12)

    def test_a_zero_at_an_end_is_the_answer(self) -> None:
        self.assertEqual(self.search(lambda t: t, 2.0, 2.0, 5.0), (2.0, 0))
        self.assertEqual(self.search(lambda t: t, 5.0, 2.0, 5.0), (5.0, 0))

    def test_what_it_refuses(self) -> None:
        with self.assertRaises(DomainError) as caught:
            bracketed_zero(lambda x: x * x + 1.0, -1.0, 1.0, 2.0, 2.0)
        self.assertEqual(caught.exception.code, "root_not_bracketed")
        with self.assertRaises(DomainError):
            bracketed_zero(lambda x: x, -1.0, 1.0, -1.0, math.inf)
        with self.assertRaises(ConvergenceError) as stopped:
            bracketed_zero(lambda x: math.nan, -1.0, 1.0, -1.0, 1.0)
        self.assertEqual(stopped.exception.code, "non_finite_function")
        with self.assertRaises(ConvergenceError) as short:
            bracketed_zero(math.atan, -1.0, 7.0, math.atan(-1.0), math.atan(7.0), maximum_steps=2)
        self.assertEqual(short.exception.code, "root_not_converged")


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
