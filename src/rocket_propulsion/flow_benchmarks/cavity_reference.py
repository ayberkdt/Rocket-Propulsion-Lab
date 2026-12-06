"""Selected interior centerline samples from Ghia, Ghia & Shin (1982).

Tables I and II, Re = 100. Compare dimensionless velocities in lid-speed
units. Rounded spatial coordinates are used exactly as tabulated.
"""

from __future__ import annotations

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


def ghia_re100_comparison(result: CavityResult) -> dict[str, dict[str, float]] | None:
    if result.case.reynolds != 100.0:
        return None
    mid = result.case.nodes // 2
    axis = np.linspace(0.0, 1.0, result.case.nodes)
    comparisons = {}
    for (name, positions, reference), field in zip(
        _REFERENCE_RE100, (result.u[:, mid], result.v[mid, :]), strict=True
    ):
        errors = np.interp(positions, axis, field) - np.asarray(reference)
        comparisons[name] = {
            "rms_error": float(np.sqrt(np.mean(errors * errors))),
            "maximum_absolute_error": float(np.max(np.abs(errors))),
        }
    return comparisons
