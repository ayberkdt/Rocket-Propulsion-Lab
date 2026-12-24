"""Acoustic networks whose modes can be proven, in three families that are hard to search.

A network is a chain of ducts without mean flow, closed or partly reflecting at both ends. The pressure ``p`` and the
velocity ``v``, times the impedance of the first duct, go from one end to the other::

    duct       p2 = p cosh(k l) - z v sinh(k l),     v2 = v cosh(k l) - p sinh(k l)/z,     k = s/c
    flame      v2 = v (1 + n exp(-s tau))
    absorber   v2 = v - share p Y(s),                Y = sinh(k l)/(cosh(k l) + r sinh(k l))
    ends       0 = (1 - R) p + z (1 + R) v at the inlet,     0 = (1 - R) p - z (1 + R) v at the outlet

An absorber is a quarter-wave tube with a resistance ``r``; its denominator is multiplied out. What is left at the end is an
entire function of ``s`` that vanishes at the modes and nowhere else. The same equations with two waves per duct as
unknowns give the matrix that solvers for nonlinear eigenvalue problems take.

``long delays``
    One flame with a lag of up to fifteen periods of the first mode, so that intrinsic modes crowd between those of the ducts.
``absorbers``
    One tube near an exceptional point, where a mode of the duct and one of the tube become one.
``two cans``
    Two equal combustors with a small gap between them: pairs of modes that differ by the coupling only.

Lengths are in metres and sound speeds in 400 m/s, so that ``s`` is in 400 1/s. The first modes lie between 50 and 1000 Hz.
"""

from __future__ import annotations

import cmath
import random
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from numpy.typing import NDArray

FAMILIES = ("long delays", "absorbers", "two cans")


@dataclass(frozen=True, slots=True)
class Duct:
    length: float
    speed: float
    impedance: float


@dataclass(frozen=True, slots=True)
class Flame:
    gain: float
    lag: float


@dataclass(frozen=True, slots=True)
class Tube:
    share: float  #: area of the mouth over that of the duct, times the ratio of the impedances
    length: float
    speed: float
    resistance: float


@dataclass(frozen=True, slots=True)
class Network:
    """Elements from the inlet to the outlet, reflections of both ends and the window that is searched.

    ``coupling`` makes it two equal networks whose outlets exchange a flow in proportion to the difference of their pressures.
    """

    family: str
    number: int
    elements: tuple[Duct | Flame | Tube, ...]
    inlet: float
    outlet: float
    window: tuple[float, float, float, float]  #: growth rate from and to, angular frequency from and to
    coupling: float = 0.0

    # ------------------------------------------------------------- the function
    def branches(self) -> tuple[float, ...]:
        """Leak of the outlet for each symmetry: the pressures of two cans are equal or opposite."""
        return (0.0,) if self.coupling == 0.0 else (0.0, 2.0 * self.coupling)

    def __call__(self, s: Any, functions: tuple[Callable[[Any], Any], Callable[[Any], Any], Callable[[Any], Any]] = (
            cmath.exp, cmath.cosh, cmath.sinh)) -> Any:
        """Characteristic function for a complex number, a ball or a pair of value and derivative."""
        exp, cosh, sinh = functions
        first = self.elements[0]
        assert isinstance(first, Duct)
        p, v = 1.0 + self.inlet + 0 * s, (self.inlet - 1.0) / first.impedance + 0 * s
        last = first
        for item in self.elements:
            if isinstance(item, Duct):
                x = s * item.length * (1.0 / item.speed)
                c, d = cosh(x), sinh(x)
                p, v = p * c - v * d * item.impedance, v * c - p * d * (1.0 / item.impedance)
                last = item
            elif isinstance(item, Flame):
                v = v + v * exp(s * (-item.lag)) * item.gain
            else:
                x = s * item.length * (1.0 / item.speed)
                c, d = cosh(x), sinh(x)
                clear = c + d * item.resistance
                p, v = p * clear, v * clear - p * d * item.share
        product = None
        for leak in self.branches():
            factor = p * (1.0 - self.outlet) - (v - p * leak) * ((1.0 + self.outlet) * last.impedance)
            product = factor if product is None else product * factor
        return product

    # --------------------------------------------------------------- the matrix
    def matrix(self, s: complex) -> NDArray[np.complex128]:
        """Equations for the two waves in each duct, referred to the ends where they are large, and one amplitude per tube."""
        blocks = [self._one_can(s, leak) for leak in self.branches()]
        if len(blocks) == 1:
            return blocks[0]
        # The unknowns of can A and can B are the sum and the difference of the two symmetries.
        half = 0.5 * (blocks[0] + blocks[1]), 0.5 * (blocks[0] - blocks[1])
        return np.block([[half[0], half[1]], [half[1], half[0]]])

    def _one_can(self, s: complex, leak: float) -> NDArray[np.complex128]:
        ducts = [item for item in self.elements if isinstance(item, Duct)]
        tubes = [item for item in self.elements if isinstance(item, Tube)]
        size = 2 * len(ducts) + len(tubes)
        rows: list[NDArray[np.complex128]] = []

        def state(k: int, at_end: bool) -> tuple[NDArray[np.complex128], NDArray[np.complex128]]:
            """Pressure and velocity in duct ``k`` as rows over the unknowns."""
            phase = cmath.exp(-s * ducts[k].length / ducts[k].speed)
            p, v = np.zeros(size, dtype=complex), np.zeros(size, dtype=complex)
            forward, backward = (phase, 1.0) if at_end else (1.0, phase)
            p[2 * k], p[2 * k + 1] = forward, backward
            v[2 * k], v[2 * k + 1] = forward / ducts[k].impedance, -backward / ducts[k].impedance
            return p, v

        p, v = state(0, False)
        rows.append((1.0 - self.inlet) * p + (1.0 + self.inlet) * ducts[0].impedance * v)
        duct, tube = -1, 0
        for item in self.elements:
            if isinstance(item, Duct):
                if duct >= 0:
                    start_p, start_v = state(duct + 1, False)
                    rows += [p - start_p, v - start_v]
                duct += 1
                p, v = state(duct, True)
            elif isinstance(item, Flame):
                v = v * (1.0 + item.gain * cmath.exp(-s * item.lag))
            else:
                x = s * item.length / item.speed
                amplitude = np.zeros(size, dtype=complex)
                amplitude[2 * len(ducts) + tube] = 1.0
                rows.append(p - amplitude * (cmath.cosh(x) + item.resistance * cmath.sinh(x)))
                v = v - item.share * amplitude * cmath.sinh(x)
                tube += 1
        rows.append((1.0 - self.outlet) * p - (1.0 + self.outlet) * ducts[-1].impedance * (v - leak * p))
        return np.array(rows)


def _ducts(source: random.Random) -> tuple[Duct, Duct, Duct]:
    """Plenum, burner and hot chamber."""
    ratio = source.uniform(3.0, 7.0)  # temperature
    plenum, burner = source.uniform(0.3, 1.0), source.uniform(0.05, 0.3)
    narrow = source.uniform(2.0, 6.0)  # area of the chamber over that of the burner
    return (Duct(plenum, 1.0, 1.0), Duct(burner, 1.0, narrow),
            Duct(source.uniform(0.5, 1.5) * ratio ** 0.5, ratio ** 0.5, ratio ** -0.5))


def draw(family: str, number: int) -> Network:
    """Problem ``number`` of a family; the same number always gives the same problem."""
    source = random.Random(f"r4/{family}/{number}")
    ends = source.uniform(0.85, 1.0), source.choice((-1.0, 1.0)) * source.uniform(0.7, 0.98)
    if family == "long delays":
        plenum, burner, chamber = _ducts(source)
        base = cmath.pi / (chamber.length / chamber.speed)
        lag = 2.0 * cmath.pi / base * source.uniform(0.5, 15.0)
        flame = Flame(source.uniform(0.3, 3.0), lag)
        bottom = base * source.uniform(0.2, 2.0)
        height = base * min(1.5, 5.0 * 2.0 * cmath.pi / lag / base)  # about five of the intrinsic modes
        return Network(family, number, (plenum, burner, flame, chamber), *ends, (-0.12 * base, 0.12 * base, bottom, bottom + height))
    if family == "absorbers":
        chamber = Duct(1.0, 1.0, 1.0)
        where = source.uniform(0.0, 0.3)
        tube = Tube(source.uniform(0.02, 0.15), source.uniform(0.4, 0.9) * 0.5, source.uniform(0.6, 1.0), source.uniform(0.02, 0.3))
        network = Network(family, number, (Duct(where, 1.0, 1.0), tube, replace(chamber, length=1.0 - where)), *ends, (0.0, 0.0, 0.0, 0.0))
        return _beside_an_exceptional_point(network, source)
    plenum, burner, chamber = _ducts(source)
    base = cmath.pi / (chamber.length / chamber.speed)
    flame = Flame(source.uniform(0.1, 1.5), 2.0 * cmath.pi / base * source.uniform(0.2, 2.0))
    bottom = base * source.uniform(0.2, 2.0)
    return Network(family, number, (plenum, burner, flame, chamber), *ends, (-0.25 * base, 0.25 * base, bottom, bottom + 1.3 * base),
                   10.0 ** source.uniform(-7.0, -1.0))


def _with(network: Network, length: float, resistance: float) -> Network:
    elements = tuple(replace(item, length=length, resistance=resistance) if isinstance(item, Tube) else item for item in network.elements)
    return replace(network, elements=elements)


def _beside_an_exceptional_point(network: Network, source: random.Random) -> Network:
    """Change length and resistance of the tube until two modes are one, then step away by a chosen distance."""
    tube = next(item for item in network.elements if isinstance(item, Tube))
    for _ in range(200):
        mode = source.randint(1, 4)
        x = np.array([-0.05 * mode, cmath.pi * mode * source.uniform(0.9, 1.1), 0.0, source.uniform(0.02, 0.6)])
        x[2] = 0.5 * cmath.pi * tube.speed / x[1]
        for _ in range(40):
            values = _double(network, x)
            slopes = np.empty((4, 4))
            for k in range(4):
                step = 1e-6 * max(abs(x[k]), 1e-3)
                moved = x.copy()
                moved[k] += step
                slopes[:, k] = (_double(network, moved) - values) / step
            try:
                change = np.linalg.solve(slopes, -values)
            except np.linalg.LinAlgError:
                break
            x = x + change * min(1.0, 0.3 / float(np.max(np.abs(change / np.array([0.3, x[1], x[2], 0.3])))))
            if np.max(np.abs(change)) < 1e-13:
                break
        good = np.max(np.abs(_double(network, x))) < 1e-9 and 0.0 < x[3] < 2.0 and 0.05 < x[2] < 1.5 and x[1] > 1.0 and -1.0 < x[0] < 0.0
        if good:
            away = 10.0 ** source.uniform(-9.0, -1.5)
            near = _with(network, float(x[2]) * (1.0 + away), float(x[3]) * (1.0 + away * source.uniform(-1.0, 1.0)))
            return replace(near, window=(float(x[0]) - 1.2, float(x[0]) + 1.2, max(float(x[1]) - 1.9, 0.4), float(x[1]) + 1.9))
    raise RuntimeError(f"no exceptional point for {network.family} {network.number}")


def _double(network: Network, x: NDArray[np.float64]) -> NDArray[np.float64]:
    """Function and derivative at ``x[0] + i x[1]`` for a tube of length ``x[2]`` and resistance ``x[3]``."""
    from .proof import PAIR, Pair

    pair = _with(network, float(x[2]), float(x[3]))(Pair(complex(x[0], x[1]), 1.0 + 0j), PAIR)
    return np.array([pair.value.real, pair.value.imag, pair.slope.real, pair.slope.imag])
