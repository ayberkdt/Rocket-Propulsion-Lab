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
HEATER_CELLS_PER_PIECE = 4
THERMOCOUPLE_DATUM_EDGES = ("upstream", "downstream")
BARE_HIGH_EMITTANCE = KITHeaterExterior(EXTERIOR_FILM_W_M2_K, 0.8)
CASES = (
    ("Adiabatic", None, "lumped"),
    ("Bare, low emittance", KITHeaterExterior(EXTERIOR_FILM_W_M2_K, 0.15), "lumped"),
    ("Bare, high emittance", BARE_HIGH_EMITTANCE, "lumped"),
    ("Insulated, high emittance", KITHeaterExterior(EXTERIOR_FILM_W_M2_K, 0.8, insulation_thickness_m=0.020,
                                                     insulation_conductivity_w_m_k=0.04), "lumped"),
    ("Adiabatic, radial resistance", None, "quasi_steady"),
    ("Bare, high emittance, radial resistance", BARE_HIGH_EMITTANCE, "quasi_steady"),
)


def _trial(row: dict, case: tuple[str, KITHeaterExterior | None, str]) -> dict:
    label, exterior, radial_model = case
    fluxes = kit_heater_fluxes(row["layout"], row["nominal_flux_w_m2"])
    stage = KITTransientStage(0.0, row["inlet_temperature_k"], row["mass_flow_kg_s"], fluxes)
    result = solve_kit_water_transient(
        [stage], duration_s=1800.0, time_step_s=6.0, sample_interval_s=30.0,
        inlet_pressure_pa=INLET_PRESSURE_PA, axial_cells=32, radial_cells=4, harmonics=12,
        ambient_temperature_k=ROOM_TEMPERATURE_K,
        electrical_heater=KITElectricalHeater(
            3.2258e-5, axial_cells_per_piece=HEATER_CELLS_PER_PIECE, exterior=exterior, thermocouple_datum_edges=THERMOCOUPLE_DATUM_EDGES,
            radial_model=radial_model,
        ),
    )
    previous, last = result.frames[-2:]
    heater = last.electrical_heaters
    assert heater is not None
    bore_temperatures = heater.thermocouple_temperatures_k
    assert bore_temperatures is not None
    bore_bias = max(
        abs(reading - piece_mean)
        for position, readings in zip(result.heater_thermocouples, bore_temperatures, strict=True)
        for reading, piece_mean in zip(readings, heater.axial_piece_temperatures_k[position.piece - 1], strict=True)
    )
    loss_by_cell = heater.exterior_heat_loss_by_axial_cell_w
    radial_drop = None
    if heater.aluminum_bore_temperatures_k is not None:
        assert heater.axial_cell_temperatures_k is not None
        radial_drop = max(
            abs(source - face)
            for sources, faces in zip(heater.axial_cell_temperatures_k, heater.aluminum_bore_temperatures_k, strict=True)
            for source, face in zip(sources, faces, strict=True)
        )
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
        "heater_thermocouples": tuple(asdict(position) for position in result.heater_thermocouples),
        "heater_thermocouple_temperatures_k": bore_temperatures,
        "max_bore_to_piece_mean_difference_k": bore_bias,
        "radial_resistance": asdict(result.heater_radial_resistance) if result.heater_radial_resistance is not None else None,
        "max_source_to_aluminum_inner_face_difference_k": radial_drop,
    }


def verify() -> dict:
    rows = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))["runs"]
    row = next(item for item in rows if item["layout"] == "top" and item["row"] == 60)
    with ProcessPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_trial, (row,) * len(CASES), CASES))
    return {"worksheet": row["sheet"], "worksheet_row": row["row"], "room_temperature_k": ROOM_TEMPERATURE_K,
            "nominal_heat_flux_w_m2": row["nominal_flux_w_m2"], "heater_thermocouple_datum_edges": THERMOCOUPLE_DATUM_EDGES,
            "heater_axial_cells_per_piece": HEATER_CELLS_PER_PIECE, "trials": results}


def _summary(report: dict) -> str:
    lines = [
        "# KIT heater exterior heat loss", "",
        ("Upper-half workbook case 60 uses the same nominal electrical input, assuming the published setpoint is "
         "delivered to the aluminum, and the same inlet and flow across all trials. The 20 °C room, emissivities and jacket "
         "are controlled scenarios. The fixed film coefficient of 5 W/(m²·K) represents the order of magnitude for free "
         "convection around a horizontal body of the drawn size in still air. It stays fixed here to isolate the exterior changes."), "",
        ("The assumed jacket is 20 mm thick with a thermal conductivity of 0.04 W/(m·K). "
         "The archive provides no installed jacket properties, surface emissivity or synchronized exterior heat-loss records."), "",
        "| Exterior | Final exterior loss | Outlet error | Excess outlet enthalpy rate | PM9 error | Probe to piece mean |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for case in report["trials"]:
        lines.append(f"| {case['case']} | {case['exterior_loss_w']:.1f} W | {case['outlet_error_k']:+.3f} K | "
                     f"{case['outlet_enthalpy_rate_difference_w']:+.1f} W | {case['pm9_error_k']:+.3f} K | "
                     f"{case['max_bore_to_piece_mean_difference_k']:.3f} K |")
    drift = max(abs(case["pm9_drift_k"]) for case in report["trials"])
    residual = max(case["largest_absolute_energy_residual_j"] for case in report["trials"])
    adiabatic_radial, bare_radial = report["trials"][-2:]
    bare = report["trials"][2]
    lines.extend([
        "",
        (f"The quasi-steady radial calculation gives a maximum source-to-inner-aluminum-face temperature difference "
         f"of {adiabatic_radial['max_source_to_aluminum_inner_face_difference_k']:.2f} K for the adiabatic run and "
         f"{bare_radial['max_source_to_aluminum_inner_face_difference_k']:.2f} K for the bare, high-emittance run. "
         f"For that bare surface, aluminum radial resistance changes the outlet by "
         f"{bare_radial['outlet_error_k'] - bare['outlet_error_k']:+.3f} K at the same nominal power."), "",
        (f"The model uses {report['heater_axial_cells_per_piece']} axial cells per heater piece. The virtual thermocouples use "
         "the drawn B–B and E–E bore stations with an upstream datum for piece 1 and a downstream datum for piece 2 as an "
         "example installation. The archive provides no heater-bore readings for this run."), "",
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
