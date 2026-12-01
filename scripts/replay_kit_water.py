"""Replay local KIT telemetry files through the same contract as the workbench."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from rocket_propulsion.api.routes import dispatch_calculation


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path, help="JSON request with replay settings and optional data")
    parser.add_argument("--csv", type=Path, help="Canonical telemetry CSV when the scenario omits data")
    parser.add_argument("--output", type=Path, help="Write the report to this file instead of stdout")
    args = parser.parse_args()
    request = json.loads(args.scenario.read_text(encoding="utf-8-sig"))
    if not isinstance(request, dict):
        parser.error("The scenario must be a JSON object.")
    if args.csv is not None:
        if {"samples", "telemetry_csv"} & request.keys():
            parser.error("The scenario already contains telemetry.")
        request["telemetry_csv"] = args.csv.read_text(encoding="utf-8-sig")
    report = dispatch_calculation("/api/v1/kit-water-replay", request)
    encoded = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if args.output is None:
        print(encoded, end="")
    else:
        args.output.write_text(encoded, encoding="utf-8")


if __name__ == "__main__":
    main()
