"""Three-grid refinement estimates for the isolated square cavity benchmark."""

from __future__ import annotations

from dataclasses import dataclass, replace
from importlib import import_module
from math import log2, ulp
from typing import Literal, cast

import numpy as np

from rocket_propulsion.core.errors import ConvergenceError

from .cavity import (
    GRID_NODES,
    CavityResult,
    FloatGrid,
    WallClosure,
    _interior_divergence_numerator,
    _numpy_poisson,
)
from .cavity_pressure import CavityPressure, reconstruct_cavity_pressure
from .cavity_pressure_reference import SpectralPressureComparison, compare_spectral_pressure
from .cavity_reference import (
    SpectralVelocityComparison,
    compare_spectral_velocity,
    ghia_centerline_comparison,
)
from .cavity_steady import solve_cavity_steady

_RESIDUAL_TOLERANCE = 1e-8
_FINE_RESIDUAL_TOLERANCE = 1e-7
_SAFETY_FACTOR = 1.25
_PRESSURE_CORRECTION_ORDER = 4


@dataclass(frozen=True)
class CavityGridEstimate:
    samples: tuple[float, float, float]
    trend: Literal["monotone", "oscillatory", "non-decreasing", "unresolved"]
    observed_order: float | None = None
    extrapolated_value: float | None = None
    fine_grid_gci_absolute: float | None = None
    fine_grid_gci_percent: float | None = None


@dataclass(frozen=True)
class CavityGridLevel:
    nodes: int
    spacing_over_side: float
    vorticity_residual_inf: float


@dataclass(frozen=True)
class CavityCenterlineChange:
    coarse_nodes: int
    fine_nodes: int
    u_at_mid_x_maximum_absolute_change: float
    v_at_mid_y_maximum_absolute_change: float


@dataclass(frozen=True)
class CavityPressureDifference:
    from_point_over_side: tuple[float, float]
    to_point_over_side: tuple[float, float]
    estimate: CavityGridEstimate


@dataclass(frozen=True)
class CavityGridReferenceErrors:
    rms_error: tuple[float, ...]
    maximum_absolute_error: tuple[float, ...]


@dataclass(frozen=True)
class CavityGridPressureErrors(CavityGridReferenceErrors):
    sample_count: int


@dataclass(frozen=True)
class CavityPressureExtrapolation:
    coarse_nodes: int
    medium_nodes: int
    fine_nodes: int
    assumed_order: int
    correction_order: int
    reference: Literal["cavity_center_zero"]
    interior: list[list[float]]
    spectral_comparison: SpectralPressureComparison | None


@dataclass(frozen=True)
class CavityVelocityExtrapolation:
    medium_nodes: int
    fine_nodes: int
    assumed_order: int
    u: list[list[float]]
    v: list[list[float]]
    interior_divergence_inf: float
    unprojected_interior_divergence_inf: float
    spectral_comparison: SpectralVelocityComparison | None


@dataclass(frozen=True)
class CavityGridStudy:
    wall_closure: WallClosure
    refinement_ratio: int
    safety_factor: float
    residual_tolerance: float
    levels: tuple[CavityGridLevel, ...]
    center_estimates: dict[str, CavityGridEstimate]
    centerline_changes: tuple[CavityCenterlineChange, ...]
    pressure_difference: CavityPressureDifference | None = None
    ghia_centerline_errors: dict[str, CavityGridReferenceErrors] | None = None
    spectral_pressure_errors: dict[str, CavityGridPressureErrors] | None = None
    pressure_extrapolation: CavityPressureExtrapolation | None = None
    velocity_extrapolation: CavityVelocityExtrapolation | None = None


def _estimate(samples: tuple[float, float, float]) -> CavityGridEstimate:
    coarse, medium, fine = samples
    coarse_delta = medium - coarse
    fine_delta = fine - medium
    roundoff = 32 * ulp(max(abs(value) for value in samples))
    if min(abs(coarse_delta), abs(fine_delta)) <= roundoff:
        return CavityGridEstimate(samples, "unresolved")
    if (coarse_delta > 0) != (fine_delta > 0):
        return CavityGridEstimate(samples, "oscillatory")
    if abs(coarse_delta) - abs(fine_delta) <= roundoff:
        return CavityGridEstimate(samples, "non-decreasing")

    # Equal refinement ratios give r**p = |delta_coarse / delta_fine|.
    ratio_to_order = abs(coarse_delta / fine_delta)
    correction = fine_delta / (ratio_to_order - 1)
    absolute_gci = _SAFETY_FACTOR * abs(correction)
    percent = 100 * (absolute_gci / abs(fine)) if abs(fine) > max(roundoff, absolute_gci) else None
    return CavityGridEstimate(
        samples, "monotone", log2(ratio_to_order), fine + correction, absolute_gci, percent
    )


def _centerline_change(coarse: CavityResult, fine: CavityResult) -> CavityCenterlineChange:
    stride = (fine.case.nodes - 1) // (coarse.case.nodes - 1)
    coarse_mid, fine_mid = coarse.case.nodes // 2, fine.case.nodes // 2
    shared_interior = slice(stride, -stride, stride)
    u_difference = fine.u[shared_interior, fine_mid] - coarse.u[1:-1, coarse_mid]
    v_difference = fine.v[fine_mid, shared_interior] - coarse.v[coarse_mid, 1:-1]
    return CavityCenterlineChange(
        coarse.case.nodes,
        fine.case.nodes,
        float(np.max(np.abs(u_difference))),
        float(np.max(np.abs(v_difference))),
    )


def _vertical_pressure_difference(interior: FloatGrid) -> float:
    # The normalized sample points align with every grid in GRID_NODES.
    quarter = (interior.shape[0] + 1) // 4
    return float(
        interior[3 * quarter - 1, 2 * quarter - 1] - interior[quarter - 1, 2 * quarter - 1]
    )


def _richardson_pressure(medium: FloatGrid, fine: FloatGrid) -> FloatGrid:
    # Fine interior index 1 is the first shared node. Both levels use the same cavity axes.
    shared_fine = fine[1::2, 1::2]
    estimate = shared_fine + (shared_fine - medium) / 3.0
    mid = estimate.shape[0] // 2
    return estimate - estimate[mid, mid]


def _three_grid_pressure(coarse: FloatGrid, medium: FloatGrid, fine: FloatGrid) -> FloatGrid:
    estimate = _richardson_pressure(medium, fine)
    coarser_estimate = _richardson_pressure(coarse, medium)
    remainder = estimate[1::2, 1::2] - coarser_estimate
    # Remove the modeled fourth-order remainder on the shared coarse nodes.
    remainder /= 2**_PRESSURE_CORRECTION_ORDER - 1

    source = np.arange(1, coarse.shape[0] + 1, dtype=np.float64)
    target = np.arange(1, medium.shape[0] + 1, dtype=np.float64) / 2
    interior = np.clip(target, source[0], source[-1])
    interpolate = import_module("scipy.interpolate")
    spline = interpolate.RectBivariateSpline(source, source, remainder)
    correction = cast(FloatGrid, spline(interior, interior))

    # Apply the correction only where the coarse grid supports it. Taper
    # across one coarse cell to avoid a discontinuity at the edge of that region.
    wall_distance = np.minimum(target, source.size + 1 - target)
    transition = np.clip(wall_distance - 1.5, 0, 1)
    weight = transition**2 * (3 - 2 * transition)
    estimate += weight[:, None] * weight[None, :] * correction
    mid = estimate.shape[0] // 2
    return estimate - estimate[mid, mid]


def _project_interior_velocity(u: FloatGrid, v: FloatGrid, divergence: FloatGrid) -> None:
    """Apply the minimum-norm correction for the centered interior divergence."""
    # The unscaled divergence D couples velocity nodes one step away.
    # D Dᵀ has diagonal 4 and neighbors at offsets of two. Each parity
    # therefore solves a separate Dirichlet problem with the existing DST-I.
    potential = np.empty_like(divergence)

    def eigenvalues(count: int) -> FloatGrid:
        return 4.0 * np.sin(np.pi * np.arange(1, count + 1) / (2 * (count + 1))) ** 2

    for row_parity in (0, 1):
        for column_parity in (0, 1):
            rhs = divergence[row_parity::2, column_parity::2]
            rows, columns = rhs.shape
            spectrum = eigenvalues(rows)[:, None] + eigenvalues(columns)[None, :]
            multiplier = 1.0 / (4 * (rows + 1) * (columns + 1) * spectrum)
            potential[row_parity::2, column_parity::2] = _numpy_poisson(rhs, multiplier)

    # Subtract Dᵀ times the potential. None of these updates touches a wall.
    u[2:-2, 3:-1] -= potential
    u[2:-2, 1:-3] += potential
    v[3:-1, 2:-2] -= potential
    v[1:-3, 2:-2] += potential


def _richardson_velocity(medium: CavityResult, fine: CavityResult) -> CavityVelocityExtrapolation:
    fine_u, fine_v = fine.u[::2, ::2], fine.v[::2, ::2]
    u = fine_u + (fine_u - medium.u) / 3.0
    v = fine_v + (fine_v - medium.v) / 3.0
    raw_divergence = _interior_divergence_numerator(u, v)
    _project_interior_velocity(u, v, raw_divergence)
    divergence = _interior_divergence_numerator(u, v)
    inverse_two_h = 0.5 * (medium.case.nodes - 1)
    return CavityVelocityExtrapolation(
        medium_nodes=medium.case.nodes,
        fine_nodes=fine.case.nodes,
        assumed_order=2,
        u=u.tolist(),
        v=v.tolist(),
        interior_divergence_inf=inverse_two_h * float(np.max(np.abs(divergence))),
        unprojected_interior_divergence_inf=inverse_two_h * float(np.max(np.abs(raw_divergence))),
        spectral_comparison=(
            compare_spectral_velocity(u, v, fine_u, fine_v) if fine.case.reynolds == 1000 else None
        ),
    )


def cavity_grid_study(
    field: CavityResult, *, pressure: CavityPressure | None = None
) -> CavityGridStudy:
    """Compare three aligned grids, using the supplied pressure when its field is reused."""
    fine_study = field.case.nodes == GRID_NODES[-1]
    grids = GRID_NODES[-3:] if fine_study else GRID_NODES[:3]
    tolerance = _FINE_RESIDUAL_TOLERANCE if fine_study else _RESIDUAL_TOLERANCE
    results = []
    for nodes in grids:
        if (
            field.case.nodes == nodes
            and field.diagnostics.method == "steady-newton"
            and field.diagnostics.vorticity_residual_inf <= tolerance
        ):
            results.append(field)
            continue
        case = replace(field.case, nodes=nodes, tolerance=tolerance, max_steps=50)
        if not results:
            results.append(solve_cavity_steady(case))
            continue
        try:
            refined = solve_cavity_steady(case, coarse_start=results[-1])
        except ConvergenceError:
            refined = solve_cavity_steady(case)
        results.append(refined)

    coarse, medium, fine = results

    comparisons = [
        comparison
        for result in results
        if (comparison := ghia_centerline_comparison(result)) is not None
    ]
    ghia_errors = None
    if comparisons:
        ghia_errors = {
            name: CavityGridReferenceErrors(
                tuple(comparison[name]["rms_error"] for comparison in comparisons),
                tuple(comparison[name]["maximum_absolute_error"] for comparison in comparisons),
            )
            for name in comparisons[0]
        }

    def center(values: FloatGrid) -> float:
        mid = values.shape[0] // 2
        return float(values[mid, mid])

    pressure_difference = None
    spectral_pressure_errors = None
    pressure_extrapolation = None
    if pressure is not None:
        pressure_fields = [
            pressure if result is field else reconstruct_cavity_pressure(result)
            for result in results
        ]
        samples = [_vertical_pressure_difference(level.interior) for level in pressure_fields]
        pressure_difference = CavityPressureDifference(
            (0.5, 0.25), (0.5, 0.75), _estimate((samples[0], samples[1], samples[2]))
        )
        extrapolated = _three_grid_pressure(
            pressure_fields[0].interior, pressure_fields[1].interior, pressure_fields[2].interior
        )
        pressure_extrapolation = CavityPressureExtrapolation(
            coarse_nodes=grids[0],
            medium_nodes=grids[1],
            fine_nodes=grids[2],
            assumed_order=2,
            correction_order=_PRESSURE_CORRECTION_ORDER,
            reference="cavity_center_zero",
            interior=extrapolated.tolist(),
            spectral_comparison=compare_spectral_pressure(
                extrapolated, reynolds=field.case.reynolds, coarsest_nodes=grids[0]
            ),
        )
        pressure_comparisons = [
            spectral["centerlines"]
            for level in pressure_fields
            if (
                spectral := compare_spectral_pressure(
                    level, reynolds=field.case.reynolds, coarsest_nodes=grids[0]
                )
            )
            is not None
        ]
        if pressure_comparisons:
            spectral_pressure_errors = {
                name: CavityGridPressureErrors(
                    tuple(profile[name]["rms_error"] for profile in pressure_comparisons),
                    tuple(
                        profile[name]["maximum_absolute_error"] for profile in pressure_comparisons
                    ),
                    len(pressure_comparisons[0][name]["samples"]),
                )
                for name in pressure_comparisons[0]
            }

    return CavityGridStudy(
        wall_closure=field.case.wall_closure,
        refinement_ratio=2,
        safety_factor=_SAFETY_FACTOR,
        residual_tolerance=tolerance,
        levels=tuple(
            CavityGridLevel(
                result.case.nodes,
                1 / (result.case.nodes - 1),
                result.diagnostics.vorticity_residual_inf,
            )
            for result in results
        ),
        center_estimates={
            "u_over_lid_speed": _estimate((center(coarse.u), center(medium.u), center(fine.u))),
            "v_over_lid_speed": _estimate((center(coarse.v), center(medium.v), center(fine.v))),
            "streamfunction_over_side_lid_speed": _estimate(
                (
                    center(coarse.streamfunction),
                    center(medium.streamfunction),
                    center(fine.streamfunction),
                )
            ),
        },
        centerline_changes=(_centerline_change(coarse, medium), _centerline_change(medium, fine)),
        pressure_difference=pressure_difference,
        ghia_centerline_errors=ghia_errors,
        spectral_pressure_errors=spectral_pressure_errors,
        pressure_extrapolation=pressure_extrapolation,
        velocity_extrapolation=_richardson_velocity(medium, fine),
    )
