"""Interior velocity references for the square lid-driven cavity.

Tables I and II, Re = 100, 400 and 1000. Compare dimensionless velocities in lid-speed
units. Rounded spatial coordinates are used exactly as tabulated.
"""

from __future__ import annotations

from typing import TypedDict

import numpy as np

from .cavity import CavityResult, FloatGrid

_REFERENCE_RE100 = (
    (
        "u_at_mid_x",
        (0.1016, 0.2813, 0.5, 0.7344, 0.8516),
        (-0.06434, -0.15662, -0.20581, 0.00332, 0.23151),
    ),
    (
        "v_at_mid_y",
        (0.0938, 0.2344, 0.5, 0.8047, 0.9063),
        (0.12317, 0.17527, 0.05454, -0.24533, -0.16914),
    ),
)

_REFERENCE_RE400 = (
    (
        "u_at_mid_x",
        (0.1016, 0.2813, 0.5, 0.7344, 0.8516),
        (-0.14612, -0.32726, -0.11477, 0.16256, 0.29093),
    ),
    (
        "v_at_mid_y",
        (0.0938, 0.1563, 0.2344, 0.8047, 0.8594),
        (0.22965, 0.28124, 0.30174, -0.38598, -0.44993),
    ),
)
_REFERENCE_RE1000 = (
    (
        "u_at_mid_x",
        (0.1016, 0.2813, 0.5, 0.7344, 0.8516),
        (-0.29730, -0.27805, -0.06080, 0.18719, 0.33304),
    ),
    (
        "v_at_mid_y",
        (0.0938, 0.1563, 0.5, 0.8594, 0.9063),
        (0.32627, 0.37095, 0.02526, -0.42665, -0.51550),
    ),
)

_REFERENCE_BY_REYNOLDS = {
    100.0: _REFERENCE_RE100,
    400.0: _REFERENCE_RE400,
    1000.0: _REFERENCE_RE1000,
}

# Botella and Peyret, Tables 9 and 10, N = 160. Coordinates are exact multiples
# of 1/128. Negate u and reflect x to describe a right-moving lid.
_SPECTRAL_VELOCITY = (
    (
        "u_at_mid_x",
        9,
        (
            (7, -0.1812881),
            (8, -0.2023300),
            (9, -0.2228955),
            (13, -0.3004561),
            (22, -0.3885691),
            (36, -0.2803696),
            (58, -0.1081999),
            (64, -0.0620561),
            (79, 0.0570178),
            (94, 0.1886747),
            (109, 0.3372212),
            (122, 0.4723329),
            (123, 0.5169277),
            (124, 0.5808359),
            (125, 0.6644227),
        ),
    ),
    (
        "v_at_mid_y",
        10,
        (
            (8, 0.2807056),
            (9, 0.2962703),
            (10, 0.3099097),
            (12, 0.3330442),
            (20, 0.3769189),
            (29, 0.3339924),
            (30, 0.3253592),
            (64, 0.0257995),
            (103, -0.3202137),
            (110, -0.4264545),
            (116, -0.5264392),
            (121, -0.4103754),
            (122, -0.3553213),
            (123, -0.2936869),
            (124, -0.2279225),
        ),
    ),
)


class CenterlineSample(TypedDict):
    coordinate_over_side: float
    computed_over_lid_speed: float
    reference_over_lid_speed: float


class CenterlineComparison(TypedDict):
    rms_error: float
    maximum_absolute_error: float
    samples: list[CenterlineSample]


class SpectralVelocityCenterline(TypedDict):
    source_table: int
    fine: CenterlineComparison
    extrapolated: CenterlineComparison


class SpectralVelocityComparison(TypedDict):
    source_doi: str
    centerlines: dict[str, SpectralVelocityCenterline]


def _profile_comparison(
    positions: tuple[float, ...], computed: FloatGrid, reference: tuple[float, ...]
) -> CenterlineComparison:
    errors = computed - np.asarray(reference)
    return {
        "rms_error": float(np.sqrt(np.mean(errors * errors))),
        "maximum_absolute_error": float(np.max(np.abs(errors))),
        "samples": [
            {
                "coordinate_over_side": position,
                "computed_over_lid_speed": float(value),
                "reference_over_lid_speed": target,
            }
            for position, value, target in zip(positions, computed, reference, strict=True)
        ],
    }


def compare_spectral_velocity(
    u: FloatGrid, v: FloatGrid, fine_u: FloatGrid, fine_v: FloatGrid
) -> SpectralVelocityComparison:
    """Compare both estimates at the same published stations on the shared grid."""
    spans = u.shape[0] - 1
    mid = u.shape[0] // 2
    centerlines: dict[str, SpectralVelocityCenterline] = {}
    for (name, table, samples), estimate, fine in zip(
        _SPECTRAL_VELOCITY, (u[:, mid], v[mid, :]), (fine_u[:, mid], fine_v[mid, :]), strict=True
    ):
        shared = [(index, value) for index, value in samples if (index * spans) % 128 == 0]
        indices = [index * spans // 128 for index, _ in shared]
        positions = tuple(index / 128 for index, _ in shared)
        reference = tuple(value for _, value in shared)
        centerlines[name] = {
            "source_table": table,
            "fine": _profile_comparison(positions, fine[indices], reference),
            "extrapolated": _profile_comparison(positions, estimate[indices], reference),
        }
    return {"source_doi": "10.1016/S0045-7930(98)00002-4", "centerlines": centerlines}


def ghia_centerline_comparison(result: CavityResult) -> dict[str, CenterlineComparison] | None:
    profiles = _REFERENCE_BY_REYNOLDS.get(result.case.reynolds)
    if profiles is None:
        return None
    mid = result.case.nodes // 2
    axis = np.linspace(0.0, 1.0, result.case.nodes)
    comparisons: dict[str, CenterlineComparison] = {}
    for (name, positions, reference), field in zip(
        profiles, (result.u[:, mid], result.v[mid, :]), strict=True
    ):
        computed = np.interp(positions, axis, field)
        comparisons[name] = _profile_comparison(positions, computed, reference)
    return comparisons


def ghia_re100_comparison(result: CavityResult) -> dict[str, dict[str, float]] | None:
    if result.case.reynolds != 100.0:
        return None
    comparisons = ghia_centerline_comparison(result)
    assert comparisons is not None
    return {
        name: {
            "rms_error": comparison["rms_error"],
            "maximum_absolute_error": comparison["maximum_absolute_error"],
        }
        for name, comparison in comparisons.items()
    }
