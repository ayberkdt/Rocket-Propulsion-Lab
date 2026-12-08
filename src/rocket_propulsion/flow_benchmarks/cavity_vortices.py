"""Locate the dominant recirculation centers of the square cavity benchmark."""

from __future__ import annotations

from dataclasses import dataclass
from math import dist
from typing import Literal

import numpy as np

from .cavity import CavityResult, FloatGrid

Point = tuple[float, float]
LocationMethod = Literal["quadratic", "grid-node"]

# Botella & Peyret (1998), Tables 6, 12 and 13, N=160. Reflect x and
# negate streamfunction to use the benchmark's right-moving lid convention.
_SPECTRAL_REFERENCE_DOI = "10.1016/S0045-7930(98)00002-4"
_SPECTRAL_RE1000 = {
    "primary": (6, (0.5308, 0.5652), -0.1189366),
    "lower_left": (13, (0.0833, 0.0781), 0.0002334528),
    "lower_right": (12, (0.8640, 0.1118), 0.001729717),
}


@dataclass(frozen=True)
class CavityVortexComparison:
    source_doi: str
    source_table: int
    position_over_side: Point
    streamfunction_over_side_lid_speed: float
    position_error_over_side: float
    streamfunction_absolute_error: float


@dataclass(frozen=True)
class CavityVortex:
    position_over_side: Point
    streamfunction_over_side_lid_speed: float
    location_method: LocationMethod
    comparison: CavityVortexComparison | None = None


def _positive_peaks(field: FloatGrid) -> list[tuple[int, int]]:
    interior = field[1:-1, 1:-1]
    nodes = len(interior)
    higher = interior > 0
    for row in range(3):
        for column in range(3):
            if (row, column) != (1, 1):
                higher &= interior > field[row : row + nodes, column : column + nodes]
    return [(int(row) + 1, int(column) + 1) for row, column in np.argwhere(higher)]


def _locate_peak(field: FloatGrid, row: int, column: int) -> tuple[Point, float, LocationMethod]:
    h = 1 / (len(field) - 1)
    patch = field[row - 1 : row + 2, column - 1 : column + 2]
    center = float(patch[1, 1])
    gx = float(patch[1, 2] - patch[1, 0]) / 2
    gy = float(patch[2, 1] - patch[0, 1]) / 2
    hxx = float(patch[1, 2] + patch[1, 0]) - 2 * center
    hyy = float(patch[2, 1] + patch[0, 1]) - 2 * center
    hxy = float(patch[2, 2] + patch[0, 0] - patch[2, 0] - patch[0, 2]) / 4
    determinant = hxx * hyy - hxy * hxy
    if determinant > 0:
        # Stationary point of the local quadratic in grid-index units.
        dx = (hxy * gy - hyy * gx) / determinant
        dy = (hxy * gx - hxx * gy) / determinant
        if abs(dx) < 1 and abs(dy) < 1:
            return (
                ((column + dx) * h, (row + dy) * h),
                center + (gx * dx + gy * dy) / 2,
                "quadratic",
            )
    return (column * h, row * h), center, "grid-node"


def cavity_vortices(result: CavityResult) -> dict[str, CavityVortex | None]:
    """Return the main minimum and the dominant positive peak in each lower corner."""
    field = result.streamfunction
    half = result.case.nodes // 2
    positive = _positive_peaks(field)
    candidates = {
        "primary": _positive_peaks(-field),
        "lower_left": [(row, col) for row, col in positive if row < half and col < half],
        "lower_right": [(row, col) for row, col in positive if row < half and col > half],
    }
    centers: dict[str, CavityVortex | None] = {}
    for name, indices in candidates.items():
        if not indices:
            centers[name] = None
            continue
        row, column = max(indices, key=lambda index: abs(field[index]))
        position, streamfunction, method = _locate_peak(field, row, column)
        comparison = None
        if result.case.reynolds == 1000:
            table, ref_position, ref_streamfunction = _SPECTRAL_RE1000[name]
            comparison = CavityVortexComparison(
                source_doi=_SPECTRAL_REFERENCE_DOI,
                source_table=table,
                position_over_side=ref_position,
                streamfunction_over_side_lid_speed=ref_streamfunction,
                position_error_over_side=dist(position, ref_position),
                streamfunction_absolute_error=abs(streamfunction - ref_streamfunction),
            )
        centers[name] = CavityVortex(position, streamfunction, method, comparison)
    return centers
