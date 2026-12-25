"""Repeating a calculation from its record (``scripts/replay.py``)."""

import builtins
import copy
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from rocket_propulsion.api.answers import answer
from rocket_propulsion.core.records import with_upstream
from scripts.replay import LOCK, ROOT, commit_of, replay

#: A replay starts a process of its own, which rounds as this machine does (``scripts/other_machine``).
IMITATED = hasattr(builtins, "power_of_another_machine")
REQUEST = {"mach": 0.8, "static_pressure_pa": 101325.0, "static_temperature_k": 288.15, "gamma": 1.4, "gas_constant_j_kg_k": 287.05}


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.body = json.loads(json.dumps(answer("/api/v1/stagnation", REQUEST, upstream=["0" * 64])))

    def changed(self, **fields):
        record = copy.deepcopy(self.body["record"])
        record.update(fields)
        return with_upstream(record, record["upstream"])

    @unittest.skipIf(IMITATED, "The record comes from an imitated machine.")
    def test_the_same_library_gives_the_same_bits(self):
        found = replay(self.body["record"], self.body["data"])
        self.assertEqual((found["outcome"], found["commit"], found["environment"]), ("bitwise", None, {}))

    def test_a_changed_record_is_no_record(self):
        record = {**self.body["record"], "input_digest": "0" * 64}
        self.assertEqual(replay(record)["outcome"], "changed_record")
        self.assertEqual(replay({**self.body["record"], "inputs": {**REQUEST, "mach": 0.9}})["outcome"], "other_calculation")

    def test_other_numbers_are_named_with_their_size(self):
        other = self.changed(output_digest="0" * 64)
        self.assertEqual(replay(other)["outcome"], "digest_differs")
        self.assertEqual(replay(other, self.body["data"])["outcome"], "rounding")  # the numbers agree, the digest is wrong
        name = "stagnation_temperature_k"
        found = replay(other, {**self.body["data"], name: 1.01 * self.body["data"][name]})
        self.assertEqual(found["outcome"], "different")
        self.assertAlmostEqual(found["largest_difference"], 0.01 / 1.01, places=9)

    @unittest.skipIf(IMITATED, "The record comes from an imitated machine.")
    def test_an_older_library_is_found_and_used(self):
        with tempfile.TemporaryDirectory() as folder:
            repository = Path(folder) / "clone"
            shutil.copytree(ROOT / "src", repository / "src", ignore=shutil.ignore_patterns("__pycache__", "vendor", "scenes", "*.egg-info"))

            def git(*arguments):
                subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false", *arguments],
                               cwd=repository, check=True, capture_output=True)

            git("init", "-q")
            git("add", "-A")
            git("commit", "-q", "-m", "first")
            # A later version with another formula and, as the rules ask, another digest in the lock file.
            source = repository / "src" / "rocket_propulsion" / "compressible" / "isentropic.py"
            source.write_text(source.read_text("utf-8") + "\nstagnation_temperature_ratio = lambda *a, **k: 2.0\n", "utf-8")
            lock = json.loads((repository / LOCK).read_text("utf-8"))
            lock["models"]["stagnation"]["digest"] = "f" * 64
            (repository / LOCK).write_text(json.dumps(lock), "utf-8")
            git("commit", "-q", "-am", "second")
            commit = commit_of(self.body["record"], repository)
            self.assertIsNotNone(commit)
            found = replay(self.body["record"], self.body["data"], repository)
            self.assertEqual((found["outcome"], found["commit"]), ("bitwise", commit))
            unknown = self.changed(model={**self.body["record"]["model"], "source_digest": "e" * 64})
            self.assertEqual(replay(unknown, repository=repository)["outcome"], "no_source")
            self.assertEqual(subprocess.run(["git", "worktree", "list"], cwd=repository, capture_output=True, text=True, check=True)
                             .stdout.count("\n"), 1, "the temporary worktree is gone")


if __name__ == "__main__":
    unittest.main()
