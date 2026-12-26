"""Rows of the comparison with five operating points of an RL10A-3-3A.

Thrust, mixture ratio and the states in the tanks are given. The engine is then calculated from its parts:

1. equilibrium expansion from a combustor of finite area, with the heat of the jacket in the hydrogen; losses by finite reaction rates, by the divergence of a bell of the same length, by the boundary layer; the maker's efficiency of combustion.
   They give flows and chamber pressure.
2. heat into the cooling tubes, from the solved boundary layer (``layer``) or from Bartz's formula (``formula``);
3. the balance of pumps, turbine and lines (``rocket_propulsion.design.expander_engine``), which gives speed, pressures and the state in front of the turbine.

1 and 3 are repeated until the enthalpy of the hydrogen in front of the injector settles. Nothing is fitted to the ten measured values.

Each part has declared bounds for its error. The slopes of the ten results over these errors give the range of every result and the smallest share of the bounds that explains all measurements (``rocket_propulsion.studies.consistency``).
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from functools import cache
from itertools import pairwise
from typing import Any, NamedTuple

from rocket_propulsion.compressible.isentropic import mach_from_isentropic
from rocket_propulsion.core.numerics import bracketed_zero
from rocket_propulsion.design.expander_engine import (
    EngineBalance,
    ExpanderEngine,
    FlowLine,
    PumpMap,
    TurbineMap,
    balance_expander_engine,
)
from rocket_propulsion.geometry.contour_flow import solve_contour_flow
from rocket_propulsion.geometry.nozzle_contour import generate_nozzle_contour
from rocket_propulsion.heat_transfer.layer_cooling import solve_layer_cooling
from rocket_propulsion.heat_transfer.layer_gas import equilibrium_layer_gas
from rocket_propulsion.heat_transfer.nozzle_layer import layer_loss
from rocket_propulsion.heat_transfer.regen_chamber import (
    ChannelProfile,
    Coolant,
    hot_gas_from_reactants,
    solve_regen_chamber,
)
from rocket_propulsion.studies.consistency import PartError, WholeResult, explain, reach
from rocket_propulsion.thermochemistry.finite_area_combustor import solve_finite_area_combustor
from rocket_propulsion.thermochemistry.nozzle_kinetics import (
    HyperbolicNozzle,
    solve_nozzle_kinetics,
)
from rocket_propulsion.thermochemistry.rocket_performance import solve_rocket_performance
from rocket_propulsion.thermodynamics.heat_transfer import BartzContour, BartzContourStation
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

from .. import protocol
from ..protocol import Comparison, Row

ENGINE, TESTS = "data/engine.json", "data/tests.json"
INCH, FOOT, POUND, GRAVITY = 0.0254, 0.3048, 0.45359237, 9.80665
PSI, RANKINE, RPM, GPM = POUND * GRAVITY / INCH**2, 1.0 / 1.8, math.pi / 30.0, 231.0 * INCH**3 / 60.0
PER_CUBIC_FOOT = POUND / FOOT**3
#: Moles per kilogram and enthalpy of the boiling liquids below the gases at 298.15 K, in J/kg, from the data of the equilibrium solver.
MASS = {"H2": 2.01588e-3, "O2": 31.9988e-3}
BELOW = {"H2": 9012.0 / MASS["H2"], "O2": 12979.0 / MASS["O2"]}
BOILING = {"H2": ("parahydrogen", 20.27), "O2": ("oxygen", 90.17)}


def _curve(table: list[list[float]], x: float) -> float:
    """Linear between the rows, constant beyond them."""
    if x <= table[0][0]:
        return table[0][1]
    for (x0, y0), (x1, y1) in pairwise(table):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return table[-1][1]


def _power(coefficients: list[float], x: float) -> float:
    return math.fsum(value * x**k for k, value in enumerate(coefficients))


# Parts -------------------------------------------------------------------------------------------------------------------------------


class Errors(NamedTuple):
    """Relative errors of the parts, zero for the calculation as it is."""

    heat: float = 0.0
    jacket_loss: float = 0.0
    fuel_head: float = 0.0
    fuel_efficiency: float = 0.0
    oxygen_head: float = 0.0
    oxygen_efficiency: float = 0.0
    turbine_efficiency: float = 0.0
    turbine_area: float = 0.0
    fuel_lines: float = 0.0
    oxygen_injector: float = 0.0
    thrust: float = 0.0
    combustion: float = 0.0
    throat: float = 0.0


def _scaled(pairs: Any, error: float) -> list[tuple[float, float]]:
    return [(x, y * (1.0 + error)) for x, y in pairs]


def engine_of(data: Mapping[str, Any], error: Errors) -> ExpanderEngine:
    """The engine with the maker's maps."""
    fuel, oxygen, turbine = data["fuel_pump"], data["oxygen_pump"], data["turbine"]
    radius = 0.5 * fuel["tip_diameter_in"] * INCH
    stages = [PumpMap(radius, 2.0 * math.pi * radius**2 * width * INCH, _scaled(head, error.fuel_head), _scaled(efficiency, fuel["efficiency_correction"] * (1.0 + error.fuel_efficiency) - 1.0),
                      [(share * fuel["design_speed_rpm"] * RPM, factor) for share, factor in fuel["speed_factor"]])
              for width, head, efficiency in zip(fuel["exit_widths_in"], fuel["head"], fuel["efficiency"], strict=True)]
    radius, unit = 0.5 * oxygen["tip_diameter_in"] * INCH, oxygen["flow_coefficient_gpm_rpm"]

    def psi(phi: float) -> float:
        return _power(oxygen["head"], 14.81481 * phi - 1.0)

    point = oxygen["point"]
    size = point["head_ft"] * FOOT * GRAVITY / (point["speed_rpm"] * RPM * radius) ** 2 / psi(unit * point["flow_gpm"] / point["speed_rpm"])
    places = [0.05 + 0.001 * k for k in range(61)]
    share = [_power(oxygen["efficiency"], 2.105263 * phi / unit * oxygen["design_speed_rpm"] * GPM / FOOT**3 - 1.021052) for phi in places]
    speeds = [250.0 * k for k in range(36, 65)]
    other = PumpMap(radius, GPM / (unit * RPM), [(phi, size * psi(phi) * (1.0 + error.oxygen_head)) for phi in places], [(phi, value * (1.0 + error.oxygen_efficiency)) for phi, value in zip(places, share, strict=True)],
                    [(speed * RPM, _power(oxygen["speed_factor"], speed / 7500.0 - 1.0)) for speed in speeds])
    wheel = TurbineMap(0.5 * turbine["mean_diameter_in"] * INCH, [(0.01 * k, _power(turbine["efficiency"], 0.01 * k) * (1.0 + error.turbine_efficiency)) for k in range(5, 76)],
                       [(ratio, [(x, area * INCH**2 * (1.0 + error.turbine_area)) for x, area in pairs]) for ratio, pairs in turbine["area_in2"]], turbine["stages"])
    more = {"fuel_injector": error.fuel_lines, "turbine_to_injector": error.fuel_lines, "jacket_to_turbine": error.fuel_lines, "pump_to_jacket": error.fuel_lines, "oxidizer_injector": error.oxygen_injector}
    lines = {name: FlowLine.from_point(row[0] * PSI * (1.0 + more.get(name, 0.0)), row[1] * POUND, row[2] * PER_CUBIC_FOOT) for name, row in data["lines"].items() if isinstance(row, list) and not isinstance(row[0], str)}
    first, second = fuel["leakage_lb_s"]
    flow = data["calculated_state"]["fuel_flow_lb_s"]
    return ExpanderEngine(stages, [other], wheel, (first / flow, second / (flow - first)), oxygen["speed_ratio"], data["drag_torque_lbf_in"] * POUND * GRAVITY * INCH, **lines)


def lost_share(data: Mapping[str, Any]) -> float:
    """Share of the hydrogen that never reaches the chamber."""
    return math.fsum(data["fuel_pump"]["leakage_lb_s"]) / data["calculated_state"]["fuel_flow_lb_s"]


def wall(data: Mapping[str, Any], gamma: float) -> BartzContour:
    """The wall with places every half inch near the throat and every two inches far from it."""
    rows = data["wall"]["rows"]
    radius_t = data["chamber"]["throat_radius_in"]
    marks = [-12.0, -11.5, *(-11.0 + k for k in range(5)), *(-6.0 + 0.5 * k for k in range(12)), 0.0, *(0.5 * k for k in range(1, 13)), *(6.0 + k for k in range(1, 10)), *(15.0 + 2.0 * k for k in range(1, 16)), 46.1]
    stations = []
    for x in marks:
        radius = _curve(rows, x)
        ratio = max((radius / radius_t) ** 2, 1.0)
        mach = 1.0 if x == 0.0 else mach_from_isentropic(f"area_ratio_{'supersonic' if x > 0.0 else 'subsonic'}", ratio, gamma)
        stations.append(BartzContourStation(x * INCH, radius * INCH, ratio, mach))
    return BartzContour(radius_t * INCH, tuple(stations))


def channels(data: Mapping[str, Any]) -> ChannelProfile:
    """The tubes as rectangular channels of the same flow section. Behind the inlet manifold a short and a long tube lie side by side, one after the other in the flow: one channel of double width with the section of one tube."""
    tubes = data["tubes"]
    skin = tubes["wall_in"]
    rows = []
    for part, side_by_side in ((tubes["long"], 1), (tubes["nozzle"], 2)):
        for x, height, width in part:
            inside, deep = width - 2.0 * skin, height - 2.0 * skin
            section = inside * (deep - inside) + 0.25 * math.pi * inside**2
            rows.append((x * INCH, side_by_side * inside * INCH, section / (side_by_side * inside) * INCH))
    return ChannelProfile(tuple(row[0] for row in rows), tuple(row[1] for row in rows), tuple(row[2] for row in rows), (skin * INCH,) * len(rows), tubes["count"], tubes["roughness_in"] * INCH)


def arc_over_chord(angle_deg: float) -> float:
    """Surface of tube crowns that meet at their joints, over the smooth surface through the joints."""
    half = 0.5 * math.radians(angle_deg)
    return half / math.sin(half)


def propellants(ratio: float, hydrogen_j_kg: float, oxygen_j_kg: float) -> dict[str, float]:
    """Moles of liquid and gas for one kilogram of hydrogen, so that both have the given enthalpies above the boiling liquids."""
    found = {}
    for name, mass, rise in (("H2", 1.0, hydrogen_j_kg), ("O2", ratio, oxygen_j_kg)):
        gas = rise / BELOW[name]
        found |= {name: gas * mass / MASS[name], f"{name}(L)": (1.0 - gas) * mass / MASS[name]}
    return found


@cache
def _boiling(name: str) -> float:
    fluid, temperature = BOILING[name]
    return reference_fluid(fluid).saturation_t(temperature).liquid.enthalpy_j_kg


# One operating point -----------------------------------------------------------------------------------------------------------------


class Chamber(NamedTuple):
    """Thrust chamber at one operating point."""

    impulse_m_s: float  # of the flow through the chamber
    injector_velocity_m_s: float  # pressure behind the injector times throat area over the flow
    shares: dict[str, float]
    heat_impulse: float  # relative change of the impulse over the enthalpy of the hydrogen in J/kg


class Jacket:
    """Heat and pressure loss of the tubes at one state of the gas, for any state of the hydrogen."""

    def __init__(self, data: Mapping[str, Any], model: str, reactants: Mapping[str, float], pressure: float) -> None:
        self.data, self.model = data, model
        self.gas = hot_gas_from_reactants(reactants=reactants, chamber_pressure_pa=pressure, throat_radius_of_curvature_m=data["chamber"]["throat_curvature_over_radius"] * data["chamber"]["throat_radius_in"] * INCH)
        self.contour, self.channels = wall(data, self.gas.gamma), channels(data)
        self.surface = arc_over_chord(data["tubes"]["exposed_arc_deg"])
        self.reactants, self.pressure = reactants, pressure
        self.solution: Any = None

    def _given(self, flow: float, temperature: float, pressure: float) -> dict[str, Any]:
        return {"contour": self.contour, "gas": self.gas, "channels": self.channels, "coolant": Coolant("parahydrogen", temperature, pressure, flow), "wall_material": None,
                "wall_thermal_conductivity_w_m_k": self.data["tubes"]["conductivity_w_m_k"]}

    def layer(self, flow: float, temperature: float, pressure: float) -> Any:
        """Wall and boundary layer together."""
        if self.solution is None:
            self.layer_gas = equilibrium_layer_gas(self.reactants, chamber_pressure_pa=self.pressure, lowest_pressure_pa=2e-4 * self.pressure)
        self.solution = solve_layer_cooling(self.layer_gas, self._given(flow, temperature, pressure), heat_flux_factor=self.surface, first_factors=None if self.solution is None else self.solution.film_factors)
        return self.solution

    def __call__(self, flow: float, temperature: float, pressure: float) -> tuple[float, float]:
        result = solve_regen_chamber(**self._given(flow, temperature, pressure), film_factors=self.surface) if self.model == "formula" else self.layer(flow, temperature, pressure).cooling
        return result.total_heat_load_w / flow, result.coolant_pressure_drop_pa


@cache
def _divergence() -> float:
    """Loss by divergence of a bell with the length of the nozzle, 0.735 of a cone of 15 degrees."""
    return solve_contour_flow(generate_nozzle_contour(throat_area_m2=0.01, area_ratio=61.0, gamma=1.22, contour="bell", chamber_radius_ratio=2.077, bell_length_fraction=0.735), 1.22).divergence_efficiency


def chamber(data: Mapping[str, Any], ratio: float, hydrogen: float, oxygen: float, pressure: float, layer: float) -> Chamber:
    """Impulse and chamber pressure for a mixture whose propellants have the given enthalpies; ``layer`` is the efficiency of the boundary layer."""
    given, size = data["chamber"], (data["chamber"]["throat_radius_in"] * INCH)
    contraction, area = (given["chamber_radius_in"] / given["throat_radius_in"]) ** 2, given["area_ratio"]
    reactants = propellants(ratio, hydrogen, oxygen)
    found = solve_finite_area_combustor(reactants=reactants, injector_pressure_pa=pressure, contraction_ratio=contraction, area_ratios=(area,))
    ideal = found.exits[0].vacuum_specific_impulse_s * GRAVITY
    warmer = solve_finite_area_combustor(reactants=propellants(ratio, hydrogen + 1e5, oxygen), injector_pressure_pa=pressure, contraction_ratio=contraction, area_ratios=(area,))
    kinetics = solve_nozzle_kinetics(reactants=reactants, chamber_pressure_pa=pressure / found.stagnation_pressure_ratio, nozzle=HyperbolicNozzle(size, contraction, area, 21.0, 20.0))
    same = solve_rocket_performance(reactants=reactants, chamber_pressure_pa=pressure / found.stagnation_pressure_ratio, area_ratios=(area,)).exits[0].vacuum_specific_impulse_s
    combustion = _curve(given["characteristic_velocity_efficiency"], ratio)
    shares = {"finite rates": kinetics.vacuum_specific_impulse_s / same, "divergence": _divergence(), "boundary layer": layer, "combustion": combustion}
    return Chamber(ideal * math.prod(shares.values()), found.injector_characteristic_velocity_m_s * combustion, shares, (warmer.exits[0].vacuum_specific_impulse_s * GRAVITY / ideal - 1.0) / 1e5)


class Guess(NamedTuple):
    """What one pass over the engine starts with: enthalpies of the propellants above the boiling liquids in J/kg, pressure behind the injector, efficiency of the boundary layer."""

    hydrogen: float = 2.9e6
    oxygen: float = 1.7e4
    pressure: float = 475.0 * PSI
    layer: float = 0.985


class Point(NamedTuple):
    """A solved operating point."""

    given: dict[str, float]
    chamber: Chamber
    balance: EngineBalance
    rise: float
    loss: float
    start: Guess


def _tanks(row: list[float]) -> dict[str, float]:
    thrust, ratio, fuel_p, fuel_t, oxygen_p, oxygen_t = row
    return {"thrust": thrust * POUND * GRAVITY, "ratio": ratio, "fuel_p": fuel_p * PSI, "fuel_t": fuel_t * RANKINE, "oxygen_p": oxygen_p * PSI, "oxygen_t": oxygen_t * RANKINE}


def _flows(data: Mapping[str, Any], given: Mapping[str, float], found: Chamber, error: Errors, warmer_j_kg: float = 0.0) -> tuple[float, float, float]:
    """Flows into the pumps and the pressure behind the injector."""
    lost, impulse = lost_share(data), found.impulse_m_s * (1.0 + error.thrust) * (1.0 + error.combustion) * (1.0 + found.heat_impulse * warmer_j_kg)
    through = given["thrust"] / impulse
    fuel = through / (1.0 - lost + given["ratio"])
    area = data["chamber"]["flow_area_in2"] * INCH**2 * (1.0 + error.throat)
    return fuel, given["ratio"] * fuel, through * found.injector_velocity_m_s * (1.0 + error.combustion) / area


def _balanced(data: Mapping[str, Any], given: Mapping[str, float], found: Chamber, error: Errors, jacket: Any, warmer_j_kg: float = 0.0) -> EngineBalance:
    fuel, oxygen, pressure = _flows(data, given, found, error, warmer_j_kg)
    return balance_expander_engine(engine_of(data, error), chamber_pressure_pa=pressure, fuel_flow_kg_s=fuel, oxidizer_flow_kg_s=oxygen, fuel_tank=(given["fuel_t"], given["fuel_p"]),
                                   oxidizer_tank=(given["oxygen_t"], given["oxygen_p"]), jacket=jacket, speed_range_rad_s=(2200.0, 4200.0))


def one_pass(data: Mapping[str, Any], row: list[float], model: str, start: Guess) -> tuple[Point, Jacket]:
    """Chamber, jacket and balance for given propellant enthalpies, pressure and loss of the layer."""
    given = _tanks(row)
    ratio = given["ratio"] / (1.0 - lost_share(data))
    jacket = Jacket(data, model, propellants(ratio, start.hydrogen, start.oxygen), start.pressure)
    found = chamber(data, ratio, start.hydrogen, start.oxygen, start.pressure, start.layer)
    balance = _balanced(data, given, found, Errors(), jacket)
    return Point(given, found, balance, balance.jacket_enthalpy_rise_j_kg, balance.jacket_pressure_drop_pa, start), jacket


def operating_point(data: Mapping[str, Any], row: list[float], model: str) -> Point:
    """Passes until the hydrogen in front of the injector, the pressure and the loss of the layer settle."""
    start = Guess()
    for _ in range(12):
        point, jacket = one_pass(data, row, model, start)
        at = point.balance.stations
        into = at["jacket inlet"]
        solved = jacket.solution or jacket.layer(into.mass_flow_kg_s, into.temperature_k, into.pressure_pa)
        new = Guess(at["fuel plenum"].enthalpy_j_kg - _boiling("H2"), at["oxidizer plenum"].enthalpy_j_kg - _boiling("O2"), _flows(data, point.given, point.chamber, Errors())[2], layer_loss(solved.layer, solved.edge).efficiency)
        if max(0.1 * abs(new.hydrogen / start.hydrogen - 1.0), abs(new.pressure / start.pressure - 1.0), abs(new.layer - start.layer)) < 3e-4:
            return point
        start = new
    raise ArithmeticError("The operating point did not settle.")


def results(data: Mapping[str, Any], balance: EngineBalance, pressure: float) -> list[float]:
    """The ten measured quantities in the units of the report."""
    at, heads = balance.stations, data["velocity_heads"]

    def static(name: str) -> float:
        drop, flow, density = heads[name]
        place = at[name]
        return place.pressure_pa / PSI - drop * (place.mass_flow_kg_s / (flow * POUND)) ** 2 * density * PER_CUBIC_FOOT / place.density_kg_m3

    return [static("fuel pump discharge"), at["fuel pump inlet"].mass_flow_kg_s / at["fuel pump inlet"].density_kg_m3 / GPM, static("jacket outlet"), at["turbine inlet"].temperature_k / RANKINE,
            at["fuel plenum"].pressure_pa / PSI, static("oxidizer pump discharge"), balance.oxidizer_speed_rad_s / RPM, at["oxidizer pump inlet"].mass_flow_kg_s / at["oxidizer pump inlet"].density_kg_m3 / GPM,
            static("oxidizer plenum"), pressure / PSI]


def _with_errors(data: Mapping[str, Any], point: Point, error: Errors) -> list[float]:
    """The ten quantities for parts with errors, with the heat of the solved point times its factor."""
    warmer = point.rise * error.heat
    balance = _balanced(data, point.given, point.chamber, error, lambda flow, temperature, pressure: (point.rise * (1.0 + error.heat), point.loss * (1.0 + error.jacket_loss)), warmer)
    return results(data, balance, _flows(data, point.given, point.chamber, error, warmer)[2])


def with_the_measured_jacket_loss(data: Mapping[str, Any], point: Point, names: list[str], measured: list[float]) -> dict[str, Any]:
    """The ten quantities if the tubes lost so much pressure that the measured difference from the pump to the venturi comes out.

    Added after the first result, which has this loss too low at every point. Two measured values are then used, and eight are left to compare.
    """

    def difference(share: float) -> float:
        found = _with_errors(data, point, Errors(jacket_loss=share))
        return found[0] - found[2] - (measured[0] - measured[2])

    low, high = -0.5, 1.5
    share = bracketed_zero(difference, low, high, difference(low), difference(high), relative_tolerance=1e-9)
    values = _with_errors(data, point, Errors(jacket_loss=share))
    return {"loss_over_calculated": 1.0 + share, "relative_difference": {name: value / test - 1.0 for name, value, test in zip(names, values, measured, strict=True)}}


def check_of_the_balance(data: Mapping[str, Any]) -> dict[str, list[float]]:
    """The balance at the state that NASA's program calculated with the same parts: value here and there."""
    state = data["calculated_state"]
    flow = state["jacket_flow_lb_s"] * POUND
    found = balance_expander_engine(engine_of(data, Errors()), chamber_pressure_pa=state["chamber_psia"] * PSI, fuel_flow_kg_s=state["fuel_flow_lb_s"] * POUND, oxidizer_flow_kg_s=state["oxygen_flow_lb_s"] * POUND,
                                    fuel_tank=(state["fuel_tank"][0] * RANKINE, state["fuel_tank"][1] * PSI), oxidizer_tank=(state["oxygen_tank"][0] * RANKINE, state["oxygen_tank"][1] * PSI),
                                    jacket=lambda *_: (state["heat_btu_s"] * 1055.05585262 / flow, state["jacket_drop_psi"] * PSI), speed_range_rad_s=(2200.0, 4200.0))
    at = found.stations
    return {"shaft speed, rpm": [found.shaft_speed_rad_s / RPM, state["speed_rpm"]], "fuel pump discharge, psia": [at["fuel pump discharge"].pressure_pa / PSI, state["fuel_discharge_psia"]],
            "oxygen pump discharge, psia": [at["oxidizer pump discharge"].pressure_pa / PSI, state["oxygen_discharge_psia"]], "turbine inlet, psia": [at["turbine inlet"].pressure_pa / PSI, state["turbine_inlet_psia"]],
            "turbine exit, psia": [at["turbine exit"].pressure_pa / PSI, state["turbine_exit_psia"]], "turbine efficiency": [found.turbine_efficiency, state["turbine_efficiency"]]}


# The comparison ----------------------------------------------------------------------------------------------------------------------

MODELS = ("layer", "formula")


def _rows(text: Mapping[str, Any], data: Mapping[str, Any], model: str, item: Mapping[str, Any], found: Point) -> tuple[list[Row], list[WholeResult]]:
    """Measured and calculated values of one point, with the range that the bounds of the parts allow."""
    engine, inputs = data[ENGINE], text["inputs"]
    names = [entry["name"] for entry in data[TESTS]["quantities"]]
    computed = results(engine, found.balance, _flows(engine, found.given, found.chamber, Errors())[2])
    step = inputs["step_of_the_slopes"]
    ends = {name: [_with_errors(engine, found, Errors(**{name: sign * step})) for sign in (1.0, -1.0)] for name in Errors._fields}
    outcome = [WholeResult(f"{name}, point {item['point']}", value, {part: (up[k] - down[k]) / (2.0 * step * value) for part, (up, down) in ends.items()}, item["measured"][k], inputs["tolerance"])
               for k, (name, value) in enumerate(zip(names, computed, strict=True))]
    ranges = reach(_bounds(inputs, model), outcome)
    return [Row(name, {"point": item["point"], "mixture_ratio": item["given"][1], "model": model}, item["measured"][k], computed[k], band=ranges[outcome[k].name]) for k, name in enumerate(names)], outcome


def _bounds(inputs: Mapping[str, Any], model: str) -> list[PartError]:
    return [PartError(name, *(inputs["bounds"]["heat"][model] if name == "heat" else inputs["bounds"][name])) for name in Errors._fields]


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """All five points with both ways to the heat."""
    engine, tests, inputs = data[ENGINE], data[TESTS], text["inputs"]
    names = [item["name"] for item in tests["quantities"]]
    rows: list[Row] = []
    extra: dict[str, Any] = {"check_of_the_balance": check_of_the_balance(engine), "within_the_limits": {}, "inside_the_range": {}, "heat_w": {}, "bypass_share": {}, "chamber": {}, "start_of_the_last_pass": {}, "with_the_measured_jacket_loss": {}, "explanation": {}}
    for model in MODELS:
        observed: list[WholeResult] = []
        solved = []
        for item in tests["points"]:
            found = operating_point(engine, item["given"], model)
            solved.append((item, found))
            here, outcome = _rows(text, data, model, item, found)
            rows += here
            observed += outcome
            place, flow = f"{model}, point {item['point']}", found.balance.stations["jacket inlet"].mass_flow_kg_s
            extra["heat_w"][place] = found.rise * flow
            extra["bypass_share"][place] = found.balance.bypass_flow_kg_s / flow
            extra["chamber"][place] = {"impulse_s": found.chamber.impulse_m_s / GRAVITY, **found.chamber.shares}
            extra["start_of_the_last_pass"][place] = list(found.start)
            extra["with_the_measured_jacket_loss"][place] = with_the_measured_jacket_loss(engine, found, names, item["measured"])
        mine = [row for row in rows if row.condition["model"] == model]
        extra["within_the_limits"][model] = {name: sum(abs(row.computed / row.measured - 1.0) <= inputs["limits"].get(name, inputs["limits"]["other"]) for row in mine if row.quantity == name) for name in names}
        extra["inside_the_range"][model] = [sum(row.band is not None and row.band[0] <= row.measured <= row.band[1] for row in mine), len(mine)]
        answer = explain(_bounds(inputs, model), observed)
        shown: dict[str, Any] = {"share_of_the_bounds": answer.share, "errors": answer.errors, "decisive": [list(entry) for entry in answer.decisive]}
        if answer.errors is not None:
            error = Errors(**answer.errors)
            worst = [(abs(value / measured - 1.0), f"{name}, point {item['point']}") for item, found in solved for name, value, measured in zip(names, _with_errors(engine, found, error), item["measured"], strict=True)]
            shown["largest_difference_in_the_full_balance"] = list(max(worst))
        extra["explanation"][model] = shown
    return Comparison(rows, extra=extra)


def sample(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """The third point with the formula, one pass from where the last pass of the stored result began."""
    start = json.loads((protocol.FOLDER / "rl10_engine" / "result.json").read_text("utf-8"))["extra"]["start_of_the_last_pass"]["formula, point 3"]
    item = data[TESTS]["points"][2]
    return Comparison(_rows(text, data, "formula", item, one_pass(data[ENGINE], item["given"], "formula", Guess(*start))[0])[0])
