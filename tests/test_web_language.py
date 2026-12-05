"""The workbench's own UI files are English-only.

Vendored Sunumatik scenes (web/vendor/) keep their source identifiers and are
translated by their own dictionaries, so they are out of scope here.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "src" / "rocket_propulsion" / "web"
UI_SUFFIXES = {".html", ".js", ".mjs", ".css"}
TURKISH_LETTERS = re.compile(r"[çğıöşüÇĞİÖŞÜ]")

# Proper names that legitimately carry these letters: {file name: {exact token, ...}}.
ALLOWED: dict[str, set[str]] = {}


def ui_files() -> list[Path]:
    """Top-level UI files plus the workbench's own 3D scene pages (web/scenes/)."""
    folders = (WEB, WEB / "scenes")
    return sorted(path for folder in folders for path in folder.iterdir()
                  if path.is_file() and path.suffix in UI_SUFFIXES)


class WebLanguageTests(unittest.TestCase):
    def test_ui_files_exist(self) -> None:
        names = {path.name for path in ui_files()}
        self.assertTrue({"index.html", "app.js", "shell.mjs", "styles.css", "host.mjs", "nozzle-flow.mjs"} <= names)

    def test_no_turkish_letters_in_ui_files(self) -> None:
        offenders = []
        for path in ui_files():
            allowed = ALLOWED.get(path.name, set())
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                for word in re.findall(r"\S+", line):
                    if TURKISH_LETTERS.search(word) and word not in allowed:
                        offenders.append(f"{path.name}:{number}: {word}")
        self.assertEqual(offenders, [], "\n".join(offenders[:40]))

    def test_document_language_is_english(self) -> None:
        html = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertRegex(html, r'<html[^>]*\blang="en"')


if __name__ == "__main__":
    unittest.main()
