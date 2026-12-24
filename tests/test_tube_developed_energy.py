"""Independent limits for developed heat transfer with a nonuniform velocity."""

from math import pi

import pytest

from rocket_propulsion.core.errors import InputError
from rocket_propulsion.examples.kit_water.tube_developed_energy import tube_developed_energy
from rocket_propulsion.examples.kit_water.tube_thermal_entry import tube_thermal_entry_step

np = pytest.importorskip("numpy")
pytest.importorskip("scipy.linalg")


def _entrance():
    point, = tube_thermal_entry_step(
        1.0, 1.0, 2.0, 300.0, 0.0, (15000.0,), harmonics=2, radial_cells=192,
        wall_thickness_m=0.15, wall_conductivity_w_m_k=2.0, wall_probe_depth_m=0.1, include_fluid_field=True,
    )
    assert point.fluid_field is not None
    return point, point.fluid_field


def test_axisymmetric_velocity_recovers_developed_conjugate_entrance_solution():
    point, field = _entrance()
    radial_weight = np.asarray(field.axial_flow_fractions) / np.diff(np.asarray(field.radius_faces)**2)
    velocity = np.repeat(radial_weight[:, None], 32, axis=1)
    result = tube_developed_energy(field, velocity, 1.0, ((1.0, 0.0), (0.0, 0.3)), 1.0, wall_probe_depth_m=0.1)
    wall = point.wall_temperature_per_outer_flux_m2_k_w
    assert result.wall_modes_k[0][0] == pytest.approx(wall[0] - point.flow_weighted_temperature_per_outer_flux_m2_k_w[0], rel=1e-7)
    assert result.wall_modes_k[1] == pytest.approx((wall[1], 0.0), abs=1e-8)
    assert result.wall_modes_k[2] == pytest.approx((0.0, 0.3 * wall[2]), abs=1e-8)
    assert point.probe_temperature_per_outer_flux_m2_k_w is not None
    assert result.probe_modes_k[1][0] == pytest.approx(point.probe_temperature_per_outer_flux_m2_k_w[1], rel=1e-7)
    assert result.relative_heat_balance_residual < 1e-12


def test_nonuniform_velocity_generates_analytic_cold_wall_harmonic_at_uniform_heat_flux():
    point, = tube_thermal_entry_step(1.0, 1.0, 2.0, 300.0, 0.0, (1.0,), harmonics=2, radial_cells=192, include_fluid_field=True)
    field = point.fluid_field
    assert field is not None
    radius = np.asarray(field.radius_centres)[:, None]
    angles = 2.0 * pi / 48 * (np.arange(48) + 0.5)
    asymmetry = 0.25
    u = 2.0 * (1.0 - radius**2) * (1.0 + asymmetry * radius * np.cos(angles))
    result = tube_developed_energy(field, u, 1.0, ((0.0, 0.0), (0.0, 0.0)), 1.0)
    # The first heat equation has forcing 4 eps (r - r^3), a zero
    # Neumann condition at the wall, and wall value -eps/3.
    assert result.wall_modes_k[1] == pytest.approx((-asymmetry / 3.0, 0.0), abs=5e-5)
    assert result.probe_modes_k == result.wall_modes_k
    assert result.relative_heat_balance_residual < 1e-12
    with pytest.raises(InputError, match="positive net"):
        tube_developed_energy(field, 0.0 * u, 1.0, ((0.0, 0.0), (0.0, 0.0)), 1.0)
