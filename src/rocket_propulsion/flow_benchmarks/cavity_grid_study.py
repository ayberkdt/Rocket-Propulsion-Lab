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
from .cavity_pressure import CavityPressure, _recover_pressure, reconstruct_cavity_pressure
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
_PRESSURE_HIGHER_CORRECTION_ORDER = 5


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
    additional_level: CavityGridLevel | None = None
    higher_correction_order: int | None = None
    tangential_correction_orders: tuple[int, int] | None = None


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


def _prolong_pressure_correction(remainder: FloatGrid, size: int) -> FloatGrid:
    source = np.arange(1, remainder.shape[0] + 1, dtype=np.float64)
    ratio = (size + 1) // (source.size + 1)
    target = np.arange(1, size + 1, dtype=np.float64) / ratio
    interior = np.clip(target, source[0], source[-1])
    interpolate = import_module("scipy.interpolate")
    spline = interpolate.RectBivariateSpline(source, source, remainder)
    return cast(FloatGrid, spline(interior, interior))


def _correction_weight(distance: FloatGrid, *, start: float = 1.5) -> FloatGrid:
    transition = np.clip(distance - start, 0, 1)
    return transition**2 * (3 - 2 * transition)


def _three_grid_pressure(coarse: FloatGrid, medium: FloatGrid, fine: FloatGrid) -> FloatGrid:
    estimate = _richardson_pressure(medium, fine)
    coarser_estimate = _richardson_pressure(coarse, medium)
    remainder = estimate[1::2, 1::2] - coarser_estimate
    remainder /= 2**_PRESSURE_CORRECTION_ORDER - 1
    correction = _prolong_pressure_correction(remainder, estimate.shape[0])

    target = np.arange(1, medium.shape[0] + 1, dtype=np.float64) / 2
    # Apply the correction only where the coarse grid supports it. Taper
    # across one coarse cell to avoid a discontinuity at the edge of that region.
    wall_distance = np.minimum(target, coarse.shape[0] + 1 - target)
    weight = _correction_weight(wall_distance)
    estimate += weight[:, None] * weight[None, :] * correction
    mid = estimate.shape[0] // 2
    return estimate - estimate[mid, mid]


def _four_grid_pressure(
    smallest: FloatGrid,
    coarse: FloatGrid,
    medium: FloatGrid,
    fine: FloatGrid,
    base: FloatGrid,
    *,
    correction_orders: tuple[int, int] = (
        _PRESSURE_CORRECTION_ORDER,
        _PRESSURE_HIGHER_CORRECTION_ORDER,
    ),
) -> FloatGrid:
    """Cancel successive modeled pressure errors on nested square grids."""
    low = _richardson_pressure(smallest, coarse)
    middle = _richardson_pressure(coarse, medium)
    high = _richardson_pressure(medium, fine)

    first_order, second_order = correction_orders
    first_factor = 2**first_order - 1
    low_correction = (middle[1::2, 1::2] - low) / first_factor
    high_correction = (high[1::2, 1::2] - middle) / first_factor
    low_corrected = middle[1::2, 1::2] + low_correction
    high_corrected = high[3::4, 3::4] + high_correction[1::2, 1::2]
    higher_correction = (high_corrected - low_corrected) / (2**second_order - 1)
    size = high.shape[0]
    high += _prolong_pressure_correction(high_correction, size)
    high += _prolong_pressure_correction(higher_correction, size)

    # The moving lid is discontinuous at its two corners. Use the compact
    # map there, tapering in units of the smallest grid's spacing.
    axis = np.arange(1, size + 1, dtype=np.float64) / 4
    lid_distance = smallest.shape[0] + 1 - axis
    side_distance = np.minimum(axis, lid_distance)
    corner_distance = np.hypot(lid_distance[:, None], side_distance[None, :])
    estimate = base + _correction_weight(corner_distance) * (high - base)
    mid = size // 2
    return estimate - estimate[mid, mid]


def _transfer_tangential_pressure(normal: FloatGrid, tangential: FloatGrid) -> FloatGrid:
    # Use the revised horizontal pressure differences on each row with the
    # existing pressure on the central vertical line as the integration datum.
    center = normal.shape[1] // 2
    correction = tangential - normal
    return normal + (correction - correction[:, center : center + 1])


def _refine_pressure_interior(
    compact: FloatGrid, quintic: FloatGrid, *, coarsest_nodes: int
) -> FloatGrid:
    # The six-point stencil extends up to three coarse spacings from an edge.
    # Retain the compact result in the wall layer and taper over one interval.
    intervals = coarsest_nodes - 1
    axis = np.arange(1, compact.shape[0] + 1) * (intervals / (compact.shape[0] + 1))
    distance = np.minimum(axis, intervals - axis)
    weight = _correction_weight(distance, start=2.0)
    return compact + weight[:, None] * weight[None, :] * (quintic - compact)


def _solve_zero_boundary_laplacian(rhs: FloatGrid) -> FloatGrid:
    """Invert the positive five-point Laplacian with zero Dirichlet values."""

    def eigenvalues(count: int) -> FloatGrid:
        return 4.0 * np.sin(np.pi * np.arange(1, count + 1) / (2 * (count + 1))) ** 2

    rows, columns = rhs.shape
    spectrum = eigenvalues(rows)[:, None] + eigenvalues(columns)[None, :]
    multiplier = 1.0 / (4 * (rows + 1) * (columns + 1) * spectrum)
    return _numpy_poisson(rhs, multiplier)


def _reconcile_pressure_interior(
    base: FloatGrid, candidate: FloatGrid, *, coarsest_nodes: int
) -> FloatGrid:
    """Fit the revised edge differences with the centerlines and wall band fixed."""
    size = base.shape[0]
    mid = size // 2
    # The two coarsest-grid intervals used for the wall band end at this index.
    rim = 2 * ((size + 1) // (coarsest_nodes - 1)) - 1
    halves = (slice(rim, mid + 1), slice(mid, size - rim))
    difference = _refine_pressure_interior(base, candidate, coarsest_nodes=coarsest_nodes) - base
    pressure = base.copy()
    for rows in halves:
        for columns in halves:
            p = difference[rows, columns]
            # Normal equation for the least-squares edge fit in one quadrant.
            rhs = 4 * p[1:-1, 1:-1] - p[:-2, 1:-1] - p[2:, 1:-1] - p[1:-1, :-2] - p[1:-1, 2:]
            quadrant = pressure[rows, columns]
            quadrant[1:-1, 1:-1] += _solve_zero_boundary_laplacian(rhs)
    return pressure


def _project_interior_velocity(u: FloatGrid, v: FloatGrid, divergence: FloatGrid) -> None:
    """Apply the minimum-norm correction for the centered interior divergence."""
    # The unscaled divergence D couples velocity nodes one step away.
    # D Dᵀ has diagonal 4 and neighbors at offsets of two. Each parity
    # therefore solves a separate Dirichlet problem with the existing DST-I.
    potential = np.empty_like(divergence)
    for row_parity in (0, 1):
        for column_parity in (0, 1):
            rhs = divergence[row_parity::2, column_parity::2]
            potential[row_parity::2, column_parity::2] = _solve_zero_boundary_laplacian(rhs)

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
    additional = None
    if fine_study and pressure is not None:
        initial = replace(field.case, nodes=GRID_NODES[0], tolerance=tolerance, max_steps=50)
        try:
            additional = solve_cavity_steady(initial)
        except ConvergenceError:
            pass  # The original three-grid study can still use its own initialization.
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
        start = results[-1] if results else additional
        if start is None:
            results.append(solve_cavity_steady(case))
            continue
        try:
            refined = solve_cavity_steady(case, coarse_start=start)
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
        additional_level = None
        tangential_orders = None
        if additional is not None:
            levels = (additional, coarse, medium, fine)
            smallest, low, middle, high = (
                reconstruct_cavity_pressure(result, cubic_tangential=True).interior
                for result in levels
            )
            compact = _four_grid_pressure(smallest, low, middle, high, extrapolated)
            smallest, low, middle, high = (
                _recover_pressure(result, "quintic").interior for result in levels
            )
            quintic = _four_grid_pressure(smallest, low, middle, high, compact)
            tangential_orders = (4, 5) if field.case.wall_closure == "thom" else (3, 4)
            smallest, low, middle, high = (
                _recover_pressure(result, "septic").interior for result in levels
            )
            tangential = _four_grid_pressure(
                smallest, low, middle, high, compact, correction_orders=tangential_orders
            )
            interior = _transfer_tangential_pressure(quintic, tangential)
            extrapolated = _refine_pressure_interior(
                compact, interior, coarsest_nodes=additional.case.nodes
            )
            smallest, low, middle, high = (
                _recover_pressure(result, "septic_tangential").interior for result in levels
            )
            # Include a cubic remainder for the compact wall-normal recovery.
            candidate = _four_grid_pressure(
                smallest, low, middle, high, compact, correction_orders=(3, 4)
            )
            extrapolated = _reconcile_pressure_interior(
                extrapolated, candidate, coarsest_nodes=additional.case.nodes
            )
            additional_level = CavityGridLevel(
                additional.case.nodes,
                1 / (additional.case.nodes - 1),
                additional.diagnostics.vorticity_residual_inf,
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
            additional_level=additional_level,
            higher_correction_order=_PRESSURE_HIGHER_CORRECTION_ORDER if additional_level else None,
            tangential_correction_orders=tangential_orders,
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
