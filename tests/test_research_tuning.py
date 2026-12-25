"""Study R-3: the engines, one of them with tubes, and the rule that decides."""

from __future__ import annotations

import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from typing import ClassVar

from research import repeated
from research.r3_absorber_tuning import study
from research.r3_absorber_tuning.engines import Engine, engines, first_tangential, needed_index


class OneEngine(unittest.TestCase):
    def test_the_usual_rule_comes_out_with_uniform_gas_only(self) -> None:
        engine = Engine(engines(1, 1)[0])
        factor = {}
        for assumption in ("locked", "uniform"):
            chamber = engine.chamber(assumption, 1.0)
            mode = first_tangential(chamber)
            bare = needed_index(chamber, mode)
            factor[assumption] = [needed_index(engine.with_tubes(chamber, tuning * mode), mode) / bare for tuning in (1.0, 1.14)]
        self.assertGreater(factor["uniform"][0], 1.2 * factor["uniform"][1])
        self.assertGreater(factor["locked"][1], 1.1 * factor["locked"][0])

    def test_free_streams_raise_the_frequency_less_than_removing_them(self) -> None:
        engine = Engine(engines(1, 1)[0])
        locked, free, uniform = (first_tangential(engine.chamber(name, 1.0)) for name in ("locked", "free", "uniform"))
        self.assertLess(locked, free)
        self.assertLess(free, uniform)

    def test_draws_repeat(self) -> None:
        self.assertEqual(engines(3, 5), engines(3, 5))
        self.assertTrue(all(Engine(item).usable for item in engines(3, 5)))


class Rule(unittest.TestCase):
    @staticmethod
    def row(nominal: float, higher: float) -> dict[str, dict[str, float]]:
        return {"factor": {"1.00": nominal, "1.14": higher}}

    def test_both_conditions(self) -> None:
        self.assertTrue(study.holds(self.row(1.1, 1.3)))
        self.assertFalse(study.holds(self.row(1.0, 1.19)))
        self.assertFalse(study.holds(self.row(1.4, 1.3)))

    def test_95_of_100_under_both_assumptions(self) -> None:
        good, bad = self.row(1.0, 1.5), self.row(1.5, 1.4)
        for locked, free, supported in ((95, 95, True), (100, 94, False), (94, 100, False)):
            rows = {name: [good] * count + [bad] * (100 - count) for name, count in (("locked", locked), ("free", free))}
            self.assertEqual(study.decide(rows)["supported"], supported)


class RepeatedPart(unittest.TestCase):
    """``research/repeated.py``: a result goes over to changed code only if a repeated part gives the same numbers."""

    STORED: ClassVar = {"digests": {"src/a.py": "1", "research/study.py": "2"}, "decision": {"supported": True}}

    def test_a_change_of_the_library_is_confirmed_by_the_same_numbers(self) -> None:
        before, after = {"rows": [{"x": 1.0, "held": True}]}, {"rows": [{"x": 1.00005, "held": True}]}
        with redirect_stdout(StringIO()):
            found = repeated.confirmed(self.STORED, {"src/a.py": "9", "research/study.py": "2"}, "one row", before, after)
        self.assertEqual(found["digests"]["src/a.py"], "9")
        self.assertEqual((found["confirmed"]["part"], found["confirmed"]["changed"]), ("one row", ["src/a.py"]))
        self.assertEqual(found["decision"], self.STORED["decision"])

    def test_other_numbers_or_a_change_of_the_study_are_refused(self) -> None:
        library, own = {"src/a.py": "9", "research/study.py": "2"}, {"src/a.py": "1", "research/study.py": "9"}
        for digests, before, after in ((library, [1.0], [1.001]), (library, [True], [False]), (library, [1.0], [1.0, 2.0]),
                                       (library, {"n": 3}, {"n": 4}), (own, [1.0], [1.0])):
            with self.subTest(digests=digests, after=after), self.assertRaises(SystemExit):
                repeated.confirmed(self.STORED, digests, "part", before, after)


class Stored(unittest.TestCase):
    """The result in the repository, and what the report says about it."""

    DATA = json.loads(study.RESULT.read_text("utf-8"))

    def test_it_belongs_to_declaration_and_code(self) -> None:
        self.assertEqual(study.problems(), [])
        self.assertEqual(self.DATA["decision"], {"engines": 100, "meet_both_conditions": {"locked": 93, "free": 97}, "supported": False})
        again = study.summary({name: [row[name] for row in self.DATA["engines"]] for name in study.ASSUMPTIONS})
        for name, stored in self.DATA["summary"].items():
            self.assertEqual(again[name]["higher_tuning_better"], stored["higher_tuning_better"])
            for tuning in ("at_nominal", "at_14_percent"):
                for key, value in stored[tuning].items():
                    self.assertAlmostEqual(again[name][tuning][key], value, places=8)

    def test_the_direction_has_no_exception(self) -> None:
        for found in (self.DATA["summary"], self.DATA["afterwards"]["known_flame"]):
            self.assertEqual([found[name]["higher_tuning_better"] for name in ("locked", "free")], [100, 100])
        self.assertEqual(100 - self.DATA["summary"]["uniform"]["higher_tuning_better"], 84)

    def test_the_frequency_stays_near_its_nominal_value(self) -> None:
        ranges = [row[name]["range"] for row in self.DATA["engines"] for name in ("locked", "free")]
        self.assertLess(max(max(high - 1.0, 1.0 - low) for low, high in ranges), 0.07)

    def test_nine_of_ten_failures_have_dense_methane(self) -> None:
        dense = [row["drawn"]["fuel_temperature_k"] < 250.0 and row["drawn"]["chamber_pressure_pa"] > 5.5e6
                 for name in ("locked", "free") for row in self.DATA["engines"] if not study.holds(row[name])]
        self.assertEqual((sum(dense), len(dense)), (9, 10))

    def test_what_other_tunings_keep_of_the_gain(self) -> None:
        for name, seven, twenty_one in (("locked", 0.49, 0.90), ("free", 0.73, 0.62)):
            median = self.DATA["best_of_eight"][name]["median_factor"]
            for key, share in (("1.07", seven), ("1.21", twenty_one)):
                self.assertAlmostEqual((median[key] - 1.0) / (median["1.14"] - 1.0), share, delta=0.01)

    def test_the_second_program_agrees_as_declared(self) -> None:
        found = self.DATA["second_solver"]
        self.assertEqual((found["limits"], len(found["rows"])), (45, 45))
        self.assertLess(found["largest_growth_over_damping"], 0.05)


if __name__ == "__main__":
    unittest.main()
