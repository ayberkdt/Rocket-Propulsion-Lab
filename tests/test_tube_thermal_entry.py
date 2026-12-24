"""Conservation and fully developed limits of the thermal entrance solution."""

from math import cosh, log1p, sinh, tanh

import pytest

from rocket_propulsion.core.errors import InputError
from rocket_propulsion.examples.kit_water.tube_thermal_entry import tube_thermal_entry_step

pytest.importorskip("scipy.linalg")


def test_laminar_step_conserves_bulk_heating_and_recovers_local_nusselt_limits():
    points = tube_thermal_entry_step(1.0, 1.0, 3.0, 600.0, 0.0, (0.2, 50.0, 12_000.0), harmonics=3)
    for result in points:
        assert result.flow_weighted_temperature_per_outer_flux_m2_k_w[0] == pytest.approx(
            4.0 * result.distance_m / (600.0 * 3.0), rel=2e-5,
        )
        assert result.inner_to_outer_flux_amplitude == (1.0,) * 4
    assert points[0].wall_temperature_per_outer_flux_m2_k_w[1] < points[1].wall_temperature_per_outer_flux_m2_k_w[1]
    wall = points[-1].wall_temperature_per_outer_flux_m2_k_w
    mixed = points[-1].flow_weighted_temperature_per_outer_flux_m2_k_w
    expected = (48.0 / 11.0, *(2.0 * (n + 2) * (n + 4) / (n + 6) for n in range(1, 4)))
    assert tuple(2.0 / (a - b) for a, b in zip(wall, mixed, strict=True)) == pytest.approx(expected, rel=8e-4)


def test_conjugate_wall_recovers_flux_split_and_preserves_zero_mode():
    cases = tube_thermal_entry_step(
        1.0, 1.0, 2.0, 600.0, 0.0, (20_000.0,), harmonics=4, wall_thickness_m=0.2, wall_conductivity_w_m_k=4.0,
    )
    point = cases[0]
    assert point.inner_to_outer_flux_amplitude[0] == 1.0
    for order in range(1, 5):
        span = order * log1p(0.2)
        # Molecular fully developed fluid admittance is n k/R.
        wall_temperature = 1.0 / cosh(span) / (order * (1.0 + 4.0 * tanh(span)))
        assert point.wall_temperature_per_outer_flux_m2_k_w[order] == pytest.approx(wall_temperature, rel=7e-4)
        assert point.inner_to_outer_flux_amplitude[order] == pytest.approx(order * wall_temperature, rel=7e-4)


@pytest.mark.parametrize("depth", (0.0, 0.00050, 0.00125))
def test_wall_probe_agrees_with_conduction_from_modeled_inner_flux(depth):
    radius, wall_k = 0.00855, 63.0
    points = tube_thermal_entry_step(
        radius, 0.6, 6.0, 10_000.0, 300.0, (0.03, 1.12), harmonics=8,
        wall_thickness_m=0.00125, wall_conductivity_w_m_k=wall_k, wall_probe_depth_m=depth,
    )
    for point in points:
        wall = point.wall_temperature_per_outer_flux_m2_k_w
        heat_flux = point.inner_to_outer_flux_amplitude
        span = log1p(depth / radius)
        # Independent Cauchy solution evaluated from bore temperature and bore heat flux.
        expected = [wall[0] + heat_flux[0] * radius * span / wall_k]
        for n in range(1, len(wall)):
            expected.append(wall[n] * cosh(n * span) + heat_flux[n] * radius / (wall_k * n) * sinh(n * span))
        assert point.probe_temperature_per_outer_flux_m2_k_w == pytest.approx(expected, rel=1e-12)


def test_wall_probe_is_optional_and_cannot_extend_beyond_solid():
    args = 1.0, 1.0, 3.0, 600.0, 0.0, (0.2,)
    assert tube_thermal_entry_step(*args, harmonics=0)[0].probe_temperature_per_outer_flux_m2_k_w is None
    with pytest.raises(InputError, match="probe depth"):
        tube_thermal_entry_step(*args, wall_thickness_m=0.05, wall_probe_depth_m=0.06)
