"""Axial momentum with a prescribed viscosity field in a circular water tube."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from math import pi
from typing import Any

from rocket_propulsion.core.errors import DomainError, FeatureUnavailableError, InputError
from rocket_propulsion.core.validation import integer, numeric_range_guard, real


@dataclass(frozen=True, slots=True)
class TubeAxialMomentum:
    radius_centres: tuple[float, ...]
    angles_rad: tuple[float, ...]
    ring_area_fractions: tuple[float, ...]
    velocity_m_s: tuple[tuple[float, ...], ...]
    wall_shear_pa: tuple[float, ...]
    bulk_velocity_m_s: float
    pressure_gradient_pa_m: float
    relative_axial_force_residual: float


def _matrix(np: Any, sparse: Any, faces: Any, radii: Any, viscosity: Any, step: float) -> tuple[Any, Any]:
    ids = np.arange(viscosity.size).reshape(viscosity.shape)
    wall_link = viscosity[-1] * step / -np.log(radii[-1])
    interface = faces[1:-1, None]
    radial_links = step / (np.log(interface / radii[:-1, None]) / viscosity[:-1]
                           + np.log(radii[1:, None] / interface) / viscosity[1:])
    next_viscosity = np.roll(viscosity, -1, axis=1)
    # The first annulus encloses the axis. Centre quadrature of 1/r
    # gives a finite angular coefficient for the regular solution.
    angular_links = (np.diff(faces) / radii / step)[:, None] * 2.0 / (1.0 / viscosity + 1.0 / next_viscosity)
    left = np.r_[ids[:-1].ravel(), ids.ravel()]
    right = np.r_[ids[1:].ravel(), np.roll(ids, -1, axis=1).ravel()]
    link = np.r_[radial_links.ravel(), angular_links.ravel()]
    wall_ids = ids[-1]
    values = np.r_[link, link, -link, -link, wall_link]
    rows = np.r_[left, right, left, right, wall_ids]
    cols = np.r_[left, right, right, left, wall_ids]
    matrix = sparse.coo_matrix((values, (rows, cols)), shape=(viscosity.size, viscosity.size)).tocsc()
    return matrix, wall_link


@numeric_range_guard("inner_radius_m")
def tube_axial_momentum(
    inner_radius_m: float, effective_viscosity_pa_s: Callable[[Any, Any], Any], *,
    bulk_velocity_m_s: float | None = None, pressure_gradient_pa_m: float | None = None,
    radial_cells: int = 96, angular_cells: int = 48,
) -> TubeAxialMomentum:
    """Solve the parallel axial velocity and wall shear in a smooth tube.

    Prescribe either the bulk axial velocity or positive axial pressure
    drop per length, in the direction of increasing axial coordinate.
    The callback receives 1-D arrays of normalized radial centres and
    angles measured from the horizontal. It returns a positive dynamic
    viscosity broadcastable to the radial-by-angular cell grid. The
    same effective viscosity acts on both transverse gradients of
    axial velocity. Density and the prescribed viscosity field are
    held fixed during this momentum solve. Secondary advection and
    axial acceleration are outside the parallel-flow approximation.
    """
    radius = real(inner_radius_m, "inner_radius_m")
    rings = integer(radial_cells, "radial_cells")
    sectors = integer(angular_cells, "angular_cells")
    if radius <= 0.0 or not 8 <= rings <= 256 or not 8 <= sectors <= 256:
        raise InputError("Use a positive radius and 8–256 cells in each direction.")
    if not callable(effective_viscosity_pa_s):
        raise InputError("Supply a callable effective viscosity.")
    if (bulk_velocity_m_s is None) == (pressure_gradient_pa_m is None):
        raise InputError("Specify either bulk velocity or pressure gradient.")
    prescribed_bulk = None if bulk_velocity_m_s is None else real(bulk_velocity_m_s, "bulk_velocity_m_s")
    prescribed_gradient = None if pressure_gradient_pa_m is None else real(pressure_gradient_pa_m, "pressure_gradient_pa_m")
    if (prescribed_bulk is not None and prescribed_bulk < 0.0) or (prescribed_gradient is not None and prescribed_gradient < 0.0):
        raise InputError("Use nonnegative bulk velocity or pressure drop per length.")
    try:
        np = import_module("numpy")
        sparse = import_module("scipy.sparse")
        spsolve = import_module("scipy.sparse.linalg").spsolve
    except ImportError as exc:
        raise FeatureUnavailableError("The pipe momentum solver requires the wall-layers extra.") from exc
    faces = 1.0 - (1.0 - np.linspace(0.0, 1.0, rings + 1))**2
    radii = 0.5 * (faces[:-1] + faces[1:])
    areas = np.diff(faces**2)
    step = 2.0 * pi / sectors
    angles = step * (np.arange(sectors) + 0.5)
    supplied = effective_viscosity_pa_s(radii, angles)
    try:
        viscosity = np.broadcast_to(np.asarray(supplied, dtype=float), (rings, sectors))
    except (TypeError, ValueError) as exc:
        raise InputError("Viscosity must broadcast to the radial-by-angular cell grid.") from exc
    if not np.all(np.isfinite(viscosity)) or not np.all(viscosity > 0.0):
        raise InputError("Effective viscosity must be finite and positive throughout the bore.")
    viscosity_scale = float(np.max(viscosity))
    operator, wall_link = _matrix(np, sparse, faces, radii, viscosity / viscosity_scale, step)
    cell_areas = np.repeat(areas * step / 2.0, sectors)
    response = spsolve(operator, cell_areas).reshape(rings, sectors)
    bulk_response = float(areas @ np.mean(response, axis=1))
    if not np.all(np.isfinite(response)) or bulk_response <= 0.0:
        raise DomainError("The viscous section operator did not resolve a finite forward flow.", code="numeric_range")
    if prescribed_bulk is not None:
        scale = prescribed_bulk / bulk_response
        gradient = scale * viscosity_scale / radius**2
    else:
        assert prescribed_gradient is not None
        gradient = prescribed_gradient
        scale = gradient * radius**2 / viscosity_scale
    axial = scale * response
    shear = wall_link * axial[-1] * viscosity_scale / (radius * step)
    wall_force = 2.0 * float(np.mean(shear)) / radius
    residual = abs(wall_force / gradient - 1.0) if gradient else 0.0
    return TubeAxialMomentum(tuple(map(float, radii)), tuple(map(float, angles)), tuple(map(float, areas)),
                             tuple(tuple(map(float, row)) for row in axial), tuple(map(float, shear)),
                             scale * bulk_response, gradient, residual)
