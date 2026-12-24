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

from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import import_module
from math import inf, isfinite, pi, sqrt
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
from .transfer_function import TransferFunctionResponse

__all__ = ["CertifiedCount", "ModeCertificate", "ModeEnclosure", "certified_count", "certify_modes", "enclose_zero"]

#: Bits of the numbers; the function of a chamber is then known to about 1e-20 of its size.
PRECISION_BITS = 80
#: Values on a piece of the edge, and the ellipses that are tried for the bound.
_NODES, _ELLIPSES = 15, (2.2, 3.0, 4.5)
#: Values on a circle around a zero, and the larger radii that are tried for the bound.
_SAMPLES, _REACH = 12, (16.0, 8.0, 4.0)

#: A number of ``python-flint``; the package has no type hints.
Ball = Any
#: Function in ball arithmetic: ``D(s)``, and a ball that bounds the parts whose difference it is. It may have a method
#: ``bounds(centre)`` that gives, for a radius, a better bound of these parts on a disc than its own balls do.
BallFunction = Callable[[Ball], tuple[Ball, Ball]]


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
def _precision(flint: Any) -> Iterator[None]:
    """Work with :data:`PRECISION_BITS` and leave the setting of the caller as it was."""
    before = flint.ctx.prec
    flint.ctx.prec = PRECISION_BITS
    try:
        yield
    finally:
        flint.ctx.prec = before


# Enclosures of any analytic function.

class _Enclosure:
    """Function with its count of evaluations."""

    def __init__(self, function: BallFunction, flint: Any, maximum_evaluations: int) -> None:
        self.function, self.flint, self.budget, self.evaluations = function, flint, maximum_evaluations, 0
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

    def bounds(self, centre: complex) -> Callable[[float], Ball | None]:
        """For a radius the upper bound of the parts of the function on the disc, None if there is none."""
        arb, acb = self.flint.arb, self.flint.acb
        if hasattr(self.function, "bounds"):
            found = self.function.bounds(centre)
        else:
            def found(radius: float) -> Ball:
                return self.function(acb(arb(centre.real, radius), arb(centre.imag, radius)))[1].abs_upper()

        def bound(radius: float) -> Ball | None:
            self.evaluations += 1
            value = found(radius)
            return value if value is not None and value.is_finite() else None

        return bound

    def polynomial(self, start: complex, stop: complex) -> tuple[Ball, Ball, Ball, bool] | None:
        """Polynomial on ``-1 <= x <= 1`` for the straight piece between two points, and a bound of what it leaves out.

        Also a bound of the parts of the function on the piece, and whether a longer piece may do.

        The Chebyshev coefficients of a function below ``M`` inside the ellipse are below ``2 M rho^-k``, and the interpolation
        adds the higher ones to the lower ones: hence the factor 4. None if that is not small against the
        function; the piece has to be shorter then.
        """
        arb = self.flint.arb
        middle, half = 0.5 * (start + stop), 0.5 * (stop - start)
        first = self(self.flint.acb(middle) + self.flint.acb(half) * self.nodes[0])[0]
        size, bounds = abs(first).upper(), self.bounds(middle)
        for rho in _ELLIPSES:
            bound = bounds(0.5 * (rho + 1.0 / rho) * abs(half) * (1.0 + 1e-12))
            if bound is None:
                return None  # a wider ellipse has none either
            tail = (4 * bound * arb(rho) ** (1 - _NODES) / (arb(rho) - 1)).upper()
            if tail * 20 < size:
                values = [first] + [self(self.flint.acb(middle) + self.flint.acb(half) * node)[0] for node in self.nodes[1:]]
                polynomial = self.flint.acb_poly([sum((weight * value for weight, value in zip(row, values, strict=True)), self.zero)
                                                  for row in self.powers])
                return polynomial, tail, bounds(abs(half)), rho == _ELLIPSES[0]
        return None

    def turn(self, polynomial: Ball, tail: Ball) -> tuple[Ball, Ball] | None:
        """Angle by which the function turns on a piece, and its smallest size there; None if it may vanish."""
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
            if left > 0:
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
            bound = bounds(reach * radius)
            if bound is not None:
                tail = (bound * arb(reach) ** -_SAMPLES / (1 - 1 / arb(reach))).upper()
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
    with _precision(flint):
        work = _Enclosure(function, flint, budget)
        corners = window.corners
        ends: dict[complex, Ball] = {}

        def value(s: complex) -> Ball:
            if s not in ends:
                ends[s] = work(flint.acb(s))[0]
            return ends[s]

        smallest = 1e-9 * max(abs(corner) for corner in corners)
        turns, pieces, margin = flint.arb(0), 0, inf
        for start, stop in zip(corners, corners[1:] + corners[:1], strict=True):
            place, length = start, abs(stop - start)
            along, step = (stop - start) / length, length / 8.0
            while place != stop:
                end = stop if abs(stop - place) <= 1.0001 * step else place + step * along
                expansion = work.polynomial(place, end)
                found = None if expansion is None else work.turn(*expansion[:2])
                if expansion is None or found is None:
                    if abs(end - place) < smallest:
                        raise ConvergenceError("The edge of the window passes too close to a zero.", code="undecided",
                                               details={"real": place.real, "imag": place.imag})
                    step = 0.75 * abs(end - place)
                    continue
                # The angle between the two ends is known to many digits; the steps give the whole turns.
                angle, least = found
                exact = (value(end) / value(place)).arg()
                whole = ((angle - exact) / (2 * flint.arb.pi())).unique_fmpz()
                if whole is None:
                    step = 0.6 * abs(end - place)
                    continue
                turns += exact + 2 * int(whole) * flint.arb.pi()
                margin = 0.0 if expansion[2] is None else min(margin, float((least / expansion[2]).lower()))
                pieces += 1
                place, step = end, 1.3 * step if expansion[3] else step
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
    with _precision(flint):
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

def _ball_response(part: CombustionResponse, s: Ball) -> Ball:
    """A response in ball arithmetic."""
    if isinstance(part, SensitiveTimeLag):
        return part.interaction_index * (1 - (-s * part.time_lag_s).exp())
    if isinstance(part, FixedFlameTemperature):
        return s * 0 - (part.gamma - 1.0) / part.gamma
    if isinstance(part, TransferFunctionResponse):
        return sum((weight * (-s * (k * part.lag_step_s)).exp() for k, weight in enumerate(part.weights)), s * 0)
    raise DomainError("This response has no version in ball arithmetic.", field="response", code="no_ball_arithmetic",
                      details={"kind": type(part).__name__})


class _BallChamber:
    """Dispersion function of one transverse mode without absorbers, for a ball ``s``.

    The conditions at the face and at the planes are the arithmetic of :class:`~.chamber_modes._Family` itself, which works
    for balls as for floating-point numbers. The waves between the planes and the steps of the nozzle are written
    again. Every step is a matrix of two rows. For a point the state is multiplied by one after the other. For a
    disc that would lose the bound, because each product forgets how its factors depend on ``s``; there the norms of
    the matrices are multiplied, in units in which a wave keeps its size.
    """

    def __init__(self, family: _Family, eigenvalue: float, kappa: float, parts: Sequence[CombustionResponse]) -> None:
        self.family, self.eigenvalue, self.kappa, self.parts, self.flint = family, eigenvalue, kappa, tuple(parts), _flint()
        self.short = self.short_equations() if family.chamber.nozzle_flow is not None else []

    # Steps.

    def even_functions(self, square: Ball, length: float) -> tuple[Ball, Ball]:
        """``cosh(q l)`` and ``sinh(q l)/q`` for a ball of ``q^2``."""
        arb, acb = self.flint.arb, self.flint.acb
        argument = square * length * length
        if abs(argument) < 0.25:  # the series; what is left out is below 1e-50
            even, odd, power = acb(1), acb(1), acb(1)
            for k in range(1, 18):
                power = power * argument / ((2 * k - 1) * (2 * k))
                even, odd = even + power, odd + power / (2 * k + 1)
            rest = arb(0, 1e-50)
            return even + acb(rest, rest), (odd + acb(rest, rest)) * length
        root = (-square).sqrt() * acb(0, 1) if square.real < 0 else square.sqrt()
        if root.contains(acb(0)):  # the quotient has no bound, but its series has
            size = abs(argument).upper().sqrt().cosh().upper()
            whole = acb(arb(0, size), arb(0, size))
            return whole, whole * length
        return (root * length).cosh(), (root * length).sinh() / root

    def advance(self, gas: Any, s: Ball, length: float) -> _Matrix:
        """``(phi, phi')`` after ``length``."""
        wave, beta = s / gas.speed, 1.0 - gas.mach * gas.mach
        even, odd = self.even_functions((wave * wave + beta * self.kappa * self.kappa) / (beta * beta), length)
        drift = wave * gas.mach / beta
        factor = (drift * length).exp()
        # q^2 less the square of the drift
        rest = (wave * wave + self.kappa * self.kappa) / beta
        return factor * (even - drift * odd), factor * odd, factor * rest * odd, factor * (even + drift * odd)

    def plane(self, index: int, s: Any) -> _Matrix:
        """Across a combustion plane, from the rows of the library. ``s`` may be a :class:`_Slope`."""
        (a, b, c, d), (e, f, g, h) = self.family._plane_rows(index, s, self.kappa, self.drive(s))
        size = a * d - b * c
        return (e * d - g * b) / size, (f * d - h * b) / size, (g * a - e * c) / size, (h * a - f * c) / size

    def path(self) -> Iterator[tuple[int | None, Any, float]]:
        """What lies between the injector face and the nozzle: stretches of gas (None) and planes, with the gas and the length."""
        family = self.family
        position, gas = 0.0, family.gas_at(0.0) if family.at_face else family.face_gas
        for index in range(family.at_face, len(family.planes)):
            plane = family.planes[index]
            yield None, gas, plane.position - position
            position, gas = plane.position, plane.after
            yield index, gas, 0.0
        yield None, gas, family.chamber.length_m - position

    def short_equations(self) -> list[tuple[Ball, ...]]:
        """The collocation equations of every step without the mass flow at the nodes, as polynomials in ``s``.

        With ``C`` the inverse Runge-Kutta matrix, ``G`` its row sums and diagonal matrices ``P, B, U, V`` of the coefficients,
        ``(C + s P) x + B y = G phi`` and ``(U s^2 + V k^2) x + (C + s P) y = G F``. The first gives ``y``.
        """
        arb, acb_mat, flow = self.flint.arb, self.flint.acb_mat, self.family.chamber.nozzle_flow
        assert flow is not None
        found = []
        for station in flow._stations:
            p, b, u, v = ([arb(station[4 * k + i]) for k in range(3)] for i in range(4))
            still = [[sum((_INVERSE[i][k] / b[k] * _INVERSE[k][j] for k in range(3)), arb(0)) for j in range(3)] for i in range(3)]
            mixed = [[_INVERSE[i][j] * (p[i] / b[i] + p[j] / b[j]) for j in range(3)] for i in range(3)]
            square = self.eigenvalue * self.eigenvalue
            found.append((
                acb_mat([[(v[i] * square if i == j else 0) - still[i][j] for j in range(3)] for i in range(3)]),
                acb_mat([[-mixed[i][j] for j in range(3)] for i in range(3)]),
                acb_mat([[u[i] - p[i] * p[i] / b[i] if i == j else arb(0) for j in range(3)] for i in range(3)]),
                acb_mat([[-sum((_INVERSE[i][k] / b[k] * _ROW_SUMS[k] for k in range(3)), arb(0)), _ROW_SUMS[i]] for i in range(3)]),
                acb_mat([[-p[i] / b[i] * _ROW_SUMS[i], 0] for i in range(3)]),
                # Rows that give the state behind the step from x, with weights (5, -4, 5)/3.
                acb_mat([[arb(w) / 3 for w in _WEIGHTS], [-sum((arb(_WEIGHTS[i]) / 3 / b[i] * _INVERSE[i][j] for i in range(3)), arb(0))
                                                         for j in range(3)]]),
                acb_mat([[0, 0, 0], [-arb(_WEIGHTS[j]) / 3 / b[j] * p[j] for j in range(3)]]),
                sum((arb(_WEIGHTS[i]) / 3 / b[i] * _ROW_SUMS[i] for i in range(3)), arb(0))))
        return found

    def nozzle(self, s: Ball) -> tuple[Ball, Ball]:
        """``(phi, phi')`` at the nozzle entrance, from the collocation equations of the march."""
        flow = self.family.chamber.nozzle_flow
        assert flow is not None
        throat, square = flow._throat_sound_speed, s * s
        phi, rate = s * 0 + 1, -s / throat / throat
        for a, b, c, right, right_s, out, out_s, direct in self.short:
            step = (out + out_s * s) * (a + b * s + c * square).solve(right + right_s * s)
            phi, rate = (step[0, 0] - 1) * phi + step[0, 1] * rate, (step[1, 0] + direct) * phi + (step[1, 1] - 1) * rate
        return _times(self.entrance(s), (phi, rate))

    def equations(self, station: Sequence[float], s: Ball) -> list[list[Ball]]:
        """Matrix of the collocation equations of one step, for the values of ``phi`` and of the mass flow at three nodes."""
        square, transverse = s * s, self.eigenvalue * self.eigenvalue
        matrix: list[list[Ball]] = [list(row) for row in _PATTERN]
        for node in range(3):
            p, b, u, v = station[4 * node:4 * node + 4]
            i, diagonal = 2 * node, _INVERSE[node][node] + p * s
            matrix[i][i] = matrix[i + 1][i + 1] = diagonal
            matrix[i][i + 1], matrix[i + 1][i] = b, u * square + v * transverse
        return matrix

    def nozzle_steps(self, centre: complex) -> tuple[list[tuple[Ball, ...]], Ball, Ball]:
        """Norms from which :meth:`nozzle_bound` follows for any radius, and the weights at the throat and the entrance.

        A step solves ``S X = G`` with ``S = S_0 + z S_1 + z^2 S_2`` at the distance ``z`` from the centre. With ``K = S_0^-1 S_1``
        and ``L = S_0^-1 S_2`` its solution is ``X_0 - z K X_0`` and a rest below ``k^2/(1 - k)`` times the size of ``X_0``, where
        ``k`` bounds ``|z K + z^2 L|``, and ``|z^2 L X_0|``. All in units in which a wave keeps its size.
        """
        arb, acb, acb_mat = self.flint.arb, self.flint.acb, self.flint.acb_mat
        flow = self.family.chamber.nozzle_flow
        assert flow is not None
        s, throat, load = acb(centre), flow._throat_sound_speed, acb_mat(_LOAD)
        unit = abs(s).upper()
        begin = old = ((unit / throat + self.eigenvalue / flow.contour.throat_radius_m) / throat).upper()
        steps = []
        for station in flow._stations:
            # The coefficients of a node are h U/(c^2 beta), h U/beta, h/(c^2 beta U) and h/(U r^2).
            p, b, u, v = station[8:12]
            speed, velocity = sqrt(b / p), sqrt(p / u)
            wall = sqrt(b * (1.0 - (velocity / speed) ** 2) / v) / velocity
            new = ((unit / speed + self.eigenvalue / wall) / velocity).upper()
            inverse = acb_mat(self.equations(station, s)).inv()
            solution = inverse * load
            first = [[0.0] * 6 for _ in range(6)]
            second = [[0.0] * 6 for _ in range(6)]
            for node in range(3):
                i = 2 * node
                first[i][i] = first[i + 1][i + 1] = station[4 * node]
                first[i + 1][i], second[i + 1][i] = 2 * station[4 * node + 2] * s, station[4 * node + 2]
            one, two = inverse * acb_mat(first), inverse * acb_mat(second)
            inner, outer, rows = (1, new) * 3, (1, old), (1, new) * 3

            def size_of(matrix: Ball, columns: Sequence[Ball], rows: Sequence[Ball] = rows) -> Ball:
                """Frobenius norm of a matrix whose rows are the values at the nodes."""
                return _root_sum((matrix[i, j].abs_upper() * columns[j] / rows[i] for i in range(6) for j in range(len(columns))), arb)

            a, b2, c, d = _after(one * solution)
            steps.append((_matrix_norm(_after(solution), old, new), _matrix_norm((a + 1, b2, c, d + 1), old, new),
                          size_of(one, inner), size_of(two, inner), size_of(two * solution, outer), size_of(solution, outer)))
            old = new
        return steps, begin, old

    def nozzle_bound(self, prepared: tuple[list[tuple[Ball, ...]], Ball, Ball], centre: complex, radius: float,
                     end: Ball) -> Ball | None:
        """Bound of the size of ``(phi, phi'/end)`` at the nozzle entrance on a disc."""
        arb, acb = self.flint.arb, self.flint.acb
        flow = self.family.chamber.nozzle_flow
        assert flow is not None
        steps, begin, last = prepared
        whole, throat = acb(arb(centre.real, radius), arb(centre.imag, radius)), flow._throat_sound_speed
        size = (1 + (abs(whole).upper() / throat / throat / begin) ** 2).upper().sqrt().upper()
        for still, slope, one, two, bend, solution in steps:
            share = (radius * (one + radius * two)).upper()
            if not share < 0.9:
                return None
            rest = radius * radius * bend + share * share / (1 - share) * solution
            size = (size * (still + radius * slope + _OUTPUT * rest)).upper()
        return (size * _matrix_norm(self.entrance(whole), last, end)).upper()

    def drive(self, s: Any) -> _Drive:
        return _Drive(sum((_ball_response(part, s) for part in self.parts), s * 0), (0j,) * len(self.family.planes))

    def start(self, s: Ball) -> tuple[Ball, Ball]:
        """State behind the injector face."""
        row = self.family._face_row(s, self.kappa, self.drive(s))
        return s * 0 + row[1], s * 0 - row[0]

    def entrance(self, s: Ball) -> _Matrix:
        """From the potential and the mass flow of the nozzle to ``(phi, phi')``."""
        flow = self.family.chamber.nozzle_flow
        assert flow is not None
        sound, mach = flow.chamber_sound_speed_m_s, flow.mach_number
        scale = mach * sound / (1.0 - mach * mach)
        return s * 0 + 1, s * 0, scale * s / sound / sound, s * 0 + scale

    # The function.

    def __call__(self, s: Ball) -> tuple[Ball, Ball]:
        chamber = self.family.chamber
        phi, slope = self.start(s)
        for index, gas, length in self.path():
            phi, slope = _times(self.advance(gas, s, length) if index is None else self.plane(index, s), (phi, slope))
        if chamber.nozzle_flow is None:
            return slope * chamber.length_m, abs(slope) * chamber.length_m
        phi_n, slope_n = self.nozzle(s)
        one, two = slope * phi_n, phi * slope_n
        return (one - two) * chamber.length_m, (one.abs_upper() + two.abs_upper()) * chamber.length_m

    def bounds(self, centre: complex) -> Callable[[float], Ball | None]:
        """For a radius the upper bound of the parts of the function on the disc around ``centre``, None if there is none.

        The size of a state is ``(|phi|^2 + |phi'/w|^2)^(1/2)``. With ``w`` near the wave number the step of a wave has the
        norm one.
        """
        chamber, arb, middle = self.family.chamber, self.flint.arb, self.flint.acb(centre)
        unit = abs(middle).upper()
        prepared = self.nozzle_steps(centre) if chamber.nozzle_flow is not None else None
        at_centre = [None if index is None else self.plane(index, middle) for index, _, _ in self.path()]

        def weight(speed: float) -> Ball:
            return (unit / speed + self.kappa).upper()

        def bound(radius: float) -> Ball | None:
            s = self.flint.acb(arb(centre.real, radius), arb(centre.imag, radius))
            away = s - middle
            old = weight((self.family.gas_at(0.0) if self.family.at_face else self.family.face_gas).speed)
            first = self.start(s)
            size = _root_sum((first[0].abs_upper(), first[1].abs_upper() / old), arb)
            for (index, gas, length), value in zip(self.path(), at_centre, strict=True):
                if index is None or value is None:
                    matrix = self.advance(gas, s, length)
                else:  # the mean value theorem: a quotient that hardly depends on s would lose its bound
                    a, b, c, d = (item + away * (slope.slope if isinstance(slope, _Slope) else 0)
                                  for item, slope in zip(value, self.plane(index, _Slope(s, s * 0 + 1)), strict=True))
                    matrix = a, b, c, d
                new = weight(gas.speed)
                size = (size * _matrix_norm(matrix, old, new)).upper()
                old = new
            if prepared is None:
                return size * old * chamber.length_m
            nozzle = self.nozzle_bound(prepared, centre, radius, old)
            return None if nozzle is None else size * nozzle * old * chamber.length_m

        return bound


class _Slope:
    """A ball for a value and one for its derivative, for the arithmetic of the plane conditions."""

    __slots__ = ("slope", "value")

    def __init__(self, value: Ball, slope: Ball) -> None:
        self.value, self.slope = value, slope

    @staticmethod
    def of(item: Any) -> _Slope:
        return item if isinstance(item, _Slope) else _Slope(item, 0)

    def __add__(self, other: Any) -> _Slope:
        two = _Slope.of(other)
        return _Slope(self.value + two.value, self.slope + two.slope)

    __radd__ = __add__

    def __neg__(self) -> _Slope:
        return _Slope(-self.value, -self.slope)

    def __sub__(self, other: Any) -> _Slope:
        return self + (-_Slope.of(other))

    def __rsub__(self, other: Any) -> _Slope:
        return -self + other

    def __mul__(self, other: Any) -> _Slope:
        two = _Slope.of(other)
        return _Slope(self.value * two.value, self.slope * two.value + self.value * two.slope)

    __rmul__ = __mul__

    def __truediv__(self, other: Any) -> _Slope:
        two = _Slope.of(other)
        value = self.value / two.value
        return _Slope(value, (self.slope - value * two.slope) / two.value)

    def __rtruediv__(self, other: Any) -> _Slope:
        return _Slope.of(other) / self

    def exp(self) -> _Slope:
        value = self.value.exp()
        return _Slope(value, value * self.slope)


#: Entries of a matrix of two rows, row by row.
_Matrix = tuple[Ball, Ball, Ball, Ball]
#: The collocation equations of one step without the entries that depend on ``s``, and their right side for two states.
_PATTERN = [[_INVERSE[i // 2][j // 2] if i % 2 == j % 2 else 0.0 for j in range(6)] for i in range(6)]
_LOAD = [[_ROW_SUMS[i // 2] if i % 2 == j else 0.0 for j in range(2)] for i in range(6)]
#: The state behind a step is these weights over 3 times the values at the nodes, less the state in front of it.
_WEIGHTS = (5, -4, 5)
#: Above the norm of the weights.
_OUTPUT = 2.7081


def _after(nodes: Ball) -> _Matrix:
    """Matrix of a step from the solution at its three nodes."""
    a, b, c, d = ((5 * (nodes[row, column] + nodes[row + 4, column]) - 4 * nodes[row + 2, column]) / 3
                  for row in range(2) for column in range(2))
    return a - 1, b, c, d - 1


def _times(matrix: _Matrix, state: tuple[Ball, Ball]) -> tuple[Ball, Ball]:
    return matrix[0] * state[0] + matrix[1] * state[1], matrix[2] * state[0] + matrix[3] * state[1]


def _root_sum(sizes: Iterable[Ball], arb: Any) -> Ball:
    return sum((size * size for size in sizes), arb(0)).upper().sqrt().upper()


def _matrix_norm(matrix: _Matrix, old: Ball, new: Ball) -> Ball:
    """Upper bound of the norm of a matrix between states with two weights: the largest eigenvalue of ``T^H T``."""
    a, b, c, d = matrix[0], matrix[1] * old, matrix[2] / new, matrix[3] * old / new
    one = abs(a) ** 2 + abs(c) ** 2
    two = abs(b) ** 2 + abs(d) ** 2
    mixed = abs(a.conjugate() * b + c.conjugate() * d)
    root = (((one - two) / 2) ** 2 + mixed ** 2).upper().sqrt()
    return ((one + two) / 2 + root).upper().sqrt().upper()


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
        With the code ``no_ball_arithmetic`` for absorbers and for other responses.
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
