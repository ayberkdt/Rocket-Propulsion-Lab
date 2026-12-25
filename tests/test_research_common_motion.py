"""Study R-2: limits of the closure with a slip between the streams, and the numbers of its note."""

from __future__ import annotations

import json
import math
import unittest
from dataclasses import replace

from research.r2_common_motion import slip
from validation.bkd import comparison as bkd


class Limits(unittest.TestCase):
    def test_locked_streams_are_the_model_of_the_library(self) -> None:
        for flame in (0.3, 0.7):
            with self.subTest(flame=flame):
                found = slip.describe("LP1", flame, 0.0, 2)
                same = bkd.modes(slip.data(), "LP1", orders=2, gas_profile="layered", combustion_length_m=flame * 0.2)
                for order in (1, 2):
                    self.assertAlmostEqual(found["frequency_hz"][order - 1] / same[f"{order}T"]["frequency_hz"], 1.0, delta=0.012)
                self.assertEqual([abs(value) for value in found["damping_by_slip_1_s"]], [0.0, 0.0])

    def test_free_streams_lose_nothing_and_stay_above_the_locked_ones(self) -> None:
        item = slip.streams("LP1")
        locked, slow, free = (slip.mode(item, 0.5, tau, 1) for tau in (0.0, 1e-3, 1e3))
        self.assertGreater(free.imag, 1.05 * locked.imag)
        self.assertLess(abs(free.real), 1e-6 * free.imag)
        self.assertLess(slow.real, 100.0 * free.real)

    def test_every_time_constant_damps(self) -> None:
        item = slip.streams("LP1")
        for tau in (1e-6, 1e-5, 1e-4):
            for order in (1, 3):
                self.assertLess(slip.mode(item, 0.5, tau, order).real, 0.0)

    def test_equal_streams_do_not_slip(self) -> None:
        one = replace(slip.streams("LP1"), cold_density=5.0, hot_density=5.0, cold_speed=1500.0, hot_speed=1500.0)
        for tau in (0.0, 1e-5):
            s = slip.mode(one, 0.5, tau, 1)
            self.assertAlmostEqual(s.imag / (slip.EIGENVALUES[0] / one.radius * 1500.0), 1.0, places=8)
            self.assertAlmostEqual(s.real / s.imag, 0.0, places=10)


class Note(unittest.TestCase):
    def test_the_numbers_of_the_note(self) -> None:
        stored = json.loads(slip.RESULT.read_text("utf-8"))
        flame, tau = stored["fitted"]["flame_over_chamber"], stored["fitted"]["tau_s"]
        self.assertEqual((round(flame, 2), round(1e6 * tau, 1)), (0.73, 12.8))
        again = slip.describe("LP1", flame, tau, 1)
        self.assertAlmostEqual(again["frequency_hz"][0] / 10800.0, 1.0, delta=1e-4)
        self.assertAlmostEqual(again["damping_by_slip_1_s"][0] / stored["relaxing"]["damping_by_slip_1_s"][0], 1.0, delta=1e-3)
        self.assertEqual(stored["pairs_that_meet_the_frequencies"], 26)
        # The rule of the note: even the least damping exceeds the measured one.
        self.assertGreater(-stored["least_damping_by_slip_1_s"], 1.8 * max(-value for value in stored["measured"]["damping_near_LP1_1_s"]))
        self.assertTrue(math.isclose(sum(stored["measured"]["ratios"]), 1.618 + 1.362 + 1.249))


if __name__ == "__main__":
    unittest.main()
