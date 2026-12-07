"""Selected interior centerline samples from Ghia, Ghia & Shin (1982).

Tables I and II, Re = 100, 400 and 1000. Compare dimensionless velocities in lid-speed
units. Rounded spatial coordinates are used exactly as tabulated.
"""

from __future__ import annotations

from typing import TypedDict

import numpy as np

from .cavity import CavityResult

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


class CenterlineSample(TypedDict):
    coordinate_over_side: float
    computed_over_lid_speed: float
    reference_over_lid_speed: float


class CenterlineComparison(TypedDict):
    rms_error: float
    maximum_absolute_error: float
    samples: list[CenterlineSample]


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
        errors = computed - np.asarray(reference)
        comparisons[name] = {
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
