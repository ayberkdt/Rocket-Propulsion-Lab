"""Digitize the published pressure transducer curves in Jentzsch et al. Figs. 7 and 8."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "tests/reference_data/thermal_experiment/jentzsch_pressure.json"
PAPER_DOI = "https://doi.org/10.1007/s00348-024-03854-5"
ARCHIVE_PDF = "https://api-depositonce.tu-berlin.de/server/api/core/bitstreams/45b0f24d-f1c8-448e-95b9-474e5e9002cd/content"
PAPER_SHA256 = "d3f8eedbaff5899e6c388fdcaaf9f5ee5aaa3a28395349b90b7468f840173cbf"


def digitize(pdf: Path) -> dict:
    import fitz
    import numpy as np

    if hashlib.sha256(pdf.read_bytes()).hexdigest() != PAPER_SHA256:
        raise ValueError("The PDF does not match the archived Jentzsch et al. publication.")
    with fitz.open(pdf) as doc:
        paths = doc[9].get_drawings()

    def vertices(index: int) -> Any:
        items = paths[index]["items"]
        if any(item[0] != "l" for item in items):
            raise ValueError(f"PDF path {index} is not a line trace.")
        points = np.array([tuple(items[0][1]), *(tuple(segment[2]) for segment in items)])
        if np.any(np.diff(points[:, 0]) < 0.0):
            raise ValueError(f"PDF path {index} does not advance left to right.")
        return points

    # Path indices identify the tick strokes and colored traces of the
    # checksummed vector page. Axis units come from the printed labels.
    time_ticks = paths[6]["items"]
    time_zero = time_ticks[0][1].x
    points_per_second = (time_ticks[6][1].x - time_zero) / 0.30
    pressure_zero = time_ticks[7][1].y
    points_per_pressure = 2 * (pressure_zero - time_ticks[8][1].y)
    frequency_ticks = paths[75]["items"]
    frequency_at_one = frequency_ticks[23][1].x
    points_per_decade = frequency_ticks[24][1].x - frequency_at_one
    amplitude_zero = frequency_ticks[30][1].y
    points_per_amplitude = amplitude_zero - frequency_ticks[31][1].y
    points_per_ninety_degrees = frequency_ticks[29][1].y - amplitude_zero

    times = np.linspace(0.0, 0.25, 501)
    frequencies = np.geomspace(1.0, 120.0, 121)
    time_x = time_zero + times * points_per_second
    frequency_x = frequency_at_one + np.log10(frequencies) * points_per_decade

    def trace(index: int, x: Any, zero: float, scale: float) -> list[float]:
        points = vertices(index)
        values = np.interp(x, points[:, 0], (zero - points[:, 1]) / scale)
        return values.round(9).tolist()

    configurations = []
    for length_mm, time_path, amplitude_path, phase_path in ((150, 38, 97, 103), (300, 39, 98, 104)):
        configurations.append({
            "tube_length_mm": length_mm,
            "indicated_normalized_pressure": trace(time_path, time_x, pressure_zero, points_per_pressure),
            "amplitude_ratio": trace(amplitude_path, frequency_x, amplitude_zero, points_per_amplitude),
            "phase_deg": trace(phase_path, frequency_x, amplitude_zero, points_per_ninety_degrees / 90),
        })
    return {
        "source": {"authors": "M. Jentzsch, W. Lechner, R. Woszidlo, C. N. Nayeri and C. O. Paschereit",
                   "paper": PAPER_DOI, "archive_pdf": ARCHIVE_PDF, "pdf_sha256": PAPER_SHA256,
                   "printed_page": 10, "figures": [7, 8], "license": "CC BY 4.0",
                   "numerical_method": "Piecewise linear sampling of the published vector paths in PDF coordinates"},
        "time_s": times.round(9).tolist(), "frequency_hz": frequencies.round(9).tolist(),
        "reference_normalized_pressure": trace(35, time_x, pressure_zero, points_per_pressure),
        "inner_diameter_mm": 1, "wall_thickness_mm": 1, "material": "silicone", "configurations": configurations,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    fixture = digitize(args.pdf)
    args.output.write_text(json.dumps(fixture, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Digitized {len(fixture['configurations'])} published pressure configurations from page {fixture['source']['printed_page']}.")


if __name__ == "__main__":
    main()
