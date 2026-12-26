"""Gas injector with a dome, against the elimination of its equations, its limits and a chamber that it drives."""

from __future__ import annotations

import cmath
import math
import random
from dataclasses import replace

import pytest

from rocket_propulsion.acoustics.chamber_modes import (
    AcousticChamber,
    CombustionPlane,
    chamber_modes,
)
from rocket_propulsion.acoustics.combustion_response import InjectionCoupledResponse
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent
from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.linalg import solve
from rocket_propulsion.injection.gas_dome import GasDome

#: Injector of NASA TN D-4040, Table I and Fig. 5: 46 in^3, 9.12 and 4.62 in^2, L/A 0.0677 1/in, with hydrogen of 130 R at 300 psi.
INCH = 0.0254
NASA = GasDome(46.0 * INCH ** 3, 9.12 * INCH ** 2, 4.62 * INCH ** 2, 0.0677 / INCH, 7.2, 690.0, 4.5)


@pytest.mark.ykn_claim("rpl.injection_gas_dome#elimination", scope={"case": {"set": ["50 random injectors"]}},
                       oracle={"kind": "hand_derivation", "revision": "four balances of NASA TN D-4040 as a linear system"})
def test_against_the_elimination_of_the_equations() -> None:
    """Unknown pressures of dome, entrance and metering end, and the flow, from the four balances as they stand in the report."""
    draw = random.Random(2)
    for _ in range(50):
        dome = GasDome(10.0 ** draw.uniform(-5, -2), 10.0 ** draw.uniform(-4, -2), 10.0 ** draw.uniform(-4, -2), 10.0 ** draw.uniform(-1, 2), 10.0 ** draw.uniform(0, 2), draw.uniform(300.0, 1500.0),
                       10.0 ** draw.uniform(-1, 1), draw.choice((None, 2e4)), draw.choice((None, 5e4)))
        omega = 10.0 ** draw.uniform(3, 5)
        stiffness, mass = dome.density_kg_m3 * dome.sound_speed_m_s ** 2, dome.mass_flow_kg_s
        one, two = dome.entrance_drop_pa, dome.exit_drop_pa
        assert one is not None and two is not None
        # Real and imaginary parts of p_1, p_b, p_2 and m'/m for a chamber pressure of one.
        s = 1j * omega
        rows = [[dome.volume_m3 * s / dome.sound_speed_m_s ** 2, 0.0, 0.0, mass], [0.5 / stiffness + 0.5 / one, -0.5 / one, 0.0, -1.0], [0.0, 1.0, -1.0, -s * dome.inertia_per_m * mass],
                [0.0, 0.0, 0.5 / stiffness + 0.5 / two, -1.0]]
        right = [0.0, 0.0, 0.0, 0.5 / two]
        real = [[complex(v).real for v in row] + [-complex(v).imag for v in row] for row in rows] + [[complex(v).imag for v in row] + [complex(v).real for v in row] for row in rows]
        found = solve(real, right + [0.0] * 4, scaled=True)
        flow = complex(found[3], found[7])
        assert abs(flow + 1.0 / dome.impedance(s)) < 1e-9 * abs(flow)
        assert dome.admittance(s, total_mass_flow_kg_s=2.0 * mass, chamber_pressure_pa=1e6) == pytest.approx(0.5e6 / dome.impedance(s))


def test_limits() -> None:
    """The dome holds a slow change, the inertia a fast one; between them the flow swings against the pressure."""
    size = [abs(1.0 / NASA.impedance(2j * math.pi * f)) for f in (1.0, NASA.resonance_hz, 1e6)]
    assert size[0] < 1e-3 * size[1] and size[2] < 0.05 * size[1]
    s = 2j * math.pi * NASA.resonance_hz
    assert abs(cmath.phase(NASA.impedance(s))) < 0.15
    # The drops follow from flow and density unless they are given.
    assert NASA.exit_drop_pa == pytest.approx((4.5 / (4.62 * INCH ** 2)) ** 2 / 14.4)
    dense = GasDome(NASA.volume_m3, NASA.entrance_area_m2, NASA.exit_area_m2, NASA.inertia_per_m, 30.0, 690.0, 4.5)
    assert abs(1.0 / dense.impedance(s)) > 2.0 * abs(1.0 / NASA.impedance(s))


def test_without_losses_the_injector_has_no_resistance_at_its_resonance() -> None:
    """A mass ``L/A`` on a spring ``rho c^2/V``: the frequency is ``c / (2 pi sqrt(V L/A))``."""
    free = replace(NASA, entrance_drop_pa=1e-6, exit_drop_pa=1e-6)
    assert free.resonance_hz == pytest.approx(690.0 / (2.0 * math.pi * math.sqrt(46.0 * INCH ** 3 * 0.0677 / INCH)), rel=1e-12)
    at, beside = (abs(free.impedance(2j * math.pi * share * free.resonance_hz)) for share in (1.0, 1.01))
    assert at < 1e-7 * beside


def test_burning_later_turns_damping_into_driving() -> None:
    """The mechanism of the report: a time lag near half a period makes the hydrogen drive the first tangential mode."""
    nozzle = conical_convergent(throat_radius_m=0.1368 / math.sqrt(1.89), contraction_ratio=1.89, half_angle_deg=30.0, throat_curvature_ratio=1.0, entrance_curvature_ratio=0.8)
    chamber = AcousticChamber(0.1368, 0.324, 1580.0, 1.4, 1.18, nozzle, (CombustionPlane(0.0, 1.0),))

    def growth(lag_s: float) -> float:
        stream = NASA.stream(total_mass_flow_kg_s=29.0, chamber_pressure_pa=2.07e6, time_lag_s=lag_s)
        found = chamber_modes(chamber, tangential_order=1, minimum_frequency_hz=2900.0, maximum_frequency_hz=3900.0, response=InjectionCoupledResponse((stream,)))
        return min(found, key=lambda mode: abs(mode.frequency_hz - 3385.0)).growth_rate_s

    bare = chamber_modes(chamber, tangential_order=1, minimum_frequency_hz=2900.0, maximum_frequency_hz=3900.0)[0].growth_rate_s
    period = 1.0 / 3385.0
    lags = [period * k / 8.0 for k in range(8)]
    rates = [growth(lag) for lag in lags]
    # A lag between a quarter and three quarters of a period drives, and a longer one damps.
    assert max(rates) > bare + 300.0 and 0.25 <= rates.index(max(rates)) / 8.0 <= 0.75 and min(rates) < bare - 100.0


def test_what_is_refused() -> None:
    for name in ("volume_m3", "entrance_area_m2", "exit_area_m2", "inertia_per_m", "density_kg_m3", "sound_speed_m_s", "mass_flow_kg_s", "exit_drop_pa"):
        values = {"volume_m3": 1e-3, "entrance_area_m2": 1e-3, "exit_area_m2": 1e-3, "inertia_per_m": 1.0, "density_kg_m3": 1.0, "sound_speed_m_s": 700.0, "mass_flow_kg_s": 1.0}
        with pytest.raises(DomainError):
            GasDome(**{**values, name: -1.0})
    for s in (0j, complex(math.nan, 0.0)):
        with pytest.raises(DomainError):
            NASA.impedance(s)
