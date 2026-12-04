"""Thermally developed forced-convection response of a smooth circular tube."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import exp, expm1, fsum, log, sqrt, tanh

from rocket_propulsion.core.errors import InputError
from rocket_propulsion.core.validation import integer, numeric_range_guard, real


@dataclass(frozen=True, slots=True)
class TubeAngularFilm:
    mean_w_m2_k: float
    harmonic_w_m2_k: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class TubeMomentumProfile:
    radius_fractions: tuple[float, ...]
    axial_velocity_plus: tuple[float, ...]
    eddy_viscosity_over_molecular: tuple[float, ...]
    bulk_velocity_plus: float
    bulk_reynolds: float

    @property
    def darcy_friction_factor(self) -> float:
        return 8.0 / self.bulk_velocity_plus**2


def tube_transverse_variance_ratio(
    samples: Sequence[tuple[float, float, float]],
) -> Callable[[float], float]:
    """Prepare the Baughn–Launder circumferential/radial diffusivity ratio.

    Samples provide increasing wall distance divided by radius (strictly
    between zero and one), radial velocity variance and circumferential
    velocity variance, in common units. The closure assumes that transverse
    scalar transport in both directions has the same turbulent time scale.
    Near the no-slip wall, the radial fluctuations decay quadratically and
    the circumferential fluctuations linearly. The two variances are equal
    at the axis by symmetry. The ratio is defined at interior fluid points.
    """
    rows = tuple(tuple(real(value, "velocity_variance_profile") for value in row) for row in samples)
    if len(rows) < 2 or any(len(row) != 3 or not 0.0 < row[0] < 1.0 or min(row[1:]) <= 0 for row in rows):
        raise InputError("Supply at least two interior wall distances with positive transverse variances.")
    distances = tuple(log(row[0]) for row in rows) + (0.0,)
    if any(left >= right for left, right in pairwise(distances)):
        raise InputError("Wall distances must increase strictly from the wall to the axis.")
    ratios = tuple(log(row[2]) - log(row[1]) for row in rows) + (0.0,)

    @numeric_range_guard("wall_distance_over_radius")
    def evaluate(wall_distance_over_radius: float) -> float:
        distance = real(wall_distance_over_radius, "wall_distance_over_radius")
        if not 0.0 < distance <= 1.0:
            raise InputError("Use a normalized wall distance in (0, 1].", field="wall_distance_over_radius")
        coordinate = log(distance)
        index = bisect_right(distances, coordinate)
        if index == 0:
            return exp(ratios[0] + 2.0 * (distances[0] - coordinate))
        if index == len(distances):
            return 1.0
        weight = (coordinate - distances[index - 1]) / (distances[index] - distances[index - 1])
        return exp(ratios[index - 1] + weight * (ratios[index] - ratios[index - 1]))

    return evaluate


def _pipe_eddy_viscosity_ratio(radius_fraction: float, wall_distance_plus: float) -> float:
    length_plus = 0.41 * wall_distance_plus * (-expm1(-wall_distance_plus / 26.0))
    stress = radius_fraction * length_plus**2
    return 2.0 * stress / (1.0 + sqrt(1.0 + 4.0 * stress))


def _cess_pipe_eddy_viscosity_ratio(radius_fraction: float, wall_distance_plus: float, friction_reynolds: float) -> float:
    # Eq. (12) in arXiv:2604.09454, with the pipe damping constant from
    # that study and the pipe Kármán constant from Pirozzoli et al. (2021).
    r = radius_fraction
    outer = (1.0 - r) * (1.0 + r) * (1.0 + 2.0 * r**2)
    damping = -expm1(-wall_distance_plus / 25.71)
    scale = 0.387 / 3.0 * friction_reynolds * outer * damping
    return 0.5 * scale**2 / (1.0 + sqrt(1.0 + scale**2))


def _momentum_rings(faces: list[float], re_tau: float, model: str) -> tuple[list[tuple[float, float, float]], list[float]]:
    if model not in ("mixing_length", "cess"):
        raise InputError("Select mixing_length or cess for the smooth-pipe momentum closure.", field="momentum_model")
    rings = []
    for left, right in pairwise(faces):
        radius = (left + right) / 2.0
        y_plus = (1.0 - radius) * re_tau
        viscosity = (_cess_pipe_eddy_viscosity_ratio(radius, y_plus, re_tau) if model == "cess"
                     else _pipe_eddy_viscosity_ratio(radius, y_plus))
        rings.append((radius, right - left, viscosity))

    # The total shear is linear in radius. Integrate the molecular plus
    # turbulent shear balance from the no-slip wall towards the centre.
    velocity = 0.0
    centers = [0.0] * len(rings)
    for i in range(len(rings) - 1, -1, -1):
        radius, width, viscosity = rings[i]
        drop = radius * width / (1.0 + viscosity)
        centers[i] = velocity + 0.5 * drop
        velocity += drop
    return rings, centers


@numeric_range_guard("friction_reynolds")
def fully_developed_tube_momentum_profile(
    friction_reynolds: float, *, momentum_model: str = "mixing_length", radial_cells: int = 128,
) -> TubeMomentumProfile:
    """Evaluate smooth-pipe momentum under an independently specified wall shear.

    Velocities are in friction units and sampled at annulus centres. Bulk
    velocity and Darcy friction follow from the area-weighted axial flow.
    The mixing-length and Cess options assume fully developed turbulent flow.
    """
    re_tau = real(friction_reynolds, "friction_reynolds")
    cells = integer(radial_cells, "radial_cells")
    if re_tau <= 0.0 or not 8 <= cells <= 4096:
        raise InputError("Use positive friction Reynolds number and 8–4096 radial cells.")
    faces = [1.0 - (1.0 - i / cells)**2 for i in range(cells + 1)]
    rings, velocities = _momentum_rings(faces, re_tau, momentum_model)
    bulk = 2.0 * re_tau * fsum(u * x * width for u, (x, width, _) in zip(velocities, rings, strict=True))
    return TubeMomentumProfile(
        tuple(ring[0] for ring in rings), tuple(u * re_tau for u in velocities),
        tuple(ring[2] for ring in rings), bulk, 2.0 * re_tau * bulk,
    )


def _kays_eddy_diffusivity_ratio(eddy_viscosity_ratio: float, prandtl: float) -> float:
    eddy_peclet = prandtl * eddy_viscosity_ratio
    return eddy_viscosity_ratio * eddy_peclet / (0.85 * eddy_peclet + 0.7)


def _pipe_inner_eddy_diffusivity_ratio(wall_distance_plus: float) -> float:
    wall_coordinate = 0.459 * wall_distance_plus
    return wall_coordinate**3 / (wall_coordinate**2 + 10.0**2)


def _pipe_wall_layer_eddy_diffusivity_ratio(wall_distance_plus: float, friction_reynolds: float) -> float:
    """Return radial alpha_t / nu for a thermally developed smooth pipe.

    Use the Pirozzoli wall law and cap it at the core diffusivity from
    the uniform-source curvature Cw = 6 in Pirozzoli and Modesti (2024).
    """
    return min(_pipe_inner_eddy_diffusivity_ratio(wall_distance_plus), friction_reynolds / (2.0 * 6.0))


@numeric_range_guard("friction_reynolds")
def tube_constant_wall_flux_radial_diffusivity(
    friction_reynolds: float, molecular_prandtl: float, *, momentum_model: str = "cess",
) -> Callable[[float], float]:
    """Return radial eddy diffusivity over viscosity as a function of y/R.

    Match the Pirozzoli inner wall law to the constant-mean-wall-flux core
    curvature Cw = 7 (Pirozzoli and Wei, JFM 1047, A7, Table 2). The core
    conductive plus turbulent diffusivity follows from the centreline
    velocity divided by bulk velocity in the cylindrical heat balance.
    This model assumes a smooth, hydrodynamically developed turbulent pipe.
    """
    tau = real(friction_reynolds, "friction_reynolds")
    pr = real(molecular_prandtl, "molecular_prandtl")
    if pr <= 0.0:
        raise InputError("Use a positive molecular Prandtl number.", field="molecular_prandtl")
    momentum = fully_developed_tube_momentum_profile(tau, momentum_model=momentum_model, radial_cells=256)
    center_to_bulk = momentum.axial_velocity_plus[0] / momentum.bulk_velocity_plus
    core = tau * center_to_bulk / (2.0 * 7.0) - 1.0 / pr
    if core <= 0.0:
        raise InputError("The friction Péclet number is too small for a turbulent core.")

    def evaluate(wall_distance_over_radius: float) -> float:
        distance = real(wall_distance_over_radius, "wall_distance_over_radius")
        if not 0.0 <= distance <= 1.0:
            raise InputError("Use a normalized wall distance in [0, 1].", field="wall_distance_over_radius")
        return min(_pipe_inner_eddy_diffusivity_ratio(distance * tau), core)

    return evaluate


def tube_radial_diffusivity_from_fluxes(
    molecular_prandtl: float, samples: Sequence[tuple[float, float, float]],
) -> Callable[[float], float]:
    """Reconstruct radial eddy diffusivity over viscosity from colocated fluxes.

    Samples contain increasing interior wall distance y/R followed by the
    turbulent and molecular radial heat fluxes, with the same units and
    positive in the same direction. The profile uses logarithmic
    interpolation and a constant core beyond the innermost sample. At the
    wall it follows cubic scaling for a fixed fluctuation temperature.
    """
    pr = real(molecular_prandtl, "molecular_prandtl")
    rows = tuple(tuple(real(value, "radial_heat_flux_profile") for value in row) for row in samples)
    if pr <= 0.0:
        raise InputError("Use a positive molecular Prandtl number.", field="molecular_prandtl")
    if len(rows) < 2 or any(len(row) != 3 or not 0.0 < row[0] < 1.0 or min(row[1:]) <= 0.0 for row in rows):
        raise InputError("Supply at least two interior wall distances with positive turbulent and molecular fluxes.")
    distances = tuple(log(row[0]) for row in rows)
    if any(left >= right for left, right in pairwise(distances)):
        raise InputError("Wall distances must increase strictly from the wall to the axis.")
    log_pr = log(pr)
    log_diffusivities = tuple(log(row[1]) - log(row[2]) - log_pr for row in rows)

    @numeric_range_guard("wall_distance_over_radius")
    def evaluate(wall_distance_over_radius: float) -> float:
        distance = real(wall_distance_over_radius, "wall_distance_over_radius")
        if not 0.0 <= distance <= 1.0:
            raise InputError("Use a normalized wall distance in [0, 1].", field="wall_distance_over_radius")
        if distance == 0.0:
            return 0.0
        coordinate = log(distance)
        index = bisect_right(distances, coordinate)
        if index == 0:
            return exp(log_diffusivities[0] + 3.0 * (coordinate - distances[0]))
        if index == len(distances):
            return exp(log_diffusivities[-1])
        weight = (coordinate - distances[index - 1]) / (distances[index] - distances[index - 1])
        return exp(log_diffusivities[index - 1] + weight * (log_diffusivities[index] - log_diffusivities[index - 1]))

    return evaluate


def _conductivities(eddy: tuple[float, float], prandtl: float, field: str) -> tuple[float, float]:
    radial, tangential = (real(value, field) for value in eddy)
    if min(radial, tangential) < 0.0:
        raise InputError("Eddy diffusivities must be nonnegative.", field=field)
    return 1.0 + prandtl * radial, 1.0 + prandtl * tangential


def _harmonic_shells(
    spans: tuple[float, ...], conductivities: list[tuple[float, float]],
) -> tuple[tuple[float, float], ...]:
    # Each ring has powers of r with exponents +/- n sqrt(k_theta/k_r).
    shells = []
    for span, (radial, tangential) in zip(spans, conductivities, strict=True):
        exponent = sqrt(tangential / radial)
        shells.append((span * exponent, radial * exponent))
    return tuple(shells)


@numeric_range_guard("friction_reynolds")
def fully_developed_tube_angular_film(
    inner_radius_m: float, molecular_conductivity_w_m_k: float, molecular_prandtl: float,
    friction_reynolds: float, harmonics: int, *, radial_cells: int = 128,
    eddy_diffusivity_law: Callable[[float, float, float], tuple[float, float]] | None = None,
    harmonic_eddy_diffusivity_law: Callable[[int, float, float, float], tuple[float, float]] | None = None,
    momentum_model: str = "mixing_length",
) -> TubeAngularFilm:
    """Evaluate the mean and Fourier response to heat flux at the fluid wall.

    Pass zero to disable turbulent diffusivity and use the Poiseuille profile.
    For turbulent flow, supply u_tau R / nu from the independently specified wall shear.
    The selected smooth-pipe momentum closure supplies the velocity and
    the eddy viscosity for the Kays turbulent Prandtl law. An optional
    law receives r/R, y+ and the Kays eddy diffusivity divided by molecular
    viscosity, and returns the radial
    and tangential eddy diffusivities in the same units. The harmonic law,
    when supplied, receives the positive Fourier order before the same
    arguments and supplies the eddy field for that harmonic. The mean uses
    the radial component of the shared law or the Kays baseline. Both
    laws apply in turbulent flow. The model represents fully developed forced convection
    with constant molecular properties.
    """
    radius = real(inner_radius_m, "inner_radius_m")
    conductivity = real(molecular_conductivity_w_m_k, "molecular_conductivity_w_m_k")
    prandtl = real(molecular_prandtl, "molecular_prandtl")
    re_tau = real(friction_reynolds, "friction_reynolds")
    count = integer(harmonics, "harmonics")
    cells = integer(radial_cells, "radial_cells")
    if min(radius, conductivity, prandtl) <= 0.0 or re_tau < 0.0:
        raise InputError("Use positive radius, conductivity and Prandtl number with nonnegative friction Reynolds number.")
    if not (1 <= count <= 2048 and 8 <= cells <= 4096):
        raise InputError("Use 1–2048 harmonics and 8–4096 radial cells.")
    if eddy_diffusivity_law is not None and not callable(eddy_diffusivity_law):
        raise InputError("Supply a callable radial and tangential diffusivity law.", field="eddy_diffusivity_law")
    if harmonic_eddy_diffusivity_law is not None and not callable(harmonic_eddy_diffusivity_law):
        raise InputError("Supply a callable harmonic diffusivity law.", field="harmonic_eddy_diffusivity_law")

    # Refine toward the wall, where the molecular layer controls resistance.
    faces = [1.0 - (1.0 - i / cells)**2 for i in range(cells + 1)]
    rings, velocities = _momentum_rings(faces, re_tau, momentum_model)
    conductivities, scalar_eddies = [], []
    for x, _, eddy_viscosity_ratio in rings:
        y_plus = (1.0 - x) * re_tau
        # alpha_t/nu = (nu_t/nu)/Pr_t with Pr_t = 0.85 + 0.7/Pe_t.
        scalar_eddy = _kays_eddy_diffusivity_ratio(eddy_viscosity_ratio, prandtl)
        if eddy_diffusivity_law is None or re_tau == 0.0:
            scalar = 1.0 + prandtl * scalar_eddy
            conductivities.append((scalar, scalar))
        else:
            conductivities.append(_conductivities(eddy_diffusivity_law(x, y_plus, scalar_eddy), prandtl, "eddy_diffusivity_law"))
        scalar_eddies.append((x, y_plus, scalar_eddy))

    # The normalization of the axial velocity cancels in the enclosed flow
    # fraction. Integrating the mean conduction equation against that same
    # fraction gives the wall-to-mixed-mean thermal resistance.
    flow = [u * x * width for u, (x, width, _) in zip(velocities, rings, strict=True)]
    total = fsum(flow)
    enclosed = 0.0
    mean_resistance = 0.0
    for mass, (x, width, _), (radial, _) in zip(flow, rings, conductivities, strict=True):
        fraction = (enclosed + 0.5 * mass) / total
        mean_resistance += fraction**2 * width / (x * radial)
        enclosed += mass

    # Propagate r k_r T'/T across layers to preserve the radial heat flux.
    spans = (0.0, *(log(right / left) for left, right in pairwise(faces[1:])))
    shells = _harmonic_shells(spans, conductivities)
    scale = conductivity / radius
    modes = []
    for order in range(1, count + 1):
        if harmonic_eddy_diffusivity_law is not None and re_tau > 0.0:
            modal_conductivities = [
                _conductivities(harmonic_eddy_diffusivity_law(order, *sample), prandtl, "harmonic_eddy_diffusivity_law")
                for sample in scalar_eddies
            ]
            shells = _harmonic_shells(spans, modal_conductivities)
        shell_iter = iter(shells)
        response = order * next(shell_iter)[1]
        for span, admittance in shell_iter:
            equilibrium = order * admittance
            distance = tanh(order * span)
            response = equilibrium * (response + equilibrium * distance) / (equilibrium + response * distance)
        modes.append(scale * response)
    return TubeAngularFilm(scale / mean_resistance, tuple(modes))
