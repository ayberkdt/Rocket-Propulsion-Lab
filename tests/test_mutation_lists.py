"""Every stored fault still finds the line that it changes.

The lists run by hand (``scripts/run_numeric_mutations.py``, ``scripts/run_feed_mutations.py``,
``scripts/physics_faults.py``). A fault whose line was rewritten would stop the run, so a change of the source has to
carry its faults along.
"""

from __future__ import annotations

import inspect
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def _definition(test: str) -> str:
    """How the definition of a test begins, whose name may hold its class before and a set of parameters behind it."""
    return f"def {test.rpartition('::')[2].partition('[')[0]}(" if test else ""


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
                    self.assertIn(_definition(test), (ROOT / "tests" / f"{name}.py").read_text("utf-8"))

    def test_every_fault_of_the_correlations(self):
        from scripts import physics_faults

        stored = json.loads(physics_faults.STORED.read_text("utf-8"))["formulas"]
        text = (physics_faults.PACKAGE / stored["file"]).read_text("utf-8")
        self.assertEqual(len(physics_faults._places(text)), stored["faults"], "run python -m scripts.physics_faults formulas --write")
        self.assertEqual(stored["found"] + len(stored["not_found"]), stored["faults"])
        for item in stored["not_found"]:
            self.assertTrue(item["reason"], item)
            self.assertIn(item["function"], text)


class ChangedCalculations(unittest.TestCase):
    """``physics_faults changed`` tries faults only in what changed, and knows tests for every module."""

    def test_no_stored_fault_is_without_a_test_or_a_reason(self):
        from scripts import physics_faults

        document = json.loads(physics_faults.CHANGED.read_text("utf-8"))
        for fault in document["faults"]:
            with self.subTest(fault["file"], function=fault["function"], after=fault["after"].strip()):
                name, _, test = fault["found_by"].partition("::")
                if name == "none":
                    self.assertTrue(fault["reason"])
                else:
                    self.assertIn(_definition(test), (ROOT / "tests" / f"{name}.py").read_text("utf-8"))

    def test_every_module_with_calculations_has_tests(self):
        from scripts import physics_faults

        chosen = []
        for path in sorted(physics_faults.PACKAGE.rglob("*.py")):
            text = path.read_text("utf-8")
            chosen += [(path.relative_to(physics_faults.PACKAGE).as_posix(), text.splitlines(), *fault) for fault in physics_faults._places(text)[:1]]
        faults = physics_faults._written_out(chosen)
        physics_faults.name_tests(faults)
        present = {path.stem for path in (ROOT / "tests").glob("test_*.py")}
        self.assertGreater(len(faults), 250)
        for fault in faults:
            with self.subTest(fault["file"]):
                self.assertTrue(fault["tests"])
                self.assertLessEqual(set(fault["tests"]), present)

    def test_tests_that_name_the_function_or_its_route_come_first(self):
        from scripts import physics_faults

        def first_tests(file, start):
            text = (physics_faults.PACKAGE / file).read_text("utf-8")
            line = text[text.index(start):].splitlines()[0]
            fault = {"file": file, "before": text[text.index(start):][:len(line)]}
            physics_faults.name_tests([fault])
            return fault["tests"]

        self.assertEqual(first_tests("aerodynamics/aero_database.py", "    slope = fsum((a - mean_x)")[0], "test_launch_vehicle_aero")
        swirl = first_tests("api/injection_routes.py", "def swirl_route(")[0]
        self.assertIn("/api/v1/injection/swirl", (ROOT / "tests" / f"{swirl}.py").read_text("utf-8"))
        self.assertIn("test_api_engines", first_tests("api/injection_routes.py", "def gas_dome_route(")[:3])  # it writes the route without its first part
        wall = first_tests("heat_transfer/channel_wall.py", "    halves = {name")
        self.assertEqual(wall[0], "test_grid_error")
        self.assertIn("test_channel_wall_2d", wall)  # listed in the script

    @unittest.skipIf(shutil.which("git") is None, "needs git")
    def test_lines_that_changed(self):
        from scripts import physics_faults

        text = "".join(f"def part_{index}(x):\n    return {index} * x + 1.5\n\n\n" for index in range(6))
        with tempfile.TemporaryDirectory() as folder:
            package = Path(folder) / "src" / "rocket_propulsion"
            package.mkdir(parents=True)
            for name in ("kept.py", "changed.py", "moved.py", "shortened.py"):
                (package / name).write_text(text.replace("part", name[:-3]), encoding="utf-8")

            def git(*arguments):
                subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false", *arguments], cwd=folder,
                               check=True, capture_output=True)

            git("init")
            git("add", "-A")
            git("commit", "-m", "start")
            (package / "changed.py").write_text(text.replace("part", "changed").replace("3 * x + 1.5", "3 * x + 2.5\n    # new"), encoding="utf-8")
            (package / "shortened.py").write_text(text.replace("part", "shortened").replace("    return 5 * x + 1.5\n", ""), encoding="utf-8")
            (package / "new.py").write_text("def new(x):\n    return -x\n", encoding="utf-8")
            (package / "inner").mkdir()
            (package / "moved.py").rename(package / "inner" / "moved.py")
            git("add", "-A")
            with patch.object(physics_faults, "ROOT", Path(folder)):
                found = physics_faults.changed_lines("HEAD")
        self.assertEqual({name: lines for name, lines in found.items() if lines}, {"changed.py": {13, 14}, "new.py": {0, 1}})


if __name__ == "__main__":
    unittest.main()
