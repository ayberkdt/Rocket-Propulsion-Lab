"""Rows of the comparison with the limit cycles of the combustor CVRC.

The first mode grows with its measured rate. Its harmonics are damped and detuned as the chamber model of the case ``cvrc`` says. Second-order gas dynamics then gives the amplitude at which the growth ends.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from rocket_propulsion.acoustics.chamber_modes import ChamberMode, chamber_modes
from rocket_propulsion.acoustics.limit_cycle import longitudinal_limit_cycle
from rocket_propulsion.core.errors import ConvergenceError

from ..cvrc.comparison import chamber
from ..protocol import Comparison, Row

SOURCE = "../../tests/reference_data/injector_chamber_acoustics.json"


def modes(source: Mapping[str, Any], post_length_m: float, count: int, parameters: Mapping[str, float]) -> list[ChamberMode]:
    """Modes 1L, 2L, ... of the chamber: the first near its measured frequency, each other one next to a multiple of it."""
    combustor, response = chamber(source, post_length_m, **parameters)
    found = chamber_modes(combustor, tangential_order=0, minimum_frequency_hz=900.0, maximum_frequency_hz=(count + 0.5) * 1400.0, response=response)
    first = max((mode for mode in found if mode.frequency_hz < 1750.0), key=lambda mode: mode.growth_rate_s)
    return [first, *(min(found, key=lambda mode, n=n: abs(mode.frequency_hz - n * first.frequency_hz)) for n in range(2, count + 1))]


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Amplitude of the first mode at the pressure sensor for every test with a growth rate."""
    source, inputs = data[SOURCE], text["inputs"]
    case = source["cvrc_2011"]
    mean, gamma = case["conditions"]["chamber_pressure_pa"], case["conditions"]["burned_gamma"]
    seen = math.cos(math.pi * inputs["sensor_m"] / case["chamber_length_m"])
    rows, chains, met, counted = [], {}, 0, 0
    for number, test in enumerate(case["tests"], 1):
        if test["growth_rate_s"] is None:
            continue
        length, measured = test["post_length_m"], 1e3 * test["limit_cycle_kpa"]
        found = modes(source, length, inputs["modes"], inputs["parameters"])
        offsets = [mode.frequency_hz - n * found[0].frequency_hz for n, mode in enumerate(found, 1)]
        chains[f"{1e3 * length:.1f} mm, row {number}"] = {"growth_rates_1_s": [mode.growth_rate_s for mode in found], "frequencies_hz": [mode.frequency_hz for mode in found]}
        for model, growth in (("measured growth rate", test["growth_rate_s"]), ("calculated growth rate", found[0].growth_rate_s)):
            try:
                cycle = longitudinal_limit_cycle(growth_rates_s=[growth, *(mode.growth_rate_s for mode in found[1:])], frequency_offsets_hz=offsets, fundamental_frequency_hz=test["frequency_hz"], gamma=gamma)
                computed = mean * seen * cycle.amplitudes[0]
            except ConvergenceError:
                computed = math.nan
            if model == "measured growth rate":
                counted += 1
                met += math.isfinite(computed) and computed > 0.0 and abs(math.log(computed / measured)) <= math.log(inputs["limit_factor"])
            if math.isfinite(computed):
                rows.append(Row("limit-cycle amplitude of 1L", {"post_length_mm": round(1e3 * length, 1), "row": number, "model": model, "group": f"{1e3 * length:.1f} mm"}, measured, computed))
            else:
                chains[f"{1e3 * length:.1f} mm, row {number}"][f"no limit cycle with the {model}"] = True
    return Comparison(rows, extra={"modes": chains, "declared_limit": {"factor": inputs["limit_factor"], "tests": counted, "within_the_factor": met, "needed": inputs["needed"], "holds": met >= inputs["needed"]}})
