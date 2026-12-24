"""The library alone: what a route says when an optional package is not installed."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
#: Every optional package of the library is hidden before anything else is imported.
PROGRAM = """
import json, sys
for name in ("numpy", "scipy", "cantera", "cea", "CoolProp", "flint", "ykn", "uncertis"):
    sys.modules[name] = None
from rocket_propulsion.api.routes import ROUTES, dispatch_calculation
from rocket_propulsion.core.errors import FeatureUnavailableError
examples, missing = json.load(open("tests/reference_data/route_examples.json", encoding="utf-8")), {}
for route in sorted(ROUTES):
    try:
        dispatch_calculation(route, dict(examples[route]))
    except FeatureUnavailableError as error:
        missing[route] = str(error)
print(json.dumps(missing))
"""


class LibraryAlone(unittest.TestCase):
    def test_every_route_answers_or_names_the_missing_package(self) -> None:
        done = subprocess.run([sys.executable, "-c", PROGRAM], cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
                              capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        missing = json.loads(done.stdout)
        self.assertLess(len(missing), 12, missing)
        for route, message in missing.items():
            with self.subTest(route=route):
                self.assertRegex(message, r"requires|needs|Install")


if __name__ == "__main__":
    unittest.main()
