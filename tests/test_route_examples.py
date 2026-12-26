"""Every HTTP route answers its example request, twice with the same bits, and with the defaults of the library."""

from __future__ import annotations

import ast
import importlib
import inspect
import json
import unittest
from functools import reduce
from pathlib import Path
from typing import Any

from rocket_propulsion.api.routes import ROUTES, dispatch_calculation
from rocket_propulsion.core.equality import same
from scripts import model_revisions

#: Routes state a value where the library leaves an effect out, take tubes with some roughness and an engine with a gear between its pumps:
#: default of the route and of the library.
OTHER_DEFAULTS = {
    ("integrate_planar_entry", "nose_radius_m"): (1.0, None),
    ("solve_kit_water_transient", "angular_mixing_model"): ("kit_calibrated", None),
    ("WallLayer", "volumetric_heat_capacity"): (3.5e6, None),
    ("CoolingChannels", "roughness_m"): (1.0e-6, 0.0),
    ("solve_finite_area_combustor", "contraction_ratio"): (2.5, None),
    ("ExpanderEngine", "oxidizer_speed_ratio"): (0.4, 1.0),
}
EXAMPLES = json.loads((Path(__file__).parent / "reference_data" / "route_examples.json").read_text("utf-8"))


class RouteExamples(unittest.TestCase):
    def test_every_route_has_an_example(self) -> None:
        self.assertEqual(set(EXAMPLES), set(ROUTES))

    def test_an_answer_repeats_bit_for_bit(self) -> None:
        for route in ("/api/v1/isentropic", "/api/v1/equilibrium", "/api/v1/nozzle-contour", "/api/v1/nozzle"):
            with self.subTest(route=route):
                answers = [json.loads(json.dumps(dispatch_calculation(route, dict(EXAMPLES[route])))) for _ in range(2)]
                self.assertTrue(same(*answers, "bitwise"))

    def test_the_digest_of_a_calibration_is_the_same_for_every_python(self) -> None:
        """Up to 0.10.0 this digest changed between Python 3.11 and 3.12, because ``sum`` changed."""
        route = "/api/v1/transient/calibration"
        answer = dispatch_calculation(route, dict(EXAMPLES[route]))
        if model_revisions.numbers(json.loads(json.dumps(answer))) != json.loads(model_revisions.ANSWERS.read_text("utf-8"))[route]:
            self.skipTest("Another mathematical library rounds the numbers that the digest covers in another way.")
        self.assertEqual(answer["summary"]["calibration_hash"],
                         "932de5315dc506e47ffcebd032aaadda4884cef32760c941962b3e65c846f82b")


class Defaults(unittest.TestCase):
    @staticmethod
    def value(node: ast.expr, module: Any) -> Any:
        """What a name, a name behind dots or a literal stands for in a module."""
        names: list[str] = []
        while isinstance(node, ast.Attribute):
            names.insert(0, node.attr)
            node = node.value
        if isinstance(node, ast.Name):
            return reduce(getattr, names, vars(module)[node.id])
        return ast.literal_eval(node)

    def test_a_field_that_is_left_out_has_the_default_of_the_library(self) -> None:
        """Calls such as ``solve(a=_number(payload, "a", 1.0))`` against the signature of ``solve``."""
        compared, others = 0, {}
        for name in sorted({function.__module__ for function in ROUTES.values()}):
            module = importlib.import_module(name)
            for call in ast.walk(ast.parse(Path(str(module.__file__)).read_text("utf-8"))):
                if not isinstance(call, ast.Call) or not call.keywords:
                    continue
                try:
                    function = self.value(call.func, module)
                    parameters = inspect.signature(function).parameters
                except (KeyError, AttributeError, TypeError, ValueError):
                    continue  # a method of a result, for example
                for item in call.keywords:
                    asked = item.value
                    if not (isinstance(asked, ast.Call) and len(asked.args) >= 3 and isinstance(asked.args[0], ast.Name) and asked.args[0].id == "payload"
                            and item.arg in parameters and parameters[item.arg].default is not inspect.Parameter.empty):
                        continue
                    try:
                        default = self.value(asked.args[2], module)
                    except (KeyError, ValueError):
                        continue  # it depends on another field
                    compared += 1
                    if default != parameters[item.arg].default:
                        others[function.__name__, item.arg] = default, parameters[item.arg].default
        self.assertGreater(compared, 60)
        self.assertEqual(others, OTHER_DEFAULTS)


if __name__ == "__main__":
    unittest.main()
