"""Verify transient KIT pressure closures using archived steady water observations."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from math import pi
from pathlib import Path
from statistics import mean

from rocket_propulsion.heat_transfer.kit_water_rig import kit_heater_fluxes, kit_water_geometry
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientStage,
    solve_kit_water_transient,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar
from scripts.kit_water_pressure_vv import (
    FIXTURES,
    INLET_PRESSURE_PA,
    MODELS,
    ROOT,
    _condition_on_outlet,
    _rig,
)

OUTPUT = ROOT / "verification/kit_water_pressure_transient"


def _cold(case: dict, temperature: float) -> dict:
    geometry = kit_water_geometry()
    diameter = geometry.inner_diameter_m
    water = wall_fluid_isobar("water", INLET_PRESSURE_PA).at_temperature(temperature)
    flow = case["reynolds"] * pi * diameter * water.viscosity_pa_s / 4.0
    mass_flux = flow * 4.0 / (pi * diameter**2)
    scale = 2.0 * water.density_kg_m3 * diameter / (geometry.effective_heated_length_m * mass_flux**2)
    stage = KITTransientStage(0.0, temperature, flow, (0.0,) * 6)
    results = {}
    for model, (law, roughness) in MODELS.items():
        run = solve_kit_water_transient(
            (stage,), duration_s=0.125, inlet_pressure_pa=INLET_PRESSURE_PA, axial_cells=8, radial_cells=2,
            harmonics=8, pressure_friction_model=law, nickel_absolute_roughness_m=roughness,
        )
        predicted = run.frames[0].heated_span_pressure_drop_pa
        steady = _rig(temperature, flow, "all", 0.0, 12, model).heated_span_pressure_drop_pa
        results[model] = {"darcy_factor": predicted * scale, "heated_pressure_difference_from_steady_pa": predicted - steady}
    return {**case, "models": results}


def _hot(case: dict) -> dict:
    inlet, mass_flow, outlet = (case[key] for key in ("inlet_temperature_k", "mass_flow_kg_s", "outlet_temperature_k"))
    conditioned = _condition_on_outlet(inlet, mass_flow, outlet, "all", 24)
    geometry = conditioned.geometry
    flux = conditioned.heat_to_water_w / (pi * geometry.inner_diameter_m * geometry.effective_heated_length_m)
    stage = KITTransientStage(0.0, inlet, mass_flow, kit_heater_fluxes("all", flux))
    models = {}
    for name, (law, roughness) in MODELS.items():
        run = solve_kit_water_transient(
            (stage,), duration_s=60.0, inlet_pressure_pa=INLET_PRESSURE_PA,
            time_step_s=1.0, sample_interval_s=30.0, axial_cells=24, radial_cells=4, harmonics=8,
            pressure_friction_model=law, nickel_absolute_roughness_m=roughness,
        )
        late = run.frames[-1]
        assert late.pressure_reduction is not None
        models[name] = {
            "physical_heated_span_pa": late.heated_span_pressure_drop_pa,
            "nickel_only_reduction_pa": late.pressure_reduction.nickel_only_reduced_differential_pa,
            "outlet_temperature_k": late.outlet_temperature_k,
            "pressure_drift_last_30_s_pa": late.heated_span_pressure_drop_pa - run.frames[-2].heated_span_pressure_drop_pa,
            "maximum_energy_residual_j": run.largest_absolute_energy_residual_j,
        }
    return {
        "row": case["row"], "reynolds": case["reference_reynolds"], "pressure_pa": case["pressure_drop_pa"],
        "pressure_expanded_uncertainty_pa": case["pressure_drop_expanded_uncertainty_pa"],
        "outlet_temperature_k": outlet, "outer_applied_heat_w": conditioned.heat_to_water_w, "models": models,
    }


def _scores(cold: list[dict], heated: list[dict]) -> dict:
    scores = {}
    for name in MODELS:
        cold_results = [row["models"][name] for row in cold]
        hot_results = [row["models"][name] for row in heated]
        scores[name] = {
            "isothermal_darcy_mape_pct": 100.0 * mean(abs(pred["darcy_factor"] / row["experimental_darcy_factor"] - 1.0)
                                                    for pred, row in zip(cold_results, cold, strict=True)),
            "max_isothermal_difference_from_steady_pa": max(abs(pred["heated_pressure_difference_from_steady_pa"]) for pred in cold_results),
            "max_hot_pressure_drift_last_30_s_pa": max(abs(pred["pressure_drift_last_30_s_pa"]) for pred in hot_results),
            "max_hot_outlet_difference_k": max(abs(pred["outlet_temperature_k"] - row["outlet_temperature_k"])
                                               for pred, row in zip(hot_results, heated, strict=True)),
        }
        for field in ("physical_heated_span_pa", "nickel_only_reduction_pa"):
            errors = [pred[field] - row["pressure_pa"] for pred, row in zip(hot_results, heated, strict=True)]
            scores[name][field] = {"bias_pa": mean(errors), "mae_pa": mean(map(abs, errors)),
                                   "inside_pressure_interval": sum(abs(error) <= row["pressure_expanded_uncertainty_pa"]
                                                                   for error, row in zip(errors, heated, strict=True))}
    return scores


def verify(jobs: int = 4) -> dict:
    cold_reference = json.loads((FIXTURES / "kit_isothermal_friction.json").read_text(encoding="utf-8"))
    hot_reference = json.loads((FIXTURES / "kit_water.json").read_text(encoding="utf-8"))
    temperature = cold_reference["source"]["bulk_temperature_k"]
    cold_cases = cold_reference["observations"]
    heated_cases = [row for row in hot_reference["runs"] if row["reference_reynolds"] >= 30_000]
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        isothermal = list(pool.map(_cold, cold_cases, [temperature] * len(cold_cases)))
        heated = list(pool.map(_hot, heated_cases))
    return {"isothermal_source": cold_reference["source"], "heated_source": hot_reference["source"],
            "isothermal": isothermal, "heated": heated, "scores": _scores(isothermal, heated)}


def _markdown(report: dict) -> str:
    scores = report["scores"]
    lines = [
        "# KIT transient pressure verification", "",
        (f"The comparison evaluates the transient solver on {len(report['isothermal'])} isothermal figure points and "
         f"{len(report['heated'])} uniform heated workbook runs at Reynolds numbers above 30,000. It also compares "
         "isothermal pressure with a separate steady solve using each matching Darcy law. The steady solver updates "
         "properties with local pressure, and the transient solver uses its fixed inlet isobar."),
        "",
        ("Each heated run starts cold and receives constant heat for 60 s. The inferred heat input conditions the "
         "outlet temperature using measured inlet and outlet temperatures and flow. The pressure data do not enter "
         "the energy balance. The archive already applies a steady pressure reduction. Nickel-only reduction is "
         "reported because the raw pressure and installed stainless adapter geometries are unavailable."),
        "",
        "| Darcy law | Isothermal Darcy MAPE | Maximum steady/transient difference | Heated physical bias | Nickel-only reduced bias | Reduced within measurement band |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, score in scores.items():
        reduced = score["nickel_only_reduction_pa"]
        lines.append(f"| {name.replace('_', ' ')} | {score['isothermal_darcy_mape_pct']:.2f}% | "
                     f"{score['max_isothermal_difference_from_steady_pa']:.3f} Pa | "
                     f"{score['physical_heated_span_pa']['bias_pa']:+.1f} Pa | "
                     f"{reduced['bias_pa']:+.1f} Pa | {reduced['inside_pressure_interval']}/{len(report['heated'])} |")
    outlet_error = max(score["max_hot_outlet_difference_k"] for score in scores.values())
    drift = max(score["max_hot_pressure_drift_last_30_s_pa"] for score in scores.values())
    thermal_difference = max(
        max(temperatures) - min(temperatures)
        for temperatures in ([model["outlet_temperature_k"] for model in row["models"].values()] for row in report["heated"])
    )
    energy_residual = max(model["maximum_energy_residual_j"] for row in report["heated"] for model in row["models"].values())
    lines += ["", (f"The maximum outlet mismatch is {outlet_error:.4f} K. During the final 30 s, heated pressure "
                    f"changes by at most {drift:.3g} Pa. Changing the Darcy law changes the outlet by at most "
                    f"{thermal_difference:.3g} K. The maximum energy residual is {energy_residual:.3g} J. These checks "
                    "exercise the transient implementation at measured steady water endpoints. "
                    "Synchronized transient measurements remain necessary for testing "
                    "pressure and sensor dynamics on the installed rig."), "",
              ("[Isothermal and reduction method in the thesis](https://publikationen.bibliothek.kit.edu/1000171445/153051136) · "
               "[Heated water workbook](https://doi.org/10.35097/1421)")]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=4)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    report = verify(args.jobs)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (args.output / "summary.md").write_text(_markdown(report), encoding="utf-8")


if __name__ == "__main__":
    main()
