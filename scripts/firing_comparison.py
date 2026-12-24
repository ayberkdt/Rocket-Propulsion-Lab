"""Compare the chamber acoustics with combustors that were fired and oscillated.

    PYTHONPATH=src python -m scripts.firing_comparison
    PYTHONPATH=src python -m scripts.firing_comparison --summary
    PYTHONPATH=src python -m scripts.firing_comparison --computed
    PYTHONPATH=src python -m scripts.firing_comparison --write
    PYTHONPATH=src python -m scripts.firing_comparison --calibrate

The first form prints the table of firings in ``docs/ACOUSTIC_STABILITY.md``, the
second the short one of ``README.md``, the third the comparison with published
computations. ``--write`` stores the numbers in ``verification/firing_comparison.json``,
from which ``scripts/evidence.py`` writes these tables. The last form repeats the three
calibrations. The published values and their sources are in
``tests/reference_data/injector_chamber_acoustics.json``.

*Uniform* is a chamber full of hot gas. *Layered* is the workbench with its own
defaults: cold fuel next to burned gas, a flame half as long as the chamber.
Nothing in it was chosen with the measurement in view. The length of the flame is
not known before a firing, so the next column gives the range for flames of 0.3
to 0.7 chamber lengths. *Calibrated* sets a few numbers from a few measured
values, printed in italics, and predicts the others.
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

from rocket_propulsion.acoustics.chamber_modes import AcousticChamber, ChamberMode, chamber_modes
from rocket_propulsion.acoustics.combustion_response import (
    CombinedResponse,
    FixedFlameTemperature,
    InjectionCoupledResponse,
)
from rocket_propulsion.acoustics.gas_profile import UnburnedGas, stratified_flame
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent
from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.injection.gas_post import GasPost, gas_post_stream

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "tests" / "reference_data" / "injector_chamber_acoustics.json").read_text("utf-8"))
OUTPUT = ROOT / "verification" / "firing_comparison.json"
MOLAR_GAS_CONSTANT = 8.314462618

# Results of the calibrations below, kept so that the table needs no fit.
BKD_CALIBRATION = {"combustion_length_m": 0.02703, "sound_speed_factor": 0.8782}
METHANE_CALIBRATION = {"combustion_length_m": 0.2874}
CVRC_CALIBRATION = {"index": 2.268, "lag_s": 0.2556e-3, "temperature_k": 2088.3}
CVRC_CALIBRATED_LENGTHS_M = (0.1651, 0.1397)

#: Flame lengths over the chamber length; the ends are a judgement, not a measurement.
FLAME_FRACTIONS = (0.3, 0.4, 0.5, 0.6, 0.7)


@dataclass(frozen=True)
class Comparison:
    """One quantity, its measured values and what the models say about it.

    ``uniform``, ``layered`` and ``band`` are None for the CVRC, whose response
    has to be calibrated first. ``band`` holds the smallest and the largest value
    of the layered model over ``FLAME_FRACTIONS``. ``used`` tells that the
    calibration used the measured value.
    """

    chamber: str
    quantity: str
    unit: str
    measured: tuple[float, ...]
    uniform: float | None
    layered: float | None
    band: tuple[float, float] | None
    calibrated: float | None
    used: bool = False

    @property
    def mean(self) -> float:
        return math.fsum(self.measured) / len(self.measured)


# DLR BKD: 42 coaxial elements, LOX with hydrogen or methane.

def bkd_modes(point: str, *, orders: int = 1, **choices: object) -> dict[str, dict]:
    """Modes of a BKD firing from the HTTP route, by name.

    ``point`` is LP1, LP4, "77.6 bar" (hydrogen), or C, A (methane). ``choices``
    are further fields of the route; without them the gas is uniform.
    """
    case = DATA["bkd_2021"]
    methane = point in DATA["bkd_methane_2021"]["points"]
    if methane:
        geometry, firing = DATA["bkd_methane_2021"], DATA["bkd_methane_2021"]["points"][point]
        fuel: dict[str, object] = {"propellant_pair": "LOX_CH4", "fuel_state": "vapor"}
    else:
        geometry = case
        firing = case if point == "77.6 bar" else DATA["bkd_load_points"]["points"][point]
        fuel = {"propellant_pair": "LOX_LH2", "fuel_temperature_k": firing["fuel_temperature_k"]}
    radius = 0.5 * geometry["chamber_diameter_m"]
    # The window ends above the highest order asked for, in uniform hot gas.
    top = {1: 13500.0, 2: 21500.0, 4: 38000.0}[orders]
    result = dispatch_calculation("/api/v1/acoustics/chamber-modes", {
        **fuel, "chamber_pressure_pa": firing["chamber_pressure_pa"], "oxidizer_fuel_ratio": firing["mixture_ratio"],
        "chamber_radius_m": radius, "chamber_length_m": geometry["chamber_length_m"],
        "contraction_ratio": geometry["contraction_ratio"], "combustion_planes": 24,
        "maximum_tangential_order": orders, "maximum_frequency_hz": top, **choices})
    return {mode["name"]: mode for mode in result["modes"]}


LAYERED: dict[str, object] = {"gas_profile": "layered"}


@cache
def _bkd(point: str, model: str | float, orders: int) -> dict[str, dict]:
    methane = point in DATA["bkd_methane_2021"]["points"]
    if isinstance(model, float):
        length = DATA["bkd_methane_2021" if methane else "bkd_2021"]["chamber_length_m"]
        return bkd_modes(point, orders=orders, **LAYERED, combustion_length_m=model * length)
    calibration = METHANE_CALIBRATION if methane else BKD_CALIBRATION
    choices = {"uniform": {}, "layered": LAYERED, "calibrated": {**LAYERED, **calibration}}[model]
    return bkd_modes(point, orders=orders, **choices)


def _models(point: str, orders: int, value: Callable[[dict[str, dict]], float],
            ) -> tuple[float, float, tuple[float, float], float]:
    band = [value(_bkd(point, fraction, orders)) for fraction in FLAME_FRACTIONS]
    return (value(_bkd(point, "uniform", orders)), value(_bkd(point, "layered", orders)), (min(band), max(band)),
            value(_bkd(point, "calibrated", orders)))


def _ratio(modes: dict[str, dict], order: int) -> float:
    return modes[f"{order + 1}T"]["frequency_hz"] / modes[f"{order}T"]["frequency_hz"]


# Purdue CVRC: one element, oxidizer-rich gas through a post of variable length.

def cvrc_mode(post_length_m: float, *, index: float, lag_s: float, temperature_k: float, planes: int = 14) -> ChamberMode:
    """Least damped mode near 1L for one length of the oxidizer post."""
    case = DATA["cvrc_2011"]
    given, shares = case["conditions"], case["conditions"]["oxidizer_mass_fractions"]
    pressure, oxidizer, fuel = given["chamber_pressure_pa"], given["oxidizer_flow_kg_s"], given["fuel_flow_kg_s"]
    total, gamma, constant = oxidizer + fuel, given["burned_gamma"], given["burned_gas_constant_j_kg_k"]
    steam = MOLAR_GAS_CONSTANT * (shares["O2"] / 0.031998 + shares["H2O"] / 0.018015)
    hot = given["oxidizer_temperature_k"]
    dense, fast = pressure / (steam * hot), math.sqrt(given["oxidizer_gamma"] * steam * hot)
    methane = pressure / (MOLAR_GAS_CONSTANT / 0.016043 * given["fuel_temperature_k"])
    burned, speed = pressure / (constant * temperature_k), math.sqrt(gamma * constant * temperature_k)
    radius, throat, flame_m = case["chamber_radius_m"], case["throat_radius_m"], case["flame_length_m"]
    flame = stratified_flame(
        burned_density_kg_m3=burned, burned_sound_speed_m_s=speed, position_of=lambda b: flame_m * b, planes=planes,
        unburned=[UnburnedGas(oxidizer / total, dense, fast),
                  UnburnedGas(fuel / total, methane, math.sqrt(1.3 * pressure / methane))])
    nozzle = conical_convergent(throat_radius_m=throat, contraction_ratio=(radius / throat) ** 2, half_angle_deg=30.0,
                                throat_curvature_ratio=1.0, entrance_curvature_ratio=0.8)
    chamber = AcousticChamber(radius, case["chamber_length_m"], speed, burned, gamma, nozzle, flame.combustion,
                              layers=flame.layers)
    element = GasPost(1, post_length_m, math.pi * case["post_radius_m"] ** 2, dense, fast, given["oxidizer_gamma"],
                      oxidizer)
    stream = gas_post_stream(element, flow_share=oxidizer / total, chamber_area_m2=math.pi * radius ** 2,
                             burned_density_kg_m3=burned, time_lag_s=lag_s, interaction_index=index)
    modes = chamber_modes(chamber, tangential_order=0, minimum_frequency_hz=900.0, maximum_frequency_hz=1750.0,
                          response=CombinedResponse((InjectionCoupledResponse((stream,)), FixedFlameTemperature(gamma))))
    return max(modes, key=lambda mode: mode.growth_rate_s)


def cvrc_measured() -> dict[float, tuple[tuple[float, ...], tuple[float, ...]]]:
    """Frequencies and growth rates of the tests at each post length.

    Where the source gives no growth rate, no growth was seen: 0.
    """
    tests: dict[float, list[tuple[float, float]]] = {}
    for test in DATA["cvrc_2011"]["tests"]:
        tests.setdefault(test["post_length_m"], []).append((test["frequency_hz"], test["growth_rate_s"] or 0.0))
    return {length: (tuple(f for f, _ in values), tuple(a for _, a in values)) for length, values in tests.items()}


def _mean(values: Sequence[float]) -> float:
    return math.fsum(values) / len(values)


# The calibrations.

def least_squares(residuals: Callable[[Sequence[float]], list[float]], start: Sequence[float], *, rounds: int = 25,
                  step: float = 1e-3) -> tuple[list[float], float]:
    """Levenberg and Marquardt's method for a few unknowns of order one."""
    x = list(start)
    r = residuals(x)
    cost, damping = math.fsum(v * v for v in r), 1e-3
    for _ in range(rounds):
        columns = []
        for k in range(len(x)):
            moved = residuals([value + step * (k == j) for j, value in enumerate(x)])
            columns.append([(b - a) / step for a, b in zip(r, moved, strict=True)])
        for _ in range(12):
            matrix = [[math.fsum(a * b for a, b in zip(p, q)) * (1.0 + damping * (i == j))
                       for j, q in enumerate(columns)] for i, p in enumerate(columns)]
            change = _solve(matrix, [-math.fsum(a * b for a, b in zip(p, r)) for p in columns])
            trial = [value + d for value, d in zip(x, change)]
            values = residuals(trial)
            new = math.fsum(v * v for v in values)
            if new < cost:
                break
            damping *= 4.0
        else:
            return x, cost
        settled = max(abs(d) for d in change) < 2e-5
        x, r, cost, damping = trial, values, new, damping / 5.0
        if settled:
            return x, cost
    return x, cost


def _solve(matrix: list[list[float]], right: list[float]) -> list[float]:
    size = len(right)
    rows = [[*row, value] for row, value in zip(matrix, right)]
    for k in range(size):
        pivot = max(range(k, size), key=lambda i: abs(rows[i][k]))
        rows[k], rows[pivot] = rows[pivot], rows[k]
        for i in range(k + 1, size):
            factor = rows[i][k] / rows[k][k]
            rows[i] = [a - factor * b for a, b in zip(rows[i], rows[k])]
    x = [0.0] * size
    for k in reversed(range(size)):
        x[k] = (rows[k][size] - math.fsum(rows[k][j] * x[j] for j in range(k + 1, size))) / rows[k][k]
    return x


def calibrate_bkd() -> dict[str, float]:
    """Flame length and sound-speed factor from the 1T frequency of LP1 and the mean ratio 2T/1T."""
    frequency = DATA["bkd_load_points"]["points"]["LP1"]["measured_1T_hz"]
    ratio = DATA["bkd_frequency_ratios_2013"]["2T_over_1T"]

    def residuals(x: Sequence[float]) -> list[float]:
        modes = bkd_modes("LP1", orders=2, **LAYERED, combustion_length_m=0.03 * x[0], sound_speed_factor=x[1])
        return [100.0 * (modes["1T"]["frequency_hz"] / frequency - 1.0), 100.0 * (_ratio(modes, 1) / ratio - 1.0)]

    (length, factor), _ = least_squares(residuals, (1.0, 0.9))
    return {"combustion_length_m": 0.03 * length, "sound_speed_factor": factor}


def calibrate_methane() -> dict[str, float]:
    """Flame length from the 1T frequency of test C."""
    frequency = DATA["bkd_methane_2021"]["points"]["C"]["measured_1T_hz"]

    def residuals(x: Sequence[float]) -> list[float]:
        mode = bkd_modes("C", **LAYERED, combustion_length_m=0.2 * x[0])["1T"]
        return [100.0 * (mode["frequency_hz"] / frequency - 1.0)]

    (length,), _ = least_squares(residuals, (1.0,))
    return {"combustion_length_m": 0.2 * length}


def calibrate_cvrc() -> dict[str, float]:
    """Interaction index, lag and gas temperature from two post lengths; 15 Hz weigh as much as 20 1/s."""
    measured = cvrc_measured()

    def residuals(x: Sequence[float]) -> list[float]:
        values = []
        for length in CVRC_CALIBRATED_LENGTHS_M:
            mode = cvrc_mode(length, index=2.0 * x[0], lag_s=0.25e-3 * x[1], temperature_k=2000.0 * x[2])
            values += [(mode.frequency_hz - _mean(measured[length][0])) / 15.0,
                       (mode.growth_rate_s - _mean(measured[length][1])) / 20.0]
        return values

    (index, lag, temperature), _ = least_squares(residuals, (1.1, 1.0, 1.05))
    return {"index": 2.0 * index, "lag_s": 0.25e-3 * lag, "temperature_k": 2000.0 * temperature}


# The table.

def comparisons() -> list[Comparison]:
    """Every measured value that was found, with the models."""
    hydrogen = {**{name: point["measured_1T_hz"] for name, point in DATA["bkd_load_points"]["points"].items()},
                "77.6 bar": DATA["bkd_2021"]["measured_chamber_1T_hz"]}
    rows = [Comparison("BKD, LOX/H2", f"1T at {point}", "Hz", (measured,),
                       *_models(point, 1, lambda modes: modes["1T"]["frequency_hz"]), used=point == "LP1")
            for point, measured in hydrogen.items()]
    ratios = DATA["bkd_frequency_ratios_2013"]
    rows += [Comparison("BKD, LOX/H2", f"frequency ratio {order + 1}T/{order}T", "", (ratios[f"{order + 1}T_over_{order}T"],),
                        *_models("LP1", 4, lambda modes, order=order: _ratio(modes, order)), used=order == 1)
             for order in (1, 2, 3)]
    rows.append(Comparison("BKD, LOX/H2", "growth rate of 1T near LP1", "1/s",
                           tuple(DATA["bkd_growth_rates_2017"]["measured_near_LP1_s"].values()),
                           *_models("LP1", 1, lambda modes: modes["1T"]["growth_rate_s"])))
    rows.append(Comparison("BKD, LOX/H2", "growth rate of 1T at LP1, not isolated", "1/s",
                           (DATA["bkd_growth_rates_2017"]["measured_LP1_fokker_planck_s"],),
                           *_models("LP1", 1, lambda modes: modes["1T"]["growth_rate_s"])))
    rows += [Comparison("BKD, LOX/LNG", f"1T in test {point}", "Hz", (firing["measured_1T_hz"],),
                        *_models(point, 1, lambda modes: modes["1T"]["frequency_hz"]), used=point == "C")
             for point, firing in DATA["bkd_methane_2021"]["points"].items()]
    for length, (frequencies, rates) in cvrc_measured().items():
        mode, used = cvrc_mode(length, **CVRC_CALIBRATION), length in CVRC_CALIBRATED_LENGTHS_M
        place = f"{1e3 * length:.1f} mm post"
        rows += [Comparison("CVRC, H2O2/CH4", f"1L, {place}", "Hz", frequencies, None, None, None, mode.frequency_hz, used),
                 Comparison("CVRC, H2O2/CH4", f"growth rate, {place}", "1/s", rates, None, None, None, mode.growth_rate_s,
                            used)]
    return rows


def computed_references() -> list[Comparison]:
    """Chambers for which another computation was published; ``measured`` holds its result."""
    def rows(chamber: str, reference: dict[str, tuple[float, str, str]], length_m: float,
             fields: dict[str, object]) -> list[Comparison]:
        def solve(**choices: object) -> dict[str, dict]:
            result = dispatch_calculation("/api/v1/acoustics/chamber-modes", {
                **fields, "chamber_length_m": length_m, "combustion_planes": 24, "maximum_tangential_order": 1,
                "maximum_frequency_hz": 14000.0, **choices})
            return {mode["name"]: mode for mode in result["modes"]}

        uniform, layered = solve(propellant_enthalpy="injected"), solve(**LAYERED)
        spread = [solve(**LAYERED, combustion_length_m=fraction * length_m) for fraction in FLAME_FRACTIONS]
        found = []
        for quantity, (value, mode, key) in reference.items():
            band = [case[mode][key] for case in spread]
            found.append(Comparison(chamber, quantity, "1/s" if key == "growth_rate_s" else "Hz", (value,),
                                    uniform[mode][key], layered[mode][key], (min(band), max(band)), None))
        return found

    bkd, euler, simulated = DATA["bkd_2021"], DATA["bkd_growth_rates_2017"], DATA["methane_les_2023"]
    table = []
    for temperature, point in ((113.0, "LP4"), (80.0, "LP3")):
        table += rows("BKD, linearised Euler equations",
                      {f"growth rate of 1T, {temperature:.0f} K hydrogen": (
                          euler["linearized_euler_without_flame_s"][point], "1T", "growth_rate_s")},
                      bkd["chamber_length_m"],
                      {"propellant_pair": "LOX_LH2", "fuel_temperature_k": temperature, "chamber_pressure_pa": 8.02e6,
                       "oxidizer_fuel_ratio": 6.0, "chamber_radius_m": 0.5 * bkd["chamber_diameter_m"],
                       "contraction_ratio": bkd["contraction_ratio"]})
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

    def cell(row: Comparison, value: float | None, used: bool = False) -> str:
        if value is None:
            return "–"
        text = f"{number(row, value)} ({difference(row, value)})"
        return f"*{text}*" if used else text

    def span(row: Comparison) -> str:
        if row.band is None:
            return "–"
        return " to ".join(number(row, value) for value in row.band) + (
            f" ({' to '.join(difference(row, value) for value in row.band)})")

    calibrated = any(row.calibrated is not None for row in rows)
    head = ["Combustor", "Quantity", reference, "Uniform hot gas", "Layered, flame of 0.5 chamber lengths",
            "Layered, 0.3 to 0.7", *(["Calibrated"] if calibrated else [])]
    lines = [f"| {' | '.join(head)} |", "|---" * len(head) + "|"]
    for row in rows:
        measured = "no growth" if row.measured == (0.0,) else (
            ", ".join(number(row, value) for value in row.measured) + (f" {row.unit}" if row.unit else ""))
        lines.append(f"| {row.chamber} | {row.quantity} | {measured} | {cell(row, row.uniform)} | "
                     f"{cell(row, row.layered)} | {span(row)} |"
                     + (f" {cell(row, row.calibrated, row.used)} |" if calibrated else ""))
    return "\n".join(lines)


def summary(rows: Sequence[Comparison]) -> str:
    """The short table of the README: default settings where they exist, otherwise the predicted values."""
    lines = ["| Fired combustor | Quantity | Measured | Computed | Difference | With flames of 0.3 to 0.7 chamber lengths |",
             "|---|---|---|---|---|---|"]

    def line(combustor: str, quantity: str, chosen: Sequence[Comparison], text: Callable[[float], str], unit: str) -> None:
        computed = [row.calibrated if row.layered is None else row.layered for row in chosen]
        apart = [f"{round(100.0 * (value / row.mean - 1.0)):+d}" for value, row in zip(computed, chosen)]
        measured = ", ".join("–".join(text(value) for value in sorted(row.measured, key=abs)) for row in chosen)
        spread = [100.0 * (value / row.mean - 1.0) for row in chosen if row.band for value in row.band]
        lines.append(f"| {combustor} | {quantity} | {measured}{unit} | {', '.join(map(text, computed))}{unit} | "
                     f"{', '.join(apart)} % | {round(min(spread)):+d} to {round(max(spread)):+d} % |")

    def of(combustor: str, *starts: str) -> list[Comparison]:
        return [row for row in rows if row.chamber == combustor and row.quantity.startswith(starts)]

    def kilohertz(value: float) -> str:
        return f"{1e-3 * value:.2f}"

    line("BKD, LOX/H₂", "first tangential mode, three load points", of("BKD, LOX/H2", "1T"), kilohertz, " kHz")
    line("BKD, LOX/natural gas", "first tangential mode, two tests", of("BKD, LOX/LNG", "1T"), kilohertz, " kHz")
    line("BKD, LOX/H₂", "frequency ratios 2T/1T, 3T/2T, 4T/3T", of("BKD, LOX/H2", "frequency ratio"),
         lambda value: f"{value:.3f}", "")
    line("BKD, LOX/H₂", "decay rate of the first tangential mode, load point like LP1", of("BKD, LOX/H2", "growth rate of 1T near"),
         lambda value: f"{abs(value):.0f}", " 1/s")
    line("BKD, LOX/H₂", "the same at LP1, where the mode is not isolated", of("BKD, LOX/H2", "growth rate of 1T at"),
         lambda value: f"{abs(value):.0f}", " 1/s")
    for row in of("CVRC, H2O2/CH4", "growth rate"):
        if not row.used:
            measured = "none seen" if row.measured == (0.0,) else (
                "–".join(f"{value:.0f}" for value in sorted(row.measured)) + " 1/s")
            lines.append(f"| CVRC, H₂O₂/CH₄ | {row.quantity} (predicted) | {measured} | {row.calibrated:.0f} 1/s | "
                         f"{row.calibrated - row.mean:+.0f} 1/s | – |")
    return "\n".join(lines)


def stored() -> dict[str, list[dict[str, object]]]:
    """All rows as they are kept in ``verification/firing_comparison.json``."""
    return json.loads(json.dumps({"firings": [asdict(row) for row in comparisons()],
                                  "computations": [asdict(row) for row in computed_references()]}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--calibrate", action="store_true", help="repeat the calibrations and print their results")
    choice.add_argument("--summary", action="store_true", help="print the short table of the README")
    choice.add_argument("--computed", action="store_true", help="print the comparison with published computations")
    choice.add_argument("--write", action="store_true", help=f"store the numbers in {OUTPUT.name}")
    arguments = parser.parse_args()
    # A redirected Windows console has a code page without subscripts.
    sys.stdout.reconfigure(encoding="utf-8")
    if arguments.summary:
        print(summary(comparisons()))
    elif arguments.write:
        OUTPUT.write_text(json.dumps(stored(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    elif arguments.computed:
        print(markdown(computed_references(), "Published result"))
    elif arguments.calibrate:
        for name, calibrate in (("BKD, hydrogen", calibrate_bkd), ("BKD, methane", calibrate_methane),
                                ("CVRC", calibrate_cvrc)):
            print(name, {key: float(f"{value:.5g}") for key, value in calibrate().items()})
    else:
        print(markdown(comparisons()))


if __name__ == "__main__":
    main()
