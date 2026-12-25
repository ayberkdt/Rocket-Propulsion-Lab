"""Acoustic admittance of a choked nozzle for longitudinal, tangential and radial modes.

The converging nozzle is the downstream boundary of every chamber mode. A
rigid (velocity-node) end, the lowest-order approximation, has no damping and
places the wave reflection at the wrong station. This module solves the
linear, homentropic and irrotational oscillation of the steady one-dimensional
flow between the nozzle entrance and the sonic throat, the problem posed by
Crocco and Sirignano [1]_ and programmed by Bell and Zinn, who extended it to
growing and decaying oscillations [2]_. The *irrotational nozzle admittance*
is the ratio of the axial velocity perturbation to the pressure perturbation
at the nozzle entrance [3]_, here in specific form::

    y = rho c u' / p'

Formulation (derived in ``docs/ACOUSTIC_STABILITY.md``). With the potential
``phi exp(s t) J_nu(s_nu,eta r / r_w(x))``, ``s = alpha + i omega``, the
relative mass-flow perturbation ``F = m'/m`` and ``kappa = s_nu,eta / r_w``::

    phi_x = U (F + s phi / c^2) / (1 - M^2)
    F_x   = [s (s phi + U phi_x) / c^2 + kappa^2 phi] / U
    p'    = -rho (s phi + U phi_x)

The throat is a regular singular point. Only the solution with
``F = -s phi / c^2`` there is finite, which replaces a downstream boundary
condition: nothing travels upstream through the throat. The system is
integrated from the throat to the entrance with three-stage Gauss
collocation (order six), whose nodes never fall on the singular point.

The number of steps grows with ``|s| L_nozzle/c`` above 10, so that a short
wave gets as many of them as a long one.

Accuracy (``tests/test_nozzle_admittance.py``): the compact limit
``M (gamma - 1)/2`` to 1e-10; the exact hypergeometric solution of the nozzle
with linear steady velocity [4]_ [5]_ to 1e-7; an independent
primitive-variable integration of the three-dimensional problem to 1e-7; the
evanescent limit of high transverse orders.

Limits: perfect gas with constant ``gamma``; one-dimensional steady flow (no
curvature of the steady streamlines); transverse mode shape carried through
the nozzle on the local radius; no entropy or vorticity waves arriving from
the chamber; no friction or heat transfer.

References
----------
.. [1] CROCCO-SIRIGNANO-1967. L. Crocco and W. A. Sirignano, "Behavior of
       Supercritical Nozzles under Three-Dimensional Oscillatory Conditions",
       AGARDograph 117, 1967 (bibliographic citation).
.. [2] NASA-CR-121129-BELL-ZINN-1973. W. A. Bell and B. T. Zinn, "The
       Prediction of Three-Dimensional Liquid-Propellant Rocket Nozzle
       Admittances", NASA CR-121129, 1973 (abstract read),
       https://ntrs.nasa.gov/citations/19730009080
.. [3] NASA-TECH-BRIEF-B73-10233. "Computer Program to Determine the
       Irrotational Nozzle Admittance", NASA Lewis, November 1973,
       https://ntrs.nasa.gov/citations/19730000233
.. [4] TSIEN-1952. H. S. Tsien, "The Transfer Functions of Rocket Nozzles",
       J. American Rocket Society 22, 139-143, 1952 (bibliographic citation).
.. [5] MARBLE-CANDEL-1977. F. E. Marble and S. M. Candel, "Acoustic
       Disturbance from Gas Non-Uniformities Convected Through a Nozzle",
       J. Sound and Vibration 55(2), 225-243, 1977 (bibliographic citation).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import pairwise
from math import atan, ceil, cos, isfinite, log1p, pi, radians, sin, sqrt, tan

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.model_registry import model_metadata
from rocket_propulsion.core.validation import numeric_range_guard, real_tuple

from ._checks import counting, laplace, nonnegative, positive

__all__ = [
    "NOZZLE_ADMITTANCE_METADATA",
    "ConvergentContour",
    "NozzleAdmittance",
    "SupercriticalNozzle",
    "conical_convergent",
]

NOZZLE_ADMITTANCE_METADATA = model_metadata("acoustics-nozzle-admittance")

_ROOT15 = sqrt(15.0)
#: Nodes of three-stage Gauss-Legendre collocation (Hairer, Norsett and Wanner, Table II.7.4).
_NODES = (0.5 - _ROOT15 / 10.0, 0.5, 0.5 + _ROOT15 / 10.0)
#: Inverse of the Runge-Kutta matrix of the three-stage Gauss method and its row sums. With
#: ``Y_i`` the stage values of ``y' = A y``: ``sum_j C_ij Y_j - h A_i Y_i = G_i y`` and
#: ``y_next = -y + (5 Y_1 - 4 Y_2 + 5 Y_3)/3``.
_C = ((5.0, -4.0 + 4.0 * _ROOT15 / 3.0, 5.0 - 4.0 * _ROOT15 / 3.0),
      (-2.5 - 5.0 * _ROOT15 / 6.0, 2.0, -2.5 + 5.0 * _ROOT15 / 6.0),
      (5.0 + 4.0 * _ROOT15 / 3.0, -4.0 - 4.0 * _ROOT15 / 3.0, 5.0))
_G = (6.0, -3.0, 6.0)
#: Values of ``|s| L_nozzle/c``: up to the first the chosen number of steps is used, more in proportion up to the second.
USUAL_REACH, LARGEST_REACH = 10.0, 400.0


@dataclass(frozen=True, slots=True)
class ConvergentContour:
    """Wall of an axisymmetric converging section, measured upstream from the throat.

    Attributes
    ----------
    throat_radius_m : float
        ``r_t``.
    throat_curvature_radius_m : float
        Wall radius of curvature at the throat, upstream side.
    breakpoints_m : tuple of float
        Distances upstream of the throat that separate the analytic pieces:
        ``0``, the junctions and the entrance. The integration steps end on
        them, because the wall curvature jumps there.
    radius_excess : callable
        ``xi -> r(xi)/r_t - 1`` for ``0 <= xi <= breakpoints_m[-1]``. The excess
        is used instead of the radius so that the flow near the throat keeps
        its relative accuracy.
    """

    throat_radius_m: float
    throat_curvature_radius_m: float
    breakpoints_m: tuple[float, ...]
    radius_excess: Callable[[float], float] = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "throat_radius_m", positive(self.throat_radius_m, "throat_radius_m"))
        object.__setattr__(self, "throat_curvature_radius_m",
                           positive(self.throat_curvature_radius_m, "throat_curvature_radius_m"))
        marks = real_tuple(self.breakpoints_m, "breakpoints_m")
        if len(marks) < 2 or marks[0] != 0.0 or any(b <= a for a, b in pairwise(marks)):
            raise DomainError("breakpoints_m must start at 0 and increase.", field="breakpoints_m")
        object.__setattr__(self, "breakpoints_m", marks)
        if not callable(self.radius_excess):
            raise DomainError("radius_excess must be callable.", field="radius_excess")

    @property
    def length_m(self) -> float:
        """Axial distance from the nozzle entrance to the throat."""
        return self.breakpoints_m[-1]

    @property
    def entrance_radius_m(self) -> float:
        """Radius at the nozzle entrance."""
        return self.throat_radius_m * (1.0 + self.radius_excess(self.length_m))

    @property
    def contraction_ratio(self) -> float:
        """Entrance area over throat area."""
        return (1.0 + self.radius_excess(self.length_m)) ** 2


@numeric_range_guard("throat_radius_m")
def conical_convergent(*, throat_radius_m: float, contraction_ratio: float,
                       half_angle_deg: float, throat_curvature_ratio: float,
                       entrance_curvature_ratio: float) -> ConvergentContour:
    """Converging section of circular arc, cone and circular arc.

    This is the three-parameter family of Bell and Zinn's nozzles (half-angle
    and the two radii of curvature) [1]_.

    Parameters
    ----------
    throat_radius_m : float
        ``r_t``.
    contraction_ratio : float
        ``A_c/A_t``, above 1.
    half_angle_deg : float
        Cone half-angle, between 0 and 90 degrees.
    throat_curvature_ratio : float
        Upstream wall radius of curvature at the throat over ``r_t``.
    entrance_curvature_ratio : float
        Radius of curvature of the arc at the chamber end over ``r_t``; 0 for a
        sharp corner.

    Returns
    -------
    ConvergentContour

    Raises
    ------
    DomainError
        With code ``geometry_inconsistent`` when the two arcs alone exceed the
        radial height of the contraction.

    References
    ----------
    .. [1] NASA-CR-121129-BELL-ZINN-1973. NASA CR-121129, 1973,
           https://ntrs.nasa.gov/citations/19730009080
    """
    rt = positive(throat_radius_m, "throat_radius_m")
    ratio = positive(contraction_ratio, "contraction_ratio")
    if ratio <= 1.0:
        raise DomainError("contraction_ratio must exceed 1.", field="contraction_ratio")
    angle = positive(half_angle_deg, "half_angle_deg")
    if angle >= 90.0:
        raise DomainError("half_angle_deg must be below 90.", field="half_angle_deg")
    a_t = positive(throat_curvature_ratio, "throat_curvature_ratio")
    a_c = nonnegative(entrance_curvature_ratio, "entrance_curvature_ratio")
    theta = radians(angle)
    height = sqrt(ratio) - 1.0
    cone = height - (a_t + a_c) * (1.0 - cos(theta))
    if cone < -1e-12 * height:
        raise DomainError(
            "The two wall arcs are taller than the contraction; lower the curvature ratios or the "
            "half-angle.", code="geometry_inconsistent", field="half_angle_deg",
            details={"maximum_curvature_ratio_sum": height / (1.0 - cos(theta)),
                     "curvature_ratio_sum": a_t + a_c})
    cone = max(cone, 0.0)
    end_throat = a_t * sin(theta)
    end_cone = end_throat + cone / tan(theta)
    end = end_cone + a_c * sin(theta)

    def excess(xi: float) -> float:
        z = xi / rt
        if z <= end_throat:
            return z * z / (a_t + sqrt(max(a_t * a_t - z * z, 0.0)))
        if z <= end_cone:
            return a_t * (1.0 - cos(theta)) + (z - end_throat) * tan(theta)
        d = max(end - z, 0.0)
        return height - (d * d / (a_c + sqrt(max(a_c * a_c - d * d, 0.0))) if a_c > 0.0 else 0.0)

    marks = [0.0]
    for mark in (end_throat, end_cone, end):
        if mark * rt > marks[-1] * (1.0 + 1e-9):
            marks.append(mark * rt)
    return ConvergentContour(rt, a_t * rt, tuple(marks), excess)


def _graded_steps(start: float, end: float, count: int) -> list[tuple[float, float]]:
    """``(origin, length)`` of the steps on one wall piece.

    At least ``count`` steps of equal length, shortened to ``4/count`` of the
    distance from the throat where that is smaller: the flow varies on that
    scale, and a long cone may follow a short throat arc.
    """
    largest = (end - start) / count
    if start == 0.0:
        return [(k * largest, largest) for k in range(count)]
    marks = [start]
    while marks[-1] < end * (1.0 - 1e-12):
        marks.append(marks[-1] + min(largest, 4.0 / count * marks[-1]))
    stretch = (end - start) / (marks[-1] - start)
    marks = [start + (mark - start) * stretch for mark in marks]
    return [(a, b - a) for a, b in pairwise(marks)]


def _subsonic_mach_deficit(radius_excess: float, gamma: float) -> float:
    """``1 - M`` on the subsonic branch of ``A/A* = (1 + radius_excess)^2``.

    Newton's method with a bisection bracket on the logarithm of the area
    relation, written in ``m = 1 - M`` so that it does not cancel at the throat.
    """
    if radius_excess < 0.0 or not isfinite(radius_excess):
        raise DomainError("The contour is narrower than its throat.", field="radius_excess")
    if radius_excess == 0.0:
        return 0.0
    target = 2.0 * log1p(radius_excess)
    exponent = (gamma + 1.0) / (2.0 * (gamma - 1.0))
    ratio = (gamma - 1.0) / (gamma + 1.0)
    lower, upper = 0.0, 1.0
    m = min(sqrt(2.0 * target / (gamma + 1.0)), 0.9) if target < 0.5 else 0.8
    for _ in range(200):
        residual = exponent * log1p(-ratio * m * (2.0 - m)) - log1p(-m) - target
        if residual < 0.0:
            lower = m
        else:
            upper = m
        mach = 1.0 - m
        slope = m * (2.0 - m) / (mach * (1.0 + 0.5 * (gamma - 1.0) * mach * mach))
        step = residual / slope if slope > 0.0 else 0.0
        following = m - step
        if not lower < following < upper:
            following = 0.5 * (lower + upper)
        if abs(following - m) <= 4e-16 * m or following in (lower, upper):
            return following
        m = following
    raise ConvergenceError("The area-Mach relation did not converge.", field="radius_excess")


@dataclass(frozen=True, slots=True)
class NozzleAdmittance:
    """Nozzle boundary seen by one chamber mode at one complex frequency.

    Attributes
    ----------
    specific_admittance : complex
        ``y = rho c u'/p'`` at the nozzle entrance.
    mach_number : float
        Steady Mach number there.
    net_energy_flux : float
        ``Re[conj(1 + M y)(y + M)]``: acoustic energy leaving the chamber,
        convection included, over ``|p'|^2/(2 rho c)`` [1]_. Positive for every
        steady oscillation, although ``Re y`` itself can be negative for
        transverse modes.
    length_extension_m : float
        Length of a rigid-ended tube with the same imaginary part of ``y``,
        ``atan(Im y)/k`` with ``k = omega/c``: how far beyond the entrance the
        wave is reflected. For pure transverse modes it is a phase measure only.

    References
    ----------
    .. [1] CANTRELL-HART-1964. R. H. Cantrell and R. W. Hart, "Interaction
           between Sound and Flow in Acoustic Cavities", J. Acoustical Society
           of America 36(4), 697-706, 1964 (bibliographic citation).
    """

    specific_admittance: complex
    mach_number: float
    net_energy_flux: float
    length_extension_m: float


@dataclass(frozen=True, slots=True)
class SupercriticalNozzle:
    """Steady flow of a choked converging nozzle, ready for admittance evaluations [1]_.

    Attributes
    ----------
    contour : ConvergentContour
        Wall from the throat to the entrance.
    gamma : float
        Isentropic exponent, above 1 and at most 3.
    chamber_sound_speed_m_s : float
        Static sound speed at the nozzle entrance.
    steps_per_piece : int
        Least number of collocation steps on each analytic piece of the wall (4
        to 400); more are placed where a long cone follows a short throat arc.
        Ten gave a relative error of ``1 + |y|`` below 1e-4, median 7e-8, over
        400 random nozzles with ``|s| L_nozzle/c`` up to 10. Above 10 the number
        grows in proportion, up to 400 at ``|s| L_nozzle/c = 400``.
        :meth:`refinement_error` measures the error for one case.
    mach_number : float
        Mach number at the entrance.
    throat_velocity_gradient_s : float
        ``dU/dx`` at the throat, ``c_t sqrt(2/((gamma + 1) r_t r_curv))``.

    References
    ----------
    .. [1] NASA-CR-121129-BELL-ZINN-1973. NASA CR-121129, 1973,
           https://ntrs.nasa.gov/citations/19730009080
    """

    contour: ConvergentContour
    gamma: float
    chamber_sound_speed_m_s: float
    steps_per_piece: int = 10
    mach_number: float = field(init=False)
    throat_velocity_gradient_s: float = field(init=False)
    _throat_sound_speed: float = field(init=False, repr=False)
    _stations: tuple[tuple[float, ...], ...] = field(init=False, repr=False, compare=False)
    _finer: dict[int, tuple[tuple[float, ...], ...]] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.contour, ConvergentContour):
            raise DomainError("contour must be a ConvergentContour.", field="contour")
        gamma = positive(self.gamma, "gamma")
        if not 1.0 < gamma <= 3.0:
            raise DomainError("gamma must be above 1 and at most 3.", field="gamma")
        sound = positive(self.chamber_sound_speed_m_s, "chamber_sound_speed_m_s")
        steps = counting(self.steps_per_piece, "steps_per_piece", 4, 400)
        object.__setattr__(self, "gamma", gamma)
        object.__setattr__(self, "chamber_sound_speed_m_s", sound)
        wall = self.contour
        half = 0.5 * (gamma - 1.0)
        mach = 1.0 - _subsonic_mach_deficit(wall.radius_excess(wall.length_m), gamma)
        stagnation = sound * sqrt(1.0 + half * mach * mach)
        throat = stagnation * sqrt(2.0 / (gamma + 1.0))
        object.__setattr__(self, "mach_number", mach)
        object.__setattr__(self, "_throat_sound_speed", throat)
        object.__setattr__(self, "throat_velocity_gradient_s", throat * sqrt(
            2.0 / ((gamma + 1.0) * wall.throat_radius_m * wall.throat_curvature_radius_m)))
        object.__setattr__(self, "_stations", self._placed(steps))
        object.__setattr__(self, "_finer", {})

    def _placed(self, steps: int) -> tuple[tuple[float, ...], ...]:
        """Coefficients at the nodes of all steps, with at least ``steps`` of them on each piece of the wall."""
        gamma, wall, half = self.gamma, self.contour, 0.5 * (self.gamma - 1.0)
        stagnation = self.chamber_sound_speed_m_s * sqrt(1.0 + half * self.mach_number * self.mach_number)
        stations = []
        for start, end in pairwise(wall.breakpoints_m):
            for origin, step in _graded_steps(start, end, steps):
                nodes: list[float] = []
                for node in _NODES:
                    excess = wall.radius_excess(origin + node * step)
                    deficit = _subsonic_mach_deficit(excess, gamma)
                    local = 1.0 - deficit
                    speed = stagnation / sqrt(1.0 + half * local * local)
                    velocity, beta = local * speed, deficit * (2.0 - deficit)
                    radius = wall.throat_radius_m * (1.0 + excess)
                    # Coefficients of s, 1, s^2 and s_nu,eta^2 in the matrix of the wave equations.
                    nodes += [step * velocity / (speed * speed * beta), step * velocity / beta,
                              step / (speed * speed * beta * velocity), step / (velocity * radius * radius)]
                stations.append(tuple(nodes))
        return tuple(stations)

    def _steps_for(self, s: complex) -> tuple[tuple[float, ...], ...]:
        """As many steps as the waves need: the usual ones up to ``|s| L_nozzle/c = 10``, more in proportion above."""
        reach = abs(s) * self.contour.length_m / self.chamber_sound_speed_m_s
        if reach <= USUAL_REACH:
            return self._stations
        steps = ceil(reach / USUAL_REACH) * self.steps_per_piece
        if reach > LARGEST_REACH:
            raise DomainError("The frequency is too high for the integration through the nozzle.", field="s",
                              code="nozzle_frequency_limit", details={"s_length_over_sound_speed": reach, "largest": LARGEST_REACH})
        if steps not in self._finer:
            self._finer[steps] = self._placed(steps)
        return self._finer[steps]

    @property
    def minimum_growth_rate_s(self) -> float:
        """Decay rate below which the regular throat solution is no longer isolated.

        The singular solution behaves like ``xi^(-2 s/((gamma + 1) U_t'))`` at a
        distance ``xi`` from the throat; it stops being excluded by finiteness
        at ``Re s = -(gamma + 1) U_t'/2``.
        """
        return -0.5 * (self.gamma + 1.0) * self.throat_velocity_gradient_s

    def potential_at_entrance(self, s: complex, transverse_eigenvalue: float) -> tuple[complex, complex]:
        """``(phi, d phi/dx)`` at the entrance for ``phi = 1`` at the throat.

        Parameters
        ----------
        s : complex
            ``alpha + i omega`` in 1/s.
        transverse_eigenvalue : float
            ``s_nu,eta`` of the mode, 0 for a longitudinal mode.

        Returns
        -------
        tuple of complex
            Both are analytic in ``s`` for ``Re s`` above
            :attr:`minimum_growth_rate_s`, which is what a count of chamber
            modes by the argument principle needs.
        """
        value = laplace(s)
        eigenvalue = nonnegative(transverse_eigenvalue, "transverse_eigenvalue")
        if value.real <= 0.95 * self.minimum_growth_rate_s:
            raise DomainError(
                "The decay is too fast for the regular nozzle solution to be isolated.",
                code="nozzle_decay_limit", field="s",
                details={"growth_rate_s": value.real, "minimum_s": self.minimum_growth_rate_s})
        return self._march(value, eigenvalue)

    def _march(self, s: complex, eigenvalue: float) -> tuple[complex, complex]:
        """Integrate ``(phi, F)`` from the throat to the entrance.

        Along the distance from the throat ``y' = -[[a, b], [c, a]] y`` with ``a = U s/(c^2 beta)``,
        ``b = U/beta`` and ``c = (s^2/(c^2 beta) + kappa^2)/U``, ``beta = 1 - M^2``. The six
        equations of a step are eliminated in blocks; a step whose blocks are nearly singular
        is solved with pivoting instead.
        """
        (c11, c12, c13), (c21, c22, c23), (c31, c32, c33) = _C
        g1, g2, g3 = _G
        square, transverse = s * s, eigenvalue * eigenvalue
        phi = 1.0 + 0.0j
        flow = -s / (self._throat_sound_speed * self._throat_sound_speed)
        for p1, b1, u1, v1, p2, b2, u2, v2, p3, b3, u3, v3 in self._steps_for(s):
            a1, a2, a3 = c11 + p1 * s, c22 + p2 * s, c33 + p3 * s
            d1, d2, d3 = u1 * square + v1 * transverse, u2 * square + v2 * transverse, u3 * square + v3 * transverse
            # First block [[a1, b1], [d1, a1]] and its inverse [[f, g], [h, f]].
            first = a1 * a1 - b1 * d1
            f, g, h = a1 / first, -b1 / first, -d1 / first
            # Second row of blocks: [P, Q | r] and third [R, T | r].
            k = c21 * c12
            p, pu, pl = a2 - k * f, b2 - k * g, d2 - k * h
            k = c21 * c13
            q, qu, ql = c23 - k * f, -k * g, -k * h
            k = c31 * c12
            r, ru, rl = c32 - k * f, -k * g, -k * h
            k = c31 * c13
            t, tu, tl = a3 - k * f, b3 - k * g, d3 - k * h
            x, y = f * phi + g * flow, h * phi + f * flow
            second_x, second_y = g2 * phi - c21 * g1 * x, g2 * flow - c21 * g1 * y
            third_x, third_y = g3 * phi - c31 * g1 * x, g3 * flow - c31 * g1 * y
            second = p * p - pu * pl
            w11, w12 = (r * p - ru * pl) / second, (ru * p - r * pu) / second
            w21, w22 = (rl * p - r * pl) / second, (r * p - rl * pu) / second
            s11, s12 = t - w11 * q - w12 * ql, tu - w11 * qu - w12 * q
            s21, s22 = tl - w21 * q - w22 * ql, t - w21 * qu - w22 * q
            third = s11 * s22 - s12 * s21
            if (abs(first) < 1e-3 * abs(b1 * d1) or abs(second) < 1e-3 * abs(pu * pl)
                    or abs(third) < 1e-3 * abs(s12 * s21)):
                phi, flow = _pivoted_step(phi, flow, ((a1, b1, d1), (a2, b2, d2), (a3, b3, d3)))
                continue
            third_x -= w11 * second_x + w12 * second_y
            third_y -= w21 * second_x + w22 * second_y
            x3, y3 = (third_x * s22 - s12 * third_y) / third, (s11 * third_y - s21 * third_x) / third
            second_x -= q * x3 + qu * y3
            second_y -= ql * x3 + q * y3
            x2, y2 = (p * second_x - pu * second_y) / second, (p * second_y - pl * second_x) / second
            x, y = g1 * phi - c12 * x2 - c13 * x3, g1 * flow - c12 * y2 - c13 * y3
            x1, y1 = f * x + g * y, h * x + f * y
            phi, flow = (5.0 * (x1 + x3) - 4.0 * x2) / 3.0 - phi, (5.0 * (y1 + y3) - 4.0 * y2) / 3.0 - flow
        sound = self.chamber_sound_speed_m_s
        velocity = self.mach_number * sound
        slope = velocity * (flow + s * phi / (sound * sound)) / (1.0 - self.mach_number ** 2)
        return phi, slope

    @numeric_range_guard("s")
    def evaluate(self, s: complex, transverse_eigenvalue: float) -> NozzleAdmittance:
        """Admittance, energy flux and reflection length at ``s`` [1]_.

        Parameters
        ----------
        s : complex
            ``alpha + i omega`` in 1/s, with ``omega > 0``.
        transverse_eigenvalue : float
            ``s_nu,eta`` (0 for longitudinal modes), see
            :func:`rocket_propulsion.thermochemistry.combustion_instability.transverse_eigenvalue`.

        Returns
        -------
        NozzleAdmittance

        References
        ----------
        .. [1] NASA-TECH-BRIEF-B73-10233. NASA Tech Brief, 1973,
               https://ntrs.nasa.gov/citations/19730000233
        """
        value = laplace(s)
        if value.imag <= 0.0:
            raise DomainError("s needs a positive angular frequency.", field="s")
        phi, slope = self.potential_at_entrance(value, transverse_eigenvalue)
        sound, mach = self.chamber_sound_speed_m_s, self.mach_number
        pressure = value * phi + mach * sound * slope
        if pressure == 0:
            raise DomainError("The nozzle entrance is a pressure node; the admittance is infinite.",
                              code="pressure_node", field="s")
        y = -sound * slope / pressure
        flux = ((1.0 + mach * y).conjugate() * (y + mach)).real
        return NozzleAdmittance(y, mach, flux, atan(y.imag) * sound / value.imag)

    def refinement_error(self, s: complex, transverse_eigenvalue: float) -> float:
        """Change of ``y`` when every collocation step is halved, over ``1 + |y|``."""
        finer = SupercriticalNozzle(self.contour, self.gamma, self.chamber_sound_speed_m_s,
                                    min(2 * self.steps_per_piece, 400))
        coarse = self.evaluate(s, transverse_eigenvalue).specific_admittance
        fine = finer.evaluate(s, transverse_eigenvalue).specific_admittance
        return abs(fine - coarse) / (1.0 + abs(fine))

    def admittance_sweep(self, frequencies_hz: tuple[float, ...] | list[float],
                         transverse_eigenvalue: float) -> tuple[NozzleAdmittance, ...]:
        """Admittance of steady oscillations (``alpha = 0``) at several frequencies."""
        return tuple(self.evaluate(2j * pi * positive(f, "frequencies_hz"), transverse_eigenvalue)
                     for f in real_tuple(frequencies_hz, "frequencies_hz"))


def _pivoted_step(phi: complex, flow: complex,
                  blocks: tuple[tuple[complex, float, complex], ...]) -> tuple[complex, complex]:
    """One collocation step from its diagonal blocks ``[[a, b], [d, a]]``, by elimination with pivoting."""
    rows = []
    for i, (a, b, d) in enumerate(blocks):
        upper: list[complex] = [0j] * 7
        lower: list[complex] = [0j] * 7
        for j in range(3):
            upper[2 * j] = lower[2 * j + 1] = a if i == j else _C[i][j]
        upper[2 * i + 1], lower[2 * i] = b, d
        upper[6], lower[6] = _G[i] * phi, _G[i] * flow
        rows += [upper, lower]
    x1, y1, x2, y2, x3, y3 = _solve(rows)
    return (5.0 * (x1 + x3) - 4.0 * x2) / 3.0 - phi, (5.0 * (y1 + y3) - 4.0 * y2) / 3.0 - flow


def _solve(rows: list[list[complex]]) -> list[complex]:
    """Solve a small complex system (augmented matrix) by elimination with row pivoting."""
    reduced: list[list[complex]] = []
    while rows:
        sizes = [abs(row[0]) for row in rows]
        head = rows.pop(sizes.index(max(sizes)))
        pivot = head[0]
        tail = [value / pivot for value in head[1:]]
        reduced.append(tail)
        rows = [[a - factor * b for a, b in zip(row[1:], tail)] for row in rows for factor in (row[0],)]
    solution: list[complex] = []
    for tail in reversed(reduced):
        value = tail[-1]
        for coefficient, known in zip(tail, reversed(solution)):
            value -= coefficient * known
        solution.append(value)
    return solution[::-1]
