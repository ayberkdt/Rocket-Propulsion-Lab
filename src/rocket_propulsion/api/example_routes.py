"""HTTP routes of the worked examples: one test rig, not a general model.

The three routes rebuild the water rig with six electric heaters of KIT and replay its records. They need
the drawing of that rig and constants that were fitted to it, so their results say nothing about another
tube. The code is in :mod:`rocket_propulsion.examples.kit_water`, the comparison with the measurement in
``validation/kit_water/REPORT.md``.

References
----------
.. [1] KIT-LAUBE-THESIS. The rig, its instruments and its records; full entry in ``docs/REFERENCES.md``.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from rocket_propulsion.api.aero_routes import _clean, _integer, _number, _positive, _text
from rocket_propulsion.api.thermal_routes import _required_number
from rocket_propulsion.core.errors import InputError
from rocket_propulsion.examples.kit_water import (
    heater,
    outlet_mixer,
    pressure_sensor,
    replay,
    rig,
    transient,
)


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
        fluxes = (rig.kit_heater_fluxes_from_power(
            values, geometry=rig.kit_water_geometry(nickel_dimensions),
        ) if key == "heater_powers_w" else values)
    else:
        layout = _text(payload, "heater_layout", "all")
        if layout not in ("all", "top", "bottom"):
            raise InputError("Choose all, top or bottom heater sectors.", field="heater_layout")
        fluxes = rig.kit_heater_fluxes(layout, _number(payload, "heater_flux_w_m2", 46000.0))
    taps = _kit_pressure_taps(payload["pressure_taps"]) if "pressure_taps" in payload else None
    report = rig.solve_kit_water_rig(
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


def _kit_nickel_dimensions(payload: dict[str, Any]) -> rig.KITNickelDimensions | None:
    if "nickel_dimensions" not in payload:
        return None
    raw = payload["nickel_dimensions"]
    if (not isinstance(raw, dict) or "inner_diameter_m" not in raw
            or raw.keys() - {"inner_diameter_m", "outer_diameter_m"}):
        raise InputError("Provide the nickel inner diameter and optional instrumented outer diameter.",
                         field="nickel_dimensions")
    return rig.KITNickelDimensions(**{key: _required_number(raw, key) for key in raw})


def _kit_pressure_adapter(raw: Any) -> rig.KITPressureAdapter:
    if not isinstance(raw, dict) or raw.keys() - {
        "tap_bore_diameter_m", "straight_length_m", "absolute_roughness_m", "local_loss_coefficient",
    }:
        raise InputError("Invalid pressure tap adapter object.", field="pressure_taps")
    return rig.KITPressureAdapter(
        tap_bore_diameter_m=_required_number(raw, "tap_bore_diameter_m"),
        straight_length_m=_required_number(raw, "straight_length_m"),
        absolute_roughness_m=_number(raw, "absolute_roughness_m", 0.0),
        local_loss_coefficient=_number(raw, "local_loss_coefficient", 0.0),
    )


def _kit_pressure_taps(raw: Any) -> rig.KITPressureTaps:
    if not isinstance(raw, dict) or raw.keys() != {"upstream_adapter", "downstream_adapter"}:
        raise InputError("pressure_taps requires upstream_adapter and downstream_adapter.", field="pressure_taps")
    return rig.KITPressureTaps(_kit_pressure_adapter(raw["upstream_adapter"]),
                                        _kit_pressure_adapter(raw["downstream_adapter"]))


def _kit_heater_controls(payload: dict[str, Any]) -> heater.KITElectricalHeater:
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
        exterior = heater.KITHeaterExterior(**raw)
    return heater.KITElectricalHeater(
        contact_resistance_m2_k_w=resistance,
        ambient_conductance_per_sector_w_k=_number(payload, "heater_ambient_conductance_per_sector_w_k", 0.0),
        capacity_per_sector_j_k=_positive(payload, "heater_capacity_per_sector_j_k", 0.0)
        if "heater_capacity_per_sector_j_k" in payload else None,
        contact_resistances_by_sector_m2_k_w=by_sector,
        separator_conductance_w_k=_number(payload, "heater_separator_conductance_w_k", 0.0),
        separator_heat_capacity_j_k=_number(payload, "heater_separator_heat_capacity_j_k", 0.0),
        axial_conductance_w_k=_number(payload, "heater_axial_conductance_w_k", 0.0),
        axial_cells_per_piece=_integer(
            payload, "heater_axial_cells_per_piece", 1, 1, heater.KIT_MAX_HEATER_CELLS_PER_PIECE,
        ),
        aluminum_conductivity_w_m_k=_positive(
            payload, "heater_aluminum_conductivity_w_m_k", heater.KIT_ALUMINUM_CONDUCTIVITY_W_M_K,
        ),
        exterior=exterior,
        thermocouple_datum_edges=payload.get("heater_thermocouple_datum_edges"),
        radial_model=_text(payload, "heater_radial_model", "lumped"),
        thermocouple_radii_m=payload.get("heater_thermocouple_radii_m"),
    )


def _kit_initial_temperature_profiles(payload: dict[str, Any]) -> transient.KITInitialTemperatureProfiles | None:
    field = "initial_temperature_profiles"
    if field not in payload:
        return None
    raw = payload[field]
    if not isinstance(raw, dict) or raw.keys() - {"water_axial", "nickel_axial", "heater_by_piece_k"}:
        raise InputError("Use water_axial, nickel_axial or heater_by_piece_k to initialize temperatures.", field=field)
    return transient.KITInitialTemperatureProfiles(**raw)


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
        geometry = rig.kit_water_geometry(nickel_dimensions)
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
                stages.append(transient.KITTransientStage(
                    *stage_inputs, heater_powers_by_piece_w=tuple(tuple(piece) for piece in pieces), **exterior_inputs,
                ))
            else:
                if not isinstance(row["heater_powers_w"], list):
                    raise InputError("Specify six heater powers.", field="heater_powers_w")
                fluxes = rig.kit_heater_fluxes_from_power(row["heater_powers_w"], geometry=geometry)
                stages.append(transient.KITTransientStage(*stage_inputs, fluxes, **exterior_inputs))
    else:
        inlet = _positive(payload, "inlet_temperature_k", 291.0)
        flow = _positive(payload, "mass_flow_kg_s", 0.12)
        layout = _text(payload, "heater_layout", "top")
        start = _number(payload, "power_on_time_s", 2.0)
        fluxes = rig.kit_heater_fluxes(layout, _number(payload, "heater_flux_w_m2", 65000.0))
        stages = [transient.KITTransientStage(start, inlet, flow, fluxes)]
        if start > 0.0:
            stages.insert(0, transient.KITTransientStage(0.0, inlet, flow, (0.0,) * 6))
    result = transient.solve_kit_water_transient(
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
    result: list[pressure_sensor.KITPressureWallCreepTerm] = []
    for term in terms:
        if not isinstance(term, dict) or term.keys() != required:
            raise InputError("Supply the area compliance and retardation time of each wall creep term.", field=field)
        result.append(pressure_sensor.KITPressureWallCreepTerm(**term))
    parsed["wall_creep_terms"] = tuple(result)
    return parsed


def _kit_pressure_impulse_leg(options: object, field: str) -> pressure_sensor.KITPressureImpulseLine:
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
        sections: list[pressure_sensor.KITPressureLineSection] = []
        for row in rows:
            if not isinstance(row, dict) or not required <= row.keys() or row.keys() - required - section_optional:
                raise InputError("Supply section length and diameter with optional wall properties and axial cells.",
                                 field=f"{field}.{name}")
            sections.append(pressure_sensor.KITPressureLineSection(**_kit_pressure_section_options(row, f"{field}.{name}")))
        geometry[name] = tuple(sections)
    return pressure_sensor.KITPressureImpulseLine(**geometry)


def kit_water_replay_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Drive the electric KIT model with recorded inputs and return channel residuals."""
    formats = {"samples", "telemetry_csv"} & payload.keys()
    if len(formats) != 1:
        raise InputError("Provide one telemetry input, samples or telemetry_csv.", field="samples")
    if "telemetry_csv" in formats:
        samples = replay.read_kit_telemetry_csv(payload["telemetry_csv"])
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
            rows.append(replay.KITTelemetrySample(**sample))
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
        responses[channel] = replay.KITTemperatureSensorResponse(**response)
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
            exterior_probes[name] = heater.KITHeaterExteriorProbe(**location)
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
        pressure_responses[channel] = replay.KITPressureSensorResponse(**response)
    line_options = payload.get("pressure_impulse_line")
    if line_options is not None and not isinstance(line_options, dict):
        raise InputError("pressure_impulse_line must be an object keyed by channel.", field="pressure_impulse_line")
    pressure_lines: dict[str, pressure_sensor.KITPressureImpulseLine | pressure_sensor.KITPressureImpulseLinePair] = {}
    pair_fields = {"upstream", "downstream"}
    for channel, options in (line_options or {}).items():
        if isinstance(options, dict) and pair_fields & options.keys():
            if not pair_fields <= options.keys() or options.keys() - pair_fields - {"diaphragm_compliance_m3_pa", "terminal_gas_model"}:
                raise InputError("Supply upstream and downstream line geometries with optional shared diaphragm and gas settings.",
                                 field="pressure_impulse_line")
            pressure_lines[channel] = pressure_sensor.KITPressureImpulseLinePair(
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
        mixer = outlet_mixer.KITOutletMixer(**raw)
    report = replay.replay_kit_water(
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


EXAMPLE_ROUTES = {
    "/api/v1/kit-water-rig": kit_water_rig_route,
    "/api/v1/kit-water-transient": kit_water_transient_route,
    "/api/v1/kit-water-replay": kit_water_replay_route,
}
