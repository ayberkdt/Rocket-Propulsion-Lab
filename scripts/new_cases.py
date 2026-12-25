"""Repeat the random comparisons with cases that nobody has seen. The weekly run of the pipeline does this.

    PYTHONPATH=src python -m scripts.new_cases SEED [--grids 40] [--proofs 40] [--chambers 8]

The stored comparisons have fixed seeds, so that they can be repeated. A change of the code could fit those cases and
fail for others. This run draws others: the errors that grid-based results state, against a much finer grid; proofs of the
mode lists and of the smallest interaction indices of chambers; and chamber modes against the independent program in
``verification/euler_modes``.

It fails when a proof contradicts a list or an index, when the two programs count different modes, when a mode is off by more than
three times the limits of the report, or when stated errors are too small more often than chance explains. They claim
to hold in 95 of 100 cases; a number of misses with a probability below 1 in 1000 under this claim fails.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections import Counter
from functools import partial
from multiprocessing import Pool

from scripts import certified_modes, grid_error_calibration
from verification.euler_modes import compare, tables

#: Unburned over burned density above which growth rates of the two programs differ, as ``verification/euler_modes/REPORT.md`` explains.
DENSE = 6.5


def too_many(misses: int, values: int, held: float = 0.95, probability: float = 1e-3) -> bool:
    """Whether this many misses or more have a smaller probability than stated if each value is held with ``held``."""
    return math.fsum(math.comb(values, k) * (1.0 - held) ** k * held ** (values - k) for k in range(misses, values + 1)) < probability


def grids(cases: int, seed: int, jobs: int) -> list[str]:
    """Stated errors of all grid-based results."""
    found = []
    for name in grid_error_calibration.CHECKS:
        for quantity, row in grid_error_calibration.run(name, cases, seed, jobs)["quantities"].items():
            values = int(row["values"])
            misses = values - round(row["held_by_stated_error"] * values)
            print(f"{name}, {quantity}: {values - misses} of {values} errors within the stated one", flush=True)
            # Several values of one case share its grid, so only cases count as independent.
            if too_many(math.floor(misses * cases / values), cases):
                found.append(f"{name}, {quantity}: the stated error is too small in {misses} of {values} values")
    return found


def proofs(count: int, seed: int, jobs: int) -> list[str]:
    """Proofs of mode lists, and of the smallest interaction index of each mode."""
    with Pool(jobs) as pool:
        lists = pool.map(partial(certified_modes.chamber, seed=seed), range(count), chunksize=1)
        curves = [row for rows in pool.map(partial(certified_modes.indices, seed=seed), range(count), chunksize=1) for row in rows]
    for name, rows in (("mode lists", lists), ("smallest interaction indices", curves)):
        print(f"{name}: {json.dumps(Counter(row['outcome'] for row in rows))}")
    return [*(f"chamber {row['number']}: the list of modes is not complete" for row in lists if row["outcome"] == "count_mismatch"),
            *(f"chamber {row['number']}, {row['mode']}: a smaller interaction index sustains an oscillation" for row in curves
              if row["outcome"] == "smaller_index" and not row["of_a_neighbour"])]


def chambers(count: int, seed: int, jobs: int) -> list[str]:
    """Chamber modes against the independent program. Differences in very dense gas are known; they are printed and do not fail."""
    dense = {number for number, case in enumerate(compare.cases(seed)[:count]) if max((gas[1] for gas in case.unburned), default=0.0) > DENSE}
    with Pool(jobs) as pool:
        solved = pool.map(partial(compare.solve, seed=seed), range(count), chunksize=1)
    found = [(item["number"], f"{item['count']['library']} modes, {item['count']['euler']} by the other program")
             for item in solved if item["count"]["library"] != item["count"]["euler"]]
    for mode in tables.limits(solved):
        frequency, growth = mode["limit"]
        text = f"{mode['mode']}: frequency {frequency:+.1e}, growth rate {growth:+.1e}"
        print(f"chamber {mode['chamber']}, {text}")
        if abs(frequency) > 3.0 * tables.FREQUENCY_LIMIT or abs(growth) > 3.0 * tables.GROWTH_LIMIT:
            found.append((mode["chamber"], text))
    for number, text in found:
        if number in dense:
            print(f"chamber {number} has unburned gas more than {DENSE} times as dense as the burned gas, where the programs are known to differ: {text}")
    return [f"chamber {number}, {text}" for number, text in found if number not in dense]


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("seed", type=int)
    parser.add_argument("--grids", type=int, default=40, help="cases for each kind of grid")
    parser.add_argument("--proofs", type=int, default=40)
    parser.add_argument("--chambers", type=int, default=8, help="chambers for the independent program; eight hold all kinds")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    arguments = parser.parse_args()
    found = [*(grids(arguments.grids, arguments.seed, arguments.jobs) if arguments.grids else ()),
             *(proofs(arguments.proofs, arguments.seed, arguments.jobs) if arguments.proofs else ()),
             *(chambers(arguments.chambers, arguments.seed, arguments.jobs) if arguments.chambers else ())]
    print("\n".join(["", *found]) if found else "\nNothing contradicts the stored comparisons.")
    return int(bool(found))


if __name__ == "__main__":
    sys.exit(main())
