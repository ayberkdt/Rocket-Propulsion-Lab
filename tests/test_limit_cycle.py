"""Limit cycle of longitudinal modes against closed forms and Burgers' equation."""

from __future__ import annotations

import math
import unittest

import pytest

from rocket_propulsion.acoustics.limit_cycle import longitudinal_limit_cycle, wave_steepening_rate
from rocket_propulsion.core.errors import ConvergenceError, RocketPropulsionError

GAMMA, F1 = 1.2, 1000.0


class ClosedForms(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.acoustics_limit_cycle#closed_forms", scope={"case": {"set": ["two modes"]}}, oracle={"kind": "exact_solution", "revision": "two modes"})
    def test_two_modes(self) -> None:
        """``|z_1| = sqrt(-a_1 a_2)/beta``, ``|z_2| = a_1/beta``, second mode a quarter turn behind."""
        beta = wave_steepening_rate(GAMMA, F1)
        self.assertAlmostEqual(beta, 2.2 * 2.0 * math.pi * F1 / 9.6, places=9)
        for first, second in ((50.0, -300.0), (5.0, -40.0), (100.0, -900.0)):
            with self.subTest(first=first, second=second):
                cycle = longitudinal_limit_cycle(growth_rates_s=(first, second), gamma=GAMMA,
                                                 fundamental_frequency_hz=F1)
                self.assertAlmostEqual(cycle.amplitudes[0] * beta / math.sqrt(-first * second), 1.0, places=8)
                self.assertAlmostEqual(cycle.amplitudes[1] * beta / first, 1.0, places=8)
                self.assertAlmostEqual(cycle.phases_rad[1], -0.5 * math.pi, places=7)
                self.assertAlmostEqual(cycle.frequency_shift_hz, 0.0, places=6)

    def test_two_modes_with_inharmonic_frequency(self) -> None:
        """An offset of the second mode raises both amplitudes by ``sqrt(1 + (theta/(2 a_1 + a_2))^2)``."""
        beta, offset = wave_steepening_rate(GAMMA, F1), 20.0
        cycle = longitudinal_limit_cycle(growth_rates_s=(50.0, -300.0), frequency_offsets_hz=(0.0, offset),
                                         gamma=GAMMA, fundamental_frequency_hz=F1)
        factor = math.sqrt(1.0 + (2.0 * math.pi * offset / (100.0 - 300.0)) ** 2)
        self.assertAlmostEqual(cycle.amplitudes[0] * beta / math.sqrt(15000.0) / factor, 1.0, places=6)
        self.assertAlmostEqual(cycle.amplitudes[1] * beta / 50.0 / factor, 1.0, places=6)

    def test_a_fundamental_that_is_off_shifts_the_frequency_and_nothing_else(self) -> None:
        """If every mode n lies ``n d`` away from ``n f_1``, the modes are harmonics of ``f_1 + d``."""
        rates = (50.0, -100.0, -300.0, -700.0)
        plain = longitudinal_limit_cycle(growth_rates_s=rates, gamma=GAMMA, fundamental_frequency_hz=F1)
        for offset in (3.0, -7.0):
            moved = longitudinal_limit_cycle(growth_rates_s=rates, gamma=GAMMA, fundamental_frequency_hz=F1,
                                             frequency_offsets_hz=[(n + 1) * offset for n in range(4)])
            self.assertAlmostEqual(moved.frequency_shift_hz - plain.frequency_shift_hz, offset, places=5)
            for a, b in zip(moved.amplitudes, plain.amplitudes, strict=True):
                self.assertAlmostEqual(a / b, 1.0, places=6)

    @pytest.mark.ykn_claim("rpl.acoustics_limit_cycle#closed_forms", scope={"case": {"set": ["equal growth of all modes"]}}, oracle={"kind": "exact_solution", "revision": "sawtooth"})
    def test_sawtooth_of_equal_growth(self) -> None:
        """Equal growth ``a`` of every mode and weak diffusion: ``f_t + k f f_x = a f + nu f_xx``.

        Each ramp of the steady sawtooth has the slope ``a/k``, so its harmonics fall as
        ``1/n`` and the first is ``4 a L/(k pi)`` with ``k = c (gamma + 1)/(2 gamma)``
        and ``c/L = 2 f_1``.
        """
        growth, diffusion, modes = 20.0, 2.0, 20
        cycle = longitudinal_limit_cycle(
            growth_rates_s=[growth - diffusion * n * n for n in range(1, modes + 1)],
            gamma=GAMMA, fundamental_frequency_hz=F1)
        first = 4.0 * growth / (math.pi * 2.0 * F1 * (GAMMA + 1.0) / (2.0 * GAMMA))
        self.assertAlmostEqual(cycle.amplitudes[0] / first, 1.0, delta=0.02)
        for n in (2, 3, 4):
            self.assertAlmostEqual(cycle.amplitudes[n - 1] * n / cycle.amplitudes[0], 1.0, delta=0.03)
        self.assertEqual([warning.code for warning in cycle.warnings], ["flame_saturation_left_out"])

    def test_waveform_agrees_with_its_harmonics(self) -> None:
        cycle = longitudinal_limit_cycle(growth_rates_s=(80.0, -200.0, -700.0), gamma=GAMMA,
                                         fundamental_frequency_hz=F1)
        samples = [cycle.pressure(2.0 * math.pi * k / 720.0) for k in range(720)]
        self.assertAlmostEqual(max(samples) - min(samples), cycle.peak_to_peak, places=4)
        for n, amplitude in enumerate(cycle.amplitudes, 1):
            cosine = sum(p * math.cos(2.0 * math.pi * n * k / 720.0) for k, p in enumerate(samples)) / 360.0
            sine = sum(p * math.sin(2.0 * math.pi * n * k / 720.0) for k, p in enumerate(samples)) / 360.0
            self.assertAlmostEqual(math.hypot(cosine, sine), amplitude, places=12)


class Behaviour(unittest.TestCase):
    def test_no_triggering(self) -> None:
        """Quadratic gas dynamics alone cannot sustain linearly stable modes."""
        cycle = longitudinal_limit_cycle(growth_rates_s=(-5.0, -300.0), gamma=GAMMA, fundamental_frequency_hz=F1)
        self.assertEqual(cycle.amplitudes, (0.0, 0.0))
        self.assertEqual(cycle.peak_to_peak, 0.0)

    def test_undamped_harmonics_are_refused(self) -> None:
        with self.assertRaises(ConvergenceError) as caught:
            longitudinal_limit_cycle(growth_rates_s=(50.0, -60.0), gamma=GAMMA, fundamental_frequency_hz=F1,
                                     maximum_steps=20000)
        self.assertEqual(caught.exception.code, "no_limit_cycle")

    def test_warnings(self) -> None:
        cycle = longitudinal_limit_cycle(growth_rates_s=(200.0, -600.0), gamma=GAMMA, fundamental_frequency_hz=F1)
        self.assertEqual({warning.code for warning in cycle.warnings},
                         {"flame_saturation_left_out", "truncated_spectrum", "outside_weakly_nonlinear_range"})
        # The amplitude is proportional to the growth rates; the limit is 0.3 from peak to peak.
        unit = longitudinal_limit_cycle(growth_rates_s=(100.0, -1200.0), gamma=GAMMA, fundamental_frequency_hz=F1).peak_to_peak
        for size, noted in ((0.299, False), (0.301, True)):
            rates = [rate * size / unit for rate in (100.0, -1200.0)]
            cycle = longitudinal_limit_cycle(growth_rates_s=rates, gamma=GAMMA, fundamental_frequency_hz=F1)
            self.assertAlmostEqual(cycle.peak_to_peak, size, places=8)
            self.assertEqual("outside_weakly_nonlinear_range" in {warning.code for warning in cycle.warnings}, noted)

    def test_bad_inputs(self) -> None:
        good = {"growth_rates_s": (10.0, -50.0), "gamma": GAMMA, "fundamental_frequency_hz": F1}
        for change in ({"growth_rates_s": (10.0,)}, {"growth_rates_s": (10.0, float("nan"))}, {"gamma": 1.0},
                       {"fundamental_frequency_hz": 0.0}, {"frequency_offsets_hz": (0.0,)},
                       {"maximum_steps": 10}, {"growth_rates_s": (1.0,) * 41}):
            with self.subTest(change=change), self.assertRaises(RocketPropulsionError):
                longitudinal_limit_cycle(**{**good, **change})


if __name__ == "__main__":
    unittest.main()
