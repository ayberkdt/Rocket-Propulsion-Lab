"""The count of function calls is repeatable, and the stored benchmark files are complete."""

from __future__ import annotations

import json
import unittest

from benchmarks import bounded, overview, timing, work
from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.errors import FeatureUnavailableError


class Counts(unittest.TestCase):
    CASE = "chamber modes, uniform gas"

    def test_a_count_does_not_depend_on_what_ran_before(self):
        first = work.count(work.CASES[self.CASE])
        work.CASES["equilibrium of three mixtures"]()
        self.assertEqual(work.count(work.CASES[self.CASE]), first)

    def test_more_work_is_refused_and_less_is_reported(self):
        stored = json.loads(work.STORED.read_text("utf-8"))["cases"][self.CASE]["calls"]
        for factor, place in ((1.10, 0), (0.80, 1)):
            found = work.compare({self.CASE: {"calls": int(stored * factor)}})
            self.assertEqual(len(found[place]), 1)
            self.assertEqual(len(found[1 - place]), 0)

    def test_every_case_is_stored(self):
        for file in (work.STORED, timing.STORED):
            self.assertEqual(list(json.loads(file.read_text("utf-8"))["cases"]), list(work.CASES), file.name)


class Bounded(unittest.TestCase):
    def test_the_stored_comparison_found_no_difference(self):
        found = json.loads(bounded.STORED.read_text("utf-8"))
        self.assertGreaterEqual(found["states"], 1_000_000)
        self.assertEqual(found["equal_records"], found["states"])

    def test_the_comparison_notices_a_difference(self):
        self.assertEqual(bounded.compare(72)["equal_records"], 72)


class RepeatedCalls(unittest.TestCase):
    """The same request gives the same bits, whatever was calculated in between."""

    def test_the_cooling_march(self):
        def answer(**inputs):
            found = dispatch_calculation("/api/v1/regen-chamber", inputs)
            return {key: value for key, value in found.items() if key != "meta"}

        first = answer()
        other = answer(coolant_inlet_pressure_pa=1.8e7, coolant_inlet_temperature_k=140.0)
        self.assertNotEqual(first["stations"], other["stations"])
        self.assertEqual(answer(), first)
        work.clear_caches()
        self.assertEqual(answer(), first)

    def test_two_processes_give_the_bits_of_one(self):
        ratios = [3.0, 3.4, 3.8]
        self.assertEqual(overview.in_parallel(ratios, 2), [overview.one_mixture(ratio) for ratio in ratios])


class Overview(unittest.TestCase):
    def test_the_stored_overview_is_complete(self):
        found = json.loads(overview.STORED.read_text("utf-8"))
        self.assertTrue(found["many"]["same_bits"])
        self.assertLess(found["many"].get("largest_difference_to_cea", 0.0), 1e-4)
        self.assertEqual(set(found["start"]), {"empty process", *overview._START})

    def test_the_library_has_every_stored_cache(self):
        try:
            known = {item["cache"] for item in overview.caches()}
        except FeatureUnavailableError as error:
            self.skipTest(str(error))
        stored = json.loads(overview.STORED.read_text("utf-8"))["caches"]["listed"]
        self.assertEqual({item["cache"] for item in stored} - known, set())

    def test_a_finer_grid_is_closer(self):
        rows = json.loads(overview.STORED.read_text("utf-8"))["levels"]
        for name, *_ in overview.LEVELS:
            errors = [row["relative_error"] for row in rows if row["result"] == name]
            self.assertEqual(errors, sorted(errors, reverse=True), name)


if __name__ == "__main__":
    unittest.main()
