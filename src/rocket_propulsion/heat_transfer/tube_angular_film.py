"""Thermally developed forced-convection response of a smooth circular tube."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from math import expm1, fsum, log, sqrt, tanh

from rocket_propulsion.core.errors import InputError
from rocket_propulsion.core.validation import integer, numeric_range_guard, real


@dataclass(frozen=True, slots=True)
class TubeAngularFilm:
    mean_w_m2_k: float
    harmonic_w_m2_k: tuple[float, ...]


def _pipe_eddy_viscosity_ratio(radius_fraction: float, wall_distance_plus: float) -> float:
    length_plus = 0.41 * wall_distance_plus * (-expm1(-wall_distance_plus / 26.0))
    stress = radius_fraction * length_plus**2
    return 2.0 * stress / (1.0 + sqrt(1.0 + 4.0 * stress))


def _kays_eddy_diffusivity_ratio(eddy_viscosity_ratio: float, prandtl: float) -> float:
    eddy_peclet = prandtl * eddy_viscosity_ratio
    return eddy_viscosity_ratio * eddy_peclet / (0.85 * eddy_peclet + 0.7)


def _pipe_wall_layer_eddy_diffusivity_ratio(wall_distance_plus: float, friction_reynolds: float) -> float:
    """Return radial alpha_t / nu for a thermally developed smooth pipe.

    Use the Pirozzoli wall law and cap it at the core diffusivity from
    the uniform-source curvature Cw = 6 in Pirozzoli and Modesti (2024).
    """
    wall_coordinate = 0.459 * wall_distance_plus
    inner = wall_coordinate**3 / (wall_coordinate**2 + 10.0**2)
    return min(inner, friction_reynolds / (2.0 * 6.0))


@numeric_range_guard("friction_reynolds")
def fully_developed_tube_angular_film(
    inner_radius_m: float, molecular_conductivity_w_m_k: float, molecular_prandtl: float,
    friction_reynolds: float, harmonics: int, *, radial_cells: int = 128,
    eddy_diffusivity_law: Callable[[float, float, float], tuple[float, float]] | None = None,
) -> TubeAngularFilm:
    """Evaluate the mean and Fourier response to heat flux at the fluid wall.

    Pass zero to disable turbulent diffusivity and use the Poiseuille profile.
    For turbulent flow, supply u_tau R / nu from the independently specified wall shear.
    The model uses circular-pipe shear, van Driest damping and the Kays
    turbulent Prandtl law. An optional law receives r/R, y+ and the Kays
    eddy diffusivity divided by molecular viscosity, and returns the radial
    and tangential eddy diffusivities in the same units. It applies in
    turbulent flow. The model represents fully developed forced convection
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

    # Refine toward the wall, where the molecular layer controls resistance.
    faces = [1.0 - (1.0 - i / cells)**2 for i in range(cells + 1)]
    widths, centers, diffusivities, velocity_drops = [], [], [], []
    angular_exponents = []
    for left, right in pairwise(faces):
        x = (left + right) / 2.0
        width = right - left
        y_plus = (1.0 - x) * re_tau
        eddy_viscosity_ratio = _pipe_eddy_viscosity_ratio(x, y_plus)
        # alpha_t/nu = (nu_t/nu)/Pr_t with Pr_t = 0.85 + 0.7/Pe_t.
        scalar_eddy = _kays_eddy_diffusivity_ratio(eddy_viscosity_ratio, prandtl)
        radial_eddy = tangential_eddy = scalar_eddy
        if eddy_diffusivity_law is not None and re_tau > 0.0:
            field = "eddy_diffusivity_law"
            radial_eddy, tangential_eddy = (real(value, field) for value in eddy_diffusivity_law(x, y_plus, scalar_eddy))
            if min(radial_eddy, tangential_eddy) < 0.0:
                raise InputError("Eddy diffusivities must be nonnegative.", field=field)
        radial_diffusivity = 1.0 + prandtl * radial_eddy
        tangential_diffusivity = 1.0 + prandtl * tangential_eddy
        diffusivities.append(radial_diffusivity)
        angular_exponents.append(sqrt(tangential_diffusivity / radial_diffusivity))
        velocity_drops.append(x * width / (1.0 + eddy_viscosity_ratio))
        centers.append(x)
        widths.append(width)

    # The normalization of the axial velocity cancels in the enclosed flow
    # fraction. Integrating the mean conduction equation against that same
    # fraction gives the wall-to-mixed-mean thermal resistance.
    flow = [0.0] * cells
    velocity = 0.0
    for i in range(cells - 1, -1, -1):
        drop = velocity_drops[i]
        flow[i] = (velocity + 0.5 * drop) * centers[i] * widths[i]
        velocity += drop
    total = fsum(flow)
    enclosed = 0.0
    mean_resistance = 0.0
    for mass, x, width, diffusivity in zip(flow, centers, widths, diffusivities, strict=True):
        fraction = (enclosed + 0.5 * mass) / total
        mean_resistance += fraction**2 * width / (x * diffusivity)
        enclosed += mass

    # Each ring has powers of r with exponents +/- n sqrt(k_theta/k_r).
    # Propagate r k_r T'/T across layers to preserve the radial heat flux.
    shells = tuple((exponent * log(right / left), diffusivity * exponent)
                   for left, right, diffusivity, exponent in
                   zip(faces[1:-1], faces[2:], diffusivities[1:], angular_exponents[1:], strict=True))
    scale = conductivity / radius
    modes = []
    for order in range(1, count + 1):
        response = order * diffusivities[0] * angular_exponents[0]
        for span, admittance in shells:
            equilibrium = order * admittance
            distance = tanh(order * span)
            response = equilibrium * (response + equilibrium * distance) / (equilibrium + response * distance)
        modes.append(scale * response)
    return TubeAngularFilm(scale / mean_resistance, tuple(modes))
