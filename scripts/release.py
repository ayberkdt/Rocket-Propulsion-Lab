"""Check, build and verify a release.

    PYTHONPATH=src python -m scripts.release check
    PYTHONPATH=src python -m scripts.release build [--output dist] [--ykn ../YKN]
    PYTHONPATH=src python -m scripts.release verify ARCHIVE

``check`` lists everything that keeps this state from being released. ``build`` runs it, builds wheel and source
distribution and writes an archive with the evidence of the version: the stored results, the revision of every
model, the answers of all routes, their origin as a document of W3C PROV and a digest of each file. With a clone of YKN it
first runs the tests behind every claim and adds the claims with this evidence as JSON, PROV and RO-Crate. ``verify`` is for
somebody else: it calculates the answers of all routes with the installed version and compares them with those in the archive
by the classes of ``docs/NUMERICAL_POLICY.md``.

Tagging and uploading are left to a person.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import platform
import re
import subprocess
import sys
import tomllib
import zipfile
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from rocket_propulsion import __version__
from rocket_propulsion.api.answers import answer
from rocket_propulsion.core import model_registry
from rocket_propulsion.core.provenance import provenance

from . import knowledge, platform_fingerprint

ROOT = Path(__file__).resolve().parents[1]
#: What the archive keeps: stored results, declarations with their data, and the texts that state them.
KEPT = ("README.md", "CITATION.cff", "docs/RELEASE_NOTES.md", "docs/VALIDATION_REPORT.md", "docs/CAPABILITIES.md",
        "docs/references.json", "verification/*.json", "verification/euler_modes/*.json", "verification/euler_modes/*.md",
        "verification/nozzle_layer/*.json", "verification/nozzle_layer/*.md", "verification/step_export/*.json", "verification/step_export/*.md",
        "validation/*/*.json", "validation/*/*.md", "validation/*/*.png", "validation/*/data/*.json", "data/*",
        "research/*.md", "research/*/*.json", "research/*/*.md", "benchmarks/*.json", "tests/reference_data/route_examples.json",
        "src/rocket_propulsion/models/*.json")
ANSWERS, MANIFEST = "answers.json", "manifest.json"


def versions() -> dict[str, str | None]:
    """The version as each place states it."""
    citation = re.search(r"^version: *(\S+)$", (ROOT / "CITATION.cff").read_text("utf-8"), re.MULTILINE)
    notes = re.search(r"^## (\d+\.\d+\.\d+)", (ROOT / "docs" / "RELEASE_NOTES.md").read_text("utf-8"), re.MULTILINE)
    return {"package": __version__,
            "pyproject.toml": tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"],
            "CITATION.cff": citation and citation.group(1), "docs/RELEASE_NOTES.md": notes and notes.group(1)}


def _git(*arguments: str) -> str:
    return subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def problems(*, clean: bool = True) -> list[str]:
    """Everything that keeps this state from being released."""
    # These need the packages of a developer; ``verify`` has to work with the library alone.
    from benchmarks import work
    from validation import protocol

    from . import evidence, measurement_data, model_revisions

    found = [f"{name} states version {value}, the package {__version__}" for name, value in versions().items()
             if value != __version__]
    found += [f"out of date: {item}" for item in evidence.outdated()]
    found += [f"does not fit the originals: {name}" for name in measurement_data.stale()]
    found += [f"model without a decision about its revision: {name}" for name in model_revisions.undecided()]
    for case in protocol.cases():
        found += [line for line in (*protocol.problems(case), protocol.order(case)) if line]
    found += [f"more work than stored: {line}" for line in work.compare(work.measure())[0]]
    if clean and _git("status", "--porcelain"):
        found.append("the working tree has changes that are not committed")
    return found


def research_object(ykn: Path) -> dict[str, bytes]:
    """Every claim with its evidence, judged and written by YKN. A claim without support stops the release."""
    open_claims = {name: state for name, state in knowledge.audit(ykn).items() if state != "supported"}
    if open_claims:
        raise SystemExit("\n".join(f"claim {name} is {state}" for name, state in open_claims.items()))
    environment = {**os.environ, "PYTHONPATH": f"{ykn / 'src'}{os.pathsep}{ROOT / 'src'}"}
    written = datetime.fromtimestamp(int(_git("show", "-s", "--format=%ct", "HEAD")), UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    with TemporaryDirectory() as folder:
        target = Path(folder) / "export"
        done = subprocess.run([sys.executable, "-m", "ykn", "export", "--format", "json,markdown,prov,ro-crate", "--output", str(target),
                               "--generated-at", written], cwd=ROOT, env=environment, check=False)
        if done.returncode not in (0, 3):  # 3: written, but a field is empty that YKN expects, here the licence of the crate
            raise SystemExit(f"YKN could not write the claims (code {done.returncode}).")
        return {f"research_object/{path.relative_to(target).as_posix()}": path.read_bytes() for path in sorted(target.rglob("*")) if path.is_file()}


def archive(answers: dict[str, Any], commit: str, more: Mapping[str, bytes] | None = None) -> bytes:
    """Evidence of this version as a ZIP file; the same content gives the same bytes."""
    files = {path.relative_to(ROOT).as_posix(): path.read_bytes().replace(b"\r\n", b"\n") if path.suffix != ".png"
             else path.read_bytes() for pattern in KEPT for path in sorted(ROOT.glob(pattern))}
    files.update(more or {})
    files[ANSWERS] = (json.dumps(answers, indent=0, sort_keys=True) + "\n").encode()
    manifest = {
        "schema": 1, "name": "Rocket Propulsion Lab", "version": __version__, "commit": commit,
        "python": platform.python_version(), "system": f"{platform.system()} {platform.machine()}",
        "models": {name: model_registry.model(name).revision for name in model_registry.model_ids()},
        "files": {name: hashlib.sha256(content).hexdigest() for name, content in sorted(files.items())}}
    files[MANIFEST] = (json.dumps(manifest, indent=1) + "\n").encode()
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as target:
        for name, content in sorted(files.items()):
            entry = zipfile.ZipInfo(f"rocket-propulsion-lab-{__version__}-evidence/{name}", (1980, 1, 1, 0, 0, 0))
            entry.compress_type, entry.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            target.writestr(entry, content)
    return stream.getvalue()


def _answers(left_out: list[str] | None = None) -> dict[str, Any]:
    return {"python": platform.python_version(), "system": platform.system(), "machine": platform.machine(),
            "answers": platform_fingerprint.answers(left_out)}


def origin(answers: Mapping[str, Any]) -> bytes:
    """Where the answers of these routes to their examples come from, in the terms of W3C PROV."""
    examples = json.loads(platform_fingerprint.EXAMPLES.read_text("utf-8"))
    document = provenance(answer(route, dict(examples[route]))["record"] for route in sorted(answers))
    return (json.dumps(document, indent=0) + "\n").encode()


def build(output: Path, ykn: Path | None = None) -> list[Path]:
    """Packages and evidence of this version."""
    more, answers = research_object(ykn) if ykn is not None else {}, _answers()
    more["provenance.jsonld"] = origin(answers["answers"])
    output.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "build", "--outdir", str(output), str(ROOT)], check=True)
    target = output / f"rocket-propulsion-lab-{__version__}-evidence.zip"
    target.write_bytes(archive(answers, _git("rev-parse", "HEAD"), more))
    return sorted(output.glob(f"*{__version__}*"))


def verify(path: Path, left_out: list[str] | None = None) -> list[str]:
    """What is wrong with an archive, or what this installation answers differently.

    Routes whose optional package is not installed here go to the list ``left_out``.
    """
    with zipfile.ZipFile(path) as source:
        contents = {name.split("/", 1)[1]: source.read(name) for name in source.namelist()}
    manifest = json.loads(contents[MANIFEST])
    found = [f"{name} does not have the digest of the manifest" for name, sha in manifest["files"].items()
             if hashlib.sha256(contents.get(name, b"")).hexdigest() != sha]
    if manifest["version"] != __version__:
        return [*found, f"the archive belongs to version {manifest['version']}, installed is {__version__}"]
    changed = [name for name, revision in manifest["models"].items() if model_registry.model(name).revision != revision]
    found += [f"model {name} has another revision here" for name in changed]
    archived, missing = json.loads(contents[ANSWERS]), [] if left_out is None else left_out
    own = _answers(missing)
    for route in missing:
        archived["answers"].pop(route, None)
    return found + platform_fingerprint.compare(archived, own)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    order = commands.add_parser("build")
    order.add_argument("--output", type=Path, default=ROOT / "dist")
    order.add_argument("--ykn", type=Path, help="clone of YKN, to audit the claims and add them with their evidence")
    commands.add_parser("verify").add_argument("archive", type=Path)
    chosen = parser.parse_args()
    if chosen.command == "verify":
        missing: list[str] = []
        found = verify(chosen.archive, missing)
        count = len(platform_fingerprint.ROUTES) - len(missing)
        print("\n".join(found) or f"The archive is intact, and this installation gives the archived answers of {count} routes.")
        if missing:
            print(f"Not compared, because an optional package is not installed: {', '.join(missing)}")
        return int(bool(found))
    found = problems()
    if found:
        print("\n".join(found), file=sys.stderr)
        return 1
    print("Nothing keeps this state from being released.")
    if chosen.command == "build":
        print("\n".join(str(item) for item in build(chosen.output, chosen.ykn and chosen.ykn.resolve())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
