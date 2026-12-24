"""The count of function calls is repeatable, and the stored benchmark files are complete."""

from __future__ import annotations

import json
import unittest

from benchmarks import bounded, timing, work
from rocket_propulsion.api.routes import dispatch_calculation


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


if __name__ == "__main__":
    unittest.main()
