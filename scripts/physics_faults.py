"""Put small faults into the code for sound and for cooling, and see whether the tests notice.

    PYTHONPATH=src python -m scripts.physics_faults draw 60 --group acoustics --seed 1   # choose faults and store them
    PYTHONPATH=src python -m scripts.physics_faults run [--group acoustics] [--open]     # try them, all or the open ones
    PYTHONPATH=src python -m scripts.physics_faults formulas [--write]                   # every fault of the correlations
    PYTHONPATH=src python -m scripts.physics_faults changed COMMIT [--count 20] [--write] # faults in what changed since a commit
    PYTHONPATH=src python -m scripts.physics_faults changed COMMIT --again               # those that nothing noticed, with new tests

A fault exchanges one operator or one pair of functions, drops one sign, or changes one constant by 2 %. The places
are drawn at random from all calculations of a module, not chosen, so the share of faults that are found says
something about the tests. A fault that no test finds is either a gap, which gets a test, or it changes nothing
that matters, a first guess for example; then its reason stands in ``verification/physics_faults.json``.

The correlations of ``heat_transfer/convection.py`` are functions without a state, so all faults of this module can be
tried in one process within minutes.

``changed`` takes every module of the package. It names the faults that no test noticed, for a person to look at: some change only a
first guess or the number of steps. With ``--write`` the result of a draw goes to ``verification/changed_faults.json``, where a reason can
be added; this is meant for a release.
"""

from __future__ import annotations

import argparse
import ast
import importlib
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from rocket_propulsion.api.routes import ROUTES
from rocket_propulsion.core import model_registry
from scripts.model_revisions import home_of, imported_files

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "rocket_propulsion"
STORED = ROOT / "verification" / "physics_faults.json"
CHANGED = ROOT / "verification" / "changed_faults.json"
#: Modules of each group with the tests that ought to find a fault in them, the fast ones first.
GROUPS: dict[str, dict[str, tuple[str, ...]]] = {
    "acoustics": {
        "acoustics/absorbers.py": ("test_absorbers", "test_acoustic_parts", "test_chamber_modes", "test_layered_gas"),
        "acoustics/nozzle_admittance.py": ("test_nozzle_admittance", "test_acoustic_parts", "test_chamber_modes"),
        "acoustics/gas_profile.py": ("test_gas_profile", "test_layered_gas", "test_chamber_modes", "test_vaporization_response"),
        "acoustics/combustion_response.py": ("test_combustion_response", "test_chamber_modes", "test_layered_gas"),
        "acoustics/vaporization_response.py": ("test_vaporization_response",),
        "acoustics/transfer_function.py": ("test_transfer_function",),
        "acoustics/limit_cycle.py": ("test_limit_cycle",),
        "acoustics/chamber_modes.py": ("test_acoustic_parts", "test_element_dynamics", "test_chamber_modes", "test_layered_gas", "test_metamorphic",
                                       "test_manufactured_solutions", "test_euler_modes", "test_api_acoustics"),
    },
    "cooling": {
        "heat_transfer/regen_chamber.py": ("test_cooling_parts", "test_regen_chamber", "test_regen_solver_contract", "test_regen_channel_geometry", "test_regen_conjugate",
                                           "test_manufactured_solutions", "test_bartz_contract"),
        "heat_transfer/channel_wall.py": ("test_channel_wall_2d", "test_manufactured_solutions"),
        "heat_transfer/convection.py": ("test_convection_formulas", "test_heat_convection", "test_burnout", "test_cooling_parts"),
        "heat_transfer/transpiration.py": ("test_transpiration", "test_cooling_parts", "test_metamorphic"),
    },
}
FORMULAS = "heat_transfer/convection.py"
#: The second transcription of the formulas, and the tests that existed before.
FORMULA_TESTS = ("test_convection_formulas", "test_heat_convection", "test_burnout", "test_cooling_parts")
#: Faults of the correlations that change nothing that matters, by the changed line.
FORMULA_REASONS = {
    "inverse_root = 6.12": "Only the first guess of an iteration.",
    "value = (+2.0 * log10(outer)) ** -2": "The square of a number and of its opposite are equal.",
    "while b - a > 1.0e-6 / model.t_crit_k:": "Only a search with a few more steps.",
}
OPERATORS = {ast.Add: ("+", "-"), ast.Sub: ("-", "+"), ast.Mult: ("*", "/"), ast.Div: ("/", "*")}
PAIRS = {"min": "max", "max": "min", "sin": "cos", "cos": "sin", "sinh": "cosh", "cosh": "sinh"}
TIME_LIMIT = 300.0
MEMORY_LIMIT = 3_000_000_000  # bytes, because a fault can also let a list grow without end


def _limit_memory() -> None:
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT))


# Choosing.

def _calculations(tree: ast.Module) -> Iterator[ast.expr]:
    """Expressions inside functions, without checks of the input, messages, defaults and indices."""
    def inside(node: ast.AST) -> Iterator[ast.expr]:
        if isinstance(node, ast.Raise | ast.JoinedStr | ast.Subscript | ast.arguments | ast.Assert):
            return
        if isinstance(node, ast.If) and all(isinstance(step, ast.Raise) for step in node.body):
            return
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("range", "DomainError", "InputError", "WarningMessage"):
            return
        if isinstance(node, ast.BinOp) and isinstance(node.left, ast.List | ast.ListComp | ast.Tuple):  # a list of a certain length
            return
        if isinstance(node, ast.BinOp | ast.UnaryOp | ast.Constant | ast.Call):
            yield node
        for child in ast.iter_child_nodes(node):
            yield from inside(child)

    for function in ast.walk(tree):
        if isinstance(function, ast.FunctionDef) and function.name != "__post_init__":
            for step in function.body:
                yield from inside(step)


def _fault(node: ast.expr, lines: list[str]) -> tuple[int, int, int, str, str] | None:
    """Line, first and last column, new text and description of the fault at an expression on one line."""
    if node.end_lineno != node.lineno or node.end_col_offset is None:
        return None
    line = node.lineno - 1
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        if node.left.end_lineno != node.lineno or node.right.lineno != node.lineno or node.left.end_col_offset is None:
            return None
        old, new = OPERATORS[type(node.op)]
        gap = lines[line][node.left.end_col_offset:node.right.col_offset]
        place = node.left.end_col_offset + gap.index(old)
        return line, place, place + 1, new, f"{old} becomes {new}"
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return line, node.col_offset, node.col_offset + 1, "+", "a sign is lost"
    if isinstance(node, ast.Constant) and type(node.value) in (int, float) and node.value and abs(node.value) > 1e-4:
        return line, node.col_offset, node.end_col_offset, f"{1.02 * node.value:.6g}", f"{node.value} becomes 2 % more"
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in PAIRS:
        new = PAIRS[node.func.id]
        return line, node.func.col_offset, node.func.col_offset + len(node.func.id), new, f"{node.func.id} becomes {new}"
    return None


def _places(text: str) -> list[tuple[int, int, int, str, str]]:
    """Every fault of a module, without two at one place."""
    lines, found = text.splitlines(), {}
    for node in _calculations(ast.parse(text)):
        fault = _fault(node, lines)
        if fault is not None:
            found.setdefault(fault[:3], fault)
    return list(found.values())


def draw(group: str, count: int, seed: int) -> list[dict[str, Any]]:
    """Faults at random places of a group, in proportion to the number of calculations in its modules."""
    places = []
    for name in GROUPS[group]:
        text = (PACKAGE / name).read_text("utf-8")
        places += [(name, text.splitlines(), *fault) for fault in _places(text)]
    return _written_out(random.Random(f"{group} {seed}").sample(places, count))


def changed_lines(commit: str) -> dict[str, set[int]]:
    """For every module the lines, counted from zero, that are not as they were at a commit. A module that only moved has none."""
    done = subprocess.run(["git", "diff", "--unified=0", "--find-renames", "--no-ext-diff", commit, "--", "src/rocket_propulsion"], cwd=ROOT,
                          capture_output=True, text=True, check=True, encoding="utf-8")
    found: dict[str, set[int]] = {}
    lines: set[int] = set()
    for line in done.stdout.splitlines():
        if place := re.fullmatch(r"\+\+\+ b/src/rocket_propulsion/(\S+\.py)", line):
            lines = found.setdefault(place.group(1), set())
        elif line.startswith("diff --git"):
            lines = set()
        elif hunk := re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", line):
            first = int(hunk.group(1)) - 1
            lines.update(range(first, first + int(hunk.group(2) or 1)))
    return found


def _names(text: str, word: str) -> bool:
    """Whether a test names a function or a route. Tests with a helper of their own leave the first part of a route out."""
    return bool(re.search(rf"{re.escape(word)}\b", text)) or word.startswith("/api/v1/") and f'"{word.removeprefix("/api/v1/")}"' in text


def name_tests(faults: list[dict[str, Any]]) -> None:
    """Give every fault at most eight test files that ought to find it.

    They are the ones listed in ``GROUPS``, those that the registry names for the models of the module, those that use one of its routes
    and those that import something from it. A module without any has the tests of the modules that import it. Files that name most of
    the function with the fault, what stands around it and its route come first, then the listed ones, then those with words of the
    module in their name, then those with the fewest other imports.
    """
    texts = {path.stem: path.read_text("utf-8") for path in sorted((ROOT / "tests").glob("test_*.py"))}
    imports = {name: {home_of(node.module or "", item.name) for node in ast.walk(ast.parse(text))
                      if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("rocket_propulsion") for item in node.names}
               for name, text in texts.items()}
    found: dict[str, set[str]] = {}
    routes: dict[str, list[str]] = {}
    files = {f"{name}.py" for name in texts}  # evidence may also be a file of data
    for name in model_registry.model_ids():
        described = model_registry.model(name)
        for symbol in described.implementation:
            found.setdefault(home_of(*symbol.rsplit(".", 1)), set()).update(
                Path(item["artifact"]).stem for item in described.evidence if str(item["artifact"]).removeprefix("tests/") in files)
    for path, function in ROUTES.items():
        routes.setdefault(function.__name__, []).append(path)
        found.setdefault(home_of(function.__module__, function.__name__), set()).update(name for name, text in texts.items() if _names(text, path))
    for name, modules in imports.items():
        for module in modules:
            found.setdefault(module, set()).add(name)
    users: dict[str, list[str]] = {}
    for file in sorted(PACKAGE.rglob("*.py")):
        user = file.relative_to(PACKAGE).as_posix()
        for module in imported_files(user):
            users.setdefault(module, []).append(user)
    while more := {module: tests for module, places in users.items() if not found.get(module) and (tests := set().union(*(found.get(user, set()) for user in places)))}:
        found.update(more)
    listed = {name: tests for group in GROUPS.values() for name, tests in group.items()}
    for fault in faults:
        lines = (PACKAGE / fault["file"]).read_text("utf-8").splitlines()
        place = "\n".join(lines).index(fault["before"]) + len(fault["before"])
        around = _around(lines, "\n".join(lines)[:place].count("\n"))
        names, first = [*around, *(path for name in around for path in routes.get(name, ()))], listed.get(fault["file"], ())
        words = set(Path(fault["file"]).stem.split("_"))
        fault["tests"] = tuple(sorted({*first, *found.get(fault["file"], ())}, key=lambda name: (
            -sum(_names(texts[name], word) for word in names),
            first.index(name) if name in first else len(first), -len(words & set(name.split("_"))), len(imports[name]), name)))[:8]
        if fault["file"].startswith("api/"):  # this one holds the defaults of all routes against those of the library
            fault["tests"] = tuple(dict.fromkeys([*fault["tests"][:7], "test_route_examples"]))


def changed_places(commit: str) -> list[tuple[Any, ...]]:
    """Every fault in the calculations that changed since a commit."""
    places = []
    for name, lines in sorted(changed_lines(commit).items()):
        text = (PACKAGE / name).read_text("utf-8")
        places += [(name, text.splitlines(), *fault) for fault in _places(text) if fault[0] in lines]
    return places


def _written_out(chosen: list[tuple[Any, ...]]) -> list[dict[str, Any]]:
    """Faults with enough of the text around them to find the place again."""
    faults = []
    for name, lines, line, start, end, new, says in sorted(chosen, key=lambda item: (item[0], item[2], item[3])):
        first, text = line, "\n".join(lines)
        while text.count("\n".join(lines[first:line + 1])) != 1:  # enough lines to find the place again
            first -= 1
        changed = lines[line][:start] + new + lines[line][end:]
        faults.append({"file": name, "function": _around(lines, line)[-1], "fault": says, "before": "\n".join(lines[first:line + 1]),
                       "after": "\n".join([*lines[first:line], changed])})
    return faults


def _around(lines: list[str], line: int) -> list[str]:
    """Names of the classes and functions around a line, the outermost first."""
    found = [node for node in ast.walk(ast.parse("\n".join(lines))) if isinstance(node, ast.ClassDef | ast.FunctionDef)
             and node.lineno <= line + 1 <= (node.end_lineno or 0)]
    return [node.name for node in sorted(found, key=lambda node: node.lineno)]


# Trying.

def _notices(test: str, folder: Path) -> tuple[str, str] | None:
    """The first test of a file that fails with the package in a folder, and how; nothing if all pass."""
    command = [sys.executable, "-B", "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "-o", f"pythonpath={folder} {ROOT}",
               "--tb=no", str(ROOT / "tests" / f"{test}.py")]
    try:
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False, timeout=TIME_LIMIT,
                              preexec_fn=None if os.name == "nt" else _limit_memory,
                              env={**os.environ, "PYTHONPATH": str(folder), "PYTHONDONTWRITEBYTECODE": "1"})
    except subprocess.TimeoutExpired:
        return test, "no end"
    if done.returncode in (0, 5):  # 5: no test was selected
        return None
    found = re.search(r"^(?:SUB)?FAILED.*?::(\S+)", done.stdout, re.MULTILINE)
    return f"{test}::{found.group(1)}" if found else test, "failure" if found else "error"


def attempt(fault: dict[str, Any], tests: tuple[str, ...], folder: Path, by_text: dict[tuple[str, str], bool]) -> tuple[str, str]:
    """The first test that finds the fault, or the word ``none``; and how it shows.

    A test that a mere comment makes fail watches the text of the source and not its numbers. It does not count, and ``by_text`` keeps
    this answer for the next fault.
    """
    path = folder / "rocket_propulsion" / fault["file"]
    original = path.read_text("utf-8")
    if original.count(fault["before"]) != 1:
        raise SystemExit(f"{fault['file']} has changed; draw this fault again: {fault['before']}")
    try:
        for test in tests:
            path.write_text(original.replace(fault["before"], fault["after"]), encoding="utf-8")
            if answer := _notices(test, folder):
                if (fault["file"], test) not in by_text:
                    path.write_text(original + "# A comment.\n", encoding="utf-8")
                    by_text[fault["file"], test] = _notices(test, folder) is not None
                if not by_text[fault["file"], test]:
                    return answer
        return "none", ""
    finally:
        path.write_text(original, encoding="utf-8")


def run(faults: list[dict[str, Any]]) -> None:
    """Try faults one after the other and write what found them into their entries."""
    by_text: dict[tuple[str, str], bool] = {}
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        shutil.copytree(PACKAGE, folder / "rocket_propulsion", ignore=shutil.ignore_patterns("__pycache__"))
        for index, fault in enumerate(faults, start=1):
            started = time.monotonic()
            tests = fault["tests"] if "tests" in fault else GROUPS[fault["group"]][fault["file"]]
            fault["found_by"], fault["shows_as"] = attempt(fault, tests, folder, by_text)
            print(f"{index}/{len(faults)} {fault['file']} {fault['function']}: {fault['fault']}: {fault['found_by']} "
                  f"({time.monotonic() - started:.0f} s)", flush=True)


class _NoEnd(BaseException):
    """A test did not come back."""


def formulas() -> dict[str, Any]:
    """Every fault of the correlations: the changed source replaces the functions of the loaded module."""
    sys.path.insert(0, str(ROOT / "tests"))
    module = importlib.import_module("rocket_propulsion.heat_transfer.convection")
    tests = [importlib.import_module(name) for name in FORMULA_TESTS]
    text = (PACKAGE / FORMULAS).read_text("utf-8")
    lines = text.splitlines()

    def noticed(source: str, chosen: list[Any]) -> bool:
        def stop(*_: Any) -> None:
            raise _NoEnd

        signal.signal(signal.SIGALRM, stop)
        signal.alarm(60)
        try:
            exec(compile(source, str(PACKAGE / FORMULAS), "exec"), module.__dict__)  # noqa: S102
            for test in chosen:
                result = unittest.TestResult()
                result.failfast = True
                unittest.defaultTestLoader.loadTestsFromModule(test).run(result)
                if not result.wasSuccessful():
                    return True
            return False
        except (_NoEnd, Exception):  # noqa: BLE001 - a wrong calculation may end in anything
            return True
        finally:
            signal.alarm(0)

    if noticed(text, tests):
        raise SystemExit("The tests fail without a fault.")
    found, others, reasons = 0, 0, []
    places = sorted(_places(text))
    for line, start, end, new, says in places:
        changed = lines[line][:start] + new + lines[line][end:]
        source = "\n".join([*lines[:line], changed, *lines[line + 1:]]) + "\n"
        if noticed(source, tests[1:]):
            found, others = found + 1, others + 1
        elif noticed(source, tests[:1]):
            found += 1
        else:
            reasons.append({"function": _around(lines, line)[-1], "fault": says, "after": changed.strip(),
                            "reason": FORMULA_REASONS.get(changed.strip())})
            print(f"{FORMULAS} line {line + 1}, {says}: {reasons[-1]['reason'] or 'NOT NOTICED'}", flush=True)
    noticed(text, tests)
    return {"file": FORMULAS, "faults": len(places), "found": found, "found_without_the_formulas": others, "not_found": reasons}


def changed(commit: str, count: int, seed: int, write: bool) -> int:
    """Try faults at random places in what changed since a commit and name the ones that nothing noticed."""
    places = changed_places(commit)
    faults = _written_out(random.Random(seed).sample(places, min(count, len(places))))
    name_tests(faults)
    run(faults)
    unseen = [item for item in faults if item["found_by"] == "none"]
    print(f"The tests noticed {len(faults) - len(unseen)} of {len(faults)} faults in calculations that changed since {commit}.")
    for item in unseen:
        print(f"  not noticed by {', '.join(item['tests']) or 'any test'}: {item['file']} {item['function']}, {item['fault']}: "
              f"{item['after'].splitlines()[-1].strip()}")
    if write:
        document = json.loads(CHANGED.read_text("utf-8")) if CHANGED.exists() else {}
        kept = [item for item in document.get("faults", ()) if item["seed"] != seed] if document.get("since") == commit else []
        _write(CHANGED, {"schema": 1, "since": commit, "places": len(places), "modules": len({place[0] for place in places}),
                         "faults": kept + [{"seed": seed, **{key: value for key, value in item.items() if key != "tests"}} for item in faults]})
    return 0


def again() -> int:
    """Try the stored faults of ``changed`` that nothing noticed and that have no reason. Whatever finds one now was written for it."""
    document = json.loads(CHANGED.read_text("utf-8"))
    left = [item for item in document["faults"] if item["found_by"] == "none" and not item.get("reason")]
    name_tests(left)
    run(left)
    for item in left:
        del item["tests"]
        if item["found_by"] != "none":
            item["new_test"] = True
    _write(CHANGED, document)
    still = sum(item["found_by"] == "none" for item in left)
    print(f"{still} faults are without a test or a reason.")
    return int(still > 0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    actions = parser.add_subparsers(dest="action", required=True)
    choose = actions.add_parser("draw")
    choose.add_argument("count", type=int)
    choose.add_argument("--seed", type=int, default=1)
    choose.add_argument("--group", choices=GROUPS, required=True)
    attempts = actions.add_parser("run")
    attempts.add_argument("--group", choices=GROUPS)
    attempts.add_argument("--seed", type=int)
    attempts.add_argument("--open", action="store_true", help="only faults that nothing has found and that have no reason")
    actions.add_parser("formulas").add_argument("--write", action="store_true")
    recent = actions.add_parser("changed")
    recent.add_argument("commit")
    recent.add_argument("--count", type=int, default=20)
    recent.add_argument("--seed", type=int, default=1)
    recent.add_argument("--write", action="store_true", help="store the result of this draw")
    recent.add_argument("--again", action="store_true", help="only the stored faults that nothing noticed and that have no reason")
    arguments = parser.parse_args()
    if arguments.action == "changed":
        return again() if arguments.again else changed(arguments.commit, arguments.count, arguments.seed, arguments.write)
    document = json.loads(STORED.read_text("utf-8")) if STORED.exists() else {"schema": 1, "faults": []}
    if arguments.action == "formulas":
        answer = formulas()
        print(f"{answer['found']} of {answer['faults']} faults found")
        if arguments.write:
            document["formulas"] = answer
        return _store(document) if arguments.write else int(any(item["reason"] is None for item in answer["not_found"]))
    if arguments.action == "draw":
        document["faults"] = [item for item in document["faults"] if (item["group"], item["seed"]) != (arguments.group, arguments.seed)]
        document["faults"] += [{"group": arguments.group, "seed": arguments.seed, **item} for item in draw(arguments.group, arguments.count, arguments.seed)]
    else:
        chosen = [item for item in document["faults"] if arguments.group in (None, item["group"]) and arguments.seed in (None, item["seed"])
                  and not (arguments.open and (item.get("reason") or item.get("found_by", "none") != "none"))]
        run(chosen)
    return _store(document)


def _write(path: Path, document: dict[str, Any]) -> None:
    path.write_text(json.dumps(document, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _store(document: dict[str, Any]) -> int:
    _write(STORED, document)
    unnoticed = [item for item in document["faults"] if item.get("found_by", "none") == "none" and not item.get("reason")]
    unnoticed += [item for item in document.get("formulas", {}).get("not_found", ()) if not item["reason"]]
    print(f"{len(document['faults'])} faults stored, {len(unnoticed)} without a test or a reason.")
    return int(bool(unnoticed))


if __name__ == "__main__":
    sys.exit(main())
