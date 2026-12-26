"""HTTP routes for heat transfer, regenerative cooling and combustion products/losses.

Handlers translate JSON to library calls; physics lives in
:mod:`rocket_propulsion.heat_transfer` and :mod:`rocket_propulsion.thermochemistry`,
which document their equations and sources. Responses are strict JSON.

References
----------
.. [1] LIENHARD-AHTT-6.00. J. H. Lienhard IV and J. H. Lienhard V, "A Heat
       Transfer Textbook", v6.00, 2024.
.. [2] NASA RP-1311, "Computer Program for Calculation of Complex Chemical
       Equilibrium Compositions and Applications, Part I: Analysis".
       https://ntrs.nasa.gov/citations/19950013764
"""

from __future__ import annotations

from dataclasses import asdict
from functools import lru_cache
from math import cos, pi, radians, sqrt
from typing import Any

from rocket_propulsion.api.aero_routes import _clean, _integer, _linspace, _number, _positive, _text
from rocket_propulsion.api.layer_routes import layer_of_cooling
from rocket_propulsion.api.request import Request
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.heat_transfer import (
    conduction,
    convection,
    radiation,
    wall_layer,
    wall_tube,
)
from rocket_propulsion.heat_transfer.cooling_export import cooled_wall_table
from rocket_propulsion.heat_transfer.cooling_sensitivity import cooling_derivatives
from rocket_propulsion.heat_transfer.layer_cooling import solve_layer_cooling
from rocket_propulsion.heat_transfer.nozzle_layer import layer_loss
from rocket_propulsion.heat_transfer.regen_chamber import (
    Coolant,
    CoolingChannels,
    HotGas,
    RegenChamberResult,
    cooling_grid_error,
    hot_gas_from_propellant,
    solve_regen_chamber,
)
from rocket_propulsion.thermochemistry import combustion_efficiency as efficiency
from rocket_propulsion.thermochemistry import (
    get_propellant_pair,
    reactants_for_mass_ratio,
    solve_rocket_performance,
)
from rocket_propulsion.thermochemistry.finite_area_combustor import solve_finite_area_combustor
from rocket_propulsion.thermochemistry.nozzle_kinetics import (
    HyperbolicNozzle,
    kinetics_error,
    solve_nozzle_kinetics,
)
from rocket_propulsion.thermochemistry.species import thermochemical_data_set
from rocket_propulsion.thermodynamics.materials import get_wall_material
from rocket_propulsion.thermodynamics.real_fluids import (
    reference_fluid_model,
    wall_fluid_isobar,
    wall_transport_catalog,
)
from rocket_propulsion.thermodynamics.real_fluids.transport import transport_tp


def heat_conduction_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Transient two-layer plane wall heated by hot gas and cooled by a coolant [1]_.

    Parameters
    ----------
    payload : dict
        hot_wall_thickness_m, hot_wall_conductivity_w_m_k : float, default 1 mm, 305
        hot_wall_heat_capacity_j_m3_k : float, default 3.5e6
        gas_heat_transfer_coefficient_w_m2_k, gas_temperature_k : float, default 2e4, 3000
        coolant_heat_transfer_coefficient_w_m2_k, coolant_temperature_k : float, default 5e4, 150
        duration_s : float, default 0.2

    Returns
    -------
    dict
        Surface temperature histories, temperature profiles at five times and
        the energy audit.

    References
    ----------
    .. [1] LIENHARD-AHTT-6.00. J. H. Lienhard IV and J. H. Lienhard V, "A Heat
           Transfer Textbook", v6.00, 2024, Ch. 5 (transient conduction).
    """

    thickness = _number(payload, "hot_wall_thickness_m", 1.0e-3)
    layer = conduction.WallLayer(
        thickness_m=thickness, thermal_conductivity=_number(payload, "hot_wall_conductivity_w_m_k", 305.0),
        volumetric_heat_capacity=_number(payload, "hot_wall_heat_capacity_j_m3_k", 3.5e6))
    duration = _number(payload, "duration_s", 0.2)
    if duration <= 0.0:
        raise DomainError("Duration must be positive.", field="duration_s")
    steps = 200
    cells = 40
    arguments = (
        [layer], conduction.WallGeometry(kind="plane"),
        conduction.SurfaceConvection(heat_transfer_coefficient_w_m2_k=_number(payload, "coolant_heat_transfer_coefficient_w_m2_k", 5.0e4),
                                     fluid_temperature_k=_number(payload, "coolant_temperature_k", 150.0)),
        conduction.SurfaceConvection(heat_transfer_coefficient_w_m2_k=_number(payload, "gas_heat_transfer_coefficient_w_m2_k", 2.0e4),
                                     fluid_temperature_k=_number(payload, "gas_temperature_k", 3000.0)))
    options: dict[str, Any] = {
        "initial_temperature_k": _number(payload, "initial_temperature_k", 150.0),
        "time_step_s": duration / steps, "step_count": steps, "cells_per_layer": cells, "snapshot_every": steps // 4}
    result = conduction.solve_transient_wall(*arguments, **options)
    error = conduction.transient_grid_error(result, *arguments, **options)
    history = [{"time_s": t, "hot_surface_k": hot, "cold_surface_k": cold}
               for t, hot, cold in zip(result.times_s, result.inner_surface_temperatures_k,
                                       result.outer_surface_temperatures_k)]
    profiles = [{"time_s": t, "points": [{"x_mm": 1000.0 * x, "temperature_k": value}
                                         for x, value in zip(result.cell_centers_m, temperatures)]}
                for t, temperatures in zip(result.snapshot_times_s, result.snapshot_temperatures_k)]
    return _clean({
        "history": history, "profiles": profiles,
        "final_hot_surface_k": result.inner_surface_temperatures_k[-1],
        "final_cold_surface_k": result.outer_surface_temperatures_k[-1],
        "stored_energy_change_j_m2": result.stored_energy_change_j,
        "energy_residual_j_m2": result.energy_residual_j, "warnings": result.warnings,
        "numerical_error": {"final_hot_surface_k": error.final_inner_surface_k,
                            "final_cold_surface_k": error.final_outer_surface_k,
                            "largest_surface_k": error.largest_surface_k,
                            "stored_energy_change_j_m2": error.stored_energy_j},
    })


def heat_convection_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Coolant-side film coefficients from several correlations over a flow sweep [1]_.

    Parameters
    ----------
    payload : dict
        fluid : str, default "methane"
        temperature_k, pressure_pa : float, default 200 K, 15 MPa
        hydraulic_diameter_m : float, default 2 mm
        mass_flux_kg_m2_s : float, default 2e4 (centre of the sweep)

    Returns
    -------
    dict
        Coolant transport state and a mass-flux sweep of h from Gnielinski,
        Dittus-Boelter and Colburn.

    References
    ----------
    .. [1] LIENHARD-AHTT-6.00. J. H. Lienhard IV and J. H. Lienhard V, "A Heat
           Transfer Textbook", v6.00, 2024, Ch. 7 (internal forced convection).
    """

    fluid = _text(payload, "fluid", "methane")
    diameter = _positive(payload, "hydraulic_diameter_m", 2.0e-3)
    centre = _positive(payload, "mass_flux_kg_m2_s", 2.0e4)
    properties = transport_tp(fluid, _number(payload, "temperature_k", 200.0), _number(payload, "pressure_pa", 1.5e7))
    sweep = []
    for flux in _linspace(0.25 * centre, 2.0 * centre, 15):
        reynolds = flux * diameter / properties.viscosity_pa_s
        row: dict[str, Any] = {"mass_flux_kg_m2_s": flux, "reynolds": reynolds}
        scale = properties.thermal_conductivity_w_m_k / diameter
        for key, call in (("gnielinski", lambda reynolds=reynolds: convection.gnielinski_nusselt(reynolds, properties.prandtl_number, extrapolate=True)),
                          ("dittus_boelter", lambda reynolds=reynolds: convection.power_law_nusselt(reynolds, properties.prandtl_number, "dittus_boelter", extrapolate=True)),
                          ("colburn", lambda reynolds=reynolds: convection.power_law_nusselt(reynolds, properties.prandtl_number, "colburn", extrapolate=True))):
            try:
                row[key] = call().value * scale
            except (DomainError, InputError):
                row[key] = None
        sweep.append(row)
    return _clean({"transport": properties, "sweep": sweep})


def _flag(payload: dict[str, Any], key: str) -> bool:
    """Read an optional boolean: JSON true/false or the text true/false; anything else is refused."""
    raw = payload.get(key, False)
    if raw in (None, ""):
        return False
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str) and raw.strip().lower() in {"true", "false"}:
        return raw.strip().lower() == "true"
    raise InputError(f"Field {key} must be true or false.", field=key)


def wall_transport_route(payload: dict[str, Any]) -> dict[str, Any]:
    """List available transport tables or evaluate a single state in SI units."""
    if not payload:
        return _clean({"catalog": wall_transport_catalog()})
    fluid = _text(payload, "fluid", "")
    for field in ("temperature_k", "pressure_pa"):
        _require_field(payload, field)
    temperature = _number(payload, "temperature_k", 0.0)
    isobar = wall_fluid_isobar(fluid, _number(payload, "pressure_pa", 0.0))
    state = isobar.at_temperature(temperature)
    return _clean({"temperature_k": temperature, "pressure_pa": isobar.pressure_pa, "catalog_entry": isobar.info,
                   "properties": state, "kinematic_viscosity_m2_s": state.kinematic_viscosity_m2_s,
                   "prandtl_number": state.prandtl_number})


def _require_field(payload: dict[str, Any], field: str) -> None:
    if field not in payload or payload[field] in (None, ""):
        raise InputError(f"Field {field} is required.", field=field)


def _required_number(payload: dict[str, Any], field: str) -> float:
    _require_field(payload, field)
    return _number(payload, field, 0.0)


def variable_wall_layer_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Resolve the laminar velocity, temperature and properties normal to a wall."""
    extent = None
    if "similarity_extent" in payload:
        _require_field(payload, "similarity_extent")
        extent = _number(payload, "similarity_extent", 0.0)
    result = wall_layer.catalog_laminar_wall_layer(
        _text(payload, "fluid", "water"), _positive(payload, "pressure_pa", 150000.0),
        distance_along_wall_m=_positive(payload, "distance_along_wall_m", 0.2),
        edge_velocity_m_s=_positive(payload, "edge_velocity_m_s", 0.25),
        edge_temperature_k=_positive(payload, "edge_temperature_k", 300.0),
        wall_temperature_k=_positive(payload, "wall_temperature_k", 345.0),
        viscous_dissipation=_flag(payload, "viscous_dissipation"),
        samples=_integer(payload, "samples", 121, 25, 2049),
        tolerance=_positive(payload, "tolerance", 1e-6), similarity_extent=extent,
    )
    return _clean(asdict(result))


def variable_wall_tube_route(payload: dict[str, Any]) -> dict[str, Any]:
    """March heated or cooled single-phase flow through a smooth tube."""
    raw = payload.get("boundary", {"heat_flux_into_fluid_w_m2": 46000.0})
    if not isinstance(raw, dict):
        raise InputError("Tube boundary must be an object.", field="boundary")
    boundary: wall_tube.TubeBoundary
    if raw.keys() == {"heat_flux_into_fluid_w_m2"}:
        boundary = wall_tube.TubeHeatFlux(_required_number(raw, "heat_flux_into_fluid_w_m2"))
    elif raw.keys() == {"wall_temperature_k"}:
        boundary = wall_tube.TubeWallTemperature(_required_number(raw, "wall_temperature_k"))
    elif raw.keys() == {"external_temperature_k", "resistance_k_m2_w"}:
        boundary = wall_tube.TubeWallResistance(_required_number(raw, "external_temperature_k"),
                                               _required_number(raw, "resistance_k_m2_w"))
    else:
        raise InputError("Specify one of prescribed heat flux, wall temperature or external resistance.",
                         field="boundary")
    samples = payload.get("sample_positions_m", [])
    if not isinstance(samples, list):
        raise InputError("sample_positions_m must be an array.", field="sample_positions_m")
    result = wall_tube.solve_wall_tube(
        _text(payload, "fluid", "water"), inlet_temperature_k=_positive(payload, "inlet_temperature_k", 290.0),
        inlet_pressure_pa=_positive(payload, "inlet_pressure_pa", 150000.0),
        mass_flow_kg_s=_positive(payload, "mass_flow_kg_s", 0.2),
        inner_diameter_m=_positive(payload, "inner_diameter_m", 0.0171), length_m=_positive(payload, "length_m", 1.51),
        boundary=boundary, cells=_integer(payload, "cells", 96, 4, 2000),
        sample_positions_m=samples,
    )
    return _clean(asdict(result))


def heat_radiation_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Radiative-equilibrium temperature of a radiation-cooled conical nozzle extension [1]_.

    Parameters
    ----------
    payload : dict
        inlet_radius_m, exit_radius_m, length_m : float, default 0.2, 0.6, 1.0
        heat_transfer_coefficient_w_m2_k, recovery_temperature_k : float, default 200, 2000
        emissivity : float, default 0.8

    Returns
    -------
    dict
        Frustum view factors, the wall temperature at the chosen emissivity and an
        emissivity sweep.

    References
    ----------
    .. [1] LIENHARD-AHTT-6.00. J. H. Lienhard IV and J. H. Lienhard V, "A Heat
           Transfer Textbook", v6.00, 2024, Ch. 10 (radiation exchange).
    """

    inlet = _number(payload, "inlet_radius_m", 0.2)
    exit_radius = _number(payload, "exit_radius_m", 0.6)
    length = _number(payload, "length_m", 1.0)
    h = _number(payload, "heat_transfer_coefficient_w_m2_k", 200.0)
    recovery = _number(payload, "recovery_temperature_k", 2000.0)
    emissivity = _number(payload, "emissivity", 0.8)
    enclosure = radiation.frustum_enclosure_view_factors(small_radius_m=inlet, large_radius_m=exit_radius, length_m=length)

    def wall_temperature(eps: float) -> float:
        inner = radiation.frustum_interior_transfer_factors(small_radius_m=inlet, large_radius_m=exit_radius,
                                                            length_m=length, wall_emissivity=eps)
        sinks = [radiation.RadiativeSink(transfer_factor=factor, temperature_k=3.0) for factor in inner]
        sinks.append(radiation.RadiativeSink(transfer_factor=eps, temperature_k=3.0))
        return radiation.radiative_equilibrium_wall_temperature(
            sinks=sinks, heat_transfer_coefficient_w_m2_k=h, recovery_temperature_k=recovery).wall_temperature_k

    sweep = [{"emissivity": eps, "wall_temperature_k": wall_temperature(eps)} for eps in _linspace(0.1, 1.0, 10)]
    return _clean({"view_factors": enclosure, "emissivity": emissivity,
                   "wall_temperature_k": wall_temperature(emissivity), "sweep": sweep})


def regen_chamber_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Coupled regenerative cooling of a conical-nozzle thrust chamber [1]_.

    Parameters
    ----------
    payload : dict
        propellant_pair : str, default "LOX_CH4"
        chamber_pressure_pa, throat_area_m2, area_ratio : float, default 7 MPa, 0.01, 10
        coolant : str, default "methane"; coolant_inlet_temperature_k, coolant_inlet_pressure_pa
        coolant_mass_flow_kg_s : float, optional (default: the fuel flow)
        channel_count, channel_width_m, channel_height_m, hot_wall_thickness_m : default
            100, 1.5 mm, 5 mm, 1 mm; channel_helix_angle_deg : float, default 0
        wall_material : str, default "grcop-84"
        wall_model : {"fin", "2d"}, default "fin"
        closeout_thickness_m : float, default 0 (``"2d"`` only)
        axial_conduction : bool, default false
        station_count : int, default 41, from 41 to 401
        derivatives : bool, default false
            Adds the derivatives of the totals with respect to the numerical inputs; for the
            fin model without axial conduction and the heat flux of Bartz.
        gas_side : {"bartz", "boundary_layer"}, default "bartz"
            Heat flux of Bartz's formula, or of the boundary layer solved on the wall that it heats [2]_.
        closure : str, default "two_layer_wall"
            Of the boundary layer, as in ``/api/v1/nozzle-layer``.
        chamber_length_m : float, default 0.15
            Cylinder between injector and contour. The boundary layer grows along it, on a wall of 800 K; it is not part of the cooling. Zero
            lets the layer begin at the contour.
        heat_flux_factor : float, default 1
            True heat flux over the calculated one, to see what an error of the heat flux does.
        include_table : bool, default false
            Adds ``table``: geometry, film coefficients and temperatures of both sides for every station as comma-separated text.

    Returns
    -------
    dict
        Station profiles (temperatures, heat flux, coolant state) and totals. ``numerical_error`` holds the error of the
        totals from a second march over every second station. ``derivatives`` (or null) holds the change of the highest
        wall temperature, heat load, outlet temperature and pressure drop per unit of each input with the others held.
        ``layer`` (or null) says what the boundary layer adds: its share of Bartz's heat flux and its loss of specific impulse.
        ``hottest_station`` holds what the life of the wall asks for: temperature, drop through the wall, channel, rib and pressure difference.

    References
    ----------
    .. [1] NASA-TM-1998-206313-WADEL. M. F. Wadel, NASA/TM-1998-206313
           (RTE station-marching coolant model).
    .. [2] NASA-TM-83207. Harris and Blanchard, NASA TM 83207, 1982. https://ntrs.nasa.gov/citations/19830024829
    """

    payload = payload if isinstance(payload, Request) else Request(payload)
    arguments, fuel_flow = _cooling_arguments(payload)
    gas_side = _text(payload, "gas_side", "bartz")
    if gas_side not in ("bartz", "boundary_layer"):
        raise InputError("gas_side must be bartz or boundary_layer.", field="gas_side")
    layer = None
    if gas_side == "bartz":
        result = solve_regen_chamber(**arguments)
    else:
        if _flag(payload, "derivatives"):
            raise InputError("Derivatives are computed for the heat flux of Bartz only.", field="derivatives")
        layer_gas, options = layer_of_cooling(payload, arguments)
        found = solve_layer_cooling(layer_gas, {name: value for name, value in arguments.items() if name != "film_factors"},
                                    heat_flux_factor=arguments.get("film_factors", 1.0), **options)
        result, arguments["film_factors"] = found.cooling, found.film_factors
        loss = layer_loss(found.layer, found.edge)
        layer = {"closure": found.layer.closure, "chemistry": found.layer.chemistry, "rounds": found.rounds,
                 "heat_flux_over_bartz": found.film_factors, "loss_s": loss.loss_s, "efficiency": loss.efficiency,
                 "warnings": found.layer.warnings}
    slopes = None
    if _flag(payload, "derivatives"):
        used = {**payload.defaults, **{name: value for name, value in payload.items() if value not in (None, "")},
                "coolant_mass_flow_kg_s": arguments["coolant"].mass_flow_kg_s}
        values = {name: float(used[name]) for name in _COOLING_INPUTS if float(used[name]) != 0.0}
        slopes = [{"input": item.input, "value": item.value,
                   **{f"{name}_per_unit": getattr(item, name) for name in _COOLING_RESULTS}}
                  for item in cooling_derivatives(lambda changed: _cooling_arguments({**payload, **changed})[0], values,
                                                  result=result)]
    table = {"table": cooled_wall_table(result, arguments["channels"])} if _flag(payload, "include_table") else {}
    return _clean({"gas": arguments["gas"], "fuel_flow_kg_s": fuel_flow,
                   "coolant_flow_kg_s": arguments["coolant"].mass_flow_kg_s, **asdict(result),
                   "numerical_error": asdict(cooling_grid_error(result, **arguments)), "derivatives": slopes, "layer": layer,
                   "hottest_station": _hottest(result, arguments["channels"], arguments["gas"]), **table})


def _hottest(result: RegenChamberResult, channels: CoolingChannels, gas: HotGas) -> dict[str, float]:
    """Wall, channel and pressures where the side of the gas is hottest."""
    place = max(result.stations, key=lambda station: station.hot_wall_temperature_k)
    pitch = 2.0 * pi * (place.radius_m + place.hot_wall_thickness_m) * cos(radians(channels.helix_angle_deg)) / channels.count
    pressure = gas.chamber_pressure_pa * (1.0 + 0.5 * (gas.gamma - 1.0) * place.mach**2) ** (gas.gamma / (1.0 - gas.gamma))
    return {"x_m": place.x_m, "hot_wall_temperature_k": place.hot_wall_temperature_k,
            "temperature_drop_k": place.hot_wall_temperature_k - place.cold_wall_temperature_k, "channel_width_m": place.channel_width_m,
            "rib_width_m": pitch - place.channel_width_m, "hot_wall_thickness_m": place.hot_wall_thickness_m,
            "pressure_difference_pa": place.coolant_pressure_pa - pressure}


#: Inputs and results of the derivatives of the cooling route.
_COOLING_INPUTS = ("chamber_pressure_pa", "throat_area_m2", "area_ratio", "coolant_inlet_temperature_k",
                   "coolant_inlet_pressure_pa", "coolant_mass_flow_kg_s", "channel_width_m", "channel_height_m",
                   "hot_wall_thickness_m", "roughness_m", "channel_helix_angle_deg", "heat_flux_factor")
_COOLING_RESULTS = ("maximum_hot_wall_temperature_k", "total_heat_load_w", "coolant_outlet_temperature_k",
                    "coolant_pressure_drop_pa")


@lru_cache(maxsize=16)
def _hot_gas(pair: str, pressure: float, curvature_radius: float, _data_set: str) -> HotGas:
    """Burned gas of a propellant pair; most inputs of a cooling calculation do not change it."""
    return hot_gas_from_propellant(propellant_pair=pair, chamber_pressure_pa=pressure,
                                   throat_radius_of_curvature_m=curvature_radius)


def _cooling_arguments(payload: dict[str, Any]) -> tuple[dict[str, Any], float]:
    """Arguments of the cooling march for one request, and the flow of fuel through the throat."""
    pair = get_propellant_pair(_text(payload, "propellant_pair", "LOX_CH4"))
    pressure = _positive(payload, "chamber_pressure_pa", 7.0e6)
    throat_area = _positive(payload, "throat_area_m2", 0.01)
    area_ratio = _number(payload, "area_ratio", 10.0)
    if area_ratio < 1.0:
        raise DomainError('Exit-to-throat area ratio must be at least one.', field='area_ratio')
    channels = CoolingChannels(
        count=_integer(payload, 'channel_count', 100, 4, 1000),
        width_m=_positive(payload, 'channel_width_m', 1.5e-3),
        height_m=_positive(payload, 'channel_height_m', 5.0e-3),
        hot_wall_thickness_m=_positive(payload, 'hot_wall_thickness_m', 1.0e-3),
        roughness_m=_number(payload, 'roughness_m', 1.0e-6),
        helix_angle_deg=_number(payload, 'channel_helix_angle_deg', 0.0))
    # The throat has the smallest radius; this is the solver's channel-normal
    # pitch including hot-wall thickness, not an arbitrary width/angle cap.
    pitch = (2*pi*(sqrt(throat_area/pi)+channels.hot_wall_thickness_m)
             * cos(radians(channels.helix_angle_deg))/channels.count)
    if channels.width_m >= pitch:
        raise DomainError('Channels do not fit the throat circumference.', field='channel_width_m')
    coolant_name = _text(payload, 'coolant', 'methane')
    inlet_temperature = _positive(payload, 'coolant_inlet_temperature_k', 120.0)
    inlet_pressure = _positive(payload, 'coolant_inlet_pressure_pa', 1.5e7)
    fluid_model = reference_fluid_model(coolant_name)
    if not fluid_model.t_min_k <= inlet_temperature <= fluid_model.t_max_k:
        raise DomainError('Coolant inlet temperature is outside the declared fluid range.',
                          field='coolant_inlet_temperature_k')
    if inlet_pressure > fluid_model.p_max_pa:
        raise DomainError('Coolant inlet pressure is outside the declared fluid range.',
                          field='coolant_inlet_pressure_pa')
    raw_flow = payload.get('coolant_mass_flow_kg_s')
    explicit_flow = (None if raw_flow in (None, '')
                     else _positive(payload, 'coolant_mass_flow_kg_s', 1.0))
    material_name = _text(payload, 'wall_material', 'grcop-84')
    material = get_wall_material(material_name)
    if material.thermal_conductivity is None:
        raise InputError(f'{material_name} has no verified catalog conductivity.',
                         code='wall_conductivity_unavailable', field='wall_material')
    wall_model = _text(payload, 'wall_model', 'fin')
    if wall_model not in ('fin', '2d'):
        raise InputError('Wall model must be fin or 2d.', field='wall_model')
    closeout = _number(payload, 'closeout_thickness_m', 0.0)
    if closeout < 0.0:
        raise DomainError('Closeout thickness must be non-negative.', field='closeout_thickness_m')
    if closeout > 0.0 and wall_model != '2d':
        raise InputError("A closeout needs wall_model='2d'.", field='closeout_thickness_m')
    axial = _flag(payload, 'axial_conduction')
    station_count = _integer(payload, 'station_count', 41, 41, 401)
    gas = _hot_gas(pair.key, pressure, sqrt(throat_area / pi), thermochemical_data_set())
    contour = generate_nozzle_contour(contour="conical", throat_area_m2=throat_area, area_ratio=area_ratio,
                                      gamma=gas.gamma, chamber_radius_ratio=2.0, station_count=station_count)
    total_flow = pressure * throat_area / gas.characteristic_velocity_m_s
    fuel_flow = total_flow / (1.0 + pair.reference_oxidizer_fuel_ratio)
    flow = fuel_flow if explicit_flow is None else explicit_flow
    factor = _positive(payload, 'heat_flux_factor', 1.0)
    return {
        "contour": contour, "gas": gas, "channels": channels,
        "coolant": Coolant(fluid=coolant_name, inlet_temperature_k=inlet_temperature, inlet_pressure_pa=inlet_pressure,
                           mass_flow_kg_s=flow),
        "wall_material": material_name, "wall_model": wall_model, "closeout_thickness_m": closeout,
        "axial_conduction": axial, **({"film_factors": factor} if factor != 1.0 else {})}, fuel_flow


def combustion_products_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Equilibrium product composition, radicals and dissociation along the nozzle [1]_.

    Parameters
    ----------
    payload : dict
        propellant_pair : str, default "LOX_LH2"
        oxidizer_fuel_ratio : float, optional (preset reference)
        chamber_pressure_pa, area_ratio : float, default 7 MPa, 40

    Returns
    -------
    dict
        Stoichiometry, per-station leading species and radical fractions, and
        the dissociation summary.

    References
    ----------
    .. [1] NASA RP-1311, "Computer Program for Calculation of Complex Chemical
           Equilibrium Compositions and Applications, Part I: Analysis".
           https://ntrs.nasa.gov/citations/19950013764
    """

    pair = get_propellant_pair(_text(payload, "propellant_pair", "LOX_LH2"))
    ratio = _number(payload, "oxidizer_fuel_ratio", pair.reference_oxidizer_fuel_ratio)
    report = efficiency.combustion_product_report(
        chamber_pressure_pa=_number(payload, "chamber_pressure_pa", 7.0e6),
        area_ratio=_number(payload, "area_ratio", 40.0), propellant_pair=pair.key, oxidizer_fuel_ratio=ratio)
    stations = []
    for station in report.stations:
        fractions = sorted(station.mole_fractions, key=lambda item: -item[1])
        stations.append({"name": station.name, "temperature_k": station.temperature_k,
                         "pressure_pa": station.pressure_pa,
                         "molecular_mass_g_mol": station.molecular_mass_kg_mol * 1000.0,
                         "radical_mole_fraction": station.radical_mole_fraction,
                         "leading_species": [{"species": key, "mole_fraction": value}
                                             for key, value in fractions if value >= 1.0e-4][:10],
                         "radicals": [{"species": key, "mole_fraction": value}
                                      for key, value in station.radicals if value > 0.0]})
    return _clean({"pair": pair.key, "oxidizer_fuel_ratio": ratio, "stoichiometry": report.stoichiometry,
                   "characteristic_velocity_m_s": report.characteristic_velocity_m_s,
                   "vacuum_specific_impulse_s": report.vacuum_specific_impulse_s,
                   "dissociation": report.dissociation, "stations": stations, "warnings": report.warnings})


def combustion_losses_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Performance loss chain from ideal equilibrium to delivered impulse [1]_, [2]_.

    Parameters
    ----------
    payload : dict
        propellant_pair : str, default "LOX_LH2"
        chamber_pressure_pa, area_ratio : float, default 6.894757 MPa, 40
        contraction_ratio : float, default 2.5 (finite-area combustor)
        divergence_efficiency, characteristic_velocity_efficiency : float, default 0.985, 0.98
        boundary_layer_decrement_s : float, default 3
        compute_kinetics : bool, default true for LOX_LH2 (H2-O2 mechanism only)

    Returns
    -------
    dict
        Frozen/shifting limits, the finite-area combustor, the finite-rate
        result when available, at 41 fixed area ratios, and the JANNAF-style
        loss chain.

    References
    ----------
    .. [1] NASA RP-1311, "Computer Program for Calculation of Complex Chemical
           Equilibrium Compositions and Applications, Part I: Analysis".
           https://ntrs.nasa.gov/citations/19950013764
    .. [2] NASA-RP-1328. K. Radhakrishnan, NASA RP-1328, 1994 (one-dimensional
           kinetics equations). https://ntrs.nasa.gov/citations/19950008642
    """

    pair = get_propellant_pair(_text(payload, "propellant_pair", "LOX_LH2"))
    ratio = _number(payload, "oxidizer_fuel_ratio", pair.reference_oxidizer_fuel_ratio)
    pressure = _number(payload, "chamber_pressure_pa", 6.894757e6)
    area_ratio = _number(payload, "area_ratio", 40.0)
    # The loss-chain inputs are checked before the seconds-long chemistry runs.
    divergence = _number(payload, "divergence_efficiency", 0.985)
    decrement = _number(payload, "boundary_layer_decrement_s", 3.0)
    cstar_efficiency = _number(payload, "characteristic_velocity_efficiency", 0.98)
    for key, value in (("divergence_efficiency", divergence), ("characteristic_velocity_efficiency", cstar_efficiency)):
        if not 0.0 < value <= 1.0:
            raise InputError(f"Field {key} must be in (0, 1].", field=key)
    if decrement < 0.0:
        raise InputError("Field boundary_layer_decrement_s must be non-negative.", field="boundary_layer_decrement_s")
    reactants = reactants_for_mass_ratio(pair, ratio)
    limits = efficiency.frozen_equilibrium_limits(propellant_pair=pair.key, oxidizer_fuel_ratio=ratio,
                                                  chamber_pressure_pa=pressure, area_ratio=area_ratio)
    combustor = solve_finite_area_combustor(reactants=reactants, injector_pressure_pa=pressure,
                                            contraction_ratio=_number(payload, "contraction_ratio", 2.5),
                                            area_ratios=(area_ratio,))
    kinetic_efficiency = 1.0
    kinetics = None
    raw = payload.get("compute_kinetics", pair.key == "LOX_LH2")
    compute = raw if isinstance(raw, bool) else str(raw).strip().lower() in {"true", "1", "on", "yes"}
    if compute:
        if pair.key != "LOX_LH2":
            raise InputError("Finite-rate kinetics is available for LOX_LH2 only (H2-O2 mechanism).",
                             field="compute_kinetics")
        throat_radius = _number(payload, "throat_radius_m", 0.05)
        nozzle = HyperbolicNozzle(throat_radius, 3.0, area_ratio, 30.0, 15.0)
        solution = solve_nozzle_kinetics(reactants=reactants, chamber_pressure_pa=pressure, nozzle=nozzle)
        error = kinetics_error(solution, reactants=reactants, chamber_pressure_pa=pressure, nozzle=nozzle)
        kinetic_efficiency = solution.vacuum_specific_impulse_s / limits.equilibrium_specific_impulse_s
        kinetics = {"vacuum_specific_impulse_s": solution.vacuum_specific_impulse_s,
                    "numerical_error": asdict(error),
                    "stations": [{"area_ratio": s.area_ratio, "temperature_k": s.temperature_k,
                                  **{f"x_{k}": v for k, v in s.mole_fractions if k in {"H", "O", "OH", "H2O"}}}
                                 for s in solution.profile],
                    "warnings": solution.warnings}
    chain = efficiency.jannaf_isp_loss_chain(
        ode_specific_impulse_s=limits.equilibrium_specific_impulse_s, kinetic_efficiency=kinetic_efficiency,
        divergence_efficiency=divergence, boundary_layer_decrement_s=decrement,
        characteristic_velocity_efficiency=cstar_efficiency)
    ideal = solve_rocket_performance(reactants=reactants, chamber_pressure_pa=pressure, area_ratios=(area_ratio,))
    return _clean({
        "limits": limits, "kinetics": kinetics,
        "finite_area_combustor": {
            "contraction_ratio": combustor.contraction_ratio,
            "stagnation_pressure_ratio": combustor.stagnation_pressure_ratio,
            "vacuum_specific_impulse_s": combustor.exits[0].vacuum_specific_impulse_s,
            "infinite_area_vacuum_specific_impulse_s": ideal.exits[0].vacuum_specific_impulse_s,
            "combustor_end_mach_number": combustor.combustor_end_mach_number},
        "chain": {key: value for key, value in asdict(chain).items() if key != "loss_budget"},
    })


THERMAL_ROUTES = {
    "/api/v1/heat-conduction": heat_conduction_route,
    "/api/v1/heat-convection": heat_convection_route,
    "/api/v1/wall-transport": wall_transport_route,
    "/api/v1/variable-wall-layer": variable_wall_layer_route,
    "/api/v1/variable-wall-tube": variable_wall_tube_route,
    "/api/v1/heat-radiation": heat_radiation_route,
    "/api/v1/regen-chamber": regen_chamber_route,
    "/api/v1/combustion-products": combustion_products_route,
    "/api/v1/combustion-losses": combustion_losses_route,
}

_LIENHARD = ("Lienhard & Lienhard, A Heat Transfer Textbook, v6.00 (2024)",)
