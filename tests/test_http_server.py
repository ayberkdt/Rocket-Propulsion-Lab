"""End-to-end tests for the versioned HTTP response contract."""

from __future__ import annotations

import json
import os
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rocket_propulsion.api import routes
from rocket_propulsion.api.capabilities import SideraCapabilityProbe
from rocket_propulsion.api.server import RocketPropulsionHandler
from rocket_propulsion.integrations.contracts import SideraCapabilities
from rocket_propulsion.thermochemistry import finite_rate_available


def unavailable_fixture() -> SideraCapabilities:
    """A known terminal test record, independent of any installed Sidera version."""
    return SideraCapabilities("unavailable", None, False, False, False, (), False, False, False)


def finished_probe(probe: SideraCapabilityProbe) -> dict:
    """Wait only for a controlled test worker, with a finite failure deadline."""
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        result = probe.snapshot()
        if result["probe_complete"]:
            return result
        time.sleep(.005)
    raise AssertionError("Controlled capability probe did not terminate.")


class CapabilityProbeAttacks(unittest.TestCase):
    def test_concurrent_polling_starts_one_inspection_and_preserves_unknown(self):
        release = threading.Event()
        inspector = Mock(side_effect=lambda: (release.wait(10), unavailable_fixture())[1])
        probe = SideraCapabilityProbe(inspector)
        try:
            with ThreadPoolExecutor(max_workers=8) as pool:
                responses = list(pool.map(lambda _: probe.snapshot(), range(24)))
            self.assertTrue(all(row["status"] == "checking" for row in responses))
            self.assertTrue(all("constant_burn_exact" not in row for row in responses))
        finally:
            release.set()
        terminal = finished_probe(probe)
        self.assertEqual(terminal["status"], "unavailable")
        for _ in range(5):
            self.assertEqual(probe.snapshot(), terminal)
        self.assertEqual(inspector.call_count, 1)

    def test_native_inspection_failure_is_cached_without_support_claim(self):
        inspector = Mock(side_effect=RuntimeError("native initialization failed"))
        probe = SideraCapabilityProbe(inspector)
        terminal = finished_probe(probe)
        self.assertEqual(terminal["status"], "incompatible")
        self.assertFalse(terminal["constant_burn_exact"])
        self.assertIn("native initialization failed", terminal["reason"])
        self.assertEqual(probe.snapshot(), terminal)
        self.assertEqual(inspector.call_count, 1)

    def test_worker_start_failure_is_a_terminal_record(self):
        probe = SideraCapabilityProbe(unavailable_fixture)
        with patch("rocket_propulsion.api.capabilities.Thread.start", side_effect=RuntimeError("no worker")):
            terminal = probe.snapshot()
        self.assertTrue(terminal["probe_complete"])
        self.assertEqual(terminal["status"], "incompatible")

    def test_optional_import_system_exit_cannot_leave_a_dead_worker_checking(self):
        probe = SideraCapabilityProbe(Mock(side_effect=SystemExit(7)))
        terminal = finished_probe(probe)
        self.assertEqual(terminal["status"], "incompatible")
        self.assertIn("SystemExit", terminal["reason"])


class QuietHandler(RocketPropulsionHandler):
    """Avoid request-log noise in the test output."""

    def log_message(self, message_format: str, *args: object) -> None:
        pass


class HttpContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2.0)

    def post(
        self, path: str, payload: object, *, timeout: float = 2.0
    ) -> tuple[int, dict[str, object]]:
        request = Request(
            self.base_url + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error)

    def test_success_has_data_and_model_metadata(self) -> None:
        status, body = self.post(
            "/api/v1/isentropic", {"input_kind": "mach", "value": 2.0}
        )
        self.assertEqual(status, 200)
        self.assertAlmostEqual(body["data"]["mach"], 2.0)
        self.assertEqual(body["meta"]["model"], "perfect-gas isentropic relations")
        self.assertIn("assumptions", body["meta"])
        self.assertIn("units", body["meta"])

    def test_invalid_field_has_stable_error_contract(self) -> None:
        status, body = self.post(
            "/api/v1/normal-shock", {"upstream_mach": "not-a-number"}
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["code"], "invalid_input")
        self.assertEqual(body["error"]["field"], "upstream_mach")
        self.assertIn("message", body["error"])

    def test_wall_transport_and_tube_observation_over_http(self) -> None:
        status, catalog = self.post("/api/v1/wall-transport", {})
        self.assertEqual(status, 200, catalog)
        self.assertEqual(len(catalog["data"]["catalog"]), 5)
        status, tube = self.post("/api/v1/variable-wall-tube", {"cells": 8, "sample_positions_m": [1.12]})
        self.assertEqual(status, 200, tube)
        self.assertEqual(tube["data"]["observations"][0]["x_m"], 1.12)
        self.assertGreater(tube["data"]["pressure_drop_pa"], 0.0)

    def test_duct_inverse_over_http_requires_branch_and_preserves_choking_margin(self) -> None:
        key = "stagnation_temperature_deficit_fraction"
        status, forward = self.post("/api/v1/duct-flow", {"model": "rayleigh", "mach": 2.0})
        self.assertEqual(status, 200, forward)
        deficit = forward["data"][key]
        request = {"model": "rayleigh", "input_kind": key, "value": deficit}
        status, rejected = self.post("/api/v1/duct-flow", request)
        self.assertEqual(status, 400, rejected)
        status, inverse = self.post("/api/v1/duct-flow", request | {"branch": "supersonic"})
        self.assertEqual(status, 200, inverse)
        self.assertAlmostEqual(inverse["data"]["mach"], 2.0, places=13)
        self.assertAlmostEqual(inverse["data"][key], deficit, places=14)
        self.assertEqual(inverse["meta"]["units"][key], "1")

    @unittest.skipUnless(os.environ.get("RPLAB_CEA_EXECUTABLE"), "NASA CEA CLI is not configured.")
    def test_cea_tv_over_http(self) -> None:
        status, capabilities = self.post("/api/v1/chemistry-capabilities", {})
        self.assertEqual(status, 200)
        self.assertTrue(capabilities["data"]["providers"][1]["available"])
        self.assertIn("TV", capabilities["data"]["providers"][1]["supports"])
        status, body = self.post(
            "/api/v1/equilibrium",
            {
                "provider": "cea",
                "problem_type": "TV",
                "reactants": {"N2": 1.0},
                "temperature_k": 750.0,
                "volume_m3": 8.31446261815324 * 750 / 200_000,
            },
            timeout=20.0,
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["data"]["problem_type"], "TV")
        self.assertAlmostEqual(body["data"]["pressure_pa"], 200_000.0, delta=200.0)
        self.assertLess(body["data"]["residuals"]["volume_relative"], 0.001)
        self.assertEqual(body["meta"]["units"]["volume_m3"], "m³")

    def test_multistream_combustion_over_http(self) -> None:
        request = {
            "pressure_pa": 101325,
            "streams": [
                {"composition": {"CH4": 1.0}, "mass_kg": 0.016, "temperature_k": 320},
                {"composition": {"O2": 0.23, "N2": 0.77}, "basis": "mass",
                 "mass_kg": 0.29, "temperature_k": 520},
            ],
        }
        status, forward = self.post("/api/v1/combustion", request | {"outlet_temperature_k": 1600})
        self.assertEqual(status, 200, forward)
        heat = forward["data"]["heat_transfer_j"]
        status, inverse = self.post("/api/v1/combustion", request | {"heat_transfer_j": heat})
        self.assertEqual(status, 200, inverse)
        self.assertAlmostEqual(inverse["data"]["products"]["temperature_k"], 1600, places=6)
        self.assertLess(inverse["data"]["residuals"]["energy_relative"], 5e-10)
        self.assertEqual(inverse["meta"]["units"]["heat_transfer_j_kg_inlet"], "J/kg")

    @unittest.skipUnless(finite_rate_available(), "Cantera 3.2 kinetics extra is not installed.")
    def test_finite_rate_reactor_over_http(self) -> None:
        status, body = self.post("/api/v1/combustion/finite-rate", {
            "composition": {"AR": 1.0},
            "temperature_k": 500,
            "pressure_pa": 100000,
            "sample_times_s": [0.01, 0.03],
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["data"]["provider"], "Cantera")
        self.assertEqual(body["data"]["states"][-1]["time_s"], 0.03)
        self.assertEqual(body["meta"]["units"]["time_s"], "s")

    def test_thermally_perfect_nozzle_over_http(self) -> None:
        status, body = self.post("/api/v1/nozzle-flow", {
            "composition": {"N2": 0.8, "O2": 0.2},
            "stations": [
                {"x_m": 0.0, "area_m2": 0.02},
                {"x_m": 0.1, "area_m2": 0.01},
                {"x_m": 0.4, "area_m2": 0.03},
            ],
            "stagnation_temperature_k": 1500.0,
            "stagnation_pressure_pa": 200_000.0,
            "back_pressure_pa": 145_000.0,
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["data"]["regime"], "internal_normal_shock")
        self.assertAlmostEqual(body["data"]["exit"]["pressure_pa"], 145_000.0, places=5)
        self.assertLess(body["data"]["shock"]["momentum_relative_residual"], 2.0e-9)
        self.assertIn("NASA-TP-2002-211556", body["meta"]["references"])
        self.assertEqual(body["record"]["model"]["id"], "nozzle-flow")

    def test_frozen_state_inverse_over_http(self) -> None:
        gas = {"composition": {"N2": 0.75, "CO2": 0.25}}
        status, forward = self.post(
            "/api/v1/frozen-gas-state", gas | {"temperature_k": 1200, "pressure_pa": 2e5},
        )
        self.assertEqual(status, 200, forward)
        state = forward["data"]
        status, inverse = self.post(
            "/api/v1/frozen-gas-state", gas | {
                "input_pair": "DS", "density_kg_m3": state["density_kg_m3"],
                "entropy_j_kg_k": state["entropy_j_kg_k"],
            },
        )
        self.assertEqual(status, 200, inverse)
        self.assertAlmostEqual(inverse["data"]["temperature_k"], 1200.0, places=6)
        self.assertEqual(inverse["meta"]["units"]["chemical_potential_j_mol"], "J/mol")

    def test_entropy_and_volume_equilibrium_over_http(self) -> None:
        gas = {"reactants": {"N2": 1}, "volume_m3": 0.05}
        status, reference = self.post(
            "/api/v1/equilibrium", gas | {"problem_type": "TV", "temperature_k": 500},
        )
        self.assertEqual(status, 200, reference)
        status, solved = self.post(
            "/api/v1/equilibrium", gas | {
                "problem_type": "SV", "target_entropy_j_k": reference["data"]["entropy_j_k"],
            },
        )
        self.assertEqual(status, 200, solved)
        self.assertAlmostEqual(solved["data"]["temperature_k"], 500, places=6)
        self.assertLess(solved["data"]["optimality"]["chemical_stationarity_rt"], 5e-10)

    def test_unknown_route_is_structured_not_found(self) -> None:
        status, body = self.post("/api/v1/not-real", {})
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["code"], "unknown_route")

    def test_sidera_capabilities_eventually_complete_without_blocking_requests(self) -> None:
        deadline = time.monotonic() + 20
        while True:
            with urlopen(
                self.base_url + "/api/v1/integrations/sidera/capabilities", timeout=2.0
            ) as response:
                body = json.load(response)
            self.assertEqual(response.status, 200)
            if body["data"]["status"] != "checking":
                break
            self.assertFalse(body["data"]["probe_complete"])
            self.assertNotIn("constant_burn_exact", body["data"])
            if time.monotonic() >= deadline:
                self.fail("Sidera probe did not complete within the test observation window.")
            time.sleep(.01)
        self.assertIn(body["data"]["status"], {"unavailable", "incompatible", "supported"})
        self.assertTrue(body["data"]["probe_complete"])
        self.assertEqual(body["meta"]["model"], "Sidera public finite-burn capability probe")

    def test_slow_optional_import_cannot_hold_http_response(self):
        release = threading.Event()
        inspector = Mock(side_effect=lambda: (release.wait(10), unavailable_fixture())[1])
        probe = SideraCapabilityProbe(inspector)
        try:
            with patch.object(routes, "_SIDERA_CAPABILITY_PROBE", probe):
                with urlopen(self.base_url + "/api/v1/integrations/sidera/capabilities",
                             timeout=2.0) as response:
                    body = json.load(response)
                self.assertEqual(response.status, 200)
                self.assertEqual(body["data"]["status"], "checking")
                self.assertFalse(body["data"]["probe_complete"])
                self.assertNotIn("constant_burn_exact", body["data"])
                release.set()
                finished_probe(probe)
                with urlopen(self.base_url + "/api/v1/integrations/sidera/capabilities",
                             timeout=2.0) as response:
                    completed = json.load(response)["data"]
                self.assertTrue(completed["probe_complete"])
                self.assertEqual(completed["status"], "unavailable")
                self.assertEqual(inspector.call_count, 1)
        finally:
            release.set()
            finished_probe(probe)

    def test_browser_contains_standalone_burn_workbench(self) -> None:
        with urlopen(self.base_url + "/", timeout=2.0) as response:
            html = response.read().decode("utf-8")
        self.assertIn('id="burn-form"', html)
        self.assertIn('id="burn-sidera"', html)
        self.assertIn('id="burn-mass-chart"', html)
        self.assertIn('name="profile_mode"', html)
        self.assertIn('id="burn-thrust-chart"', html)
        self.assertIn('id="sidera-mode"', html)

    def test_burn_provider_and_simulation_over_http(self) -> None:
        status, point_body = self.post(
            "/api/v1/engine-operating-point",
            {
                "family": "monopropellant",
                "delivered_thrust_n": 980.665,
                "system_specific_impulse_s": 100.0,
                "chamber_pressure_pa": 1_000_000.0,
                "propellant_key": "hydrazine",
            },
        )
        self.assertEqual(status, 200)
        status, burn_body = self.post(
            "/api/v1/burn/simulate",
            {
                "definition": {
                    "name": "HTTP burn",
                    "initial_mass_kg": 1000.0,
                    "protected_dry_mass_kg": 800.0,
                    "maximum_duration_s": 10.0,
                    "target": {"kind": "duration", "value": 1.0},
                    "tanks": [
                        {
                            "tank_id": "propellant",
                            "propellant_key": "hydrazine",
                            "role": "monopropellant",
                            "loaded_mass_kg": 100.0,
                            "reserve_mass_kg": 10.0,
                        }
                    ],
                },
                "operating_point": point_body["data"],
            },
        )
        self.assertEqual(status, 200)
        self.assertAlmostEqual(burn_body["data"]["summary"]["final_mass_kg"], 999.0)

        status, profile_body = self.post(
            "/api/v1/burn/simulate",
            {
                "definition": {
                    "name": "HTTP profile",
                    "initial_mass_kg": 1000.0,
                    "protected_dry_mass_kg": 800.0,
                    "maximum_duration_s": 10.0,
                    "target": {"kind": "duration", "value": 3.0},
                    "tanks": [
                        {
                            "tank_id": "propellant",
                            "propellant_key": "hydrazine",
                            "role": "monopropellant",
                            "loaded_mass_kg": 100.0,
                            "reserve_mass_kg": 10.0,
                        }
                    ],
                },
                "operating_point": point_body["data"],
                "schedule": {
                    "segments": [
                        {
                            "duration_s": 2.0,
                            "start_throttle": 0.0,
                            "end_throttle": 1.0,
                            "phase": "ramp-up",
                        },
                        {
                            "duration_s": 1.0,
                            "start_throttle": 1.0,
                            "end_throttle": 1.0,
                            "phase": "steady",
                        },
                    ]
                },
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(profile_body["data"]["schema"], "rocket_propulsion_burn_v2")
        self.assertAlmostEqual(
            profile_body["data"]["summary"]["consumed_propellant_kg"], 2.0
        )


if __name__ == "__main__":
    unittest.main()
