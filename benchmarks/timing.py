"""Median time of the main calculations on this machine. For information; nothing is judged by it.

The time of one calculation on a shared machine drifts by tens of per cent within minutes. Two versions are therefore compared with their runs in turn::

    PYTHONPATH=src python -m benchmarks time --against /path/to/other/src --write
"""

from __future__ import annotations

import json
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import rocket_propulsion

from .work import CASES, clear_caches

STORED = Path(__file__).with_name("timing.json")


def once(name: str) -> float:
    """Time of one run from empty caches."""
    clear_caches()
    start = time.perf_counter()
    CASES[name]()
    return time.perf_counter() - start


def _summary(found: list[float]) -> dict[str, float]:
    return {"median_s": round(statistics.median(found), 4), "fastest_s": round(min(found), 4), "slowest_s": round(max(found), 4)}


def measure(repeats: int = 5) -> dict[str, dict[str, Any]]:
    """Median and range over several runs, each with empty caches."""
    answer = {}
    for name in CASES:
        once(name)
        answer[name] = _summary([once(name) for _ in range(repeats)])
    return answer


def serve() -> None:
    """Time the cases that are asked for on the standard input, one name on a line."""
    print(rocket_propulsion.__version__, flush=True)
    for line in sys.stdin:
        print(once(line.strip()), flush=True)


def against(other: str, repeats: int = 5) -> tuple[str, dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Version of another source, and the times of this one and of that one, whose runs take turns."""
    root = str(Path(__file__).parents[1])
    command = [sys.executable, "-c", "from benchmarks.timing import serve; serve()"]
    servers = [subprocess.Popen(command, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                env={**os.environ, "PYTHONPATH": os.pathsep.join((source, root))})
               for source in (str(Path(rocket_propulsion.__file__).parents[1]), other)]

    def ask(server: subprocess.Popen[str], name: str) -> float:
        assert server.stdin is not None and server.stdout is not None
        server.stdin.write(name + "\n")
        server.stdin.flush()
        return float(server.stdout.readline())

    version = [server.stdout.readline().strip() for server in servers if server.stdout is not None][1]
    here: dict[str, dict[str, Any]] = {}
    there: dict[str, dict[str, Any]] = {}
    for name in CASES:
        runs = [[ask(server, name) for server in servers] for _ in range(repeats + 1)][1:]
        here[name], there[name] = (_summary([pair[k] for pair in runs]) for k in range(2))
    for server in servers:
        server.terminate()
        server.wait()
    return version, here, there


def write(repeats: int = 5, other: str | None = None) -> None:
    """Store the times with the machine they belong to, and those of another source beside them."""
    cases, more = {}, {}
    if other is None:
        cases = measure(repeats)
    else:
        version, cases, there = against(other, repeats)
        more = {"other": {"library": version, "cases": there}}
    text = {"schema": 2, "library": rocket_propulsion.__version__, "python": platform.python_version(),
            "system": platform.system(), "machine": platform.machine(), "processors": os.cpu_count(),
            "statement": "Each run starts with empty caches. A virtual machine that shares its processor: times vary by "
                         "tens of per cent. The runs of two versions take turns.", "cases": cases, **more}
    STORED.write_text(json.dumps(text, indent=1) + "\n", encoding="utf-8", newline="\n")
