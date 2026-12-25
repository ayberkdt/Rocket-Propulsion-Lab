"""Does the stated error of a growth rate cover the errors of a flame table?

    PYTHONPATH=src python -m scripts.flame_table_coverage
    PYTHONPATH=src python -m scripts.flame_table_coverage --write

A flame with a known formula is turned into a table with 40 rows. Each row gets a scatter of 4 % in gain and 0.04 rad in
phase, and the whole table a common error of its gain, its phase or the time between the two signals. The chamber is then
solved with the formula and with the table. The difference of the growth rates over the stated standard error should lie
within one in 68 and within two in 95 of 100 cases. ``--write`` stores the shares in
``verification/flame_table_coverage.json``.
"""

from __future__ import annotations

import argparse
import cmath
import json
import os
import random
from math import degrees, pi, radians
from multiprocessing import Pool
from pathlib import Path
from typing import Any, NamedTuple

from rocket_propulsion.api.acoustics_routes import chamber_modes_route
from rocket_propulsion.core.errors import RocketPropulsionError

OUTPUT = Path(__file__).resolve().parents[1] / "verification" / "flame_table_coverage.json"


class Errors(NamedTuple):
    """Standard uncertainties common to all rows."""

    gain: float = 0.0
    phase_deg: float = 0.0
    delay_s: float = 0.0


KINDS = {
    "scatter only": Errors(),
    "gain 5 %": Errors(gain=0.05),
    "phase 5 degrees": Errors(phase_deg=5.0),
    "delay 5 microseconds": Errors(delay_s=5.0e-6),
    "all three": Errors(0.05, 5.0, 5.0e-6),
}


def one_table(task: tuple[str, int]) -> list[tuple[float, float]] | None:
    """Error over stated error of every mode: with the scatter alone and with the common errors."""
    name, index = task
    kind, rng = KINDS[name], random.Random(f"flame table {name} {index}")
    interaction, lag = rng.uniform(0.2, 0.9), rng.uniform(0.6e-4, 2.5e-4)
    common = (1.0 + rng.gauss(0.0, kind.gain)) * cmath.exp(1j * radians(rng.gauss(0.0, kind.phase_deg)))
    delay = rng.gauss(0.0, kind.delay_s)
    rows = []
    for frequency in range(500, 6001, 140):
        value = interaction * (1.0 - cmath.exp(-2j * pi * frequency * lag)) * common
        value *= cmath.exp(-2j * pi * frequency * delay)
        rows.append([float(frequency), abs(value) * (1.0 + rng.gauss(0.0, 0.04)),
                     degrees(cmath.phase(value) + rng.gauss(0.0, 0.04))])
    try:
        true = chamber_modes_route({"response_model": "time_lag", "interaction_index": interaction,
                                    "sensitive_time_lag_s": lag})
        found = chamber_modes_route({
            "response_model": "table", "response_table": rows, "table_common_gain_error": kind.gain,
            "table_common_phase_error_deg": kind.phase_deg, "table_common_delay_error_s": kind.delay_s})
    except RocketPropulsionError:
        return None
    known = {mode["name"]: mode["growth_rate_s"] for mode in true["modes"]}
    return [((mode["growth_rate_s"] - known[mode["name"]]) / mode["growth_rate_error_s"],
             (mode["growth_rate_s"] - known[mode["name"]]) / mode["growth_rate_total_error_s"])
            for mode in found["modes"] if mode["name"] in known and mode["growth_rate_error_s"]]


def shares(values: list[float]) -> dict[str, float]:
    sizes = sorted(map(abs, values))
    return {"within_one": round(sum(value < 1.0 for value in sizes) / len(sizes), 3),
            "within_two": round(sum(value < 2.0 for value in sizes) / len(sizes), 3),
            "size_95_percent": round(sizes[int(0.95 * len(sizes))], 2)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tables", type=int, default=300)
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--write", action="store_true", help=f"store the shares in {OUTPUT.name}")
    arguments = parser.parse_args()
    result: dict[str, Any] = {}
    with Pool(arguments.jobs) as pool:
        for name in KINDS:
            answers = pool.map(one_table, [(name, index) for index in range(arguments.tables)], chunksize=4)
            values = [item for answer in answers if answer for item in answer]
            result[name] = {"tables": arguments.tables, "refused": sum(answer is None for answer in answers),
                            "growth_rates": len(values), "scatter_alone": shares([item[0] for item in values]),
                            "with_common_errors": shares([item[1] for item in values])}
    print(json.dumps(result, indent=1))
    if arguments.write:
        OUTPUT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
