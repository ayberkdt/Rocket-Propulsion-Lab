"""Answer of coaxial flames to pressure: predictions, measurements and the decision.

    PYTHONPATH=src python -m research.r6_coaxial_response.study register   # done once, before the results were read
    PYTHONPATH=src python -m research.r6_coaxial_response.study run
    PYTHONPATH=src python -m research.r6_coaxial_response.study check
"""

from __future__ import annotations

import argparse
import cmath
import json
import sys
from collections.abc import Mapping
from dataclasses import replace
from functools import cache
from math import degrees
from pathlib import Path
from typing import Any

from rocket_propulsion.acoustics.chamber_modes import chamber_modes, follow_mode
from rocket_propulsion.api import acoustics_routes
from rocket_propulsion.core.records import text_digest
from rocket_propulsion.injection.coaxial_flame import CoaxialElement
from rocket_propulsion.injection.injected_state import InjectedState, injected_state
from validation.bkd.comparison import request

from .model import answer, element_flame

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REGISTRATION, RESULT = HERE / "registration.json", HERE / "result.json"
FILES = ("research/r6_coaxial_response/declaration.json", "research/r6_coaxial_response/registration.json",
         "research/r6_coaxial_response/data/load_points.json", "research/r6_coaxial_response/data/measured.json",
         "research/r6_coaxial_response/model.py", "research/r6_coaxial_response/study.py",
         "src/rocket_propulsion/injection/coaxial_flame.py", "src/rocket_propulsion/acoustics/chamber_modes.py")


def _read(name: str) -> dict[str, Any]:
    return json.loads((HERE / name).read_text("utf-8"))


def _element(shape: Mapping[str, float]) -> CoaxialElement:
    outer = 1e-3 * shape["fuel_annulus_diameter_mm"]
    return CoaxialElement(1e-3 * shape["post_exit_diameter_mm"], outer - 2e-3 * shape["fuel_gap_mm"], outer)


def _fuel(load: Mapping[str, Any], element: CoaxialElement, oxygen: InjectedState) -> InjectedState:
    """Fuel at the printed temperature, or at the one that the printed momentum flux ratio asks for."""
    name, pressure = load["fluid"], oxygen.pressure_pa
    if "fuel_temperature_k" in load:
        return injected_state(name, temperature_k=load["fuel_temperature_k"], pressure_pa=pressure)
    wanted = oxygen.density_kg_m3 * (element.inner_area_m2 / (load["mixture_ratio"] * element.outer_area_m2)) ** 2 / load[
        "momentum_flux_ratio"]
    low, high = 40.0, 400.0
    for _ in range(60):
        middle = 0.5 * (low + high)
        dense = injected_state(name, temperature_k=middle, pressure_pa=pressure).density_kg_m3 > wanted
        low, high = (middle, high) if dense else (low, middle)
    return injected_state(name, temperature_k=low, pressure_pa=pressure)


def predict(shape: Mapping[str, float], load: Mapping[str, Any]) -> dict[str, float]:
    """Length and answer of the flame of one load point."""
    pressure = 1e5 * load["chamber_pressure_bar"]
    oxygen = injected_state("oxygen", temperature_k=load["oxygen_temperature_k"], pressure_pa=pressure)
    element = _element(shape)
    fuel = _fuel(load, element, oxygen)
    flame = element_flame(element, oxygen, fuel, oxygen_flow_kg_s=load["oxygen_flow_kg_s"] / shape["count"],
                          mixture_ratio=load["mixture_ratio"])
    found = answer(flame, fuel, "CH4" if load["fluid"] == "methane" else "H2", pressure_pa=pressure, frequency_hz=load["frequency_hz"])
    return {"gain": round(abs(found.whole), 4), "phase_deg": round(degrees(cmath.phase(found.whole)), 3),
            "outer_compressibility": round(found.outer_compressibility, 4),
            "flame_compressibility": round(found.flame_compressibility, 4), "angle_rad": round(found.theta, 1),
            "length_mm": round(1e3 * flame.length_m, 1), "fuel_temperature_k": round(fuel.temperature_k, 1)}


@cache
def needed_gain(pressure_bar: float, mixture_ratio: float, fuel_temperature_k: float, length_m: float) -> float:
    """Gain in phase at which the first tangential mode of BKD neither grows nor decays."""
    source = json.loads((ROOT / "tests/reference_data/injector_chamber_acoustics.json").read_text("utf-8"))
    choice = {"gas_profile": "layered", "combustion_distribution": "uniform", "combustion_length_m": length_m}
    asked = {**request(source, "LP4", 1, choice), "chamber_pressure_pa": 1e5 * pressure_bar, "oxidizer_fuel_ratio": mixture_ratio,
             "fuel_temperature_k": fuel_temperature_k}
    chamber = acoustics_routes._problem(asked).bare
    mode = next(item for item in chamber_modes(chamber, tangential_order=1, minimum_frequency_hz=7900.0, maximum_frequency_hz=13800.0)
                if item.name == "1T")
    before, gain = (0.0, mode.growth_rate_s), 0.0
    while gain < 4.0:
        gain = round(gain + 0.05, 10)
        root = follow_mode(chamber, mode, response=lambda s, gain=gain: complex(gain))
        mode = replace(mode, frequency_hz=root.imag / 6.283185307179586, growth_rate_s=root.real)
        if before[1] < 0.0 <= root.real:
            return before[0] - before[1] * (gain - before[0]) / (root.real - before[1])
        before = (gain, root.real)
    raise RuntimeError("1T does not grow up to a gain of 4.")


def predictions() -> dict[str, Any]:
    loads = _read("data/load_points.json")
    bkn = {name: predict(loads["bkn"]["element"], load) for name, load in loads["bkn"]["points"].items()}
    bkd = {}
    for name, load in loads["bkd"]["points"].items():
        found = predict(loads["bkd"]["element"], load)
        needed = needed_gain(load["chamber_pressure_bar"], load["mixture_ratio"], load["fuel_temperature_k"], 1e-3 * found["length_mm"])
        bkd[name] = {**found, "needed_gain": round(needed, 4), "gain_over_needed": round(found["gain"] / needed, 4)}
    return {"BKN": bkn, "BKD": bkd}


def register() -> None:
    if REGISTRATION.exists():
        sys.exit("The predictions are registered already.")
    text = {"about": "Predictions of the declaration, committed before the results of MARTIN-2025-BKN-FTF were read.",
            "written_on": "2026-12-26", "predictions": predictions()}
    REGISTRATION.write_text(json.dumps(text, indent=1) + "\n", encoding="utf-8", newline="\n")


def decide(registered: Mapping[str, Any], measured: Mapping[str, Any]) -> dict[str, Any]:
    """The three rules of the declaration; a rule without any measured value is not tested."""
    bkn = registered["BKN"]
    loads = _read("data/load_points.json")["bkn"]["points"]

    def holds(good: list[bool]) -> bool | None:
        return None if not good else sum(good) >= 5 * len(good) / 6

    phases = {name: (item["phase_deg"] - bkn[name]["phase_deg"] + 180.0) % 360.0 - 180.0
              for name, item in measured["bkn"].items() if item["phase_deg"] is not None}
    ratios = {name: bkn[name]["gain"] / item["gain"] for name, item in measured["bkn"].items() if item["gain"] is not None}
    # Not part of the declaration: the phase at 1L that follows from the time lags that the source prints for all six points.
    lags = {name: -0.36 * loads[name]["frequency_hz"] * item["time_lag_ms"] for name, item in measured["bkn"].items()}
    order = sorted(registered["BKD"], key=lambda name: registered["BKD"][name]["gain_over_needed"])
    ranks = [{"stable": 0, "semi-unstable": 1, "unstable": 2}[measured["bkd"][name]] for name in order]
    held = {"BKN phase": holds([abs(value) <= 45.0 for value in phases.values()]),
            "BKN gain": holds([1 / 1.5 <= value <= 1.5 for value in ratios.values()]), "BKD order": ranks == sorted(ranks)}
    tested = [value for value in held.values() if value is not None]
    return {"phase_difference_deg": {name: round(value, 1) for name, value in phases.items()},
            "phase_from_printed_time_lag_deg": {name: round(value, 1) for name, value in lags.items()},
            "gain_over_measured": {name: round(value, 3) for name, value in ratios.items()},
            "bkd_order": [f"{name} ({measured['bkd'][name]})" for name in order], "held": held,
            "outcome": "supported" if all(value is True for value in held.values()) else "refuted" if not any(tested) else "partly"}


def digests() -> dict[str, str]:
    return {name: text_digest(ROOT / name) for name in FILES}


def run() -> dict[str, Any]:
    registered = _read("registration.json")["predictions"]
    return {"digests": digests(), "registered_again": predictions() == registered, **decide(registered, _read("data/measured.json"))}


def problems() -> list[str]:
    if not RESULT.exists():
        return ["r6_coaxial_response has not been calculated"]
    stored = json.loads(RESULT.read_text("utf-8"))
    found = [f"{name} has changed since the calculation" for name, value in digests().items() if stored["digests"][name] != value]
    if not found and {key: stored[key] for key in stored if key not in ("digests", "registered_again")} != decide(
            _read("registration.json")["predictions"], _read("data/measured.json")):
        found.append("the stored decision does not follow from the stored numbers")
    return found


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m research.r6_coaxial_response.study", description=(__doc__ or "").splitlines()[0])
    parser.add_argument("command", choices=("register", "run", "check"))
    command = parser.parse_args().command
    if command == "register":
        register()
    elif command == "run":
        RESULT.write_text(json.dumps(run(), indent=1) + "\n", encoding="utf-8", newline="\n")
        print(RESULT.read_text("utf-8"))
    else:
        found = problems()
        print("\n".join(found) if found else "Declaration, code and result agree.")
        sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
