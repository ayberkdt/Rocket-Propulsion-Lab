"""One independently reported verification test per pinned reference row."""

import json
import os
import unittest
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from rocket_propulsion.core.errors import FeatureUnavailableError
from scripts.vv import Catalog, evaluate_case, format_summary, load_catalog, make_report
from scripts.vv_models import MODELS

CATALOG = load_catalog()


class ReferenceVerificationTests(unittest.TestCase):
    pass


def _reference_test(case):
    def test(self):
        row = evaluate_case(case)
        if row["status"] == "skipped":
            self.skipTest(row["detail"])
        expected = "pass" if case.applicability == "acceptance" else "observed"
        self.assertEqual(row["status"], expected, json.dumps(row, indent=2))

    return test


for case in CATALOG.cases:
    setattr(
        ReferenceVerificationTests,
        f"test_{case.identifier.replace('-', '_')}",
        _reference_test(case),
    )


class VerificationGateTests(unittest.TestCase):
    def setUp(self):
        self.local = next(case for case in CATALOG.cases if case.model == "isentropic")
        self.external = next(case for case in CATALOG.cases if case.model == "cea-combustion")

    def test_fixture_provenance_and_unique_row_ids(self):
        self.assertEqual(len(CATALOG.cases), len({case.identifier for case in CATALOG.cases}))
        fixture_root = Path(__file__).parent / "reference_data" / "vv"
        for filename, digest in CATALOG.fixture_digests.items():
            with self.subTest(filename=filename):
                self.assertEqual(digest, sha256((fixture_root / filename).read_bytes()).hexdigest())

    def test_cea_rows_match_the_regenerable_cantera_reference(self):
        path = Path(__file__).parent / "reference_data" / "combustion_cantera.json"
        reference = json.loads(path.read_text(encoding="utf-8"))
        cases = {
            case.identifier.removeprefix("cea-vs-cantera-extended-"): case
            for case in CATALOG.cases if case.model == "cea-combustion"
        }
        self.assertEqual(set(cases), {row["id"] for row in reference["cases"]})
        for row in reference["cases"]:
            with self.subTest(case=row["id"]):
                case = cases[row["id"]]
                expected = row["matched_species"]["extended"]
                self.assertEqual(case.inputs, {key: row[key] for key in ("streams", "control")})
                self.assertEqual(case.source.artifact_sha256, reference["mechanism_sha256"])
                self.assertEqual(
                    set(case.expected), {"temperature_k", "pressure_pa", "heat_transfer_j"}
                    | {f"x_{name.lower()}" for name in reference["matched_candidates"]["extended"]},
                )
                for name, value in case.expected.items():
                    value_from_source = (
                        expected["mole_fractions"].get(name.removeprefix("x_").upper(), 0.0)
                        if name.startswith("x_") else expected[name]
                    )
                    self.assertEqual(value, value_from_source)

    def test_reference_parser_rejects_duplicate_keys_and_non_finite_inputs(self):
        for content, error in (
            ('{"schema_version":1,"schema_version":1}', "Duplicate JSON key"),
            ('{"schema_version":1,"input":NaN}', "must be finite"),
            ('{"schema_version":1,"input":1e309}', "must be finite"),
        ):
            with self.subTest(content=content), TemporaryDirectory() as directory:
                (Path(directory) / "example.json").write_text(content, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, error):
                    load_catalog(Path(directory))

    def test_zero_reference_uses_absolute_tolerance(self):
        metric = "pressure_total_ratio"
        case = replace(self.local, expected={metric: 0.0})
        output = {metric: self.local.metrics[metric].absolute_tolerance}
        model = replace(MODELS[case.model], calculate=lambda **_: output)
        with patch.dict(MODELS, {case.model: model}):
            report = evaluate_case(case)
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["metrics"][metric]["normalized_error"], 1.0)
        self.assertIsNone(report["metrics"][metric]["relative_error"])

    def test_failure_keeps_actual_value_and_limit(self):
        metric = "pressure_total_ratio"
        bad = replace(self.local, expected=self.local.expected | {metric: 1e3})
        report = make_report(Catalog((bad, self.local), {}))
        comparison = report["cases"][0]["metrics"][metric]
        self.assertFalse(report["gate_passed"])
        self.assertEqual(report["counts"], {"fail": 1, "pass": 1})
        self.assertEqual(comparison["expected"], 1e3)
        self.assertGreater(comparison["absolute_error"], comparison["acceptance_limit"])
        json.dumps(report, allow_nan=False)

    def test_observation_has_experimental_uncertainty_without_acceptance_claim(self):
        case = next(case for case in CATALOG.cases if case.dataset == "nist-n2-compressed-acoustics")
        report = make_report(Catalog((case,), {}))
        measurement = report["cases"][0]["metrics"]["speed_of_sound_m_s"]
        self.assertFalse(report["gate_passed"])
        self.assertEqual(report["gate_errors"], ["No acceptance case was evaluated."])
        self.assertEqual(report["counts_by_source_kind"], {"experiment": {"observed": 1}})
        self.assertGreater(measurement["reference_uncertainty"], 0.0)
        self.assertEqual(measurement["reference_uncertainty_kind"], "expanded")
        self.assertEqual(measurement["reference_coverage"], 0.95)
        self.assertIsNone(measurement["acceptance_limit"])
        self.assertIsNone(measurement["passed"])
        summary = format_summary(report)
        self.assertIn("No acceptance case was evaluated.", summary)
        self.assertIn("The observation count is **1**.", summary)
        self.assertIn("Largest observational relative discrepancy", summary)

    def test_acceptance_summary_keeps_large_observations_visible(self):
        measurement = next(case for case in CATALOG.cases if case.dataset == "nist-n2-compressed-acoustics")
        report = make_report(Catalog((self.local, measurement), {}))
        summary = format_summary(report)
        self.assertTrue(report["gate_passed"])
        self.assertIn("Reference gate passed for the evaluated acceptance cases.", summary)
        self.assertIn("The acceptance count is **1** (1 passed, 0 failed).", summary)
        self.assertIn("The observation count is **1**.", summary)
        self.assertIn(measurement.identifier, summary)

    def test_missing_external_provider_fails_only_the_strict_gate(self):
        catalog = Catalog((self.local, self.external), {})
        with patch.dict(os.environ, {"RPLAB_CEA_EXECUTABLE": ""}):
            offline = make_report(catalog)
            strict = make_report(catalog, require_external=True)
        self.assertTrue(offline["gate_passed"])
        self.assertFalse(strict["gate_passed"])
        self.assertEqual(strict["required_skips"], [self.external.identifier])

    def test_skipped_acceptance_cases_cannot_satisfy_the_offline_gate(self):
        with patch.dict(os.environ, {"RPLAB_CEA_EXECUTABLE": ""}):
            report = make_report(Catalog((self.external,), {}))
        self.assertFalse(report["gate_passed"])
        self.assertEqual(report["gate_errors"], ["No acceptance case was evaluated."])
        self.assertEqual(report["counts"], {"skipped": 1})

    def test_strict_gate_needs_an_external_acceptance_case(self):
        observational = replace(self.external, applicability="observation")
        with patch.dict(os.environ, {"RPLAB_CEA_EXECUTABLE": ""}):
            report = make_report(Catalog((self.local, observational), {}), require_external=True)
        self.assertFalse(report["gate_passed"])
        self.assertIn("no external acceptance cases", format_summary(report))

    def test_local_capability_failure_is_not_skipped(self):
        def unavailable(**_):
            raise FeatureUnavailableError("test failure")

        model = replace(MODELS[self.local.model], calculate=unavailable)
        with patch.dict(MODELS, {self.local.model: model}):
            report = make_report(Catalog((self.local,), {}))
        self.assertFalse(report["gate_passed"])
        self.assertEqual(report["counts"], {"error": 1})
