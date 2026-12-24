"""Tables of the reports, written from the stored results by ``scripts/evidence.py``."""

from __future__ import annotations

import json
import statistics
from collections.abc import Callable
from itertools import pairwise
from typing import Any

from . import protocol

OUTCOMES = {"consistent": "consistent", "model_error": "model error", "not_decidable": "not decidable",
            "fitted": "fitted"}


def result(case: str) -> dict[str, Any]:
    """Stored result of a case."""
    return json.loads((protocol.FOLDER / case / "result.json").read_text("utf-8"))


def table(head: tuple[str, ...], rows: list[tuple[object, ...]]) -> str:
    """Markdown table; an empty cell becomes a dash."""
    return "\n".join([f"| {' | '.join(head)} |", "|---" * len(head) + "|",
                      *(f"| {' | '.join(str(cell) or '–' for cell in row)} |" for row in rows)])


def percent(value: float, signed: bool = True) -> str:
    """Per cent with one digit below ten and none above."""
    shown = f"{100.0 * value:+.1f}" if abs(value) < 0.0995 else f"{100.0 * value:+.0f}"
    return shown if signed else shown.lstrip("+")


def spread(values: list[float]) -> str:
    """Median with the smallest and the largest value."""
    return f"{percent(statistics.median(values))} ({percent(min(values))} … {percent(max(values))})"


def outcomes(rows: list[dict[str, Any]]) -> str:
    """Counts of the outcomes, for example ``3 consistent, 12 model error``."""
    found = [row["outcome"] for row in rows]
    return ", ".join(f"{found.count(name)} {label}" for name, label in OUTCOMES.items() if name in found)


def overview() -> str:
    """Every case with its quantities, models, differences and outcomes."""
    rows: list[tuple[object, ...]] = []
    for case in protocol.cases():
        text, stored = protocol.declaration(case), result(case)
        errors = {item["name"]: item["measurement_uncertainty"]["status"] for item in text["quantities"]}
        for item in stored["summary"]:
            members = [row for row in stored["rows"] if row["quantity"] == item["quantity"]
                       and row["condition"].get("model", "") == item.get("model", "")
                       and row["condition"].get("group", "") == item.get("group", "")
                       and row.get("split", "all") == item["split"]]
            label = ", ".join(str(item[name]).replace("_", " ") for name in ("quantity", "model", "group") if name in item)
            rows.append((f"[{case}](../validation/{case}/REPORT.md)", label + ("" if item["split"] == "all" else f", {item['split']}"),
                         item["points"], spread([row["relative_difference"] for row in members]),
                         {"stated": "yes", "not_stated": "no"}[errors[item["quantity"]]], outcomes(members)))
    return table(("Case", "Quantity, model, group", "Points", "Computed against measured, %, median (range)",
                  "Error of the measurement stated", "Outcome"), rows)


# JPL nozzle.

def _heat(group: str | None = None) -> dict[str, list[dict[str, Any]]]:
    rows = [row for row in result("jpl_nozzle")["rows"] if row["quantity"] == "heat_transfer_coefficient"
            and (group is None or row["condition"]["group"] == group)]
    return {model: [row for row in rows if row["condition"]["model"] == model] for model in ("bartz", "pipe_flow")}


def jpl_by_plug() -> str:
    """Difference of the film coefficient at each plug over the turbulent tests."""
    nozzle = json.loads((protocol.FOLDER / "jpl_nozzle" / "data" / "nozzle.json").read_text("utf-8"))
    found = _heat("turbulent")
    rows = []
    for plug, z, ratio, *_ in nozzle["plugs"]:
        both = {model: [row for row in items if row["condition"]["plug"] == plug] for model, items in found.items()}
        if both["bartz"]:
            rows.append((plug, f"{z:.3f}", f"{ratio:.2f}", len(both["bartz"]),
                         *(spread([row["relative_difference"] for row in items]) for items in both.values()),
                         outcomes(both["bartz"])))
    return table(("Plug", "z/L", "A/A*", "Tests", "Bartz, %", "Pipe flow, %", "Outcome for Bartz"), rows)


def jpl_by_reynolds() -> str:
    """Difference near the throat over the throat Reynolds number, all tests."""
    limits = protocol.declaration("jpl_nozzle")["report"]["by_throat_reynolds"]
    rows = []
    for low, high in pairwise(limits):
        members = {model: [row for row in items if 0.512 <= row["condition"]["z_over_length"] <= 0.693
                           and low <= row["condition"]["throat_reynolds"] < high] for model, items in _heat().items()}
        tests = {row["condition"]["test"] for row in members["bartz"]}
        name = f"{low:.1e} to {high:.1e}" if low else f"below {high:.1e}"
        rows.append((name.replace("e+0", "e"), len(tests), len(members["bartz"]),
                     *(spread([row["relative_difference"] for row in items]) for items in members.values())))
    return table(("Throat Reynolds number", "Tests", "Points", "Bartz, %", "Pipe flow, %"), rows)


def jpl_heat_load() -> str:
    """Difference of the integrated heat load."""
    rows = []
    for group, label in (("turbulent", "turbulent"), ("laminarising", "laminarising")):
        for model, name in (("bartz", "Bartz"), ("pipe_flow", "pipe flow")):
            found = [row for row in result("jpl_nozzle")["rows"] if row["quantity"] == "heat_load"
                     and row["condition"]["group"] == group and row["condition"]["model"] == model]
            rows.append((label, name, len(found), spread([row["relative_difference"] for row in found]), outcomes(found)))
    return table(("Tests", "Formula", "Number", "Heat load against measured, %", "Outcome"), rows)


def jpl_wall_pressure() -> str:
    """Wall pressure at every tap in front of the separation for one stagnation temperature."""
    rows = [row for row in result("jpl_nozzle")["rows"] if row["quantity"] == "wall_pressure"
            and row["condition"]["group"] == "1500 R"]
    taps: dict[int, dict[str, Any]] = {}
    for row in rows:
        taps.setdefault(row["condition"]["tap"], {})[row["condition"]["model"]] = row
    lines = []
    for tap, found in sorted(taps.items()):
        first = found["one_dimensional"]
        lines.append((tap, f"{first['condition']['z_over_length']:.3f}", first["condition"]["tests"], f"{first['measured']:.4f}",
                      f"{first['condition']['spread']:.4f}",
                      *(f"{found[model]['computed']:.4f} ({percent(found[model]['relative_difference'])} %)" if model in found else ""
                        for model in ("one_dimensional", "contour_flow", "throat_expansion"))))
    return table(("Tap", "z/L", "Tests", "Measured p/p₀", "Spread of the tests", "One-dimensional", "Marched flow",
                  "Throat expansion"), lines)


def jpl_wall_pressure_summary() -> str:
    """Largest differences behind the throat for the three temperatures."""
    rows = []
    for group in ("1030 R", "1500 R", "2000 R"):
        found = [row for row in result("jpl_nozzle")["rows"] if row["quantity"] == "wall_pressure"
                 and row["condition"]["group"] == group]
        behind = {row["condition"]["tap"] for row in found if row["condition"]["model"] == "contour_flow"}
        for model, name in (("contour_flow", "marched flow"), ("one_dimensional", "one-dimensional")):
            values = [row["relative_difference"] for row in found if row["condition"]["model"] == model
                      and row["condition"]["tap"] in behind]
            root = (sum(value * value for value in values) / len(values)) ** 0.5
            rows.append((group, name, len(values), spread(values), percent(root, signed=False)))
    return table(("Stagnation temperature", "Model", "Taps behind the throat", "Difference, %", "Root mean square, %"), rows)


SECTIONS: dict[str, Callable[[], str]] = {
    "validation-overview": overview, "jpl-by-plug": jpl_by_plug, "jpl-by-reynolds": jpl_by_reynolds,
    "jpl-heat-load": jpl_heat_load, "jpl-wall-pressure": jpl_wall_pressure,
    "jpl-wall-pressure-summary": jpl_wall_pressure_summary,
}
