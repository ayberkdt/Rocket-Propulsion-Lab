"""Records that identify a result."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

import pytest

from rocket_propulsion.api.answers import answer
from rocket_propulsion.api.routes import ROUTES
from rocket_propulsion.core.errors import InputError
from rocket_propulsion.core.model_registry import FOLDER, model
from rocket_propulsion.core.provenance import provenance
from rocket_propulsion.core.records import UNCERTAINTY_SOURCES, canonical_json, contribution, digest
from rocket_propulsion.studies import (
    StudyCase,
    create_workspace,
    workspace_from_json,
    workspace_to_json,
)

ROOT = Path(__file__).resolve().parents[1]
YKN = Path(os.environ.get("YKN_SOURCE", ROOT.parent / "ykn"))
EXAMPLES = json.loads((ROOT / "tests" / "reference_data" / "route_examples.json").read_text("utf-8"))


class CanonicalJson(unittest.TestCase):
    def test_numbers_are_written_as_rfc_8785_asks(self) -> None:
        # Rows of RFC 8785, appendix B, and the limits between plain and exponent form.
        for value, text in ((0.0, "0"), (-0.0, "0"), (5e-324, "5e-324"), (-5e-324, "-5e-324"),
                            (1.7976931348623157e308, "1.7976931348623157e+308"), (9007199254740992.0, "9007199254740992"),
                            (295147905179352830000.0, "295147905179352830000"), (9.999999999999997e22, "9.999999999999997e+22"),
                            (1e23, "1e+23"), (1.0000000000000001e23, "1.0000000000000001e+23"), (999999999999999700000.0, "999999999999999700000"),
                            (999999999999999900000.0, "999999999999999900000"), (1e21, "1e+21"), (9.999999999999997e-7, "9.999999999999997e-7"),
                            (0.000001, "0.000001"), (333333333.3333332, "333333333.3333332"), (333333333.33333325, "333333333.33333325"),
                            (333333333.3333333, "333333333.3333333"), (333333333.3333334, "333333333.3333334"),
                            (333333333.33333343, "333333333.33333343"), (-0.0000033333333333333333, "-0.0000033333333333333333"),
                            (1424953923781206.2, "1424953923781206.2")):
            self.assertEqual(canonical_json(value).decode(), text)

    def test_order_and_type_of_numbers_do_not_matter(self) -> None:
        self.assertEqual(digest({"b": 1, "a": [2.0, True, None]}), digest({"a": [2, True, None], "b": 1.0}))
        self.assertEqual(canonical_json({"é": 1, "z": "\n\"", "a": {}}), '{"a":{},"z":"\\n\\"","é":1}'.encode())

    def test_what_has_no_text_is_refused(self) -> None:
        for value in (float("nan"), float("inf"), {1: 2}, {"a": object()}, {"a": {1, 2}}):
            with self.subTest(repr(value)), self.assertRaises(InputError):
                canonical_json(value)


class Records(unittest.TestCase):
    def test_every_route_answers_with_a_record(self) -> None:
        validator = pytest.importorskip("jsonschema").Draft202012Validator(
            json.loads((FOLDER / "result_record.schema.json").read_text("utf-8")))
        for route in ROUTES:
            with self.subTest(route):
                body = json.loads(json.dumps(answer(route, dict(EXAMPLES[route])), allow_nan=False))
                record = body["record"]
                self.assertEqual([error.message for error in validator.iter_errors(record)], [])
                self.assertEqual(record["output_digest"], digest(body["data"]))
                self.assertEqual(body["meta"]["version"], str(record["model"]["revision"]))
                for items in record["uncertainty"].values():
                    self.assertEqual(tuple(item["source"] for item in items), UNCERTAINTY_SOURCES)
                self.assertFalse([item for item in record["warnings"] if item["code"] == "unknown_input"])

    def test_the_key_names_the_calculation(self) -> None:
        route = "/api/v1/nozzle-contour"
        request = {"contour": "preliminary", "throat_area_m2": 0.01, "area_ratio": 20}
        first = answer(route, request)["record"]
        self.assertEqual(first["record_key"], answer(route, dict(reversed(request.items())))["record"]["record_key"])
        spelled_out = answer(route, {**request, "gamma": first["defaults"]["gamma"]})["record"]
        self.assertEqual(first["record_key"], spelled_out["record_key"], "a default that is written out changes nothing")
        for other in ({**request, "area_ratio": 21}, {**request, "gamma": 1.3}):
            self.assertNotEqual(first["record_key"], answer(route, other)["record"]["record_key"])
        self.assertNotEqual(first["record_key"], answer(route, request, upstream=["0" * 64])["record"]["record_key"])

    def test_a_misspelt_input_is_named(self) -> None:
        record = answer("/api/v1/airfoil", {"angle_of_atack_deg": 2.0})["record"]
        self.assertEqual(record["unread_inputs"], ["angle_of_atack_deg"])
        self.assertEqual([(item["code"], item["field"]) for item in record["warnings"]],
                         [("unknown_input", "angle_of_atack_deg")])
        self.assertEqual(record["defaults"]["angle_of_attack_deg"], 4.0)

    def test_stated_errors_come_from_the_answer(self) -> None:
        body = answer("/api/v1/nozzle-contour", dict(EXAMPLES["/api/v1/nozzle-contour"]))
        item = body["record"]["uncertainty"]["divergence_efficiency"][0]
        self.assertEqual((item["status"], item["value"]),
                         ("quantified", body["data"]["exit_flow"]["divergence_efficiency_error"]))
        with self.assertRaises(InputError):
            contribution("numerical", "quantified", "a claim without a number")
        with self.assertRaises(InputError):
            contribution("luck", "unknown", "no source of error")

    def test_keys_do_not_depend_on_the_hash_seed(self) -> None:
        code = ("import json; from rocket_propulsion.api.answers import answer; "
                "print(answer('/api/v1/equilibrium', json.load(open('tests/reference_data/route_examples.json'))"
                "['/api/v1/equilibrium'])['record']['record_key'])")
        found = {subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True, capture_output=True, text=True,
                                env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": "src"}).stdout for seed in "012"}
        self.assertEqual(len(found), 1)


#: Terms and rules of PROV-O: the class of each kind, and which classes each property connects.
KINDS = {"prov:Entity": "prov:Entity", "prov:Activity": "prov:Activity", "prov:SoftwareAgent": "prov:Agent"}
PROPERTIES = {"prov:used": ("prov:Activity", "prov:Entity"), "prov:wasGeneratedBy": ("prov:Entity", "prov:Activity"),
              "prov:wasDerivedFrom": ("prov:Entity", "prov:Entity"), "prov:wasAssociatedWith": ("prov:Activity", "prov:Agent")}


class Provenance(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        first = answer("/api/v1/rocket-performance", dict(EXAMPLES["/api/v1/rocket-performance"]))["record"]
        second = answer("/api/v1/stagnation", dict(EXAMPLES["/api/v1/stagnation"]), upstream=[first["record_key"], "0" * 64])["record"]
        cls.first, cls.second, cls.found = first, second, provenance([second, first, second])

    def test_every_connection_joins_the_classes_it_is_made_for(self) -> None:
        self.assertEqual(set(self.found), {"@context", "@graph"})
        nodes = {node["@id"]: node for node in self.found["@graph"]}
        self.assertEqual(len(nodes), len(self.found["@graph"]), "two calculations, written once")
        for node in nodes.values():
            for name, value in node.items():
                self.assertRegex(name, r"^(@id|@type|(prov|rdfs|rpl):[A-Za-z]+)$")
                if name in PROPERTIES:
                    here, there = PROPERTIES[name]
                    self.assertEqual(KINDS[node["@type"][0]], here, name)
                    self.assertEqual({KINDS[nodes[item["@id"]]["@type"][0]] for item in value}, {there}, name)

    def test_the_chain_leads_from_a_number_to_what_is_behind_it(self) -> None:
        nodes = {node["@id"]: node for node in self.found["@graph"]}
        result = nodes[f"rpl:result/{self.second['record_key']}"]
        behind = [nodes[item["@id"]] for item in result["prov:wasDerivedFrom"]]
        self.assertEqual(json.loads(behind[0]["prov:value"]), {**self.second["defaults"], **self.second["inputs"]})
        self.assertEqual([node.get("rdfs:label") for node in behind[1:]], [*(item["id"] for item in self.second["data"]), "rocket-performance", None])
        self.assertIn("not part of this document", behind[-1]["rdfs:comment"])
        data = {node["rdfs:label"] for node in nodes.values() if node["@type"][1] == "rpl:DataSet"}
        self.assertEqual(data, {item["id"] for record in (self.first, self.second) for item in record["data"]})

    @unittest.skipUnless((YKN / "src" / "ykn").is_dir(), "no clone of YKN beside this repository or in YKN_SOURCE")
    def test_the_rules_of_another_program_hold(self) -> None:
        """YKN checks documents of this kind, with its own prefix for further names."""
        text = json.dumps(self.found).replace('"rpl', '"ykn')
        code = "import json, sys; from ykn.adapters.prov import check_prov; print(check_prov(json.load(sys.stdin)))"
        done = subprocess.run([sys.executable, "-c", code], input=text, capture_output=True, text=True, check=True,
                              env={**os.environ, "PYTHONPATH": str(YKN / "src")})
        self.assertEqual(done.stdout.strip(), "[]")


class WorkspaceRecords(unittest.TestCase):
    def case(self, **model_changes: object) -> StudyCase:
        record = answer("/api/v1/thrust", dict(EXAMPLES["/api/v1/thrust"]))["record"]
        record["model"].update(model_changes)
        return StudyCase("thrust", "Thrust", "thrust", record["inputs"], {"thrust_n": 1.0}, record=record)

    def test_a_case_knows_whether_its_model_changed(self) -> None:
        for changes, state in (({}, "same"), ({"source_digest": "0" * 64}, "same_revision"),
                               ({"revision": model("thrust").revision + 1}, "other_revision"), ({"id": "gone"}, "unknown_model")):
            with self.subTest(state):
                text = workspace_to_json(create_workspace("w", (self.case(**changes),)))
                self.assertEqual(workspace_from_json(text).cases[0].state, state)

    def test_earlier_files_open_without_a_record(self) -> None:
        case = {"case_id": "old", "name": "Old", "model": "nozzle", "inputs": {}, "results": {"thrust_n": 100.0}}
        for document in ({"version": 1, "case": case}, {"schema_version": 2, "name": "two", "cases": [case]}):
            workspace = workspace_from_json(json.dumps(document))
            self.assertEqual((workspace.schema_version, workspace.cases[0].state), (3, "no_record"))

    def test_a_broken_record_is_refused(self) -> None:
        document = json.loads(workspace_to_json(create_workspace("w", (self.case(),))))
        document["cases"][0]["record"]["model"].pop("revision")
        with self.assertRaises(InputError):
            workspace_from_json(json.dumps(document))


if __name__ == "__main__":
    unittest.main()
