"""Measure KIT wall sensitivity to the axial allocation of fixed heater power."""

from __future__ import annotations

import json
from statistics import mean

from rocket_propulsion.heat_transfer.kit_heater import KITElectricalHeater
from rocket_propulsion.heat_transfer.kit_water_rig import (
    KIT_SOURCE,
    kit_heater_fluxes,
    kit_heater_fluxes_from_power,
    solve_kit_water_rig,
)
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientRun,
    KITTransientStage,
    solve_kit_water_transient,
)
from scripts.kit_water_pressure_vv import FIXTURES, INLET_PRESSURE_PA, ROOT

OUTPUT = ROOT / "verification/kit_water_heater_pieces"
FRACTIONS = (0.4, 0.5, 0.6)
DURATION_S = 1800.0
SAMPLE_INTERVAL_S = 30.0


def _metrics(run: KITTransientRun) -> dict:
    last = run.frames[-1]
    earlier = run.frames[-2]
    heater = last.electrical_heaters
    assert heater is not None
    return {
        "outlet_k": last.outlet_temperature_k,
        "pm4_mean_inner_k": mean(last.planes[3].inner_temperature_k),
        "pm9_mean_inner_k": mean(last.planes[8].inner_temperature_k),
        "max_pm9_drift_in_final_interval_k": max(abs(a - b) for a, b in
                                       zip(last.planes[8].inner_temperature_k, earlier.planes[8].inner_temperature_k, strict=True)),
        "maximum_energy_residual_j": run.largest_absolute_energy_residual_j,
        "delivered_electrical_energy_j": last.heater_energy_j,
        "commands_w": [sum(row) for row in heater.commanded_power_by_piece_w],
        "contact_w": [sum(row) for row in heater.contact_power_by_piece_w],
    }


def _case(row: dict) -> dict:
    inlet, flow, outlet = (row[key] for key in ("inlet_temperature_k", "mass_flow_kg_s", "outlet_temperature_k"))
    nominal_fluxes = kit_heater_fluxes(row["layout"], row["nominal_flux_w_m2"])
    conditioned = solve_kit_water_rig(
        inlet_temperature_k=inlet, inlet_pressure_pa=INLET_PRESSURE_PA, mass_flow_kg_s=flow,
        heater_fluxes_w_m2=nominal_fluxes, outlet_calorimetry_temperature_k=outlet, cells=24, harmonics=8,
    )
    power_area = conditioned.geometry.sector_reference_area_m2
    sector_powers = tuple(power_area * flux for flux in conditioned.heater_fluxes_w_m2)
    controls = {"duration_s": DURATION_S, "time_step_s": 4.0, "sample_interval_s": SAMPLE_INTERVAL_S, "axial_cells": 28,
                "radial_cells": 4, "harmonics": 12, "electrical_heater": KITElectricalHeater(3.2258e-5)}
    cases = {}
    explicit_equal = None
    for upstream_fraction in FRACTIONS:
        pieces = (tuple(upstream_fraction * watts for watts in sector_powers),
                  tuple((1.0 - upstream_fraction) * watts for watts in sector_powers))
        stage = KITTransientStage(0.0, inlet, flow, heater_powers_by_piece_w=pieces)
        run = solve_kit_water_transient([stage], **controls)
        cases[str(upstream_fraction)] = _metrics(run)
        if upstream_fraction == 0.5:
            explicit_equal = run
    legacy_stage = KITTransientStage(0.0, inlet, flow, kit_heater_fluxes_from_power(sector_powers))
    legacy = solve_kit_water_transient([legacy_stage], **controls)
    assert explicit_equal is not None
    equivalent_delta = max(abs(a.outlet_temperature_k - b.outlet_temperature_k)
                           for a, b in zip(explicit_equal.frames, legacy.frames, strict=True))
    return {"layout": row["layout"], "worksheet_row": row["row"], "reported_reynolds": row["reference_reynolds"],
            "power_w": sum(sector_powers), "measured_outlet_k": outlet, "measured_pm9_mean_k": row["inner_wall_mean_k"],
            "equal_allocation_outlet_difference_k": equivalent_delta, "cases": cases}


def verify() -> dict:
    rows = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))["runs"]
    selected = [next(row for row in rows if row["layout"] == layout and row["row"] == number)
                for layout, number in (("top", 60), ("bottom", 28))]
    return {"duration_s": DURATION_S, "sample_interval_s": SAMPLE_INTERVAL_S, "cases": [_case(row) for row in selected]}


def _markdown(evidence: dict) -> str:
    lines = [
        "# KIT axial heater power allocation", "",
        ("The model represents each sector with two 755 mm aluminum bodies using Fig. E.7. The apparatus "
         "description specifies sector-level power control. The published workbook supplies nominal sector "
         "settings. The axial allocations below are controlled sensitivity trials with those model bodies."), "",
        ("Each trial holds the combined power at the value inferred from the recorded water outlet. The model "
         "applies it electrically with zero exterior loss and a uniform water-side film around the circumference. "
         "The heater bodies exchange heat through the nickel and water. The same prescribed contact resistance "
         "of 3.2258×10⁻⁵ m²·K/W applies in every trial."), "",
        "| Workbook run | Upstream power share | Outlet error | PM4 inner mean | PM9 mean error |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for case in evidence["cases"]:
        for share, row in case["cases"].items():
            lines.append(
                f"| {case['layout']} {case['worksheet_row']} | {float(share):.0%} | "
                f"{row['outlet_k'] - case['measured_outlet_k']:+.3f} K | {row['pm4_mean_inner_k']:.3f} K | "
                f"{row['pm9_mean_inner_k'] - case['measured_pm9_mean_k']:+.3f} K |",
            )
    runs = [row for case in evidence["cases"] for row in case["cases"].values()]
    max_drift = max(row["max_pm9_drift_in_final_interval_k"] for row in runs)
    max_energy = max(row["maximum_energy_residual_j"] for row in runs)
    max_power_gap = max(abs(sum(row["commands_w"]) - sum(row["contact_w"])) for row in runs)
    equal_delta = max(case["equal_allocation_outlet_difference_k"] for case in evidence["cases"])
    lines.extend([
        "", (f"At {evidence['duration_s']:g} s the maximum PM9 drift over the last "
             f"{evidence['sample_interval_s']:g} s is {max_drift:.4f} K. The largest final difference between "
             f"electrical input and nickel contact power is {max_power_gap:.3f} W. The largest energy residual "
             f"is {max_energy:.2e} J. The equal two-piece allocation and six-sector "
             f"input differ by at most {equal_delta:.2e} K at the outlet across the saved traces."), "",
        ("The outlet constrains total delivered heat. PM9 is in the downstream half and is sensitive to where "
         "the heat enters. Axial power measurements are needed to identify the installed allocation."), "",
        (f"[Heater drawing, Fig. E.7]({KIT_SOURCE}#page=250) · [KIT water workbook](https://doi.org/10.35097/1421) "
         "· [Trial metrics](evidence.json)"),
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    evidence = verify()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(evidence, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (OUTPUT / "summary.md").write_text(_markdown(evidence), encoding="utf-8")
