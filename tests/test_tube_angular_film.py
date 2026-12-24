"""Verification of forced-convection harmonic transfer and wall coupling."""

from math import cos, fsum, pi

import pytest

from rocket_propulsion.core.errors import InputError
from rocket_propulsion.examples.kit_water.tube_angular_film import (
    _cess_pipe_eddy_viscosity_ratio,
    _pipe_wall_layer_eddy_diffusivity_ratio,
    fully_developed_tube_angular_film,
    fully_developed_tube_momentum_profile,
    tube_constant_wall_flux_radial_diffusivity,
    tube_radial_diffusivity_from_fluxes,
    tube_transverse_variance_ratio,
)
from rocket_propulsion.heat_transfer.annular_wall import SectorHeatedWall


def test_transverse_variance_ratio_interpolates_and_recovers_pipe_limits():
    ratio = tube_transverse_variance_ratio(((0.02, 1.0, 9.0), (0.2, 2.0, 6.0)))
    assert ratio(0.02) == pytest.approx(9.0)
    assert ratio(0.02 / 4) == pytest.approx(144.0)
    assert ratio((0.02 * 0.2)**0.5) == pytest.approx((9.0 * 3.0)**0.5)
    assert ratio(1.0) == 1.0
    with pytest.raises(InputError, match="wall distance"):
        ratio(0.0)


def test_transverse_variance_ratio_rejects_nonphysical_and_unsorted_data():
    with pytest.raises(InputError, match="positive transverse"):
        tube_transverse_variance_ratio(((0.02, 0.0, 9.0), (0.2, 2.0, 6.0)))
    with pytest.raises(InputError, match="increase strictly"):
        tube_transverse_variance_ratio(((0.2, 1.0, 9.0), (0.02, 2.0, 6.0)))


def test_radial_heat_flux_profile_recovers_diffusivity_from_colocated_fluxes():
    profile = tube_radial_diffusivity_from_fluxes(4.0, ((0.04, 0.18, 0.9), (0.36, 0.36, 0.6)))
    assert profile(0.0) == 0.0
    assert profile(0.04) == pytest.approx(0.05)
    assert profile(0.02) == pytest.approx(0.05 / 8)
    assert profile(0.12) == pytest.approx((0.05 * 0.15)**0.5)
    assert profile(1.0) == pytest.approx(0.15)
    with pytest.raises(InputError, match="positive turbulent and molecular"):
        tube_radial_diffusivity_from_fluxes(4.0, ((0.04, 0.18, 0.0), (0.36, 0.36, 0.6)))


def test_constant_wall_flux_core_recovers_energy_balance_curvature():
    tau, pr = 500.0, 7.0
    profile = tube_constant_wall_flux_radial_diffusivity(tau, pr)
    momentum = fully_developed_tube_momentum_profile(tau, momentum_model="cess", radial_cells=256)
    velocity_ratio = momentum.axial_velocity_plus[0] / momentum.bulk_velocity_plus
    assert profile(0.0) == 0.0
    inner = _pipe_wall_layer_eddy_diffusivity_ratio(5.0, tau)
    assert profile(5.0 / tau) == pytest.approx(inner)
    assert tau * velocity_ratio / (2 * (profile(1.0) + 1.0 / pr)) == pytest.approx(7.0)
    with pytest.raises(InputError, match="Péclet"):
        tube_constant_wall_flux_radial_diffusivity(tau, 1e-5)


def test_molecular_limit_recovers_the_poiseuille_mean_and_exact_harmonics():
    radius, conductivity = 0.02, 0.61
    coarse = fully_developed_tube_angular_film(radius, conductivity, 7.0, 0.0, 12, radial_cells=32)
    fine = fully_developed_tube_angular_film(radius, conductivity, 7.0, 0.0, 12, radial_cells=128)
    exact = (48.0 / 11.0) * conductivity / (2.0 * radius)
    assert abs(fine.mean_w_m2_k - exact) < abs(coarse.mean_w_m2_k - exact)
    assert fine.mean_w_m2_k == pytest.approx(exact, rel=1e-5)
    assert fine.harmonic_w_m2_k == pytest.approx(tuple(n * conductivity / radius for n in range(1, 13)), rel=1e-13)


def test_high_order_modes_resolve_the_same_molecular_limit():
    film = fully_developed_tube_angular_film(1.0, 1.0, 0.71, 0.0, 2048)
    assert film.harmonic_w_m2_k == pytest.approx(tuple(range(1, 2049)), rel=1e-13)


def test_anisotropic_turbulence_keeps_mean_radial_and_changes_harmonic_response():
    radius, conductivity, prandtl, re_tau = 0.02, 0.61, 4.0, 180.0
    args = radius, conductivity, prandtl, re_tau, 12
    isotropic = fully_developed_tube_angular_film(*args, eddy_diffusivity_law=lambda *_: (0.2, 0.2))
    anisotropic = fully_developed_tube_angular_film(*args, eddy_diffusivity_law=lambda *_: (0.2, 0.9))
    radial, tangent = 1 + 0.2 * prandtl, 1 + 0.9 * prandtl
    exact = tuple(n * conductivity / radius * (radial * tangent)**0.5 for n in range(1, 13))
    assert anisotropic.mean_w_m2_k == isotropic.mean_w_m2_k
    assert anisotropic.harmonic_w_m2_k == pytest.approx(exact, rel=1e-13)


def test_anisotropic_law_recovers_original_model_for_an_equal_diffusivity_ratio():
    args = 0.015, 0.61, 4.0, 360.0, 12
    reference = fully_developed_tube_angular_film(*args)
    symmetric = fully_developed_tube_angular_film(*args, eddy_diffusivity_law=lambda x, y, scalar: (scalar, scalar))
    assert symmetric == reference


def test_harmonic_diffusivity_depends_on_order_and_preserves_the_mean_response():
    args = (1.0, 1.0, 4.0, 180.0, 8)

    def mean_law(*_):
        return 0.2, 0.2

    shared = fully_developed_tube_angular_film(*args, eddy_diffusivity_law=mean_law)
    modal = fully_developed_tube_angular_film(
        *args, eddy_diffusivity_law=mean_law,
        harmonic_eddy_diffusivity_law=lambda order, *_: (0.2, 0.2 * order),
    )
    exact = tuple(order * (1.8 * (1 + 0.8 * order))**0.5 for order in range(1, 9))
    assert modal.mean_w_m2_k == shared.mean_w_m2_k
    assert modal.harmonic_w_m2_k == pytest.approx(exact, rel=1e-13)


def test_pipe_wall_layer_recovers_cubic_wall_scaling_and_constant_core_diffusivity():
    re_tau = 500.0
    wall_layer = _pipe_wall_layer_eddy_diffusivity_ratio
    assert wall_layer(0.0, re_tau) == 0.0
    assert wall_layer(0.2, re_tau) == pytest.approx(8.0 * wall_layer(0.1, re_tau), rel=1e-4)
    assert wall_layer(0.4 * re_tau, re_tau) == pytest.approx(re_tau / 12.0)
    assert wall_layer(re_tau, re_tau) == pytest.approx(re_tau / 12.0)


def test_cess_momentum_has_finite_core_no_slip_and_converged_bulk_flow():
    re_tau = 500.0
    coarse, fine, reference = (
        fully_developed_tube_momentum_profile(re_tau, momentum_model="cess", radial_cells=cells)
        for cells in (32, 128, 512)
    )
    assert _cess_pipe_eddy_viscosity_ratio(1.0, 0.0, re_tau) == 0.0
    assert _cess_pipe_eddy_viscosity_ratio(0.0, re_tau, re_tau) > 0.0
    assert fine.axial_velocity_plus[-1] == pytest.approx((1.0 - fine.radius_fractions[-1]) * re_tau, rel=1e-4)
    assert abs(fine.bulk_velocity_plus - reference.bulk_velocity_plus) < abs(coarse.bulk_velocity_plus - reference.bulk_velocity_plus)
    assert fine.bulk_reynolds == pytest.approx(2.0 * re_tau * fine.bulk_velocity_plus)
    assert fine.darcy_friction_factor == pytest.approx(8.0 / fine.bulk_velocity_plus**2)
    molecular = fully_developed_tube_angular_film(1.0, 1.0, 4.0, 0.0, 8, momentum_model="cess")
    assert molecular.harmonic_w_m2_k == pytest.approx(tuple(range(1, 9)))


def test_wall_transmits_conservative_heat_with_the_supplied_fluid_modes():
    radius, bulk = 0.00855, 300.0
    film = fully_developed_tube_angular_film(radius, 0.61, 5.85, 600.0, 12)
    wall = SectorHeatedWall(0.00125, 75.6, (46000.0, 0.0), angular_film_coefficients_w_m2_k=film.harmonic_w_m2_k)
    angles = tuple(range(0, 360, 5))
    points = wall.temperatures_at(radius, bulk, film.mean_w_m2_k, angles, depth_from_inner_surface_m=0.0, harmonics=12)
    flux = wall.inner_heat_fluxes_at(radius, bulk, film.mean_w_m2_k, angles, harmonics=12)
    assert fsum(flux) / len(flux) == pytest.approx(wall.mean_applied_flux_w_m2, rel=1e-12)
    for n in (1, 3, 5):
        # This wall loading has sine-only odd modes because heating spans
        # 0 to 180 degrees. Shift the projection by a quarter wavelength.
        basis = tuple(cos(n * point.angle_deg * pi / 180.0 - pi / 2.0) for point in points)
        temperature_mode = fsum(b * (point.temperature_k - bulk) for b, point in zip(basis, points, strict=True))
        flux_mode = fsum(b * q for b, q in zip(basis, flux, strict=True))
        assert flux_mode == pytest.approx(temperature_mode * film.harmonic_w_m2_k[n - 1], rel=1e-10)
