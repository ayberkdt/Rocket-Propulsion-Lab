"""Descriptions of the models, their ranges and the decision about changed source files."""

from __future__ import annotations

import importlib
import json
import re
import unittest
from pathlib import Path

import pytest

from rocket_propulsion.api.answers import answer
from rocket_propulsion.api.numeric_contracts import EXACT_INTEGER_FIELDS, NUMBER_FIELDS
from rocket_propulsion.api.routes import ROUTE_METADATA, ROUTES, dispatch_calculation
from rocket_propulsion.core import model_registry as registry
from rocket_propulsion.core.errors import DomainError, InputError, RocketPropulsionError
from rocket_propulsion.core.graph import dimension
from rocket_propulsion.core.model_registry import model, model_ids
from scripts import build_reference_index, model_revisions

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = json.loads((ROOT / "tests" / "reference_data" / "route_examples.json").read_text("utf-8"))


class Descriptions(unittest.TestCase):
    def test_files_follow_the_schema(self) -> None:
        validator = pytest.importorskip("jsonschema").Draft202012Validator(
            json.loads((registry.FOLDER / "model.schema.json").read_text("utf-8")))
        for name in registry.model_ids():
            with self.subTest(name):
                raw = json.loads((registry.FOLDER / f"{name}.json").read_text("utf-8"))
                self.assertEqual(raw["id"], name)
                self.assertEqual([error.message for error in validator.iter_errors(raw)], [])

    def test_every_route_has_one_model(self) -> None:
        claimed = [route for name in registry.model_ids() for route in registry.model(name).routes]
        self.assertEqual(sorted(claimed), sorted(ROUTES))
        for route in ROUTES:
            self.assertEqual(ROUTE_METADATA[route], registry.model_for_route(route).metadata)

    def test_every_statement_can_be_followed(self) -> None:
        sources = build_reference_index.catalogue()
        capabilities = {item["id"] for item in json.loads(
            (ROOT / "verification" / "capabilities.json").read_text("utf-8"))["capabilities"]}
        for name in registry.model_ids():
            described = registry.model(name)
            with self.subTest(name):
                self.assertIn(described.capability, capabilities)
                for page in (described.guide, *described.reviews):
                    self.assertTrue((ROOT / "docs" / page).is_file(), page)
                for symbol in described.implementation:
                    module, _, item = symbol.rpartition(".")
                    try:
                        found = getattr(importlib.import_module(module), item)
                    except ModuleNotFoundError:  # a method of a class
                        module, _, owner = module.rpartition(".")
                        found = getattr(getattr(importlib.import_module(module), owner), item)
                    self.assertTrue(callable(found), symbol)
                self.assertTrue(described.equations and described.evidence)
                for equation in described.equations:
                    self.assertIn(equation["source"], sources)
                for reference in described.references:
                    self.assertIn(reference["key"], sources)
                for entry in described.evidence:
                    self.assertTrue((ROOT / entry["artifact"]).is_file(), entry["artifact"])
                for limit in described.ranges:
                    self.assertTrue(limit.basis)
                    if re.fullmatch(r"[A-Z0-9][A-Z0-9.()/_-]{5,}", limit.basis):
                        self.assertIn(limit.basis, sources)
                for other in described.depends_on:
                    self.assertIn(other, registry.model_ids())
                numbers = [entry["revision"] for entry in described.history]
                self.assertEqual(numbers, list(range(numbers[0], described.revision + 1)))

    def test_every_number_that_a_route_reads_is_described(self) -> None:
        for name in model_ids():
            described = {item["name"] for item in model(name).inputs}
            for route in model(name).routes:
                with self.subTest(route):
                    self.assertLessEqual(set(NUMBER_FIELDS.get(route, ())) | set(EXACT_INTEGER_FIELDS.get(route, ())), described)

    def test_the_unit_of_an_input_agrees_with_the_end_of_its_name(self) -> None:
        """Names end in their unit, as in ``chamber_pressure_pa``; the graph of models compares these units."""
        ends = {"_m3_pa": "m^3/Pa", "_pa": "Pa", "_kg_s": "kg/s", "_kg_m3": "kg/m^3", "_m_s": "m/s", "_n_m": "N/m", "_pa_s": "Pa*s", "_hz": "Hz"}
        for name in model_ids():
            for item in model(name).inputs:
                expected = next((unit for end, unit in ends.items() if item["name"].endswith(end)), None)
                if expected:
                    with self.subTest(name, field=item["name"]):
                        self.assertEqual(dimension(item["unit"]), dimension(expected))

    def test_every_capability_with_code_has_a_model(self) -> None:
        described = {registry.model(name).capability for name in registry.model_ids()}
        # not models, part of a described one, or work of another package
        platform = {"C-04", "C-20", "C-59", "C-60", "C-66", "C-67", "C-68", "C-70", "C-73", "C-74", "C-80"}
        open_items = {item["id"] for item in json.loads(
            (ROOT / "verification" / "capabilities.json").read_text("utf-8"))["capabilities"]
            if item["class"] in (1, 2, 3, 4)} - described - platform
        self.assertEqual(open_items, {"C-07", "C-09", "C-10", "C-71"} & open_items)

    def test_equal_codes_mean_the_same_assumption(self) -> None:
        """A comparison of two models leaves out the codes that they share."""
        said: dict[str, str] = {}
        for name in registry.model_ids():
            for code, sentence in registry.model(name).assumptions.items():
                with self.subTest(code=code, model=name):
                    self.assertEqual(said.setdefault(code, sentence), sentence)

    def test_an_unknown_name_is_refused(self) -> None:
        with self.assertRaises(InputError):
            registry.model("no-such-model")


class Ranges(unittest.TestCase):
    def test_a_value_outside_an_enforced_range_is_refused_and_named(self) -> None:
        checked = 0
        for route in ROUTES:
            described = registry.model_for_route(route)
            request = EXAMPLES[route]
            numbers = NUMBER_FIELDS[route] | EXACT_INTEGER_FIELDS[route]
            for limit in described.ranges:
                if not limit.enforced or limit.quantity not in numbers:
                    continue
                outside = []
                if limit.minimum is not None:
                    outside.append(limit.minimum - 1.0 if limit.inclusive_minimum else limit.minimum)
                if limit.maximum is not None:
                    outside.append(limit.maximum + 1.0 if limit.inclusive_maximum else limit.maximum)
                for value in outside:
                    if limit.quantity in EXACT_INTEGER_FIELDS[route]:
                        value = int(value)
                    with self.subTest(route=route, field=limit.quantity, value=value):
                        with self.assertRaises(DomainError) as caught:
                            dispatch_calculation(route, {**request, limit.quantity: value})
                        self.assertEqual((caught.exception.code, caught.exception.field),
                                         ("outside_declared_range", limit.quantity))
                        self.assertIn(described.title, str(caught.exception))
                        self.assertIn(limit.basis, str(caught.exception))
                        checked += 1
        self.assertGreater(checked, 180)

    def test_enforced_limits_of_derived_quantities(self) -> None:
        """Limits of quantities that no request holds are refused by the model itself."""
        for route, change in {
            "/api/v1/acoustics/chamber-modes": {"chamber_length_m": 4.0},
            "/api/v1/injection/plain-orifice": {"inlet_radius_m": 0.0002},
            "/api/v1/injection/gas-post": {"post_diameter_m": 0.004},
            "/api/v1/water-equilibrium": {"temperature_k": 700.0},
            "/api/v1/launch-vehicle-aero": {"nose_length_m": 60.0},
            "/api/v1/combustion/finite-rate": {"temperature_k": 5000.0},
        }.items():
            with self.subTest(route), self.assertRaises(RocketPropulsionError):
                dispatch_calculation(route, {**EXAMPLES[route], **change})

    def test_a_limit_that_is_not_enforced_gives_a_note(self) -> None:
        described = registry.model("airfoil")
        notes = registry.check_declared_ranges(described, {"angle_of_attack_deg": 14.0})
        self.assertEqual([(note["code"], note["origin"], note["field"]) for note in notes],
                         [("outside_declared_range", "airfoil", "angle_of_attack_deg")])

    def test_the_limits_of_the_code_and_of_the_description_agree(self) -> None:
        from rocket_propulsion.flow_benchmarks.cavity import REYNOLDS_RANGE
        from rocket_propulsion.thermochemistry.equilibrium import MAXIMUM_IDEAL_GAS_PRESSURE_PA

        def limits(name: str, quantity: str) -> tuple[float | None, float | None]:
            found = next(item for item in registry.model(name).ranges if item.quantity == quantity)
            return found.minimum, found.maximum

        self.assertEqual(limits("verification-cavity", "reynolds"), REYNOLDS_RANGE)
        for name in ("rocket-performance", "regen-chamber", "acoustics-chamber-modes", "design-thrust-chamber"):
            self.assertEqual(limits(name, "chamber_pressure_pa")[1], MAXIMUM_IDEAL_GAS_PRESSURE_PA)


class Comparison(unittest.TestCase):
    def test_two_levels_are_compared_without_a_ranking(self) -> None:
        rows = registry.compare_models(("nozzle", "nozzle-off-design", "nozzle-contour"))
        self.assertEqual([row["model"] for row in rows], ["nozzle", "nozzle-off-design", "nozzle-contour"])
        for row in rows:
            self.assertFalse({"rank", "score", "quality", "best"} & set(row))
            self.assertEqual(row["resolves"], registry.LEVELS[row["level"]])
            self.assertTrue(row["evidence"])

    def test_values_that_differ_by_more_than_their_errors_show_a_spread_and_no_winner(self) -> None:
        case = {"area_ratio": 10.0, "gamma": 1.2, "chamber_pressure_pa": 7e6, "chamber_temperature_k": 3400.0, "throat_area_m2": 0.01}
        routes = ("/api/v1/nozzle", "/api/v1/nozzle-off-design")
        full, shocked = ([answer(route, {**case, "ambient_pressure_pa": ambient}) for route in routes] for ambient in (1e5, 1.1e6))
        same = registry.compare_answers(full, "thrust_n")
        self.assertEqual(same["model_spread"], [])
        apart = registry.compare_answers(shocked, ["thrust_n", "thrust_n"])
        (spread,), (first, second) = apart["model_spread"], apart["models"]
        self.assertEqual(spread["models"], ["nozzle", "nozzle-off-design"])  # a shock stands in the nozzle, which the first model leaves out
        self.assertEqual(spread["difference"], second["value"] - first["value"])
        self.assertGreater(abs(spread["difference"]), 1e5 * spread["stated_errors"])
        self.assertEqual(spread["unknown_errors"], ["data"])
        self.assertGreater(second["stated_error"], 0.0)
        for row in apart["models"]:
            self.assertFalse({"rank", "score", "quality", "best"} & set(row))
        self.assertTrue(first["own_assumptions"])

    def test_the_errors_of_a_value_are_the_larger_ends_and_add_up(self) -> None:
        statement = [{"source": "numerical", "status": "quantified", "relative": True, "lower": -0.02, "upper": 0.05},
                     {"source": "measurement", "status": "quantified", "value": -3.0}, {"source": "data", "status": "unknown"},
                     {"source": "numerical", "status": "not_applicable", "value": 1e9}, {"source": "inputs", "status": "quantified", "value": 1e9}]
        total, unknown = registry._stated_error(statement, -200.0)
        self.assertAlmostEqual(total, 0.05 * 200.0 + 3.0, places=12)
        self.assertEqual(unknown, ["data"])

    def test_what_cannot_be_compared_is_refused(self) -> None:
        one = answer("/api/v1/nozzle", {"area_ratio": 10.0, "gamma": 1.2, "chamber_pressure_pa": 7e6, "chamber_temperature_k": 3400.0,
                                        "throat_area_m2": 0.01, "ambient_pressure_pa": 1e5})
        with self.assertRaises(InputError):
            registry.compare_answers([one], "thrust_n")
        for place in ("thrust", "pressure_regime", "thrust_n/value"):
            with self.subTest(place), self.assertRaises(InputError) as caught:
                registry.compare_answers([one, one], place)
            self.assertEqual(caught.exception.code, "unknown_output")


class SourceLock(unittest.TestCase):
    def test_every_changed_file_has_a_decision(self) -> None:
        stored = json.loads(model_revisions.LOCK.read_text("utf-8"))
        self.assertEqual(model_revisions.changed_models(stored, model_revisions.build_lock()), [],
                         "decide with python -m scripts.model_revisions --keep or --raise")

    def test_a_changed_file_is_noticed_by_its_models_only(self) -> None:
        stored = json.loads(model_revisions.LOCK.read_text("utf-8"))
        original = registry.file_digest
        try:
            registry.file_digest = lambda name: "0" * 64 if name == "acoustics/limit_cycle.py" else original(name)
            changed = model_revisions.changed_models(stored, model_revisions.build_lock())
        finally:
            registry.file_digest = original
        # The second model uses the amplitude equations of the first.
        self.assertEqual(changed, ["acoustics-limit-cycle", "acoustics-triggering"])

    def test_a_decision_leaves_the_others_open(self) -> None:
        """Neither a changed model nor a new one counts as decided because another one was."""
        old = {"files": ["a.py"], "models": {name: {"revision": 1, "digest": "old", "files": [0]} for name in ("raised", "changed")}}
        new = {"files": ["a.py"], "models": {name: {"revision": 1, "digest": "new", "files": [0]} for name in ("raised", "changed", "added")}}
        built = json.loads(json.dumps(new))
        model_revisions.leave_open(new, old, {"changed", "added"})
        self.assertEqual(model_revisions.changed_models(new, built), ["added", "changed"])

    def test_a_moved_number_blocks_the_decision_to_keep(self) -> None:
        stored = json.loads(model_revisions.ANSWERS.read_text("utf-8"))
        route = "/api/v1/nozzle"
        fresh = model_revisions.run_examples([route])
        self.assertEqual(model_revisions.moved(stored, fresh), ([], []))
        fresh[route]["thrust_n"] *= 1.0 + 1e-6
        self.assertEqual(len(model_revisions.moved(stored, fresh)[0]), 1)

    def test_an_additional_output_is_no_new_revision_and_a_lost_one_is(self) -> None:
        stored = {"/route": {"a": 1.0, "b": 2.0}}
        self.assertEqual(model_revisions.moved(stored, {"/route": {"a": 1.0, "b": 2.0, "c": 3.0}}),
                         ([], ["/route /c: absent -> present"]))
        self.assertEqual(model_revisions.moved(stored, {"/route": {"a": 1.0}}), (["/route /b: present -> absent"], []))
        self.assertEqual(model_revisions.moved(stored, {**stored, "/new": {"a": 5.0}}), ([], ["/new: a new route"]))

    def test_data_sets_are_named(self) -> None:
        state = registry.source_state("rocket-performance")
        self.assertIn("NASA CEA thermo.inp, gas species (commit 2f79a64)", [item["id"] for item in state["data"]])
        self.assertFalse(state["modified"])
        self.assertEqual(registry.source_state("rocket-equation")["data"], ())


if __name__ == "__main__":
    unittest.main()
