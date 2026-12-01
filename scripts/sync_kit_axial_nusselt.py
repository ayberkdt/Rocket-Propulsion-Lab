"""Recover nickel water measurements from the top panel of KIT thesis Fig. 4.4."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path

from scripts.sync_kit_isothermal_friction import THESIS_SHA256, THESIS_URL

OUTPUT = Path(__file__).resolve().parents[1] / "tests/reference_data/thermal_experiment/kit_axial_nusselt.json"
PLANE_LABELS = ("PM1", "PM2", "PM3", "PM4", "PM5", "PM7", "PM9", "PM10")
SERIES = ((10_000, 2, 34), (20_000, 50, 82), (30_000, 90, 122))


def extract(thesis: Path) -> dict:
    import fitz

    if sha256(thesis.read_bytes()).hexdigest() != THESIS_SHA256:
        raise ValueError("The KIT thesis PDF digest differs from the source of the figure calibration.")
    with fitz.open(thesis) as document:
        paths = document[88].get_drawings()
    # Fig. 4.4 top panel. The eight markers in each nickel series follow its 32 error-bar paths.
    x_axis = paths[615]["rect"]
    y_at_1 = paths[630]["rect"].y0
    y_scale = (x_axis.y0 - y_at_1) / 0.2
    observations = []
    for reynolds, first_bar, first_marker in SERIES:
        for index, plane in enumerate(PLANE_LABELS):
            upper, lower = (paths[first_bar + 4 * index + offset]["rect"] for offset in (1, 3))
            marker = paths[first_marker + (2 if reynolds == 10_000 else 1) * index]
            marker_rect = marker["rect"]
            x = (upper.x0 + upper.x1) / 2.0
            y = (upper.y0 + lower.y0) / 2.0
            center_y = (marker_rect.y0 + marker_rect.y1) / 2.0
            if reynolds == 10_000:
                # The data anchor of the triangle sits one-third of the way up from its base.
                center_y = marker_rect.y1 - marker_rect.height / 3.0
            if (marker["fill"] != (0.5, 0.5, 0.5) or not marker_rect.x0 < x < marker_rect.x1
                    or abs(center_y - y) > 0.3 or upper.y0 >= lower.y0):
                raise ValueError(f"Unexpected nickel marker or error bar at Re {reynolds}, {plane}.")
            observations.append({
                "nominal_reynolds": reynolds, "plane": plane, "x_over_d": 90.0 * (x - x_axis.x0) / x_axis.width,
                "nusselt_ratio": 1.0 + (y_at_1 - y) / y_scale,
                "plotted_half_interval": (lower.y0 - upper.y0) / (2.0 * y_scale),
            })
    return {
        "source": {"url": f"{THESIS_URL}#page=89", "pdf_sha256": THESIS_SHA256,
                   "printed_page": 71, "pdf_page": 89, "figure": "4.4, upper panel, nickel water",
                   "nominal_flux_w_m2": 46_000.0, "one_coordinate_step_pt": 0.24,
                   "omitted_planes_in_source": ["PM6", "PM8"]},
        "observations": observations,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("thesis", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    args.output.write_text(json.dumps(extract(args.thesis), indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
