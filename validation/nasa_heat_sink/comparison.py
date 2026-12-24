"""Rows of the comparison with the heat-sink chamber of NASA TN D-6396."""

from __future__ import annotations

from collections.abc import Mapping
from statistics import mean
from typing import Any

from rocket_propulsion.compressible.isentropic import mach_from_isentropic
from rocket_propulsion.heat_transfer.regen_chamber import bartz_coefficient, hot_gas_from_reactants
from rocket_propulsion.thermochemistry.species import get_reactant

from ..protocol import Check, Comparison, Row

SOURCE = "../../tests/reference_data/hotfire_tn_d6396.json"


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Film coefficient at the measured wall temperature, cylinder and throat of five readings."""
    source = data[SOURCE]
    shape = source["geometry"]
    fuel, oxidizer = get_reactant("H2"), get_reactant("O2(L)")
    rows, spreads = [], {}
    for reading, run in source["readings"].items():
        ratio = run["oxidizer_fuel_ratio_used"]
        gas = hot_gas_from_reactants(
            reactants={fuel.key: 1.0, oxidizer.key: ratio * fuel.molecular_mass_kg_mol / oxidizer.molecular_mass_kg_mol},
            chamber_pressure_pa=run["chamber_pressure_mpa"] * 1e6, throat_radius_of_curvature_m=shape["throat_wall_radius_m"])
        for place, area_ratio in (("chamber", shape["chamber_area_ratio"]), ("throat", 1.0)):
            plugs = run[place]
            mach = 1.0 if place == "throat" else mach_from_isentropic("area_ratio_subsonic", area_ratio, gas.gamma)

            def coefficient(wall: float, area_ratio: float = area_ratio, mach: float = mach, gas: Any = gas) -> tuple[float, float]:
                film, recovery = bartz_coefficient(gas, throat_radius_m=0.5 * shape["throat_diameter_m"],
                                                   area_ratio=area_ratio, mach=mach, wall_temperature_k=wall)
                return 1e-3 * film, recovery

            film, recovery = coefficient(mean(plugs["wall_k"]))
            ends = [coefficient(wall)[0] for wall in (min(plugs["wall_k"]), max(plugs["wall_k"]))]
            where = {"reading": int(reading), "group": place}
            values = plugs["h_kw_m2_k"]
            rows.append(Row("film coefficient", where, mean(values), film, band=(min(ends), max(ends))))
            rows.append(Row("adiabatic wall temperature", where, plugs["adiabatic_wall_k"], recovery))
            spreads[f"{place}, reading {reading}"] = [min(values) / mean(values) - 1.0, max(values) / mean(values) - 1.0]
    shares = [abs(100.0 / (1.0 + run["oxidizer_fuel_ratio_used"]) / run["percent_fuel"] - 1.0)
              for run in source["readings"].values()]
    return Comparison(rows, (Check("mixture ratio against the printed share of fuel", max(shares) < 2e-3,
                                   f"largest difference {100.0 * max(shares):.2f} %"),),
                      {"spread_of_the_plugs": spreads})
