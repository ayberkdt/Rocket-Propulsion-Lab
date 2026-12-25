"""``thrust_to_stability.py`` and ``flame_table_to_modes.py`` run and show what they claim."""

from __future__ import annotations

import contextlib
import io
import re
import runpy
import unittest
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def printed(name: str) -> list[str]:
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        runpy.run_path(str(EXAMPLES / name), run_name="__main__")
    return output.getvalue().splitlines()


class StabilityExamples(unittest.TestCase):
    def test_tubes_are_tuned_for_the_worst_flame(self) -> None:
        worst = {line[:24].strip(): float(line.split()[-1]) for line in printed("thrust_to_stability.py")
                 if re.match(r"(no tubes|tubes for \d+ Hz) ", line)}
        self.assertEqual(len(worst), 4)
        self.assertEqual(max(worst, key=worst.__getitem__), "tubes for 3900 Hz")
        self.assertLess(worst["tubes for 3400 Hz"], worst["no tubes"] + 0.02)
        guide = " ".join((EXAMPLES.parent / "docs" / "ACOUSTIC_STABILITY.md").read_text("utf-8").split())
        self.assertIn(f"from {worst['no tubes']:.2f} to {worst['tubes for 3900 Hz']:.2f}", guide)

    def test_a_flame_table_drives_the_transverse_modes(self) -> None:
        lines = printed("flame_table_to_modes.py")
        verdicts = {line.split()[0]: line.split()[-1] for line in lines[2:]}
        self.assertEqual(verdicts, {"1L": "decays", "2L": "decays", "1T": "grows", "1T1L": "grows"})


if __name__ == "__main__":
    unittest.main()
