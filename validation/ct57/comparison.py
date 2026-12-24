"""Rows of the comparison with the liner CT57 of NASA Langley.

A tube of the liner is a :class:`QuarterWaveTube`; the impedance of the surface is that of one tube over the open area.
The first two splits fit nothing; the third fits the depth of the tubes to one value. The source does not state the
temperature of the air, which moves the resonance.
"""

from __future__ import annotations

from collections.abc import Mapping
from itertools import product
from math import pi
from typing import Any

from rocket_propulsion.acoustics.absorbers import CavityGas, QuarterWaveTube
from rocket_propulsion.thermochemistry.combustion_instability import orifice_effective_length

from ..air import air
from ..protocol import Check, Comparison, Row

CODES = ("2D-FEM", "Q3D-FEM")
#: Frequency next to the resonance, where the reactance fixes the depth.
FITTED_HZ = 1000


def surface(liner: Mapping[str, Any], gas: CavityGas, end: float, frequency_hz: float) -> complex:
    """Impedance of the liner over ``rho c``."""
    tube = QuarterWaveTube(liner["tube_diameter_m"], liner["tube_depth_m"], end, 0.0, gas)
    impedance = tube.impedance(2j * pi * frequency_hz, 0.0)
    return impedance / (gas.density_kg_m3 * gas.sound_speed_m_s * liner["open_area_fraction"])


def fitted_depth(liner: Mapping[str, Any], gas: CavityGas, end: float, frequency_hz: float, reactance: float) -> float:
    """Depth between half and all of the printed one that gives the measured reactance below the antiresonance."""
    low, high = 0.5 * liner["tube_depth_m"], liner["tube_depth_m"]
    for _ in range(60):
        middle = 0.5 * (low + high)
        if surface({**liner, "tube_depth_m": middle}, gas, end, frequency_hz).imag > reactance:
            high = middle
        else:
            low = middle
    return 0.5 * (low + high)


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Rows and checks of the declared comparison."""
    measured, inputs = data["data/impedance.json"], text["inputs"]
    printed = measured["liner"]
    nominal = air(inputs["temperature_k"]["nominal"], inputs["pressure_pa"], inputs["air"])
    rows, depths, curves = [], {}, {}
    for split, liner in (("dimensions of 2005", printed), ("dimensions printed later", measured["liner_printed_later"]),
                         ("depth from 1000 Hz", printed)):
        states = _states(inputs, liner["tube_diameter_m"])
        for code in CODES:
            liners = [liner] * len(states)
            if split.startswith("depth"):
                index = measured["frequency_hz"].index(FITTED_HZ)
                liners = [{**liner, "tube_depth_m": fitted_depth(liner, gas, end, FITTED_HZ, measured[code]["reactance"][index])}
                          for gas, end in states]
                found = [item["tube_depth_m"] for item in liners]
                depths[code] = {"nominal": found[0], "smallest": min(found), "largest": max(found)}
            rows += _rows(measured, code, split, [(item, *state) for item, state in zip(liners, states, strict=True)])
            curves.setdefault(split, _curve(liners[0], *states[0]))
    index_of = enumerate(measured["frequency_hz"])
    end = _states(inputs, printed["tube_diameter_m"])[0][1]
    thin = CavityGas(nominal.density_kg_m3, nominal.sound_speed_m_s, nominal.gamma, 1e-12, nominal.prandtl_number)
    extra = {
        "fitted_depth_m": depths, "curves": curves,
        "difference_between_the_codes": [
            {"frequency_hz": frequency, **{name: measured[CODES[1]][name][index] - measured[CODES[0]][name][index]
                                           for name in ("resistance", "reactance")}} for index, frequency in index_of],
        "reactance_without_losses": [{"frequency_hz": frequency, "reactance": surface(printed, thin, end, frequency).imag}
                                     for frequency in measured["frequency_hz"]],
        "air": {"temperature_k": inputs["temperature_k"]["nominal"], "sound_speed_m_s": nominal.sound_speed_m_s,
                "end_correction_m": end},
        "tube_radius_over_viscous_layer": [
            {"frequency_hz": frequency, "ratio": 0.5 * printed["tube_diameter_m"] * (
                pi * frequency * nominal.density_kg_m3 / nominal.dynamic_viscosity_pa_s) ** 0.5}
            for frequency in (measured["frequency_hz"][0], measured["frequency_hz"][-1])]}
    return Comparison(rows, [_quarter_wave(text, measured, nominal)], extra)


def _curve(liner: Mapping[str, Any], gas: CavityGas, end: float) -> dict[str, list[float]]:
    """Impedance between the measured frequencies, for the figure."""
    frequencies = [float(value) for value in range(500, 3001, 50)]
    values = [surface(liner, gas, end, frequency) for frequency in frequencies]
    return {"frequency_hz": frequencies, "resistance": [value.real for value in values],
            "reactance": [value.imag for value in values]}


def _states(inputs: Mapping[str, Any], diameter: float) -> list[tuple[CavityGas, float]]:
    """Air and end correction: the nominal pair first, then the grid of the band."""
    coldest, warmest = inputs["temperature_k"]["range"]
    steps, pressure = inputs["temperature_k"]["steps"], inputs["pressure_pa"]
    end = orifice_effective_length(orifice_length_m=0.0, orifice_diameter_m=diameter, open_area_ratio=1.0)
    return [(air(inputs["temperature_k"]["nominal"], pressure, inputs["air"]), end), *(
        (air(coldest + (warmest - coldest) * step / steps, pressure, inputs["air"]), share * diameter)
        for step, share in product(range(steps + 1), inputs["end_correction"]["range_over_diameter"]))]


def _rows(measured: Mapping[str, Any], code: str, split: str,
          variants: list[tuple[Mapping[str, Any], CavityGas, float]]) -> list[Row]:
    rows = []
    for index, frequency in enumerate(measured["frequency_hz"]):
        found = [surface(liner, gas, end, frequency) for liner, gas, end in variants]
        resistance, reactance = (measured[code][name][index] for name in ("resistance", "reactance"))
        size = abs(complex(resistance, reactance))
        for name, value, part in (("resistance", resistance, "real"), ("reactance", reactance, "imag")):
            values = [getattr(item, part) for item in found]
            fitted = split.startswith("depth") and name == "reactance" and frequency == FITTED_HZ
            rows.append(Row(name, {"group": code, "frequency_hz": frequency}, value, values[0], band=(min(values), max(values)),
                            role="fitted" if fitted else "predicted", split=split, scale=size if name == "reactance" else None))
    return rows


def _quarter_wave(text: Mapping[str, Any], measured: Mapping[str, Any], gas: CavityGas) -> Check:
    """The reactance must pass through zero near the quarter wave of the printed depth."""
    frequencies, found = measured["frequency_hz"], []
    for code in CODES:
        values = measured[code]["reactance"]
        index = next(k for k in range(1, len(values)) if values[k] > 0.0 or (values[k] == 0.0 and values[k - 1] < 0.0))
        share = -values[index - 1] / (values[index] - values[index - 1])
        zero = frequencies[index - 1] + share * (frequencies[index] - frequencies[index - 1])
        found.append(zero * 4.0 * measured["liner"]["tube_depth_m"] / gas.sound_speed_m_s - 1.0)
    limit = text["data_checks"]["quarter_wave"]
    return Check("zero of the reactance against the quarter wave of the depth", all(abs(value) < limit for value in found),
                 ", ".join(f"{code} {value:+.3f}" for code, value in zip(CODES, found, strict=True)) + f"; limit {limit}")
