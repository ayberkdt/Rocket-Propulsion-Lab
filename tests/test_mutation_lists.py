"""Every stored fault still finds the line that it changes.

The lists run by hand (``scripts/run_numeric_mutations.py``, ``scripts/run_feed_mutations.py``). A fault whose
line was rewritten would stop the run, so a change of the source has to carry its faults along.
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


if __name__ == "__main__":
    unittest.main()
