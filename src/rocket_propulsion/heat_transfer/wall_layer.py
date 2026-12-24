"""Coupled variable-property laminar momentum and thermal wall layers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from math import isfinite, sqrt

from rocket_propulsion.core.constants import STANDARD_GRAVITY_M_S2
from rocket_propulsion.core.errors import (
    ConvergenceError,
    DomainError,
    FeatureUnavailableError,
    InputError,
)
from rocket_propulsion.core.validation import integer, real
from rocket_propulsion.thermodynamics.real_fluids import WallFluidProperties, wall_fluid_isobar


@dataclass(frozen=True, slots=True)
class WallLayerPoint:
    eta: float
    distance_from_wall_m: float
    velocity_m_s: float
    temperature_k: float
    properties: WallFluidProperties


@dataclass(frozen=True, slots=True)
class WallLayerResult:
    wall_shear_pa: float
    heat_flux_into_fluid_w_m2: float
    heat_transfer_coefficient_w_m2_k: float | None
    skin_friction_coefficient: float
    reynolds_x: float
    prandtl_edge: float
    velocity_layer_thickness_m: float
    thermal_layer_thickness_m: float | None
    mach_max: float
    richardson_scale: float
    viscous_dissipation: bool
    collocation_nodes: int
    max_rms_residual: float
    similarity_extent: float
    profile: tuple[WallLayerPoint, ...]


def _validate_properties(state: WallFluidProperties) -> None:
    if not all(isfinite(value) and value > 0 for value in (
        state.density_kg_m3, state.viscosity_pa_s, state.conductivity_w_m_k,
        state.cp_j_kg_k, state.sound_speed_m_s,
    )):
        raise DomainError("Wall-layer properties must be finite and positive.", field="properties")


def _outer_crossing(y: tuple[float, ...], deficits: tuple[float, ...], threshold: float) -> float:
    for i in range(len(y) - 2, -1, -1):
        if deficits[i] > threshold:
            fraction = (deficits[i] - threshold) / (deficits[i] - deficits[i + 1])
            return y[i] + fraction * (y[i + 1] - y[i])
    return 0.0


def solve_laminar_wall_layer(
    properties_at_temperature: Callable[[float], WallFluidProperties],
    *,
    temperature_bounds_k: tuple[float, float],
    distance_along_wall_m: float,
    edge_velocity_m_s: float,
    edge_temperature_k: float,
    wall_temperature_k: float,
    viscous_dissipation: bool = False,
    samples: int = 121,
    tolerance: float = 1e-6,
    similarity_extent: float | None = None,
) -> WallLayerResult:
    """Solve a forced, steady, low-Mach laminar layer over an isothermal flat plate.

    Uses the mass-weighted similarity coordinate and the velocity, momentum
    flux, temperature and conduction flux as independent collocation states.
    There is no pressure gradient, crossflow, buoyancy term or transition model.
    See NACA TM 1275, https://ntrs.nasa.gov/citations/19930093950.
    """
    x = real(distance_along_wall_m, "distance_along_wall_m")
    speed = real(edge_velocity_m_s, "edge_velocity_m_s")
    t_edge = real(edge_temperature_k, "edge_temperature_k")
    t_wall = real(wall_temperature_k, "wall_temperature_k")
    lo, hi = (real(bound, "temperature_bounds_k") for bound in temperature_bounds_k)
    count = integer(samples, "samples")
    tol = real(tolerance, "tolerance")
    if x <= 0.0 or speed <= 0.0 or lo <= 0.0 or hi <= lo:
        raise InputError("Wall distance, edge velocity and ordered temperature bounds must be positive.")
    if speed * speed == 0.0:
        # The skin-friction and Richardson scales divide by speed**2.
        raise DomainError("The edge velocity is too small for a finite dynamic pressure.",
                          field="edge_velocity_m_s")
    if not (lo <= t_edge <= hi and lo <= t_wall <= hi):
        raise DomainError("Wall and edge temperatures must be inside the property bounds.", field="temperature_k")
    if not 25 <= count <= 2049 or not 1e-9 <= tol <= 1e-3:
        raise InputError("Use 25 to 2049 samples and a tolerance between 1e-9 and 1e-3.")
    if not isinstance(viscous_dissipation, bool):
        raise InputError("viscous_dissipation must be a boolean.", field="viscous_dissipation")
    edge = properties_at_temperature(t_edge)
    wall = properties_at_temperature(t_wall)
    _validate_properties(edge)
    _validate_properties(wall)
    if speed > 0.2 * edge.sound_speed_m_s:
        raise DomainError("The wall-layer approximation requires edge Mach <= 0.2.", field="edge_velocity_m_s")

    prandtl = edge.prandtl_number
    extent = max(14.0, 14.0 / sqrt(prandtl)) if similarity_extent is None else real(
        similarity_extent, "similarity_extent",
    )
    if not 6.0 <= extent <= 200.0:
        raise InputError("The similarity extent must lie between 6 and 200.", field="similarity_extent")

    try:
        np = import_module("numpy")
        solve_bvp = import_module("scipy.integrate").solve_bvp
    except ImportError as error:
        raise FeatureUnavailableError("The wall-layer solver requires the wall-layers extra.",
                         code="wall_layer_dependency_missing") from error

    scale = max(abs(t_wall - t_edge), speed**2 / edge.cp_j_kg_k, 1.0)
    wall_theta = (t_wall - t_edge) / scale
    dissipation = speed**2 / (edge.cp_j_kg_k * scale) if viscous_dissipation else 0.0

    def rhs(eta, values):
        stream, velocity, momentum_flux, theta, conduction_flux, _ = values
        trial = np.clip(t_edge + scale * theta, lo, hi)
        states = [properties_at_temperature(float(t)) for t in trial]
        for state in states:
            _validate_properties(state)
        density = np.array([state.density_kg_m3 / edge.density_kg_m3 for state in states])
        cm = density * np.array([state.viscosity_pa_s / edge.viscosity_pa_s for state in states])
        ch = density * np.array([state.conductivity_w_m_k / edge.conductivity_w_m_k for state in states])
        cp = np.array([state.cp_j_kg_k / edge.cp_j_kg_k for state in states])
        du = momentum_flux / cm
        dt = conduction_flux / ch
        return np.vstack((
            velocity, du, -0.5 * stream * du, dt,
            -prandtl * (0.5 * cp * stream * dt + dissipation * cm * du**2), 1.0 / density,
        ))

    def boundary(first, last):
        return np.array([first[0], first[1], first[3] - wall_theta, first[5], last[1] - 1.0, last[3]])

    mesh = np.linspace(0.0, extent, 151)
    momentum_guess = np.exp(-mesh / 2.0)
    thermal_rate = sqrt(prandtl) / 2.0
    theta_guess = wall_theta * np.exp(-mesh * thermal_rate)
    guess = np.vstack((mesh - 2 * (1 - momentum_guess), 1 - momentum_guess, momentum_guess / 2,
                       theta_guess, -thermal_rate * theta_guess, mesh))
    solved = solve_bvp(rhs, boundary, mesh, guess, tol=tol, max_nodes=6000)
    if not solved.success:
        raise ConvergenceError(f"Wall-layer collocation did not converge: {solved.message}", field="tolerance")
    endpoint_fluxes = (abs(float(solved.y[2, -1])), abs(float(solved.y[4, -1])))
    if max(endpoint_fluxes) > max(1e-8, tol * 0.1):
        raise ConvergenceError("Outer-edge flux is not negligible. Increase similarity_extent.", field="similarity_extent")

    # A squared output coordinate resolves the near-wall gradients even at high Prandtl number.
    eta = extent * np.linspace(0.0, 1.0, count)**2
    values = solved.sol(eta)
    # Reject out-of-domain converged fields. Clipping above only stabilizes nonlinear trial evaluations.
    interior_t = t_edge + scale * solved.sol(np.linspace(0.0, extent, 4 * solved.x.size))[3]
    if np.min(interior_t) < lo - 1e-9 or np.max(interior_t) > hi + 1e-9:
        raise DomainError("The wall-layer solution leaves the transport temperature range.", field="temperature_k")
    dy = sqrt(edge.kinematic_viscosity_m2_s * x / speed)
    profile = tuple(
        WallLayerPoint(float(z), float(row[5]) * dy, float(row[1]) * speed, t,
                       properties_at_temperature(t))
        for z, row in zip(eta, values.T, strict=True)
        for t in (float(np.clip(t_edge + scale * row[3], lo, hi)),)
    )
    lengths = tuple(point.distance_from_wall_m for point in profile)
    velocity_deficit = tuple(abs(1.0 - point.velocity_m_s / speed) for point in profile)
    thermal_deficit = tuple(abs(point.temperature_k - t_edge) for point in profile)
    thermal_span = max(thermal_deficit)
    mach = max(abs(point.velocity_m_s) / point.properties.sound_speed_m_s for point in profile)
    if mach > 0.2:
        raise DomainError("The solution exceeds the low-Mach wall-layer envelope.", field="edge_velocity_m_s")
    tau = edge.viscosity_pa_s * speed / dy * float(values[2, 0])
    q = -edge.conductivity_w_m_k * scale / dy * float(values[4, 0])
    delta_t = t_wall - t_edge
    return WallLayerResult(
        wall_shear_pa=tau, heat_flux_into_fluid_w_m2=q,
        heat_transfer_coefficient_w_m2_k=q / delta_t if delta_t != 0.0 else None,
        skin_friction_coefficient=2.0 * tau / (edge.density_kg_m3 * speed**2),
        reynolds_x=speed * x / edge.kinematic_viscosity_m2_s,
        prandtl_edge=prandtl, velocity_layer_thickness_m=_outer_crossing(lengths, velocity_deficit, 0.01),
        thermal_layer_thickness_m=_outer_crossing(lengths, thermal_deficit, 0.01 * thermal_span)
        if thermal_span > 1e-9 else None,
        mach_max=mach,
        richardson_scale=STANDARD_GRAVITY_M_S2 * x * abs(wall.density_kg_m3 / edge.density_kg_m3 - 1) / speed**2,
        viscous_dissipation=viscous_dissipation, collocation_nodes=solved.x.size,
        max_rms_residual=float(np.max(solved.rms_residuals)), similarity_extent=extent, profile=profile,
    )


def catalog_laminar_wall_layer(fluid: str, pressure_pa: float, **options) -> WallLayerResult:
    """Solve the wall layer with a NIST transport isobar for the chosen fluid."""
    isobar = wall_fluid_isobar(fluid, pressure_pa)
    return solve_laminar_wall_layer(
        isobar.at_temperature, temperature_bounds_k=isobar.info.temperature_bounds_k, **options,
    )
