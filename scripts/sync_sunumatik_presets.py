"""Vendor the Sunumatik presets that the browser workbench uses.

The web UI borrows its palette tokens, chart theme, table preset, focus-layout
pattern, Turkish number formatting, typefaces and duotone icons from the
Sunumatik preset library (https://github.com/ayberkdt/sunumatik). Copies live
under ``src/rocket_propulsion/web/vendor/sunumatik`` so the server works offline
and without the source checkout.

It also vendors the rocket 3D scene pages (``SCENE_PAGES``) with their whole static
dependency closure, three.js r184 included, under ``vendor/sunumatik/presets``. The 3D
library view embeds those pages, and the workbench's scene hosts import their modules.

    python scripts/sync_sunumatik_presets.py --source "<sunumatik checkout>" --ref origin/main
    python scripts/sync_sunumatik_presets.py --check

``--source`` copies and regenerates every file and rewrites PROVENANCE.json with
the source commit and SHA-256 hashes. With ``--ref`` the files come from that
commit (``git archive``), not from the working tree, so an edit in progress in the
checkout cannot leak in. ``--check`` re-hashes the vendored files and exits with
status 1 when any file is missing or differs from its record.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
VENDOR_ROOT = PROJECT_ROOT / "src" / "rocket_propulsion" / "web" / "vendor" / "sunumatik"
PROVENANCE = VENDOR_ROOT / "PROVENANCE.json"
SOURCE_REPOSITORY = "https://github.com/ayberkdt/sunumatik"

# Stylesheets are vendored as rule subsets: only the selectors the workbench uses are
# kept, so unused deck rules (violin, tooltip, gradient grounds, 1920 px stage type)
# do not enter the page's style budget. A rule survives when every selector in its
# list matches one of the patterns; @media blocks are filtered recursively.
CSS_SUBSETS = {
    "presets/color_themes/palette-library.css": (
        "palette-library.css", [r":root", r'\[data-palette="[^"]+"\]']),
    "presets/charts_icons/chart-theme.css": (
        "chart-theme.css", [
            r":root", r"\.sci-chart", r"\.sci-chart-legend",
            r'\.sci-chart \[data-series-slot="\d"\]',
            r"\.sci-chart \.series-line", r"\.sci-chart \.series-marker",
        ]),
    "presets/color_themes/components/table-presets.css": (
        "table-presets.css", [
            r"\.sci-table", r"\.sci-table (th|td)",
            r"\.sci-table thead th", r"\.sci-table tbody (td|th)",
            r"\.sci-table tbody tr:last-child (td|th)",
            r"\.sci-table--data (td|thead th):not\(:first-child\)",
        ]),
    "presets/core/pano-odak.css": (
        "pano-odak.css", [
            r"\.po-sekmeler", r'\.po-sekmeler \[role="tab"\]',
            r'\.po-sekmeler \[role="tab"\]\[aria-selected="true"\]',
            r'\.po-sekmeler \[role="tab"\]:focus-visible',
            r"\.po-panel", r"\.po-panel\[hidden\]",
        ]),
}

# (source path inside the Sunumatik checkout, vendored path)
COPIED = [
    ("presets/core/pano-odak.mjs", "pano-odak.mjs"),
    # pano-odak.mjs imports these two statically; without them the shell module never loads.
    ("presets/core/page-about.mjs", "page-about.mjs"),
    ("presets/core/chrome-slot.mjs", "chrome-slot.mjs"),
    ("presets/color_themes/typefaces/source-sans-3/source-sans-3.woff2",
     "typefaces/source-sans-3.woff2"),
    ("presets/color_themes/typefaces/source-sans-3/LICENSE", "typefaces/source-sans-3.LICENSE"),
    ("presets/color_themes/typefaces/jetbrains-mono/jetbrains-mono.woff2",
     "typefaces/jetbrains-mono.woff2"),
    ("presets/color_themes/typefaces/jetbrains-mono/LICENSE", "typefaces/jetbrains-mono.LICENSE"),
]

# Rocket 3D scene pages. Each page is vendored with its full static dependency closure
# (ES-module imports, lazy import() calls, <script>/<link> tags, CSS @import/url() and
# fetch()ed JSON) under the same relative layout, so every import resolves unchanged.
# The library view embeds these pages; the workbench's own scene hosts import their
# three.js modules directly. Redirect-only presets (roket_motor_tvc, roket_yakit_plum...)
# are reached through these pages' query parameters and are not vendored separately.
SCENE_PAGES = [
    "roket_lule_akis_3b", "roket_motor_3b", "roket_ileri_motor_3b", "roket_parca_3b",
    "roket_tank_3b", "roket_kati_3b", "roket_arac_3b", "rocket_anatomy",
    "roket_motor_kararsizlik", "roket_motor_hava_solumali", "roket_yakit_atlas",
    "roket_yakit_tane",
]
SCENE_PREFIX = "presets"
# dil.js shows a scene in English from that scene's own dictionary (core/ceviri/en/<page>.json,
# strings of the page's import closure). When text it cannot translate appears (canvas labels
# drawn by shared modules, for example) it falls back to the central dictionary. That file is
# 2.36 MB, so only the subset whose key fragments occur in the vendored scene code is generated.
SCENE_RUNTIME_EXTRAS = ["presets/core/dil.js",
                        *(f"presets/core/ceviri/en/{page}.json" for page in SCENE_PAGES)]
CENTRAL_DICTIONARY = "presets/core/ceviri/en.json"
DICTIONARY_NUMBER_SLOT = "⟨#⟩"   # dil.js writes numbers in keys as ⟨#⟩
# Media types the workbench server serves (api/server.py CONTENT_TYPES).
SERVED_SUFFIXES = {".html", ".css", ".js", ".mjs", ".json", ".svg", ".woff2"}
THREE_LICENSE_TARGET = f"{SCENE_PREFIX}/moon_advanced/vendor/three.LICENSE"
THREE_LICENSE_SOURCE = f"{SCENE_PREFIX}/moon_advanced/vendor/three.core.min.js"
THREE_LICENSE = """The MIT License

Copyright (c) 2010-2026 three.js authors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
"""
_DEPENDENCY_PATTERNS = [
    re.compile(r"""(?:\bimport|\bexport)\b[^'"`;]*?\bfrom\s*['"]([^'"]+)['"]"""),
    re.compile(r"""\bimport\s*['"]([^'"]+)['"]"""),
    re.compile(r"""\bimport\(\s*['"]([^'"]+)['"]\s*\)"""),
    re.compile(r"""new URL\(\s*['"]([^'"]+)['"]\s*,\s*import\.meta\.url"""),
    re.compile(r"""\bfetch\(\s*['"]([^'"]+\.json)['"]"""),
    re.compile(r"""<script[^>]*\ssrc=["']([^"']+)["']"""),
    re.compile(r"""<link[^>]*\shref=["']([^"']+)["']"""),
    re.compile(r"""@import\s+(?:url\()?['"]([^'"]+)['"]"""),
    re.compile(r"""url\(\s*['"]?([^'")]+\.(?:woff2|svg|json))['"]?\s*\)"""),
    re.compile(r'"three"\s*:\s*"([^"]+)"'),
]
_COMMENTS = re.compile(r"/\*.*?\*/|<!--.*?-->|^\s*//[^\n]*", re.DOTALL | re.MULTILINE)

PALETTE_SOURCE = "presets/color_themes/palette-library.json"
ICON_SOURCES = [
    "presets/charts_icons/icons/science-icons.svg",
    "presets/charts_icons/domain-icons/domain-icons.svg",
]
# One icon per workbench view plus the brand mark; all from the duotone v2 set.
ICONS = [
    "i-rocket", "i-fluid-flow", "i-shock-diamonds", "i-friction", "i-pressure",
    "i-work-energy", "i-entropy", "i-mixture-ratio", "i-propellant-tank",
    "i-nozzle-expansion", "i-nozzle-throat", "i-regenerative-cooling", "i-delta-v-burn",
    "i-thrust-curve", "i-rocket-stages",
    "i-specific-impulse", "i-pressure-fed", "i-feed-system", "i-hall-thruster",
    "i-hot-fire-test", "i-satellite-bus", "i-launch-trajectory",
    "i-molecule", "i-force-vector", "i-angle-theta", "i-heat-flow", "i-reentry", "i-max-q",
    "i-combustion-chamber",
]
SERIES_TOKENS = ("data1", "data2", "data3", "data4", "data5", "data6")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_commit(source: Path, scene_paths: list[str]) -> dict[str, object]:
    """Return the checkout commit and whether any vendored source path is modified."""

    def git(*arguments: str) -> str:
        # Only trailing whitespace is stripped: porcelain lines start with a status column
        # that may be a space, and stripping it shifts the path slice below.
        return subprocess.run(
            ["git", "-C", str(source), *arguments],
            check=True, capture_output=True, text=True,
        ).stdout.rstrip()

    paths = ([item[0] for item in COPIED] + list(CSS_SUBSETS) + [PALETTE_SOURCE, *ICON_SOURCES]
             + scene_paths)
    return {
        "commit": git("rev-parse", "HEAD"),
        "modified_source_paths": [line[3:] for line in git("status", "--porcelain", "--", *paths)
                                  .splitlines() if line],
    }


def export_ref(checkout: Path, ref: str, destination: Path) -> str:
    """Extract one committed revision of the checkout with git archive; return its full hash.

    A working tree can be mid-edit or on another branch; an archive of a named commit
    is exactly that commit, and nothing is written to the source repository.
    """

    commit = subprocess.run(["git", "-C", str(checkout), "rev-parse", "--verify", f"{ref}^{{commit}}"],
                            check=True, capture_output=True, text=True).stdout.strip()
    # core.autocrlf=false keeps the committed bytes, so hashes match on every machine.
    archive = subprocess.run(["git", "-C", str(checkout), "-c", "core.autocrlf=false", "archive",
                              "--format=tar", commit, "presets"],
                             check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        bundle.extractall(destination, filter="data")
    return commit


def relative_luminance(colour: str) -> float:
    """WCAG 2.2 relative luminance of a #RRGGBB colour."""

    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    red, green, blue = (int(colour[index:index + 2], 16) for index in (1, 3, 5))
    return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue)


def slim_palettes(source: Path) -> bytes:
    """Keep only palettes with six data series so every chart slot has a palette colour."""

    library = json.loads(source.read_text(encoding="utf-8"))
    palettes = []
    for palette in library["palettes"]:
        tokens = palette.get("tokens", {})
        if not all(token in tokens for token in SERIES_TOKENS):
            continue
        # Mode follows the measured canvas, not the descriptive tags (graticule-slate
        # is tagged "dark" yet has a light canvas).
        dark = relative_luminance(tokens["canvas"]) < 0.18
        palettes.append({
            "id": palette["id"],
            "name": palette.get("name") or palette.get("ad") or palette["id"],
            "dark": dark,
            "canvas": tokens["canvas"],
            "accent": tokens["accent"],
        })
    body = {"source": PALETTE_SOURCE, "palettes": palettes}
    return (json.dumps(body, ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def css_blocks(text: str) -> list[tuple[str, str]]:
    """Split CSS into top-level (prelude, body) pairs; comments are dropped."""

    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    blocks, index = [], 0
    while True:
        start = text.find("{", index)
        if start < 0:
            return blocks
        depth, cursor = 1, start + 1
        while depth:
            depth += {"{": 1, "}": -1}.get(text[cursor], 0)
            cursor += 1
        blocks.append((text[index:start].strip(), text[start + 1:cursor - 1]))
        index = cursor


def css_subset(text: str, patterns: list[str]) -> tuple[str, int, int]:
    """Keep rules whose every selector fully matches a pattern; return (css, kept, dropped)."""

    allowed = [re.compile(pattern) for pattern in patterns]
    kept, dropped, output = 0, 0, []
    for prelude, body in css_blocks(text):
        if prelude.startswith("@media"):
            inner, inner_kept, inner_dropped = css_subset(body, patterns)
            kept, dropped = kept + inner_kept, dropped + inner_dropped
            if inner_kept:
                output.append(f"{prelude} {{\n{inner}}}\n")
            continue
        selectors = [" ".join(part.split()) for part in prelude.split(",")]
        if prelude.startswith("@") or not all(
            any(rule.fullmatch(selector) for rule in allowed) for selector in selectors
        ):
            dropped += 1
            continue
        kept += 1
        declarations = "\n".join(f"  {line.strip()}" for line in body.strip().splitlines()
                                 if line.strip())
        output.append(f"{', '.join(selectors)} {{\n{declarations}\n}}\n")
    return "".join(output), kept, dropped


def icon_subset(sources: list[Path]) -> bytes:
    """Extract the listed <symbol> elements into one hidden sprite."""

    symbols: dict[str, str] = {}
    pattern = re.compile(r'<symbol id="([^"]+)".*?</symbol>', re.DOTALL)
    for source in sources:
        for match in pattern.finditer(source.read_text(encoding="utf-8")):
            symbols.setdefault(match.group(1), match.group(0))
    missing = [name for name in ICONS if name not in symbols]
    if missing:
        raise SystemExit(f"Icons missing from the Sunumatik sprites: {', '.join(missing)}")
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" style="display:none">',
        "  <!-- Sunumatik duotone v2 icons (science-icons + domain-icons), generated subset. -->",
        *(f"  {symbols[name]}" for name in ICONS),
        "</svg>",
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def scene_dependencies(path: Path) -> set[Path]:
    """Return the local files one scene file references; comments are ignored."""

    text = _COMMENTS.sub("", path.read_text(encoding="utf-8", errors="replace"))
    found: set[Path] = set()
    for pattern in _DEPENDENCY_PATTERNS:
        for spec in pattern.findall(text):
            if spec == "three" or "${" in spec or spec.startswith(("http:", "https:", "data:",
                                                                    "#", "//", "blob:")):
                continue
            spec = spec.split("?")[0].split("#")[0]
            if spec:
                found.add((path.parent / spec).resolve())
    return found


def scene_closure(source: Path) -> list[str]:
    """Collect every scene page's dependency closure, as checkout-relative POSIX paths."""

    root = source.resolve()
    entries = [root / SCENE_PREFIX / page / "index.html" for page in SCENE_PAGES]
    entries += [root / extra for extra in SCENE_RUNTIME_EXTRAS]
    seen: set[Path] = set()
    stack = list(entries)
    missing: list[str] = []
    while stack:
        path = stack.pop()
        if path in seen:
            continue
        if not path.is_file():
            missing.append(str(path))
            continue
        if root not in path.parents:
            raise SystemExit(f"Scene dependency outside the checkout: {path}")
        seen.add(path)
        if path.suffix in {".html", ".mjs", ".js", ".css"}:
            stack.extend(scene_dependencies(path) - seen)
    if missing:
        raise SystemExit("Scene dependencies not found:\n  " + "\n  ".join(sorted(missing)))
    unserved = sorted(str(path) for path in seen if path.suffix not in SERVED_SUFFIXES)
    if unserved:
        raise SystemExit("Scene files the server would not serve:\n  " + "\n  ".join(unserved))
    return sorted(path.relative_to(root).as_posix() for path in seen)


def dictionary_subset(source: Path, scene_paths: list[str]) -> tuple[bytes, int, int]:
    """Keep central-dictionary entries whose literal fragments all occur in the scene code."""

    entries = json.loads((source / CENTRAL_DICTIONARY).read_text(encoding="utf-8"))
    code = " ".join(
        (source / path).read_text(encoding="utf-8", errors="replace") for path in scene_paths
        if Path(path).suffix in {".mjs", ".js", ".html"})
    code = " ".join(code.split())
    kept = {}
    for key, value in entries.items():
        fragments = [part.strip() for part in key.split(DICTIONARY_NUMBER_SLOT)]
        fragments = [part for part in fragments if len(part) >= 3]
        if fragments and all(part in code for part in fragments):
            kept[key] = value
    payload = (json.dumps(kept, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    return payload, len(kept), len(entries)


def sync(source: Path, pinned_commit: str | None = None) -> None:
    if not (source / "presets").is_dir():
        raise SystemExit(f"Not a Sunumatik checkout: {source}")
    VENDOR_ROOT.mkdir(parents=True, exist_ok=True)
    records = []
    for relative, target in COPIED:
        origin = source / relative
        destination = VENDOR_ROOT / target
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(origin.read_bytes())
        records.append({"path": target, "source": relative, "source_sha256": sha256(origin),
                        "sha256": sha256(destination), "transform": "copy"})
    for relative, (target, patterns) in CSS_SUBSETS.items():
        origin = source / relative
        css, kept, dropped = css_subset(origin.read_text(encoding="utf-8"), patterns)
        header = (f"/* Sunumatik {relative} — subset vendored by scripts/sync_sunumatik_presets.py.\n"
                  f"   {kept} rules kept, {dropped} unused rules dropped; source hash in PROVENANCE.json. */\n")
        destination = VENDOR_ROOT / target
        destination.write_text(header + css, encoding="utf-8")
        records.append({"path": target, "source": relative, "source_sha256": sha256(origin),
                        "sha256": sha256(destination),
                        "transform": f"rule subset: {kept} kept, {dropped} dropped"})
    generated = [
        ("palettes.json", [PALETTE_SOURCE], slim_palettes(source / PALETTE_SOURCE),
         "palettes with six data series: id, English name, mode, canvas and accent"),
        ("icons.svg", ICON_SOURCES, icon_subset([source / path for path in ICON_SOURCES]),
         f"symbol subset: {', '.join(ICONS)}"),
    ]
    for target, origins, payload, transform in generated:
        destination = VENDOR_ROOT / target
        destination.write_bytes(payload)
        records.append({"path": target, "source": origins,
                        "source_sha256": [sha256(source / path) for path in origins],
                        "sha256": sha256(destination), "transform": transform})
    scene_paths = scene_closure(source)
    scene_root = VENDOR_ROOT / SCENE_PREFIX
    if scene_root.exists():
        # The closure is regenerated whole, so files a scene no longer uses disappear.
        for stale in sorted(scene_root.rglob("*"), reverse=True):
            stale.unlink() if stale.is_file() else stale.rmdir()
    for relative in scene_paths:
        origin = source / relative
        destination = VENDOR_ROOT / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(origin.read_bytes())
        records.append({"path": relative, "source": relative, "source_sha256": sha256(origin),
                        "sha256": sha256(destination), "transform": "copy (scene closure)"})
    subset, kept, total = dictionary_subset(source, scene_paths)
    dictionary = VENDOR_ROOT / CENTRAL_DICTIONARY
    dictionary.parent.mkdir(parents=True, exist_ok=True)
    dictionary.write_bytes(subset)
    records.append({"path": CENTRAL_DICTIONARY, "source": CENTRAL_DICTIONARY,
                    "source_sha256": sha256(source / CENTRAL_DICTIONARY),
                    "sha256": sha256(dictionary),
                    "transform": f"entry subset: {kept} of {total} keys occur in the scene code"})
    licence = VENDOR_ROOT / THREE_LICENSE_TARGET
    licence.write_text(THREE_LICENSE, encoding="utf-8", newline="\n")
    records.append({"path": THREE_LICENSE_TARGET, "source": THREE_LICENSE_SOURCE,
                    "source_sha256": sha256(source / THREE_LICENSE_SOURCE),
                    "sha256": sha256(licence),
                    "transform": "MIT licence text for the SPDX MIT header of three.js r184"})
    origin_state = ({"commit": pinned_commit, "modified_source_paths": []} if pinned_commit
                    else source_commit(source, scene_paths))
    provenance = {
        "repository": SOURCE_REPOSITORY,
        **origin_state,
        "licenses": {
            "typefaces": "SIL OFL 1.1 (license text beside each font)",
            "presets": "Sunumatik, same author as this project",
            "three.js": f"MIT, r184 ({THREE_LICENSE_TARGET})",
        },
        "files": records,
    }
    PROVENANCE.write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
    print(f"Vendored {len(records)} files from {provenance['commit']} into {VENDOR_ROOT}")
    if provenance["modified_source_paths"]:
        print("WARNING: source paths have uncommitted changes:",
              ", ".join(provenance["modified_source_paths"]))


def check() -> int:
    if not PROVENANCE.is_file():
        print(f"Missing {PROVENANCE}")
        return 1
    records = json.loads(PROVENANCE.read_text(encoding="utf-8"))["files"]
    failures = []
    for record in records:
        path = VENDOR_ROOT / record["path"]
        if not path.is_file():
            failures.append(f"missing {record['path']}")
        elif sha256(path) != record["sha256"]:
            failures.append(f"changed {record['path']}")
    for failure in failures:
        print(failure)
    print(f"{len(records) - len(failures)}/{len(records)} vendored files match PROVENANCE.json")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--source", type=Path, help="Sunumatik checkout to vendor from.")
    group.add_argument("--check", action="store_true", help="Verify vendored file hashes.")
    parser.add_argument("--ref", help="Vendor this commit of --source (git archive) instead of "
                                      "its working tree, e.g. origin/main.")
    arguments = parser.parse_args()
    if arguments.check:
        return check()
    if arguments.ref:
        with tempfile.TemporaryDirectory() as extracted:
            commit = export_ref(arguments.source.resolve(), arguments.ref, Path(extracted))
            sync(Path(extracted), pinned_commit=commit)
        return 0
    sync(arguments.source.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
