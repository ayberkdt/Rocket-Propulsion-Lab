"""Steady state of a closed expander engine from the characteristics of its parts.

The fuel is pumped, takes up heat in the cooling jacket, drives the turbine and burns in the chamber. The oxidizer pump runs over a gear on the same shaft::

    fuel tank - line - pump stages - line - jacket - line - turbine (and a bypass around it) - line - injector - chamber
    oxidizer tank - line - pump stages - control valve - injector - chamber

Chamber pressure and flows are given. The shaft then turns at the one speed at which the turbine delivers the power that the pumps and the drag take::

    m_t(w) eta (h_in - h_out,s) = sum of m_i dh_i(w)/eta_i(w) + T_drag w,   m_t = A sqrt(2 (h_in - h_out,s)) rho_out,s

``m_t`` is what the turbine swallows. The rest of the fuel goes around it. If the turbine asks for more than there is, the engine cannot hold this chamber pressure, and the bypass flow comes out negative.

A pump stage is described as in the reports of its maker [1]_: the head over the square of the tip speed and the efficiency, both over ``Q/(V w)``. Its head is the work along the isentrope, ``g H = h(p_2, s_1) - h_1``. The efficiency
of the turbine goes over ``u/c_0`` with ``c_0 = sqrt(2 (h_in - h_out,s)/n)`` for ``n`` stages. The fluids are real ones.

What is not here: start and shutdown, cavitation, heat from the lines, and the maps themselves. They come from tests of the parts.

References
----------
.. [1] NASA-TM-107318-BINDER. M. Binder, T. Tomsik and J. P. Veres, "RL10A-3-3A Rocket Engine Modeling Project", NASA TM-107318, 1997. https://ntrs.nasa.gov/citations/19970010379
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import sqrt

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.numerics import bracketed_zero
from rocket_propulsion.core.validation import numeric_range_guard, real
from rocket_propulsion.thermodynamics.real_fluids import FluidState, RealFluid, reference_fluid

from ._checks import positive

__all__ = ["EngineBalance", "ExpanderEngine", "FlowLine", "PumpMap", "Station", "TurbineMap", "balance_expander_engine"]

Pairs = Sequence[tuple[float, float]]
#: ``jacket(mass flow, inlet temperature, inlet pressure)`` with the rise of the enthalpy in J/kg and the pressure drop in Pa.
Jacket = Callable[[float, float, float], tuple[float, float]]


def _table(pairs: Pairs, name: str) -> tuple[tuple[float, float], ...]:
    found = tuple((real(x, name), real(y, name)) for x, y in pairs)
    if len(found) < 2 or any(b[0] <= a[0] for a, b in pairwise(found)):
        raise DomainError(f"{name} needs two rows or more with rising first numbers.", field=name)
    return found


def _read(table: Pairs, x: float, name: str) -> float:
    """Linear interpolation; nothing is read beyond the ends."""
    if not table[0][0] <= x <= table[-1][0]:
        raise DomainError(f"{x:.4g} lies outside the table of {name}, {table[0][0]:.4g} to {table[-1][0]:.4g}.", code="component_map_range", field=name)
    for (x0, y0), (x1, y1) in pairwise(table):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return table[-1][1]


@dataclass(frozen=True, slots=True)
class PumpMap:
    """Head and efficiency of one pump stage [1]_.

    Attributes
    ----------
    tip_radius_m : float
    flow_scale_m3 : float
        ``V`` in the flow coefficient ``Q/(V w)``; ``2 pi b R^2`` for an exit of width ``b``.
    head : sequence of (float, float)
        Flow coefficient and head coefficient ``g H/(w R)^2``.
    efficiency : sequence of (float, float)
        Flow coefficient and efficiency.
    speed_factor : sequence of (float, float)
        Shaft speed in rad/s and factor on the efficiency; empty for none.

    References
    ----------
    .. [1] NASA-TM-107318-BINDER, Figs. 4.1.1 to 4.1.8. https://ntrs.nasa.gov/citations/19970010379
    """

    tip_radius_m: float
    flow_scale_m3: float
    head: Pairs
    efficiency: Pairs
    speed_factor: Pairs = ()

    def __post_init__(self) -> None:
        for name in ("tip_radius_m", "flow_scale_m3"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        for name in ("head", "efficiency", *(["speed_factor"] if self.speed_factor else [])):
            object.__setattr__(self, name, _table(getattr(self, name), name))

    def work(self, flow_m3_s: float, speed_rad_s: float) -> tuple[float, float]:
        """Ideal work in J/kg and efficiency."""
        place = flow_m3_s / (self.flow_scale_m3 * speed_rad_s)
        share = _read(self.speed_factor, speed_rad_s, "speed_factor") if self.speed_factor else 1.0
        return _read(self.head, place, "head") * (speed_rad_s * self.tip_radius_m) ** 2, _read(self.efficiency, place, "efficiency") * share


@dataclass(frozen=True, slots=True)
class TurbineMap:
    """Efficiency and swallowing capacity of a turbine [1]_.

    Attributes
    ----------
    mean_radius_m : float
    efficiency : sequence of (float, float)
        Velocity ratio ``u/c_0`` and efficiency from the total state at the inlet to the static pressure at the exit.
    area_m2 : sequence of (float, sequence of (float, float))
        For rising pressure ratios: the velocity ratio and the area of an ideal nozzle with the same flow. Outside the pressure ratios the first or last one holds.
    stages : int, default 1
        Stages that share the drop of the enthalpy in ``c_0``.

    References
    ----------
    .. [1] NASA-TM-107318-BINDER, Figs. 4.1.16 and 4.1.17. https://ntrs.nasa.gov/citations/19970010379
    """

    mean_radius_m: float
    efficiency: Pairs
    area_m2: Sequence[tuple[float, Pairs]]
    stages: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "mean_radius_m", positive(self.mean_radius_m, "mean_radius_m"))
        object.__setattr__(self, "efficiency", _table(self.efficiency, "efficiency"))
        areas = tuple((real(ratio, "area_m2"), _table(pairs, "area_m2")) for ratio, pairs in self.area_m2)
        if not areas or any(b[0] <= a[0] for a, b in pairwise(areas)):
            raise DomainError("The pressure ratios of the area must rise.", field="area_m2")
        object.__setattr__(self, "area_m2", areas)
        if isinstance(self.stages, bool) or not isinstance(self.stages, int) or self.stages < 1:
            raise DomainError("A turbine has one stage or more.", field="stages")

    def velocity_ratio(self, speed_rad_s: float, ideal_drop_j_kg: float) -> float:
        return speed_rad_s * self.mean_radius_m / sqrt(2.0 * ideal_drop_j_kg / self.stages)

    def area(self, pressure_ratio: float, velocity_ratio: float) -> float:
        rows = [(ratio, _read(pairs, velocity_ratio, "area_m2")) for ratio, pairs in self.area_m2]
        if pressure_ratio <= rows[0][0] or len(rows) == 1:
            return rows[0][1]
        return rows[-1][1] if pressure_ratio >= rows[-1][0] else _read(rows, pressure_ratio, "area_m2")


@dataclass(frozen=True, slots=True)
class FlowLine:
    """Loss of total pressure ``k m^2/rho`` with the density at the inlet.

    Attributes
    ----------
    coefficient_1_m4 : float
        ``k``; zero for no loss.
    """

    coefficient_1_m4: float = 0.0

    def __post_init__(self) -> None:
        value = real(self.coefficient_1_m4, "coefficient_1_m4")
        if value < 0.0:
            raise DomainError("A line cannot raise the pressure.", field="coefficient_1_m4")
        object.__setattr__(self, "coefficient_1_m4", value)

    @classmethod
    @numeric_range_guard("mass_flow_kg_s")
    def from_point(cls, drop_pa: float, mass_flow_kg_s: float, density_kg_m3: float) -> FlowLine:
        """Line with a known pressure drop at one flow and density."""
        return cls(positive(drop_pa, "drop_pa") * positive(density_kg_m3, "density_kg_m3") / positive(mass_flow_kg_s, "mass_flow_kg_s") ** 2)

    def drop_pa(self, mass_flow_kg_s: float, density_kg_m3: float) -> float:
        return self.coefficient_1_m4 * mass_flow_kg_s ** 2 / density_kg_m3


@dataclass(frozen=True, slots=True)
class ExpanderEngine:
    """The parts of a closed expander engine with one turbine.

    Attributes
    ----------
    fuel_stages, oxidizer_stages : sequence of PumpMap
        In the order of the flow.
    turbine : TurbineMap
        On the shaft of the fuel pump.
    fuel_leakage : sequence of float
        Share of its flow that is lost behind each fuel stage.
    oxidizer_speed_ratio : float, default 1
        Speed of the oxidizer pump over that of the turbine.
    drag_torque_n_m : float, default 0
        Drag of seals, bearings and gears on the shaft of the turbine.
    fuel_inlet, pump_to_jacket, jacket_to_turbine, turbine_to_injector, fuel_injector, oxidizer_inlet, oxidizer_injector : FlowLine
    fuel, oxidizer : str
        Names of real fluids.
    """

    fuel_stages: Sequence[PumpMap]
    oxidizer_stages: Sequence[PumpMap]
    turbine: TurbineMap
    fuel_leakage: Sequence[float] = ()
    oxidizer_speed_ratio: float = 1.0
    drag_torque_n_m: float = 0.0
    fuel_inlet: FlowLine = FlowLine()
    pump_to_jacket: FlowLine = FlowLine()
    jacket_to_turbine: FlowLine = FlowLine()
    turbine_to_injector: FlowLine = FlowLine()
    fuel_injector: FlowLine = FlowLine()
    oxidizer_inlet: FlowLine = FlowLine()
    oxidizer_injector: FlowLine = FlowLine()
    fuel: str = "parahydrogen"
    oxidizer: str = "oxygen"

    def __post_init__(self) -> None:
        for name in ("fuel_stages", "oxidizer_stages"):
            object.__setattr__(self, name, tuple(getattr(self, name)))
            if not getattr(self, name):
                raise DomainError("Both pumps need a stage.", field=name)
        lost = tuple(real(value, "fuel_leakage") for value in self.fuel_leakage) or (0.0,) * len(self.fuel_stages)
        if len(lost) != len(self.fuel_stages) or not all(0.0 <= value < 0.5 for value in lost):
            raise DomainError("The leakage needs one share from 0 to 0.5 for every fuel stage.", field="fuel_leakage")
        object.__setattr__(self, "fuel_leakage", lost)
        object.__setattr__(self, "oxidizer_speed_ratio", positive(self.oxidizer_speed_ratio, "oxidizer_speed_ratio"))
        if real(self.drag_torque_n_m, "drag_torque_n_m") < 0.0:
            raise DomainError("The drag cannot drive the shaft.", field="drag_torque_n_m")


@dataclass(frozen=True, slots=True)
class Station:
    """Flow at one place of the engine: total pressure, temperature, enthalpy and density."""

    mass_flow_kg_s: float
    pressure_pa: float
    temperature_k: float
    enthalpy_j_kg: float
    density_kg_m3: float


@dataclass(frozen=True, slots=True)
class EngineBalance:
    """Steady state of the engine.

    Attributes
    ----------
    shaft_speed_rad_s, oxidizer_speed_rad_s : float
    stations : dict of str to Station
        ``fuel pump inlet``, ``fuel pump discharge``, ``jacket inlet``, ``jacket outlet``, ``turbine inlet``, ``turbine exit`` (its static pressure), ``fuel plenum``, ``oxidizer pump inlet``, ``oxidizer pump discharge``, ``oxidizer plenum``.
    fuel_pump_power_w, oxidizer_pump_power_w, drag_power_w, turbine_power_w : float
    turbine_pressure_ratio, turbine_velocity_ratio, turbine_efficiency : float
    turbine_flow_kg_s, bypass_flow_kg_s : float
        What the turbine swallows and what goes around it. A negative bypass flow says that the engine cannot hold the chamber pressure.
    control_valve_drop_pa : float
        Pressure that the oxidizer valve has to take away.
    jacket_enthalpy_rise_j_kg, jacket_pressure_drop_pa : float
    warnings : tuple of WarningMessage
    """

    shaft_speed_rad_s: float
    oxidizer_speed_rad_s: float
    stations: dict[str, Station]
    fuel_pump_power_w: float
    oxidizer_pump_power_w: float
    drag_power_w: float
    turbine_power_w: float
    turbine_pressure_ratio: float
    turbine_velocity_ratio: float
    turbine_efficiency: float
    turbine_flow_kg_s: float
    bypass_flow_kg_s: float
    control_valve_drop_pa: float
    jacket_enthalpy_rise_j_kg: float
    jacket_pressure_drop_pa: float
    warnings: tuple[WarningMessage, ...]


def _state(fluid: RealFluid, pressure: float, guess: float, *, enthalpy: float | None = None, entropy: float | None = None) -> FluidState:
    """State at a pressure with a given enthalpy or entropy."""
    temperature = guess
    for _ in range(60):
        try:
            state = fluid.state_tp(temperature, pressure)
        except DomainError as problem:
            raise DomainError(f"A propellant would leave the range of its equation of state: {problem}", code="engine_state", field="chamber_pressure_pa") from problem
        step = (enthalpy - state.enthalpy_j_kg) / state.cp_j_kg_k if enthalpy is not None else ((entropy or 0.0) - state.entropy_j_kg_k) * temperature / state.cp_j_kg_k
        if abs(step) < 1e-9 * temperature:
            return state
        temperature += min(max(step, -0.2 * temperature), 0.2 * temperature)
    raise ConvergenceError("The state of a propellant was not found.", code="engine_state")


def _on_the_isentrope(fluid: RealFluid, start: FluidState, work: float) -> FluidState:
    """State with the entropy of ``start`` and ``work`` more enthalpy.

    Newton's method for temperature and pressure together, with ``ds = cp dT/T - v_T dp`` and ``dh = T ds + v dp``.
    """
    def expansion(state: FluidState) -> float:
        """``(dv/dT)_p``."""
        return state.dp_dt_rho_pa_k / (state.density_kg_m3 ** 2 * state.dp_drho_t_pa_m3_kg)

    pressure = start.pressure_pa + work * start.density_kg_m3
    temperature = start.temperature_k * (1.0 + expansion(start) * (pressure - start.pressure_pa) / start.cp_j_kg_k)
    for _ in range(60):
        try:
            state = fluid.state_tp(temperature, pressure)
        except DomainError as problem:
            raise DomainError(f"A propellant would leave the range of its equation of state: {problem}", code="engine_state", field="chamber_pressure_pa") from problem
        missing = start.entropy_j_kg_k - state.entropy_j_kg_k
        rise = (start.enthalpy_j_kg + work - state.enthalpy_j_kg - state.temperature_k * missing) * state.density_kg_m3
        warming = state.temperature_k * (missing + expansion(state) * rise) / state.cp_j_kg_k
        if abs(rise) < 1e-9 * pressure and abs(warming) < 1e-9 * temperature:
            return state
        pressure += max(rise, -0.5 * pressure)
        temperature += min(max(warming, -0.2 * temperature), 0.2 * temperature)
    raise ConvergenceError("The pressure behind a pump stage was not found.", code="engine_state")


def _pumped(fluid: RealFluid, stages: Sequence[PumpMap], leakage: Sequence[float], speed: float, flow: float, state: FluidState) -> tuple[FluidState, float, float]:
    """State behind the stages, power, and the flow that is left."""
    power = 0.0
    for stage, lost in zip(stages, leakage, strict=True):
        ideal, efficiency = stage.work(flow / state.density_kg_m3, speed)
        end, whole = _on_the_isentrope(fluid, state, ideal), ideal / efficiency
        power += flow * whole
        state = _state(fluid, end.pressure_pa, end.temperature_k + (whole - ideal) / end.cp_j_kg_k, enthalpy=state.enthalpy_j_kg + whole)
        flow *= 1.0 - lost
    return state, power, flow


def _behind(fluid: RealFluid, line: FlowLine, flow: float, state: FluidState) -> FluidState:
    """State behind a line without heat."""
    drop = line.drop_pa(flow, state.density_kg_m3)
    if drop >= state.pressure_pa:
        raise DomainError("A line takes more pressure than there is.", code="engine_pressure", field="chamber_pressure_pa")
    return _state(fluid, state.pressure_pa - drop, state.temperature_k, enthalpy=state.enthalpy_j_kg) if drop else state


def _before(fluid: RealFluid, line: FlowLine, flow: float, enthalpy: float, exit_pressure: float, guess: float) -> FluidState:
    """State in front of a line that ends at a given pressure."""
    pressure = exit_pressure
    for _ in range(200):
        state = _state(fluid, pressure, guess, enthalpy=enthalpy)
        drop = line.drop_pa(flow, state.density_kg_m3)
        # The denser the fluid in front, the smaller the loss: Newton's step with the change of the density at constant temperature.
        step = (exit_pressure + drop - pressure) / (1.0 + drop / (state.density_kg_m3 * state.dp_drho_t_pa_m3_kg))
        if abs(step) < 1e-10 * pressure:
            return state
        pressure, guess = pressure + step, state.temperature_k
    raise ConvergenceError("The pressure in front of a line was not found.", code="engine_state")


@numeric_range_guard("chamber_pressure_pa")
def balance_expander_engine(engine: ExpanderEngine, *, chamber_pressure_pa: float, fuel_flow_kg_s: float, oxidizer_flow_kg_s: float,
                            fuel_tank: tuple[float, float], oxidizer_tank: tuple[float, float], jacket: Jacket,
                            speed_range_rad_s: tuple[float, float] = (100.0, 1e4)) -> EngineBalance:
    """Shaft speed, pressures and bypass flow of an engine at a given chamber pressure [1]_.

    Parameters
    ----------
    engine : ExpanderEngine
    chamber_pressure_pa : float
        Pressure behind the injector.
    fuel_flow_kg_s, oxidizer_flow_kg_s : float
        At the inlets of the pumps.
    fuel_tank, oxidizer_tank : (float, float)
        Temperature in K and pressure in Pa.
    jacket : callable
        ``jacket(mass flow, inlet temperature, inlet pressure)`` with the rise of the enthalpy in J/kg and the pressure drop in Pa. It is asked again until the state at its inlet settles, usually three times.
    speed_range_rad_s : (float, float)
        Where the speed of the turbine is looked for.

    Raises
    ------
    ConvergenceError
        With the code ``no_power_balance`` if the turbine drives the pumps at no speed of the range at which all parts stay on their maps.

    References
    ----------
    .. [1] NASA-TM-107318-BINDER. https://ntrs.nasa.gov/citations/19970010379
    """
    chamber, flow, oxidizer_flow = (positive(value, name) for value, name in ((chamber_pressure_pa, "chamber_pressure_pa"), (fuel_flow_kg_s, "fuel_flow_kg_s"), (oxidizer_flow_kg_s, "oxidizer_flow_kg_s")))
    low, high = (positive(value, "speed_range_rad_s") for value in speed_range_rad_s)
    if low >= high:
        raise DomainError("The range of the speed must rise.", field="speed_range_rad_s")
    fuel, oxidizer = reference_fluid(engine.fuel), reference_fluid(engine.oxidizer)
    tank, other = (item.state_tp(positive(state[0], name), positive(state[1], name)) for item, state, name in ((fuel, fuel_tank, "fuel_tank"), (oxidizer, oxidizer_tank, "oxidizer_tank")))
    inlet, other_inlet = _behind(fuel, engine.fuel_inlet, flow, tank), _behind(oxidizer, engine.oxidizer_inlet, oxidizer_flow, other)
    none = (0.0,) * len(engine.oxidizer_stages)
    # A first look at the jacket with a pump that doubles the chamber pressure.
    heat, loss = jacket(flow, 1.4 * inlet.temperature_k, 2.2 * chamber)

    def pumps(speed: float) -> tuple[FluidState, float, float, FluidState, float]:
        behind, power, left = _pumped(fuel, engine.fuel_stages, engine.fuel_leakage, speed, flow, inlet)
        second, extra, _ = _pumped(oxidizer, engine.oxidizer_stages, none, speed * engine.oxidizer_speed_ratio, oxidizer_flow, other_inlet)
        return behind, power, left, second, extra

    #: Temperatures that the last speed gave; the search for the next ones starts there.
    warm = {"jacket outlet": 0.0, "fuel plenum": 0.0, "turbine exit": 0.0, "ideal": 0.0}

    def solve(speed: float) -> tuple[float, dict[str, FluidState], dict[str, float]]:
        """Power of the turbine minus the power that is needed, with the states and numbers on the way."""
        behind, power, left, second, extra = pumps(speed)
        needed = power + extra + engine.drag_torque_n_m * speed
        into = _behind(fuel, engine.pump_to_jacket, left, behind)
        if loss >= into.pressure_pa:
            raise DomainError("The jacket takes more pressure than there is.", code="engine_pressure", field="jacket")
        out = _state(fuel, into.pressure_pa - loss, warm["jacket outlet"] or max(into.temperature_k, 150.0), enthalpy=into.enthalpy_j_kg + heat)
        first = _behind(fuel, engine.jacket_to_turbine, left, out)
        rest = first.enthalpy_j_kg - needed / left
        plenum = _before(fuel, engine.fuel_injector, left, rest, chamber, warm["fuel plenum"] or first.temperature_k)
        exit_state = _before(fuel, engine.turbine_to_injector, left, rest, plenum.pressure_pa, warm["turbine exit"] or plenum.temperature_k)
        warm.update({"jacket outlet": out.temperature_k, "fuel plenum": plenum.temperature_k, "turbine exit": exit_state.temperature_k})
        states = {"fuel pump discharge": behind, "jacket inlet": into, "jacket outlet": out, "turbine inlet": first, "turbine exit": exit_state, "fuel plenum": plenum, "oxidizer pump discharge": second}
        numbers = {"left": left, "fuel": power, "oxidizer": extra, "needed": needed}
        if exit_state.pressure_pa >= first.pressure_pa:
            return -needed, states, numbers
        ideal = _state(fuel, exit_state.pressure_pa, warm["ideal"] or exit_state.temperature_k, entropy=first.entropy_j_kg_k)
        warm["ideal"] = ideal.temperature_k
        drop, ratio = first.enthalpy_j_kg - ideal.enthalpy_j_kg, first.pressure_pa / exit_state.pressure_pa
        velocity = engine.turbine.velocity_ratio(speed, drop)
        efficiency = _read(engine.turbine.efficiency, velocity, "efficiency")
        swallowed = engine.turbine.area(ratio, velocity) * ideal.density_kg_m3 * sqrt(2.0 * drop)
        numbers |= {"ratio": ratio, "velocity": velocity, "efficiency": efficiency, "swallowed": swallowed, "turbine": swallowed * efficiency * drop}
        return numbers["turbine"] - needed, states, numbers

    def excess(speed: float) -> float | None:
        """Power of the turbine minus the power that is needed; None where a part leaves its map."""
        try:
            return solve(speed)[0]
        except (ConvergenceError, DomainError) as problem:
            if problem.code not in ("component_map_range", "engine_pressure", "engine_state"):
                raise
            return None

    def balanced(first: float) -> float:
        """Speed at which the turbine begins to give enough, looked for upwards from ``first``, or downwards if it gives enough there."""
        here, value = first, excess(first)
        down = value is not None and value >= 0.0
        while low * (1.0 - 1e-12) <= here <= high * (1.0 + 1e-12):
            there = here / 1.02 if down else here * 1.02
            other = excess(there)
            (slow, below), (fast, above) = ((there, other), (here, value)) if down else ((here, value), (there, other))
            if above is not None and above >= 0.0:
                if below is None:
                    slow, below = lowest_on_the_maps(slow, fast, above)
                if below < 0.0:
                    return bracketed_zero(lambda speed: solve(speed)[0], slow, fast, below, above, relative_tolerance=1e-10)
                if below > 0.0 and slow == fast:
                    raise ConvergenceError(f"At {fast:.5g} rad/s, the lowest speed at which all parts are on their maps, the turbine already gives more than is needed. The balance lies beyond the maps.",
                                           code="no_power_balance")
            here, value = there, other
        raise ConvergenceError("The turbine does not drive the pumps at any speed of the range that the maps allow.", code="no_power_balance")

    def lowest_on_the_maps(outside: float, inside: float, value: float) -> tuple[float, float]:
        """Speed next to the end of a map between two speeds, and the power left there; ``inside`` itself where the turbine gives enough down to that end."""
        edge = inside
        while inside - outside > 1e-9 * inside:
            middle = 0.5 * (outside + inside)
            found = excess(middle)
            if found is None:
                outside = middle
            else:
                inside, value = middle, found
                if found < 0.0:
                    return inside, value
        return edge, value

    speed = 0.0
    for _ in range(30):
        found = balanced(max(low, 0.99 * speed))
        _, states, numbers = solve(found)
        into = states["jacket inlet"]
        rise, drop = jacket(numbers["left"], into.temperature_k, into.pressure_pa)
        rise, drop = positive(rise, "jacket"), positive(drop, "jacket")
        settled = speed > 0.0 and abs(found - speed) < 1e-7 * found and abs(rise - heat) < 1e-6 * rise and abs(drop - loss) < 1e-5 * drop
        speed, heat, loss = found, rise, drop
        if settled:
            break
    else:
        raise ConvergenceError("The state in front of the jacket did not settle.", code="engine_jacket")
    second = states["oxidizer pump discharge"]
    plenum = _before(oxidizer, engine.oxidizer_injector, oxidizer_flow, second.enthalpy_j_kg, chamber, second.temperature_k)
    left = numbers["left"]

    def station(state: FluidState, mass_flow: float) -> Station:
        return Station(mass_flow, state.pressure_pa, state.temperature_k, state.enthalpy_j_kg, state.density_kg_m3)

    warnings = [WarningMessage("steady_component_maps", "Steady state from the maps of the parts; no cavitation, start or shutdown.", "info")]
    bypass = left - numbers["swallowed"]
    if bypass < 0.0:
        warnings.append(WarningMessage("turbine_starved", f"The turbine asks for {-100.0 * bypass / left:.1f} % more fuel than there is; the engine cannot hold this chamber pressure.", "warning"))
    if second.pressure_pa < plenum.pressure_pa:
        warnings.append(WarningMessage("oxidizer_pressure_missing", "The oxidizer pump delivers less pressure than the injector needs.", "warning"))
    return EngineBalance(
        speed, speed * engine.oxidizer_speed_ratio,
        {"fuel pump inlet": station(inlet, flow), **{name: station(states[name], left) for name in ("fuel pump discharge", "jacket inlet", "jacket outlet", "turbine inlet", "turbine exit", "fuel plenum")},
         "oxidizer pump inlet": station(other_inlet, oxidizer_flow), "oxidizer pump discharge": station(second, oxidizer_flow), "oxidizer plenum": station(plenum, oxidizer_flow)},
        numbers["fuel"], numbers["oxidizer"], engine.drag_torque_n_m * speed, numbers["turbine"], numbers["ratio"], numbers["velocity"], numbers["efficiency"], numbers["swallowed"], bypass,
        second.pressure_pa - plenum.pressure_pa, heat, loss, tuple(warnings))
