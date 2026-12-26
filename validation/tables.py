"""Tables of the reports, written from the stored results by ``scripts/evidence.py``."""

from __future__ import annotations

import json
import math
import statistics
from collections.abc import Callable, Iterable, Mapping
from itertools import pairwise
from types import MappingProxyType
from typing import Any, NamedTuple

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


def listed() -> str:
    """Every case with its title, the state of its measurement errors, its fits and its outcomes."""
    lines: list[tuple[object, ...]] = []
    for case in protocol.cases():
        text = protocol.declaration(case)
        stated = [item["measurement_uncertainty"]["status"] == "stated" for item in text["quantities"]]
        fits = [split for split in text["splits"] if split["fitted"] != "nothing"]
        lines.append((f"[{case}]({case}/REPORT.md)", text["title"], text["revision"],
                      "all" if all(stated) else "some" if any(stated) else "none", "yes" if fits else "no",
                      outcomes(result(case)["rows"])))
    return table(("Case", "What was measured", "Revision of the declaration", "Errors stated by the source", "Fits", "Rows"), lines)


def counted() -> str:
    """Number of cases."""
    return str(len(protocol.cases()))


class _Line(NamedTuple):
    """Line of the short table: which rows of a case it shows and how it names them."""

    case: str
    label: str
    quantity: str
    #: Groups of rows; None for all.
    groups: tuple[str, ...] | None = None
    #: Choices of fitted values; None for every one that predicts.
    splits: tuple[str, ...] | None = None
    #: Input that nobody knows.
    unknown: str = ""
    #: Further conditions of the rows.
    where: Mapping[str, str] = MappingProxyType({})


#: Models of the lines that name none.
_USUAL = ("", "bartz", "contour_flow", "homogeneous equilibrium", "mixing_length", "equilibrium")
_SUMMARY = (
    _Line("bkd", "First tangential mode of a combustor with LOX and hydrogen, three firings", "frequency of 1T", ("hydrogen",),
          ("nothing fitted",), "length of the flame"),
    _Line("bkd", "The same with natural gas, two firings", "frequency of 1T", ("natural gas",), ("nothing fitted",), "length of the flame"),
    _Line("bkd", "The same five firings, length of the flame from one other firing", "frequency of 1T", None,
          ("flame from LP1", "flame from LP4", "flame from 77.6 bar", "flame from test C", "flame from test A")),
    _Line("bkd", "Ratios of its higher tangential modes", "frequency ratio", None, ("nothing fitted",), "length of the flame"),
    _Line("cvrc", "Frequency of a combustor with one element, at lengths of the post that were not fitted", "frequency of 1L",
          unknown="ten choices of the fitted lengths"),
    _Line("cvrc", "Growth rate of its oscillation there, related to 250 1/s", "growth rate of 1L", unknown="ten choices of the fitted lengths"),
    _Line("cvrc_limit_cycle", "Amplitude of its oscillation in the end, gas dynamics alone", "limit-cycle amplitude of 1L", where={"model": "measured growth rate"}),
    _Line("cvrc_limit_cycle", "The same, burning rate that cannot become negative, chosen after the first result", "limit-cycle amplitude of 1L",
          where={"model": "measured growth rate, burning rate not below zero"}),
    _Line("nasa_screech", "Hydrogen temperature at which an engine with 421 coaxial elements begins to screech, chamber model with the constants of one injector",
          "hydrogen temperature at the transition", ("injectors",), ("reference injector",), where={"model": "chamber"}),
    _Line("nasa_screech_elements", "Hydrogen velocity there for injectors with 157 to 992 elements, rule from that engine", "hydrogen velocity at the transition", ("usual elements",),
          unknown="injector that is not among those of the rule", where={"model": "bore"}),
    _Line("supersonic_hydrogen_flame", "Mean temperature in a supersonic flame of hydrogen in hot air, steady flamelets with a presumed distribution of the mixture", "mean temperature", ("flame",),
          unknown="scalar dissipation rate", where={"model": "flamelet"}),
    _Line("supersonic_hydrogen_flame", "The same, flamelets in time from the measured state in front of the flame, chosen after the first result", "mean temperature", ("flame",),
          unknown="cause of the hydroxyl in the air", where={"model": "flamelet in time"}),
    _Line("rl10_engine", "A whole expander engine, RL10A-3-3A, at five operating points, from the characteristics of its parts: chamber pressure", "chamber pressure", where={"model": "layer"}),
    _Line("rl10_engine", "Its temperature in front of the turbine", "turbine inlet temperature", where={"model": "layer"}),
    _Line("rl10_engine", "Its speed", "oxygen pump speed", where={"model": "layer"}),
    _Line("rl10_engine", "Pressure behind its fuel pump", "fuel pump discharge pressure", where={"model": "layer"}),
    _Line("cold_absorber", "Modes of a cold cylinder with 42 tubes, without a flame", "frequency", None, ("plates from 0.70",),
          "end correction of the tubes"),
    _Line("ct57", "Resistance of a liner of narrow tubes", "resistance", None, ("dimensions of 2005",), "temperature of the air"),
    _Line("jpl_nozzle", "Heat load of a nozzle with heated air, turbulent flow, formula of Bartz", "heat_load", ("turbulent",)),
    _Line("jpl_nozzle_layer", "The same, boundary layer with the declared closure", "heat_load", ("turbulent",)),
    _Line("jpl_nozzle_layer", "The same, boundary layer with the default closure, chosen later", "heat_load", ("turbulent",),
          where={"model": "two_layer_wall"}),
    _Line("jpl_nozzle", "Pressure on its wall behind the throat, marched flow", "wall_pressure"),
    _Line("nasa_heat_sink", "Film coefficient in a chamber with LOX and hydrogen, cylinder, formula of Bartz", "film coefficient", ("chamber",),
          unknown="wall between the plugs"),
    _Line("nasa_heat_sink", "The same at the throat", "film coefficient", ("throat",), unknown="wall between the plugs"),
    _Line("nasa_heat_sink_layer", "Boundary layer with the declared closure, cylinder", "film coefficient", ("chamber",)),
    _Line("nasa_heat_sink_layer", "The same at the throat", "film coefficient", ("throat",)),
    _Line("nasa_heat_sink_layer", "Boundary layer with the default closure, chosen later, cylinder", "film coefficient", ("chamber",),
          where={"model": "two_layer_wall"}),
    _Line("nasa_heat_sink_layer", "The same at the throat", "film coefficient", ("throat",), where={"model": "two_layer_wall"}),
    _Line("nasa_plug_chamber", "Heat flux in a second such chamber with a very cold wall, better one of two declared closures", "heat flux",
          ("chamber", "convergent", "throat", "divergent"), where={"model": "two_layer", "origin": "injector face"}),
    _Line("nasa_plug_chamber", "The same, default closure, chosen after this result", "heat flux",
          ("chamber", "convergent", "throat", "divergent"), where={"model": "two_layer_wall", "origin": "injector face"}),
    _Line("coaxial_flame", "Length of the flame of one element with LOX and hydrogen", "flame length", ("hydrogen",),
          unknown="constant of the length"),
    _Line("coaxial_flame", "The same with natural gas, shortened by oscillations", "flame length", ("natural gas",),
          unknown="constant of the length"),
    _Line("coaxial_flame", "First tangential mode of BKD with the computed flame", "frequency of 1T", unknown="constant of the length"),
    _Line("nasa_dump_cooled", "Heat load of a dump-cooled engine with LOX and hydrogen", "heat load", unknown="wall temperature"),
    _Line("kit_water", "Pressure drop of a heated water tube", "pressure drop", unknown="heating power"),
    _Line("kit_water", "Its wall temperature, related to the excess over the water", "wall temperature", unknown="heating power"),
    _Line("cryogenic_choked_flow", "Critical flow of nitrogen, methane, hydrogen and oxygen through venturis, recommended model", "critical mass flux",
          unknown="nozzle coefficient and inlet state", where={"model": "recommended"}),
    _Line("cryogenic_choked_flow", "Its throat pressure", "throat pressure over stagnation pressure", unknown="inlet state", where={"model": "recommended"}),
    _Line("lng_density", "Density of liquid blends of methane, ethane, propane and nitrogen, 95 to 140 K", "liquid density", where={"model": "mixture"}),
    _Line("lng_density", "Blends with at least 60 % methane, taken for pure methane", "liquid density", where={"model": "methane alone"}),
    _Line("cooled_cylinder_life", "Firings that a cooled cylinder survives, copper, NARloy-Z and Amzirc", "cycles to failure",
          unknown="temperature drop, pressure difference and back side", where={"model": "rule"}),
    _Line("nitrous_oxide", "Critical flow of nitrous oxide, equilibrium model", "critical mass flow",
          unknown="supply and discharge coefficient"),
    _Line("nitrous_oxide", "Its critical pressure drop", "critical pressure drop", unknown="supply and discharge coefficient"),
)


def summary() -> str:
    """One line for each measured quantity, with the range of the prediction over what nobody knows."""
    lines: list[tuple[object, ...]] = []
    for line in _SUMMARY:
        def shown(row: dict[str, Any], line: _Line = line) -> bool:
            at = row["condition"]
            return (row["quantity"] == line.quantity and row["outcome"] != "fitted" and (line.groups is None or at.get("group") in line.groups)
                    and (line.splits is None or row.get("split", "all") in line.splits)
                    and all(at.get(name) == value for name, value in line.where.items())
                    and ("model" in line.where or at.get("model", "") in _USUAL))

        rows = [row for row in result(line.case)["rows"] if shown(row)]
        ends = [(value - row["measured"]) / (row.get("scale") or abs(row["measured"]))
                for row in rows for value in row.get("band", (row["computed"],))]
        middle = statistics.median(row["relative_difference"] for row in rows)
        points = len({json.dumps(row["condition"], sort_keys=True) for row in rows})
        declared = next(item for item in protocol.declaration(line.case)["quantities"] if item["name"] == line.quantity)
        lines.append((f"{line.label} [↗](validation/{line.case}/REPORT.md)", points, line.unknown,
                      f"{percent(middle)} ({percent(min(ends))} … {percent(max(ends))})",
                      {"stated": "yes", "not_stated": "no"}[declared["measurement_uncertainty"]["status"]],
                      outcomes(rows) if len(kinds := {row["outcome"] for row in rows}) > 1 else OUTCOMES[kinds.pop()]))
    return table(("Measured quantity", "Values", "Varied because nobody knows it", "Computed against measured, %, median (range)",
                  "Error of the source stated", "Outcome"), lines)


# Choked flow of cryogens.

def _choked(quantity: str, **where: Any) -> list[dict[str, Any]]:
    return [row for row in result("cryogenic_choked_flow")["rows"] if row["quantity"] == quantity
            and all(row["condition"][name] == value for name, value in where.items())]


def choked_flow_by_fluid() -> str:
    """Mass flux of every fluid with both limits of the model, and the declared limit."""
    declared = result("cryogenic_choked_flow")["extra"]["declared_limit"]
    lines: list[tuple[object, ...]] = []
    for fluid in ("nitrogen", "methane", "hydrogen", "oxygen"):
        for limit, label in (("delayed_boiling", "delayed boiling, below the critical temperature"), ("equilibrium", "equilibrium, above it")):
            rows = _choked("critical mass flux", fluid=fluid, model="recommended", limit=limit)
            if rows:
                found = declared[fluid]
                lines.append((fluid, label, len(rows), spread([row["relative_difference"] for row in rows]), outcomes(rows),
                              f"{found['within_the_limit']} of {found['runs']}: {'yes' if found['holds'] else '**no**'}" if limit == "delayed_boiling" else ""))
    return table(("Fluid", "Model", "Runs", "Computed against measured flux, %", "Outcome", "Within 10 %, at least 95 % of the runs"), lines)


def choked_flow_by_saturation() -> str:
    """Flux and throat pressure of the liquids over the closeness to saturation."""
    limits = (0.0, 0.2, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0)
    lines: list[tuple[object, ...]] = []
    for low, high in pairwise(limits):
        def inside(row: dict[str, Any], low: float = low, high: float = high) -> bool:
            return low <= row["condition"]["saturation_over_inlet_pressure"] < high

        flux = {model: [row["relative_difference"] for row in _choked("critical mass flux", model=model, limit=limit) if inside(row)]
                for model, limit in (("recommended", "delayed_boiling"), ("homogeneous equilibrium", "equilibrium"))}
        throat = [row["relative_difference"] for row in _choked("throat pressure over stagnation pressure", limit="delayed_boiling") if inside(row)]
        lines.append((f"{low:g} to {high:g}", len(flux["recommended"]), spread(flux["recommended"]), spread(flux["homogeneous equilibrium"]), spread(throat)))
    return table(("Saturation pressure over inlet pressure", "Runs", "Flux with delayed boiling, %", "Flux with equilibrium, %", "Throat pressure, %"), lines)


# Fired cylinders.

def cylinder_lives() -> str:
    """Measured and calculated life of every cylinder."""
    found: dict[int, dict[str, dict[str, Any]]] = {}
    for row in result("cooled_cylinder_life")["rows"]:
        found.setdefault(row["condition"]["cylinder"], {})[row["condition"]["model"]] = row
    names = {"ofhc_copper": "copper", "amzirc_half_hard": "Amzirc", "narloy_z": "NARloy-Z"}
    lines: list[tuple[object, ...]] = []
    for number, rows in found.items():
        rule = rows["rule"]
        at, low, high = rule["condition"], *rule["band"]
        measured = f"{rule['measured']:.0f}" if at["failed"] else f"over {rule['measured']:.0f}"
        lines.append((number, names[at["metal"]], f"{at['hot_side_k']:.0f}", f"{at['range_k']:.0f}", measured, f"{rule['computed']:.0f} ({low:.0f} … {high:.0f})",
                      f"{rule['computed'] / rule['measured']:.2f}", f"{rows['necking']['computed']:.0f}", f"{rows['fatigue']['computed']:.0f}"))
    return table(("Cylinder", "Metal", "Hot side, K", "Range of the difference, K", "Cycles to failure", "Rule (band)", "Rule over measured", "Necking", "Fatigue, thinning stops"), lines)


# Liquid blends.

def blend_densities() -> str:
    """Density of every blend with the mixture model and as methane, and its bubble pressure."""
    series = json.loads((protocol.FOLDER / "lng_density" / "data" / "densities.json").read_text("utf-8"))["series"]
    rows = result("lng_density")["rows"]
    lines: list[tuple[object, ...]] = []
    for item in series:
        def of(quantity: str, model: str, name: str = item["name"]) -> list[float]:
            return [100.0 * row["relative_difference"] for row in rows if row["quantity"] == quantity and row["condition"]["model"] == model and row["condition"]["blend"] == name]

        def shown(values: list[float], digits: int) -> str:
            return f"{statistics.median(values):+.{digits}f} ({min(values):+.{digits}f} … {max(values):+.{digits}f})" if values else ""

        formulas = {"methane": "CH₄", "ethane": "C₂H₆", "propane": "C₃H₈", "nitrogen": "N₂"}
        blend = ", ".join(f"{value:.3g} {formulas[name]}" for name, value in sorted(item["composition"].items(), key=lambda pair: -pair[1]))
        temperatures = [row[0] for row in item["rows"]]
        lines.append((blend, f"{min(temperatures):.0f} to {max(temperatures):.0f}", shown(of("liquid density", "mixture"), 2), shown(of("liquid density", "methane alone"), 1),
                      shown(of("bubble pressure", "mixture"), 1)))
    return table(("Mole fractions", "K", "Density, %", "Density as methane, %", "Bubble pressure, %"), lines)


# Limit cycles of CVRC.

def limit_cycles() -> str:
    """Measured amplitude, three calculated ones over it, and what steepening can take from the growth at the measured amplitude."""
    case = json.loads((protocol.ROOT / "tests" / "reference_data" / "injector_chamber_acoustics.json").read_text("utf-8"))["cvrc_2011"]
    stored = result("cvrc_limit_cycle")
    inputs = json.loads((protocol.FOLDER / "cvrc_limit_cycle" / "declaration.json").read_text("utf-8"))["inputs"]
    mean, gamma, seen = case["conditions"]["chamber_pressure_pa"], case["conditions"]["burned_gamma"], math.cos(math.pi * inputs["sensor_m"] / case["chamber_length_m"])
    lines: list[tuple[object, ...]] = []
    for number, test in enumerate(case["tests"], 1):
        rows = {row["condition"]["model"]: row["computed"] / row["measured"] for row in stored["rows"] if row["condition"]["row"] == number}
        if test["growth_rate_s"] is None:
            continue
        modes = stored["extra"]["modes"][f"{1e3 * test['post_length_m']:.1f} mm, row {number}"]
        first, second = modes["frequencies_hz"][:2]
        amplitude, steepening = 1e3 * test["limit_cycle_kpa"] / (mean * seen), (gamma + 1.0) * 2.0 * math.pi * test["frequency_hz"] / (8.0 * gamma)
        damping, detuning = -modes["growth_rates_1_s"][1], 2.0 * math.pi * (second - 2.0 * first)
        taken = (steepening * amplitude) ** 2 * damping / (damping ** 2 + detuning ** 2)
        lines.append((f"{1e3 * test['post_length_m']:.1f}", f"{test['growth_rate_s']:.0f}", f"{test['limit_cycle_kpa']:.0f}",
                      *(f"{rows[name]:.2f}" if name in rows else "none" for name in ("measured growth rate", "calculated growth rate", "measured growth rate, burning rate not below zero")),
                      f"{100.0 * taken / test['growth_rate_s']:.0f}", f"{modes['response_of_the_burning_rate']:.1f}"))
    return table(("Post, mm", "Growth rate, 1/s", "Amplitude, kPa", "Gas dynamics alone", "Growth rate calculated too", "Burning rate not below zero", "Growth that steepening takes, %", "Response of the burning rate"), lines)


# Screech of NASA's engine with coaxial elements.

SCREECH_MODELS = ("velocity ratio", "correlation", "feed coupling", "chamber")
SCREECH_RULES = {"bore": "bore of the oxygen tube", "oxygen area": "area of all oxygen tubes", "velocity ratio": "velocity ratio", "correlation": "correlation"}


def screech_models() -> str:
    """How many unseen transitions each model gives within 20 %, and how many firings without a transition lie on its right side."""
    extra = result("nasa_screech")["extra"]
    lines: list[tuple[object, ...]] = []
    for name in SCREECH_MODELS:
        within, right = extra["within_the_limit"][name], extra["right_side"][name]
        lines.append((name, *(f"{within[key]['within']} of {within[key]['of']}" for key in ("injectors", "operating points", "injectors, constants from all others")), f"{right['right']} of {right['of']}"))
    return table(("Model", "Constants from one injector: other injectors", "The same injector at other pressures and contraction ratios", "Constants from all injectors but the one asked for",
                  "Firings without a transition on the right side"), lines)


def screech_injectors() -> str:
    """Measured transition of every injector and operating point, and the median of computed over measured for each model with the constants of one injector."""
    lines: dict[tuple[str, str], dict[str, list[float]]] = {}
    for row in result("nasa_screech")["rows"]:
        if row["split"] == "reference injector":
            found = lines.setdefault((row["condition"]["group"], row["condition"]["injector"]), {name: [] for name in ("measured", *SCREECH_MODELS)})
            found[row["condition"]["model"]].append(row["computed"] / row["measured"])
            if row["condition"]["model"] == SCREECH_MODELS[0]:
                found["measured"].append(row["measured"])
    return table(("Injector: oxygen bore / hydrogen bore, or contraction ratio", "Transitions", "Hydrogen temperature, K", *SCREECH_MODELS),
                 [(name, len(found["measured"]), f"{min(found['measured']):.0f} to {max(found['measured']):.0f}", *(f"{statistics.median(found[model]):.2f}" for model in SCREECH_MODELS))
                  for (_, name), found in lines.items()])


def _screech_elements() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    stored = result("nasa_screech_elements")
    return stored, stored["rows"]


def screech_series() -> str:
    """Measured velocity of the hydrogen over the one that each rule gives, for usual elements of other injector series."""
    lines: dict[tuple[str, int], dict[str, list[float]]] = {}
    for row in _screech_elements()[1]:
        where = row["condition"]
        if where["group"] == "usual elements":
            found = lines.setdefault((where["report"], where["elements"]), {name: [] for name in ("measured", *SCREECH_RULES)})
            found[where["model"]].append(row["measured"] / row["computed"])
            if where["model"] == "bore":
                found["measured"].append(row["measured"])
    return table(("Injectors", "Transitions", "Hydrogen velocity, m/s", *(f"Measured over rule: {name}" for name in SCREECH_RULES.values())),
                 [(f"{elements} elements, {report}", len(found["measured"]), f"{min(found['measured']):.0f} to {max(found['measured']):.0f}" if len(found["measured"]) > 1 else f"{found['measured'][0]:.0f}",
                   *(f"{min(found[name]):.2f} to {max(found[name]):.2f}" if len(found[name]) > 1 else f"{found[name][0]:.2f}" for name in SCREECH_RULES)) for (report, elements), found in lines.items()])


def screech_details() -> str:
    """Transition of injectors that differ in one detail of the element."""
    firings = json.loads((protocol.FOLDER / "nasa_screech_elements" / "data" / "firings.json").read_text("utf-8"))["reports"][0]["rows"]
    velocity = {row["condition"]["configuration"]: row["measured"] for row in _screech_elements()[1] if row["condition"]["report"] == "NASA TM X-2982"}
    return table(("Injector", "Hydrogen temperature, K", "Hydrogen velocity, m/s"),
                 [(row["configuration"], f"{row['hydrogen_temperature_k']:.1f}" if row["outcome"] == "transition" else f"stable at {row['hydrogen_temperature_k']:.1f}",
                   f"{velocity[row['configuration']]:.0f}" if row["outcome"] == "transition" else "–") for row in firings])


def screech_new_series() -> str:
    """Range that holds 90 % of new injectors: of the same series, and of another one."""
    extra = _screech_elements()[0]["extra"]
    same = f"{extra['range'][0]:.2f} to {extra['range'][1]:.2f}"
    return table(("Rule over the", "Measured over rule, new injector of the same series", "Injector of another series"),
                 [(SCREECH_RULES[name], same, f"{found['lower']:.2f} to {found['upper']:.1f}") for name, found in extra["factor_for_a_new_series"].items()])


# Supersonic flame.

FLAME_MODELS = {"mixed": "unreacted mixture", "equilibrium": "equilibrium", "flamelet": "steady flamelet", "flamelet in time": "flamelet in time", "flamelet in time, no radicals": "the same without hydroxyl in the air",
                "mixed, no fluctuation": "unreacted mixture, no fluctuation", "equilibrium, no fluctuation": "equilibrium, no fluctuation"}
FLAME_GROUPS = {"mixed": "in front of the flame", "flame base": "its base", "flame": "in the flame", "ambient air": "ambient air has come in"}


ENGINE_MODELS = {"layer": "boundary layer", "formula": "Bartz's formula"}


def engine_points() -> str:
    """Smallest and largest relative difference of every measured quantity over the five points."""
    found, limits = result("rl10_engine"), protocol.declaration("rl10_engine")["inputs"]["limits"]
    rows = []
    for item in protocol.declaration("rl10_engine")["quantities"]:
        limit = limits.get(item["name"], limits["other"])
        cells = [item["name"], item["unit"], f"{limit:.0%}"]
        for model in ENGINE_MODELS:
            shares = [row["relative_difference"] for row in found["rows"] if row["quantity"] == item["name"] and row["condition"]["model"] == model]
            cells += [f"{100 * min(shares):+.1f} to {100 * max(shares):+.1f} %", "yes" if max(map(abs, shares)) <= limit else "**no**"]
        rows.append(cells)
    return table(("Measured quantity", "Unit", "Limit", "Calculated with the boundary layer", "Holds", "Calculated with Bartz's formula", "Holds"), rows)


def engine_heat() -> str:
    """Heat into the tubes and temperature in front of the turbine at every point."""
    found, rows = result("rl10_engine"), []
    heat = found["extra"]["heat_w"]
    for point in range(1, 6):
        here = {row["condition"]["model"]: row for row in found["rows"] if row["quantity"] == "turbine inlet temperature" and row["condition"]["point"] == point}
        rows.append((point, here["layer"]["condition"]["mixture_ratio"], f"{here['layer']['measured'] / 1.8:.0f}",
                     *(cell for model in ENGINE_MODELS for cell in (f"{here[model]['computed'] / 1.8:.0f}", f"{heat[f'{model}, point {point}'] / 1e6:.2f}"))))
    return table(("Point", "Mixture ratio", "Measured temperature, K", "Boundary layer, K", "its heat, MW", "Bartz's formula, K", "its heat, MW"), rows)


def engine_jacket() -> str:
    """The quantities that failed, once more with the pressure loss of the tubes that the tests show."""
    found = result("rl10_engine")["extra"]["with_the_measured_jacket_loss"]
    names = ("fuel pump discharge pressure", "venturi inlet pressure", "turbine inlet temperature", "oxygen pump speed", "oxygen pump discharge pressure")
    rows = []
    for model, label in ENGINE_MODELS.items():
        points = [item for name, item in found.items() if name.startswith(model)]
        factors = [item["loss_over_calculated"] for item in points]
        rows.append((label, f"{min(factors):.2f} to {max(factors):.2f}",
                     *(f"{100 * min(shares):+.1f} to {100 * max(shares):+.1f} %" for shares in ([item["relative_difference"][name] for item in points] for name in names))))
    return table(("Heat from", "Measured over calculated loss", *(name.capitalize() for name in names)), rows)


def flame_models() -> str:
    """Places within the limits, by part of the flame and model."""
    found = result("supersonic_hydrogen_flame")["extra"]["within_the_limits"]
    places = {"mixed": "0.85 and 10.8", "flame base": "21.5", "flame": "32.3 and 43.1", "ambient air": "64.7 and 86.1"}
    return table(("x/D", "Part", "State", "Temperature within 10 %", "Water within 0.05"),
                 [(places[group], FLAME_GROUPS[group], label, *(f"{models[name][part]} of {models[name]['places']}" for part in ("temperature", "water")))
                  for group, models in found.items() for name, label in FLAME_MODELS.items() if name in models and ("no fluctuation" not in name or group in ("mixed", "flame"))])


def flame_profile() -> str:
    """Mean temperature across the flame: measured, and with three states."""
    lines: dict[tuple[float, float, float], dict[str, float]] = {}
    for row in result("supersonic_hydrogen_flame")["rows"]:
        where = row["condition"]
        if row["quantity"] == "mean temperature" and where["group"] == "flame":
            lines.setdefault((where["x_over_d"], where["y_over_d"], where["mixture_fraction"]), {"measured": row["measured"]})[where["model"]] = row["computed"]
    shown = ("equilibrium", "flamelet", "flamelet in time", "flamelet in time, no radicals")
    return table(("x/D", "y/D", "Mean mixture fraction", "Measured, K", *(f"{FLAME_MODELS[name][0].upper()}{FLAME_MODELS[name][1:]}, K" for name in shown)),
                 [(x, y, f"{mixture:.4f}", f"{found['measured']:.0f}", *(f"{found[name]:.0f}" for name in shown)) for (x, y, mixture), found in lines.items()])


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


# The same nozzle, boundary layer.

#: Case and model of every way to compute the film coefficient of this nozzle.
_GAS_SIDES = (("jpl_nozzle", "bartz", "Bartz"), ("jpl_nozzle", "pipe_flow", "pipe flow"),
              ("jpl_nozzle_layer", "mixing_length", "**layer, mixing length**"),
              ("jpl_nozzle_layer", "mixing_length_area", "the same, pressure from the area"),
              ("jpl_nozzle_layer", "two_layer", "layer, two layers"),
              ("jpl_nozzle_layer", "two_layer_wall", "layer, two layers, units of the wall"))


def _relative(case: str, quantity: str, model: str, group: str) -> list[dict[str, Any]]:
    return [row for row in result(case)["rows"] if row["quantity"] == quantity and row["condition"].get("model") == model
            and row["condition"].get("group") == group]


def layer_overall() -> str:
    """Film coefficient and heat load of every model against the measurement."""
    lines = []
    for group in ("turbulent", "laminarising"):
        for case, model, name in _GAS_SIDES:
            plugs = [row["relative_difference"] for row in _relative(case, "heat_transfer_coefficient", model, group)]
            loads = [row["relative_difference"] for row in _relative(case, "heat_load", model, group)]
            lines.append((group, name, spread(plugs), percent(statistics.median(map(abs, plugs)), signed=False), spread(loads)))
    return table(("Tests", "Model", "Film coefficient at the plugs, %, median (range)", "Median of the distance, %",
                  "Heat load, %, median (range)"), lines)


def layer_by_plug() -> str:
    """Median difference at every plug, turbulent tests, layer beside Bartz."""
    nozzle = json.loads((protocol.FOLDER / "jpl_nozzle" / "data" / "nozzle.json").read_text("utf-8"))
    both = [_relative(case, "heat_transfer_coefficient", model, "turbulent")
            for case, model in (("jpl_nozzle", "bartz"), ("jpl_nozzle_layer", "mixing_length"))]
    lines = []
    for plug, z, ratio, *_ in nozzle["plugs"]:
        found = [[row["relative_difference"] for row in rows if row["condition"]["plug"] == plug] for rows in both]
        if all(found):
            lines.append((plug, f"{z:.3f}", f"{ratio:.2f}", *(spread(values) for values in found)))
    return table(("Plug", "z/L", "A/A*", "Bartz, %", "Layer, %"), lines)


def layer_thicknesses() -> str:
    """Thicknesses and friction at the traverse in front of the nozzle."""
    lines = []
    for quantity, name in (("displacement_thickness", "displacement thickness"), ("energy_thickness", "energy thickness"),
                           ("half_friction_coefficient", "half friction coefficient")):
        for model in ("mixing_length", "two_layer", "two_layer_wall"):
            found = [row["relative_difference"] for group in ("turbulent", "laminarising")
                     for row in _relative("jpl_nozzle_layer", quantity, model, group)]
            if found:
                lines.append((name, model, len(found), spread(found)))
    return table(("Quantity", "Closure", "Tests", "Computed against measured, %, median (range)"), lines)


# Ring of absorbers in cold air.

#: The fit in the middle of the declared lengths; the others move the numbers by less than their spread.
RING_SPLIT = "plates from 0.70"


def _ring(quantity: str, split: str | None = RING_SPLIT) -> list[dict[str, Any]]:
    return [row for row in result("cold_absorber")["rows"] if row["quantity"] == quantity and split in (None, row["split"])
            and row["outcome"] != "fitted"]


def ring_frequencies() -> str:
    """Difference of the frequencies by mode, and the same for the other choices of the fitted point."""
    rows = []
    for group in ("1T-", "2T-", "1R-", "peaks of the spectra"):
        found = [row for row in _ring("frequency") if row["condition"]["group"] == group]
        every = [row["relative_difference"] for row in _ring("frequency", None) if row["condition"]["group"] == group]
        rows.append((group.replace("-", "−"), len(found), spread([row["relative_difference"] for row in found]),
                     f"{percent(min(every))} … {percent(max(every))}",
                     percent(max(row["beyond_band"] for row in found), signed=False)))
    return table(("Mode", "Points", "Computed against measured, %, median (range)", "Range over all three fits, %",
                  "Largest distance from the band, %"), rows)


def ring_decay() -> str:
    """What the tubes add to the decay, measured and computed, thick end plates."""
    stored = result("cold_absorber")
    limits = {(row["condition"]["group"], row["condition"]["length_over_radius"]): row for row in stored["rows"]
              if row["quantity"] == "decay_rate" and row["split"] == RING_SPLIT}
    rows = []
    for item in stored["extra"]["decay_beyond_the_chamber_alone"][RING_SPLIT]:
        if "thin" in item["series"] or item["computed_1_s"] < 5.0:
            continue
        row = limits[f"{item['series']} thick plates", item["length_over_radius"]]
        rows.append((item["series"].replace("-", "−"), f"{item['length_over_radius']:.1f}", f"{row['measured']:.0f}",
                     f"{item['measured_1_s']:.0f}", f"{item['computed_1_s']:.0f}", f"{item['ratio']:.1f}",
                     "in" if row["beyond_band"] == 0.0 else f"{percent(row['beyond_band'], signed=False)} % outside"))
    return table(("Mode", "Tube length / R", "Measured decay rate, 1/s", "of it from the tubes", "Computed for the tubes, 1/s",
                  "Measured over computed", "Band"), rows)


def ring_decay_summary() -> str:
    """Median ratio of measured to computed decay of the tubes, by mode."""
    items = [item for item in result("cold_absorber")["extra"]["decay_beyond_the_chamber_alone"][RING_SPLIT]
             if item["computed_1_s"] >= 5.0]
    rows = []
    for series, label in (("1T-", "1T−"), ("1T- thin plates", "1T−, thin end plates"), ("1T+", "1T+"), ("2T-", "2T−"), ("2T+", "2T+")):
        ratios = [item["ratio"] for item in items if item["series"] == series]
        rows.append((label, len(ratios), f"{statistics.median(ratios):.2f}", f"{min(ratios):.2f} … {max(ratios):.2f}"))
    return table(("Mode", "Points", "Measured over computed decay of the tubes, median", "Range"), rows)


# Liner of narrow tubes.

def liner_impedance() -> str:
    """Measured impedance of both codes and the computed one for the three choices of the dimensions."""
    rows = []
    stored = [row for row in result("ct57")["rows"]]
    splits = list(dict.fromkeys(row["split"] for row in stored))
    for name, sign in (("resistance", "θ"), ("reactance", "χ")):
        for frequency in sorted({row["condition"]["frequency_hz"] for row in stored}):
            found = {(row["condition"]["group"], row["split"]): row for row in stored if row["quantity"] == name
                     and row["condition"]["frequency_hz"] == frequency}
            rows.append((f"{frequency} Hz, {sign}", *(f"{found[code, splits[0]]['measured']:.2f}" for code in ("2D-FEM", "Q3D-FEM")),
                         *(f"{found['2D-FEM', split]['computed'] + 0.0:.2f}" for split in splits)))
    return table(("Frequency", "Measured, first code", "Measured, second code",
                  *(f"Computed, {split}" for split in splits)), rows).replace("-0.00", "0.00")


# Combustor BKD.

def _by_split(case: str) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in result(case)["rows"]:
        groups.setdefault(row.get("split", "all"), []).append(row)
    return groups


def bkd_unfitted() -> str:
    """Every measured value of the BKD with the range of the prediction."""
    rows = []
    for row in _by_split("bkd")["nothing fitted"]:
        digits = 3 if row["quantity"] == "frequency ratio" else 0
        low, high = row["band"]
        rows.append((f"{row['quantity']}, {row['condition']['firing']}", f"{row['measured']:.{digits}f}",
                     f"{low:.{digits}f} … {high:.{digits}f}",
                     " … ".join(percent((end - row["measured"]) / abs(row["measured"])) for end in (low, high)),
                     "inside" if row["beyond_band"] == 0.0 else f"{percent(row['beyond_band'], signed=False)} % outside"))
    return table(("Quantity", "Measured", "Flame of 0.3 to 0.7 chamber lengths", "Difference, %", "Measured value"), rows)


def bkd_fits() -> str:
    """What each fit of the BKD gives and predicts."""
    stored, groups, lines = result("bkd"), _by_split("bkd"), []
    for split, found in stored["extra"]["calibrations"].items():
        length = found["parameters"]["flame_length_over_chamber_length"]
        error = found["relative_error_for_unit_residuals"]["flame_length_over_chamber_length"]
        predicted = [row for row in groups[split] if row["outcome"] != "fitted"]
        others = [row["relative_difference"] for row in predicted if row["quantity"] == "frequency of 1T"]
        ratios = [row["relative_difference"] for row in predicted if row["quantity"] == "frequency ratio"]
        lines.append((split, f"{length:.2f}", f"± {percent(error, signed=False)}",
                      f"{found['parameters'].get('sound_speed_factor', 1.0):.3f}", f"{found['condition']:.0f}",
                      f"{percent(min(others))} … {percent(max(others))}" if len(others) > 1 else percent(others[0]),
                      f"{percent(min(ratios))} … {percent(max(ratios))}" if ratios else ""))
    return table(("Fit", "Flame over chamber length", "Its error for 1 % in the fitted values, %", "Factor on the sound speed",
                  "Condition number", "1T of the other firings, %", "Ratios that were not fitted, %"), lines)


# Combustor CVRC.

def cvrc_fits() -> str:
    """Parameters and predicted growth rates for every choice of the fitted lengths."""
    stored, groups, lines = result("cvrc"), _by_split("cvrc"), []
    lengths = ("190.5 mm", "165.1 mm", "139.7 mm", "101.6 mm", "95.3 mm")
    for split, found in stored["extra"]["calibrations"].items():
        name = split.removeprefix("fitted to ")
        x = found["parameters"]
        head = (name, f"{x['interaction_index']:.2f}", f"{1e3 * x['lag_s']:.3f}", f"{x['temperature_k']:.0f}",
                f"{found['condition']:.0f}", f"{found['misfit']:.1f}")
        if not found["identified"]:
            lines.append((*head, *(["not identified"] + [""] * (len(lengths) - 1))))
            continue
        rates = {row["condition"]["group"]: (row["computed"], row["outcome"] == "fitted") for row in groups[split]
                 if row["quantity"] == "growth rate of 1L"}
        rates["190.5 mm"] = (found["growth_rate_where_none_was_seen_1_s"], False)
        lines.append((*head, *(f"*{rates[length][0]:.0f}*" if rates[length][1] else f"{rates[length][0]:.0f}" for length in lengths)))
    return table(("Fitted lengths", "Interaction index", "Time lag, ms", "Gas, K", "Condition number", "Misfit",
                  *(f"Growth rate at {length}, 1/s" for length in lengths)), lines)


def cvrc_predictions() -> str:
    """Range of the predictions over all identified fits beside the measured values."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in result("cvrc")["rows"]:
        if row["outcome"] != "fitted":
            groups.setdefault((row["quantity"], row["condition"]["group"]), []).append(row)
    lines = []
    for (quantity, length), rows in sorted(groups.items(), key=lambda item: (item[0][0], -float(item[0][1].split()[0]))):
        measured = sorted({row["measured"] for row in rows})
        computed = [row["computed"] for row in rows]
        unit = "Hz" if quantity.startswith("frequency") else "1/s"
        lines.append((f"{quantity}, {length}", ", ".join(f"{value:.0f}" for value in measured) + f" {unit}",
                      f"{min(computed):.0f} … {max(computed):.0f} {unit}", len({row["split"] for row in rows})))
    return table(("Quantity", "Measured", "Predicted over all fits that did not use it", "Fits"), lines)


# Chambers with hydrogen, NASA.

def heat_sink() -> str:
    """Computed over measured film coefficient by reading."""
    stored, rows = result("nasa_heat_sink"), []
    for place in ("chamber", "throat"):
        for row in stored["rows"]:
            if row["quantity"] != "film coefficient" or row["condition"]["group"] != place:
                continue
            low, high = stored["extra"]["spread_of_the_plugs"][f"{place}, reading {row['condition']['reading']}"]
            rows.append((f"{'cylinder' if place == 'chamber' else place}, reading {row['condition']['reading']}", f"{row['measured']:.2f}",
                         f"{row['computed']:.2f}", f"{row['computed'] / row['measured']:.2f}", f"{percent(low)} … {percent(high)}"))
    return table(("Place", "Measured, kW/(m² K)", "Computed", "Computed over measured", "Plugs against their mean, %"), rows)


def heat_sink_layer() -> str:
    """Constant of the correlation along the wall, computed over measured."""
    rows = [row for row in result("nasa_heat_sink_layer")["rows"] if row["quantity"] == "constant of the correlation"]
    lines = []
    for station in sorted({row["condition"]["station"] for row in rows}):
        found = {row["condition"]["model"]: row for row in rows if row["condition"]["station"] == station}
        lines.append((station, f"{found['equilibrium']['measured']:.4f}",
                      *(f"{found[model]['computed'] / found[model]['measured']:.2f}" for model in (
                          "bartz", "equilibrium", "frozen", "two_layer", "two_layer_wall"))))
    return table(("Station", "Measured constant", "Bartz over measured", "`mixing_length`, equilibrium", "`mixing_length`, frozen", "`two_layer`",
                  "`two_layer_wall`"), lines)


def heat_sink_layer_readings() -> str:
    """Film coefficient of the five readings at two places."""
    lines = []
    for place in ("chamber", "throat"):
        found = {model: {row["condition"]["reading"]: row for row in _relative("nasa_heat_sink_layer", "film coefficient", model, place)}
                 for model in ("equilibrium", "frozen", "two_layer", "two_layer_wall")}
        for reading, row in found["equilibrium"].items():
            lines.append(("cylinder" if place == "chamber" else place, reading, f"{row['measured']:.2f}",
                          *(f"{found[model][reading]['computed'] / row['measured']:.2f}" for model in (
                              "equilibrium", "frozen", "two_layer", "two_layer_wall"))))
    return table(("Place", "Reading", "Measured, kW/(m² K)", "`mixing_length`, equilibrium", "`mixing_length`, frozen", "`two_layer`",
                  "`two_layer_wall`"), lines)


#: Models of the plug-nozzle chamber as (model, place where the layer begins, heading).
_PLUG = (("pipe flow", "none", "Pipe flow"), ("mixing_length", "injector face", "`mixing_length`"), ("two_layer", "injector face", "`two_layer`"),
         ("two_layer", "jump of the heat flux", "`two_layer`, from the jump on"), ("two_layer_wall", "injector face", "`two_layer_wall`"))


def _plug(model: str, origin: str) -> list[dict[str, Any]]:
    return [row for row in result("nasa_plug_chamber")["rows"] if row["condition"]["model"] == model and row["condition"]["origin"] == origin]


def plug_chamber() -> str:
    """Heat flux along the tube, mean of both faceplates."""
    lines = []
    for station in range(1, 23):
        found = [[row for row in _plug(model, origin) if row["condition"]["station"] == station] for model, origin, _ in _PLUG]
        first = found[0]
        mean = statistics.fmean(row["measured"] for row in first)
        lines.append((station, f"{first[0]['condition']['axial_position_cm']:.2f}", first[0]["condition"]["group"], f"{mean:.1f}",
                      *(f"{statistics.fmean(row['computed'] for row in rows) / mean:.2f}" if rows else "" for rows in found)))
    return table(("Station", "x, cm", "Place", "Measured, MW/m²", *(f"{name} over measured" for *_, name in _PLUG)), lines)


def plug_chamber_judged() -> str:
    """The declared numbers: stations 7 to 22 of both faceplates."""
    lines = []
    for model, origin in (("two_layer", "injector face"), ("two_layer", "jump of the heat flux"), ("mixing_length", "injector face"),
                          ("mixing_length", "jump of the heat flux"), ("two_layer_wall", "injector face"), ("two_layer_wall", "jump of the heat flux"),
                          ("pipe flow", "none")):
        found = [row["relative_difference"] for row in _plug(model, origin) if row["condition"]["group"] != "burning"]
        lines.append((f"`{model}`" if "_" in model else model, origin if origin != "none" else "–", len(found), spread(found),
                      percent(statistics.median(map(abs, found)), signed=False)))
    return table(("Model", "The layer begins at", "Values", "Computed against measured, %, median (range)", "Median of the distance, %"), lines)


def layer_closures() -> str:
    """The three closures in a nozzle with heated air and in two chambers with hydrogen and oxygen."""
    tests = {row[0]: row[3] for row in json.loads((protocol.FOLDER / "jpl_nozzle" / "data" / "tests.json").read_text("utf-8"))["tests"]}
    turbulent = {row["condition"]["test"] for row in _relative("jpl_nozzle_layer", "heat_load", "mixing_length", "turbulent")}
    walls = [row[3] / tests[row[0]] for row in json.loads((protocol.FOLDER / "jpl_nozzle" / "data" / "heat_transfer.json").read_text("utf-8"))["rows"]
             if row[3] is not None and row[0] in turbulent]
    sink = json.loads((protocol.FOLDER.parent / "tests" / "reference_data" / "hotfire_tn_d6396.json").read_text("utf-8"))["readings"].values()
    shares = {place: [statistics.fmean(run[place]["wall_k"]) / run[place]["adiabatic_wall_k"] for run in sink] for place in ("chamber", "throat")}
    plug = result("nasa_plug_chamber")
    gas = statistics.fmean(plug["extra"][name]["gas_temperature_k"] for name in ("rigimesh", "platelet"))
    tube = [value / gas for x, *both in json.loads((protocol.FOLDER / "nasa_plug_chamber" / "data" / "measured.json").read_text("utf-8"))[
        "wall_temperature"]["rows"] if x > -5.75 for value in both]

    def line(name: str, wall: list[float], found: Iterable[list[dict[str, Any]]]) -> tuple[str, ...]:
        return (name, f"{min(wall):.2f} … {max(wall):.2f}", *(spread([row["relative_difference"] for row in rows]) for rows in found))

    lines = [line("Nozzle with heated air, heat load", walls, (_relative(case, "heat_load", model, "turbulent") for case, model in (
        ("jpl_nozzle", "bartz"), ("jpl_nozzle_layer", "mixing_length"), ("jpl_nozzle_layer", "two_layer"), ("jpl_nozzle_layer", "two_layer_wall"))))]
    for place, name in (("chamber", "Heat-sink chamber, cylinder"), ("throat", "Heat-sink chamber, throat")):
        lines.append(line(name, shares[place], (_relative(case, "film coefficient", model, place) for case, model in (
            ("nasa_heat_sink", None), ("nasa_heat_sink_layer", "equilibrium"), ("nasa_heat_sink_layer", "two_layer"),
            ("nasa_heat_sink_layer", "two_layer_wall")))))
    for groups, name in ((("chamber",), "Plug-nozzle chamber, cylinder"), (("convergent", "throat"), "Plug-nozzle chamber, convergent part and throat"),
                         (("divergent",), "Plug-nozzle chamber, behind the throat")):
        lines.append(line(name, tube, ([row for row in _plug(model, origin) if row["condition"]["group"] in groups] for model, origin in (
            ("pipe flow", "none"), ("mixing_length", "injector face"), ("two_layer", "injector face"), ("two_layer_wall", "injector face")))))
    return table(("Measurement", "Wall over gas temperature", "Formula (Bartz, pipe flow in the last chamber)", "`mixing_length`", "`two_layer`",
                  "`two_layer_wall`"), lines)


# Coaxial flames.

def flame_lengths() -> str:
    """Computed and measured lengths and frequencies."""
    lines = []
    for row in result("coaxial_flame")["rows"]:
        condition, unit = row["condition"], "mm" if row["quantity"] == "flame length" else "Hz"
        low, high = row["band"]
        lines.append((f"{'BKN' if unit == 'mm' else 'BKD, 1T'}, {condition['firing']}"
                      + (f", light of {condition['light']}" if condition.get("light") == "OH" else ", blue light" if "light" in condition else ""),
                      f"{row['measured']:.0f} {unit}", f"{row['computed']:.0f}", f"{low:.0f} … {high:.0f}",
                      percent(row["relative_difference"]), row.get("note", "")))
        if condition["firing"] == "LNG 3":
            other = result("coaxial_flame")["extra"]["LNG 4"]
            lines.append(("BKN, LNG 4", f"longer than {other['longer_than_mm']:.0f} mm", f"{other['computed_mm']:.0f}", "", "", "longer than the window"))
    return table(("Flame", "Measured", "Computed", "Band", "Difference, %", "Remark"), lines)


def flame_criteria() -> str:
    """The four registered criteria."""
    names = {"lengths inside the band": "BKN: length inside the band", "median difference": "BKN: median of the difference",
             "order of the pairs": "BKN: order of the pairs of load points", "frequency of 1T": "BKD: frequency of 1T"}
    found = result("coaxial_flame")["extra"]["criteria"]
    return table(("Criterion, registered before", "Wanted", "Found", "Met"),
                 [(names[key], item["wanted"], item["found"] if isinstance(item["found"], str) else f"{item['found']:.3g}",
                   "yes" if item["met"] else "**no**") for key, item in found.items()])


def dump_cooled() -> str:
    """Heat load of the three firings."""
    rows = [(row["condition"]["firing"], f"{1e-3 * row['measured']:.0f}", f"{1e-3 * row['computed']:.0f}",
             " … ".join(f"{1e-3 * value:.0f}" for value in row["band"]),
             " … ".join(f"{value / row['measured']:.2f}" for value in row["band"])) for row in result("nasa_dump_cooled")["rows"]]
    return table(("Firing", "Measured, kW", "Computed at 1250 K", "Wall of 1600 to 900 K", "Over the measured load"), rows)


# Heated water tube, KIT.

def water_tube() -> str:
    """Counts and differences of the three quantities."""
    lines = []
    for quantity in ("pressure drop", "outlet temperature", "wall temperature"):
        rows = [row for row in result("kit_water")["rows"] if row["quantity"] == quantity]
        lines.append((quantity, len(rows), spread([row["relative_difference"] for row in rows]), outcomes(rows)))
    return table(("Quantity", "Runs", "Computed against measured, %, median (range)", "Outcome"), lines)


# Nitrous oxide.

def flashing_flow() -> str:
    """Critical flow and pressure drop."""
    lines = []
    for row in result("nitrous_oxide")["rows"]:
        scale, unit = (1e3, "g/s") if row["quantity"] == "critical mass flow" else (1e-5, "bar")
        lines.append((f"{row['quantity']}, {row['condition']['model']}", f"{scale * row['measured']:.1f} ± {scale * row['uncertainty'][0]:.1f} {unit}",
                      f"{scale * row['computed']:.1f}", " … ".join(f"{scale * value:.1f}" for value in row["band"]),
                      OUTCOMES[row["outcome"]] + (f" of at least {percent(row['model_error_at_least'], signed=False)} %"
                                                  if "model_error_at_least" in row else "")))
    return table(("Quantity and model", "Measured", "Computed", "Band", "Outcome"), lines)


SECTIONS: dict[str, Callable[[], str]] = {
    "flame-models": flame_models, "flame-profile": flame_profile,
    "engine-points": engine_points, "engine-heat": engine_heat, "engine-jacket": engine_jacket,
    "screech-models": screech_models, "screech-injectors": screech_injectors, "screech-series": screech_series, "screech-details": screech_details, "screech-new-series": screech_new_series,
    "blend-densities": blend_densities, "limit-cycles": limit_cycles, "cylinder-lives": cylinder_lives, "choked-flow-by-fluid": choked_flow_by_fluid, "choked-flow-by-saturation": choked_flow_by_saturation,
    "validation-cases": listed, "validation-count": counted, "validation-summary": summary, "bkd-unfitted": bkd_unfitted, "bkd-fits": bkd_fits,
    "cvrc-fits": cvrc_fits, "cvrc-predictions": cvrc_predictions, "heat-sink": heat_sink, "dump-cooled": dump_cooled,
    "water-tube": water_tube, "flashing-flow": flashing_flow, "jpl-by-plug": jpl_by_plug, "jpl-by-reynolds": jpl_by_reynolds,
    "jpl-heat-load": jpl_heat_load, "jpl-wall-pressure": jpl_wall_pressure, "layer-overall": layer_overall,
    "layer-by-plug": layer_by_plug, "layer-thicknesses": layer_thicknesses, "heat-sink-layer": heat_sink_layer,
    "heat-sink-layer-readings": heat_sink_layer_readings, "plug-chamber": plug_chamber, "plug-chamber-judged": plug_chamber_judged,
    "layer-closures": layer_closures, "flame-lengths": flame_lengths, "flame-criteria": flame_criteria,
    "jpl-wall-pressure-summary": jpl_wall_pressure_summary, "ring-frequencies": ring_frequencies,
    "ring-decay": ring_decay, "ring-decay-summary": ring_decay_summary, "liner-impedance": liner_impedance,
}
