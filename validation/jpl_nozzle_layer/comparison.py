"""Rows of the comparison of the boundary layer with the cooled nozzle of JPL TR 32-415.

Everything that the comparison may choose stands in ``declaration.json``. The measured tables and their checks are those of
the case ``jpl_nozzle``.
"""

from __future__ import annotations

import statistics
from bisect import bisect_right
from collections.abc import Callable, Mapping
from functools import lru_cache
from math import cos, degrees, log, radians, sin, sqrt, tan
from typing import Any

from rocket_propulsion.heat_transfer.layer_gas import LayerGas, expand, frozen_layer_gas
from rocket_propulsion.heat_transfer.nozzle_layer import (
    LayerEdge,
    NozzleLayer,
    nozzle_edge,
    solve_nozzle_layer,
)

from ..jpl_nozzle.comparison import (
    COEFFICIENT,
    FLUX,
    INCH,
    PSI,
    RANKINE,
    Test,
    _checks,
    _load,
    _tests,
)
from ..protocol import Comparison, Row

TABLES = "../jpl_nozzle/data/"


def wall_shape(nozzle: Mapping[str, Any]) -> tuple[Callable[[float], float], float]:
    """Radius of the drawing over the distance from the inlet, both in inches, and the angle of its convergent cone."""
    throat, inlet_arc, arc = nozzle["throat_radius_in"], nozzle["inlet_arc_radius_in"], nozzle["throat_arc_radius_in"]
    entry, place = throat * sqrt(nozzle["contraction_ratio"]), nozzle["throat_position"] * nozzle["length_in"]
    open_angle = radians(nozzle["divergent_half_angle_deg"])

    def gap(angle: float) -> float:
        """Radius that is left at the throat when both arcs and a cone of this angle fill the length."""
        cone = place - (inlet_arc + arc) * sin(angle)
        return entry - (inlet_arc + arc) * (1.0 - cos(angle)) - cone * tan(angle) - throat

    low, high = radians(20.0), radians(40.0)
    while high - low > 1e-12:
        middle = 0.5 * (low + high)
        low, high = (middle, high) if gap(middle) > 0.0 else (low, middle)
    angle = 0.5 * (low + high)

    def radius(x: float) -> float:
        if x <= 0.0:
            return entry
        if x < inlet_arc * sin(angle):
            return entry - inlet_arc + sqrt(inlet_arc**2 - x * x)
        if x < place - arc * sin(angle):
            return entry - inlet_arc * (1.0 - cos(angle)) - (x - inlet_arc * sin(angle)) * tan(angle)
        if x < place + arc * sin(open_angle):
            return throat + arc - sqrt(arc**2 - (x - place) ** 2)
        return throat + arc * (1.0 - cos(open_angle)) + (x - place - arc * sin(open_angle)) * tan(open_angle)

    return radius, angle


def _interpolation(points: list[tuple[float, float]]) -> Callable[[float], float]:
    """Linear between the points, constant beyond them."""
    xs = [x for x, _ in points]

    def at(x: float) -> float:
        k = bisect_right(xs, x)
        if k == 0:
            return points[0][1]
        if k == len(points):
            return points[-1][1]
        (xa, a), (xb, b) = points[k - 1], points[k]
        return a + (b - a) * (x - xa) / (xb - xa)

    return at


class Nozzle:
    """The nozzle of the report with everything that its tests share."""

    def __init__(self, text: Mapping[str, Any], data: Mapping[str, Any]) -> None:
        self.text, self.shape = text, data[TABLES + "nozzle.json"]
        self.radius, _ = wall_shape(self.shape)
        self.plugs = {name: (z, ratio) for name, z, ratio, *_ in self.shape["plugs"]}
        self.pressures = data[TABLES + "wall_pressure.json"]
        self.temperatures = {row[0]: row[3] for row in data[TABLES + "tests.json"]["tests"]}
        self.end = 0.96 * self.shape["length_in"]
        self.tests = _tests(text, {f"data/{name}": data[TABLES + name] for name in ("nozzle.json", "tests.json")})

    def group(self, test: Test) -> Mapping[str, Any]:
        """Tests of about the same stagnation temperature."""
        return next(item for item in self.text["groups"]["stagnation_temperature_rankine"]
                    if item["from"] <= self.temperatures[test.number] <= item["to"])

    def measured_pressure(self, test: Test, gas: LayerGas, start: float) -> list[tuple[float, float]]:
        """Pressure over stagnation pressure along the wall, one-dimensional in front of the second tap."""
        group, first = self.group(test), self.text["inputs"]["wall_pressure"]["first_tap"]
        members = [(entry[2], entry[3]) for entry in self.pressures["tests"]
                   if group["from"] <= self.temperatures[entry[0]] <= group["to"]]
        length = self.shape["length_in"]
        taps = self.pressures["taps"]
        slow = [(x, self.radius(x)) for x in (start, 0.0, taps[first - 2][1] * length)]
        expansion = expand(gas, test.pressure)
        found = []
        for x, r in slow:
            place = expansion.place_of_area_ratio((r / self.shape["throat_radius_in"]) ** 2, False)
            found.append((x * INCH, expansion.state(place)[0] / test.pressure))
        for tap, z, _ in taps[first - 1:]:
            values = [row[tap - 1] for separated, row in members
                      if row[tap - 1] is not None and (separated is None or tap < separated)]
            if values:
                found.append((z * length * INCH, min(statistics.median(values), found[-1][1])))
        return found


def _grid(radius: Callable[[float], float], start: float, end: float) -> tuple[list[float], list[float]]:
    """Points of the wall in metres, a fiftieth of an inch apart in the nozzle."""
    count = int((end - max(start, 0.0)) * 50.0)
    xs = [end * k / count for k in range(count + 1)] if start >= 0.0 else [
        *(start * (1.0 - k / 20) for k in range(20)), *(end * k / count for k in range(count + 1))]
    return [x * INCH for x in xs], [radius(x) * INCH for x in xs]


def nominal_thickness(test: Test, tests: list[list[Any]], group: Mapping[str, Any]) -> tuple[float, bool]:
    """Measured momentum thickness in inches; that of the most similar test if this one has none."""
    rows = {row[0]: row for row in tests}
    own = rows[test.number]
    if own[5] is not None:
        return float(own[5]), True
    similar = [row for row in tests if row[5] is not None and row[1] == own[1] and group["from"] <= row[3] <= group["to"]]
    return float(min(similar, key=lambda row: abs(log(row[2] / own[2])))[5]), False


def start_of_cooling(nozzle: Nozzle, test: Test, wall: Callable[[float], float | None], approach_in: float, wanted: float,
                     closure: str) -> float:
    """Momentum thickness in inches with which the cooled tube begins, so that the layer has the measured one at the traverse."""
    inputs = nozzle.text["inputs"]
    grid, probe = inputs["grid"], inputs["approach"]["probe_in"]
    if approach_in <= -probe:
        return wanted
    gas, entry = _air(nozzle.text, round(test.temperature, 6)), nozzle.radius(0.0)
    expansion = expand(gas, test.pressure)
    place = expansion.place_of_area_ratio((entry / nozzle.shape["throat_radius_in"]) ** 2, False)
    level = expansion.state(place)[0] / test.pressure
    xs = [(probe - (approach_in + probe) * (1.0 - k / 10)) * INCH for k in range(11)]
    edge = nozzle_edge(gas, test.pressure, xs, [entry * INCH] * len(xs), spacing=grid["approach_spacing"],
                       wall_pressure=[(x, level) for x in xs])

    def reached(first: float) -> float:
        layer = solve_nozzle_layer(gas, edge, wall, closure=closure, nodes=grid["nodes"], inlet_momentum_thickness_m=first * INCH)
        return layer.stations[-1].momentum_thickness_m / INCH

    low = inputs["approach"]["smallest_share"] * wanted
    before = reached(low)
    if before >= wanted:
        return low
    high, after = wanted, reached(wanted)
    for _ in range(8):
        low, before, high = high, after, high - (after - wanted) * (high - low) / (after - before)
        after = reached(high)
        if abs(after / wanted - 1.0) < 1e-3:
            break
    return high


def solve(nozzle: Nozzle, test: Test, wall_k: list[tuple[float, float]], approach_in: float, thickness_in: float,
          variant: str, begun: dict[str, float]) -> tuple[LayerEdge, NozzleLayer]:
    """Layer of one test. ``begun`` keeps the thickness at the start of the cooled tube for each closure."""
    grid, closure = nozzle.text["inputs"]["grid"], variant if variant.startswith("two_layer") else "mixing_length"
    start = min(-approach_in, nozzle.text["inputs"]["approach"]["probe_in"])
    temperature = _interpolation(wall_k)

    def wall(x: float) -> float | None:
        return None if x <= -approach_in * INCH + 1e-9 else temperature(x)

    if closure not in begun:
        wanted = thickness_in - thickness_in**2 / (2.0 * nozzle.radius(0.0))
        begun[closure] = start_of_cooling(nozzle, test, wall, approach_in, wanted, closure)
    gas = _air(nozzle.text, round(test.temperature, 6))
    edge = nozzle_edge(gas, test.pressure, *_grid(nozzle.radius, start, nozzle.end), spacing=grid["spacing"],
                       wall_pressure=None if variant == "mixing_length_area" else nozzle.measured_pressure(test, gas, start))
    return edge, solve_nozzle_layer(gas, edge, wall, closure=closure, nodes=grid["nodes"],
                                    inlet_momentum_thickness_m=begun[closure] * INCH)


@lru_cache(maxsize=64)
def _air_table(fractions: tuple[tuple[str, float], ...], lowest: float, temperature: float) -> LayerGas:
    return frozen_layer_gas(dict(fractions), chamber_temperature_k=temperature, lowest_temperature_k=lowest)


def _air(text: Mapping[str, Any], temperature: float) -> LayerGas:
    return _air_table(tuple(text["inputs"]["air"].items()), text["inputs"]["lowest_temperature_k"], temperature)


def sample(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Three of the 44 tests; all of them take five minutes."""
    return compare(text, data, only=(262, 268, 245))


def compare(text: Mapping[str, Any], data: Mapping[str, Any], *, only: tuple[int, ...] = ()) -> Comparison:
    """Rows and checks of the declared comparison; ``only`` names the tests that are calculated, by default all."""
    nozzle = Nozzle(text, data)
    table = data[TABLES + "tests.json"]["tests"]
    printed = {row[0]: row for row in table}
    profiles = {number: (reynolds, friction) for number, reynolds, friction in data["data/inlet_profiles.json"]["tests"]}
    stated = {item["name"]: item["measurement_uncertainty"] for item in text["quantities"]}
    share, length = text["relative_numerical_error"], nozzle.shape["length_in"]
    by_test: dict[int, list[tuple[str, float, int, int, float]]] = {}
    for number, plug, flux, wall, stream, coefficient in data[TABLES + "heat_transfer.json"]["rows"]:
        if coefficient is not None and flux is not None:
            by_test.setdefault(number, []).append((plug, flux, wall, stream, coefficient))
    all_walls: dict[int, dict[float, list[int]]] = {}
    for number, plug, _, wall, *_ in data[TABLES + "heat_transfer.json"]["rows"]:
        if wall is not None:
            all_walls.setdefault(number, {}).setdefault(nozzle.plugs[plug][0], []).append(wall)
    rows: list[Row] = []
    begun, reynolds = {}, {}
    for test in nozzle.tests:
        if only and test.number not in only:
            continue
        thickness, own = nominal_thickness(test, table, nozzle.group(test))
        walls = [(z * length * INCH, statistics.fmean(values) * RANKINE) for z, values in sorted(all_walls[test.number].items())]
        starts: dict[str, float] = {}
        for variant in text["variants"]:
            edge, layer = solve(nozzle, test, walls, printed[test.number][1], thickness, variant, starts)
            rows += _heat(text, nozzle, test, by_test[test.number], layer, variant, stated, share)
            if variant == "mixing_length_area":
                continue
            place = text["inputs"]["approach"]["probe_in"] * INCH
            where = {"model": variant, "group": test.group, "test": test.number}
            if test.number in profiles:
                dynamic = edge.density_kg_m3[0] * edge.velocity_m_s[0] ** 2
                rows.append(Row("half_friction_coefficient", where, profiles[test.number][1],
                                layer.along(place, "wall_shear_pa") / dynamic, numerical_error=0.0))
                reynolds[f"{variant}, test {test.number}"] = [round(layer.along(place, "momentum_reynolds_number")),
                                                              profiles[test.number][0]]
            if variant == "mixing_length":
                begun[str(test.number)] = {"thickness_in": round(starts[variant], 5), "measured_at_the_traverse": own}
                radius = nozzle.radius(0.0)
                for name, column in (("displacement_thickness", 6), ("energy_thickness", 7)):
                    value = printed[test.number][column]
                    if not own or not value or (name == "displacement_thickness" and test.number == 246):
                        continue
                    rows.append(Row(name, where, value - value**2 / (2.0 * radius), layer.along(place, f"{name}_m") / INCH))
    checks = _checks(text | {"data_checks": _LIMITS}, {f"data/{name}": data[TABLES + name] for name in (
        "nozzle.json", "tests.json", "wall_pressure.json", "heat_transfer.json")}, nozzle.tests)
    return Comparison(rows, checks, {"start_of_the_cooled_tube": begun, "momentum_reynolds_numbers": reynolds,
                                     "angle_of_the_convergent_cone_deg": round(degrees(wall_shape(nozzle.shape)[1]), 3)},
                      repeat=1e-6)


def _heat(text: Mapping[str, Any], nozzle: Nozzle, test: Test, measured: list[tuple[str, float, int, int, float]],
          layer: NozzleLayer, variant: str, stated: Mapping[str, Any], share: float) -> list[Row]:
    """Film coefficients at the plugs and the heat load between them."""
    bounds, region = stated["heat_transfer_coefficient"], stated["heat_transfer_coefficient"]["applies_directly"]
    rows, stations = [], []
    where = {"model": variant, "group": test.group, "test": test.number}
    length, throat = nozzle.shape["length_in"], nozzle.shape["throat_radius_in"]
    for plug, flux, wall, stream, coefficient in measured:
        z, ratio = nozzle.plugs[plug]
        # The same difference of temperatures on both sides, so that heat fluxes are compared.
        difference = (stream + RECOVERY * (test.temperature / RANKINE - stream) - wall) * RANKINE
        computed = layer.along(z * length * INCH, "heat_flux_w_m2") / difference
        value = coefficient * COEFFICIENT
        direct = (ratio <= region["largest_area_ratio"] and test.pressure >= region["smallest_stagnation_pressure_psia"] * PSI
                  and test.temperature >= region["smallest_stagnation_temperature_rankine"] * RANKINE)
        largest = bounds["smallest"] if direct else bounds["largest"]
        rows.append(Row("heat_transfer_coefficient", {**where, "plug": plug, "z_over_length": z,
                                                      "throat_reynolds": round(test.throat_reynolds, -3)},
                        value, computed, (bounds["smallest"] * value, largest * value), numerical_error=share * computed))
        seen = value * difference if [test.number, plug] == MISPRINT else flux * FLUX
        stations.append((z * length * INCH, throat * INCH * sqrt(ratio), seen, computed * difference))
    load = stated["heat_load"]
    one, two = (_load([(z, r, pair[k]) for z, r, *pair in stations]) for k in (0, 1))
    rows.append(Row("heat_load", {**where, "plugs": len(stations)}, one, two, (load["smallest"] * one, load["largest"] * one),
                    numerical_error=share * two))
    return rows


#: Values of the case jpl_nozzle that belong to its tables: recovery factor, misprinted heat flux, limits of the checks.
RECOVERY, MISPRINT = 0.88, [305, "I18"]
_LIMITS = {"mass_flow_ratio": [0.92, 1.07], "area_ratio": 0.02, "known_positions": ["F46"], "repeated_tests": [275, 278],
           "repeatability": {"median": 0.02, "largest": 0.10}}
