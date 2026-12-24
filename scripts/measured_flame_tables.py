"""Does the stated error of a fitted flame table hold for measured flames?

    PYTHONPATH=src python -m scripts.measured_flame_tables                      # calculate and compare with the stored result
    PYTHONPATH=src python -m scripts.measured_flame_tables --write [--other FILE]

``scripts/flame_table_coverage.py`` answers this for invented flames, whose scatter is drawn from a normal
distribution. A measured table has the errors of an experiment and of whoever read it from a figure. Nobody knows the
true response of such a flame, but two halves of one table that share no point have to agree within the errors that the
library states for them.

Rules, fixed before the first calculation:

1. The points of a table are taken in pairs of neighbours, and chance sends one of each pair to the first half and one
   to the second. Gain and phase were read from two plots with points at different frequencies, so each has its own
   pairs. The gain at the frequency of a phase is taken from the cubic through the four nearest gains of the same half.
   Points below 5 Hz are left out. Fifty such divisions are made of every table.
2. Both halves are fitted with the defaults of ``fit_transfer_function``. A half that the library refuses is counted.
3. At twelve frequencies between the first and the last common one, for steady oscillations and for a decay of 50 1/s, the
   modulus of the difference is divided by the root of the sum of the squares of both stated errors. For errors exactly as stated its
   root mean square is 1, and 63 % of the values lie below 1 and 98 % below 2. Twelve invented flames with plots like these and a
   scatter of 0.02 gave 1.14, 55 % and 95 %, because a half has only 16 rows and the gain has to be interpolated.
4. The statement of the library *holds* for measured tables if at least 90 % of all values lie below 2. It is *too
   small* if fewer than 80 % do. Between the two limits the question stays open: neighbouring frequencies are correlated, so
   four or five tables are worth a few dozen independent values.

What the test cannot see: errors that both halves share, such as a wrong gain of the instrument.

Data: the flame "B" of Palies et al. at four amplitudes (``verification/measured_flame_tables/palies_2011.json``, with source and
licence). ``--other`` adds a file with complex values at common frequencies, such as ``ftf.mat`` of helmholtz-x
(numerical_examples/AnnularCombustor/Micca/fullAnnulus, commit c34ebdb, GPL-3.0), whose values are not copied here.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from rocket_propulsion.acoustics.transfer_function import (
    TransferFunctionResponse,
    fit_transfer_function,
)
from rocket_propulsion.core.errors import RocketPropulsionError

FOLDER = Path(__file__).resolve().parents[1] / "verification" / "measured_flame_tables"
DATA, RESULT = FOLDER / "palies_2011.json", FOLDER / "result.json"
DIVISIONS, STATIONS, DECAYS = 50, 12, (0.0, 50.0)
LOWEST_HZ = 5.0
#: Misfit over the largest gain up to which the library accepts a table by default.
ACCEPTED = 0.1
Points = Sequence[Sequence[float]]


def halves(points: Points, chance: random.Random) -> tuple[list[Sequence[float]], list[Sequence[float]]]:
    """One of every two neighbours to each side."""
    one, other = [], []
    for index in range(0, len(points) - 1, 2):
        pair = [points[index], points[index + 1]]
        chance.shuffle(pair)
        one.append(pair[0])
        other.append(pair[1])
    return one, other


def between(points: Points, frequency: float) -> float:
    """Cubic through the four points next to a frequency."""
    first = min(max(sum(point[0] < frequency for point in points) - 2, 0), len(points) - 4)
    near = points[first:first + 4]
    return math.fsum(value * math.prod((frequency - other) / (place - other) for other, _ in near if other != place) for place, value in near)


def table(gains: Points, phases: Points) -> list[tuple[float, float, float]]:
    """Rows of frequency, gain and phase in degrees at the frequencies of the phase."""
    low, high = max(LOWEST_HZ, gains[0][0]), gains[-1][0]
    return [(frequency, max(between(gains, frequency), 0.0), math.degrees(phase)) for frequency, phase in phases if low <= frequency <= high]


def fitted(rows: Sequence[tuple[float, float, float]], accepted_error: float) -> TransferFunctionResponse | None:
    try:
        return fit_transfer_function(*zip(*rows, strict=True), accepted_error=accepted_error)
    except RocketPropulsionError:
        return None


def compare(gains: Points, phases: Points, name: str, accepted_error: float = ACCEPTED) -> dict[str, Any]:
    """Differences between the halves of one table, over the stated errors."""
    chance, found, refused = random.Random(f"measured flame {name}"), [], 0
    for _ in range(DIVISIONS):
        fits = [fitted(table(gain, phase), accepted_error) for gain, phase in zip(halves(gains, chance), halves(phases, chance), strict=True)]
        refused += sum(fit is None for fit in fits)
        one, other = fits
        if one is None or other is None:
            continue
        low, high = max(one.minimum_frequency_hz, other.minimum_frequency_hz), min(one.maximum_frequency_hz, other.maximum_frequency_hz)
        for decay in DECAYS:
            for index in range(STATIONS):
                s = complex(-decay, 2.0 * math.pi * (low + (high - low) * (index + 0.5) / STATIONS))
                found.append(abs(one(s) - other(s)) / math.hypot(one.standard_error(s), other.standard_error(s)))
    return {"halves": 2 * DIVISIONS, "refused": refused, **shares(found)}


def shares(found: Sequence[float]) -> dict[str, Any]:
    if not found:
        return {"values": 0}
    return {"values": len(found), "root_mean_square": round(math.sqrt(math.fsum(value * value for value in found) / len(found)), 3),
            "below_one": round(sum(value < 1.0 for value in found) / len(found), 3),
            "below_two": round(sum(value < 2.0 for value in found) / len(found), 3), "largest": round(max(found), 2)}


def study(other: Path | None = None) -> dict[str, Any]:
    """The outcome for every table and for all together."""
    document = json.loads(DATA.read_text("utf-8"))
    tables = {f"flame B, amplitude {item['velocity_amplitude']}": (item["gain"], item["phase_rad"]) for item in document["tables"]}
    if other is not None:
        tables["burner of the ring combustor MICCA"] = complex_table(other)
    found = {name: compare(*points, name) for name, points in tables.items()}
    share = _joint(found)
    everything = {name: compare(*points, name, accepted_error=1.0) for name, points in tables.items()}
    return {"schema": 1, "divisions": DIVISIONS, "stations": STATIONS, "decays_s": list(DECAYS), "tables": found,
            "below_two": round(share, 3), "verdict": "holds" if share >= 0.9 else "too small" if share < 0.8 else "open",
            "added_after_the_result": {"why": "The library refused many halves, those with the largest misfits. Here it accepts every misfit.",
                                       "tables": everything, "below_two": round(_joint(everything), 3)}}


def _joint(found: dict[str, dict[str, Any]]) -> float:
    """Share of all values below 2."""
    values = [item for item in found.values() if item["values"]]
    return sum(item["below_two"] * item["values"] for item in values) / sum(item["values"] for item in values)


def complex_table(path: Path) -> tuple[Points, Points]:
    """Gain and unwrapped phase of a MATLAB file with ``freq`` and ``f``."""
    from scipy.io import loadmat

    found = loadmat(path)
    gains, phases, last = [], [], 0.0
    for frequency, value in zip(found["freq"][0], found["f"][0], strict=True):
        phase = math.atan2(value.imag, value.real)
        phase += 2.0 * math.pi * round((last - phase) / (2.0 * math.pi))
        last = phase
        gains.append((float(frequency), abs(complex(value))))
        phases.append((float(frequency), phase))
    return gains, phases


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--other", type=Path, help="MATLAB file with freq and f")
    arguments = parser.parse_args()
    found = study(arguments.other)
    print(json.dumps(found, indent=1))
    if arguments.write:
        RESULT.write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8", newline="\n")
        return 0
    stored = json.loads(RESULT.read_text("utf-8"))
    return int(any(stored["tables"][name] != item for name, item in found["tables"].items()))


if __name__ == "__main__":
    sys.exit(main())
