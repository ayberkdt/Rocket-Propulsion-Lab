"""HTTP routes for chamber acoustics: consistency with the library, options and refusals."""

from __future__ import annotations

import json
import math
import unittest

from rocket_propulsion.api.routes import ROUTE_METADATA, dispatch_calculation
from rocket_propulsion.core.errors import DomainError, RocketPropulsionError

MODES = "/api/v1/acoustics/chamber-modes"
NEUTRAL = "/api/v1/acoustics/neutral-curve"
NOZZLE = "/api/v1/acoustics/nozzle-admittance"
CYCLE = "/api/v1/acoustics/limit-cycle"


class ChamberModes(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.plain = dispatch_calculation(MODES, {})

    def test_strict_json_and_metadata(self) -> None:
        for path in (MODES, NEUTRAL, NOZZLE, CYCLE):
            with self.subTest(route=path):
                json.dumps(dispatch_calculation(path, {}), allow_nan=False)
                self.assertTrue(ROUTE_METADATA[path].references)

    def test_passive_chamber(self) -> None:
        """Without a response every mode is damped and the budget adds up to its growth rate."""
        self.assertEqual([mode["name"] for mode in self.plain["modes"]], ["1L", "2L", "1T", "1T1L"])
        self.assertIsNone(self.plain["modes_without_absorbers"])
        self.assertTrue(self.plain["least_stable"]["stable"])
        self.assertEqual(self.plain["least_stable"]["name"], "1T")
        for mode in self.plain["modes"]:
            self.assertLess(mode["growth_rate_s"], 0.0)
            budget = mode["budget"]
            total = budget["gas_generation"] + budget["nozzle"] + budget["absorbers"] + budget["combustion_response"]
            self.assertAlmostEqual(total / mode["growth_rate_s"], 1.0, places=9)

    def test_gas_state_is_that_of_the_stability_route(self) -> None:
        other = dispatch_calculation("/api/v1/combustion-stability", {})["chamber"]
        chamber = self.plain["chamber"]
        self.assertAlmostEqual(chamber["sound_speed_m_s"] / other["sound_speed_m_s"], 1.0, places=12)
        self.assertAlmostEqual(chamber["density_kg_m3"] / other["density_kg_m3"], 1.0, places=9)
        self.assertAlmostEqual(chamber["mean_mach_number"] / other["mean_mach_number"], 1.0, places=9)

    def test_sound_speed_factor_scales_frequencies_and_growth(self) -> None:
        """At constant pressure and geometry all times scale with the sound speed."""
        slow = dispatch_calculation(MODES, {"sound_speed_factor": 0.86})
        for a, b in zip(self.plain["modes"], slow["modes"]):
            self.assertAlmostEqual(b["frequency_hz"] / a["frequency_hz"], 0.86, places=9)
            self.assertAlmostEqual(b["growth_rate_s"] / a["growth_rate_s"], 0.86, places=8)

    def test_time_lag_and_distributed_combustion(self) -> None:
        driven = dispatch_calculation(MODES, {"response_model": "time_lag"})
        self.assertGreater(driven["least_stable"]["growth_rate_s"], self.plain["least_stable"]["growth_rate_s"])
        for kind in ("uniform", "vaporization"):
            spread = dispatch_calculation(MODES, {"combustion_distribution": kind})
            with self.subTest(kind=kind):
                self.assertEqual([mode["name"] for mode in spread["modes"]],
                                 [mode["name"] for mode in self.plain["modes"]])
                first = {mode["name"]: mode["growth_rate_s"] for mode in spread["modes"]}
                # Gas generated away from the face travels a shorter way: less mean flow, less damping of 1T.
                self.assertGreater(first["1T"], self.plain["least_stable"]["growth_rate_s"])

    def test_absorbers(self) -> None:
        for kind in ("helmholtz", "quarter_wave"):
            damped = dispatch_calculation(MODES, {"absorber_type": kind})
            with self.subTest(kind=kind):
                self.assertEqual(damped["modes_without_absorbers"], self.plain["modes"])
                rates = [mode["growth_rate_s"] for mode in damped["modes"]]
                self.assertEqual(len({round(rate, 3) for rate in rates}), len(rates))
                self.assertLess(damped["least_stable"]["growth_rate_s"], self.plain["least_stable"]["growth_rate_s"])
        resonator = damped["absorber"]["absorber"]
        speed = resonator["gas"]["sound_speed_m_s"]
        depth = resonator["length_m"] + resonator["end_correction_m"]
        first = next(mode for mode in self.plain["modes"] if mode["name"] == "1T")
        self.assertAlmostEqual(speed / (4.0 * depth) / first["rigid_frequency_hz"], 1.0, places=9)

    def test_combustion_inside_the_slot_is_moved_and_reported(self) -> None:
        spread = {"combustion_distribution": "vaporization", "absorber_type": "helmholtz"}
        result = dispatch_calculation(MODES, spread)
        self.assertIn("combustion_moved_out_of_slot", [warning["code"] for warning in result["warnings"]])
        clear = dispatch_calculation(MODES, {**spread, "combustion_distribution": "face"})
        self.assertNotIn("combustion_moved_out_of_slot", [warning["code"] for warning in clear["warnings"]])

    def test_modes_of_two_absorber_solutions_stay_distinct(self) -> None:
        """Newton's method alone took the second 2L mode to the first when the jet loss was applied."""
        modes = dispatch_calculation(MODES, {"absorber_type": "helmholtz", "absorber_amplitude_fraction": 0.01})["modes"]
        pairs = {(round(mode["frequency_hz"], 3), round(mode["growth_rate_s"], 3)) for mode in modes}
        self.assertEqual(len(pairs), len(modes))
        self.assertIn("2L-b", [mode["name"] for mode in modes])

    def test_injector_patterns_are_explained(self) -> None:
        """A post tuned to the chamber also resonates with radial patterns that do not propagate."""
        result = dispatch_calculation(MODES, {"response_model": "injection", "passage_length_m": 0.118})
        names = [mode["name"] for mode in result["modes"]]
        self.assertIn("1T1R-inj", names)
        self.assertIn("injector_patterns", [warning["code"] for warning in result["warnings"]])
        plain = dispatch_calculation(MODES, {})
        self.assertNotIn("injector_patterns", [warning["code"] for warning in plain["warnings"]])

    def test_injection_coupling(self) -> None:
        result = dispatch_calculation(MODES, {"response_model": "injection"})
        passage = result["passage"]
        self.assertAlmostEqual(passage["resonances"][0]["frequency_hz"], 850.0 / 0.14, places=8)
        matched = passage["matched_pressure_drop_pa"] / 7.0e6
        quiet = dispatch_calculation(MODES, {"response_model": "injection", "passage_drop_fraction": matched})
        self.assertAlmostEqual(quiet["passage"]["inlet_impedance_ratio"], 1.0, places=9)
        self.assertEqual(quiet["passage"]["resonances"], [])

    def test_travel_to_the_flame(self) -> None:
        """The travel time matters only where the propellant burns away from the face.

        Lags of several periods bring damped oscillations of their own; the count finds them all.
        """
        spread = {"response_model": "injection", "combustion_distribution": "uniform"}
        together = dispatch_calculation(MODES, spread)["modes"]
        travelling = dispatch_calculation(MODES, {**spread, "injection_axial_velocity_m_s": 40.0})["modes"]
        self.assertEqual(len(together), 4)
        orders = [mode["name"].split("-")[0] for mode in travelling]
        self.assertEqual([sum(name.startswith(kind) for name in orders) for kind in ("1T", "1R")], [12, 1])
        self.assertEqual(len(travelling), 31)
        self.assertLess(max(abs(mode["budget"]["closure"]) for mode in travelling), 1e-6)
        face = {"response_model": "injection", "injection_axial_velocity_m_s": 40.0}
        self.assertEqual(dispatch_calculation(MODES, face)["modes"],
                         dispatch_calculation(MODES, {"response_model": "injection"})["modes"])

    def test_refusals(self) -> None:
        cases = (
            {"sound_speed_factor": 2.0}, {"chamber_length_m": 100.0}, {"contraction_ratio": 1.0},
            {"convergent_half_angle_deg": 80.0}, {"combustion_distribution": "flame"},
            {"combustion_distribution": "uniform", "combustion_length_m": 1.0}, {"response_model": "random"},
            {"absorber_type": "baffle"}, {"absorber_type": "helmholtz", "absorber_count": 900},
            {"absorber_type": "quarter_wave", "absorber_end_correction_m": 0.5},
            {"maximum_frequency_hz": 1e6}, {"maximum_tangential_order": 9},
            {"response_model": "injection", "passage_flow_share": 1.2},
        )
        for payload in cases:
            with self.subTest(payload=payload), self.assertRaises(RocketPropulsionError):
                dispatch_calculation(MODES, payload)


class NeutralCurve(unittest.TestCase):
    def test_minimum_and_absorbers(self) -> None:
        bare = dispatch_calculation(NEUTRAL, {})["curves"]
        self.assertEqual([curve["mode"] for curve in bare], ["1T"])
        smallest = min(point["interaction_index"] for point in bare[0]["points"])
        self.assertEqual(bare[0]["minimum_interaction_index"], smallest)
        both = dispatch_calculation(NEUTRAL, {"absorber_type": "helmholtz"})["curves"]
        self.assertEqual([curve["chamber"] for curve in both], ["bare", "absorbers"])
        self.assertGreater(both[1]["minimum_interaction_index"], both[0]["minimum_interaction_index"])

    def test_neutral_point_is_neutral_in_the_mode_route(self) -> None:
        curve = dispatch_calculation(NEUTRAL, {})["curves"][0]
        modes = dispatch_calculation(MODES, {
            "response_model": "time_lag", "interaction_index": curve["minimum_interaction_index"],
            "sensitive_time_lag_s": curve["critical_time_lag_s"]})["modes"]
        first = next(mode for mode in modes if mode["name"] == "1T")
        self.assertLess(abs(first["growth_rate_s"]), 1e-4)


class NozzleAdmittance(unittest.TestCase):
    def test_compact_limit_and_passivity(self) -> None:
        result = dispatch_calculation(NOZZLE, {"tangential_order": 0})
        self.assertAlmostEqual(result["curve"][0]["real"] / result["compact_admittance"], 1.0, delta=5e-3)
        self.assertTrue(all(point["net_energy_flux"] > 0.0 for point in result["curve"]))
        self.assertLess(result["refinement_error"], 1e-5)

    def test_transverse_mode(self) -> None:
        result = dispatch_calculation(NOZZLE, {})
        radius = 0.05 * math.sqrt(3.0)
        self.assertAlmostEqual(result["cut_on_frequency_hz"], 1.8411837813406593 * 1200.0 / (2 * math.pi * radius),
                               places=8)
        self.assertLess(min(point["real"] for point in result["curve"]), 0.0)
        with self.assertRaises(DomainError):
            dispatch_calculation(NOZZLE, {"maximum_frequency_hz": 1e9})


class LimitCycle(unittest.TestCase):
    def test_two_modes(self) -> None:
        result = dispatch_calculation(CYCLE, {"growth_rates_s": [50.0, -300.0], "gamma": 1.2,
                                              "fundamental_frequency_hz": 1000.0})
        beta = 2.2 * 2.0 * math.pi * 1000.0 / 9.6
        self.assertAlmostEqual(result["amplitudes"][0], math.sqrt(15000.0) / beta, places=9)
        values = [point["pressure"] for point in result["waveform"]]
        self.assertAlmostEqual(max(values) - min(values), result["peak_to_peak"], delta=1e-3 * result["peak_to_peak"])

    def test_refusals(self) -> None:
        for payload in ({"growth_rates_s": []}, {"growth_rates_s": "50"}, {"growth_rates_s": [50.0, True]},
                        {"growth_rates_s": [50.0]}, {"growth_rates_s": [50.0, -60.0]},
                        {"growth_rates_s": [50.0, -300.0], "frequency_offsets_hz": [1.0]}):
            with self.subTest(payload=payload), self.assertRaises(RocketPropulsionError):
                dispatch_calculation(CYCLE, payload)


if __name__ == "__main__":
    unittest.main()
