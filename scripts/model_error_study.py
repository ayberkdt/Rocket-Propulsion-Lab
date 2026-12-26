"""Error of the models in an experiment that nobody has made, from the stored comparisons with measurements.

    PYTHONPATH=src python -m scripts.model_error_study            # calculate and write
    PYTHONPATH=src python -m scripts.model_error_study --check    # does the stored evidence still follow from the comparisons?

Three sets have at least three experiments that share nothing but the model: critical flow of four liquids, and heat flux in three nozzles with two closures of the
boundary layer. ``rocket_propulsion.studies.model_error`` describes the error, constant or changing over the domain. With four experiments each one is also predicted from the
other three. The results stand in ``verification/model_errors.json``; what the library needs of them to state the error of its critical flow is a small table
beside the equations of state.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from collections.abc import Sequence
from math import exp, log
from pathlib import Path
from statistics import fmean
from typing import Any

from rocket_propulsion.core.equality import differences
from rocket_propulsion.studies.model_error import (
    ComparedValue,
    ModelError,
    UnseenExperiment,
    fit_model_error,
    leave_one_experiment_out,
)
from validation.nasa_plug_chamber.comparison import Annulus

ROOT = Path(__file__).resolve().parents[1]
STORED = ROOT / "verification" / "model_errors.json"
TABLE = ROOT / "src" / "rocket_propulsion" / "thermodynamics" / "real_fluids" / "data" / "critical_flow_error.json"
#: Coverage of all intervals, knots of the curves, and places of the table for the library.
COVERAGE, KNOTS, PLACES = 0.90, 6, (0.03, 0.1, 0.2, 0.3, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 0.98)
#: Area ratios at which the error of the heat flux is stated; negative in front of the throat.
AREA_RATIOS = (-6.0, -4.5, -3.0, -2.0, -1.5, -1.2, 1.0, 1.2, 1.5, 2.0, 2.4)


def _rows(case: str) -> list[dict[str, Any]]:
    return json.loads((ROOT / "validation" / case / "result.json").read_text("utf-8"))["rows"]


def _data(path: str) -> Any:
    return json.loads((ROOT / "validation" / path).read_text("utf-8"))


def critical_flow_values() -> list[ComparedValue]:
    """Liquids with delayed boiling; the place is the saturation pressure on the isentrope over the inlet pressure."""
    return [ComparedValue(row["condition"]["fluid"], row["computed"], row["measured"], row["condition"]["saturation_over_inlet_pressure"])
            for row in _rows("cryogenic_choked_flow") if row["quantity"] == "critical mass flux" and row["condition"]["model"] == "recommended"
            and row["condition"]["limit"] == "delayed_boiling"]


def heat_flux_values(closure: str) -> list[ComparedValue]:
    """Three nozzles; the place is the logarithm of the area ratio, negative in front of the throat.

    The 27 turbulent tests of the first nozzle are averaged at every plug: they repeat one experiment. In the third the stations where the propellants still burn are
    left out, as in its report.
    """
    nozzle = _data("jpl_nozzle/data/nozzle.json")
    plugs = {plug: log(ratio) * (1.0 if z > nozzle["throat_position"] else -1.0) for plug, z, ratio, *_ in nozzle["plugs"]}
    tests: dict[str, list[float]] = defaultdict(list)
    for row in _rows("jpl_nozzle_layer"):
        at = row["condition"]
        if row["quantity"] == "heat_transfer_coefficient" and at["model"] == closure and at["group"] == "turbulent":
            tests[at["plug"]].append(log(row["measured"] / row["computed"]))
    values = [ComparedValue("cooled nozzle, heated air", 1.0, exp(fmean(logs)), plugs[plug]) for plug, logs in tests.items()]
    axial = _data("nasa_heat_sink_layer/data/axial.json")
    throat = 2.0 * axial["throat_wall_radius_cm"]
    stations = {station: 2.0 * log(diameter / throat) * (1.0 if x > 0.0 else -1.0) for station, x, diameter in axial["contour"]["rows"]}
    values += [ComparedValue("heat-sink chamber, oxygen and hydrogen", row["computed"], row["measured"], stations[row["condition"]["station"]])
               for row in _rows("nasa_heat_sink_layer") if row["quantity"] == "constant of the correlation" and row["condition"]["model"] == closure]
    annulus = Annulus(_data("nasa_plug_chamber/data/measured.json")["geometry"], 0.5)
    for row in _rows("nasa_plug_chamber"):
        at = row["condition"]
        if at["model"] == closure and at["origin"] == "injector face" and at["group"] != "burning":
            x = at["axial_position_cm"]
            values.append(ComparedValue("water-cooled chamber, oxygen and hydrogen", row["computed"], row["measured"],
                                        log(max(annulus.area_ratio(x), 1.0)) * (1.0 if x > 0.0 else -1.0)))
    return values


def _statement(model: ModelError, place: float | None = None, *, reading: bool = True) -> dict[str, float]:
    found = model.factor(place, coverage=COVERAGE, reading=reading)
    return {"median": found.median, "lower": found.lower, "upper": found.upper}


def _test(found: Sequence[UnseenExperiment]) -> dict[str, Any]:
    values = sum(item.count for item in found)
    return {"values": values, "inside": sum(item.inside for item in found), "score": fmean(item.score for item in found),
            "score_of_the_model_alone": fmean(item.score_alone for item in found), "interval_upper_over_lower": fmean(item.width for item in found), "interval_score": fmean(item.interval_score for item in found),
            "outside_places": sum(item.outside_places for item in found),
            "experiments": [{"name": item.experiment, "values": item.count, "inside": item.inside, "score": item.score, "score_of_the_model_alone": item.score_alone,
                             "interval_upper_over_lower": item.width, "interval_score": item.interval_score, "outside_places": item.outside_places} for item in found]}


def study() -> dict[str, Any]:
    """All statements and tests."""
    flows = critical_flow_values()
    constant, varying = fit_model_error(flows), fit_model_error(flows, varying=True, knots=KNOTS)
    answer: dict[str, Any] = {
        "about": "Factor between measured and computed value in an experiment that has not been made. Written by scripts/model_error_study.py from the results in validation/.",
        "coverage": COVERAGE,
        "liquid_critical_flow": {
            "case": "cryogenic_choked_flow", "model": "propellant-critical-flow", "experiments": list(constant.experiments), "values": constant.count,
            "place": "saturation pressure on the isentrope over the inlet pressure", "constant": _statement(constant), "deviations": varying.deviations,
            "places": list(varying.places or ()), "varying": [{"place": place, **_statement(varying, place)} for place in PLACES],
            "unseen": {"constant": _test(leave_one_experiment_out(flows, coverage=COVERAGE)),
                       "varying": _test(leave_one_experiment_out(flows, varying=True, knots=KNOTS, coverage=COVERAGE))}}}
    for closure in ("two_layer_wall", "two_layer"):
        values = heat_flux_values(closure)
        whole, along = fit_model_error([ComparedValue(item.experiment, item.computed, item.measured) for item in values]), fit_model_error(values, varying=True, knots=KNOTS)
        answer[f"heat_flux_{closure}"] = {
            "case": "jpl_nozzle_layer, nasa_heat_sink_layer, nasa_plug_chamber", "model": "nozzle-layer", "experiments": list(whole.experiments), "values": whole.count,
            "place": "area ratio, negative in front of the throat", "constant": _statement(whole), "deviations": along.deviations, "places": list(along.places or ()),
            "varying": [{"place": ratio, **_statement(along, log(abs(ratio)) * (1.0 if ratio >= 1.0 else -1.0))} for ratio in AREA_RATIOS], "unseen": None}
    return answer


def _written(answer: dict[str, Any]) -> tuple[str, str]:
    def short(value: Any) -> Any:
        if isinstance(value, float):
            return float(f"{value:.6g}")
        if isinstance(value, dict):
            return {key: short(item) for key, item in value.items()}
        return [short(item) for item in value] if isinstance(value, list) else value

    flows = short(answer["liquid_critical_flow"])
    held, asked = flows["unseen"]["varying"]["inside"], flows["unseen"]["varying"]["values"]
    table = {"about": "Measured over computed critical mass flux of a subcooled liquid in a smooth venturi, with a nozzle coefficient of one in the computed value. "
                      "Written by scripts/model_error_study.py; the statement is that about a fluid that was not measured.",
             "coverage": COVERAGE, "source": "verification/model_errors.json", "nozzle_coefficient": 0.97, "test": f"{held} of {asked} values inside when their fluid was left out",
             "place": "saturation pressure on the isentrope over the inlet pressure", "columns": ["place", "median", "lower", "upper"],
             "rows": [[item["place"], *(float(f"{0.97 * item[name]:.6g}") for name in ("median", "lower", "upper"))] for item in flows["varying"]]}
    return json.dumps(short(answer), indent=1) + "\n", json.dumps(table, indent=1) + "\n"


def _factor(entry: dict[str, float]) -> str:
    return f"{entry['median']:.2f} ({entry['lower']:.2f} … {entry['upper']:.2f})"


def unseen_table() -> str:
    """How the error of the critical flow was predicted for each fluid from the other three."""
    stored = json.loads(STORED.read_text("utf-8"))["liquid_critical_flow"]["unseen"]
    lines = ["| Left out | Values | Mean score of the model alone | Constant factor | Factor over the closeness to saturation | Inside the interval for 90 % |", "|---|---|---|---|---|---|"]
    for constant, varying in zip(stored["constant"]["experiments"], stored["varying"]["experiments"], strict=True):
        lines.append(f"| {varying['name']} | {varying['values']} | {varying['score_of_the_model_alone']:.4f} | {constant['score']:.4f} | {varying['score']:.4f} | {varying['inside']} |")
    both = stored["constant"], stored["varying"]
    lines.append(f"| mean or sum | {both[1]['values']} | {both[1]['score_of_the_model_alone']:.4f} | {both[0]['score']:.4f} | {both[1]['score']:.4f} | {both[1]['inside']} |")
    return "\n".join(lines)


def flow_factor_table() -> str:
    """Measured over computed critical flow in a fifth fluid."""
    stored = json.loads(STORED.read_text("utf-8"))["liquid_critical_flow"]["varying"]
    chosen = [item for item in stored if item["place"] in (0.1, 0.3, 0.5, 0.6, 0.7, 0.8, 0.9)]
    return "\n".join(["| Saturation pressure over inlet pressure | Measured over computed, median (90 %) |", "|---|---|",
                      *(f"| {item['place']:g} | {_factor(item)} |" for item in chosen)])


def heat_flux_table() -> str:
    """Measured over computed heat flux in a fourth chamber."""
    stored = json.loads(STORED.read_text("utf-8"))
    sets = [stored[f"heat_flux_{closure}"] for closure in ("two_layer_wall", "two_layer")]
    lines = ["| Place | Default closure `two_layer_wall` | Closure `two_layer` |", "|---|---|---|", f"| whole nozzle, one factor | {_factor(sets[0]['constant'])} | {_factor(sets[1]['constant'])} |"]
    for one, other in zip(*(item["varying"] for item in sets), strict=True):
        ratio = one["place"]
        where = "throat" if ratio == 1.0 else f"area ratio {abs(ratio):g} {'behind' if ratio > 0.0 else 'in front of'} the throat"
        lines.append(f"| {where} | {_factor(one)} | {_factor(other)} |")
    return "\n".join(lines)


SECTIONS = {"unseen-critical-flow": unseen_table, "critical-flow-factor": flow_factor_table, "next-chamber-heat-flux": heat_flux_table}


def main(arguments: Sequence[str] | None = None) -> int:
    """Write or check the stored evidence."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="compare with the stored evidence instead of writing it")
    options = parser.parse_args(arguments)
    texts = _written(study())
    if not options.check:
        for path, text in zip((STORED, TABLE), texts, strict=True):
            path.write_text(text, encoding="utf-8", newline="\n")
        print("written verification/model_errors.json and the table of the critical flow")
        return 0
    moved = [found for path, text in zip((STORED, TABLE), texts, strict=True)
             for found in differences(json.loads(path.read_text("utf-8")), json.loads(text), "tolerance", tolerance=1e-4, floor=1e-6)]
    for found in moved[:20]:
        print(found)
    print("the stored evidence follows from the comparisons" if not moved else f"{len(moved)} numbers differ")
    return 1 if moved else 0


if __name__ == "__main__":
    sys.exit(main())
