"""Small numerical methods with explicit convergence evidence."""

from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite, log, log1p

from .errors import ConvergenceError, DomainError, InputError


@dataclass(frozen=True, slots=True)
class RootResult:
    """Converged scalar root and the evidence used to accept it."""

    value: float
    iterations: int
    residual: float
    lower_bound: float
    upper_bound: float
    tolerance: float
    method: str = "bisection"


def positive_log_ratio(numerator: float, denominator: float) -> float:
    """Log ratio for finite positive inputs without overflow or near-unity cancellation."""

    difference = numerator - denominator
    if abs(difference) <= 0.5 * denominator:
        return log1p(difference / denominator)
    return log(numerator) - log(denominator)


def solve_bisect_monotonic(
    function: Callable[[float], float],
    target: float,
    lower: float,
    upper: float,
    *,
    tolerance: float = 1.0e-12,
    max_iterations: int = 200,
) -> RootResult:
    """Solve a bracketed monotonic scalar relation and report convergence."""

    if tolerance <= 0.0:
        raise InputError("Tolerance must be greater than zero.", field="tolerance")
    if max_iterations < 1:
        raise InputError("Maximum iterations must be at least one.", field="max_iterations")
    if lower >= upper:
        raise InputError(
            "Lower bound must be smaller than upper bound.",
            code="invalid_bracket",
            details={"lower": lower, "upper": upper},
        )

    low_value = function(lower)
    high_value = function(upper)
    minimum, maximum = sorted((low_value, high_value))
    if not minimum - tolerance <= target <= maximum + tolerance:
        raise DomainError(
            f"Target {target:g} is outside the bracketed range [{minimum:g}, {maximum:g}].",
            code="target_not_bracketed",
            details={
                "target": target,
                "range_minimum": minimum,
                "range_maximum": maximum,
                "lower_bound": lower,
                "upper_bound": upper,
            },
        )

    increasing = high_value >= low_value
    residual = min(abs(low_value - target), abs(high_value - target))
    for iteration in range(1, max_iterations + 1):
        midpoint = (lower + upper) / 2.0
        value = function(midpoint)
        residual = abs(value - target)
        if residual <= tolerance * max(1.0, abs(target)):
            return RootResult(
                value=midpoint,
                iterations=iteration,
                residual=residual,
                lower_bound=lower,
                upper_bound=upper,
                tolerance=tolerance,
            )

        if (value < target) == increasing:
            lower = midpoint
        else:
            upper = midpoint

    raise ConvergenceError(
        "Bisection did not converge within the iteration limit.",
        details={
            "method": "bisection",
            "iterations": max_iterations,
            "residual": residual,
            "lower_bound": lower,
            "upper_bound": upper,
            "tolerance": tolerance,
        },
    )


def bisect_monotonic(
    function: Callable[[float], float],
    target: float,
    lower: float,
    upper: float,
    *,
    tolerance: float = 1.0e-12,
    max_iterations: int = 200,
) -> float:
    """Return ``x`` such that a monotonic ``function(x)`` equals ``target``.

    The function may increase or decrease. The initial bounds must bracket the
    target. Bisection is slower than Newton iteration but predictable near sonic
    singularities and does not require analytical derivatives.

    Args:
        function: Continuous monotonic scalar function.
        target: Desired function value.
        lower: Lower search bound.
        upper: Upper search bound.
        tolerance: Relative/absolute convergence tolerance.
        max_iterations: Hard iteration limit.

    Raises:
        DomainError: If the target is not bracketed or convergence fails.
    """

    return solve_bisect_monotonic(
        function,
        target,
        lower,
        upper,
        tolerance=tolerance,
        max_iterations=max_iterations,
    ).value


def solve_bracketed_newton(
    evaluate: Callable[[float], tuple[float, float]],
    lower: float,
    upper: float,
    *,
    residual_tolerance: float = 2.0e-12,
    relative_position_tolerance: float = 2.0e-12,
    max_iterations: int = 100,
) -> RootResult:
    """Solve f(x)=0 with a fused value/derivative callback and a sign bracket."""

    if not isfinite(lower) or not isfinite(upper) or lower >= upper:
        raise InputError(
            "Newton bracket must have finite increasing bounds.", code="invalid_bracket"
        )
    if (
        not all(
            isfinite(tolerance) and tolerance > 0
            for tolerance in (residual_tolerance, relative_position_tolerance)
        )
        or max_iterations < 1
    ):
        raise InputError("Newton tolerances and iteration limit must be positive.")

    method = "bracketed-newton"
    low_value, _ = evaluate(lower)
    high_value, _ = evaluate(upper)
    if not isfinite(low_value) or not isfinite(high_value):
        raise DomainError("Newton bracket has non-finite residuals.", code="invalid_bracket")
    if low_value == 0.0 or high_value == 0.0:
        value = lower if low_value == 0.0 else upper
        return RootResult(value, 0, 0.0, lower, upper, residual_tolerance, method)
    if (low_value < 0.0) == (high_value < 0.0):
        raise DomainError(
            "The residual does not change sign in the Newton bracket.",
            code="target_not_bracketed",
            details={"lower_residual": low_value, "upper_residual": high_value},
        )

    point = lower + (upper - lower) / 2.0
    residual = float("inf")
    for iteration in range(1, max_iterations + 1):
        value, slope = evaluate(point)
        residual = abs(value)
        if not isfinite(value):
            break
        width = upper - lower
        position_tolerance = relative_position_tolerance * max(abs(point), 1.0)
        correction = value / slope if isfinite(slope) and slope != 0.0 else float("inf")
        if value == 0.0 or (
            residual <= residual_tolerance and min(width, abs(correction)) <= position_tolerance
        ):
            return RootResult(point, iteration, residual, lower, upper, residual_tolerance, method)
        if (value < 0.0) == (low_value < 0.0):
            lower = point
        else:
            upper = point

        candidate = point - correction
        if lower < candidate < upper and abs(correction) <= 0.75 * width:
            point = candidate
        else:
            point = lower + (upper - lower) / 2.0

    raise ConvergenceError(
        "Bracketed Newton iteration did not converge.",
        details={
            "method": method,
            "iterations": iteration,
            "residual": residual if isfinite(residual) else None,
            "lower_bound": lower,
            "upper_bound": upper,
            "tolerance": residual_tolerance,
        },
    )
