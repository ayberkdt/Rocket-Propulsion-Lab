"""All zeros of an analytic function in a rectangle, with a completeness check.

A Newton iteration finds the zero its starting guess leads to and says
nothing about the ones it missed; in a stability analysis a missed zero is a
missed unstable mode. Here the number of zeros is counted first, from the
change of phase of the function around the rectangle (argument principle
[1]_), the zeros are then located from the contour moments (Delves and
Lyness [2]_) and polished by Newton's method, and the result is returned only
when the zeros found, counted with their multiplicity, equal the count.

The function must be analytic inside and on the rectangle. A pole lowers the
count, and a list with one zero too few would look complete. It also shifts the
sum of the zeros, which the same contour gives. The zeros found are therefore
held against that sum, and a function with a pole is refused, unless the pole
and the zero that it hides lie within 2 % of half the window of each other.

The phase is followed on a contour that is refined until both halves
of every sub-interval turn the function by less than 0.8 rad and the slope of
its logarithm at the midpoint predicts the change over the interval. Values
alone would not do: a function with a delay can turn by whole turns between two
points and appear not to have moved. This is a floating-point count, not an
interval-arithmetic proof.

References
----------
.. [1] NASA-SP-194-1972. NASA SP-194, 1972, Sect. 5.5.1, pp. 250-253
       (the Nyquist criterion, the same principle on the imaginary axis),
       https://ntrs.nasa.gov/citations/19720026079
.. [2] DELVES-LYNESS-1967. L. M. Delves and J. N. Lyness, "A Numerical Method
       for Locating the Zeros of an Analytic Function", Mathematics of
       Computation 21, 543-560, 1967 (bibliographic citation).
"""

from __future__ import annotations

import cmath
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import pi

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.numerics import complex_sum
from rocket_propulsion.core.validation import real

from ._checks import counting

__all__ = ["ContourZero", "Rectangle", "count_zeros", "refine_zero", "zeros_in_rectangle"]

_MAXIMUM_PHASE_STEP = 0.8
#: Largest difference between the change of the logarithm and its prediction from the midpoint slope.
_MAXIMUM_SLOPE_ERROR = 1.0
_MAXIMUM_MOMENT_ZEROS = 6
#: Largest distance between the sum of the zeros found and that of the contour, in units of half the window.
_MAXIMUM_SUM_ERROR = 0.02
#: Phase step of the contour that has the last word when they differ.
_FINE_PHASE_STEP = 0.15


@dataclass(frozen=True, slots=True)
class Rectangle:
    """Closed rectangle ``[real_minimum, real_maximum] x [imag_minimum, imag_maximum]``."""

    real_minimum: float
    real_maximum: float
    imag_minimum: float
    imag_maximum: float

    def __post_init__(self) -> None:
        for name in ("real_minimum", "real_maximum", "imag_minimum", "imag_maximum"):
            object.__setattr__(self, name, real(getattr(self, name), name))
        if self.real_minimum >= self.real_maximum or self.imag_minimum >= self.imag_maximum:
            raise DomainError("The rectangle is empty.", field="real_minimum")

    @property
    def corners(self) -> tuple[complex, complex, complex, complex]:
        """Corners in anticlockwise order."""
        return (complex(self.real_minimum, self.imag_minimum), complex(self.real_maximum, self.imag_minimum),
                complex(self.real_maximum, self.imag_maximum), complex(self.real_minimum, self.imag_maximum))

    def contains(self, z: complex, margin: float = 0.0) -> bool:
        """True when ``z`` lies in the rectangle widened by ``margin`` of each side."""
        dr = margin * (self.real_maximum - self.real_minimum)
        di = margin * (self.imag_maximum - self.imag_minimum)
        return (self.real_minimum - dr <= z.real <= self.real_maximum + dr
                and self.imag_minimum - di <= z.imag <= self.imag_maximum + di)

    def split(self, position: float) -> tuple[Rectangle, Rectangle]:
        """Two rectangles cut across the longer side at the relative ``position``."""
        width = self.real_maximum - self.real_minimum
        height = self.imag_maximum - self.imag_minimum
        if height >= width:
            cut = self.imag_minimum + position * height
            return (Rectangle(self.real_minimum, self.real_maximum, self.imag_minimum, cut),
                    Rectangle(self.real_minimum, self.real_maximum, cut, self.imag_maximum))
        cut = self.real_minimum + position * width
        return (Rectangle(self.real_minimum, cut, self.imag_minimum, self.imag_maximum),
                Rectangle(cut, self.real_maximum, self.imag_minimum, self.imag_maximum))


@dataclass(frozen=True, slots=True)
class ContourZero:
    """One zero and its multiplicity."""

    value: complex
    multiplicity: int


class _Budget:
    """Evaluation counter with a cache, so that shared edges are evaluated once."""

    def __init__(self, function: Callable[[complex], complex], limit: int) -> None:
        self._function = function
        self._limit = limit
        self._cache: dict[complex, complex] = {}

    def __call__(self, z: complex) -> complex:
        if z not in self._cache:
            if len(self._cache) >= self._limit:
                raise ConvergenceError(
                    "The zeros are not resolved within the evaluation budget.",
                    code="contour_budget", details={"evaluations": self._limit})
            value = complex(self._function(z))
            if not cmath.isfinite(value):
                raise ConvergenceError("The function is not finite on the contour.",
                                       code="contour_response", details={"re": z.real, "im": z.imag})
            self._cache[z] = value
        return self._cache[z]


def _contour(function: _Budget, vertices: list[complex], centre: complex, scale: float,
             moments: int, phase_step: float = _MAXIMUM_PHASE_STEP) -> tuple[int, list[complex], complex]:
    """Winding number along a closed polygon, scaled power moments of its zeros for a first guess, and their scaled sum."""
    total = 0.0
    sums, place = [0j] * moments, 0j
    minimum = 1e-9 * scale
    stack = list(pairwise([*vertices, vertices[0]]))
    while stack:
        a, b = stack.pop()
        middle = 0.5 * (a + b)
        fa, fb, fm = function(a), function(b), function(middle)
        if abs(b - a) <= minimum or 0 in (fa, fb, fm):
            raise ConvergenceError("A zero lies on the counting contour.", code="zero_on_contour",
                                   details={"re": middle.real, "im": middle.imag})
        first, second = cmath.log(fm / fa), cmath.log(fb / fm)
        if max(abs(first.imag), abs(second.imag), abs(first.real) / 2.0, abs(second.real) / 2.0) > phase_step:
            stack.append((middle, b))
            stack.append((a, middle))
            continue
        slope = (function(middle + 1e-4 * (b - a)) / fm - 1.0) * 1e4
        if abs(slope - first - second) > _MAXIMUM_SLOPE_ERROR:
            stack.append((middle, b))
            stack.append((a, middle))
            continue
        total += first.imag + second.imag
        # Integral of z d(log f) by parts, with Simpson's rule for that of log f dz.
        place += (b - centre) / scale * (first + second) - (b - a) / (6.0 * scale) * (5.0 * first + second)
        for k in range(moments):
            sums[k] += (first * ((0.5 * (a + middle) - centre) / scale) ** (k + 1)
                        + second * ((0.5 * (middle + b) - centre) / scale) ** (k + 1))
    turns = total / (2.0 * pi)
    count = round(turns)
    if abs(turns - count) > 1e-6 or count < 0:
        raise ConvergenceError("The phase change is not a whole number of turns; the function has a "
                               "pole in the rectangle or is not analytic.", code="contour_winding",
                               details={"turns": turns})
    return count, [value / (2j * pi) for value in sums], place / (2j * pi)


def _vertices(rectangle: Rectangle, per_side: int) -> list[complex]:
    points: list[complex] = []
    corners = rectangle.corners
    for start, end in pairwise([*corners, corners[0]]):
        points.extend(start + (end - start) * k / per_side for k in range(per_side))
    return points


def _roots_from_moments(moments: list[complex], count: int) -> list[complex]:
    """Zeros of the monic polynomial with the given power sums (Newton's identities)."""
    elementary = [1.0 + 0.0j]
    for k in range(1, count + 1):
        value = complex_sum((-1) ** (i - 1) * elementary[k - i] * moments[i - 1] for i in range(1, k + 1))
        elementary.append(value / k)
    coefficients = [(-1) ** k * elementary[k] for k in range(count + 1)]
    roots = [(0.4 + 0.9j) ** k for k in range(count)]
    for _ in range(200):
        change = 0.0
        for i in range(count):
            value = 0j
            for coefficient in coefficients:
                value = value * roots[i] + coefficient
            denominator = 1.0 + 0.0j
            for j in range(count):
                if j != i:
                    denominator *= roots[i] - roots[j]
            if denominator == 0:
                roots[i] += 1e-6
                change = 1.0
                continue
            step = value / denominator
            roots[i] -= step
            change = max(change, abs(step))
        if change < 1e-12:
            break
    return roots


def refine_zero(function: Callable[[complex], complex], start: complex, scale: float) -> complex | None:
    """Zero that Newton's method with a central-difference slope reaches from a near guess.

    Parameters
    ----------
    function : callable
        Analytic near the zero.
    start : complex
        The guess.
    scale : float
        Size of the neighborhood; one step is at most a fifth of it.

    Returns
    -------
    complex or None
        None when the iteration does not settle.
    """
    z = start
    h = 1e-6 * scale
    previous = float("inf")
    for _ in range(60):
        value = function(z)
        if value == 0:
            return z
        slope = (function(z + h) - function(z - h)) / (2.0 * h)
        if slope == 0:
            return None
        step = value / slope
        size = abs(step)
        if size > 0.2 * scale:
            step *= 0.2 * scale / size
        z -= step
        if size <= 1e-13 * max(scale, abs(z)) or (size < 1e-9 * scale and size >= previous):
            return z
        previous = size
    return z if previous < 1e-7 * scale else None


def _circle(centre: complex, radius: float) -> list[complex]:
    return [centre + radius * cmath.exp(2j * pi * k / 12.0) for k in range(12)]


def _scale(rectangle: Rectangle) -> float:
    return 0.5 * max(rectangle.real_maximum - rectangle.real_minimum,
                     rectangle.imag_maximum - rectangle.imag_minimum)


def _refuse_poles(function: _Budget, rectangle: Rectangle, zeros: Sequence[ContourZero], place: complex) -> None:
    """Refuse a function whose zeros do not have the sum that the contour gives.

    With a pole ``p`` that hides a zero ``z`` the two sums differ by ``z - p``.
    """
    centre, scale = 0.5 * (rectangle.corners[0] + rectangle.corners[2]), _scale(rectangle)
    own = complex_sum(zero.multiplicity * (zero.value - centre) / scale for zero in zeros)
    if abs(own - place) > _MAXIMUM_SUM_ERROR:
        place = _contour(function, _vertices(rectangle, 24), centre, scale, 0, _FINE_PHASE_STEP)[2]
        if abs(own - place) > _MAXIMUM_SUM_ERROR:
            raise ConvergenceError("The function has a pole in the rectangle, which hides a zero from the count.",
                                   code="contour_pole", details={"distance": abs(own - place) * scale})


def _locate(function: _Budget, rectangle: Rectangle, depth: int) -> list[ContourZero]:
    centre = 0.5 * (rectangle.corners[0] + rectangle.corners[2])
    scale = _scale(rectangle)
    count, moments, place = _contour(function, _vertices(rectangle, 6), centre, scale, _MAXIMUM_MOMENT_ZEROS)
    zeros = _separate(function, rectangle, count, moments, depth) if count else []
    _refuse_poles(function, rectangle, zeros, place)
    return zeros


def _separate(function: _Budget, rectangle: Rectangle, count: int, moments: list[complex], depth: int) -> list[ContourZero]:
    """The zeros behind a count: from the moments, or from the two parts of a split window."""
    centre = 0.5 * (rectangle.corners[0] + rectangle.corners[2])
    scale = _scale(rectangle)
    if count <= _MAXIMUM_MOMENT_ZEROS:
        distinct: list[complex] = []
        for guess in _roots_from_moments(moments, count):
            if abs(guess) > 3.0:
                continue
            root = refine_zero(function, centre + scale * guess, scale)
            if root is not None and rectangle.contains(root, 1e-9) and all(
                    abs(root - other) > 1e-6 * scale for other in distinct):
                distinct.append(root)
        if len(distinct) == count:
            return [ContourZero(root, 1) for root in distinct]
        if distinct:
            zeros = []
            for root in distinct:
                gap = min((abs(root - other) for other in distinct if other != root), default=scale)
                radius = min(1e-3 * scale, 0.3 * gap)
                turns = _contour(function, _circle(root, radius), root, radius, 0)[0]
                zeros.append(ContourZero(root, max(turns, 1)))
            if sum(zero.multiplicity for zero in zeros) == count:
                return zeros
    if depth == 0:
        raise ConvergenceError("The zeros in the rectangle could not be separated.",
                               code="contour_unresolved", details={"count": count})
    failure: ConvergenceError | None = None
    for position in (0.5, 0.437, 0.563, 0.381):
        try:
            lower, upper = rectangle.split(position)
            zeros = _locate(function, lower, depth - 1) + _locate(function, upper, depth - 1)
        except ConvergenceError as error:
            if error.code != "zero_on_contour":
                raise
            failure = error
            continue
        if sum(zero.multiplicity for zero in zeros) == count:
            return zeros
    if failure is not None:
        raise failure
    raise ConvergenceError("The zeros found do not match the count.", code="contour_unresolved",
                           details={"count": count})


def count_zeros(function: Callable[[complex], complex], rectangle: Rectangle, *,
                maximum_evaluations: int = 20000) -> int:
    """Number of zeros of an analytic function in a rectangle, with multiplicity.

    Parameters
    ----------
    function : callable
        Analytic in and on the rectangle.
    rectangle : Rectangle
    maximum_evaluations : int, optional
        Evaluation budget, 100 to 1000000.

    Returns
    -------
    int

    Raises
    ------
    ConvergenceError
        ``zero_on_contour``, ``contour_winding`` or ``contour_budget``.
    """
    budget = _Budget(function, counting(maximum_evaluations, "maximum_evaluations", 100, 1_000_000))
    centre = 0.5 * (rectangle.corners[0] + rectangle.corners[2])
    return _contour(budget, _vertices(rectangle, 6), centre, _scale(rectangle), 0)[0]


def zeros_in_rectangle(function: Callable[[complex], complex], rectangle: Rectangle, *,
                       maximum_evaluations: int = 20000) -> tuple[ContourZero, ...]:
    """Every zero of an analytic function in a rectangle, ordered by imaginary part.

    Parameters
    ----------
    function : callable
        Analytic in and on the rectangle.
    rectangle : Rectangle
    maximum_evaluations : int, optional
        Evaluation budget, 100 to 1000000.

    Returns
    -------
    tuple of ContourZero
        Their multiplicities add up to the winding number.

    Raises
    ------
    ConvergenceError
        If the zeros cannot be separated or do not add up to the count
        (``contour_unresolved``), or if a pole hides one of them
        (``contour_pole``); no partial list is returned.
    """
    budget = _Budget(function, counting(maximum_evaluations, "maximum_evaluations", 100, 1_000_000))
    zeros = _locate(budget, rectangle, 12)
    return tuple(sorted(zeros, key=lambda zero: (zero.value.imag, zero.value.real)))
