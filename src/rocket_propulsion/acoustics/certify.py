"""Proof that a window of the complex plane holds exactly the listed chamber modes.

:func:`.chamber_modes.chamber_modes` counts the modes before it locates them. It does so with
floating-point numbers and with samples of a function, which proves nothing. This module repeats the
count in ball arithmetic, where every number carries a bound of its error [1]_. Cauchy's formula
bounds the function between the points at which it is evaluated.

*Count.* The edge of the window is cut into pieces. On each piece the dispersion function ``D`` is a polynomial
through its values at ``N`` Chebyshev points. The rest is below ``4 M rho^(1 - N)/(rho - 1)``, where ``M`` bounds ``|D|`` on an
ellipse around the piece whose half-axes add up to ``rho`` times its half-length. The polynomial is followed in steps on
which it, with the rest, keeps clear of zero; so its turns are known, and their sum is the number of zeros. The use of the
argument principle with enclosures follows [2]_.

*Bound.* ``M`` comes from the equations of the chamber. A product of the norms of all steps between the face and the
throat forgets how the steps follow one another and was up to a million times too large. The state behind step ``j`` is
therefore written as ``Y_j u_j``, where the columns of ``Y_j`` are two solutions at the centre of the ellipse, the first of
them the one that is wanted. At the centre ``u`` is then ``(1, 0)`` behind every step. Elsewhere a step with the
matrix ``T_j(s)`` adds ``Y_j^-1 (T_j(s) - T_j) Y_(j-1) u_(j-1)`` to it, which is bounded element by element (:class:`_Discs`).

*Place.* On a disc around a mode ``D`` is a power series whose coefficients come from values on a circle.
``|a_1| r > |a_0| + |a_2| r^2 + ...`` then proves by Rouché's theorem that the disc holds exactly one zero.

The statement is about the equations that the library solves, with the nozzle in the discrete form in
which it is marched. The certificate says by how much the answer of the nozzle would have to be wrong to
change the count. Absorbers are not covered, and neither is a response given as a plain function: neither
has a version in ball arithmetic here.

The package ``python-flint`` is needed.

References
----------
.. [1] ARB-JOHANSSON-2017. F. Johansson, IEEE Trans. Computers 66(8), 1281-1292, 2017.
.. [2] JOHNSON-TUCKER-2009. T. Johnson and W. Tucker, J. Computational and Applied Mathematics
       228, 418-423, 2009, Sects. 2-3.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import import_module
from itertools import zip_longest
from math import ceil, exp, fsum, hypot, inf, isfinite, log, pi, sqrt
from operator import mul
from typing import Any

from rocket_propulsion.core.errors import ConvergenceError, DomainError, FeatureUnavailableError
from rocket_propulsion.core.validation import numeric_range_guard
from rocket_propulsion.thermochemistry.combustion_instability import transverse_eigenvalue

from ._checks import counting, positive
from .chamber_modes import AcousticChamber, ChamberMode, _Drive, _Family, chamber_modes
from .combustion_response import (
    CombinedResponse,
    CombustionResponse,
    FixedFlameTemperature,
    SensitiveTimeLag,
)
from .contour_roots import Rectangle
from .nozzle_admittance import _C as _INVERSE
from .nozzle_admittance import _G as _ROW_SUMS
from .nozzle_admittance import USUAL_REACH
from .transfer_function import TransferFunctionResponse

__all__ = ["CertifiedCount", "ModeCertificate", "ModeEnclosure", "certified_count", "certify_modes", "enclose_zero"]

#: Bits of the numbers; the function of a chamber is then known to about 1e-20 of its size. More are used for an order that dies
#: out along the chamber.
PRECISION_BITS = 80
#: Values on a piece of the edge, and what a polynomial may leave out, as a share of the function in the middle.
_NODES, _LEFT_OUT = 15, 0.05
#: Values on a circle around a zero, and the larger radii that are tried for the bound.
_SAMPLES, _REACH = 12, (16.0, 8.0, 4.0)

#: A number of ``python-flint``; the package has no type hints.
Ball = Any
#: Function in ball arithmetic: ``D(s)``, and a ball that bounds the parts whose difference it is. It may have a method
#: ``bounds(centre)`` that gives, for a radius, better bounds of the two on a disc than its own balls do, and a number of
#: ``bits`` that it needs.
BallFunction = Callable[[Ball], tuple[Ball, Ball]]
#: For the radius of a disc the upper bounds of the size of the function and of its parts, None if there are none.
_Bounds = Callable[[float], tuple[float, float] | None]


@dataclass(frozen=True, slots=True)
class CertifiedCount:
    """Proven number of zeros of an analytic function in a rectangle.

    Attributes
    ----------
    window : Rectangle
    zeros : int
        Counted with their multiplicity.
    pieces : int
        Pieces into which the edge was cut.
    evaluations : int
        Values of the function, each a ball.
    margin : float
        Smallest value of ``|D|`` on the edge over the bound of its parts that the function returns.
    """

    window: Rectangle
    zeros: int
    pieces: int
    evaluations: int
    margin: float


@dataclass(frozen=True, slots=True)
class ModeEnclosure:
    """A mode, and the radius of a disc around it that holds no other and at least this one.

    Attributes
    ----------
    mode : ChamberMode
    radius_s : float
        In 1/s. ``growth_rate_s`` and ``2 pi frequency_hz`` are within it of the exact values.
    """

    mode: ChamberMode
    radius_s: float


@dataclass(frozen=True, slots=True)
class ModeCertificate:
    """Proof that a window holds exactly the listed modes of one tangential order.

    Attributes
    ----------
    tangential_order : int
    window : Rectangle
        In 1/s. Growth rates and angular frequencies that were searched. An edge may lie up to a tenth
        outside the requested window, so that it keeps clear of the modes.
    modes : tuple of ModeEnclosure
        Every mode in the window, ordered by frequency.
    counts : tuple of CertifiedCount
        One for each radial order that can propagate in the window.
    nozzle_margin : float
        Relative error of the potential and of the velocity at the nozzle entrance that could change
        the count. Infinite for a closed chamber.
    """

    tangential_order: int
    window: Rectangle
    modes: tuple[ModeEnclosure, ...]
    counts: tuple[CertifiedCount, ...]
    nozzle_margin: float


def _flint() -> Any:
    try:
        return import_module("flint")
    except ImportError as error:
        raise FeatureUnavailableError(
            "A certificate needs ball arithmetic: install python-flint, or rocket-propulsion-lab[certificates].",
            details={"package": "python-flint"}) from error


@contextmanager
def _precision(flint: Any, bits: int = PRECISION_BITS) -> Iterator[None]:
    """Work with so many bits and leave the setting of the caller as it was."""
    before = flint.ctx.prec
    flint.ctx.prec = bits
    try:
        yield
    finally:
        flint.ctx.prec = before


# Enclosures of any analytic function.

class _Enclosure:
    """Function with its count of evaluations, and what a polynomial may leave out of it, as a share of the function in the middle."""

    def __init__(self, function: BallFunction, flint: Any, maximum_evaluations: int, left_out: float = _LEFT_OUT) -> None:
        self.function, self.flint, self.budget, self.evaluations, self.left_out = function, flint, maximum_evaluations, 0, left_out
        self.zero, self.one = flint.acb(0), flint.arb(1)
        #: Chebyshev points of the first kind, and roots of unity: the points on a circle and what gives the coefficients.
        self.nodes = [(flint.arb(2 * k + 1) / (2 * _NODES)).cos_pi() for k in range(_NODES)]
        self.powers = self.power_basis()
        self.roots = [flint.acb(flint.arb(2 * k) / _SAMPLES).exp_pi_i() for k in range(_SAMPLES)]

    def power_basis(self) -> list[list[Ball]]:
        """Rows that give the coefficient of ``x^m`` from the values at the nodes.

        ``c_k = (2/N) sum_j D(x_j) T_k(x_j)``, half of it for ``k = 0``, and ``T_(k+1) = 2 x T_k - T_(k-1)``.
        """
        arb = self.flint.arb
        chebyshev = [[1], [0, 1]]
        for k in range(2, _NODES):
            doubled, before = [0, *(2 * c for c in chebyshev[-1])], [*chebyshev[-2], 0, 0]
            chebyshev.append([a - b for a, b in zip(doubled, before, strict=True)])
        rows = [[arb(0)] * _NODES for _ in range(_NODES)]
        for k, integers in enumerate(chebyshev):
            for j in range(_NODES):
                weight = (arb(k * (2 * j + 1)) / (2 * _NODES)).cos_pi() * (1 if k == 0 else 2) / _NODES
                for m, integer in enumerate(integers):
                    if integer:
                        rows[m][j] += integer * weight
        return rows

    def __call__(self, s: Ball) -> tuple[Ball, Ball]:
        self.evaluations += 1
        if self.evaluations > self.budget:
            raise ConvergenceError(f"No certificate after {self.budget} evaluations.", code="undecided",
                                   details={"evaluations": self.budget})
        return self.function(s)

    def bounds(self, centre: complex) -> _Bounds:
        """Upper bounds of the function and of its parts on the discs around ``centre``."""
        arb, acb = self.flint.arb, self.flint.acb
        if hasattr(self.function, "bounds"):
            found: _Bounds = self.function.bounds(centre)
        else:
            def found(radius: float) -> tuple[float, float] | None:
                value, parts = self.function(acb(arb(centre.real, radius), arb(centre.imag, radius)))
                return _above(value), _above(parts)

        def bound(radius: float) -> tuple[float, float] | None:
            self.evaluations += 1
            sizes = found(radius)
            return sizes if sizes is not None and all(map(isfinite, sizes)) else None

        return bound

    def longest(self, bounds: _Bounds, size: float, guess: float) -> tuple[float, float, float]:
        """Half of the longest piece around a centre that a polynomial can follow, and the radius and the bound of the disc that shows it.

        A larger disc has a larger bound, and a longer piece in the same disc a smaller ``rho``. The best radius is sought from
        ``guess`` in steps of a factor 1.4.
        """
        def half(radius: float) -> tuple[float, float, float]:
            found = bounds(radius)
            if found is None:
                return 0.0, radius, inf
            rho, share = 2.0, 4.0 * found[0] / (0.99 * self.left_out * size)
            for _ in range(12):  # rho^(N - 1) (rho - 1) = share
                rho = max(1.001, (share / (rho - 1.0)) ** (1.0 / (_NODES - 1)))
            return 2.0 * radius / (rho + 1.0 / rho), radius, found[0]

        best = half(guess)
        while (found := half(1.4 * best[1]))[0] > best[0]:
            best = found
        if best[1] == guess:
            while (found := half(best[1] / 1.4))[0] > best[0] or found[0] == 0.0 and found[1] > 1e-15 * guess:
                best = found
        return best

    def polynomial(self, start: complex, stop: complex, guess: float) -> tuple[tuple[Ball, Ball, float] | None, float, float]:
        """Polynomial on ``-1 <= x <= 1`` for the straight piece between two points, and a bound of what it leaves out.

        With them comes a bound of the parts of the function on the piece. None if the piece is too long. The other two are
        the length that would do there, and the radius of the disc for it, from which the next search may start.

        The Chebyshev coefficients of a function below ``M`` inside the ellipse are below ``2 M rho^-k``, and the interpolation
        adds the higher ones to the lower ones: hence the factor 4.
        """
        arb, acb = self.flint.arb, self.flint.acb
        middle, half = 0.5 * (start + stop), 0.5 * (stop - start)
        centre, bounds = self(acb(middle))[0], self.bounds(middle)
        size = _above(centre)
        most, radius, bound = self.longest(bounds, size, guess) if size > 0.0 else (0.0, guess, inf)
        x = radius / abs(half)
        if most < abs(half) or not x > 1.0:
            return None, 2.0 * most, radius
        rho = (x + sqrt(x * x - 1.0)) * (1.0 - 1e-12)  # the ellipse stays inside the disc
        tail, on_piece = (4 * arb(bound) * arb(rho) ** (1 - _NODES) / (arb(rho) - 1)).upper(), bounds(abs(half))
        if on_piece is None or not tail < self.left_out * size:
            return None, 1.8 * most, radius
        values = [centre if 2 * k + 1 == _NODES else self(acb(middle) + acb(half) * node)[0] for k, node in enumerate(self.nodes)]
        polynomial = self.flint.acb_poly([sum((weight * value for weight, value in zip(row, values, strict=True)), self.zero)
                                          for row in self.powers])
        return (polynomial, tail, on_piece[1]), 2.0 * most, radius

    def turn(self, polynomial: Ball, tail: Ball) -> tuple[Ball, Ball] | None:
        """Angle by which the function turns on a piece, and a bound below its size there; None if it may vanish.

        The steps are so short that the bound is at least a quarter of the size.
        """
        arb, slope = self.flint.arb, polynomial.derivative()
        angle, least = arb(0), None
        stack = [(-1.0, 1.0)]
        around = self.flint.acb(arb(0, tail), arb(0, tail))
        while stack:
            low, high = stack.pop()
            middle, half = 0.5 * (low + high), 0.5 * (high - low)
            here = abs(polynomial(arb(middle)))
            moved = slope(arb(middle, half)).abs_upper() * half + 2 * tail
            left = (here - moved - tail).lower()
            if left > 0.25 * here:
                angle += ((polynomial(arb(high)) + around) / (polynomial(arb(low)) + around)).arg()
                least = left if least is None or left < least else least
            elif half < 1e-4:
                return None
            else:
                stack += [(low, middle), (middle, high)]
        return angle, least

    def coefficients(self, centre: complex, radius: float) -> tuple[list[Ball], Ball] | None:
        """Taylor coefficients times ``radius^k`` as balls, and a bound of the remainder on the disc.

        With values ``D_j`` on the circle the mean of ``D_j exp(-i k t_j)`` is ``a_k r^k`` plus the coefficients ``k + N, k + 2 N,
        ...``, which Cauchy's estimate bounds.
        """
        arb, middle, bounds = self.flint.arb, self.flint.acb(centre), self.bounds(centre)
        for reach in _REACH:
            found = bounds(reach * radius)
            if found is not None:
                tail = (arb(found[0]) * arb(reach) ** -_SAMPLES / (1 - 1 / arb(reach))).upper()
                values = [self(middle + radius * root)[0] for root in self.roots]
                spread = self.flint.acb(arb(0, tail), arb(0, tail))
                return [sum((value * self.roots[-j * k % _SAMPLES] for j, value in enumerate(values)), self.zero) / _SAMPLES + spread
                        for k in range(_SAMPLES)], tail
        return None


@numeric_range_guard("window")
def certified_count(function: BallFunction, window: Rectangle, *, maximum_evaluations: int = 100000) -> CertifiedCount:
    """Proven number of zeros of an analytic function in a rectangle [1]_.

    Parameters
    ----------
    function : callable
        Takes an ``acb`` of ``python-flint`` and returns two: the value, and a real ball that bounds the parts whose
        difference it is (the value itself if there is nothing to compare with). It must be analytic in and around
        the window. Roots, logarithms and powers have to be called with ``analytic=True``: the ball is then infinite on a
        branch cut, and no certificate results. A pole inside the window lowers the count by its order, as always
        with the argument principle.
    window : Rectangle
    maximum_evaluations : int, optional

    Returns
    -------
    CertifiedCount

    Raises
    ------
    ConvergenceError
        With the code ``undecided`` when the evaluations are used up, which happens for a zero on the edge or a
        function without a bound.

    References
    ----------
    .. [1] JOHNSON-TUCKER-2009. J. Computational and Applied Mathematics 228, 418-423, 2009.
    """
    budget = counting(maximum_evaluations, "maximum_evaluations", 100, 10 ** 8)
    flint = _flint()
    with _precision(flint, getattr(function, "bits", PRECISION_BITS)):
        work = _Enclosure(function, flint, budget)
        corners = window.corners
        ends: dict[complex, Ball] = {}

        def value(s: complex) -> Ball:
            if s not in ends:
                ends[s] = work(flint.acb(s))[0]
            return ends[s]

        smallest = 1e-9 * max(abs(corner) for corner in corners)
        turns, pieces, margin = flint.arb(0), 0, inf
        step = radius = max(abs(corners[1] - corners[0]), abs(corners[2] - corners[1])) / 4.0
        for start, stop in zip(corners, corners[1:] + corners[:1], strict=True):
            place, along = start, (stop - start) / abs(stop - start)
            while place != stop:
                left = abs(stop - place)
                # The last two pieces of a side share what is left of it.
                end = stop if left <= 1.0001 * step else place + min(step, max(0.5 * left, 0.5 * step)) * along
                expansion, longest, radius = work.polynomial(place, end, radius)
                found = None if expansion is None else work.turn(*expansion[:2])
                if expansion is None or found is None:
                    if abs(end - place) < smallest:
                        raise ConvergenceError("The edge of the window passes too close to a zero.", code="undecided",
                                               details={"real": place.real, "imag": place.imag})
                    step = max(min(0.9 * longest, 0.9 * abs(end - place)) if expansion is None else 0.6 * abs(end - place), 0.5 * smallest)
                    continue
                # The angle between the two ends is known to many digits; the steps give the whole turns.
                angle, least = found
                exact = (value(end) / value(place)).arg()
                whole = ((angle - exact) / (2 * flint.arb.pi())).unique_fmpz()
                if whole is None:
                    step = 0.6 * abs(end - place)
                    continue
                turns += exact + 2 * int(whole) * flint.arb.pi()
                margin = min(margin, float((least / flint.arb(expansion[2])).lower()))
                pieces += 1
                place, step = end, 0.9 * longest
        number = (turns / (2 * flint.arb.pi())).unique_fmpz()
        if number is None:  # cannot happen while every quotient is a finite ball
            raise ConvergenceError("The turns do not add up to one integer.", code="undecided")
        return CertifiedCount(window, int(number), pieces, work.evaluations, margin)


@numeric_range_guard("centre")
def enclose_zero(function: BallFunction, centre: complex, *, multiplicity: int = 1, reach: float | None = None) -> float:
    """Radius of a disc around ``centre`` that provably holds exactly ``multiplicity`` zeros.

    Parameters
    ----------
    function : callable
        As in :func:`certified_count`.
    centre : complex
        Approximate zero.
    multiplicity : int, optional
    reach : float, optional
        Radius on which the function is expanded, 1e-3 of ``|centre|`` by default. The result is smaller.

    Returns
    -------
    float

    Raises
    ------
    ConvergenceError
        With the code ``undecided`` when no disc up to ``reach`` can be proven.
    """
    order = counting(multiplicity, "multiplicity", 1, _SAMPLES - 2)
    flint = _flint()
    size = 1e-3 * abs(centre) if reach is None else positive(reach, "reach")
    with _precision(flint, getattr(function, "bits", PRECISION_BITS)):
        work = _Enclosure(function, flint, 10000)
        for _ in range(12):
            expansion = work.coefficients(centre, size)
            if expansion is not None:
                terms, tail = expansion
                leading = terms[order].abs_lower()
                share = 1e-13
                while share <= 1.0:  # |a_m| r^m against all the other terms
                    x = flint.arb(share)
                    others = sum((term.abs_upper() * x ** k for k, term in enumerate(terms) if k != order), flint.arb(0))
                    if leading * x ** order > others + tail * x ** _SAMPLES:
                        return size * share
                    share *= 2.0
            size *= 0.2
    raise ConvergenceError("No disc around the zero could be proven.", code="undecided",
                           details={"real": centre.real, "imag": centre.imag})


# The dispersion function of a chamber.

def _delays(parts: Sequence[CombustionResponse | complex]) -> list[tuple[complex, float]]:
    """Weights and lags of a response as ``sum a exp(-s t)``. A number stands for a response that is the same at every ``s``."""
    found: list[tuple[complex, float]] = []
    for part in parts:
        if isinstance(part, complex):
            found.append((part, 0.0))
        elif isinstance(part, SensitiveTimeLag):
            found += [(part.interaction_index, 0.0), (-part.interaction_index, part.time_lag_s)]
        elif isinstance(part, FixedFlameTemperature):
            found.append((-(part.gamma - 1.0) / part.gamma, 0.0))
        elif isinstance(part, TransferFunctionResponse):
            found += [(weight, k * part.lag_step_s) for k, weight in enumerate(part.weights)]
        else:
            raise DomainError("This response has no version in ball arithmetic.", field="response", code="no_ball_arithmetic",
                              details={"kind": type(part).__name__})
    return found


class _Terms:
    """A sum of terms ``c s^p R^q`` with the response ``R``: all that the plane conditions of the library are made of.

    With such a number in place of ``s`` they give their own coefficients, so that they need not be written a second time.
    """

    __slots__ = ("parts",)

    def __init__(self, parts: dict[tuple[int, int], Any]) -> None:
        self.parts = parts

    @staticmethod
    def of(item: Any) -> _Terms:
        return item if isinstance(item, _Terms) else _Terms({(0, 0): item})

    def __add__(self, other: Any) -> _Terms:
        found = dict(self.parts)
        for key, value in _Terms.of(other).parts.items():
            found[key] = found[key] + value if key in found else value
        return _Terms(found)

    __radd__ = __add__

    def __neg__(self) -> _Terms:
        return _Terms({key: -value for key, value in self.parts.items()})

    def __sub__(self, other: Any) -> _Terms:
        return self + (-_Terms.of(other))

    def __rsub__(self, other: Any) -> _Terms:
        return -self + other

    def __mul__(self, other: Any) -> _Terms:
        found = _Terms({})
        for (p, q), one in self.parts.items():
            found = found + _Terms({(p + m, q + n): one * two for (m, n), two in _Terms.of(other).parts.items()})
        return found

    __rmul__ = __mul__

    def __truediv__(self, other: float) -> _Terms:
        return _Terms({key: value / other for key, value in self.parts.items()})

    def __rtruediv__(self, other: Any) -> _Terms:
        ((p, q), one), = self.parts.items()  # one term: only s itself is ever divided by
        return _Terms({(-p, -q): other / one})


#: The functions of ``s`` in which the plane conditions are linear: powers of ``s`` and of the response.
_BASIS = ((-1, 0), (0, 0), (1, 0), (0, 1), (1, 1))


class _BallChamber:
    """Dispersion function of one transverse mode without absorbers, for a ball ``s``.

    The conditions at the face and at the planes are those of :class:`~.chamber_modes._Family` itself, which gives their
    coefficients (:class:`_Terms`). The waves between the planes and the steps of the nozzle are written
    again. Every step is a matrix of two rows, by which the state is multiplied. For a disc :class:`_Discs` gives better
    bounds than the products of balls, which forget how their factors depend on ``s``.
    """

    def __init__(self, family: _Family, eigenvalue: float, kappa: float, parts: Sequence[CombustionResponse | complex]) -> None:
        self.family, self.eigenvalue, self.kappa, self.delays, self.flint = family, eigenvalue, kappa, _delays(parts), _flint()
        #: A solution that dies out by ``exp(-k l)`` loses up to twice that many digits to the one that grows.
        self.bits = PRECISION_BITS + ceil(2.0 * kappa * family.chamber.length_m / log(2.0))
        with _precision(self.flint, self.bits):
            #: The march through the nozzle, two steps at a time, and the matrix of its entrance.
            self.march = self.nozzle_steps() if family.chamber.nozzle_flow is not None else []
            #: Coefficients for the functions of ``_BASIS``: the two elements of the state at the face, then two times four for every plane.
            self.conditions = self.linear_conditions()
            self.table = self.flint.acb_mat(self.conditions)

    # Steps.

    def even_functions(self, square: Ball, length: float) -> tuple[Ball, Ball]:
        """``cosh(q l)`` and ``sinh(q l)/q`` for a ball of ``q^2``."""
        arb, acb = self.flint.arb, self.flint.acb
        argument = square * length * length
        if abs(argument) < 1e-6:  # the series; what is left out is below 1e-50
            even, odd, power = acb(1), acb(1), acb(1)
            for k in range(1, 8):
                power = power * argument / ((2 * k - 1) * (2 * k))
                even, odd = even + power, odd + power / (2 * k + 1)
            rest = arb(0, 1e-50)
            return even + acb(rest, rest), (odd + acb(rest, rest)) * length
        root = (-square).sqrt() * acb(0, 1) if square.real < 0 else square.sqrt()
        if root.contains(acb(0)):  # the quotient has no bound, but its series has
            size = abs(argument).upper().sqrt().cosh().upper()
            whole = acb(arb(0, size), arb(0, size))
            return whole, whole * length
        odd, even = (root * length).sinh_cosh()
        return even, odd / root

    def advance(self, gas: Any, s: Ball, length: float) -> _Matrix:
        """``(phi, phi')`` after ``length``."""
        wave, beta = s / gas.speed, 1.0 - gas.mach * gas.mach
        even, odd = self.even_functions((wave * wave + beta * self.kappa * self.kappa) / (beta * beta), length)
        drift = wave * gas.mach / beta
        factor = (drift * length).exp()
        # q^2 less the square of the drift
        rest = (wave * wave + self.kappa * self.kappa) / beta
        return factor * (even - drift * odd), factor * odd, factor * rest * odd, factor * (even + drift * odd)

    def linear_conditions(self) -> list[list[Ball]]:
        """The condition at the face and those at the planes, from the arithmetic of the library."""
        acb, family = self.flint.acb, self.family
        s: Any = _Terms({(1, 0): acb(1)})
        response: Any = _Terms({(0, 1): acb(1)} if self.delays else {})
        drive = _Drive(response, (0j,) * len(family.planes))
        row = family._face_row(s, self.kappa, drive)
        items = [_Terms.of(row[1]), -_Terms.of(row[0])]
        for index in range(family.at_face, len(family.planes)):
            items += [_Terms.of(item) for part in family._plane_rows(index, s, self.kappa, drive) for item in part]
        assert all(set(item.parts) <= set(_BASIS) for item in items)
        return [[acb(item.parts.get(key, 0)) for key in _BASIS] for item in items]

    def basis(self, s: Ball) -> list[Ball]:
        """The functions of ``_BASIS``."""
        response = sum((weight * (-s * lag).exp() for weight, lag in self.delays), s * 0)
        return [1 / s, s * 0 + 1, s, response, s * response]

    def slopes(self, s: Ball) -> list[Ball]:
        """Their derivatives."""
        slope = sum((-weight * lag * (-s * lag).exp() for weight, lag in self.delays), s * 0)
        return [-1 / s / s, s * 0, s * 0 + 1, slope, self.basis(s)[3] + s * slope]

    def evaluated(self, functions: Sequence[Ball]) -> list[Ball]:
        """Elements of the conditions for values of the functions."""
        found: list[Ball] = (self.table * self.flint.acb_mat([[item] for item in functions])).entries()
        return found

    def path(self) -> Iterator[tuple[int | None, Any, float]]:
        """What lies between the injector face and the nozzle: stretches of gas (None) and planes, with the gas and the length."""
        family = self.family
        position, gas = 0.0, family.gas_at(0.0) if family.at_face else family.face_gas
        for index in range(family.at_face, len(family.planes)):
            plane = family.planes[index]
            yield None, gas, plane.position - position
            position, gas = plane.position, plane.after
            yield index - family.at_face, gas, 0.0
        yield None, gas, family.chamber.length_m - position

    def nozzle_steps(self) -> list[_Quotient]:
        """The collocation equations of the march as matrices of polynomials in ``s`` over a common denominator.

        With ``C`` the inverse Runge-Kutta matrix, ``G`` its row sums and diagonal matrices ``P, B, U, V`` of the coefficients, the
        values ``x`` of the potential and ``y`` of the mass flow at the three nodes follow from
        ``(C + s P) x + B y = G phi`` and ``(U s^2 + V k^2) x + (C + s P) y = G F``. The first gives ``y``; Cramer's rule then gives ``x`` from the
        second. Behind the step the two are ``(5 x_1 - 4 x_2 + 5 x_3)/3 - phi`` and the same for the flow.
        """
        arb, poly, flow = self.flint.arb, self.flint.arb_poly, self.family.chamber.nozzle_flow
        assert flow is not None
        three, output, nothing = range(3), [arb(weight) / 3 for weight in (5, -4, 5)], poly([0])
        steps: list[_Quotient] = []
        for station in flow._stations:
            p, b, u, v = ([arb(station[4 * k + i]) for k in three] for i in range(4))
            wave = [[poly([_INVERSE[i][j], p[i] if i == j else 0]) for j in three] for i in three]
            onward = [[item * (1 / b[i]) for item in wave[i]] for i in three]  # B^-1 (C + s P)
            matrix = [[(poly([v[i] * self.eigenvalue ** 2, 0, u[i]]) if i == j else nothing)
                       - sum((wave[i][k] * onward[k][j] for k in three), nothing) for j in three] for i in three]
            # The signs of the cofactors come from the cyclic order of rows and columns.
            adjoint = [[matrix[(j + 1) % 3][(i + 1) % 3] * matrix[(j + 2) % 3][(i + 2) % 3]
                        - matrix[(j + 1) % 3][(i + 2) % 3] * matrix[(j + 2) % 3][(i + 1) % 3] for j in three] for i in three]
            size = sum((matrix[0][k] * adjoint[k][0] for k in three), nothing)
            columns = []
            for load, flux in (([-sum((wave[i][k] * (_ROW_SUMS[k] / b[k]) for k in three), nothing) for i in three], size),
                               ([poly([row]) for row in _ROW_SUMS], nothing)):
                x = [sum((adjoint[i][k] * load[k] for k in three), nothing) for i in three]
                y = [flux * (_ROW_SUMS[i] / b[i]) - sum((onward[i][k] * x[k] for k in three), nothing) for i in three]
                columns.append([sum((item * weight for weight, item in zip(output, values, strict=True)), nothing) for values in (x, y)])
            steps.append(((columns[0][0] - size, columns[1][0], columns[0][1], columns[1][1] - size), size))
        # From the potential and the mass flow of the nozzle to (phi, phi').
        sound, mach = flow.chamber_sound_speed_m_s, flow.mach_number
        scale = mach * sound / (1.0 - mach * mach)
        steps.append(((poly([1]), nothing, poly([0, arb(scale) / sound / sound]), poly([scale])), poly([1])))
        return [(_product(after[0], before[0]), after[1] * before[1]) if after else before
                for before, after in zip_longest(steps[::2], steps[1::2])]

    def nozzle(self, s: Ball) -> tuple[Ball, Ball]:
        """``(phi, phi')`` at the nozzle entrance, from the collocation equations of the march."""
        flow = self.family.chamber.nozzle_flow
        assert flow is not None
        state, size = (s * 0 + 1, -s / flow._throat_sound_speed / flow._throat_sound_speed), s * 0 + 1
        for (a, b, c, d), denominator in self.march:
            state, size = _times((a(s), b(s), c(s), d(s)), state), size * denominator(s)
        return state[0] / size, state[1] / size

    def in_chamber(self, s: Ball) -> tuple[Ball, Ball]:
        """``(phi, phi')`` in front of the nozzle, from the conditions at the face and at the planes."""
        values = self.evaluated(self.basis(s))
        phi, slope = values[:2]
        for number, gas, length in self.path():
            if number is None:
                phi, slope = _times(self.advance(gas, s, length), (phi, slope))
            else:
                a, b, c, d, e, f, g, h = values[2 + 8 * number:10 + 8 * number]
                one, two, size = e * phi + f * slope, g * phi + h * slope, a * d - b * c
                phi, slope = (d * one - b * two) / size, (a * two - c * one) / size
        return phi, slope

    def __call__(self, s: Ball) -> tuple[Ball, Ball]:
        chamber, (phi, slope) = self.family.chamber, self.in_chamber(s)
        if chamber.nozzle_flow is None:
            return slope * chamber.length_m, abs(slope) * chamber.length_m
        phi_n, slope_n = self.nozzle(s)
        one, two = slope * phi_n, phi * slope_n
        return (one - two) * chamber.length_m, (one.abs_upper() + two.abs_upper()) * chamber.length_m

    def bounds(self, centre: complex) -> _Discs:
        """Bounds of the function and of its parts on the discs around ``centre``."""
        return _Discs(self, centre)


#: Entries of a matrix of two rows, row by row.
_Matrix = tuple[Ball, Ball, Ball, Ball]
#: The elements of a matrix as polynomials, and their common denominator.
_Quotient = tuple[_Matrix, Ball]
#: A bound has less than 1e5 operations with floating-point numbers, each exact to 2e-16 of its result.
_ROUNDING = 1.0 + 1e-9


def _product(one: _Matrix, two: _Matrix) -> _Matrix:
    return (one[0] * two[0] + one[1] * two[2], one[0] * two[1] + one[1] * two[3],
            one[2] * two[0] + one[3] * two[2], one[2] * two[1] + one[3] * two[3])


def _times(matrix: _Matrix, state: tuple[Ball, Ball]) -> tuple[Ball, Ball]:
    return matrix[0] * state[0] + matrix[1] * state[1], matrix[2] * state[0] + matrix[3] * state[1]


def _above(ball: Ball) -> float:
    """Floating-point number above the size of a ball."""
    return float(ball.abs_upper()) * (1.0 + 1e-15)


def _below(ball: Ball) -> float:
    """Floating-point number below the size of a ball."""
    return float(ball.abs_lower()) * (1.0 - 1e-15)


def _settled(q: Sequence[float], b: Sequence[float]) -> tuple[float, float] | None:
    """What ``x = Q x + b`` with ``Q, b >= 0`` gives: a bound of every ``x <= Q x + b``. None unless the powers of ``Q`` clearly die out."""
    one, two = 1.0 - q[0], 1.0 - q[3]
    rest = one * two - q[1] * q[2]
    if not min(one, two, rest) > 0.05:
        return None
    return (two * b[0] + q[1] * b[1]) / rest, (q[2] * b[0] + one * b[1]) / rest


def _across(state: tuple[Ball, Ball], weight: float) -> tuple[Ball, Ball]:
    """A state that is as different from a given one as it can be, for the wave number ``weight``."""
    return -state[1].conjugate() / weight, state[0].conjugate() * weight


def _through(steps: Sequence[Callable[[Sequence[float], float, float], tuple[float, float] | None]], shares: Sequence[float],
             u: float, v: float) -> tuple[float, float] | None:
    """Bounds of the coordinates behind a sequence of steps."""
    for step in steps:
        state = step(shares, u, v)
        if state is None:
            return None
        u, v = state
    return u, v


class _Frames:
    """Two solutions at the centre of a disc, behind each of a sequence of steps.

    The first is the one that is wanted. The second is set across it where the first is largest, and followed from there
    in both directions. Two solutions that both grow or both die out would become the same, and the coordinates
    of a state in them would lose their meaning. A wave that is trapped at the face dies out first and grows later, because a floating-point
    number does not hit the frequency exactly. Then no second solution will do, and one is taken that dies out all the way, with one that grows.

    Parameters
    ----------
    first : tuple
        ``(phi, phi')``.
    steps : sequence of matrix
    weights : sequence of float
        Wave number in front of the first step and behind every step, for the comparison of ``phi`` and ``phi'``.

    Attributes
    ----------
    start : tuple of float
        Upper bounds of the coordinates of ``first``: ``(1, 0)`` if it is one of the two solutions.
    states : list of tuple
        ``(phi_1, phi_2, phi'_1, phi'_2)`` in front of the first step and behind every step.
    sizes : list of tuple
        Upper bounds of their sizes.
    least : list of float
        Lower bounds of ``|phi_1 phi'_2 - phi_2 phi'_1|``.
    sound : bool
        Whether all sizes are finite and these bounds keep clear of zero. There are no coordinates otherwise.
    """

    __slots__ = ("least", "sizes", "sound", "start", "states")

    def __init__(self, first: tuple[Ball, Ball], steps: Sequence[_Matrix], weights: Sequence[float]) -> None:
        sizes = [a * d - b * c for a, b, c, d in steps]

        def follow(state: tuple[Ball, Ball], place: int) -> list[tuple[Ball, Ball]]:
            """The solution that has this state behind step ``place``."""
            found = [state]
            for (a, b, c, d), size in zip(reversed(steps[:place]), reversed(sizes[:place]), strict=True):
                phi, slope = found[-1]
                found.append(((d * phi - b * slope) / size, (a * slope - c * phi) / size))
            found.reverse()
            for step in steps[place:]:
                found.append(_times(step, found[-1]))
            return found

        wanted = follow(first, 0)
        # A wave that neither grows nor dies out keeps w |phi|^2 + |phi'|^2/w over the determinant of all steps so far.
        place, largest, scale = 0, 0.0, 1.0
        for number, ((phi, slope), weight) in enumerate(zip(wanted, weights, strict=True)):
            scale *= _above(sizes[number - 1]) if number else 1.0
            size = (weight * _above(phi) ** 2 + _above(slope) ** 2 / weight) / scale if scale > 0.0 else 0.0
            if size > largest:
                place, largest = number, size
        self.start = (1.0, 0.0)
        self.take(wanted, follow(_across(wanted[place], weights[place]), place))
        if not self.sound or max(a * d / least for (a, _, _, d), least in zip(self.sizes, self.least, strict=True)) > 1e4:
            growing = follow(_across(first, weights[0]), 0)
            self.take(follow(_across(growing[-1], weights[-1]), len(steps)), growing)
            (a, b, c, d), (phi, slope) = self.states[0], first
            size = a * d - b * c
            self.start = _above((d * phi - b * slope) / size), _above((a * slope - c * phi) / size)

    def take(self, one: Sequence[tuple[Ball, Ball]], two: Sequence[tuple[Ball, Ball]]) -> None:
        self.states = [(a, b, c, d) for (a, c), (b, d) in zip(one, two, strict=True)]
        self.sizes = [tuple(map(_above, state)) for state in self.states]
        self.least = [_below(a * d - b * c) for a, b, c, d in self.states]
        self.sound = all(least > 0.0 and all(map(isfinite, size)) for least, size in zip(self.least, self.sizes, strict=True))

    def into(self, number: int, one: float, two: float) -> tuple[float, float]:
        """Bounds of the coordinates of a state whose elements are below ``one`` and ``two``."""
        (a, b, c, d), least = self.sizes[number], self.least[number]
        return (d * one + b * two) / least, (c * one + a * two) / least

    def out(self, number: int, u: float, v: float) -> tuple[float, float]:
        """Bounds of the elements of a state from those of its coordinates."""
        a, b, c, d = self.sizes[number]
        return a * u + b * v, c * u + d * v


@dataclass(frozen=True, slots=True)
class _Stretch:
    """Uniform gas of one ``length``: ``|du/dz| <= G F u`` for the coordinates, with ``G`` a column and ``F`` a row.

    The equations are ``(phi, phi')' = A(s) (phi, phi')``. ``A(s) - A(centre)`` has only the second row ``(p, q)`` with
    ``|p| <= r (bend + r bend_2)`` and ``|q| <= r shift`` on a disc of radius ``r``; ``G`` and ``F`` follow from it with the largest
    sizes of the two solutions within the stretch.
    """

    length: float
    column: tuple[float, float]
    largest: tuple[float, float, float, float]
    bend: float
    bend_2: float
    shift: float

    def __call__(self, shares: Sequence[float], u: float, v: float) -> tuple[float, float] | None:
        """Bounds of the coordinates behind the stretch from those in front of it. The radius is the first of the ``shares``."""
        radius = shares[0]
        p, q = radius * (self.bend + radius * self.bend_2), radius * self.shift
        a, b, c, d = self.largest
        one, two = p * a + q * c, p * b + q * d
        x = self.length * (one * self.column[0] + two * self.column[1])
        if not x < 2.0:
            return None
        # exp(l G F) = 1 + l G F (exp(x) - 1)/x, and the series of the quotient has terms that fall by more than x/4 from the third on
        change = self.length * (1.0 + 0.5 * x + x * x / (6.0 - 1.5 * x)) * (one * u + two * v)
        return u + self.column[0] * change, v + self.column[1] * change


@dataclass(frozen=True, slots=True)
class _Crossing:
    """A combustion plane: ``du = G u - N du`` for the change of the coordinates.

    With the conditions ``B_2 x_2 = B_1 x_1`` and the matrix ``T`` of the plane at the centre, ``G = (B_2 Y_2)^-1 (B_1(s) - B_2(s) T) Y_1`` and
    ``N = (B_2 Y_2)^-1 (B_2(s) - B_2) Y_2``. Both vanish at the centre. ``T`` hardly depends on ``s``, so that most of ``G`` cancels before its size is taken.
    Every element has one part in proportion to the distance, and one of second order for each function of ``_BASIS`` that is not linear.
    """

    change: tuple[list[float], ...]
    again: tuple[list[float], ...]

    def __call__(self, shares: Sequence[float], u: float, v: float) -> tuple[float, float] | None:
        """As for a stretch. ``shares`` holds the radius, and its square times the curvature of each function that is not linear."""
        a, b, c, d = (fsum(map(mul, item, shares)) for item in self.change)
        found = _settled([fsum(map(mul, item, shares)) for item in self.again], (a * u + b * v, c * u + d * v))
        return None if found is None else (u + found[0], v + found[1])


@dataclass(frozen=True, slots=True)
class _Passage:
    """Two steps of the march through the nozzle: ``du = (P(z)/q(z)) u`` with polynomials in the distance ``z`` that vanish at the centre above the line.

    The sizes of their coefficients are divided by ``q(0)``. ``below`` belongs to ``q(z)/q(0) - 1``.
    """

    above: tuple[list[float], ...]
    below: list[float]

    def __call__(self, powers: Sequence[float], u: float, v: float) -> tuple[float, float] | None:
        """As for a stretch, for the powers of the radius from the first on."""
        a, b, c, d = (fsum(map(mul, item, powers)) for item in self.above)
        size = 1.0 - fsum(map(mul, self.below, powers))
        return (u + (a * u + b * v) / size, v + (c * u + d * v) / size) if size > 0.1 else None


class _Discs:
    """Bounds of the function of a chamber, and of its parts, on discs around one centre.

    The coordinates ``u`` of a state in the two solutions of :class:`_Frames` do not change at the centre. The bounds of
    their sizes are followed through all steps with floating-point numbers. These are sums, products and quotients of
    positive numbers, and differences from one that stay above 0.05, so rounding changes a bound by less than
    :data:`_ROUNDING` allows.
    """

    def __init__(self, chamber: _BallChamber, centre: complex) -> None:
        self.chamber, self.flint, self.s = chamber, chamber.flint, chamber.flint.acb(centre)
        self.unit = abs(centre) * (1.0 + 1e-15)
        #: Which functions of ``_BASIS`` are not linear, and the sizes of the delayed waves at the centre.
        self.bent = (0, 3, 4) if chamber.delays else (0,)
        self.delays = [(abs(weight) * _above((-self.s * lag).exp()), lag) for weight, lag in chamber.delays if lag]
        self.slopes = chamber.slopes(self.s)
        self.chamber_frames, self.chamber_steps, self.face = self.prepare_chamber()
        self.nozzle = self.prepare_nozzle() if chamber.family.chamber.nozzle_flow is not None else None
        one = self.chamber_frames.states[-1]
        frames = [self.chamber_frames]
        #: Sizes of the function for the pairs of a solution of the chamber and one of the nozzle.
        self.pairs: tuple[float, ...] = (_above(one[2]), 0.0, _above(one[3]), 0.0)
        if self.nozzle is not None:
            two = self.nozzle[0].states[-1]
            frames.append(self.nozzle[0])
            self.pairs = tuple(_above(one[2 + i] * two[k] - one[i] * two[2 + k]) for i in (0, 1) for k in (0, 1))
        self.sound = all(item.sound for item in frames)

    # The chamber.

    def prepare_chamber(self) -> tuple[_Frames, list[_Stretch | _Crossing], tuple[list[float], ...]]:
        """Solutions behind the stretches and planes, the bounds for each of them, and those for the state at the face."""
        chamber, kappa = self.chamber, self.chamber.kappa
        values = chamber.evaluated(chamber.basis(self.s))
        steps: list[tuple[int | None, Any, float]] = []
        matrices: list[_Matrix] = []
        weights: list[float] = []
        for number, gas, length in chamber.path():
            weight = self.unit / gas.speed + kappa
            if number is not None:
                a, b, c, d = values[2 + 8 * number:6 + 8 * number]
                size = a * d - b * c
                inverse = d / size, -b / size, -c / size, a / size
                matrices.append(_product(inverse, tuple(values[6 + 8 * number:10 + 8 * number])))
                steps.append((number, inverse, 0.0))
                weights.append(weight)
                continue
            # A stretch is cut so that the solutions stay close to a straight line within each part.
            wave, beta = self.unit / gas.speed, 1.0 - gas.mach * gas.mach
            parts = max(1, ceil(length * sqrt((wave * wave * (1.0 + 4.0 * gas.mach ** 2 / beta) + kappa * kappa) / beta / 0.8)))
            matrix = chamber.advance(gas, self.s, length / parts)
            matrices += [matrix] * parts
            steps += [(None, gas, length / parts)] * parts
            weights += [weight] * (parts + (not weights))
        frames = _Frames((values[0], values[1]), matrices, weights)
        if not frames.sound:
            return frames, [], ()
        slopes = chamber.evaluated(self.slopes)
        (a, b, c, d), (one, two) = frames.states[0], chamber.conditions[:2]
        size = a * d - b * c
        parts_of_face = [(slopes[0], slopes[1]), *((one[m], two[m]) for m in self.bent)]
        face = ([_above((d * phi - b * slope) / size) for phi, slope in parts_of_face],
                [_above((a * slope - c * phi) / size) for phi, slope in parts_of_face])
        return frames, [self.stretch(frames, k, gas, length) if number is None else self.crossing(frames, k, number, gas, matrices[k], slopes)
                        for k, (number, gas, length) in enumerate(steps)], face

    def stretch(self, frames: _Frames, step: int, gas: Any, length: float) -> _Stretch:
        kappa, wave, beta = self.chamber.kappa, self.unit / gas.speed, 1.0 - gas.mach * gas.mach
        # phi'' = rest phi + 2 drift phi'. A function is within l^2/8 of the largest second derivative of its chord.
        rest, drift, chord = (wave * wave + kappa * kappa) / beta, wave * gas.mach / beta, length * length / 8.0
        matrix = (chord * rest, 2.0 * chord * drift, 2.0 * chord * drift * rest, chord * (rest + 4.0 * drift * drift))
        before, after = frames.sizes[step], frames.sizes[step + 1]
        one, two = (_settled(matrix, (max(before[k], after[k]), max(before[k + 2], after[k + 2]))) for k in (0, 1))
        assert one is not None and two is not None  # the parts are short enough
        least = min(frames.least[step], frames.least[step + 1])  # it changes exponentially in between
        return _Stretch(length, (two[0] / least, one[0] / least), (one[0], two[0], one[1], two[1]),
                        2.0 * wave / gas.speed / beta, 1.0 / gas.speed ** 2 / beta, 2.0 * gas.mach / gas.speed / beta)

    def crossing(self, frames: _Frames, step: int, number: int, inverse: _Matrix, matrix: _Matrix, slopes: Sequence[Ball]) -> _Crossing:
        first, rows = 2 + 8 * number, self.chamber.conditions
        before, after = frames.states[step], frames.states[step + 1]
        a, b, c, d = after
        size = a * d - b * c
        into = _product((d / size, -b / size, -c / size, a / size), inverse)
        change, again = [], []
        for two, one in ((slopes[first:first + 4], slopes[first + 4:first + 8]),
                         *(([rows[first + i][m] for i in range(4)], [rows[first + 4 + i][m] for i in range(4)]) for m in self.bent)):
            a, b, c, d = _product(tuple(two), matrix)
            change.append([_above(item) for item in _product(_product(into, (one[0] - a, one[1] - b, one[2] - c, one[3] - d)), before)])
            again.append([_above(item) for item in _product(_product(into, tuple(two)), after)])
        return _Crossing(tuple(map(list, zip(*change, strict=True))), tuple(map(list, zip(*again, strict=True))))

    def shares(self, radius: float) -> list[float] | None:
        """The radius, and its square times the curvature of ``1/s`` and, with a response, of ``R`` and ``s R``."""
        nearest = _below(self.s)
        if not nearest - radius > 0.05 * self.unit or any(radius * lag > 500.0 for _, lag in self.delays):
            return None  # the disc comes close to zero, where the conditions have a pole, or a delay is too long for it
        bend = 0.5 * fsum(weight * lag * lag * exp(radius * lag) for weight, lag in self.delays)
        curved = (1.0 / (nearest * nearest * (nearest - radius)), bend, _above(self.slopes[3]) + (self.unit + radius) * bend)
        return [radius, *(radius * radius * item for item in curved[:len(self.bent)])]

    def along_chamber(self, radius: float) -> tuple[float, float] | None:
        """Bounds of the coordinates in front of the nozzle."""
        shares = self.shares(radius)
        if shares is None:
            return None
        u, v = (start + fsum(map(mul, item, shares)) for start, item in zip(self.chamber_frames.start, self.face, strict=True))
        return _through(self.chamber_steps, shares, u, v)

    # The nozzle.

    def prepare_nozzle(self) -> tuple[_Frames, list[_Passage]]:
        """Solutions behind the steps of the march, and the bounds for each of them.

        A step is ``T = P/q``, so ``Y_j^-1 T(s) Y_(j-1) - 1 = (Y_j^-1 P(s) Y_(j-1) - q(s))/q(s)``. In powers of the distance from the centre the
        polynomials above the line have no constant term.
        """
        flow, unit = self.chamber.family.chamber.nozzle_flow, self.unit
        assert flow is not None
        polynomial = self.flint.acb_poly
        moved = polynomial([self.s, 1])
        steps = [(tuple(polynomial(item)(moved) for item in elements), polynomial(size)(moved)) for elements, size in self.chamber.march]
        matrices: list[_Matrix] = []
        weights = [(unit / flow._throat_sound_speed + self.chamber.eigenvalue / flow.contour.throat_radius_m) / flow._throat_sound_speed]
        for elements, size in steps:
            a, b, c, d = (item[0] / size[0] for item in elements)
            matrices.append((a, b, c, d))
        for station in flow._stations[1::2]:
            p, b, u, v = station[8:12]  # h U/(c^2 beta), h U/beta, h/(c^2 beta U) and h/(U r^2)
            speed, velocity = sqrt(b / p), sqrt(p / u)
            wall = sqrt(b * (1.0 - (velocity / speed) ** 2) / v) / velocity
            weights.append((unit / speed + self.chamber.eigenvalue / wall) / velocity)
        weights = [*weights[:len(steps)], unit / flow.chamber_sound_speed_m_s + self.chamber.kappa]
        frames = _Frames((self.s * 0 + 1, -self.s / flow._throat_sound_speed / flow._throat_sound_speed), matrices, weights)
        found = []
        for number, (elements, size) in enumerate(steps if frames.sound else ()):
            (a, b, c, d), (e, f, g, h) = frames.states[number + 1], frames.states[number]
            share = 1 / ((a * d - b * c) * size[0])
            turned = _product((d * share, -b * share, -c * share, a * share), _product(elements, (e, f, g, h)))
            below = size * (1 / size[0])
            found.append(_Passage(tuple([_above(item) for item in (whole - below if k % 3 == 0 else whole).coeffs()[1:]]
                                        for k, whole in enumerate(turned)), [_above(item) for item in below.coeffs()[1:]]))
        return frames, found

    def along_nozzle(self, radius: float) -> tuple[float, float] | None:
        """Bounds of the coordinates at the entrance of the nozzle, from the throat."""
        assert self.nozzle is not None
        flow = self.chamber.family.chamber.nozzle_flow
        assert flow is not None
        frames, steps = self.nozzle
        u, v = frames.into(0, 0.0, radius / flow._throat_sound_speed ** 2)
        return _through(steps, self.powers(radius), frames.start[0] + u, frames.start[1] + v)

    def powers(self, radius: float) -> list[float]:
        """Powers of the radius, as many as a piece of the nozzle needs."""
        assert self.nozzle is not None
        return [radius ** k for k in range(1, 1 + max(len(item) for step in self.nozzle[1] for item in step.above))]

    # Both.

    def joined(self, found: tuple[float, float], other: tuple[float, float]) -> tuple[float, float]:
        """Bounds of the function and of its parts from those of the coordinates on both sides."""
        whole = fsum(size * found[k // 2] * other[k % 2] for k, size in enumerate(self.pairs))
        phi, slope = self.chamber_frames.out(-1, *found)
        parts = slope
        if self.nozzle is not None:
            entrance = self.nozzle[0].out(-1, *other)
            parts = slope * entrance[0] + phi * entrance[1]
        length = self.chamber.family.chamber.length_m * _ROUNDING
        return whole * length, parts * length

    def __call__(self, radius: float) -> tuple[float, float] | None:
        """Upper bounds of the sizes of the function and of its parts on the disc, None if there are none."""
        if not self.sound:
            return None
        try:
            found = self.along_chamber(radius)
            other = (1.0, 0.0) if self.nozzle is None else self.along_nozzle(radius)
            return None if found is None or other is None else self.joined(found, other)
        except OverflowError:  # a bound beyond the largest floating-point number
            return None


def _parts(response: CombustionResponse | None) -> tuple[CombustionResponse, ...]:
    """Parts of a response, each with a version in ball arithmetic."""
    if response is None:
        return ()
    if isinstance(response, CombinedResponse):
        return tuple(part for item in response.parts for part in _parts(item))
    if not isinstance(response, SensitiveTimeLag | FixedFlameTemperature | TransferFunctionResponse):
        raise DomainError("This response has no version in ball arithmetic.", field="response", code="no_ball_arithmetic",
                          details={"kind": type(response).__name__})
    return (response,)


def _clear_edge(edge: float, outward: float, places: Sequence[float], step: float) -> float:
    """Position from ``edge`` outward, up to ten steps away, that keeps the largest distance from the modes."""
    candidates = [edge + outward * step * k for k in range(11)]
    distances = [min((abs(candidate - place) for place in places), default=inf) for candidate in candidates]
    enough = next((k for k, distance in enumerate(distances) if distance >= step), None)
    return candidates[enough if enough is not None else distances.index(max(distances))]


def _refuse_short_waves(chamber: AcousticChamber, fastest: float, field: str) -> None:
    """Refuse an ``|s|`` at which the march through the nozzle changes its steps with the frequency."""
    if chamber.nozzle_flow is None or chamber.nozzle is None:
        return
    reach = fastest * chamber.nozzle.length_m / chamber.sound_speed_m_s
    if reach > USUAL_REACH:
        raise DomainError("Above this frequency the nozzle is integrated with a number of steps that depends on the frequency, which a "
                          "proof cannot follow.", field=field, code="nozzle_frequency_limit",
                          details={"largest_angular_frequency_s": fastest * USUAL_REACH / reach})


@numeric_range_guard("maximum_frequency_hz")
def certify_modes(chamber: AcousticChamber, *, tangential_order: int, maximum_frequency_hz: float,
                  minimum_frequency_hz: float | None = None, response: CombustionResponse | None = None,
                  damping_window: float = 0.1, maximum_evaluations: int = 20000) -> ModeCertificate:
    """Prove that :func:`~.chamber_modes.chamber_modes` returns every mode of a window [1]_.

    Parameters
    ----------
    chamber : AcousticChamber
        Without absorbers.
    tangential_order, maximum_frequency_hz, minimum_frequency_hz, damping_window
        As in :func:`~.chamber_modes.chamber_modes`.
    response : SensitiveTimeLag, FixedFlameTemperature, TransferFunctionResponse, CombinedResponse of these, or None
    maximum_evaluations : int, optional
        For each radial order.

    Returns
    -------
    ModeCertificate

    Raises
    ------
    FeatureUnavailableError
        Without ``python-flint``.
    DomainError
        With the code ``no_ball_arithmetic`` for absorbers and for other responses. With the code
        ``nozzle_frequency_limit`` for ``|s| L_nozzle/c`` above 10, where the integration through the nozzle takes
        a number of steps that depends on the frequency.
    ConvergenceError
        With the code ``undecided`` when the bounds are too wide. With the code ``count_mismatch`` when the
        proven number differs from that of the list, which would be a defect of the library.

    References
    ----------
    .. [1] ARB-JOHANSSON-2017. IEEE Trans. Computers 66(8), 1281-1292, 2017.
    """
    if not isinstance(chamber, AcousticChamber):
        raise DomainError("chamber must be an AcousticChamber.", field="chamber")
    if chamber.absorbers:
        raise DomainError("Absorbers have no version in ball arithmetic.", field="chamber", code="no_ball_arithmetic")
    parts = _parts(response)
    order, top = counting(tangential_order, "tangential_order", 0, 12), positive(maximum_frequency_hz, "maximum_frequency_hz")
    _flint()
    found = chamber_modes(chamber, tangential_order=order, maximum_frequency_hz=1.12 * top, response=response,
                          minimum_frequency_hz=None if minimum_frequency_hz is None else 0.88 * minimum_frequency_hz,
                          damping_window=min(0.5, 1.2 * damping_window))
    highest = 2.0 * pi * top
    growth, omega = [mode.growth_rate_s for mode in found], [2.0 * pi * mode.frequency_hz for mode in found]
    lowest = (2.0 * pi * minimum_frequency_hz if minimum_frequency_hz is not None
              else 0.8 * min(omega) if omega else 0.25 * highest)
    step = 0.01 * highest
    fastest = -0.0 if chamber.nozzle_flow is None else chamber.nozzle_flow.minimum_growth_rate_s
    left = _clear_edge(-damping_window * highest, -1.0, growth, step)
    if chamber.nozzle_flow is not None and left < 0.9 * fastest:
        left = 0.9 * fastest
    window = Rectangle(left, _clear_edge(damping_window * highest, 1.0, growth, step),
                       _clear_edge(lowest, -1.0, omega, 0.1 * lowest / 10.0), _clear_edge(highest, 1.0, omega, step))
    inside = [mode for mode in found if window.contains(complex(mode.growth_rate_s, 2.0 * pi * mode.frequency_hz))]
    _refuse_short_waves(chamber, hypot(max(-window.real_minimum, window.real_maximum), window.imag_maximum), "maximum_frequency_hz")
    counts, enclosures, margin = [], [], inf
    slowest = min(0.6, 0.97 * chamber.lowest_sound_speed_m_s / chamber.sound_speed_m_s)
    for index in range(1, 31):
        eigenvalue = transverse_eigenvalue(order, index)
        members = [mode for mode in inside if mode.radial_index == index]
        if not members and slowest * eigenvalue * chamber.sound_speed_m_s / chamber.radius_m >= window.imag_maximum:
            break
        family = _Family(chamber, order, (index,))
        function = _BallChamber(family, eigenvalue, eigenvalue / chamber.radius_m, parts)
        count = certified_count(function, window, maximum_evaluations=maximum_evaluations)
        if count.zeros != sum(mode.multiplicity for mode in members):
            raise ConvergenceError(
                "The proven number of modes differs from the list.", code="count_mismatch",
                details={"radial_index": index, "proven": count.zeros, "listed": sum(mode.multiplicity for mode in members)})
        counts.append(count)
        margin = min(margin, count.margin)
        enclosures += [ModeEnclosure(mode, enclose_zero(function, complex(mode.growth_rate_s, 2.0 * pi * mode.frequency_hz),
                                                        multiplicity=mode.multiplicity)) for mode in members]
    enclosures.sort(key=lambda item: item.mode.frequency_hz)
    return ModeCertificate(order, window, tuple(enclosures), tuple(counts),
                           margin if chamber.nozzle_flow is not None and isfinite(margin) else inf)
