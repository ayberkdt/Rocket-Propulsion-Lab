"""Thermally developed forced-convection response of a smooth circular tube."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from math import expm1, fsum, log, sqrt, tanh

from rocket_propulsion.core.errors import InputError
from rocket_propulsion.core.validation import integer, numeric_range_guard, real


@dataclass(frozen=True, slots=True)
class TubeAngularFilm:
    mean_w_m2_k: float
    harmonic_w_m2_k: tuple[float, ...]


@numeric_range_guard("friction_reynolds")
def fully_developed_tube_angular_film(
    inner_radius_m: float, molecular_conductivity_w_m_k: float, molecular_prandtl: float,
    friction_reynolds: float, harmonics: int, *, radial_cells: int = 128,
) -> TubeAngularFilm:
    """Evaluate the mean and Fourier response to heat flux at the fluid wall.

    Pass zero to disable turbulent diffusivity and use the Poiseuille profile.
    For turbulent flow, supply u_tau R / nu from the independently specified wall shear.
    The model uses circular-pipe shear, van Driest damping and the Kays
    turbulent Prandtl law. It assumes constant molecular properties and scalar
    turbulent diffusivity, and represents fully developed forced convection.
    """
    radius = real(inner_radius_m, "inner_radius_m")
    conductivity = real(molecular_conductivity_w_m_k, "molecular_conductivity_w_m_k")
    prandtl = real(molecular_prandtl, "molecular_prandtl")
    re_tau = real(friction_reynolds, "friction_reynolds")
    count = integer(harmonics, "harmonics")
    cells = integer(radial_cells, "radial_cells")
    if min(radius, conductivity, prandtl) <= 0.0 or re_tau < 0.0:
        raise InputError("Use positive radius, conductivity and Prandtl number with nonnegative friction Reynolds number.")
    if not (1 <= count <= 256 and 8 <= cells <= 4096):
        raise InputError("Use 1–256 harmonics and 8–4096 radial cells.")

    # Refine toward the wall, where the molecular layer controls resistance.
    faces = [1.0 - (1.0 - i / cells)**2 for i in range(cells + 1)]
    widths, centers, diffusivities, velocity_drops = [], [], [], []
    for left, right in pairwise(faces):
        x = (left + right) / 2.0
        width = right - left
        distance = 1.0 - x
        length_plus = 0.41 * distance * re_tau * (-expm1(-distance * re_tau / 26.0))
        stress = x * length_plus**2
        eddy_viscosity_ratio = 2.0 * stress / (1.0 + sqrt(1.0 + 4.0 * stress))
        eddy_peclet = prandtl * eddy_viscosity_ratio
        # k_eff/k = 1 + Pe_t/Pr_t with Pr_t = 0.85 + 0.7/Pe_t.
        diffusivities.append(1.0 + eddy_peclet**2 / (0.85 * eddy_peclet + 0.7))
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

    # Each constant-diffusivity ring has the exact r^n and r^-n solution.
    # Propagate r k T'/T to avoid assembling the large powers explicitly.
    shells = tuple((log(right / left), diffusivity) for left, right, diffusivity in
                   zip(faces[1:-1], faces[2:], diffusivities[1:], strict=True))
    scale = conductivity / radius
    modes = []
    for order in range(1, count + 1):
        response = order * diffusivities[0]
        for span, diffusivity in shells:
            equilibrium = order * diffusivity
            distance = tanh(order * span)
            response = equilibrium * (response + equilibrium * distance) / (equilibrium + response * distance)
        modes.append(scale * response)
    return TubeAngularFilm(scale / mean_resistance, tuple(modes))
