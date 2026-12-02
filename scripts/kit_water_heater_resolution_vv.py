"""Compare axial heater meshes with fixed nominal KIT water-test inputs."""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from statistics import mean

import numpy as np

from rocket_propulsion.heat_transfer.kit_heater import (
    KIT_ALUMINUM_CONDUCTIVITY_W_M_K,
    KIT_ALUMINUM_SOURCE,
    KITElectricalHeater,
)
from rocket_propulsion.heat_transfer.kit_water_rig import KIT_SOURCE, kit_heater_fluxes
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientStage,
    solve_kit_water_transient,
)
from scripts.kit_water_pressure_vv import FIXTURES, INLET_PRESSURE_PA, ROOT

OUTPUT = ROOT / "verification/kit_water_heater_resolution"
HEATER_CELLS = (1, 2, 4, 8)
DURATION_S = 1800.0
MAX_STEP_S = 6.0
OUTPUT_INTERVAL_S = 30.0
NICKEL_AXIAL_CELLS = 48


def _run_trial(row: dict, cells: int) -> dict:
    fluxes = kit_heater_fluxes(row["layout"], row["nominal_flux_w_m2"])
    stage = KITTransientStage(0.0, row["inlet_temperature_k"], row["mass_flow_kg_s"], fluxes)
    result = solve_kit_water_transient(
        [stage], duration_s=DURATION_S, time_step_s=MAX_STEP_S, sample_interval_s=OUTPUT_INTERVAL_S,
        inlet_pressure_pa=INLET_PRESSURE_PA, axial_cells=NICKEL_AXIAL_CELLS, radial_cells=4, harmonics=12,
        electrical_heater=KITElectricalHeater(3.2258e-5, axial_cells_per_piece=cells),
    )
    previous, last = result.frames[-2:]
    heater = last.electrical_heaters
    assert heater is not None
    temperatures = heater.axial_cell_temperatures_k or heater.axial_piece_temperatures_k
    heated_profiles = [
        profile
        for first in (0, cells)
        for sector, profile in enumerate(zip(*temperatures[first:first + cells], strict=True))
        if fluxes[sector] > 0.0
    ]
    centers = (np.arange(cells) + 0.5) / cells
    quarter_point_differences = [
        float(np.ptp(np.interp((0.25, 0.75), centers, profile))) for profile in heated_profiles
    ]
    pm9 = float(mean(last.planes[8].inner_temperature_k))
    return {
        "axial_cells_per_piece": cells,
        "heater_power_w": last.heater_power_w,
        "outlet_k": last.outlet_temperature_k,
        "pm9_mean_inner_k": pm9,
        "pm9_drift_k": pm9 - float(mean(previous.planes[8].inner_temperature_k)),
        "outlet_error_k": last.outlet_temperature_k - row["outlet_temperature_k"],
        "pm9_error_k": pm9 - row["inner_wall_mean_k"],
        "max_temperature_range_within_heated_piece_k": max(max(profile) - min(profile) for profile in heated_profiles),
        "max_temperature_difference_at_piece_quarter_points_k": max(quarter_point_differences),
        "largest_absolute_energy_residual_j": result.largest_absolute_energy_residual_j,
        "heater_centers_from_nickel_inlet_m": result.heater_axial_cell_centers_m,
        "heater_temperatures_k": temperatures,
        "nickel_contact_power_by_cell_w": heater.contact_power_by_axial_cell_w,
    }


def verify() -> dict:
    rows = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))["runs"]
    row = next(item for item in rows if item["layout"] == "top" and item["row"] == 60)
    with ProcessPoolExecutor(max_workers=2) as pool:
        trials = list(pool.map(_run_trial, (row,) * len(HEATER_CELLS), HEATER_CELLS))
    return {
        "worksheet": row["sheet"], "worksheet_row": row["row"],
        "nominal_heat_flux_w_m2": row["nominal_flux_w_m2"],
        "measured_outlet_k": row["outlet_temperature_k"], "reported_pm9_mean_inner_k": row["inner_wall_mean_k"],
        "aluminum_conductivity_w_m_k": KIT_ALUMINUM_CONDUCTIVITY_W_M_K,
        "duration_s": DURATION_S, "max_step_s": MAX_STEP_S, "output_interval_s": OUTPUT_INTERVAL_S,
        "nickel_axial_cells": NICKEL_AXIAL_CELLS, "trials": trials,
    }


def _summary(report: dict) -> str:
    lines = [
        "# KIT axial aluminum heater mesh", "",
        ("Each trial applies the published nominal flux to the three top sectors of workbook row 60. "
         "The aluminum bodies begin at the inlet temperature. Power density, bulk flow, nickel mesh and "
         "contact resistance stay fixed across the heater meshes. External losses and direct transfer "
         "across the machined-piece joint are zero in this comparison."), "",
        ("Resolved cases use 172 W/(m·K) for the room-temperature T6 alloy reference and compute "
         "the axial conductive cross section from the grooved drawing."), "",
        "| Cells per piece | Largest range of cell means | Largest difference at 25% and 75% | PM9 mean | PM9 error | Outlet error |",
        "| ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for result in report["trials"]:
        lines.append(f"| {result['axial_cells_per_piece']} | {result['max_temperature_range_within_heated_piece_k']:.3f} K | "
                     f"{result['max_temperature_difference_at_piece_quarter_points_k']:.3f} K | "
                     f"{result['pm9_mean_inner_k']:.3f} K | {result['pm9_error_k']:+.3f} K | {result['outlet_error_k']:+.3f} K |")
    previous, finest = report["trials"][-2:]
    drift = max(abs(result["pm9_drift_k"]) for result in report["trials"])
    residual = max(result["largest_absolute_energy_residual_j"] for result in report["trials"])
    lines.extend([
        "",
        (f"From {previous['axial_cells_per_piece']} to {finest['axial_cells_per_piece']} cells the PM9 mean changes by "
         f"{finest['pm9_mean_inner_k'] - previous['pm9_mean_inner_k']:+.3f} K. The largest absolute PM9 drift over the "
         f"final {report['output_interval_s']:g} s is {drift:.4f} K. The largest absolute energy residual is {residual:.2e} J."), "",
        (f"[KIT drawing, Fig. E.7]({KIT_SOURCE}#page=250) · [Hydro EN AW-6082 data]({KIT_ALUMINUM_SOURCE}#page=2) "
         "· [KIT workbook](https://doi.org/10.35097/1421) · [Trial results](evidence.json)"),
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    result = verify()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(result, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    summary = _summary(result)
    (OUTPUT / "summary.md").write_text(summary, encoding="utf-8")
    print(summary)
