"""The stated error of a flame table against measured flames (``scripts/measured_flame_tables.py``)."""

from __future__ import annotations

import json
import math
import random
import unittest

from scripts import measured_flame_tables as study


class Procedure(unittest.TestCase):
    def test_halves_share_no_point_and_keep_neighbours_apart(self) -> None:
        points = [(float(index), 0.0) for index in range(9)]
        one, other = study.halves(points, random.Random(1))
        self.assertEqual(sorted([*one, *other]), points[:8])
        self.assertTrue(all({a[0], b[0]} == {2.0 * index, 2.0 * index + 1.0} for index, (a, b) in enumerate(zip(one, other, strict=True))))

    def test_a_cubic_is_interpolated_exactly(self) -> None:
        points = [(place, place**3 - 2.0 * place) for place in (0.0, 1.0, 2.5, 3.0, 4.5, 6.0)]
        for place in (0.2, 2.6, 5.9):
            self.assertAlmostEqual(study.between(points, place), place**3 - 2.0 * place, places=9)

    def test_an_invented_flame_agrees_with_itself_and_a_strict_library_refuses_all_halves(self) -> None:
        chance = random.Random(5)
        gains = [(3.0 + 11.4 * index, 0.9 * math.exp(-((3.0 + 11.4 * index) / 250.0) ** 2) + chance.gauss(0.0, 0.02)) for index in range(32)]
        phases = [(1.0 + 12.6 * index, -2.0 * math.pi * (1.0 + 12.6 * index) * 0.004 + chance.gauss(0.0, 0.02)) for index in range(32)]
        self.assertGreater(study.compare(gains, phases, "test", accepted_error=1.0)["below_two"], 0.9)
        self.assertEqual(study.compare(gains, phases, "test", accepted_error=1e-6), {"halves": 100, "refused": 100, "values": 0})


class Stored(unittest.TestCase):
    def test_the_stored_outcome_comes_from_this_code_and_these_data(self) -> None:
        stored, found = json.loads(study.RESULT.read_text("utf-8")), study.study()
        for part, again in ((stored["tables"], found["tables"]), (stored["added_after_the_result"]["tables"], found["added_after_the_result"]["tables"])):
            self.assertEqual({name: item for name, item in part.items() if name.startswith("flame B")}, again)
        self.assertEqual((stored["verdict"], found["verdict"]), ("holds", "holds"))


if __name__ == "__main__":
    unittest.main()
