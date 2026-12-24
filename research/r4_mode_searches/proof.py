"""Proven list of the modes of a network inside a window, in ball arithmetic.

The number of zeros is the winding number of the characteristic function around the window. An edge is cut until the
enclosure of the function over each piece leaves out the origin; the change of the argument over such a piece lies between
-pi and pi and is therefore the one that its ends give. Each zero is then enclosed in a square by the interval form of
Newton's method, which also proves that the square holds one zero only. The list is complete if there are as many squares
as the winding number says.
"""

from __future__ import annotations

import cmath
import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any

import flint

from .problems import Network


@dataclass(frozen=True, slots=True)
class Pair:
    """A value and its derivative with respect to ``s``; numbers or balls."""

    value: Any
    slope: Any

    def __add__(self, other: Any) -> Pair:
        return Pair(self.value + other.value, self.slope + other.slope) if isinstance(other, Pair) else Pair(self.value + other, self.slope)

    __radd__ = __add__

    def __neg__(self) -> Pair:
        return Pair(-self.value, -self.slope)

    def __sub__(self, other: Any) -> Pair:
        return self + (-other)

    def __rsub__(self, other: Any) -> Pair:
        return (-self) + other

    def __mul__(self, other: Any) -> Pair:
        if isinstance(other, Pair):
            return Pair(self.value * other.value, self.value * other.slope + self.slope * other.value)
        return Pair(self.value * other, self.slope * other)

    __rmul__ = __mul__


def _functions(exp: Callable[[Any], Any], cosh: Callable[[Any], Any], sinh: Callable[[Any], Any]) -> tuple[Any, Any, Any]:
    def of_exp(x: Pair) -> Pair:
        y = exp(x.value)
        return Pair(y, y * x.slope)

    def of_cosh(x: Pair) -> Pair:
        return Pair(cosh(x.value), sinh(x.value) * x.slope)

    def of_sinh(x: Pair) -> Pair:
        return Pair(sinh(x.value), cosh(x.value) * x.slope)

    return of_exp, of_cosh, of_sinh


#: Elementary functions of pairs of numbers, and of pairs of balls.
PAIR = _functions(cmath.exp, cmath.cosh, cmath.sinh)
BALLS = _functions(lambda x: x.exp(), lambda x: x.cosh(), lambda x: x.sinh())


@dataclass(frozen=True, slots=True)
class Proof:
    """Zeros inside the window, each in a square of its own, and what it took.

    Attributes
    ----------
    zeros : tuple of complex
        Midpoints of the squares.
    radius : float
        Half the width of the largest square.
    winding : int
        Proven number of zeros.
    pieces : int
        Pieces of the edges.
    """

    zeros: tuple[complex, ...]
    radius: float
    winding: int
    pieces: int


class NotProven(RuntimeError):
    """The precision or the number of pieces did not suffice."""


def _ball(low: Any, high: Any) -> Any:
    """Ball around everything between two real numbers."""
    return flint.arb(low).union(flint.arb(high))


def _evaluate(network: Network, s: Any) -> tuple[Any, Any]:
    pair = network(Pair(s, flint.acb(1)), BALLS)
    return pair.value, pair.slope


def winding(network: Network, window: Sequence[float], pieces: int = 20_000) -> tuple[int, int]:
    """Number of zeros inside a window, and the number of pieces of its edges."""
    left, right, bottom, top = window
    corners = [(left, bottom), (right, bottom), (right, top), (left, top)]
    total, used = flint.arb(0), 0
    for (x0, y0), (x1, y1) in zip(corners, corners[1:] + corners[:1], strict=True):
        parts = [(0.0, 1.0)]
        while parts:
            begin, end = parts.pop()
            used += 1
            if used > pieces:
                raise NotProven(f"more than {pieces} pieces")
            one, two = (flint.acb(flint.arb(x0) + (flint.arb(x1) - x0) * t, flint.arb(y0) + (flint.arb(y1) - y0) * t) for t in (begin, end))
            whole = flint.acb(one.real.union(two.real), one.imag.union(two.imag))
            middle = flint.acb(whole.real.mid(), whole.imag.mid())
            centre, _ = _evaluate(network, middle)
            direct, slope = _evaluate(network, whole)
            bound = centre + slope * (whole - middle)
            if direct.contains(0) and bound.contains(0):
                half = 0.5 * (begin + end)
                parts += [(half, end), (begin, half)]
                continue
            (first, _), (last, _) = _evaluate(network, one), _evaluate(network, two)
            total += (last / first).arg()
    turns = total / (2 * flint.arb.pi())
    number = turns.unique_fmpz()
    if number is None:
        raise NotProven("the winding number is not one integer")
    return int(number), used


def enclose(network: Network, guess: complex) -> tuple[Any, Any] | None:
    """Midpoint and half width of a square with exactly one zero next to ``guess``; None if Newton's method finds none."""
    s = flint.acb(guess.real, guess.imag)
    for _ in range(60):
        value, slope = _evaluate(network, s)
        if slope.contains(0):
            return None
        move = value / slope
        s = flint.acb((s - move).real.mid(), (s - move).imag.mid())
        if move.abs_upper() < 1e-24 * (1 + s.abs_upper()):
            break
    else:
        return None
    value, _ = _evaluate(network, s)
    for power in range(26, 5, -1):
        radius = flint.arb(10) ** (-power)
        square = flint.acb(s.real + flint.arb(0, radius.mid()), s.imag + flint.arb(0, radius.mid()))
        _, slope = _evaluate(network, square)
        if slope.contains(0):
            return None
        if square.contains_interior(s - value / slope):
            return s, float(radius.mid())
    return None


def prove(network: Network, guesses: Iterable[complex], bits: int = 160) -> Proof:
    """Complete list of the zeros inside the window.

    Parameters
    ----------
    network : Network
    guesses : iterable of complex
        Approximate zeros, from any method. What they miss is searched for by halving the window.
    bits : int
        Precision of the balls.

    Raises
    ------
    NotProven
        If a zero lies on an edge, or two are closer than the precision separates.
    """
    before, flint.ctx.prec = flint.ctx.prec, bits
    try:
        number, pieces = winding(network, network.window)
        found: list[tuple[Any, float]] = []

        def add(guess: complex) -> None:
            if not (math.isfinite(guess.real) and math.isfinite(guess.imag)):
                return
            square = enclose(network, guess)
            if square is None or not _inside(complex(square[0].real.mid(), square[0].imag.mid()), network.window):
                return
            if all((square[0] - other).abs_lower() > 2.9 * (square[1] + radius) for other, radius in found):
                found.append(square)

        for guess in guesses:
            add(complex(guess))
        parts = [network.window]
        for _ in range(4000):
            if len(found) >= number or not parts:
                break
            part = max(parts, key=lambda item: (item[1] - item[0]) * (item[3] - item[2]))
            parts.remove(part)
            left, right, bottom, top = part
            add(complex(0.5 * (left + right), 0.5 * (bottom + top)))
            x, y = left + 0.51 * (right - left), bottom + 0.49 * (top - bottom)
            parts += [(left, x, bottom, y), (x, right, bottom, y), (left, x, y, top), (x, right, y, top)]
        if len(found) != number:
            raise NotProven(f"{len(found)} of {number} zeros enclosed")
        zeros = sorted((complex(float(s.real.mid()), float(s.imag.mid())) for s, _ in found), key=lambda z: (z.imag, z.real))
        return Proof(tuple(zeros), max((radius for _, radius in found), default=0.0), number, pieces)
    finally:
        flint.ctx.prec = before


def _inside(z: complex, window: Sequence[float]) -> bool:
    return window[0] < z.real < window[1] and window[2] < z.imag < window[3]
