"""Run study R-3 as declared, and check the stored result.

    PYTHONPATH=src python -m research.r3_absorber_tuning.study run [--engines N]
    PYTHONPATH=src python -m research.r3_absorber_tuning.study check
    PYTHONPATH=src python -m research.r3_absorber_tuning.study confirm

``run`` takes about an hour and a half on two cores. ``check`` calculates one engine again and repeats the decision from
the stored numbers. After a change of the library ``confirm`` calculates every tenth engine again, in about a quarter of an hour, and
stores the new digests if the numbers are the same.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections.abc import Sequence
from dataclasses import asdict
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from typing import Any

from rocket_propulsion.core.records import text_digest

from ..repeated import confirmed
from .engines import ASSUMPTIONS, Drawn, Engine, engines, first_tangential, needed_index

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RESULT = HERE / "result.json"
SOURCES = ("research/r3_absorber_tuning/declaration.json", "research/r3_absorber_tuning/engines.py",
           "src/rocket_propulsion/acoustics/chamber_modes.py", "src/rocket_propulsion/acoustics/absorbers.py")
SEED = 20261224
MANY_TUNINGS = (0.86, 0.93, 1.0, 1.07, 1.14, 1.21, 1.28, 1.36)


def declaration() -> dict[str, Any]:
    return dict(json.loads((HERE / "declaration.json").read_text("utf-8")))


def digests() -> dict[str, str]:
    return {name: text_digest(ROOT / name) for name in SOURCES}


def factors(job: tuple[Drawn, str, Sequence[float]]) -> dict[str, Any]:
    """Worst cases of one engine under one assumption."""
    drawn, assumption, tunings = job
    engine, lengths = Engine(drawn), declaration()["calculation"]["flame_lengths"]
    chambers = [engine.chamber(assumption, stretch) for stretch in lengths]
    modes = [first_tangential(chamber) for chamber in chambers]
    nominal = modes[lengths.index(1.0)]
    bare = [needed_index(chamber, mode) for chamber, mode in zip(chambers, modes, strict=True)]
    result = {"nominal_1T_hz": nominal, "range": [min(modes) / nominal, max(modes) / nominal], "bare": min(bare), "factor": {}}
    for tuning in tunings:
        fitted = [needed_index(engine.with_tubes(chamber, tuning * nominal), mode) for chamber, mode in zip(chambers, modes, strict=True)]
        result["factor"][f"{tuning:.2f}"] = min(fitted) / min(bare)
    return result


def holds(row: dict[str, Any]) -> bool:
    """Both conditions of the hypothesis for one engine."""
    return bool(row["factor"]["1.14"] >= 1.2 and row["factor"]["1.14"] > row["factor"]["1.00"])


def decide(rows: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    counts = {name: sum(holds(row) for row in rows[name]) for name in ("locked", "free")}
    needed = 0.95 * len(rows["locked"])
    return {"engines": len(rows["locked"]), "meet_both_conditions": counts, "supported": all(count >= needed for count in counts.values())}


def _middle(values: Sequence[float]) -> dict[str, float]:
    ordered = sorted(values)
    return {"lowest": ordered[0], "median": statistics.median(ordered), "highest": ordered[-1]}


def summary(rows: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    return {name: {"at_nominal": _middle([row["factor"]["1.00"] for row in part]), "at_14_percent": _middle([row["factor"]["1.14"] for row in part]),
                   "higher_tuning_better": sum(row["factor"]["1.14"] > row["factor"]["1.00"] for row in part)} for name, part in rows.items()}


def best(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    found = [max(row["factor"], key=lambda key, row=row: row["factor"][key]) for row in rows]
    return {"tuning": {key: found.count(key) for key in sorted(set(found))},
            "median_factor": {key: statistics.median(row["factor"][key] for row in rows) for key in rows[0]["factor"]}}


def run(count: int, many: int) -> dict[str, Any]:
    drawn = engines(count, SEED)
    jobs = [(item, name, (1.0, 1.14)) for name, item in product(ASSUMPTIONS, drawn)]
    scans = [(item, name, MANY_TUNINGS) for name, item in product(ASSUMPTIONS, drawn[:many])]
    with Pool() as pool:
        found, scanned = pool.map(factors, jobs, chunksize=2), pool.map(factors, scans, chunksize=1)
    rows = {name: found[k * count:(k + 1) * count] for k, name in enumerate(ASSUMPTIONS)}
    return {"digests": digests(), "decision": decide(rows), "summary": summary(rows),
            "best_of_eight": {name: best(scanned[k * many:(k + 1) * many]) for k, name in enumerate(ASSUMPTIONS)} if many else {},
            "engines": [{"drawn": asdict(item), **{name: rows[name][k] for name in ASSUMPTIONS}} for k, item in enumerate(drawn)]}


def _known_flame(job: tuple[Drawn, str]) -> dict[str, float]:
    """Factors of one engine whose flame has its nominal length."""
    drawn, assumption = job
    engine = Engine(drawn)
    chamber = engine.chamber(assumption, 1.0)
    mode = first_tangential(chamber)
    bare = needed_index(chamber, mode)
    return {f"{tuning:.2f}": needed_index(engine.with_tubes(chamber, tuning * mode), mode) / bare for tuning in (1.0, 1.14)}


def afterwards(engines_of_the_study: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Two questions that came up when the result was known; the declaration does not hold them.

    Is the higher tuning still better when the length of the flame is known? And in which engines does it gain less than 20 %?
    """
    drawn = [Drawn(**item["drawn"]) for item in engines_of_the_study]
    with Pool() as pool:
        rows = pool.map(_known_flame, [(item, name) for name in ASSUMPTIONS for item in drawn], chunksize=4)
    size, found = len(drawn), {}
    for k, name in enumerate(ASSUMPTIONS):
        part = rows[k * size:(k + 1) * size]
        found[name] = {"at_nominal": _middle([row["1.00"] for row in part]), "at_14_percent": _middle([row["1.14"] for row in part]),
                       "higher_tuning_better": sum(row["1.14"] > row["1.00"] for row in part)}
    groups = {}
    for text, inside in (("methane below 250 K and chamber above 5.5 MPa", True), ("all others", False)):
        part = [item for item in engines_of_the_study
                if (item["drawn"]["fuel_temperature_k"] < 250.0 and item["drawn"]["chamber_pressure_pa"] > 5.5e6) == inside]
        groups[text] = {"engines": len(part), **{name: sum(holds(item[name]) for item in part) for name in ("locked", "free")}}
    return {"known_flame": found, "groups": groups}


def confirm(stored: dict[str, Any]) -> dict[str, Any]:
    """The stored result with the digests of the present code, if every tenth engine gives the same numbers."""
    numbers = range(0, len(stored["engines"]), 10)
    jobs = [(number, name) for number in numbers for name in ASSUMPTIONS]
    with Pool() as pool:
        again = pool.map(factors, [(Drawn(**stored["engines"][number]["drawn"]), name, (1.0, 1.14)) for number, name in jobs], chunksize=1)
    return confirmed(stored, digests(), f"engines {', '.join(map(str, numbers))} under both assumptions",
                     [stored["engines"][number][name] for number, name in jobs], again)


def problems() -> list[str]:
    """What no longer agrees with the stored result."""
    if not RESULT.exists():
        return ["r3_absorber_tuning has not been calculated"]
    stored = json.loads(RESULT.read_text("utf-8"))
    found = [f"{name} has changed since the calculation" for name, value in digests().items() if stored["digests"][name] != value]
    if decide({name: [row[name] for row in stored["engines"]] for name in ASSUMPTIONS}) != stored["decision"]:
        found.append("the stored decision does not follow from the stored engines")
    first = stored["engines"][0]
    again = factors((Drawn(**first["drawn"]), "locked", (1.14,)))
    if abs(again["factor"]["1.14"] / first["locked"]["factor"]["1.14"] - 1.0) > 1e-4:
        found.append("the first engine gives another factor")
    return found


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m research.r3_absorber_tuning.study", description=(__doc__ or "").splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="compare the stored result with declaration and code")
    order = commands.add_parser("run", help="calculate the study")
    order.add_argument("--engines", type=int, default=declaration()["engines"]["count"])
    order.add_argument("--many", type=int, default=20, help="engines with eight tunings")
    commands.add_parser("afterwards", help="add the calculations that the declaration does not hold")
    commands.add_parser("confirm", help="repeat a part after a change of the library, and store the new digests")
    arguments = parser.parse_args()
    if arguments.command == "confirm":
        RESULT.write_text(json.dumps(confirm(json.loads(RESULT.read_text("utf-8"))), indent=1) + "\n", "utf-8")
        return
    if arguments.command == "afterwards":
        result = json.loads(RESULT.read_text("utf-8"))
        result["afterwards"] = json.loads(json.dumps(afterwards(result["engines"])), parse_float=lambda x: float(f"{float(x):.10g}"))
        RESULT.write_text(json.dumps(result, indent=1) + "\n", "utf-8")
        print(json.dumps(result["afterwards"], indent=1))
        return
    if arguments.command == "check":
        found = problems()
        print("\n".join(found) if found else "Declaration, code and result agree.")
        sys.exit(1 if found else 0)
    result = run(arguments.engines, arguments.many)
    stored = json.loads(json.dumps(result), parse_float=lambda x: float(f"{float(x):.10g}"))
    RESULT.write_text(json.dumps(stored, indent=1) + "\n", "utf-8")
    print(json.dumps({"decision": result["decision"], "summary": result["summary"]}, indent=1))


if __name__ == "__main__":
    main()
