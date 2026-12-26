"""Compare what all HTTP routes answer on two platforms or Python versions.

    PYTHONPATH=src python -m scripts.platform_fingerprint write FILE
    PYTHONPATH=src python -m scripts.platform_fingerprint compare FILE FILE [FILE ...]

``write`` sends the example request of every route (``tests/reference_data/route_examples.json``)
twice, checks that both answers have the same bits, and stores them. A route whose optional package is not
installed is left out. ``compare`` holds each file against the first and ends with exit code 1 when two answers
differ by more than two machines may (``docs/NUMERICAL_POLICY.md``). It also names the routes that come closest to that.
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import sys
import time
from collections.abc import Iterator
from math import inf
from pathlib import Path
from typing import Any

from rocket_propulsion.api.routes import ROUTES, dispatch_calculation
from rocket_propulsion.core.equality import TOLERANCE_FACTOR, Difference, differences, same
from rocket_propulsion.core.errors import FeatureUnavailableError

EXAMPLES = Path(__file__).resolve().parents[1] / "tests" / "reference_data" / "route_examples.json"

#: Accuracy that two machines share, relative to the largest number of a column, for a route or for one number of its answer. Ten
#: times as much counts as equal. The first group integrates a reacting flow or marches a boundary layer, or looks for the largest flux of a flashing liquid,
#: the throat of a nozzle with equilibrium or the best channels of a cooled wall; its numbers are the largest differences of seven imitated machines
#: (``scripts/other_machine``), rounded up. The second group calls Cantera, CoolProp, NumPy or SciPy, whose compiled code the imitation
#: does not reach; its numbers are what their solvers keep. The pressure that belongs to the density of liquid water is known least:
#: ``water_equilibrium`` accepts 2e-4 Pa, which is 2e-9 at the 1 bar of the examples.
FORMULA = 1e-12
SHARED = {"/api/v1/combustion-losses": 1e-7, "/api/v1/injection/flashing": 1e-6, "/api/v1/combustion-products": 1e-10,
          "/api/v1/combustion-stability": 1e-10, "/api/v1/nozzle-chemistry": 1e-10, "/api/v1/rocket-performance": 1e-10,
          "/api/v1/nozzle-layer": 1e-6, "/api/v1/cooling-channels": 1e-10,
          "/api/v1/combustion/finite-rate": 1e-8, "/api/v1/water-equilibrium": 1e-10, "/api/v1/water-pressure-enthalpy": 1e-10,
          "/api/v1/water-pressure-entropy": 1e-10, "/api/v1/water-volume-energy": 1e-10, "/api/v1/kit-water-replay": 1e-10,
          "/api/v1/kit-water-transient": 1e-10, "/api/v1/variable-wall-layer": 1e-10, "/api/v1/verification/cavity": 1e-10,
          "/api/v1/water-pressure-enthalpy/single_phase/pressure_pa": 2e-9,
          "/api/v1/water-pressure-entropy/single_phase/pressure_pa": 2e-9}
#: Numbers that are the difference of two larger ones or the slope of a steady state. They have the absolute accuracy of what they
#: were calculated from, and are compared by it.
LEFT_OVER, SMALL = re.compile(r"residual|closure|error|stationarity|gibbs_difference|evidence/.*_change|/derivative/"), 1e-6
#: Digests that also cover calculated numbers.
DIGEST = re.compile(r"(?<!input)_hash$")
#: What two answers say about the optional packages of an installation. It is no result and is not compared.
INSTALLED = {"/api/v1/chemistry-capabilities": ("/providers/1/", "/providers/2/", "/combustion/finite_rate/"),
             "/api/v1/integrations/sidera/capabilities": ("/",), "/api/v1/rocket-performance": ("/cea/",)}
#: Seconds to wait for a route that looks at the installation in the background.
PATIENCE = 60.0


def ask(route: str, request: dict[str, Any]) -> Any:
    """The answer of a route, through JSON as a client receives it. A route that is still looking is asked again."""
    end = time.monotonic() + PATIENCE
    while True:
        answer = json.loads(json.dumps(dispatch_calculation(route, dict(request))))
        if not isinstance(answer, dict) or answer.get("probe_complete", True) or time.monotonic() > end:
            return answer
        time.sleep(0.05)


def answers(left_out: list[str] | None = None) -> dict[str, Any]:
    """The answer of every route to its example.

    A route whose optional package is not installed goes to the list ``left_out``; without such a list it is an error.
    """
    examples = json.loads(EXAMPLES.read_text("utf-8"))
    found = {}
    for route in sorted(ROUTES):
        try:
            first, second = (ask(route, examples[route]) for _ in range(2))
        except FeatureUnavailableError:
            if left_out is None:
                raise
            left_out.append(route)
            continue
        if not same(first, second, "bitwise"):
            raise SystemExit(f"{route} gives two answers to one request.")
        found[route] = first
    return found


def compared(route: str, first: Any, second: Any) -> Iterator[tuple[Difference, float]]:
    """Every difference between two answers of a route, and its size as a multiple of what counts as equal."""
    for item in differences(first, second, "physical", tolerance=1e-15, columns=True):
        if DIGEST.search(item.path) or item.path.startswith(INSTALLED.get(route, ())):
            continue
        place = route + item.path
        shared = max((accuracy for start, accuracy in SHARED.items() if place.startswith(start)), default=FORMULA)
        size = item.relative / (TOLERANCE_FACTOR * shared)
        if item.relative < inf and LEFT_OVER.search(item.path):
            size = min(size, abs(item.first - item.second) / SMALL)  # type: ignore[operator]
        yield item, size


def unequal(route: str, first: Any, second: Any, *, accepted: float = 0.0) -> list[Difference]:
    """Where two answers of a route differ by more than two machines may, and by more than ``accepted`` of the number itself."""
    return [item for item, size in compared(route, first, second) if size > 1.0 and not (
        item.relative < inf and abs(item.first - item.second)  # type: ignore[operator]
        <= accepted * max(abs(item.first), abs(item.second)))]  # type: ignore[arg-type]


def compare(first: dict[str, Any], second: dict[str, Any]) -> list[str]:
    """One line per route whose answers differ by more than two machines may."""
    lines = []
    for route in sorted(first["answers"].keys() & second["answers"].keys()):
        if found := unequal(route, first["answers"][route], second["answers"][route]):
            worst = max(found, key=lambda item: item.relative)
            lines.append(f"{route}: {len(found)} values, largest at {worst.path}: "
                         f"{worst.first!r} against {worst.second!r} ({worst.relative:.1e})")
    return lines


def closest(first: dict[str, Any], second: dict[str, Any], count: int = 5) -> list[str]:
    """The routes whose largest difference comes closest to what counts as equal, or goes beyond it."""
    found = []
    for route in first["answers"].keys() & second["answers"].keys():
        sizes = ((size, route + item.path) for item, size in compared(route, first["answers"][route], second["answers"][route]))
        found.append(max(sizes, default=(0.0, route)))
    return [f"{size:.1%} of the limit at {place}" for size, place in sorted(found, reverse=True)[:count]]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("write", "compare"))
    parser.add_argument("files", nargs="+", type=Path)
    arguments = parser.parse_args()
    if arguments.action == "write":
        left_out: list[str] = []
        document = {"python": platform.python_version(), "system": platform.system(), "machine": platform.machine(),
                    "answers": answers(left_out), "left_out": left_out}
        arguments.files[0].parent.mkdir(parents=True, exist_ok=True)
        arguments.files[0].write_text(json.dumps(document), encoding="utf-8")
        return
    if len(arguments.files) < 2:
        parser.error("A comparison needs the answers of two platforms.")
    documents = [json.loads(path.read_text("utf-8")) for path in arguments.files]
    names = [f"Python {d['python']} on {d['system']} {d['machine']}" for d in documents]
    for document, name in zip(documents, names, strict=True):
        if document["left_out"]:
            print(f"{name}: a package is missing for {', '.join(document['left_out'])}")
    failed = False
    for document, name in zip(documents[1:], names[1:], strict=True):
        lines = compare(documents[0], document)
        failed = failed or bool(lines)
        both = len(documents[0]["answers"].keys() & document["answers"].keys())
        print(f"{name} against {names[0]}: {len(lines) or 'none'} of {both} routes differ")
        print("".join(f"  {line}\n" for line in (*lines, *closest(documents[0], document))), end="")
    sys.exit(int(failed))


if __name__ == "__main__":
    main()
