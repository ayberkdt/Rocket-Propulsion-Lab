"""Response of an evaporating spray: closed forms, two independent solutions, and the calculation of NASA TN D-3424."""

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
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent
from rocket_propulsion.acoustics.spray_response import SprayResponse, _Drop, spray_oscillation
from rocket_propulsion.core.errors import DomainError

#: Heptane of NASA TN D-3749, Table I (300 psi): vapor pressure 133 psi, 0.706 Btu/(lb R), 93.8 Btu/lb and 845 R; the vapor is given 1 Btu/(lb R) in a gas of 5000 R.
HEPTANE = {"vapor_pressure_ratio": 133.0 / 300.0, "heat_storage_ratio": 0.706 * 845.0 / (8.1 * 93.8), "vapor_pressure_exponent": 8.1, "transfer_number": (5000.0 - 845.0) / 93.8}


def heptane(injected_at: float = 650.0, **changes: float) -> SprayResponse:
    return SprayResponse(1e-3, **{**HEPTANE, "injection_temperature_ratio": injected_at / 845.0, **changes})  # type: ignore[arg-type]


def shape(z: complex) -> complex:
    """Sum over drops whose rate follows the pressure at once with the exponent one half, over one half."""
    return 2.0 * (0.5 - 1.0 / z + (1.0 - cmath.exp(-z)) / z ** 2)


def test_the_series_for_a_small_transfer_meets_the_formula() -> None:
    """``dH/dg`` of ``H = B g/(exp(g w) - 1)`` with ``w = log(1 + B)`` begins with ``-B/2``; a series stands below ``g w = 1e-5``."""
    drop, width = _Drop(0.5, 1.0, 8.0, 3.0, 0.9, 0.0), math.log(4.0)
    below, above = drop.heat_slope(0.99e-5 / width), drop.heat_slope(1.01e-5 / width)
    assert math.isclose(below, above, rel_tol=1e-5) and math.isclose(below, -1.5, rel_tol=1e-5)
    step = 1e-3
    assert math.isclose((drop.heat(0.7 + step) - drop.heat(0.7 - step)) / (2.0 * step), drop.heat_slope(0.7), rel_tol=1e-6)


@pytest.mark.ykn_claim("rpl.acoustics_spray_response#closed_forms", scope={"case": {"set": ["drops that follow at once, and drops of fixed temperature"]}},
                       oracle={"kind": "exact_solution", "revision": "sum over drops with a prescribed rate"})
@pytest.mark.parametrize("s", [2j, 7j, 2.0 + 5.0j, -0.5 + 5.0j])
def test_drops_without_heat_storage_and_drops_at_a_fixed_temperature(s: complex) -> None:
    """The first follow the pressure at once, the second never warm up; the difference from both limits falls in proportion to what is neglected."""
    x = 0.44
    beta = x / ((1.0 - x) * -math.log1p(-x))
    for storages, exponent in (((0.004, 0.002), 0.5), ((50.0, 100.0), 0.5 - beta)):
        away = []
        for storage in storages:
            spray = SprayResponse(1.0, x, storage, 8.0, 0.0)
            assert spray.lifetime_s == pytest.approx(2.0 / (2.0 - math.sqrt(2.0)), rel=2e-4)
            away.append(abs(spray(s) - exponent * shape(s * spray.lifetime_s)))
        assert away[1] < 0.02 and away[0] / away[1] == pytest.approx(2.0, abs=0.1)


@pytest.mark.ykn_claim("rpl.acoustics_spray_response#single_drops", kind="independent_numerical_test", scope={"case": {"set": ["twelve random sprays"]}},
                       oracle={"kind": "independent_implementation", "revision": "integration of every drop in time", "shared_dependencies": []})
def test_linear_response_against_drops_that_are_followed_one_by_one() -> None:
    draw = random.Random(3)
    for _ in range(12):
        spray = SprayResponse(1e-3, draw.uniform(0.02, 0.9), 10.0 ** draw.uniform(-0.8, 0.5), draw.uniform(5.0, 14.0), draw.choice((0.0, draw.uniform(0.5, 60.0))), draw.uniform(0.6, 1.0),
                              draw.choice((0.0, 0.17)), draw.choice((1.0, 1.0, 1.4)))
        frequency = 10.0 ** draw.uniform(1.7, 3.5)
        linear, followed = spray(2j * math.pi * frequency), spray_oscillation(spray, frequency_hz=frequency, amplitude=1e-4)
        assert abs(followed.response - linear) < 3e-4 * max(1.0, abs(linear)), spray


def test_response_is_analytic_and_vanishes_for_slow_changes() -> None:
    spray = heptane()
    s, h = -300.0 + 2500.0j, 0.5
    along, across = (spray(s + h) - spray(s - h)) / (2.0 * h), (spray(s + 1j * h) - spray(s - 1j * h)) / (2j * h)
    assert abs(along - across) < 1e-5 * abs(along)
    assert spray(0.0) == 0j and abs(spray(1e-3j)) < 5e-5
    assert spray(s.conjugate()) == pytest.approx(spray(s).conjugate(), rel=1e-12)
    x = spray.vapor_pressure_ratio
    fast = 0.5 - x / ((1.0 - x) * -math.log1p(-x))
    assert heptane(845.0)(3.9e5j).real == pytest.approx(fast, abs=0.01) and heptane(845.0)(1e12j) == pytest.approx(fast, abs=1e-6)
    # Beyond the last frequency that is integrated the two leading terms go on without a step.
    inside, outside = spray(3.999e5j), spray(4.001e5j)
    assert abs(inside - outside) < 1e-4


def test_reference_case_of_nasa_tn_d_3424() -> None:
    """The report finds a peak of 0.74 near 0.4 half-lives per period, no driving above 1.4, a higher peak for colder drops, and a peak of 0.42 (TN D-3749) without heating.

    Its drops also change their speed and their properties. The reduced equations keep the order and three quarters of the peak.
    """
    def curve(spray: SprayResponse) -> dict[float, float]:
        return {place: spray(2j * math.pi * place / spray.half_life_s).real for place in [0.05 * k for k in range(1, 41)]}

    cold, usual, warm, ready = (curve(heptane(t)) for t in (500.0, 650.0, 800.0, 845.0))
    peak = {name: max(values.items(), key=lambda item: item[1]) for name, values in (("cold", cold), ("usual", usual), ("warm", warm), ("ready", ready))}
    assert 0.5 < peak["usual"][1] < 0.6 and 0.25 <= peak["usual"][0] <= 0.4
    assert peak["cold"][1] > peak["usual"][1] > peak["warm"][1] > peak["ready"][1] and 0.28 < peak["ready"][1] < 0.36
    turns = [place for place, value in usual.items() if value < 0.0]
    assert 1.1 < turns[0] < 1.4
    # Fixed drop temperature: damping at every frequency (Fig. 15, curve D).
    assert all(value < 0.0 for value in curve(SprayResponse(1e-3, 133.0 / 300.0, 100.0, 8.1, 0.0)).values())
    # Without the blowing of the vapor the drops at their wet-bulb temperature hardly drive.
    assert max(curve(SprayResponse(1e-3, 133.0 / 300.0, HEPTANE["heat_storage_ratio"], 8.1, 0.0)).values()) < 0.03


def test_amplitude_changes_the_response_little() -> None:
    """As in NASA TN D-3424, p. 16: 0.1 to 0.4 of the mean pressure from peak to peak make little difference."""
    spray = heptane()
    small, large = (spray_oscillation(spray, frequency_hz=300.0, amplitude=size) for size in (0.05, 0.2))
    assert large.response.real == pytest.approx(small.response.real, rel=0.01)
    assert abs(large.second_harmonic) > 3.0 * abs(small.second_harmonic) > 0.0
    assert small.vapor_pressure_reached < large.vapor_pressure_reached < 1.0
    assert small.lifetime_s[0] < spray.lifetime_s < small.lifetime_s[1]


def test_speed_of_the_gas_scales_the_time() -> None:
    """Four times the relative speed doubles heat and mass transfer: the same response at twice the frequency."""
    spray = heptane()
    slow = spray_oscillation(spray, frequency_hz=300.0, amplitude=0.1)
    fast = spray_oscillation(spray, frequency_hz=600.0, amplitude=0.1, speed=lambda angle: 4.0)
    assert abs(fast.response - slow.response) < 5e-5 and fast.lifetime_s[1] == pytest.approx(0.5 * slow.lifetime_s[1], rel=5e-3)
    # A speed that is as large at high as at low pressure changes the first harmonic only to second order.
    swirling = spray_oscillation(spray, frequency_hz=300.0, amplitude=0.02, speed=lambda angle: math.hypot(1.0, 0.3 * math.cos(angle)))
    assert abs(swirling.response - spray(2j * math.pi * 300.0)) < 0.03 and abs(swirling.second_harmonic) > 0.3


def test_sizes_are_summed() -> None:
    wide, median = heptane(size_deviation=1.6), heptane()
    s, width = 2j * math.pi * 400.0, 1.5 * math.log(1.6)
    nodes = [-6.0 + 0.05 * k for k in range(241)]
    weights = [math.exp(-0.5 * node * node) for node in nodes]
    expected = sum(weight * median(s * math.exp(width * node)) for node, weight in zip(nodes, weights, strict=True)) / sum(weights)
    assert abs(wide(s) - expected) < 2e-3


def test_modes_of_a_chamber_with_a_spray() -> None:
    nozzle = conical_convergent(throat_radius_m=0.05, contraction_ratio=4.0, half_angle_deg=30.0, throat_curvature_ratio=1.0, entrance_curvature_ratio=0.5)
    chamber = AcousticChamber(0.1, 0.4, 1200.0, 2.0, 1.2, nozzle, (CombustionPlane(0.0, 1.0),))

    def growth(response: SprayResponse | None) -> tuple[float, float]:
        mode = chamber_modes(chamber, tangential_order=0, minimum_frequency_hz=1000.0, maximum_frequency_hz=2000.0, response=response)[0]
        return mode.frequency_hz, mode.growth_rate_s

    frequency, quiet = growth(None)
    # Half-lives with the largest response and with a negative one, for the frequency of this chamber.
    assert growth(replace(heptane(), half_life_s=0.3 / frequency))[1] > quiet + 50.0
    assert growth(replace(heptane(), half_life_s=2.0 / frequency))[1] < quiet - 20.0


def test_from_properties() -> None:
    btu, rankine = 2326.0, 5.0 / 9.0
    given = {"chamber_pressure_pa": 300.0, "wet_bulb_temperature_k": 845.0 * rankine, "vapor_pressure_pa": 133.0, "vapor_pressure_exponent": 8.1, "liquid_heat_capacity_j_kg_k": 0.706 * btu / rankine,
             "latent_heat_j_kg": 93.8 * btu, "vapor_heat_capacity_j_kg_k": btu / rankine, "gas_temperature_k": 5000.0 * rankine, "injection_temperature_k": 650.0 * rankine}
    found = SprayResponse.from_properties(half_life_s=1e-3, **given, gamma=1.2)
    assert found.heat_storage_ratio == pytest.approx(HEPTANE["heat_storage_ratio"]) and found.transfer_number == pytest.approx(HEPTANE["transfer_number"])
    assert found.gas_temperature_exponent == pytest.approx(5000.0 / 4155.0 / 6.0) and found.injection_temperature_ratio == pytest.approx(650.0 / 845.0)
    assert SprayResponse.from_properties(half_life_s=1e-3, **given).gas_temperature_exponent == 0.0
    for wrong in ({"gas_temperature_k": 400.0}, {"gamma": 1.0}, {"injection_temperature_k": 500.0}):
        with pytest.raises(DomainError):
            SprayResponse.from_properties(half_life_s=1e-3, **{**given, **wrong})


def test_what_is_refused() -> None:
    good = {"half_life_s": 1e-3, **HEPTANE}
    for name, value in (("vapor_pressure_ratio", 1.0), ("heat_storage_ratio", 1e-4), ("vapor_pressure_exponent", 0.5), ("transfer_number", -1.0), ("injection_temperature_ratio", 1.1),
                        ("gas_temperature_exponent", 2.0), ("size_deviation", 0.9), ("half_life_s", 0.0)):
        with pytest.raises(DomainError) as error:
            SprayResponse(**{**good, name: value})  # type: ignore[arg-type]
        assert error.value.field == name
    spray = heptane()
    with pytest.raises(DomainError):
        spray(-1e6 + 1e7j)
    with pytest.raises(DomainError) as error:
        spray_oscillation(spray, frequency_hz=3000.0, amplitude=0.9)
    assert error.value.code == "drop_flashes"
    for wrong in ({"amplitude": 0.0}, {"amplitude": 1.0}, {"injections": 4}, {"frequency_hz": 1e7}):
        with pytest.raises(DomainError):
            spray_oscillation(spray, **{"frequency_hz": 100.0, "amplitude": 0.1, **wrong})  # type: ignore[arg-type]
