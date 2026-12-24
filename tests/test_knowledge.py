"""Claims, the tests that show them, and the questions of ``scripts/knowledge.py``."""

import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from rocket_propulsion.core.model_registry import model_ids
from scripts import knowledge

ROOT = Path(__file__).resolve().parents[1]
YKN = Path(os.environ.get("YKN_SOURCE", ROOT.parent / "ykn"))


def project(folder: str, models: set[str], tests: tuple[str, ...]) -> Path:
    """A small copy of the repository with the claims about some models and some of the tests."""
    root = Path(folder) / "copy"
    shutil.copytree(ROOT / "src", root / "src", ignore=shutil.ignore_patterns("__pycache__", "web", "*.egg-info"))
    (root / "verification").mkdir()
    chosen = [claim for claim in knowledge.claims().values() if claim["model"] in models]
    (root / "verification" / "claims.json").write_text(json.dumps({"claims": chosen}), "utf-8")
    shutil.copy(ROOT / "pyproject.toml", root)
    shutil.copytree(ROOT / "tests" / "reference_data", root / "tests" / "reference_data")
    for name in tests:
        shutil.copy(ROOT / "tests" / name, root / "tests")
    return root


class ClaimTests(unittest.TestCase):
    def test_every_claim_is_shown_by_a_test(self):
        self.assertEqual(knowledge.problems(), [])
        self.assertGreaterEqual(len(knowledge.claims()), 30)

    def test_names_follow_the_grammar_and_sources_exist(self):
        sources = knowledge._reading()
        for name, claim in knowledge.claims().items():
            with self.subTest(name):
                self.assertRegex(name, r"^rpl\.[a-z][a-z0-9_]*#[a-z][a-z0-9_]*$")
                self.assertEqual(name.split("#")[0], f"rpl.{claim['model'].replace('-', '_')}")
                self.assertLessEqual(set(claim["references"]), set(sources))
        for mark in knowledge.marks():
            with self.subTest(mark.test):
                self.assertNotEqual(mark.oracle, "none")
                self.assertTrue(mark.reference)

    def test_a_removed_test_leaves_an_unknown_claim(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("tests", "verification"):
                (root / name).mkdir()
            shutil.copy(ROOT / "verification" / "claims.json", root / "verification")
            for path in (ROOT / "tests").glob("test_*.py"):
                if path.name != "test_regen_chamber.py":
                    shutil.copy(path, root / "tests")
            self.assertEqual(knowledge.problems(root), ["rpl.regen_chamber#energy_balance: unknown, no test shows it any more"])
            row = next(row for row in knowledge.matrix(root) if "first law" in row[2] or "**unknown**" in row[2])
            self.assertEqual(row[2], "**unknown**")
            stray = root / "tests" / "test_stray.py"
            stray.write_text("import pytest\n\n\n@pytest.mark.ykn_claim('rpl.regen_chamber#other')\ndef test_it():\n    pass\n", "utf-8")
            knowledge.marks.cache_clear()
            self.assertIn("tests/test_stray.py::test_it: there is no claim called rpl.regen_chamber#other", knowledge.problems(root))


class QuestionTests(unittest.TestCase):
    def test_seven_questions_about_every_model(self):
        for name in model_ids():
            with self.subTest(name):
                answers = knowledge.ask(name)
                self.assertEqual(len(answers), 7)
                for place in (0, 1, 2, 6):  # support, contradiction and dependents may be missing, and then say so
                    self.assertTrue(answers[place][1], answers[place][0])
                self.assertFalse([answer for _, found in answers for answer in found if re.search(r"\bNone\b", answer)])

    def test_evidence_against_a_model_is_named(self):
        found = dict(knowledge.ask("regen-chamber"))
        self.assertTrue(any("jpl_nozzle" in answer for answer in found["Which evidence contradicts it?"]))

    def test_a_condition_at_a_combustion_plane(self):
        found = knowledge.affected("rocket_propulsion.acoustics.chamber_modes._Family._plane_rows")
        self.assertEqual(found["models"], ["acoustics-chamber-modes", "acoustics-neutral-curve"])
        self.assertIn("tests/test_layered_gas.py::AgainstEuler::test_the_error_falls_with_the_square_of_the_mach_number", found["tests"])
        self.assertIn("docs/ACOUSTIC_STABILITY.md", found["documents"])
        self.assertIn("validation/bkd/REPORT.md", found["evidence"])
        self.assertIn("validation/bkd/comparison.py", found["programs"])

    def test_the_film_coefficient_of_bartz(self):
        found = knowledge.affected("Bartz")
        self.assertLessEqual({"regen-chamber", "nozzle-thermal"}, set(found["models"]))
        self.assertIn("tests/test_regen_chamber.py::ConservationTests::test_coolant_enthalpy_rise_equals_absorbed_heat", found["tests"])
        self.assertIn("docs/REGENERATIVE_COOLING.md", found["documents"])
        self.assertIn("validation/jpl_nozzle/REPORT.md", found["evidence"])

    def test_the_minimum_of_the_gibbs_energy(self):
        found = knowledge.affected("rocket_propulsion.thermochemistry.equilibrium.LocalEquilibriumProvider")
        self.assertIn("equilibrium", found["models"])
        self.assertIn("rocket-performance", [*found["models"], *found["further_models"]])
        self.assertIn("tests/test_oracle_equilibrium.py::OptimalityCertificate::test_scipy_never_finds_lower_gibbs_energy", found["tests"])
        self.assertTrue(found["documents"])

    def test_what_nobody_knows(self):
        with self.assertRaises(KeyError):
            knowledge.affected("phlogiston")


@unittest.skipUnless((YKN / "src" / "ykn").is_dir(), "no clone of YKN beside this repository or in YKN_SOURCE")
class AuditTests(unittest.TestCase):
    """YKN runs the marked tests and judges the claims by their outcome."""

    def test_a_claim_loses_its_support_with_its_test(self):
        claim = "rpl.wall_absorbers#tube_losses"
        with tempfile.TemporaryDirectory() as folder:
            root = project(folder, {"wall-absorbers"}, ("test_absorbers.py",))
            self.assertEqual(knowledge.audit(YKN, root), {claim: "supported"})
            path = root / "tests" / "test_absorbers.py"
            text = path.read_text("utf-8")
            path.write_text(text.replace("self.assertLess(abs(bessel_ratio(z) - exact), 1e-10 * abs(exact))", "self.fail()"), "utf-8")
            self.assertNotEqual(path.read_text("utf-8"), text)
            self.assertNotEqual(knowledge.audit(YKN, root)[claim], "supported", "a failing test shows nothing")
            shutil.rmtree(root / knowledge.WORK)
            path.unlink()
            knowledge.marks.cache_clear()
            self.assertNotEqual(knowledge.audit(YKN, root)[claim], "supported", "a removed test shows nothing")


if __name__ == "__main__":
    unittest.main()
