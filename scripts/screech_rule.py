"""Velocity of the hydrogen at which NASA's engine with coaxial elements began to screech, from its firings.

    PYTHONPATH=src python -m scripts.screech_rule            # calculate and write
    PYTHONPATH=src python -m scripts.screech_rule --check    # do the stored numbers still follow from the firings?

113 transitions of 12 injectors and of four contraction ratios at several pressures (``validation/nasa_screech/data/tests.json``) give the velocity of the hydrogen at the moment of the transition. Its logarithm is a straight
line over the logarithm of the oxygen bore. The recessed injector is left out: it is another kind of element. The error for an injector that is not among them comes from ``rocket_propulsion.studies.model_error``;
injectors and operating points count as experiments. The rule failed on injectors of other series (``validation/nasa_screech_elements``), so the library does not offer it; that comparison reads
the file written here.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from math import exp, fsum, log, sqrt
from pathlib import Path
from typing import Any

from rocket_propulsion.core.equality import differences
from rocket_propulsion.core.linalg import solve
from rocket_propulsion.studies.model_error import ComparedValue, fit_model_error
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

ROOT = Path(__file__).resolve().parents[1]
FIRINGS = ROOT / "validation" / "nasa_screech" / "data" / "tests.json"
STORED = ROOT / "validation" / "nasa_screech_elements" / "data" / "rule.json"
INCH, POUND, PSI, RANKINE = 0.0254, 0.45359237, 6894.757293168361, 5.0 / 9.0
#: Bore to which the constant belongs, m, and the share of new injectors that the stated range covers.
BORE, COVERAGE = 0.052 * INCH, 0.90


def transitions() -> list[tuple[str, dict[str, float]]]:
    """Injector or operating point, and bore, velocity, pressure, contraction ratio, mixture ratio, area and flow of every transition."""
    data = json.loads(FIRINGS.read_text("utf-8"))
    fluid, found = reference_fluid("parahydrogen"), []

    def add(name: str, bore_in: float, area_in2: float, contraction: float, temperature: float, pressure: float, hydrogen: float, oxygen: float) -> None:
        density = fluid.state_tp(temperature * RANKINE, pressure * PSI).density_kg_m3
        area = area_in2 * INCH ** 2
        found.append((name, {"bore_m": bore_in * INCH, "velocity_m_s": hydrogen * POUND / (density * area), "pressure_pa": pressure * PSI, "contraction_ratio": contraction, "mixture_ratio": oxygen / hydrogen,
                             "hydrogen_area_m2": area, "flow_kg_s": (hydrogen + oxygen) * POUND}))

    engine = data["engine"]
    for item in data["injectors"]:
        if item["form"] != "recessed":
            for _, temperature, pressure, hydrogen, oxygen, _, _, _, outcome in item["rows"]:
                if outcome == "transition":
                    add(item["name"], item["oxygen_diameter_in"], item["hydrogen_area_in2"], engine["contraction_ratio_of_the_first_report"], temperature, pressure, hydrogen, oxygen)
    first = data["injectors"][2]
    for series in data["operating_points"]:
        for _, temperature, pressure, _, _, hydrogen, oxygen, _, outcome in series["rows"]:
            if outcome == "transition":
                add(f"contraction ratio {series['contraction_ratio']}", first["oxygen_diameter_in"], first["hydrogen_area_in2"], series["contraction_ratio"], temperature, pressure, hydrogen, oxygen)
    return found


def least_squares(columns: Sequence[Sequence[float]], values: Sequence[float]) -> tuple[list[float], list[float], float]:
    """Coefficients of a constant and the columns, their standard errors, and the scatter."""
    rows = [[1.0, *(column[k] for column in columns)] for k in range(len(values))]
    size = len(rows[0])
    normal = [[fsum(row[i] * row[j] for row in rows) for j in range(size)] for i in range(size)]
    found = solve(normal, [fsum(row[i] * value for row, value in zip(rows, values, strict=True)) for i in range(size)])
    rest = [value - fsum(a * b for a, b in zip(row, found, strict=True)) for row, value in zip(rows, values, strict=True)]
    scatter = sqrt(fsum(value * value for value in rest) / (len(values) - size))
    errors = [scatter * sqrt(solve(normal, [1.0 if i == j else 0.0 for j in range(size)])[i]) for i in range(size)]
    return found, errors, scatter


def study() -> dict[str, Any]:
    """The rule, its error for a new injector, and what else the velocity could depend on."""
    firings = transitions()
    velocity = [log(row["velocity_m_s"]) for _, row in firings]
    bore = [log(row["bore_m"] / BORE) for _, row in firings]
    (constant, slope), errors, scatter = least_squares([bore], velocity)
    values = [ComparedValue(name, exp(constant + slope * x), exp(y)) for (name, _), x, y in zip(firings, bore, velocity, strict=True)]
    factor = fit_model_error(values).factor(coverage=COVERAGE)
    others = {}
    for name, middle in (("pressure_pa", 2.07e6), ("contraction_ratio", 1.89), ("flow_kg_s", 28.0), ("mixture_ratio", 5.0), ("hydrogen_area_m2", 2.98e-3)):
        found, uncertain, left = least_squares([bore, [log(row[name] / middle) for _, row in firings]], velocity)
        others[name] = {"exponent": found[2], "standard_error": uncertain[2], "scatter": left}
    inside = {name: [min(row[name] for _, row in firings), max(row[name] for _, row in firings)] for name in ("bore_m", "pressure_pa", "contraction_ratio", "mixture_ratio", "hydrogen_area_m2", "velocity_m_s")}
    return {"about": "Written by scripts/screech_rule.py from validation/nasa_screech/data/tests.json.", "transitions": len(firings), "injectors_and_operating_points": len({name for name, _ in firings}),
            "bore_m": BORE, "velocity_m_s": exp(constant), "exponent": slope, "exponent_standard_error": errors[1], "scatter": scatter,
            "coverage": COVERAGE, "factor": {"median": factor.median, "lower": factor.lower, "upper": factor.upper}, "other_exponents": others, "range": inside, "elements": 421, "chamber_diameter_m": 10.77 * INCH,
            "measured_over_rule": [[item.experiment, item.measured / item.computed] for item in values]}


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=str(__doc__).splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with the stored numbers instead of writing them")
    chosen = parser.parse_args(arguments)
    found = json.loads(json.dumps(study()))
    if chosen.check:
        moved = differences(json.loads(STORED.read_text("utf-8")), found, "tolerance", tolerance=1e-6, floor=1e-6)
        for item in moved[:10]:
            print(item)
        print("The rule follows from the firings." if not moved else "The rule no longer follows from the firings.")
        return 1 if moved else 0
    STORED.write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {STORED.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
