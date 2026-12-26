"""Rows of the comparison with densities of liquid blends of natural gas components."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from rocket_propulsion.thermodynamics.real_fluids import reference_fluid
from rocket_propulsion.thermodynamics.real_fluids.mixtures import FluidMixture

from ..protocol import Comparison, Row

SOURCE = "data/densities.json"
#: Declared limit, and the share of methane from which on it applies.
LIMIT, FUEL = 0.005, 0.60


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Density and bubble pressure of every state."""
    stored = data[SOURCE]
    methane = reference_fluid("methane")
    rows, fuels, within, worst = [], 0, 0, 0.0
    for series in stored["series"]:
        mixture = FluidMixture(series["composition"])
        fuel = series["composition"].get("methane", 0.0) >= FUEL
        for number, (temperature, density, pressure) in enumerate(series["rows"], start=1):
            bubble = mixture.bubble_point(temperature)
            measured = 1000.0 * density * mixture.molar_mass_kg_mol
            place = {"blend": series["name"], "reading": number, "temperature_k": temperature, "group": "fuel" if fuel else "other blends"}
            error = (stored["stated_error_of_density"] * measured,) * 2
            rows.append(Row("liquid density", {**place, "model": "mixture"}, measured, bubble.liquid_density_kg_m3, error))
            if fuel:
                fuels += 1
                off = abs(bubble.liquid_density_kg_m3 / measured - 1.0)
                within, worst = within + (off <= LIMIT), max(worst, off)
                rows.append(Row("liquid density", {**place, "model": "methane alone"}, measured, methane.saturation_t(temperature).liquid.density_kg_m3, error))
            if pressure is not None:
                rows.append(Row("bubble pressure", {**place, "model": "mixture"}, 1.0e6 * pressure, bubble.pressure_pa))
    return Comparison(rows, extra={"declared_limit": {"relative_difference": LIMIT, "states": fuels, "within_the_limit": within, "largest_difference": worst, "holds": within == fuels}})
