"""Axial development of thermal modes in a smooth circular tube."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from importlib import import_module
from math import cosh, fsum, log, log1p, sinh, tanh
from typing import Any

from rocket_propulsion.core.errors import DomainError, FeatureUnavailableError, InputError
from rocket_propulsion.core.validation import integer, numeric_range_guard, real

from .tube_angular_film import _conductivities, _kays_eddy_diffusivity_ratio, _momentum_rings


@dataclass(frozen=True, slots=True)
class TubeThermalEntryField:
    inner_radius_m: float
    wall_thickness_m: float
    wall_to_fluid_conductivity_ratio: float
    radius_faces: tuple[float, ...]
    radius_centres: tuple[float, ...]
    axial_flow_fractions: tuple[float, ...]
    temperature_per_outer_flux_m2_k_w: tuple[tuple[float, ...], ...]
    conductivity_ratios_by_order: tuple[tuple[tuple[float, float], ...], ...]


@dataclass(frozen=True, slots=True)
class TubeThermalEntryPoint:
    distance_m: float
    wall_temperature_per_outer_flux_m2_k_w: tuple[float, ...]
    flow_weighted_temperature_per_outer_flux_m2_k_w: tuple[float, ...]
    inner_to_outer_flux_amplitude: tuple[float, ...]
    probe_temperature_per_outer_flux_m2_k_w: tuple[float, ...] | None = None
    fluid_field: TubeThermalEntryField | None = None


def _radial_thermal_operator(np: Any, faces: Any, centers: Any, conductivities: Sequence[tuple[float, float]],
                             order: int, wall_log_span: float, wall_conductivity_ratio: float) -> tuple:
    radial, circumferential = np.asarray(conductivities).T
    widths = np.diff(faces)
    # Exact radial resistance from each centre to the connecting cylindrical face.
    links = 1.0 / (np.log(faces[1:-1] / centers[:-1]) / radial[:-1]
                   + np.log(centers[1:] / faces[1:-1]) / radial[1:])
    diagonal = order**2 * circumferential * widths / centers
    diagonal[:-1] += links
    diagonal[1:] += links
    inner_link = radial[-1] / -log(centers[-1])
    # Eliminate the conjugate wall temperature with the steady annulus solution.
    # Outer flux is per unit bore area. The solid trades heat between angles.
    span = order * wall_log_span
    gain = 1.0 / cosh(span)
    wall_admittance = wall_conductivity_ratio * order * tanh(span)
    wall_gradient = inner_link / (inner_link + wall_admittance)
    diagonal[-1] += wall_admittance * wall_gradient
    return links, diagonal, inner_link, gain, wall_admittance, wall_gradient


def _thermal_mode(
    np: Any, eigen: Any, faces: Any, centers: Any, mass: Any, conductivities: list[tuple[float, float]],
    order: int, wall_log_span: float, wall_conductivity_ratio: float, positions: Any, include_fluid_field: bool,
) -> tuple[Any, Any, Any, Any]:
    links, diagonal, inner_link, gain, wall_admittance, wall_gradient = _radial_thermal_operator(
        np, faces, centers, conductivities, order, wall_log_span, wall_conductivity_ratio,
    )
    root_mass = np.sqrt(mass)
    rates, vectors = eigen(diagonal / mass, -links / (root_mass[:-1] * root_mass[1:]))
    if order == 0:
        # The spatially constant mean has exactly zero decay. Its forced
        # response transports all of the net heat down the pipe.
        rates[0] = 0.0
    if not np.all(rates[1:] > 0.0) or (order > 0 and rates[0] <= 0.0):
        raise DomainError("The radial thermal operator does not resolve positive decay rates.", code="numeric_range")
    response = np.empty((len(rates), len(positions)))
    positive = rates > 0.0
    positive_rates = rates[positive, None]
    response[positive] = -np.expm1(-positive_rates * positions) / positive_rates
    response[~positive] = positions
    modes = vectors[-1, :, None] * gain * wall_gradient * response / root_mass[-1]
    at_last_center = vectors[-1] @ modes / root_mass[-1]
    mean = (root_mass @ vectors) @ modes / np.sum(mass)
    wall = wall_gradient * at_last_center + gain / (inner_link + wall_admittance)
    inner_flux = gain - wall_admittance * wall
    field = (vectors @ modes) / root_mass[:, None] if include_fluid_field else None
    return wall, mean, inner_flux, field


@numeric_range_guard("bulk_reynolds")
def tube_thermal_entry_step(
    inner_radius_m: float, molecular_conductivity_w_m_k: float, molecular_prandtl: float,
    bulk_reynolds: float, friction_reynolds: float, distances_m: Sequence[float], *, harmonics: int = 8,
    radial_cells: int = 128, momentum_model: str = "mixing_length",
    wall_thickness_m: float = 0.0, wall_conductivity_w_m_k: float = 1.0,
    wall_probe_depth_m: float | None = None,
    include_fluid_field: bool = False,
    eddy_diffusivity_law: Callable[[float, float, float], tuple[float, float]] | None = None,
    harmonic_eddy_diffusivity_law: Callable[[int, float, float, float], tuple[float, float]] | None = None,
) -> tuple[TubeThermalEntryPoint, ...]:
    """Return the response per unit applied flux after an axial heating step.

    Tuple entries run from the mean to the highest Fourier order. The
    incoming temperature is uniform. The velocity is fully developed and
    its shape is scaled to the specified bulk Reynolds number. Zero friction
    Reynolds number selects Poiseuille flow. The solid conducts radially and
    circumferentially at each section. Fluid and solid axial diffusion,
    buoyancy and variable properties are outside this parabolic model.
    Applied flux is based on bore area, including when a solid is present.
    With a probe depth specified from the bore, also return the conductive
    temperature at that depth. The probe does not disturb the solid or
    introduce a time lag. A zero-depth probe returns the bore response.
    Set include_fluid_field to return each Fourier response inside the
    bore, sampled in radius for a subsequent cross-sectional calculation.
    """
    radius = real(inner_radius_m, "inner_radius_m")
    conductivity = real(molecular_conductivity_w_m_k, "molecular_conductivity_w_m_k")
    prandtl = real(molecular_prandtl, "molecular_prandtl")
    reynolds = real(bulk_reynolds, "bulk_reynolds")
    re_tau = real(friction_reynolds, "friction_reynolds")
    thickness = real(wall_thickness_m, "wall_thickness_m")
    solid_k = real(wall_conductivity_w_m_k, "wall_conductivity_w_m_k")
    depth = None if wall_probe_depth_m is None else real(wall_probe_depth_m, "wall_probe_depth_m")
    count = integer(harmonics, "harmonics")
    cells = integer(radial_cells, "radial_cells")
    distances = tuple(real(value, "distances_m") for value in distances_m)
    if min(radius, conductivity, prandtl, reynolds, solid_k) <= 0.0 or min(re_tau, thickness) < 0.0:
        raise InputError("Use positive flow and material inputs with nonnegative wall thickness and friction Reynolds number.")
    if depth is not None and not 0.0 <= depth <= thickness:
        raise InputError("The probe depth from the bore must be inside the wall.", field="wall_probe_depth_m")
    if not 0 <= count <= 128 or not 8 <= cells <= 512 or not distances or min(distances) <= 0.0:
        raise InputError("Use positive downstream distances, 0–128 harmonics and 8–512 radial cells.")
    for field, law in (("eddy_diffusivity_law", eddy_diffusivity_law),
                       ("harmonic_eddy_diffusivity_law", harmonic_eddy_diffusivity_law)):
        if law is not None and not callable(law):
            raise InputError("Supply a callable diffusivity law.", field=field)
    try:
        np = import_module("numpy")
        eigen = import_module("scipy.linalg").eigh_tridiagonal
    except ImportError as exc:
        raise FeatureUnavailableError("The thermal entry solver requires the wall-layers extra.") from exc

    faces = [1.0 - (1.0 - i / cells)**2 for i in range(cells + 1)]
    rings, velocities = _momentum_rings(faces, re_tau, momentum_model)
    flow = [u * x * width for u, (x, width, _) in zip(velocities, rings, strict=True)]
    mass = np.asarray(flow) * ((reynolds * prandtl / 4.0) / fsum(flow))
    centers = np.asarray([x for x, _, _ in rings])
    coords = [(x, (1.0 - x) * re_tau, _kays_eddy_diffusivity_ratio(viscosity, prandtl)) for x, _, viscosity in rings]
    scalar = []
    for sample in coords:
        eddy = (sample[-1], sample[-1]) if eddy_diffusivity_law is None or re_tau == 0 else eddy_diffusivity_law(*sample)
        scalar.append(_conductivities(eddy, prandtl, "eddy_diffusivity_law"))

    stations = np.asarray(distances) / radius
    edges = np.asarray(faces)
    wall_span = log1p(thickness / radius)
    probe_span = None if depth is None else log1p(depth / radius)
    solid_ratio = solid_k / conductivity
    results = []
    probe_modes = []
    scalar_conductivity = tuple(scalar) if include_fluid_field else ()
    mode_conductivities = []
    for order in range(count + 1):
        field_values = scalar
        if order > 0 and harmonic_eddy_diffusivity_law is not None and re_tau > 0.0:
            field_values = [_conductivities(harmonic_eddy_diffusivity_law(order, *sample), prandtl,
                                            "harmonic_eddy_diffusivity_law") for sample in coords]
        result = _thermal_mode(np, eigen, edges, centers, mass, field_values, order, wall_span, solid_ratio,
                               stations, include_fluid_field)
        results.append(result)
        if include_fluid_field:
            mode_conductivities.append(scalar_conductivity if field_values is scalar else tuple(field_values))
        if probe_span is not None:
            wall = result[0]
            if order == 0:
                probe_modes.append(wall + probe_span / solid_ratio)
            else:
                # Solve the annulus with the modeled bore temperature and
                # the imposed outer flux. This avoids subtracting growing modes.
                denominator = cosh(order * wall_span)
                probe_modes.append((wall * cosh(order * (wall_span - probe_span))
                                    + sinh(order * probe_span) / (solid_ratio * order)) / denominator)
    temperature_scale = radius / conductivity
    field_grid = (radius, thickness, solid_ratio, tuple(faces), tuple(float(value) for value in centers),
                  tuple(float(value) for value in mass / np.sum(mass))) if include_fluid_field else None
    return tuple(
        TubeThermalEntryPoint(
            distance, tuple(float(wall[i] * temperature_scale) for wall, _, _, _ in results),
            tuple(float(mean[i] * temperature_scale) for _, mean, _, _ in results),
            tuple(float(flux[i]) for _, _, flux, _ in results),
            tuple(float(probe[i] * temperature_scale) for probe in probe_modes) if probe_span is not None else None,
            TubeThermalEntryField(*field_grid, tuple(tuple(float(value * temperature_scale) for value in field[:, i])
                                                    for _, _, _, field in results),
                                  tuple(mode_conductivities)) if field_grid is not None else None,
        )
        for i, distance in enumerate(distances)
    )
