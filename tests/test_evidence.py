"""The generated numbers in README.md and the guides, their sources and the links between pages."""

import contextlib
import io
import json
import re
import unittest
from pathlib import Path
from unittest import mock

from rocket_propulsion.core.equality import differences
from scripts import evidence, firing_comparison, vv

ROOT = Path(__file__).resolve().parents[1]
PAGES = (ROOT / "README.md", ROOT / "data" / "README.md", *sorted((ROOT / "docs").glob("*.md")))
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)")


def anchors(text: str) -> set[str]:
    """Anchors of a page as GitHub writes them."""
    found: set[str] = set()
    for line in re.sub(r"```.*?```", "", text, flags=re.DOTALL).splitlines():
        if match := re.match(r"#{1,6}\s+(.*)", line):
            title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", match.group(1)).strip().lower()
            name = re.sub(r"[^\w\- ]", "", title).replace(" ", "-")
            found.add(name if name not in found else f"{name}-1")
        found.update(re.findall(r"<a (?:id|name)=\"([^\"]+)\"", line))
    return found


class GeneratedSections(unittest.TestCase):
    def test_every_section_agrees_with_the_stored_evidence(self):
        self.assertEqual(evidence.outdated(), [], "run: PYTHONPATH=src python -m scripts.evidence")

    def test_a_changed_number_is_found(self):
        original = evidence._stored
        for name, change in (
            ("evidence.json", lambda data: data["counts"].update(observed=data["counts"]["observed"] + 1)),
            ("firing_comparison.json", lambda data: data["firings"][0].update(uniform=1.01 * data["firings"][0]["uniform"])),
            ("capabilities.json", lambda data: data["capabilities"][0].update({"class": 6})),
            ("grid_error.json", lambda data: data["contour"]["quantities"]["local_mach"].update(held_by_stated_error=0.5)),
        ):
            def seeded(wanted, name=name, change=change):
                data = original(wanted)
                if wanted == name:
                    change(data)
                return data
            with self.subTest(name), mock.patch.object(evidence, "_stored", seeded):
                self.assertNotEqual(evidence.outdated(), [])

    def test_a_changed_document_is_found(self):
        text = (ROOT / "README.md").read_text("utf-8")
        self.assertEqual(evidence.render(text), text)
        self.assertNotEqual(evidence.render(text.replace("routes -->", "routes -->1").replace("rows -->", "rows -->9")),
                            text.replace("rows -->", "rows -->9"))

    def test_printed_output_in_the_guides(self):
        """Code of a page that is followed by its output prints that output, block after block."""
        pages = 0
        for page in PAGES:
            blocks = re.findall(r"```python\n(.*?)```(?:\n\n```\n(.*?)```)?", page.read_text("utf-8"), flags=re.DOTALL)
            if not any(printed for _, printed in blocks):
                continue
            pages, names = pages + 1, {}
            for code, printed in blocks:
                stream = io.StringIO()
                with contextlib.redirect_stdout(stream):
                    exec(compile(code, page.name, "exec"), names)  # noqa: S102 - the page is part of this repository
                if printed:
                    with self.subTest(page=page.name, code=code[:60]):
                        self.assertEqual(stream.getvalue(), printed)
        self.assertGreater(pages, 0)

    def test_unknown_and_open_sections_are_refused(self):
        for text in ("<!-- evidence:no-such -->1<!-- /evidence -->", "<!-- evidence:routes -->1"):
            with self.subTest(text), self.assertRaises(SystemExit):
                evidence.render(text)


class StoredEvidence(unittest.TestCase):
    """The stored numbers against a new calculation, by class of equality."""

    def test_firings(self):
        found = differences(json.loads(firing_comparison.OUTPUT.read_text("utf-8")), firing_comparison.stored(),
                            "tolerance", tolerance=1e-8)
        self.assertEqual(found, ())

    def test_reference_catalogue(self):
        """The rows that need no CEA program, computed again."""
        stored = evidence._catalogue()
        by_id = {row["id"]: row for row in stored["cases"]}
        self.assertEqual(len(by_id), len(stored["cases"]))
        computed = vv.make_report(vv.load_catalog(), require_external=False)
        self.assertEqual({row["id"] for row in computed["cases"]}, set(by_id))
        for row in computed["cases"]:
            if row["status"] == "skipped":
                self.assertEqual(row["source"]["kind"], "independent_solver")
                continue
            old = by_id[row["id"]]
            self.assertEqual(row["status"], old["status"], row["id"])
            found = differences({key: item["actual"] for key, item in old["metrics"].items()},
                                {key: item["actual"] for key, item in row["metrics"].items()},
                                "tolerance", tolerance=1e-9)
            self.assertEqual(found, (), row["id"])

    def test_runs_name_the_stored_file(self):
        latest = evidence._stored("runs.json")["catalogue"][0]
        report = evidence._catalogue()
        self.assertEqual((latest["date"], latest["rows"], latest["comparisons"]),
                         (report["generated_at_utc"][:10], len(report["cases"]), report["comparison_count"]))

    def test_every_form_was_solved_in_a_browser(self):
        record = evidence._stored("browser_forms.json")
        page = (ROOT / "src" / "rocket_propulsion" / "web" / "index.html").read_text("utf-8")
        self.assertEqual(sorted(row["form"] for row in record["rows"]),
                         sorted(re.findall(r'<form\b[^>]*\bid="([^"]+)"', page)),
                         "run: PYTHONPATH=src node scripts/verify_web_forms.mjs verification/browser_forms.json")
        self.assertEqual(record["failed"], 0)


class CapabilityFile(unittest.TestCase):
    def test_entries_are_complete(self):
        data = evidence._stored("capabilities.json")
        entries = data["capabilities"]
        self.assertEqual([item["id"] for item in entries], [f"C-{number:02d}" for number in range(1, len(entries) + 1)])
        for item in entries:
            with self.subTest(item["id"]):
                self.assertIn(str(item["class"]), data["classes"])
                self.assertTrue(item["name"] and item["group"])
                if item["class"] in (1, 2, 3):
                    self.assertTrue(item["evidence"])
                if item["class"] == 2:
                    self.assertTrue(item["measured"].startswith("yes"), item["measured"])
                if item["class"] in (4, 5, 6):
                    self.assertTrue(item["limit"], "a gap needs a description")


class Links(unittest.TestCase):
    def test_links_and_anchors_of_the_guides(self):
        broken = []
        for page in PAGES:
            text = page.read_text("utf-8")
            for target in LINK.findall(re.sub(r"```.*?```", "", text, flags=re.DOTALL)):
                if re.match(r"[a-z]+:", target):
                    continue
                name, _, anchor = target.partition("#")
                file = (page.parent / name).resolve() if name else page
                if not file.exists() or anchor and file.suffix == ".md" and anchor not in anchors(file.read_text("utf-8")):
                    broken.append(f"{page.name}: {target}")
        self.assertEqual(broken, [])


if __name__ == "__main__":
    unittest.main()
