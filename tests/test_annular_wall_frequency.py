"""Verify the wall's complex conduction response against closed-form solutions."""

from cmath import sqrt
from math import cosh, log1p, pi, tanh

import pytest

from rocket_propulsion.heat_transfer.annular_wall import annular_wall_frequency_response
from rocket_propulsion.heat_transfer.kit_water_rig import KITNickelDimensions, kit_water_geometry


def test_steady_conduction_limits_are_exact_in_log_radius():
    radius, thickness, conductivity, capacity = 0.00855, 0.00125, 75.6, 4.05e6
    depth, outside = 0.0008, 25.0
    args = radius, thickness, conductivity, capacity, 0.0
    response = annular_wall_frequency_response(*args, sample_depth_m=depth, outside_heat_transfer_w_m2_k=outside)
    conductance = 1.0 / (radius * log1p(thickness / radius) / conductivity + radius / ((radius + thickness) * outside))
    assert response.heat_flux_into_wall_per_inner_temperature_w_m2_k == pytest.approx(conductance)
    assert response.sample_temperature_per_inner_temperature == pytest.approx(
        1.0 - radius * log1p(depth / radius) * conductance / conductivity,
    )

    order = 8
    response = annular_wall_frequency_response(*args, sample_depth_m=depth, angular_order=order)
    wall_span = order * log1p(thickness / radius)
    assert response.heat_flux_into_wall_per_inner_temperature_w_m2_k == pytest.approx(
        conductivity * order / radius * tanh(wall_span),
    )
    assert response.sample_temperature_per_inner_temperature == pytest.approx(
        cosh(wall_span - order * log1p(depth / radius)) / cosh(wall_span),
    )


@pytest.mark.parametrize(("frequency", "order", "axial", "outside"), ((0.2, 0, 0.0, 0.0), (8.0, 4, 250.0, 30_000.0)))
def test_frequency_response_converges_to_cylindrical_bessel_solution(frequency, order, axial, outside):
    bessel = pytest.importorskip("scipy.special")
    radius, thickness, depth, conductivity, capacity = 0.00855, 0.00125, 0.0008, 75.6, 4.05e6
    outer = radius + thickness
    decay = sqrt(complex(axial**2, 2.0 * pi * frequency * capacity / conductivity))

    def wall_operator(r):
        return (
            conductivity * decay * bessel.ivp(order, decay * r) + outside * bessel.iv(order, decay * r),
            conductivity * decay * bessel.kvp(order, decay * r) + outside * bessel.kv(order, decay * r),
        )

    first, second = wall_operator(outer)
    mix = -first / second
    inner = bessel.iv(order, decay * radius) + mix * bessel.kv(order, decay * radius)
    expected_flux = -conductivity * decay * (bessel.ivp(order, decay * radius)
                                            + mix * bessel.kvp(order, decay * radius)) / inner
    sample = radius + depth
    expected_temperature = (bessel.iv(order, decay * sample) + mix * bessel.kv(order, decay * sample)) / inner
    results = tuple(
        annular_wall_frequency_response(
            radius, thickness, conductivity, capacity, frequency, sample_depth_m=depth, angular_order=order,
            axial_wavenumber_rad_m=axial, outside_heat_transfer_w_m2_k=outside, radial_cells=cells,
        )
        for cells in (32, 128)
    )
    coarse, fine = results
    for value, prior, exact in (
        (fine.heat_flux_into_wall_per_inner_temperature_w_m2_k,
         coarse.heat_flux_into_wall_per_inner_temperature_w_m2_k, expected_flux),
        (fine.sample_temperature_per_inner_temperature, coarse.sample_temperature_per_inner_temperature, expected_temperature),
    ):
        assert abs(value - exact) < 0.1 * abs(prior - exact)
        assert value == pytest.approx(exact, rel=3e-6)


def test_kit_junction_uses_nominal_or_measured_drilling_depth():
    nominal = kit_water_geometry()
    measured = kit_water_geometry(KITNickelDimensions(0.0177))
    drawn_signal = nominal.thermocouple_wall_response(300.0, 10.0).sample_temperature_per_inner_temperature
    measured_signal = measured.thermocouple_wall_response(300.0, 10.0).sample_temperature_per_inner_temperature
    assert measured.nominal_thermocouple_depth_from_inner_m < nominal.nominal_thermocouple_depth_from_inner_m
    assert 0.0 < abs(drawn_signal) < abs(measured_signal) < 1.0
