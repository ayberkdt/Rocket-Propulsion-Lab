"""Test whether isothermal KIT water pressure residuals transfer to heated water."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean

from scipy.optimize import brentq

from rocket_propulsion.heat_transfer.convection import filonenko_friction_factor
from rocket_propulsion.heat_transfer.kit_water_rig import KITWaterRigResult
from scripts.kit_water_pressure_vv import FIXTURES, ROOT, _condition_on_outlet

HIGH_REYNOLDS = 30_000
OUTPUT = ROOT / "verification/kit_water_pressure_transfer"


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _isothermal_ratio(row: dict) -> float:
    return row["experimental_darcy_factor"] / row["filonenko_darcy_factor"]


def _heated_case(case: dict, ratio: float, cells: int) -> dict:
    inlet, flow, outlet = (case[key] for key in (
        "inlet_temperature_k", "mass_flow_kg_s", "outlet_temperature_k",
    ))
    reference = case["pressure_drop_pa"]
    flow_uncertainty = case["mass_flow_expanded_uncertainty_kg_s"]

    def pressure_rig(flow_kg_s: float) -> KITWaterRigResult:
        return _condition_on_outlet(inlet, flow_kg_s, outlet, "all", cells)

    nominal = pressure_rig(flow)
    friction = nominal.heated_section.friction_pressure_drop_pa
    baseline = nominal.heated_span_pressure_drop_pa
    low = pressure_rig(flow - flow_uncertainty).heated_span_pressure_drop_pa
    high = pressure_rig(flow + flow_uncertainty).heated_span_pressure_drop_pa
    pressure_uncertainty = case["pressure_drop_expanded_uncertainty_pa"]
    pressure_band = reference - pressure_uncertainty, reference + pressure_uncertainty
    pressure_zero_interval = [baseline - bound for bound in reversed(pressure_band)]
    heated_inlet = nominal.heated_section.inlet
    dynamic_pressure = 0.5 * heated_inlet.properties.density_kg_m3 * heated_inlet.velocity_m_s**2
    flow_band = flow - flow_uncertainty, flow + flow_uncertainty
    shared_flow_interval = None
    if low <= pressure_band[1] and high >= pressure_band[0]:
        # Solve the boundaries in flow, with the nominal thermal endpoints held.
        feasible_low, feasible_high = flow_band
        if low < pressure_band[0]:
            feasible_low = brentq(lambda value: pressure_rig(value).heated_span_pressure_drop_pa - pressure_band[0], *flow_band)
        if high > pressure_band[1]:
            feasible_high = brentq(lambda value: pressure_rig(value).heated_span_pressure_drop_pa - pressure_band[1], *flow_band)
        shared_flow_interval = [100.0 * (value / flow - 1.0) for value in (feasible_low, feasible_high)]
    flow_scale = (high - low) / (2.0 * flow_uncertainty)
    equivalent_flow = flow + (reference - baseline) / flow_scale
    equivalent = pressure_rig(equivalent_flow)
    equivalent_power_change = equivalent.heat_to_water_w - nominal.heat_to_water_w
    # At fixed mass flow, smooth-tube Darcy pressure scales approximately as D^-4.75.
    diameter = nominal.geometry.inner_diameter_m
    equivalent_diameter = diameter * (baseline / reference) ** (1.0 / 4.75)
    return {
        "source_row": case["row"],
        "reported_reynolds": case["reference_reynolds"],
        "reference_pa": reference,
        "pressure_expanded_uncertainty_pa": case["pressure_drop_expanded_uncertainty_pa"],
        "nominal_pressure_pa": baseline,
        "nickel_only_pressure_pa": nominal.pressure_reduction.nickel_only_reduced_differential_pa,
        "isothermal_ratio_pressure_pa": baseline + (ratio - 1.0) * friction,
        "reported_flow_kg_s": flow,
        "flow_expanded_uncertainty_kg_s": flow_uncertainty,
        "flow_scale_interval_percent": shared_flow_interval,
        "pressure_zero_interval_pa": pressure_zero_interval,
        "heated_inlet_dynamic_pressure_pa": dynamic_pressure,
        "velocity_head_multiplier_interval": [offset / dynamic_pressure for offset in pressure_zero_interval],
        "equivalent_flow_shift_fraction": equivalent_flow / flow - 1.0,
        "equivalent_flow_verified_pressure_pa": equivalent.heated_span_pressure_drop_pa,
        "equivalent_flow_net_heat_change_w": equivalent_power_change,
        "equivalent_bore_change_mm": 1000.0 * (equivalent_diameter - diameter),
    }


def _scores(rows: list[dict], key: str) -> dict:
    residuals = [row[key] - row["reference_pa"] for row in rows]
    return {
        "bias_pa": mean(residuals),
        "mae_pa": mean(map(abs, residuals)),
        "within_pressure_uncertainty": sum(
            abs(residual) <= row["pressure_expanded_uncertainty_pa"]
            for row, residual in zip(rows, residuals, strict=True)
        ),
    }


def _group(rows: list[dict]) -> dict:
    return {
        "runs": len(rows),
        "scores": {
            key: _scores(rows, key)
            for key in ("nominal_pressure_pa", "nickel_only_pressure_pa", "isothermal_ratio_pressure_pa")
        },
        "mean_flow_shift_percent": 100.0 * mean(row["equivalent_flow_shift_fraction"] for row in rows),
        "equivalent_flow_within_expanded_uncertainty": sum(
            abs(row["equivalent_flow_shift_fraction"] * row["reported_flow_kg_s"])
            <= row["flow_expanded_uncertainty_kg_s"]
            for row in rows
        ),
        "maximum_flow_verification_residual_pa": max(
            abs(row["equivalent_flow_verified_pressure_pa"] - row["reference_pa"]) for row in rows
        ),
        "mean_net_heat_change_w_at_equivalent_flow": mean(row["equivalent_flow_net_heat_change_w"] for row in rows),
        "mean_equivalent_bore_change_mm": mean(row["equivalent_bore_change_mm"] for row in rows),
    }


def _common_interval(rows: list[dict], key: str) -> dict:
    intervals = [(row["source_row"], *row[key]) for row in rows if row[key] is not None]
    if not intervals:
        return {"compatible_rows": [], "representative_value": None, "individually_compatible_count": 0}
    endpoints = {bound for _, low, high in intervals for bound in (low, high)}
    if any(low <= 0.0 <= high for _, low, high in intervals):
        endpoints.add(0.0)
    coverage = {point: [row for row, low, high in intervals if low <= point <= high] for point in endpoints}
    point = min(coverage, key=lambda value: (-len(coverage[value]), abs(value), value))
    return {"compatible_rows": coverage[point], "representative_value": point, "individually_compatible_count": len(intervals)}


def _markdown(report: dict) -> str:
    rows = [
        "# KIT water pressure transfer", "",
        ("The archived heated differential is already reduced to the heated span. The thesis "
        "describes a length-based correction for unheated nickel and stainless pipe. "
        "The raw sensor differential, meter calibration, and as-built bore survey were unavailable. "
        "The water tests use the 17.1 mm drawing diameter and an assumed 150 kPa inlet pressure."),
        "",
        (f"The {len(report['isothermal_points'])} isothermal points in this range give a mean "
        f"observed-to-Filonenko Darcy-factor ratio of {report['isothermal_ratio']:.4f}. "
        f"{report['isothermal_inside_plotted_interval']} of their plotted Darcy-factor intervals contain "
        "the original Filonenko prediction. "
        "Only the friction component is scaled when transferring this ratio to the heated runs. "
        "Measured inlet and outlet temperatures condition the heat input in every heated comparison."),
        "",
        "| Uniform heated group | Runs | Nominal bias | Nickel-only reduction bias | Isothermal-ratio bias | Within pressure uncertainty after transfer |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    labels = {
        "within_isothermal_range": "Within isothermal Reynolds range",
        "above_isothermal_range": "Above isothermal Reynolds range",
        "all_high": "All heated runs with Re >= 30,000",
    }
    for key, summary in report["groups"].items():
        scores = summary["scores"]
        corrected = scores["isothermal_ratio_pressure_pa"]
        rows.append(
            f"| {labels[key]} | {summary['runs']} | {scores['nominal_pressure_pa']['bias_pa']:+.1f} Pa | "
            f"{scores['nickel_only_pressure_pa']['bias_pa']:+.1f} Pa | {corrected['bias_pa']:+.1f} Pa | "
            f"{corrected['within_pressure_uncertainty']}/{summary['runs']} |"
        )
    summary = report["groups"]["all_high"]
    rows.extend((
        "",
        (f"The pressure-equivalent flow shift averages {summary['mean_flow_shift_percent']:+.2f}%. "
        f"In {summary['equivalent_flow_within_expanded_uncertainty']}/{summary['runs']} runs its magnitude is "
        "inside the run's expanded flow uncertainty. Each shift was rerun through the steady model "
        f"at the measured thermal endpoints, with a maximum pressure residual of "
        f"{summary['maximum_flow_verification_residual_pa']:.1f} Pa. Maintaining those endpoints requires "
        f"a mean change of {summary['mean_net_heat_change_w_at_equivalent_flow']:+.1f} W in inferred water heating. "
        f"At fixed flow, smooth-tube diameter scaling gives a mean equivalent bore change of "
        f"{summary['mean_equivalent_bore_change_mm']:+.3f} mm. This is a sensitivity estimate from Darcy scaling."),
        "",
        ("The data support a shared hydraulic residual across operating conditions on this rig. "
        "The isothermal estimate inherits the plotted flow coordinate and instrument uncertainties. "
        "Flow, diameter, the reduction model, and friction remain confounded. "
        "The transfer is an evidence check and carries no runtime calibration."),
        "",
        "Source: [KIT thesis, Fig. 3.10 and pressure reduction in §3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136).",
    ))
    flow = report["common_changes"]["flow_scale"]
    zero = report["common_changes"]["pressure_zero"]
    head = report["common_changes"]["velocity_head"]
    flow_value = "—" if flow["representative_value"] is None else f"{flow['representative_value']:+.2f}%"
    rows.extend((
        "", "## Can one instrument correction explain the high-flow residual?", "",
        ("For each run, solve the flow interval that reaches the published pressure band while staying within the "
         "published flow band. The inlet and outlet temperatures stay at the recorded nominal values. Separately, "
         "take the pressure-zero interval implied by the nominal prediction and published pressure band. Dividing "
         "that interval by the heated-inlet dynamic pressure yields the range for a velocity-head correction "
         "subtracted from the nominal prediction. For each hypothesis, find the largest set of runs that shares "
         "one value. These are sensitivity checks at fixed conditions."), "",
        "| Hypothesis | Individually compatible | Largest shared subset | Representative value |", "| :--- | ---: | ---: | ---: |",
        (f"| One multiplicative flow change | {flow['individually_compatible_count']}/{summary['runs']} | "
         f"{len(flow['compatible_rows'])}/{summary['runs']} | {flow_value} |"),
        (f"| One pressure offset subtracted from the nominal prediction | {zero['individually_compatible_count']}/{summary['runs']} | "
         f"{len(zero['compatible_rows'])}/{summary['runs']} | {zero['representative_value']:+.1f} Pa |"),
        (f"| One multiplier of heated-inlet dynamic pressure | {head['individually_compatible_count']}/{summary['runs']} | "
         f"{len(head['compatible_rows'])}/{summary['runs']} | {head['representative_value']:+.4f} |"), "",
        ("A velocity-head term represents a geometry or pressure-reduction effect proportional to local dynamic "
         "pressure. Actual tap dimensions and raw differential are needed to relate this sensitivity to the rig. "
         "The run-level data record the compatible conditions and their intervals."),
    ))
    return "\n".join(rows) + "\n"


def verify(cells: int = 24) -> dict:
    reference = _read(FIXTURES / "kit_isothermal_friction.json")
    isothermal = [
        {**row, "filonenko_darcy_factor": filonenko_friction_factor(row["reynolds"]).value}
        for row in reference["observations"] if row["reynolds"] >= HIGH_REYNOLDS
    ]
    ratio = mean(map(_isothermal_ratio, isothermal))
    maximum_reynolds = max(row["reynolds"] for row in isothermal)
    runs = [
        _heated_case(case, ratio, cells) for case in _read(FIXTURES / "kit_water.json")["runs"]
        if case["reference_reynolds"] >= HIGH_REYNOLDS
    ]
    return {
        "cells": cells,
        "isothermal_source": reference["source"],
        "isothermal_points": isothermal,
        "isothermal_ratio": ratio,
        "isothermal_inside_plotted_interval": sum(
            abs(row["experimental_darcy_factor"] - row["filonenko_darcy_factor"]) <= row["plotted_half_interval"]
            for row in isothermal
        ),
        "groups": {
            "within_isothermal_range": _group([row for row in runs if row["reported_reynolds"] <= maximum_reynolds]),
            "above_isothermal_range": _group([row for row in runs if row["reported_reynolds"] > maximum_reynolds]),
            "all_high": _group(runs),
        },
        "common_changes": {
            "flow_scale": _common_interval(runs, "flow_scale_interval_percent"),
            "pressure_zero": _common_interval(runs, "pressure_zero_interval_pa"),
            "velocity_head": _common_interval(runs, "velocity_head_multiplier_interval"),
        },
        "runs": runs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells", type=int, default=24)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    report = verify(args.cells)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "evidence.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (args.output / "summary.md").write_text(_markdown(report), encoding="utf-8")


if __name__ == "__main__":
    main()
