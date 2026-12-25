"""Rows of the comparison with the dump-cooled engine of NASA TN D-3532.

The heat load is the rise of the enthalpy of the hydrogen between its manifolds. The computed one integrates the
film coefficient over the wall of the drawing at one wall temperature.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from math import cos, fsum, hypot, pi, radians, sin, sqrt, tan
from typing import Any

from rocket_propulsion.compressible.isentropic import mach_from_isentropic
from rocket_propulsion.heat_transfer.regen_chamber import (
    HotGas,
    bartz_coefficient,
    hot_gas_from_reactants,
)
from rocket_propulsion.thermochemistry.species import get_reactant
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

from ..protocol import Comparison, Row

SOURCE = "../../tests/reference_data/hotfire_tn_d3532.json"
INCH, PSI, POUND, RANKINE = 0.0254, 6894.757293168361, 0.45359237, 5.0 / 9.0
#: Pressure of the surroundings that turns the printed gauge pressures into absolute ones, psi.
SURROUNDINGS_PSI = 14.7


def wall_radius(source: Mapping[str, Any], half_angle_deg: float) -> Callable[[float], float]:
    """Radius of the wall over the distance from the injector: cylinder, arc, cone, arc, arc and cone."""
    shape = source["geometry_in"]
    arc, chamber, throat = (shape["wall_arc_radius"] * INCH, 0.5 * shape["chamber_diameter"] * INCH,
                            0.5 * shape["throat_diameter"] * INCH)
    place = shape["injector_to_throat"] * INCH
    angle, opening = radians(half_angle_deg), radians(shape["exit_half_angle_deg"])
    long_arc, fall = arc * sin(angle), arc * (1.0 - cos(angle))
    cone = ((chamber - throat) - 2.0 * fall) / tan(angle)
    start = place - 2.0 * long_arc - cone
    after, rise = arc * sin(opening), arc * (1.0 - cos(opening))

    def radius(x: float) -> float:
        if x <= start:
            return chamber
        if x <= start + long_arc:
            return chamber - (arc - sqrt(arc ** 2 - (x - start) ** 2))
        if x <= start + long_arc + cone:
            return chamber - fall - (x - start - long_arc) * tan(angle)
        if x <= place + after:
            return throat + (arc - sqrt(arc ** 2 - (x - place) ** 2))
        return throat + rise + (x - place - after) * tan(opening)

    return radius


def predicted_load(source: Mapping[str, Any], gas: HotGas, half_angle_deg: float, wall_k: float, segments: int = 1500
                   ) -> float:
    """Heat that the gas gives to a wall of one temperature, W."""
    shape, radius = source["geometry_in"], wall_radius(source, half_angle_deg)
    throat, place, end = 0.5 * shape["throat_diameter"] * INCH, shape["injector_to_throat"] * INCH, shape["injector_to_exit"] * INCH
    points = [end * k / segments for k in range(segments + 1)]
    radii = [radius(x) for x in points]
    loads = []
    for first, second, before, behind in zip(points, points[1:], radii, radii[1:]):
        middle, mean = 0.5 * (first + second), 0.5 * (before + behind)
        ratio = (mean / throat) ** 2
        branch = "area_ratio_subsonic" if middle < place else "area_ratio_supersonic"
        mach = 1.0 if abs(ratio - 1.0) < 1e-9 else mach_from_isentropic(branch, ratio, gas.gamma)
        film, recovery = bartz_coefficient(gas, throat_radius_m=throat, area_ratio=ratio, mach=mach, wall_temperature_k=wall_k)
        loads.append(film * (recovery - wall_k) * 2.0 * pi * mean * hypot(second - first, behind - before))
    return fsum(loads)


def measured_load(firing: Mapping[str, Any], fluid: str = "parahydrogen") -> float:
    """Flow times the rise of the enthalpy between the manifolds, W."""
    states = [reference_fluid(fluid).state_tp(
        0.5 * sum(firing[f"{side}_temperature_r"]) * RANKINE,
        (0.5 * sum(firing[f"{side}_pressure_psig"]) + SURROUNDINGS_PSI) * PSI) for side in ("inlet", "outlet")]
    return firing["coolant_flow_lb_s"] * POUND * (states[1].enthalpy_j_kg - states[0].enthalpy_j_kg)


def gas_state(source: Mapping[str, Any], firing: Mapping[str, Any], *, efficiency_corrected: bool) -> tuple[HotGas, float]:
    """Hot gas of a firing and the root of its temperature over that of complete combustion."""
    fuel, oxidizer = get_reactant("H2"), get_reactant("O2(L)")
    ratio = firing["oxidizer_fuel_ratio"]
    gas = hot_gas_from_reactants(
        reactants={fuel.key: 1.0, oxidizer.key: ratio * fuel.molecular_mass_kg_mol / oxidizer.molecular_mass_kg_mol},
        chamber_pressure_pa=(source["nominal_chamber_pressure_psig"] + SURROUNDINGS_PSI) * PSI,
        throat_radius_of_curvature_m=source["geometry_in"]["wall_arc_radius"] * INCH)
    if not efficiency_corrected:
        return gas, 1.0
    printed = firing["calculated_chamber_temperature_r"] * RANKINE
    efficiency = sqrt(printed / gas.chamber_temperature_k)
    return replace(gas, chamber_temperature_k=printed,
                   characteristic_velocity_m_s=gas.characteristic_velocity_m_s * efficiency), efficiency


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Heat load of three firings for the range of wall temperatures."""
    source, inputs = data[SOURCE], text["inputs"]
    wall, angle = inputs["wall_temperature_k"], inputs["convergence_half_angle_deg"]
    rows, extra = [], {}
    for number, firing in source["firings"].items():
        gas, efficiency = gas_state(source, firing, efficiency_corrected=True)
        nominal, *band = (predicted_load(source, gas, angle, temperature, inputs["segments"])
                          for temperature in (wall["nominal"], *wall["band"]))
        rows.append(Row("heat load", {"firing": int(number)}, measured_load(firing), nominal, band=(min(band), max(band))))
        extra[f"firing {number}"] = {"efficiency_of_the_characteristic_velocity": efficiency,
                                     "with_normal_hydrogen_w": measured_load(firing, "normal_hydrogen")}
    return Comparison(rows, extra=extra)
