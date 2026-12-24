"""Questions about the models, answered from the registry, the marked tests and the stored evidence.

    PYTHONPATH=src python -m scripts.knowledge ask acoustics-chamber-modes
    PYTHONPATH=src python -m scripts.knowledge affected rocket_propulsion.acoustics.chamber_modes
    PYTHONPATH=src python -m scripts.knowledge check
    PYTHONPATH=src python -m scripts.knowledge audit --ykn ../YKN

``ask`` answers seven questions about one model. ``affected`` takes a module, a function, a model or words of an equation, and
lists the models, tests, documents and stored results to look at when it changes. ``check`` names every claim of
``verification/claims.json`` that no test shows any more. ``audit`` runs the marked tests under YKN and reports each claim whose
tests are missing, failed or older than the code.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from rocket_propulsion.api.chain import STEPS
from rocket_propulsion.core.model_registry import LEVELS, model, model_ids

ROOT = Path(__file__).resolve().parents[1]
MARKER = "pytest.mark.ykn_claim"
#: Folder with what YKN reads and writes; Git ignores it.
WORK = ".science"
#: pytest without subtests. It reports a failed subtest beside its test, which then counts as passed for the plugin of YKN.
PYTEST = ("import contextlib, sys, unittest, pytest; unittest.TestCase.subTest = lambda *_, **__: contextlib.nullcontext(); "
          "sys.exit(pytest.main(sys.argv[1:]))")


# Claims and the tests behind them.

@dataclass(frozen=True, slots=True)
class Mark:
    """A test that shows a claim: its place, the kind of evidence and what it compares with."""

    claim: str
    test: str
    kind: str
    oracle: str
    reference: str


@cache
def claims(root: Path = ROOT) -> dict[str, dict[str, Any]]:
    """Claims by identifier."""
    return {item["id"]: item for item in json.loads((root / "verification" / "claims.json").read_text("utf-8"))["claims"]}


@cache
def marks(root: Path = ROOT) -> tuple[Mark, ...]:
    """Every marked test, read from the source of the tests without running it."""
    found: list[Mark] = []
    for path in sorted((root / "tests").glob("test_*.py")):
        text = path.read_text("utf-8")
        if MARKER in text:
            found += _marks_in(ast.parse(text), path.relative_to(root).as_posix())
    return tuple(found)


def _marks_in(body: ast.AST, place: str) -> Iterator[Mark]:
    for node in ast.iter_child_nodes(body):
        if isinstance(node, ast.ClassDef):
            yield from _marks_in(node, f"{place}::{node.name}")
        elif isinstance(node, ast.FunctionDef):
            for mark in node.decorator_list:
                if isinstance(mark, ast.Call) and ast.unparse(mark.func) == MARKER:
                    words = {item.arg: ast.literal_eval(item.value) for item in mark.keywords}
                    oracle = words.get("oracle", {})
                    yield Mark(ast.literal_eval(mark.args[0]), f"{place}::{node.name}", words.get("kind", "code_test"),
                               oracle.get("kind", "none"), oracle.get("revision", ""))


def problems(root: Path = ROOT) -> list[str]:
    """Claims without a test, tests without a claim, and names that lead nowhere."""
    known, shown, found = claims(root), marks(root), []
    for name, claim in known.items():
        tests = [mark for mark in shown if mark.claim == name]
        if not tests:
            found.append(f"{name}: unknown, no test shows it any more")
        elif not any(mark.kind == claim["requires"] for mark in tests):
            found.append(f"{name}: unknown, it needs evidence of the kind {claim['requires']}")
        if claim["model"] not in model_ids():
            found.append(f"{name}: there is no model called {claim['model']}")
        elif claim["output"] != "*" and claim["output"] not in {item["name"] for item in model(claim["model"]).outputs}:
            found.append(f"{name}: {claim['model']} has no output called {claim['output']}")
    return found + [f"{mark.test}: there is no claim called {mark.claim}" for mark in shown if mark.claim not in known]


def matrix(root: Path = ROOT) -> list[tuple[str, str, str, str]]:
    """Claim, statement, tests with what they compare with, and sources: the rows of the traceability matrix."""
    rows = []
    for name, claim in claims(root).items():
        tests = [f"`{mark.test.split('::', 1)[0].removeprefix('tests/')}` {mark.test.rsplit('::', 1)[1].removeprefix('test_').replace('_', ' ')}"
                 f" ({mark.oracle.replace('_', ' ')}: {mark.reference})" for mark in marks(root) if mark.claim == name]
        rows.append((f"{claim['model']}, `{claim['output']}`" if claim["output"] != "*" else claim["model"], claim["statement"],
                     "<br>".join(tests) or "**unknown**", ", ".join(claim["references"])))
    return rows


# What belongs together.

@cache
def _lock() -> Mapping[str, Any]:
    return json.loads((ROOT / "src" / "rocket_propulsion" / "models" / "sources.lock.json").read_text("utf-8"))


@cache
def _validation() -> dict[str, dict[str, Any]]:
    """Comparisons with measurements that use a model, by case."""
    return {path.parent.name: json.loads(path.read_text("utf-8")) for path in sorted((ROOT / "validation").glob("*/result.json"))}


def _outcomes(name: str, words: Sequence[str]) -> list[str]:
    """Quantities of all comparisons in which a model has points with one of some outcomes."""
    found = []
    for case, data in _validation().items():
        if name in data["calculated"]["models"]:
            for row in data["summary"]:
                counts = [f"{row[word]} of {row['points']} {word.replace('_', ' ')}" for word in words if row.get(word)]
                if counts:
                    place = ", ".join(str(row[key]) for key in ("model", "group", "split") if row.get(key))
                    found.append(f"{case}, {row['quantity']} ({place}): {', '.join(counts)}")
    return found


@cache
def _named_in(folder: str) -> dict[str, set[str]]:
    """Modules and names that each program of a folder imports, dotted, and the routes that it mentions."""
    files = {}
    for path in sorted((ROOT / folder).rglob("*.py")):
        text = path.read_text("utf-8")
        found = set(re.findall(r'"(/api/v1/[\w/-]+)"', text))
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Import):
                found |= {item.name for item in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                found |= {node.module} | {f"{node.module}.{item.name}" for item in node.names}
        files[path.relative_to(ROOT).as_posix()] = found
    return files


@cache
def _guides() -> dict[str, set[str]]:
    """Words of every guide, with dots, slashes and hyphens inside them split off as well."""
    return {path.relative_to(ROOT).as_posix(): set(re.findall(r"[\w/-]+", path.read_text("utf-8")))
            for path in (ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md")))}


@cache
def _file(symbol: str) -> str | None:
    """File of a module or of something in it, relative to the package."""
    parts = symbol.split(".")
    while len(parts) > 1:
        file = "/".join(parts[1:]) + ".py"
        if parts[0] == "rocket_propulsion" and (ROOT / "src" / "rocket_propulsion" / file).is_file():
            return file
        parts.pop()
    return None


@cache
def _files(name: str) -> frozenset[str]:
    """Files that the implementation of a model names."""
    return frozenset(file for symbol in model(name).implementation if (file := _file(symbol)))


def affected(target: str) -> dict[str, list[str]]:
    """What to look at when an equation, a function or a module changes.

    Parameters
    ----------
    target : str
        Identifier of a model, dotted name of a module or of something in it, or words that stand in an equation of the
        registry.

    Returns
    -------
    dict
        ``models`` that hold the changed code or equation, ``further_models`` that run it, ``routes``, ``tests`` that show claims
        about these models, ``test_files`` and ``programs`` that import the changed module or call a route of these models,
        ``documents`` and ``evidence``.

    Raises
    ------
    KeyError
        If nothing in the registry has the name or the words.
    """
    file = _file(target)
    if target in model_ids():
        direct = [target]
    elif file is not None:
        direct = [name for name in model_ids() if file in _files(name)]
    else:
        direct = [name for name in model_ids() if any(
            target.casefold() in f"{entry['statement']} {entry.get('source')} {entry.get('locator')}".casefold() for entry in model(name).equations)]
    if not direct and file is None:
        raise KeyError(f"No model, module or equation of the registry matches {target!r}.")
    # The files of these models that few others name; a solver of linear systems belongs to nobody.
    own = {file} if file else {item for name in direct for item in _files(name)
                               if sum(item in _files(other) for other in model_ids() if other not in direct) < 3}
    index = {item: place for place, item in enumerate(_lock()["files"])}
    further = [name for name, entry in _lock()["models"].items() if name not in direct and any(index.get(item) in entry["files"] for item in own)]
    modules = {"rocket_propulsion." + item.removesuffix(".py").replace("/", ".") for item in own}
    routes = [route for name in direct for route in model(name).routes]
    pages = {f"docs/{page}" for name in direct for page in (model(name).guide, *model(name).reviews)}
    words = {module.rsplit(".", 1)[1] for module in modules} | set(routes)
    cases = {f"validation/{case}/REPORT.md" for case, data in _validation().items() if set(direct) & set(data["calculated"]["models"])}
    return {
        "models": direct, "further_models": further, "routes": routes,
        "tests": [mark.test for mark in marks() if claims().get(mark.claim, {}).get("model") in direct],
        "test_files": [name for name, found in _named_in("tests").items() if found & (modules | set(routes))],
        "programs": [name for folder in ("scripts", "validation", "verification") for name, found in _named_in(folder).items()
                     if found & (modules | set(routes))],
        "documents": sorted(pages | {name for name, found in _guides().items() if found & words}),
        "evidence": sorted({str(entry["artifact"]) for name in direct for entry in model(name).evidence} | cases)}


# Seven questions.

def ask(name: str) -> list[tuple[str, list[str]]]:
    """Answers to seven questions about one model.

    Parameters
    ----------
    name : str
        Identifier from the registry.

    Returns
    -------
    list of (question, answers)
    """
    item, reading = model(name), _reading()
    capability = next(entry for entry in json.loads((ROOT / "verification" / "capabilities.json").read_text("utf-8"))["capabilities"]
                      if entry["id"] == item.capability)
    tests = [f"{claims()[mark.claim]['statement']} [{mark.test}]" for mark in marks() if claims().get(mark.claim, {}).get("model") == name]
    checks = [f"{entry['output']}: {entry['statement']} [{entry['artifact']}]" for entry in item.evidence
              if entry["kind"] != "experiment" and entry["outcome"] != "outside_declared_limit"]
    published = [f"{entry['output']}: {entry['statement']} [{entry['artifact']}]" for entry in item.evidence
                 if entry["kind"] in ("experiment", "published_table") and entry["outcome"] != "outside_declared_limit"]
    against = [f"{entry['output']}: {entry['statement']} [{entry['artifact']}]" for entry in item.evidence if entry["outcome"] == "outside_declared_limit"]
    dependents = [other for other in model_ids() if name in model(other).depends_on]
    change = affected(name)
    return [
        ("Why is this model used?", [f"{item.title}: {LEVELS[item.level]}", f"{capability['id']} {capability['name']}: {capability['evidence']}",
                                     f"Explained in docs/{item.guide}"]),
        ("Which assumptions cause its limits?", [*item.assumptions.values(), *(str(limit) for limit in item.numerical_limits),
                                                 *(f"{entry['condition']}: {entry['behaviour']}" for entry in item.failure_modes),
                                                 f"Limit of the capability: {capability['limit']}"]),
        ("Which tests would detect a wrong implementation?", [*tests, *checks]),
        ("Which published results support it?", [*published, *_outcomes(name, ("consistent",)), *dict.fromkeys(
            f"equations from {entry['source']}, {entry.get('locator') or 'no place named'}: "
            f"{reading.get(str(entry['source']), 'not_recorded').replace('_', ' ')}" for entry in item.equations if entry.get("source"))]),
        ("Which evidence contradicts it?", [*against, *_outcomes(name, ("model_error",))]),
        ("What depends on it?", [*(f"model {other}" for other in dependents), *(f"route {route}" for route in item.routes),
                                 *(f"step of the chain: {step.source} -> {step.target}" for step in STEPS if name in (step.source, step.target))]),
        ("What is affected if its equations change?", [f"{key.replace('_', ' ')}: {', '.join(value)}" for key, value in change.items() if value]),
    ]


@cache
def _reading() -> dict[str, str]:
    """How far each source was read."""
    data = json.loads((ROOT / "docs" / "references.json").read_text("utf-8"))
    return {entry["key"]: entry["reading"]["status"] for section in data["sections"] for entry in section["references"]}


# The audit under YKN.

def export(digests: Mapping[str, str], root: Path = ROOT) -> None:
    """Write methods and claims in the format of YKN.

    Parameters
    ----------
    digests : mapping
        Digest of the source of every function, from the catalogue of YKN. A model is what its functions and classes do, so
        a change of any of them makes the evidence for its claims old.
    root : Path, optional
        Project to write to.
    """
    for folder in ("methods", "claims"):
        (root / WORK / folder).mkdir(parents=True, exist_ok=True)
    named = claims(root)
    for name in sorted({claim["model"] for claim in named.values()}):
        item, identifier = model(name), f"rpl.{name.replace('-', '_')}"
        own = [claim for claim in named.values() if claim["model"] == name]
        symbols = [symbol for symbol in digests if any(symbol == part or symbol.startswith(f"{part}.") for part in item.implementation)]
        method = {"schema_version": "1.0", "method_id": identifier, "revision": item.revision, "operation": identifier, "summary": item.title[:200],
                  "implementations": [{"symbol": symbol, "backend": "python", "source_digest": digests[symbol]} for symbol in symbols[:32]],
                  "citations": [], "inputs": [], "outputs": [{"name": "result", "semantic": identifier, "shape": []}], "conditions": [],
                  "lifecycle": "experimental", "required_claims": [
                      {"claim_id": claim["id"], "proposition": claim["statement"], "requirement": {"kind": claim["requires"]}} for claim in own]}
        (root / WORK / "methods" / f"{name}.method.json").write_text(json.dumps(method, indent=1) + "\n", "utf-8")
        for claim in own:
            text = {"schema_version": "1.0", "claim_id": claim["id"], "subject": {"kind": "method", "id": identifier},
                    "proposition": claim["statement"], "scope": {}, "requirement": {"kind": claim["requires"]}}
            (root / WORK / "claims" / f"{name}-{claim['id'].partition('#')[2]}.claims.json").write_text(json.dumps(text, indent=1) + "\n", "utf-8")


def audit(ykn: Path, root: Path = ROOT) -> dict[str, str]:
    """Run the marked tests and let YKN judge every claim.

    Parameters
    ----------
    ykn : Path
        Clone of the repository YKN.
    root : Path, optional
        Project with ``[tool.ykn]`` in its ``pyproject.toml``.

    Returns
    -------
    dict
        ``supported``, ``unsupported`` or another state of YKN for every claim.
    """
    environment = {**os.environ, "PYTHONPATH": f"{ykn / 'src'}{os.pathsep}{root / 'src'}"}

    def run(*arguments: str) -> None:
        subprocess.run([sys.executable, *arguments], cwd=root, env=environment, check=False)

    for folder in ("methods", "claims"):
        shutil.rmtree(root / WORK / folder, ignore_errors=True)
    run("-m", "ykn", "catalog", "build")
    symbols = json.loads((root / WORK / "catalog.json").read_text("utf-8"))["symbols"]
    export({item["symbol"]: item["digest"]["ast"] for item in symbols}, root)
    run("-m", "ykn", "catalog", "build")
    if tests := sorted({mark.test.split("::")[0] for mark in marks(root)}):
        run("-c", PYTEST, "-q", "-p", "ykn.evidence.pytest_plugin", "--ykn-evidence", "-m", "ykn_claim", *tests)
    output = root / WORK / "audit.json"
    output.unlink(missing_ok=True)
    run("-m", "ykn", "evidence", "audit", "--policy", "development", "--output", str(output))
    return {item["claim_id"]: item["support"] for item in json.loads(output.read_text("utf-8"))["claims"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ask", help="seven questions about a model").add_argument("model")
    commands.add_parser("affected", help="what to look at when something changes").add_argument("target")
    commands.add_parser("check", help="claims that no test shows")
    commands.add_parser("audit", help="run the marked tests under YKN").add_argument("--ykn", type=Path, required=True)
    arguments = parser.parse_args()
    if arguments.command == "ask":
        for question, answers in ask(arguments.model):
            print(f"## {question}\n\n" + ("\n".join(f"- {answer}" for answer in answers) or "Nothing is recorded.") + "\n")
        return 0
    if arguments.command == "affected":
        for key, found in affected(arguments.target).items():
            print(f"{key.replace('_', ' ')} ({len(found)}):\n" + "".join(f"  {item}\n" for item in found))
        return 0
    if arguments.command == "check":
        found = problems()
        print("\n".join(found) or f"Tests show all {len(claims())} claims.")
        return int(bool(found))
    states = audit(arguments.ykn.resolve())
    missing = {name: state for name, state in states.items() if state != "supported"}
    print("\n".join(f"{name}: {state}" for name, state in missing.items()) or f"All {len(states)} claims are supported.")
    return int(bool(missing))


if __name__ == "__main__":
    raise SystemExit(main())
