"""Fits inside the declared comparisons: what counts as identified, and what the reports say about fits."""

from __future__ import annotations

import unittest
from collections import defaultdict
from math import exp, hypot

from validation.fitting import LARGEST_CONDITION, fit, least_squares
from validation.tables import result

RANGES = {"rate": (0.1, 10.0), "size": (0.1, 100.0)}
SCALES = {"rate": 2.0, "size": 10.0}


def decay(times, rate, size):
    """Residuals of ``size * exp(-rate * t)`` against exact data, in units of one hundredth."""
    data = [size * exp(-rate * t) for t in times]
    return lambda x: [100.0 * (10.0 * x[1] * exp(-2.0 * x[0] * t) - value) for t, value in zip(times, data, strict=True)]


def slopes(times):
    return lambda x: [[100.0 * -2.0 * t * 10.0 * x[1] * exp(-2.0 * x[0] * t), 100.0 * 10.0 * exp(-2.0 * x[0] * t)] for t in times]


class Fits(unittest.TestCase):
    def test_exact_data_give_back_the_parameters(self) -> None:
        times = (0.1, 0.4, 0.9)
        for given in (None, slopes(times)):
            with self.subTest(slopes=given is not None):
                found = fit(decay(times, 1.3, 7.0), SCALES, (1.0, 1.0), RANGES, given)
                self.assertIsNone(found.problem)
                self.assertAlmostEqual(found.parameters["rate"], 1.3, delta=1e-6)
                self.assertAlmostEqual(found.parameters["size"], 7.0, delta=1e-6)
                self.assertLess(found.misfit, 1e-4)
                self.assertTrue(found.record()["identified"])

    def test_differences_and_given_slopes_agree(self) -> None:
        times = (0.1, 0.4, 0.9)
        one = fit(decay(times, 1.3, 7.0), SCALES, (1.0, 1.0), RANGES)
        two = fit(decay(times, 1.3, 7.0), SCALES, (1.0, 1.0), RANGES, slopes(times))
        for a, b in zip(one.singular_values, two.singular_values, strict=True):
            self.assertAlmostEqual(a / b, 1.0, delta=1e-5)

    def test_the_stated_error_is_the_one_of_the_normal_equations(self) -> None:
        """Two residuals, one parameter: the error of its logarithm is one over the length of the slopes."""
        found = fit(lambda x: [3.0 * (x[0] - 1.0), 4.0 * (x[0] - 1.0)], {"rate": 2.0}, (1.4,), RANGES)
        self.assertAlmostEqual(found.one_unit["rate"], 1.0 / hypot(3.0, 4.0), delta=1e-9)
        self.assertAlmostEqual(found.condition, 1.0, delta=1e-12)

    def test_data_that_cannot_tell_two_parameters_apart(self) -> None:
        """Two times that nearly coincide leave the condition number above the limit."""
        found = fit(decay((0.5, 0.505), 1.3, 7.0), SCALES, (0.65, 0.7), RANGES, slopes((0.5, 0.505)))
        self.assertGreater(found.condition, LARGEST_CONDITION)
        self.assertIn("condition number", found.problem)
        self.assertFalse(found.record()["identified"])

    def test_a_parameter_at_the_edge_of_its_range(self) -> None:
        found = fit(decay((0.1, 0.4, 0.9), 1.3, 7.0), SCALES, (1.0, 1.0), {**RANGES, "rate": (1.295, 10.0)})
        self.assertEqual(found.problem, "rate is at the edge of its range")

    def test_a_start_at_the_solution(self) -> None:
        self.assertEqual(least_squares(lambda x: [x[0] - 1.0], (1.0,)), [1.0])


class FitsOfTheCombustors(unittest.TestCase):
    """What the reports and the guide say, from the stored results."""

    def test_flames_of_the_bkd(self) -> None:
        stored = result("bkd")
        lengths = {split: found["parameters"]["flame_length_over_chamber_length"]
                   for split, found in stored["extra"]["calibrations"].items()}
        self.assertTrue(all(0.5 < lengths[f"flame from {point}"] < 0.66 for point in ("LP1", "LP4", "77.6 bar")))
        self.assertTrue(all(0.70 < lengths[f"flame from test {point}"] < 0.73 for point in "AC"))
        for row in stored["rows"]:
            if not row["split"].startswith("flame from") or row["outcome"] == "fitted":
                continue
            if row["quantity"] == "frequency of 1T":
                limit = 0.005 if row["condition"]["group"] == "natural gas" else 0.034
                self.assertLess(abs(row["relative_difference"]), limit, row)
            elif row["quantity"] == "frequency ratio":
                self.assertTrue(-0.06 < row["relative_difference"] < -0.02, row)

    def test_two_parameters_of_the_bkd_repair_the_ratios(self) -> None:
        stored = result("bkd")
        found = stored["extra"]["calibrations"]["flame and sound speed from LP1"]
        self.assertAlmostEqual(found["parameters"]["flame_length_over_chamber_length"], 0.134, delta=0.003)
        self.assertAlmostEqual(found["parameters"]["sound_speed_factor"], 0.877, delta=0.002)
        self.assertAlmostEqual(found["relative_error_for_unit_residuals"]["flame_length_over_chamber_length"], 0.27, delta=0.01)
        for row in stored["rows"]:
            if row["split"] == "flame and sound speed from LP1" and row["quantity"] == "frequency ratio":
                self.assertLess(abs(row["relative_difference"]), 0.0155)

    def test_parameters_of_the_cvrc(self) -> None:
        found = result("cvrc")["extra"]["calibrations"]
        self.assertEqual([split for split, item in found.items() if not item["identified"]], ["fitted to 95.3, 101.6 mm"])
        kept = [item["parameters"] for item in found.values() if item["identified"]]
        self.assertEqual(len(kept), 10)
        for name, low, high in (("interaction_index", 2.05, 2.35), ("lag_s", 0.25e-3, 0.285e-3), ("temperature_k", 2035.0, 2225.0)):
            self.assertTrue(all(low < item[name] < high for item in kept), name)

    def test_no_fit_of_the_cvrc_gives_both_short_posts(self) -> None:
        rates = defaultdict(dict)
        for row in result("cvrc")["rows"]:
            if row["quantity"] == "growth rate of 1L":
                rates[row["split"]].setdefault(row["condition"]["group"], []).append(row)
        for split, places in rates.items():
            misses = [abs(places[place][0]["computed"] - sum(row["measured"] for row in places[place]) / len(places[place]))
                      for place in ("95.3 mm", "101.6 mm")]
            self.assertGreater(max(misses), 40.0, split)

    def test_growth_where_none_was_seen(self) -> None:
        found = [item["growth_rate_where_none_was_seen_1_s"] for item in result("cvrc")["extra"]["calibrations"].values()
                 if item["identified"]]
        self.assertTrue(-15.0 < min(found) < 0.0 < max(found) < 40.0)


if __name__ == "__main__":
    unittest.main()
