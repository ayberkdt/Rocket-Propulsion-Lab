"""Command line of the benchmarks.

    python -m benchmarks check            # function calls against the stored counts; the pipeline runs this
    python -m benchmarks count --write    # store the counts of this version
    python -m benchmarks time [--write]   # median times on this machine
    python -m benchmarks bounded 1000000  # 50-digit species records against exact ones
    python -m benchmarks overview [--write]  # start, memory, HTTP, many calculations, caches, time against error
"""

from __future__ import annotations

import argparse
import json
import sys

from . import bounded, overview, timing, work


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    for name in ("count", "time", "overview"):
        commands.add_parser(name).add_argument("--write", action="store_true")
    commands.add_parser("bounded").add_argument("states", type=int)
    chosen = parser.parse_args()
    if chosen.command == "check":
        more, less = work.compare(work.measure())
        for line in less:
            print(f"less work: {line}")
        for line in more:
            print(f"MORE WORK: {line}", file=sys.stderr)
        if more:
            print("If this is intended, run: python -m benchmarks count --write", file=sys.stderr)
            return 1
        print("No calculation does more work than stored.")
    elif chosen.command == "bounded":
        print(json.dumps(bounded.write(chosen.states), indent=1))
    else:
        module = {"count": work, "time": timing, "overview": overview}[chosen.command]
        if chosen.write:
            module.write()
        else:
            print(json.dumps(module.measure(), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
