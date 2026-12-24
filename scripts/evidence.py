"""Write the numbers in README.md and the guides from the stored evidence, or check that they agree.

    PYTHONPATH=src python -m scripts.evidence          # write the marked sections
    PYTHONPATH=src python -m scripts.evidence --check  # name every section that is out of date; exit code 1

A generated section stands between two comments that a Markdown viewer does not show::

    <!-- evidence:NAME -->
    generated text
    <!-- /evidence -->

The same comments inside a line hold a single number. The sources are the JSON files in
``verification/``, the routes and the forms of the workbench. Tables and numbers are generated,
sentences around them are not. ``tests/test_evidence.py`` runs the check and recomputes the
stored numbers with the code.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rocket_propulsion.api.routes import ROUTES
from rocket_propulsion.core import model_registry
from validation import tables as validation

from . import firing_comparison as firing

ROOT = Path(__file__).resolve().parents[1]
SECTION = re.compile(r"<!-- evidence:([\w-]+) -->(.*?)<!-- /evidence -->", re.DOTALL)
DOCUMENTS = ("README.md", *(path.relative_to(ROOT).as_posix() for pattern in ("docs/*.md", "validation/*.md", "validation/*/*.md", "benchmarks/*.md")
                            for path in sorted(ROOT.glob(pattern))))


def _stored(name: str) -> Any:
    return json.loads((ROOT / "verification" / name).read_text("utf-8"))


def _table(head: tuple[str, ...], rows: list[tuple[object, ...]]) -> str:
    return "\n".join([f"| {' | '.join(head)} |", "|---" * len(head) + "|",
                      *(f"| {' | '.join(str(cell) or '–' for cell in row)} |" for row in rows)])


# Capabilities.

def capability_classes() -> str:
    """How many capabilities stand in each class."""
    data = _stored("capabilities.json")
    found = [item["class"] for item in data["capabilities"]]
    return _table(("Class", "Meaning", "Capabilities"),
                  [(number, text, found.count(int(number))) for number, text in data["classes"].items()])


def capabilities() -> str:
    """One table per group with evidence, measurement and limit of every capability."""
    data = _stored("capabilities.json")["capabilities"]
    blocks = []
    for group in dict.fromkeys(item["group"] for item in data):
        rows = [(item["id"], f"[{item['name']}]({item['guide']})" if item["guide"] else item["name"], item["class"],
                 item["evidence"], item["measured"], item["limit"]) for item in data if item["group"] == group]
        blocks.append(f"### {group}\n\n" + _table(
            ("Id", "Capability", "Class", "Strongest evidence", "Compared with measurement", "Main limit"), rows))
    return "\n\n".join(blocks)


def gaps() -> str:
    """Capabilities that are missing or only partly there."""
    data = _stored("capabilities.json")
    chosen = sorted((item for item in data["capabilities"] if item["class"] in (4, 5, 6)), key=lambda item: item["class"])
    return _table(("Id", "Capability", "State", "What is missing"),
                  [(item["id"], item["name"], data["classes"][str(item["class"])], item["limit"]) for item in chosen])


def capability_count() -> str:
    return str(len(_stored("capabilities.json")["capabilities"]))


# The catalogue of reference comparisons.

def _catalogue() -> dict[str, Any]:
    return _stored("evidence.json")


def catalogue_rows() -> str:
    return f"{len(_catalogue()['cases']):,}"


def catalogue_comparisons() -> str:
    return f"{_catalogue()['comparison_count']:,}"


def catalogue_accepted() -> str:
    return str(_catalogue()["counts"]["pass"])


def catalogue_observed() -> str:
    return str(_catalogue()["counts"]["observed"])


def catalogue_failed() -> str:
    counts = _catalogue()["counts"]
    return str(sum(number for state, number in counts.items() if state not in ("pass", "observed")))


def catalogue_live() -> str:
    return str(_catalogue()["counts_by_source_kind"]["independent_solver"]["pass"])


def catalogue_run() -> str:
    data = _catalogue()
    system = "Windows" if data["platform"].startswith("Windows") else data["platform"].split("-")[0]
    return f"{data['generated_at_utc'][:10]}, {system}, Python {data['python_version']}"


def catalogue_history() -> str:
    """Stored runs of the catalogue, the latest first."""
    return _table(("Date", "System", "Rows", "Comparisons", "Accepted", "Observations", "Failed", "File"),
                  [(run["date"], run["system"], run["rows"], f"{run['comparisons']:,}", run["accepted"], run["observed"],
                    run["failed"], run["file"]) for run in _stored("runs.json")["catalogue"]])


# Firings.

def _rows(name: str) -> list[firing.Comparison]:
    return [firing.Comparison(**{**row, "measured": tuple(row["measured"]),
                                 "band": tuple(row["band"]) if row["band"] else None})
            for row in _stored("firing_comparison.json")[name]]


def firing_table() -> str:
    return firing.markdown(_rows("firings"))


def firing_summary() -> str:
    return firing.summary(_rows("firings"))


def firing_computed() -> str:
    return firing.markdown(_rows("computations"), "Published result")


# Numerical errors and the workbench.

_GRID_QUANTITIES = {
    "divergence_efficiency": ("Efficiency", "the change between the grids"),
    "mean_exit_mach": ("Mean exit Mach number, extrapolated", "half the change"),
    "local_mach": ("Mach number at a fixed radius", "2.5 times the change, at least 0.5 %"),
    "wall_pressure": ("Pressure on the wall", "twice the change, at least 0.5 %"),
}


def grid_error_contour() -> str:
    found = _stored("grid_error.json")["contour"]["quantities"]
    return _table(("Quantity", "Stated error", "Largest true error", "Held by"),
                  [(label, rule, f"{100.0 * found[name]['largest_error']:.2g} %",
                    f"{found[name]['held_by_stated_error']:.1%} of {found[name]['values']}".replace("%", " %"))
                   for name, (label, rule) in _GRID_QUANTITIES.items()])


def models() -> str:
    """Every described model with what it resolves."""
    described = [model_registry.model(name) for name in model_registry.model_ids()]
    return _table(("Model", "What it is", "Resolves", "Revision", "Capability"), [
        (f"[`{item.id}`](../src/rocket_propulsion/models/{item.id}.json)", f"[{item.title}]({item.guide})", item.level.replace("_", " "),
         item.revision, item.capability) for item in described])


def model_count() -> str:
    return str(len(model_registry.model_ids()))


def route_count() -> str:
    return str(len(ROUTES))


def _benchmark(name: str) -> Any:
    return json.loads((ROOT / "benchmarks" / name).read_text("utf-8"))


def bounded_states() -> str:
    found = _benchmark("bounded_properties.json")
    if found["equal_records"] != found["states"]:
        return f"{found['states'] - found['equal_records']} records that differ in {found['states']:,} states."
    time = found["microseconds_per_record"]
    return (f"no difference in {found['states']:,} states of {found['species']} species; "
            f"{found['handed_over_to_the_exact_evaluation']:,} of them needed the exact evaluation. On that machine a record took "
            f"{time['bounded']:.0f} µs in place of {time['exact']:.0f} µs.")


def benchmark_times() -> str:
    """Calls and median time of every case."""
    work, times = _benchmark("work.json")["cases"], _benchmark("timing.json")
    rows = [(name, f"{item['calls']:,}", f"{times['cases'][name]['median_s']:.2f}" if name in times["cases"] else "")
            for name, item in work.items()]
    return (_table(("Calculation", "Function calls", "Median time, s"), rows)
            + f"\n\nLibrary {times['library']}, Python {times['python']} on {times['system']} ({times['machine']}), one processor "
              "of a virtual machine, empty caches.")


def browser_check() -> str:
    found = _stored("browser_forms.json")
    return (f"on {found['date']}, {found['browser'].replace('/', ' ')} solved {found['solved']} of the {found['forms']} "
            f"forms with their default values and {found['failed']} failed; {found['need_a_file']} needs a file from the user")


def form_count() -> str:
    page = (ROOT / "src" / "rocket_propulsion" / "web" / "index.html").read_text("utf-8")
    return str(len(re.findall(r"<form\b", page)))


SECTIONS: dict[str, Callable[[], str]] = {
    "capability-classes": capability_classes, "capabilities": capabilities, "capability-count": capability_count,
    "gaps": gaps, "catalogue-rows": catalogue_rows, "catalogue-comparisons": catalogue_comparisons,
    "catalogue-accepted": catalogue_accepted, "catalogue-observed": catalogue_observed,
    "catalogue-failed": catalogue_failed, "catalogue-live": catalogue_live, "catalogue-run": catalogue_run,
    "catalogue-history": catalogue_history, "firing-table": firing_table, "firing-summary": firing_summary,
    "firing-computed": firing_computed, "grid-error-contour": grid_error_contour, "routes": route_count,
    "bounded-states": bounded_states, "benchmark-times": benchmark_times,
    "forms": form_count, "browser-check": browser_check, "models": models, "model-count": model_count,
    **validation.SECTIONS,
}


def render(text: str, document: str = "") -> str:
    """The document with every marked section written anew."""
    def replace(match: re.Match[str]) -> str:
        name, old = match.groups()
        if name not in SECTIONS:
            raise SystemExit(f"{document}: no section is called {name}.")
        new = SECTIONS[name]()
        return f"<!-- evidence:{name} -->{chr(10) + new + chr(10) if old.startswith(chr(10)) else new}<!-- /evidence -->"

    if text.count("<!-- evidence:") != len(SECTION.findall(text)):
        raise SystemExit(f"{document}: a section is not closed.")
    return SECTION.sub(replace, text)


def outdated() -> list[str]:
    """Every section whose text differs from the stored evidence."""
    found = []
    for name in DOCUMENTS:
        old = (ROOT / name).read_text("utf-8")
        for before, after in zip(SECTION.finditer(old), SECTION.finditer(render(old, name)), strict=True):
            if before.group(0) != after.group(0):
                found.append(f"{name}: {before.group(1)}")
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only report sections that are out of date")
    if parser.parse_args().check:
        found = outdated()
        print("\n".join(found) or "All generated sections agree with the stored evidence.")
        sys.exit(int(bool(found)))
    for name in DOCUMENTS:
        path = ROOT / name
        old = path.read_text("utf-8")
        new = render(old, name)
        if new != old:
            path.write_text(new, encoding="utf-8", newline="\n")
            print(f"updated {name}")


if __name__ == "__main__":
    main()
