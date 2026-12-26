"""Curves through turning points and eigenvalues, against exact cases and numpy."""

from __future__ import annotations

import cmath
import math
import random

import pytest

from rocket_propulsion.core.continuation import eigenvalues, trace_curve
from rocket_propulsion.core.errors import ConvergenceError, DomainError


def test_circle_closes() -> None:
    curve = trace_curve(lambda u: ([u[0] ** 2 + u[1] ** 2 - 4.0], [[2.0 * u[0], 2.0 * u[1]]]), [2.0, 0.0], max_step=0.2, max_points=90,
                        tests={"turn": lambda point: point.tangent[1], "axis": lambda point: point.point[1]})
    assert all(math.isclose(math.hypot(*point.point), 2.0, rel_tol=1e-10) for point in curve.points)
    turns = [event.location.point for event in curve.events if event.name == "turn"]
    assert math.isclose(turns[0][1], 2.0, rel_tol=1e-9) and abs(turns[0][0]) < 1e-5 and math.isclose(turns[1][1], -2.0, rel_tol=1e-9)
    crossing = next(event.location.point for event in curve.events if event.name == "axis")
    assert math.isclose(crossing[0], -2.0, rel_tol=1e-9)


def test_folds_of_a_cubic() -> None:
    """``p = x^3 - 3 x`` turns back at ``x = -1`` and ``x = 1``, where ``p`` is 2 and -2."""
    curve = trace_curve(lambda u: ([u[0] ** 3 - 3.0 * u[0] - u[1]], [[3.0 * u[0] ** 2 - 3.0, -1.0]]), [-3.0, -18.0], scale=[1.0, 5.0],
                        tests={"fold": lambda point: point.tangent[-1]}, stop=lambda point: point.point[1] > 10.0)
    folds = [event.location.point for event in curve.events]
    assert len(folds) == 2 and curve.ended == "the stopping condition was met"
    assert math.isclose(folds[0][1], 2.0, rel_tol=1e-10) and math.isclose(folds[1][1], -2.0, rel_tol=1e-10)
    assert math.isclose(folds[0][0], -1.0, rel_tol=1e-6)


def test_a_start_on_the_curve_is_the_first_point_in_any_scale() -> None:
    for scale in (None, [1.0, 1.0], [40.0, 0.02]):
        curve = trace_curve(lambda u: ([u[0] * u[1] - 2.0], [[u[1], u[0]]]), [4.0, 0.5], scale=scale, max_points=3)
        assert curve.points[0].point == pytest.approx((4.0, 0.5), rel=1e-12)
        assert all(math.isclose(point.point[0] * point.point[1], 2.0, rel_tol=1e-10) for point in curve.points)


def test_end_of_a_curve_is_named() -> None:
    """``sqrt(1 - p) = x`` has no real points beyond ``p = 1``: the slope of the equation grows without limit there."""
    def problem(u):  # type: ignore[no-untyped-def]
        if u[1] >= 1.0:
            raise DomainError("beyond the end")
        return [u[0] - math.sqrt(1.0 - u[1])], [[1.0, 0.5 / math.sqrt(1.0 - u[1])]]

    curve = trace_curve(problem, [1.0, 0.0], max_points=400)
    assert curve.points[-1].point[1] > 0.99


def test_what_a_curve_refuses() -> None:
    def good(u):  # type: ignore[no-untyped-def]
        return [u[0] - u[1]], [[1.0, -1.0]]

    for wrong in ({"scale": [1.0]}, {"scale": [1.0, 0.0]}, {"direction": [0.0, 0.0]}, {"step": 1.0}, {"max_points": 0}):
        with pytest.raises(DomainError):
            trace_curve(good, [0.0, 0.0], **wrong)  # type: ignore[arg-type]
    with pytest.raises(DomainError):
        trace_curve(lambda u: ([0.0, 0.0], [[1.0, 0.0], [0.0, 1.0]]), [0.0, 0.0])
    with pytest.raises(ConvergenceError):
        trace_curve(lambda u: ([math.inf], [[1.0, 1.0]]), [0.0, 0.0])
    with pytest.raises(ConvergenceError):
        trace_curve(lambda u: ([u[0] ** 2 + 1.0], [[2.0 * u[0], 1e-9]]), [0.3, 0.0])


def test_eigenvalues_in_closed_form() -> None:
    assert eigenvalues([[3.0]]) == [3.0]
    assert sorted(value.real for value in eigenvalues([[2.0, 1.0], [1.0, 2.0]])) == pytest.approx([1.0, 3.0], rel=1e-15)
    pair = eigenvalues([[0.0, -4.0], [1.0, 0.0]])
    assert pair[0] == pair[1].conjugate() and math.isclose(abs(pair[0].imag), 2.0)
    # A cyclic shift of n places has the n-th roots of one.
    n = 7
    shift = [[1.0 if j == (i + 1) % n else 0.0 for j in range(n)] for i in range(n)]
    found = sorted(eigenvalues(shift), key=cmath.phase)
    expected = sorted((cmath.exp(2j * math.pi * k / n) for k in range(n)), key=cmath.phase)
    assert all(abs(a - b) < 1e-13 for a, b in zip(found, expected, strict=True))
    assert eigenvalues([[0.0, 0.0], [0.0, 0.0]]) == [0.0, 0.0]
    for wrong in ([], [[1.0, 2.0]], [[math.nan]]):
        with pytest.raises(DomainError):
            eigenvalues(wrong)


def test_eigenvalues_against_numpy() -> None:
    numpy = pytest.importorskip("numpy")
    draw = random.Random(4)
    for _ in range(80):
        n = draw.randint(1, 14)
        matrix = [[draw.gauss(0.0, 1.0) * 10.0 ** draw.uniform(-3.0, 3.0) for _ in range(n)] for _ in range(n)]
        found, expected = sorted(eigenvalues(matrix), key=lambda z: (z.real, z.imag)), sorted(map(complex, numpy.linalg.eigvals(numpy.array(matrix))), key=lambda z: (z.real, z.imag))
        size = max(abs(value) for value in expected)
        rest = list(expected)
        for value in found:
            nearest = min(rest, key=lambda other: abs(other - value))
            assert abs(nearest - value) <= 1e-9 * size
            rest.remove(nearest)
