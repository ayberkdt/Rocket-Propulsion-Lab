"""Tables of the report and the numbers of other pages, written from the stored result by ``scripts/evidence.py``."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

from validation.tables import table


def _stored() -> dict[str, Any]:
    found: dict[str, Any] = json.loads(Path(__file__).with_name("comparison.json").read_text("utf-8"))
    return found


def _upwards(value: float) -> str:
    """One digit, rounded up."""
    power = math.floor(math.log10(value))
    return f"{math.ceil(value / 10.0**power):.0f}e{power}"


def agreement() -> str:
    """What the kernel found beside the numbers of the library."""
    rows = []
    for item in _stored()["cases"]:
        kernel, ours = item["kernel"], item["library"]
        rows.append((item["name"], "yes" if kernel["valid"] else "no", kernel["faces"], f"{1e6 * ours['volume_m3']:.6g}",
                     f"{abs(kernel['volume_m3'] / ours['volume_m3'] - 1.0):.0e}"))
    return table(("Body", "Valid", "Faces", "Volume, cm³", "Relative difference of the volumes"), rows)


def largest() -> str:
    """Largest relative difference of the volumes of the bodies in the table."""
    return _upwards(max(abs(item["kernel"]["volume_m3"] / item["library"]["volume_m3"] - 1.0) for item in _stored()["cases"]))


def random_walls() -> str:
    walls = _stored()["random_walls"]
    ends, apart = walls["ends"], walls["volume_difference"]
    refused = walls["count"] - ends["one valid solid"]
    return (f"Of {walls['count']} random walls the library writes {ends['one valid solid']}, and the kernel calls every one a valid solid. The volumes differ by "
            f"{_upwards(apart['median'])} in the median and by {_upwards(apart['largest'])} at most. The other {refused} are refused: in {ends['wall_folds']} the outside "
            f"would fold, and in {ends['wall_not_smooth']} no smooth wall passes through the stations.")


SECTIONS: dict[str, Callable[[], str]] = {"step-export": agreement, "step-export-largest": largest, "step-export-random": random_walls}
