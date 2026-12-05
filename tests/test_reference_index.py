"""Route reference labels resolve to docs/REFERENCES.md entries (web/references.json).

The workbench's "Model & sources" panel shows the full citation and link for each label the
API returns. Labels that match no entry are listed explicitly below: the list may only shrink.
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "src" / "rocket_propulsion" / "web" / "references.json"

# Labels with no docs/REFERENCES.md entry yet (generic method names, compound labels, records
# not yet added). Add an entry or a matching key to remove one; never add to this list.
KNOWN_UNRESOLVED = {
    "Darcy-Weisbach pressure loss",
    "Leachman 2009; Stewart 1991; Span 2000; Setzmann-Wagner 1991; NIST IR 8474",
    "NASA CEA 3.3.4 (cea Python package)",
    "NASA Glenn isentropic flow equations",
    "NASA Glenn normal shock equations",
    "NASA NTRS 20070036728",
    "NASA method-of-characteristics nozzle design literature",
    "NASA propulsion screening references listed in docs/REFERENCES.md",
    "NASA thermally perfect gas formulation, NTRS 19950005582",
    "NIST-SEMATECH-7.4.4",
    "OREKIT-13.1.5-PROPULSION-MODEL",
    "https://doi.org/10.1299/transjsme.18-00216",
    "quasi-one-dimensional normal-shock nozzle relations",
    "theta-beta-M relation",
}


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

    def test_unresolved_labels_only_shrink(self) -> None:
        unresolved = set(json.loads(INDEX.read_text(encoding="utf-8"))["unresolved"])
        self.assertLessEqual(
            unresolved, KNOWN_UNRESOLVED, f"new unresolved: {sorted(unresolved - KNOWN_UNRESOLVED)}"
        )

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
