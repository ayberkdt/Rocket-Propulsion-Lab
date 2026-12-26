"""Rows of the comparison of the boundary layer with the water-cooled plug-nozzle chamber of NASA TP-3380.

The measured wall is a straight tube. A body inside it makes the throat, so the layer on the wall sees the pressure of an annular nozzle and no curvature of
the wall. Everything that the comparison may choose stands in ``declaration.json``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from math import cos, radians, sin, sqrt, tan
from statistics import fmean, median
from typing import Any

from rocket_propulsion.heat_transfer.layer_gas import Expansion, LayerGas, expand
from rocket_propulsion.heat_transfer.nozzle_layer import nozzle_edge, solve_nozzle_layer

from ..nasa_heat_sink_layer.comparison import Reading
from ..protocol import Check, Comparison, Row

DATA, FACEPLATES, CLOSURES = "data/measured.json", ("rigimesh", "platelet"), ("two_layer", "mixing_length", "two_layer_wall")


class Annulus:
    """Radius of the centre body and area ratio of the flow over the axial distance in centimetres."""

    def __init__(self, geometry: Mapping[str, float], share_of_the_first_arc: float) -> None:
        self.outer = 0.5 * geometry["chamber_diameter_cm"]
        self.body, self.waist = 0.5 * geometry["centerbody_diameter_cm"], 0.5 * geometry["centerbody_throat_diameter_cm"]
        self.first, self.last = -geometry["injector_to_throat_cm"], geometry["length_cm"] - geometry["injector_to_throat_cm"]
        down, up = radians(geometry["convergence_half_angle_deg"]), radians(geometry["expansion_half_angle_deg"])
        self.start, rise = geometry["start_of_convergence_cm"], self.waist - self.body
        # Two arcs with a cone between them fill the length and the height of the convergent part.
        self.cone = (rise * sin(down) - -self.start * (1.0 - cos(down))) / (sin(down) ** 2 - cos(down) * (1.0 - cos(down)))
        both = (-self.start - self.cone * cos(down)) / sin(down)
        self.one, self.two, self.down, self.up = share_of_the_first_arc * both, (1.0 - share_of_the_first_arc) * both, down, up
        # The arc behind the throat follows from the area ratio of the exit.
        end = sqrt(self.outer**2 - geometry["expansion_ratio"] * (self.outer**2 - self.waist**2))
        self.three = (self.last * tan(up) - (self.waist - end)) / (sin(up) * tan(up) - (1.0 - cos(up)))

    def radius(self, x: float) -> float:
        """Of the centre body."""
        if x <= self.start:
            return self.body
        if x < self.start + self.one * sin(self.down):
            return self.body + self.one - sqrt(self.one**2 - (x - self.start) ** 2)
        if x < -self.two * sin(self.down):
            return self.body + self.one * (1.0 - cos(self.down)) + (x - self.start - self.one * sin(self.down)) * tan(self.down)
        if x < 0.0:
            return self.waist - self.two + sqrt(self.two**2 - x * x)
        if x < self.three * sin(self.up):
            return self.waist - self.three + sqrt(self.three**2 - x * x)
        return self.waist - self.three * (1.0 - cos(self.up)) - (x - self.three * sin(self.up)) * tan(self.up)

    def area_ratio(self, x: float) -> float:
        return (self.outer**2 - self.radius(x) ** 2) / (self.outer**2 - self.waist**2)


def _between(rows: Sequence[Sequence[float]], column: int) -> Callable[[float], float]:
    """Linear between the rows and constant beyond them."""
    def at(x: float) -> float:
        before = [row for row in rows if row[0] <= x] or [rows[0]]
        after = [row for row in rows if row[0] >= x] or [rows[-1]]
        one, two = before[-1], after[0]
        return one[column] if two[0] <= one[0] else one[column] + (two[column] - one[column]) * (x - one[0]) / (two[0] - one[0])

    return at


class Flow:
    """Gas of one faceplate, its expansion through the annulus and the layer on the tube."""

    def __init__(self, reading: Reading, efficiency: float, annulus: Annulus, wall: Callable[[float], float], text: Mapping[str, Any]) -> None:
        self.annulus, self.grid = annulus, text["inputs"]["grid"]
        table = reading.equilibrium.at(reading.pressure)
        temperature = efficiency**2 * reading.equilibrium.chamber_temperature_k
        self.gas: LayerGas = replace(reading.equilibrium, chamber_temperature_k=temperature, chamber_enthalpy_j_kg=table.enthalpy(temperature))
        # What the gas loses in total pressure while it burns in the constant cross-section: p + rho u^2 is that at the injector.
        trial = expand(self.gas, reading.pressure)
        static, _, velocity, density = trial.state(trial.place_of_area_ratio(annulus.area_ratio(annulus.first), False))
        self.pressure = reading.pressure**2 / (static + density * velocity**2)
        self.expansion: Expansion = expand(self.gas, self.pressure)
        coldest = max(item.temperature_k[0] for item in self.gas.tables)
        self.wall = lambda x: max(wall(100.0 * x), coldest)

    def state(self, x: float) -> tuple[float, float, float, float]:
        return self.expansion.state(self.expansion.place_of_area_ratio(max(self.annulus.area_ratio(x), 1.0), x > 0.0))

    def layer(self, closure: str, origin: float) -> Callable[[float], float]:
        """Heat flux in MW/m^2 over the axial distance in centimetres."""
        count = 200
        places = [origin + (self.annulus.last - origin) * k / count for k in range(count + 1)]
        xs = [0.01 * x for x in places]
        edge = nozzle_edge(self.gas, self.pressure, xs, [0.01 * self.annulus.outer] * len(xs), spacing=self.grid["spacing"],
                           wall_pressure=[(0.01 * x, self.state(x)[0] / self.pressure) for x in places])
        layer = solve_nozzle_layer(self.gas, edge, self.wall, closure=closure, nodes=self.grid["nodes"])
        return lambda x: 1e-6 * layer.along(0.01 * x, "heat_flux_w_m2")

    def pipe(self, x: float, constant: float) -> float:
        """``Nu = C Re^0.8 Pr^0.3`` with the hydraulic diameter and Eckert's reference enthalpy, as in the report; MW/m^2."""
        pressure, static, velocity, _ = self.state(x)
        table, rest = self.gas.at(pressure), self.gas.chamber_enthalpy_j_kg
        wall, prandtl = table.enthalpy(self.wall(0.01 * x)), 0.7
        for _ in range(30):
            recovered = static + prandtl ** (1.0 / 3.0) * (rest - static)
            reference = 0.5 * (static + wall) + 0.22 * (recovered - static)
            prandtl = table.value(table.prandtl_number, reference)
        viscosity = table.value(table.viscosity_pa_s, reference)
        diameter = 0.02 * (self.annulus.outer - self.annulus.radius(x))
        reynolds = pressure / table.value(table.flow_energy_j_kg, reference) * velocity * diameter / viscosity
        return 1e-6 * constant * viscosity / prandtl / diameter * reynolds**0.8 * prandtl**0.3 * (recovered - wall)


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Heat flux at the 22 stations of the tube for both faceplates, two closures and two places where the layer begins."""
    measured, inputs, share = data[DATA], text["inputs"], text["relative_numerical_error"]
    geometry, operation = measured["geometry"], measured["operation"]
    annulus = Annulus(geometry, inputs["share_of_the_first_arc"]["nominal"])
    reading = Reading(operation["chamber_pressure_mpa"], 100.0 / (1.0 + operation["mixture_ratio"]))
    stations = measured["heat_flux"]["rows"]
    half = 0.5 * (stations[-1][1] - stations[0][1]) / (len(stations) - 1)
    spots = [half * (k - 2) / 2.5 for k in range(5)]  # the heat flux of a station is a mean over its width
    origins = {"injector face": annulus.first, "jump of the heat flux": inputs["origin"]["jump_cm"]}
    begin, throat = inputs["judged_from_cm"], min(range(len(stations)), key=lambda k: abs(stations[k][1]))
    rows: list[Row] = []
    extra: dict[str, Any] = {}
    for column, faceplate in enumerate(FACEPLATES, 2):
        flow = Flow(reading, operation["characteristic_velocity_efficiency"][faceplate], annulus,
                    _between(measured["wall_temperature"]["rows"], column - 1), text)
        extra[faceplate] = {"gas_temperature_k": round(flow.gas.chamber_temperature_k, 1), "total_pressure_mpa": round(1e-6 * flow.pressure, 4)}
        found = {(closure, name): flow.layer(closure, origin) for closure in CLOSURES for name, origin in origins.items()}
        for k, (station, x, *_) in enumerate(stations):
            value = stations[k][column]
            group = "burning" if x < begin else "chamber" if x < geometry["start_of_convergence_cm"] else \
                "throat" if k == throat else "convergent" if k < throat else "divergent"
            where = {"faceplate": faceplate, "station": station, "axial_position_cm": x, "group": group}
            for (closure, name), flux in found.items():
                if x - half < origins[name]:
                    continue
                mean = fmean(flux(max(x + spot, origins[name])) for spot in spots)
                rows.append(Row("heat flux", {"model": closure, "origin": name, **where}, value, mean, numerical_error=share * mean))
            low, high = (fmean(flow.pipe(x + spot, constant) for spot in spots) for constant in inputs["pipe_constants"])
            rows.append(Row("heat flux", {"model": "pipe flow", "origin": "none", **where}, value, high, band=(low, high)))

    def distance(model: str, origin: str) -> float:
        return median(abs(row.computed / row.measured - 1.0) for row in rows
                      if row.condition["model"] == model and row.condition["origin"] == origin and row.condition["group"] != "burning")

    extra["median_distance"] = {f"{model}, {origin}": round(distance(model, origin), 4) for model in CLOSURES for origin in origins}
    extra["contour_cm"] = {"arcs_of_the_convergence": round(annulus.one + annulus.two, 3), "cone": round(annulus.cone, 3),
                           "arc_behind_the_throat": round(annulus.three, 3)}
    ratio = annulus.area_ratio(annulus.first)
    checks = (
        Check("contraction ratio of the drawing against the printed one", abs(ratio / geometry["contraction_ratio"] - 1.0) < 0.01, f"{ratio:.4f}"),
        Check("the centre body meets itself", max(abs(annulus.radius(x - 1e-9) - annulus.radius(x + 1e-9)) for x in (
            annulus.start, annulus.start + annulus.one * sin(annulus.down), -annulus.two * sin(annulus.down), 0.0, annulus.three * sin(annulus.up))) < 1e-7,
              f"{annulus.radius(-1e-9):.4f} cm at the throat"),
        Check("printed heat fluxes at the throat against the reading", abs(max(row[3] for row in stations) / 54.0 - 1.0) < 0.02
              and abs(max(row[3] for row in stations) / max(row[2] for row in stations) - 1.023) < 0.01,
              f"{max(row[3] for row in stations)} and {max(row[2] for row in stations)} MW/m^2"))
    return Comparison(rows, checks, extra)
