"""Cooled wall as a table for programs that compute stresses and temperatures in three dimensions.

A finite-element model of a channel section needs the geometry of the section, and on both sides a film coefficient with the temperature that belongs to it.
:func:`cooled_wall_table` writes them for every station of a cooling calculation as comma-separated text with the units in the names of the columns. The body itself
comes from :mod:`rocket_propulsion.geometry.step_export`.
"""

from __future__ import annotations

from math import cos, pi, radians

from rocket_propulsion.core.errors import DomainError, InputError

from .regen_chamber import ChannelProfile, CoolingChannels, RegenChamberResult

__all__ = ["COLUMNS", "cooled_wall_table"]

#: Columns of the table and what they hold.
COLUMNS = {
    "x_m": "axial position",
    "radius_m": "radius of the gas side of the wall",
    "hot_wall_thickness_m": "metal between gas and channel",
    "channel_width_m": "width of a channel at its hot side",
    "channel_height_m": "height of a channel",
    "channel_count": "number of channels around the wall",
    "land_width_m": "metal between two channels at their hot side",
    "gas_film_coefficient_w_m2_k": "on the gas side of the wall, with the next column",
    "adiabatic_wall_temperature_k": "temperature of the gas for the film coefficient",
    "radiative_heat_flux_w_m2": "added to the heat of the gas film",
    "coolant_film_coefficient_w_m2_k": "on all wetted sides of a channel, with the next column",
    "coolant_temperature_k": "bulk temperature of the coolant",
    "coolant_pressure_pa": "static pressure of the coolant",
    "heat_flux_w_m2": "into the gas side, as calculated, to compare with",
    "hot_wall_temperature_k": "as calculated, to compare with",
    "cold_wall_temperature_k": "as calculated, to compare with",
}


def cooled_wall_table(result: RegenChamberResult, channels: CoolingChannels | ChannelProfile) -> str:
    """Geometry and thermal boundary conditions of a cooled wall as comma-separated text.

    Parameters
    ----------
    result : RegenChamberResult
        Of :func:`~rocket_propulsion.heat_transfer.regen_chamber.solve_regen_chamber`.
    channels : CoolingChannels or ChannelProfile
        The channels that the result was calculated with.

    Returns
    -------
    str
        One line for every station with rising ``x``, numbers with all their digits.

    Raises
    ------
    DomainError
        If the channels are not those of the result.
    """
    if not isinstance(result, RegenChamberResult) or not isinstance(channels, (CoolingChannels, ChannelProfile)):
        raise InputError("The table needs a cooling result and its channels.", field="channels")
    lines = [",".join(COLUMNS)]
    for item in sorted(result.stations, key=lambda station: station.x_m):
        if isinstance(channels, ChannelProfile):
            width, height, thickness = channels.geometry_at(item.x_m)
            count = channels.count_at(item.x_m)
        else:
            width, height, thickness, count = channels.width_m, channels.height_m, channels.hot_wall_thickness_m, channels.count
        if max(abs(width - item.channel_width_m), abs(height - item.channel_height_m), abs(thickness - item.hot_wall_thickness_m)) > 1e-9 * height:
            raise DomainError(f"At x = {item.x_m:.6g} m the result belongs to other channels.", field="channels")
        land = 2.0 * pi * (item.radius_m + thickness) * cos(radians(channels.helix_angle_deg)) / count - width
        lines.append(",".join(repr(value) for value in (
            item.x_m + 0.0, item.radius_m, thickness, width, height, count, land, item.gas_side_coefficient_w_m2_k, item.adiabatic_wall_temperature_k,
            item.radiative_heat_flux_w_m2, item.coolant_side_coefficient_w_m2_k, item.coolant_temperature_k, item.coolant_pressure_pa,
            item.heat_flux_w_m2, item.hot_wall_temperature_k, item.cold_wall_temperature_k)))
    return "\n".join(lines) + "\n"
