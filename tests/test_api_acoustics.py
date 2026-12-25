"""HTTP routes for chamber acoustics: consistency with the library, options and refusals."""

from __future__ import annotations

import cmath
import json
import math
import random
import unittest
from pathlib import Path

from rocket_propulsion.api.routes import ROUTE_METADATA, dispatch_calculation
from rocket_propulsion.core.errors import DomainError, RocketPropulsionError

ROOT = Path(__file__).resolve().parents[1]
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


def named(result: dict, name: str) -> dict:
    return next(mode for mode in result["modes"] if mode["name"] == name)


def codes(result: dict) -> list[str]:
    return [warning["code"] for warning in result["warnings"]]


class LayeredGas(unittest.TestCase):
    """The gas between the injector and the end of the flame."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.uniform = dispatch_calculation(MODES, {"combustion_distribution": "uniform", "propellant_enthalpy": "injected"})
        cls.layered = dispatch_calculation(MODES, {"gas_profile": "layered"})

    def test_the_cold_layer_lowers_the_transverse_modes(self) -> None:
        for name in ("1T", "1T1L"):
            with self.subTest(mode=name):
                self.assertLess(named(self.layered, name)["frequency_hz"], 0.96 * named(self.uniform, name)["frequency_hz"])
                self.assertAlmostEqual(named(self.layered, name)["uniform_gas_frequency_hz"],
                                       named(self.uniform, name)["rigid_frequency_hz"], places=6)
        for mode in self.layered["modes"]:
            self.assertLess(mode["rigid_frequency_hz"], mode["uniform_gas_frequency_hz"])

    def test_profile_runs_from_the_propellant_to_the_burned_gas(self) -> None:
        self.assertIsNone(self.uniform["gas_profile"])
        profile, chamber = self.layered["gas_profile"], self.layered["chamber"]
        self.assertEqual((profile[0]["position_m"], profile[0]["burned_fraction"]), (0.0, 0.0))
        self.assertAlmostEqual(profile[-1]["position_m"], 0.15, places=12)
        self.assertEqual(profile[-1]["density_kg_m3"], chamber["density_kg_m3"])
        methane = dispatch_calculation("/api/v1/real-fluid", {
            "fluid": "methane", "temperature_k": 250.0, "pressure_pa": 7.0e6})["state"]
        self.assertAlmostEqual(profile[0]["density_kg_m3"] / methane["density_kg_m3"], 1.0, places=9)

    def test_warnings_follow_the_propellants(self) -> None:
        severity = {item["code"]: item["severity"] for item in self.uniform["warnings"]}
        self.assertEqual(severity["uniform_gas"], "warning")
        self.assertNotIn("uniform_gas", codes(self.layered))
        liquid = {"propellant_pair": "LOX_RP1"}
        both = dispatch_calculation(MODES, {**liquid, "gas_profile": "layered"})
        self.assertIn("no_unburned_gas", codes(both))
        plain = dispatch_calculation(MODES, {**liquid, "combustion_distribution": "uniform", "combustion_planes": 20})
        self.assertEqual({item["code"]: item["severity"] for item in plain["warnings"]}["uniform_gas"], "info")
        for a, b in zip(both["modes"], plain["modes"], strict=True):
            self.assertAlmostEqual(a["frequency_hz"] / b["frequency_hz"], 1.0, places=9)
            self.assertAlmostEqual(a["growth_rate_s"] / b["growth_rate_s"], 1.0, places=7)

    def test_a_table_replaces_the_model(self) -> None:
        """Only ratios to the last row count, so a table in other units of flow gives the same chamber."""
        rows = [[row["position_m"], row["burned_fraction"], 2.0 * row["density_kg_m3"], row["sound_speed_m_s"],
                 300.0 * row["velocity_ratio"]] for row in self.layered["gas_profile"]]
        table = dispatch_calculation(MODES, {"gas_profile": "table", "gas_table": rows})
        for a, b in zip(self.layered["modes"], table["modes"], strict=True):
            self.assertAlmostEqual(b["frequency_hz"] / a["frequency_hz"], 1.0, delta=5e-4)
            self.assertAlmostEqual(b["growth_rate_s"] / a["growth_rate_s"], 1.0, delta=5e-3)
        self.assertEqual(table["gas_profile"][-1]["density_kg_m3"], table["chamber"]["density_kg_m3"])

    def test_a_stated_gas_equals_its_equation_of_state(self) -> None:
        """Apart from its enthalpy, which density and sound speed do not give."""
        first = self.layered["gas_profile"][0]
        stated = dispatch_calculation(MODES, {
            "gas_profile": "layered", "fuel_state": "stated", "fuel_density_kg_m3": first["density_kg_m3"],
            "fuel_sound_speed_m_s": first["sound_speed_m_s"]})
        stored = dispatch_calculation(MODES, {"gas_profile": "layered", "propellant_enthalpy": "storage"})
        for a, b in zip(stored["modes"], stated["modes"], strict=True):
            self.assertAlmostEqual(b["frequency_hz"] / a["frequency_hz"], 1.0, places=9)
        self.assertIn("stated_gas_enthalpy", codes(stated))
        self.assertNotIn("stated_gas_enthalpy", codes(stored))

    def test_burned_and_unburned_gas_start_from_one_state(self) -> None:
        """Finding D-16 of the 2026-12 audit: the burned gas used the stored liquids, the cold gas its own temperature."""
        for pair, temperature, warmer in (("LOX_LH2", 95.0, (15.0, 45.0)), ("LOX_CH4", 250.0, (18.0, 26.0))):
            fields = {"gas_profile": "layered", "propellant_pair": pair, "fuel_temperature_k": temperature}
            injected, stored = (dispatch_calculation(MODES, {**fields, "propellant_enthalpy": basis})["chamber"]
                                for basis in ("injected", "storage"))
            with self.subTest(pair=pair):
                self.assertEqual(dispatch_calculation(MODES, fields)["chamber"], injected)
                self.assertEqual(stored["propellant_enthalpy_rise_j_kg"], 0.0)
                self.assertGreater(injected["propellant_enthalpy_rise_j_kg"], 1e5)
                self.assertTrue(warmer[0] < injected["temperature_k"] - stored["temperature_k"] < warmer[1])
                self.assertTrue(1.003 < injected["sound_speed_m_s"] / stored["sound_speed_m_s"] < 1.011)
        # Requests for uniform gas keep the numbers of earlier versions.
        plain = dispatch_calculation(MODES, {})
        self.assertEqual(plain["chamber"], dispatch_calculation(MODES, {"propellant_enthalpy": "storage"})["chamber"])
        # A liquid fuel counts as stored.
        self.assertEqual(dispatch_calculation(MODES, {"gas_profile": "layered", "propellant_pair": "LOX_RP1"})[
            "chamber"]["propellant_enthalpy_rise_j_kg"], 0.0)

    def test_a_liquid_fuel_that_boils_fills_the_chamber_with_its_vapor(self) -> None:
        fields = {"gas_profile": "layered", "maximum_tangential_order": 1}
        vapor = dispatch_calculation(MODES, {**fields, "fuel_state": "vapor"})
        first = vapor["gas_profile"][0]
        gas = dispatch_calculation(MODES, {**fields, "fuel_state": "stated", "fuel_density_kg_m3": first["density_kg_m3"],
                                           "fuel_sound_speed_m_s": first["sound_speed_m_s"]})
        stored = dispatch_calculation(MODES, {**fields, "fuel_state": "vapor", "propellant_enthalpy": "storage"})
        for one, two in zip(stored["modes"], gas["modes"], strict=True):
            self.assertEqual(one["name"], two["name"])
            for name in ("frequency_hz", "growth_rate_s"):
                self.assertAlmostEqual(one[name], two[name], delta=1e-11 * one["frequency_hz"])
        liquid = dispatch_calculation(MODES, {**fields, "fuel_state": "liquid"})
        lowest = [min(mode["frequency_hz"] for mode in result["modes"] if mode["name"] == "1T") for result in (vapor, liquid)]
        self.assertLess(lowest[0], 0.9 * lowest[1])
        self.assertIn("vapor", next(w for w in liquid["warnings"] if w["code"] == "no_unburned_gas")["message"])

    def test_absorbers_keep_the_layers(self) -> None:
        for position in (0.005, 0.10):
            damped = dispatch_calculation(MODES, {
                "gas_profile": "layered", "absorber_type": "helmholtz", "absorber_position_m": position})
            with self.subTest(position=position):
                self.assertEqual(damped["modes_without_absorbers"], self.layered["modes"])
                self.assertIn("combustion_moved_out_of_slot", codes(damped))
                tangential = [mode for mode in damped["modes"] if mode["name"] in ("1T", "1T-a", "1T-b")]
                self.assertLess(max(mode["growth_rate_s"] for mode in tangential),
                                named(self.layered, "1T")["growth_rate_s"] - 300.0)
        # Absorbers tuned to the mode of the layered chamber, not to that of a uniform one.
        resonator = damped["absorber"]["absorber"]
        speed, area = resonator["gas"]["sound_speed_m_s"], math.pi * 0.003 ** 2
        tuned = speed / (2.0 * math.pi) * math.sqrt(area / (0.013 * resonator["cavity_volume_m3"]))
        self.assertAlmostEqual(tuned / named(self.layered, "1T")["rigid_frequency_hz"], 1.0, places=9)

    def test_fixed_flame_temperature_damps(self) -> None:
        fixed = dispatch_calculation(MODES, {"gas_profile": "layered", "flame_temperature": "fixed"})
        for a, b in zip(self.layered["modes"], fixed["modes"], strict=True):
            self.assertLess(b["growth_rate_s"], a["growth_rate_s"])
        self.assertIn("constant_burning_rate", codes(fixed))

    def test_refusals(self) -> None:
        rows = [[0.0, 0.0, 70.0, 380.0, 4.0], [0.1, 1.0, 5.0, 1270.0, 250.0]]
        cases = (
            ({"gas_profile": "mixed"}, "gas_profile"), ({"gas_profile": "layered", "combustion_distribution": "face"},
                                                        "combustion_distribution"),
            ({"gas_profile": "layered", "fuel_temperature_k": 120.0}, "fuel_temperature_k"),
            ({"gas_profile": "layered", "fuel_state": "plasma"}, "fuel_state"),
            ({"gas_profile": "layered", "propellant_pair": "LOX_RP1", "fuel_state": "gas"}, "fuel_state"),
            ({"gas_profile": "layered", "fuel_state": "stated"}, "fuel_density_kg_m3"),
            ({"gas_profile": "layered", "combustion_planes": 2}, "combustion_planes"),
            ({"gas_profile": "table"}, "gas_table"), ({"gas_profile": "table", "gas_table": rows[:1]}, "gas_table"),
            ({"gas_profile": "table", "gas_table": [rows[1], rows[0]]}, "gas_table"),
            ({"gas_profile": "table", "gas_table": [rows[0], [0.5, *rows[1][1:]]]}, "gas_table"),
            ({"gas_profile": "table", "gas_table": [rows[0], [*rows[1][:4], True]]}, "gas_table"),
            ({"flame_temperature": "cold"}, "flame_temperature"),
        )
        for payload, field in cases:
            with self.subTest(payload=payload), self.assertRaises(RocketPropulsionError) as caught:
                dispatch_calculation(MODES, payload)
            self.assertEqual(caught.exception.field, field)


class Responses(unittest.TestCase):
    """Vaporization, tables and gas posts."""

    def test_vaporization_drives(self) -> None:
        plain = dispatch_calculation(MODES, {"gas_profile": "layered"})
        spray = dispatch_calculation(MODES, {"gas_profile": "layered", "response_model": "vaporization",
                                             "vaporization_half_life_s": 2.0e-4})
        self.assertGreater(named(spray, "1T")["growth_rate_s"], named(plain, "1T")["growth_rate_s"] + 100.0)

    def test_a_table_of_the_time_lag_gives_its_modes(self) -> None:
        index, lag = 0.6, 1.5e-4
        rows = []
        for frequency in range(1200, 6001, 200):
            angle = 2.0 * math.pi * frequency * lag
            real, imaginary = index * (1.0 - math.cos(angle)), index * math.sin(angle)
            rows.append([frequency, math.hypot(real, imaginary), math.degrees(math.atan2(imaginary, real))])
        formula = dispatch_calculation(MODES, {"response_model": "time_lag"})
        table = dispatch_calculation(MODES, {"response_model": "table", "response_table": rows})
        self.assertIn("table_fit", codes(table))
        self.assertNotIn("growth_sign_open", codes(table))
        self.assertTrue(all(mode["growth_rate_error_s"] is None for mode in formula["modes"]))
        self.assertTrue(all(0.0 < mode["growth_rate_error_s"] < 10.0 for mode in table["modes"]))
        for name in ("1T", "1L"):
            with self.subTest(mode=name):
                self.assertAlmostEqual(named(table, name)["frequency_hz"], named(formula, name)["frequency_hz"], delta=1.0)
                self.assertAlmostEqual(named(table, name)["growth_rate_s"], named(formula, name)["growth_rate_s"], delta=5.0)
        # Propellant that burns at the face feels the same pressure either way.
        face = dispatch_calculation(MODES, {"response_model": "table", "response_table": rows, "response_pressure": "face"})
        self.assertAlmostEqual(named(face, "1T")["growth_rate_s"], named(table, "1T")["growth_rate_s"], delta=1e-3)

    def test_a_table_does_not_speak_for_what_it_does_not_cover(self) -> None:
        rows = [[frequency, 0.4, -0.05 * frequency] for frequency in range(300, 3001, 100)]
        result = dispatch_calculation(MODES, {"response_model": "table", "response_table": rows})
        self.assertIn("outside_table", codes(result))
        self.assertIn("fast_decay_not_sought", codes(result))

    def test_scatter_of_a_table_leaves_an_error(self) -> None:
        """Two halves of one noisy table give growth rates that differ as their errors say."""
        source, index, lag = random.Random(1), 0.45, 1.2e-4
        rows = []
        for frequency in range(500, 6001, 50):
            value = index * (1.0 - cmath.exp(-2j * math.pi * frequency * lag))
            rows.append([frequency, abs(value) * (1.0 + source.gauss(0.0, 0.06)),
                         math.degrees(cmath.phase(value) + source.gauss(0.0, 0.06))])
        exact = dispatch_calculation(MODES, {"response_model": "time_lag", "interaction_index": index,
                                             "sensitive_time_lag_s": lag})
        for part in (rows[::2], rows[1::2]):
            result = dispatch_calculation(MODES, {"response_model": "table", "response_table": part})
            self.assertEqual([mode["name"] for mode in result["modes"]], [mode["name"] for mode in exact["modes"]])
            self.assertIn("growth_sign_open", codes(result))
            for mode, true in zip(result["modes"], exact["modes"]):
                with self.subTest(mode=mode["name"]):
                    self.assertGreater(mode["growth_rate_error_s"], 2.0)
                    self.assertLess(abs(mode["growth_rate_s"] - true["growth_rate_s"]), 3.0 * mode["growth_rate_error_s"])

    def test_common_errors_are_what_a_changed_table_does(self) -> None:
        """A gain, an angle or a delay that is wrong in every line moves the growth rates by the stated errors.

        The changed table is fitted again, and the fit of a turned table differs a little from the turned fit. The comparison is therefore
        with the largest effect that a change of this size can have, not with the part of it that reaches the growth rate.
        """
        def rows(gain: float = 0.0, phase: float = 0.0, delay: float = 0.0) -> list[list[float]]:
            found = []
            for frequency in range(500, 6001, 50):
                turn = 2j * math.pi * frequency
                value = 0.45 * (1.0 - cmath.exp(-turn * 1.2e-4)) * (1.0 + gain) * cmath.exp(1j * phase - turn * delay)
                found.append([frequency, abs(value), math.degrees(cmath.phase(value))])
            return found

        def modes(table: list[list[float]], **errors: float) -> list[dict[str, object]]:
            return dispatch_calculation(MODES, {"response_model": "table", "response_table": table, **errors})["modes"]

        sizes = {"gain": 0.02, "phase": math.radians(1.0), "delay": 2.0e-6}
        stated = modes(rows(), table_common_gain_error=0.02, table_common_phase_error_deg=1.0, table_common_delay_error_s=2.0e-6)
        for name, size in sizes.items():
            more, less = (modes(rows(**{name: sign * size})) for sign in (1.0, -1.0))
            for mode, up, down in zip(stated, more, less, strict=True):
                errors = mode["growth_rate_common_errors_s"]
                largest = math.hypot(errors["gain"] / sizes["gain"], errors["phase"] / sizes["phase"]) * size
                if name == "delay":
                    largest *= 2.0 * math.pi * mode["frequency_hz"]
                with self.subTest(name, mode=mode["name"]):
                    self.assertAlmostEqual(errors[name], 0.5 * abs(up["growth_rate_s"] - down["growth_rate_s"]), delta=0.04 * largest)
        self.assertGreater(max(mode["growth_rate_common_errors_s"]["delay"] for mode in stated), 10.0)
        for mode in stated:
            parts = [mode["growth_rate_error_s"], *mode["growth_rate_common_errors_s"].values()]
            self.assertAlmostEqual(mode["growth_rate_total_error_s"], math.hypot(*parts), places=9)

    def test_gas_posts(self) -> None:
        chamber = {"gas_profile": "layered", "oxidizer_state": "gas", "response_model": "gas_post",
                   "post_diameter_m": 0.02}
        result = dispatch_calculation(MODES, chamber)
        post = result["gas_post"]
        self.assertIsNone(result["passage"])
        ratio = result["chamber"]["oxidizer_fuel_ratio"]
        alone = dispatch_calculation("/api/v1/injection/gas-post", {
            "post_diameter_m": 0.02, "mass_flow_kg_s": result["chamber"]["mass_flow_kg_s"] * ratio / (1.0 + ratio),
            "total_mass_flow_kg_s": result["chamber"]["mass_flow_kg_s"]})
        self.assertAlmostEqual(post["mach_number"], alone["mach_number"], places=12)
        for a, b in zip(post["resonances"], alone["modes"], strict=True):
            self.assertAlmostEqual(a["frequency_hz"] / b["frequency_hz"], 1.0, places=12)
            self.assertAlmostEqual(a["growth_rate_s"] / b["growth_rate_s"], 1.0, places=12)
        open_end = dispatch_calculation(MODES, {**chamber, "post_inlet": "plenum"})["gas_post"]
        self.assertAlmostEqual(open_end["resonances"][0]["frequency_hz"] / post["resonances"][0]["frequency_hz"], 2.0, places=9)

    def test_refusals(self) -> None:
        rows = [[1000.0 * k, 0.5, 0.0] for k in range(1, 7)]
        gas = {"response_model": "gas_post", "oxidizer_state": "gas", "post_diameter_m": 0.02}
        cases = (
            ({"response_model": "table"}, "response_table"), ({"response_model": "table", "response_table": rows[:3]}, "response_table"),
            ({"response_model": "table", "response_table": rows[::-1]}, "response_table"),
            ({"response_model": "table", "response_table": rows, "response_pressure": "wall"}, "response_pressure"),
            ({"response_model": "vaporization", "vapor_pressure_ratio": 1.0}, "vapor_pressure_ratio"),
            ({"response_model": "gas_post"}, "oxidizer_state"), ({**gas, "post_diameter_m": 0.002}, "post_diameter_m"),
            ({**gas, "post_inlet": "valve"}, "post_inlet"), ({**gas, "post_propellant": "water"}, "post_propellant"),
            ({**gas, "oxidizer_state": "stated", "oxidizer_density_kg_m3": 10.0, "oxidizer_sound_speed_m_s": 300.0},
             "oxidizer_sound_speed_m_s"),
        )
        for payload, field in cases:
            with self.subTest(payload=payload), self.assertRaises(RocketPropulsionError) as caught:
                dispatch_calculation(MODES, payload)
            self.assertEqual(caught.exception.field, field)


class NeutralCurve(unittest.TestCase):
    def test_minimum_and_absorbers(self) -> None:
        bare = dispatch_calculation(NEUTRAL, {})["curves"]
        self.assertEqual([curve["mode"] for curve in bare], ["1T"])
        smallest = min(point["interaction_index"] for point in bare[0]["points"])
        self.assertLess(bare[0]["minimum_interaction_index"], smallest)
        self.assertTrue(bare[0]["minimum_inside_range"])
        # The smallest index is sought between the points, so that their number does not matter.
        many = dispatch_calculation(NEUTRAL, {"points": 201})["curves"][0]
        self.assertAlmostEqual(bare[0]["minimum_interaction_index"] / many["minimum_interaction_index"], 1.0, places=6)
        self.assertAlmostEqual(min(point["interaction_index"] for point in many["points"])
                               / many["minimum_interaction_index"], 1.0, places=3)
        both = dispatch_calculation(NEUTRAL, {"absorber_type": "helmholtz"})["curves"]
        self.assertEqual([curve["chamber"] for curve in both], ["bare", "absorbers"])
        self.assertGreater(both[1]["minimum_interaction_index"], both[0]["minimum_interaction_index"])

    def test_the_uniform_model_overstates_the_margin(self) -> None:
        uniform = dispatch_calculation(NEUTRAL, {})["curves"][0]["minimum_interaction_index"]
        layered = dispatch_calculation(NEUTRAL, {"gas_profile": "layered"})["curves"][0]["minimum_interaction_index"]
        self.assertLess(layered, 0.95 * uniform)

    def test_the_guide_quotes_these_indices(self) -> None:
        guide = " ".join((ROOT / "docs" / "ACOUSTIC_STABILITY.md").read_text("utf-8").split())
        for text, request in (("`n > {:.3f}` in uniform hot gas", {}), ("`n > {:.3f}` with cold methane", {"gas_profile": "layered"}),
                              ("uniform chamber needs `n > {:.3f}`", {"absorber_type": "helmholtz"})):
            with self.subTest(request=request):
                curves = dispatch_calculation("/api/v1/acoustics/neutral-curve", request)["curves"]
                self.assertIn(text.format(curves[-1]["minimum_interaction_index"]), guide)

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
