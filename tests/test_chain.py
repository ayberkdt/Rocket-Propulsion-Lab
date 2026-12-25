"""The chain of calculators from Python and in the browser (``api/chain.py``, ``web/chain.js``, ``web/handover.js``)."""

import json
import shutil
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path

from rocket_propulsion.api.answers import answer
from rocket_propulsion.api.chain import (
    CALCULATORS,
    CONVERSIONS,
    STEPS,
    _request,
    chain_graph,
    run_chain,
)
from rocket_propulsion.core.errors import InputError, RocketPropulsionError
from rocket_propulsion.core.graph import GraphError
from rocket_propulsion.core.model_registry import model

TESTS = Path(__file__).parent
ENGINE = {"propellant_pair": "LOX_CH4", "vacuum_thrust_n": 100e3, "chamber_pressure_pa": 7e6, "oxidizer_fuel_ratio": 3.3,
          "area_ratio": 40.0, "characteristic_velocity_efficiency": 0.97, "thrust_coefficient_efficiency": 0.98,
          "characteristic_length_m": 1.0, "contraction_ratio": 3.0, "convergent_half_angle_deg": 30.0, "element_count": 90,
          "fuel_temperature_k": 250.0, "oxidizer_temperature_k": 95.0}
HOLES = {"pressure_drop_pa": 1.4e6, "discharge_coefficient": 0.75}


class DeclarationTests(unittest.TestCase):
    def test_the_order_is_that_of_the_browser_and_every_unit_fits(self):
        graph = chain_graph()  # refuses unknown names and wrong units
        place = {name: index for index, (name, _, _) in enumerate(CALCULATORS)}
        self.assertTrue(all(place[step.source] < place[step.target] for step in STEPS))
        self.assertEqual(set(graph.order), set(place))

    def test_the_file_of_the_browser_follows_the_declaration(self):
        done = subprocess.run([sys.executable, "-m", "scripts.build_handover", "--check"], cwd=TESTS.parent, capture_output=True,
                              text=True, check=False, env={"PYTHONPATH": str(TESTS.parent / "src"), "PATH": ""})
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_every_calculator_is_a_form_of_the_page(self):
        page = (TESTS.parent / "src" / "rocket_propulsion" / "web" / "index.html").read_text("utf-8")
        for _, _, form in CALCULATORS:
            self.assertIn(f'id="{form}"', page)
        self.assertLess(page.index("/chain.js"), page.index("/handover.js"))


@unittest.skipIf(shutil.which("node") is None, "Node.js is not installed")
class HandOverTests(unittest.TestCase):
    """Python, the browser and the steps written by hand before fill the same fields with the same values."""

    @classmethod
    def setUpClass(cls):
        recorded = json.loads((TESTS / "reference_data" / "chain_inputs.json").read_text("utf-8"))
        forms = {name: form for name, _, form in CALCULATORS}
        cls.cases = []
        for name, items in recorded.items():
            for item in items:
                body = answer(model(name).routes[0], _request(name, item))
                stated = {key: value for key, value in item.items() if value != ""}
                cls.cases.append({"model": name, "form": forms[name], "inputs": {**body["record"]["defaults"], **stated}, "data": body["data"]})
        done = subprocess.run([shutil.which("node"), str(TESTS / "handover_runner.cjs")], input=json.dumps(cls.cases), capture_output=True,
                              text=True, check=True, encoding="utf-8")
        cls.result = json.loads(done.stdout)

    def test_all_three_agree(self):
        self.assertGreaterEqual(len(self.cases), 50)
        self.assertEqual(self.result["byHand"], len(STEPS))
        applied = Counter()
        for row in self.result["rows"]:
            step, case = STEPS[row["step"]], self.cases[row["case"]]
            in_python = step.values(case["inputs"], case["data"], linked=row["linked"], conversions=CONVERSIONS)
            with self.subTest(f"{step.source} -> {step.target}", case=row["case"], linked=row["linked"]):
                self.assertEqual(json.loads(json.dumps(in_python)), row["declared"])
                self.assertEqual(row["declared"], row["written"])
            applied[row["step"]] += in_python is not None
        self.assertEqual({index for index in range(len(STEPS)) if not applied[index]}, set(), "steps that no recorded input reaches")
        self.assertTrue(any(row["declared"] is None for row in self.result["rows"]))


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = {"design-thrust-chamber": ENGINE, "design-injector-orifice": HOLES, "injection-passage": {"passage_length_m": 0.07},
                      "injection-impinging": {"surface_tension_n_m": 0.0132}, "propellant-vaporization": {},
                      "acoustics-chamber-modes": {}, "acoustics-limit-cycle": {}}
        cls.found = run_chain(cls.inputs)

    def test_a_whole_engine_gives_what_the_single_calls_give(self):
        chamber = answer("/api/v1/design/thrust-chamber", ENGINE)["data"]
        oxidizer = chamber["propellants"]["oxidizer"]
        holes = answer("/api/v1/design/injector-orifice", {**HOLES, "mass_flow_kg_s": oxidizer["mass_flow_kg_s"], "hole_count": 90,
                                                           "density_kg_m3": oxidizer["state"]["density_kg_m3"]})["data"]["holes"]
        self.assertEqual(self.found["design-injector-orifice"].outputs["holes"], holes)
        modes = self.found["acoustics-chamber-modes"]
        self.assertEqual(modes.inputs["passage_diameter_m"], holes["hole_diameter_m"])
        self.assertEqual(modes.inputs["passage_exit_drop_fraction"], 0.0)  # the default of the passage model
        self.assertEqual(modes.inputs["generalized_length_m"], min(self.found["propellant-vaporization"].outputs[f"{role}_generalized_length_m"]
                                                                  for role in ("oxidizer", "fuel")))
        self.assertEqual(modes.outputs, answer("/api/v1/acoustics/chamber-modes", dict(modes.inputs))["data"])
        series = [mode for mode in modes.outputs["modes"] if mode["name"] in ("1L", "2L", "3L")]
        rates = [float(rate) for rate in self.found["acoustics-limit-cycle"].inputs["growth_rates_s"].split(",")]
        for rate, mode in zip(rates, series, strict=True):
            self.assertAlmostEqual(rate, mode["growth_rate_s"], delta=1e-4 * abs(rate))

    def test_records_name_the_results_in_front_of_them(self):
        keys = {name: item.record["record_key"] for name, item in self.found.items()}
        self.assertEqual(self.found["design-thrust-chamber"].record["upstream"], [])
        self.assertEqual(self.found["design-injector-orifice"].record["upstream"], [keys["design-thrust-chamber"]])
        self.assertEqual(self.found["acoustics-chamber-modes"].record["upstream"],
                         [keys[name] for name in ("design-thrust-chamber", "propellant-vaporization", "injection-passage")])

    def test_warnings_keep_their_place(self):
        self.assertIn("uniform_gas@acoustics-chamber-modes", self.found["acoustics-limit-cycle"].warnings)

    def test_a_new_injector_leaves_the_chamber_alone(self):
        names = ("design-thrust-chamber", "design-injector-orifice")
        graph = chain_graph(names)
        first = graph.run({"design-thrust-chamber": {**ENGINE, "fuel_temperature_k": None}, "design-injector-orifice": HOLES}, only=names[:1])
        self.assertEqual(list(first), [names[0]])
        graph.steps = tuple(step for step in graph.steps if step.role == "oxidizer")
        values = {names[0]: ENGINE, names[1]: HOLES}
        graph.run(values)
        graph.run({**values, names[1]: {**HOLES, "pressure_drop_pa": 1e6}})
        self.assertEqual(graph.calculated, [names[1]])

    def test_the_fuel_side(self):
        found = run_chain({"design-thrust-chamber": ENGINE, "injection-gas-post": {"post_length_m": 0.05, "post_diameter_m": 0.004},
                           "acoustics-chamber-modes": {}}, role="fuel")
        self.assertEqual(found["injection-gas-post"].inputs["fluid"], "methane")
        self.assertEqual(found["acoustics-chamber-modes"].inputs["post_propellant"], "fuel")
        self.assertEqual(found["acoustics-chamber-modes"].inputs["post_inlet"], "choked")  # the default of the post

    def test_a_step_that_does_not_apply_is_named(self):
        """Holes are sized for a liquid. Warm oxygen is a gas, and the calculator alone would only miss a mass flow."""
        with self.assertRaises(GraphError) as caught:
            run_chain({"design-thrust-chamber": {**ENGINE, "oxidizer_temperature_k": 250.0}, "design-injector-orifice": HOLES})
        self.assertEqual((caught.exception.code, caught.exception.field), ("missing_input", "mass_flow_kg_s"))
        self.assertIn("propellants/oxidizer/state/phase is gas", str(caught.exception))
        with self.assertRaises(InputError):  # nothing was to fill this one
            run_chain({"design-injector-orifice": {}})

    def test_two_starting_points_of_the_burned_gas_are_reported(self):
        inputs = {"design-thrust-chamber": ENGINE, "design-injector-orifice": HOLES, "injection-passage": {"passage_length_m": 0.07},
                  "acoustics-chamber-modes": {"gas_profile": "layered"}}
        found = run_chain(inputs)["acoustics-chamber-modes"]  # over two paths, and named once
        self.assertEqual(found.conflicts, ("propellant_enthalpy: injected at acoustics-chamber-modes, storage at design-thrust-chamber",))
        inputs["acoustics-chamber-modes"] = {"gas_profile": "layered", "propellant_enthalpy": "storage"}
        self.assertEqual(run_chain(inputs)["acoustics-chamber-modes"].conflicts, ())
        self.assertEqual(self.found["acoustics-chamber-modes"].conflicts, ())  # uniform gas counts from the tank too

    def test_what_nobody_knows_is_asked_for(self):
        with self.assertRaises(GraphError) as raised:
            run_chain({"design-thrust-chamber": ENGINE, "design-injector-orifice": HOLES, "injection-impinging": {}})
        self.assertEqual((raised.exception.code, raised.exception.field), ("missing_input", "surface_tension_n_m"))
        kerosene = {**ENGINE, "propellant_pair": "LOX_RP1", "oxidizer_fuel_ratio": 2.6, "fuel_temperature_k": None}
        with self.assertRaises(GraphError) as raised:
            run_chain({"design-thrust-chamber": kerosene, "design-injector-orifice": HOLES}, role="fuel")
        self.assertEqual(raised.exception.field, "density_kg_m3")
        # A passage of kerosene never takes the liquid of another engine: density and sound speed have to be stated.
        inputs = {"design-thrust-chamber": kerosene, "design-injector-orifice": {**HOLES, "density_kg_m3": 810.0},
                  "injection-passage": {"passage_length_m": 0.07, "sound_speed_m_s": 1300.0, "total_mass_flow_kg_s": 30.0}}
        found = run_chain(inputs, role="fuel")["injection-passage"]
        self.assertEqual((found.inputs["fluid"], found.inputs["density_kg_m3"]), ("stated", 810.0))
        del inputs["injection-passage"]["sound_speed_m_s"]
        with self.assertRaises(GraphError):
            run_chain(inputs, role="fuel")

    def test_errors_of_a_model_come_through(self):
        with self.assertRaises(RocketPropulsionError):
            run_chain({"design-thrust-chamber": {**ENGINE, "contraction_ratio": 0.5}})
        with self.assertRaises(KeyError):
            run_chain({"thrust-chamber": ENGINE})


if __name__ == "__main__":
    unittest.main()
