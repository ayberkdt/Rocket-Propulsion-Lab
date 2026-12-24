"""Pilot for R-5: reading examples, comparing printed numbers, and sorting outcomes."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from research.r5_ageing import pilot
from research.r5_ageing.run_examples import examples


class Comparison(unittest.TestCase):
    def test_outcomes(self) -> None:
        for want, got, outcome in (
            ("1.25\n", "1.25\n", "same text"),
            ("array([1.0,  2.5])\n", "array([1.0, 2.5])", "same text"),
            ("1.25", "np.float64(1.2504)", "same numbers"),
            ("1.25", "1.262", "other numbers"),
            ("3.1e-5", "3.14e-05", "same numbers"),
            ("3.1e-5", "3.3e-05", "other numbers"),
            ("(1.5, 2.5)", "1.5", "other shape"),
            ("1.234...", "1.2345678", "same numbers"),
            ("[0.5 ... 9.5]", "[0.5 1.5 2.5 9.5]", "same numbers"),
            ("[0.5 ... 9.5]", "[0.5 1.5 2.5 9.9]", "other numbers"),
        ):
            with self.subTest(want=want, got=got):
                self.assertEqual(pilot.compare(want, got), outcome)

    def test_numbers_and_their_last_digit(self) -> None:
        self.assertEqual(pilot.numbers("x1 = -2.50 m, 3e-3"), [(-2.5, 0.01), (0.003, 0.001)])


class Files(unittest.TestCase):
    TEXT = """# A page

```python
>>> x = 2.0
>>> x * 1.25
2.5
>>> 1.0 / 3
0.36
```

Later:

>>> missing.value
1.5
>>> open("https-is-not-a-file")
0.5
>>> x  # doctest: +SKIP
9.9
"""

    def test_a_fence_ends_a_result(self) -> None:
        found = examples(self.TEXT)
        self.assertEqual([item.want for item in found[:3]], ["", "2.5\n", "0.36\n"])

    def test_a_page_is_run_and_judged(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "page.md"
            path.write_text(self.TEXT, "utf-8")
            done = subprocess.run([sys.executable, "-I", str(pilot.HERE / "run_examples.py"), str(path)], capture_output=True, text=True, check=True)
        found = pilot.judge(json.loads(done.stdout))
        self.assertEqual([item["outcome"] for item in found], ["same text", "other numbers", "error", "error", "skipped by the authors"])
        self.assertEqual([item.get("kind") for item in found[2:4]], ["NameError", "FileNotFoundError"])

    def test_what_follows_a_missing_network_is_not_decided(self) -> None:
        rows = [{"line": 1, "want": "", "got": "", "error": ["URLError", "<urlopen error>", ""]},
                {"line": 2, "want": "1.5", "got": "", "error": ["NameError", "name 'data' is not defined", ""]},
                {"line": 3, "want": "2.5", "got": "2.5", "error": None}]
        self.assertEqual([item["outcome"] for item in pilot.judge(rows)], ["not decidable here", "same text"])

    def test_an_address_in_a_failing_example_counts_as_the_network(self) -> None:
        rows = [{"line": 1, "source": "f = open_url('https://example.org/x')", "want": "", "got": "", "error": ["ClientError", "", ""]},
                {"line": 2, "source": "f.size", "want": "1.5", "got": "", "error": ["NameError", "name 'f' is not defined", ""]}]
        self.assertEqual([item["outcome"] for item in pilot.judge(rows)], ["not decidable here"])

    def test_the_first_failure_of_a_file_is_kept(self) -> None:
        rows = [{"line": 3, "source": "data = load('x.dat')", "want": "", "got": "", "error": ["FileNotFoundError", "x.dat", ""]},
                {"line": 4, "source": "data.mean()", "want": "1.5", "got": "", "error": ["NameError", "name 'data' is not defined", ""]}]
        self.assertEqual(pilot.judge(rows)[0]["first_failure_of_the_file"]["kind"], "FileNotFoundError")

    def test_share_counts_what_can_be_decided(self) -> None:
        found = pilot.share([["same text", "error", "not decidable here"], ["same numbers"] * 2, ["skipped by the authors"]])
        self.assertEqual((found["packages"], found["claims"], found["held"]), (2, 4, 3))
        self.assertLessEqual(found["low"], found["share"])
        self.assertGreaterEqual(found["high"], found["share"])


if __name__ == "__main__":
    unittest.main()
