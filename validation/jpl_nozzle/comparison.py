"""Rows of the comparison with the cooled nozzle of JPL TR 32-415.

Everything that the comparison may choose stands in ``declaration.json``. Heat transfer is
calculated at the measured wall temperature, so that only the film coefficient is judged.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import pairwise
from math import cos, fsum, hypot, pi, radians, sin, sqrt, tan
from typing import Any

from rocket_propulsion.compressible.isentropic import calculate_isentropic, mach_from_isentropic
from rocket_propulsion.core.constants import MOLAR_GAS_CONSTANT_J_MOL_K
from rocket_propulsion.geometry.contour_flow import contour_wall_pressure
from rocket_propulsion.geometry.hall_throat import HallThroatModel, evaluate_hall_throat
from rocket_propulsion.geometry.nozzle_contour import NozzleContour, NozzleStation
from rocket_propulsion.heat_transfer.convection import rte_coolant_nusselt
from rocket_propulsion.heat_transfer.regen_chamber import HotGas, bartz_coefficient
from rocket_propulsion.thermochemistry.species import get_species
from rocket_propulsion.thermochemistry.transport import mixture_transport_properties

from ..protocol import Check, Comparison, Row

INCH, PSI, RANKINE, POUND = 0.0254, 6894.757293168361, 5.0 / 9.0, 0.45359237
#: W/m^2 in one BTU/(s in^2), and W/(m^2 K) in 1e-4 BTU/(s in^2 degF).
FLUX = 1055.05585262 / INCH ** 2
COEFFICIENT = 1e-4 * FLUX / RANKINE


@dataclass(frozen=True, slots=True)
class Air:
    """Properties of air at one temperature, from the species data of the library."""

    cp: float
    viscosity: float
    prandtl: float
    gas_constant: float

    @property
    def gamma(self) -> float:
        return self.cp / (self.cp - self.gas_constant)


def air(temperature_k: float, fractions: Mapping[str, float]) -> Air:
    """Frozen mixture at ``temperature_k``."""
    found = mixture_transport_properties(fractions, temperature_k, reacting=False)
    molar = fsum(share * get_species(name).molecular_mass_kg_mol for name, share in found.mole_fractions)
    return Air(found.frozen_cp_j_kg_k, found.viscosity_pa_s, found.frozen_prandtl,
               MOLAR_GAS_CONSTANT_J_MOL_K / molar)


def _mach(area_ratio: float, downstream: bool, gamma: float) -> float:
    if area_ratio <= 1.0:
        return 1.0
    return mach_from_isentropic(f"area_ratio_{'supersonic' if downstream else 'subsonic'}", area_ratio, gamma)


@dataclass(frozen=True, slots=True)
class Test:
    """One run in SI units with the gas at its stagnation temperature."""

    number: int
    pressure: float
    temperature: float
    mass_flow: float
    gas: Air
    characteristic_velocity: float
    throat_reynolds: float
    group: str


def _tests(text: Mapping[str, Any], data: Mapping[str, Any]) -> list[Test]:
    rule, fractions = text["groups"], text["inputs"]["air"]
    diameter = data["data/nozzle.json"]["throat_diameter_in"] * INCH
    found = []
    for number, _, pressure, temperature, flow, *_ in data["data/tests.json"]["tests"]:
        kelvin, kilograms = temperature * RANKINE, flow * POUND
        gas = air(kelvin, fractions)
        g = gas.gamma
        velocity = sqrt(gas.gas_constant * kelvin / g) * ((g + 1.0) / 2.0) ** ((g + 1.0) / (2.0 * (g - 1.0)))
        sonic = air(kelvin * 2.0 / (g + 1.0), fractions)
        reynolds = 4.0 * kilograms / (pi * diameter * sonic.viscosity)
        turbulent = (reynolds >= rule["turbulent_throat_reynolds"]
                     and pressure >= rule["turbulent_stagnation_pressure_psia"])
        found.append(Test(number, pressure * PSI, kelvin, kilograms, gas, velocity, reynolds,
                          "turbulent" if turbulent else "laminarising"))
    return found


def _coefficients(test: Test, area_ratio: float, downstream: bool, wall_k: float, nozzle: Mapping[str, Any],
                  fractions: Mapping[str, float]) -> dict[str, float]:
    """Film coefficient of the two formulas at one plug."""
    gas, mach = test.gas, _mach(area_ratio, downstream, test.gas.gamma)
    hot = HotGas(test.pressure, test.temperature, test.characteristic_velocity, gas.cp, gas.viscosity, gas.prandtl,
                 gas.gamma, nozzle["throat_arc_radius_in"] * INCH)
    radius = nozzle["throat_radius_in"] * INCH
    bartz, _ = bartz_coefficient(hot, throat_radius_m=radius, area_ratio=area_ratio, mach=mach,
                                 wall_temperature_k=wall_k)
    stream = air(test.temperature / (1.0 + 0.5 * (gas.gamma - 1.0) * mach * mach), fractions)
    diameter = 2.0 * radius * sqrt(area_ratio)
    flux = test.pressure / test.characteristic_velocity / area_ratio
    nusselt = rte_coolant_nusselt(flux * diameter / stream.viscosity, stream.prandtl).value
    conductivity = stream.viscosity * stream.cp / stream.prandtl
    return {"bartz": bartz, "pipe_flow": nusselt * conductivity / diameter}


def _heat_transfer(text: Mapping[str, Any], data: Mapping[str, Any], tests: list[Test]) -> tuple[list[Row], list[Check]]:
    nozzle, fractions = data["data/nozzle.json"], text["inputs"]["air"]
    plugs = {name: (z, ratio) for name, z, ratio, *_ in nozzle["plugs"]}
    stated = next(q for q in text["quantities"] if q["name"] == "heat_transfer_coefficient")["measurement_uncertainty"]
    region = stated["applies_directly"]
    recovery, misprinted = text["data_checks"]["recovery_factor"], text["data_checks"]["known_misprints"]
    by_test: dict[int, list[tuple[str, float, int, int, float]]] = {}
    for number, plug, flux, wall, stream, coefficient in data["data/heat_transfer.json"]["rows"]:
        if coefficient is not None and flux is not None:
            by_test.setdefault(number, []).append((plug, flux, wall, stream, coefficient))
    rows, residuals = [], []
    loads = []
    for test in tests:
        stations = []
        for plug, flux, wall, stream, coefficient in by_test[test.number]:
            z, ratio = plugs[plug]
            measured = coefficient * COEFFICIENT
            direct = (ratio <= region["largest_area_ratio"]
                      and test.pressure >= region["smallest_stagnation_pressure_psia"] * PSI
                      and test.temperature >= region["smallest_stagnation_temperature_rankine"] * RANKINE)
            bound = (stated["smallest"], stated["smallest"] if direct else stated["largest"])
            computed = _coefficients(test, ratio, z > nozzle["throat_position"], wall * RANKINE, nozzle, fractions)
            for model, value in computed.items():
                rows.append(Row("heat_transfer_coefficient",
                                {"model": model, "group": test.group, "test": test.number, "plug": plug,
                                 "z_over_length": z, "throat_reynolds": round(test.throat_reynolds, -3)},
                                measured, value, (bound[0] * measured, bound[1] * measured)))
            adiabatic = stream + recovery * (test.temperature / RANKINE - stream)
            from_coefficient = coefficient * 1e-4 * (adiabatic - wall)
            residuals.append((abs(from_coefficient / flux - 1.0), test.number, plug))
            printed = from_coefficient if [test.number, plug] in misprinted else flux
            stations.append((z * nozzle["length_in"] * INCH, nozzle["throat_radius_in"] * INCH * sqrt(ratio),
                             printed * FLUX, {model: value * (adiabatic - wall) * RANKINE
                                           for model, value in computed.items()}))
        loads.append((test, stations))
    load_bound = next(q for q in text["quantities"] if q["name"] == "heat_load")["measurement_uncertainty"]
    for test, stations in loads:
        measured = _load([(z, r, q) for z, r, q, _ in stations])
        for model in ("bartz", "pipe_flow"):
            computed = _load([(z, r, q[model]) for z, r, _, q in stations])
            rows.append(Row("heat_load", {"model": model, "group": test.group, "test": test.number,
                                          "plugs": len(stations)},
                            measured, computed, (load_bound["smallest"] * measured, load_bound["largest"] * measured)))
    limit = text["data_checks"]["film_coefficient"]
    clean = [item for item in residuals if [item[1], item[2]] not in misprinted]
    misprints = [round(size, 3) for size, number, plug in residuals if [number, plug] in misprinted]
    outside = [(round(size, 3), number, plug) for size, number, plug in clean if size > limit]
    return rows, [Check("q = h (T_aw - T_w) with the adiabatic wall temperature recomputed", not outside,
                        f"{len(clean)} plugs within {max(clean)[0]:.3f}; limit {limit}; known misprints {misprints}")]


def _load(stations: list[tuple[float, float, float]]) -> float:
    """Heat into the wall between the first and the last plug; two plugs at one place are averaged."""
    merged: dict[float, list[tuple[float, float]]] = {}
    for z, radius, flux in stations:
        merged.setdefault(z, []).append((radius, flux))
    points = [(z, items[0][0], fsum(flux for _, flux in items) / len(items)) for z, items in sorted(merged.items())]
    return fsum(pi * (r0 + r1) * hypot(z1 - z0, r1 - r0) * 0.5 * (q0 + q1)
                for (z0, r0, q0), (z1, r1, q1) in pairwise(points))


def contour(nozzle: Mapping[str, Any], gamma: float, stations: int = 241) -> NozzleContour:
    """The nozzle behind its throat: an arc and a cone, with a short piece in front for the generator's record."""
    radius, arc = nozzle["throat_radius_in"], nozzle["throat_arc_radius_in"]
    angle = radians(nozzle["divergent_half_angle_deg"])
    end = (1.0 - nozzle["throat_position"]) * nozzle["length_in"]
    joint = arc * sin(angle)

    def wall(x: float) -> float:
        if x <= joint:
            return radius + arc - sqrt(arc * arc - x * x)
        return radius + arc * (1.0 - cos(angle)) + (x - joint) * tan(angle)

    points = []
    for k in range(-1, stations):
        x = end * k / (stations - 1)
        r = wall(abs(x))
        ratio = (r / radius) ** 2
        flow = calculate_isentropic(_mach(ratio, x > 0.0, gamma), gamma)
        points.append(NozzleStation(x * INCH, r * INCH, pi * (r * INCH) ** 2, ratio, flow.mach,
                                    flow.pressure_total_ratio, flow.temperature_total_ratio))
    exit_radius = wall(end)
    return NozzleContour(
        contour="arc and cone", throat_radius_m=radius * INCH, chamber_radius_m=points[0].radius_m,
        exit_radius_m=exit_radius * INCH, converging_length_m=-points[0].x_m, diverging_length_m=end * INCH,
        total_length_m=end * INCH - points[0].x_m, throat_area_m2=pi * (radius * INCH) ** 2,
        exit_area_m2=pi * (exit_radius * INCH) ** 2, area_ratio=(exit_radius / radius) ** 2,
        half_angle_deg=nozzle["divergent_half_angle_deg"], stations=tuple(points))


def _hall(nozzle: Mapping[str, Any], gamma: float, position_m: float) -> float:
    """Wall pressure over stagnation pressure of the second-order throat expansion at ``position_m``."""
    model = HallThroatModel(nozzle["throat_radius_in"] * INCH, nozzle["throat_arc_radius_in"] * INCH, gamma)

    def at(parameter: float) -> Any:
        return evaluate_hall_throat(model=model, axial_parameter=parameter, radius_fraction=1.0, radial_basis="wall")

    # The axial position is proportional to the parameter.
    scale = at(1e-3).x_m / 1e-3
    return calculate_isentropic(at(position_m / scale).mach, gamma).pressure_total_ratio


def _wall_pressure(text: Mapping[str, Any], data: Mapping[str, Any], tests: list[Test]) -> list[Row]:
    nozzle, table = data["data/nozzle.json"], data["data/wall_pressure.json"]
    by_number = {test.number: test for test in tests}
    rule = next(q for q in text["quantities"] if q["name"] == "wall_pressure")
    rows = []
    for group in text["groups"]["stagnation_temperature_rankine"]:
        members = [(entry[2], entry[3]) for entry in table["tests"]
                   if group["from"] <= by_number[entry[0]].temperature / RANKINE <= group["to"]]
        gamma = air(group["nominal"] * RANKINE, text["inputs"]["air"]).gamma
        shape = contour(nozzle, gamma)
        for tap, z, ratio in table["taps"]:
            values = [pressures[tap - 1] for separated, pressures in members
                      if pressures[tap - 1] is not None and (separated is None or tap < separated)]
            if len(values) < rule["smallest_number_of_tests"]:
                continue
            position = (z - nozzle["throat_position"]) * nozzle["length_in"] * INCH
            condition = {"group": group["name"], "tap": tap, "z_over_length": z, "tests": len(values),
                         "spread": round(statistics.stdev(values), 5)}
            measured = statistics.median(values)
            one = calculate_isentropic(_mach(ratio, position > 0.0, gamma), gamma).pressure_total_ratio
            rows.append(Row("wall_pressure", {"model": "one_dimensional", **condition}, measured, one))
            if position > 0.0:
                sample = contour_wall_pressure(shape, gamma, [position])[0]
                rows.append(Row("wall_pressure", {"model": "contour_flow", **condition}, measured,
                                sample.pressure_total_ratio, numerical_error=sample.pressure_total_ratio_error))
            if abs(position) <= rule["throat_expansion_within_throat_radii"] * nozzle["throat_radius_in"] * INCH:
                rows.append(Row("wall_pressure", {"model": "throat_expansion", **condition}, measured,
                                _hall(nozzle, gamma, position)))
    return rows


def _checks(text: Mapping[str, Any], data: Mapping[str, Any], tests: list[Test]) -> list[Check]:
    """Relations inside the tables that do not need a model of heat transfer."""
    nozzle, limits = data["data/nozzle.json"], text["data_checks"]
    area = nozzle["throat_area_in2"] * INCH ** 2
    ratios = [test.mass_flow * test.characteristic_velocity / (test.pressure * area) for test in tests]
    low, high = limits["mass_flow_ratio"]
    found = [Check("measured mass flow over the ideal one", all(low <= value <= high for value in ratios),
                   f"{min(ratios):.3f} to {max(ratios):.3f}, median {statistics.median(ratios):.3f}, "
                   f"for {len(ratios)} tests; limits {low} and {high}")]
    shape = contour(nozzle, 1.35)
    places = [(name, z, ratio) for name, z, ratio, *_ in nozzle["plugs"]]
    places += [(f"tap {tap}", z, ratio) for tap, z, ratio in data["data/wall_pressure.json"]["taps"]]
    known = limits["known_positions"]
    deviations = {}
    for name, z, ratio in places:
        x = (z - nozzle["throat_position"]) * nozzle["length_in"] * INCH
        if x > 0.0:
            k = min(range(len(shape.stations)), key=lambda i: abs(shape.stations[i].x_m - x))
            deviations[name] = ratio / shape.stations[k].area_ratio - 1.0
    outside = {name: round(value, 3) for name, value in deviations.items() if abs(value) > limits["area_ratio"]}
    found.append(Check("area ratios behind the throat against the drawing", set(outside) == set(known),
                       f"{len(deviations)} places, outside {limits['area_ratio']}: {outside}"))
    table = data["data/heat_transfer.json"]["rows"]
    first, second = limits["repeated_tests"]
    one = {row[1]: row[5] for row in table if row[0] == first and row[5] is not None}
    two = {row[1]: row[5] for row in table if row[0] == second and row[5] is not None}
    changes = sorted(abs(one[plug] / two[plug] - 1.0) for plug in one if plug in two)
    found.append(Check(f"tests {first} and {second}, which repeat each other",
                       changes[-1] <= limits["repeatability"]["largest"]
                       and statistics.median(changes) <= limits["repeatability"]["median"],
                       f"film coefficients of {len(changes)} plugs differ by {statistics.median(changes):.3f} in the "
                       f"median and {changes[-1]:.3f} at most"))
    return found


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Rows and checks of the declared comparison."""
    tests = _tests(text, data)
    heat, film = _heat_transfer(text, data, tests)
    groups = {name: [test.number for test in tests if test.group == name] for name in ("turbulent", "laminarising")}
    return Comparison([*heat, *_wall_pressure(text, data, tests)], [*_checks(text, data, tests), *film],
                      {"groups": groups, "throat_reynolds": {str(t.number): round(t.throat_reynolds, -3) for t in tests}})
