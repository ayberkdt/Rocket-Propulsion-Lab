"""Modes of a combustion chamber from the complete linearised Euler equations.

This program shares no code with the library. It needs NumPy and SciPy, and
``tests/test_euler_modes.py`` checks that it imports nothing else. ``REPORT.md`` derives the
equations.

The mean flow is one-dimensional: gas is generated along the chamber, flows with one velocity, and
leaves through a choked nozzle. The unburned gas and the burned gas lie side by side at one
pressure. The perturbations are ``Re[q(z) chi(r) cos(nu theta) exp(s t)]`` for four fields: pressure
``p``, axial velocity ``u``, the potential ``f`` of the transverse velocity and density ``d``. They obey
the balances of volume, axial momentum, transverse momentum and mass, so vorticity and entropy are
included, in the chamber and in the nozzle up to its throat.

*Radial direction.* Galerkin's method with the polynomials ``r^nu P_j(2 r^2 - 1)``. The flow into the
wall is a natural boundary condition, so the polynomials converge also where absorbers open.

*Axial direction.* The four fields obey ``E(z) q' = B(z, s) q``. Gauss collocation with three stages
gives a matrix from one station to the next. All stations, the face and the throat form one sparse
matrix ``T(s)``, and a mode is a value of ``s`` at which it is singular.

Units: radius of the chamber, density and sound speed of the burned gas at the nozzle entrance.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import cos, pi, radians, sin, sqrt, tan

import numpy as np
from scipy.linalg import eigh
from scipy.sparse import csc_matrix
from scipy.sparse.linalg import splu
from scipy.special import eval_jacobi, jv, roots_legendre

Function = Callable[[complex], complex]


@dataclass(frozen=True)
class Nozzle:
    """Converging part: arc, cone and arc.

    ``entrance_arc`` and ``throat_arc`` are radii of curvature over the radius of the throat.
    """

    contraction_ratio: float
    half_angle_deg: float
    throat_arc: float
    entrance_arc: float


@dataclass(frozen=True)
class Slot:
    """Opening of absorbers between two stations.

    ``admittance(s)`` is the outflow velocity, as a mean over the slot, over the pressure at the wall. The velocity is the same
    everywhere in the slot and follows the mean pressure, as for absorbers whose mouths fill it. With ``local`` every point answers its
    own pressure. ``clearing(s)`` has a zero at every pole of the admittance and no poles; only a count of modes needs it.
    """

    begin: float
    end: float
    admittance: Function
    local: bool = False
    clearing: Function | None = None


@dataclass(frozen=True)
class Chamber:
    """A chamber in the units of the module.

    Attributes
    ----------
    length : float
        Injector face to nozzle entrance.
    gamma : float
        Isentropic exponent of the burned gas.
    nozzle : Nozzle or None
        None closes the chamber with a rigid wall, without mean flow.
    burned : sequence of (position, share)
        Share of the propellant that has burned, straight between the points. ``((0, 1),)`` is
        combustion at the injector face.
    unburned : sequence of (mass share, density, sound speed)
        Propellants that enter as gas. Empty if all are liquid.
    slots : sequence of Slot
    response : callable or None
        Relative change of the burning rate over that of the local pressure.
    face_response : callable or None
        The same for the pressure at the injector face.
    end_admittance : complex or None
        Replaces the nozzle by ``rho c u/p`` at the end of the chamber; the mean flow stays.
    echo : bool
        True follows vorticity and entropy into the nozzle, where they make sound. False lets them leave: the
        nozzle answers the irrotational and isentropic part of the oscillation only.
    """

    length: float
    gamma: float
    nozzle: Nozzle | None
    burned: Sequence[tuple[float, float]] = ((0.0, 1.0),)
    unburned: Sequence[tuple[float, float, float]] = ()
    slots: Sequence[Slot] = ()
    response: Function | None = None
    face_response: Function | None = None
    end_admittance: complex | None = None
    echo: bool = False


# Radial direction.

def radial_modes(order: int, count: int) -> tuple[np.ndarray, np.ndarray]:
    """Squared transverse wave numbers and wall values of ``count`` discrete radial modes.

    The wall values belong to functions with ``2 int chi^2 r dr = 1``.
    """
    nodes, weights = roots_legendre(count + order + 4)
    r, weights = 0.5 * (nodes + 1.0), 0.5 * weights
    x = 2.0 * r * r - 1.0
    value = np.array([r ** order * eval_jacobi(j, 0, order, x) for j in range(count)])
    slope = np.zeros_like(value)
    for j in range(count):
        if order:
            slope[j] += order * r ** (order - 1) * eval_jacobi(j, 0, order, x)
        if j:
            slope[j] += r ** order * 4.0 * r * 0.5 * (j + order + 1) * eval_jacobi(j - 1, 1, order + 1, x)
    around = order * value / r
    stiffness = 2.0 * ((slope * weights * r) @ slope.T + (around * weights * r) @ around.T)
    mass = 2.0 * (value * weights * r) @ value.T
    squares, vectors = eigh(stiffness, mass)
    wall = vectors.T @ np.ones(count)
    return np.maximum(squares, 0.0), wall


# Mean flow.

def mach_number(area_ratio: np.ndarray | float, gamma: float) -> np.ndarray:
    """Subsonic Mach number for ``ln(A/A*)`` given as ``area_ratio`` logarithm; accurate next to the throat."""
    target = np.atleast_1d(np.asarray(area_ratio, float))
    slope = (gamma - 1.0) / (gamma + 1.0)

    def logarithm(d: np.ndarray) -> np.ndarray:
        return -np.log1p(d) + 0.5 / slope * np.log1p(slope * d * (2.0 + d))

    low, high = np.full_like(target, -1.0 + 1e-12), np.zeros_like(target)
    d = -np.minimum(0.5, np.sqrt(np.maximum(target, 0.0)))
    for _ in range(200):
        value = logarithm(d) - target
        low, high = np.where(value > 0.0, d, low), np.where(value > 0.0, high, d)
        rise = -1.0 / (1.0 + d) + (1.0 + d) / (1.0 + slope * d * (2.0 + d))
        with np.errstate(divide="ignore", invalid="ignore"):
            trial = d - value / rise
        trial = np.where((trial > low) & (trial < high), trial, 0.5 * (low + high))
        if np.all(np.abs(trial - d) <= 1e-15 + 4e-16 * np.abs(d)):
            break
        d = trial
    return 1.0 + d


class _Contour:
    """Wall radius of the nozzle over the distance from its entrance."""

    def __init__(self, nozzle: Nozzle) -> None:
        self.throat = 1.0 / sqrt(nozzle.contraction_ratio)
        self.angle = radians(nozzle.half_angle_deg)
        self.first, self.last = nozzle.entrance_arc * self.throat, nozzle.throat_arc * self.throat
        high = 1.0 - self.first * (1.0 - cos(self.angle))
        low = self.throat + self.last * (1.0 - cos(self.angle))
        if high <= low:
            raise ValueError("the two arcs are higher than the contraction")
        self.bend = self.first * sin(self.angle)
        self.cone = self.bend + (high - low) / tan(self.angle)
        self.length = self.cone + self.last * sin(self.angle)

    def __call__(self, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Radius minus throat radius, and slope of the radius."""
        rise, slope = np.empty_like(x), np.empty_like(x)
        arc = x < self.bend
        phi = np.arcsin(np.clip(x[arc] / self.first, 0.0, 1.0)) if self.first else x[arc]
        rise[arc], slope[arc] = 1.0 - self.throat - 2.0 * self.first * np.sin(0.5 * phi) ** 2, -np.tan(phi)
        line = ~arc & (x <= self.cone)
        rise[line] = 2.0 * self.last * sin(0.5 * self.angle) ** 2 + (self.cone - x[line]) * tan(self.angle)
        slope[line] = -tan(self.angle)
        end = x > self.cone
        phi = np.arcsin(np.clip((self.length - x[end]) / self.last, 0.0, 1.0))
        rise[end], slope[end] = 2.0 * self.last * np.sin(0.5 * phi) ** 2, -np.tan(phi)
        return rise, slope


# Axial direction.

_NODES, _WEIGHTS = roots_legendre(3)
_C, _B = 0.5 * (_NODES + 1.0), 0.5 * _WEIGHTS
#: Runge-Kutta matrix of the Gauss method: the integrals of Lagrange's polynomials up to each node.
_A = np.array([[np.polyval(np.polyint(np.poly1d(np.poly(np.delete(_C, j)) / np.prod(_C[j] - np.delete(_C, j)))), c)
                for j in range(3)] for c in _C])
P, U, F, D = range(4)


@dataclass(frozen=True)
class _Coefficients:
    """``E q' = (b0 + s b1 + k^2 b2 + R b3 + W b4) q + R_face b3 q(0)`` at many stations."""

    e: np.ndarray
    b0: np.ndarray
    b1: np.ndarray
    b2: np.ndarray
    b3: np.ndarray
    b4: np.ndarray


class EulerModes:
    """Discrete problem of one tangential order.

    Parameters
    ----------
    chamber : Chamber
    order : int
        Tangential order ``nu``.
    radial : int
        Radial index of the mode without absorbers, from 0. With absorbers all radial functions are coupled.
    near : complex
        Value of ``s`` for which the stations are placed.
    refinement : float
        Factor on the number of stations.
    functions : int
        Radial polynomials.
    """

    def __init__(self, chamber: Chamber, order: int, near: complex, *, radial: int = 0, refinement: float = 1.0,
                 functions: int = 9) -> None:
        self.chamber = chamber
        squares, wall = radial_modes(order, functions + (0 if chamber.slots else 5))
        if not chamber.slots:
            squares, wall = squares[radial:radial + 1], wall[radial:radial + 1]
        self.squares, self.wall, self.modes = squares, wall, len(squares)
        self.contour = None if chamber.nozzle is None else _Contour(chamber.nozzle)
        self.mach = 0.0 if chamber.nozzle is None else float(
            mach_number(np.log(chamber.nozzle.contraction_ratio), chamber.gamma)[0])
        self._mean_gas()
        self.stations = self._stations(near, refinement)
        self._assemble()

    # Mean flow in the chamber.

    def _mean_gas(self) -> None:
        shares = np.array([share for share, _, _ in self.chamber.unburned])
        volumes = np.array([1.0 / density for _, density, _ in self.chamber.unburned])
        speeds = np.array([speed for _, _, speed in self.chamber.unburned])
        #: Mass, volume and compliance that one kilogram of total flow has as unburned gas.
        self.cold = (float(shares.sum()), float((shares * volumes).sum()), float((shares * volumes ** 2 / speeds ** 2).sum()))
        points = np.array(self.chamber.burned, float)
        self.points = points
        self.face_burns = points[0, 1]

    def _burned(self, z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Burned share and its slope."""
        points = self.points
        share = np.interp(z, points[:, 0], points[:, 1])
        slope = np.zeros_like(z)
        for (z1, b1), (z2, b2) in itertools.pairwise(points):
            slope[(z > z1) & (z < z2)] = (b2 - b1) / (z2 - z1)
        return share, slope

    def _chamber_state(self, z: np.ndarray) -> dict[str, np.ndarray]:
        """Mean velocity, density, compressibility, their slopes and the mass source."""
        share, rate = self._burned(z)
        mass, volume, compliance = ((share + (1.0 - share) * cold) for cold in self.cold)
        mass_z, volume_z, compliance_z = ((1.0 - cold) * rate for cold in self.cold)
        velocity = self.mach * volume
        if self.cold[1] == 0.0:  # only liquids: burned gas everywhere
            density, density_z, soft = np.ones_like(z), np.zeros_like(z), np.ones_like(z)
        else:
            density, density_z = mass / volume, (mass_z * volume - mass * volume_z) / volume ** 2
            soft = compliance / volume
        return {"u": velocity, "u_z": self.mach * volume_z, "rho": density, "rho_z": density_z, "soft": soft,
                "flux_z": self.mach * compliance_z, "source": self.mach * mass_z}

    def residence_time(self) -> float:
        """Time in which the gas flows through the chamber, from where it has a fiftieth of its final velocity."""
        z = np.linspace(0.0, self.chamber.length, 4001)
        middle = 0.5 * (z[1:] + z[:-1])
        speed = self._chamber_state(middle)["u"]
        moving = speed > 0.02 * speed[-1]
        return float(np.sum(np.diff(z)[moving] / speed[moving]))

    def _stations(self, near: complex, refinement: float) -> np.ndarray:
        """Stations in the chamber: the drifting waves have at least five elements in a wave length, slot edges are graded."""
        length = self.chamber.length
        breaks = {0.0, length} | {float(z) for z in self.points[:, 0]}
        edges = sorted({edge for slot in self.chamber.slots for edge in (slot.begin, slot.end)})
        breaks |= set(edges)
        stops = sorted(z for z in breaks if 0.0 <= z <= length)
        largest = length / (24.0 * refinement)
        smallest = length / (20000.0 * refinement)
        found = [0.0]
        for start, stop in itertools.pairwise(stops):
            z = start
            part = [start]
            while z < stop:
                speed = float(self._chamber_state(np.array([z + 1e-9 * length]))["u"][0]) if self.mach else np.inf
                size = min(largest, max(smallest, 1.2 * speed / (abs(near) * refinement))) if np.isfinite(speed) else largest
                for edge in edges:
                    size = min(size, max(0.35 * abs(z - edge), 2e-3 / refinement))
                z += size
                part.append(z)
            scale = (stop - start) / (part[-1] - start)
            found += [start + scale * (item - start) for item in part[1:]]
            found[-1] = stop
        if edges:  # the same grading in front of an edge
            back = [length - item for item in reversed(found)]
            found = sorted(set(found) | {round(length - item, 15) for item in back if 0.0 < item < length})
            merged = [0.0]
            for item in found[1:]:
                if item - merged[-1] > 5e-4 / refinement or item in stops:
                    if item in stops and item - merged[-1] <= 5e-4 / refinement and merged[-1] not in stops:
                        merged.pop()
                    merged.append(item)
            found = merged
        return np.array(found)

    # Coefficients.

    def _chamber_coefficients(self, z: np.ndarray) -> _Coefficients:
        g = self._chamber_state(z)
        n, pressure = len(z), 1.0 / self.chamber.gamma
        e, b0, b1, b2, b3, b4 = (np.zeros((n, 4, 4)) for _ in range(6))
        # Volume: kappa s p + (U kappa p)' + u' - k^2 f + W p = U' R p/P.
        e[:, 0, P], e[:, 0, U] = g["u"] * g["soft"], 1.0
        b0[:, 0, P], b1[:, 0, P], b2[:, 0, F], b3[:, 0, P], b4[:, 0, P] = -g["flux_z"], -g["soft"], 1.0, g["u_z"] / pressure, -1.0
        # Axial momentum: rho (s u + U u' + u U') + S u + d U U' + p' = -U S R p/P.
        e[:, 1, P], e[:, 1, U] = 1.0, g["rho"] * g["u"]
        b0[:, 1, U], b1[:, 1, U] = -(g["rho"] * g["u_z"] + g["source"]), -g["rho"]
        b0[:, 1, D], b3[:, 1, P] = -g["u"] * g["u_z"], -g["u"] * g["source"] / pressure
        # Transverse momentum: rho (s f + U f') + S f = -p.
        e[:, 2, F] = g["rho"] * g["u"]
        b0[:, 2, P], b0[:, 2, F], b1[:, 2, F] = -1.0, -g["source"], -g["rho"]
        # Mass: s d + (rho u + d U)' + rho (W p - k^2 f) = S R p/P.
        e[:, 3, U], e[:, 3, D] = g["rho"], g["u"]
        b1[:, 3, D], b0[:, 3, D], b0[:, 3, U] = -1.0, -g["u_z"], -g["rho_z"]
        b2[:, 3, F], b3[:, 3, P], b4[:, 3, P] = g["rho"], g["source"] / pressure, -g["rho"]
        return _Coefficients(e, b0, b1, b2, b3, b4)

    def _nozzle_coefficients(self, x: np.ndarray) -> _Coefficients:
        gamma, contour = self.chamber.gamma, self.contour
        assert contour is not None
        rise, slope = contour(x)
        wall = contour.throat + rise
        mach = mach_number(2.0 * np.log1p(rise / contour.throat), gamma)
        total = 1.0 + 0.5 * (gamma - 1.0) * self.mach ** 2
        c2 = total / (1.0 + 0.5 * (gamma - 1.0) * mach ** 2)
        u, rho = mach * np.sqrt(c2), c2 ** (1.0 / (gamma - 1.0))
        area = 2.0 * slope / wall  # A'/A
        d = mach - 1.0
        with np.errstate(divide="ignore", invalid="ignore"):
            u_x = u * area / (d * (2.0 + d))
        at_throat = rise <= 0.0
        u_x[at_throat] = np.sqrt(c2[at_throat]) * sqrt(2.0 / ((gamma + 1.0) * contour.throat * contour.last))
        rho_x = -rho * u * u_x / c2
        soft = 1.0 / (rho * c2)
        soft_x = rho * u * u_x * soft / (rho * c2 / gamma)  # of 1/(gamma p) with p' = -rho U U'
        n = len(x)
        e, b0, b1, b2, b3, b4 = (np.zeros((n, 4, 4)) for _ in range(6))
        # Entropy: (s + U d/dx)(p/(rho c^2) - d/rho) = 0.
        e[:, 0, P], e[:, 0, D] = u * soft, -u / rho
        b1[:, 0, P], b0[:, 0, P], b1[:, 0, D], b0[:, 0, D] = -soft, -u * soft_x, 1.0 / rho, -u * rho_x / rho ** 2
        # Axial momentum.
        e[:, 1, P], e[:, 1, U] = 1.0, rho * u
        b0[:, 1, U], b1[:, 1, U], b0[:, 1, D] = -rho * u_x, -rho, -u * u_x
        # Transverse momentum.
        e[:, 2, F] = rho * u
        b0[:, 2, P], b1[:, 2, F] = -1.0, -rho
        # Mass in a section that changes; the transverse wave number grows as the wall comes closer.
        e[:, 3, U], e[:, 3, D] = rho, u
        b1[:, 3, D], b0[:, 3, D], b0[:, 3, U] = -1.0, -(u_x + u * area), -(rho_x + rho * area)
        b2[:, 3, F] = rho / wall ** 2
        self._throat = (u, rho, soft)
        return _Coefficients(e, b0, b1, b2, b3, b4)

    def _assemble(self) -> None:
        z = self.stations
        begin, size = z[:-1], np.diff(z)
        parts = [(self._chamber_coefficients((begin[:, None] + size[:, None] * _C).ravel()), size)]
        self.chamber_elements = len(size)
        self.ends = self.contour is not None and self.chamber.end_admittance is None
        if self.ends:
            contour = self.contour
            assert contour is not None
            arcs = [np.linspace(0.0, 1.0, 13)] * 2
            first = contour.first * np.sin(arcs[0] * contour.angle) if contour.first else np.zeros(1)
            last = contour.length - contour.last * np.sin(arcs[1][::-1] * contour.angle)
            top, bottom = contour(np.array([contour.bend]))[0][0], contour(np.array([contour.cone]))[0][0]
            radii = np.geomspace(contour.throat + top, contour.throat + bottom, 19)
            cone = contour.cone - (radii - radii[-1]) / tan(contour.angle)
            x = np.concatenate([first, cone[1:], last[1:]])
            x[-1] = contour.length
            step = np.diff(x)
            parts.append((self._nozzle_coefficients((x[:-1, None] + step[:, None] * _C).ravel()), step))
            self.at_throat = self._nozzle_coefficients(np.array([contour.length]))
        self.step = np.concatenate([item[1] for item in parts])
        n = len(self.step)
        self.coefficients = _Coefficients(*(np.concatenate([getattr(item[0], name) for item in parts]).reshape(n, 3, 4, 4)
                                            for name in ("e", "b0", "b1", "b2", "b3", "b4")))
        middle = begin + 0.5 * size
        self.slot_elements = [np.nonzero((middle > slot.begin) & (middle < slot.end))[0] for slot in self.chamber.slots]
        self.exit_gas = {name: value[0] for name, value in self._chamber_state(np.array([z[-1]])).items()}
        self.face = self._chamber_state(np.array([0.0 if self.points[0, 0] == 0.0 and self.points[0, 1] == 1.0
                                                  else 1e-13 * self.chamber.length]))
        self._pattern()

    def _pattern(self) -> None:
        """Places of the entries that depend on ``s``.

        The unknowns are the fields at the stations and, behind the first station of every element inside a slot, the wall
        pressure at its three nodes and, for each slot, its mean pressure. They are all that couples the radial functions, so the
        matrix stays sparse.
        """
        n, k = len(self.step), self.modes
        self.open = np.concatenate(self.slot_elements) if self.slot_elements else np.zeros(0, int)
        extra = np.zeros(n + 1, int)
        extra[self.open + 1] = 3
        self.offset = 4 * k * np.arange(n + 1) + np.cumsum(extra)
        self.size = int(self.offset[-1]) + 4 * k + len(self.slot_elements)
        begin, behind, mouth = self.offset[:-1], self.offset[1:], self.offset[self.open] + 4 * k
        rows, columns = [], []
        # One block of 4 x 4 for each radial function; the row of an unknown lies k below its column.
        element, mode, i, j = np.meshgrid(np.arange(n), np.arange(k), np.arange(4), np.arange(4), indexing="ij")
        rows.append((behind[element] - k + 4 * mode + i).ravel())
        columns.append((begin[element] + 4 * mode + j).ravel())
        # Response to the pressure at the face.
        element, mode, i = np.meshgrid(np.arange(n), np.arange(k), np.arange(4), indexing="ij")
        rows.append((behind[element] - k + 4 * mode + i).ravel())
        columns.append((4 * mode).ravel())
        # The next station.
        next_ones = (behind[:, None] + np.arange(4 * k)).ravel()
        rows.append(next_ones - k)
        columns.append(next_ones)
        # Wall pressure: what it does to the fields, and its own equations.
        element, mode, i, node = np.meshgrid(np.arange(len(self.open)), np.arange(k), np.arange(4), np.arange(3), indexing="ij")
        rows.append((self.offset[self.open + 1][element] - k + 4 * mode + i).ravel())
        columns.append((mouth[element] + node).ravel())
        rows.append((mouth[element] - k + node).ravel())
        columns.append((self.offset[self.open][element] + 4 * mode + i).ravel())
        element, node, other = np.meshgrid(np.arange(len(self.open)), np.arange(3), np.arange(3), indexing="ij")
        rows.append((mouth[element] - k + node).ravel())
        columns.append((mouth[element] + other).ravel())
        # Face and end.
        mode, i, j = np.meshgrid(np.arange(k), np.arange(3), np.arange(4), indexing="ij")
        rows.append((3 * mode + i).ravel())
        columns.append((4 * mode + j).ravel())
        mode, j = np.meshgrid(np.arange(k), np.arange(4), indexing="ij")
        rows.append((int(self.offset[-1]) + 4 * k - k + mode).ravel())
        columns.append((int(self.offset[-1]) + 4 * mode + j).ravel())
        # Mean pressure of every slot: what it does to the wall pressure in its elements, and its own equation.
        for number, elements in enumerate(self.slot_elements):
            place, first = int(self.offset[-1]) + 4 * k + number, self.offset[elements] + 4 * k
            element, mode, i = np.meshgrid(elements, np.arange(k), np.arange(4), indexing="ij")
            rows.append((self.offset[element + 1] - k + 4 * mode + i).ravel())
            rows.append((first[:, None] - k + np.arange(3)).ravel())
            columns.append(np.full(4 * k * len(elements) + 3 * len(elements), place))
            rows.append(np.full(3 * len(elements) + 1, place))
            columns.append(np.append((first[:, None] + np.arange(3)).ravel(), place))
        self.rows, self.columns = np.concatenate(rows), np.concatenate(columns)

    # The matrix.

    def _elements(self, s: complex, local: complex) -> tuple[np.ndarray, np.ndarray]:
        """Collocation ``E_i k_i - h sum_j A_ij B_i k_j = B_i q + loads`` for every element and radial function: the left side, and ``B_i``."""
        c = self.coefficients
        right = (c.b0 + s * c.b1 + local * c.b3)[:, None] + self.squares[None, :, None, None, None] * c.b2[:, None]
        system = -self.step[:, None, None, None, None, None] * _A[None, None, :, None, :, None] * right[:, :, :, :, None, :]
        for i in range(3):
            system[:, :, i, :, i, :] += c.e[:, None, i]
        return system.reshape(len(self.step), self.modes, 12, 12), right

    def matrix(self, s: complex) -> csc_matrix:
        """``T(s)``."""
        c, n, k = self.coefficients, len(self.step), self.modes
        step = self.step[:, None, None, None]
        local = self.chamber.response(s) if self.chamber.response else 0.0
        face = self.chamber.face_response(s) if self.chamber.face_response else 0.0
        system, right = self._elements(s, local)
        width = 4 + 1 + (3 if len(self.open) else 0)
        load = np.zeros((n, k, 3, 4, width), complex)
        load[..., :4] = right
        load[..., 4] = face * c.b3[:, None, :, :, P]
        if width == 8:  # the outflow for a unit of the driving pressure at each node, over the wall value of the function
            for slot, elements in zip(self.chamber.slots, self.slot_elements, strict=True):
                pull = 2.0 * complex(slot.admittance(s))
                for i in range(3):
                    load[elements, :, i, :, 5 + i] = pull * c.b4[elements][:, None, i, :, P]
        solved = np.linalg.solve(system, load.reshape(n, k, 12, width)).reshape(n, k, 3, 4, width)
        moved = step * np.einsum("i,ekijl->ekjl", _B, solved)
        transfer = np.eye(4) + moved[..., :4]
        if self.ends and not self.chamber.echo:
            transfer[self.chamber_elements] = transfer[self.chamber_elements] @ self._sound_only(s)
        entries = [-transfer.ravel(), -moved[..., 4].ravel(), np.ones(4 * k * n)]
        wall, inside = self.wall, self.open
        if len(inside):
            if face and np.any(load[inside, ..., 4]):
                raise ValueError("no propellant may burn inside a slot")
            # Wall pressure at node i: sum of chi (p + h sum_j A_ij p-part of k_j) over the radial functions.
            part = self.step[inside][:, None, None, None] * np.einsum("ij,ekjl->ekil", _A, solved[inside][:, :, :, P, :])
            of_state = part[..., :4]
            of_state[..., P] += 1.0
            local_wall = np.concatenate([np.full(len(elements), slot.local) for slot, elements in
                                         zip(self.chamber.slots, self.slot_elements, strict=True)])
            pushed = wall[None, :, None, None] * moved[inside][..., 5:]
            felt = np.einsum("k,ekij->eij", wall ** 2, part[..., 5:])
            entries += [-(pushed * local_wall[:, None, None, None]).ravel(),
                        -(wall[None, :, None, None] * of_state.transpose(0, 1, 3, 2)).ravel(),
                        (np.eye(3) - felt * local_wall[:, None, None]).ravel()]
        else:
            entries += [np.zeros(0)] * 3
        entries += [self._face_rows(s, local + face).ravel(), self._end_rows(s).ravel()]
        first = 0
        for slot, elements in zip(self.chamber.slots, self.slot_elements, strict=True):
            some, first = slice(first, first + len(elements)), first + len(elements)
            shared = 0.0 if slot.local else 1.0
            entries += [-shared * pushed[some].sum(-1).ravel(), -shared * felt[some].sum(-1).ravel(),
                        np.append(-shared * (self.step[elements][:, None] * _B / (slot.end - slot.begin)).ravel(), 1.0)]
        return csc_matrix((np.concatenate(entries), (self.rows, self.columns)), shape=(self.size, self.size))

    def _sound_only(self, s: complex) -> np.ndarray:
        """State behind the entrance of the nozzle that contains the irrotational and isentropic part of the one in front of it.

        In uniform flow a vorticity wave has no pressure, ``(s + U d/dz) f = 0`` and ``u = -(U k^2/s) f``; the rest is a
        potential flow with ``u = f'`` and ``p = -rho (s f + U f')``. Both parts follow from ``p``, ``u`` and ``f``.
        """
        g = self.exit_gas
        u, rho = g["u"], g["rho"]
        jump = np.zeros((self.modes, 4, 4), complex)
        for i, square in enumerate(self.squares):
            scale = 1.0 / (1.0 - (u / s) ** 2 * square)
            jump[i, P, P] = 1.0
            jump[i, U, [P, U, F]] = scale * u * square / (s * s * rho), scale, scale * u * square / s
            jump[i, F] = -(jump[i, P] / rho + u * jump[i, U]) / s
            jump[i, D, P] = rho * g["soft"]
        return jump

    def _face_rows(self, s: complex, answer: complex) -> np.ndarray:
        """Three conditions at the injector face for each radial function."""
        g, pressure = {name: value[0] for name, value in self.face.items()}, 1.0 / self.chamber.gamma
        rows = np.zeros((self.modes, 3, 4), complex)
        burned = self.mach * self.face_burns
        rows[:, 0, U], rows[:, 0, P] = 1.0, g["u"] * g["soft"] - burned * answer / pressure
        if g["u"] > 1e-9 * max(self.mach, 1e-300):  # gas enters: without transverse velocity, isentropic
            rows[:, 1, F] = 1.0
            rows[:, 2, D], rows[:, 2, P] = 1.0, -g["rho"] * g["soft"]
            return rows
        # No flow at the face: the drifting fields follow from their equations with U = 0.
        rows[:, 1, F], rows[:, 1, P] = g["rho"] * s + g["source"], 1.0
        rows[:, 2, D], rows[:, 2, U] = s + g["u_z"], g["rho_z"]
        # rho (u' - k^2 f) from the volume balance.
        rows[:, 2, P] = -g["rho"] * (g["soft"] * s + g["flux_z"] - g["u_z"] * answer / pressure) - g["source"] * answer / pressure
        return rows

    def _end_rows(self, s: complex) -> np.ndarray:
        """One condition at the throat, or at the end of the chamber, for each radial function."""
        rows = np.zeros((self.modes, 4), complex)
        if not self.ends:
            rows[:, U] = 1.0
            if self.chamber.end_admittance is not None:
                rows[:, P] = -self.chamber.end_admittance
            return rows
        # Two of the four equations have the same left side where U = c, so their right sides are equal.
        c, (u, rho, _) = self.at_throat, self._throat
        for i, square in enumerate(self.squares):
            b = (c.b0 + s * c.b1 + square * c.b2)[0]
            rows[i] = b[3] / rho[0] + b[0] - b[1] / (rho[0] * u[0])
        return rows

    # Modes.

    def mode(self, start: complex, tolerance: float = 1e-10) -> complex:
        """The mode next to ``start``, by Newton's method for ``T(s) v = 0``.

        With ``(T + z T') v = 0`` the vector ``-T^-1 T' v`` is ``v/z``, so repeated products lead to the mode with the smallest
        distance ``z``. Its vector is followed while ``s`` moves.
        """
        s, vector, last = start, np.random.default_rng(1).normal(size=self.size) + 0j, np.inf
        for turn in range(40):
            here = self.matrix(s)
            change = 1e-6 * max(abs(s), 1e-3)
            slope = (self.matrix(s + change) - self.matrix(s - change)) / (2.0 * change)
            factors = splu(here, permc_spec="COLAMD")
            for _ in range(12 if turn == 0 else 2):
                vector = vector / np.linalg.norm(vector)
                image = factors.solve(slope @ vector)
                ratio = np.vdot(vector, image)
                vector = image
            step = -1.0 / ratio
            if turn == 0 and abs(step) > 0.1 * abs(s):
                step *= 0.1 * abs(s) / abs(step)
            s += step
            # Steps that no longer shrink are the rounding error of an ill-conditioned matrix.
            if abs(step) < tolerance * abs(s) or (abs(step) < 1e-7 * abs(s) and abs(step) > 0.2 * last):
                return complex(s)
            last = abs(step)
        raise ArithmeticError("Newton's method did not settle")

    def phases(self, s: complex) -> np.ndarray:
        """Arguments of the factors whose product has a zero at every mode and no pole.

        The first is that of the determinant of ``T(s)``. The admittance of an absorber has a pole at each of its resonances; it stands in one
        column of the matrix, so that one factor removes the pole. And ``T`` has a pole wherever the values inside an element do not follow
        from those at its ends, which happens next to the throat. The determinants of the elements remove these: with them the product is the
        determinant of the equations before the values inside were eliminated. A pole that is left would hide a mode from a count.
        """
        factors = splu(self.matrix(s), permc_spec="COLAMD")
        total = float(np.sum(np.angle(factors.U.diagonal()))) + pi * (_odd(factors.perm_r) + _odd(factors.perm_c))
        total += sum(float(np.angle(slot.clearing(s))) for slot in self.chamber.slots if slot.clearing)
        signs, _ = np.linalg.slogdet(self._elements(s, self.chamber.response(s) if self.chamber.response else 0.0)[0])
        return np.append(total, np.angle(signs))

    def count(self, corner: complex, opposite: complex, samples: int = 40) -> int:
        """Number of modes in a rectangle, from the turns of :meth:`phases` around its edge. Not for slots that answer locally."""
        corners = [corner, complex(opposite.real, corner.imag), opposite, complex(corner.real, opposite.imag), corner]
        total = 0.0
        for one, two in itertools.pairwise(corners):
            points = [(t, self.phases(one + t * (two - one))) for t in np.linspace(0.0, 1.0, samples + 1)]
            stack = list(itertools.pairwise(points))
            while stack:
                (t1, a1), (t2, a2) = stack.pop()
                turns = (a2 - a1 + pi) % (2.0 * pi) - pi
                if np.max(np.abs(turns)) > 0.6 and t2 - t1 > 1e-7:
                    middle = (0.5 * (t1 + t2), self.phases(one + 0.5 * (t1 + t2) * (two - one)))
                    stack += [((t1, a1), middle), (middle, (t2, a2))]
                else:
                    total += float(np.sum(turns))
        return round(total / (2.0 * pi))


def _odd(permutation: np.ndarray) -> int:
    """1 for an odd permutation, 0 for an even one."""
    seen, odd = np.zeros(len(permutation), bool), 0
    for start in range(len(permutation)):
        if not seen[start]:
            place, length = start, 0
            while not seen[place]:
                seen[place] = True
                place = permutation[place]
                length += 1
            odd ^= (length - 1) & 1
    return odd


# Quarter-wave tubes.

def _tube(s: complex, diameter: float, density: float, sound_speed: float, gamma: float, viscosity: float,
          prandtl: float) -> tuple[complex, complex]:
    """Inertia and wave number of a tube with laminar friction and heat conduction at its wall.

    The profiles over the section are those of an oscillating pipe flow, ``1 - J0(k r)/J0(k a)`` with
    ``k^2 = -s rho/mu``, for the velocity, and with the Prandtl number for the temperature.
    """
    def mean(square: complex) -> complex:
        x = 0.5 * diameter * np.sqrt(complex(square))
        return 2.0 * jv(1, x) / (x * jv(0, x))

    friction, heat = mean(-s * density / viscosity), mean(-s * density * prandtl / viscosity)
    inertia = s * density / (1.0 - friction)
    stiffness = s * (1.0 + (gamma - 1.0) * heat) / (density * sound_speed ** 2)
    return inertia, np.sqrt(inertia * stiffness)


def tube_impedance(s: complex, *, length: float, end: float, **gas: float) -> complex:
    """Pressure over inflow velocity at the mouth of a closed tube."""
    inertia, wave = _tube(s, **gas)
    return complex(inertia / wave / np.tanh(wave * length) + inertia * end)


def tube_clearing(s: complex, *, length: float, end: float, **gas: float) -> complex:
    """The impedance of the tube times ``sinh(w l)/(w l)``: the same zeros, but no poles where the tube is half a wave long."""
    inertia, wave = _tube(s, **gas)
    return complex(inertia / (wave * wave * length) * np.cosh(wave * length) + inertia * end * np.sinh(wave * length) / (wave * length))
