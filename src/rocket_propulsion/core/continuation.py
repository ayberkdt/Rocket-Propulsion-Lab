"""Curves of solutions of ``F(u) = 0`` with one unknown more than equations, and eigenvalues that say whether a state is stable.

A family of steady states over a parameter is such a curve. It is followed by its arc length, not by the parameter, so the place where a branch turns back is an ordinary point. This is what a
triggered oscillation needs: between the two turning points a system has a quiet state and a large oscillation at the same setting.

:func:`trace_curve` and :func:`eigenvalues` were carried over from Uncertis, a package of the same author, and shortened for this library (``verification/borrowed_blocks.json``).

    Uncertis: BSD 3-Clause, Copyright (c) 2026, Probability and Statistics Library contributors. The full notice is in ``notices/UNCERTIS.txt``.

References
----------
.. [1] ALLGOWER-GEORG-2003. E. L. Allgower and K. Georg, "Introduction to Numerical Continuation Methods", SIAM, 2003 (bibliographic).
.. [2] GOLUB-VAN-LOAN-2013. G. H. Golub and C. F. Van Loan, "Matrix Computations", 4th ed., 2013, Sections 7.4 and 7.5 (bibliographic).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from math import copysign, fsum, hypot, inf, isfinite, sqrt

from .errors import ConvergenceError, DomainError
from .linalg import solve

__all__ = ["Curve", "CurveEvent", "CurvePoint", "eigenvalues", "trace_curve"]

#: Residuals and their derivatives, one row for each equation.
Problem = Callable[[Sequence[float]], tuple[Sequence[float], Sequence[Sequence[float]]]]


@dataclass(frozen=True, slots=True)
class CurvePoint:
    """Point of a curve.

    Attributes
    ----------
    point : tuple of float
    tangent : tuple of float
        Unit vector along the curve in scaled unknowns.
    arc_length : float
        In scaled unknowns, from the first point.
    jacobian : tuple of tuple of float
    """

    point: tuple[float, ...]
    tangent: tuple[float, ...]
    arc_length: float
    jacobian: tuple[tuple[float, ...], ...]


@dataclass(frozen=True, slots=True)
class CurveEvent:
    """Place where a named test function changes its sign."""

    name: str
    location: CurvePoint


@dataclass(frozen=True, slots=True)
class Curve:
    """Points in order, events in order, and why the curve ends."""

    points: tuple[CurvePoint, ...]
    events: tuple[CurveEvent, ...]
    ended: str


class _Tracer:
    def __init__(self, problem: Problem, scale: Sequence[float], tolerance: float) -> None:
        self.problem, self.scale, self.tolerance = problem, list(scale), tolerance

    def evaluate(self, v: Sequence[float]) -> tuple[list[float], list[list[float]]]:
        residual, jacobian = self.problem([a * s for a, s in zip(v, self.scale, strict=True)])
        rows = [[a * s for a, s in zip(row, self.scale, strict=True)] for row in jacobian]
        if len(residual) != len(v) - 1 or any(len(row) != len(v) for row in rows):
            raise DomainError("A curve needs one equation less than unknowns.", field="problem")
        if not all(isfinite(value) for value in residual):
            raise ConvergenceError("The equations of the curve are not finite.")
        return list(residual), rows

    def tangent(self, rows: Sequence[Sequence[float]], toward: Sequence[float]) -> list[float]:
        found = solve([*rows, list(toward)], [0.0] * len(rows) + [1.0], scaled=True)
        size = sqrt(fsum(a * a for a in found))
        return [a / size for a in found]

    def at(self, guess: Sequence[float], normal: Sequence[float], arc: float) -> tuple[CurvePoint, int]:
        """Point of the curve in the plane through the guess, by Newton's method, with the number of its steps."""
        v, before = list(guess), inf
        for count in range(1, 13):
            residual, rows = self.evaluate(v)
            gap = fsum(n * (a - b) for n, a, b in zip(normal, v, guess, strict=True))
            move = solve([*rows, list(normal)], [*residual, gap], scaled=True)
            v = [a - d for a, d in zip(v, move, strict=True)]
            size = max(abs(d) for d in move)
            if size <= self.tolerance * max(1.0, max(abs(a) for a in v)):
                rows = self.evaluate(v)[1]
                return CurvePoint(tuple(a * s for a, s in zip(v, self.scale, strict=True)), tuple(self.tangent(rows, normal)), arc,
                                  tuple(tuple(a / s for a, s in zip(row, self.scale, strict=True)) for row in rows)), count
            if size > 2.0 * before and count > 2:
                break
            before = size
        raise ConvergenceError("The correction towards the curve did not converge.")


def trace_curve(problem: Problem, start: Sequence[float], *, direction: Sequence[float] | None = None, step: float = 0.05, max_step: float = 0.5, min_step: float = 1e-8,
                max_points: int = 200, tests: Mapping[str, Callable[[CurvePoint], float]] | None = None, stop: Callable[[CurvePoint], bool] | None = None,
                scale: Sequence[float] | None = None, tolerance: float = 1e-11) -> Curve:
    """Follow the curve ``F(u) = 0`` from a point near it [1]_.

    Parameters
    ----------
    problem : callable
        Residuals and the matrix of their derivatives.
    start : sequence of float
        Approximate first point.
    direction : sequence of float, optional
        The curve is followed to the side with a positive product with this vector; by default towards larger values of the last unknown.
    step, max_step, min_step : float
        First, largest and smallest step of the arc length, in scaled unknowns.
    max_points : int, default 200
    tests : mapping of str to callable, optional
        Functions of a point whose changes of sign are located.
    stop : callable, optional
        The curve ends at the first point for which it is true.
    scale : sequence of float, optional
        Typical size of each unknown.
    tolerance : float, default 1e-11
        Size of the last step of Newton's method.

    Raises
    ------
    ConvergenceError
        If no point of the curve is found near the start.

    References
    ----------
    .. [1] ALLGOWER-GEORG-2003.
    """
    widths = [1.0] * len(start) if scale is None else list(scale)
    if len(widths) != len(start) or not all(0.0 < width < inf for width in widths) or not 0.0 < min_step <= step <= max_step or max_points < 1:
        raise DomainError("The scales must be positive, one for each unknown, and the steps in order.", field="scale")
    tracer = _Tracer(problem, widths, tolerance)
    toward = [0.0] * (len(start) - 1) + [1.0] if direction is None else [a / s for a, s in zip(direction, widths, strict=True)]
    size = sqrt(fsum(a * a for a in toward))
    if not 0.0 < size < inf:
        raise DomainError("The direction must be finite and not zero.", field="direction")
    toward = [a / size for a in toward]
    first = [a / s for a, s in zip(start, widths, strict=True)]
    current, _ = tracer.at(first, tracer.tangent(tracer.evaluate(first)[1], toward), 0.0)
    checks = dict(tests or {})
    points, events, values = [current], [], {name: check(current) for name, check in checks.items()}
    h, ended = step, "the largest number of points was reached"
    while len(points) < max_points:
        base = [a / s for a, s in zip(current.point, widths, strict=True)]
        try:
            fresh, count = tracer.at([a + h * b for a, b in zip(base, current.tangent, strict=True)], current.tangent, current.arc_length + h)
            if h > 1e3 * min_step and fsum(a * b for a, b in zip(current.tangent, fresh.tangent, strict=True)) < 0.8:
                raise ConvergenceError("The curve turns too fast for the step.")
        except (ConvergenceError, DomainError):
            h *= 0.5
            if h < min_step:
                ended = "the step became too small"
                break
            continue
        new = {name: check(fresh) for name, check in checks.items()}
        for name, check in checks.items():
            if values[name] * new[name] < 0.0:
                events.append(CurveEvent(name, _located(check, tracer, current, base, h, values[name], new[name])))
        points.append(fresh)
        current, values = fresh, new
        if stop is not None and stop(fresh):
            ended = "the stopping condition was met"
            break
        if count <= 3:
            h = min(1.4 * h, max_step)
        elif count >= 6:
            h *= 0.6
    return Curve(tuple(points), tuple(events), ended)


def _located(check: Callable[[CurvePoint], float], tracer: _Tracer, near: CurvePoint, base: Sequence[float], h: float, low: float, high: float) -> CurvePoint:
    """Zero of a test function between a point and the next one: secant steps kept inside the interval."""
    left, right, best, side = 0.0, h, near, 0
    for _ in range(60):
        place = (left * high - right * low) / (high - low)
        if not left < place < right:
            place = 0.5 * (left + right)
        best, _ = tracer.at([a + place * b for a, b in zip(base, near.tangent, strict=True)], near.tangent, near.arc_length + place)
        value = check(best)
        if value == 0.0 or right - left < 1e-12 * h:
            break
        if (value > 0.0) == (high > 0.0):
            right, high, low, side = place, value, (0.5 * low if side == 1 else low), 1
        else:
            left, low, high, side = place, value, (0.5 * high if side == -1 else high), -1
    return best


# Eigenvalues ------------------------------------------------------------------------------------------------------------------------


def _hessenberg(a: list[list[float]]) -> list[list[float]]:
    """Upper Hessenberg form by reflections [2]_."""
    n = len(a)
    for k in range(n - 2):
        x = [a[i][k] for i in range(k + 1, n)]
        length = hypot(*x)
        if length == 0.0:
            continue
        x[0] += copysign(length, x[0])
        size = hypot(*x)
        v = [value / size for value in x]
        for j in range(n):
            s = 2.0 * fsum(v[i] * a[k + 1 + i][j] for i in range(len(v)))
            for i, vi in enumerate(v):
                a[k + 1 + i][j] -= vi * s
        for row in a:
            s = 2.0 * fsum(row[k + 1 + j] * v[j] for j in range(len(v)))
            for j, vj in enumerate(v):
                row[k + 1 + j] -= vj * s
        for i in range(k + 2, n):
            a[i][k] = 0.0
    return a


def _pair(a: float, b: float, c: float, d: float) -> tuple[complex, complex]:
    """Eigenvalues of ``[[a, b], [c, d]]``."""
    half, product = 0.5 * (a - d), b * c
    level = half * half + product
    if level < 0.0:
        return complex(d + half, sqrt(-level)), complex(d + half, -sqrt(-level))
    far = half + copysign(sqrt(level), half)
    return complex(d + far), complex(d - product / far if far else d)


def eigenvalues(matrix: Sequence[Sequence[float]]) -> list[complex]:
    """Eigenvalues of a real square matrix: real numbers and exact conjugate pairs [2]_.

    Raises
    ------
    DomainError
        If the matrix is not square and finite.
    ConvergenceError
        If the iteration does not separate an eigenvalue.

    References
    ----------
    .. [2] GOLUB-VAN-LOAN-2013, Section 7.5: double steps with implicit shifts.
    """
    rows = [[float(value) for value in row] for row in matrix]
    if not rows or any(len(row) != len(rows) or not all(isfinite(value) for value in row) for row in rows):
        raise DomainError("Eigenvalues need a finite square matrix.", field="matrix")
    h = _hessenberg(rows)
    values, norm, high, sweeps = [0j] * len(h), max(abs(value) for row in h for value in row) or 1.0, len(h) - 1, 0
    while high >= 0:
        low = high
        while low > 0:
            if abs(h[low][low - 1]) <= 2.3e-16 * (abs(h[low - 1][low - 1]) + abs(h[low][low]) or norm):
                h[low][low - 1] = 0.0
                break
            low -= 1
        if low == high:
            values[high] = complex(h[high][high])
        elif low == high - 1:
            values[low], values[high] = _pair(h[low][low], h[low][high], h[high][low], h[high][high])
        else:
            sweeps += 1
            if sweeps > 200:
                raise ConvergenceError("The iteration for an eigenvalue did not converge.")
            y, x, w = h[high - 1][high - 1], h[high][high], h[high][high - 1] * h[high - 1][high]
            if sweeps % 10 == 0:
                # Shifts that belong to no block break a cycle.
                size = abs(h[high][high - 1]) + abs(h[high - 1][high - 2])
                x = y = x + 0.75 * size
                w = -0.4375 * size * size
            _double_step(h, low, high, x, y, w)
            continue
        high, sweeps = low - 1, 0
    return values


def _double_step(h: list[list[float]], low: int, high: int, x: float, y: float, w: float) -> None:
    """One step with two shifts in the active block; a pair of conjugate shifts keeps the arithmetic real."""
    trace, product = x + y, x * y - w
    column = [h[low][low] * (h[low][low] - trace) + product + h[low][low + 1] * h[low + 1][low],
              h[low + 1][low] * (h[low][low] + h[low + 1][low + 1] - trace), h[low + 1][low] * h[low + 2][low + 1]]
    for k in range(low, high):
        size = min(3, high - k + 1)
        if k > low:
            column = [h[k + i][k - 1] for i in range(size)]
        length = hypot(*column[:size])
        if length == 0.0:
            continue
        v = list(column[:size])
        v[0] += copysign(length, v[0])
        norm = hypot(*v)
        v = [value / norm for value in v]
        for j in range(max(low, k - 1), high + 1):
            s = 2.0 * fsum(v[i] * h[k + i][j] for i in range(size))
            for i in range(size):
                h[k + i][j] -= v[i] * s
        for i in range(low, min(k + 3, high) + 1):
            s = 2.0 * fsum(h[i][k + j] * v[j] for j in range(size))
            for j in range(size):
                h[i][k + j] -= v[j] * s
        if k > low:
            for i in range(1, size):
                h[k + i][k - 1] = 0.0
