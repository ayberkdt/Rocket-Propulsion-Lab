"""The library alone: every route gives the stored numbers or names the optional package that it needs."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest

from scripts import model_revisions, platform_fingerprint

#: Every optional package is hidden before anything else is imported.
PROGRAM = """
import json, sys
for name in ("numpy", "scipy", "cantera", "cea", "CoolProp", "flint", "ykn", "uncertis"):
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


class LibraryAlone(unittest.TestCase):
    found: dict[str, dict]

    @classmethod
    def setUpClass(cls) -> None:
        done = subprocess.run([sys.executable, "-c", PROGRAM], cwd=model_revisions.ROOT, capture_output=True, text=True, check=False,
                              env={**os.environ, "PYTHONPATH": str(model_revisions.SOURCE)})
        if done.returncode:
            raise AssertionError(done.stderr[-2000:])
        cls.found = json.loads(done.stdout)

    def test_a_route_that_needs_a_package_names_it(self) -> None:
        self.assertLess(len(self.found["missing"]), 12, self.found["missing"])
        for route, message in self.found["missing"].items():
            with self.subTest(route=route):
                self.assertRegex(message, r"requires|needs|Install")

    def test_every_other_route_gives_the_stored_numbers(self) -> None:
        stored = json.loads(model_revisions.ANSWERS.read_text("utf-8"))
        self.assertEqual(model_revisions.moved(stored, self.found["answers"]), ([], []))


class WhatIsInstalled(unittest.TestCase):
    def test_it_is_no_difference_between_two_platforms(self) -> None:
        def document(available: bool, temperature: float) -> dict:
            return {"answers": {"/api/v1/rocket-performance": {"cea": {"available": available}, "result": temperature}}}

        self.assertEqual(platform_fingerprint.compare(document(True, 3500.0), document(False, 3500.0)), [])
        self.assertEqual(len(platform_fingerprint.compare(document(True, 3500.0), document(False, 3501.0))), 1)


if __name__ == "__main__":
    unittest.main()
