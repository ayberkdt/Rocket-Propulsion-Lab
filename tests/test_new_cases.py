"""The weekly run with new random cases: when it fails, and that it finds what it looks for."""

from __future__ import annotations

import unittest
from unittest import mock

import pytest
from scipy import stats

from scripts import certified_modes, new_cases
from verification.euler_modes import tables


class Limits(unittest.TestCase):
    def test_more_misses_than_chance_explains(self) -> None:
        for values in (20, 40, 200, 1000):
            least = next(misses for misses in range(values + 1) if new_cases.too_many(misses, values))
            with self.subTest(values=values):
                self.assertLess(stats.binom.sf(least - 1, values, 0.05), 1e-3)
                self.assertGreaterEqual(stats.binom.sf(least - 2, values, 0.05), 1e-3)
        self.assertFalse(new_cases.too_many(0, 40))

    def test_what_is_reported(self) -> None:
        """A stated error that is too small, a list and an index that a proof contradicts, and a mode far from that of the other program."""
        with mock.patch.object(new_cases.grid_error_calibration, "CHECKS", ("flow",)), mock.patch.object(new_cases.grid_error_calibration, "run") as run:
            for held, found in ((0.95, 0), (0.6, 1)):
                run.return_value = {"quantities": {"thrust": {"values": 40, "held_by_stated_error": held}}}
                self.assertEqual(len(new_cases.grids(40, 1, 1)), found)

        lists = [{"number": 0, "outcome": "proven"}, {"number": 1, "outcome": "count_mismatch"}]
        curves = [[{"number": 0, "mode": "1T", "outcome": "proven"}],
                  [{"number": 1, "mode": "1T", "outcome": "smaller_index", "of_a_neighbour": True},
                   {"number": 1, "mode": "2T", "outcome": "smaller_index", "of_a_neighbour": False}]]
        with mock.patch.object(new_cases, "Pool") as pool:
            pool.return_value.__enter__.return_value.map.side_effect = [lists, curves]
            found = new_cases.proofs(2, 1, 1)
            self.assertEqual([line.split(":")[0] for line in found], ["chamber 1", "chamber 1, 2T"])

            solved = [{"number": 3, "count": {"library": 5, "euler": 6}}]
            modes = [{"chamber": 3, "mode": "1T", "limit": (0.5 * tables.FREQUENCY_LIMIT, 4.0 * tables.GROWTH_LIMIT)}]
            for density, reported in ((3.0, 2), (7.0, 0)):  # the programs are known to differ in very dense gas
                pool.return_value.__enter__.return_value.map.side_effect = [solved]
                cases = [mock.Mock(unburned=((0.1, density, 0.4),))] * 4
                with mock.patch.object(new_cases.tables, "limits", return_value=modes), mock.patch.object(new_cases.compare, "cases", return_value=cases):
                    self.assertEqual(len(new_cases.chambers(4, 1, 1)), reported)

    def test_a_chamber_of_another_seed(self) -> None:
        pytest.importorskip("flint", reason="python-flint is not installed")
        self.assertNotEqual(certified_modes.cases(3, seed=5), certified_modes.cases(3))
        self.assertEqual(certified_modes.chamber(0, seed=5)["outcome"], "proven")


if __name__ == "__main__":
    unittest.main()
