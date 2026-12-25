"""Uniform and layered gas against the tangential modes of the combustor BKD and against published computations.

    PYTHONPATH=src python -m scripts.firing_comparison
    PYTHONPATH=src python -m scripts.firing_comparison --computed
    PYTHONPATH=src python -m scripts.firing_comparison --write

The first form prints the table of firings in ``docs/ACOUSTIC_STABILITY.md``, the second the comparison
with published computations. ``--write`` stores the numbers in ``verification/firing_comparison.json``,
from which ``scripts/evidence.py`` writes both tables. The published values and their sources are in
``tests/reference_data/injector_chamber_acoustics.json``.

*Uniform* is a chamber full of hot gas. *Layered* has cold fuel next to burned gas. The length of the
flame is not known before a firing, so the layered model gives a range: flames of 0.3 to 0.7 chamber
lengths. Fits, and what they predict, belong to the declared comparisons ``validation/bkd`` and
``validation/cvrc``.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path

from rocket_propulsion.api.routes import dispatch_calculation
from validation.bkd import comparison as bkd

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "tests" / "reference_data" / "injector_chamber_acoustics.json").read_text("utf-8"))
OUTPUT = ROOT / "verification" / "firing_comparison.json"

#: Flame lengths over the chamber length; the ends are a judgement, not a measurement.
FLAME_FRACTIONS = (0.3, 0.4, 0.5, 0.6, 0.7)


@dataclass(frozen=True)
class Comparison:
    """One quantity, its measured values and what the two models say about it.

    ``band`` holds the smallest and the largest value of the layered model over ``FLAME_FRACTIONS``.
    """

    chamber: str
    quantity: str
    unit: str
    measured: tuple[float, ...]
    uniform: float
    band: tuple[float, float]

    @property
    def mean(self) -> float:
        return math.fsum(self.measured) / len(self.measured)


# DLR BKD: 42 coaxial elements, LOX with hydrogen or natural gas.

@cache
def _bkd(point: str, share: float | None, orders: int) -> dict[str, dict]:
    layered = {} if share is None else {
        "gas_profile": "layered", "combustion_length_m": share * bkd.geometry(DATA, point)["chamber_length_m"]}
    return bkd.modes(DATA, point, orders=orders, **layered)


def _models(point: str, orders: int, value: Callable[[dict[str, dict]], float]) -> tuple[float, tuple[float, float]]:
    band = [value(_bkd(point, share, orders)) for share in FLAME_FRACTIONS]
    return value(_bkd(point, None, orders)), (min(band), max(band))


def _ratio(modes: dict[str, dict], order: int) -> float:
    return modes[f"{order + 1}T"]["frequency_hz"] / modes[f"{order}T"]["frequency_hz"]


def comparisons() -> list[Comparison]:
    """Every measured value of the BKD that was found, with both models."""
    rows = [Comparison("BKD, LOX/H2", f"1T at {point}", "Hz", (bkd.measured_frequency(DATA, point),),
                       *_models(point, 1, lambda modes: modes["1T"]["frequency_hz"])) for point in bkd.HYDROGEN]
    ratios, rates = DATA["bkd_frequency_ratios_2013"], DATA["bkd_growth_rates_2017"]
    rows += [Comparison("BKD, LOX/H2", f"frequency ratio {order + 1}T/{order}T", "", (ratios[f"{order + 1}T_over_{order}T"],),
                        *_models("LP1", 4, lambda modes, order=order: _ratio(modes, order))) for order in (1, 2, 3)]
    rows += [Comparison("BKD, LOX/H2", f"growth rate of 1T {place}", "1/s", measured,
                        *_models("LP1", 1, lambda modes: modes["1T"]["growth_rate_s"]))
             for place, measured in (("near LP1", tuple(rates["measured_near_LP1_s"].values())),
                                     ("at LP1, not isolated", (rates["measured_LP1_fokker_planck_s"],)))]
    rows += [Comparison("BKD, LOX/LNG", f"1T in test {point}", "Hz", (bkd.measured_frequency(DATA, point),),
                        *_models(point, 1, lambda modes: modes["1T"]["frequency_hz"])) for point in bkd.NATURAL_GAS]
    return rows


def computed_references() -> list[Comparison]:
    """Chambers for which another computation was published; ``measured`` holds its result."""
    def rows(chamber: str, reference: dict[str, tuple[float, str, str]], length_m: float,
             fields: dict[str, object]) -> list[Comparison]:
        def solve(**choices: object) -> dict[str, dict]:
            result = dispatch_calculation(bkd.ROUTE, {
                **fields, "chamber_length_m": length_m, "combustion_planes": 24, "maximum_tangential_order": 1,
                "maximum_frequency_hz": 14000.0, **choices})
            return {mode["name"]: mode for mode in result["modes"]}

        uniform = solve(propellant_enthalpy="injected")
        spread = [solve(gas_profile="layered", combustion_length_m=share * length_m) for share in FLAME_FRACTIONS]
        found = []
        for quantity, (value, mode, key) in reference.items():
            band = [case[mode][key] for case in spread]
            found.append(Comparison(chamber, quantity, "1/s" if key == "growth_rate_s" else "Hz", (value,),
                                    uniform[mode][key], (min(band), max(band))))
        return found

    shape, euler, simulated = DATA["bkd_2021"], DATA["bkd_growth_rates_2017"], DATA["methane_les_2023"]
    table = []
    for temperature, point in ((113.0, "LP4"), (80.0, "LP3")):
        table += rows("BKD, linearised Euler equations",
                      {f"growth rate of 1T, {temperature:.0f} K hydrogen": (
                          euler["linearized_euler_without_flame_s"][point], "1T", "growth_rate_s")},
                      shape["chamber_length_m"],
                      {"propellant_pair": "LOX_LH2", "fuel_temperature_k": temperature, "chamber_pressure_pa": 8.02e6,
                       "oxidizer_fuel_ratio": 6.0, "chamber_radius_m": 0.5 * shape["chamber_diameter_m"],
                       "contraction_ratio": shape["contraction_ratio"]})
    table += rows("Seven elements, LOX/methane, large-eddy simulation",
                  {"1T": (simulated["simulated_1T_hz"], "1T", "frequency_hz"),
                   "1L": (simulated["simulated_1L_hz"], "1L", "frequency_hz")},
                  simulated["chamber_length_m"],
                  {"propellant_pair": "LOX_CH4", "fuel_temperature_k": simulated["fuel_temperature_k"],
                   "chamber_pressure_pa": simulated["chamber_pressure_pa"],
                   "oxidizer_fuel_ratio": simulated["mixture_ratio"],
                   "chamber_radius_m": 0.5 * simulated["chamber_diameter_m"],
                   "contraction_ratio": simulated["contraction_ratio"]})
    return table


def markdown(rows: Sequence[Comparison], reference: str = "Measured") -> str:
    """The rows as a Markdown table.

    The difference to the mean of the measured values stands in parentheses, for a
    growth rate in 1/s, otherwise in per cent.
    """
    def number(row: Comparison, value: float) -> str:
        return f"{value:.3f}" if not row.unit else f"{value:+.0f}" if row.unit == "1/s" else f"{value:.0f}"

    def difference(row: Comparison, value: float) -> str:
        return f"{value - row.mean:+.0f}" if row.unit == "1/s" else (
            f"{round(100.0 * (value / row.mean - 1.0), 1) + 0.0:+.1f} %")

    lines = [f"| Combustor | Quantity | {reference} | Uniform hot gas | Layered, flame of 0.3 to 0.7 chamber lengths |",
             "|---|---|---|---|---|"]
    for row in rows:
        measured = ", ".join(number(row, value) for value in row.measured) + (f" {row.unit}" if row.unit else "")
        band = (" to ".join(number(row, value) for value in row.band)
                + f" ({' to '.join(difference(row, value) for value in row.band)})")
        lines.append(f"| {row.chamber} | {row.quantity} | {measured} | {number(row, row.uniform)} ({difference(row, row.uniform)}) "
                     f"| {band} |")
    return "\n".join(lines)


def stored() -> dict[str, list[dict[str, object]]]:
    """All rows as they are kept in ``verification/firing_comparison.json``."""
    return json.loads(json.dumps({"firings": [asdict(row) for row in comparisons()],
                                  "computations": [asdict(row) for row in computed_references()]}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--computed", action="store_true", help="print the comparison with published computations")
    choice.add_argument("--write", action="store_true", help=f"store the numbers in {OUTPUT.name}")
    arguments = parser.parse_args()
    # A redirected Windows console has a code page without subscripts.
    sys.stdout.reconfigure(encoding="utf-8")
    if arguments.write:
        OUTPUT.write_text(json.dumps(stored(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    elif arguments.computed:
        print(markdown(computed_references(), "Published result"))
    else:
        print(markdown(comparisons()))


if __name__ == "__main__":
    main()
