"""Prove the mode lists and the smallest interaction indices of random chambers and of five firings, and measure what that costs.

    PYTHONPATH=src python -m scripts.certified_modes --write

Two hundred chambers with layered gas are drawn as in ``verification/euler_modes``; half of them have a flame that answers
the pressure. The five firings are those of ``validation/bkd``. For every chamber the bound of the function on discs is
also compared with the function at points of these discs. For the first modes of the random chambers and of the firings the neutral curve
is calculated too, and its smallest interaction index proven. ``verification/certified_modes.json`` holds the result.
"""

from __future__ import annotations

import argparse
import cmath
import json
import math
import random
import statistics
import time
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

from rocket_propulsion.acoustics import certify
from rocket_propulsion.acoustics.certify import ModeCertificate, certify_modes
from rocket_propulsion.acoustics.certify_index import certify_interaction_index
from rocket_propulsion.acoustics.chamber_modes import (
    AcousticChamber,
    ChamberMode,
    _Family,
    _family_of,
    _required_response,
    chamber_modes,
    neutral_curve,
)
from rocket_propulsion.acoustics.combustion_response import time_lag_parameters
from rocket_propulsion.api import acoustics_routes
from rocket_propulsion.core.errors import ConvergenceError
from rocket_propulsion.thermochemistry.combustion_instability import transverse_eigenvalue
from validation.bkd import comparison as bkd
from verification.euler_modes import compare

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "verification" / "certified_modes.json"
FIRINGS = ROOT / "tests" / "reference_data" / "injector_chamber_acoustics.json"
SEED, CHAMBERS, PLANES = 20261225, 200, 24
#: Modes of a chamber whose neutral curve is proven.
CURVES = 4


def cases(count: int = CHAMBERS, seed: int = SEED) -> list[compare.Case]:
    """Random chambers with layered gas and without absorbers."""
    source = random.Random(seed)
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


def chamber(number: int, seed: int = SEED) -> dict[str, Any]:
    """Certificate for one random chamber up to its third axial order."""
    case = cases(seed=seed)[number]
    built, response = compare.library_chamber(case, 1.0, PLANES)
    unit = compare.SPEED / compare.RADIUS / (2.0 * math.pi)
    lowest, highest = compare.window(case)
    return {"number": number, "order": case.order, **_outcome(lambda: certify_modes(
        built, tangential_order=case.order, minimum_frequency_hz=lowest * unit, maximum_frequency_hz=highest * unit, response=response))}


def _index_at(chamber: AcousticChamber, mode: ChamberMode, frequency: float) -> float | None:
    """Interaction index of the neutral curve of a mode at one frequency."""
    family = _family_of(chamber, mode, 1.0)
    response: complex | None = None
    for k in range(9):  # from the frequency of the mode to the wanted one
        place = mode.frequency_hz + (frequency - mode.frequency_hz) * k / 8.0
        response = _required_response(family, 2j * math.pi * place, response)
        if response is None:
            return None
    assert response is not None
    lag = time_lag_parameters(response, frequency)
    return None if lag is None else lag.interaction_index


def _index_rows(chamber: AcousticChamber, modes: tuple[ChamberMode, ...], wanted: int) -> list[dict[str, Any]]:
    rows = []
    for mode in modes[:wanted]:
        curve = neutral_curve(chamber, mode)
        if curve.minimum_interaction_index is None:
            continue
        row: dict[str, Any] = {"mode": mode.name, "interaction_index": curve.minimum_interaction_index}
        begin = time.process_time()
        try:
            proof = certify_interaction_index(chamber, curve)
            row |= {"outcome": "proven", "pieces": proof.pieces, "sufficient": proof.sufficient_index / curve.minimum_interaction_index - 1.0}
        except ConvergenceError as error:
            row["outcome"] = error.code
            if error.code == "smaller_index":
                # The range of a curve can hold a part of the curve of the next mode.
                at, needed = error.details["frequency_hz"], error.details["interaction_index"]
                others = [_index_at(chamber, other, at) for other in modes if other.radial_index == mode.radial_index and other is not mode]
                row["of_a_neighbour"] = needed is not None and any(item is not None and abs(item / needed - 1.0) < 1e-6 for item in others)
        rows.append({**row, "seconds": round(time.process_time() - begin, 2)})
    return rows


def indices(number: int, seed: int = SEED) -> list[dict[str, Any]]:
    """Certificates of the smallest interaction index for the first modes of one random chamber."""
    case = cases(seed=seed)[number]
    built, _ = compare.library_chamber(case, 1.0, PLANES)
    unit = compare.SPEED / compare.RADIUS / (2.0 * math.pi)
    lowest, highest = compare.window(case)
    modes = chamber_modes(built, tangential_order=case.order, minimum_frequency_hz=0.8 * lowest * unit, maximum_frequency_hz=highest * unit)
    return [{"number": number, **row} for row in _index_rows(built, modes, CURVES)]


def firing_indices(point: str) -> list[dict[str, Any]]:
    """The same for the first tangential modes of a firing of the BKD."""
    problem = acoustics_routes._problem(bkd.request(json.loads(FIRINGS.read_text("utf-8")), point, 1, {"gas_profile": "layered"}))
    modes = chamber_modes(problem.bare, tangential_order=1, maximum_frequency_hz=bkd.WINDOW_HZ[1])
    return [{"firing": point, **row} for row in _index_rows(problem.bare, modes, CURVES)]


def index_summary(data: dict[str, Any], rows: str = "indices", name: str = "number") -> dict[str, Any]:
    """Numbers of the guide for the smallest interaction index."""
    found = data[rows]
    seconds = sorted(row["seconds"] for row in found)
    return {"chambers": len({row[name] for row in found}), "curves": len(found), "proven": sum(row["outcome"] == "proven" for row in found),
            "neighbours": sum(row.get("of_a_neighbour", False) for row in found),
            "unexplained": sum(row["outcome"] == "smaller_index" and not row["of_a_neighbour"] for row in found),
            "undecided": sum(row["outcome"] == "undecided" for row in found),
            "largest_change": max(abs(row["sufficient"]) for row in found if "sufficient" in row),
            "median_seconds": statistics.median(seconds), "most_seconds": seconds[-1]}


def discs(number: int) -> list[dict[str, float]]:
    """Logarithm of the bound on a disc over the largest value at six of its points, for the first two radial orders."""
    import flint

    case, source, rows = cases()[number], random.Random(SEED + number), []
    built, response = compare.library_chamber(case, 1.0, PLANES)
    unit = compare.SPEED / compare.RADIUS
    lowest, highest = (unit * edge for edge in compare.window(case))
    with certify._precision(flint):
        for index in (1, 2):
            eigenvalue = transverse_eigenvalue(case.order, index)
            function = certify._BallChamber(_Family(built, case.order, (index,)), eigenvalue, eigenvalue / built.radius_m, certify._parts(response))
            centre = complex(source.uniform(-0.1, 0.1) * highest, source.uniform(lowest, highest))
            bounds = function.bounds(centre)
            for share in (0.01, 0.1, 0.3):
                radius = share * abs(centre)
                bound = bounds(radius)
                if bound is None:
                    rows.append({"share": share})
                    continue
                points = [centre + radius * cmath.exp(2j * math.pi * (k + source.random()) / 6.0) * (1.0 - 1e-12) for k in range(6)]
                values = [function(flint.acb(point)) for point in points]
                rows.append({"share": share, "excess": min(
                    math.log(bound[k] / max(float(value[k].abs_upper()) for value in values)) for k in (0, 1))})
    return rows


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
            "median_seconds": statistics.median(seconds), "most_seconds": seconds[-1],
            "within_five_seconds": sum(second <= 5.0 for second in seconds), "largest_radius": max(row["radius"] for row in proven),
            "smallest_margin": min(row["nozzle_margin"] for row in proven), "discs": len(data["discs"]),
            "discs_without_a_bound": sum("excess" not in row for row in data["discs"]),
            "smallest_excess": min(row["excess"] for row in data["discs"] if "excess" in row)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help=f"store the numbers in {OUTPUT.name}")
    parser.add_argument("--chambers", type=int, default=CHAMBERS)
    arguments = parser.parse_args()
    with Pool(2) as pool:
        firings = [*bkd.HYDROGEN, *bkd.NATURAL_GAS]
        data = {"seed": SEED, "firings": pool.map(firing, firings, chunksize=1),
                "discs": [row for rows in pool.map(discs, range(arguments.chambers), chunksize=4) for row in rows],
                "chambers": pool.map(chamber, range(arguments.chambers), chunksize=4),
                "firing_indices": [row for rows in pool.map(firing_indices, firings, chunksize=1) for row in rows],
                "indices": [row for rows in pool.map(indices, range(arguments.chambers), chunksize=2) for row in rows]}
    for row in data["firings"]:
        print(row)
    print(json.dumps(summary(data), indent=1))
    print(json.dumps(index_summary(data), indent=1))
    print(json.dumps(index_summary(data, "firing_indices", "firing"), indent=1))
    if arguments.write:
        OUTPUT.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
