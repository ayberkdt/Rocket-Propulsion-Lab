"""``examples/injector_to_stability.py`` runs and shows what it claims, for its resonant post length."""

from __future__ import annotations

import contextlib
import io
import re
import runpy
import tempfile
import unittest
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "injector_to_stability.py"


class InjectorToStabilityExample(unittest.TestCase):
    def test_resonant_post(self) -> None:
        source = EXAMPLE.read_text(encoding="utf-8")
        lengths = "(0.070, 0.090, 0.118, 0.140)"
        self.assertIn(lengths, source)
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(output):
            shortened = Path(folder) / EXAMPLE.name
            shortened.write_text(source.replace(lengths, "(0.118,)"), encoding="utf-8")
            runpy.run_path(str(shortened), run_name="__main__")
        text = output.getvalue()
        self.assertIn("inlet hole: 3.77 mm, attached", text)
        row = re.search(r"118 mm +(\d+) Hz +(\d+) Hz +([+-]\d+) 1/s +(\d+) Hz +([+-]\d+) 1/s", text)
        self.assertIsNotNone(row, text)
        resonance, plain_hz, plain, _, quiet = (int(value) for value in row.groups())
        self.assertLess(abs(plain_hz - resonance), 60)  # the chamber sings at the frequency of the post
        self.assertGreater(plain, 300)
        self.assertLess(quiet, 0)
        guide = (EXAMPLE.parents[1] / "docs" / "INJECTOR_ELEMENTS.md").read_text(encoding="utf-8").splitlines()
        self.assertEqual([], [line for line in text.splitlines() if line not in guide])


if __name__ == "__main__":
    unittest.main()
