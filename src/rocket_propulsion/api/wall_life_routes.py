"""HTTP route for the life of a cooled chamber wall under repeated firings.

The handler translates JSON to :mod:`rocket_propulsion.heat_transfer.wall_life`, which documents the equations and their sources; ``docs/WALL_LIFE.md``
shows how far they were from 17 fired cylinders. The answer is strict JSON.
"""

from __future__ import annotations

from typing import Any

from rocket_propulsion.api.acoustics_routes import _table
from rocket_propulsion.api.aero_routes import _clean, _linspace, _number, _positive, _text
from rocket_propulsion.core.errors import DomainError, InputError, fields_named
from rocket_propulsion.core.validation import numeric_range_guard
from rocket_propulsion.heat_transfer.wall_life import (
    CHAMBER_METALS,
    CreepLaw,
    WallLife,
    WallStrip,
    chamber_metal,
    wall_life,
)

#: The report counts stress in ksi.
_KSI_PA = 6894757.293168
_STATED_STRESS_PA = 1.0e8


def _creep(payload: dict[str, Any]) -> CreepLaw | None:
    """Creep law of a request, or nothing without a rate."""
    rate, exponent = _number(payload, "creep_rate_at_100_mpa_1_h", 0.0), _number(payload, "creep_exponent", 6.65)
    if rate < 0.0:
        raise InputError("A creep rate must not be negative.", field="creep_rate_at_100_mpa_1_h")
    rupture: tuple[tuple[float, float], ...] = ()
    if payload.get("rupture_table"):
        hours, stresses = _table(payload, "rupture_table", ("hours", "stress_pa"))
        rupture = tuple(zip(hours, (stress / _KSI_PA for stress in stresses)))
    if rate == 0.0 and not rupture:
        return None
    return CreepLaw(exponent, rate * (_KSI_PA / _STATED_STRESS_PA) ** exponent, rupture)


@numeric_range_guard("strip_thickness_m")
def wall_life_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Firings that the strip between a cooling channel and the hot gas survives, by necking or by fatigue [1]_, [2]_.

    Parameters
    ----------
    payload : dict
        wall_metal : {"narloy_z", "ofhc_copper", "amzirc_half_hard"}, default "narloy_z"
        channel_width_m, rib_width_m, strip_thickness_m : float, default 1.69e-3, 1.27e-3, 0.89e-3
        pressure_difference_pa : float, default 3.8e6
            Coolant less hot gas.
        hot_side_temperature_k, temperature_drop_k, jacket_temperature_k : float, default 800, 130, 330
            Largest temperature on the side of the gas, the drop through the strip, and the outer wall at that moment.
        cold_strip_temperature_k, cold_jacket_temperature_k : float, default 33, 33
            At the coldest moment of a cycle.
        hot_time_s : float, default 0
            Time at full temperature in one firing, in which the wall creeps.
        creep_rate_at_100_mpa_1_h, creep_exponent : float, default 0, 6.65
            Steady rate at 100 MPa and the temperature of the wall, and its power of the stress. A rate of zero leaves the creep out.
        rupture_table : list of [hours, stress_pa], optional
            Time to rupture, rising, over the stress. Without it creep adds to the bulge but not to the damage.

    Returns
    -------
    dict
        ``life``, and ``curve`` with the life of all three metals over the temperature of the hot side. Creep belongs to one metal at one temperature,
        so the curve leaves it out.

    References
    ----------
    .. [1] NASA-CR-165585. https://ntrs.nasa.gov/citations/19820013379
    .. [2] NASA-CR-168261. https://ntrs.nasa.gov/citations/19840011404
    """
    metal = chamber_metal(_text(payload, "wall_metal", "narloy_z"))
    strip = WallStrip(_positive(payload, "channel_width_m", 1.69e-3), _positive(payload, "rib_width_m", 1.27e-3), _positive(payload, "strip_thickness_m", 0.89e-3),
                      _positive(payload, "pressure_difference_pa", 3.8e6))
    hot, drop, jacket = _positive(payload, "hot_side_temperature_k", 800.0), _number(payload, "temperature_drop_k", 130.0), _positive(payload, "jacket_temperature_k", 330.0)
    cold, cold_jacket = _positive(payload, "cold_strip_temperature_k", 33.0), _positive(payload, "cold_jacket_temperature_k", 33.0)
    hot_time, creep = _number(payload, "hot_time_s", 0.0), _creep(payload)

    def life_of(key: str, temperature: float, hot_time_s: float = 0.0, law: CreepLaw | None = None) -> WallLife:
        return wall_life(strip, chamber_metal(key), hot_side_temperature_k=temperature, temperature_drop_k=drop, jacket_temperature_k=jacket, cold_strip_temperature_k=cold,
                         cold_jacket_temperature_k=cold_jacket, hot_time_s=hot_time_s, creep=law)

    with fields_named({"exponent": "creep_exponent", "rate_at_unit_stress_1_h": "creep_rate_at_100_mpa_1_h", "rupture": "rupture_table"}):
        life = life_of(metal.key, hot, hot_time, creep)
    curve = []
    for temperature in _linspace(max(hot - 250.0, 1.2 * drop + 50.0), hot + 50.0, 25):
        row: dict[str, float | None] = {"hot_side_temperature_k": temperature}
        for key in CHAMBER_METALS:
            try:
                row[key] = life_of(key, temperature).cycles
            except DomainError:
                row[key] = None
        curve.append(row)
    return _clean({"metal": metal.name, "life": life, "curve": curve, "warnings": list(life.warnings)})


WALL_LIFE_ROUTES = {"/api/v1/wall-life": wall_life_route}
