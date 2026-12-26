"""Steady oscillations, their stability and the pulse that starts them, against closed forms and time integration."""

from __future__ import annotations

import math

import pytest

from rocket_propulsion.acoustics.limit_cycle import longitudinal_limit_cycle
from rocket_propulsion.acoustics.triggering import (
    LongitudinalModes,
    change_of_burning_rate,
    clipped_burning_rate,
    oscillation_branch,
    pulse_threshold,
    tabulated_change,
)
from rocket_propulsion.core.errors import ConvergenceError, DomainError

DAMPED, FREQUENCY, GAMMA = 2000.0, 1300.0, 1.18


def saturating(order: int, amplitude: float) -> complex:
    """The first mode gains up to 300 1/s, half of it at a tenth of the mean pressure."""
    return complex(300.0 * amplitude ** 2 / (amplitude ** 2 + 0.01)) if order == 1 else 0j


def two_modes(growth: float = -50.0) -> LongitudinalModes:
    return LongitudinalModes((growth, -DAMPED), FREQUENCY, GAMMA, change=saturating)


def balance(amplitude: float) -> float:
    """Growth rate at which two modes oscillate steadily: ``beta^2 a^2/(-alpha_2) - g(a)``."""
    return two_modes().steepening_rate_s ** 2 * amplitude ** 2 / DAMPED - saturating(1, amplitude).real


@pytest.mark.ykn_claim("rpl.acoustics_triggering#two_modes", scope={"case": {"set": ["branch and turning point of two modes"]}},
                       oracle={"kind": "exact_solution", "revision": "steady amplitude equations of two modes"})
def test_branch_of_two_modes_in_closed_form() -> None:
    branch = oscillation_branch(two_modes(), largest_amplitude=0.6)
    assert len(branch.points) > 20 and branch.ended == "the stopping condition was met"
    assert all(math.isclose(point.growth_rate_s, balance(point.amplitudes[0]), abs_tol=1e-8) for point in branch.points)
    # The turning point is the smallest growth rate of the closed form.
    beta = two_modes().steepening_rate_s
    turn = math.sqrt(math.sqrt(300.0 * 0.01 * DAMPED) / beta - 0.01)
    assert len(branch.turning_points) == 1
    assert branch.turning_points[0].amplitudes[0] == pytest.approx(turn, rel=1e-8) and branch.turning_points[0].growth_rate_s == pytest.approx(balance(turn), rel=1e-10)
    low, high = branch.at(-50.0)
    assert not low.stable and high.stable and balance(low.amplitudes[0]) == pytest.approx(-50.0, abs=1e-8) and balance(high.amplitudes[0]) == pytest.approx(-50.0, abs=1e-8)
    assert low.amplitudes[1] == pytest.approx(beta * low.amplitudes[0] ** 2 / DAMPED, rel=1e-9)
    assert branch.trigger_amplitude(-50.0) == low.amplitudes[0] and branch.trigger_amplitude(5.0) == 0.0 and branch.trigger_amplitude(-300.0) is None


@pytest.mark.ykn_claim("rpl.acoustics_triggering#two_modes", scope={"case": {"set": ["pulse of the shape of the unstable oscillation"]}},
                       oracle={"kind": "exact_solution", "revision": "unstable oscillation of two modes"})
def test_pulse_at_the_threshold() -> None:
    """A pulse of the shape of the unstable oscillation starts the large one when it is larger, and dies out when it is smaller."""
    low, high = oscillation_branch(two_modes(), largest_amplitude=0.6).at(-50.0)
    found = pulse_threshold(two_modes(), [value / low.amplitudes[0] for value in low.waveform], relative_error=1e-5)
    assert found.amplitude == pytest.approx(low.amplitudes[0], rel=2e-5) and found.settles_at == pytest.approx(high.amplitudes, rel=1e-6)
    alone = pulse_threshold(two_modes(), (1.0,)).amplitude
    assert alone is not None and alone == pytest.approx(low.amplitudes[0], rel=0.01)
    # In the second mode alone a pulse needs the first one to be there.
    assert pulse_threshold(two_modes(-250.0), (1.0,)).amplitude is None
    growing = pulse_threshold(two_modes(20.0), (1.0,))
    assert growing.amplitude == 0.0 and growing.settles_at[0] == pytest.approx(oscillation_branch(two_modes(), largest_amplitude=0.6).at(20.0)[0].amplitudes[0], rel=1e-6)


def test_steepening_alone_does_not_trigger() -> None:
    plain = LongitudinalModes((-10.0, -400.0, -900.0), FREQUENCY, GAMMA)
    branch = oscillation_branch(plain, largest_amplitude=0.4)
    assert not branch.turning_points and min(point.growth_rate_s for point in branch.points) > 0.0 and branch.at(-10.0) == ()
    assert pulse_threshold(plain, (1.0,)).amplitude is None and branch.trigger_amplitude(-10.0) is None


@pytest.mark.parametrize("offsets", [(), (5.0, -20.0, 30.0, 10.0)])
def test_branch_against_time_integration(offsets: tuple[float, ...]) -> None:
    rates = (60.0, -300.0, -700.0, -1200.0)
    here = oscillation_branch(LongitudinalModes(rates, FREQUENCY, GAMMA, offsets), largest_amplitude=0.3).at(60.0)[0]
    there = longitudinal_limit_cycle(growth_rates_s=rates, frequency_offsets_hz=offsets or None, fundamental_frequency_hz=FREQUENCY, gamma=GAMMA)
    assert here.stable and here.amplitudes == pytest.approx(there.amplitudes, rel=1e-5) and here.frequency_shift_hz == pytest.approx(there.frequency_shift_hz, abs=1e-4)


@pytest.mark.ykn_claim("rpl.acoustics_triggering#two_modes", scope={"case": {"set": ["stability of two modes"]}},
                       oracle={"kind": "exact_solution", "revision": "eigenvalues of two modes"})
def test_stability_of_two_modes() -> None:
    """The oscillation of two modes loses its stability where the first grows half as fast as the second decays."""
    branch = oscillation_branch(LongitudinalModes((0.0, -400.0), FREQUENCY, GAMMA), largest_amplitude=0.3)
    assert all(point.stable == (point.growth_rate_s < 200.0) for point in branch.points if abs(point.growth_rate_s - 200.0) > 0.5)
    assert any(point.growth_rate_s > 210.0 for point in branch.points)


def test_frequency_that_follows_the_amplitude() -> None:
    """A change of the frequency of a mode that leaves the second one behind turns up in the oscillation."""
    change = tabulated_change((0.0, 0.1, 0.2, 0.3), (0.0, 30.0, 60.0, 90.0), (0.0, 2.0, 4.0, 6.0))
    assert change(1, 0.0) == 0.0 and change(2, 0.1) == 0.0 and change(1, 0.1) == pytest.approx(complex(30.0, 4.0 * math.pi))
    found = oscillation_branch(LongitudinalModes((20.0, -900.0), FREQUENCY, GAMMA, change=change), largest_amplitude=0.25).at(20.0)[0]
    beta, a, alpha = two_modes().steepening_rate_s, found.amplitudes[0], 900.0
    # The second mode is forced at twice the frequency of the first and is off its own by twice the shift.
    turn = 2.0 * math.pi * found.frequency_shift_hz
    second = 1j * beta * a * a / complex(-alpha, 2.0 * turn)
    assert complex(20.0 + 300.0 * a, -2.0 * math.pi * 20.0 * a) + 1j * turn - 1j * beta * second == pytest.approx(0.0, abs=1e-6)
    assert found.amplitudes[1] == pytest.approx(abs(second), rel=1e-8)


def test_burning_rate_that_cannot_become_negative() -> None:
    """First harmonic of the clipped sinusoid by the trapezoidal rule."""
    assert clipped_burning_rate(0.0) == clipped_burning_rate(1.0) == 1.0
    for change in (1.01, 1.3, 2.0, 7.0):
        angles = [2.0 * math.pi * k / 20000 for k in range(20000)]
        harmonic = 2.0 * math.fsum(max(-1.0, min(1.0, change * math.sin(angle))) * math.sin(angle) for angle in angles) / 20000 / change
        assert clipped_burning_rate(change) == pytest.approx(harmonic, rel=1e-7) and change_of_burning_rate(clipped_burning_rate(change)) == pytest.approx(change, rel=1e-9)
    assert change_of_burning_rate(1.0) == 1.0 and clipped_burning_rate(1e6) == pytest.approx(4.0 / math.pi / 1e6, rel=1e-6)
    for call in (lambda: clipped_burning_rate(-0.1), lambda: change_of_burning_rate(0.0), lambda: change_of_burning_rate(1.1)):
        with pytest.raises(DomainError):
            call()


def test_what_is_refused() -> None:
    for wrong in ({"growth_rates_s": (1.0,)}, {"growth_rates_s": (1.0, 2.0)}, {"frequency_offsets_hz": (1.0,)}, {"gamma": 1.0}, {"fundamental_frequency_hz": -1.0}):
        with pytest.raises(DomainError):
            LongitudinalModes(**{"growth_rates_s": (1.0, -2.0), "fundamental_frequency_hz": FREQUENCY, "gamma": GAMMA, **wrong})  # type: ignore[arg-type]
    for table in (((0.0, 0.1), (0.0, 1.0)), ((0.1, 0.2, 0.3), (0.0, 1.0, 2.0)), ((0.0, 0.2, 0.1), (0.0, 1.0, 2.0)), ((0.0, 0.1, 0.2), (1.0, 1.0, 2.0)), ((0.0, 0.1, 0.2), (0.0, 1.0))):
        with pytest.raises(DomainError):
            tabulated_change(*table)
    with pytest.raises(DomainError) as error:
        tabulated_change((0.0, 0.1, 0.2), (0.0, 1.0, 2.0))(1, 0.21)
    assert error.value.code == "beyond_table"
    system = two_modes()
    for call in (lambda: oscillation_branch(system, largest_amplitude=2.0), lambda: pulse_threshold(system, ()), lambda: pulse_threshold(system, (0.0,)), lambda: pulse_threshold(system, (1.0,), relative_error=1.0)):
        with pytest.raises(DomainError):
            call()
    with pytest.raises(ConvergenceError):
        pulse_threshold(LongitudinalModes((-5.0, -1.0), FREQUENCY, GAMMA, change=lambda order, amplitude: 4000.0 * amplitude + 0j), (1.0,), largest=0.9)
