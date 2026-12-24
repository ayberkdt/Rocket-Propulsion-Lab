"""Analytical and conservative checks for the pipe crossflow response."""

from dataclasses import replace
from math import pi

import pytest

from rocket_propulsion.core.errors import InputError
from rocket_propulsion.examples.kit_water.tube_secondary_flow import (
    tube_local_secondary_temperature_shift,
    tube_secondary_stokes_flow,
)
from rocket_propulsion.examples.kit_water.tube_thermal_entry import tube_thermal_entry_step

np = pytest.importorskip("numpy")
pytest.importorskip("scipy.linalg")


def test_linear_upward_force_matches_clamped_disk_stokes_equation():
    radius, viscosity, acceleration = 0.025, 2e-5, 0.04
    flow = tube_secondary_stokes_flow(
        radius, lambda _r: viscosity, lambda r, theta: acceleration * r[:, None] * np.cos(theta),
        harmonics=5, radial_order=5,
    )
    radii = np.array((0.0, 0.1, 0.5, 0.75, 1.0))
    stream, radial, tangent = flow.sample(radii, (0.0, pi / 2, pi))
    scale = acceleration * radius**2 / viscosity
    assert stream[:, 0] == pytest.approx(radius * scale * (1.0 - radii**2)**2 / 64.0, abs=1e-14)
    assert tangent[:, 1] == pytest.approx(scale * radii * (1.0 - radii**2) / 16.0, abs=1e-13)
    assert np.max(np.abs(radial)) < 1e-13
    assert np.max(np.abs(tangent[-1])) == 0.0


def test_hydrostatic_body_force_does_no_work_on_solenoidal_modes():
    flow = tube_secondary_stokes_flow(
        0.025, lambda r: 1e-5 * (2.0 - r), lambda r, theta: 0.04 * r[:, None] * np.sin(theta),
        harmonics=5, radial_order=5,
    )
    _, radial, tangent = flow.sample((0.2, 0.5, 0.75), (0.0, pi / 2, pi))
    assert np.max(np.hypot(radial, tangent)) < 1e-14


def test_rotational_crossflow_conserves_heat_and_matches_analytical_wall_shift():
    flow = tube_secondary_stokes_flow(1.0, lambda _r: 1.0, lambda r, theta: r[:, None] * np.cos(theta),
                                     harmonics=4, radial_order=4)
    point, = tube_thermal_entry_step(1.0, 1.0, 2.0, 300.0, 0.0, (20_000.0,),
                                    harmonics=3, radial_cells=192, include_fluid_field=True)
    modes = ((1.0, 0.0), (0.0, 0.0), (0.0, 0.0))
    shift = tube_local_secondary_temperature_shift(point, flow, 0.0, modes, 1.0, angular_cells=192)
    # The unperturbed angular temperature is r*cos(theta). Advection by
    # v_theta=r*(1-r^2)/16 gives the Neumann wall sine mode 1/192.
    assert shift.wall_modes_k[1] == pytest.approx((0.0, 1.0 / 192.0), rel=3e-3, abs=1e-11)
    assert shift.wall_modes_k[0] == pytest.approx((0.0, 0.0), abs=1e-11)
    assert shift.probe_modes_k == shift.wall_modes_k
    assert shift.cross_plane_source_balance < 1e-14
    with pytest.raises(InputError, match="same bore radius"):
        tube_local_secondary_temperature_shift(point, replace(flow, inner_radius_m=2.0), 0.0, modes, 1.0)
