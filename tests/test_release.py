"""A release states one version everywhere, and its archive finds a changed file and a changed answer."""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

from rocket_propulsion import __version__
from scripts import release

ANSWERS = {"python": "3.13.0", "system": "Linux", "machine": "x86_64", "answers": {"/api/v1/isentropic": {"mach": 2.0}}}


class Versions(unittest.TestCase):
    def test_every_place_states_the_version_of_the_package(self):
        self.assertEqual(set(release.versions().values()), {__version__}, release.versions())

    def test_the_citation_file_has_the_required_fields(self):
        """Required by the schema of the Citation File Format 1.2.0."""
        text = (release.ROOT / "CITATION.cff").read_text("utf-8")
        for name in ("cff-version", "message", "title", "authors"):
            self.assertRegex(text, re.compile(rf"^{name}:", re.MULTILINE))


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.content = release.archive(ANSWERS, "0" * 40)

    def verify(self, content: bytes, answers: dict = ANSWERS) -> list[str]:
        with TemporaryDirectory() as folder, mock.patch.object(release, "_answers", return_value=answers):
            path = Path(folder) / "evidence.zip"
            path.write_bytes(content)
            return release.verify(path)

    def changed(self, name: str, replace) -> bytes:
        stream = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(self.content)) as old, zipfile.ZipFile(stream, "w") as new:
            for item in old.namelist():
                content = old.read(item)
                new.writestr(item, replace(content) if item.endswith(name) else content)
        return stream.getvalue()

    def test_the_same_state_gives_the_same_bytes(self):
        self.assertEqual(release.archive(ANSWERS, "0" * 40), self.content)

    def test_a_route_without_its_optional_package_is_named_and_not_compared(self):
        def answers(left_out):
            left_out.append("/api/v1/isentropic")
            return {**ANSWERS, "answers": {}}

        missing: list[str] = []
        with TemporaryDirectory() as folder, mock.patch.object(release, "_answers", side_effect=answers):
            path = Path(folder) / "evidence.zip"
            path.write_bytes(self.content)
            self.assertEqual(release.verify(path, missing), [])
        self.assertEqual(missing, ["/api/v1/isentropic"])

    def test_the_library_alone_can_verify(self):
        """The packages of a developer must not be needed for it."""
        hidden = "import sys\nfor name in ('numpy', 'scipy', 'flint', 'pytest'): sys.modules[name] = None\nfrom scripts import release\n"
        subprocess.run([sys.executable, "-c", hidden], cwd=release.ROOT, env={**os.environ, "PYTHONPATH": str(release.ROOT / "src")}, check=True)

    def test_a_claim_without_support_stops_the_release(self):
        with mock.patch.object(release.knowledge, "audit", return_value={"a#1": "supported", "b#2": "stale"}), self.assertRaises(SystemExit) as caught:
            release.research_object(Path("ykn"))
        self.assertEqual(str(caught.exception), "claim b#2 is stale")

    def test_the_export_of_the_claims_is_added_with_its_digests(self):
        def export(command, **settings):
            target = Path(command[command.index("--output") + 1])
            target.mkdir()
            (target / "ro-crate-metadata.json").write_bytes(b"{}")
            self.assertEqual(command[command.index("--generated-at") + 1], "2026-12-24T18:11:33Z")
            return SimpleNamespace(returncode=3)

        with (mock.patch.object(release.knowledge, "audit", return_value={"a#1": "supported"}), mock.patch.object(release, "_git", return_value="1798135893"),
              mock.patch.object(release.subprocess, "run", side_effect=export) as run):
            more = release.research_object(Path("ykn"))
            run.side_effect = lambda *_, **__: SimpleNamespace(returncode=1)
            with self.assertRaises(SystemExit):
                release.research_object(Path("ykn"))
        self.assertEqual(more, {"research_object/ro-crate-metadata.json": b"{}"})
        content = release.archive(ANSWERS, "0" * 40, more)
        self.assertEqual(self.verify(content), [])
        with zipfile.ZipFile(io.BytesIO(content)) as source:
            self.assertTrue(any(name.endswith("/research_object/ro-crate-metadata.json") for name in source.namelist()))

    def test_the_origin_of_the_answers(self):
        found = json.loads(release.origin(ANSWERS["answers"]))
        self.assertEqual([node["rdfs:label"] for node in found["@graph"] if node["@type"][1] == "rpl:Model"], ["isentropic"])

    def test_it_holds_the_evidence_and_no_program(self):
        with zipfile.ZipFile(io.BytesIO(self.content)) as source:
            names = {name.split("/", 1)[1] for name in source.namelist()}
        for name in ("manifest.json", "answers.json", "verification/evidence.json", "validation/jpl_nozzle/result.json",
                     "benchmarks/work.json", "docs/references.json", "src/rocket_propulsion/models/regen-chamber.json"):
            self.assertIn(name, names)
        self.assertFalse([name for name in names if name.endswith(".py")])

    def test_an_intact_archive_is_accepted(self):
        self.assertEqual(self.verify(self.content), [])

    def test_a_changed_file_is_found(self):
        found = self.verify(self.changed("verification/evidence.json", lambda content: content + b" "))
        self.assertEqual(found, ["verification/evidence.json does not have the digest of the manifest"])

    def test_a_changed_answer_is_found(self):
        other = {**ANSWERS, "answers": {"/api/v1/isentropic": {"mach": 2.0001}}}
        self.assertEqual(len(self.verify(self.content, other)), 1)
        nearly = {**ANSWERS, "answers": {"/api/v1/isentropic": {"mach": 2.0 * (1.0 + 1e-14)}}}
        self.assertEqual(self.verify(self.content, nearly), [])

    def test_another_version_is_refused(self):
        def replace(content: bytes) -> bytes:
            return json.dumps({**json.loads(content), "version": "0.0.1"}).encode()

        self.assertIn("belongs to version 0.0.1", self.verify(self.changed("manifest.json", replace))[0])


if __name__ == "__main__":
    unittest.main()
