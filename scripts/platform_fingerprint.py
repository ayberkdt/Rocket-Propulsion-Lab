"""Compare what all HTTP routes answer on two platforms or Python versions.

    PYTHONPATH=src python -m scripts.platform_fingerprint write FILE
    PYTHONPATH=src python -m scripts.platform_fingerprint compare FILE FILE [FILE ...]

``write`` sends the example request of every route (``tests/reference_data/route_examples.json``)
twice, checks that both answers have the same bits, and stores them. ``compare`` holds each file
against the first by the classes of ``rocket_propulsion.core.equality``: ``rounding``, or
``tolerance`` for the routes listed below, whose solvers stop at a tolerance. It ends with exit
code 1 when a difference exceeds its class. ``docs/NUMERICAL_POLICY.md`` has the rules.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from pathlib import Path
from typing import Any

from rocket_propulsion.api.routes import ROUTES, dispatch_calculation
from rocket_propulsion.core.equality import differences, same
from rocket_propulsion.core.errors import FeatureUnavailableError

EXAMPLES = Path(__file__).resolve().parents[1] / "tests" / "reference_data" / "route_examples.json"

#: Solver tolerance of the routes whose answers are not closed-form.
TOLERANCES: dict[str, float] = {}
#: Values below this magnitude are residuals and count as zero.
FLOOR = 1e-9
#: What two answers say about the optional packages of an installation. It is no result and is not compared.
INSTALLED = {"/api/v1/chemistry-capabilities": ("/providers/1/", "/providers/2/", "/combustion/finite_rate/"),
             "/api/v1/rocket-performance": ("/cea/",)}


def answers(left_out: list[str] | None = None) -> dict[str, Any]:
    """The answer of every route to its example, through JSON as a client receives it.

    A route whose optional package is not installed goes to the list ``left_out``; without such a list it is an error.
    """
    examples = json.loads(EXAMPLES.read_text("utf-8"))
    found = {}
    for route in sorted(ROUTES):
        try:
            first, second = (json.loads(json.dumps(dispatch_calculation(route, dict(examples[route])))) for _ in range(2))
        except FeatureUnavailableError:
            if left_out is None:
                raise
            left_out.append(route)
            continue
        if not same(first, second, "bitwise"):
            raise SystemExit(f"{route} gives two answers to one request.")
        found[route] = first
    return found


def compare(first: dict[str, Any], second: dict[str, Any]) -> list[str]:
    """One line per route whose answers differ by more than their class allows."""
    lines = []
    for route in sorted(first["answers"].keys() | second["answers"].keys()):
        tolerance = TOLERANCES.get(route)
        found = differences(first["answers"].get(route), second["answers"].get(route),
                            "rounding" if tolerance is None else "tolerance", tolerance=tolerance, floor=FLOOR)
        found = [item for item in found if not item.path.startswith(INSTALLED.get(route, ()))]
        if found:
            worst = max(found, key=lambda item: item.relative)
            lines.append(f"{route}: {len(found)} values, largest at {worst.path}: "
                         f"{worst.first!r} against {worst.second!r} ({worst.relative:.1e})")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("write", "compare"))
    parser.add_argument("files", nargs="+", type=Path)
    arguments = parser.parse_args()
    if arguments.action == "write":
        document = {"python": platform.python_version(), "system": platform.system(), "machine": platform.machine(),
                    "answers": answers()}
        arguments.files[0].write_text(json.dumps(document), encoding="utf-8")
        return
    documents = [json.loads(path.read_text("utf-8")) for path in arguments.files]
    names = [f"Python {d['python']} on {d['system']} {d['machine']}" for d in documents]
    failed = False
    for document, name in zip(documents[1:], names[1:], strict=True):
        lines = compare(documents[0], document)
        failed = failed or bool(lines)
        print(f"{name} against {names[0]}: {'equal in all routes' if not lines else ''}")
        print("".join(f"  {line}\n" for line in lines), end="")
    sys.exit(int(failed))


if __name__ == "__main__":
    main()
