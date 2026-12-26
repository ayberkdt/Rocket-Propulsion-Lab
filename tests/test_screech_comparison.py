"""The firings with coaxial elements: typed numbers, the rule that failed on other injectors, and what the guide says about them."""

from __future__ import annotations

import csv
import io
import json
import math
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from rocket_propulsion.thermodynamics.real_fluids import reference_fluid
from scripts import screech_rule

ROOT = Path(__file__).resolve().parents[1]


class ScreechFirings(unittest.TestCase):
    """Numbers of four reports in one table."""

    @classmethod
    def setUpClass(cls) -> None:
        with (ROOT / "data" / "coaxial_injector_screech.csv").open(encoding="utf-8", newline="") as file:
            cls.rows = list(csv.DictReader(file))
        hydrogen = reference_fluid("parahydrogen")
        cls.velocity = {}
        for row in cls.rows:
            if row["outcome"] == "transition":
                density = hydrogen.state_tp(float(row["hydrogen_temperature_k"]), float(row["chamber_pressure_pa"])).density_kg_m3
                cls.velocity[row["report"], row["firing"], row["injector"]] = float(row["hydrogen_flow_kg_s"]) / (density * float(row["hydrogen_area_m2"]))

    def test_the_guide_names_the_highest_velocities(self) -> None:
        text = (ROOT / "docs" / "SCREECH.md").read_text("utf-8")
        flush = {name: value for name, value in self.velocity.items() if "in front" not in name[2]}
        self.assertIn(f"any of the {len(self.velocity)} transitions began is {max(self.velocity.values()):.0f} m/s", " ".join(text.split()))
        self.assertIn(f"flush with the face it is {max(flush.values()):.0f} m/s", " ".join(text.split()))
        self.assertIn(f"what {len(self.rows)} firings say", text)

    def test_bores_and_flows_give_the_printed_velocity_ratios(self) -> None:
        # NASA TN D-4851, Table II, injectors with 992 and 201 elements.
        printed = {1: 4.93, 2: 2.44, 3: 4.46, 4: 2.36, 5: 3.95, 6: 3.99, 7: 3.40, 8: 3.21, 16: 0.85}
        for number, ratio in printed.items():
            row = next(item for item in self.rows if item["report"] == "NASA TN D-4851" and item["firing"] == f"row {number}")
            density = reference_fluid("parahydrogen").state_tp(float(row["hydrogen_temperature_k"]), float(row["chamber_pressure_pa"])).density_kg_m3
            fast = float(row["hydrogen_flow_kg_s"]) / (density * float(row["hydrogen_area_m2"]))
            slow = float(row["oxygen_flow_kg_s"]) / (1206.0 * int(row["elements"]) * math.pi / 4.0 * float(row["oxygen_bore_m"]) ** 2)
            with self.subTest(firing=number):
                self.assertAlmostEqual(fast / slow / ratio, 1.0, delta=0.13)

    def test_the_rule_follows_from_the_firings(self) -> None:
        with redirect_stdout(io.StringIO()):
            self.assertEqual(screech_rule.main(["--check"]), 0)

    def test_the_rule_is_not_offered(self) -> None:
        stored = json.loads((ROOT / "validation" / "nasa_screech_elements" / "result.json").read_text("utf-8"))["extra"]["usual_elements_inside_the_range"]
        held = [found["inside"] / found["of"] >= 0.8 for report in stored.values() for found in report.values()]
        self.assertEqual(held.count(True), 1)
        self.assertFalse((ROOT / "src" / "rocket_propulsion" / "injection" / "screech_limit.py").exists())


if __name__ == "__main__":
    unittest.main()
