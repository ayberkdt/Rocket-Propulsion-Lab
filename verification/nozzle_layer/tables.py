"""Table of the report, written from the stored comparison by ``scripts/evidence.py``."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

STORED = Path(__file__).resolve().parent / "comparison.json"


def agreement() -> str:
    """Differences of heat flux, shear and momentum thickness in every nozzle."""
    lines = ["| Nozzle | Heat flux | Shear | Momentum thickness |", "|---|---|---|---|"]
    for case in json.loads(STORED.read_text("utf-8"))["cases"]:
        cells = [f"{100 * case[name]['median_difference']:.2f} / {100 * case[name]['largest_difference']:.1f}"
                 for name in ("wall_heat", "shear", "momentum")]
        lines.append(f"| {case['name']} | {' | '.join(cells)} |")
    return "\n".join(lines)


SECTIONS: dict[str, Callable[[], str]] = {"nozzle-layer-agreement": agreement}
