"""Study R-3: the engines, one of them with tubes, and the rule that decides."""

from __future__ import annotations

import unittest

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


if __name__ == "__main__":
    unittest.main()
