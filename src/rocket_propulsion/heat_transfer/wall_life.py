"""Number of firings that the wall between hot gas and coolant survives: thermal strain, thinning, creep and fatigue together.

The wall over a cooling channel is a thin strip between two ribs. In every firing it wants to grow more than the cold jacket allows, and yields; on cooling down it
yields the other way. The pressure of the coolant bends it a little inwards each time it is plastic. The strip bulges and thins in the middle until it necks and tears, or
until the strain in its thinnest place has used up its fatigue life. This is the "doghouse" failure of regeneratively cooled chambers. The equations are those that O'Donnell
and Associates derived for NASA [1]_ and extended by creep [2]_:

* plastic strain of one half cycle ``e1/2 = a d(Ti - To) - 2 Sy/E + E (a dT)^2/(12 (1 - v)^2 Sy)``, from the difference of the thermal expansion of strip and jacket, less the elastic
  part, plus the energy of the bending by the temperature drop through the strip;
* bulge of one cycle ``e1 l^2/(16 H) + e1 p (l/2)^2/(H Sy)`` from bending and shear on the yield surface, with the thickness ``2H`` and the width ``l`` of the channel; creep adds
  ``B t l^2/(4H) (p l^2/(16 H^2))^r F(r)``;
* the volume of the strip stays the same, so ``N`` cycles thin its middle by ``N d w/(l + w)`` with the width ``w`` of the rib;
* necking at the thickness ``2H exp(-q)`` with ``q = 0.2 ((Su - Sy)/Sy)^0.6``;
* fatigue and creep rupture add up linearly, with the strain of the thinnest place, which grows from cycle to cycle.

Alloys that harden under cyclic strain stop thinning. The report puts this at ``750 q^1.25`` cycles, an empirical rule from few finite-element results [1]_. If the strip has not necked by then, it
fails by fatigue. **The rule jumps:** one cycle more or less before necking decides between 90 and 800 cycles for NARloy-Z. :class:`WallLife` therefore returns both lives and says which one the
rule takes.

``validation/cooled_cylinder_life`` compares the model with 17 cylinders that NASA fired until they failed. **The life is not predictive:** 7 of 16 lie within a factor of three. The order of the
cylinders is mostly right, and none lived shorter than half the calculated life.

References
----------
.. [1] NASA-CR-165585. J. S. Porowski and others, "Development of a Simplified Procedure for Thrust Chamber Life Prediction", 1981, Eqs. (13)-(57) and Appendix A,
       https://ntrs.nasa.gov/citations/19820013379
.. [2] NASA-CR-168261. M. Badlani and others, "Development of a Simplified Procedure for Rocket Engine Thrust Chamber Life Prediction with Creep", 1983, Eqs. (1)-(35),
       https://ntrs.nasa.gov/citations/19840011404
.. [3] NASA-CR-134806. J. J. Esposito and R. F. Zabora, "Thrust Chamber Life Prediction, Volume I: Mechanical and Physical Properties of High Performance Rocket Nozzle Materials", 1975,
       https://ntrs.nasa.gov/citations/19750021165
"""

from __future__ import annotations

import json
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from itertools import pairwise
from math import exp, inf, log, sqrt
from typing import Any, Literal

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.model_registry import model_metadata
from rocket_propulsion.core.validation import numeric_range_guard, real

__all__ = ["CHAMBER_METALS", "WALL_LIFE_METADATA", "ChamberMetal", "CreepLaw", "WallLife", "WallStrip", "chamber_metal", "strip_life", "wall_life"]

WALL_LIFE_METADATA = model_metadata("wall-life")

#: Strength at the end of the cycle is taken at this temperature; the tables of [3]_ give there the 46 and 9 ksi (copper) and the 55 and 30 ksi (NARloy-Z) of [1]_.
END_OF_CYCLE_K = 130.0
_KSI_PA, _MSI_PA, _INCH_M = 6.894757293168361e6, 6.894757293168361e9, 0.0254
#: Factor of the creep deflection of a clamped strip over the creep exponent, Table I of [2]_.
_CREEP_SHAPE = ((1.0, 0.250), (2.0, 0.206), (3.0, 0.170), (4.0, 0.148), (5.0, 0.133), (6.0, 0.122), (7.0, 0.114), (8.0, 0.105), (9.0, 0.100), (10.0, 0.093))
#: Longest life that is calculated cycle by cycle.
_MOST_CYCLES = 200_000

CHAMBER_METALS = ("amzirc_half_hard", "narloy_z", "ofhc_copper")


def _kelvin(fahrenheit: float) -> float:
    return (fahrenheit + 459.67) / 1.8


def _between(points: Sequence[tuple[float, float]], at: float, *, logarithmic: bool = False) -> float:
    """Straight line between neighbouring points, in logarithms if asked for. Beyond the table its first or last line goes on; the callers limit how far."""
    k = min(max(bisect_right([x for x, _ in points], at), 1), len(points) - 1)
    (x0, y0), (x1, y1) = points[k - 1], points[k]
    if logarithmic:
        return exp(log(y0) + (log(at) - log(x0)) / (log(x1) - log(x0)) * (log(y1) - log(y0)))
    return y0 + (at - x0) / (x1 - x0) * (y1 - y0)


@dataclass(frozen=True, slots=True)
class CreepLaw:
    """Creep of the wall metal at its hot temperature.

    Attributes
    ----------
    exponent : float
        ``r`` in ``rate = B s^r``, 1 to 20.
    rate_at_unit_stress_1_h : float
        ``B`` per hour for a stress in ksi, the units of the report.
    rupture : tuple of (hours, ksi)
        Time to rupture over the stress, falling.
    """

    exponent: float
    rate_at_unit_stress_1_h: float
    rupture: tuple[tuple[float, float], ...] = ()


@dataclass(frozen=True, slots=True)
class ChamberMetal:
    """Tables of a wall metal in SI units [3]_.

    Attributes
    ----------
    key, name : str
    poisson_ratio, thermal_conductivity_w_m_k : float
    yield_strength, ultimate_strength, modulus, expansion : tuple of (temperature in K, value)
        Pa, and the thermal strain from 294 K.
    fatigue : tuple of (cycles, strain range)
        Cycles to failure of specimens.
    source : str
    """

    key: str
    name: str
    poisson_ratio: float
    thermal_conductivity_w_m_k: float
    yield_strength: tuple[tuple[float, float], ...]
    ultimate_strength: tuple[tuple[float, float], ...]
    modulus: tuple[tuple[float, float], ...]
    expansion: tuple[tuple[float, float], ...]
    fatigue: tuple[tuple[float, float], ...]
    source: str

    def at(self, table: Literal["yield_strength", "ultimate_strength", "modulus", "expansion"], temperature_k: float) -> float:
        """Value of a table; outside its temperatures the end value holds up to 20 K beyond, then the request is refused."""
        points: tuple[tuple[float, float], ...] = getattr(self, table)
        temperature = real(temperature_k, "temperature_k")
        low, high = points[0][0], points[-1][0]
        # The tables end between 755 and 811 K. Copper loses strength steadily there, and the last line is followed for 60 K at most.
        reach = 20.0 if temperature < low else 60.0
        if not low - reach <= temperature <= high + reach:
            raise DomainError(f"{self.name}: no {table.replace('_', ' ')} at {temperature:.0f} K; the table covers {low:.0f} to {high:.0f} K.", code="outside_property_table",
                              field="temperature_k", details={"lowest_k": low, "highest_k": high})
        return _between(points, temperature) if temperature >= low else points[0][1]


@lru_cache(maxsize=8)
def chamber_metal(key: str) -> ChamberMetal:
    """Tables of one of :data:`CHAMBER_METALS` [3]_.

    Raises
    ------
    InputError
        For an unknown key.
    """
    stored: dict[str, Any] = json.loads(files(__package__).joinpath("data", "chamber_metals.json").read_text("utf-8"))
    if key not in stored["metals"]:
        raise InputError("Unknown wall metal.", field="wall_metal", details={"supported": list(CHAMBER_METALS)})
    metal = stored["metals"][key]

    def table(points: Sequence[Sequence[float]], factor: float) -> tuple[tuple[float, float], ...]:
        return tuple((_kelvin(x), y * factor) for x, y in points)

    return ChamberMetal(key, metal["name"], metal["poisson_ratio"], metal["thermal_conductivity_w_m_k"], table(metal["yield"], _KSI_PA), table(metal["ultimate"], _KSI_PA),
                        table(metal["modulus"], _MSI_PA), table(stored["expansion"]["points"], 0.01),
                        tuple((float(n), 0.01 * e) for n, e in metal["fatigue"]["points"]), f"{stored['source']['key']}, {metal['locator']}")


@dataclass(frozen=True, slots=True)
class WallStrip:
    """Wall between two ribs, and the difference of the pressures on it.

    Attributes
    ----------
    channel_width_m, rib_width_m, thickness_m : float
        ``l``, ``w`` and ``2H``: width of the channel and of the rib beside it, and the thickness between channel and hot gas.
    pressure_difference_pa : float
        Coolant less hot gas.
    """

    channel_width_m: float
    rib_width_m: float
    thickness_m: float
    pressure_difference_pa: float


@dataclass(frozen=True, slots=True)
class WallLife:
    """Life of a wall strip.

    Attributes
    ----------
    cycles : float
        Life by the rule of [1]_: necking if it comes before thinning stops, fatigue otherwise.
    mode : {"necking", "fatigue"}
    cycles_to_necking, cycles_to_fatigue : float
        Both if every cycle thins the strip like the first.
    cycles_if_thinning_stops : float
        Fatigue and creep rupture when the strip stops thinning after ``thinning_stops_after``; infinite if the strain lies below the fatigue table.
    thinning_stops_after : float
    plastic_strain_per_cycle, average_strain_range : float
        ``e1`` of a whole cycle, and the range of the thermal strain that the jacket forbids.
    strain_range_first, strain_range_last : float
        Effective strain range of the thinnest place in the first cycle, and in the last one of the life above.
    bulge_per_cycle_m, thinning_per_cycle_m, critical_thickness_m : float
    creep_share : float
        Share of creep rupture in the damage of the life above.
    warnings : tuple of WarningMessage
    """

    cycles: float
    mode: Literal["necking", "fatigue"]
    cycles_to_necking: float
    cycles_to_fatigue: float
    cycles_if_thinning_stops: float
    thinning_stops_after: float
    plastic_strain_per_cycle: float
    average_strain_range: float
    strain_range_first: float
    strain_range_last: float
    bulge_per_cycle_m: float
    thinning_per_cycle_m: float
    critical_thickness_m: float
    creep_share: float
    warnings: tuple[WarningMessage, ...]


def _fatigue_life(table: Sequence[tuple[float, float]], strain_range: float) -> float:
    """Cycles to failure at a strain range, between the points in logarithms; the first and last line are followed by a factor of two in cycles, then infinite or refused."""
    cycles = [n for n, _ in table]
    ranges = [(e, n) for n, e in reversed(table)]
    if strain_range <= 0.0:
        return inf
    found = _between(ranges, strain_range, logarithmic=True)
    if found > 2.0 * cycles[-1]:
        return inf
    return found


def _strain_of_thinnest_place(average: float, hardening: float, smallest: float, largest: float) -> float:
    """Effective strain range where the strip is thinnest, for a thickness that changes linearly along it (Eqs. 48-55 of [1]_)."""
    ratio = largest / smallest
    if ratio <= 1.0 + 1e-12:
        hoop = average
    else:
        power = (hardening - 1.0) / hardening
        hoop = average * power * (ratio - 1.0) / (ratio ** power - 1.0)
    return 2.0 / sqrt(3.0) * sqrt(hoop * hoop + hoop * average + average * average)


def strip_life(strip: WallStrip, *, thermal_strain_range: float, plastic_strain_per_cycle: float, bending_yield_pa: float, hardening: float, fatigue: Sequence[tuple[float, float]],
               hot_time_s: float = 0.0, creep: CreepLaw | None = None) -> WallLife:
    """Life from strains and strengths that are known already [1]_ [2]_.

    :func:`wall_life` calculates these from temperatures and a metal. This function is for stated values, such as the examples of the reports.

    Parameters
    ----------
    strip : WallStrip
    thermal_strain_range : float
        Range of ``a (Ti - To)`` in a cycle, the average strain range of the strip.
    plastic_strain_per_cycle : float
        ``e1``, both halves of the cycle.
    bending_yield_pa : float
        Yield strength that resists the pressure.
    hardening : float
        ``q``, the strain at which the strip necks, between 0 and 1.
    fatigue : sequence of (cycles, strain range)
        Rising cycles, falling strain ranges.
    hot_time_s : float, default 0
        Time at full temperature per cycle, for creep.
    creep : CreepLaw, optional

    References
    ----------
    .. [1] NASA-CR-165585, Eqs. (13)-(57), https://ntrs.nasa.gov/citations/19820013379
    .. [2] NASA-CR-168261, Eqs. (16)-(35), https://ntrs.nasa.gov/citations/19840011404
    """
    width, rib, thickness = (_positive(value, name) for value, name in (
        (strip.channel_width_m, "channel_width_m"), (strip.rib_width_m, "rib_width_m"), (strip.thickness_m, "thickness_m")))
    pressure, strength = real(strip.pressure_difference_pa, "pressure_difference_pa"), _positive(bending_yield_pa, "bending_yield_pa")
    average, plastic = _positive(thermal_strain_range, "thermal_strain_range"), real(plastic_strain_per_cycle, "plastic_strain_per_cycle")
    if not 0.0 < real(hardening, "hardening") < 1.0:
        raise DomainError("The strain at necking must lie between 0 and 1.", field="hardening")
    for name, value in (("pressure_difference_pa", pressure), ("plastic_strain_per_cycle", plastic), ("hot_time_s", real(hot_time_s, "hot_time_s"))):
        if value < 0.0:
            raise DomainError(f"{name} must not be negative.", field=name)
    points = [(real(n, "fatigue"), real(e, "fatigue")) for n, e in fatigue]
    if len(points) < 2 or any(b[0] <= a[0] or b[1] >= a[1] or a[1] <= 0.0 or b[1] <= 0.0 or a[0] <= 0.0 for a, b in pairwise(points)):
        raise DomainError("The fatigue table needs rising cycles and falling strain ranges.", field="fatigue")
    half = 0.5 * thickness
    bending = pressure * width * width / (12.0 * half * half)
    if bending >= strength:
        raise DomainError("The pressure alone bends the strip beyond its yield strength.", code="strip_yields_under_pressure", field="pressure_difference_pa",
                          details={"moment_over_yield_moment": bending / strength})
    bulge = plastic * width * width / (16.0 * half) + plastic * pressure * (0.5 * width) ** 2 / (half * strength)
    rupture: list[tuple[float, float]] = []
    if creep is not None and hot_time_s > 0.0:
        exponent = real(creep.exponent, "exponent")
        if not 1.0 <= exponent <= 20.0:
            raise DomainError("The creep exponent must lie between 1 and 20.", field="exponent")
        if real(creep.rate_at_unit_stress_1_h, "rate_at_unit_stress_1_h") < 0.0:
            raise DomainError("The creep rate must not be negative.", field="rate_at_unit_stress_1_h")
        rupture = [(real(s, "rupture"), real(t, "rupture")) for t, s in reversed(creep.rupture)]
        if len(rupture) == 1 or any(b[0] <= a[0] or b[1] >= a[1] or a[0] <= 0.0 or b[1] <= 0.0 for a, b in pairwise(rupture)):
            raise DomainError("The rupture table needs rising times and falling stresses, two rows at least.", field="rupture")
        shape = _between(_CREEP_SHAPE, min(exponent, 10.0))
        stress = pressure * width * width / (16.0 * half * half) / _KSI_PA
        bulge += creep.rate_at_unit_stress_1_h * hot_time_s / 3600.0 * width * width / (4.0 * half) * stress ** exponent * shape
    thinning = bulge * rib / (width + rib)
    critical = thickness * exp(-hardening)
    necking = (thickness - critical) / thinning if thinning > 0.0 else inf
    stop = 750.0 * hardening ** 1.25
    beyond_table = False

    def damage(cycle: float) -> tuple[float, float, float]:
        """Damage of one cycle by fatigue and by creep rupture, and the strain range, after a number of thinning cycles."""
        nonlocal beyond_table
        smallest = thickness - cycle * thinning
        largest = thickness + cycle * bulge * width * rib / (width + rib) ** 2
        effective = _strain_of_thinnest_place(average, hardening, smallest, largest)
        life = _fatigue_life(points, effective)
        ruptured = 0.0
        if rupture:
            # A clamped strip at mid span; the steady creep stress is 0.8 of the elastic one for the exponents of these alloys, Eq. (33) of [2]_.
            arm = width + 0.5 * rib
            stress = 0.8 * pressure * arm * arm / (4.0 * smallest * smallest) / _KSI_PA
            ruptured = hot_time_s / 3600.0 / _between(rupture, stress, logarithmic=True)
            beyond_table = beyond_table or not rupture[0][0] <= stress <= rupture[-1][0]
        return 1.0 / life, ruptured, effective

    def until_failure(last_thinning: float) -> tuple[float, float, float]:
        """Cycles until the damage is one if the strip thins during the first ``last_thinning`` cycles; share of creep and last strain range."""
        used = creeping = 0.0
        cycle, strain = 0, 0.0
        while cycle < _MOST_CYCLES:
            thinned = min(float(cycle + 1), last_thinning)
            if thickness - thinned * thinning <= 0.02 * thickness:
                return float(cycle), creeping / used if used else 0.0, strain
            fatigued, ruptured, strain = damage(thinned)
            each = fatigued + ruptured
            if thinned >= last_thinning:
                # From here on every cycle is the same.
                if each <= 0.0:
                    return inf, 0.0, strain
                rest = (1.0 - used) / each
                return cycle + rest, (creeping + rest * ruptured), strain
            if used + each >= 1.0:
                share = (1.0 - used) / each
                return cycle + share, creeping + share * ruptured, strain
            used, creeping, cycle = used + each, creeping + ruptured, cycle + 1
        return inf, 0.0, strain

    going_on, share_on, strain_on = until_failure(inf)
    stopping, share_stop, strain_stop = until_failure(float(int(stop)))
    warnings = [WarningMessage("life_not_predictive", "Of 16 cylinders that NASA fired until they failed, 7 lived between a third and three times the calculated life; measured over calculated lies between "
                               "0.5 and 18. Use the number to compare designs of one metal, not as a life.", "warning", "thickness_m")]
    if necking <= stop:
        cycles, mode, share, last = min(necking, going_on), ("necking" if necking <= going_on else "fatigue"), share_on, strain_on
        if necking < going_on:
            last = damage(necking)[2]
    else:
        cycles, mode, share, last = stopping, "fatigue", share_stop, strain_stop
    if 0.5 * stop <= necking <= 2.0 * stop:
        warnings.append(WarningMessage("rule_jumps_here", "Necking and the end of thinning come at about the same number of cycles, where the rule of the report jumps from one life to the other. Take the smaller "
                                       "one.", "warning", "thickness_m"))
    if beyond_table:
        warnings.append(WarningMessage("rupture_beyond_table", "The stress of the strip leaves the rupture table before it fails. The first or last line of the table is followed there.", "warning",
                                       "rupture"))
    return WallLife(cycles, mode, necking, going_on, stopping, stop, plastic, average, damage(0.0)[2], last, bulge, thinning, critical, share,  # type: ignore[arg-type]
                    tuple(warnings))


def _positive(value: float, label: str) -> float:
    number = real(value, label)
    if number <= 0.0:
        raise DomainError(f"{label} must be positive.", field=label)
    return number


@numeric_range_guard("hot_side_temperature_k")
def wall_life(strip: WallStrip, metal: ChamberMetal, *, hot_side_temperature_k: float, temperature_drop_k: float, jacket_temperature_k: float,
              cold_strip_temperature_k: float = 33.0, cold_jacket_temperature_k: float = 33.0, hot_time_s: float = 0.0, creep: CreepLaw | None = None) -> WallLife:
    """Life of the wall between coolant and hot gas from its temperatures [1]_ [2]_.

    Parameters
    ----------
    strip : WallStrip
    metal : ChamberMetal
        From :func:`chamber_metal`, or with tables of your own.
    hot_side_temperature_k, temperature_drop_k : float
        Largest temperature on the side of the gas, and the drop through the strip at that moment.
    jacket_temperature_k : float
        Temperature of the outer wall at that moment.
    cold_strip_temperature_k, cold_jacket_temperature_k : float, default 33 K
        Mean temperatures at the moment when the strip is coldest against the jacket. During the chill-down or after shut-down it can be colder.
    hot_time_s : float, default 0
        Time at full temperature in one cycle; needed for creep.
    creep : CreepLaw, optional

    Returns
    -------
    WallLife

    Raises
    ------
    DomainError
        Outside the property tables, for a strip that yields under the pressure alone, or if the jacket never strains the strip beyond its elastic limit
        (``no_plastic_strain``).

    References
    ----------
    .. [1] NASA-CR-165585, Eqs. (21)-(29) and Appendix A, https://ntrs.nasa.gov/citations/19820013379
    .. [2] NASA-CR-168261, Eqs. (1)-(3), https://ntrs.nasa.gov/citations/19840011404
    """
    hot, drop = _positive(hot_side_temperature_k, "hot_side_temperature_k"), real(temperature_drop_k, "temperature_drop_k")
    if not 0.0 <= drop < hot:
        raise DomainError("The temperature drop must be at least zero and smaller than the temperature.", field="temperature_drop_k")
    mean = hot - 0.5 * drop
    cold = real(cold_strip_temperature_k, "cold_strip_temperature_k")

    def grown(temperature: float) -> float:
        return metal.at("expansion", temperature)

    thermal = (grown(mean) - grown(real(jacket_temperature_k, "jacket_temperature_k"))) - (grown(cold) - grown(real(cold_jacket_temperature_k, "cold_jacket_temperature_k")))
    modulus = 0.5 * (metal.at("modulus", min(mean, metal.modulus[-1][0] + 60.0)) + metal.at("modulus", cold))
    end = metal.at("yield_strength", END_OF_CYCLE_K)
    strength = 0.5 * (metal.at("yield_strength", mean) + end)
    elastic = 2.0 * strength / modulus
    if thermal <= elastic:
        raise DomainError("The jacket does not strain the strip beyond its elastic limit; this failure does not occur.", code="no_plastic_strain", field="hot_side_temperature_k",
                          details={"thermal_strain_range": thermal, "elastic_strain_range": elastic})
    slope = (grown(mean + 0.5 * drop) - grown(mean - 0.5 * drop)) if drop > 0.0 and mean + 0.5 * drop <= metal.expansion[-1][0] + 60.0 else 0.0
    bent = modulus * slope ** 2 / (12.0 * (1.0 - metal.poisson_ratio) ** 2 * strength)
    hardening = 0.2 * ((metal.at("ultimate_strength", END_OF_CYCLE_K) - end) / end) ** 0.6
    return strip_life(strip, thermal_strain_range=thermal, plastic_strain_per_cycle=2.0 * (thermal - elastic + bent), bending_yield_pa=strength, hardening=hardening,
                      fatigue=metal.fatigue, hot_time_s=hot_time_s, creep=creep)
