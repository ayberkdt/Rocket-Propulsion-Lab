"""Run study R-4 as declared, and check the stored result.

    PYTHONPATH=src python -m research.r4_mode_searches.study run [--count N]
    PYTHONPATH=src python -m research.r4_mode_searches.study check

``run`` takes about 20 minutes on two cores, most of it for the 50 x 50 starting points. ``check`` proves a sample of the
problems again and repeats the decision from the stored numbers.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections.abc import Callable, Sequence
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import linear_sum_assignment

from rocket_propulsion.core.records import text_digest

from . import methods, proof
from .problems import FAMILIES, Network, draw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RESULT = HERE / "result.json"
SOURCES = ("research/r4_mode_searches/declaration.json", "research/r4_mode_searches/problems.py", "research/r4_mode_searches/proof.py",
           "research/r4_mode_searches/methods.py", "src/rocket_propulsion/acoustics/contour_roots.py")
TOLERANCE, APART, SEED = 1e-3, 1e-2, 20261224
METHODS: dict[str, Callable[[Network, int], list[complex]]] = {
    "contour integral, defaults": lambda network, _: methods.contour_integral(network),
    "contour integral, tutorials": lambda network, _: methods.contour_integral(network, 10, 64),
    "contour integral, known count": lambda network, count: methods.contour_integral(network, max(count, 1), 16),
    "start grid": lambda network, _: methods.start_grid(network),
    "counted search": lambda network, _: methods.counted_search(network),
}


def declaration() -> dict[str, Any]:
    return dict(json.loads((HERE / "declaration.json").read_text("utf-8")))


def digests() -> dict[str, str]:
    return {name: text_digest(ROOT / name) for name in SOURCES}


def judge(zeros: Sequence[complex], values: Sequence[complex]) -> dict[str, Any]:
    """Pair proven modes and found values."""
    missed = set(range(len(zeros)))
    spurious = len(values)
    if zeros and values:
        distance = np.abs(np.subtract.outer(np.array(zeros), np.array(values)))
        for i, j in zip(*linear_sum_assignment(distance), strict=True):
            if distance[i, j] <= TOLERANCE * abs(zeros[i]):
                missed.discard(int(i))
                spurious -= 1
    fastest = max(range(len(zeros)), key=lambda k: zeros[k].real) if zeros else -1
    return {"missed": sorted(missed), "spurious": spurious, "fastest_missed": fastest in missed}


def problem(job: tuple[str, int]) -> dict[str, Any]:
    """Proof of one problem and the answers of all methods."""
    family, number = job
    network = draw(family, number)
    begin = time.process_time()
    try:
        guesses = methods.polished(network, methods.counted_search(network))
    except methods.Refused:
        guesses = []
    searched = time.process_time() - begin
    begin = time.process_time()
    try:
        proven = proof.prove(network, guesses)
        again = proof.prove(network, proven.zeros, bits=320)
    except proof.NotProven as error:
        return {"family": family, "number": number, "proven": False, "reason": str(error)}
    zeros = list(proven.zeros)
    row: dict[str, Any] = {
        "family": family, "number": number, "proven": True, "modes": len(zeros), "radius": proven.radius,
        "seconds": [searched, 0.5 * (time.process_time() - begin)],
        "same_with_320_bits": len(again.zeros) == len(zeros) and all(
            abs(a - b) <= 1e-14 * (1.0 + abs(a)) for a, b in zip(zeros, again.zeros, strict=True)),
        "isolated": [min((abs(z - other) for j, other in enumerate(zeros) if j != k), default=math.inf) > APART * abs(z)
                     for k, z in enumerate(zeros)], "methods": {}}
    for name, method in METHODS.items():
        try:
            row["methods"][name] = judge(zeros, method(network, len(zeros)))
        except methods.Refused as error:
            row["methods"][name] = {"refused": str(error)}
    return row


def share(rows: Sequence[dict[str, Any]], name: str, *, isolated_only: bool = False) -> dict[str, Any]:
    """Share of missed modes with an interval from whole problems drawn again."""
    missed, modes = [], []
    for row in rows:
        answer = row["methods"][name]
        if "refused" in answer:
            continue
        counted = [k for k in range(row["modes"]) if row["isolated"][k] or not isolated_only]
        modes.append(len(counted))
        missed.append(sum(k in answer["missed"] for k in counted))
    if not modes or not sum(modes):
        return {"modes": 0}
    pick = np.random.default_rng(SEED).integers(len(modes), size=(2000, len(modes)))
    totals = np.array(modes)[pick].sum(axis=1)
    shares = np.array(missed)[pick].sum(axis=1) / np.maximum(totals, 1)
    low, high = (float(np.quantile(shares, p)) for p in (0.025, 0.975))
    return {"modes": sum(modes), "missed": sum(missed), "share": sum(missed) / sum(modes), "low": low, "high": high,
            "problems": len(modes), "problems_with_a_miss": sum(bool(k) for k in missed)}


def decide(answer: dict[str, Any]) -> str:
    """The rule of the declaration."""
    if answer["low"] >= 0.01:
        return "supported"
    return "refuted" if answer["high"] < 0.01 else "open"


def summary(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    proven = [row for row in rows if row["proven"]]
    deciding = next(item["name"] for item in declaration()["methods"] if item.get("decides"))
    first = share([row for row in proven if row["family"] in FAMILIES[:2]], deciding)
    families: dict[str, Any] = {}
    for family in FAMILIES:
        part = [row for row in proven if row["family"] == family]
        families[family] = {
            "problems": sum(row["family"] == family for row in rows), "proven": len(part), "modes": sum(row["modes"] for row in part),
            "same_with_320_bits": sum(row["same_with_320_bits"] for row in part),
            "proof_over_search": float(np.median([row["seconds"][1] / max(row["seconds"][0], 1e-9) for row in part])),
            "methods": {name: {
                "all": share(part, name), "isolated": share(part, name, isolated_only=True),
                "fastest_growing_missed": sum(row["methods"][name].get("fastest_missed", False) for row in part),
                "spurious": sum(row["methods"][name].get("spurious", 0) for row in part),
                "refused": sum("refused" in row["methods"][name] for row in part)} for name in METHODS}}
    return {"decision": {"method": deciding, **first, "outcome": decide(first)}, "families": families}


def run(count: int) -> dict[str, Any]:
    with Pool() as pool:
        rows = pool.map(problem, list(product(FAMILIES, range(count))), chunksize=5)
    open_ones = [{key: row[key] for key in ("family", "number", "reason")} for row in rows if not row["proven"]]
    return {"digests": digests(), "count": count, **summary(rows), "not_proven": open_ones,
            "examples": [{"family": row["family"], "number": row["number"], "modes": row["modes"],
                          "missed_by": [name for name, answer in row["methods"].items() if answer.get("missed")]}
                         for row in rows if row["proven"]][:: max(1, count // 20)]}


def problems_with_the_result() -> list[str]:
    if not RESULT.exists():
        return ["r4_mode_searches has not been calculated"]
    stored = json.loads(RESULT.read_text("utf-8"))
    found = [f"{name} has changed since the calculation" for name, value in digests().items() if stored["digests"][name] != value]
    if decide(stored["decision"]) != stored["decision"]["outcome"]:
        found.append("the stored decision does not follow from the stored numbers")
    for item in stored["examples"][::6]:
        proven = proof.prove(draw(item["family"], item["number"]), [])
        if len(proven.zeros) != item["modes"]:
            found.append(f"{item['family']} {item['number']}: {len(proven.zeros)} modes proven, {item['modes']} stored")
    return found


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m research.r4_mode_searches.study", description=(__doc__ or "").splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="compare the stored result with declaration and code")
    order = commands.add_parser("run", help="calculate the study")
    order.add_argument("--count", type=int, default=declaration()["problems"]["count"], help="problems per family")
    arguments = parser.parse_args()
    if arguments.command == "check":
        found = problems_with_the_result()
        print("\n".join(found) if found else "Declaration, code and result agree.")
        sys.exit(1 if found else 0)
    result = run(arguments.count)
    RESULT.write_text(json.dumps(json.loads(json.dumps(result), parse_float=lambda x: float(f"{float(x):.6g}")), indent=1) + "\n", "utf-8")
    print(json.dumps(result["decision"], indent=1))


if __name__ == "__main__":
    main()
