"""Rows of the comparison of coaxial flames with BKN and BKD."""

from __future__ import annotations

from collections.abc import Mapping
from itertools import combinations
from statistics import median
from typing import Any

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.injection.coaxial_flame import (
    LENGTH_CONSTANT,
    LENGTH_CONSTANT_RANGE,
    CoaxialElement,
    CoaxialFlame,
    coaxial_flame,
    injected_stream,
)
from rocket_propulsion.injection.injected_state import injected_state

from ..bkd.comparison import ROUTE, measured_frequency, request
from ..protocol import Check, Comparison, Row
from .register import flame

ACOUSTICS = "../../tests/reference_data/injector_chamber_acoustics.json"


def hydrogen(shape: Mapping[str, float], load: Mapping[str, float], oxygen_temperature_k: float) -> tuple[CoaxialFlame, float]:
    """Flame with the printed momentum flux ratio, and the temperature of the hydrogen that it asks for."""
    outer, pressure = 1e-3 * shape["fuel_annulus_diameter_mm"], 1e5 * load["chamber_pressure_bar"]
    element = CoaxialElement(1e-3 * shape["post_exit_diameter_mm"], outer - 2e-3 * shape["fuel_gap_mm"], outer)
    oxygen = injected_state("oxygen", temperature_k=oxygen_temperature_k, pressure_pa=pressure)
    wanted = oxygen.density_kg_m3 * (element.inner_area_m2 / (load["mixture_ratio"] * element.outer_area_m2)) ** 2 / load[
        "momentum_flux_ratio"]
    low, high = 40.0, 400.0
    for _ in range(60):
        middle = 0.5 * (low + high)
        dense = injected_state("parahydrogen", temperature_k=middle, pressure_pa=pressure).density_kg_m3 > wanted
        low, high = (middle, high) if dense else (low, middle)
    fuel = injected_state("parahydrogen", temperature_k=low, pressure_pa=pressure)
    # The length depends on the ratio of the flows only.
    return coaxial_flame(element, injected_stream(oxygen), injected_stream(fuel), inner_mass_flow_kg_s=0.3,
                         outer_mass_flow_kg_s=0.3 / load["mixture_ratio"], pressure_pa=pressure), low


def _frequency(source: Mapping[str, Any], point: str, length_m: float) -> tuple[float, float]:
    found = dispatch_calculation(ROUTE, request(source, point, 1, {"gas_profile": "layered", "combustion_length_m": length_m}))
    mode = next(item for item in found["modes"] if item["name"] == "1T")
    return mode["frequency_hz"], mode["frequency_numerical_error_hz"]


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    conditions, measured, registered = data["data/conditions.json"], data["data/measured.json"], data["registration.json"]
    bkn, bkd = conditions["bkn"], conditions["bkd"]
    rows: list[Row] = []
    lengths = {point: flame(bkn, point) for point in bkn["points"]}
    for point, seen in measured["natural_gas"].items():
        found = lengths[point]
        if "length_mm" in seen:
            rows.append(Row("flame length", {"firing": point, "group": "natural gas"}, seen["length_mm"], 1e3 * found.length_m,
                            band=(1e3 * found.shortest_m, 1e3 * found.longest_m), note=seen["flame"]))
    temperatures = {}
    given = measured["hydrogen"]
    for point, load in given["points"].items():
        nominal, warm = hydrogen(bkn["element"], load, given["oxygen_temperature_k"]["assumed"])
        ends = [hydrogen(bkn["element"], load, value)[0] for value in given["oxygen_temperature_k"]["band"]]
        temperatures[point] = warm
        band = (1e3 * min(item.shortest_m for item in ends), 1e3 * max(item.longest_m for item in ends))
        for light, key in (("OH", "length_oh_mm"), ("blue", "length_blue_mm")):
            rows.append(Row("flame length", {"firing": point, "light": light, "group": "hydrogen"}, load[key],
                            1e3 * nominal.length_m, band=band))
    source = data[ACOUSTICS]
    shares = {}
    for point in bkd["points"]:
        found = flame(bkd, point)
        values = [_frequency(source, point, value) for value in (found.length_m, found.shortest_m, found.longest_m)]
        shares[point] = found.length_m / source["bkd_2021"]["chamber_length_m"]
        rows.append(Row("frequency of 1T", {"firing": point, "group": "hydrogen"}, measured_frequency(source, point), values[0][0],
                        band=(min(v for v, _ in values), max(v for v, _ in values)), numerical_error=max(e for _, e in values)))
    seen = measured["natural_gas"]
    known = [point for point in seen if "length_mm" in seen[point]]
    inside = [point for point in known if lengths[point].shortest_m <= 1e-3 * seen[point]["length_mm"] <= lengths[point].longest_m]
    errors = [abs(1e3 * lengths[point].length_m / seen[point]["length_mm"] - 1.0) for point in known]
    level = {point: item.get("length_mm", item.get("longer_than_mm")) for point, item in seen.items()}
    pairs = [(a, b) for a, b in combinations(seen, 2)
             if (level[a] - level[b]) * (lengths[a].length_m - lengths[b].length_m) > 0.0]
    first = {row.condition["firing"]: abs(row.computed / row.measured - 1.0) for row in rows if row.quantity == "frequency of 1T"}
    criteria = {
        "lengths inside the band": {"wanted": "at least 3 of 4", "found": f"{len(inside)} of 4", "met": len(inside) >= 3},
        "median difference": {"wanted": "below 0.30", "found": median(errors), "met": median(errors) < 0.30},
        "order of the pairs": {"wanted": "at least 5 of 6", "found": f"{len(pairs)} of 6", "met": len(pairs) >= 5},
        "frequency of 1T": {"wanted": "within 0.03 at both load points", "found": max(first.values()), "met": max(first.values()) < 0.03}}
    again = {**{f"BKN {point}": item for point, item in lengths.items()}, **{f"BKD {point}": flame(bkd, point) for point in bkd["points"]}}
    largest = max(abs(1e3 * again[name].length_m - item["length_mm"]) for name, item in registered["predictions"].items())
    checks = [
        Check("the lengths are the registered ones", largest <= 0.051, f"largest difference {largest:.2f} mm"),
        Check("constants of the model", LENGTH_CONSTANT == 5.4 and LENGTH_CONSTANT_RANGE == (4.6, 6.5), str(LENGTH_CONSTANT_RANGE)),
        Check("momentum flux ratios of the source",
              all(abs(lengths[point].momentum_flux_ratio / item["momentum_flux_ratio"] - 1.0) < 0.16 for point, item in seen.items()),
              ", ".join(f"{lengths[point].momentum_flux_ratio:.1f} against {item['momentum_flux_ratio']}" for point, item in seen.items())),
        Check("hydrogen has one temperature", max(temperatures.values()) / min(temperatures.values()) < 1.15,
              ", ".join(f"{value:.0f} K" for value in temperatures.values()))]
    return Comparison(rows, checks, extra={
        "criteria": criteria, "share_of_the_chamber": shares, "hydrogen_temperature_k": temperatures,
        "LNG 4": {"computed_mm": 1e3 * lengths["LNG 4"].length_m, "longer_than_mm": seen["LNG 4"]["longer_than_mm"]}})
