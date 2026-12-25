"""Who gives the stored numbers: the library without any optional package, and another machine.

The rules for two machines are those of ``docs/NUMERICAL_POLICY.md``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType

from scripts import model_revisions, platform_fingerprint
from scripts.platform_fingerprint import unequal

OTHER_MACHINE = model_revisions.ROOT / "scripts" / "other_machine"
#: Asks every route in a new process. The packages to hide are hidden before anything else is imported.
PROGRAM = """
import json, sys
for name in sys.argv[1:]:
    sys.modules[name] = None
from rocket_propulsion.api.routes import ROUTES
from rocket_propulsion.core.errors import FeatureUnavailableError
from scripts.model_revisions import run_examples
answers, missing = {}, {}
for route in sorted(ROUTES):
    try:
        answers.update(run_examples([route]))
    except FeatureUnavailableError as error:
        missing[route] = str(error)
print(json.dumps({"answers": answers, "missing": missing}))
"""


def ask(*hidden: str, folders: tuple[Path, ...] = ()) -> dict[str, dict]:
    path = os.pathsep.join(str(folder) for folder in (*folders, model_revisions.SOURCE))
    done = subprocess.run([sys.executable, "-c", PROGRAM, *hidden], cwd=model_revisions.ROOT, capture_output=True, text=True,
                          check=False, env={**os.environ, "PYTHONPATH": path})
    if done.returncode:
        raise AssertionError(done.stderr[-2000:])
    return json.loads(done.stdout)


class LibraryAlone(unittest.TestCase):
    found: dict[str, dict]

    @classmethod
    def setUpClass(cls) -> None:
        cls.found = ask("numpy", "scipy", "cantera", "cea", "CoolProp", "flint", "ykn", "uncertis")

    def test_a_route_that_needs_a_package_names_it(self) -> None:
        self.assertLess(len(self.found["missing"]), 12, self.found["missing"])
        for route, message in self.found["missing"].items():
            with self.subTest(route=route):
                self.assertRegex(message, r"requires|needs|Install")

    def test_every_other_route_gives_the_stored_numbers(self) -> None:
        stored = json.loads(model_revisions.ANSWERS.read_text("utf-8"))
        self.assertEqual(model_revisions.moved(stored, self.found["answers"]), ([], []))


class AnotherMachine(unittest.TestCase):
    def test_its_numbers_count_as_the_stored_ones(self) -> None:
        stored, found = json.loads(model_revisions.ANSWERS.read_text("utf-8")), ask(folders=(OTHER_MACHINE,))["answers"]
        self.assertGreater(sum(stored[route] != found[route] for route in found), 40)  # it does calculate in another way
        for route, answer in found.items():
            with self.subTest(route=route):
                self.assertEqual(unequal(route, stored[route], answer), [])


class RulesForTwoMachines(unittest.TestCase):
    ROUTE, SOLVER = "/api/v1/nozzle", "/api/v1/injection/flashing"
    ANSWER: Mapping[str, object] = MappingProxyType(
        {"thrust_n": 1200.0, "table": [{"lift_n": 0.0, "drag_n": 3.0}, {"lift_n": 50.0, "drag_n": 4.0}],
         "budget": {"closure": 0.0}, "relative_error": 0.03, "artifact_hash": "a" * 64, "input_hash": "c" * 64, "unit": "SI"})

    def changed(self, **values: object) -> dict[str, object]:
        return {**self.ANSWER, **values}

    def test_rounding_is_no_difference(self) -> None:
        near = self.changed(thrust_n=1200.0 * (1.0 + 5e-12), budget={"closure": 1.9e-12}, relative_error=0.03 + 1e-15,
                            table=[{"lift_n": -1.4e-17, "drag_n": 3.0}, {"lift_n": 50.0, "drag_n": 4.0}], artifact_hash="b" * 64)
        self.assertEqual(unequal(self.ROUTE, self.ANSWER, near), [])

    def test_everything_else_is(self) -> None:
        for name, values in (("one number", {"thrust_n": 1200.0 * (1.0 + 2e-11)}), ("text", {"unit": "US"}),
                             ("a residual that is none", {"budget": {"closure": 2e-6}}), ("an error of a model", {"relative_error": 0.0301}),
                             ("a place in a table", {"table": [{"lift_n": 1e-9, "drag_n": 3.0}, {"lift_n": 50.0, "drag_n": 4.0}]}),
                             ("a line less", {"table": [{"lift_n": 0.0, "drag_n": 3.0}]}), ("no number", {"thrust_n": None}), ("a digest of inputs", {"input_hash": "d" * 64})):
            with self.subTest(name=name):
                self.assertEqual(len(unequal(self.ROUTE, self.ANSWER, self.changed(**values))), 1)

    def test_a_search_shares_fewer_digits(self) -> None:
        near, far = self.changed(thrust_n=1200.0 * (1.0 + 9e-6)), self.changed(thrust_n=1200.0 * (1.0 + 2e-5))
        self.assertEqual(unequal(self.SOLVER, self.ANSWER, near), [])
        self.assertEqual(len(unequal(self.SOLVER, self.ANSWER, far)), 1)

    def test_an_accepted_fraction_belongs_to_the_number_itself(self) -> None:
        """A trace species that doubles is a change of the model, however small it is beside the others."""
        gas = {"species": [{"mole_fraction": 0.7}, {"mole_fraction": 1e-10}]}
        for trace, count in ((1e-10 * (1.0 + 5e-9), 0), (2e-10, 1)):
            other = {"species": [{"mole_fraction": 0.7}, {"mole_fraction": trace}]}
            self.assertEqual(len(unequal(self.ROUTE, gas, other, accepted=1e-8)), count)

    def test_what_is_installed_is_no_result(self) -> None:
        def document(available: bool, temperature: float) -> dict:
            return {"answers": {"/api/v1/rocket-performance": {"cea": {"available": available}, "result": temperature}}}

        self.assertEqual(platform_fingerprint.compare(document(True, 3500.0), document(False, 3500.0)), [])
        self.assertEqual(len(platform_fingerprint.compare(document(True, 3500.0), document(False, 3501.0))), 1)


if __name__ == "__main__":
    unittest.main()
