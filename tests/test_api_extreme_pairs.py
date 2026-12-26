"""Two extreme inputs at a time.

``test_api_adversarial_fuzz.py`` changes one field and leaves the others at their defaults. A quotient or a product
of two fields can leave the floating-point range although each field alone does not. Here two numeric fields of a
valid request get extreme values, absolute ones or the valid value times a power of ten. The contract is the same: a coded
refusal, or an answer in finite JSON.

Every run tries the same pairs; ``HYPOTHESIS_PROFILE=nightly`` draws new ones, and more of them. The first search with
31,000 pairs found eight requests in six calculators that ended in a bare ``ZeroDivisionError`` or ``OverflowError`` or in an
infinite result. They are kept in ``FOUND``, and so is what the nightly runs find.
"""

from __future__ import annotations

import json
import os
import random
import unittest
from pathlib import Path
from typing import Any

from rocket_propulsion.api.answers import answer
from rocket_propulsion.api.numeric_contracts import NUMERIC_FIELDS
from rocket_propulsion.api.routes import ROUTES
from rocket_propulsion.core.errors import FeatureUnavailableError, RocketPropulsionError

EXAMPLES = json.loads((Path(__file__).parent / "reference_data" / "route_examples.json").read_text("utf-8"))
NIGHTLY = os.environ.get("HYPOTHESIS_PROFILE") == "nightly"
SEED = random.SystemRandom().randrange(10**9) if NIGHTLY else 1
PAIRS = 60 if NIGHTLY else 12
ABSOLUTE = (0.0, -1.0, 1e-300, 1e300, 1e9, 1e-9)
RELATIVE = (1e-6, 1e-3, 0.1, 10.0, 1e3, 1e6)
FOUND: tuple[tuple[str, dict[str, Any]], ...] = (
    ("nozzle", {"chamber_temperature_k": 1e-9, "throat_area_m2": 1e300}),
    ("nozzle-off-design", {"ambient_pressure_pa": 1e-300, "chamber_pressure_pa": 1e300}),
    ("polytropic", {"inlet_pressure_pa": 1e-300, "gas_constant_j_kg_k": 1e9}),
    ("design/injector-orifice", {"pressure_drop_pa": 1e9, "hole_diameter_m": 1e-300}),
    ("design/injector-orifice", {"hole_diameter_m": 1e300, "mass_flow_kg_s": 1000.0}),
    ("design/injector-orifice", {"discharge_coefficient": 1e-300, "pressure_drop_pa": 1e-300}),
    ("design/tank-geometry", {"diameter_m": 1e-300, "ullage_fraction": 0.0}),
    ("wing", {"aspect_ratio": 8e6, "section_lift_slope_per_rad": 1e-300}),
    ("heat-conduction", {"hot_wall_conductivity_w_m_k": 1e300, "hot_wall_thickness_m": 1000.0}),
)


def kept(path: str, request: dict[str, Any]) -> str | None:
    """What went wrong, or None."""
    try:
        json.dumps(answer(path, request), allow_nan=False)
    except RocketPropulsionError as error:
        return None if error.code != "non_finite_record" else "the result is not finite, and nothing says which one"
    except Exception as error:  # noqa: BLE001 - every other exception is the defect under test
        return f"{type(error).__name__}: {error}"
    return None


class Pairs(unittest.TestCase):
    def test_requests_that_once_failed_are_refused_by_name(self) -> None:
        for name, values in FOUND:
            path = f"/api/v1/{name}"
            with self.subTest(path, **values), self.assertRaises(RocketPropulsionError) as caught:
                answer(path, {**EXAMPLES[path], **values})
            self.assertEqual(caught.exception.code, "numeric_range")


def _make(path: str) -> Any:
    def test(self: unittest.TestCase) -> None:
        chance, fields = random.Random(f"{SEED} {path}"), sorted(NUMERIC_FIELDS[path])
        try:
            valid = {**answer(path, dict(EXAMPLES[path]))["record"]["defaults"], **EXAMPLES[path]}
        except FeatureUnavailableError as error:
            self.skipTest(str(error))
        wrong = []
        for _ in range(PAIRS):
            request = dict(EXAMPLES[path])
            for field in chance.sample(fields, 2):
                value = valid.get(field)
                known = isinstance(value, int | float) and not isinstance(value, bool) and value
                request[field] = chance.choice([*ABSOLUTE, *(value * factor for factor in RELATIVE for _ in range(2))] if known else ABSOLUTE)
            problem = kept(path, request)
            if problem is not None:
                wrong.append({"problem": problem, "request": {key: item for key, item in request.items() if EXAMPLES[path].get(key) != item}})
        self.assertEqual(wrong, [], f"seed {SEED}")
    return test


for _path in sorted(ROUTES):
    if len(NUMERIC_FIELDS[_path]) >= 2:
        setattr(Pairs, "test_" + _path.removeprefix("/api/v1/").replace("/", "_").replace("-", "_"), _make(_path))


if __name__ == "__main__":
    unittest.main()
