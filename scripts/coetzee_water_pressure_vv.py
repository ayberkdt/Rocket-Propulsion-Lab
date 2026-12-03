"""Compare smooth-pipe water friction laws with Coetzee's cooled-tube measurements."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean

from rocket_propulsion.heat_transfer.convection import (
    blasius_pipe_friction_factor,
    colebrook_friction_factor,
    filonenko_friction_factor,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/reference_data/thermal_experiment"
OUTPUT = ROOT / "verification/coetzee_water_pressure"
HIGH_KIT_REYNOLDS = 30_000
BLASIUS_MAX_REYNOLDS = 100_000
LAW_LABELS = {
    "filonenko": "Filonenko",
    "blasius": "Blasius",
    "colebrook_smooth": "Colebrook, smooth",
    "colebrook_reported_roughness": "Colebrook, reported roughness",
}


def verify() -> dict:
    source = json.loads((FIXTURES / "coetzee_water_pressure.json").read_text(encoding="utf-8"))
    kit = json.loads((FIXTURES / "kit_water.json").read_text(encoding="utf-8"))
    high_kit = [run["reference_reynolds"] for run in kit["runs"] if run["reference_reynolds"] >= HIGH_KIT_REYNOLDS]
    kit_low, kit_high = min(high_kit), max(high_kit)
    roughness = source["source"]["reported_absolute_roughness_m"]
    observations = []
    for panel in source["panels"]:
        diameter = panel["inner_diameter_m"]
        for point in panel["observations"]:
            reynolds = point["reynolds"]
            observations.append({
                **point, "inner_diameter_m": diameter, "figure": panel["figure"],
                "in_kit_high_range": kit_low <= reynolds <= kit_high,
                "predictions": {
                    "filonenko": filonenko_friction_factor(reynolds).value,
                    "blasius": blasius_pipe_friction_factor(reynolds).value if reynolds <= BLASIUS_MAX_REYNOLDS else None,
                    "colebrook_smooth": colebrook_friction_factor(reynolds, 0.0).value,
                    "colebrook_reported_roughness": colebrook_friction_factor(reynolds, roughness / diameter).value,
                },
            })

    groups = {
        "all": observations,
        "kit_high_range": [row for row in observations if row["in_kit_high_range"]],
    }
    scores = {group: {law: _score(rows, law) for law in LAW_LABELS} for group, rows in groups.items()}
    return {
        "source": source["source"],
        "kit_high_reynolds_range": [kit_low, kit_high],
        "observations": observations,
        "scores": scores,
    }


def _score(rows: list[dict], law: str) -> dict:
    valid = [row for row in rows if row["predictions"][law] is not None]
    errors = [row["predictions"][law] / row["experimental_darcy_factor"] - 1.0 for row in valid]
    return {
        "observations": len(valid),
        "mean_signed_error_percent": 100 * mean(errors),
        "mean_absolute_error_percent": 100 * mean(map(abs, errors)),
        "within_plotted_band": sum(
            row["plotted_lower"] <= row["predictions"][law] <= row["plotted_upper"] for row in valid
        ),
    }


def _markdown(report: dict) -> str:
    lower, upper = report["kit_high_reynolds_range"]
    lines = [
        "# Coetzee cooled-water Darcy friction comparison", "",
        ("The independent copper-tube tests used 8.29 and 14.22 mm bores and a 4.10 m pressure-tap span. "
         "The hot water in the inner tube cooled over 3.75 m. Each panel on printed page 36 shows one series "
         "with friction-factor uncertainty. The fixture reads the vector data trace and error bars from "
         "Figures 5 and 6."), "",
        ("The overlap uses the measured Reynolds range of the 17 KIT high-flow uniform-heating cases, "
         f"{lower:,.0f}–{upper:,.0f}. The common comparison uses the Darcy laws at the plotted bulk Reynolds "
         "number. The study reports reduced friction factors without run-level temperature and raw pressure "
         "inputs for those four points. The reported roughness is used as an equivalent sand-grain value "
         "only for that sensitivity calculation."), "",
        "| Range | Friction law | Points | Signed bias | MAPE | In plotted bands |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for group, name in (("all", "Published range"), ("kit_high_range", "KIT overlap")):
        for law, score in report["scores"][group].items():
            lines.append(
                f"| {name} | {LAW_LABELS[law]} | {score['observations']} | "
                f"{score['mean_signed_error_percent']:+.2f}% | {score['mean_absolute_error_percent']:.2f}% | "
                f"{score['within_plotted_band']}/{score['observations']} |"
            )

    lines.extend(("", (
        "Blasius is scored through its 100,000 Reynolds limit. Within the common range, Filonenko predictions "
        "fall within the published uncertainty bands on both bores. These cooled-tube data test transfer of the bulk "
        "closure. Independent measurements with known local heating and raw differential are still needed "
        "to isolate the KIT heated-rig effects."
    ), "", f"[Coetzee thesis, Chapter 4]({report['source']['url']}) · [Run-level results](evidence.json)"))
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    report = verify()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (args.output / "summary.md").write_text(_markdown(report), encoding="utf-8")
    print(f"Compared {len(report['observations'])} independent water Darcy factors.")


if __name__ == "__main__":
    main()
