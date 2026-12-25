"""Axisymmetric supersonic flow through a nozzle contour, and the thrust it really gives.

The conical divergence factor ``(1 + cos(alpha))/2`` [1]_ belongs to a cone,
whose exit flow is a source flow. A bell turns the flow back towards the axis,
so no wall angle put into that formula describes it: a mean angle makes an
80 % bell look worse than the cone it replaces. This module computes the flow
instead.

Model. The steady Euler equations of a calorically perfect gas are
hyperbolic in ``x`` wherever the axial velocity is supersonic, so the flow is
marched from the throat to the exit in the coordinates ``(x, r/R(x))``. Mass
and both momentum fluxes are conserved; the total enthalpy is uniform. The
fluxes are the central scheme of Kurganov and Tadmor [2]_ with minmod slopes,
the steps are Heun's, and the wall pressure follows from the Prandtl-Meyer
turn of the gas at the wall onto the wall. A sharp corner at the throat and
internal shocks are therefore part of the solution.

The march starts at the throat with a uniform axial flow just above sonic
speed. The curved sonic line of a real throat, the boundary layer and
chemistry are left out. The result is the *geometric* efficiency of the
contour: the vacuum specific impulse over that of one-dimensional flow with
the same area ratio. :func:`optimize_bell_angles` uses it to choose the two wall
angles of a parabolic bell for thrust, which is what Rao's method [3]_ asks of
a contour of given length.

Accuracy. The error falls with the first power of the cell size, so two grids
are extrapolated. For cones the result agrees with the divergence factor
within 0.1 % up to 15 degrees and 0.3 % at 20 degrees, where the source-flow
formula itself is approximate; against a grid six times finer the default
grids are within 3e-4 (``tests/test_contour_flow.py``).

Every value at the exit carries the error of the default grid. Local values are
given at fixed radii. The Mach number of the innermost cell is not one of them:
waves meet on the axis, and the cell moves towards it with every refinement, so
that number has no limit on the grids that can be run.

The pressure on the wall comes from the same march. It loads the structure and
decides where the flow separates. Close to the throat it belongs to the flat
starting plane; the march needs about a quarter of a throat radius to forget it.

References
----------
.. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
       Elements", 9th ed., Wiley, 2017.
.. [2] KURGANOV-TADMOR-2000. A. Kurganov and E. Tadmor, J. Computational
       Physics 160(1), 241-282, 2000, doi:10.1006/jcph.2000.6459.
.. [3] RAO-1958. G. V. R. Rao, "Exhaust Nozzle Contour for Optimum Thrust",
       Jet Propulsion 28(6), 377-382, 1958. doi:10.2514/8.7324
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from math import atan, atan2, degrees, exp, fsum, hypot, log, pi, sqrt

from rocket_propulsion.compressible.isentropic import mach_from_isentropic
from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.grid_error import two_grids
from rocket_propulsion.core.validation import integer, numeric_range_guard, real

from .nozzle_contour import NozzleContour
from .rao import generate_rao_contour

__all__ = ["ContourFlow", "ExitFlowPoint", "ExitFlowSample", "OptimumBell", "WallPressureSample",
           "contour_wall_pressure", "optimize_bell_angles", "solve_contour_flow"]

_START_MACH = 1.05
_COURANT = 0.45
_MAXIMUM_STEPS = 60000
#: Radii over the exit radius at which local values are reported.
_SAMPLE_RADII = (0.1, 0.5, 0.9)
#: Stated error of a local Mach number: this multiple of the change between the two grids, and at
#: least this fraction of the value. On 200 random contours it holds the value of a grid four times
#: finer in 95 % of the cases (``scripts/grid_error_calibration.py``).
_LOCAL_ERROR_FACTOR, _LOCAL_ERROR_FLOOR = 2.5, 5e-3
#: Stated error of the wall pressure, in the same way; it holds 97 % of 2000 values.
_WALL_ERROR_FACTOR, _WALL_ERROR_FLOOR = 2.0, 5e-3
#: Parts of the diverging length at which the wall pressure is reported.
_WALL_PARTS = tuple(k / 10.0 for k in range(1, 11))


@dataclass(frozen=True, slots=True)
class ExitFlowPoint:
    """Flow at one radius of the exit plane.

    Attributes
    ----------
    radius_ratio : float
        Radius over the exit radius.
    mach : float
        Local Mach number.
    flow_angle_deg : float
        Angle to the axis, positive outward.
    total_pressure_ratio : float
        Local over chamber total pressure; below 1 behind an internal shock.
    """

    radius_ratio: float
    mach: float
    flow_angle_deg: float
    total_pressure_ratio: float


@dataclass(frozen=True, slots=True)
class ExitFlowSample:
    """Flow at a fixed radius of the exit plane, with the error of the grid.

    Attributes
    ----------
    radius_ratio : float
        Radius over the exit radius.
    mach, mach_error : float
        Local Mach number on the finer grid and its numerical error: 2.5 times
        the change between the two grids, at least 0.5 %. Of 600 such values on 200
        random contours, 95 % lie within it of a grid four times finer; the
        others stand next to an internal shock.
    flow_angle_deg : float
        Angle to the axis, positive outward.
    total_pressure_ratio : float
        Local over chamber total pressure.
    """

    radius_ratio: float
    mach: float
    mach_error: float
    flow_angle_deg: float
    total_pressure_ratio: float


@dataclass(frozen=True, slots=True)
class WallPressureSample:
    """Static pressure on the wall at one station behind the throat.

    Attributes
    ----------
    x_m : float
        Distance from the throat along the axis.
    area_ratio : float
        Local area over the throat area.
    pressure_total_ratio, pressure_total_ratio_error : float
        Wall pressure over chamber total pressure on the finer grid, and its
        numerical error, from the change between the two grids.
    one_dimensional_ratio : float
        The same ratio in one-dimensional isentropic flow with this area ratio.
    """

    x_m: float
    area_ratio: float
    pressure_total_ratio: float
    pressure_total_ratio_error: float
    one_dimensional_ratio: float


@dataclass(frozen=True, slots=True)
class ContourFlow:
    """Inviscid axisymmetric flow of one contour, reduced to its thrust and exit plane.

    Attributes
    ----------
    divergence_efficiency : float
        Vacuum specific impulse over that of one-dimensional flow with the same
        area ratio, extrapolated from two grids.
    divergence_efficiency_error : float
        Numerical error of the efficiency: the magnitude of the change between
        the two grids. The boundary layer and chemistry are not part of it.
    grid_difference : float
        Efficiency of the finer grid minus that of the coarser one. The
        remaining error of the extrapolated value is much smaller.
    one_dimensional_exit_mach : float
        Mach number that the area ratio gives in one-dimensional flow.
    mean_exit_mach, mean_exit_mach_error : float
        Mass-averaged Mach number, extrapolated from two grids, and its
        numerical error, half the change between them.
    exit_samples : tuple of ExitFlowSample
        Local values at 10, 50 and 90 % of the exit radius.
    exit_mach_axis, exit_mach_wall : float
        Mach numbers of the innermost and outermost cells of the finer grid.
        **The value on the axis is not converged** and moves by tens of per
        cent with the grid. It is kept for one release; use ``exit_samples``.
    mean_exit_angle_deg : float
        Mass-averaged magnitude of the flow angle at the exit.
    mean_total_pressure_ratio, minimum_total_pressure_ratio : float
        Mass average and minimum over the exit plane. The scheme itself lowers
        the minimum by several per cent on the default grid; an internal shock
        lowers it by tens of per cent.
    exit_profile : tuple of ExitFlowPoint
        From the axis to the wall, on the finer grid.
    wall_samples : tuple of WallPressureSample
        Wall pressure at every tenth of the diverging length.
    radial_cells : int
        Cells of the finer grid.
    """

    divergence_efficiency: float
    divergence_efficiency_error: float
    grid_difference: float
    one_dimensional_exit_mach: float
    mean_exit_mach: float
    mean_exit_mach_error: float
    exit_samples: tuple[ExitFlowSample, ...]
    exit_mach_axis: float
    exit_mach_wall: float
    mean_exit_angle_deg: float
    mean_total_pressure_ratio: float
    minimum_total_pressure_ratio: float
    exit_profile: tuple[ExitFlowPoint, ...]
    wall_samples: tuple[WallPressureSample, ...]
    radial_cells: int


def _prandtl_meyer(mach: float, gamma: float) -> float:
    if mach <= 1.0:
        return 0.0
    ratio = sqrt((gamma + 1.0) / (gamma - 1.0))
    root = sqrt(mach * mach - 1.0)
    return ratio * atan(root / ratio) - atan(root)


def _turned_mach(mach: float, turn: float, gamma: float) -> float:
    """Mach number after an isentropic turn by ``turn`` radians, positive for an expansion."""
    target = _prandtl_meyer(mach, gamma) + turn
    if target <= 0.0:
        return 1.0
    ceiling = 0.5 * pi * (sqrt((gamma + 1.0) / (gamma - 1.0)) - 1.0)
    if target >= ceiling * (1.0 - 1e-9):
        raise ConvergenceError("The wall turns the gas beyond its maximum expansion.",
                               code="contour_flow_vacuum", field="contour")
    value = max(mach, 1.0 + target)
    for _ in range(60):
        slope = sqrt(max(value * value - 1.0, 1e-12)) / (value * (1.0 + 0.5 * (gamma - 1.0) * value * value))
        step = (_prandtl_meyer(value, gamma) - target) / slope
        following = value - step
        if following <= 1.0:
            following = 0.5 * (value + 1.0)
        if abs(following - value) < 1e-12 * following:
            return following
        value = following
    return value


class _Wall:
    """Wall radius and slope over the throat radius, piecewise linear in both."""

    def radius(self, x: float) -> float:
        """Radius at any position; :meth:`at` is for a march that moves forward."""
        k = min(max(bisect_right(self.x, x) - 1, 0), len(self.slopes) - 1)
        return self.r[k] + self.slopes[k] * (x - self.x[k])

    def __init__(self, contour: NozzleContour) -> None:
        throat = min(range(len(contour.stations)), key=lambda k: contour.stations[k].radius_m)
        scale = contour.stations[throat].radius_m
        start = contour.stations[throat].x_m
        self.scale = scale
        self.x, self.r = [0.0], [1.0]
        for station in contour.stations[throat + 1:]:
            position = (station.x_m - start) / scale
            if position > self.x[-1] + 1e-9:
                self.x.append(position)
                self.r.append(station.radius_m / scale)
        if len(self.x) < 3 or self.r[-1] <= 1.0:
            raise DomainError("The contour has no diverging section to compute.", field="contour")
        self.slopes = [(b - a) / (d - c) for (a, b), (c, d) in zip(pairwise(self.r), pairwise(self.x))]
        self.middles = [0.5 * (a + b) for a, b in pairwise(self.x)]
        self.segment = self.middle = 0

    def at(self, x: float) -> tuple[float, float]:
        """Radius and slope at ``x``; positions must not run backwards by more than one step."""
        k = self.segment
        while k < len(self.slopes) - 1 and x > self.x[k + 1]:
            k += 1
        while k > 0 and x < self.x[k]:
            k -= 1
        self.segment = k
        radius = self.r[k] + self.slopes[k] * (x - self.x[k])
        m = self.middle
        while m < len(self.middles) - 1 and x > self.middles[m + 1]:
            m += 1
        while m > 0 and x < self.middles[m]:
            m -= 1
        self.middle = m
        if x <= self.middles[0]:
            return radius, self.slopes[0]
        if m == len(self.middles) - 1:
            return radius, self.slopes[-1]
        share = (x - self.middles[m]) / (self.middles[m + 1] - self.middles[m])
        return radius, self.slopes[m] + share * (self.slopes[m + 1] - self.slopes[m])


class _March:
    """One grid. Stagnation sound speed and density are 1, so the stagnation pressure is ``1/gamma``."""

    def __init__(self, contour: NozzleContour, gamma: float, cells: int) -> None:
        self.gamma, self.cells = gamma, cells
        self.wall = _Wall(contour)
        self.enthalpy = 1.0 / (gamma - 1.0)
        self.edges = [k / cells for k in range(cells + 1)]
        square = 1.0 / (1.0 + 0.5 * (gamma - 1.0) * _START_MACH ** 2)
        density = square ** self.enthalpy
        speed = _START_MACH * sqrt(square)
        pressure = density * square / gamma
        areas = [0.5 * (b * b - a * a) for a, b in pairwise(self.edges)]
        self.mass = [density * speed * area for area in areas]
        self.axial = [(density * speed * speed + pressure) * area for area in areas]
        self.radial = [0.0] * cells
        self.at_wall = pressure
        self.wall_pressure: list[tuple[float, float]] = []

    def rates(self, x: float, mass: list[float], axial: list[float],
              radial: list[float]) -> tuple[list[float], list[float], list[float], float]:
        """``x`` derivatives of the cell fluxes, and the longest stable step."""
        gamma, enthalpy, cells, edges = self.gamma, self.enthalpy, self.cells, self.edges
        gm = gamma - 1.0
        wall, slope = self.wall.at(x)
        a_quadratic = (gamma + 1.0) / (2.0 * gm)
        b_quadratic = gamma / gm
        width = wall / cells
        us, vs, logs, fast, slow, pressures = [], [], [], [], [], []
        for m, f, g, inner, outer in zip(mass, axial, radial, edges, edges[1:]):
            v = g / m
            b = b_quadratic * f / m
            # The two roots, subsonic and supersonic axial flow, meet where this vanishes.
            root = b * b + 4.0 * a_quadratic * (0.5 * v * v - enthalpy)
            u = (b + sqrt(max(root, 0.0))) / (2.0 * a_quadratic)
            square = gm * (enthalpy - 0.5 * (u * u + v * v))
            excess = u * u - square
            if root < 0.0 or excess <= 1e-9:
                raise ConvergenceError("The axial flow becomes subsonic behind an internal shock, "
                                       "so the contour cannot be marched.",
                                       code="contour_flow_subsonic", field="contour")
            pressure = (f - m * u) / (0.5 * wall * wall * (outer * outer - inner * inner))
            if pressure <= 0.0 or square <= 0.0:
                raise ConvergenceError("The supersonic march lost its flow state.",
                                       code="contour_flow_failed", field="contour")
            spread = sqrt(square * (u * u + v * v - square))
            us.append(u)
            vs.append(v)
            fast.append((u * v + spread) / excess)
            slow.append((u * v - spread) / excess)
            pressures.append(pressure)
            logs.append(log(pressure))
        # Minmod half-differences; the axis is a mirror and the wall a linear extrapolation.
        half_u, half_v, half_p = [0.0] * cells, [0.0] * cells, [0.0] * cells
        for values, halves, mirror in ((us, half_u, us[0]), (vs, half_v, -vs[0]), (logs, half_p, logs[0])):
            previous = values[0] - mirror
            for k in range(cells - 1):
                following = values[k + 1] - values[k]
                if previous * following > 0.0:
                    halves[k] = 0.5 * (previous if abs(previous) < abs(following) else following)
                previous = following
            halves[cells - 1] = 0.5 * previous
        change_m, change_x, change_r = [0.0] * cells, [0.0] * cells, [0.0] * cells
        largest = 0.0
        flux_m = flux_x = flux_r = 0.0
        for k in range(cells):
            edge = edges[k + 1]
            if k < cells - 1:
                shift = edge * slope
                speed = max(abs(fast[k] - shift), abs(slow[k] - shift),
                            abs(fast[k + 1] - shift), abs(slow[k + 1] - shift))
                largest = max(largest, speed)
                u, v, p = us[k] + half_u[k], vs[k] + half_v[k], exp(logs[k] + half_p[k])
                density = gamma * p / (gm * (enthalpy - 0.5 * (u * u + v * v)))
                normal = v - shift * u
                left_m = density * u
                left_x, left_r = left_m * u + p, left_m * v
                total_m = density * normal
                total_x, total_r = left_m * normal - shift * p, density * v * normal + p
                u, v, p = us[k + 1] - half_u[k + 1], vs[k + 1] - half_v[k + 1], exp(logs[k + 1] - half_p[k + 1])
                density = gamma * p / (gm * (enthalpy - 0.5 * (u * u + v * v)))
                normal = v - shift * u
                right_m = density * u
                radius = edge * wall
                next_m = 0.5 * radius * (total_m + density * normal - speed * (right_m - left_m))
                next_x = 0.5 * radius * (total_x + right_m * normal - shift * p
                                         - speed * (right_m * u + p - left_x))
                next_r = 0.5 * radius * (total_r + density * v * normal + p - speed * (right_m * v - left_r))
            else:
                u, v, p = us[k] + half_u[k], vs[k] + half_v[k], exp(logs[k] + half_p[k])
                square = gm * (enthalpy - 0.5 * (u * u + v * v))
                mach = sqrt((u * u + v * v) / square)
                turned = _turned_mach(mach, atan(slope) - atan2(v, u), gamma)
                at_wall = p * ((1.0 + 0.5 * gm * mach * mach) / (1.0 + 0.5 * gm * turned * turned)) ** b_quadratic
                self.at_wall = at_wall
                next_m, next_x, next_r = 0.0, -slope * at_wall * wall, at_wall * wall
            change_m[k] = flux_m - next_m
            change_x[k] = flux_x - next_x
            change_r[k] = flux_r - next_r + pressures[k] * width
            flux_m, flux_x, flux_r = next_m, next_x, next_r
        return change_m, change_x, change_r, _COURANT * width / largest

    def run(self) -> None:
        """March to the exit."""
        x, end = 0.0, self.wall.x[-1]
        for _ in range(_MAXIMUM_STEPS):
            state = (self.mass, self.axial, self.radial)
            *first, stable = self.rates(x, *state)
            self.wall_pressure.append((x, self.gamma * self.at_wall))
            if x >= end * (1.0 - 1e-12):
                return
            step = min(stable, end - x)
            trial = [[value + step * rate for value, rate in zip(values, rates)]
                     for values, rates in zip(state, first)]
            *second, _ = self.rates(x + step, *trial)
            self.mass, self.axial, self.radial = (
                [value + 0.5 * step * (one + two) for value, one, two in zip(values, rates_1, rates_2)]
                for values, rates_1, rates_2 in zip(state, first, second))
            x += step
        raise ConvergenceError("The contour needs too many marching steps.", code="contour_flow_failed",
                               field="contour")

    def impulse(self) -> float:
        """Vacuum impulse per mass, over the stagnation sound speed."""
        return fsum(self.axial) / fsum(self.mass)

    def profile(self) -> tuple[ExitFlowPoint, ...]:
        """Exit plane from the axis to the wall."""
        gamma, gm = self.gamma, self.gamma - 1.0
        radius = self.wall.r[-1]
        points = []
        for k, (m, f, g) in enumerate(zip(self.mass, self.axial, self.radial)):
            area = 0.5 * radius * radius * (self.edges[k + 1] ** 2 - self.edges[k] ** 2)
            v = g / m
            a_quadratic = (gamma + 1.0) / (2.0 * gm)
            b = gamma / gm * f / m
            u = (b + sqrt(b * b + 4.0 * a_quadratic * (0.5 * v * v - self.enthalpy))) / (2.0 * a_quadratic)
            square = gm * (self.enthalpy - 0.5 * (u * u + v * v))
            mach = hypot(u, v) / sqrt(square)
            pressure = (f - m * u) / area
            total = pressure * gamma * (1.0 + 0.5 * gm * mach * mach) ** (gamma / gm)
            points.append(ExitFlowPoint(0.5 * (self.edges[k] + self.edges[k + 1]), mach,
                                        degrees(atan2(v, u)), min(total, 1.0)))
        return tuple(points)


def _at_radius(profile: tuple[ExitFlowPoint, ...], radius: float) -> ExitFlowPoint:
    """Linear interpolation between cell centres."""
    for inner, outer in pairwise(profile):
        if radius <= outer.radius_ratio:
            share = max(0.0, (radius - inner.radius_ratio) / (outer.radius_ratio - inner.radius_ratio))
            return ExitFlowPoint(radius, *(
                getattr(inner, name) + share * (getattr(outer, name) - getattr(inner, name))
                for name in ("mach", "flow_angle_deg", "total_pressure_ratio")))
    return profile[-1]


def _samples(coarse: tuple[ExitFlowPoint, ...], fine: tuple[ExitFlowPoint, ...]) -> tuple[ExitFlowSample, ...]:
    """Local values of the finer grid and the error that the coarser one suggests."""
    samples = []
    for radius in _SAMPLE_RADII:
        point = _at_radius(fine, radius)
        error = two_grids(_at_radius(coarse, radius).mach, point.mach, factor=_LOCAL_ERROR_FACTOR,
                          floor=_LOCAL_ERROR_FLOOR)
        samples.append(ExitFlowSample(radius, point.mach, error, point.flow_angle_deg, point.total_pressure_ratio))
    return tuple(samples)


def _interpolated(log: list[tuple[float, float]], position: float) -> float:
    """Wall pressure between two steps of the march."""
    k = bisect_right(log, position, key=lambda entry: entry[0])
    if k == 0:
        return log[0][1]
    if k == len(log):
        return log[-1][1]
    (x0, p0), (x1, p1) = log[k - 1], log[k]
    return p0 + (p1 - p0) * (position - x0) / (x1 - x0)


def _wall_samples(marches: tuple[_March, _March], positions: tuple[float, ...],
                  gamma: float) -> tuple[WallPressureSample, ...]:
    """Pressure on the wall at ``positions`` over the throat radius."""
    coarse, fine = marches
    samples = []
    for position in positions:
        value = _interpolated(fine.wall_pressure, position)
        error = two_grids(_interpolated(coarse.wall_pressure, position), value, factor=_WALL_ERROR_FACTOR,
                          floor=_WALL_ERROR_FLOOR)
        area = fine.wall.radius(position) ** 2
        mach = mach_from_isentropic("area_ratio_supersonic", area, gamma) if area > 1.0 else 1.0
        samples.append(WallPressureSample(position * fine.wall.scale, area, value, error,
                                          (1.0 + 0.5 * (gamma - 1.0) * mach * mach) ** (-gamma / (gamma - 1.0))))
    return tuple(samples)


def _start_area_ratio(gamma: float) -> float:
    """Area of the starting flow over its sonic area."""
    return ((2.0 / (gamma + 1.0)) * (1.0 + 0.5 * (gamma - 1.0) * _START_MACH ** 2)) ** (
        (gamma + 1.0) / (2.0 * (gamma - 1.0))) / _START_MACH


@lru_cache(maxsize=64)
def _marches(contour: NozzleContour, gamma: float, cells: int) -> tuple[_March, _March]:
    """The coarser and the finer grid, marched to the exit."""
    coarse, fine = _March(contour, gamma, cells // 2), _March(contour, gamma, cells)
    coarse.run()
    fine.run()
    return coarse, fine


@lru_cache(maxsize=64)
def _solve(contour: NozzleContour, gamma: float, cells: int) -> ContourFlow:
    coarse, fine = _marches(contour, gamma, cells)
    mach = mach_from_isentropic("area_ratio_supersonic",
                                fine.wall.r[-1] ** 2 * _start_area_ratio(gamma), gamma)
    square = 1.0 / (1.0 + 0.5 * (gamma - 1.0) * mach * mach)
    speed = mach * sqrt(square)
    ideal = speed + square / (gamma * speed)
    values = [march.impulse() / ideal for march in (coarse, fine)]
    first, profile = coarse.profile(), fine.profile()
    flow = fsum(fine.mass)
    means = [fsum(m * point.mach for m, point in zip(march.mass, points)) / fsum(march.mass)
             for march, points in ((coarse, first), (fine, profile))]
    return ContourFlow(
        divergence_efficiency=2.0 * values[1] - values[0], divergence_efficiency_error=abs(values[1] - values[0]),
        grid_difference=values[1] - values[0], one_dimensional_exit_mach=mach,
        mean_exit_mach=2.0 * means[1] - means[0], mean_exit_mach_error=0.5 * abs(means[1] - means[0]),
        exit_samples=_samples(first, profile), exit_mach_axis=profile[0].mach, exit_mach_wall=profile[-1].mach,
        mean_exit_angle_deg=fsum(m * abs(point.flow_angle_deg) for m, point in zip(fine.mass, profile)) / flow,
        mean_total_pressure_ratio=fsum(m * point.total_pressure_ratio
                                       for m, point in zip(fine.mass, profile)) / flow,
        minimum_total_pressure_ratio=min(point.total_pressure_ratio for point in profile),
        exit_profile=profile,
        wall_samples=_wall_samples((coarse, fine), tuple(part * fine.wall.x[-1] for part in _WALL_PARTS), gamma),
        radial_cells=cells)


def _checked(contour: NozzleContour, gamma: float, radial_cells: int) -> tuple[float, int]:
    if not isinstance(contour, NozzleContour):
        raise DomainError("contour must be a NozzleContour.", field="contour")
    exponent = real(gamma, "gamma")
    if not 1.05 <= exponent <= 1.67:
        raise DomainError("gamma must be from 1.05 to 1.67.", field="gamma")
    cells = integer(radial_cells, "radial_cells")
    if not 16 <= cells <= 400 or cells % 2:
        raise DomainError("radial_cells must be an even number from 16 to 400.", field="radial_cells")
    if contour.area_ratio < 1.05:
        raise DomainError("The flow solution needs an area ratio of at least 1.05.", field="contour",
                          details={"area_ratio": contour.area_ratio})
    return exponent, cells


@numeric_range_guard("contour")
def solve_contour_flow(contour: NozzleContour, gamma: float, *, radial_cells: int = 32) -> ContourFlow:
    """Inviscid axisymmetric flow through the diverging section of a contour.

    Parameters
    ----------
    contour : NozzleContour
        Any contour of this package with an exit area ratio of at least 1.05.
    gamma : float
        Ratio of specific heats used for the contour, 1.05 to 1.67.
    radial_cells : int, optional
        Cells of the finer grid, an even number from 16 to 400. The run time
        grows with its square; the default takes about 0.1 s.

    Returns
    -------
    ContourFlow

    Raises
    ------
    DomainError
        If the contour has no diverging section or an argument is out of range.
    ConvergenceError
        If the axial flow becomes subsonic behind an internal shock
        (``contour_flow_subsonic``); such a contour has no marching solution.

    References
    ----------
    .. [1] KURGANOV-TADMOR-2000. A. Kurganov and E. Tadmor, J. Computational
           Physics 160(1), 241-282, 2000, doi:10.1006/jcph.2000.6459.
    """
    exponent, cells = _checked(contour, gamma, radial_cells)
    return _solve(contour, exponent, cells)


@numeric_range_guard("contour")
def contour_wall_pressure(contour: NozzleContour, gamma: float, positions_m: Sequence[float], *,
                          radial_cells: int = 32) -> tuple[WallPressureSample, ...]:
    """Static pressure on the wall at given distances behind the throat.

    Parameters
    ----------
    contour, gamma, radial_cells
        As for :func:`solve_contour_flow`; both use the same march.
    positions_m : sequence of float
        Distances from the throat along the axis, from 0 to the length of the
        diverging section.

    Returns
    -------
    tuple of WallPressureSample

    Raises
    ------
    DomainError
        If a position lies outside the diverging section.
    ConvergenceError
        As for :func:`solve_contour_flow`.

    Notes
    -----
    The march starts with flat, axial flow at Mach 1.05 in the throat plane. In a
    real throat the sonic line is curved and the gas at the wall is already
    faster, so the values within about a quarter of a throat radius belong to
    the start and not to the nozzle.

    References
    ----------
    .. [1] KURGANOV-TADMOR-2000. A. Kurganov and E. Tadmor, J. Computational
           Physics 160(1), 241-282, 2000, doi:10.1006/jcph.2000.6459.
    """
    exponent, cells = _checked(contour, gamma, radial_cells)
    wall = _Wall(contour)
    positions = tuple(real(value, "positions_m") / wall.scale for value in positions_m)
    if any(not 0.0 <= value <= wall.x[-1] * (1.0 + 1e-12) for value in positions):
        raise DomainError("Positions must lie between the throat and the exit.", field="positions_m",
                          details={"diverging_length_m": wall.x[-1] * wall.scale})
    return _wall_samples(_marches(contour, exponent, cells), positions, exponent)


@dataclass(frozen=True, slots=True)
class OptimumBell:
    """Parabolic bell whose wall angles give the most thrust for its length.

    Attributes
    ----------
    contour : NozzleContour
    throat_angle_deg, exit_angle_deg : float
        Wall angles behind the throat and at the exit, to half a degree.
    flow : ContourFlow
        Flow through the contour.
    evaluations : int
        Flow solutions used by the search.
    """

    contour: NozzleContour
    throat_angle_deg: float
    exit_angle_deg: float
    flow: ContourFlow
    evaluations: int


@numeric_range_guard("contour")
def optimize_bell_angles(*, throat_area_m2: float, area_ratio: float, gamma: float, length_fraction: float = 0.8,
                         chamber_radius_ratio: float = 2.5, station_count: int = 121) -> OptimumBell:
    """Wall angles of the parabolic bell with the largest vacuum thrust for its length and area ratio.

    A pattern search over the two angles, from 15 to 40 degrees behind the
    throat and from 0 to 20 degrees at the exit. The thrust is flat near the
    optimum: one degree changes it by less than 0.05 %, so the angles are found
    to half a degree and no closer.

    Parameters
    ----------
    throat_area_m2, area_ratio, gamma, length_fraction, chamber_radius_ratio, station_count
        As for :func:`~rocket_propulsion.geometry.rao.generate_rao_contour`;
        ``area_ratio`` at least 1.5.

    Returns
    -------
    OptimumBell

    References
    ----------
    .. [1] RAO-1958. G. V. R. Rao, "Exhaust Nozzle Contour for Optimum Thrust",
           Jet Propulsion 28(6), 377-382, 1958. doi:10.2514/8.7324
    """
    if real(area_ratio, "area_ratio") < 1.5:
        raise DomainError("The search needs an area ratio of at least 1.5.", field="area_ratio")
    found: dict[tuple[float, float], float] = {}

    def bell(angles: tuple[float, float]) -> NozzleContour:
        return generate_rao_contour(
            throat_area_m2=throat_area_m2, area_ratio=area_ratio, gamma=gamma, length_fraction=length_fraction,
            throat_angle_deg=angles[0], exit_angle_deg=angles[1], chamber_radius_ratio=chamber_radius_ratio,
            station_count=station_count)

    def thrust(angles: tuple[float, float]) -> float:
        if angles not in found:
            found[angles] = 0.0
            if 15.0 <= angles[0] <= 40.0 and 0.0 <= angles[1] <= min(20.0, angles[0] - 2.0):
                try:
                    found[angles] = solve_contour_flow(bell(angles), gamma, radial_cells=24).divergence_efficiency
                except DomainError as error:
                    if error.code != "invalid_rao_control_point":
                        raise
                except ConvergenceError:
                    pass
        return found[angles]

    best = max(((float(throat), float(end)) for throat in (20, 27, 34) for end in (4, 9, 14)), key=thrust)
    for step in (4.0, 2.0, 1.0, 0.5):
        moving = True
        while moving:
            around = [(best[0] + a * step, best[1] + b * step) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]
            following = max(around, key=thrust)
            moving = thrust(following) > thrust(best)
            if moving:
                best = following
    if thrust(best) == 0.0:
        raise ConvergenceError("No parabolic bell of this length could be computed.", code="contour_flow_failed",
                               field="length_fraction")
    contour = bell(best)
    return OptimumBell(contour, best[0], best[1], solve_contour_flow(contour, gamma),
                       sum(value > 0.0 for value in found.values()))
