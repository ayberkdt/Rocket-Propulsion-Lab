"""Count how often the bootstrap intervals of Sobol indices hold the exact ones.

    PYTHONPATH=src python -m scripts.sensitivity_coverage --write

Two functions have indices in closed form: the function of Ishigami with a = 7 and b = 0.1, in which the third input acts only together with
the first, and a sum of four inputs with unequal weights. Each analysis is repeated with other random numbers.
``verification/sensitivity_coverage.json`` holds the shares, which should be 95 %.
"""

from __future__ import annotations

import argparse
import json
import math
import os
from collections.abc import Callable, Mapping
from multiprocessing import Pool
from pathlib import Path
from typing import Any

from rocket_propulsion.studies.global_sensitivity import sobol_indices
from rocket_propulsion.studies.sampling import ParameterRange

OUTPUT = Path(__file__).resolve().parents[1] / "verification" / "sensitivity_coverage.json"
SAMPLES, REPEATS = (64, 256, 1024), 1500
WEIGHTS = {"p": 4.0, "q": 2.0, "r": 1.0, "s": 0.5}


def ishigami(values: Mapping[str, float]) -> float:
    return math.sin(values["x"]) + 7.0 * math.sin(values["y"]) ** 2 + 0.1 * values["z"] ** 4 * math.sin(values["x"])


def weighted_sum(values: Mapping[str, float]) -> float:
    return math.fsum(weight * values[name] for name, weight in WEIGHTS.items())


def exact(function: str) -> dict[str, tuple[float, float]]:
    """First-order and total index of every input."""
    if function == "sum":
        whole = math.fsum(weight ** 2 for weight in WEIGHTS.values())
        return {name: (weight ** 2 / whole, weight ** 2 / whole) for name, weight in WEIGHTS.items()}
    first = 0.5 * (1.0 + 0.1 * math.pi ** 4 / 5.0) ** 2
    second = 7.0 ** 2 / 8.0
    together = 0.1 ** 2 * math.pi ** 8 * (1.0 / 18.0 - 1.0 / 50.0)
    whole = first + second + together
    return {"x": (first / whole, (first + together) / whole), "y": (second / whole, second / whole), "z": (0.0, together / whole)}


FUNCTIONS: dict[str, tuple[Callable[[Mapping[str, float]], float], list[ParameterRange]]] = {
    "Ishigami": (ishigami, [ParameterRange(name, -math.pi, math.pi) for name in ("x", "y", "z")]),
    "sum": (weighted_sum, [ParameterRange(name, 0.0, 1.0) for name in WEIGHTS]),
}


def analysis(task: tuple[str, int, int]) -> list[tuple[bool, bool]]:
    """For every input whether its two intervals hold the exact index."""
    function, samples, seed = task
    model, inputs = FUNCTIONS[function]
    truth = exact(function)
    found = []
    for item in sobol_indices(model, inputs, base_samples=samples, seed=seed).indices:
        (low, high), (lowest, highest) = item.first_order_interval, item.total_interval
        first, total = truth[item.parameter]
        found.append((low <= first <= high, lowest <= total <= highest))
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--repeats", type=int, default=REPEATS)
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--write", action="store_true", help=f"store the table in {OUTPUT.name}")
    arguments = parser.parse_args()
    rows: list[dict[str, Any]] = []
    with Pool(arguments.jobs) as pool:
        for function in FUNCTIONS:
            for samples in SAMPLES:
                found = pool.map(analysis, [(function, samples, 1000 + seed) for seed in range(arguments.repeats)], chunksize=4)
                rows += [{"function": function, "samples": samples, "input": name, "repeats": arguments.repeats,
                          "first_order": sum(item[k][0] for item in found) / arguments.repeats,
                          "total": sum(item[k][1] for item in found) / arguments.repeats} for k, name in enumerate(exact(function))]
                print(*rows[-len(exact(function)):], sep="\n", flush=True)
    if arguments.write:
        OUTPUT.write_text(json.dumps({"confidence": 0.95, "rows": rows}, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
