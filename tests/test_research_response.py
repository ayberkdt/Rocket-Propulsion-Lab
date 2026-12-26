"""Study R-6: the answer of a coaxial flame, its registered predictions and its decision."""

from __future__ import annotations

import cmath
import math
import unittest

from research.r6_coaxial_response import model, study


class Model(unittest.TestCase):
    def test_a_marched_flame_gives_the_formula(self) -> None:
        """The inner mass per length, followed along the flame through one period, against the closed form."""
        length, speed, omega, strength = 0.2, 10.0, 250.0, 0.01
        theta = omega * length / speed
        count, periods = 2000, 24
        # Steady: w = 1 - x/L with a burning rate of one per flame length; the rate oscillates evenly along the flame.
        found = 0.0j
        for k in range(periods):
            time = 2.0 * math.pi * k / (periods * omega)
            burned = 0.0
            for i in range(count):
                x = 1.4 * length * (i + 0.5) / count
                # A piece at x left the injector x/speed earlier; what it has lost since then is an integral over its way.
                since = x / speed
                lost = x / length + strength * (math.sin(omega * time) - math.sin(omega * (time - since))) * speed / (omega * length)
                if lost < 1.0:
                    burned += (1.0 + strength * math.cos(omega * time)) * 1.4 / count
            found += 2.0 * burned * cmath.exp(-1j * omega * time) / periods
        expected = strength * (1.0 - (1.0 - cmath.exp(-1j * theta)) / (1j * theta))
        self.assertAlmostEqual(abs(found - expected) / abs(expected), 0.0, delta=0.05)

    def test_slow_pressure_changes_nothing(self) -> None:
        """At low frequency the injected oxygen sets the heat; at high frequency the local answer remains."""
        loads = study._read("data/load_points.json")["bkn"]
        slow, fast = (study.predict(loads["element"], {**loads["points"]["LNG 1"], "frequency_hz": value}) for value in (1e-4, 5000.0))
        self.assertLess(slow["gain"], 1e-3)
        self.assertAlmostEqual(fast["gain"], fast["outer_compressibility"] + 0.5 * fast["flame_compressibility"], delta=2e-3)
        self.assertTrue(callable(model.answer))


class Stored(unittest.TestCase):
    def test_it_belongs_to_declaration_and_code(self) -> None:
        self.assertEqual(study.problems(), [])

    def test_the_registered_numbers_come_out_again(self) -> None:
        registered, again = study._read("registration.json")["predictions"], study.predictions()
        for rig, points in registered.items():
            for name, item in points.items():
                for key, value in item.items():
                    self.assertAlmostEqual(again[rig][name][key], value, delta=2e-3 * max(abs(value), 0.1), msg=f"{rig} {name} {key}")

    def test_rule(self) -> None:
        registered, measured = study._read("registration.json")["predictions"], study._read("data/measured.json")
        self.assertEqual(study.decide(registered, measured)["outcome"], "refuted")
        kind = {"bkn": {name: {**item, "phase_deg": 10.0, "gain": 1.1} for name, item in measured["bkn"].items()}, "bkd": measured["bkd"]}
        self.assertEqual(study.decide(registered, kind)["outcome"], "partly")
        turned = {"LP4": "stable", "LP5": "stable", "LP6": "semi-unstable", "LP2": "semi-unstable", "LP1": "unstable"}
        self.assertEqual(study.decide(registered, {**kind, "bkd": turned})["outcome"], "supported")


if __name__ == "__main__":
    unittest.main()
