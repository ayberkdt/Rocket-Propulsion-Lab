"""Check the KIT pressure contrast between matched top- and bottom-heated water runs."""

from __future__ import annotations

import argparse
import json
from itertools import product
from pathlib import Path
from statistics import mean

from rocket_propulsion.core.numerics import bisect_monotonic
from scripts.kit_water_pressure_vv import FIXTURES, ROOT, _condition_on_outlet

BASELINE = ROOT / "verification/kit_water_pressure/evidence.json"
OUTPUT = ROOT / "verification/kit_water_pressure_orientation"
MATCH_FIELDS = ("design_reynolds", "nominal_inlet_c", "nominal_flux_w_m2")


def _paired_cases(cases: list[dict]) -> list[tuple[tuple, dict, dict]]:
    layouts: dict[str, dict[tuple, dict]] = {"top": {}, "bottom": {}}
    for case in cases:
        key = tuple(case[field] for field in MATCH_FIELDS)
        by_condition = layouts[case["layout"]]
        if key in by_condition:
            raise ValueError(f"Duplicate {case['layout']} observation at nominal condition {key}.")
        by_condition[key] = case
    top, bottom = layouts["top"], layouts["bottom"]
    return [(key, top[key], bottom[key]) for key in sorted(top.keys() & bottom.keys())]


def _pressure(case: dict, cells: int, flow_change: float = 0.0,
              inlet_offset: float = 0.0, outlet_offset: float = 0.0) -> float:
    rig = _condition_on_outlet(
        case["inlet_temperature_k"] + inlet_offset * case["inlet_temperature_expanded_uncertainty_k"],
        case["mass_flow_kg_s"] * (1.0 + flow_change),
        case["outlet_temperature_k"] + outlet_offset * case["outlet_temperature_expanded_uncertainty_k"],
        case["layout"], cells,
    )
    return rig.heated_span_pressure_drop_pa


def _contrast_sensitivity(top: dict, bottom: dict, cells: int, prediction: float, reference: float,
                          band: float) -> dict:
    max_fraction = min(case["mass_flow_expanded_uncertainty_kg_s"] / case["mass_flow_kg_s"]
                       for case in (top, bottom))

    def difference(top_change: float, bottom_change: float) -> float:
        return _pressure(top, cells, top_change) - _pressure(bottom, cells, bottom_change)

    shared = [difference(fraction * max_fraction, fraction * max_fraction)
              for fraction in (-1.0, -0.5, 0.0, 0.5, 1.0)]
    if abs(shared[2] - prediction) > 1e-5:
        raise ValueError("Nominal pressure replay differs from the baseline evidence.")
    thermal = [[_pressure(case, cells, inlet_offset=i, outlet_offset=o)
                for i, o in product((-1.0, 1.0), repeat=2)] for case in (top, bottom)]
    thermal_range = [min(thermal[0]) - max(thermal[1]), max(thermal[0]) - min(thermal[1])]

    def opposite(fraction: float) -> float:
        return difference(fraction, -fraction)

    low, high = opposite(-max_fraction), opposite(max_fraction)
    half_difference = pressure_difference = None
    if low <= reference + band and high >= reference - band:
        target = min(high, max(low, reference))
        half_difference = bisect_monotonic(opposite, target, -max_fraction, max_fraction, tolerance=1e-8)
        pressure_difference = opposite(half_difference)
        if abs(pressure_difference - reference) > band:
            raise ValueError("Re-solved opposite flow departures missed the pressure band.")
    return {
        "common_flow_fraction_limit": max_fraction,
        "shared_flow_sampled_contrast_range_pa": [min(shared), max(shared)],
        "fixed_flow_temperature_corner_contrast_range_pa": thermal_range,
        "opposite_flow_endpoint_contrast_range_pa": [low, high],
        "opposite_flow_top_fraction": half_difference,
        "opposite_flow_contrast_pa": pressure_difference,
    }


def verify() -> dict:
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    archive = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))
    predictions = {(row["layout"], row["source_row"]): row for row in baseline["outlet_conditioned_runs"]}
    pairs = []
    for key, top, bottom in _paired_cases(archive["runs"]):
        records = [predictions[(case["layout"], case["row"])] for case in (top, bottom)]
        if any(record["reference_pressure_pa"] != case["pressure_drop_pa"]
               or record["pressure_expanded_uncertainty_pa"] != case["pressure_drop_expanded_uncertainty_pa"]
               for record, case in zip(records, (top, bottom), strict=True)):
            raise ValueError(f"Pressure evidence does not match the workbook at nominal condition {key}.")
        reference = top["pressure_drop_pa"] - bottom["pressure_drop_pa"]
        band = top["pressure_drop_expanded_uncertainty_pa"] + bottom["pressure_drop_expanded_uncertainty_pa"]
        top_pressure, bottom_pressure = (r["conditioned_nominal_measurements"]["heated_span_pa"] for r in records)
        prediction = top_pressure - bottom_pressure
        residual = prediction - reference
        pair = {
            "nominal_match": dict(zip(MATCH_FIELDS, key, strict=True)),
            "top_and_bottom_source_rows": [top["row"], bottom["row"]],
            "top_and_bottom_measured_reynolds": [top["reference_reynolds"], bottom["reference_reynolds"]],
            "top_and_bottom_measured_flow_kg_s": [top["mass_flow_kg_s"], bottom["mass_flow_kg_s"]],
            "measured_pressure_contrast_pa": reference,
            "nominal_predicted_pressure_contrast_pa": prediction,
            "sum_of_reported_pressure_half_widths_pa": band,
            "nominal_pressure_contrast_error_pa": residual,
        }
        if abs(residual) > band:
            pair["sensitivity"] = _contrast_sensitivity(top, bottom, baseline["cells"], prediction, reference, band)
        pairs.append(pair)
    return {
        "workbook_source": archive["source"],
        "baseline_evidence": BASELINE.relative_to(ROOT).as_posix(),
        "cells": baseline["cells"],
        "groups": {
            "all_pairs": _summary(pairs),
            "both_reynolds_at_least_30000": _summary([
                pair for pair in pairs if min(pair["top_and_bottom_measured_reynolds"]) >= 30_000
            ]),
        },
        "pairs": pairs,
    }


def _summary(pairs: list[dict]) -> dict:
    errors = [pair["nominal_pressure_contrast_error_pa"] for pair in pairs]
    return {
        "pairs": len(pairs),
        "bias_pa": mean(errors),
        "mae_pa": mean(map(abs, errors)),
        "inside_sum_of_reported_pressure_bands": sum("sensitivity" not in pair for pair in pairs),
    }


def _markdown(report: dict) -> str:
    lines = [
        "# KIT pressure contrast between heater orientations", "",
        ("The pairs share nominal Reynolds number, inlet temperature and heater flux. The steady model uses "
         "each run's reported flow and its own measured thermal endpoints. The contrast is the top-heated "
         "static pressure loss minus the bottom-heated loss. A pressure offset shared by the two runs "
         "cancels in the contrast. If both pressures lie in their reported bands, the sum of the pressure "
         "half-widths bounds the difference without an independence assumption."), "",
        "| Pairs | Count | Contrast bias | Contrast MAE | Inside summed pressure band |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for key, label in (("all_pairs", "All"), ("both_reynolds_at_least_30000", "Both measured Re ≥ 30,000")):
        stats = report["groups"][key]
        lines.append(
            f"| {label} | {stats['pairs']} | {stats['bias_pa']:+.1f} Pa | {stats['mae_pa']:.1f} Pa | "
            f"{stats['inside_sum_of_reported_pressure_bands']}/{stats['pairs']} |"
        )

    lines.extend(("", (
        "For each nominal miss, the table reports a sensitivity to a shared flow scale and a separate "
        "sensitivity to temperature. A third solve changes the two flows by equal and opposite fractions, "
        "bounded by the smaller of their published relative flow bands. The temperature endpoints stay at "
        "their nominal values for both flow checks."
    ), "", (
        "| Top / bottom workbook rows | Measured contrast | Nominal prediction | Summed pressure half-width "
        "| Shared flow sampled range | Temperature corner range | Opposite flow change, top run |"
    ), "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"))
    for pair in report["pairs"]:
        if "sensitivity" not in pair:
            continue
        top_row, bottom_row = pair["top_and_bottom_source_rows"]
        result = pair["sensitivity"]
        fl, fh = result["shared_flow_sampled_contrast_range_pa"]
        tl, th = result["fixed_flow_temperature_corner_contrast_range_pa"]
        fraction = result["opposite_flow_top_fraction"]
        witness = f"{fraction:+.2%}" if fraction is not None else "—"
        lines.append(
            f"| {top_row} / {bottom_row} | {pair['measured_pressure_contrast_pa']:+.1f} Pa | "
            f"{pair['nominal_predicted_pressure_contrast_pa']:+.1f} Pa | "
            f"{pair['sum_of_reported_pressure_half_widths_pa']:.1f} Pa | {fl:+.1f} to {fh:+.1f} Pa | "
            f"{tl:+.1f} to {th:+.1f} Pa | {witness} |"
        )
    lines.extend(("", (
        "Opposite flow departures describe admissible sensitivities. Repeated flow and raw pressure readings "
        "are needed to measure repeatability and attribute a contrast residual to heater orientation."
    ), "", "[KIT workbook](https://doi.org/10.35097/1421) · [Run-level results](evidence.json)"))
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    report = verify()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (args.output / "summary.md").write_text(_markdown(report), encoding="utf-8")
    print(f"Compared {len(report['pairs'])} matched top- and bottom-heated pressure contrasts.")


if __name__ == "__main__":
    main()
