"""Check the KIT steady water model against measured axial Nusselt profiles."""

from __future__ import annotations

import argparse
import json
from math import log10, pi
from pathlib import Path
from statistics import mean

from rocket_propulsion.heat_transfer.convection import gnielinski_nusselt
from rocket_propulsion.heat_transfer.wall_tube import TubeHeatFlux, TubeWallStation, solve_wall_tube
from scripts.kit_water_pressure_vv import FIXTURES, ROOT, _condition_on_outlet

OUTPUT = ROOT / "verification/kit_water_axial_nusselt"


def _thesis_normalized_nusselt(station: TubeWallStation) -> float:
    # Thesis Eqs. (2.9), (2.11), (2.12) with an infinite thermal development length.
    friction = (1.8 * log10(station.reynolds) - 1.5) ** -2
    fully_developed = gnielinski_nusselt(station.reynolds, station.prandtl, darcy_friction_factor=friction).value
    property_ratio = (station.prandtl / station.wall_properties.prandtl_number) ** 0.11
    return station.nusselt / (fully_developed * property_ratio)


def verify(cells: int = 24) -> dict:
    reference = json.loads((FIXTURES / "kit_axial_nusselt.json").read_text(encoding="utf-8"))
    workbook = json.loads((FIXTURES / "kit_water.json").read_text(encoding="utf-8"))
    candidates = [
        row for row in workbook["runs"] if row["nominal_inlet_c"] == 17
        and row["nominal_flux_w_m2"] == reference["source"]["nominal_flux_w_m2"]
    ]
    reynolds_groups = sorted({row["nominal_reynolds"] for row in reference["observations"]})
    results = []
    for reynolds in reynolds_groups:
        case = min(candidates, key=lambda row: abs(row["reference_reynolds"] - reynolds))
        flow = case["mass_flow_kg_s"]
        rig = _condition_on_outlet(case["inlet_temperature_k"], flow, case["outlet_temperature_k"], "all", cells)
        diameter = rig.geometry.inner_diameter_m
        length = rig.geometry.effective_heated_length_m
        planes = [row for row in reference["observations"] if row["nominal_reynolds"] == reynolds]
        stations = {plane.geometry.nickname: plane.fluid for plane in rig.planes}
        heated_inlet = rig.heated_section.inlet
        fully_developed = solve_wall_tube(
            fluid="water", inlet_temperature_k=heated_inlet.temperature_k, inlet_pressure_pa=heated_inlet.pressure_pa,
            mass_flow_kg_s=flow, inner_diameter_m=diameter, length_m=length,
            boundary=TubeHeatFlux(rig.heat_to_water_w / (pi * diameter * length)), cells=cells,
            sample_positions_m=tuple(stations[row["plane"]].x_m for row in planes),
        )
        for observation, developed in zip(planes, fully_developed.observations, strict=True):
            station = stations[observation["plane"]]
            x_over_d = station.x_m / diameter
            if abs(x_over_d - observation["x_over_d"]) > 0.15:
                raise ValueError(f"Drawn and plotted axial locations disagree at {observation['plane']}.")
            results.append({
                **observation, "workbook_row": case["row"], "workbook_reynolds": case["reference_reynolds"],
                "predictions": {
                    "fully_developed": _thesis_normalized_nusselt(developed),
                    "kit_steady": _thesis_normalized_nusselt(station),
                    "thesis_entry_shape": 1.0 + x_over_d ** (-2.0 / 3.0) / 3.0,
                },
            })
    return {
        "source": reference["source"], "cells": cells, "results": results,
        "scores": {
            "all": _scores(results),
            "x_over_d_below_10": _scores([row for row in results if row["x_over_d"] < 10.0]),
            "x_over_d_at_least_10": _scores([row for row in results if row["x_over_d"] >= 10.0]),
        },
    }


def _scores(rows: list[dict]) -> dict:
    return {
        model: {
            "mae": mean(abs(row["predictions"][model] - row["nusselt_ratio"]) for row in rows),
            "bias": mean(row["predictions"][model] - row["nusselt_ratio"] for row in rows),
            "inside_plotted_interval": sum(
                abs(row["predictions"][model] - row["nusselt_ratio"]) <= row["plotted_half_interval"]
                for row in rows
            ),
        }
        for model in rows[0]["predictions"]
    }


def _markdown(report: dict) -> str:
    rows = [
        "# KIT water axial Nusselt verification", "",
        ("The nickel water curves in the upper panel of Fig. 4.4 supply 24 measured points at eight axial planes "
        "and three nominal Reynolds numbers, with full circumferential heating at 46 kW/m². The authors excluded "
        "PM6 and PM8 after observing physically implausible temperatures attributed to thermocouple soldering. "
        "The common 17 °C series aligns with the 20,000 series across both figure panels."),
        "",
        ("Each curve uses the nearest archived Reynolds number at 17 °C and 46 kW/m² as an input proxy. The source "
        "figure gives nominal conditions and provides no workbook row identifiers. Measured outlet temperatures "
        "condition the net heat input. The Nusselt denominator uses the thesis's fully developed relation with "
        "local bulk and wall fluid properties from each model. The fully developed comparator uses the same "
        "axial water solver with entry development disabled and the same net heat input."),
        "",
        "| Group | Fully developed MAE | Current KIT MAE | Current KIT bias | Current KIT inside plotted intervals |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for label, scores in report["scores"].items():
        kit, developed = scores["kit_steady"], scores["fully_developed"]
        rows.append(f"| {label} | {developed['mae']:.4f} | {kit['mae']:.4f} | {kit['bias']:+.4f} | "
                    f"{kit['inside_plotted_interval']} |")
    rows.extend((
        "",
        ("These errors are in normalized Nusselt units. The comparisons test axial shape at the published planes. "
        "Raw junction values, continuous axial gradients, and transient profiles are unavailable from this figure. "
        "The two first valid planes are the only observations inside ten bore diameters. The measurements share "
        "the KIT rig and may overlap existing workbook runs at PM9."),
        "",
        f"Source: [KIT thesis, Fig. 4.4]({report['source']['url']}).",
    ))
    return "\n".join(rows) + "\n"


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
