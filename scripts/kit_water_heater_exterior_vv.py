"""Test how explicit exterior heat paths change a fixed nominal KIT case."""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from statistics import mean

from rocket_propulsion.heat_transfer.kit_heater import (
    KITElectricalHeater,
    KITHeaterExterior,
)
from rocket_propulsion.heat_transfer.kit_water_rig import KIT_SOURCE, kit_heater_fluxes
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientStage,
    solve_kit_water_transient,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar
from scripts.kit_water_pressure_vv import FIXTURES, INLET_PRESSURE_PA, ROOT

OUTPUT = ROOT / "verification/kit_water_heater_exterior"
ROOM_TEMPERATURE_K = 293.15
EXTERIOR_FILM_W_M2_K = 5.0
CASES = (
    ("Adiabatic", None),
    ("Bare, low emittance", KITHeaterExterior(EXTERIOR_FILM_W_M2_K, 0.15)),
    ("Bare, high emittance", KITHeaterExterior(EXTERIOR_FILM_W_M2_K, 0.8)),
    ("Insulated, high emittance", KITHeaterExterior(EXTERIOR_FILM_W_M2_K, 0.8, insulation_thickness_m=0.020,
                                                     insulation_conductivity_w_m_k=0.04)),
)


def _trial(row: dict, case: tuple[str, KITHeaterExterior | None]) -> dict:
    label, exterior = case
    fluxes = kit_heater_fluxes(row["layout"], row["nominal_flux_w_m2"])
    stage = KITTransientStage(0.0, row["inlet_temperature_k"], row["mass_flow_kg_s"], fluxes)
    result = solve_kit_water_transient(
        [stage], duration_s=1800.0, time_step_s=6.0, sample_interval_s=30.0,
        inlet_pressure_pa=INLET_PRESSURE_PA, axial_cells=32, radial_cells=4, harmonics=12,
        ambient_temperature_k=ROOM_TEMPERATURE_K,
        electrical_heater=KITElectricalHeater(3.2258e-5, axial_cells_per_piece=2, exterior=exterior),
    )
    previous, last = result.frames[-2:]
    heater = last.electrical_heaters
    assert heater is not None
    loss_by_cell = heater.exterior_heat_loss_by_axial_cell_w
    isobar = wall_fluid_isobar("water", INLET_PRESSURE_PA)
    measured_h = isobar.enthalpy_at_temperature(row["outlet_temperature_k"])
    predicted_h = isobar.enthalpy_at_temperature(last.outlet_temperature_k)
    pm9 = mean(last.planes[8].inner_temperature_k)
    return {
        "case": label,
        "exterior": asdict(exterior) if exterior is not None else None,
        "nominal_power_w": last.heater_power_w,
        "exterior_loss_w": sum(map(sum, loss_by_cell)) if loss_by_cell is not None else 0.0,
        "exterior_energy_j": heater.heater_ambient_loss_j,
        "outlet_error_k": last.outlet_temperature_k - row["outlet_temperature_k"],
        "outlet_enthalpy_rate_difference_w": row["mass_flow_kg_s"] * (predicted_h - measured_h),
        "pm9_error_k": pm9 - row["inner_wall_mean_k"],
        "pm9_drift_k": pm9 - mean(previous.planes[8].inner_temperature_k),
        "largest_absolute_energy_residual_j": result.largest_absolute_energy_residual_j,
    }


def verify() -> dict:
    rows = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))["runs"]
    row = next(item for item in rows if item["layout"] == "top" and item["row"] == 60)
    with ProcessPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_trial, (row,) * len(CASES), CASES))
    return {"worksheet": row["sheet"], "worksheet_row": row["row"], "room_temperature_k": ROOM_TEMPERATURE_K,
            "nominal_heat_flux_w_m2": row["nominal_flux_w_m2"], "trials": results}


def _summary(report: dict) -> str:
    lines = [
        "# KIT heater exterior heat loss", "",
        ("Upper-half workbook case 60 uses the same nominal electrical input, assuming the published setpoint is "
         "delivered to the aluminum, and the same inlet and flow across all trials. The 20 °C room, emissivities and jacket "
         "are controlled scenarios. The fixed film coefficient of 5 W/(m²·K) represents the order of magnitude for free "
         "convection around a horizontal body of the drawn size in still air. It stays fixed here to isolate the exterior changes."), "",
        ("The assumed jacket is 20 mm thick with a thermal conductivity of 0.04 W/(m·K). "
         "The archive provides no installed jacket properties, surface emissivity or synchronized exterior heat-loss records."), "",
        "| Exterior | Final exterior loss | Outlet error | Excess outlet enthalpy rate | PM9 error |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for case in report["trials"]:
        lines.append(f"| {case['case']} | {case['exterior_loss_w']:.1f} W | {case['outlet_error_k']:+.3f} K | "
                     f"{case['outlet_enthalpy_rate_difference_w']:+.1f} W | {case['pm9_error_k']:+.3f} K |")
    drift = max(abs(case["pm9_drift_k"]) for case in report["trials"])
    residual = max(case["largest_absolute_energy_residual_j"] for case in report["trials"])
    lines.extend([
        "",
        (f"The largest PM9 drift in the final 30 s is {drift:.4f} K. "
         f"The largest absolute energy residual is {residual:.2e} J."), "",
        (f"[Heater drawing]({KIT_SOURCE}#page=250) · [Churchill and Chu](https://doi.org/10.1016/0017-9310(75)90222-7) "
         "· [KIT workbook](https://doi.org/10.35097/1421) · [Trial data](evidence.json)"),
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    report = verify()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(report, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    markdown = _summary(report)
    (OUTPUT / "summary.md").write_text(markdown, encoding="utf-8")
    print(markdown)
