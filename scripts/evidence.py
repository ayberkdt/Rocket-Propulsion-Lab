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

from research import tables as research
from rocket_propulsion.api.routes import ROUTES
from rocket_propulsion.core import model_registry
from validation import tables as validation
from verification.euler_modes import tables as euler_modes
from verification.nozzle_layer import tables as nozzle_layer
from verification.step_export import tables as step_export

from . import certified_modes as certificates
from . import firing_comparison as firing
from . import knowledge, measurement_data, model_error_study

ROOT = Path(__file__).resolve().parents[1]
SECTION = re.compile(r"<!-- evidence:([\w-]+) -->(.*?)<!-- /evidence -->", re.DOTALL)
DOCUMENTS = ("README.md", *(path.relative_to(ROOT).as_posix()
                            for pattern in ("docs/*.md", "validation/*.md", "validation/*/*.md", "benchmarks/*.md", "verification/*/*.md",
                                            "research/*.md", "research/*/*.md", "data/*.md")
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


#: Rule, where the statement stands, and the label of every quantity.
_GRID_KINDS = {
    "contour": ("Flow through a nozzle contour", {
        "divergence_efficiency": "efficiency", "mean_exit_mach": "mean exit Mach number", "local_mach": "Mach number at a radius",
        "wall_pressure": "wall pressure"}),
    "wall_section": ("Two-dimensional channel wall", {
        "peak_hot_wall_temperature_k": "peak temperature", "mean_hot_wall_temperature_k": "mean temperature, gas side",
        "mean_coolant_wall_temperature_k": "mean temperature, coolant side", "mean_heat_flux_w_m2": "heat flux"}),
    "cooling_march": ("Cooling march, 41 stations", {
        "maximum_hot_wall_temperature_k": "highest wall temperature", "total_heat_load_w": "heat load",
        "coolant_outlet_temperature_k": "coolant outlet temperature", "coolant_pressure_drop_pa": "coolant pressure drop"}),
    "combustion_planes": ("Chamber modes, 20 planes of heat release", {
        "frequency": "frequency", "growth_rate_over_angular_frequency": "growth rate over angular frequency",
        "minimum_interaction_index": "smallest interaction index"}),
    "nozzle_kinetics": ("Finite-rate nozzle", {
        "vacuum_specific_impulse_s": "vacuum impulse", "exit_temperature_k": "exit temperature",
        "mole_fraction": "largest error of a mole fraction"}),
    "transient_conduction": ("Transient wall, 40 cells and 200 steps", {
        "final_outer_surface": "heated surface at the end, over its rise",
        "final_inner_surface": "other surface at the end, over that rise",
        "largest_surface": "a surface at any time, over that rise", "stored_energy": "stored energy"}),
}


def _share(value: float) -> str:
    return f"{100.0 * value:.2g} %" if value >= 1.0e-6 else f"{value:.0e}"


def grid_errors() -> str:
    """The six kinds of grid-based results with the errors found and the share that the stated errors hold."""
    stored, rows = _stored("grid_error.json"), []
    for name, (kind, quantities) in _GRID_KINDS.items():
        for quantity, label in quantities.items():
            found = stored[name]["quantities"][quantity]
            rows.append((kind, label, _share(found["median_error"]), _share(found["error_95_percent"]),
                         _share(found["largest_error"]), f"{100.0 * found['held_by_stated_error']:.1f} %"))
            kind = ""
    return _table(("Result", "Quantity", "Median error", "95 % of cases below", "Largest", "Held by the stated error"), rows)


def manufactured_solutions() -> str:
    """Errors on four grids and the observed order for the chosen solutions."""
    labels = {"contour_flow": "Contour flow", "wall_section": "Wall section", "cooling_march": "Cooling march",
              "layered_chamber": "Layered chamber"}
    rows = []
    for name, study in _stored("manufactured_solutions.json").items():
        label = labels[name]
        for quantity, found in study["quantities"].items():
            rows.append((label, quantity, " / ".join(f"{100.0 * error:.2g}" for error in found["errors"]),
                         f"{study['design_order']:.0f}", f"{found['orders'][-1]:.2f}"))
            label = ""
    return _table(("Solver", "Quantity", "Error on four grids, %", "Order of the scheme", "Order observed"), rows)


def linear_range() -> str:
    """Share of the change of a growth rate that a derivative misses when the flame grows or shrinks by 10 %."""
    stored = _stored("linear_range.json")
    return _table(("Chamber", "Changes", "Missed in the median", "90 % of cases below", "Largest"),
                  [(name[0].upper() + name[1:], str(found["changes"]), _percent(found["median"], 0),
                    _percent(found["size_90_percent"], 0), _percent(found["largest"], 0))
                   for name, found in stored.items() if isinstance(found, dict)])


def _percent(value: float | None, digits: int = 1) -> str:
    return "none" if value is None else f"{100.0 * value:.{digits}f} %"


def calibration_coverage() -> str:
    """Share of new engines inside the intervals of the calibration, for known truths."""
    return _table(
        ("Engines", "Spread between engines / burns, uncertainty of a measurement", "New engine inside", "Width over known spread",
         "Another burn of one engine inside", "Until version 0.10"),
        [(str(row["engines"]), " / ".join(_percent(row[f"spread_between_{name}"]) for name in ("engines", "burns")) + f", {_percent(row['standard_uncertainty'])}",
          "refused" if row["new_engine"] is None else _percent(row["new_engine"]),
          "-" if row["median_width_over_known_spread"] is None else f"{row['median_width_over_known_spread']:.1f}",
          _percent(row["another_burn_of_an_engine"]), _percent(row["former_distribution"]))
         for row in _stored("calibration_coverage.json")["rows"]])


def discrepancy_coverage() -> str:
    """Share of new validation cases inside the interval of a discrepancy factor, for known truths."""
    rows = _stored("calibration_coverage.json")["model_discrepancy"]
    spreads = sorted({(row["spread_between_cases"], row["standard_uncertainty"]) for row in rows}, reverse=True)
    held = {(row["cases"], row["spread_between_cases"], row["standard_uncertainty"]): row["new_case"] for row in rows}
    return _table(("Cases", *(f"Spread {_percent(between)}, uncertainty {_percent(own)}" for between, own in spreads)),
                  [(cases, *(_percent(held[cases, *spread]) for spread in spreads)) for cases in sorted({row["cases"] for row in rows})])


def sobol_coverage() -> str:
    """How often the bootstrap intervals of Sobol indices hold the exact ones: smallest and largest share."""
    rows = _stored("sensitivity_coverage.json")["rows"]
    shares = [row[name] for row in rows for name in ("first_order", "total")]
    return f"{_percent(min(shares), 0)} to {_percent(max(shares), 0)}"


def flame_table_coverage() -> str:
    """Share of growth rates within one and two stated errors, without and with the common errors of the table."""
    return _table(
        ("Error common to all rows", "Scatter alone: within 1", "within 2", "With the common error: within 1", "within 2"),
        [(name, *(_percent(found[kind][key], 0) for kind in ("scatter_alone", "with_common_errors")
                  for key in ("within_one", "within_two")))
         for name, found in _stored("flame_table_coverage.json").items()])


def measured_flame_tables() -> str:
    """Differences between two halves of measured flame tables over the stated errors."""
    found = _stored("measured_flame_tables/result.json")
    late = found["added_after_the_result"]["tables"]
    return _table(
        ("Table", "Halves that are refused", "Root mean square", "Below 1", "Below 2", "All halves accepted: root mean square", "Below 2"),
        [(name, f"{item['refused']} of {item['halves']}", item["root_mean_square"], _percent(item["below_one"], 0), _percent(item["below_two"], 0),
          late[name]["root_mean_square"], _percent(late[name]["below_two"], 0)) for name, item in found["tables"].items()])


def traceability() -> str:
    """Every claim with the tests that show it."""
    return _table(("Model and output", "Claim", "Shown by (compared with)", "Sources"), list(knowledge.matrix()))


def claim_count() -> str:
    """Number of claims that tests show."""
    return str(len(knowledge.claims()))


def certified_modes() -> str:
    """How many mode lists were proven, and at what cost."""
    data = _stored("certified_modes.json")
    found, firings = certificates.summary(data), data["firings"]
    margin = min(item["nozzle_margin"] for item in firings if item["outcome"] == "proven")
    return _table(("Chambers", "Lists proven", "Modes", "Smallest `nozzle_margin`", "Processor time of a chamber, median / largest (s)"), [
        (f"random, {found['chambers']}, layered gas", found["proven"], found["modes"], f"{found['smallest_margin']:.0e}",
         f"{found['median_seconds']:.1f} / {found['most_seconds']:.1f}"),
        (f"firings of the BKD, {len(firings)}", sum(item["outcome"] == "proven" for item in firings), sum(item.get("modes", 0) for item in firings), f"{margin:.0e}",
         f"{sorted(item['seconds'] for item in firings)[len(firings) // 2]:.1f} / {max(item['seconds'] for item in firings):.1f}")])


def certified_indices() -> str:
    """How many smallest interaction indices were proven, and at what cost."""
    data, rows = _stored("certified_modes.json"), []
    for label, where, name in (("random", "indices", "number"), ("firings of the BKD", "firing_indices", "firing")):
        found = certificates.index_summary(data, where, name)
        if found["unexplained"]:
            raise SystemExit("A smallest interaction index is contradicted.")
        rows.append((f"{label}, {found['chambers']}", found["curves"], found["proven"], found["neighbours"], found["undecided"],
                     f"{found['median_seconds']:.1f} / {found['most_seconds']:.1f}"))
    return _table(("Chambers", "Curves", "Index proven", "Next mode needs less at the end of the range", "Undecided",
                   "Processor time of a curve, median / largest (s)"), rows)


def certified_discs() -> str:
    """Discs on which the bound was compared with the function; none may lie below it."""
    found = certificates.summary(_stored("certified_modes.json"))
    if not found["smallest_excess"] > 0.0:
        raise SystemExit("A bound of the certificates lies below the function.")
    return str(found["discs"] - found["discs_without_a_bound"])


_DATA_LABELS = {
    "chamber_temperature_k": "Chamber temperature", "characteristic_velocity_m_s": "Characteristic velocity",
    "vacuum_specific_impulse_s": "Vacuum impulse", "mode_frequency_hz": "Frequency of the least stable mode",
    "growth_rate_over_angular_frequency": "Its growth rate over the angular frequency", "heat_load_w": "Heat load",
    "highest_wall_temperature_k": "Highest wall temperature",
}


def thermochemical_data() -> str:
    """Change of the results with the second set of thermodynamic data."""
    stored = _stored("thermochemical_data.json")
    rows = []
    for study in ("performance", "modes", "cooling"):
        for quantity, found in stored[study]["changes"].items():
            if quantity == "chamber_temperature_change_k":
                continue
            scale, unit = (1.0e6, "1e-6") if quantity.startswith("growth") else (100.0, "%")
            rows.append((_DATA_LABELS[quantity], *(f"{scale * found[key]:+.2g} {unit}" for key in ("lowest", "median", "highest")),
                         str(stored[study]["cases"])))
    return _table(("Result", "Lowest change", "Median", "Highest", "Cases"), rows)


#: The results that the uncertainty record was made for: label, model, output.
_SIX_RESULTS = (
    ("Vacuum impulse of an ideal engine", "rocket-performance", "vacuum_specific_impulse_s"),
    ("Highest wall temperature of a cooled chamber", "regen-chamber", "maximum_hot_wall_temperature_k"),
    ("Heat load of a cooled chamber", "regen-chamber", "total_heat_load_w"),
    ("Frequency of a chamber mode", "acoustics-chamber-modes", "frequency_hz"),
    ("Growth rate of a chamber mode", "acoustics-chamber-modes", "growth_rate_s"),
    ("Thrust scale of a new engine after hot-fire tests", "transient-calibration", "prediction/new_engine"),
)


def _known(item: dict[str, Any]) -> str:
    """Short form of one source of uncertainty."""
    if item["status"] != "quantified":
        return {"unknown": "unknown", "not_applicable": "does not enter",
                "not_stated_by_source": "not stated by the source"}[item["status"]]
    if "from" in item:
        return "stated with every run"
    scale, unit = (100.0, " %") if item.get("relative") else (1.0, f" {item.get('unit', '')}".rstrip())
    if item["form"] == "interval":
        return f"{scale * item['lower']:+.2g} to {scale * item['upper']:+.2g}{unit}"
    return f"± {scale * item['value']:.1g}{unit}"


def six_results() -> str:
    """What is known about each source of error of six results, and the basis of every statement."""
    sources, rows, notes = ("numerical", "parameter", "measurement", "data", "model"), [], []
    for label, name, output in _SIX_RESULTS:
        described = model_registry.model(name).uncertainty
        known = {**described.get("*", {}), **described.get(output, {})}
        cells = []
        for source in sources:
            item = dict(known.get(source) or {"status": "unknown", "basis": (
                "the request states no uncertainty of its inputs" if source == "parameter" else "nothing is recorded")})
            cells.append(_known(item))
            if item["status"] != "not_applicable" and source != "parameter" or item["status"] == "quantified":
                notes.append(f"- {label}, {source}: {item['basis']}.")
        rows.append((label, *cells))
    return (_table(("Result", *(source.capitalize() for source in sources)), rows)
            + "\n\nBasis of the statements:\n\n" + "\n".join(notes))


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
    """Calls and median time of every case, with the time of the last release."""
    work, times = _benchmark("work.json")["cases"], _benchmark("timing.json")
    before = times["other"]
    rows = []
    for name, item in work.items():
        old, now = before["cases"][name]["median_s"], times["cases"][name]["median_s"]
        rows.append((name, f"{item['calls']:,}", f"{old:.3g}", f"{now:.3g}", f"{old / now:.1f}"))
    return (_table(("Calculation", "Function calls", f"Release {before['library']}, s", "Now, s", "Times faster"), rows)
            + f"\n\nMedian times of five runs. Python {times['python']} on {times['system']} ({times['machine']}), one processor of a virtual machine, empty caches. The runs "
              "of both versions took turns.")


def benchmark_start() -> str:
    """Time and memory of a new process, and the way over HTTP."""
    found = _benchmark("overview.json")
    way = found["over_http"]
    rows = [(name, f"{item['seconds']:.2f}", f"{item['megabytes']:.0f}") for name, item in found["start"].items()]
    return (_table(("A new process", "Time, s", "Largest memory, MB"), rows)
            + f"\n\nA small calculation takes {way['function_ms']:.2f} ms as a function, {way['with_record_ms']:.2f} ms with its record and "
              f"{way['http_ms']:.1f} ms over HTTP.")


def benchmark_many() -> str:
    """A series of mixtures on one and two processes and with NASA CEA."""
    found = _benchmark("overview.json")["many"]
    text = (f"{found['calculations']} mixtures of oxygen and methane take {found['one_process_s']:.1f} s one after the other and "
            f"{found['two_processes_s']:.1f} s on two processes, with {'the same' if found['same_bits'] else 'OTHER'} bits.")
    if "nasa_cea_s" in found:
        text += f" NASA CEA takes {found['nasa_cea_s']:.2f} s; the impulses differ by at most {found['largest_difference_to_cea']:.0e}."
    return text


def benchmark_ideas() -> str:
    """Changes that were measured before they were decided."""
    def time_of(value: float) -> str:
        return f"{1e6 * value:.1f} µs" if value < 1e-3 else f"{value:.2f} s"

    decided = {"pressure and slope of methane, one density": ("powers that terms share, and what belongs to the temperature, once", "done"),
               "blowdown of a tank": ("no check of the operating points that the calculation makes itself", "not done")}
    return _table(("Calculation", "Change", "Before", "After", "Bits", "Decision"),
                  [(name, decided[name][0], time_of(row["without_s"]), time_of(row["with_s"]), "the same" if row["same_bits"] else "OTHER", decided[name][1])
                   for name, row in _benchmark("overview.json")["ideas"].items()])


def benchmark_densities() -> str:
    """How often the design of cooling channels evaluates pressure and slope of the coolant."""
    found = _benchmark("work.json")["cases"]["cooling channels for a band of the heat flux"]["most_called"]
    return f"{found['thermodynamics/real_fluids/helmholtz:RealFluid._p_of_delta']:,}"


def benchmark_levels() -> str:
    """Time against the distance from the finest grid."""
    return _table(("Result", "Setting", "Time, s", "Distance from the last row"),
                  [(row["result"], row["setting"], f"{row['seconds']:.2f}", f"{row['relative_error']:.1e}" if row["relative_error"] else "-") for row in _benchmark("overview.json")["levels"]])


def benchmark_caches() -> str:
    """What the caches hold and how often they help."""
    found = _benchmark("overview.json")["caches"]
    rows = [(f"`{item['cache']}`", item["limit"] if item["limit"] is not None else "none", item["held"], f"{item['looks']:,}", _percent(item["hits"], 0))
            for item in found["listed"]]
    return (_table(("Cache", "Limit", "Entries held", "Looks", "Found"), rows)
            + f"\n\n{found['number']} caches in all; {found['without_a_look']} of them are not used by the examples of the calculators, and the others are asked fewer than "
              f"{found['seldom_seen_below']} times.")


def physics_faults() -> str:
    """Faults put into the code for sound and cooling: what the tests found, and what they missed."""
    document, rows = _stored("physics_faults.json"), []
    for group, seed in sorted({(item["group"], item["seed"]) for item in document["faults"]}):
        items = [item for item in document["faults"] if (item["group"], item["seed"]) == (group, seed)]
        added, harmless = sum(bool(item.get("new_test")) for item in items), sum(bool(item.get("reason")) for item in items)
        rows.append((f"{group.capitalize()}, {('first', 'second', 'third')[seed - 1]} draw", len(items), len(items) - added - harmless, added, harmless))
    whole = document["formulas"]
    rows.append(("Correlations of convection, every place", whole["faults"], whole["found_without_the_formulas"],
                 whole["found"] - whole["found_without_the_formulas"], len(whole["not_found"])))
    return _table(("Place of the faults", "Faults", "Found by the tests that existed", "Found by tests written for them", "Change nothing that matters"), rows)


def changed_faults() -> str:
    """Faults put into what changed since the last release."""
    document, rows = _stored("changed_faults.json"), []
    for seed in sorted({item["seed"] for item in document["faults"]}):
        items = [item for item in document["faults"] if item["seed"] == seed]
        added, harmless = sum(bool(item.get("new_test")) for item in items), sum(bool(item.get("reason")) for item in items)
        seen = len(items) - added - harmless
        rows.append((("first", "second", "third")[seed - 1], len(items), seen, added, harmless, f"{seen / (seen + added):.0%}"))
    return (f"{len(document['faults'])} faults at random places among the {document['places']:,} in {document['modules']} modules:\n\n"
            + _table(("Draw", "Faults", "Found by the tests that existed", "Found by tests written for them", "Change nothing that matters",
                      "Found at once, of those that matter"), rows))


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
    "catalogue-history": catalogue_history, "firing-table": firing_table,
    "firing-computed": firing_computed, "grid-error-contour": grid_error_contour, "routes": route_count,
    "grid-errors": grid_errors, "manufactured-solutions": manufactured_solutions, "linear-range": linear_range,
    "calibration-coverage": calibration_coverage, "discrepancy-coverage": discrepancy_coverage, "flame-table-coverage": flame_table_coverage,
    "measured-flame-tables": measured_flame_tables,
    "thermochemical-data": thermochemical_data, "six-results": six_results,
    "bounded-states": bounded_states, "benchmark-times": benchmark_times, "benchmark-start": benchmark_start,
    "benchmark-many": benchmark_many, "benchmark-ideas": benchmark_ideas, "benchmark-densities": benchmark_densities, "benchmark-levels": benchmark_levels, "benchmark-caches": benchmark_caches,
    "sobol-coverage": sobol_coverage, "forms": form_count, "browser-check": browser_check, "physics-faults": physics_faults, "changed-faults": changed_faults, "models": models, "model-count": model_count,
    "certified-modes": certified_modes, "certified-indices": certified_indices, "certified-discs": certified_discs, "traceability": traceability, "claim-count": claim_count,
    **validation.SECTIONS, **euler_modes.SECTIONS, **nozzle_layer.SECTIONS, **step_export.SECTIONS, **model_error_study.SECTIONS, **research.SECTIONS,
    **measurement_data.SECTIONS,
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
