"""Rows of the comparison with the absorber ring of DLR in cold air.

Two inputs are not stated by the source: the sound speed and the distance between the two end plates. The first
follows from the frequency of 1T without absorbers, the second from the frequency of 1T- at one tube length. Everything
else is predicted. The choice of that tube length is varied.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping
from functools import cache
from math import exp, log, pi, sqrt
from typing import Any

from rocket_propulsion.acoustics.absorbers import AbsorberRing, CavityGas, QuarterWaveTube
from rocket_propulsion.acoustics.chamber_modes import AcousticChamber, chamber_modes
from rocket_propulsion.thermochemistry.combustion_instability import (
    orifice_effective_length,
    transverse_eigenvalue,
)

from ..air import air, temperature_for
from ..protocol import Check, Comparison, Row

ORDERS = {"1T": 1, "2T": 2, "1R": 0, "3T": 3}
VARIANTS = ("nominal", "no end correction", "end correction of a single hole", "ring at the face plate")


@cache
def modes(radius: float, spacing: float, at_plate: bool, gas: CavityGas, tube: tuple[float, float, float, int],
          order: int, highest_hz: float) -> tuple[tuple[float, float], ...]:
    """Frequency and decay rate of every mode that the ring takes part in; ``tube`` is diameter, length, end, count.

    A mode with a pressure node at the ring does not feel it and has no loss in this model.
    """
    diameter, length, end, count = tube
    rings = (AbsorberRing(QuarterWaveTube(diameter, length, end, 0.0, gas), count,
                          0.5 * (diameter if at_plate else spacing), diameter),)
    chamber = AcousticChamber(radius, spacing, gas.sound_speed_m_s, gas.density_kg_m3, gas.gamma, None, (), rings)
    found = chamber_modes(chamber, tangential_order=order, minimum_frequency_hz=300.0, maximum_frequency_hz=highest_hz,
                          damping_window=0.2)
    return tuple((mode.frequency_hz, -mode.growth_rate_s) for mode in found if mode.growth_rate_s < -1e-3)


class Rig:
    """The experiment with one choice of what the source does not state."""

    def __init__(self, text: Mapping[str, Any], data: Mapping[str, Any], sound_speed: float, end: float,
                 at_plate: bool = False) -> None:
        self.text = text["inputs"]
        self.experiment = data["experiment"]
        self.radius = 0.5 * self.experiment["chamber_diameter_m"]
        self.temperature = temperature_for(sound_speed, self.text["pressure_pa"], self.text["air"])
        self.gas = air(self.temperature, self.text["pressure_pa"], self.text["air"])
        self.end = end
        self.at_plate = at_plate
        self.spacing = 0.0

    def mode(self, name: str, length: float) -> tuple[float, float]:
        """Frequency and decay rate of a mode such as ``1T-`` for a tube length over the chamber radius."""
        order, kind = ORDERS[name[:2]], name[2]
        if length == 0.0:
            index = 2 if order == 0 else 1  # the first radial order of nu = 0 is the uniform pressure
            return transverse_eigenvalue(order, index) * self.gas.sound_speed_m_s / (2.0 * pi * self.radius), 0.0
        tube = (self.experiment["absorber_diameter_m"], length * self.radius, self.end, self.experiment["absorber_count"])
        found = modes(self.radius, self.spacing, self.at_plate, self.gas, tube, order, self.text["highest_frequency_hz"])
        return found[0 if kind == "-" else 1]

    def fit_spacing(self, length: float, frequency_hz: float) -> None:
        """Distance of the end plates that gives the measured frequency of 1T- at one tube length."""

        def excess(value: float) -> float:
            self.spacing = exp(value)
            return self.mode("1T-", length)[0] - frequency_hz

        low, high = (log(value) for value in self.text["spacing_range_m"])
        below, above = excess(low), excess(high)
        if below > 0.0 or above < 0.0:
            raise ValueError(f"No distance of the plates gives {frequency_hz} Hz at {length}.")
        for _ in range(100):
            # Secant in the bracket; the older end counts half (Illinois), so that both ends move.
            point = (low * above - high * below) / (above - below)
            value = excess(point)
            if abs(value) < 1e-9 * frequency_hz or high - low < 1e-13:
                return
            if value > 0.0:
                high, above, below = point, value, 0.5 * below
            else:
                low, below, above = point, value, 0.5 * above
        raise ValueError("The distance of the plates was not found.")


def _end_corrections(text: Mapping[str, Any], data: Mapping[str, Any]) -> tuple[float, float, float]:
    """Nominal, smallest and largest added length at the mouth of a tube."""
    diameter = data["experiment"]["absorber_diameter_m"]
    smallest, largest = text["inputs"]["end_correction"]["range_over_diameter"]
    nominal = orifice_effective_length(orifice_length_m=0.0, orifice_diameter_m=diameter, open_area_ratio=1.0)
    return nominal, smallest * diameter, largest * diameter


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Rows and checks of the declared comparison."""
    measured = data["data/measurements.json"]
    frequencies = {name: {length: value for length, value in items} for name, items in measured["frequencies_hz"].items()}
    decays = {name: {length: value for length, value in items} for name, items in measured["decay_rates_1_s"].items()}
    radius = 0.5 * measured["experiment"]["chamber_diameter_m"]
    sound_speed = frequencies["1T-"][0.0] * 2.0 * pi * radius / transverse_eigenvalue(1, 1)
    ends = _end_corrections(text, measured)
    reading = measured["reading"]["error"]
    rows: list[Row] = []
    fits, excess = {}, {}
    for length in text["splits_at_length"]:
        rigs = [Rig(text, measured, sound_speed, end) for end in ends] + [Rig(text, measured, sound_speed, ends[0], True)]
        for rig in rigs:
            rig.fit_spacing(length, frequencies["1T-"][length])
        split = f"plates from {length:.2f}"
        fits[split] = {name: rig.spacing for name, rig in zip(VARIANTS, rigs, strict=True)}
        rows += _frequency_rows(rigs, frequencies, measured["spectrum_peaks_hz"], length, split)
        rows += _decay_rows(rigs, decays, frequencies, split)
        excess[split] = _excess(rigs[0], decays, frequencies)
    extra = _identifiability(text, measured, sound_speed, ends[0], frequencies["1T-"], reading["frequency_hz"])
    extra["spacing_m"] = fits
    extra["decay_beyond_the_chamber_alone"] = excess
    rig = Rig(text, measured, sound_speed, ends[0])
    extra["air"] = {"sound_speed_m_s": sound_speed, "temperature_k": rig.temperature, "end_corrections_m": list(ends)}
    checks = [Check("frequencies without absorbers against the cylinder", all(
        abs(frequencies[name][0.0] / rig.mode(name, 0.0)[0] - 1.0) < text["data_checks"]["cylinder"] for name in ("2T-", "1R-")),
        ", ".join(f"{name[:2]} {frequencies[name][0.0] / rig.mode(name, 0.0)[0] - 1.0:+.4f}" for name in ("2T-", "1R-"))
        + f"; limit {text['data_checks']['cylinder']}"),
        Check("temperature that belongs to the sound speed", text["data_checks"]["temperature_k"][0] < rig.temperature
              < text["data_checks"]["temperature_k"][1], f"{rig.temperature:.1f} K for {sound_speed:.1f} m/s")]
    return Comparison(rows, checks, extra)


def _band(values: list[float]) -> tuple[float, float]:
    return min(values), max(values)


def _solutions(rigs: list[Rig], name: str, length: float) -> list[tuple[float, float]]:
    """Mode of every variant. A ring at the plate also drives the longitudinal modes, which have the azimuthal order of
    the radial ones; there the order by frequency does not name a radial mode, so this variant is left out."""
    return [rig.mode(name, length) for rig in rigs if not (rig.at_plate and ORDERS[name[:2]] == 0)]


def _frequency_rows(rigs: list[Rig], frequencies: Mapping[str, Mapping[float, float]],
                    peaks: Mapping[str, Mapping[str, float]], fitted: float, split: str) -> list[Row]:
    rows = []
    for name, points in frequencies.items():
        for length, value in points.items():
            computed = [frequency for frequency, _ in _solutions(rigs, name, length)]
            role = "fitted" if name == "1T-" and length in (0.0, fitted) else "predicted"
            rows.append(Row("frequency", {"mode": name, "group": name, "length_over_radius": length}, value, computed[0],
                            band=_band(computed), role=role, split=split))
    for length, found in peaks.items():
        for name, value in found.items():
            computed = [frequency for frequency, _ in _solutions(rigs, name, float(length))]
            rows.append(Row("frequency", {"mode": name, "group": "peaks of the spectra", "length_over_radius": float(length)},
                            value, computed[0], band=_band(computed), split=split))
    return rows


def _decay_rows(rigs: list[Rig], decays: Mapping[str, Mapping[float, float]], frequencies: Mapping[str, Mapping[float, float]],
                split: str) -> list[Row]:
    """Decay rates; the loss of the chamber without tubes is not in the model and widens the band."""
    rows = []
    for series, points in decays.items():
        name, plates = series[:3], "thin" if "thin" in series else "thick"
        bare_name = f"{name[:2]}-"
        bare = decays[f"{bare_name} thin plates" if plates == "thin" else bare_name][0.0]
        for length, value in points.items():
            if length == 0.0:  # an input of the band
                continue
            found = _solutions(rigs, name, length)
            # The loss in the layers at the walls grows with the root of the frequency.
            upper = [decay + bare * sqrt(frequency / frequencies[bare_name][0.0]) for frequency, decay in found]
            rows.append(Row("decay_rate", {"mode": name, "group": f"{name} {plates} plates", "length_over_radius": length},
                            value, found[0][1], band=(min(decay for _, decay in found), max(upper)), split=split))
    return rows


def _excess(rig: Rig, decays: Mapping[str, Mapping[float, float]], frequencies: Mapping[str, Mapping[float, float]],
            ) -> list[dict[str, Any]]:
    """What the tubes add to the measured decay, divided by the computed decay of the nominal variant."""
    found = []
    for series, points in decays.items():
        name, bare_name = series[:3], f"{series[:2]}-"
        bare = decays[f"{bare_name} thin plates" if "thin" in series else bare_name][0.0]
        for length, value in points.items():
            if length > 0.0:
                frequency, computed = rig.mode(name, length)
                added = value - bare * sqrt(frequency / frequencies[bare_name][0.0])
                found.append({"series": series, "length_over_radius": length, "measured_1_s": added,
                              "computed_1_s": computed, "ratio": added / computed})
    return found


def _identifiability(text: Mapping[str, Any], data: Mapping[str, Any], sound_speed: float, end: float,
                     points: Mapping[float, float], reading: float) -> dict[str, Any]:
    """Spacing from every single length, and how far the reading error moves it."""
    fitted = []
    for length, value in points.items():
        if length < text["shortest_length_for_a_fit"]:
            continue
        rig = Rig(text, data, sound_speed, end)
        rig.fit_spacing(length, value)
        spacing, step = rig.spacing, 0.01
        rig.spacing = spacing * (1.0 + step)
        slope = (rig.mode("1T-", length)[0] - value) / step
        fitted.append({"length_over_radius": length, "spacing_m": spacing, "hz_per_unit_change": slope,
                       "relative_error_from_reading": reading / slope})
    values = [item["spacing_m"] for item in fitted]
    return {"spacing_from_each_length": fitted,
            "spacing_summary_m": {"smallest": min(values), "median": statistics.median(values), "largest": max(values)}}
