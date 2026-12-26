"""Table of the report, written from the stored result by ``scripts/evidence.py``."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from validation.tables import table


def agreement() -> str:
    """What the kernel found beside the numbers of the library."""
    rows = []
    for item in json.loads(Path(__file__).with_name("comparison.json").read_text("utf-8"))["cases"]:
        kernel, ours = item["kernel"], item["library"]
        rows.append((item["name"], "yes" if kernel["valid"] else "no", kernel["faces"], f"{1e6 * ours['volume_m3']:.6g}",
                     f"{abs(kernel['volume_m3'] / ours['volume_m3'] - 1.0):.0e}"))
    return table(("Body", "Valid", "Faces", "Volume, cm³", "Relative difference of the volumes"), rows)


SECTIONS: dict[str, Callable[[], str]] = {"step-export": agreement}
