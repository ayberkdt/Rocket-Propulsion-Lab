"""The list of sources (docs/references.json), its page and the citations of the workbench."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "src" / "rocket_propulsion" / "web" / "references.json"
SOURCE = ROOT / "docs" / "references.json"

class ReferenceIndexTests(unittest.TestCase):
    def test_index_is_up_to_date(self) -> None:
        run = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "build_reference_index.py"), "--check"],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_every_source_states_what_was_read(self) -> None:
        data = json.loads(SOURCE.read_text(encoding="utf-8"))
        entries = [entry for section in data["sections"] for entry in section["references"]]
        self.assertEqual(len({entry["key"] for entry in entries}), len(entries))
        for entry in entries:
            with self.subTest(entry["key"]):
                self.assertRegex(entry["key"], r"^[A-Z0-9][A-Za-z0-9.()/_-]*$")
                self.assertIn(entry["reading"]["status"], data["reading"])
                self.assertTrue(entry["reading"]["basis"])

    def test_sources_without_a_reading_note_only_shrink(self) -> None:
        data = json.loads(SOURCE.read_text(encoding="utf-8"))
        open_notes = sum(entry["reading"]["status"] == "not_recorded"
                         for section in data["sections"] for entry in section["references"])
        self.assertLessEqual(open_notes, 147)

    def test_resolved_entries_carry_a_citation(self) -> None:
        references = json.loads(INDEX.read_text(encoding="utf-8"))["references"]
        self.assertGreaterEqual(len(references), 60)
        for label, entry in references.items():
            with self.subTest(label=label):
                self.assertGreater(len(entry["text"]), 10)
                if entry["url"]:
                    self.assertRegex(entry["url"], r"^https?://")


if __name__ == "__main__":
    unittest.main()
