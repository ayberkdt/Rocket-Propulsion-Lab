"""Rows of the comparison of the boundary layer with the heat-sink chamber of NASA TN D-6396."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from math import cos, radians, sin, sqrt, tan
from statistics import fmean, mean
from typing import Any

from rocket_propulsion.heat_transfer.layer_gas import (
    Expansion,
    LayerGas,
    equilibrium_layer_gas,
    expand,
    frozen_layer_gas,
)
from rocket_propulsion.heat_transfer.nozzle_layer import (
    NozzleLayer,
    nozzle_edge,
    solve_nozzle_layer,
)
from rocket_propulsion.heat_transfer.regen_chamber import bartz_coefficient, hot_gas_from_reactants
from rocket_propulsion.thermochemistry.equilibrium import (
    EquilibriumProblem,
    LocalEquilibriumProvider,
)
from rocket_propulsion.thermochemistry.species import get_reactant
from rocket_propulsion.thermochemistry.transport import mixture_transport_properties

from ..protocol import Check, Comparison, Row

TABLE, AXIAL = "../../tests/reference_data/hotfire_tn_d6396.json", "data/axial.json"


def wall_shape(axial: Mapping[str, Any]) -> tuple[Callable[[float], float], float]:
    """Radius over the axial distance, both in centimetres, and the end of the cylinder."""
    rows = {station: (x, d) for station, x, d in axial["contour"]["rows"]}
    chamber, throat = 0.5 * rows[1][1], 0.5 * rows[7][1]
    big, small = axial["inlet_wall_radius_cm"], axial["throat_wall_radius_cm"]
    down, up = radians(axial["convergent_half_angle_deg"]), radians(axial["divergent_half_angle_deg"])
    near = -small * sin(down)
    low, high = throat + small * (1.0 - cos(down)), chamber - big * (1.0 - cos(down))
    far = near - (high - low) / tan(down)
    begin, corner = far - big * sin(down), small * sin(up)

    def radius(x: float) -> float:
        if x <= begin:
            return chamber
        if x < far:
            return chamber - big + sqrt(big**2 - (x - begin) ** 2)
        if x < near:
            return high - (x - far) * tan(down)
        if x < corner:
            return throat + small - sqrt(small**2 - x * x)
        return throat + small * (1.0 - cos(up)) + (x - corner) * tan(up)

    return radius, begin


class Chamber:
    """The chamber with the wall temperature that all readings share."""

    def __init__(self, text: Mapping[str, Any], data: Mapping[str, Any]) -> None:
        self.axial, self.grid = data[AXIAL], text["inputs"]["grid"]
        self.radius, _ = wall_shape(self.axial)
        start, end = self.axial["injector_face_cm"], self.axial["exit_cm"]
        self.x = sorted({start * (1.0 - k / 200) for k in range(201)} | {end * k / 150 for k in range(151)})
        self.walls = {place: mean(mean(run[place]["wall_k"]) for run in data[TABLE]["readings"].values())
                      for place in ("chamber", "throat")}
        self.throat_cm = self.radius(0.0)
        self.contraction = (self.radius(start) / self.throat_cm) ** 2

    def wall_temperature(self, chamber_k: float, throat_k: float) -> Callable[[float], float]:
        """Linear in the area ratio to the power -0.8 between the two measured places; ``x`` in metres."""
        lowest = self.contraction**-0.8

        def at(x: float) -> float:
            share = (self.radius(100.0 * x) / self.throat_cm) ** -1.6
            return chamber_k + (throat_k - chamber_k) * (share - lowest) / (1.0 - lowest)

        return at

    def layer(self, gas: LayerGas, pressure: float, wall: Callable[[float], float], closure: str = "mixing_length") -> NozzleLayer:
        edge = nozzle_edge(gas, pressure, [0.01 * x for x in self.x], [0.01 * self.radius(x) for x in self.x],
                           spacing=self.grid["spacing"])
        return solve_nozzle_layer(gas, edge, wall, closure=closure, nodes=self.grid["nodes"])


class Reading:
    """Combustion gas of one reading."""

    def __init__(self, pressure_mpa: float, percent_hydrogen: float) -> None:
        fuel, oxidizer = get_reactant("H2"), get_reactant("O2(L)")
        ratio = (100.0 - percent_hydrogen) / percent_hydrogen
        self.pressure = 1e6 * pressure_mpa
        self.amounts = {fuel.key: 1.0, oxidizer.key: ratio * fuel.molecular_mass_kg_mol / oxidizer.molecular_mass_kg_mol}
        self.solver = LocalEquilibriumProvider()
        self.equilibrium = equilibrium_layer_gas(self.amounts, chamber_pressure_pa=self.pressure,
                                                 lowest_pressure_pa=self.pressure / 80.0)
        self.expansion: Expansion = expand(self.equilibrium, self.pressure)

    def frozen(self) -> LayerGas:
        """The composition of the chamber."""
        chamber = self.solver.solve(EquilibriumProblem.hp(self.amounts, pressure_pa=self.pressure))
        return frozen_layer_gas({item.species: item.mole_fraction for item in chamber.species if item.mole_fraction > 1e-9},
                                chamber_temperature_k=chamber.temperature_k)

    def adiabatic_wall_k(self, area_ratio: float, downstream: bool) -> float:
        """Temperature of the equilibrium gas at ``H_s + Pr^(1/3) (H_c - H_s)``, as in the report."""
        pressure, static, _, _ = self.expansion.state(self.expansion.place_of_area_ratio(area_ratio, downstream))
        table = self.equilibrium.at(pressure)
        prandtl = table.value(table.prandtl_number, static)
        return table.value(table.temperature_k, static + prandtl ** (1.0 / 3.0) * (self.equilibrium.chamber_enthalpy_j_kg - static))

    def constant(self, coefficient: float, area_ratio: float, downstream: bool, diameter_m: float, wall_k: float) -> float:
        """``C = St* Pr*^0.7 Re_d*^0.2`` for a film coefficient in W/(m^2 K)."""
        pressure, static, velocity, _ = self.expansion.state(self.expansion.place_of_area_ratio(area_ratio, downstream))
        table, rest = self.equilibrium.at(pressure), self.equilibrium.chamber_enthalpy_j_kg
        wall, prandtl = table.enthalpy(wall_k), 0.7
        for _ in range(30):
            reference = static + 0.5 * (wall - static) + 0.22 * prandtl ** (1.0 / 3.0) * (rest - static)
            prandtl = table.value(table.prandtl_number, reference)
        temperature = table.value(table.temperature_k, reference)
        state = self.solver.solve(EquilibriumProblem.tp(self.amounts, temperature_k=temperature, pressure_pa=pressure))
        transport = mixture_transport_properties({item.species: item.mole_fraction for item in state.species}, temperature,
                                                 allow_extrapolation=True)
        flux = pressure / table.value(table.flow_energy_j_kg, reference) * velocity
        reynolds = flux * diameter_m / transport.viscosity_pa_s
        stanton = coefficient / (flux * transport.equilibrium_cp_j_kg_k)
        return stanton * transport.equilibrium_prandtl**0.7 * reynolds**0.2


def cases(reading: Reading) -> tuple[tuple[str, LayerGas, str], ...]:
    """Name, gas and closure of every layer that is solved for one reading."""
    return (("equilibrium", reading.equilibrium, "mixing_length"), ("frozen", reading.frozen(), "mixing_length"),
            ("two_layer", reading.equilibrium, "two_layer"), ("two_layer_wall", reading.equilibrium, "two_layer_wall"))


def conversion(axial: Mapping[str, Any], table: Mapping[str, Any]) -> list[float]:
    """Constant from the library's properties over the printed one, for ten printed coefficients."""
    found, readings = [], {}
    shape = table["geometry"]
    for name, place, coefficient, wall, constant in axial["printed_constants"]["rows"]:
        run = table["readings"][name]
        if name not in readings:
            readings[name] = Reading(run["chamber_pressure_mpa"], run["percent_fuel"])
        ratio = shape["chamber_area_ratio"] if place == "chamber" else 1.0
        found.append(readings[name].constant(1e3 * coefficient, ratio, False, shape["throat_diameter_m"] * sqrt(ratio), wall) / constant)
    return found


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Film coefficients of five readings, and the constant of the correlation along the wall."""
    table, axial, share = data[TABLE], data[AXIAL], text["relative_numerical_error"]
    chamber = Chamber(text, data)
    rows: list[Row] = []
    places = {"chamber": 100.0 * table["geometry"]["chamber_station_x_m"], "throat": 0.0}
    for name, run in table["readings"].items():
        reading = Reading(run["chamber_pressure_mpa"], run["percent_fuel"])
        walls = {place: mean(run[place]["wall_k"]) for place in places}
        temperature = chamber.wall_temperature(walls["chamber"], walls["throat"])
        for model, gas, closure in cases(reading):
            layer = chamber.layer(gas, reading.pressure, temperature, closure)
            for place, x in places.items():
                ratio = 1.0 if place == "throat" else chamber.contraction
                film = layer.along(0.01 * x, "heat_flux_w_m2") / (reading.adiabatic_wall_k(ratio, False) - walls[place])
                rows.append(Row("film coefficient", {"model": model, "reading": int(name), "group": place},
                                mean(run[place]["h_kw_m2_k"]), 1e-3 * film, numerical_error=share * 1e-3 * film))
    ratios = conversion(axial, table)
    stations = {station: (x, chamber.radius(x)) for station, x, _ in axial["contour"]["rows"]}
    sums: dict[tuple[str, int], list[float]] = {}
    temperature = chamber.wall_temperature(chamber.walls["chamber"], chamber.walls["throat"])
    for _, pressure, percent in axial["readings"]["rows"]:
        reading = Reading(pressure, percent)
        layers = {model: chamber.layer(gas, reading.pressure, temperature, closure) for model, gas, closure in cases(reading)}
        hot = hot_gas_from_reactants(reactants=reading.amounts, chamber_pressure_pa=reading.pressure,
                                     throat_radius_of_curvature_m=0.01 * axial["throat_wall_radius_cm"])
        for station, (x, radius) in stations.items():
            ratio, wall = max((radius / chamber.throat_cm) ** 2, 1.0), temperature(0.01 * x)
            difference = reading.adiabatic_wall_k(ratio, x > 0.0) - wall
            films = {model: layer.along(0.01 * x, "heat_flux_w_m2") / difference for model, layer in layers.items()}
            films["bartz"], _ = bartz_coefficient(hot, throat_radius_m=0.01 * chamber.throat_cm, area_ratio=ratio,
                                                  mach=_mach(ratio, x > 0.0, hot.gamma), wall_temperature_k=wall)
            for model, film in films.items():
                sums.setdefault((model, station), []).append(reading.constant(film, ratio, x > 0.0, 0.02 * radius, wall))
    for station, constant, low, high in axial["constant"]["rows"]:
        x, _ = stations[station]
        for model in ("equilibrium", "frozen", "two_layer", "two_layer_wall", "bartz"):
            value = fmean(sums[model, station])
            where = {"model": model, "station": station, "axial_distance_cm": x}
            if low is not None:
                where["range_of_the_earlier_tests"] = [low, high]
            rows.append(Row("constant of the correlation", where, constant, value / fmean(ratios),
                            band=(value / max(ratios), value / min(ratios)),
                            numerical_error=0.0 if model == "bartz" else share * value / fmean(ratios)))
    misses = {station: 2.0 * chamber.radius(x) / d - 1.0 for station, x, d in axial["contour"]["rows"]}
    return Comparison(rows, (
        Check("diameters of the table against the drawing", all(abs(v) < 1e-3 for k, v in misses.items() if k != 4)
              and abs(misses[4] - 0.031) < 1e-3, f"within {max(abs(v) for k, v in misses.items() if k != 4):.2%}; station 4 {misses[4]:+.1%}"),
        Check("printed constants from the printed coefficients", max(ratios) / min(ratios) < 1.06,
              f"{min(ratios):.3f} to {max(ratios):.3f} times the printed ones"),
    ), {"wall_temperature_k": {name: round(value, 1) for name, value in chamber.walls.items()}, "conversion": ratios}, repeat=1e-6)


def _mach(area_ratio: float, downstream: bool, gamma: float) -> float:
    from rocket_propulsion.compressible.isentropic import mach_from_isentropic

    if area_ratio <= 1.0:
        return 1.0
    return mach_from_isentropic(f"area_ratio_{'supersonic' if downstream else 'subsonic'}", area_ratio, gamma)
