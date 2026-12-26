"""HTTP route for cooling channels that survive the error of the heat flux.

The handler translates JSON to :mod:`rocket_propulsion.studies.cooling_design`; ``docs/OPTIMISATION.md`` explains the method and where the band of the
heat flux comes from. The answer is strict JSON.
"""

from __future__ import annotations

from typing import Any

from rocket_propulsion.api.aero_routes import _clean, _positive, _text
from rocket_propulsion.api.layer_routes import layer_of_cooling
from rocket_propulsion.api.thermal_routes import _cooling_arguments
from rocket_propulsion.core.errors import DomainError, InputError, fields_named
from rocket_propulsion.heat_transfer.layer_cooling import solve_layer_cooling
from rocket_propulsion.heat_transfer.nozzle_layer import MEASURED_OVER_COMPUTED
from rocket_propulsion.heat_transfer.regen_chamber import (
    BARTZ_MEASURED_OVER_COMPUTED,
    solve_regen_chamber,
)
from rocket_propulsion.studies import (
    ChannelLimits,
    ChannelRanges,
    LimitResult,
    design_cooling_channels,
)
from rocket_propulsion.thermodynamics.heat_transfer import snapshot_thermal_contour


def cooling_channels_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Cooling channels with the smallest loss of pressure whose wall survives a band of the heat flux [1]_.

    Parameters
    ----------
    payload : dict
        The chamber, coolant, wall, number of channels and ``heat_flux_factor`` as in ``/api/v1/regen-chamber``; its channel width and height
        are the start.
        minimum_channel_width_m, maximum_channel_width_m : float, default 0.0006, 0.0025
        minimum_channel_height_m, maximum_channel_height_m : float, default 0.001, 0.012
        channel_shape : {"tapered", "constant"}, default "tapered"
            Width and height at the inlet, the throat and the exit, or one of each.
        wall_temperature_limit_k : float, default the reference limit of the material
        smallest_land_m, largest_aspect_ratio : float, default 0.0008, 8
        gas_side : {"bartz", "boundary_layer"}, default "bartz"; closure, chamber_length_m as in ``/api/v1/regen-chamber``
        highest_heat_flux_factor : float, default 1.2 with Bartz and 1.35 with the layer
            True heat flux over the calculated one that the wall must survive. The defaults are the upper ends of what the comparisons with
            measurements gave; a lower heat flux breaks none of the limits of this route.

    Returns
    -------
    dict
        ``robust`` and ``nominal`` design with their channels, loss of pressure and highest wall temperature at the calculated and at the
        upper heat flux, ``price_pa`` of the certainty, ``price_of_a_kelvin_pa``, ``limits_that_decide`` and the stations of both designs. The
        values at the upper heat flux are null for a nominal design through which the coolant does not get there.

    References
    ----------
    .. [1] FLETCHER-1987. R. Fletcher, "Practical Methods of Optimization", 2nd ed., Wiley, 1987.
    """
    arguments, _ = _cooling_arguments(payload)
    if arguments["wall_model"] != "fin" or arguments["axial_conduction"]:
        raise InputError("The design uses the fin model without axial conduction.", field="wall_model")
    for name in ("wall_model", "closeout_thickness_m", "axial_conduction"):
        arguments.pop(name, None)
    contour = snapshot_thermal_contour(arguments["contour"])
    widths = _positive(payload, "minimum_channel_width_m", 0.6e-3), _positive(payload, "maximum_channel_width_m", 2.5e-3)
    heights = _positive(payload, "minimum_channel_height_m", 1.0e-3), _positive(payload, "maximum_channel_height_m", 12.0e-3)
    for name, (low, high) in (("width", widths), ("height", heights)):
        if low >= high:
            raise DomainError(f"The smallest {name} of the channels must lie below the largest one.", field=f"minimum_channel_{name}_m")
    ranges = ChannelRanges(width_m=widths, height_m=heights, hot_wall_thickness_m=arguments["channels"].hot_wall_thickness_m, tapered=_shape(payload))
    raw = payload.get("wall_temperature_limit_k")
    limits = ChannelLimits(wall_temperature_k=None if raw in (None, "") else _positive(payload, "wall_temperature_limit_k", 1.0),
                           smallest_land_m=_positive(payload, "smallest_land_m", 0.8e-3),
                           largest_aspect_ratio=_positive(payload, "largest_aspect_ratio", 8.0))
    gas_side = _text(payload, "gas_side", "bartz")
    if gas_side not in ("bartz", "boundary_layer"):
        raise InputError("gas_side must be bartz or boundary_layer.", field="gas_side")
    usual, layer_gas = BARTZ_MEASURED_OVER_COMPUTED[1], None
    options: dict[str, Any] = {}
    if gas_side == "boundary_layer":
        usual = MEASURED_OVER_COMPUTED[1]
        layer_gas, options = layer_of_cooling(payload, arguments)
    highest = _positive(payload, "highest_heat_flux_factor", usual)
    if highest < 1.0:
        raise DomainError("The highest heat flux must not lie below the calculated one.", field="highest_heat_flux_factor")
    with fields_named({"wall_temperature_k": "wall_temperature_limit_k", "channels": "channel_width_m", "heat_flux_band": "highest_heat_flux_factor"}):
        found = design_cooling_channels({**arguments, "contour": contour}, ranges, limits, heat_flux_band=(1.0, highest), layer_gas=layer_gas,
                                        layer_options=options)
    given = {**{name: value for name, value in arguments.items() if name != "film_factors"}, "channels": found.nominal_channels}
    factors = found.film_factors["nominal"]
    expected = solve_regen_chamber(**given, film_factors=factors) if layer_gas is None else solve_layer_cooling(
        layer_gas, given, first_factors=factors, **options).cooling
    designs = {}
    for name, channels, usual_flux, hottest in (("robust", found.channels, found.cooling["nominal"], found.cooling["high"]),
                                                ("nominal", found.nominal_channels, expected, found.nominal_at_high)):
        designs[name] = {
            "channels": [{"x_m": x, "width_m": channels.geometry_at(x)[0], "height_m": channels.geometry_at(x)[1]} for x in channels.x_m],
            "pressure_drop_pa": usual_flux.coolant_pressure_drop_pa, "wall_temperature_k": usual_flux.maximum_hot_wall_temperature_k,
            "wall_temperature_at_upper_end_k": hottest and hottest.maximum_hot_wall_temperature_k,
            "pressure_drop_at_upper_end_pa": hottest and hottest.coolant_pressure_drop_pa, "stations": usual_flux.stations, "stations_at_upper_end": hottest and hottest.stations}
    return _clean({
        **designs, "price_pa": found.price_pa, "price_of_a_kelvin_pa": found.price_of_a_kelvin_pa,
        "wall_temperature_limit_k": found.allowed_wall_temperature_k, "highest_heat_flux_factor": highest, "gas_side": gas_side,
        "limits_that_decide": [_limit(item) for item in found.optimum.active if item.price > 0.0],
        "search": {"evaluations": found.optimum.evaluations, "residual": found.optimum.residual,
                   "converged": found.optimum.converged, "layer_rounds": found.layer_rounds},
        "warnings": list(found.warnings)})


def _limit(item: LimitResult) -> dict[str, Any]:
    """Name, place and price of a limit; the price is the fall of the pressure drop in Pa for one per cent more room."""
    name, _, place = item.name.rpartition(" ")
    return {"limit": {"wall": "wall temperature", "aspect": "aspect ratio", "land": "land between channels"}.get(name, name), "x_m": float(place),
            "heat_flux": item.scenario, "price_pa_per_percent": 1.0e3 * item.price}


def _shape(payload: dict[str, Any]) -> bool:
    shape = _text(payload, "channel_shape", "tapered")
    if shape not in ("tapered", "constant"):
        raise InputError("channel_shape must be tapered or constant.", field="channel_shape")
    return shape == "tapered"


CHANNEL_ROUTES = {"/api/v1/cooling-channels": cooling_channels_route}
