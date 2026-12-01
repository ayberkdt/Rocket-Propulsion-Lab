"""Extract the two half-heated water series from the published KIT workbook."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from math import isfinite
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/reference_data/thermal_experiment"
SHEETS = {"top": ("water_inhom. heat flux top", 68), "bottom": ("water_inhom. heat flux bottom", 58)}


def main() -> None:
    from openpyxl import load_workbook

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    args = parser.parse_args()
    source = json.loads((FIXTURES / "kit_water.json").read_text(encoding="utf-8"))["source"]
    digest = sha256(args.workbook.read_bytes()).hexdigest()
    if digest != source["workbook_sha256"]:
        raise ValueError("Unexpected KIT workbook digest.")

    runs = []
    workbook = load_workbook(args.workbook, read_only=True, data_only=True)
    try:
        for layout, (name, expected) in SHEETS.items():
            sheet = workbook[name]
            header = next(sheet.iter_rows(min_row=3, max_row=3, max_col=57, values_only=True))
            if (header[2:10], header[12:15], header[39]) != (
                ("qW,design", "Mop", "Tb,in,op", "Tb,out,op", "Reop", "Prop", "Peop", "Dpop,ts"),
                ("qW,avg,pm9", "TW,avg,pm9", "Tb,pm9"), "U(Dpop,ts)",
            ):
                raise ValueError(f"Unexpected worksheet headers in {name}.")
            found = 0
            for i, row in enumerate(sheet.iter_rows(min_row=5, max_col=57, values_only=True), start=5):
                if row[0] is None:
                    continue
                columns = (*range(2, 7), 9, *range(12, 16), *range(17, 32), 33, 34, 35, 39, *range(43, 56))
                if not all(isinstance(row[j], (int, float)) and isfinite(row[j]) for j in columns):
                    raise ValueError(f"Non-numeric KIT observation in {name} row {i}.")
                runs.append({
                    "layout": layout, "sheet": name, "row": i, "design_reynolds": row[0],
                    "nominal_inlet_c": row[1], "nominal_flux_w_m2": 1000 * row[2],
                    "mass_flow_kg_s": row[3], "inlet_temperature_k": row[4], "outlet_temperature_k": row[5],
                    "reference_reynolds": row[6], "pressure_drop_pa": row[9], "calorimetric_flux_w_m2": 1000 * row[12],
                    "inner_wall_mean_k": row[13], "reconstructed_bulk_pm9_k": row[14],
                    "wall_theta": row[17:29], "mass_flow_expanded_uncertainty_kg_s": row[33],
                    "inlet_temperature_expanded_uncertainty_k": row[34],
                    "outlet_temperature_expanded_uncertainty_k": row[35], "pressure_drop_expanded_uncertainty_pa": row[39],
                    "wall_theta_expanded_uncertainty": row[43:55],
                    "reference_mean_film_w_m2_k": row[15], "heated_crown_flux_w_m2": 1000 * row[29],
                    "heated_crown_film_w_m2_k": row[31], "heated_crown_film_expanded_uncertainty_w_m2_k": row[55],
                })
                found += 1
            if found != expected:
                raise ValueError(f"Expected {expected} cases in {name}, found {found}.")
    finally:
        workbook.close()

    data = {"source": {key: value for key, value in source.items() if key != "sheet"}, "runs": runs}
    (FIXTURES / "kit_sector_water.json").write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                                                    encoding="utf-8")
    print(f"Extracted {len(runs)} half-heated runs from the original workbook.")


if __name__ == "__main__":
    main()
