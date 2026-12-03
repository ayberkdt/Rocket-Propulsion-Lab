"""Digitize the vector Darcy measurements and their bands in Coetzee Figs. 5–6."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from statistics import linear_regression

THESIS_URL = "https://hdl.handle.net/2263/50858"
THESIS_SHA256 = "80baa9726d9bf709c078849391a5ba7708e16f50325fd8dadc5ce765dda1fd12"
OUTPUT = Path(__file__).resolve().parents[1] / "tests/reference_data/thermal_experiment/coetzee_water_pressure.json"
PDF_PAGE = 46
BLUE = (0.0, 0.0, 1.0)
REYNOLDS_LABELS = (10_000, 20_000, 30_000, 50_000, 100_000, 150_000, 200_000)


def _read_panel(
    paths: list[dict], *, x_tick_start: int, y_tick_start: int, last_y_label: float,
    trace_index: int, point_count: int,
) -> list[dict]:
    """Read opposing tick pairs and blue stem/cap triplets from the original PDF."""
    y_labels = (0.015, 0.017, 0.020, 0.025, 0.030, last_y_label)
    x_positions = [paths[x_tick_start + 2 * i]["items"][0][1].x for i in range(len(REYNOLDS_LABELS))]
    y_positions = [paths[y_tick_start + 2 * i]["items"][0][1].y for i in range(len(y_labels))]
    re_scale, re_offset = linear_regression(x_positions, REYNOLDS_LABELS)
    f_scale, f_offset = linear_regression(y_positions, y_labels)
    if (
        max(abs((value - re_offset) / re_scale - x) for x, value in zip(x_positions, REYNOLDS_LABELS, strict=True)) > 0.06
        or max(abs((value - f_offset) / f_scale - y) for y, value in zip(y_positions, y_labels, strict=True)) > 0.06
    ):
        raise ValueError("Published axis ticks do not match the linear calibration.")

    trace = paths[trace_index]
    segments = trace["items"]
    if trace["color"] != BLUE or len(segments) != point_count - 1 or any(item[0] != "l" for item in segments):
        raise ValueError("Unexpected pressure data trace in the source figure.")
    points = [segments[0][1], *(item[2] for item in segments)]
    observations = []
    for index, point in enumerate(points):
        first_path = trace_index - 3 * (point_count - index)
        stem, cap_high, cap_low = paths[first_path:first_path + 3]
        (_, upper, lower), = stem["items"]
        (_, high_left, high_right), = cap_high["items"]
        (_, low_left, low_right), = cap_low["items"]
        if (
            any(path["color"] != BLUE for path in (stem, cap_high, cap_low))
            or max(abs(upper.x - point.x), abs(lower.x - point.x)) > 0.01
            or upper.y >= point.y or lower.y <= point.y
            or abs((upper.y + lower.y) / 2 - point.y) > 0.06
            or not high_left.x < point.x < high_right.x
            or not low_left.x < point.x < low_right.x
            or max(abs(high_left.y - upper.y), abs(high_right.y - upper.y),
                   abs(low_left.y - lower.y), abs(low_right.y - lower.y)) > 0.01
        ):
            raise ValueError("A pressure marker did not match its published error-bar stem and caps.")
        observations.append({
            "reynolds": round(re_scale * point.x + re_offset),
            "experimental_darcy_factor": round(f_scale * point.y + f_offset, 7),
            "plotted_lower": round(f_scale * lower.y + f_offset, 7),
            "plotted_upper": round(f_scale * upper.y + f_offset, 7),
        })
    return observations


def main() -> None:
    import fitz

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("thesis", type=Path)
    args = parser.parse_args()
    if sha256(args.thesis.read_bytes()).hexdigest() != THESIS_SHA256:
        raise ValueError("The Coetzee thesis PDF digest differs from the source of the figure calibration.")
    with fitz.open(args.thesis) as document:
        paths = document[PDF_PAGE - 1].get_drawings()

    data = {
        "source": {
            "url": THESIS_URL, "sha256": THESIS_SHA256, "printed_page": 36, "pdf_page": PDF_PAGE,
            "pressure_tap_span_m": 4.1, "cooled_span_m": 3.75, "outer_surface_boundary": "cooled_by_annulus",
            "reported_absolute_roughness_m": 9.87e-8,
        },
        "panels": [
            {"figure": 5, "inner_diameter_m": 0.00829, "observations": _read_panel(
                paths, x_tick_start=9, y_tick_start=23, last_y_label=0.034, trace_index=139, point_count=20,
            )},
            {"figure": 6, "inner_diameter_m": 0.01422, "observations": _read_panel(
                paths, x_tick_start=150, y_tick_start=164, last_y_label=0.035, trace_index=290, point_count=22,
            )},
        ],
    }
    OUTPUT.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Recovered {sum(len(panel['observations']) for panel in data['panels'])} plotted Darcy intervals.")


if __name__ == "__main__":
    main()
