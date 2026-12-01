"""Test whether inlet-to-outlet calorimetry supports a transferable KIT heat boundary."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from math import pi
from pathlib import Path
from statistics import mean

from rocket_propulsion.heat_transfer.kit_water_rig import (
    KITWaterRigResult,
    kit_heater_fluxes,
    kit_water_geometry,
    solve_kit_water_rig,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/reference_data/thermal_experiment"
AMBIENT_K = 293.15
INLET_PRESSURE_PA = 150000.0
PROBE_COEFFICIENT_W_M2_K = 1.0
FOLD_FACTORS = ("nominal_inlet_c", "nominal_flux_w_m2", "layout")
VARIANTS = ("nominal", "gain", "gain_and_loss")


def _solve(case: dict, cells: int, gain: float = 1.0, ambient_coefficient: float = 0.0,
           ambient_temperature_k: float = AMBIENT_K) -> KITWaterRigResult:
    return solve_kit_water_rig(
        inlet_temperature_k=case["inlet_temperature_k"], inlet_pressure_pa=INLET_PRESSURE_PA,
        mass_flow_kg_s=case["mass_flow_kg_s"],
        heater_fluxes_w_m2=kit_heater_fluxes(case["layout"], gain * case["nominal_flux_w_m2"]),
        ambient_temperature_k=ambient_temperature_k, ambient_heat_transfer_coefficient_w_m2_k=ambient_coefficient,
        cells=cells, harmonics=8,
    )


def _observables(rig: KITWaterRigResult) -> dict:
    return {
        "outlet_temperature_k": rig.downstream_unheated.outlet.temperature_k,
        "pm9_wall_temperature_k": rig.planes[8].fluid.wall_temperature_k,
        "heated_pressure_drop_pa": rig.heated_span_pressure_drop_pa,
        "heat_to_water_w": rig.heat_to_water_w,
        "ambient_heat_loss_w": rig.ambient_heat_loss_w,
    }


def _feature(task: tuple[dict, int]) -> dict:
    case, cells = task
    nominal = _solve(case, cells)
    probe = _solve(case, cells, ambient_coefficient=PROBE_COEFFICIENT_W_M2_K)
    inlet, nominal_outlet = nominal.upstream_unheated.inlet, nominal.downstream_unheated.outlet
    measured_outlet = wall_fluid_isobar("water", nominal_outlet.pressure_pa).at_temperature(case["outlet_temperature_k"])
    geometry = nominal.geometry
    cross_section = pi * geometry.inner_diameter_m**2 / 4.0
    flow = case["mass_flow_kg_s"]
    outlet_velocity = flow / (cross_section * measured_outlet.density_kg_m3)
    power = flow * (measured_outlet.enthalpy_j_kg - inlet.properties.enthalpy_j_kg
                    + (outlet_velocity**2 - inlet.velocity_m_s**2) / 2.0)
    return {
        "case": {key: case[key] for key in (
            "layout", "row", "nominal_inlet_c", "nominal_flux_w_m2", "inlet_temperature_k",
            "mass_flow_kg_s", "reference_reynolds",
        )},
        "reference": {"heat_to_water_w": power, "outlet_temperature_k": case["outlet_temperature_k"],
                      "pm9_wall_temperature_k": case["inner_wall_mean_k"], "heated_pressure_drop_pa": case["pressure_drop_pa"]},
        "nominal": _observables(nominal), "nominal_power_w": nominal.heater_input_w,
        "ambient_sensitivity_m2_k": probe.ambient_heat_loss_w / PROBE_COEFFICIENT_W_M2_K,
        "capacity_rate_w_k": flow * measured_outlet.cp_j_kg_k,
    }


def _outer_area() -> float:
    rig = kit_water_geometry()
    return pi * (rig.inner_diameter_m + 2.0 * rig.wall_thickness_m) * rig.effective_heated_length_m


def _fit(training: list[dict], *, ambient_k: float = AMBIENT_K) -> dict:
    import numpy as np

    area_shift = _outer_area() * (AMBIENT_K - ambient_k)
    matrix = np.array([
        [row["nominal_power_w"], -(row["ambient_sensitivity_m2_k"] + area_shift)]
        for row in training
    ])
    scale = np.array([row["capacity_rate_w_k"] for row in training])
    target = np.array([row["reference"]["heat_to_water_w"] for row in training]) / scale
    weighted = matrix / scale[:, None]
    gain = float(np.linalg.lstsq(weighted[:, :1], target, rcond=None)[0][0])
    fit, _, rank, _ = np.linalg.lstsq(weighted, target, rcond=None)
    # Once a fit reaches the passive boundary, the constrained minimum is the gain-only solution.
    with_loss = (float(fit[0]), float(fit[1])) if rank == 2 and fit[1] > 0.0 else (gain, 0.0)
    return {"ambient_temperature_k": ambient_k, "gain": (gain, 0.0), "gain_and_loss": with_loss}


def _evaluate(task: tuple[dict, int, dict]) -> dict:
    row, cells, coefficients = task
    prediction = {"nominal": row["nominal"]}
    for variant in VARIANTS[1:]:
        gain, loss = coefficients[variant]
        prediction[variant] = _observables(_solve(row["case"], cells, gain, loss, coefficients["ambient_temperature_k"]))
    return {"case": row["case"], "reference": row["reference"], "predictions": prediction}


def _metrics(rows: list[dict]) -> dict:
    scores = {}
    for name in VARIANTS:
        residuals = {
            channel: [row["predictions"][name][channel] - row["reference"][channel] for row in rows]
            for channel in ("outlet_temperature_k", "pm9_wall_temperature_k", "heated_pressure_drop_pa", "heat_to_water_w")
        }
        scores[name] = {channel: {"mae": mean(map(abs, values)), "bias": mean(values)}
                        for channel, values in residuals.items()}
    return scores


def verify(cells: int, jobs: int) -> dict:
    uniform = json.loads((FIXTURES / "kit_water.json").read_text(encoding="utf-8"))
    sectors = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))
    if uniform["source"]["workbook_sha256"] != sectors["source"]["workbook_sha256"]:
        raise ValueError("The KIT fixtures must come from the same workbook.")
    cases = [{"layout": "all", **case} for case in uniform["runs"]] + sectors["runs"]
    scores, folds = {}, {}
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        features = list(pool.map(_feature, ((case, cells) for case in cases), chunksize=3))
        for factor in FOLD_FACTORS:
            folds[factor] = []
            for setting in sorted({row["case"][factor] for row in features}):
                training = [row for row in features if row["case"][factor] != setting]
                held_out = [row for row in features if row["case"][factor] == setting]
                coefficients = _fit(training)
                predictions = list(pool.map(
                    _evaluate, ((row, cells, coefficients) for row in held_out), chunksize=3,
                ))
                folds[factor].append({
                    "held_out": setting, "training_runs": len(training), "held_out_runs": len(held_out),
                    "calibration": coefficients, "scores": _metrics(predictions), "runs": predictions,
                })
            combined = [row for fold in folds[factor] for row in fold["runs"]]
            if len({(row["case"]["layout"], row["case"]["row"]) for row in combined}) != len(cases):
                raise RuntimeError("Every archived run must be evaluated once for each held-out factor.")
            scores[factor] = _metrics(combined)
    all_flux_folds = [row for fold in folds["nominal_flux_w_m2"] for row in fold["runs"]]
    high_flow = [row for row in all_flux_folds if row["case"]["layout"] == "all" and row["case"]["reference_reynolds"] >= 30000]
    return {
        "source": uniform["source"], "cells": cells, "property_pressure_pa": INLET_PRESSURE_PA,
        "runs": len(cases), "scores": scores, "folds": folds,
        "ambient_assumption_sensitivity": [_fit(features, ambient_k=temperature) for temperature in (288.15, 293.15, 298.15)],
        "uniform_high_flow": {"runs": len(high_flow), "scores": _metrics(high_flow)},
    }


def _triplet(scores: dict, channel: str, metric: str = "mae", digits: int = 3) -> str:
    return " → ".join(f"{scores[name][channel][metric]:.{digits}f}" for name in VARIANTS)


def _markdown(report: dict) -> str:
    lines = [
        "# KIT water heat boundary with grouped holdouts", "",
        ("The 185 runs provide measured fluid temperatures, flow and nominal heater settings. The target for fitting "
         "is the water enthalpy increase reconstructed from the measured inlet and outlet states. The inlet pressure "
         "is assumed to be 150 kPa and outlet pressure is taken from the nominal solve. The heat-rate fit weights "
         "residuals by inverse water heat-capacity rate, so its objective approximates outlet temperature error."), "",
        ("The gain model multiplies the nominal input by a common factor. The second model also lets heat pass "
         "through the solver's distributed exterior boundary with a nonnegative coefficient. A 1 W/(m²·K) "
         "probe at nominal power estimates its local sensitivity. Each held-out case is evaluated with a fresh "
         "nonlinear solve and uses no measured outlet, pressure or PM9 temperature as an input."), "",
        "| Held-out factor | Outlet MAE (K) | PM9 mean-wall MAE (K) | Heated pressure MAE (Pa) |",
        "| --- | --- | --- | --- |",
    ]
    for factor in FOLD_FACTORS:
        scores = report["scores"][factor]
        lines.append(f"| {factor.replace('_', ' ')} | {_triplet(scores, 'outlet_temperature_k')} | "
                     f"{_triplet(scores, 'pm9_wall_temperature_k')} | {_triplet(scores, 'heated_pressure_drop_pa', digits=1)} |")
    lines += [
        "", "Triplets are nominal input, fitted gain, then fitted gain and exterior loss.", "",
        "| Held-out heater layout | Runs | Outlet MAE (K) | PM9 mean-wall MAE (K) | Estimated loss coefficient (W/(m²·K)) |",
        "| --- | ---: | --- | --- | ---: |",
    ]
    for fold in report["folds"]["layout"]:
        lines.append(f"| {fold['held_out']} | {fold['held_out_runs']} | {_triplet(fold['scores'], 'outlet_temperature_k')} | "
                     f"{_triplet(fold['scores'], 'pm9_wall_temperature_k')} | {fold['calibration']['gain_and_loss'][1]:.2f} |")
    flow = report["uniform_high_flow"]
    lines += [
        "",
        (f"In the {flow['runs']} uniform runs at reported Re ≥ 30,000, the heated pressure bias after splitting "
         f"by nominal heat flux is {_triplet(flow['scores'], 'heated_pressure_drop_pa', 'bias', 1)} Pa."), "",
        "| Assumed ambient temperature | All-data fitted gain | All-data fitted loss coefficient (W/(m²·K)) |",
        "| ---: | ---: | ---: |",
    ]
    for model in report["ambient_assumption_sensitivity"]:
        gain, coefficient = model["gain_and_loss"]
        lines.append(f"| {model['ambient_temperature_k'] - 273.15:g} °C | {gain:.4f} | {coefficient:.2f} |")
    lines += [
        "", ("The effective gain and exterior coefficient can absorb differences in the nominal electrical setting, "
             "insulation and boundary temperatures. Actual electrical input and ambient temperatures are unavailable "
             "for these runs. PM9 remains a useful comparison but its experimental reduction shares the calorimetry. "
             "All folds share the same apparatus."), "",
        ("[Published water dataset](https://doi.org/10.35097/1421) · "
         "[Thesis §3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136) · "
         "[Run-level evidence](evidence.json)"),
    ]
    return "\n".join(lines) + "\n"


def _plot(report: dict, output: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = [row for fold in report["folds"]["nominal_flux_w_m2"] for row in fold["runs"]]
    reynolds = [row["case"]["reference_reynolds"] for row in rows]
    fig, axes = plt.subplots(2, 1, figsize=(10, 6.8), sharex=True, layout="constrained")
    styles = (
        ("nominal", "Nominal heat input", "none", "#8d572b", 24, 0.60),
        ("gain_and_loss", "Fitted gain and exterior loss", "#17687f", "#17687f", 14, 0.72),
    )
    for axis, (channel, label) in zip(axes, (
        ("outlet_temperature_k", "Outlet temperature error (K)"),
        ("heated_pressure_drop_pa", "Heated pressure error (Pa)"),
    ), strict=True):
        axis.axhline(0, color="#5b6167", linewidth=0.75)
        for variant, text, fill, edge, size, alpha in styles:
            errors = [row["predictions"][variant][channel] - row["reference"][channel] for row in rows]
            axis.scatter(reynolds, errors, s=size, facecolors=fill, edgecolors=edge, linewidths=0.75, alpha=alpha, label=text)
        axis.set_ylabel(label)
        axis.grid(axis="y", color="#d4dbdf", linewidth=0.5)
        axis.spines[["top", "right"]].set_visible(False)
    axes[0].legend(loc="upper right", frameon=False, fontsize=9)
    axes[1].set_xlabel("Reported Reynolds number")
    fig.suptitle("KIT water experiments with each heat-input level held out", fontsize=14)
    fig.savefig(output, dpi=180, facecolor="white")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells", type=int, default=24)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=4)
    parser.add_argument("--output", type=Path, default=ROOT / "verification/kit_water_heat_budget")
    parser.add_argument("--plot", action="store_true", help="Render the held-out outlet and pressure residuals.")
    args = parser.parse_args()
    report = verify(args.cells, args.jobs)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "summary.md").write_text(_markdown(report), encoding="utf-8")
    (args.output / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    if args.plot:
        _plot(report, args.output / "residuals.png")
    print(f"Checked {report['runs']} published runs with three grouped holdout designs.")


if __name__ == "__main__":
    main()
