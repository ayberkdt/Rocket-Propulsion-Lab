"""What the counts of ``work.py`` do not show: start, memory, the way over HTTP, many calculations at once, caches,
time against error, and changes that were measured before they were decided. For information on one machine; nothing is judged by it.
"""

from __future__ import annotations

import gc
import importlib
import json
import os
import platform
import statistics
import subprocess
import sys
import threading
import time
import urllib.request
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any
from unittest.mock import patch

import rocket_propulsion
from rocket_propulsion.api.routes import ROUTES, dispatch_calculation
from rocket_propulsion.propulsion.burns import blowdown
from rocket_propulsion.propulsion.burns.models import EngineOperatingPoint, PropellantFlow
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

from .work import clear_caches, kinetic_impulse

STORED = Path(__file__).with_name("overview.json")
ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "tests" / "reference_data" / "route_examples.json"
#: Caches with fewer looks than this are left out of the stored list.
SEEN = 100


def median(run: Callable[[], object], repeats: int = 5) -> float:
    """Median time of a call, each with empty caches."""
    found = []
    for _ in range(repeats):
        clear_caches()
        start = time.perf_counter()
        run()
        found.append(time.perf_counter() - start)
    return statistics.median(found)


# Start and memory, each in a new process.

_START = {
    "import of the package": "import rocket_propulsion",
    "import of all calculators": "import rocket_propulsion.api.routes",
    "first simple answer": "from rocket_propulsion.api.answers import answer; answer('/api/v1/isentropic', {'value': 2.0})",
    "first rocket performance": "from rocket_propulsion.api.answers import answer; answer('/api/v1/rocket-performance', {})",
    "all calculators, each with its example": "import json; from rocket_propulsion.api.routes import ROUTES, dispatch_calculation; "
        f"examples = json.load(open({str(EXAMPLES)!r}, encoding='utf-8')); [dispatch_calculation(name, examples[name]) for name in ROUTES]",
}
#: Largest memory of the process in kilobytes. ``resource`` would also count the process that started it.
_MEMORY = """
try:
    with open("/proc/self/status", encoding="ascii") as state:
        print(next(line.split()[1] for line in state if line.startswith("VmHWM")))
except OSError:
    print(0)
"""


def start() -> dict[str, dict[str, float]]:
    """Time and largest memory of a new process that does one thing and ends."""
    found = {}
    for name, program in {"empty process": "pass", **_START}.items():
        times, memory = [], 0
        for _ in range(1 if name.startswith("all calculators") else 5):
            begin = time.perf_counter()
            done = subprocess.run([sys.executable, "-c", program + _MEMORY], capture_output=True, text=True, check=True,
                                  env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
            times.append(time.perf_counter() - begin)
            memory = max(memory, int(done.stdout.split()[-1]))
        found[name] = {"seconds": round(statistics.median(times), 3), "megabytes": round(memory / 1024, 1)}
    return found


# The way over HTTP.

def over_http(repeats: int = 200) -> dict[str, float]:
    """Milliseconds for one small calculation as a function, with its record, and over HTTP."""
    from rocket_propulsion.api import server
    from rocket_propulsion.api.answers import answer

    body = {"value": 2.0}
    dispatch_calculation("/api/v1/isentropic", dict(body))

    def timed(run: Callable[[], object]) -> float:
        begin = time.perf_counter()
        for _ in range(repeats):
            run()
        return round(1e3 * (time.perf_counter() - begin) / repeats, 3)

    class Quiet(server.RocketPropulsionHandler):
        def log_message(self, format: str, *args: object) -> None:
            """Write nothing."""

    service = server.LabServer(("127.0.0.1", 0), Quiet)
    threading.Thread(target=service.serve_forever, daemon=True).start()
    try:
        address = f"http://127.0.0.1:{service.server_address[1]}/api/v1/isentropic"

        def request() -> bytes:
            message = urllib.request.Request(address, json.dumps(body).encode(), {"Content-Type": "application/json"})
            with urllib.request.urlopen(message) as reply:
                return bytes(reply.read())

        return {"function_ms": timed(lambda: dispatch_calculation("/api/v1/isentropic", dict(body))),
                "with_record_ms": timed(lambda: answer("/api/v1/isentropic", dict(body))), "http_ms": timed(request)}
    finally:
        service.shutdown()
        service.server_close()


# Many calculations at once.

def one_mixture(ratio: float) -> float:
    """Vacuum impulse of one mixture of oxygen and methane; a function of a module, so that other processes find it."""
    found = dispatch_calculation("/api/v1/rocket-performance", {"propellant_pair": "LOX_CH4", "oxidizer_fuel_ratio": ratio, "area_ratios": [40.0]})
    return float(found["result"]["exits"][0]["vacuum_specific_impulse_s"])


def in_parallel(ratios: Sequence[float], processes: int) -> list[float]:
    """The same answers in the same order as one after the other."""
    with ProcessPoolExecutor(processes) as pool:
        return list(pool.map(one_mixture, ratios, chunksize=max(1, len(ratios) // (4 * processes))))


def many(count: int = 48) -> dict[str, Any]:
    """Time for a series of mixtures: one after the other, on two processes, and with NASA CEA if it is installed."""
    ratios = [2.4 + 2.0 * index / (count - 1) for index in range(count)]
    clear_caches()
    begin = time.perf_counter()
    alone = [one_mixture(ratio) for ratio in ratios]
    single = time.perf_counter() - begin
    begin = time.perf_counter()
    together = in_parallel(ratios, 2)
    found = {"calculations": count, "one_process_s": round(single, 2), "two_processes_s": round(time.perf_counter() - begin, 2),
             "same_bits": alone == together}
    chemistry = importlib.import_module("rocket_propulsion.thermochemistry")
    if chemistry.cea_library_info().available:
        begin = time.perf_counter()
        cases = chemistry.solve_cea_rocket_batch(fuel="CH4(L)", oxidizer="O2(L)", cases=[(ratio, 7e6) for ratio in ratios], area_ratios=(40.0,))
        found["nasa_cea_s"] = round(time.perf_counter() - begin, 3)
        found["largest_difference_to_cea"] = float(f"{max(abs(c.performance.exits[0].vacuum_specific_impulse_s / own - 1.0) for c, own in zip(cases, alone, strict=True)):.1e}")
    return found


# Caches.

def caches() -> list[dict[str, Any]]:
    """What the caches of the library hold and how often they help when every calculator runs its example once."""
    examples = json.loads(EXAMPLES.read_text("utf-8"))
    clear_caches()
    for route in sorted(ROUTES):
        dispatch_calculation(route, dict(examples[route]))
    found = {}
    for name, module in list(sys.modules.items()):
        if name.startswith("rocket_propulsion"):
            for item in list(vars(module).values()):
                if callable(getattr(item, "cache_info", None)):
                    info = item.cache_info()
                    looks = info.hits + info.misses
                    found[f"{item.__module__.removeprefix('rocket_propulsion.')}:{item.__qualname__}"] = {
                        "limit": info.maxsize, "held": info.currsize, "looks": looks, "hits": round(info.hits / looks, 3) if looks else None}
    return [{"cache": name, **item} for name, item in sorted(found.items(), key=lambda pair: -pair[1]["looks"])]


# Time against error.

def _first_transverse(data: dict[str, Any]) -> float:
    return float(next(mode["frequency_hz"] for mode in data["modes"] if mode["name"].startswith("1T")))


def _hottest(data: dict[str, Any]) -> float:
    return float(data["maximum_hot_wall_temperature_k"])


#: Result, calculator, how it is read, further inputs, the setting and its values with the finest or most complete one last.
LEVELS: tuple[tuple[str, str, Callable[[dict[str, Any]], float], dict[str, Any], str, tuple[int | str, ...]], ...] = (
    ("frequency of the first transverse mode", "acoustics/chamber-modes", _first_transverse, {"gas_profile": "layered"}, "combustion_planes",
     (5, 10, 20, 40, 80)),
    ("the same with another gas", "acoustics/chamber-modes", _first_transverse, {}, "gas_profile", ("uniform", "layered")),
    ("highest wall temperature of a cooled chamber", "regen-chamber", _hottest, {}, "station_count", (41, 81, 161, 401)),
    ("the same with another wall", "regen-chamber", _hottest, {}, "wall_model", ("fin", "2d")),
)


#: Relative tolerances of the integrator for stiff equations.
TOLERANCES = (1e-4, 1e-6, 1e-8)


def levels() -> list[dict[str, Any]]:
    """Time and distance from the finest setting."""
    rows = []
    for name, route, read, more, setting, values in LEVELS:
        def run(value: int | str, route: str = route, setting: str = setting, more: dict[str, Any] = more) -> dict[str, Any]:
            return dispatch_calculation(f"/api/v1/{route}", {**more, setting: value})

        finest = read(run(values[-1]))
        for value in values:
            rows.append({"result": name, "setting": f"{setting.replace('_', ' ')} {value}", "seconds": round(median(lambda chosen=value: run(chosen), 3), 3),
                         "relative_error": float(f"{abs(read(run(value)) / finest - 1.0):.2e}")})
    impulses = {tolerance: kinetic_impulse(tolerance) for tolerance in TOLERANCES}
    for tolerance, impulse in impulses.items():
        rows.append({"result": "vacuum impulse with finite reaction rates", "setting": f"tolerance {tolerance:.0e}",
                     "seconds": round(median(lambda chosen=tolerance: kinetic_impulse(chosen), 3), 3),
                     "relative_error": float(f"{abs(impulse / impulses[TOLERANCES[-1]] - 1.0):.2e}")})
    return rows


# Two changes that were measured before anything was decided.

def _without_checks_of_own_records(run: Callable[[], Any]) -> Any:
    """Run a blowdown that does not check the operating points it makes itself, once per step."""
    scaled, inside = blowdown._scaled_operating_point, [0]

    def marked(*arguments: Any, **names: Any) -> Any:
        inside[0] += 1
        try:
            return scaled(*arguments, **names)
        finally:
            inside[0] -= 1

    def unless_inside(check: Callable[[Any], None]) -> Callable[[Any], None]:
        return lambda record: None if inside[0] else check(record)

    with (patch.object(blowdown, "_scaled_operating_point", marked),
          patch.object(EngineOperatingPoint, "__post_init__", unless_inside(EngineOperatingPoint.__post_init__)),
          patch.object(PropellantFlow, "__post_init__", unless_inside(PropellantFlow.__post_init__))):
        return run()


def ideas() -> dict[str, dict[str, Any]]:
    """Time in seconds without and with a change that leaves the numbers as they are."""
    residual, densities = reference_fluid("methane").model.residual, [0.01 * k for k in range(1, 301)]

    def full() -> list[tuple[float, float]]:
        return [residual.derivatives(1.1, density)[1:3] for density in densities]

    def along() -> list[tuple[float, float]]:
        at = residual.along_density(1.1)
        return [at(density) for density in densities]

    def emptied() -> Any:
        return dispatch_calculation("/api/v1/transient/blowdown", {})

    found = {}
    for name, without, with_it, count in (("pressure and slope of methane, one density", full, along, len(densities)),
                                          ("blowdown of a tank", emptied, lambda: _without_checks_of_own_records(emptied), 1)):
        found[name] = {"without_s": float(f"{median(without, 15) / count:.3g}"), "with_s": float(f"{median(with_it, 15) / count:.3g}"),
                       "same_bits": json.dumps(without()) == json.dumps(with_it())}
    return found


def measure() -> dict[str, Any]:
    """Everything of this module."""
    gc.collect()
    return {"schema": 1, "library": rocket_propulsion.__version__, "python": platform.python_version(), "system": platform.system(),
            "machine": platform.machine(), "processors": os.cpu_count(), "start": start(), "over_http": over_http(), "many": many(),
            "levels": levels(), "ideas": ideas(), "caches": caches()}


def write() -> None:
    """Store the overview of this machine."""
    found = measure()
    listed = found.pop("caches")
    found["caches"] = {"number": len(listed), "without_a_look": sum(not item["looks"] for item in listed), "seldom_seen_below": SEEN,
                       "listed": [item for item in listed if item["looks"] >= SEEN]}
    STORED.write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8", newline="\n")
