"""Gas posts against a march of the one-dimensional Euler equations."""

from __future__ import annotations

import math
import random
import unittest

import numpy as np
import pytest

from rocket_propulsion.acoustics.chamber_modes import chamber_modes
from rocket_propulsion.acoustics.combustion_response import InjectionCoupledResponse
from rocket_propulsion.core.errors import RocketPropulsionError
from rocket_propulsion.injection.gas_post import GasPost, gas_post_modes, gas_post_stream
from rocket_propulsion.injection.injected_state import injected_state
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid
from tests.test_layered_gas import random_chamber

AREA, DENSITY, SPEED, EXPONENT = 3.3e-4, 3.46, 704.0, 1.28


def post(mach: float = 0.4, length: float = 0.14, inlet: str = "choked", loss: float = 0.0) -> GasPost:
    return GasPost(1, length, AREA, DENSITY, SPEED, EXPONENT, DENSITY * mach * SPEED * AREA, inlet, loss)


def marched(case: GasPost, s: complex, sigma: float, steps: int = 3000) -> tuple[complex, complex]:
    """Mass and volume admittance from the linearised Euler equations, integrated from the inlet (Runge-Kutta)."""
    u, rho, gamma, pressure = case.velocity_m_s, case.density_kg_m3, case.gamma, 0.0
    pressure = rho * case.sound_speed_m_s ** 2 / gamma
    # Inlet with p' = 1: constant stagnation enthalpy, and constant mass flow or stagnation pressure.
    heat = gamma / (gamma - 1.0)
    first = [rho, u] if case.inlet == "choked" else [rho * u * (1.0 + case.inlet_loss_coefficient), 0.0]
    start = np.linalg.solve(np.array([first, [u, -heat * pressure / rho ** 2]], complex),
                            np.array([0.0 if case.inlet == "choked" else -1.0, -heat / rho], complex))
    state = np.array([1.0, *start], complex)
    rate = -s * np.linalg.inv(np.array([[u, gamma * pressure, 0.0], [1.0 / rho, u, 0.0], [0.0, rho, u]], complex))
    h = case.length_m / steps
    for _ in range(steps):
        a = rate @ state
        b = rate @ (state + 0.5 * h * a)
        c = rate @ (state + 0.5 * h * b)
        state = state + h / 6.0 * (a + 2.0 * b + 2.0 * c + rate @ (state + h * c))
    p, v, d = state
    recovered = p + sigma * (1.0 - sigma) * (2.0 * rho * u * v + u * u * d)
    scale = -pressure / (rho * u) / recovered
    return scale * (rho * v + u * d), scale * (rho * v + u * p / case.sound_speed_m_s ** 2)


class Admittance(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.injection_gas_post#marched_equations", scope={"case": {"set": ["posts with a choked and with an open inlet"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "integration along the post", "shared_dependencies": []})
    def test_against_the_marched_equations(self) -> None:
        for inlet, loss in (("choked", 0.0), ("plenum", 0.0), ("plenum", 2.0)):
            case = post(inlet=inlet, loss=loss)
            stream = gas_post_stream(case, flow_share=1.0, chamber_area_m2=AREA / 0.19, burned_density_kg_m3=1.4,
                                     time_lag_s=0.0)
            for s in (200.0 + 5650.0j, -150.0 + 8800.0j, 16300.0j):
                mass, volume = marched(case, s, 0.19)
                with self.subTest(inlet=inlet, loss=loss, s=s):
                    self.assertAlmostEqual(stream.admittance(s), mass, delta=1e-7)
                    self.assertAlmostEqual(stream.volume_admittance(s), volume, delta=1e-7)

    def test_the_inlet_of_a_real_gas_against_its_equation_of_state(self) -> None:
        """Constant flow and stagnation enthalpy, solved with the equation of state at two near pressures."""
        for fluid, temperature, pressure, mach in (("methane", 200.0, 1.0e7, 0.05), ("methane", 250.0, 7.0e6, 0.3),
                                                   ("parahydrogen", 60.0, 8.0e6, 0.1), ("oxygen", 180.0, 1.0e7, 0.2)):
            equation = reference_fluid(fluid)
            mean = equation.state_tp(temperature, pressure)
            speed, flux = mach * mean.speed_of_sound_m_s, mach * mean.speed_of_sound_m_s * mean.density_kg_m3
            stagnation = mean.enthalpy_j_kg + 0.5 * speed ** 2
            ends = []
            for near in (0.9999 * pressure, 1.0001 * pressure):
                low, high = temperature - 1.0, temperature + 1.0
                for _ in range(60):
                    middle = 0.5 * (low + high)
                    state = equation.state_tp(middle, near)
                    total = state.enthalpy_j_kg + 0.5 * (flux / state.density_kg_m3) ** 2
                    low, high = (middle, high) if total < stagnation else (low, middle)
                ends.append((state.density_kg_m3, flux / state.density_kg_m3))
            (thin, fast), (dense, slow) = ends
            change = 2e-4 * pressure
            case = injected_state(fluid, temperature_k=temperature, pressure_pa=pressure)
            element = GasPost(1, 0.1, AREA, case.density_kg_m3, case.sound_speed_m_s, case.gamma, flux * AREA,
                              gruneisen=case.gruneisen)
            admittance = mean.density_kg_m3 * mean.speed_of_sound_m_s * (fast - slow) / change
            carried = (dense - thin) * mean.speed_of_sound_m_s ** 2 / change - 1.0
            with self.subTest(fluid=fluid, temperature=temperature):
                self.assertAlmostEqual(element.inlet_admittance / admittance, 1.0, delta=2e-4)
                self.assertAlmostEqual(element.entropy_wave(0j) * (1.0 + element.inlet_admittance) / 2.0, carried,
                                       delta=3e-4)

    def test_only_an_ideal_gas_needs_a_gamma_above_one(self) -> None:
        numbers = (1, 0.1, AREA, 40.0, 300.0, 0.9, 0.5)
        with self.assertRaises(RocketPropulsionError):
            GasPost(*numbers)
        self.assertLess(gas_post_modes(GasPost(*numbers, gruneisen=0.3), 1)[0].growth_rate_s, 0.0)

    def test_a_choked_inlet_passes_a_constant_flow_when_the_change_is_slow(self) -> None:
        stream = gas_post_stream(post(), flow_share=0.9, chamber_area_m2=2e-3, burned_density_kg_m3=1.4,
                                 time_lag_s=0.0)
        self.assertLess(abs(stream.admittance(1e-3 + 0j)), 1e-6)

    def test_slow_flow_from_a_plenum_is_the_bernoulli_limit(self) -> None:
        case = post(mach=0.02, inlet="plenum", loss=3.0)
        stream = gas_post_stream(case, flow_share=1.0, chamber_area_m2=1.0, burned_density_kg_m3=1.4, time_lag_s=0.0)
        head = 0.5 * DENSITY * case.velocity_m_s ** 2 * 4.0
        pressure = DENSITY * SPEED ** 2 / EXPONENT
        self.assertAlmostEqual(stream.admittance(1e-4 + 0j).real, pressure / (2.0 * head), delta=2e-3 * pressure / head)

    def test_resonances(self) -> None:
        quarter, half = gas_post_modes(post(), 2), gas_post_modes(post(inlet="plenum"), 2)
        self.assertAlmostEqual(quarter[0].frequency_hz, SPEED * 0.84 / (4.0 * 0.14), delta=1e-6)
        self.assertAlmostEqual(quarter[1].frequency_hz, 3.0 * quarter[0].frequency_hz, delta=1e-6)
        self.assertAlmostEqual(half[0].frequency_hz, SPEED * 0.84 / (2.0 * 0.14), delta=1e-6)
        for case, modes in ((post(), quarter), (post(inlet="plenum"), half)):
            for mode in modes:
                self.assertLess(mode.growth_rate_s, 0.0)
                s = complex(mode.growth_rate_s, 2.0 * math.pi * mode.frequency_hz)
                self.assertAlmostEqual(case.round_trip(s), -1.0, delta=1e-9)

    def test_bad_inputs(self) -> None:
        for changes in ({"mach": 0.8}, {"inlet": "open"}, {"length": 0.0}, {"loss": -1.0}):
            with self.subTest(changes=changes), self.assertRaises(RocketPropulsionError):
                post(**changes)
        with self.assertRaises(RocketPropulsionError):
            gas_post_stream(post(), flow_share=0.9, chamber_area_m2=AREA, burned_density_kg_m3=1.4, time_lag_s=0.0)


class Passivity(unittest.TestCase):
    def test_a_post_alone_never_drives_a_mode(self) -> None:
        source, seen = random.Random(11), 0
        for case in range(24):
            chamber = random_chamber(source, slotted=case % 6 == 5, planes=8)
            section = math.pi * chamber.radius_m ** 2
            flow = chamber.density_kg_m3 * chamber.mean_mach_number * chamber.sound_speed_m_s * section
            share, density = source.uniform(0.2, 0.95), source.uniform(0.8, 6.0) * chamber.density_kg_m3
            speed, mach = source.uniform(400.0, 1300.0), source.uniform(0.08, 0.5)
            area = share * flow / (density * mach * speed)
            if area > 0.8 * section:
                continue
            order = source.choice((0, 0, 1))
            base = chamber.rigid_frequency_hz(order, 1, 0 if order else 1)
            element = GasPost(1, speed / (4.0 * base) * source.uniform(0.4, 2.5), area, density, speed,
                              source.uniform(1.15, 1.4), share * flow, source.choice(("choked", "plenum")),
                              source.choice((0.0, 3.0)))
            response = InjectionCoupledResponse((gas_post_stream(
                element, flow_share=share, chamber_area_m2=section, burned_density_kg_m3=chamber.density_kg_m3,
                time_lag_s=0.0, interaction_index=0.0),))
            for mode in chamber_modes(chamber, tangential_order=order, response=response, damping_window=0.2,
                                      maximum_frequency_hz=(1.4 if chamber.absorbers else 2.1) * base):
                seen += 1
                with self.subTest(case=case, mode=mode.name):
                    self.assertLess(mode.growth_rate_s, 0.0)
        self.assertGreater(seen, 60)


if __name__ == "__main__":
    unittest.main()
