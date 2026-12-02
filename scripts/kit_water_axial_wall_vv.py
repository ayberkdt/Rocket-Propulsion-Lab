"""Verify drawn nickel-wall storage and compare transient predictions with a uniform wall."""

from __future__ import annotations

import json
from math import pi
from pathlib import Path

from rocket_propulsion.heat_transfer.kit_heater import KITElectricalHeater
from rocket_propulsion.heat_transfer.kit_water_rig import (
    KIT_SOURCE,
    kit_heater_fluxes_from_power,
    kit_water_geometry,
)
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientRun,
    KITTransientStage,
    solve_kit_water_transient,
)

OUTPUT = Path(__file__).resolve().parents[1] / "verification/kit_water_axial_wall"
MESHES = {"base": (24, 4, 0.125), "refined": (64, 8, 0.0625)}


def _signals(run: KITTransientRun) -> list[dict]:
    return [{
        "time_s": sample.time_s, "outlet_temperature_k": sample.outlet_temperature_k,
        "pm1_upper_junction_k": sample.planes[0].junction_temperature_k[0],
        "pm9_upper_junction_k": sample.planes[8].junction_temperature_k[3],
        "stored_nickel_energy_j": sample.stored_wall_energy_j,
    } for sample in run.frames]


def _difference(left: list[dict], right: list[dict]) -> dict:
    return {key: max(abs(a[key] - b[key]) for a, b in zip(left, right, strict=True))
            for key in left[0] if key != "time_s"}


def verify() -> dict:
    geometry = kit_water_geometry()
    bore_radius = geometry.inner_diameter_m / 2.0
    spans = geometry.drawn_outer_diameter_spans_m
    volume = pi * sum((end - start) * ((diameter / 2.0)**2 - bore_radius**2)
                      for start, end, diameter in spans)
    cold = KITTransientStage(0.0, 291.0, 0.12, (0.0,) * 6)
    scenarios = {
        "inlet_step": ((cold, KITTransientStage(2.0, 296.0, 0.12, cold.heater_fluxes_w_m2)), None),
        "electrical_pulse": ((
            cold,
            KITTransientStage(2.0, 291.0, 0.12, kit_heater_fluxes_from_power([800.0, 800.0, 800.0, 0.0, 0.0, 0.0])),
            KITTransientStage(10.0, 291.0, 0.12, cold.heater_fluxes_w_m2),
        ), KITElectricalHeater(3.2258e-5)),
    }
    simulations = {}
    for name, (stages, heater) in scenarios.items():
        results = {}
        for level, (axial, radial, dt) in MESHES.items():
            for profile in ("drawn", "uniform"):
                run = solve_kit_water_transient(
                    stages, duration_s=18.0, time_step_s=dt, sample_interval_s=0.25, axial_cells=axial,
                    radial_cells=radial, harmonics=8, electrical_heater=heater, nickel_wall_profile=profile,
                    advection_scheme="limited_remap",
                )
                results[f"{profile}_{level}"] = {
                    "nickel_heat_capacity_j_k": run.nickel_heat_capacity_j_k,
                    "maximum_absolute_energy_residual_j": run.largest_absolute_energy_residual_j,
                    "signals": _signals(run),
                }
        simulations[name] = {
            "runs": results,
            "drawn_vs_uniform": {level: _difference(results[f"drawn_{level}"]["signals"],
                                                   results[f"uniform_{level}"]["signals"]) for level in MESHES},
            "drawn_refinement": _difference(results["drawn_base"]["signals"], results["drawn_refined"]["signals"]),
        }
    return {
        "drawing": {"source": KIT_SOURCE, "figure": "E.2", "outer_diameter_spans_m": spans},
        "mesh": MESHES,
        "drawn_nickel_volume_m3": volume,
        "drawn_nickel_capacity_from_geometry_j_k": volume * 8890.0 * 456.0,
        "simulations": simulations,
    }


def _markdown(result: dict) -> str:
    simulations = result["simulations"]
    runs = [row for scenario in simulations.values() for row in scenario["runs"].values()]
    run = simulations["inlet_step"]["runs"]
    uniform, drawn = (run[f"{name}_base"]["nickel_heat_capacity_j_k"] for name in ("uniform", "drawn"))
    volume_capacity = result["drawn_nickel_capacity_from_geometry_j_k"]
    greatest_balance = max(row["maximum_absolute_energy_residual_j"] for row in runs)
    lines = [
        "# KIT nickel outer diameter profile", "",
        ("The drawing specifies 50 mm end stubs with 20 mm outer diameter and 21.3 mm shoulders before "
         "and after the 19.6 mm instrumented seat. The seat starts at 0.640 m and ends at 2.153 m, "
         "3 mm beyond effective heating. The computed cylindrical envelope omits end chamfers and "
         "individual thermocouple grooves. The 17.1 mm fluid bore is constant."), "",
        (f"Direct integration of the drawn annular volumes gives {volume_capacity:.2f} J/K of nickel heat capacity. "
         f"The mesh gives {drawn:.2f} J/K compared with {uniform:.2f} J/K for the uniform model. "
         f"The eight simulations close the energy balance to {greatest_balance:.2e} J."), "",
        ("The inlet trial steps water temperature by 5 K at 2 s with zero heater power. "
         "The electrical trial drives three upper sectors at 800 W each from 2 to 10 s with inlet temperature held fixed. "
         "Both use 0.12 kg/s water, zero exterior losses and limited remap. The mesh changes jointly from "
         "24 nominal axial cells, 4 radial cells and 0.125 s to 64 axial cells, 8 radial cells and 0.0625 s."), "",
        "| Trial | Mesh | Largest outlet change | Largest PM1 change | Largest PM9 change | Largest nickel energy change |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for name, scenario in simulations.items():
        for mesh, delta in scenario["drawn_vs_uniform"].items():
            lines.append(
                f"| {name.replace('_', ' ')} | {mesh} | {delta['outlet_temperature_k']:.3f} K | "
                f"{delta['pm1_upper_junction_k']:.3f} K | {delta['pm9_upper_junction_k']:.3f} K | "
                f"{delta['stored_nickel_energy_j']:.1f} J |",
            )
    for name, scenario in simulations.items():
        delta = scenario["drawn_refinement"]
        lines.extend(["", (f"The drawn-profile {name.replace('_', ' ')} changes by up to "
                            f"{delta['outlet_temperature_k']:.3f} K at the outlet and "
                            f"{delta['pm1_upper_junction_k']:.3f} K at PM1 under joint refinement.")])
    lines.extend([
        "", "Both inputs are prescribed sensitivity cases. Validation of the installed thermal response requires synchronized measurements.",
        "", f"[KIT drawing, Fig. E.2]({KIT_SOURCE}#page=247) · [Run histories](evidence.json)",
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    report = verify()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (OUTPUT / "summary.md").write_text(_markdown(report), encoding="utf-8")
