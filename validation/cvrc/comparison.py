"""Rows of the comparison with the combustor CVRC.

One element feeds oxidizer-rich gas through a post of variable length. Interaction index, time lag and gas
temperature are fitted to every choice of two or more lengths at which the mode grows; each choice predicts
the lengths that it did not use.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from functools import cache
from itertools import combinations
from typing import Any

from rocket_propulsion.acoustics.chamber_modes import AcousticChamber, ChamberMode, chamber_modes
from rocket_propulsion.acoustics.combustion_response import (
    CombinedResponse,
    FixedFlameTemperature,
    InjectionCoupledResponse,
)
from rocket_propulsion.acoustics.gas_profile import UnburnedGas, stratified_flame
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent
from rocket_propulsion.acoustics.sensitivity import mode_derivatives
from rocket_propulsion.core.constants import MOLAR_GAS_CONSTANT_J_MOL_K
from rocket_propulsion.injection.gas_post import GasPost, gas_post_stream

from ..fitting import fit
from ..protocol import Comparison, Row

SOURCE = "../../tests/reference_data/injector_chamber_acoustics.json"
#: Hz and 1/s that weigh the same in a fit.
FREQUENCY_WEIGHT_HZ, GROWTH_WEIGHT_S = 15.0, 20.0
#: What the difference of a growth rate is related to, 1/s.
GROWTH_SCALE_S = 250.0


def measured(source: Mapping[str, Any]) -> dict[float, tuple[tuple[float, ...], tuple[float, ...]]]:
    """Frequencies and growth rates of the tests by the length of the post. No growth rate counts as zero."""
    tests: dict[float, list[tuple[float, float]]] = {}
    for test in source["cvrc_2011"]["tests"]:
        tests.setdefault(test["post_length_m"], []).append((test["frequency_hz"], test["growth_rate_s"] or 0.0))
    return {length: (tuple(f for f, _ in values), tuple(a for _, a in values)) for length, values in tests.items()}


def chamber(source: Mapping[str, Any], post_length_m: float, *, interaction_index: float, lag_s: float,
            temperature_k: float, planes: int = 14) -> tuple[AcousticChamber, CombinedResponse]:
    """The combustor with one length of the oxidizer post, and the response of its heat release."""
    case = source["cvrc_2011"]
    given, shares = case["conditions"], case["conditions"]["oxidizer_mass_fractions"]
    pressure, oxidizer, fuel = given["chamber_pressure_pa"], given["oxidizer_flow_kg_s"], given["fuel_flow_kg_s"]
    total, gamma, constant = oxidizer + fuel, given["burned_gamma"], given["burned_gas_constant_j_kg_k"]
    steam = MOLAR_GAS_CONSTANT_J_MOL_K * (shares["O2"] / 0.031998 + shares["H2O"] / 0.018015)
    hot = given["oxidizer_temperature_k"]
    dense, fast = pressure / (steam * hot), math.sqrt(given["oxidizer_gamma"] * steam * hot)
    methane = pressure / (MOLAR_GAS_CONSTANT_J_MOL_K / 0.016043 * given["fuel_temperature_k"])
    burned, speed = pressure / (constant * temperature_k), math.sqrt(gamma * constant * temperature_k)
    radius, throat, flame_m = case["chamber_radius_m"], case["throat_radius_m"], case["flame_length_m"]
    flame = stratified_flame(
        burned_density_kg_m3=burned, burned_sound_speed_m_s=speed, position_of=lambda b: flame_m * b, planes=planes,
        unburned=[UnburnedGas(oxidizer / total, dense, fast),
                  UnburnedGas(fuel / total, methane, math.sqrt(1.3 * pressure / methane))])
    nozzle = conical_convergent(throat_radius_m=throat, contraction_ratio=(radius / throat) ** 2, half_angle_deg=30.0,
                                throat_curvature_ratio=1.0, entrance_curvature_ratio=0.8)
    combustor = AcousticChamber(radius, case["chamber_length_m"], speed, burned, gamma, nozzle, flame.combustion,
                                layers=flame.layers)
    element = GasPost(1, post_length_m, math.pi * case["post_radius_m"] ** 2, dense, fast, given["oxidizer_gamma"],
                      oxidizer)
    stream = gas_post_stream(element, flow_share=oxidizer / total, chamber_area_m2=math.pi * radius ** 2,
                             burned_density_kg_m3=burned, time_lag_s=lag_s, interaction_index=interaction_index)
    return combustor, CombinedResponse((InjectionCoupledResponse((stream,)), FixedFlameTemperature(gamma)))


def mode(source: Mapping[str, Any], post_length_m: float, **parameters: Any) -> ChamberMode:
    """Least damped mode near 1L; the parameters are those of :func:`chamber`."""
    combustor, response = chamber(source, post_length_m, **parameters)
    found = chamber_modes(combustor, tangential_order=0, minimum_frequency_hz=900.0, maximum_frequency_hz=1750.0,
                          response=response)
    return max(found, key=lambda item: item.growth_rate_s)


def mean(values: Sequence[float]) -> float:
    return math.fsum(values) / len(values)


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Every choice of two or more fitted lengths, and what each predicts."""
    source, inputs = data[SOURCE], text["inputs"]
    tests, scales = measured(source), inputs["scales"]
    growing = sorted(length for length, (_, rates) in tests.items() if any(rates))
    rows: list[Row] = []
    calibrations: dict[str, Any] = {}

    def named(x: Sequence[float]) -> dict[str, float]:
        return {name: scale * item for (name, scale), item in zip(scales.items(), x, strict=True)}

    @cache
    def solve(length: float, x: tuple[float, ...]) -> ChamberMode:
        return mode(source, length, **named(x))

    for size in (2, 3, 4):
        for chosen in combinations(growing, size):
            split = "fitted to " + ", ".join(f"{1e3 * length:.1f}" for length in chosen) + " mm"

            def residuals(x: Sequence[float], chosen: Sequence[float] = chosen) -> list[float]:
                values = []
                for length in chosen:
                    found = solve(length, tuple(x))
                    values += [(found.frequency_hz - mean(tests[length][0])) / FREQUENCY_WEIGHT_HZ,
                               (found.growth_rate_s - mean(tests[length][1])) / GROWTH_WEIGHT_S]
                return values

            def slopes(x: Sequence[float], chosen: Sequence[float] = chosen) -> list[list[float]]:
                rows = []
                for length in chosen:
                    slope = mode_derivatives(lambda changed, length=length: chamber(source, length, **changed), named(x),
                                             solve(length, tuple(x))).derivatives
                    rows += [[item.frequency * scales[item.input] / FREQUENCY_WEIGHT_HZ for item in slope],
                             [item.growth_rate * scales[item.input] / GROWTH_WEIGHT_S for item in slope]]
                return rows

            result = fit(residuals, scales, [inputs["start"][name] / scale for name, scale in scales.items()],
                         text["fit"]["ranges"], slopes)
            calibrations[split] = result.record()
            if result.problem is not None:
                continue
            for length, (frequencies, rates) in tests.items():
                found, role = mode(source, length, **result.parameters), "fitted" if length in chosen else "predicted"
                for number, (frequency, rate) in enumerate(zip(frequencies, rates, strict=True), 1):
                    where = {"post_length_mm": round(1e3 * length, 1), "test": number, "group": f"{1e3 * length:.1f} mm"}
                    rows.append(Row("frequency of 1L", where, frequency, found.frequency_hz, role=role, split=split))
                    if rate:
                        rows.append(Row("growth rate of 1L", where, rate, found.growth_rate_s, role=role, split=split,
                                        scale=GROWTH_SCALE_S))
                    else:
                        calibrations[split]["growth_rate_where_none_was_seen_1_s"] = found.growth_rate_s
    return Comparison(rows, extra={"calibrations": calibrations})
