"""Combustors that were fired and oscillated: what the acoustics say about them, and that the documents say the same."""

from __future__ import annotations

import os
import re
import unittest
from pathlib import Path

from scripts import firing_comparison as firing

ROOT = Path(__file__).resolve().parents[1]


class FiredCombustors(unittest.TestCase):
    """The bounds are what the comparison shows, misses included; they are no accuracy of the model elsewhere."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.rows = firing.comparisons()
        cls.computed = firing.computed_references()
        cls.by_name = {row.quantity: row for row in cls.rows}

    def off(self, quantity: str, model: str) -> float:
        row = self.by_name[quantity]
        return getattr(row, model) / row.mean - 1.0

    def band(self, quantity: str) -> tuple[float, float]:
        row = self.by_name[quantity]
        return row.band[0] / row.mean - 1.0, row.band[1] / row.mean - 1.0

    def test_hydrogen_first_tangential_mode(self) -> None:
        for point in ("LP1", "LP4", "77.6 bar"):
            with self.subTest(point=point):
                low, high = self.band(f"1T at {point}")
                self.assertTrue(-0.05 < low < 0.0 < self.off(f"1T at {point}", "layered") < high < 0.09)
                self.assertGreater(self.off(f"1T at {point}", "uniform"), 0.12)
                self.assertLess(abs(self.off(f"1T at {point}", "calibrated")), 0.02)

    def test_hydrogen_frequency_ratios_lie_between_the_two_models(self) -> None:
        """The layers are too strong near the injector: a miss of 2 to 6 % for every flame, larger than of uniform gas."""
        for order in (1, 2, 3):
            name = f"frequency ratio {order + 1}T/{order}T"
            row = self.by_name[name]
            with self.subTest(ratio=name):
                self.assertLess(row.band[1], 0.98 * row.mean)
                self.assertLess(row.mean, row.uniform)
                self.assertGreater(self.band(name)[0], -0.06)
                self.assertLess(abs(self.off(name, "calibrated")), 0.02)

    def test_hydrogen_decay_rate(self) -> None:
        """Two measured values contradict each other; the model can agree with one of them only."""
        near, itself = self.by_name["growth rate of 1T near LP1"], self.by_name["growth rate of 1T at LP1, not isolated"]
        self.assertGreater(near.uniform, 0.55 * near.mean)
        for model in (near.layered, near.calibrated):
            self.assertGreater(model, near.mean)
            self.assertLess(model, 0.8 * near.mean)
        self.assertLess(near.band[0], near.mean)
        self.assertGreater(near.band[1], near.mean)
        self.assertEqual(near.band, itself.band)
        self.assertGreater(itself.band[1] / itself.mean, 6.0)

    def test_methane_first_tangential_mode(self) -> None:
        for test in ("A", "C"):
            with self.subTest(test=test):
                self.assertGreater(self.off(f"1T in test {test}", "uniform"), 0.8)
                low, high = self.band(f"1T in test {test}")
                self.assertTrue(0.0 < low < 0.01 and 0.25 < high < 0.30)
                self.assertLess(self.off(f"1T in test {test}", "layered"), 0.12)
        self.assertLess(abs(self.off("1T in test A", "calibrated")), 0.02)

    def test_post_length_decides_the_growth(self) -> None:
        """Strongest growth near 140 mm and weak growth at both ends, as measured; 101.6 mm comes out too low."""
        rows = {row.quantity.split(", ")[1]: row for row in self.rows if row.quantity.startswith("growth rate, ")}
        strongest = max(rows.values(), key=lambda row: row.calibrated)
        self.assertIs(strongest, max(rows.values(), key=lambda row: row.mean))
        self.assertIs(strongest, rows["139.7 mm post"])
        for place in ("190.5 mm post", "95.3 mm post"):
            self.assertLess(rows[place].calibrated, 0.2 * strongest.calibrated)
            self.assertLess(rows[place].mean, 0.2 * strongest.mean)
        self.assertLess(rows["101.6 mm post"].calibrated, min(rows["101.6 mm post"].measured))
        for row in rows.values():
            self.assertLess(abs(row.calibrated - row.mean), 3.0 if row.used else 120.0)
        for row in self.rows:
            if row.quantity.startswith("1L, "):
                self.assertLess(abs(row.calibrated / row.mean - 1.0), 0.005 if row.used else 0.055)

    def test_the_documents_show_these_tables(self) -> None:
        number = re.compile(r"[+-]?\d+(?:\.\d+)?")
        for name, printed in (("docs/ACOUSTIC_STABILITY.md", firing.markdown(self.rows)),
                              ("docs/ACOUSTIC_STABILITY.md", firing.markdown(self.computed, "Published result")),
                              ("README.md", firing.summary(self.rows))):
            lines = printed.splitlines()
            shown = (ROOT / name).read_text("utf-8").splitlines()
            start = shown.index(lines[0])
            for new, old in zip(lines, shown[start:start + len(lines)], strict=True):
                with self.subTest(document=name, line=new):
                    self.assertEqual(number.sub("#", new), number.sub("#", old))
                    for one, two in zip(number.findall(new), number.findall(old), strict=True):
                        # one unit of the last digit, for rounding on another machine
                        self.assertAlmostEqual(float(one), float(two), delta=1.01 * 10.0 ** -len(one.partition(".")[2]))

    @unittest.skipUnless(os.environ.get("RPL_SLOW_TESTS") == "1", "slow (~20 s): set RPL_SLOW_TESTS=1")
    def test_the_calibrations_can_be_repeated(self) -> None:
        for calibrate, kept in ((firing.calibrate_bkd, firing.BKD_CALIBRATION),
                                (firing.calibrate_methane, firing.METHANE_CALIBRATION),
                                (firing.calibrate_cvrc, firing.CVRC_CALIBRATION)):
            result = calibrate()
            self.assertEqual(result.keys(), kept.keys())
            for name, value in result.items():
                with self.subTest(name=name):
                    self.assertAlmostEqual(value / kept[name], 1.0, delta=2e-3)


if __name__ == "__main__":
    unittest.main()
