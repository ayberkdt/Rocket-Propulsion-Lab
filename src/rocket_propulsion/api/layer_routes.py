"""HTTP route for the boundary layer of a nozzle, and what the cooling routes need of it.

The handler translates JSON to :mod:`rocket_propulsion.heat_transfer.nozzle_layer`, which documents the equations and their sources;
``docs/NOZZLE_BOUNDARY_LAYER.md`` shows what was compared with measurements. Responses are strict JSON.
"""

from __future__ import annotations

from dataclasses import asdict
from functools import lru_cache
from itertools import pairwise
from math import ceil, fsum, pi, sqrt
from typing import Any

from rocket_propulsion.api.aero_routes import _clean, _integer, _number, _positive, _text
from rocket_propulsion.compressible.isentropic import mach_from_isentropic
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.heat_transfer.layer_gas import (
    LayerGas,
    equilibrium_layer_gas,
    frozen_layer_gas,
)
from rocket_propulsion.heat_transfer.nozzle_layer import (
    CLOSURES,
    MEASURED_OVER_COMPUTED,
    layer_loss,
    nozzle_edge,
    solve_nozzle_layer,
    thickness_behind_cylinder,
)
from rocket_propulsion.heat_transfer.regen_chamber import (
    HotGas,
    bartz_coefficient,
    hot_gas_from_reactants,
)
from rocket_propulsion.thermochemistry import (
    EquilibriumProblem,
    LocalEquilibriumProvider,
    get_propellant_pair,
    reactants_for_mass_ratio,
)
from rocket_propulsion.thermochemistry.species import thermochemical_data_set

__all__ = ["LAYER_ROUTES", "layer_gas_of", "layer_of_cooling", "read_closure"]

#: Exit pressure of the one-dimensional flow over the lowest pressure of the table of the gas.
_MARGIN = 2.5


@lru_cache(maxsize=16)
def _burned_gas(pair: str, ratio: float, pressure: float, curvature_radius: float, _data_set: str) -> HotGas:
    return hot_gas_from_reactants(reactants=reactants_for_mass_ratio(get_propellant_pair(pair), ratio), chamber_pressure_pa=pressure,
                                  throat_radius_of_curvature_m=curvature_radius)


@lru_cache(maxsize=8)
def _layer_gas(pair: str, ratio: float, pressure: float, lowest_pressure: float, chemistry: str, _data_set: str) -> LayerGas:
    reactants = reactants_for_mass_ratio(get_propellant_pair(pair), ratio)
    if chemistry == "equilibrium":
        return equilibrium_layer_gas(reactants, chamber_pressure_pa=pressure, lowest_pressure_pa=lowest_pressure)
    chamber = LocalEquilibriumProvider().solve(EquilibriumProblem.hp(reactants, pressure_pa=pressure))
    return frozen_layer_gas({item.species: item.mole_fraction for item in chamber.species if item.mole_fraction > 1.0e-6},
                            chamber_temperature_k=chamber.temperature_k)


def layer_gas_of(pair: str, ratio: float, pressure: float, *, area_ratio: float, gamma: float, chemistry: str = "equilibrium") -> LayerGas:
    """Gas of a boundary layer between a chamber and the exit of its nozzle; repeated questions are answered from memory.

    Parameters
    ----------
    pair : str
        Propellant pair.
    ratio, pressure : float
        Mixture ratio and chamber pressure in Pa.
    area_ratio, gamma : float
        Exit area over throat area, and the heat capacity ratio that gives the lowest pressure of the table.
    chemistry : {"equilibrium", "frozen"}
    """
    if chemistry not in ("equilibrium", "frozen"):
        raise InputError("chemistry must be equilibrium or frozen.", field="chemistry")
    head = 1.0 + 0.5 * (gamma - 1.0) * mach_from_isentropic("area_ratio_supersonic", area_ratio, gamma)**2
    return _layer_gas(pair, ratio, pressure, pressure * head**(gamma / (1.0 - gamma)) / _MARGIN, chemistry, thermochemical_data_set())


def read_closure(payload: dict[str, Any]) -> str:
    """Closure of the layer that a request names."""
    closure = _text(payload, "closure", "two_layer_wall")
    if closure not in CLOSURES:
        raise InputError(f"closure must be one of {', '.join(CLOSURES)}.", field="closure", details={"supported": list(CLOSURES)})
    return closure


def nozzle_layer_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Boundary layer along a chamber and nozzle: heat flux, shear, thicknesses and the loss of specific impulse [1]_, [2]_.

    Parameters
    ----------
    payload : dict
        propellant_pair : str, default "LOX_LH2"; oxidizer_fuel_ratio : float, default the usual one of the pair
        chamber_pressure_pa, throat_area_m2, area_ratio : float, default 7e6, 0.01, 10
        contour : {"conical", "preliminary"}, default "conical"; half_angle_deg : float, default 15
        chamber_radius_ratio : float, default 2.5; chamber_length_m : float, default 0.15
            Cylinder in front of the contour. The layer begins at its injector end.
        wall : {"temperature", "adiabatic"}, default "temperature"; wall_temperature_k : float, default 800
        closure : {"two_layer_wall", "two_layer", "mixing_length", "laminar"}, default "two_layer_wall"
        chemistry : {"equilibrium", "frozen"}, default "equilibrium"
        nodes : int, default 80; spacing : float, default 0.06
            Cells across the layer, and distance of the stations over the wall radius at the throat.

    Returns
    -------
    dict
        ``stations`` with the layer and the heat flux of Bartz's formula on the same wall, ``heat_load_w``, for the default closure
        ``measured_heat_load_w`` with the range in which the comparisons with measurements would place the true load, ``loss`` with the
        boundary-layer efficiency, and the error of the energy balance.

    References
    ----------
    .. [1] NASA-TM-83207. Harris and Blanchard, NASA TM 83207, 1982. https://ntrs.nasa.gov/citations/19830024829
    .. [2] NASA-CR-2742-STAN5. Crawford and Kays, NASA CR-2742, 1976. https://ntrs.nasa.gov/citations/19770009347
    """
    pair = get_propellant_pair(_text(payload, "propellant_pair", "LOX_LH2"))
    ratio = _positive(payload, "oxidizer_fuel_ratio", pair.reference_oxidizer_fuel_ratio)
    pressure, throat_area = _positive(payload, "chamber_pressure_pa", 7.0e6), _positive(payload, "throat_area_m2", 0.01)
    area_ratio, throat = _number(payload, "area_ratio", 10.0), sqrt(throat_area / pi)
    gas = _burned_gas(pair.key, ratio, pressure, throat, thermochemical_data_set())
    shape = _text(payload, "contour", "conical")
    if shape not in ("conical", "preliminary"):
        raise InputError("contour must be conical or preliminary.", field="contour")
    contour = generate_nozzle_contour(
        contour=shape, throat_area_m2=throat_area, area_ratio=area_ratio, gamma=gas.gamma,
        half_angle_deg=_number(payload, "half_angle_deg", 15.0), chamber_radius_ratio=_number(payload, "chamber_radius_ratio", 2.5), station_count=121)
    x, radius = [item.x_m for item in contour.stations], [item.radius_m for item in contour.stations]
    length = _number(payload, "chamber_length_m", 0.15)
    if length < 0.0:
        raise DomainError("The length of the chamber must not be negative.", field="chamber_length_m")
    if length > 0.0:
        parts = max(4, ceil(length / (x[1] - x[0])))
        if parts > 2000:
            raise DomainError("The chamber is too long for this nozzle.", field="chamber_length_m")
        x = [*(x[0] - length * (1.0 - k / parts) for k in range(parts)), *x]
        radius = [*([radius[0]] * parts), *radius]
    wall = _text(payload, "wall", "temperature")
    if wall not in ("temperature", "adiabatic"):
        raise InputError("wall must be temperature or adiabatic.", field="wall")
    given = _positive(payload, "wall_temperature_k", 800.0)
    layer_gas = layer_gas_of(pair.key, ratio, pressure, area_ratio=area_ratio, gamma=gas.gamma, chemistry=_text(payload, "chemistry", "equilibrium"))
    edge = nozzle_edge(layer_gas, pressure, x, radius, spacing=_positive(payload, "spacing", 0.06))
    layer = solve_nozzle_layer(layer_gas, edge, given if wall == "temperature" else lambda _: None, closure=read_closure(payload),
                               nodes=_integer(payload, "nodes", 80, 20, 400))
    rows = []
    for item in layer.stations:
        row = asdict(item)
        section = max(1.0, (item.radius_m / throat)**2)
        if wall == "temperature":
            mach = mach_from_isentropic(f"area_ratio_{'subsonic' if item.x_m < 0.0 else 'supersonic'}", section, gas.gamma)
            coefficient, recovery = bartz_coefficient(gas, throat_radius_m=throat, area_ratio=section, mach=mach, wall_temperature_k=given)
            row["bartz_heat_flux_w_m2"] = coefficient * (recovery - given)
        rows.append(row)
    loss, peak = layer_loss(layer, edge), max(layer.stations, key=lambda item: item.heat_flux_w_m2)
    judged = wall == "temperature" and layer.closure == "two_layer_wall"
    return _clean({
        "stations": rows, "heat_load_w": layer.heat_load_w, "peak_heat_flux_w_m2": peak.heat_flux_w_m2, "peak_x_m": peak.x_m,
        "measured_heat_load_w": [share * layer.heat_load_w for share in MEASURED_OVER_COMPUTED] if judged else None,
        "bartz_heat_load_w": _load(rows) if wall == "temperature" else None, "loss": loss, "energy_error": layer.energy_error,
        "closure": layer.closure, "chemistry": layer.chemistry, "gas": gas, "warnings": list(layer.warnings)})


def _load(rows: list[dict[str, Any]]) -> float:
    """Heat of Bartz's formula through the wall, by trapezoids along it."""
    return fsum(pi * (a["radius_m"] * a["bartz_heat_flux_w_m2"] + b["radius_m"] * b["bartz_heat_flux_w_m2"]) * (b["distance_m"] - a["distance_m"])
                for a, b in pairwise(rows))


def layer_of_cooling(payload: dict[str, Any], arguments: dict[str, Any]) -> tuple[LayerGas, dict[str, Any]]:
    """Gas of the boundary layer in a cooled chamber, and the options of the layer that a request names.

    Parameters
    ----------
    payload : dict
        ``propellant_pair``, ``closure`` and ``chamber_length_m``: a cylinder between injector and contour, along which the layer grows on a
        wall of 800 K. It is not part of the cooling. Zero lets the layer begin at the contour.
    arguments : dict
        Arguments of :func:`~rocket_propulsion.heat_transfer.regen_chamber.solve_regen_chamber`.

    Returns
    -------
    tuple
        For :func:`~rocket_propulsion.heat_transfer.layer_cooling.solve_layer_cooling`.
    """
    pair, gas, contour = get_propellant_pair(_text(payload, "propellant_pair", "LOX_CH4")), arguments["gas"], arguments["contour"]
    closure, length = read_closure(payload), _number(payload, "chamber_length_m", 0.15)
    layer_gas = layer_gas_of(pair.key, pair.reference_oxidizer_fuel_ratio, gas.chamber_pressure_pa, area_ratio=contour.stations[-1].area_ratio,
                             gamma=gas.gamma)
    begun = None if length == 0.0 else thickness_behind_cylinder(
        layer_gas, gas.chamber_pressure_pa, length_m=length, radius_m=contour.stations[0].radius_m, throat_radius_m=contour.throat_radius_m,
        wall_temperature_k=800.0, closure=closure)
    return layer_gas, {"closure": closure, "inlet_momentum_thickness_m": begun}


LAYER_ROUTES = {"/api/v1/nozzle-layer": nozzle_layer_route}
