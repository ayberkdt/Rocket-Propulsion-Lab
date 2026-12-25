"""Median time of the main calculations on this machine. For information; nothing is judged by it."""

from __future__ import annotations

import json
import os
import platform
import statistics
import time
from pathlib import Path
from typing import Any

import rocket_propulsion

from .work import CASES, clear_caches

STORED = Path(__file__).with_name("timing.json")


def measure(repeats: int = 5) -> dict[str, dict[str, Any]]:
    """Median and range over several runs, each with empty caches."""
    answer = {}
    for name, run in CASES.items():
        run()
        found = []
        for _ in range(repeats):
            clear_caches()
            start = time.perf_counter()
            run()
            found.append(time.perf_counter() - start)
        answer[name] = {"median_s": round(statistics.median(found), 4), "fastest_s": round(min(found), 4),
                        "slowest_s": round(max(found), 4)}
    return answer


def write(repeats: int = 5) -> None:
    """Store the times with the machine they belong to."""
    text = {"schema": 1, "library": rocket_propulsion.__version__, "python": platform.python_version(),
            "system": platform.system(), "machine": platform.machine(), "processors": os.cpu_count(),
            "statement": "Each run starts with empty caches. A virtual machine that shares its processor: times vary by "
                         "tens of per cent.", "cases": measure(repeats)}
    STORED.write_text(json.dumps(text, indent=1) + "\n", encoding="utf-8", newline="\n")
