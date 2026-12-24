"""Rows of the comparison with the liner CT57 of NASA Langley.

A tube of the liner is a :class:`QuarterWaveTube`; the impedance of the surface is that of one tube over the open area.
Nothing is fitted. The source does not state the temperature of the air, which moves the resonance.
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


def surface(liner: Mapping[str, Any], gas: CavityGas, end: float, frequency_hz: float) -> complex:
    """Impedance of the liner over ``rho c``."""
    tube = QuarterWaveTube(liner["tube_diameter_m"], liner["tube_depth_m"], end, 0.0, gas)
    impedance = tube.impedance(2j * pi * frequency_hz, 0.0)
    return impedance / (gas.density_kg_m3 * gas.sound_speed_m_s * liner["open_area_fraction"])


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Rows and checks of the declared comparison."""
    measured, inputs = data["data/impedance.json"], text["inputs"]
    liner, diameter = measured["liner"], measured["liner"]["tube_diameter_m"]
    pressure, nominal_k = inputs["pressure_pa"], inputs["temperature_k"]["nominal"]
    end = orifice_effective_length(orifice_length_m=0.0, orifice_diameter_m=diameter, open_area_ratio=1.0)
    nominal = air(nominal_k, pressure, inputs["air"])
    coldest, warmest = inputs["temperature_k"]["range"]
    steps = inputs["temperature_k"]["steps"]
    variants = [(air(coldest + (warmest - coldest) * step / steps, pressure, inputs["air"]), share * diameter)
                for step, share in product(range(steps + 1), inputs["end_correction"]["range_over_diameter"])]
    rows, lossless = [], []
    for index, frequency in enumerate(measured["frequency_hz"]):
        value = surface(liner, nominal, end, frequency)
        found = [value, *(surface(liner, gas, length, frequency) for gas, length in variants)]
        thin = CavityGas(nominal.density_kg_m3, nominal.sound_speed_m_s, nominal.gamma, 1e-12, nominal.prandtl_number)
        lossless.append({"frequency_hz": frequency, "reactance": surface(liner, thin, end, frequency).imag})
        for code in CODES:
            resistance, reactance = (measured[code][name][index] for name in ("resistance", "reactance"))
            size = abs(complex(resistance, reactance))
            for name, value_measured, part in (("resistance", resistance, "real"), ("reactance", reactance, "imag")):
                values = [getattr(item, part) for item in found]
                rows.append(Row(name, {"group": code, "frequency_hz": frequency}, value_measured, values[0],
                                band=(min(values), max(values)), scale=size if name == "reactance" else None))
    between = [{"frequency_hz": frequency, **{name: measured[CODES[1]][name][index] - measured[CODES[0]][name][index]
                                              for name in ("resistance", "reactance")}}
               for index, frequency in enumerate(measured["frequency_hz"])]
    extra = {"difference_between_the_codes": between, "reactance_without_losses": lossless,
             "air": {"temperature_k": nominal_k, "sound_speed_m_s": nominal.sound_speed_m_s, "end_correction_m": end},
             "tube_radius_over_viscous_layer": [
                 {"frequency_hz": frequency, "ratio": 0.5 * diameter * (pi * frequency * nominal.density_kg_m3
                                                                         / nominal.dynamic_viscosity_pa_s) ** 0.5}
                 for frequency in (measured["frequency_hz"][0], measured["frequency_hz"][-1])]}
    return Comparison(rows, [_quarter_wave(text, measured, nominal)], extra)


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
