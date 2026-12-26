"""Rows of the comparison with screech transitions of injectors that have another number of elements.

Four rules give the hydrogen velocity below which the engine screeches. All constants come from the injectors with 421 elements (``validation/nasa_screech``).

* ``bore``: the velocity falls with the bore of the oxygen tube, the rule of ``scripts/screech_rule.py``.
* ``oxygen area``: the same line read over the area of all oxygen tubes together. With 421 elements both are the same.
* ``velocity ratio``: 6.52 times the velocity of the oxygen.
* ``correlation``: ``u_H D_O^1.25/(O/F)^(1/2)`` of NASA TN D-4733.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from typing import Any

from rocket_propulsion.studies.model_error import ComparedValue, fit_model_error
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

from .. import protocol
from ..nasa_screech.comparison import OXYGEN_DENSITY
from ..protocol import Comparison, Row

SOURCE = "data/firings.json"
RULE = "data/rule.json"
INCH = 0.0254


def limits(row: Mapping[str, Any], rule: Mapping[str, Any], constants: Mapping[str, Any]) -> dict[str, float]:
    """Critical hydrogen velocity of one injector by each rule, m/s."""
    bore, count = row["oxygen_bore_in"] * INCH, row["elements"]
    area = count * math.pi / 4.0 * bore ** 2
    known = rule["elements"] * math.pi / 4.0 * rule["bore_m"] ** 2
    oxygen = row["oxygen_flow_kg_s"] / (OXYGEN_DENSITY * area)
    return {"bore": rule["velocity_m_s"] * (bore / rule["bore_m"]) ** rule["exponent"], "oxygen area": rule["velocity_m_s"] * (area / known) ** (0.5 * rule["exponent"]),
            "velocity ratio": constants["velocity ratio"]["reference injector"][0] * oxygen,
            "correlation": constants["correlation"]["reference injector"][0] * math.sqrt(row["oxygen_flow_kg_s"] / row["hydrogen_flow_kg_s"]) / (bore / 1e-3) ** 1.25}


def new_series(rows: list[Row], rule: Mapping[str, Any]) -> dict[str, Any]:
    """Factor on both forms of the rule for an injector series that is not among them, 90 % interval; every series counts as one experiment."""
    found = {}
    for name in ("bore", "oxygen area"):
        values = [ComparedValue(f"{rule['elements']} elements", 1.0, factor) for _, factor in rule["measured_over_rule"]]
        values += [ComparedValue(f"{row.condition['elements']} elements, {row.condition['report']}", row.computed, row.measured) for row in rows
                   if row.condition["model"] == name and row.condition["group"] == "usual elements"]
        factor = fit_model_error(values).factor(coverage=rule["coverage"])
        found[name] = {"series": len({value.experiment for value in values}), "median": factor.median, "lower": factor.lower, "upper": factor.upper}
    return found


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Velocity of the hydrogen at every transition against the four rules."""
    rule = data[RULE]
    constants = json.loads((protocol.FOLDER / "nasa_screech" / "result.json").read_text("utf-8"))["extra"]["constants"]
    fluid, low, high = reference_fluid("parahydrogen"), rule["factor"]["lower"], rule["factor"]["upper"]
    rows: list[Row] = []
    counts: dict[str, dict[str, dict[str, int]]] = {}
    for report in data[SOURCE]["reports"]:
        for row in report["rows"]:
            density = fluid.state_tp(row["hydrogen_temperature_k"], row["pressure_pa"]).density_kg_m3
            velocity = row["hydrogen_flow_kg_s"] / (density * row["hydrogen_area_in2"] * INCH ** 2)
            kind = "usual elements" if row["usual_element"] else "other elements"
            for name, limit in limits(row, rule, constants).items():
                place = counts.setdefault(report["report"], {}).setdefault(name, {"inside": 0, "of": 0, "right_side": 0, "stable": 0})
                if row["outcome"] == "transition":
                    rows.append(Row("hydrogen velocity at the transition", {"report": report["report"], "configuration": row["configuration"], "elements": row["elements"], "group": kind, "model": name}, velocity, limit,
                                    band=(low * limit, high * limit)))
                    if row["usual_element"]:
                        place["of"] += 1
                        place["inside"] += low * limit <= velocity <= high * limit
                elif row["outcome"] == "stable":
                    place["stable"] += 1
                    place["right_side"] += velocity >= low * limit
    return Comparison(rows, extra={"usual_elements_inside_the_range": counts, "range": [low, high], "factor_for_a_new_series": new_series(rows, rule)})
