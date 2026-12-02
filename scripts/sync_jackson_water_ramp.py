"""Digitize the experimental wall temperature in Jackson et al. (1994), Fig. 1."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

SOURCE = "https://www.witpress.com/Secure/elibrary/papers/HT94/HT94043FU.pdf"
SHA256 = "24baed15e086080814bab8bcc2c6a62ddcb55a23da77f798afba07fd2b038db0"
OUTPUT = Path(__file__).resolve().parents[1] / "tests/reference_data/thermal_experiment/jackson_water_ramp.json"


def extract(pdf: Path) -> dict:
    import fitz
    import numpy as np

    if hashlib.sha256(pdf.read_bytes()).hexdigest() != SHA256:
        raise ValueError("The scan does not match the source used for Figure 1.")
    scale = 8
    with fitz.open(pdf) as document:
        raster = document[3].get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY)
    pixels = np.frombuffer(raster.samples, dtype=np.uint8).reshape(raster.height, raster.width)
    x0, x14 = 59.875, 185.75
    y40, y20 = 52.25, 140.5
    x, y = ((np.arange(count) + 0.5) / scale for count in (raster.width, raster.height))
    seconds = (x - x0) * 14.0 / (x14 - x0)
    temperature = 40.0 - (y - y40) * 20.0 / (y20 - y40)
    usable = (seconds > 0.06) & (seconds < 13.94)
    for guide in (2, 4, 5, 6, 8, 10, 12):
        usable &= abs(seconds - guide) > 0.08
    points = []
    previous = 33.1  # The article also gives the initial temperature in the text.
    for index in range(29):
        time = index / 2
        rows = (temperature > previous - 2.0) & (temperature < previous + 0.45)
        columns = usable & (abs(seconds - time) < 0.16)
        darkness = (pixels[np.ix_(rows, columns)] < 120).sum(axis=1)
        candidates = temperature[rows]
        if darkness.max() < 3:
            raise ValueError(f"No curve pixels found at {time:g} s.")
        peak = candidates[darkness.argmax()]
        local = abs(candidates - peak) <= 0.16
        value = float(np.average(candidates[local], weights=darkness[local]))
        if abs(value - previous) > 1.8:
            raise ValueError(f"Unexpected curve jump at {time:g} s.")
        points.append([time, round(value, 2)])
        previous = value
    return {
        "source": {"url": SOURCE, "sha256": SHA256, "pdf_page": 4, "figure": 1,
                   "description": "Measured outer-wall temperature during a five-second flow ramp",
                   "digitization_temperature_scale_c": 0.1,
                   "digitization_time_scale_s": 0.16},
        "observations_s_c": points,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    args.output.write_text(json.dumps(extract(args.pdf), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
