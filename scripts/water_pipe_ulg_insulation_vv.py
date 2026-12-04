"""Test transient insulation heat storage against the four Liège water-pipe runs."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from math import pi
from pathlib import Path

from scripts.water_pipe_ulg_vv import (
    ASSUMPTIONS,
    DATA,
    PE_FOAM_HEAT_CAPACITY_SOURCE,
    PE_FOAM_VOLUMETRIC_CAPACITY_J_M3_K,
    ROOT,
    _outlet_scores,
    _solve,
    read_experiment,
)

OUTPUT = ROOT / "verification/water_pipe_ulg_insulation"
EXPERIMENT_SOURCE = "https://publications.rwth-aachen.de/record/716090"
FOAM_DENSITY_SOURCE = "https://www.armacell.com/en-US/product/technical-specs/tubolit-tubes"
MATERIAL_ASSUMPTION = "Representative polyethylene foam with a room-temperature heat capacity, independent of the runs."


def _experiment(name: str) -> dict:
    rows = read_experiment(name)
    values = [row.outlet_water_k for row in rows]
    times = [row.time_s for row in rows]
    refinements = (0, 2, 4, 8) if name in ("A", "C") else (0, 4)
    baseline = _solve(rows, 64, 2.0, True)
    comparison = []
    for radial in refinements:
        trace = baseline if radial == 0 else _solve(rows, 64, 2.0, True, insulation_radial_cells=radial)
        scores = _outlet_scores(times, trace.face_temperature_k, values, trace.initial_residence_s)
        comparison.append({
            "insulation_radial_cells": radial,
            "water_outlet_rmse_k": scores["all_samples"]["rmse_k"],
            "half_rise_delay_error_s": scores["half_rise_delay_error_s"],
            "outlet_rise_10_to_90_s": scores["rise_10_to_90_s"],
            "maximum_energy_residual_j": trace.maximum_energy_residual_j,
            "largest_water_outlet_change_k": max(abs(a - b) for a, b in zip(
                trace.face_temperature_k, baseline.face_temperature_k, strict=True,
            )),
            "largest_pipe_outlet_change_k": max(abs(a - b) for a, b in zip(
                trace.outlet_pipe_surface_k, baseline.outlet_pipe_surface_k, strict=True,
            )),
        })
    return {"experiment": name, "data_blob": DATA[name][1], "samples": len(rows), "comparison": comparison}


def verify(jobs: int = 4) -> dict:
    with ProcessPoolExecutor(max_workers=jobs) as worker:
        experiments = list(worker.map(_experiment, DATA))
    radius = ASSUMPTIONS["bore_diameter_m"] / 2 + ASSUMPTIONS["wall_thickness_m"]
    insulation = ASSUMPTIONS["insulation_thickness_m"]
    heat_capacity_per_length = pi * ((radius + insulation)**2 - radius**2) * PE_FOAM_VOLUMETRIC_CAPACITY_J_M3_K
    return {
        "experiment_source": EXPERIMENT_SOURCE,
        "foam_heat_capacity_source": PE_FOAM_HEAT_CAPACITY_SOURCE,
        "foam_density_source": FOAM_DENSITY_SOURCE,
        "material_assumption": MATERIAL_ASSUMPTION,
        "axial_cells": 64,
        "maximum_step_s": 2.0,
        "outer_air_coefficient_w_m2_k": ASSUMPTIONS["outer_air_coefficient_w_m2_k"],
        "foam_volumetric_capacity_j_m3_k": PE_FOAM_VOLUMETRIC_CAPACITY_J_M3_K,
        "foam_heat_capacity_per_length_j_m_k": heat_capacity_per_length,
        "insulation_diffusion_scale_s": insulation**2 * PE_FOAM_VOLUMETRIC_CAPACITY_J_M3_K
        / ASSUMPTIONS["insulation_conductivity_w_m_k"],
        "experiments": experiments,
    }


def _markdown(report: dict) -> str:
    lines = [
        "# Insulation storage in the Liège pipe experiment", "",
        ("The Liège pipe uses a 13 mm insulation layer with 0.04 W/(m·K) conductivity. The baseline "
         "uses the cylindrical insulation resistance. The dynamic calculations add radial finite volumes "
         "and keep the measured inlet history, flow, steel geometry and the existing 5 W/(m²·K) "
         "outer air coefficient. The water and steel solve shares its heat flux with the insulation "
         "at every implicit step."), "",
        (f"The representative polyethylene foam uses 25 kg/m³ and 2269 J/(kg·K), which give "
         f"{report['foam_heat_capacity_per_length_j_m_k']:.1f} J/(m·K) of insulation storage and a "
         f"diffusion scale of {report['insulation_diffusion_scale_s']:.0f} s across the layer. The capacity "
         "comes from a separate foam sample and the installed Liège insulation's capacity is unavailable. "
         "The initial insulation temperatures follow steady radial conduction from the initial steel field."), "",
        "| Run | Radial insulation cells | Water outlet RMSE | Half-rise timing error | Largest water outlet change |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for exp in report["experiments"]:
        for record in exp["comparison"]:
            delay = record["half_rise_delay_error_s"]
            delay_text = f"{delay:+.2f} s" if delay is not None else "—"
            lines.append(
                f"| {exp['experiment']} | {record['insulation_radial_cells']} | "
                f"{record['water_outlet_rmse_k']:.3f} K | {delay_text} | {record['largest_water_outlet_change_k']:.3f} K |"
            )
    max_residual = max(r["maximum_energy_residual_j"] for exp in report["experiments"] for r in exp["comparison"])
    lines.extend(("", (
        f"The largest discrete energy residual is {max_residual:.3g} J. The balance includes water, steel, "
        "insulation storage and heat delivered to the surrounding air. The changes describe an independently "
        "specified sensitivity. KIT's installed insulation needs its own material and geometry measurements."
    ), "", (
        f"[Liège apparatus]({report['experiment_source']}) · [Foam density data]({report['foam_density_source']}) · "
        f"[Independent foam heat-capacity data]({report['foam_heat_capacity_source']}) · [Metrics](evidence.json)"
    )))
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=4)
    args = parser.parse_args()
    report = verify(args.jobs)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (args.output / "summary.md").write_text(_markdown(report), encoding="utf-8")
    print(f"Compared insulation storage in {len(report['experiments'])} Liège experiments.")


if __name__ == "__main__":
    main()
