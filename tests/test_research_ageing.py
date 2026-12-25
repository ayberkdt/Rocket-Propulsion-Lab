"""Pilot for R-5: reading examples, comparing printed numbers, and sorting outcomes."""

from __future__ import annotations

import doctest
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
        ((first, first_digit), (second, second_digit)) = pilot.numbers("x1 = -2.50 m, 3e-3")
        self.assertEqual((first, second), (-2.5, 0.003))
        self.assertAlmostEqual(first_digit, 0.01, places=15)
        self.assertAlmostEqual(second_digit, 0.001, places=15)

    def test_a_version_is_no_number(self) -> None:
        self.assertIsNone(pilot.DECIMAL.search("'0.9.8'"))
        ((number, digit),) = pilot.numbers("0.9.8 and 6.5")
        self.assertEqual(number, 6.5)
        self.assertAlmostEqual(digit, 0.1, places=15)
        for text in ("2.5", "[0.5, 1.5]", "x + 0.25", "1.5e-3", ".5", "3.0. 4.0", "np.float64(2.5)"):
            with self.subTest(text=text):
                self.assertIsNotNone(pilot.DECIMAL.search(text))


class Marks(unittest.TestCase):
    """What authors write for their own test tools."""

    def test_unknown_options_are_read(self) -> None:
        found = examples(">>> 1.0 / 3  # doctest: +FLOAT_CMP\n0.33333\n")
        self.assertEqual([item.want for item in found], ["0.33333\n"])

    def test_blocks_that_the_authors_do_not_test(self) -> None:
        text = """
.. doctest-skip::

    >>> slow()
    1.5

>>> 1.0 + 1.5
2.5

.. doctest-remote-data::

  >>> fetch()
  3.5
"""
        self.assertEqual([item.options.get(doctest.SKIP, False) for item in examples(text)], [True, False, True])
        self.assertTrue(all(item.options.get(doctest.SKIP) for item in examples(".. doctest-skip-all\n\n>>> 1.5\n1.5\n")))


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


class Stored(unittest.TestCase):
    """The result in the repository and what the report says about it."""

    DATA = json.loads(pilot.RESULT.read_text("utf-8"))

    def claims(self, *packages: str) -> list[dict]:
        return [claim for item in self.DATA["packages"] if item["package"] in packages for claim in item["ages"]["today"]["claims"]]

    def test_the_summary_adds_up_the_claims(self) -> None:
        self.assertEqual(pilot.summary(self.DATA["packages"], self.DATA["then"]), self.DATA["summary"])
        self.assertEqual(len(self.DATA["packages"]), pilot.PACKAGES)

    def test_old_numbers_in_thermo(self) -> None:
        rows = self.claims("thermo")
        largest = [max(abs(got - want) / abs(want) for (want, _), (got, _) in zip(pilot.numbers(row["want"]), pilot.numbers(row["got"]), strict=True))
                   for row in rows if row["outcome"] == "other numbers"]
        self.assertEqual((len(largest), len(rows)), (15, 21))
        self.assertLess(min(largest), 2e-4)
        self.assertAlmostEqual(max(largest), 0.14, delta=0.005)

    def test_seven_of_twelve_are_only_printed_with_fewer_digits(self) -> None:
        """Texts of more than 160 characters are stored in part; for them nothing is said."""
        rows = [row for row in self.claims("sunpy", "regions", "sympy") if row["outcome"] == "other numbers"]
        same = 0
        for row in rows:
            pairs = list(zip(pilot.numbers(row["want"]), pilot.numbers(row["got"]), strict=False))
            whole = max(len(row["want"]), len(row["got"])) < 160
            same += whole and all(abs(a - b) <= 1.0001 * max(one, two) for (a, one), (b, two) in pairs)
        self.assertEqual((same, len(rows)), (7, 12))

    def test_five_packages_in_which_nothing_runs(self) -> None:
        self.assertEqual(self.DATA["summary"]["today"]["by_package"].count(0.0), 5)


if __name__ == "__main__":
    unittest.main()
