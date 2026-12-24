"""Conservative developed heat transfer with a nonuniform axial velocity."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from importlib import import_module
from math import cosh, log1p, pi, sinh

from rocket_propulsion.core.errors import FeatureUnavailableError, InputError
from rocket_propulsion.core.validation import numeric_range_guard, real

from .tube_thermal_entry import TubeThermalEntryField, _radial_thermal_operator


@dataclass(frozen=True, slots=True)
class TubeDevelopedEnergy:
    """Cosine and sine temperature coefficients, starting with the mean."""

    wall_modes_k: tuple[tuple[float, float], ...]
    probe_modes_k: tuple[tuple[float, float], ...]
    relative_heat_balance_residual: float


@numeric_range_guard("molecular_conductivity_w_m_k")
def tube_developed_energy(
    field: TubeThermalEntryField, axial_velocity_m_s: Sequence[Sequence[float]], mean_outer_flux_w_m2: float,
    outer_flux_modes_w_m2: Sequence[tuple[float, float]], molecular_conductivity_w_m_k: float, *,
    wall_probe_depth_m: float = 0.0,
) -> TubeDevelopedEnergy:
    """Solve for the developed temperature relative to the mixed-mean fluid.

    Velocity is supplied on the radial rings of the thermal field. Angular
    cells span a full turn and are centred at half a cell from zero.
    The total heat input fixes the mixed-mean axial temperature gradient.
    Local advection of that gradient supplies each cell's axial heat
    transport, including its nonzero Fourier modes. Transverse thermal
    conductivity and solid boundary geometry come from the thermal field.
    Supply the same molecular conductivity used for that field.
    Properties and velocity are held fixed in the developed section.
    """
    k = real(molecular_conductivity_w_m_k, "molecular_conductivity_w_m_k")
    q_mean = real(mean_outer_flux_w_m2, "mean_outer_flux_w_m2")
    depth = real(wall_probe_depth_m, "wall_probe_depth_m")
    count = len(field.conductivity_ratios_by_order) - 1
    if k <= 0.0 or not 0.0 <= depth <= field.wall_thickness_m:
        raise InputError("Use positive molecular conductivity and a probe depth within the solid wall.")
    if count < 0 or len(outer_flux_modes_w_m2) != count:
        raise InputError("Supply a heat-flux pair for each nonzero thermal mode.")
    try:
        np = import_module("numpy")
        linear = import_module("scipy.linalg")
    except ImportError as exc:
        raise FeatureUnavailableError("The developed pipe energy solver requires the wall-layers extra.") from exc
    try:
        u = np.asarray(axial_velocity_m_s, dtype=float)
    except (TypeError, ValueError) as exc:
        raise InputError("Supply a rectangular axial velocity grid.") from exc
    if u.ndim != 2 or u.shape[0] != len(field.radius_centres) or u.shape[1] < 2 * (count + 1):
        raise InputError("Supply velocity on the thermal rings with at least two angles per thermal mode.")
    if not np.all(np.isfinite(u)) or np.any(u < 0.0):
        raise InputError("Use finite nonnegative axial velocities.")

    faces, centres = np.asarray(field.radius_faces), np.asarray(field.radius_centres)
    angular_cells = u.shape[1]
    # Integrate the axial enthalpy throughput. This term has the same
    # finite-volume measure as the heat supplied at the outside wall.
    flow = np.diff(faces**2)[:, None] * u
    total = float(np.sum(flow))
    if total <= 0.0:
        raise InputError("Developed heat transfer requires positive net axial flow.")
    flow_weights = flow / total
    order = np.arange(count + 1)
    phase = np.exp(1j * pi / angular_cells * order)
    mass_modes = np.fft.rfft(flow_weights, axis=1)[:, :count + 1]
    mass_modes[:, 1:] *= 2.0 / phase[1:]
    temp_scale = field.inner_radius_m / k
    wall_span = log1p(field.wall_thickness_m / field.inner_radius_m)
    probe_span = log1p(depth / field.inner_radius_m)
    fields, wall, probe = [], [], []
    q_modes = ((q_mean, 0.0), *outer_flux_modes_w_m2)
    for n, (cosine, sine) in enumerate(q_modes):
        q = complex(real(cosine, "outer_flux_modes_w_m2"), -real(sine, "outer_flux_modes_w_m2"))
        links, diag, inner, gain, admittance, transfer = _radial_thermal_operator(
            np, faces, centres, field.conductivity_ratios_by_order[n], n, wall_span, field.wall_to_fluid_conductivity_ratio,
        )
        rhs = -temp_scale * q_mean * mass_modes[:, n]
        rhs[-1] += temp_scale * q * gain * transfer
        banded = np.vstack((np.r_[0.0, -links], diag, np.r_[-links, 0.0])).astype(complex)
        if n == 0:
            residual = abs(float(np.sum(rhs).real)) / (abs(q_mean) * temp_scale) if q_mean else 0.0
            # The constant Neumann mode is pinned for the linear solve.
            # A single mixed-mean gauge, including all angular modes,
            # is then removed from both wall and probe.
            mode = np.r_[linear.solve_banded((1, 1), banded[:, :-1], rhs[:-1]), 0.0]
            at_probe_extra = temp_scale * q * probe_span / field.wall_to_fluid_conductivity_ratio
        else:
            mode = linear.solve_banded((1, 1), banded, rhs)
            at_probe_extra = (temp_scale * q * sinh(n * probe_span)
                              / (field.wall_to_fluid_conductivity_ratio * n * cosh(n * wall_span)))
        at_wall = transfer * mode[-1] + temp_scale * q * gain / (inner + admittance)
        fields.append(mode)
        wall.append(at_wall)
        probe.append(at_wall * cosh(n * (wall_span - probe_span)) / cosh(n * wall_span) + at_probe_extra)

    theta = (np.arange(angular_cells) + 0.5) * (2.0 * pi / angular_cells)
    fluid_temperature = (np.asarray(fields).T @ np.exp(1j * np.outer(order, theta))).real
    mixed = float(np.sum(flow_weights * fluid_temperature))
    wall[0] -= mixed
    probe[0] -= mixed
    return TubeDevelopedEnergy(tuple((float(v.real), float(-v.imag)) for v in wall),
                               tuple((float(v.real), float(-v.imag)) for v in probe), residual)
