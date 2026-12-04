"""Build the single-phase transport tables from NIST Chemistry WebBook exports."""

from __future__ import annotations

import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path
from time import sleep
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "src/rocket_propulsion/thermodynamics/real_fluids/data/wall_transport.json"
HOLDOUT = ROOT / "tests/reference_data/wall_transport_nist_holdout.json"
ENDPOINT = "https://webbook.nist.gov/cgi/fluid.cgi"
FLUIDS = {
    "water": ("C7732185", "liquid", 280, 370, 2),
    "nitrogen": ("C7727379", "vapor", 250, 500, 10),
    "argon": ("C7440371", "vapor", 250, 500, 10),
    "carbon_dioxide": ("C124389", "vapor", 280, 500, 5),
    "ethane": ("C74840", "vapor", 280, 500, 5),
}
PRESSURES_MPA = (0.1, 0.25, 0.5, 1.0, 2.0)
WATER_PRESSURES_MPA = (0.095, *PRESSURES_MPA)
DENSE_GAS_PRESSURES_MPA = (0.1, 0.2, 0.25, 0.375, 0.5, 0.625, 0.875, 1.0, 1.25, 1.75, 2.0)
HOLDOUT_PRESSURES_MPA = (0.175, 0.75, 1.5)
FIELDS = (
    "Density (kg/m3)", "Enthalpy (kJ/kg)", "Cp (J/g*K)", "Viscosity (Pa*s)",
    "Therm. Cond. (W/m*K)", "Sound Spd. (m/s)",
)
SCALES = (1.0, 1000.0, 1000.0, 1.0, 1.0, 1.0)


def download(cas: str, phase: str, pressure_mpa: float, start: int, stop: int, step: int) -> tuple[list, dict]:
    url = ENDPOINT + "?" + urlencode({
        "Action": "Data", "Wide": "on", "ID": cas, "Type": "IsoBar", "Digits": 12,
        "P": pressure_mpa, "TLow": start, "THigh": stop, "TInc": step, "RefState": "DEF",
        "TUnit": "K", "PUnit": "MPa", "DUnit": "kg/m3", "HUnit": "kJ/kg",
        "WUnit": "m/s", "VisUnit": "Pa*s", "STUnit": "N/m",
    })
    request = Request(url, headers={"User-Agent": "WallTransportReference/1.0"})
    sleep(0.3)
    with urlopen(request, timeout=20) as response:
        raw = response.read()
    table = list(csv.DictReader(raw.decode("utf-8").splitlines(), delimiter="\t"))
    if [float(row["Temperature (K)"]) for row in table] != list(range(start, stop + 1, step)):
        raise ValueError(f"Unexpected temperature grid for {cas} at {pressure_mpa:g} MPa.")
    if any(float(row["Pressure (MPa)"]) != pressure_mpa or row["Phase"] != phase for row in table):
        raise ValueError(f"Unexpected pressure or phase for {cas} at {pressure_mpa:g} MPa.")
    values = [[float(row[field]) * scale for field, scale in zip(FIELDS, SCALES, strict=True)] for row in table]
    return values, {"url": url, "sha256": sha256(raw).hexdigest()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    catalog = {"schema_version": 1, "fluids": {}}
    holdout = {"schema_version": 1, "cases": []}
    for name, (cas, phase, start, stop, step) in FLUIDS.items():
        if name == "water":
            pressures = WATER_PRESSURES_MPA
            holdout_pressures = (0.0975, *HOLDOUT_PRESSURES_MPA)
        else:
            pressures = DENSE_GAS_PRESSURES_MPA if name in ("carbon_dioxide", "ethane") else PRESSURES_MPA
            holdout_pressures = HOLDOUT_PRESSURES_MPA
        tables = [download(cas, phase, pressure, start, stop, step) for pressure in pressures]
        catalog["fluids"][name] = {
            "cas": cas, "phase": phase, "temperature_k": list(range(start, stop + 1, step)),
            "pressure_pa": [pressure * 1e6 for pressure in pressures],
            "values": [values for values, _ in tables], "sources": [source for _, source in tables],
        }
        for pressure in holdout_pressures:
            start_test = start + step // 2
            stride = max(1, (stop - start) // (5 * step)) * step
            stop_test = start_test + (stop - start_test) // stride * stride
            values, source = download(cas, phase, pressure, start_test, stop_test, stride)
            holdout["cases"].extend({
                "fluid": name, "temperature_k": temperature, "pressure_pa": pressure * 1e6,
                "values": properties, "source": source,
            } for temperature, properties in zip(range(start_test, stop_test + 1, stride), values, strict=True))
        print(f"Downloaded and checked {name}", flush=True)

    for path, data in ((DESTINATION, catalog), (HOLDOUT, holdout)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
