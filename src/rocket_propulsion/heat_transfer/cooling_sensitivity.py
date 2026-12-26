r"""Derivatives of a regenerative cooling solution with respect to its inputs.

The march of :mod:`.regen_chamber` satisfies three equations at every station: the balance of the hot
wall, the energy of the coolant and its pressure. All of them stay satisfied when an input changes, so
the changes of wall temperature, coolant temperature and pressure follow from the partial derivatives
of the same equations at the solution [1]_. They are linear and march once along the channel:

.. math::
   dT_w = -\frac{b_T\,dT + b_p\,dp + b_\theta\,d\theta}{b_{T_w}},\qquad
   dh' = dh + d(Q/\dot m),\qquad dp' = dg(p, T, p', T', \theta)

``b`` is the wall balance, ``Q`` the heat of a segment and ``g`` the pressure at its end; primes mark the
next station. The state of the coolant is differentiated once for all inputs. After that an input costs
two evaluations of the balance and of the pressure step per station, and no equation of state.

A derivative belongs to the grid of the solution it was taken from: it is the slope of the computed
result, not of the limit of a fine grid.

References
----------
.. [1] GRIEWANK-WALTHER-2008. A. Griewank and A. Walther, "Evaluating Derivatives", 2nd ed.,
       SIAM, 2008, https://doi.org/10.1137/1.9780898717761 (bibliographic citation).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import cos, fsum, log, pi, radians
from typing import Any, NamedTuple

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.numerics import difference_rule
from rocket_propulsion.core.validation import numeric_range_guard
from rocket_propulsion.thermodynamics.real_fluids import (
    StatePath,
    reference_fluid,
    transport_from_state,
)

from .regen_chamber import (
    _HYDROGEN,
    RegenChamberResult,
    _Bulk,
    _Equations,
    _film_factors,
    _Place,
    _places,
    _wall_property_use,
    solve_regen_chamber,
)

__all__ = ["CoolingDerivative", "StationDerivatives", "cooling_derivatives", "station_derivatives"]

#: Arguments of :func:`.solve_regen_chamber` for one set of input values.
CoolingBuilder = Callable[[Mapping[str, float]], Mapping[str, Any]]

#: Relative steps of the differences in the inputs, and in the temperatures, pressures and densities of the solution.
_INPUT_STEP, _STATE_STEP = 3.0e-5, 1.0e-5


@dataclass(frozen=True, slots=True)
class CoolingDerivative:
    """Change of the main results per unit of one input.

    Attributes
    ----------
    input : str
        Name of the input.
    value : float
        Its value at the solution.
    maximum_hot_wall_temperature_k, total_heat_load_w, coolant_outlet_temperature_k, coolant_pressure_drop_pa : float
        Change of the result of that name per unit of the input. The wall temperature is that of the
        hottest station of the solution.
    """

    input: str
    value: float
    maximum_hot_wall_temperature_k: float
    total_heat_load_w: float
    coolant_outlet_temperature_k: float
    coolant_pressure_drop_pa: float


@dataclass(frozen=True, slots=True)
class StationDerivatives:
    """Changes along the wall per unit of one input.

    Attributes
    ----------
    input : str
        Name of the input.
    value : float
        Its value at the solution.
    hot_wall_temperature_k, coolant_temperature_k, coolant_pressure_pa, coolant_mach : tuple of float
        Change at every station, in the order of the contour.
    coolant_outlet_temperature_k, coolant_pressure_drop_pa : float
    """

    input: str
    value: float
    hot_wall_temperature_k: tuple[float, ...]
    coolant_temperature_k: tuple[float, ...]
    coolant_pressure_pa: tuple[float, ...]
    coolant_mach: tuple[float, ...]
    coolant_outlet_temperature_k: float
    coolant_pressure_drop_pa: float


class _System(NamedTuple):
    """Equations and geometry that belong to one set of inputs."""

    equations: _Equations
    places: list[_Place]
    paths: list[float]  #: length of each segment along the channel
    areas: list[float]  #: wall area that heats the coolant over each segment
    distances: list[float]  #: from the inlet to each station
    inlet_temperature: float
    inlet_pressure: float
    mass_flow: float


class _Slopes(NamedTuple):
    """Partial derivatives at one station of the solution."""

    wall: float  #: hot-wall temperature
    heat_flux: float
    balance_wall: float
    balance_temperature: float
    balance_pressure: float
    heat_flux_wall: float
    enthalpy_temperature: float
    enthalpy_pressure: float
    density_temperature: float
    density_pressure: float
    sonic_temperature: float  #: logarithm of density times sound speed
    sonic_pressure: float
    coolant: _Bulk
    properties: Any  #: transport properties of the coolant
    warmer: _Bulk
    colder: _Bulk
    higher: _Bulk
    lower: _Bulk


def _system(arguments: Mapping[str, Any]) -> _System:
    if arguments.get("wall_model", "fin") != "fin" or arguments.get("axial_conduction", False):
        raise InputError("Derivatives exist for the fin model without axial conduction.", field="wall_model",
                         code="derivative_not_available")
    contour, gas, channels, coolant = (arguments[name] for name in ("contour", "gas", "channels", "coolant"))
    places, roughness = _places(contour, channels, coolant, {})
    correlation = arguments.get("coolant_correlation", "auto")
    if correlation == "auto":
        correlation = "taylor" if coolant.fluid in _HYDROGEN else "gnielinski"
    conductivity = _wall_property_use(arguments.get("wall_material", "grcop-84"),
                                      arguments.get("wall_thermal_conductivity_w_m_k"))[0]
    equations = _Equations(gas, coolant.fluid, coolant.mass_flow_kg_s, contour.throat_radius_m, conductivity, correlation,
                           arguments.get("gas_radiation", "none"), roughness,
                           _film_factors(arguments.get("film_factors"), len(contour.stations)))
    segments = [place.distance_to(following) for place, following in pairwise(places)]
    paths = [segment / cos(radians(channels.helix_angle_deg)) for segment in segments]
    distances = [0.0]
    for path in paths:
        distances.append(distances[-1] + path)
    return _System(equations, places, paths,
                   [2.0 * pi * place.station.radius_m * segment for place, segment in zip(places, segments)],
                   distances, coolant.inlet_temperature_k, coolant.inlet_pressure_pa, coolant.mass_flow_kg_s)


def _slopes(system: _System, result: RegenChamberResult) -> list[_Slopes]:
    """Partial derivatives of the balances with respect to the solution, station by station."""
    equations = system.equations
    fluid = StatePath(reference_fluid(equations.fluid))
    found = []
    for place, distance in zip(system.places, system.distances):
        station = result.stations[place.number]
        wall, temperature, pressure = (station.hot_wall_temperature_k, station.coolant_temperature_k,
                                       station.coolant_pressure_pa)

        def coolant(t: float, p: float, place: _Place = place, distance: float = distance) -> tuple[_Bulk, float, Any, float]:
            state = fluid.state_tp(t, p)
            properties = transport_from_state(equations.fluid, state)
            return (equations.bulk(place, t, p, state.density_kg_m3, properties, distance), state.enthalpy_j_kg, properties,
                    log(state.density_kg_m3 * state.speed_of_sound_m_s))

        dt, dp, dw = _STATE_STEP * temperature, _STATE_STEP * pressure, _STATE_STEP * wall
        middle, _, properties, _ = coolant(temperature, pressure)
        (warmer, h_warm, _, s_warm), (colder, h_cold, _, s_cold) = coolant(temperature + dt, pressure), coolant(temperature - dt, pressure)
        (higher, h_high, _, s_high), (lower, h_low, _, s_low) = coolant(temperature, pressure + dp), coolant(temperature, pressure - dp)
        above, below = equations.balance(place, middle, wall + dw), equations.balance(place, middle, wall - dw)
        found.append(_Slopes(
            wall, station.heat_flux_w_m2,
            (above[0] - below[0]) / (2.0 * dw),
            (equations.balance(place, warmer, wall)[0] - equations.balance(place, colder, wall)[0]) / (2.0 * dt),
            (equations.balance(place, higher, wall)[0] - equations.balance(place, lower, wall)[0]) / (2.0 * dp),
            (above[1] - below[1]) / (2.0 * dw),
            (h_warm - h_cold) / (2.0 * dt), (h_high - h_low) / (2.0 * dp),
            (warmer.density - colder.density) / (2.0 * dt), (higher.density - lower.density) / (2.0 * dp),
            (s_warm - s_cold) / (2.0 * dt), (s_high - s_low) / (2.0 * dp),
            middle, properties, warmer, colder, higher, lower))
    return found


@numeric_range_guard("inputs")
def cooling_derivatives(build: CoolingBuilder, inputs: Mapping[str, float], *,
                        result: RegenChamberResult | None = None, names: Sequence[str] | None = None,
                        relative_step: float = _INPUT_STEP) -> tuple[CoolingDerivative, ...]:
    """Derivatives of wall temperature, heat load, outlet temperature and pressure drop [1]_.

    Parameters
    ----------
    build : callable
        Returns the arguments of :func:`.solve_regen_chamber` for a mapping of input values. It may
        compute whatever stands between them, such as the hot gas from pressure and mixture ratio.
        The number of stations must not depend on the values.
    inputs : mapping
        Values of the inputs. None of the differentiated ones may be zero.
    result : RegenChamberResult, optional
        Solution for ``build(inputs)``; computed when absent.
    names : sequence of str, optional
        Inputs to differentiate; all of them unless stated.
    relative_step : float, optional
        Step of the differences over the value of the input.

    Returns
    -------
    tuple of CoolingDerivative

    Raises
    ------
    InputError
        ``derivative_not_available`` with the two-dimensional wall or with axial conduction.

    References
    ----------
    .. [1] GRIEWANK-WALTHER-2008. A. Griewank and A. Walther, "Evaluating Derivatives", 2nd ed.,
           SIAM, 2008, https://doi.org/10.1137/1.9780898717761 (bibliographic citation).
    """
    return tuple(CoolingDerivative(name, value, change.peak, change.load, change.outlet, change.drop)
                 for name, value, change in _changes(build, inputs, result, names, relative_step))


@numeric_range_guard("inputs")
def station_derivatives(build: CoolingBuilder, inputs: Mapping[str, float], *,
                        result: RegenChamberResult | None = None, names: Sequence[str] | None = None,
                        relative_step: float = _INPUT_STEP) -> tuple[StationDerivatives, ...]:
    """Derivatives of wall temperature, coolant and its Mach number at every station [1]_.

    Parameters
    ----------
    build, inputs, result, names, relative_step
        As in :func:`cooling_derivatives`.

    Returns
    -------
    tuple of StationDerivatives

    References
    ----------
    .. [1] GRIEWANK-WALTHER-2008. A. Griewank and A. Walther, "Evaluating Derivatives", 2nd ed.,
           SIAM, 2008, https://doi.org/10.1137/1.9780898717761 (bibliographic citation).
    """
    return tuple(StationDerivatives(name, value, change.walls, change.temperatures, change.pressures, change.machs, change.outlet, change.drop)
                 for name, value, change in _changes(build, inputs, result, names, relative_step))


class _Changes(NamedTuple):
    """Changes per unit of an input: of the totals, and at every station in the order of the contour."""

    peak: float
    load: float
    outlet: float
    drop: float
    walls: tuple[float, ...]
    temperatures: tuple[float, ...]
    pressures: tuple[float, ...]
    machs: tuple[float, ...]


def _changes(build: CoolingBuilder, inputs: Mapping[str, float], result: RegenChamberResult | None, names: Sequence[str] | None,
             relative_step: float) -> list[tuple[str, float, _Changes]]:
    """Name, value and changes for every input that is asked for."""
    if not 0.0 < relative_step <= 1e-2:
        raise DomainError("relative_step must lie between 0 and 0.01.", field="relative_step")
    chosen = tuple(inputs) if names is None else tuple(names)
    for name in chosen:
        if name not in inputs:
            raise InputError(f"There is no input {name!r}.", field="names", details={"inputs": sorted(inputs)})
        if inputs[name] == 0.0:
            raise DomainError(f"{name} is zero, and the step of a derivative is a share of the value.", field=name)
    arguments = build(inputs)
    system = _system(arguments)
    if result is None:
        result = solve_regen_chamber(**arguments)
    slopes = _slopes(system, result)
    hottest = max(range(len(slopes)), key=lambda index: slopes[index].wall)
    found = []
    for name in chosen:
        def changed(value: float, name: str = name) -> _System:
            return _system(build({**inputs, name: value}))

        rule = difference_rule(changed, inputs[name], relative_step)
        if any(len(item.places) != len(system.places) for _, item in rule):
            raise InputError("The number of stations depends on the input.", field=name)
        found.append((name, float(inputs[name]), _march(system, slopes, rule, hottest, result)))
    return found


def _march(system: _System, slopes: Sequence[_Slopes], rule: Sequence[tuple[float, _System]], hottest: int,
           result: RegenChamberResult) -> _Changes:
    """Changes of the results per unit of an input.

    ``rule`` holds the equations for changed values of the input with their weights: the weighted sum of a
    quantity over them is the direct effect of the input on it.
    """
    def change(function: Callable[[_System], float]) -> float:
        return fsum(weight * function(item) for weight, item in rule)

    d_temperature = change(lambda item: item.inlet_temperature)
    d_pressure = d_inlet = change(lambda item: item.inlet_pressure)
    d_flow = change(lambda item: item.mass_flow)
    d_load = d_peak = 0.0
    last = len(slopes) - 1
    along: list[tuple[float, float, float, float]] = [(0.0, 0.0, 0.0, 0.0)] * len(slopes)
    for index, here in enumerate(slopes):
        def bulk(item: _System, index: int = index, here: _Slopes = here) -> _Bulk:
            """Coolant of the solution in the channel of these inputs."""
            return item.equations.bulk(item.places[index], here.coolant.temperature, here.coolant.pressure,
                                       here.coolant.density, here.properties, item.distances[index])

        balances = [(weight, item.equations.balance(item.places[index], bulk(item), here.wall)) for weight, item in rule]
        d_wall = -(here.balance_temperature * d_temperature + here.balance_pressure * d_pressure
                   + fsum(weight * values[0] for weight, values in balances)) / here.balance_wall
        d_flux = here.heat_flux_wall * d_wall + fsum(weight * values[1] for weight, values in balances)
        if index == hottest:
            d_peak = d_wall
        place = system.places[index]
        flow = fsum(weight * item.places[index].mass_flux for weight, item in rule) / place.mass_flux
        along[place.number] = (d_wall, d_temperature, d_pressure, result.stations[place.number].coolant_mach * (
            flow - here.sonic_temperature * d_temperature - here.sonic_pressure * d_pressure))
        if index == last:
            break
        there, area = slopes[index + 1], system.areas[index]
        d_heat = d_flux * area + here.heat_flux * fsum(weight * item.areas[index] for weight, item in rule)
        d_load += d_heat
        d_enthalpy = (here.enthalpy_temperature * d_temperature + here.enthalpy_pressure * d_pressure
                      + d_heat / system.mass_flow - here.heat_flux * area * d_flow / system.mass_flow ** 2)

        def pressure(item: _System, state: _Bulk, density: float, index: int = index) -> float:
            place, following = item.places[index], item.places[index + 1]
            return (item.equations.downstream_pressure(place, following, state, item.paths[index], density)
                    - item.equations.junction(place, following, state))

        density = there.coolant.density
        dt, dp = here.warmer.temperature - here.colder.temperature, here.higher.pressure - here.lower.pressure
        known = ((pressure(system, here.warmer, density) - pressure(system, here.colder, density)) / dt * d_temperature
                 + (pressure(system, here.higher, density) - pressure(system, here.lower, density)) / dp * d_pressure
                 + fsum(weight * pressure(item, bulk(item), density) for weight, item in rule))
        dd = _STATE_STEP * density
        by_density = (pressure(system, here.coolant, density + dd) - pressure(system, here.coolant, density - dd)) / (
            2.0 * dd)
        # dh' = h_T dT' + h_p dp' and dp' = known + g_rho (rho_T dT' + rho_p dp')
        thinner = there.density_temperature / there.enthalpy_temperature
        d_pressure = (known + by_density * thinner * d_enthalpy) / (
            1.0 - by_density * (there.density_pressure - thinner * there.enthalpy_pressure))
        d_temperature = (d_enthalpy - there.enthalpy_pressure * d_pressure) / there.enthalpy_temperature
    walls, temperatures, pressures, machs = zip(*along, strict=True)
    return _Changes(d_peak, d_load, d_temperature, d_inlet - d_pressure, walls, temperatures, pressures, machs)
