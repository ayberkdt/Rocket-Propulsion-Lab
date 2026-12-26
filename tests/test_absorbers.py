"""Absorber impedance: exact duct limits, resonances, passivity, jet loss and an experiment."""

from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

import mpmath as mp
import pytest

from rocket_propulsion.acoustics.absorbers import (
    AbsorberRing,
    CavityGas,
    HelmholtzResonator,
    QuarterWaveTube,
    bessel_ratio,
)
from rocket_propulsion.acoustics.chamber_modes import AcousticChamber, chamber_modes
from rocket_propulsion.core.errors import DomainError, RocketPropulsionError
from rocket_propulsion.thermochemistry.combustion_instability import helmholtz_resonator_frequency

DATA = json.loads((Path(__file__).parent / "reference_data" / "injector_chamber_acoustics.json").read_text("utf-8"))
AIR = CavityGas(1.2, 343.0, 1.4, 1.81e-5, 0.71)
HOT = CavityGas(6.0, 800.0, 1.2, 8e-5, 0.7)
OMEGA = 2j * math.pi


class BesselRatio(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.wall_absorbers#tube_losses", scope={"case": {"set": ["ratio of Bessel functions"]}}, oracle={"kind": "symbolic_or_high_precision", "revision": "mpmath"})
    def test_against_mpmath(self) -> None:
        for size in (1e-6, 0.3, 2.0, 9.0, 25.0, 59.9, 60.1, 400.0, 1e5):
            for angle in (0.0, 0.25 * math.pi, 0.45 * math.pi, -0.25 * math.pi):
                z = size * complex(math.cos(angle), math.sin(angle))
                with self.subTest(z=z), mp.workdps(40):
                    exact = complex(mp.besseli(1, z) / mp.besseli(0, z))
                    self.assertLess(abs(bessel_ratio(z) - exact), 1e-10 * abs(exact))

    def test_negative_real_part_is_refused(self) -> None:
        with self.assertRaises(DomainError):
            bessel_ratio(-1.0 + 1.0j)


class TubeLosses(unittest.TestCase):
    """The orifice of a resonator with a huge cavity is a plain duct segment ``Z = z l``."""

    def duct(self, diameter: float, frequency: float, gas: CavityGas = AIR) -> complex:
        length = 0.01
        return HelmholtzResonator(diameter, length, 1e9, 0.0, 0.0, gas).impedance(OMEGA * frequency) / length

    @pytest.mark.ykn_claim("rpl.wall_absorbers#tube_losses", scope={"case": {"set": ["low frequency"]}}, oracle={"kind": "exact_solution", "revision": "laminar pipe flow"})
    def test_poiseuille_resistance_at_low_frequency(self) -> None:
        """``R = 8 mu/a^2`` and the inertia of the parabolic profile, ``4/3 rho``."""
        z = self.duct(1e-4, 5.0)
        self.assertAlmostEqual(z.real / (8.0 * AIR.dynamic_viscosity_pa_s / 5e-5 ** 2), 1.0, places=6)
        self.assertAlmostEqual(z.imag / (2.0 * math.pi * 5.0 * AIR.density_kg_m3), 4.0 / 3.0, places=5)

    def test_stokes_layer_at_high_frequency(self) -> None:
        """``z - i omega rho -> (1 + i) sqrt(2 rho mu omega)/a`` (Crandall)."""
        frequency, diameter = 5000.0, 0.02
        omega = 2.0 * math.pi * frequency
        excess = self.duct(diameter, frequency) - 1j * omega * AIR.density_kg_m3
        layer = math.sqrt(2.0 * AIR.density_kg_m3 * AIR.dynamic_viscosity_pa_s * omega) / (0.5 * diameter)
        self.assertAlmostEqual(excess.real / layer, 1.0, delta=0.02)
        self.assertAlmostEqual(excess.imag / layer, 1.0, delta=0.02)

    @pytest.mark.ykn_claim("rpl.wall_absorbers#tube_losses", scope={"case": {"set": ["wide tube"]}}, oracle={"kind": "exact_solution", "revision": "Kirchhoff's constant"})
    def test_wide_tube_attenuation(self) -> None:
        """Kirchhoff's constant ``omega/c [1 + (gamma - 1)/sqrt(Pr)]/(sqrt 2 a sqrt(omega rho/mu))``.

        At the quarter-wave resonance the tube impedance is ``rho c alpha l``.
        """
        tube = QuarterWaveTube(0.03, 0.1, 0.0, 0.0, AIR)
        wave_number = 0.5 * math.pi / tube.length_m
        omega = wave_number * AIR.sound_speed_m_s
        shear = 0.015 * math.sqrt(omega * AIR.density_kg_m3 / AIR.dynamic_viscosity_pa_s)
        attenuation = wave_number * (1.0 + 0.4 / math.sqrt(0.71)) / (math.sqrt(2.0) * shear)
        expected = AIR.density_kg_m3 * AIR.sound_speed_m_s * attenuation * tube.length_m
        lowest = min(abs(tube.impedance(1j * omega * (1.0 - 1e-4 * k))) for k in range(200))
        self.assertAlmostEqual(lowest / expected, 1.0, delta=0.02)


class Resonance(unittest.TestCase):
    def test_lossless_helmholtz_frequency(self) -> None:
        thin = CavityGas(6.0, 800.0, 1.2, 1e-14, 0.7)
        resonator = HelmholtzResonator(0.006, 0.012, 1.2e-6, 0.003, 0.0, thin)
        self.assertAlmostEqual(resonator.lossless_frequency_hz / helmholtz_resonator_frequency(
            sound_speed_m_s=800.0, orifice_area_m2=resonator.aperture_area_m2, effective_length_m=0.015,
            cavity_volume_m3=1.2e-6), 1.0, places=12)
        z = resonator.impedance(OMEGA * resonator.lossless_frequency_hz)
        self.assertLess(abs(z), 1e-4 * abs(resonator.impedance(OMEGA * 2.0 * resonator.lossless_frequency_hz)))

    def test_lossless_tube(self) -> None:
        """``Z = -i rho c cot(k l)`` and resonance at ``c/(4 l)``."""
        thin = CavityGas(1.2, 343.0, 1.4, 1e-14, 0.71)
        tube = QuarterWaveTube(0.01, 0.08, 0.0, 0.0, thin)
        for frequency in (200.0, 900.0, 1500.0):
            exact = -1j * 1.2 * 343.0 / math.tan(2.0 * math.pi * frequency / 343.0 * 0.08)
            self.assertLess(abs(tube.impedance(OMEGA * frequency) - exact), 1e-4 * abs(exact))
        self.assertAlmostEqual(tube.lossless_frequency_hz, 343.0 / 0.32, places=9)

    def test_short_tube_with_a_wide_bore_is_a_volume(self) -> None:
        """Far below resonance the tube is the compliance of its volume."""
        tube = QuarterWaveTube(0.05, 0.05, 0.0, 0.0, AIR)
        volume = -1j * AIR.density_kg_m3 * AIR.sound_speed_m_s ** 2 / (2.0 * math.pi * 10.0 * 0.05)
        self.assertAlmostEqual(abs(tube.impedance(OMEGA * 10.0) / volume), 1.0, delta=0.03)


class Amplitude(unittest.TestCase):
    def test_absorbers_are_passive_and_symmetric(self) -> None:
        for absorber in (HelmholtzResonator(0.006, 0.012, 1.2e-6, 0.003, 1.5, HOT),
                         QuarterWaveTube(0.008, 0.05, 0.004, 1.0, HOT)):
            for frequency in (50.0, 700.0, 3500.0, 4100.0, 9000.0, 20000.0):
                for velocity in (0.0, 5.0):
                    s = 40.0 + OMEGA * frequency
                    self.assertGreater(absorber.impedance(OMEGA * frequency, velocity).real, 0.0)
                    self.assertLess(abs(absorber.impedance(s.conjugate(), velocity)
                                        - absorber.impedance(s, velocity).conjugate()), 1e-6)

    def test_velocity_amplitude_solves_the_nonlinear_relation(self) -> None:
        resonator = HelmholtzResonator(0.006, 0.012, 1.2e-6, 0.003, 1.5, HOT)
        frequency = resonator.lossless_frequency_hz
        previous = 0.0
        for pressure in (1.0, 1e3, 1e5, 5e5):
            velocity = resonator.velocity_amplitude(frequency, pressure)
            self.assertAlmostEqual(abs(resonator.impedance(OMEGA * frequency, velocity)) * velocity / pressure, 1.0,
                                   places=10)
            self.assertGreater(velocity, previous)
            previous = velocity
        # Jet-dominated: 4 K rho u^2/(3 pi) = p.
        self.assertAlmostEqual(previous / math.sqrt(5e5 * 3.0 * math.pi / (4.0 * 1.5 * 6.0)), 1.0, delta=0.02)
        self.assertEqual(resonator.velocity_amplitude(frequency, 0.0), 0.0)

    def test_describing_function_from_the_time_signal(self) -> None:
        """The first harmonic of ``K rho |u| u/2`` over the velocity amplitude."""
        samples, loss, velocity = 20000, 1.5, 12.0
        fundamental = 2.0 / samples * math.fsum(
            0.5 * loss * HOT.density_kg_m3 * velocity ** 2 * abs(math.cos(t)) * math.cos(t) * math.cos(t)
            for t in (2.0 * math.pi * k / samples for k in range(samples)))
        resonator = HelmholtzResonator(0.006, 0.012, 1.2e-6, 0.003, loss, HOT)
        added = resonator.impedance(OMEGA * 2000.0, velocity) - resonator.impedance(OMEGA * 2000.0)
        self.assertAlmostEqual(added.real / (fundamental / velocity), 1.0, places=6)
        self.assertAlmostEqual(added.imag, 0.0, places=6)

    def test_ring_absorption(self) -> None:
        """A wall matched to the gas absorbs everything; the coefficient never exceeds one."""
        ring = AbsorberRing(HelmholtzResonator(0.006, 0.012, 1.2e-6, 0.003, 1.5, HOT), 24, 0.005, 0.010)
        frequency = ring.absorber.lossless_frequency_hz
        values = [ring.state(frequency_hz=frequency, pressure_amplitude_pa=p, chamber_radius_m=0.1,
                             chamber_impedance_pa_s_m=3600.0).absorption_coefficient
                  for p in (10.0, 1e3, 1e4, 1e5, 1e6)]
        self.assertTrue(all(0.0 < value <= 1.0 for value in values))
        self.assertGreater(max(values), values[0])
        self.assertGreater(max(values), values[-1])


class DlrResearchChamber(unittest.TestCase):
    """Oschwald et al. 2008: one tube on a flat cylinder in cold air."""

    def modes(self, ratio: float) -> list[tuple[str, float, float]]:
        case = DATA["oschwald_2008_absorber"]
        radius = case["chamber_radius_m"]
        tube = QuarterWaveTube(case["absorber_diameter_m"], ratio * radius, 0.0, 0.0, AIR)
        ring = AbsorberRing(tube, 1, 0.5 * case["chamber_length_m"], case["absorber_diameter_m"])
        chamber = AcousticChamber(radius, case["chamber_length_m"], AIR.sound_speed_m_s, AIR.density_kg_m3, 1.4, None,
                                  (), (ring,))
        return [(mode.name, mode.frequency_hz / mode.rigid_frequency_hz, mode.growth_rate_s) for mode in chamber_modes(
            chamber, tangential_order=0, minimum_frequency_hz=600.0, maximum_frequency_hz=1500.0,
            damping_window=0.05)]

    def test_three_resonances_at_the_tuned_length(self) -> None:
        case = DATA["oschwald_2008_absorber"]
        near = [mode for mode in self.modes(0.85) if abs(mode[1] - 1.0) < 0.1]
        self.assertEqual(len(near), case["modes_near_1T_at_length_over_radius_0_85"])
        self.assertEqual([name for name, _, _ in near], ["1T-a", "1T-b", "1T-c"])
        # The orientation with a pressure node at the tube mouth is untouched.
        self.assertAlmostEqual(near[1][1], 1.0, places=9)
        self.assertAlmostEqual(near[1][2], 0.0, places=6)

    def test_equal_damping_marks_the_tuned_length(self) -> None:
        """The two coupled modes trade their damping near the length the authors call tuned.

        That length is a quarter wave of 1T, so this checks the coupled model against the
        tuning rule, not against a measured optimum.
        """
        tuned = DATA["oschwald_2008_absorber"]["tuned_length_over_radius_1T"]
        difference = {}
        for ratio in (0.95 * tuned, tuned, 1.05 * tuned):
            lower, _, upper = self.modes(ratio)
            difference[ratio] = lower[2] - upper[2]
        self.assertGreater(difference[0.95 * tuned], 0.0)
        self.assertLess(difference[1.05 * tuned], 0.0)
        self.assertLess(abs(difference[tuned]), 3.0)


class Validation(unittest.TestCase):
    def test_bad_inputs(self) -> None:
        good = HelmholtzResonator(0.006, 0.012, 1.2e-6, 0.003, 1.5, HOT)
        cases = (
            lambda: CavityGas(0.0, 800.0, 1.2, 8e-5, 0.7), lambda: CavityGas(6.0, 800.0, 1.0, 8e-5, 0.7),
            lambda: HelmholtzResonator(0.006, 0.0, 1e-6, 0.0, 1.5, HOT),
            lambda: HelmholtzResonator(0.006, 0.01, 1e-6, 0.0, -1.0, HOT),
            lambda: HelmholtzResonator(0.006, 0.01, 1e-6, 0.0, 1.0, "gas"),
            lambda: QuarterWaveTube(0.0, 0.01, 0.0, 0.0, HOT), lambda: good.impedance(0j),
            lambda: good.impedance(1000j, -1.0), lambda: good.velocity_amplitude(0.0, 1.0),
            lambda: AbsorberRing("tube", 4, 0.01, 0.01), lambda: AbsorberRing(good, 0, 0.01, 0.01),
            lambda: AbsorberRing(good, 4, 0.001, 0.01),
            lambda: AbsorberRing(good, 500, 0.005, 0.01).open_area_fraction(0.1),
        )
        for index, call in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(RocketPropulsionError):
                call()


if __name__ == "__main__":
    unittest.main()
