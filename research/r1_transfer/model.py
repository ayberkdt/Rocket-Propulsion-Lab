"""Frequency and growth rate of the CVRC for many parameter sets at once.

The heat release follows the flow out of the oxidizer post with an index ``n`` and a lag ``tau``. Both enter the
dispersion function of the library in one product::

    D(s) = A(s; L, T) + n exp(-s tau) B(s; L, T)

``A`` and ``B`` are smooth in ``s`` once the resonance of the post is multiplied out. They are tabulated here at Chebyshev
nodes, with the functions of the library, for each length ``L`` of the post and for several gas temperatures ``T``.
Newton's method then finds the modes of a million parameter sets in a few minutes. ``check`` compares them with
:func:`rocket_propulsion.acoustics.chamber_modes.chamber_modes`.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from rocket_propulsion.acoustics.chamber_modes import _Family, _Response
from validation.cvrc import comparison as cvrc

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "tests" / "reference_data" / "injector_chamber_acoustics.json"
#: Window of the search in Hz and 1/s. The mode that is compared lies between WINDOW_HZ, as in ``validation/cvrc``.
WINDOW_HZ = (900.0, 1750.0)
FREQUENCIES, GROWTH_RATES, TEMPERATURES = (800.0, 1850.0), (-1200.0, 1400.0), (1300.0, 3200.0)
NODES = (26, 26, 14)

Array = NDArray[np.float64]
Complexes = NDArray[np.complex128]


@cache
def source() -> dict[str, Any]:
    return dict(json.loads(SOURCE.read_text("utf-8")))


def chebyshev_nodes(count: int, span: tuple[float, float]) -> Array:
    angles = math.pi * (np.arange(count) + 0.5) / count
    return np.asarray(0.5 * (span[0] + span[1]) + 0.5 * (span[1] - span[0]) * np.cos(angles))


def _basis(x: NDArray[Any], count: int, span: tuple[float, float]) -> tuple[Array, Array]:
    """Chebyshev polynomials and their derivatives at ``x``, one column per degree."""
    unit = (2.0 * x - span[0] - span[1]) / (span[1] - span[0])
    values, slopes = np.empty((count, x.size)), np.empty((count, x.size))
    values[0], values[1], slopes[0], slopes[1] = 1.0, unit, 0.0, 1.0
    for k in range(2, count):
        values[k] = 2.0 * unit * values[k - 1] - values[k - 2]
        slopes[k] = 2.0 * values[k - 1] + 2.0 * unit * slopes[k - 1] - slopes[k - 2]
    return values, slopes * 2.0 / (span[1] - span[0])


def _coefficients(values: NDArray[Any]) -> NDArray[Any]:
    """Chebyshev coefficients of a table along its first three axes."""
    for axis, count in enumerate(NODES):
        angles = np.pi * (np.arange(count) + 0.5) / count
        transform = 2.0 / count * np.cos(np.outer(np.arange(count), angles))
        transform[0] *= 0.5
        values = np.moveaxis(np.tensordot(transform, values, axes=(1, axis)), 0, axis)
    return values


def tabulate(length_m: float) -> Complexes:
    """Coefficients of ``A`` and ``B`` for one length of the post; axes frequency, growth rate, temperature, function."""
    frequencies, rates, temperatures = (chebyshev_nodes(n, span) for n, span in
                                        zip(NODES, (FREQUENCIES, GROWTH_RATES, TEMPERATURES), strict=True))
    table = np.empty((*NODES, 2), dtype=complex)
    for k, temperature in enumerate(temperatures):
        chamber, silent = cvrc.chamber(source(), length_m, interaction_index=1e-300, lag_s=0.0, temperature_k=float(temperature))
        _, answering = cvrc.chamber(source(), length_m, interaction_index=1.0, lag_s=0.0, temperature_k=float(temperature))
        family = _Family(chamber, 0, (1,))
        quiet, loud = _Response(silent, family.stations), _Response(answering, family.stations)
        for i, frequency in enumerate(frequencies):
            for j, rate in enumerate(rates):
                s = complex(rate, 2.0 * math.pi * frequency)
                clear = complex(np.prod([f(s) for part in loud.face for f in getattr(part, "denominators", ())]))
                without, with_one = family.dispersion(s, quiet(s)), family.dispersion(s, loud(s))
                table[i, j, k] = clear * without, clear * (with_one - without)
    return _coefficients(table)


@dataclass(frozen=True, slots=True)
class Section:
    """``A`` and ``B`` at one length and one temperature, as polynomials of frequency and growth rate."""

    parts: Complexes

    def __call__(self, frequency: Array, rate: Array, index: Array, lag_s: Array) -> tuple[Complexes, Complexes]:
        """``D`` and its derivative with respect to the growth rate, which is that with respect to ``s``."""
        one, _ = _basis(frequency, NODES[0], FREQUENCIES)
        two, slope = _basis(rate, NODES[1], GROWTH_RATES)
        inner = np.tensordot(self.parts, one, axes=(0, 0))  # growth degree, function, point
        values = np.einsum("jfp,jp->fp", inner, two)
        slopes = np.einsum("jfp,jp->fp", inner, slope)
        factor = index * np.exp(-(rate + 2j * np.pi * frequency) * lag_s)
        return values[0] + factor * values[1], slopes[0] + factor * (slopes[1] - lag_s * values[1])


def section(coefficients: Complexes, temperature_k: float) -> Section:
    column, _ = _basis(np.array([temperature_k]), NODES[2], TEMPERATURES)
    return Section(np.tensordot(coefficients, column[:, 0], axes=(2, 0)))


def least_damped(function: Callable[..., tuple[Complexes, Complexes]], index: Array, lag_s: Array) -> tuple[Array, Array]:
    """Mode with the largest growth rate inside :data:`WINDOW_HZ` for each parameter set; NaN where none is found."""
    best_f, best_g = np.full(index.shape, np.nan), np.full(index.shape, -np.inf)
    for frequency in np.linspace(925.0, 1725.0, 7):
        for rate in (-500.0, 100.0, 700.0):
            f, g = np.full(index.shape, frequency), np.full(index.shape, rate)
            alive = np.ones(index.shape, dtype=bool)
            step = np.full(index.shape, np.inf)
            for _ in range(14):
                rows = np.flatnonzero(alive & (step > 1e-7))
                if rows.size == 0:
                    break
                value, slope = function(f[rows], g[rows], index[rows], lag_s[rows])
                move = value / slope
                size = np.abs(move)
                move *= np.minimum(1.0, 600.0 / np.maximum(size, 1e-30))
                f[rows] -= move.imag / (2.0 * np.pi)
                g[rows] -= move.real
                step[rows] = size
                alive[rows] = ((f[rows] > FREQUENCIES[0]) & (f[rows] < FREQUENCIES[1])
                               & (g[rows] > GROWTH_RATES[0]) & (g[rows] < GROWTH_RATES[1]))
            found = alive & (step < 1e-3) & (f > WINDOW_HZ[0]) & (f < WINDOW_HZ[1]) & (g > best_g)
            best_f[found], best_g[found] = f[found], g[found]
    return best_f, np.where(np.isfinite(best_g), best_g, np.nan)
