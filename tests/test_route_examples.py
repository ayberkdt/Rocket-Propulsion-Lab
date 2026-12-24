"""Every HTTP route answers its example request, twice with the same bits."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from rocket_propulsion.api.routes import ROUTES, dispatch_calculation
from rocket_propulsion.core.equality import same

EXAMPLES = json.loads((Path(__file__).parent / "reference_data" / "route_examples.json").read_text("utf-8"))


class RouteExamples(unittest.TestCase):
    def test_every_route_has_an_example(self) -> None:
        self.assertEqual(set(EXAMPLES), set(ROUTES))

    def test_an_answer_repeats_bit_for_bit(self) -> None:
        for route in ("/api/v1/isentropic", "/api/v1/equilibrium", "/api/v1/nozzle-contour", "/api/v1/nozzle"):
            with self.subTest(route=route):
                answers = [json.loads(json.dumps(dispatch_calculation(route, dict(EXAMPLES[route])))) for _ in range(2)]
                self.assertTrue(same(*answers, "bitwise"))

    def test_the_digest_of_a_calibration_is_the_same_everywhere(self) -> None:
        """Up to 0.10.0 this digest changed between Python 3.11 and 3.12, because ``sum`` changed."""
        route = "/api/v1/transient/calibration"
        answer = dispatch_calculation(route, dict(EXAMPLES[route]))
        self.assertEqual(answer["summary"]["calibration_hash"],
                         "932de5315dc506e47ffcebd032aaadda4884cef32760c941962b3e65c846f82b")


if __name__ == "__main__":
    unittest.main()
