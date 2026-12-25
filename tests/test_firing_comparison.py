"""Uniform and layered gas against the combustor BKD: what the stored rows show, and that the guide shows them.

``tests/test_evidence.py`` calculates the stored rows again.
"""

from __future__ import annotations

import unittest
from pathlib import Path

from scripts import evidence
from scripts import firing_comparison as firing

ROOT = Path(__file__).resolve().parents[1]


class FiredCombustors(unittest.TestCase):
    """The bounds are what the comparison shows, misses included; they are no accuracy of the model elsewhere."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.rows, cls.computed = evidence._rows("firings"), evidence._rows("computations")
        cls.by_name = {row.quantity: row for row in cls.rows}

    def off(self, quantity: str) -> float:
        row = self.by_name[quantity]
        return row.uniform / row.mean - 1.0

    def band(self, quantity: str) -> tuple[float, float]:
        row = self.by_name[quantity]
        return row.band[0] / row.mean - 1.0, row.band[1] / row.mean - 1.0

    def test_hydrogen_first_tangential_mode(self) -> None:
        for point in ("LP1", "LP4", "77.6 bar"):
            with self.subTest(point=point):
                low, high = self.band(f"1T at {point}")
                self.assertTrue(-0.05 < low < 0.0 < high < 0.09)
                self.assertGreater(self.off(f"1T at {point}"), 0.12)

    def test_hydrogen_frequency_ratios_lie_between_the_two_models(self) -> None:
        """The layers are too strong near the injector: a miss of 2 to 6 % for every flame, larger than of uniform gas."""
        for order in (1, 2, 3):
            name = f"frequency ratio {order + 1}T/{order}T"
            row = self.by_name[name]
            with self.subTest(ratio=name):
                self.assertLess(row.band[1], 0.98 * row.mean)
                self.assertLess(row.mean, row.uniform)
                self.assertGreater(self.band(name)[0], -0.06)

    def test_hydrogen_decay_rate(self) -> None:
        """Two measured values contradict each other; the model can agree with one of them only."""
        near, itself = self.by_name["growth rate of 1T near LP1"], self.by_name["growth rate of 1T at LP1, not isolated"]
        self.assertGreater(near.uniform, 0.55 * near.mean)
        self.assertLess(near.band[0], near.mean)
        self.assertGreater(near.band[1], near.mean)
        self.assertEqual(near.band, itself.band)
        self.assertGreater(itself.band[1] / itself.mean, 6.0)

    def test_natural_gas_first_tangential_mode(self) -> None:
        for test in ("A", "C"):
            with self.subTest(test=test):
                self.assertGreater(self.off(f"1T in test {test}"), 0.8)
                low, high = self.band(f"1T in test {test}")
                self.assertTrue(0.0 < low < 0.01 and 0.25 < high < 0.30)

    def test_the_document_shows_these_tables(self) -> None:
        shown = (ROOT / "docs" / "ACOUSTIC_STABILITY.md").read_text("utf-8").splitlines()
        for printed in (firing.markdown(self.rows), firing.markdown(self.computed, "Published result")):
            lines = printed.splitlines()
            start = shown.index(lines[0])
            for new, old in zip(lines, shown[start:start + len(lines)], strict=True):
                with self.subTest(line=new):
                    self.assertEqual(new, old)


if __name__ == "__main__":
    unittest.main()
