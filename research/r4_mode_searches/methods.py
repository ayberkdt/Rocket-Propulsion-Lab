"""Three ways to search the modes of a network, with the settings that their programs start with.

``contour integral``
    Beyn's method with the matrix of the network, after ``WavesAndEigenvalues.jl`` 0.2.4 (commit 88cd39e, MIT licence):
    Gauss-Legendre points on each edge, unit vectors as the probe, no singular value dropped, zeros outside the window
    removed. Its defaults are five columns and 16 points per edge; its tutorials use ten and 64.
``start grid``
    A root finder from 50 x 50 starting points and the removal of duplicates, after ``OSCILOS_lite`` (commit 6f4b7e2,
    BSD licence): solutions are rounded down to 10 1/s and 10 rad/s and one is kept per cell, then solutions closer than
    1 1/s to the next one are dropped. The program uses ``fsolve`` of MATLAB; here it is the hybrid method of MINPACK
    with the same tolerance. ``fsolve`` reports a solution only if the sum of the squares is below the root of its
    tolerance, and MINPACK stops at other points too, so that rule is applied here.
``counted search``
    The argument principle of this library, which counts the zeros before it locates them.
"""

from __future__ import annotations

import cmath
import math
from functools import cache
from itertools import pairwise

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import root

from rocket_propulsion.acoustics.contour_roots import Rectangle, zeros_in_rectangle
from rocket_propulsion.core.errors import ConvergenceError

from .problems import Network
from .proof import PAIR, Pair

#: Unit of ``s`` in 1/s.
UNIT = 400.0


class Refused(RuntimeError):
    """The method says that it found no complete answer."""


@cache
def _gauss(points: int) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    nodes, weights = np.polynomial.legendre.leggauss(points)
    return nodes, weights


def contour_integral(network: Network, columns: int = 5, points: int = 16) -> list[complex]:
    """Eigenvalues inside the window by Beyn's method."""
    left, right, bottom, top = network.window
    corners = [complex(left, bottom), complex(right, bottom), complex(right, top), complex(left, top)]
    size = network.matrix(corners[0]).shape[0]
    depth = max(1, math.ceil(columns / size))
    probe = np.zeros((size, columns), dtype=complex)
    for k in range(min(size, columns)):
        probe[k, k] = 1.0
    moments = np.zeros((2 * depth, size, columns), dtype=complex)
    nodes, weights = _gauss(points)
    for a, b in zip(corners, corners[1:] + corners[:1], strict=True):
        for x, weight in zip(nodes, weights, strict=True):
            z = 0.5 * (b - a) * x + 0.5 * (a + b)
            answer = np.linalg.solve(network.matrix(z), probe) * weight * 0.5 * (b - a)
            for power in range(2 * depth):
                moments[power] += z ** power * answer
    zeroth = np.block([[moments[i + j] for j in range(depth)] for i in range(depth)])
    first = np.block([[moments[i + j + 1] for j in range(depth)] for i in range(depth)])
    u, sizes, vh = np.linalg.svd(zeroth, full_matrices=False)
    with np.errstate(divide="ignore", invalid="ignore"):
        reduced = u.conj().T @ first @ vh.conj().T / sizes
    if not np.isfinite(reduced).all():
        return []
    return [complex(z) for z in np.linalg.eigvals(reduced) if left < z.real < right and bottom < z.imag < top]


def start_grid(network: Network, counts: tuple[int, int] = (50, 50)) -> list[complex]:
    """Solutions from a grid of starting points, one per cell."""
    left, right, bottom, top = network.window
    solutions: dict[tuple[int, int], complex] = {}

    def equations(x: NDArray[np.float64]) -> list[float]:
        try:
            value = network(complex(x[0], x[1]) / UNIT)
        except OverflowError:
            return [1e300, 1e300]
        return [value.real, value.imag]

    for rate in np.linspace(left, right, counts[0]) * UNIT:
        for frequency in np.linspace(bottom, top, counts[1]) * UNIT:
            answer = root(equations, [rate or 1.0, frequency or 10.0], method="hybr", tol=1e-6)
            if answer.success and float(answer.fun @ answer.fun) < 1e-3:
                x, y = float(answer.x[0]), float(answer.x[1])
                if math.isfinite(x) and math.isfinite(y):
                    solutions.setdefault((math.floor(x / 10.0), math.floor(y / 10.0)), complex(x, y))
    ordered = sorted(solutions.values(), key=lambda z: (abs(z), cmath.phase(z)))  # the order that MATLAB gives complex numbers
    kept = [one for one, two in pairwise(ordered) if abs(two - one) >= 1.0] + ordered[-1:]
    return [z / UNIT for z in kept if left * UNIT <= z.real <= right * UNIT and bottom * UNIT <= z.imag <= top * UNIT]


def counted_search(network: Network) -> list[complex]:
    """Zeros by the search of the library; a multiple zero is returned as often as it counts."""
    left, right, bottom, top = network.window
    try:
        found = zeros_in_rectangle(network, Rectangle(left, right, bottom, top))
    except ConvergenceError as error:
        raise Refused(error.code) from error
    return [zero.value for zero in found for _ in range(zero.multiplicity)]


def polished(network: Network, guesses: list[complex]) -> list[complex]:
    """Guesses after a few steps of Newton's method in double precision, for the proof only."""
    result = []
    for s in guesses:
        for _ in range(30):
            pair = network(Pair(s, 1.0 + 0j), PAIR)
            if pair.slope == 0:
                break
            move = pair.value / pair.slope
            s -= move
            if abs(move) < 1e-14 * (1.0 + abs(s)):
                break
        result.append(s)
    return result
