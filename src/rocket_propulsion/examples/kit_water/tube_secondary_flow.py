"""Weak transverse buoyancy and its heat advection in a horizontal water tube."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from importlib import import_module
from math import cosh, log1p, pi
from typing import Any

from rocket_propulsion.core.errors import FeatureUnavailableError, InputError
from rocket_propulsion.core.validation import integer, numeric_range_guard, real

from .tube_thermal_entry import TubeThermalEntryPoint, _radial_thermal_operator


def _libraries() -> tuple[Any, Any, Any]:
    try:
        return import_module("numpy"), import_module("scipy.linalg"), import_module("scipy.special")
    except ImportError as exc:
        raise FeatureUnavailableError("The pipe secondary-flow solver requires the wall-layers extra.") from exc


def _basis(np: Any, jacobi: Any, radii: Any, n: int, size: int) -> tuple[Any, Any, Any, Any, Any]:
    """Evaluate the clamped radial streamfunction basis and strain factors."""
    t = radii**2
    s = 2.0 * t - 1.0
    p, dp, ddp = [], [], []
    for j in range(size):
        p.append(jacobi(j, 2, n, s))
        dp.append((j + n + 3) * jacobi(j - 1, 3, n + 1, s) if j > 0 else np.zeros_like(s))
        ddp.append((j + n + 3) * (j + n + 4) * jacobi(j - 2, 4, n + 2, s) if j > 1 else np.zeros_like(s))
    a = (1.0 - t)[:, None]
    q = a**2 * np.asarray(p).T
    qt = a**2 * np.asarray(dp).T - 2.0 * a * np.asarray(p).T
    qtt = a**2 * np.asarray(ddp).T - 4.0 * a * np.asarray(dp).T + 2.0 * np.asarray(p).T
    r = radii[:, None]
    radial_velocity_factor = n * r**max(n - 1, 0) * q
    radial_derivative = radial_velocity_factor + 2.0 * r**(n + 1) * qt
    strain_rr = n * (n - 1) * r**max(n - 2, 0) * q + 2.0 * n * r**n * qt
    strain_twice_rt = -2.0 * strain_rr - 4.0 * r**(n + 2) * qtt
    return r**n * q, radial_velocity_factor, radial_derivative, strain_rr, strain_twice_rt


@dataclass(frozen=True, slots=True)
class TubeSecondaryFlow:
    """Fourier coefficients of streamfunction divided by bore radius, in m/s."""

    inner_radius_m: float
    cosine_modes_m_s: tuple[tuple[float, ...], ...]
    sine_modes_m_s: tuple[tuple[float, ...], ...]

    def sample(self, radius_fractions: Sequence[float], angles_rad: Sequence[float]) -> tuple[Any, Any, Any]:
        """Return streamfunction, radial velocity and increasing-azimuth velocity on a polar grid."""
        np, _, special = _libraries()
        radii = np.asarray(tuple(real(value, "radius_fractions") for value in radius_fractions))
        angles = np.asarray(tuple(real(value, "angles_rad") for value in angles_rad))
        if np.any((radii < 0.0) | (radii > 1.0)):
            raise InputError("Radius fractions must be between zero and one.")
        stream, radial, tangent = np.zeros((3, len(radii), len(angles)))
        for n, (a, b) in enumerate(zip(self.cosine_modes_m_s, self.sine_modes_m_s, strict=True)):
            shape, radial_factor, slope, _, _ = _basis(np, special.eval_jacobi, radii, n, len(a))
            c, s = np.cos(n * angles), np.sin(n * angles)
            stream += np.outer(shape @ a, c) + np.outer(shape @ b, s)
            radial += np.outer(radial_factor @ b, c) - np.outer(radial_factor @ a, s)
            tangent -= np.outer(slope @ a, c) + np.outer(slope @ b, s)
        return self.inner_radius_m * stream, radial, tangent


@numeric_range_guard("inner_radius_m")
def tube_secondary_stokes_flow(
    inner_radius_m: float, effective_viscosity_m2_s: Callable[[Any], Any],
    upward_acceleration_m_s2: Callable[[Any, Any], Any], *, harmonics: int = 8, radial_order: int = 7,
    radial_quadrature: int = 80,
) -> TubeSecondaryFlow:
    """Solve linear incompressible transverse momentum in a horizontal tube.

    The two callables receive 1-D normalized radii, and the acceleration
    also receives a 1-D angular grid. The acceleration is the upward
    body force per unit mass, and is broadcast across the polar grid.
    A radially varying effective viscosity provides the Stokes stress.
    Setting the acceleration by the water density anomaly accounts for
    gravity within the Boussinesq approximation. This response is
    quasi-steady and omits crossflow inertia and anisotropic stress forcing.
    """
    radius = real(inner_radius_m, "inner_radius_m")
    count = integer(harmonics, "harmonics")
    order = integer(radial_order, "radial_order")
    quadrature = integer(radial_quadrature, "radial_quadrature")
    if radius <= 0.0 or not 0 <= count <= 32 or not 1 <= order <= 16 or not 4 * order <= quadrature <= 512:
        raise InputError("Use a positive radius, 0–32 angular modes, 1–16 radial modes and adequate radial quadrature.")
    if not callable(effective_viscosity_m2_s) or not callable(upward_acceleration_m_s2):
        raise InputError("Supply callable pipe viscosity and upward acceleration fields.")
    np, linear, special = _libraries()
    nodes, weights = special.roots_legendre(quadrature)
    r, weights = (nodes + 1.0) / 2.0, weights * (nodes + 1.0) / 4.0
    angles = np.linspace(0.0, 2.0 * pi, max(64, 4 * (count + 1)), endpoint=False)
    nu = np.broadcast_to(np.asarray(effective_viscosity_m2_s(r), dtype=float), r.shape)
    f = np.broadcast_to(np.asarray(upward_acceleration_m_s2(r, angles), dtype=float), (len(r), len(angles)))
    if not np.all(np.isfinite(nu)) or not np.all(nu > 0.0) or not np.all(np.isfinite(f)):
        raise InputError("Use finite acceleration and strictly positive finite viscosity throughout the bore.")
    radial_force = f * np.sin(angles)
    tangential_force = f * np.cos(angles)
    coefficients_cos, coefficients_sin = [], []
    for n in range(count + 1):
        _, radial_factor, slope, shear_rr, twice_shear_rt = _basis(np, special.eval_jacobi, r, n, order)
        c, s = np.cos(n * angles), np.sin(n * angles)
        # Dissipation in the clamped divergence-free basis. Pressure does no work.
        viscous_weights = weights * nu
        dissipation = 4.0 * shear_rr.T @ (viscous_weights[:, None] * shear_rr)
        dissipation += twice_shear_rt.T @ (viscous_weights[:, None] * twice_shear_rt)
        dissipation *= 0.5 if n else 1.0
        radial_work = radial_factor.T * weights
        tangent_work = slope.T * weights
        work_cos = -radial_work @ np.mean(radial_force * s, axis=1) - tangent_work @ np.mean(tangential_force * c, axis=1)
        work_sin = radial_work @ np.mean(radial_force * c, axis=1) - tangent_work @ np.mean(tangential_force * s, axis=1)
        cos_mode, sin_mode = linear.solve(dissipation, radius**2 * np.stack((work_cos, work_sin), axis=1),
                                          assume_a="pos").T
        coefficients_cos.append(tuple(map(float, cos_mode)))
        coefficients_sin.append(tuple(map(float, sin_mode)))
    return TubeSecondaryFlow(radius, tuple(coefficients_cos), tuple(coefficients_sin))


@dataclass(frozen=True, slots=True)
class TubeSecondaryTemperatureShift:
    wall_modes_k: tuple[tuple[float, float], ...]
    probe_modes_k: tuple[tuple[float, float], ...]
    cross_plane_source_balance: float


def _heat_advection(np: Any, flow: TubeSecondaryFlow, faces: Any, temperatures: Any, step: float) -> Any:
    azimuth_edges = step * np.arange(temperatures.shape[1])
    stream, _, _ = flow.sample(faces, azimuth_edges)
    radial_flux = np.roll(stream, -1, axis=1) - stream
    theta_flux = stream[:-1] - stream[1:]
    radial_heat = radial_flux[1:-1] * 0.5 * (temperatures[1:] + temperatures[:-1])
    angular_heat = theta_flux * 0.5 * (temperatures + np.roll(temperatures, 1, axis=1))
    divergence = np.roll(angular_heat, -1, axis=1) - angular_heat
    divergence[:-1] += radial_heat
    divergence[1:] -= radial_heat
    return -divergence / step


@numeric_range_guard("molecular_diffusivity_m2_s")
def tube_local_secondary_temperature_shift(
    point: TubeThermalEntryPoint, flow: TubeSecondaryFlow, mean_outer_flux_w_m2: float,
    outer_flux_modes_w_m2: Sequence[tuple[float, float]], molecular_diffusivity_m2_s: float,
    *, wall_probe_depth_m: float = 0.0, angular_cells: int = 128,
) -> TubeSecondaryTemperatureShift:
    """Evaluate the local first-order temperature response to transverse advection.

    Construct heat fluxes on the section faces using a single clamped
    streamfunction. The transverse source conserves fluid enthalpy, and
    the correction has zero velocity-weighted bulk mean. The solid keeps
    the imposed outer heat flux. Axial development of this correction
    and feedback on the buoyancy force are outside this local calculation.
    """
    field = point.fluid_field
    if field is None:
        raise InputError("Supply a thermal entrance result with its fluid field enabled.")
    if field.inner_radius_m != flow.inner_radius_m:
        raise InputError("The thermal field and secondary flow must have the same bore radius.")
    alpha = real(molecular_diffusivity_m2_s, "molecular_diffusivity_m2_s")
    depth = real(wall_probe_depth_m, "wall_probe_depth_m")
    mean_q = real(mean_outer_flux_w_m2, "mean_outer_flux_w_m2")
    count = len(field.temperature_per_outer_flux_m2_k_w) - 1
    angular = integer(angular_cells, "angular_cells")
    if alpha <= 0.0 or not 0.0 <= depth <= field.wall_thickness_m:
        raise InputError("Use positive molecular diffusivity and a probe depth within the wall.")
    if len(outer_flux_modes_w_m2) != count or not 4 * (count + 1) <= angular <= 2048:
        raise InputError("Supply a flux pair for each thermal mode and at least four angular cells per mode.")
    np, linear, _ = _libraries()
    faces, centres = np.asarray(field.radius_faces), np.asarray(field.radius_centres)
    temp = np.asarray(field.temperature_per_outer_flux_m2_k_w)
    step = 2.0 * pi / angular
    theta = step * (np.arange(angular) + 0.5)
    phase = np.outer(np.arange(1, count + 1), theta)
    modes = np.asarray([[real(v, "outer_flux_modes_w_m2") for v in pair] for pair in outer_flux_modes_w_m2]).reshape(count, 2)
    harmonics = modes[:, :1] * np.cos(phase) + modes[:, 1:] * np.sin(phase)
    temperatures = mean_q * (temp[0, :, None] - point.flow_weighted_temperature_per_outer_flux_m2_k_w[0])
    temperatures = temperatures + temp[1:].T @ harmonics
    source = _heat_advection(np, flow, faces, temperatures, step) / alpha
    scale = float(np.sum(np.abs(source)))
    balance = abs(float(np.sum(source))) / scale if scale > 0.0 else 0.0
    coefficients = np.fft.rfft(source, axis=1)[:, :count + 1] / angular
    coefficients[:, 1:] *= 2.0 * np.exp(-0.5j * step * np.arange(1, count + 1))
    wall_span = log1p(field.wall_thickness_m / field.inner_radius_m)
    depth_span = log1p(depth / field.inner_radius_m)
    wall, probe = [], []
    for n, rhs in enumerate(coefficients.T):
        links, diag, _, _, _, wall_gradient = _radial_thermal_operator(
            np, faces, centres, field.conductivity_ratios_by_order[n], n, wall_span, field.wall_to_fluid_conductivity_ratio,
        )
        banded = np.vstack((np.r_[0.0, -links], diag, np.r_[-links, 0.0])).astype(complex)
        if n == 0:
            # Set the last centre to zero for the singular Neumann mode,
            # then restore the zero velocity-weighted temperature gauge.
            interior = linear.solve_banded((1, 1), banded[:, :-1], rhs[:-1])
            at_wall = -np.dot(field.axial_flow_fractions[:-1], interior)
        else:
            at_wall = wall_gradient * linear.solve_banded((1, 1), banded, rhs)[-1]
        probe_gain = cosh(n * (wall_span - depth_span)) / cosh(n * wall_span)
        cosine, sine = float(at_wall.real), float(-at_wall.imag)
        wall.append((cosine, sine))
        probe.append((cosine * probe_gain, sine * probe_gain))
    return TubeSecondaryTemperatureShift(tuple(wall), tuple(probe), balance)
