"""Turbulent boundary layer along a cooled chamber and nozzle, from its differential equations.

Bartz's formula gives the heat flux of a rocket nozzle from local conditions. The layer that carries the heat remembers
more than that: how thick it entered, how strongly the flow accelerates it, how the wall temperature changed upstream.
This module solves the layer itself. It returns heat flux and shear, and the thicknesses from which the loss of thrust
follows.

Equations
---------
Steady, axisymmetric, thin compared with the radius of curvature of the wall, with an eddy viscosity ``mu_t`` and a
turbulent Prandtl number [1]_ (Eqs. (4a)-(5b)), and the energy equation for the total enthalpy ``I = h + u^2/2`` [2]_
(Eq. (2.15)). ``y`` is the distance from the wall, ``r = r_w - y cos(phi)``. With the transformed distance

    eta = (1 / D) int_0^y (r / r_w) (rho / rho_e) dy,        F = u / u_e = df / deta,

the mass flow between the wall and ``eta`` is ``2 pi M f`` with ``M = rho_e u_e r_w D``, and the equations are

    (1/M) d(M F^2)/ds - d[(Psi_s / M) F]/deta + (u_e' / u_e) (F^2 - rho_e/rho) = d/deta[N F_eta],
    (1/M) d(M F I)/ds - d[(Psi_s / M) I]/deta = d/deta[N_h I_eta + (N - N_h) u_e^2 F F_eta],

with ``Psi = M f``, ``N = (r/r_w)^2 rho (mu + mu_t) / (rho_e^2 u_e D^2)`` and
``N_h = (r/r_w)^2 rho (mu/Pr + mu_t/Pr_t) / (rho_e^2 u_e D^2)``. ``D(s)`` is any positive length. The Levy-Lees
coordinates of [1]_ are the case ``D = sqrt(2 xi) / (rho_e u_e r_w)``; here ``D`` follows the thickness of the layer, so
that a fixed grid in ``eta`` always covers it.

Closures
--------
``"mixing_length"`` is that of STAN5 [2]_: ``mu_t = rho l^2 |du/dy|`` with ``l = kappa y [1 - exp(-y+/A+)]`` near the wall
and ``l = lambda delta_99`` outside. ``A+`` grows when the flow accelerates (Eq. (2.24)) and follows with a lag
(Eq. (2.25)); a strong acceleration makes the layer laminar again. The turbulent Prandtl number varies across the layer
(Eq. (2.37)). ``"two_layer"`` is the eddy viscosity of [1]_ (Eqs. (16a)-(18)) with a constant ``A+`` and
``Pr_t = 0.95``; it knows nothing of the acceleration. ``"laminar"`` switches the turbulence off. No constant was changed.

The closures measure the depth ``y+`` of the sublayer in different units, and next to a very cold wall that matters more than
anything else in them. STAN5 takes the density at the wall and the local viscosity, ``y (tau_w/rho_w)^(1/2) / nu``. The two-layer model
takes both locally, ``y (tau_w/rho)^(1/2) / nu``. ``"two_layer_wall"`` takes both at the wall, ``y (tau_w/rho_w)^(1/2) / nu_w``, which [3]_
names as the alternative (p. 20). At a wall of 0.2 times the temperature of the gas the friction of a plate comes out 0.67, 0.80 and 1.06 times that
of Van Driest's theory. ``docs/NOZZLE_BOUNDARY_LAYER.md`` compares all three with a nozzle and two chambers.

Numerics
--------
Three-level backward differences along the wall and finite volumes across it, both of second order. Momentum and
continuity are solved together by Newton's method and one elimination from the outer edge to the wall; temperature,
properties and mixing length follow in the same iteration until nothing changes by more than 1e-9.

References
----------
.. [1] NASA-TM-83207. J. E. Harris and D. K. Blanchard, "Computer Program for Solving Laminar, Transitional, or
       Turbulent Compressible Boundary-Layer Equations for Two-Dimensional and Axisymmetric Flow", NASA TM 83207,
       1982, pp. 8-17. https://ntrs.nasa.gov/citations/19830024829
.. [2] NASA-CR-2742-STAN5. M. E. Crawford and W. M. Kays, "STAN5 - A Program for Numerical Computation of
       Two-Dimensional Internal and External Boundary Layer Flows", NASA CR-2742, 1976, pp. 10-24.
       https://ntrs.nasa.gov/citations/19770009347
.. [3] NASA-TR-R-368-HARRIS-1971. J. E. Harris, NASA TR R-368, 1971, p. 20.
       https://ntrs.nasa.gov/citations/19710022688
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from math import atan2, erf, exp, fsum, hypot, inf, isfinite, log, pi, sqrt
from typing import Any, NamedTuple

from rocket_propulsion.core.constants import STANDARD_GRAVITY_M_S2
from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.numerics import monotone_slopes
from rocket_propulsion.core.validation import integer, real, real_tuple, text
from rocket_propulsion.heat_transfer.layer_gas import (
    Expansion,
    LayerGas,
    PropertySlice,
    cubic_interpolation,
    expand,
)

__all__ = ["CLOSURES", "MEASURED_OVER_COMPUTED", "LayerEdge", "LayerLoss", "LayerStation", "NozzleLayer", "layer_loss", "nozzle_edge",
           "solve_nozzle_layer", "thickness_behind_cylinder"]

CLOSURES = ("mixing_length", "two_layer", "two_layer_wall", "laminar")

#: Constants of STAN5: von Karman (p. 12), outer mixing length (2.26), sublayer (2.24), lag (2.25), Pr_t (2.37).
KAPPA, OUTER_LENGTH, SUBLAYER, LAG = 0.41, 0.085, 25.0, 4000.0
PRANDTL_FAR, PRANDTL_CONDUCTION = 0.86, 0.2
#: Constants k1 to k4 of TM 83207, p. 13, its default sublayer thickness and its turbulent Prandtl number, p. 14.
TWO_LAYER = (0.4, 0.0168, 5.0, 0.78)
TWO_LAYER_SUBLAYER, TWO_LAYER_PRANDTL = 26.0, 0.95
#: Below this share of the adiabatic wall temperature the closures with a local viscosity in the sublayer carry a warning (library choice; the
#: heated-air tests that support them reach down to 0.31).
COLD_WALL = 0.3

#: Range that holds the measured heat over the one computed with the default closure: heat loads of 27 tests with heated air and heat fluxes in front
#: of and at the throat of two chambers with oxygen and hydrogen (docs/NOZZLE_BOUNDARY_LAYER.md). Meant as the band of a design.
MEASURED_OVER_COMPUTED = (0.7, 1.35)

#: Library choices for a given wall: an interval is divided if it is this many times longer than one beside it, or if the wall turns this many times more
#: at one of its ends than at the other, and the cubic leaves the straight line by this share of the radius.
UNEVEN, STRAY = 4.0, 0.02
#: Most stations of a layer. A hundred to two hundred are usual, and a station costs about ten milliseconds.
MOST_STATIONS = 5000
#: Library choices of the march. The layer starts laminar at this Reynolds number of the momentum thickness, its edge is
#: kept near this place of the grid, and a step is at most this share of the distance run.
START_REYNOLDS, EDGE_PLACE, STEP_GROWTH = 60.0, 0.7, 0.12
#: A step whose layer reaches further than this on the grid is repeated on a wider one.
WIDEST_EDGE = 0.92
#: Largest cell across the layer, over the width of even cells.
WIDEST_CELL = 2.5
#: A step that changes the shear by more than this share is halved, at most so many times.
LARGEST_CHANGE, HALVINGS = 0.5, 12
TOLERANCE, SCOUT_TOLERANCE, ITERATIONS = 1.0e-9, 1.0e-4, 80
#: First cell in wall units that the grid aims at, and the largest one that is accepted.
FIRST_CELL, LARGEST_FIRST_CELL = 0.35, 1.0


@dataclass(frozen=True, slots=True)
class LayerEdge:
    """Flow at the outer edge of the layer, on the stations of the march.

    Attributes
    ----------
    x_m, distance_m, radius_m, cosine : tuple of float
        Axial position, length along the wall, wall radius and cosine of the wall angle.
    pressure_pa, enthalpy_j_kg, velocity_m_s, density_kg_m3, viscosity_pa_s : tuple of float
        State of the gas outside the layer.
    velocity_gradient_1_m : tuple of float
        ``(du_e/ds) / u_e``.
    expansion : Expansion
        Isentrope that the state lies on.
    """

    x_m: tuple[float, ...]
    distance_m: tuple[float, ...]
    radius_m: tuple[float, ...]
    cosine: tuple[float, ...]
    pressure_pa: tuple[float, ...]
    enthalpy_j_kg: tuple[float, ...]
    velocity_m_s: tuple[float, ...]
    density_kg_m3: tuple[float, ...]
    viscosity_pa_s: tuple[float, ...]
    velocity_gradient_1_m: tuple[float, ...]
    expansion: Expansion


@dataclass(frozen=True, slots=True)
class LayerStation:
    """Layer at one station of the wall.

    Attributes
    ----------
    x_m, distance_m, radius_m : float
        Axial position, length along the wall from its first station, and wall radius.
    pressure_pa, velocity_m_s : float
        At the edge of the layer.
    wall_temperature_k, adiabatic_wall_temperature_k : float
        Temperature of the wall, and the one at which no heat would flow, from the recovery factor ``Pr^(1/3)``. Where the
        wall takes no heat, the first one is the temperature that the solution gives it.
    heat_flux_w_m2 : float
        Heat into the wall.
    heat_transfer_coefficient_w_m2_k : float
        Heat flux over the difference of the two temperatures; 0 where the wall takes no heat.
    wall_shear_pa : float
        Shear at the wall.
    thickness_m, displacement_thickness_m, momentum_thickness_m, energy_thickness_m : float
        Distance to 99 % of the outer velocity, and the integral thicknesses with the weight ``r / r_w``. The displacement
        thickness of a layer on a cold wall can be negative.
    momentum_reynolds_number : float
        With the momentum thickness and the state at the edge.
    acceleration : float
        ``K = (mu_e / (rho_e u_e^2)) du_e/ds``; layers with ``K`` above about 3e-6 become laminar.
    first_cell : float
        Height of the first cell in wall units.
    """

    x_m: float
    distance_m: float
    radius_m: float
    pressure_pa: float
    velocity_m_s: float
    wall_temperature_k: float
    adiabatic_wall_temperature_k: float
    heat_flux_w_m2: float
    heat_transfer_coefficient_w_m2_k: float
    wall_shear_pa: float
    thickness_m: float
    displacement_thickness_m: float
    momentum_thickness_m: float
    energy_thickness_m: float
    momentum_reynolds_number: float
    acceleration: float
    first_cell: float


@dataclass(frozen=True, slots=True)
class NozzleLayer:
    """Solution of :func:`solve_nozzle_layer`.

    Attributes
    ----------
    stations : tuple of LayerStation
        From the first station of the wall to the last.
    heat_load_w : float
        Heat into the whole wall.
    energy_error : float
        Heat into the wall against the loss of enthalpy of the layer, relative to the heat that passes the wall in either
        direction. It measures the steps along the wall, because the equations across it conserve energy exactly.
    closure, chemistry : str
        Turbulence model, and behaviour of the composition.
    nodes : int
        Cells across the layer.
    warnings : tuple of WarningMessage
    """

    stations: tuple[LayerStation, ...]
    heat_load_w: float
    energy_error: float
    closure: str
    chemistry: str
    nodes: int
    warnings: tuple[WarningMessage, ...]

    def along(self, x_m: float, name: str) -> float:
        """Value of a field of the stations at an axial position, linear between them."""
        items = self.stations
        if x_m <= items[0].x_m:
            return float(getattr(items[0], name))
        for one, two in pairwise(items):
            if x_m <= two.x_m:
                weight = (x_m - one.x_m) / (two.x_m - one.x_m)
                return float((1.0 - weight) * getattr(one, name) + weight * getattr(two, name))
        return float(getattr(items[-1], name))


@dataclass(frozen=True, slots=True)
class LayerLoss:
    """What a layer costs a nozzle.

    Attributes
    ----------
    vacuum_specific_impulse_s, ideal_vacuum_specific_impulse_s : float
        One-dimensional nozzle with the layer, and without it.
    loss_s, efficiency : float
        Difference and ratio of the two.
    discharge_coefficient : float
        Mass flow with the layer over that without it; above one on a cold wall whose layer is denser than the flow.
    effective_area_ratio : float
        Area ratio of the flow outside the layer.
    """

    vacuum_specific_impulse_s: float
    ideal_vacuum_specific_impulse_s: float
    loss_s: float
    efficiency: float
    discharge_coefficient: float
    effective_area_ratio: float


# Edge of the layer ----------------------------------------------------------------------------------------------------


def nozzle_edge(gas: LayerGas, chamber_pressure_pa: float, x_m: Sequence[float], radius_m: Sequence[float], *,
                wall_pressure: Sequence[tuple[float, float]] | None = None, spacing: float = 0.06) -> LayerEdge:
    """Flow along a wall from its shape, one-dimensional or from a given wall pressure.

    Parameters
    ----------
    gas : LayerGas
        Gas of the nozzle; the same one is used in the layer.
    chamber_pressure_pa : float
        Pressure at rest.
    x_m, radius_m : sequence of float
        Wall from the injector or the nozzle inlet to the exit, at least four points with rising ``x_m``. The smallest
        radius is taken for the throat. A cubic joins the points. Where it would run away from the straight line, because their
        distances change by more than a factor of ``UNEVEN`` or because the wall has an edge, the straight line is taken.
    wall_pressure : sequence of pairs, optional
        Axial position and pressure over ``chamber_pressure_pa``, measured or from a flow solver. It may not rise along the
        wall. Without it the area ratio gives the pressure.
    spacing : float, default 0.06
        Largest distance between two stations over the local radius.

    Returns
    -------
    LayerEdge
    """
    xs, radii = real_tuple(x_m, "x_m"), real_tuple(radius_m, "radius_m")
    if len(xs) != len(radii) or len(xs) < 4:
        raise DomainError("The wall needs at least four points with a radius each.", field="x_m")
    if any(b <= a for a, b in pairwise(xs)) or min(radii) <= 0.0:
        raise DomainError("The axial positions must rise and the radii must be positive.", field="x_m")
    share = real(spacing, "spacing")
    if not 0.0 < share <= 0.5:
        raise DomainError("The spacing must lie between 0 and 0.5.", field="spacing")
    xs, radii = _graded(xs, radii)
    expansion = expand(gas, chamber_pressure_pa)
    narrowest = min(range(len(radii)), key=radii.__getitem__)
    length = [0.0]
    for (xa, ra), (xb, rb) in pairwise(zip(xs, radii, strict=True)):
        length.append(length[-1] + hypot(xb - xa, rb - ra))
    places = _stations(length, radii, narrowest, share)
    x_at, r_at = cubic_interpolation(length, xs, places), cubic_interpolation(length, radii, places)
    throat = radii[narrowest]
    if wall_pressure is None:
        levels = [expansion.place_of_area_ratio((r / throat) ** 2, s > length[narrowest])
                  for r, s in zip(r_at, places, strict=True)]
    else:
        table = sorted((real(x, "wall_pressure"), real(p, "wall_pressure")) for x, p in wall_pressure)
        if len(table) < 4 or any(not 0.0 < p < 1.0 for _, p in table) or any(
                b[1] > a[1] or b[0] <= a[0] for a, b in pairwise(table)):
            raise DomainError("The wall pressure needs four or more values between 0 and 1 that do not rise.",
                              field="wall_pressure")
        if table[0][0] > x_at[0] or table[-1][0] < x_at[-1]:
            raise DomainError("The wall pressure must cover the whole wall.", field="wall_pressure")
        levels = _monotone([x for x, _ in table], [-log(p) for _, p in table], x_at)
    states = [expansion.state(level) for level in levels]
    gradient = _slope(places, [log(state[2]) for state in states])
    cosine = [min(1.0, abs(value)) for value in _slope(places, x_at)]
    viscosity = []
    for pressure, enthalpy, _, _ in states:
        table_at = gas.at(pressure)
        viscosity.append(table_at.value(table_at.viscosity_pa_s, enthalpy))
    return LayerEdge(tuple(x_at), tuple(places), tuple(r_at), tuple(cosine), tuple(s[0] for s in states),
                     tuple(s[1] for s in states), tuple(s[2] for s in states), tuple(s[3] for s in states),
                     tuple(viscosity), tuple(gradient), expansion)


def thickness_behind_cylinder(gas: LayerGas, chamber_pressure_pa: float, *, length_m: float, radius_m: float, throat_radius_m: float,
                              wall_temperature_k: float, closure: str = "two_layer_wall") -> float:
    """Momentum thickness of the layer at the end of a cylindrical chamber, to begin a nozzle with that does not contain the cylinder.

    Parameters
    ----------
    gas : LayerGas
    chamber_pressure_pa : float
        Pressure at rest.
    length_m, radius_m : float
        Cylinder, from the injector to the first station of the nozzle.
    throat_radius_m : float
        Of the nozzle; it sets the velocity in the cylinder.
    wall_temperature_k : float
    closure : str, default "two_layer_wall"

    Returns
    -------
    float
        For ``inlet_momentum_thickness_m`` of :func:`solve_nozzle_layer`.
    """
    length, radius = real(length_m, "length_m"), real(radius_m, "radius_m")
    if length <= 0.0 or radius <= 0.0:
        raise DomainError("The cylinder needs a positive length and radius.", field="length_m")
    expansion = expand(gas, chamber_pressure_pa)
    ratio = (radius / real(throat_radius_m, "throat_radius_m"))**2
    if ratio <= 1.0:
        raise DomainError("The cylinder must be wider than the throat.", field="throat_radius_m")
    level = expansion.state(expansion.place_of_area_ratio(ratio, False))[0] / chamber_pressure_pa
    x = [length * k / 8.0 for k in range(9)]
    edge = nozzle_edge(gas, chamber_pressure_pa, x, [radius] * 9, wall_pressure=[(value, level) for value in x])
    return solve_nozzle_layer(gas, edge, wall_temperature_k, closure=closure).stations[-1].momentum_thickness_m


def _graded(xs: Sequence[float], radii: Sequence[float]) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """The wall with points added on the straight line where the cubic between two points runs away from it.

    That happens in an interval much longer than the one beside it, and beside an edge of the wall: where it turns at one end of the interval and hardly at
    the other. Everywhere else the cubic follows the curvature of the wall and stays.
    """
    x, r, k = list(xs), list(radii), 0

    def turn(i: int) -> float:
        """Angle by which the wall turns at a point; an end of the wall is taken to turn like the point after the next one."""
        i = 2 if i == 0 else len(x) - 3 if i == len(x) - 1 else i
        return abs(atan2(r[i + 1] - r[i], x[i + 1] - x[i]) - atan2(r[i] - r[i - 1], x[i] - x[i - 1]))

    while k < len(x) - 1:
        steps, turns = [x[i + 1] - x[i] for i in (k - 1, k + 1) if 0 <= i < len(x) - 1], (turn(k), turn(k + 1))
        middle, level = 0.5 * (x[k] + x[k + 1]), 0.5 * (r[k] + r[k + 1])
        if (x[k + 1] - x[k] > UNEVEN * min(steps) or max(turns) > UNEVEN * min(turns)) \
                and abs(cubic_interpolation(x, r, [middle])[0] - level) > STRAY * level:
            x.insert(k + 1, middle)
            r.insert(k + 1, level)
            k = max(k - 1, 0)
        else:
            k += 1
    return tuple(x), tuple(r)


def _stations(length: Sequence[float], radii: Sequence[float], narrowest: int, share: float) -> list[float]:
    """Places along the wall no further apart than ``share`` of the radius, with the throat and both ends."""
    found = [0.0]
    for first, last in ((0, narrowest), (narrowest, len(length) - 1)):
        if last <= first:
            continue
        start, end = length[first], length[last]
        # Stations at equal parts of int ds / r, so that their distance changes smoothly.
        weights = [0.0]
        for k in range(first, last):
            weights.append(weights[-1] + (length[k + 1] - length[k]) * 0.5 * (1.0 / radii[k] + 1.0 / radii[k + 1]))
        if weights[-1] / share > MOST_STATIONS:
            raise DomainError(f"The spacing asks for {weights[-1] / share:.3g} stations, more than {MOST_STATIONS}.", field="spacing")
        count = max(int(weights[-1] / share) + 1, 2)
        k = 0
        for part in range(1, count):
            wanted = weights[-1] * part / count
            while weights[k + 1] < wanted:
                k += 1
            inside = (wanted - weights[k]) / (weights[k + 1] - weights[k])
            found.append(length[first + k] + inside * (length[first + k + 1] - length[first + k]))
        found.append(end)
        if end == start:
            raise DomainError("Two points of the wall coincide.", field="x_m")
    return found


def _slope(x: Sequence[float], y: Sequence[float]) -> list[float]:
    """Derivative on uneven points: the parabola through three neighbours."""
    last = len(x) - 1

    def at(k: int) -> float:
        a, b, c = (0, 1, 2) if k == 0 else ((last - 2, last - 1, last) if k == last else (k - 1, k, k + 1))
        p, xa, xb, xc = x[k], x[a], x[b], x[c]
        return (y[a] * (2.0 * p - xb - xc) / ((xa - xb) * (xa - xc)) + y[b] * (2.0 * p - xa - xc) / ((xb - xa) * (xb - xc))
                + y[c] * (2.0 * p - xa - xb) / ((xc - xa) * (xc - xb)))

    return [at(k) for k in range(last + 1)]


def _monotone(x: Sequence[float], y: Sequence[float], places: Sequence[float]) -> list[float]:
    """Interpolation of a rising table without overshoot: cubic Hermite with the limited slopes of Fritsch and Butland."""
    h, slopes = [b - a for a, b in pairwise(x)], monotone_slopes(x, y)
    found, k = [], 0
    for place in places:
        while k < len(h) - 1 and x[k + 1] < place:
            k += 1
        t = min(max((place - x[k]) / h[k], 0.0), 1.0)
        found.append(y[k] * (1 + 2 * t) * (1 - t) ** 2 + h[k] * slopes[k] * t * (1 - t) ** 2
                     + y[k + 1] * t * t * (3 - 2 * t) + h[k] * slopes[k + 1] * t * t * (t - 1))
    return found


# March ----------------------------------------------------------------------------------------------------------------


@dataclass(slots=True)
class _Place:
    """Edge of the layer at one station of the march."""

    s: float
    radius: float
    cosine: float
    pressure: float
    velocity: float
    density: float
    viscosity: float
    gradient: float
    wall_enthalpy: float | None  #: None for a wall that takes no heat
    table: PropertySlice


@dataclass(slots=True)
class _Profile:
    """Layer at one station: what the march needs of it and what is reported."""

    place: _Place
    scale: float  #: M = rho_e u_e r_w D
    delta: float
    velocity: list[float]
    enthalpy: list[float]
    stream: list[float]
    shear: float
    heat: float
    displacement: float
    momentum: float
    energy: float
    thickness: float
    edge: float
    first_cell: float
    pressure_lag: float
    deficit: float  #: flux of missing enthalpy over 2 pi, W


class _Fluxes(NamedTuple):
    """Diffusivities in every cell, and the state of the gas at the nodes that they were taken from."""

    plain: list[float]  #: of momentum, for the work of the shear
    steep: list[float]  #: derivative of the momentum flux with respect to the slope of the velocity
    rest: list[float]  #: part of the momentum flux that the derivative counts too much
    heat: list[float]  #: of enthalpy
    density: list[float]
    viscosity: list[float]
    distance: list[float]
    pressure_lag: float


def _grid(cells: int, first: float) -> list[float]:
    """Nodes from 0 to 1 whose cells grow by a constant ratio from ``first`` until they are ``WIDEST_CELL / cells`` wide."""
    if cells * first >= 1.0:
        return [k / cells for k in range(cells + 1)]
    widest = WIDEST_CELL / cells

    def widths(ratio: float) -> list[float]:
        found = [first]
        for _ in range(cells - 1):
            found.append(min(found[-1] * ratio, widest))
        return found

    low, high = 1.0, 4.0
    for _ in range(200):
        ratio = 0.5 * (low + high)
        if fsum(widths(ratio)) > 1.0:
            high = ratio
        else:
            low = ratio
        if high - low < 1.0e-15:
            break
    nodes = [0.0]
    for width in widths(high):
        nodes.append(nodes[-1] + width)
    return [value / nodes[-1] for value in nodes]


def damping(pressure_gradient: float) -> float:
    """``1 / A+`` of the sublayer for ``P+ = mu_w (dp/ds) / (rho_w^2 u_tau^3)``: STAN5, Eq. (2.24) without transpiration."""
    slope = 4.25 if pressure_gradient <= 0.0 else 2.9
    return max(0.0, 1.0 + 7.1 * slope * pressure_gradient) / SUBLAYER


def turbulent_prandtl(peclet: float) -> float:
    """Turbulent Prandtl number over the turbulent Peclet number ``(mu_t / mu) Pr``: STAN5, Eq. (2.37)."""
    root = sqrt(1.0 / PRANDTL_FAR)
    x = PRANDTL_CONDUCTION * peclet
    if x < 1.0e-9:
        return 2.0 * PRANDTL_FAR
    return 1.0 / (0.5 * root * root + root * x - x * x * (1.0 - exp(-root / x)))


class _March:
    """Steps of the layer along the wall on a fixed grid across it."""

    def __init__(self, total: float, unit: float, nodes: list[float], closure: str, prandtl: float | None,
                 tolerance: float = TOLERANCE) -> None:
        self.total, self.unit, self.nodes, self.closure, self.prandtl = total, unit, nodes, closure, prandtl
        self.tolerance = tolerance
        self.cells = [0.0] + [b - a for a, b in pairwise(nodes)]
        last = len(nodes) - 1
        self.width = [0.0] + [0.5 * (nodes[k + 1] - nodes[k - 1]) for k in range(1, last)] + [0.0]
        self.last = last

    def start(self, place: _Place, thickness: float, edge: float) -> _Profile:
        """Laminar profile of Pohlhausen with a momentum thickness; its edge stands at ``edge`` of the grid."""
        z = [min(eta / edge, 1.0) for eta in self.nodes]
        velocity = [2.0 * v - 2.0 * v**3 + v**4 for v in z]
        wall = 0.0 if place.wall_enthalpy is None else (place.wall_enthalpy - self.total) / self.unit
        enthalpy = [wall * (1.0 - v) for v in velocity]
        share = self._integral([v * (1.0 - v) for v in velocity])
        fluxes = self._fluxes(place, thickness / share, velocity, enthalpy, False, lambda *_: 0.0)
        return self._finish(place, thickness / share, velocity, enthalpy, self._stream(velocity), fluxes)

    def _integral(self, values: Sequence[float]) -> float:
        cells = self.cells
        return 0.5 * fsum(cells[k] * (values[k] + values[k - 1]) for k in range(1, self.last + 1))

    def _stream(self, velocity: Sequence[float]) -> list[float]:
        found = [0.0]
        for k in range(1, self.last + 1):
            found.append(found[-1] + 0.5 * self.cells[k] * (velocity[k] + velocity[k - 1]))
        return found

    # Properties and turbulence .........................................................................................

    def _properties(self, place: _Place, velocity: list[float], enthalpy: list[float]
                    ) -> tuple[list[float], list[float], list[float]]:
        """Density, viscosity and Prandtl number at the nodes."""
        table, total, unit, half = place.table, self.total, self.unit, 0.5 * place.velocity**2
        first, inverse, top, pressure = table.first, 1.0 / table.step, len(table.temperature_k) - 2, place.pressure
        flow, viscous, prandtl = table.flow_energy_j_kg, table.viscosity_pa_s, table.prandtl_number
        density, viscosity, number = [], [], []
        for u, g in zip(velocity, enthalpy, strict=True):
            x = (total + unit * g - half * u * u - first) * inverse
            # A trial profile can leave the table; the solution is checked in _finish.
            x = min(max(x, 0.0), top + 1.0)
            k = min(int(x), top)
            x -= k
            a, b, c = flow[k], viscous[k], prandtl[k]
            density.append(pressure / (a + x * (flow[k + 1] - a)))
            viscosity.append(b + x * (viscous[k + 1] - b))
            number.append(c + x * (prandtl[k + 1] - c))
        return density, viscosity, number

    def _distance(self, place: _Place, delta: float, density: list[float]) -> tuple[list[float], list[float]]:
        """Distance from the wall and ``r / r_w`` at the nodes."""
        cells, outer = self.cells, place.density
        volume, sum_, before = [0.0], 0.0, outer / density[0]
        for k in range(1, self.last + 1):
            here = outer / density[k]
            sum_ += 0.5 * cells[k] * (before + here)
            volume.append(sum_)
            before = here
        curve = 2.0 * place.cosine * delta / place.radius
        if curve * sum_ >= 0.96:
            raise ConvergenceError("The boundary layer fills the nozzle.", code="layer_fills_nozzle")
        ratio = [sqrt(1.0 - curve * v) for v in volume]
        return [2.0 * delta * v / (1.0 + t) for v, t in zip(volume, ratio, strict=True)], ratio

    def _mixing(self, place: _Place, delta: float, velocity: list[float], state: tuple[list[float], ...],
                distance: list[float], shear: float, lagged: Callable[[float, float, float], float]
                ) -> tuple[list[float], float]:
        """Eddy viscosity over ``|F_eta|`` in every cell, and the lagged pressure gradient."""
        density, viscosity, _ = state
        nodes, last = self.nodes, self.last
        friction = sqrt(max(shear, 1.0e-300) / density[0])
        kinematic = viscosity[0] / density[0]
        slope = place.velocity * place.density
        gradient = -kinematic * slope * place.gradient * place.velocity / (density[0] * friction**3)
        effective = lagged(gradient, friction, kinematic)
        momentum = delta * self._integral([v * (1.0 - v) for v in velocity])
        limit = 0.99 if self.closure == "mixing_length" else 0.995
        thickness = self._edge(velocity, distance, limit)
        factor = place.velocity / (place.density * delta)
        found = [0.0]
        if self.closure == "mixing_length":
            inverse = damping(effective)
            reynolds = max(slope * momentum / place.viscosity, 1.0)
            outer = max(OUTER_LENGTH, 2.942 * OUTER_LENGTH * reynolds**-0.125) * thickness
            switch = outer / KAPPA
            for k in range(1, last + 1):
                low, high = distance[k - 1], distance[k]
                rho, mu = 0.5 * (density[k] + density[k - 1]), 0.5 * (viscosity[k] + viscosity[k - 1])
                square = outer * outer
                if low < switch:
                    y = 0.5 * (low + high)
                    length = KAPPA * y * (1.0 - exp(-y * friction * rho / mu * inverse))
                    # In a thin layer the length jumps where the outer law begins; its cell takes a share of both.
                    part = 1.0 if high <= switch else (switch - low) / (high - low)
                    square = part * length * length + (1.0 - part) * square
                found.append(rho * rho * square * factor)
            return found, effective
        k1, k2, k3, k4 = TWO_LAYER
        displacement = fsum((distance[k] - distance[k - 1]) * (1.0 - 0.5 * (velocity[k] + velocity[k - 1])) for k in range(1, last + 1))
        inside, at_the_wall = True, self.closure == "two_layer_wall"
        for k in range(1, last + 1):
            y, rho, mu = 0.5 * (distance[k] + distance[k - 1]), 0.5 * (density[k] + density[k - 1]), 0.5 * (viscosity[k] + viscosity[k - 1])
            steep = abs(velocity[k] - velocity[k - 1]) / (nodes[k] - nodes[k - 1])
            depth = y * friction / kinematic if at_the_wall else y * sqrt(max(shear, 0.0) * rho) / mu
            length = k1 * y * (1.0 - exp(-depth / TWO_LAYER_SUBLAYER))
            inner = rho * rho * length * length * factor
            wake = rho * k2 * place.velocity * displacement * 0.5 * (1.0 - erf(k3 * (y / thickness - k4)))
            # The inner law holds up to the first cell where it exceeds the outer one.
            inside = inside and inner * steep <= wake
            found.append(inner if inside else wake / max(steep, 1.0e-12))
        return found, effective

    def _edge(self, velocity: list[float], position: Sequence[float], limit: float) -> float:
        """Place where the velocity reaches a share of the outer one."""
        for k in range(1, self.last + 1):
            if velocity[k] >= limit:
                return position[k - 1] + (position[k] - position[k - 1]) * (limit - velocity[k - 1]) / (velocity[k] - velocity[k - 1])
        return position[-1]

    def _extent(self, velocity: list[float], enthalpy: list[float]) -> float:
        """Outermost place of the grid where velocity or enthalpy still differ by 1 % from the outer flow."""
        warm = max(0.01 * max(map(abs, enthalpy)), 0.001)
        beyond = 0.0
        for k in range(self.last - 1, 0, -1):
            here = max(abs(1.0 - velocity[k]) / 0.01, abs(enthalpy[k]) / warm)
            if here > 1.0:
                return self.nodes[k] + (self.nodes[k + 1] - self.nodes[k]) * (here - 1.0) / (here - beyond)
            beyond = here
        return self.nodes[1]

    def _fluxes(self, place: _Place, delta: float, velocity: list[float], enthalpy: list[float], mixing: bool,
                lagged: Callable[[float, float, float], float]) -> _Fluxes:
        """What carries momentum and enthalpy across the layer."""
        state = self._properties(place, velocity, enthalpy)
        density, viscosity, number = state
        distance, ratio = self._distance(place, delta, density)
        cells, last = self.cells, self.last
        unit = place.density**2 * place.velocity * delta**2
        weight = [t * t * rho for t, rho in zip(ratio, density, strict=True)]
        product = [w * mu for w, mu in zip(weight, viscosity, strict=True)]
        plain, steep, rest, heat = [0.0], [0.0], [0.0], [0.0]
        if not mixing:
            for k in range(1, last + 1):
                value = 0.5 * (product[k] + product[k - 1]) / unit
                plain.append(value)
                steep.append(value)
                rest.append(0.0)
                heat.append(value / (0.5 * (number[k] + number[k - 1])))
            return _Fluxes(plain, steep, rest, heat, density, viscosity, distance, 0.0)
        shear = viscosity[0] * density[0] * place.velocity * (velocity[1] - velocity[0]) / (cells[1] * place.density * delta)
        eddy, effective = self._mixing(place, delta, velocity, state, distance, shear, lagged)
        given = self.prandtl if self.prandtl is not None else (TWO_LAYER_PRANDTL if self.closure.startswith("two_layer") else None)
        root, share = sqrt(1.0 / PRANDTL_FAR), PRANDTL_CONDUCTION
        half = 0.5 * root * root
        for k in range(1, last + 1):
            value = 0.5 * (product[k] + product[k - 1]) / unit
            mean, bend = 0.5 * (number[k] + number[k - 1]), (velocity[k] - velocity[k - 1]) / cells[k]
            turbulent = eddy[k] * abs(bend) * 0.5 * (ratio[k] + ratio[k - 1])
            added = 0.5 * (weight[k] + weight[k - 1]) / unit * turbulent
            plain.append(value + added)
            if self.closure == "mixing_length":
                steep.append(value + 2.0 * added)
                rest.append(added * bend)
            else:
                steep.append(value + added)
                rest.append(0.0)
            if given is None:
                x = share * turbulent * mean / (0.5 * (viscosity[k] + viscosity[k - 1]))
                inverse = half + root * x - x * x * (1.0 - exp(-root / x)) if x > 1.0e-9 else half
            else:
                inverse = 1.0 / given
            heat.append(value / mean + added * inverse)
        return _Fluxes(plain, steep, rest, heat, density, viscosity, distance, effective)

    # One step ..........................................................................................................

    def step(self, place: _Place, before: _Profile, earlier: _Profile | None, delta: float, mixing: bool) -> _Profile:
        """Solve the layer at the next station."""
        h1 = place.s - before.place.s
        if earlier is None:
            a0, a1, a2 = 1.0 / h1, -1.0 / h1, 0.0
            earlier = before
        else:
            h2 = before.place.s - earlier.place.s
            a0, a1, a2 = (2.0 * h1 + h2) / (h1 * (h1 + h2)), -(h1 + h2) / (h1 * h2), h1 / (h2 * (h1 + h2))
        last, cells, width = self.last, self.cells, self.width
        scale = place.density * place.velocity * place.radius * delta
        b1, b2 = a1 * before.scale / scale, a2 * earlier.scale / scale
        flow = [b1 * x * x + b2 * y * y for x, y in zip(before.velocity, earlier.velocity, strict=True)]
        store = [b1 * x * g + b2 * y * e for x, g, y, e in zip(before.velocity, before.enthalpy, earlier.velocity,
                                                               earlier.enthalpy, strict=True)]
        stream0 = [b1 * x + b2 * y for x, y in zip(before.stream, earlier.stream, strict=True)]
        lag0 = before.pressure_lag

        def lagged(gradient: float, friction: float, kinematic: float) -> float:
            return gradient + (lag0 - gradient) * exp(-friction * h1 / (kinematic * LAG))

        # Start from the last two stations, continued linearly unless that turns the flow around next to the wall.
        far_on = h1 / (before.place.s - earlier.place.s) if earlier is not before else 0.0
        if any(x + far_on * (x - y) < 0.5 * x for x, y in zip(before.velocity, earlier.velocity, strict=True)):
            far_on = 0.0
        velocity, stream, enthalpy = ([x + far_on * (x - y) for x, y in zip(one, two, strict=True)] for one, two in (
            (before.velocity, earlier.velocity), (before.stream, earlier.stream), (before.enthalpy, earlier.enthalpy)))
        wall = None if place.wall_enthalpy is None else (place.wall_enthalpy - self.total) / self.unit
        if wall is not None:
            enthalpy[0] = wall
        push, work_unit = place.gradient, place.velocity**2 / self.unit
        kept: tuple[list[float], list[float]] | None = None
        for _ in range(ITERATIONS):
            guess = velocity + enthalpy
            fluxes = self._fluxes(place, delta, velocity, enthalpy, mixing, lagged)
            plain, heat = fluxes.plain, fluxes.heat
            velocity, stream = self._momentum(a0, push, flow, stream0, velocity, stream, fluxes.steep, fluxes.rest,
                                              [place.density / rho for rho in fluxes.density])
            carried = [a0 * f + p for f, p in zip(stream, stream0, strict=True)]
            work = [0.0] + [0.5 * (plain[k] - heat[k]) * work_unit * (velocity[k] ** 2 - velocity[k - 1] ** 2) / cells[k]
                            for k in range(1, last + 1)]
            lower, middle, upper, right = [0.0], [1.0], [0.0], [0.0]
            if wall is None:
                # The half cell at the wall: what is stored there comes through its outer side.
                rate = heat[1] / cells[1]
                middle[0], upper[0], right[0] = rate, -rate, work[1]
            else:
                right[0] = wall
            for k in range(1, last):
                out, into = 0.5 * (carried[k] + carried[k + 1]), 0.5 * (carried[k] + carried[k - 1])
                far, near = heat[k + 1] / cells[k + 1], heat[k] / cells[k]
                lower.append(0.5 * into - near)
                middle.append(width[k] * a0 * velocity[k] - 0.5 * out + 0.5 * into + far + near)
                upper.append(-0.5 * out - far)
                right.append(-width[k] * store[k] + work[k + 1] - work[k])
            enthalpy = _tridiagonal(lower, middle, upper, right)
            reached = velocity + enthalpy
            residual = [a - b for a, b in zip(reached, guess, strict=True)]
            largest = max(map(abs, residual))
            if largest < self.tolerance:
                break
            if not largest < 1.0e3:
                raise ConvergenceError("The iteration of the boundary layer diverged.", code="layer_not_converged")
            if kept is not None:
                # Secant through the last two rounds: the part of the residual that repeats itself is taken out.
                step_of = [a - b for a, b in zip(residual, kept[1], strict=True)]
                size = fsum(value * value for value in step_of)
                share = fsum(a * b for a, b in zip(residual, step_of, strict=True)) / size if size else 0.0
                if abs(share) < 1.5:
                    mixed = [a - share * (a - b) for a, b in zip(reached, kept[0], strict=True)]
                    velocity, enthalpy = mixed[:last + 1], mixed[last + 1:]
                    stream = self._stream(velocity)
            kept = reached, residual
        else:
            raise ConvergenceError(f"The boundary layer did not converge {place.s:.4g} m along the wall.",
                                   code="layer_not_converged")
        return self._finish(place, delta, velocity, enthalpy, stream,
                            self._fluxes(place, delta, velocity, enthalpy, mixing, lagged))

    def _momentum(self, a0: float, push: float, flow: list[float], stream0: list[float], velocity: list[float],
                  stream: list[float], steep: list[float], rest: list[float], volume: list[float]
                  ) -> tuple[list[float], list[float]]:
        """One Newton step for velocity and stream function together, eliminated from the edge to the wall."""
        last, cells, width = self.last, self.cells, self.width
        carried = [a0 * f + p for f, p in zip(stream, stream0, strict=True)]
        ahead, along, fixed = [0.0] * (last + 1), [0.0] * (last + 1), [0.0] * (last + 1)
        fixed[last] = 1.0
        for k in range(last - 1, 0, -1):
            hp, hm, u = cells[k + 1], cells[k], velocity[k]
            out, into = 0.5 * (carried[k] + carried[k + 1]), 0.5 * (carried[k] + carried[k - 1])
            up, um = 0.5 * (u + velocity[k + 1]), 0.5 * (u + velocity[k - 1])
            far, near, w = steep[k + 1] / hp, steep[k] / hm, width[k]
            # a F[k-1] + b F[k] + c F[k+1] + p f[k-1] + q f[k] + r f[k+1] = d
            a = 0.5 * into - near
            b = 2.0 * w * (a0 + push) * u - 0.5 * out + 0.5 * into + far + near
            c = -0.5 * out - far
            p, r = 0.5 * a0 * um, -0.5 * a0 * up
            q = p + r
            d = (w * ((a0 + push) * u * u - flow[k] + push * volume[k]) - rest[k + 1] + rest[k]
                 + p * (stream[k] + stream[k - 1]) + r * (stream[k] + stream[k + 1]))
            # f[k+1] = f[k] + hp/2 (F[k] + F[k+1]), then F[k+1] = ahead F[k] + along f[k] + fixed
            c += 0.5 * r * hp
            b += 0.5 * r * hp + c * ahead[k + 1]
            q += r + c * along[k + 1]
            d -= c * fixed[k + 1]
            pivot = b + 0.5 * q * hm
            ahead[k] = -(a + 0.5 * q * hm) / pivot
            along[k] = -(p + q) / pivot
            fixed[k] = d / pivot
        found, flux = [0.0], [0.0]
        for k in range(1, last + 1):
            value = ahead[k] * found[k - 1] + along[k] * flux[k - 1] + fixed[k]
            found.append(value)
            flux.append(flux[k - 1] + 0.5 * cells[k] * (value + found[k - 1]))
        return found, flux

    def _finish(self, place: _Place, delta: float, velocity: list[float], enthalpy: list[float], stream: list[float],
                fluxes: _Fluxes) -> _Profile:
        """Shear, heat flux and thicknesses of a solved profile."""
        cells, plain, heat, density, distance = self.cells, fluxes.plain, fluxes.heat, fluxes.density, fluxes.distance
        table, half = place.table, 0.5 * place.velocity**2
        static = [self.total + self.unit * g - half * u * u for u, g in zip(velocity, enthalpy, strict=True)]
        if min(static) < table.first - table.step or max(static) > table.first + table.step * len(table.temperature_k):
            raise DomainError("The temperature inside the layer leaves the table of the gas.", field="gas",
                              code="outside_property_table")
        volume = [place.density / rho for rho in density]
        unit = place.density * place.velocity * delta
        steep = (velocity[1] - velocity[0]) / cells[1]
        # The pressure takes a share of the momentum flux between the wall and the middle of the first cell.
        shear = unit * place.velocity * (plain[1] * steep + 0.5 * cells[1] * place.gradient * volume[0])
        warm = heat[1] * (enthalpy[1] - enthalpy[0]) / cells[1]
        warm += 0.5 * (plain[1] - heat[1]) * place.velocity**2 / self.unit * velocity[1] ** 2 / cells[1]
        missing = self._integral([-u * g for u, g in zip(velocity, enthalpy, strict=True)])
        friction = sqrt(max(shear, 0.0) / density[0])
        return _Profile(
            place, unit * place.radius, delta, velocity, enthalpy, stream, shear,
            0.0 if place.wall_enthalpy is None else unit * self.unit * warm,
            delta * self._integral([v - u for v, u in zip(volume, velocity, strict=True)]),
            delta * self._integral([u * (1.0 - u) for u in velocity]),
            delta * missing / -enthalpy[0] if enthalpy[0] else 0.0,
            self._edge(velocity, distance, 0.99), self._extent(velocity, enthalpy),
            distance[1] * friction * density[0] / fluxes.viscosity[0], fluxes.pressure_lag,
            unit * place.radius * self.unit * missing)


def _tridiagonal(lower: list[float], middle: list[float], upper: list[float], right: list[float]) -> list[float]:
    """Solution with a last unknown of zero; rows run from the wall to the last inner node."""
    pivots, values = [middle[0]], [right[0]]
    for k in range(1, len(middle)):
        factor = lower[k] / pivots[k - 1]
        pivots.append(middle[k] - factor * upper[k - 1])
        values.append(right[k] - factor * values[k - 1])
    found = [0.0] * (len(middle) + 1)
    for k in range(len(middle) - 1, -1, -1):
        found[k] = (values[k] - upper[k] * found[k + 1]) / pivots[k]
    return found


# Whole wall -----------------------------------------------------------------------------------------------------------


def _places(gas: LayerGas, edge: LayerEdge, wall: Callable[[float], float | None]) -> list[_Place]:
    """Stations of the march with the enthalpy of the gas at the wall."""
    found = []
    for k, s in enumerate(edge.distance_m):
        table, given = gas.at(edge.pressure_pa[k]), wall(edge.x_m[k])
        temperature = None if given is None else real(given, "wall_temperature_k")
        if temperature is not None and not 0.0 < temperature:
            raise DomainError("The wall temperature must be positive.", field="wall_temperature_k")
        found.append(_Place(s, edge.radius_m[k], edge.cosine[k], edge.pressure_pa[k], edge.velocity_m_s[k],
                            edge.density_kg_m3[k], edge.viscosity_pa_s[k], edge.velocity_gradient_1_m[k],
                            None if temperature is None else table.enthalpy(temperature), table))
    return found


def _between(one: _Place, two: _Place, s: float, wall: float | None) -> _Place:
    """Edge between two stations: linear, with the table of the nearer one."""
    weight = (s - one.s) / (two.s - one.s)

    def mixed(name: str) -> float:
        return float((1.0 - weight) * getattr(one, name) + weight * getattr(two, name))

    return _Place(s, mixed("radius"), mixed("cosine"), mixed("pressure"), mixed("velocity"), mixed("density"),
                  mixed("viscosity"), mixed("gradient"), wall, one.table if weight < 0.5 else two.table)


class _Wall:
    """March along the whole wall: size of the steps, thickness of the grid, sums of the heat."""

    def __init__(self, march: _March, profile: _Profile, mixing: bool) -> None:
        self.march, self.now, self.mixing = march, profile, mixing
        self.before: _Profile | None = None
        # What the layer has already lost at its start went into the wall in front of it.
        self.heat = 2.0 * pi * profile.deficit
        self.exchanged = abs(self.heat)  #: the same without regard to the sign
        self.first_deficit = 0.0
        self.origin = 0.0  #: where the layer, or its cooling, began
        self.longest = inf  #: limit of the next step after one that had to be shortened

    def restart(self) -> None:
        """Forget the station before the last one: the condition at the wall jumps here."""
        self.before, self.origin = None, self.now.place.s - 0.5 * self.now.momentum / STEP_GROWTH

    def to(self, target: _Place, start: _Place) -> _Profile:
        """March to a station, in several steps where the layer is young or changes fast."""
        while self.now.place.s < target.s:
            self.towards(target.s, lambda s: target if s == target.s else _between(
                start, target, s, _wall_between(start, target, s)))
        return self.now

    def towards(self, end: float, place_at: Callable[[float], _Place]) -> _Profile:
        """One step, at most to ``end``. It is halved until the iteration converges and the shear changes moderately."""
        here = self.now.place.s
        step, left = min(STEP_GROWTH * (here - self.origin), self.longest), end - here
        # Two steps of nearly the same length are better than a long and a very short one.
        ds = left if step >= left else min(0.5 * left, step)
        for _ in range(HALVINGS):
            s = end if ds == left else here + ds
            try:
                found = self.solve(place_at(s))
                if abs(found.shear - self.now.shear) <= LARGEST_CHANGE * self.now.shear or self.before is None:
                    break
            except ConvergenceError as error:
                if error.code != "layer_not_converged":
                    raise
            ds *= 0.5
        else:
            raise ConvergenceError(f"The boundary layer did not converge {here:.4g} m along the wall.",
                                   code="layer_not_converged")
        self.longest = 2.0 * ds if ds < min(step, left) else inf
        old, new = self.now, found
        # The first step is implicit in the heat flux at its end, as its energy balance is; the others are trapezoids.
        part = 2.0 * pi * (s - here) * new.place.radius * new.heat if self.before is None else (
            pi * (s - here) * (old.place.radius * old.heat + new.place.radius * new.heat))
        self.heat += part
        self.exchanged += abs(part)
        self.before, self.now = old, new
        return new

    def solve(self, place: _Place) -> _Profile:
        """Layer at the end of a step, on a grid as wide as the layer will be there."""
        now = self.now
        old = now.place
        flux_old, flux_new = (p.density * p.velocity**2 * p.radius for p in (old, place))
        friction = now.shear / (old.density * old.velocity**2)
        # Momentum balance of the whole layer. Over a hot wall the momentum thickness can vanish or change its sign.
        size = max(now.momentum, 0.05 * now.thickness)
        growth = (place.s - old.s) * (friction - now.displacement * place.gradient) / size
        expected = min(max((1.0 + growth) * flux_old / flux_new, 0.5), 2.0)
        steer = min(max(now.edge / EDGE_PLACE, 0.8), 1.25) ** 0.25
        delta = now.delta * expected * steer
        for _ in range(6):
            found = self.march.step(place, now, self.before, delta, self.mixing)
            if found.edge < WIDEST_EDGE:
                return found
            delta *= 1.3
        raise ConvergenceError("The boundary layer outgrew its grid.", code="layer_outgrew_grid")


def _wall_between(one: _Place, two: _Place, s: float) -> float | None:
    """Enthalpy of the gas at the wall between two stations; the cooling begins right behind an uncooled one."""
    if one.wall_enthalpy is None or two.wall_enthalpy is None:
        return two.wall_enthalpy
    return one.wall_enthalpy + (s - one.s) / (two.s - one.s) * (two.wall_enthalpy - one.wall_enthalpy)


def _run_in(wall: _Wall, inlet: _Place, thickness: float) -> None:
    """Let a layer grow along a tube with the state of the inlet until it has the momentum thickness of the inlet."""
    while wall.now.momentum < thickness:
        now, before, longest = wall.now, wall.before, wall.longest
        start = now.place.s
        found = wall.towards(start + STEP_GROWTH * (start - wall.origin), lambda s: _moved(inlet, s))
        if found.momentum < thickness:
            continue
        low, high = 0.0, found.place.s - start
        gained_low, gained_high = now.momentum - thickness, found.momentum - thickness
        for _ in range(30):
            if abs(gained_high) <= 1.0e-9 * thickness:
                return
            trial = high - gained_high * (high - low) / (gained_high - gained_low)
            wall.now, wall.before, wall.longest = now, before, longest
            found = wall.towards(start + trial, lambda s: _moved(inlet, s))
            low, gained_low, high, gained_high = high, gained_high, found.place.s - start, found.momentum - thickness
        raise ConvergenceError("The layer does not reach its inlet thickness.", code="layer_not_converged")


def _moved(place: _Place, s: float) -> _Place:
    return _Place(s, place.radius, place.cosine, place.pressure, place.velocity, place.density, place.viscosity, 0.0,
                  place.wall_enthalpy, place.table)


def _wall_function(value: object) -> Callable[[float], float | None]:
    if callable(value):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = real(value, "wall_temperature_k")
        return lambda _: number
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)) or len(value) < 2:
        raise InputError("The wall temperature must be a number, a function, or pairs of position and temperature.",
                         field="wall_temperature_k")
    table = sorted((real(x, "wall_temperature_k"), real(t, "wall_temperature_k")) for x, t in value)

    def at(x: float) -> float:
        if x <= table[0][0]:
            return table[0][1]
        for (xa, ta), (xb, tb) in pairwise(table):
            if x <= xb:
                return ta + (tb - ta) * (x - xa) / (xb - xa) if xb > xa else tb
        return table[-1][1]

    return at


def solve_nozzle_layer(gas: LayerGas, edge: LayerEdge, wall_temperature_k: Any, *, closure: str = "two_layer_wall",
                       nodes: int = 80, inlet_momentum_thickness_m: float | None = None,
                       turbulent_prandtl_number: float | None = None) -> NozzleLayer:
    """Solve the boundary layer along a wall [1]_, [2]_.

    Parameters
    ----------
    gas : LayerGas
        Gas of the layer, from :mod:`.layer_gas`.
    edge : LayerEdge
        Outer flow, from :func:`nozzle_edge` with the same gas.
    wall_temperature_k : float, function of the axial position, or sequence of pairs
        Temperature of the gas side of the wall. Pairs ``(x, T)`` are interpolated linearly. A function may return None at
        stations where the wall takes no heat, for example in front of the cooled part.
    closure : {"mixing_length", "two_layer", "two_layer_wall", "laminar"}, default "two_layer_wall"
        See the head of the module. The default holds for the cold walls of rocket chambers; ``"mixing_length"`` is better where a strong
        acceleration makes the layer laminar and the wall is not much colder than the gas.
    nodes : int, default 80
        Cells across the layer.
    inlet_momentum_thickness_m : float, optional
        Momentum thickness at the first station. The layer then grows to it along a tube with the flow and the wall of that
        station. Without it the layer begins there, as at an injector face.
    turbulent_prandtl_number : float, optional
        Constant value in place of that of the closure.

    Returns
    -------
    NozzleLayer

    Raises
    ------
    DomainError
        If the wall is colder or hotter than the table of the gas.
    ConvergenceError
        If the layer fills the nozzle or does not converge.

    References
    ----------
    .. [1] NASA-TM-83207. Harris and Blanchard, NASA TM 83207, 1982. https://ntrs.nasa.gov/citations/19830024829
    .. [2] NASA-CR-2742-STAN5. Crawford and Kays, NASA CR-2742, 1976. https://ntrs.nasa.gov/citations/19770009347
    """
    closure = text(closure, "closure")
    if closure not in CLOSURES:
        raise InputError(f"The closure must be one of {', '.join(CLOSURES)}.", field="closure")
    count = integer(nodes, "nodes")
    if not 20 <= count <= 400:
        raise DomainError("The layer needs 20 to 400 cells.", field="nodes")
    prandtl = None if turbulent_prandtl_number is None else real(turbulent_prandtl_number, "turbulent_prandtl_number")
    thickness = None if inlet_momentum_thickness_m is None else real(inlet_momentum_thickness_m, "inlet_momentum_thickness_m")
    if (prandtl is not None and prandtl <= 0.0) or (thickness is not None and not (isfinite(thickness) and thickness > 0.0)):
        raise DomainError("Prandtl number and thickness must be positive.", field="turbulent_prandtl_number")
    places = _places(gas, edge, _wall_function(wall_temperature_k))
    total = edge.enthalpy_j_kg[0] + 0.5 * edge.velocity_m_s[0] ** 2
    walls = [place.wall_enthalpy for place in places if place.wall_enthalpy is not None]
    widest = places[0].table.step * (len(places[0].table.temperature_k) - 1)
    unit = max((abs(total - value) for value in walls), default=0.0) or widest

    def run(cells: int, first: float, tolerance: float) -> tuple[list[_Profile], _Wall]:
        return _along(_March(total, unit, _grid(cells, first), closure, prandtl, tolerance), places, thickness)

    # A quick run finds how thin the first cell must be.
    first = 1.0e-3
    if closure != "laminar":
        scout, _ = run(max(count // 2, 30), 1.0e-3, SCOUT_TOLERANCE)
        first = 1.0e-3 * min(1.0, FIRST_CELL / max(item.first_cell for item in scout))
    for _ in range(4):
        profiles, wall = run(count, first, TOLERANCE)
        largest = max(item.first_cell for item in profiles)
        if closure == "laminar" or largest <= LARGEST_FIRST_CELL:
            break
        first *= FIRST_CELL / largest
    lost = 2.0 * pi * (profiles[-1].deficit - wall.first_deficit)
    error = abs(wall.heat - lost) / wall.exchanged if wall.exchanged else 0.0
    stations = tuple(_station(item, x, total + unit * item.enthalpy[0]) for item, x in zip(profiles, edge.x_m, strict=True))
    return NozzleLayer(stations, wall.heat, error, closure, gas.chemistry, count, _notes(closure, stations))


def _along(march: _March, places: list[_Place], thickness: float | None) -> tuple[list[_Profile], _Wall]:
    """Profiles at all stations of the wall."""
    first, mixing = places[0], march.closure != "laminar"
    kinematic = first.viscosity / first.density
    begin = START_REYNOLDS * kinematic / first.velocity
    # Laminar plate: theta = 0.664 sqrt(nu s / u). The layer must start well before the second station.
    begin = min(begin, 0.664 * sqrt(0.2 * places[1].s * kinematic / first.velocity) if thickness is None else 0.5 * thickness)
    distance = (begin / 0.664) ** 2 * first.velocity / kinematic
    if thickness is None:
        start = _between(first, places[1], distance, first.wall_enthalpy)
        wall = _Wall(march, march.start(start, begin, EDGE_PLACE), mixing)
        # The heat flux has no limit where the layer begins. Its value in the middle of the first interval stands for it.
        middle = 0.5 * places[1].s
        profiles = [replace(wall.to(_between(first, places[1], middle, _wall_between(first, places[1], middle)), first),
                            place=first)]
    else:
        inlet = _moved(first, distance)
        wall = _Wall(march, march.start(inlet, begin, EDGE_PLACE), mixing)
        _run_in(wall, inlet, thickness)
        # The stations are counted from the inlet: move what was run through to its front.
        shift = wall.now.place.s
        for item in (wall.now, wall.before):
            if item is not None:
                item.place.s -= shift
        wall.origin -= shift
        wall.heat = wall.exchanged = 0.0
        wall.first_deficit = wall.now.deficit
        profiles = [wall.now]
    for one, two in pairwise(places):
        if (one.wall_enthalpy is None) != (two.wall_enthalpy is None):
            wall.restart()
        profiles.append(wall.to(two, one))
    return profiles, wall


def _station(profile: _Profile, x_m: float, wall_enthalpy_j_kg: float) -> LayerStation:
    place = profile.place
    table = place.table
    slope = place.density * place.velocity
    static = _edge_enthalpy(place)
    prandtl = table.value(table.prandtl_number, static)
    wall = table.value(table.temperature_k, wall_enthalpy_j_kg)
    recovery = table.value(table.temperature_k, static + prandtl ** (1.0 / 3.0) * 0.5 * place.velocity**2)
    return LayerStation(
        x_m, max(place.s, 0.0), place.radius, place.pressure, place.velocity, wall, recovery, profile.heat,
        profile.heat / (recovery - wall) if profile.heat and recovery != wall else 0.0, profile.shear, profile.thickness,
        profile.displacement, profile.momentum, profile.energy, slope * profile.momentum / place.viscosity,
        place.viscosity / (slope * place.velocity) * place.gradient * place.velocity, profile.first_cell)


def _edge_enthalpy(place: _Place) -> float:
    """Enthalpy at the edge from pressure and density."""
    table, wanted = place.table, place.pressure / place.density
    column = table.flow_energy_j_kg
    low, high = 0, len(column) - 1
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if column[middle] <= wanted else (low, middle)
    return table.first + table.step * (low + (wanted - column[low]) / (column[high] - column[low]))


def _notes(closure: str, stations: tuple[LayerStation, ...]) -> tuple[WarningMessage, ...]:
    """What a reader of the result should know."""
    notes = []
    strongest = max(stations, key=lambda item: item.acceleration)
    if strongest.acceleration > 3.0e-6:
        notes.append(WarningMessage(
            "strong_acceleration",
            f"The acceleration parameter reaches {strongest.acceleration:.2g} at x = {strongest.x_m:.4g} m; turbulent layers "
            + ("become laminar there, which this closure follows only as far as its damping of the sublayer does."
               if closure == "mixing_length" else "become laminar there, which this closure does not know."),
            severity="warning", field="closure"))
    coldest = min((item for item in stations if item.heat_flux_w_m2 > 0.0), default=None,
                  key=lambda item: item.wall_temperature_k / item.adiabatic_wall_temperature_k)
    if closure in ("mixing_length", "two_layer") and coldest is not None \
            and coldest.wall_temperature_k < COLD_WALL * coldest.adiabatic_wall_temperature_k:
        notes.append(WarningMessage(
            "closure_at_a_cold_wall", f"The wall has {coldest.wall_temperature_k / coldest.adiabatic_wall_temperature_k:.2f} times the adiabatic wall "
            f"temperature at x = {coldest.x_m:.4g} m. In a rocket chamber with walls of 0.15 to 0.24 times this closure gave "
            + ("43" if closure == "mixing_length" else "31") + " % too little heat in the median. two_layer_wall came closer there.",
            severity="warning", field="closure"))
    thickest = max(stations, key=lambda item: item.thickness_m / item.radius_m)
    if thickest.thickness_m > 0.3 * thickest.radius_m:
        notes.append(WarningMessage(
            "thick_layer", f"The layer fills {thickest.thickness_m / thickest.radius_m:.0%} of the radius at "
            f"x = {thickest.x_m:.4g} m; its effect on the outer flow is not computed.", severity="warning", field="edge"))
    return tuple(notes)


def layer_loss(layer: NozzleLayer, edge: LayerEdge) -> LayerLoss:
    """Loss of specific impulse from the thicknesses at throat and exit.

    The flow outside the layer is one-dimensional. It passes the throat through the area that the displacement thickness
    leaves, and expands to the area that is left at the exit. The mass and momentum that are missing in the layer come from
    its displacement and momentum thickness, so the balance needs no formula for the loss:

        m = G* (A_t - 2 pi r_t d1_t),   F = rho u^2 (A_e - 2 pi r_e (d1_e + d2_e cos a)) + p A_e.

    The divergence of the flow is not part of it.

    Parameters
    ----------
    layer : NozzleLayer
        Solution along the whole wall, to the exit of the nozzle.
    edge : LayerEdge
        Outer flow of that solution.

    Returns
    -------
    LayerLoss
    """
    throat = min(layer.stations, key=lambda item: item.radius_m)
    leaving, expansion = layer.stations[-1], edge.expansion
    if leaving is throat:
        raise DomainError("The wall must reach behind the throat.", field="edge")

    def impulse(throat_area: float, exit_area: float, exit_wall: float, slow: float) -> tuple[float, float]:
        """Vacuum impulse over standard gravity and mass flow, with the area of missing momentum at the exit."""
        flow = expansion.throat_mass_flux_kg_m2_s * throat_area
        pressure, _, velocity, density = expansion.state(expansion.place_of_area_ratio(exit_area / throat_area, True))
        thrust = density * velocity**2 * (exit_area - slow) + pressure * exit_wall
        return thrust / flow / STANDARD_GRAVITY_M_S2, flow

    areas = [pi * item.radius_m**2 for item in (throat, leaving)]
    blocked = [2.0 * pi * item.radius_m * item.displacement_thickness_m for item in (throat, leaving)]
    slow = 2.0 * pi * leaving.radius_m * leaving.momentum_thickness_m * edge.cosine[-1]
    ideal, flow0 = impulse(areas[0], areas[1], areas[1], 0.0)
    real_, flow = impulse(areas[0] - blocked[0], areas[1] - blocked[1], areas[1], slow)
    return LayerLoss(real_, ideal, ideal - real_, real_ / ideal, flow / flow0,
                     (areas[1] - blocked[1]) / (areas[0] - blocked[0]))
