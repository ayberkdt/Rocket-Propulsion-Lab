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
from math import cos, pi, radians, sqrt
from typing import Any

from rocket_propulsion.api.aero_routes import _clean, _integer, _linspace, _number, _positive, _text
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.metadata import ModelMetadata
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.heat_transfer import (
    conduction,
    convection,
    kit_heater,
    kit_outlet_mixer,
    kit_pressure_sensor,
    kit_water_replay,
    kit_water_rig,
    kit_water_transient,
    radiation,
    wall_layer,
    wall_tube,
)
from rocket_propulsion.heat_transfer.regen_chamber import (
    Coolant,
    CoolingChannels,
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
    solve_nozzle_kinetics,
)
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
    result = conduction.solve_transient_wall(
        [layer], conduction.WallGeometry(kind="plane"),
        conduction.SurfaceConvection(heat_transfer_coefficient_w_m2_k=_number(payload, "coolant_heat_transfer_coefficient_w_m2_k", 5.0e4),
                                     fluid_temperature_k=_number(payload, "coolant_temperature_k", 150.0)),
        conduction.SurfaceConvection(heat_transfer_coefficient_w_m2_k=_number(payload, "gas_heat_transfer_coefficient_w_m2_k", 2.0e4),
                                     fluid_temperature_k=_number(payload, "gas_temperature_k", 3000.0)),
        initial_temperature_k=_number(payload, "initial_temperature_k", 150.0),
        time_step_s=duration / steps, step_count=steps, cells_per_layer=cells, snapshot_every=steps // 4)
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


def kit_water_rig_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Simulate the KIT nickel tube with resolved through-wall and angular temperatures."""
    nickel_dimensions = _kit_nickel_dimensions(payload)
    channels = {"heater_fluxes_w_m2", "heater_powers_w"} & payload.keys()
    if len(channels) > 1 or (channels and ({"heater_layout", "heater_flux_w_m2"} & payload.keys())):
        raise InputError("Choose individual heater powers, individual fluxes or a heater layout.", field="heater_layout")
    if channels:
        key = next(iter(channels))
        values = payload[key]
        if not isinstance(values, list):
            raise InputError(f"{key} must be an array.", field=key)
        fluxes = (kit_water_rig.kit_heater_fluxes_from_power(
            values, geometry=kit_water_rig.kit_water_geometry(nickel_dimensions),
        ) if key == "heater_powers_w" else values)
    else:
        layout = _text(payload, "heater_layout", "all")
        if layout not in ("all", "top", "bottom"):
            raise InputError("Choose all, top or bottom heater sectors.", field="heater_layout")
        fluxes = kit_water_rig.kit_heater_fluxes(layout, _number(payload, "heater_flux_w_m2", 46000.0))
    taps = _kit_pressure_taps(payload["pressure_taps"]) if "pressure_taps" in payload else None
    report = kit_water_rig.solve_kit_water_rig(
        inlet_temperature_k=_positive(payload, "inlet_temperature_k", 290.0),
        inlet_pressure_pa=_positive(payload, "inlet_pressure_pa", 150000.0),
        mass_flow_kg_s=_positive(payload, "mass_flow_kg_s", 0.2), heater_fluxes_w_m2=fluxes,
        outlet_calorimetry_temperature_k=_positive(payload, "outlet_calorimetry_temperature_k", 0.0)
        if "outlet_calorimetry_temperature_k" in payload else None,
        heater_input_gain=_required_number(payload, "heater_input_gain") if "heater_input_gain" in payload else None,
        ambient_temperature_k=_positive(payload, "ambient_temperature_k", 293.15),
        ambient_heat_transfer_coefficient_w_m2_k=_number(payload, "ambient_heat_transfer_coefficient_w_m2_k", 0.0),
        unheated_ambient_heat_transfer_coefficients_w_m2_k=payload.get(
            "unheated_ambient_heat_transfer_coefficients_w_m2_k", (0.0, 0.0),
        ),
        wall_conductivity_w_m_k=_positive(payload, "wall_conductivity_w_m_k", 75.6)
        if "wall_conductivity_w_m_k" in payload else None,
        pressure_taps=taps, nickel_dimensions=nickel_dimensions,
        angular_mixing_model=_text(payload, "angular_mixing_model", "kit_calibrated"),
        angular_fluid_mixing_ratio=_required_number(payload, "angular_fluid_mixing_ratio")
        if "angular_fluid_mixing_ratio" in payload else None,
        pressure_friction_model=_text(payload, "pressure_friction_model", "filonenko"),
        nickel_absolute_roughness_m=_number(payload, "nickel_absolute_roughness_m", 0.0),
        cells=_integer(payload, "cells", 48, 4, 1000), harmonics=_integer(payload, "harmonics", 72, 8, 256),
    )
    return _clean(asdict(report))


def _kit_nickel_dimensions(payload: dict[str, Any]) -> kit_water_rig.KITNickelDimensions | None:
    if "nickel_dimensions" not in payload:
        return None
    raw = payload["nickel_dimensions"]
    if (not isinstance(raw, dict) or "inner_diameter_m" not in raw
            or raw.keys() - {"inner_diameter_m", "outer_diameter_m"}):
        raise InputError("Provide the nickel inner diameter and optional instrumented outer diameter.",
                         field="nickel_dimensions")
    return kit_water_rig.KITNickelDimensions(**{key: _required_number(raw, key) for key in raw})


def _kit_pressure_adapter(raw: Any) -> kit_water_rig.KITPressureAdapter:
    if not isinstance(raw, dict) or raw.keys() - {
        "tap_bore_diameter_m", "straight_length_m", "absolute_roughness_m", "local_loss_coefficient",
    }:
        raise InputError("Invalid pressure tap adapter object.", field="pressure_taps")
    return kit_water_rig.KITPressureAdapter(
        tap_bore_diameter_m=_required_number(raw, "tap_bore_diameter_m"),
        straight_length_m=_required_number(raw, "straight_length_m"),
        absolute_roughness_m=_number(raw, "absolute_roughness_m", 0.0),
        local_loss_coefficient=_number(raw, "local_loss_coefficient", 0.0),
    )


def _kit_pressure_taps(raw: Any) -> kit_water_rig.KITPressureTaps:
    if not isinstance(raw, dict) or raw.keys() != {"upstream_adapter", "downstream_adapter"}:
        raise InputError("pressure_taps requires upstream_adapter and downstream_adapter.", field="pressure_taps")
    return kit_water_rig.KITPressureTaps(_kit_pressure_adapter(raw["upstream_adapter"]),
                                        _kit_pressure_adapter(raw["downstream_adapter"]))


def _kit_heater_controls(payload: dict[str, Any]) -> kit_heater.KITElectricalHeater:
    common = "heater_contact_resistance_m2_k_w"
    sectors = "heater_contact_resistances_by_sector_m2_k_w"
    by_sector = None
    resistance = None
    if sectors in payload:
        if common in payload:
            raise InputError("Choose shared contact resistance or six sector contact resistances.", field=sectors)
        by_sector = payload[sectors]
        if not isinstance(by_sector, list):
            raise InputError("Sector contact resistances must be an array of six values.", field=sectors)
    else:
        resistance = _positive(payload, "heater_contact_resistance_m2_k_w", 0.0)
    exterior = None
    if "heater_exterior" in payload:
        raw = payload["heater_exterior"]
        if not isinstance(raw, dict) or raw.keys() - {
            "heat_transfer_coefficient_w_m2_k", "emissivity", "surroundings_temperature_k",
            "insulation_thickness_m", "insulation_conductivity_w_m_k",
            "insulation_volumetric_heat_capacity_j_m3_k", "insulation_radial_cells",
            "convection_model", "ambient_air_pressure_pa",
        }:
            raise InputError("Supply heater exterior convection, radiation and optional insulation as an object.", field="heater_exterior")
        exterior = kit_heater.KITHeaterExterior(**raw)
    return kit_heater.KITElectricalHeater(
        contact_resistance_m2_k_w=resistance,
        ambient_conductance_per_sector_w_k=_number(payload, "heater_ambient_conductance_per_sector_w_k", 0.0),
        capacity_per_sector_j_k=_positive(payload, "heater_capacity_per_sector_j_k", 0.0)
        if "heater_capacity_per_sector_j_k" in payload else None,
        contact_resistances_by_sector_m2_k_w=by_sector,
        separator_conductance_w_k=_number(payload, "heater_separator_conductance_w_k", 0.0),
        separator_heat_capacity_j_k=_number(payload, "heater_separator_heat_capacity_j_k", 0.0),
        axial_conductance_w_k=_number(payload, "heater_axial_conductance_w_k", 0.0),
        axial_cells_per_piece=_integer(
            payload, "heater_axial_cells_per_piece", 1, 1, kit_heater.KIT_MAX_HEATER_CELLS_PER_PIECE,
        ),
        aluminum_conductivity_w_m_k=_positive(
            payload, "heater_aluminum_conductivity_w_m_k", kit_heater.KIT_ALUMINUM_CONDUCTIVITY_W_M_K,
        ),
        exterior=exterior,
        thermocouple_datum_edges=payload.get("heater_thermocouple_datum_edges"),
        radial_model=_text(payload, "heater_radial_model", "lumped"),
        thermocouple_radii_m=payload.get("heater_thermocouple_radii_m"),
    )


def _kit_initial_temperature_profiles(payload: dict[str, Any]) -> kit_water_transient.KITInitialTemperatureProfiles | None:
    field = "initial_temperature_profiles"
    if field not in payload:
        return None
    raw = payload[field]
    if not isinstance(raw, dict) or raw.keys() - {"water_axial", "nickel_axial", "heater_by_piece_k"}:
        raise InputError("Use water_axial, nickel_axial or heater_by_piece_k to initialize temperatures.", field=field)
    return kit_water_transient.KITInitialTemperatureProfiles(**raw)


def kit_water_transient_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Replay timed coolant and six-heater boundary changes on the drawn KIT rig."""
    nickel_dimensions = _kit_nickel_dimensions(payload)
    input_mode = _text(payload, "heater_input_mode", "nickel_heat")
    if input_mode not in ("nickel_heat", "electrical"):
        raise InputError("Choose nickel_heat or electrical.", field="heater_input_mode")
    assembly = None
    if input_mode == "electrical":
        assembly = _kit_heater_controls(payload)
    elif ({"heater_contact_resistance_m2_k_w", "heater_contact_resistances_by_sector_m2_k_w",
           "heater_ambient_conductance_per_sector_w_k", "heater_capacity_per_sector_j_k",
           "heater_separator_conductance_w_k", "heater_separator_heat_capacity_j_k", "heater_axial_conductance_w_k",
           "heater_axial_cells_per_piece", "heater_aluminum_conductivity_w_m_k", "heater_exterior",
           "heater_thermocouple_datum_edges", "heater_radial_model", "heater_thermocouple_radii_m"}
          & payload.keys()):
        raise InputError("Heater assembly parameters require the electrical input mode.", field="heater_input_mode")
    stage_controls = {"heater_layout", "heater_flux_w_m2", "power_on_time_s", "mass_flow_kg_s", "inlet_temperature_k"}
    if "stages" in payload:
        raw = payload["stages"]
        if not isinstance(raw, list) or stage_controls & payload.keys():
            raise InputError("Supply a stage array or a single preset heater step.", field="stages")
        stages = []
        geometry = kit_water_rig.kit_water_geometry(nickel_dimensions)
        required_stage = {"time_s", "inlet_temperature_k", "mass_flow_kg_s"}
        stage_fields = (required_stage | {"heater_powers_w"}, required_stage | {"heater_powers_by_piece_w"})
        exterior_stage_fields = {"heater_air_temperature_k", "heater_radiating_temperature_k"}
        for row in raw:
            if not isinstance(row, dict) or row.keys() - exterior_stage_fields not in stage_fields:
                raise InputError("Each stage needs time, inlet temperature, mass flow and one heater power allocation.",
                                 field="stages")
            stage_inputs = (row["time_s"], row["inlet_temperature_k"], row["mass_flow_kg_s"])
            exterior_inputs = {name: row[name] for name in row.keys() & exterior_stage_fields}
            if "heater_powers_by_piece_w" in row:
                pieces = row["heater_powers_by_piece_w"]
                if not isinstance(pieces, list) or any(not isinstance(piece, list) for piece in pieces):
                    raise InputError("Heater piece powers must contain two rows.", field="heater_powers_by_piece_w")
                stages.append(kit_water_transient.KITTransientStage(
                    *stage_inputs, heater_powers_by_piece_w=tuple(tuple(piece) for piece in pieces), **exterior_inputs,
                ))
            else:
                if not isinstance(row["heater_powers_w"], list):
                    raise InputError("Specify six heater powers.", field="heater_powers_w")
                fluxes = kit_water_rig.kit_heater_fluxes_from_power(row["heater_powers_w"], geometry=geometry)
                stages.append(kit_water_transient.KITTransientStage(*stage_inputs, fluxes, **exterior_inputs))
    else:
        inlet = _positive(payload, "inlet_temperature_k", 291.0)
        flow = _positive(payload, "mass_flow_kg_s", 0.12)
        layout = _text(payload, "heater_layout", "top")
        start = _number(payload, "power_on_time_s", 2.0)
        fluxes = kit_water_rig.kit_heater_fluxes(layout, _number(payload, "heater_flux_w_m2", 65000.0))
        stages = [kit_water_transient.KITTransientStage(start, inlet, flow, fluxes)]
        if start > 0.0:
            stages.insert(0, kit_water_transient.KITTransientStage(0.0, inlet, flow, (0.0,) * 6))
    result = kit_water_transient.solve_kit_water_transient(
        stages,
        duration_s=_positive(payload, "duration_s", 30.0),
        inlet_pressure_pa=_positive(payload, "inlet_pressure_pa", 150000.0),
        initial_temperature_k=_positive(payload, "initial_temperature_k", 0.0) if "initial_temperature_k" in payload else None,
        initial_temperature_profiles=_kit_initial_temperature_profiles(payload),
        time_step_s=_positive(payload, "time_step_s", 0.125), sample_interval_s=_positive(payload, "sample_interval_s", 1.0),
        axial_cells=_integer(payload, "axial_cells", 32, 8, 144), radial_cells=_integer(payload, "radial_cells", 4, 2, 12),
        harmonics=_integer(payload, "harmonics", 18, 8, 72),
        ambient_temperature_k=_positive(payload, "ambient_temperature_k", 293.15),
        ambient_heat_transfer_coefficient_w_m2_k=_number(payload, "ambient_heat_transfer_coefficient_w_m2_k", 0.0),
        electrical_heater=assembly,
        nickel_dimensions=nickel_dimensions,
        nickel_wall_profile=_text(payload, "nickel_wall_profile", "drawn"),
        outlet_temperature_model=_text(payload, "outlet_temperature_model", "cell_average"),
        axial_dispersion_model=_text(payload, "axial_dispersion_model", "constant"),
        axial_thermal_diffusivity_m2_s=_number(payload, "axial_thermal_diffusivity_m2_s", 0.0),
        unheated_ambient_heat_transfer_coefficients_w_m2_k=payload.get(
            "unheated_ambient_heat_transfer_coefficients_w_m2_k", (0.0, 0.0),
        ),
        advection_scheme=_text(payload, "advection_scheme", "implicit_upwind"),
        angular_mixing_model=_text(payload, "angular_mixing_model", "kit_calibrated"),
        angular_fluid_mixing_ratio=_required_number(payload, "angular_fluid_mixing_ratio")
        if "angular_fluid_mixing_ratio" in payload else None,
        mass_flow_interpolation=_text(payload, "mass_flow_interpolation", "hold"),
        film_flow_time_constant_s=_number(payload, "film_flow_time_constant_s", 0.0),
        pressure_friction_model=_text(payload, "pressure_friction_model", "filonenko"),
        nickel_absolute_roughness_m=_number(payload, "nickel_absolute_roughness_m", 0.0),
        pressure_taps=_kit_pressure_taps(payload["pressure_taps"]) if "pressure_taps" in payload else None,
    )
    return _clean(asdict(result))


def _kit_pressure_section_options(options: dict[str, Any], field: str) -> dict[str, Any]:
    parsed = dict(options)
    if "wall_creep_terms" not in parsed:
        return parsed
    terms = parsed["wall_creep_terms"]
    field = f"{field}.wall_creep_terms"
    if not isinstance(terms, list) or len(terms) > 4:
        raise InputError("Supply up to four wall creep terms per section.", field=field)
    required = {"area_compliance_m2_pa", "retardation_time_s"}
    result: list[kit_pressure_sensor.KITPressureWallCreepTerm] = []
    for term in terms:
        if not isinstance(term, dict) or term.keys() != required:
            raise InputError("Supply the area compliance and retardation time of each wall creep term.", field=field)
        result.append(kit_pressure_sensor.KITPressureWallCreepTerm(**term))
    parsed["wall_creep_terms"] = tuple(result)
    return parsed


def _kit_pressure_impulse_leg(options: object, field: str) -> kit_pressure_sensor.KITPressureImpulseLine:
    required = {"length_m", "inner_diameter_m"}
    section_optional = {"effective_wave_speed_m_s", "wall_thickness_m", "wall_youngs_modulus_pa", "axial_cells",
                        "instantaneous_wall_area_compliance_m2_pa", "wall_creep_terms", "liquid_temperature_k", "elevation_change_m"}
    section_fields = ("upstream_sections", "downstream_sections")
    optional = {
        *section_optional, *section_fields, "terminal_liquid_volume_m3",
        "diaphragm_compliance_m3_pa", "trapped_gas_volume_m3", "gas_compression_exponent", "viscous_radial_modes",
    }
    if not isinstance(options, dict) or not required <= options.keys() or options.keys() - required - optional:
        raise InputError("Supply impulse-line length and diameter with optional liquid and terminal properties.", field=field)
    geometry = _kit_pressure_section_options(options, field)
    for name in section_fields:
        if name not in geometry:
            continue
        rows = geometry[name]
        if not isinstance(rows, list) or len(rows) > 39:
            raise InputError("Supply a list of impulse-line section objects.", field=f"{field}.{name}")
        sections: list[kit_pressure_sensor.KITPressureLineSection] = []
        for row in rows:
            if not isinstance(row, dict) or not required <= row.keys() or row.keys() - required - section_optional:
                raise InputError("Supply section length and diameter with optional wall properties and axial cells.",
                                 field=f"{field}.{name}")
            sections.append(kit_pressure_sensor.KITPressureLineSection(**_kit_pressure_section_options(row, f"{field}.{name}")))
        geometry[name] = tuple(sections)
    return kit_pressure_sensor.KITPressureImpulseLine(**geometry)


def kit_water_replay_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Drive the electric KIT model with recorded inputs and return channel residuals."""
    formats = {"samples", "telemetry_csv"} & payload.keys()
    if len(formats) != 1:
        raise InputError("Provide one telemetry input, samples or telemetry_csv.", field="samples")
    if "telemetry_csv" in formats:
        samples = kit_water_replay.read_kit_telemetry_csv(payload["telemetry_csv"])
    else:
        raw = payload["samples"]
        if not isinstance(raw, list):
            raise InputError("samples must be an array.", field="samples")
        rows = []
        required_fields = {"time_s", "channel", "value"}
        for sample in raw:
            if (not isinstance(sample, dict) or not required_fields <= sample.keys()
                    or sample.keys() - required_fields - {"expanded_uncertainty"}):
                raise InputError("Samples require time_s, channel and value, with optional expanded_uncertainty.", field="samples")
            rows.append(kit_water_replay.KITTelemetrySample(**sample))
        samples = tuple(rows)
    clock_offsets = payload.get("clock_offsets_s")
    if clock_offsets is not None and not isinstance(clock_offsets, dict):
        raise InputError("clock_offsets_s must be an object keyed by channel.", field="clock_offsets_s")
    sensor_response = payload.get("temperature_sensor_response")
    if sensor_response is not None and not isinstance(sensor_response, dict):
        raise InputError("temperature_sensor_response must be an object keyed by channel.", field="temperature_sensor_response")
    responses = {}
    for channel, response in (sensor_response or {}).items():
        if (not isinstance(response, dict) or "time_constant_s" not in response
                or response.keys() - {"time_constant_s", "initial_temperature_k", "mount_conductance_fraction", "mount_temperature_k"}):
            raise InputError("Use time_constant_s and optional initial_temperature_k, mount_conductance_fraction and mount_temperature_k.",
                             field="temperature_sensor_response")
        responses[channel] = kit_water_replay.KITTemperatureSensorResponse(**response)
    exterior_probes = {}
    if "heater_exterior_probes" in payload:
        locations = payload["heater_exterior_probes"]
        if not isinstance(locations, dict):
            raise InputError("Supply exterior probe locations keyed by probe identifier.", field="heater_exterior_probes")
        for name, location in locations.items():
            if (not isinstance(location, dict)
                    or location.keys() != {"piece", "sector", "from_piece_upstream_face_m"}):
                raise InputError("Specify the piece, sector and distance from the piece's upstream face.",
                                 field="heater_exterior_probes")
            exterior_probes[name] = kit_heater.KITHeaterExteriorProbe(**location)
    pressure_response = payload.get("pressure_sensor_response")
    if pressure_response is not None and not isinstance(pressure_response, dict):
        raise InputError("pressure_sensor_response must be an object keyed by channel.", field="pressure_sensor_response")
    pressure_responses = {}
    required = {"natural_frequency_hz", "damping_ratio"}
    for channel, response in (pressure_response or {}).items():
        if (not isinstance(response, dict) or not required <= response.keys()
                or response.keys() - required - {"initial_pressure_pa", "initial_pressure_rate_pa_s", "transport_delay_s"}):
            raise InputError("Supply pressure frequency and damping, with optional initial pressure, rate and transport delay.",
                             field="pressure_sensor_response")
        pressure_responses[channel] = kit_water_replay.KITPressureSensorResponse(**response)
    line_options = payload.get("pressure_impulse_line")
    if line_options is not None and not isinstance(line_options, dict):
        raise InputError("pressure_impulse_line must be an object keyed by channel.", field="pressure_impulse_line")
    pressure_lines: dict[str, kit_pressure_sensor.KITPressureImpulseLine | kit_pressure_sensor.KITPressureImpulseLinePair] = {}
    pair_fields = {"upstream", "downstream"}
    for channel, options in (line_options or {}).items():
        if isinstance(options, dict) and pair_fields & options.keys():
            if not pair_fields <= options.keys() or options.keys() - pair_fields - {"diaphragm_compliance_m3_pa", "terminal_gas_model"}:
                raise InputError("Supply upstream and downstream line geometries with optional shared diaphragm and gas settings.",
                                 field="pressure_impulse_line")
            pressure_lines[channel] = kit_pressure_sensor.KITPressureImpulseLinePair(
                _kit_pressure_impulse_leg(options["upstream"], "pressure_impulse_line.upstream"),
                _kit_pressure_impulse_leg(options["downstream"], "pressure_impulse_line.downstream"),
                options.get("diaphragm_compliance_m3_pa", 0.0),
                options.get("terminal_gas_model", "linearized"),
            )
        else:
            pressure_lines[channel] = _kit_pressure_impulse_leg(options, "pressure_impulse_line")
    mixer = None
    if "outlet_mixer" in payload:
        raw = payload["outlet_mixer"]
        required = {"metal_heat_capacity_j_k", "water_to_metal_conductance_w_k"}
        optional = {"axial_cells", "metal_to_ambient_conductance_w_k", "initial_water_temperature_k", "initial_metal_temperature_k"}
        if not isinstance(raw, dict) or not required <= raw.keys() or raw.keys() - required - optional:
            raise InputError("Supply outlet mixer metal capacity and water-side conductance, with optional cells, ambient conductance "
                             "and initial temperatures.", field="outlet_mixer")
        mixer = kit_outlet_mixer.KITOutletMixer(**raw)
    report = kit_water_replay.replay_kit_water(
        samples, duration_s=_positive(payload, "duration_s", 0.0), electrical_heater=_kit_heater_controls(payload),
        source=_text(payload, "source", "Unspecified"), time_origin_s=_number(payload, "time_origin_s", 0.0),
        prehistory_duration_s=_number(payload, "prehistory_duration_s", 0.0),
        outlet_hold_up_volume_m3=_positive(payload, "outlet_hold_up_volume_m3", 0.0) if "outlet_hold_up_volume_m3" in payload else None,
        outlet_mixer=mixer,
        maximum_calorimetry_gap_s=_positive(payload, "maximum_calorimetry_gap_s", 0.0) if "maximum_calorimetry_gap_s" in payload else None,
        clock_offsets_s=clock_offsets,
        temperature_sensor_response=responses,
        heater_exterior_probes=exterior_probes,
        pressure_sensor_response=pressure_responses,
        pressure_impulse_line=pressure_lines,
        maximum_input_hold_s=_positive(payload, "maximum_input_hold_s", 0.0) if "maximum_input_hold_s" in payload else None,
        nickel_dimensions=_kit_nickel_dimensions(payload),
        nickel_wall_profile=_text(payload, "nickel_wall_profile", "drawn"),
        outlet_temperature_model=_text(payload, "outlet_temperature_model", "cell_average"),
        axial_dispersion_model=_text(payload, "axial_dispersion_model", "constant"),
        axial_thermal_diffusivity_m2_s=_number(payload, "axial_thermal_diffusivity_m2_s", 0.0),
        unheated_ambient_heat_transfer_coefficients_w_m2_k=payload.get(
            "unheated_ambient_heat_transfer_coefficients_w_m2_k", (0.0, 0.0),
        ),
        pressure_taps=_kit_pressure_taps(payload["pressure_taps"]) if "pressure_taps" in payload else None,
        inlet_pressure_pa=_positive(payload, "inlet_pressure_pa", 150000.0),
        initial_temperature_k=_positive(payload, "initial_temperature_k", 0.0) if "initial_temperature_k" in payload else None,
        initial_temperature_profiles=_kit_initial_temperature_profiles(payload),
        time_step_s=_positive(payload, "time_step_s", 0.125),
        axial_cells=_integer(payload, "axial_cells", 32, 8, 144), radial_cells=_integer(payload, "radial_cells", 4, 2, 12),
        harmonics=_integer(payload, "harmonics", 18, 8, 72),
        ambient_temperature_k=_positive(payload, "ambient_temperature_k", 293.15),
        ambient_heat_transfer_coefficient_w_m2_k=_number(payload, "ambient_heat_transfer_coefficient_w_m2_k", 0.0),
        advection_scheme=_text(payload, "advection_scheme", "implicit_upwind"),
        angular_mixing_model=_text(payload, "angular_mixing_model", "uniform_film"),
        angular_fluid_mixing_ratio=_required_number(payload, "angular_fluid_mixing_ratio")
        if "angular_fluid_mixing_ratio" in payload else None,
        mass_flow_interpolation=_text(payload, "mass_flow_interpolation", "hold"),
        film_flow_time_constant_s=_number(payload, "film_flow_time_constant_s", 0.0),
        pressure_friction_model=_text(payload, "pressure_friction_model", "filonenko"),
        nickel_absolute_roughness_m=_number(payload, "nickel_absolute_roughness_m", 0.0),
        pressure_observation_model=_text(payload, "pressure_observation_model", "quasi_steady"),
        include_diagnostics=payload.get("include_diagnostics", False),
    )
    return _clean(asdict(report))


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

    Returns
    -------
    dict
        Station profiles (temperatures, heat flux, coolant state) and totals.

    References
    ----------
    .. [1] NASA-TM-1998-206313-WADEL. M. F. Wadel, NASA/TM-1998-206313
           (RTE station-marching coolant model).
    """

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
    gas = hot_gas_from_propellant(propellant_pair=pair.key, chamber_pressure_pa=pressure,
                                  throat_radius_of_curvature_m=sqrt(throat_area / pi))
    contour = generate_nozzle_contour(contour="conical", throat_area_m2=throat_area, area_ratio=area_ratio,
                                      gamma=gas.gamma, chamber_radius_ratio=2.0, station_count=41)
    total_flow = pressure * throat_area / gas.characteristic_velocity_m_s
    fuel_flow = total_flow / (1.0 + pair.reference_oxidizer_fuel_ratio)
    flow = fuel_flow if explicit_flow is None else explicit_flow
    result = solve_regen_chamber(
        contour=contour, gas=gas,
        channels=channels,
        coolant=Coolant(fluid=coolant_name,
                        inlet_temperature_k=inlet_temperature,
                        inlet_pressure_pa=inlet_pressure,
                        mass_flow_kg_s=flow),
        wall_material=material_name, wall_model=wall_model,
        closeout_thickness_m=closeout, axial_conduction=axial)
    return _clean({"gas": gas, "fuel_flow_kg_s": fuel_flow, "coolant_flow_kg_s": flow, **asdict(result)})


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
        result when available and the JANNAF-style loss chain.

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
        solution = solve_nozzle_kinetics(reactants=reactants, chamber_pressure_pa=pressure,
                                         nozzle=HyperbolicNozzle(throat_radius, 3.0, area_ratio, 30.0, 15.0))
        kinetic_efficiency = solution.vacuum_specific_impulse_s / limits.equilibrium_specific_impulse_s
        kinetics = {"vacuum_specific_impulse_s": solution.vacuum_specific_impulse_s,
                    "stations": [{"area_ratio": s.area_ratio, "temperature_k": s.temperature_k,
                                  **{f"x_{k}": v for k, v in s.mole_fractions if k in {"H", "O", "OH", "H2O"}}}
                                 for s in solution.stations[:: max(1, len(solution.stations) // 120)]],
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
    "/api/v1/kit-water-rig": kit_water_rig_route,
    "/api/v1/kit-water-transient": kit_water_transient_route,
    "/api/v1/kit-water-replay": kit_water_replay_route,
    "/api/v1/heat-radiation": heat_radiation_route,
    "/api/v1/regen-chamber": regen_chamber_route,
    "/api/v1/combustion-products": combustion_products_route,
    "/api/v1/combustion-losses": combustion_losses_route,
}

_LIENHARD = ("Lienhard & Lienhard, A Heat Transfer Textbook, v6.00 (2024)",)
THERMAL_ROUTE_METADATA = {
    "/api/v1/heat-conduction": ModelMetadata(
        model="finite-volume transient conduction (theta method)", version="1.0",
        assumptions=("One-dimensional plane wall", "Constant boundary coefficients during the run"),
        units={"temperature": "K", "length": "mm", "time": "s"}, references=_LIENHARD),
    "/api/v1/heat-convection": ModelMetadata(
        model="internal forced-convection correlations with real-fluid properties", version="1.0",
        assumptions=("Fully developed turbulent pipe flow", "Bulk properties; no property-ratio correction"),
        units={"heat_transfer_coefficient": "W/(m^2 K)"}, references=_LIENHARD),
    "/api/v1/wall-transport": ModelMetadata(
        model="NIST reference transport tables", version="1.0",
        assumptions=("Single phase", "Interpolation within each fluid's published table bounds"),
        units={"temperature": "K", "pressure": "Pa", "viscosity": "Pa s"},
        references=("NIST Chemistry WebBook SRD 69",)),
    "/api/v1/variable-wall-layer": ModelMetadata(
        model="coupled variable-property laminar wall layer", version="1.0",
        assumptions=("Isothermal flat wall", "Steady laminar forced flow with zero pressure gradient", "Mach <= 0.2"),
        units={"temperature": "K", "wall_shear": "Pa", "heat_flux": "W/m^2"},
        references=("NACA TM 1275", "NIST Chemistry WebBook SRD 69")),
    "/api/v1/variable-wall-tube": ModelMetadata(
        model="smooth-tube momentum and energy march with local wall properties", version="1.0",
        assumptions=("Straight horizontal smooth circular tube", "Single-phase fully developed turbulent closures",
                     "Mach <= 0.2"),
        units={"temperature": "K", "pressure": "Pa", "heat_flux": "W/m^2"},
        references=_LIENHARD + ("NIST Chemistry WebBook SRD 69",)),
    "/api/v1/kit-water-rig": ModelMetadata(
        model="KIT instrumented water tube with sector heating and radial and angular conduction", version="1.1",
        assumptions=("Steady single-phase water", "Angular film diffusion calibrated over KIT half-heating conditions",
                     "Optional fixed angular mixing ratio supplied by the caller",
                     "Physical pressure spans and virtual KIT pressure reduction"),
        units={"temperature": "K", "heat_flux": "W/m^2", "pressure": "Pa", "length": "m"},
        references=(kit_water_rig.KIT_SOURCE, kit_water_rig.KIT_DATA)),
    "/api/v1/kit-water-transient": ModelMetadata(
        model="KIT water advection and modal finite-volume nickel wall transient", version="1.7",
        assumptions=("Fixed fluid mass in each axial cell", "Optional aluminum sector storage and sector-specific contact resistance",
                     "Quasi-steady pressure loss", "Initial uniform temperature",
                     "Optional local buoyancy screen using prescribed or electrically transferred nickel heat flux",
                     "Optional fixed angular mixing ratio supplied by the caller",
                     "Optional intersector heat conduction and storage through the heater separators",
                     "Optional linear flow ramp with separate lumped inertial pressure contribution"),
        units={"temperature": "K", "energy": "J", "pressure": "Pa", "time": "s"},
        references=(kit_water_rig.KIT_SOURCE, "https://www.specialmetals.com/documents/technical-bulletins/nickel-200.pdf",
                    kit_heater.KIT_ALUMINUM_SOURCE, kit_heater.KIT_CONTACT_SOURCE)),
    "/api/v1/kit-water-replay": ModelMetadata(
        model="timestamp-aligned KIT water and electrical heater measurement replay", version="1.15",
        assumptions=("Recorded commands held between samples", "Explicit clock corrections",
                     "Optional recorded prehistory initializes the comparison state",
                     "Optional adiabatic post-mixer transport uses the installed liquid volume",
                     "Optional recorded calorimetry uses bracketed outlet measurements and held driver values",
                     "Calorimetry ranges propagate reported measurement bands without a coverage probability",
                     "Optional first-order temperature sensor response with a supplied time constant and mount coupling",
                     "Optional local buoyancy screen using computed aluminum-to-nickel contact heat",
                     "Shared or sector-specific heater contact resistance",
                     "Optional intersector heat conduction and storage through the heater separators",
                     "Optional fixed angular mixing ratio supplied by the caller",
                     "Optional aligned contact-power and buoyancy-screen diagnostics",
                     "Optional linear flow traces and lumped inertial pressure comparison",
                     "Optional calibrated second-order response and transport delay for differential pressure",
                     "Quasi-steady pressure taps"),
        units={"temperature": "K", "mass_flow": "kg/s", "pressure": "Pa", "power": "W", "time": "s"},
        references=(kit_water_rig.KIT_SOURCE, "https://doi.org/10.1299/transjsme.18-00216")),
    "/api/v1/heat-radiation": ModelMetadata(
        model="gray diffuse enclosure and radiative equilibrium", version="1.0",
        assumptions=("Gray diffuse isothermal wall", "Openings radiate to 3 K space"),
        units={"temperature": "K"}, references=_LIENHARD + ("Howell configuration-factor catalog",)),
    "/api/v1/regen-chamber": ModelMetadata(
        model="RTE-class coupled regenerative cooling march", version="1.0",
        assumptions=("Quasi-1D station march", "Bartz gas side with local wall temperature",
                     "Gnielinski coolant side with NIST real-fluid properties"),
        units={"temperature": "K", "heat_flux": "W/m^2", "pressure": "Pa"},
        references=("NASA/TM-1998-206313", "NASA SP-125")),
    "/api/v1/combustion-products": ModelMetadata(
        model="equilibrium product composition and dissociation", version="1.0",
        assumptions=("Shifting equilibrium, gas phase", "Gated against NASA CEA 3.3.4"),
        units={"mole_fraction": "1", "temperature": "K"}, references=("NASA RP-1311",)),
    "/api/v1/combustion-losses": ModelMetadata(
        model="JANNAF-style impulse loss chain with FAC and finite-rate kinetics", version="1.0",
        assumptions=("Divergence, boundary-layer and c* efficiencies are inputs",
                     "Finite-rate kinetics: GRI-Mech 3.0 H2-O2 subset"),
        units={"specific_impulse": "s"}, references=("NASA RP-1311", "NASA RP-1328", "NASA TP-1999-208522")),
}
