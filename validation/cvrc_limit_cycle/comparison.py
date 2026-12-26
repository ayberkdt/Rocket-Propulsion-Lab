"""Rows of the comparison with the limit cycles of the combustor CVRC.

The first mode grows with its measured rate. Its harmonics are damped and detuned as the chamber model of the case ``cvrc`` says. Second-order gas dynamics then gives the amplitude at which the growth ends.

In the third calculation the burning rate cannot become negative, so the response of the flame falls once its change exceeds the mean rate (Dowling [1]_).

References
----------
.. [1] DOWLING-1997. A. P. Dowling, "Nonlinear self-excited oscillations of a ducted flame", Journal of Fluid Mechanics 346, 271-290, 1997, https://doi.org/10.1017/S0022112097006484
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from rocket_propulsion.acoustics.chamber_modes import ChamberMode, chamber_modes
from rocket_propulsion.acoustics.limit_cycle import longitudinal_limit_cycle
from rocket_propulsion.acoustics.triggering import (
    LongitudinalModes,
    oscillation_branch,
    tabulated_change,
)
from rocket_propulsion.core.errors import ConvergenceError

from ..cvrc.comparison import chamber
from ..protocol import Comparison, Row

SOURCE = "../../tests/reference_data/injector_chamber_acoustics.json"
#: Shares of the linear response for which the growth rate is calculated.
SHARES = (1.0, 0.97, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1)


def modes(source: Mapping[str, Any], post_length_m: float, count: int, parameters: Mapping[str, float]) -> list[ChamberMode]:
    """Modes 1L, 2L, ... of the chamber: the first near its measured frequency, each other one next to a multiple of it."""
    combustor, response = chamber(source, post_length_m, **parameters)
    found = chamber_modes(combustor, tangential_order=0, minimum_frequency_hz=900.0, maximum_frequency_hz=(count + 0.5) * 1400.0, response=response)
    first = max((mode for mode in found if mode.frequency_hz < 1750.0), key=lambda mode: mode.growth_rate_s)
    return [first, *(min(found, key=lambda mode, n=n: abs(mode.frequency_hz - n * first.frequency_hz)) for n in range(2, count + 1))]


def clipped(change: float) -> float:
    """First harmonic of a sinusoidal burning rate that cannot become negative, over that without this limit, for a change ``change`` times the mean."""
    return 1.0 if change <= 1.0 else 2.0 / math.pi * (math.asin(1.0 / change) + math.sqrt(1.0 - 1.0 / change ** 2) / change)


def change_with_share(share: float) -> float:
    """Change of the burning rate at which :func:`clipped` has a value."""
    low, high = 1.0, 2.0 / share
    for _ in range(80):
        middle = 0.5 * (low + high)
        low, high = (middle, high) if clipped(middle) > share else (low, middle)
    return 0.5 * (low + high)


def saturation(source: Mapping[str, Any], post_length_m: float, parameters: Mapping[str, float]) -> tuple[list[float], list[float], list[float], float]:
    """Amplitudes at the injector, and what growth rate and frequency of the first mode gain there; and the size of the linear response."""
    amplitudes, growth, frequency, size = [0.0], [0.0], [0.0], 0.0
    start = None
    for share in SHARES:
        combustor, response = chamber(source, post_length_m, **{**parameters, "interaction_index": share * parameters["interaction_index"]})
        found = chamber_modes(combustor, tangential_order=0, minimum_frequency_hz=900.0, maximum_frequency_hz=1750.0, response=response)
        if not found:
            # So strongly damped that the search leaves it out; far beyond every limit cycle.
            break
        mode = max(found, key=lambda item: item.growth_rate_s)
        size = abs(response.parts[0](2j * math.pi * mode.frequency_hz)) / share
        if start is None:
            start = mode
        amplitudes.append(change_with_share(share) / size if share < 1.0 else 1.0 / size)
        growth.append(mode.growth_rate_s - start.growth_rate_s)
        frequency.append(mode.frequency_hz - start.frequency_hz)
    return amplitudes, growth, frequency, 1.0 / amplitudes[1]


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Amplitude of the first mode at the pressure sensor for every test with a growth rate."""
    source, inputs = data[SOURCE], text["inputs"]
    case = source["cvrc_2011"]
    mean, gamma = case["conditions"]["chamber_pressure_pa"], case["conditions"]["burned_gamma"]
    seen = math.cos(math.pi * inputs["sensor_m"] / case["chamber_length_m"])
    rows, chains = [], {}
    met = {"measured growth rate": 0, "measured growth rate, burning rate not below zero": 0}
    counted = 0
    for number, test in enumerate(case["tests"], 1):
        if test["growth_rate_s"] is None:
            continue
        length, measured = test["post_length_m"], 1e3 * test["limit_cycle_kpa"]
        found = modes(source, length, inputs["modes"], inputs["parameters"])
        offsets = [mode.frequency_hz - n * found[0].frequency_hz for n, mode in enumerate(found, 1)]
        chains[f"{1e3 * length:.1f} mm, row {number}"] = {"growth_rates_1_s": [mode.growth_rate_s for mode in found], "frequencies_hz": [mode.frequency_hz for mode in found]}
        answers = []
        for model, rate in (("measured growth rate", test["growth_rate_s"]), ("calculated growth rate", found[0].growth_rate_s)):
            try:
                cycle = longitudinal_limit_cycle(growth_rates_s=[rate, *(mode.growth_rate_s for mode in found[1:])], frequency_offsets_hz=offsets, fundamental_frequency_hz=test["frequency_hz"], gamma=gamma)
                computed = mean * seen * cycle.amplitudes[0]
            except ConvergenceError:
                computed = math.nan
            answers.append((model, computed))
        # The burning rate cannot become negative.
        amplitudes, growth, frequency, size = saturation(source, length, inputs["parameters"])
        system = LongitudinalModes((test["growth_rate_s"], *(mode.growth_rate_s for mode in found[1:])), test["frequency_hz"], gamma, tuple(offsets), tabulated_change(amplitudes, growth, frequency))
        steady = [item.amplitudes[0] for item in oscillation_branch(system, largest_amplitude=min(1.0, amplitudes[-1])).at(test["growth_rate_s"]) if item.stable]
        answers.append(("measured growth rate, burning rate not below zero", mean * seen * steady[0] if steady else math.nan))
        chains[f"{1e3 * length:.1f} mm, row {number}"].update({"response_of_the_burning_rate": size, "amplitudes": amplitudes, "gain_of_the_growth_rate_1_s": growth})
        counted += 1
        for model, computed in answers:
            good = math.isfinite(computed) and computed > 0.0
            if model in met:
                met[model] += good and abs(math.log(computed / measured)) <= math.log(inputs["limit_factor"])
            if good:
                rows.append(Row("limit-cycle amplitude of 1L", {"post_length_mm": round(1e3 * length, 1), "row": number, "model": model, "group": f"{1e3 * length:.1f} mm"}, measured, computed))
            else:
                chains[f"{1e3 * length:.1f} mm, row {number}"][f"no limit cycle with the {model}"] = True
    limits = {model: {"factor": inputs["limit_factor"], "tests": counted, "within_the_factor": within, "needed": inputs["needed"], "holds": within >= inputs["needed"]} for model, within in met.items()}
    return Comparison(rows, extra={"modes": chains, "declared_limit": limits})
