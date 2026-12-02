"""Resolve the delivery of a short nominal-power pulse into the KIT nickel tube."""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict

from rocket_propulsion.heat_transfer.kit_heater import KIT_ALUMINUM_SOURCE, KITElectricalHeater
from rocket_propulsion.heat_transfer.kit_water_rig import KIT_SOURCE, kit_heater_fluxes
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientStage,
    solve_kit_water_transient,
)
from scripts.kit_water_pressure_vv import FIXTURES, INLET_PRESSURE_PA, ROOT

OUTPUT = ROOT / "verification/kit_water_heater_radial_storage"
END_OF_PULSE_S = 8.0
DURATION_S = 32.0
OBSERVATION_TIMES_S = (0.5, 1.0, 2.0, 4.0, 8.0, 8.5, 10.0, 16.0, DURATION_S)
CASES = (("quasi_steady", 0.125), ("two_layer", 0.25), ("two_layer", 0.125), ("two_layer", 0.0625))


def _trial(row: dict, case: tuple[str, float]) -> dict:
    model, step = case
    inlet, flow = row["inlet_temperature_k"], row["mass_flow_kg_s"]
    stage = KITTransientStage(0.0, inlet, flow, kit_heater_fluxes(row["layout"], row["nominal_flux_w_m2"]))
    off = KITTransientStage(END_OF_PULSE_S, inlet, flow)
    result = solve_kit_water_transient(
        [stage, off], duration_s=DURATION_S, time_step_s=step, sample_times_s=OBSERVATION_TIMES_S,
        inlet_pressure_pa=INLET_PRESSURE_PA, axial_cells=32, radial_cells=4, harmonics=12,
        electrical_heater=KITElectricalHeater(3.2258e-5, axial_cells_per_piece=4, radial_model=model),
    )
    records = []
    for frame in result.frames:
        heater = frame.electrical_heaters
        assert heater is not None
        layers = heater.radial_layer_temperatures_k
        layer_drop = None
        if layers is not None:
            inner, source = layers
            layer_drop = max(
                outer_k - inner_k
                for inner_row, source_row in zip(inner, source, strict=True)
                for inner_k, outer_k in zip(inner_row, source_row, strict=True)
            )
        records.append({
            "time_s": frame.time_s,
            "nickel_contact_power_w": heater.net_contact_power_w,
            "nickel_contact_energy_j": heater.energy_into_nickel_j,
            "aluminum_energy_j": heater.stored_heater_energy_j,
            "electrical_input_j": frame.heater_energy_j,
            "outlet_rise_k": frame.outlet_temperature_k - inlet,
            "largest_source_to_inner_layer_temperature_difference_k": layer_drop,
        })
    return {"radial_model": model, "time_step_s": step, "frames": records,
            "geometry": asdict(result.heater_radial_storage) if result.heater_radial_storage is not None else None,
            "maximum_energy_residual_j": result.largest_absolute_energy_residual_j}


def verify() -> dict:
    rows = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))["runs"]
    row = next(item for item in rows if item["layout"] == "top" and item["row"] == 60)
    with ProcessPoolExecutor(max_workers=2) as pool:
        cases = list(pool.map(_trial, (row,) * len(CASES), CASES))
    return {"worksheet": row["sheet"], "worksheet_row": row["row"], "pulse_end_s": END_OF_PULSE_S, "cases": cases}


def _summary(evidence: dict) -> str:
    quasi, coarse, medium, fine = evidence["cases"]
    lines = [
        "# KIT radial heater storage during a short power pulse", "",
        ("The calculation applies eight seconds of nominal top-sector electrical power using the water flow and "
         "inlet temperature of KIT workbook case 60. All components start at the inlet temperature with adiabatic "
         "exteriors. This is a controlled pulse for comparing the models. The archive provides steady run summaries."), "",
        "| Time | Quasi-steady contact power | Two-layer contact power | Two-layer inner-to-source temperature difference |",
        "| ---: | ---: | ---: | ---: |",
    ]
    for before, after in zip(quasi["frames"][1:], medium["frames"][1:], strict=True):
        difference = after["largest_source_to_inner_layer_temperature_difference_k"]
        lines.append(f"| {after['time_s']:g} s | {before['nickel_contact_power_w']:.1f} W | "
                     f"{after['nickel_contact_power_w']:.1f} W | {difference:.3f} K |")
    refine_errors = [
        max(abs(a["nickel_contact_power_w"] - b["nickel_contact_power_w"])
            for a, b in zip(first["frames"], second["frames"], strict=True))
        for first, second in ((coarse, medium), (medium, fine))
    ]
    largest_residual = max(case["maximum_energy_residual_j"] for case in evidence["cases"])
    lines.extend([
        "",
        (f"At matched observation times, halving the maximum step from 0.25 s to 0.125 s changes contact power "
         f"by at most {refine_errors[0]:.1f} W. Halving to 0.0625 s changes it by at most "
         f"{refine_errors[1]:.1f} W. The largest absolute energy residual is {largest_residual:.2e} J."), "",
        (f"[KIT heater drawing]({KIT_SOURCE}#page=250) · [EN AW-6082 material data]({KIT_ALUMINUM_SOURCE}#page=2) "
         "· [KIT water workbook](https://doi.org/10.35097/1421) · [Full trial data](evidence.json)"),
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    evidence = verify()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(evidence, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    report = _summary(evidence)
    (OUTPUT / "summary.md").write_text(report, encoding="utf-8")
    print(report)
