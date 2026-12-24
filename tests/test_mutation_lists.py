"""Every stored fault still finds the line that it changes.

The lists run by hand (``scripts/run_numeric_mutations.py``, ``scripts/run_feed_mutations.py``,
``scripts/physics_faults.py``). A fault whose line was rewritten would stop the run, so a change of the source has to
carry its faults along.
"""

from __future__ import annotations

import inspect
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class StoredFaults(unittest.TestCase):
    def test_numeric_admission(self):
        texts: dict[str, str] = {}
        for name, file, before, after, _test in json.loads(
                (ROOT / "tests/fixtures/numeric_admission_mutations.json").read_text("utf-8")):
            text = texts.setdefault(file, (ROOT / file).read_text("utf-8"))
            self.assertEqual(text.count(before), 1, f"{name} in {file}")
            self.assertNotEqual(before, after, name)

    def test_feed(self):
        from scripts.mutation_runtime import compile_fault
        from scripts.run_feed_mutations import MUTATIONS

        for name, owner, symbol, before, after, _class, _test in MUTATIONS:
            with self.subTest(name):
                descriptor = inspect.getattr_static(owner, symbol)
                function = descriptor.fget if isinstance(descriptor, property) else getattr(owner, symbol)
                compile_fault(function, before, after, f"<{name}>")

    def test_sound_and_cooling(self):
        """No fault is left without a test that finds it or a reason why it does not matter."""
        from scripts import physics_faults

        document = json.loads(physics_faults.STORED.read_text("utf-8"))
        texts: dict[str, str] = {}
        for fault in document["faults"]:
            text = texts.setdefault(fault["file"], (physics_faults.PACKAGE / fault["file"]).read_text("utf-8"))
            with self.subTest(fault["file"], function=fault["function"], after=fault["after"].strip()):
                self.assertEqual(text.count(fault["before"]), 1, "draw it again")
                if not fault.get("reason"):
                    name, _, test = fault["found_by"].partition("::")
                    self.assertIn(f"def {test.rpartition('::')[2]}(" if test else "", (ROOT / "tests" / f"{name}.py").read_text("utf-8"))

    def test_every_fault_of_the_correlations(self):
        from scripts import physics_faults

        stored = json.loads(physics_faults.STORED.read_text("utf-8"))["formulas"]
        text = (physics_faults.PACKAGE / stored["file"]).read_text("utf-8")
        self.assertEqual(len(physics_faults._places(text)), stored["faults"], "run python -m scripts.physics_faults formulas --write")
        self.assertEqual(stored["found"] + len(stored["not_found"]), stored["faults"])
        for item in stored["not_found"]:
            self.assertTrue(item["reason"], item)
            self.assertIn(item["function"], text)


if __name__ == "__main__":
    unittest.main()
