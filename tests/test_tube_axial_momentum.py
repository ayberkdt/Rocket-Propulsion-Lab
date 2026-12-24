"""Analytic and conservation checks for cross-section axial momentum."""

from math import log1p, pi

import pytest

from rocket_propulsion.core.errors import InputError
from rocket_propulsion.examples.kit_water.tube_axial_momentum import tube_axial_momentum

np = pytest.importorskip("numpy")
pytest.importorskip("scipy.sparse")


def test_constant_viscosity_prescribed_bulk_recovers_poiseuille():
    radius, viscosity, bulk = 0.009, 0.001, 0.20
    result = tube_axial_momentum(radius, lambda _r, _t: viscosity, bulk_velocity_m_s=bulk)
    expected = 2.0 * bulk * (1.0 - np.asarray(result.radius_centres)**2)
    assert np.asarray(result.velocity_m_s)[:, 0] == pytest.approx(expected, rel=7e-4)
    assert result.pressure_gradient_pa_m == pytest.approx(8.0 * viscosity * bulk / radius**2, rel=7e-4)
    assert result.bulk_velocity_m_s == pytest.approx(bulk, rel=1e-14)
    assert result.relative_axial_force_residual < 1e-8


def test_radially_variable_viscosity_matches_integrated_radial_shear():
    radius, viscosity, drop, slope = 0.009, 0.001, 200.0, 0.6
    solution = tube_axial_momentum(
        radius, lambda r, _theta: viscosity * (1.0 + slope * r[:, None]**2),
        pressure_gradient_pa_m=drop, radial_cells=128, angular_cells=16,
    )
    expected = drop * radius**2 / (4 * viscosity * slope) * (
        log1p(slope) - np.log1p(slope * np.asarray(solution.radius_centres)**2)
    )
    assert np.asarray(solution.velocity_m_s)[:, 0] == pytest.approx(expected, rel=6e-4)
    assert solution.wall_shear_pa == pytest.approx((0.5 * drop * radius,) * 16, rel=1e-8)


def test_rotated_viscosity_rotates_shear_at_the_same_bulk_flow():
    models = [
        tube_axial_momentum(0.009, lambda r, theta, angle=angle: 0.001 * (1.0 + 0.3 * r[:, None] * np.cos(theta - angle)),
                           bulk_velocity_m_s=0.2, radial_cells=48, angular_cells=32)
        for angle in (0.0, pi / 2)
    ]
    assert models[0].pressure_gradient_pa_m == pytest.approx(models[1].pressure_gradient_pa_m, rel=1e-10)
    assert models[1].wall_shear_pa == pytest.approx(np.roll(models[0].wall_shear_pa, 8), rel=1e-10)
    assert np.ptp(models[0].wall_shear_pa) > 0.005
    assert max(model.relative_axial_force_residual for model in models) < 1e-8


def test_pressure_and_bulk_boundary_conditions_recover_the_same_nonuniform_flow():
    def viscosity(radius, angle):
        return 0.001 * (1.0 + 0.2 * radius[:, None] * np.sin(angle))

    grid = {"radial_cells": 48, "angular_cells": 32}
    pressure = tube_axial_momentum(0.009, viscosity, pressure_gradient_pa_m=215.0, **grid)
    bulk = tube_axial_momentum(0.009, viscosity, bulk_velocity_m_s=pressure.bulk_velocity_m_s, **grid)
    assert bulk.pressure_gradient_pa_m == pytest.approx(215.0, rel=1e-13)
    assert np.array(bulk.velocity_m_s) == pytest.approx(np.array(pressure.velocity_m_s), rel=1e-13)
    assert bulk.wall_shear_pa == pytest.approx(pressure.wall_shear_pa, rel=1e-13)


def test_solve_requires_one_driver_and_positive_viscosity():
    with pytest.raises(InputError, match="either"):
        tube_axial_momentum(0.01, lambda *_: 0.001, bulk_velocity_m_s=0.5, pressure_gradient_pa_m=400.0)
    with pytest.raises(InputError, match="positive"):
        tube_axial_momentum(0.01, lambda *_: 0.0, bulk_velocity_m_s=0.5)
