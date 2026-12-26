"""Decide whether a changed source file changes results, and store the decision.

    PYTHONPATH=src python -m scripts.model_revisions                    # list models whose files changed; exit code 1
    PYTHONPATH=src python -m scripts.model_revisions --keep "reason"    # the results are the same
    PYTHONPATH=src python -m scripts.model_revisions --raise MODEL "what changed"

``src/rocket_propulsion/models/sources.lock.json`` holds, for every model, the source files that take
part in its calculation, their digests and the revision they belong to. The files are found by
following the imports from the functions named in the model's description. A change of any of them
needs a decision: the revision stays, or it rises.

``--keep`` runs the example of every affected route and compares the numbers with
``verification/route_answers.json`` by the rules of ``docs/NUMERICAL_POLICY.md``. It refuses if a number
moved or disappeared; an additional output does not change the ones before it. ``--raise`` stores the new numbers. Both write the decision to ``verification/revisions.json``.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections.abc import Iterable
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

from rocket_propulsion.api.routes import ROUTES, dispatch_calculation
from rocket_propulsion.core import model_registry
from rocket_propulsion.core.records import digest

from . import platform_fingerprint

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src"
PACKAGE = SOURCE / "rocket_propulsion"
LOCK = PACKAGE / "models" / "sources.lock.json"
ANSWERS = ROOT / "verification" / "route_answers.json"
DECISIONS = ROOT / "verification" / "revisions.json"
EXAMPLES = ROOT / "tests" / "reference_data" / "route_examples.json"
DATA_SETS = {
    "thermochemistry/data/nasa_cea_condensed.json": "NASA CEA thermo.inp, condensed species (commit 2f79a64)",
    "thermochemistry/data/nasa_cea_thermo.json": "NASA CEA thermo.inp, gas species (commit 2f79a64)",
    "thermochemistry/data/nasa_cea_transport.json": "NASA CEA trans.inp",
    "thermochemistry/data/nasa_glenn_2002.json": "NASA Glenn coefficients, NASA/TP-2002-211556",
    "thermodynamics/real_fluids/data/wall_transport.json": "NIST Chemistry WebBook SRD 69, transport isobars",
}
KEPT_LIST_ITEMS = 5  # numbers of a long list that are stored


# Source files.

@cache
def _tree(module: str) -> ast.Module | None:
    path = _file(module)
    return ast.parse(path.read_text("utf-8")) if path else None


@cache
def _file(module: str) -> Path | None:
    base = SOURCE.joinpath(*module.split("."))
    for path in (base / "__init__.py", base.with_suffix(".py")):
        if path.exists():
            return path
    return None


def _imports(module: str) -> list[tuple[str, str | None]]:
    """Pairs of module and imported name of every import inside the package."""
    tree, path = _tree(module), _file(module)
    if tree is None or path is None:
        return []
    package = module if path.name == "__init__.py" else module.rpartition(".")[0]
    found: list[tuple[str, str | None]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [(item.name, None) for item in node.names if item.name.startswith("rocket_propulsion")]
        elif isinstance(node, ast.ImportFrom):
            name = node.module or ""
            if node.level:
                parts = package.split(".")
                name = ".".join([*parts[:len(parts) - node.level + 1], *([name] if name else [])])
            if name.startswith("rocket_propulsion"):
                found += [(name, item.name) for item in node.names]
    return found


@cache
def _home(module: str, name: str | None) -> str:
    """Module that defines an imported name, looked up through the ``__init__`` files."""
    if name is None:
        return module
    if _file(f"{module}.{name}"):
        return f"{module}.{name}"
    path = _file(module)
    if path is not None and path.name == "__init__.py":
        for source, item in _imports(module):
            if item == name and (source, item) != (module, name):
                return _home(source, item)
    return module


def home_of(module: str, name: str) -> str:
    """File, relative to the package, that defines what ``from module import name`` finds; empty if there is none."""
    path = _file(_home(module, name))
    return path.relative_to(PACKAGE).as_posix() if path else ""


def imported_files(file: str) -> set[str]:
    """Files of the package from which a file takes something, both relative to the package."""
    module = ".".join(["rocket_propulsion", *Path(file).with_suffix("").parts]).removesuffix(".__init__")
    return {home_of(source, name or "") for source, name in _imports(module)} - {"", file}


@cache
def _closure(module: str) -> frozenset[str]:
    seen = {module}
    queue = [module]
    while queue:
        for source, name in _imports(queue.pop()):
            home = _home(source, name)
            if home not in seen:
                seen.add(home)
                queue.append(home)
    return frozenset(seen)


def files_of(name: str) -> list[str]:
    """Source files and data sets behind one model, relative to the package."""
    described = model_registry.model(name)
    modules: set[str] = set()
    for symbol in described.implementation:
        parent, _, item = symbol.rpartition(".")
        modules |= _closure(_home(parent, item))
    # The adapter of a route turns the request into arguments. Its own imports belong to other routes as well.
    modules |= {ROUTES[route].__module__ for route in described.routes}
    # The registry describes models and takes no part in a calculation.
    modules -= {"rocket_propulsion.core.model_registry", "rocket_propulsion.core.records", "rocket_propulsion.core.metadata"}
    files = {path.relative_to(PACKAGE).as_posix(): path for module in modules if (path := _file(module)) is not None}
    text = "".join(path.read_text("utf-8") for path in files.values())
    return sorted([*files, *(item for item in DATA_SETS if f'"{Path(item).name}"' in text)])


def build_lock() -> dict[str, Any]:
    """The lock that belongs to the present files."""
    by_model = {name: files_of(name) for name in model_registry.model_ids()}
    files = sorted({file for found in by_model.values() for file in found})
    place = {file: index for index, file in enumerate(files)}
    return {
        "schema": "rpl-source-lock/1", "files": files, "data": DATA_SETS,
        "models": {name: {
            "revision": model_registry.model(name).revision, "files": [place[file] for file in found],
            "digest": digest({file: model_registry.file_digest(file) for file in found if file.endswith(".py")}),
        } for name, found in by_model.items()},
    }


def changed_models(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """Models whose files, digest or revision differ from the stored decision."""
    def facts(lock: dict[str, Any], name: str) -> Any:
        entry = lock["models"].get(name)
        return entry and (entry["revision"], entry["digest"], [lock["files"][index] for index in entry["files"]])
    return [name for name in sorted({*old["models"], *new["models"]}) if facts(old, name) != facts(new, name)]


def leave_open(new: dict[str, Any], old: dict[str, Any], names: Iterable[str]) -> None:
    """Keep the decision about these models open: a known one has its old digest in the new lock, and a new one does not stand there yet."""
    for name in names:
        if name in old["models"]:
            new["models"][name] = {**new["models"][name], "digest": old["models"][name]["digest"]}
        else:
            del new["models"][name]


# Numbers.

def undecided() -> list[str]:
    """Models whose files changed since the last decision."""
    return changed_models(json.loads(LOCK.read_text("utf-8")), build_lock())


def numbers(value: Any) -> Any:
    """The numbers of an answer; of a long list a few that are spread over it."""
    if isinstance(value, dict):
        kept = {key: numbers(item) for key, item in value.items()}
        return {key: item for key, item in kept.items() if item is not None}
    if isinstance(value, (list, tuple)):
        items = list(value)
        if len(items) > KEPT_LIST_ITEMS:
            step = (len(items) - 1) / (KEPT_LIST_ITEMS - 1)
            items = [items[round(index * step)] for index in range(KEPT_LIST_ITEMS)]
        kept_items = [numbers(item) for item in items]
        return {"length": len(value), "items": kept_items} if any(item is not None for item in kept_items) else None
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def run_examples(routes: list[str]) -> dict[str, Any]:
    examples = json.loads(EXAMPLES.read_text("utf-8"))
    return {route: numbers(json.loads(json.dumps(dispatch_calculation(route, dict(examples[route])))))
            for route in sorted(routes)}


def moved(old: dict[str, Any], new: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Numbers that changed by more than 1e-8 of their value and by more than another machine changes them, and new numbers."""
    changes, additions = [], []
    for route, answer in new.items():
        if route not in old:
            additions.append(f"{route}: a new route")
            continue
        for item in platform_fingerprint.unequal(route, old.get(route), answer, accepted=1e-8):
            place = additions if (item.first, item.second) == ("absent", "present") else changes
            place.append(f"{route} {item.path}: {item.first} -> {item.second}")
    return changes, additions


def _write(path: Path, value: Any, indent: int | None = 1) -> None:
    path.write_text(json.dumps(value, indent=indent, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--keep", metavar="REASON", help="the results are the same")
    choice.add_argument("--raise", nargs=2, metavar=("MODEL", "CHANGE"), dest="raised", help="the results of a model changed")
    choice.add_argument("--start", action="store_true", help=argparse.SUPPRESS)
    arguments = parser.parse_args()
    if arguments.raised:
        name, change = arguments.raised
        path = PACKAGE / "models" / f"{name}.json"
        raw = json.loads(path.read_text("utf-8"))
        raw["revision"] += 1
        raw["history"].append({"revision": raw["revision"], "release": model_registry.package_version(), "change": change})
        _write(path, raw)
        model_registry.model.cache_clear()
    new = build_lock()
    old = json.loads(LOCK.read_text("utf-8")) if LOCK.exists() else {"files": [], "models": {}}
    changed = changed_models(old, new)
    if not (arguments.keep or arguments.raised or arguments.start):
        for name in changed:
            print(name)
        if changed:
            print(f"{len(changed)} models rest on changed files. Decide with --keep or --raise; see docs/MODEL_REGISTRY.md.")
        return int(bool(changed))
    if arguments.raised:
        affected = [name for name in changed if name == arguments.raised[0] or arguments.raised[0] in
                    model_registry.model(name).depends_on]
    else:
        affected = changed
    routes = [route for name in affected for route in model_registry.model(name).routes]
    stored = json.loads(ANSWERS.read_text("utf-8")) if ANSWERS.exists() else {}
    fresh = run_examples(routes)
    found, additions = moved(stored, fresh) if arguments.keep else ([], [])
    if found:
        print("\n".join(found[:40]))
        print(f"{len(found)} numbers moved. Raise the revision of the models whose results changed.")
        return 1
    if additions:
        print("New outputs:", *additions[:40], sep="\n")
        _write(ANSWERS, {**stored, **fresh}, None)
    if not arguments.keep:
        _write(ANSWERS, {**stored, **fresh}, None)
        leave_open(new, old, set(changed) - set(affected))
    _write(LOCK, new)
    log = json.loads(DECISIONS.read_text("utf-8")) if DECISIONS.exists() else []
    log.append({"date": date.today().isoformat(),
                "decision": "raised" if arguments.raised else "kept" if arguments.keep else "first state",
                "reason": arguments.raised[1] if arguments.raised else arguments.keep or "start of the registry",
                "models": affected if len(affected) < len(new["models"]) else "all"})
    _write(DECISIONS, log)
    print(f"{len(affected)} models decided.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
