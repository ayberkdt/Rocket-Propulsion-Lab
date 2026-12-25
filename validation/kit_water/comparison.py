"""Rows of the comparison with the steady runs of the heated water tube.

A prescribed heat flux enters a smooth tube. The archive gives no error of the heating power, so the band runs from the
nominal power to the one that the measured outlet temperature implies.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..protocol import Comparison, Row
from .prescribed_heat import Geometry, Inputs, WaterProperties, predict

RUNS = "../../tests/reference_data/thermal_experiment/kit_water.json"
WATER = "../../tests/reference_data/thermal_experiment/nist_water_properties.json"


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Pressure drop, outlet temperature and wall temperature of 59 runs."""
    shape = data[RUNS]["geometry"]
    geometry = Geometry(**{**shape, "azimuth_angles_deg": tuple(shape["azimuth_angles_deg"])})
    water, cells = WaterProperties(data[WATER]["states"]), text["inputs"]["cells"]
    rows, powers = [], []
    for run in data[RUNS]["runs"]:
        nominal, implied = (
            predict(geometry, water, Inputs(run["mass_flow_kg_s"], run["inlet_temperature_k"], flux), cells=cells,
                    correct_wall_viscosity=True) for flux in (run["nominal_flux_w_m2"], run["calorimetric_flux_w_m2"]))
        where = {"workbook_row": run["row"]}
        powers.append(run["calorimetric_flux_w_m2"] / run["nominal_flux_w_m2"] - 1.0)
        rows.append(Row("pressure drop", where, run["pressure_drop_pa"], nominal.pressure_drop_pa,
                        (run["pressure_drop_expanded_uncertainty_pa"],) * 2,
                        (min(nominal.pressure_drop_pa, implied.pressure_drop_pa),
                         max(nominal.pressure_drop_pa, implied.pressure_drop_pa))))
        rows.append(Row("outlet temperature", where, run["outlet_temperature_k"], nominal.outlet_temperature_k,
                        (run["outlet_temperature_expanded_uncertainty_k"],) * 2,
                        scale=run["outlet_temperature_k"] - run["inlet_temperature_k"]))
        rows.append(Row("wall temperature", where, run["inner_wall_mean_k"], nominal.inner_wall_pm9_k, None,
                        (min(nominal.inner_wall_pm9_k, implied.inner_wall_pm9_k),
                         max(nominal.inner_wall_pm9_k, implied.inner_wall_pm9_k)),
                        scale=run["inner_wall_mean_k"] - run["reconstructed_bulk_pm9_k"]))
    return Comparison(rows, extra={"implied_over_nominal_power_minus_one": {
        "smallest": min(powers), "median": sorted(powers)[len(powers) // 2], "largest": max(powers)}})
