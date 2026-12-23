"""HTTP routes for injector elements: agreement with the library, curves and refusals."""

from __future__ import annotations

import json
import math
import unittest

from rocket_propulsion.api.routes import ROUTE_METADATA, dispatch_calculation
from rocket_propulsion.core.errors import RocketPropulsionError
from rocket_propulsion.injection import flashing, nitrous_oxide

NAMES = ("flashing", "gas-post", "impinging", "passage", "plain-orifice", "swirl")


def call(name: str, **payload: object) -> dict:
    return dispatch_calculation(f"/api/v1/injection/{name}", payload)


class InjectionRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.responses = {name: call(name) for name in NAMES}

    def test_strict_json_and_metadata(self) -> None:
        for name, response in self.responses.items():
            with self.subTest(route=name):
                json.dumps(response, allow_nan=False)
                self.assertTrue(ROUTE_METADATA[f"/api/v1/injection/{name}"].references)

    def test_plain_orifice_curve_passes_through_the_regimes(self) -> None:
        curve = self.responses["plain-orifice"]["curve"]
        regimes = [point["regime"] for point in curve]
        self.assertEqual(regimes[0], "flipped")
        self.assertEqual(regimes[-1], "attached")
        self.assertIn("cavitating", regimes)
        cavitating = [point["mass_flow_kg_s"] for point in curve if point["regime"] == "cavitating"]
        self.assertAlmostEqual(max(cavitating) / min(cavitating), 1.0, places=12)
        self.assertEqual(self.responses["plain-orifice"]["warnings"][0]["code"], "hydraulic_flip")

    def test_flashing_agrees_with_the_library(self) -> None:
        response = self.responses["flashing"]
        injector = flashing.FlashingInjector(nitrous_oxide.nitrous_oxide(), upstream_pressure_pa=4.5e6,
                                             area_m2=0.25 * math.pi * 0.0015 ** 2, discharge_coefficient=0.9)
        self.assertAlmostEqual(response["critical_flow_kg_s"], 0.9 * injector.area_m2 * injector.critical.mass_flux_kg_m2_s,
                               places=12)
        drops = [point["pressure_drop_pa"] for point in response["curve"]]
        self.assertEqual(drops, sorted(drops))
        for point in response["curve"]:
            self.assertLessEqual(point["equilibrium_flow_kg_s"], point["nonequilibrium_flow_kg_s"] * (1 + 1e-9))
        subcooled = call("flashing", fluid="oxygen", upstream_pressure_pa=3e6, upstream_temperature_k=100.0,
                         chamber_pressure_pa=1e5)
        self.assertEqual(subcooled["critical"]["vapor_quality"], 0.0)

    def test_swirl(self) -> None:
        response = self.responses["swirl"]
        self.assertAlmostEqual(response["flow"]["mass_flow_kg_s"], 0.1, places=12)
        self.assertAlmostEqual(response["flow"]["spray_half_angle_deg"], 40.0, places=9)
        self.assertAlmostEqual(response["response"][0]["magnitude"], 0.5, places=9)
        self.assertGreater(max(point["magnitude"] for point in response["response"]), 1.0)
        self.assertEqual(response["warnings"], [])

    def test_impinging(self) -> None:
        response = self.responses["impinging"]
        middle = response["outline"][60]
        self.assertEqual(middle["azimuth_deg"], 0.0)
        self.assertAlmostEqual(middle["thickness_m"] / response["sheet"]["sheet_thickness_at_breakup_m"], 1.0, places=12)
        self.assertLess(response["sauter_mean_diameter_m"], response["sheet"]["drop_diameter_m"])
        self.assertGreater(response["unlike"]["rupe_number"], 0.0)
        self.assertIsNone(call("impinging", half_angle_deg=90.0)["unlike"])

    def test_passage(self) -> None:
        response = self.responses["passage"]
        self.assertAlmostEqual(response["modes"][0]["frequency_hz"], 850.0 / (2.0 * 0.068), places=9)
        matched = {round(point["matched_magnitude"], 9) for point in response["curve"]}
        self.assertEqual(len(matched), 1)
        peak = max(response["curve"], key=lambda point: point["magnitude"])["frequency_hz"]
        nearest = min(abs(peak - mode["frequency_hz"]) for mode in response["modes"])
        self.assertLess(nearest, 0.05 * peak)
        oxygen = call("passage", fluid="oxygen", chamber_pressure_pa=7.76e6)
        self.assertAlmostEqual(oxygen["fluid"]["sound_speed_m_s"], 749.0, delta=0.5)
        self.assertIsNotNone(call("passage", inlet_pressure_drop_pa=0.0)["curve"])

    def test_gas_post(self) -> None:
        response = self.responses["gas-post"]
        sound, mach = response["fluid"]["sound_speed_m_s"], response["mach_number"]
        self.assertAlmostEqual(response["modes"][0]["frequency_hz"], sound * (1.0 - mach ** 2) / 0.4, places=9)
        # A choked inlet keeps the flow constant for slow changes.
        self.assertLess(response["curve"][0]["magnitude"], 0.05 * max(point["magnitude"] for point in response["curve"]))
        stated = call("gas-post", fluid="stated", **response["fluid"])
        self.assertAlmostEqual(stated["velocity_m_s"], response["velocity_m_s"], places=9)
        self.assertAlmostEqual(stated["inlet_reflection"], response["inlet_reflection"], places=9)
        # A cold dense gas is not ideal, and stating its numbers does not say so.
        cold = {"fluid_temperature_k": 200.0, "chamber_pressure_pa": 1e7, "mass_flow_kg_s": 2.0}
        real = call("gas-post", fluid="methane", **cold)
        ideal = call("gas-post", fluid="stated", **cold, **real["fluid"])
        self.assertGreater(real["inlet_reflection"], ideal["inlet_reflection"] + 0.05)

    def test_refusals(self) -> None:
        cases = (
            ("gas-post", {"fluid": "kerosene"}), ("gas-post", {"fluid_temperature_k": 95.0}),
            ("gas-post", {"post_inlet": "open"}), ("gas-post", {"mass_flow_kg_s": 12.0}),
            ("gas-post", {"post_diameter_m": 0.004}), ("gas-post", {"maximum_frequency_hz": 1e8}),
            ("gas-post", {"chamber_radius_m": 0.02}), ("gas-post", {"fluid": "stated", "chamber_pressure_pa": 2e7}),
            ("plain-orifice", {"upstream_pressure_pa": 1e4}), ("plain-orifice", {"inlet_radius_m": 5e-4}),
            ("flashing", {"fluid": "water"}), ("flashing", {"upstream_pressure_pa": 7.3e6}),
            ("flashing", {"upstream_temperature_k": 300.0}), ("flashing", {"chamber_pressure_pa": 5e6}),
            ("swirl", {"spray_half_angle_deg": 95.0}), ("swirl", {"inlet_count": 2.5}),
            ("impinging", {"half_angle_deg": 120.0}), ("impinging", {"spray_deviation": 1.0}),
            ("passage", {"fluid": "kerosene"}), ("passage", {"mass_flow_kg_s": 9.0}),
            ("passage", {"maximum_frequency_hz": 1e8}),
        )
        for name, payload in cases:
            with self.subTest(route=name, payload=payload), self.assertRaises(RocketPropulsionError):
                call(name, **payload)


if __name__ == "__main__":
    unittest.main()
