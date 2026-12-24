"""Prove the mode lists of random chambers and of five firings, and measure what that costs.

    PYTHONPATH=src python -m scripts.certified_modes --write

Two hundred chambers with layered gas are drawn as in ``verification/euler_modes``; half of them have a flame that answers
the pressure. The five firings are those of ``validation/bkd``. ``verification/certified_modes.json`` holds the result.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import time
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

from rocket_propulsion.acoustics.certify import ModeCertificate, certify_modes
from rocket_propulsion.api import acoustics_routes
from rocket_propulsion.core.errors import ConvergenceError
from validation.bkd import comparison as bkd
from verification.euler_modes import compare

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "verification" / "certified_modes.json"
FIRINGS = ROOT / "tests" / "reference_data" / "injector_chamber_acoustics.json"
SEED, CHAMBERS, PLANES = 20261225, 200, 24


def cases(count: int = CHAMBERS) -> list[compare.Case]:
    """Random chambers with layered gas and without absorbers."""
    source = random.Random(SEED)
    return [replace(compare.draw(source, layered=True, absorbers=False, answering=bool(number % 2)), from_face=False)
            for number in range(count)]


def _outcome(prove: Any) -> dict[str, Any]:
    begin = time.process_time()
    try:
        proof: ModeCertificate = prove()
    except ConvergenceError as error:
        return {"outcome": error.code, "seconds": round(time.process_time() - begin, 2)}
    return {"outcome": "proven", "modes": len(proof.modes), "pieces": sum(count.pieces for count in proof.counts),
            "radius": max((item.radius_s / math.hypot(item.mode.growth_rate_s, 2.0 * math.pi * item.mode.frequency_hz)
                           for item in proof.modes), default=0.0),
            "nozzle_margin": proof.nozzle_margin, "seconds": round(time.process_time() - begin, 2)}


def chamber(number: int) -> dict[str, Any]:
    """Certificate for one random chamber up to its third axial order."""
    case = cases()[number]
    built, response = compare.library_chamber(case, 1.0, PLANES)
    unit = compare.SPEED / compare.RADIUS / (2.0 * math.pi)
    lowest, highest = compare.window(case)
    return {"number": number, "order": case.order, **_outcome(lambda: certify_modes(
        built, tangential_order=case.order, minimum_frequency_hz=lowest * unit, maximum_frequency_hz=highest * unit, response=response))}


def firing(point: str) -> dict[str, Any]:
    """Certificate for the first tangential modes of a firing of the BKD."""
    source = json.loads(FIRINGS.read_text("utf-8"))
    problem = acoustics_routes._problem(bkd.request(source, point, 1, {"gas_profile": "layered"}))
    return {"firing": point, **_outcome(lambda: certify_modes(problem.bare, tangential_order=1,
                                                              maximum_frequency_hz=bkd.WINDOW_HZ[1]))}


def summary(data: dict[str, Any]) -> dict[str, Any]:
    """Numbers of the guide."""
    rows = data["chambers"]
    proven = [row for row in rows if row["outcome"] == "proven"]
    seconds = sorted(row["seconds"] for row in rows)
    return {"chambers": len(rows), "proven": len(proven), "undecided": sum(row["outcome"] == "undecided" for row in rows),
            "contradicted": sum(row["outcome"] == "count_mismatch" for row in rows), "modes": sum(row["modes"] for row in proven),
            "median_seconds": statistics.median(seconds), "most_seconds": seconds[-1], "largest_radius": max(row["radius"] for row in proven),
            "smallest_margin": min(row["nozzle_margin"] for row in proven)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help=f"store the numbers in {OUTPUT.name}")
    parser.add_argument("--chambers", type=int, default=CHAMBERS)
    arguments = parser.parse_args()
    with Pool(2) as pool:
        data = {"seed": SEED, "firings": pool.map(firing, [*bkd.HYDROGEN, *bkd.NATURAL_GAS], chunksize=1),
                "chambers": pool.map(chamber, range(arguments.chambers), chunksize=4)}
    for row in data["firings"]:
        print(row)
    print(json.dumps(summary(data), indent=1))
    if arguments.write:
        OUTPUT.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
