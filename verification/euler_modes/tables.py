"""Tables of the report, written from the stored comparison by ``scripts/evidence.py``."""

from __future__ import annotations

import json
import statistics
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

FOLDER = Path(__file__).resolve().parent
#: Largest differences for a vanishing Mach number: of a frequency, and of a growth rate over its scale.
FREQUENCY_LIMIT, GROWTH_LIMIT = 1e-3, 2e-2
KINDS = {(False, False): "uniform gas", (True, False): "layered gas", (False, True): "uniform gas, absorbers",
         (True, True): "layered gas, absorbers"}


def stored(name: str = "comparison.json") -> dict[str, Any]:
    """A stored run."""
    return json.loads((FOLDER / name).read_text("utf-8"))


def differences(row: dict[str, Any]) -> tuple[float, float]:
    """Relative difference of the frequency, and that of the growth rate over the larger one with and without the answer."""
    library, euler = complex(*row["library"]), complex(*row["euler"])
    scale = max(abs(euler.real), row.get("damping", 0.0))
    return library.imag / euler.imag - 1.0, (library.real - euler.real) / scale


def modes(name: str = "comparison.json") -> list[dict[str, Any]]:
    """Every mode that has one name at all three Mach numbers, with its differences and their limit for a vanishing one.

    The library leaves out terms of the order of the squared Mach number, so the last two differences are continued
    along ``a + b M^2``.
    """
    return limits(stored(name)["chambers"])


def limits(chambers: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """The same for chambers that :func:`compare.solve` returned."""
    found = []
    for chamber in chambers:
        groups: dict[str, list[dict[str, Any]]] = {}
        for row in chamber["rows"]:
            groups.setdefault(row["mode"], []).append(row)
        for mode, rows in groups.items():
            if len(rows) < 3:
                continue
            pairs, mach = [differences(row) for row in rows], [row["mach"] for row in rows]
            ratio = mach[2] ** 2 / (mach[1] ** 2 - mach[2] ** 2)
            limit = tuple(pairs[2][k] + (pairs[2][k] - pairs[1][k]) * ratio for k in (0, 1))
            found.append({"chamber": chamber["number"], "kind": (chamber["layered"], chamber["absorbers"]), "mode": mode, "mach": mach,
                          "differences": pairs, "limit": limit,
                          "own_error": max(row["error_of_the_reference"] + row["error_of_the_planes"] for row in rows)})
    return found


def _percent(value: float) -> str:
    """Two digits, never less than 0.001 %."""
    return "< 0.001" if abs(value) < 1e-5 else f"{100.0 * value:.2g}"


def _worst(values: Iterable[float]) -> str:
    """Median and largest size in per cent."""
    sizes = [abs(value) for value in values]
    return f"{_percent(statistics.median(sizes))} / {_percent(max(sizes))}"


def _table(head: tuple[str, ...], rows: list[tuple[object, ...]]) -> str:
    return "\n".join([f"| {' | '.join(head)} |", "|---" * len(head) + "|", *(f"| {' | '.join(map(str, row))} |" for row in rows)])


def agreement(name: str = "comparison.json") -> str:
    """Median and largest difference by kind of chamber."""
    found, rows = modes(name), []
    for kind, label in KINDS.items():
        items = [item for item in found if item["kind"] == kind]
        if not items:
            continue
        for part, quantity in ((0, "frequency"), (1, "growth rate")):
            rows.append((label if part == 0 else "", f"{len({item['chamber'] for item in items})} / {len(items)}" if part == 0 else "",
                         quantity, *(_worst(item["differences"][level][part] for item in items) for level in range(3)),
                         _worst(item["limit"][part] for item in items)))
    return _table(("Chambers", "Number / modes", "Quantity", "M of 0.12 to 0.25", "half of it", "a quarter", "continued to M = 0"), rows)


def beyond(name: str = "comparison.json") -> list[dict[str, Any]]:
    """Modes that miss one of the limits for a vanishing Mach number."""
    return [item for item in modes(name) if abs(item["limit"][0]) > FREQUENCY_LIMIT or abs(item["limit"][1]) > GROWTH_LIMIT]


def within() -> str:
    """Share of the modes that meet both limits."""
    return f"{len(modes()) - len(beyond())} of {len(modes())}"


def own_error() -> str:
    """Largest change of a mode between the grid of the comparison and a coarser one."""
    return f"{max(row['error_of_the_reference'] for chamber in stored()['chambers'] for row in chamber['rows']):.0e}".replace("e-0", "e-")


def before() -> str:
    """The same for the library as it was."""
    return agreement("first_run.json")


def counts() -> str:
    """Chambers in which both programs count the same number of modes."""
    found = [chamber["count"] for chamber in stored()["chambers"] if chamber["count"]]
    equal = sum(item["library"] == item["euler"] for item in found)
    return f"{equal} of {len(found)} chambers, {sum(item['euler'] for item in found)} modes"


def echo() -> str:
    """How much the sound that vorticity and entropy make in the nozzle changes the growth rate."""
    rows = []
    for spread, label in ((False, "all propellant burns at the face"), (True, "combustion spread along the chamber")):
        for order, name in ((0, "longitudinal"), (1, "tangential")):
            changes, lost = [], 0
            for chamber in stored()["chambers"]:
                if chamber["absorbers"] or chamber["spread_combustion"] != spread or min(chamber["order"], 1) != order:
                    continue
                for row in chamber["rows"][:3]:
                    if row["with_echo"] is None:
                        lost += 1
                        continue
                    changes.append((row["with_echo"][0] - row["euler"][0]) / row.get("damping", abs(row["euler"][0])))
            if changes:
                rows.append((label, name, len(changes), lost, _worst(changes)))
    return _table(("Combustion", "Modes", "Number", "not followed", "Change of the growth rate over the damping, %, median / largest"), rows)


SECTIONS: dict[str, Callable[[], str]] = {"euler-agreement": agreement, "euler-before": before, "euler-counts": counts,
                                          "euler-echo": echo, "euler-within": within, "euler-own-error": own_error}
