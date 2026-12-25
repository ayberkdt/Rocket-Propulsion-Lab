"""Rows of the comparison with the critical flow of nitrous oxide through one hole."""

from __future__ import annotations

import math
from collections.abc import Mapping
from itertools import product
from typing import Any

from rocket_propulsion.injection.flashing import FlashingInjector
from rocket_propulsion.injection.nitrous_oxide import nitrous_oxide

from ..protocol import Comparison, Row

SOURCE = "../../tests/reference_data/injector_chamber_acoustics.json"
#: Supply pressures and discharge coefficients of the band, as declared.
PRESSURES_PA, COEFFICIENTS = (44.0e5, 45.0e5, 46.0e5), (0.85, 0.90, 0.95)


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Critical flow and critical pressure drop of the equilibrium model, and the weighted model at the measured drop."""
    case = data[SOURCE]["nitrous_oxide_2021"]
    area = 0.25 * math.pi * case["orifice_diameter_m"] ** 2

    def injector(pressure: float, coefficient: float) -> FlashingInjector:
        return FlashingInjector(nitrous_oxide(), upstream_pressure_pa=pressure, area_m2=area, discharge_coefficient=coefficient)

    nominal = injector(case["upstream_pressure_pa"], case["water_discharge_coefficient"])
    others = [injector(*choice) for choice in product(PRESSURES_PA, COEFFICIENTS)]
    flow, drop = case["critical_mass_flow_kg_s"], case["critical_pressure_drop_pa"]
    flow_error, drop_error = case["critical_mass_flow_uncertainty_kg_s"], case["critical_pressure_drop_uncertainty_pa"]

    def equilibrium(item: FlashingInjector) -> float:
        return item.flow(1.0e6).equilibrium_flow_kg_s

    def weighted(item: FlashingInjector) -> float:
        return item.flow(item.upstream_pressure_pa - drop).nonequilibrium_flow_kg_s

    def fall(item: FlashingInjector) -> float:
        return item.upstream_pressure_pa - item.critical.pressure_pa

    rows = []
    for quantity, model, value, measured, error in (
            ("critical mass flow", "homogeneous equilibrium", equilibrium, flow, flow_error),
            ("critical mass flow", "weighted mean of Dyer at the measured drop", weighted, flow, flow_error),
            ("critical pressure drop", "homogeneous equilibrium", fall, drop, drop_error)):
        band = [value(item) for item in others]
        rows.append(Row(quantity, {"model": model}, measured, value(nominal), (error, error), (min(band), max(band))))
    # The critical pressure is where a flow is largest. Such a place is known to about the square root of the error of the flow.
    return Comparison(rows, repeat=1e-5)
