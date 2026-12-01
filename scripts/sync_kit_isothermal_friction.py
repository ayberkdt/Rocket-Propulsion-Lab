"""Recover the water markers and vertical error bars in KIT thesis Fig. 3.10."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

THESIS_SHA256 = "a4861555fb6d60fac678437f61355ea91cbca9e409cf1699d7f99c5cb3960b91"
THESIS_URL = "https://publikationen.bibliothek.kit.edu/1000171445/153051136"
OUTPUT = Path(__file__).resolve().parents[1] / "tests/reference_data/thermal_experiment/kit_isothermal_friction.json"


def main() -> None:
    import fitz

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("thesis", type=Path)
    args = parser.parse_args()
    if sha256(args.thesis.read_bytes()).hexdigest() != THESIS_SHA256:
        raise ValueError("The KIT thesis PDF digest differs from the source of the figure calibration.")

    with fitz.open(args.thesis) as document:
        paths = document[77].get_drawings()
    indexed = {entry["seqno"]: entry for entry in paths}
    x_left, x_right = indexed[3]["rect"].x0, indexed[3]["rect"].x1
    y_zero, y_top = indexed[3]["rect"].y0, indexed[11]["rect"].y0
    water_blue = (0.0, 0.42602500319480896, 0.859375)
    cap_positions = defaultdict(list)
    markers = []
    for entry in paths:
        rect = entry["rect"]
        if not (x_left < rect.x0 < rect.x1 < x_right and y_top < rect.y0 <= rect.y1 < y_zero):
            continue
        center_x = (rect.x0 + rect.x1) / 2.0
        if entry["color"] == water_blue and rect.height < 0.01:
            cap_positions[round(center_x, 3)].append(rect.y0)
        if entry["fill"] == water_blue and entry["items"][0][0] == "re":
            markers.append((center_x, (rect.y0 + rect.y1) / 2.0))
    if len(markers) != 17 or len(cap_positions) != 17:
        raise ValueError("Unexpected number of water markers or error bars in the top panel.")

    observations = []
    for center_x, center_y in markers:
        x = min(cap_positions, key=lambda candidate: abs(candidate - center_x))
        y_min, y_max = sorted(cap_positions[x])
        y = (y_min + y_max) / 2.0
        if abs(center_x - x) > 0.3 or abs(center_y - y) > 0.3:
            raise ValueError("A water marker did not match the center of its error bars.")
        equation_factor = 0.06 * (x - x_left) / (x_right - x_left)
        observations.append({
            "reynolds": (0.3164 / equation_factor) ** 4,
            "experimental_darcy_factor": 0.06 * (y_zero - y) / (y_zero - y_top),
            "plotted_half_interval": 0.06 * (y_max - y_min) / (2.0 * (y_zero - y_top)),
            "figure_x_pt": x,
            "figure_y_pt": round(y, 6),
        })
    data = {
        "source": {"url": THESIS_URL, "sha256": THESIS_SHA256, "printed_page": 60, "pdf_page": 78,
                   "figure": "3.10, upper panel, blue water series", "bulk_temperature_k": 293.15,
                   "horizontal_axis": "Darcy factor from Eq. (2.22), inverted to infer Reynolds number",
                   "vertical_axis": "Experimental Darcy friction factor",
                   "one_figure_coordinate_step_pt": 0.24},
        "observations": sorted(observations, key=lambda point: point["reynolds"]),
    }
    OUTPUT.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Recovered {len(observations)} plotted isothermal water points.")


if __name__ == "__main__":
    main()
