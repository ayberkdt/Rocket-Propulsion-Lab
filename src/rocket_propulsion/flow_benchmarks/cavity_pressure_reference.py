"""Spectral interior pressure references for the fixed square at Re 1000."""

from __future__ import annotations

from typing import Literal, TypedDict

import numpy as np

from .cavity import FloatGrid
from .cavity_pressure import CavityPressure

# Botella and Peyret (1998), N = 160. Use the 129-grid positions underlying
# the displayed coordinates. Reverse and reflect Table 10 for a right-moving lid.
_VERTICAL = (
    (7, 0.109689),
    (8, 0.109200),
    (9, 0.108566),
    (13, 0.104187),
    (22, 0.081925),
    (36, 0.040377),
    (58, 0.004434),
    (64, 0.0),
    (79, -0.000827),
    (94, 0.012122),
    (109, 0.034910),
    (122, 0.050329),
    (123, 0.050949),
    (124, 0.051514),
    (125, 0.052009),
)
_HORIZONTAL = (
    (8, 0.088445),
    (9, 0.087653),
    (10, 0.086716),
    (12, 0.084386),
    (20, 0.069511),
    (29, 0.047260),
    (30, 0.044848),
    (64, 0.0),
    (103, 0.034552),
    (110, 0.049029),
    (116, 0.065816),
    (121, 0.077154),
    (122, 0.078148),
    (123, 0.078685),
    (124, 0.078837),
)


class PressureSample(TypedDict):
    coordinate_over_side: float
    computed_over_density_lid_speed_squared: float
    reference_over_density_lid_speed_squared: float


class PressureCenterline(TypedDict):
    source_table: int
    rms_error: float
    maximum_absolute_error: float
    samples: list[PressureSample]


class NearLidPressureErrors(TypedDict):
    sample_count: int
    rms_error: float
    maximum_absolute_error: float


class SpectralPressureComparison(TypedDict):
    source_doi: str
    reference: Literal["cavity_center_zero"]
    centerlines: dict[str, PressureCenterline]
    near_lid: NearLidPressureErrors


def compare_spectral_pressure(
    pressure: CavityPressure | FloatGrid, *, reynolds: float, coarsest_nodes: int | None = None
) -> SpectralPressureComparison | None:
    """Compare both centerlines after shifting pressure to zero at the center."""
    if reynolds != 1000:
        return None
    interior = pressure.interior if isinstance(pressure, CavityPressure) else pressure
    nodes = interior.shape[0] + 2
    mid = interior.shape[0] // 2
    axis = np.arange(1, nodes - 1) / (nodes - 1)
    # A refinement study uses the same interior samples on every level.
    margin = 1 / (min(nodes, coarsest_nodes or nodes) - 1)
    center = interior[mid, mid]
    centerlines: dict[str, PressureCenterline] = {}
    for name, table, targets, field in (
        ("p_at_mid_x", 9, _VERTICAL, interior[:, mid]),
        ("p_at_mid_y", 10, _HORIZONTAL, interior[mid, :]),
    ):
        samples = tuple(
            (index / 128, value) for index, value in targets if margin <= index / 128 <= 1 - margin
        )
        positions, reference = zip(*samples, strict=True)
        values = np.interp(positions, axis, field - center)
        errors = values - np.asarray(reference)
        centerlines[name] = {
            "source_table": table,
            "rms_error": float(np.sqrt(np.mean(errors**2))),
            "maximum_absolute_error": float(np.max(np.abs(errors))),
            "samples": [
                {
                    "coordinate_over_side": position,
                    "computed_over_density_lid_speed_squared": float(value),
                    "reference_over_density_lid_speed_squared": target,
                }
                for position, value, target in zip(positions, values, reference, strict=True)
            ],
        }
    near_lid = np.asarray(
        [
            sample["computed_over_density_lid_speed_squared"]
            - sample["reference_over_density_lid_speed_squared"]
            for sample in centerlines["p_at_mid_x"]["samples"]
            if sample["coordinate_over_side"] >= 0.95
        ]
    )
    return {
        "source_doi": "10.1016/S0045-7930(98)00002-4",
        "reference": "cavity_center_zero",
        "centerlines": centerlines,
        "near_lid": {
            "sample_count": int(near_lid.size),
            "rms_error": float(np.sqrt(np.mean(near_lid**2))),
            "maximum_absolute_error": float(np.max(np.abs(near_lid))),
        },
    }
