"""Declared top-level numeric request fields, including shared API helpers.

This type-admission catalogue does not describe required/default/range
rules or nested object/array contracts. Runtime validation uses these
immutable declarations; tests independently audit reader sites and exercise
the dispatcher before model execution.
"""

from types import MappingProxyType

NUMBER_FIELDS = MappingProxyType(
    {
        "/api/v1/verification/cavity": frozenset({"reynolds", "side_m", "tolerance"}),
        "/api/v1/water-equilibrium": frozenset(
            {
                "temperature_k", "pressure_pa", "vapor_mass_fraction",
                "specific_enthalpy_j_kg", "specific_entropy_j_kg_k", "specific_volume_m3_kg",
                "specific_internal_energy_j_kg",
            }
        ),
        "/api/v1/water-volume-energy": frozenset(
            {"specific_volume_m3_kg", "specific_internal_energy_j_kg"}
        ),
        "/api/v1/water-pressure-enthalpy": frozenset({"pressure_pa", "specific_enthalpy_j_kg"}),
        "/api/v1/water-pressure-entropy": frozenset({"pressure_pa", "specific_entropy_j_kg_k"}),
        "/api/v1/acoustics/chamber-modes": frozenset(
            {
                "absorber_amplitude_fraction",
                "absorber_count",
                "absorber_diameter_m",
                "absorber_end_correction_m",
                "absorber_loss_coefficient",
                "absorber_orifice_length_m",
                "absorber_position_m",
                "absorber_prandtl_number",
                "absorber_slot_width_m",
                "absorber_sound_speed_m_s",
                "absorber_tuning_frequency_hz",
                "absorber_viscosity_pa_s",
                "chamber_length_m",
                "chamber_pressure_pa",
                "chamber_radius_m",
                "combustion_length_m",
                "combustion_planes",
                "contraction_ratio",
                "convergent_half_angle_deg",
                "drop_size_deviation",
                "element_count",
                "entrance_curvature_ratio",
                "flow_interaction_index",
                "fuel_density_kg_m3",
                "fuel_sound_speed_m_s",
                "fuel_temperature_k",
                "generalized_length_m",
                "heat_storage_ratio",
                "injection_axial_velocity_m_s",
                "injection_temperature_ratio",
                "injection_time_lag_s",
                "interaction_index",
                "mass_flow_kg_s",
                "maximum_frequency_hz",
                "maximum_tangential_order",
                "oxidizer_density_kg_m3",
                "oxidizer_fuel_ratio",
                "oxidizer_sound_speed_m_s",
                "oxidizer_temperature_k",
                "passage_density_kg_m3",
                "passage_diameter_m",
                "passage_drop_fraction",
                "passage_end_correction_m",
                "passage_exit_drop_fraction",
                "passage_flow_share",
                "passage_length_m",
                "passage_sound_speed_m_s",
                "post_count",
                "post_diameter_m",
                "post_inlet_loss",
                "post_length_m",
                "sensitive_time_lag_s",
                "sound_speed_factor",
                "table_accepted_error",
                "table_common_delay_error_s",
                "table_common_gain_error",
                "table_common_phase_error_deg",
                "throat_curvature_ratio",
                "transfer_number",
                "vapor_pressure_exponent",
                "vapor_pressure_ratio",
                "vaporization_half_life_s",
            }
        ),
        "/api/v1/acoustics/limit-cycle": frozenset(
            {
                "fundamental_frequency_hz",
                "gamma",
            }
        ),
        "/api/v1/acoustics/neutral-curve": frozenset(
            {
                "absorber_amplitude_fraction",
                "absorber_count",
                "absorber_diameter_m",
                "absorber_end_correction_m",
                "absorber_loss_coefficient",
                "absorber_orifice_length_m",
                "absorber_position_m",
                "absorber_prandtl_number",
                "absorber_slot_width_m",
                "absorber_sound_speed_m_s",
                "absorber_tuning_frequency_hz",
                "absorber_viscosity_pa_s",
                "chamber_length_m",
                "chamber_pressure_pa",
                "chamber_radius_m",
                "combustion_length_m",
                "combustion_planes",
                "contraction_ratio",
                "convergent_half_angle_deg",
                "entrance_curvature_ratio",
                "fuel_density_kg_m3",
                "fuel_sound_speed_m_s",
                "fuel_temperature_k",
                "generalized_length_m",
                "oxidizer_density_kg_m3",
                "oxidizer_fuel_ratio",
                "oxidizer_sound_speed_m_s",
                "oxidizer_temperature_k",
                "points",
                "relative_span",
                "sound_speed_factor",
                "tangential_order",
                "throat_curvature_ratio",
            }
        ),
        "/api/v1/acoustics/nozzle-admittance": frozenset(
            {
                "contraction_ratio",
                "convergent_half_angle_deg",
                "entrance_curvature_ratio",
                "gamma",
                "maximum_frequency_hz",
                "radial_index",
                "sound_speed_m_s",
                "tangential_order",
                "throat_curvature_ratio",
                "throat_radius_m",
            }
        ),
        "/api/v1/injection/flashing": frozenset(
            {
                "chamber_pressure_pa",
                "discharge_coefficient",
                "hole_count",
                "hole_diameter_m",
                "upstream_pressure_pa",
                "upstream_temperature_k",
            }
        ),
        "/api/v1/injection/gas-post": frozenset(
            {
                "chamber_pressure_pa",
                "chamber_radius_m",
                "density_kg_m3",
                "fluid_temperature_k",
                "mass_flow_kg_s",
                "maximum_frequency_hz",
                "post_count",
                "post_diameter_m",
                "post_inlet_loss",
                "post_length_m",
                "sound_speed_m_s",
                "total_mass_flow_kg_s",
            }
        ),
        "/api/v1/injection/impinging": frozenset(
            {
                "gas_density_kg_m3",
                "half_angle_deg",
                "jet_diameter_m",
                "jet_velocity_m_s",
                "liquid_density_kg_m3",
                "liquid_viscosity_pa_s",
                "second_jet_angle_deg",
                "second_jet_density_kg_m3",
                "second_jet_diameter_m",
                "second_jet_mass_flow_kg_s",
                "spray_deviation",
                "surface_tension_n_m",
            }
        ),
        "/api/v1/injection/passage": frozenset(
            {
                "chamber_pressure_pa",
                "density_kg_m3",
                "element_count",
                "end_correction_m",
                "exit_pressure_drop_pa",
                "fluid_temperature_k",
                "inlet_pressure_drop_pa",
                "mass_flow_kg_s",
                "maximum_frequency_hz",
                "passage_diameter_m",
                "passage_length_m",
                "sound_speed_m_s",
                "total_mass_flow_kg_s",
            }
        ),
        "/api/v1/injection/plain-orifice": frozenset(
            {
                "chamber_pressure_pa",
                "density_kg_m3",
                "diameter_m",
                "inlet_radius_m",
                "length_m",
                "upstream_pressure_pa",
                "vapor_pressure_pa",
                "viscosity_pa_s",
            }
        ),
        "/api/v1/injection/swirl": frozenset(
            {
                "chamber_length_ratio",
                "density_kg_m3",
                "inlet_arm_ratio",
                "inlet_count",
                "inlet_length_ratio",
                "inlet_loss_coefficient",
                "mass_flow_kg_s",
                "maximum_frequency_hz",
                "nozzle_length_ratio",
                "pressure_drop_pa",
                "spray_half_angle_deg",
                "transit_spread",
                "viscosity_pa_s",
            }
        ),
        "/api/v1/airfoil": frozenset({"angle_of_attack_deg", "panels_per_surface"}),
        "/api/v1/burn/export/sidera": frozenset({"t_start_s"}),
        "/api/v1/burn/report": frozenset(),
        "/api/v1/burn/simulate": frozenset(),
        "/api/v1/case-comparison": frozenset(),
        "/api/v1/chemistry-capabilities": frozenset(),
        "/api/v1/nozzle-flow": frozenset({"back_pressure_pa", "stagnation_pressure_pa", "stagnation_temperature_k"}),
        "/api/v1/frozen-gas-process": frozenset({"efficiency", "inlet_pressure_pa", "inlet_temperature_k", "outlet_pressure_pa"}),
        "/api/v1/frozen-gas-state": frozenset({"density_kg_m3", "enthalpy_j_kg", "entropy_j_kg_k", "internal_energy_j_kg", "pressure_pa", "temperature_k"}),
        "/api/v1/combustion/finite-rate": frozenset({"absolute_tolerance", "pressure_pa", "relative_tolerance", "temperature_k"}),
        "/api/v1/combustion": frozenset({"heat_transfer_j", "outlet_temperature_k", "pressure_pa", "volume_m3"}),
        "/api/v1/combustion-losses": frozenset(
            {
                "area_ratio",
                "boundary_layer_decrement_s",
                "chamber_pressure_pa",
                "characteristic_velocity_efficiency",
                "contraction_ratio",
                "divergence_efficiency",
                "oxidizer_fuel_ratio",
                "throat_radius_m",
            }
        ),
        "/api/v1/combustion-products": frozenset(
            {"area_ratio", "chamber_pressure_pa", "oxidizer_fuel_ratio"}
        ),
        "/api/v1/combustion-stability": frozenset(
            {
                "chamber_length_m",
                "chamber_pressure_pa",
                "chamber_radius_m",
                "combustion_time_lag_s",
                "contraction_ratio",
                "fuel_drop_fraction",
                "oxidizer_drop_fraction",
                "oxidizer_fuel_ratio",
            }
        ),
        "/api/v1/design/chamber-geometry": frozenset(
            {
                "characteristic_length_m",
                "contraction_ratio",
                "convergent_half_angle_deg",
                "throat_area_m2",
            }
        ),
        "/api/v1/design/feed-network": frozenset(
            {
                "chamber_pressure_pa",
                "density_kg_m3",
                "injector_pressure_drop_pa",
                "mass_flow_kg_s",
                "tank_pressure_pa",
                "viscosity_pa_s",
            }
        ),
        "/api/v1/design/injector-orifice": frozenset(
            {
                "density_kg_m3",
                "discharge_coefficient",
                "hole_count",
                "hole_diameter_m",
                "mass_flow_kg_s",
                "pressure_drop_pa",
            }
        ),
        "/api/v1/design/propellant-budget": frozenset(
            {
                "burn_time_s",
                "mass_flow_kg_s",
            }
        ),
        "/api/v1/design/tank-geometry": frozenset(
            {
                "density_kg_m3",
                "diameter_m",
                "dome_height_ratio",
                "envelope_diameter_m",
                "envelope_length_m",
                "liquid_mass_kg",
                "total_length_m",
                "ullage_fraction",
                "ullage_volume_m3",
            }
        ),
        "/api/v1/design/thrust-chamber": frozenset(
            {
                "area_ratio",
                "chamber_pressure_pa",
                "characteristic_length_m",
                "characteristic_velocity_efficiency",
                "contraction_ratio",
                "convergent_half_angle_deg",
                "element_count",
                "fuel_temperature_k",
                "mass_flow_kg_s",
                "oxidizer_fuel_ratio",
                "oxidizer_temperature_k",
                "thrust_coefficient_efficiency",
                "vacuum_thrust_n",
            }
        ),
        "/api/v1/duct-flow": frozenset({"gamma", "mach", "value"}),
        "/api/v1/engine-cycle": frozenset(
            {
                "chamber_mass_flow_kg_s",
                "chamber_pressure_pa",
                "injector_pressure_drop_fraction",
                "inlet_pressure_pa",
                "propellant_density_kg_m3",
                "pump_efficiency",
                "turbine_efficiency",
                "turbine_gamma",
                "turbine_inlet_temperature_k",
                "turbine_pressure_ratio",
                "turbine_specific_heat_j_kg_k",
            }
        ),
        "/api/v1/engine-operating-point": frozenset(
            {
                "active_engine_count",
                "ambient_pressure_pa",
                "chamber_pressure_pa",
                "chamber_specific_impulse_s",
                "commanded_throttle",
                "delivered_thrust_n",
                "dump_mass_flow_kg_s",
                "ideal_thrust_n",
                "oxidizer_fuel_ratio",
                "realized_throttle",
                "system_specific_impulse_s",
            }
        ),
        "/api/v1/entry": frozenset(
            {
                "drag_coefficient",
                "entry_altitude_m",
                "entry_flight_path_angle_deg",
                "entry_velocity_m_s",
                "lift_to_drag",
                "mass_kg",
                "nose_radius_m",
                "reference_area_m2",
            }
        ),
        "/api/v1/equilibrium": frozenset(
            {
                "pressure_pa",
                "reactant_temperature_k",
                "target_enthalpy_j",
                "target_entropy_j_k",
                "target_internal_energy_j",
                "temperature_k",
                "volume_m3",
            }
        ),
        "/api/v1/flat-plate": frozenset({"altitude_m", "length_m", "mach", "wall_temperature_k"}),
        "/api/v1/heat-conduction": frozenset(
            {
                "coolant_heat_transfer_coefficient_w_m2_k",
                "coolant_temperature_k",
                "duration_s",
                "gas_heat_transfer_coefficient_w_m2_k",
                "gas_temperature_k",
                "hot_wall_conductivity_w_m_k",
                "hot_wall_heat_capacity_j_m3_k",
                "hot_wall_thickness_m",
                "initial_temperature_k",
            }
        ),
        "/api/v1/heat-convection": frozenset(
            {"hydraulic_diameter_m", "mass_flux_kg_m2_s", "pressure_pa", "temperature_k"}
        ),
        "/api/v1/wall-transport": frozenset({"pressure_pa", "temperature_k"}),
        "/api/v1/variable-wall-layer": frozenset({
            "distance_along_wall_m", "edge_temperature_k", "edge_velocity_m_s", "pressure_pa",
            "samples", "similarity_extent", "tolerance", "wall_temperature_k",
        }),
        "/api/v1/variable-wall-tube": frozenset({
            "cells", "inner_diameter_m", "inlet_pressure_pa", "inlet_temperature_k", "length_m", "mass_flow_kg_s",
        }),
        "/api/v1/kit-water-rig": frozenset({
            "ambient_heat_transfer_coefficient_w_m2_k", "ambient_temperature_k", "angular_fluid_mixing_ratio", "cells", "harmonics",
            "heater_flux_w_m2", "heater_input_gain", "inlet_pressure_pa", "inlet_temperature_k", "mass_flow_kg_s",
            "nickel_absolute_roughness_m", "outlet_calorimetry_temperature_k", "wall_conductivity_w_m_k",
        }),
        "/api/v1/kit-water-transient": frozenset({
            "ambient_heat_transfer_coefficient_w_m2_k", "ambient_temperature_k", "angular_fluid_mixing_ratio", "axial_cells",
            "axial_thermal_diffusivity_m2_s", "duration_s", "film_flow_time_constant_s", "harmonics", "heater_ambient_conductance_per_sector_w_k", "heater_capacity_per_sector_j_k",
            "heater_contact_resistance_m2_k_w", "heater_flux_w_m2", "initial_temperature_k", "inlet_pressure_pa", "inlet_temperature_k",
            "heater_aluminum_conductivity_w_m_k", "heater_axial_cells_per_piece", "heater_axial_conductance_w_k",
            "heater_separator_conductance_w_k", "heater_separator_heat_capacity_j_k",
            "mass_flow_kg_s", "nickel_absolute_roughness_m", "power_on_time_s", "radial_cells", "sample_interval_s",
            "time_step_s",
        }),
        "/api/v1/kit-water-replay": frozenset({
            "ambient_heat_transfer_coefficient_w_m2_k", "ambient_temperature_k", "angular_fluid_mixing_ratio", "axial_cells",
            "axial_thermal_diffusivity_m2_s", "duration_s", "film_flow_time_constant_s", "harmonics",
            "heater_ambient_conductance_per_sector_w_k", "heater_capacity_per_sector_j_k", "heater_contact_resistance_m2_k_w",
            "heater_aluminum_conductivity_w_m_k", "heater_axial_cells_per_piece", "heater_axial_conductance_w_k",
            "heater_separator_conductance_w_k", "heater_separator_heat_capacity_j_k",
            "initial_temperature_k", "inlet_pressure_pa", "maximum_calorimetry_gap_s", "maximum_input_hold_s",
            "nickel_absolute_roughness_m", "outlet_hold_up_volume_m3", "prehistory_duration_s", "radial_cells",
            "time_origin_s", "time_step_s",
        }),
        "/api/v1/heat-radiation": frozenset(
            {
                "emissivity",
                "exit_radius_m",
                "heat_transfer_coefficient_w_m2_k",
                "inlet_radius_m",
                "length_m",
                "recovery_temperature_k",
            }
        ),
        "/api/v1/ideal-gas": frozenset(
            {"density_kg_m3", "gamma", "gas_constant_j_kg_k", "pressure_pa", "temperature_k"}
        ),
        "/api/v1/integrations/sidera/capabilities": frozenset(),
        "/api/v1/isentropic": frozenset({"gamma", "value"}),
        "/api/v1/isentropic-sweep": frozenset(
            {"gamma", "maximum_mach", "minimum_mach", "point_count"}
        ),
        "/api/v1/launch-vehicle-aero": frozenset(
            {
                "altitude_m",
                "angle_of_attack_deg",
                "body_length_m",
                "crossflow_drag_coefficient",
                "diameter_m",
                "mach",
                "nose_length_m",
            }
        ),
        "/api/v1/loss-budget": frozenset(
            {
                "boundary_layer_efficiency",
                "combustion_efficiency",
                "discharge_coefficient",
                "divergence_efficiency",
                "ideal_specific_impulse_s",
                "ideal_thrust_n",
                "relative_uncertainty",
            }
        ),
        "/api/v1/normal-shock": frozenset({"gamma", "upstream_mach"}),
        "/api/v1/nozzle": frozenset(
            {
                "ambient_pressure_pa",
                "area_ratio",
                "chamber_pressure_pa",
                "chamber_temperature_k",
                "gamma",
                "gas_constant_j_kg_k",
                "throat_area_m2",
            }
        ),
        "/api/v1/nozzle-chemistry": frozenset(
            {
                "ambient_pressure_pa",
                "area_ratio",
                "chamber_pressure_pa",
                "maximum_altitude_m",
                "oxidizer_fuel_ratio",
                "point_count",
                "throat_area_m2",
            }
        ),
        "/api/v1/propellant-critical-flow": frozenset(
            {
                "pressure_pa",
                "temperature_k",
                "throat_diameter_m",
            }
        ),
        "/api/v1/fluid-mixture": frozenset(
            {
                "ethane",
                "methane",
                "nitrogen",
                "oxygen",
                "pressure_pa",
                "propane",
                "temperature_k",
            }
        ),
        "/api/v1/fluctuating-flame": frozenset(
            {
                "dissipation_1_s",
                "fuel_temperature_k",
                "mixture_ratio",
                "oxidizer_temperature_k",
                "pressure_pa",
                "standard_deviation",
            }
        ),
        "/api/v1/wall-life": frozenset(
            {
                "channel_width_m",
                "cold_jacket_temperature_k",
                "cold_strip_temperature_k",
                "creep_exponent",
                "creep_rate_at_100_mpa_1_h",
                "hot_side_temperature_k",
                "hot_time_s",
                "jacket_temperature_k",
                "pressure_difference_pa",
                "rib_width_m",
                "strip_thickness_m",
                "temperature_drop_k",
            }
        ),
        "/api/v1/expander-engine": frozenset(
            {
                "chamber_pressure_pa",
                "fuel_exit_width_m",
                "fuel_flow_kg_s",
                "fuel_injector_drop_pa",
                "fuel_line_drop_pa",
                "fuel_stages",
                "fuel_tank_pressure_pa",
                "fuel_tank_temperature_k",
                "fuel_tip_radius_m",
                "jacket_heat_w",
                "jacket_pressure_drop_pa",
                "oxidizer_exit_width_m",
                "oxidizer_flow_kg_s",
                "oxidizer_injector_drop_pa",
                "oxidizer_speed_ratio",
                "oxidizer_tank_pressure_pa",
                "oxidizer_tank_temperature_k",
                "oxidizer_tip_radius_m",
                "turbine_area_m2",
                "turbine_exit_drop_pa",
                "turbine_mean_radius_m",
                "turbine_stages",
            }
        ),
        "/api/v1/model-error": frozenset(
            {
                "computed_value",
                "coverage",
                "new_place",
            }
        ),
        "/api/v1/acoustics/oscillation-branch": frozenset(
            {
                "fundamental_frequency_hz",
                "gamma",
            }
        ),
        "/api/v1/injection/gas-dome": frozenset(
            {
                "chamber_pressure_pa",
                "density_kg_m3",
                "dome_volume_m3",
                "entrance_area_m2",
                "exit_area_m2",
                "fluid_temperature_k",
                "mass_flow_kg_s",
                "maximum_frequency_hz",
                "passage_inertia_per_m",
                "sound_speed_m_s",
                "total_mass_flow_kg_s",
            }
        ),
        "/api/v1/acoustics/pogo": frozenset(
            {
                "accumulator_heat_capacity_ratio",
                "chamber_time_constant_s",
                "fuel_accumulator_pressure_pa",
                "fuel_accumulator_volume_m3",
                "fuel_cavitation_compliance_m3_pa",
                "fuel_chamber_resistance_pa_s_m3",
                "fuel_density_kg_m3",
                "fuel_inertance_kg_m4",
                "fuel_line_area_m2",
                "fuel_line_length_m",
                "fuel_line_sound_speed_m_s",
                "fuel_liquid_level_m",
                "fuel_liquid_shape",
                "fuel_mass_flow_gain_s",
                "fuel_pump_gain",
                "fuel_pump_shape",
                "fuel_resistance_pa_s_m3",
                "modal_mass_kg",
                "oxidizer_accumulator_pressure_pa",
                "oxidizer_accumulator_volume_m3",
                "oxidizer_cavitation_compliance_m3_pa",
                "oxidizer_chamber_resistance_pa_s_m3",
                "oxidizer_density_kg_m3",
                "oxidizer_inertance_kg_m4",
                "oxidizer_line_area_m2",
                "oxidizer_line_length_m",
                "oxidizer_line_sound_speed_m_s",
                "oxidizer_liquid_level_m",
                "oxidizer_liquid_shape",
                "oxidizer_mass_flow_gain_s",
                "oxidizer_pump_gain",
                "oxidizer_pump_shape",
                "oxidizer_resistance_pa_s_m3",
                "structural_damping_ratio",
                "structural_frequency_hz",
                "thrust_per_pressure_m2",
            }
        ),
        "/api/v1/cooling-channels": frozenset(
            {
                "area_ratio",
                "chamber_length_m",
                "chamber_pressure_pa",
                "channel_count",
                "channel_height_m",
                "channel_helix_angle_deg",
                "channel_width_m",
                "closeout_thickness_m",
                "coolant_inlet_pressure_pa",
                "coolant_inlet_temperature_k",
                "coolant_mass_flow_kg_s",
                "heat_flux_factor",
                "highest_heat_flux_factor",
                "hot_wall_thickness_m",
                "largest_aspect_ratio",
                "maximum_channel_height_m",
                "maximum_channel_width_m",
                "minimum_channel_height_m",
                "minimum_channel_width_m",
                "roughness_m",
                "smallest_land_m",
                "station_count",
                "throat_area_m2",
                "wall_temperature_limit_k",
            }
        ),
        "/api/v1/injection/coaxial-flame": frozenset(
            {
                "annulus_outer_diameter_m",
                "chamber_pressure_pa",
                "element_count",
                "fuel_temperature_k",
                "mass_flow_kg_s",
                "oxidizer_fuel_ratio",
                "oxidizer_temperature_k",
                "post_inner_diameter_m",
                "post_outer_diameter_m",
            }
        ),
        "/api/v1/nozzle-layer": frozenset(
            {
                "area_ratio",
                "chamber_length_m",
                "chamber_pressure_pa",
                "chamber_radius_ratio",
                "half_angle_deg",
                "nodes",
                "oxidizer_fuel_ratio",
                "spacing",
                "throat_area_m2",
                "wall_temperature_k",
            }
        ),
        "/api/v1/nozzle-contour": frozenset(
            {
                "angular_segments",
                "area_ratio",
                "bell_length_fraction",
                "chamber_radius_ratio",
                "characteristic_count",
                "exit_angle_deg",
                "gamma",
                "half_angle_deg",
                "station_count", "step_wall_thickness_m",
                "throat_angle_deg",
                "throat_area_m2",
            }
        ),
        "/api/v1/nozzle-off-design": frozenset(
            {
                "altitude_point_count",
                "ambient_pressure_pa",
                "area_ratio",
                "chamber_pressure_pa",
                "chamber_temperature_k",
                "gamma",
                "gas_constant_j_kg_k",
                "maximum_altitude_m",
                "station_count",
                "throat_area_m2",
            }
        ),
        "/api/v1/nozzle-thermal": frozenset(
            {
                "area_ratio",
                "bell_length_fraction",
                "chamber_pressure_pa",
                "chamber_temperature_k",
                "channel_count",
                "channel_flow_area_m2",
                "channel_length_m",
                "characteristic_count",
                "characteristic_velocity_m_s",
                "coolant_density_kg_m3",
                "coolant_dynamic_viscosity_pa_s",
                "coolant_inlet_temperature_k",
                "coolant_mass_flow_kg_s",
                "coolant_side_heat_transfer_coefficient_w_m2_k",
                "coolant_specific_heat_j_kg_k",
                "dynamic_viscosity_pa_s",
                "gamma",
                "half_angle_deg",
                "hydraulic_diameter_m",
                "laminar_darcy_poiseuille_number",
                "maximum_coolant_temperature_k",
                "prandtl_number",
                "roughness_m",
                "specific_heat_j_kg_k",
                "station_count",
                "throat_area_m2",
                "throat_radius_of_curvature_m",
                "wall_temperature_k",
                "wall_thickness_m",
            }
        ),
        "/api/v1/oblique-shock": frozenset({"gamma", "turning_angle_deg", "upstream_mach"}),
        "/api/v1/of-sweep": frozenset(
            {"area_ratio", "chamber_pressure_pa", "maximum_ratio", "minimum_ratio", "point_count"}
        ),
        "/api/v1/polytropic": frozenset(
            {
                "exponent",
                "gamma",
                "gas_constant_j_kg_k",
                "inlet_pressure_pa",
                "inlet_temperature_k",
                "outlet_pressure_pa",
                "point_count",
            }
        ),
        "/api/v1/propellant-vaporization": frozenset(
            {
                "chamber_length_m",
                "chamber_pressure_pa",
                "contraction_ratio",
                "drop_radius_m",
                "injection_velocity_m_s",
            }
        ),
        "/api/v1/propellants": frozenset(),
        "/api/v1/real-fluid": frozenset({"point_count", "pressure_pa", "temperature_k"}),
        "/api/v1/regen-chamber": frozenset(
            {
                "area_ratio",
                "chamber_length_m",
                "chamber_pressure_pa",
                "channel_count",
                "channel_height_m",
                "channel_helix_angle_deg",
                "channel_width_m",
                "closeout_thickness_m",
                "coolant_inlet_pressure_pa",
                "coolant_inlet_temperature_k",
                "coolant_mass_flow_kg_s",
                "heat_flux_factor",
                "hot_wall_thickness_m",
                "roughness_m",
                "station_count",
                "throat_area_m2",
            }
        ),
        "/api/v1/rocket-equation": frozenset(
            {
                "delta_v_m_s",
                "effective_exhaust_velocity_m_s",
                "final_mass_kg",
                "initial_mass_kg",
                "specific_impulse_s",
            }
        ),
        "/api/v1/rocket-performance": frozenset({"chamber_pressure_pa", "oxidizer_fuel_ratio"}),
        "/api/v1/sass/mission": frozenset(
            {"bus_dry_mass_kg", "fixed_reserve_kg", "residual_fraction"}
        ),
        "/api/v1/species": frozenset(),
        "/api/v1/staging": frozenset({"payload_mass_kg", "resolution", "target_delta_v_m_s"}),
        "/api/v1/stagnation": frozenset(
            {"gamma", "gas_constant_j_kg_k", "mach", "static_pressure_pa", "static_temperature_k"}
        ),
        "/api/v1/supersonic-body": frozenset(
            {"airfoil_half_angle_deg", "angle_of_attack_deg", "cone_half_angle_deg", "mach"}
        ),
        "/api/v1/thermal-properties": frozenset(
            {
                "maximum_temperature_k",
                "minimum_temperature_k",
                "point_count",
                "pressure_pa",
                "temperature_k",
            }
        ),
        "/api/v1/thermo-process": frozenset(
            {
                "efficiency",
                "gamma",
                "gas_constant_j_kg_k",
                "inlet_pressure_pa",
                "inlet_temperature_k",
                "outlet_pressure_pa",
            }
        ),
        "/api/v1/thrust": frozenset(
            {
                "ambient_pressure_pa",
                "burn_time_s",
                "exit_area_m2",
                "exit_pressure_pa",
                "exit_velocity_m_s",
                "mass_flow_kg_s",
            }
        ),
        "/api/v1/transient/blowdown": frozenset(
            {
                "cant_efficiency",
                "chamber_pressure_exponent",
                "chamber_pressure_pa",
                "delivered_thrust_n",
                "initial_pressure_pa",
                "initial_propellant_mass_kg",
                "initial_ullage_volume_m3",
                "max_points",
                "maximum_mass_step_kg",
                "maximum_refinements",
                "maximum_supply_pressure_pa",
                "minimum_supply_pressure_pa",
                "polytropic_exponent",
                "propellant_density_kg_m3",
                "reference_supply_pressure_pa",
                "relative_tolerance",
                "reserve_mass_kg",
                "specific_impulse_pressure_exponent",
                "system_specific_impulse_s",
                "thrust_pressure_exponent",
            }
        ),
        "/api/v1/transient/calibration": frozenset(
            {"coverage", "coverage_factor", "maximum_iterations", "relative_tolerance"}
        ),
        "/api/v1/transient/electric": frozenset(
            {
                "available_power_w",
                "duty_cycle",
                "power_margin_w",
                "propellant_mass_kg",
                "propellant_reserve_kg",
                "sweep_maximum_power_w",
                "sweep_minimum_power_w",
                "sweep_points",
                "up_switch_hysteresis_w",
                "vehicle_mass_kg",
            }
        ),
        "/api/v1/transient/feed-line": frozenset(
            {
                "ambient_pressure_pa",
                "bottle_gas_temperature_k",
                "bottle_heat_transfer_w_k",
                "bottle_pressure_pa",
                "bottle_volume_m3",
                "bottle_wall_temperature_k",
                "feed_line_resistance_pa_s2_kg2",
                "line_compliance_kg_pa",
                "line_inertance_pa_s2_kg",
                "line_mass_flow_kg_s",
                "line_resistance_pa_s2_kg2",
                "manifold_pressure_pa",
                "maximum_absolute_flow_kg_s",
                "maximum_manifold_pressure_pa",
                "maximum_tank_pressure_pa",
                "minimum_bottle_pressure_margin_pa",
                "minimum_injector_pressure_pa",
                "minimum_manifold_pressure_pa",
                "minimum_propellant_mass_kg",
                "pressurant_gamma",
                "pressurant_gas_constant_j_kg_k",
                "propellant_density_kg_m3",
                "propellant_mass_kg",
                "regulator_discharge_coefficient",
                "regulator_full_open_error_pa",
                "regulator_maximum_area_m2",
                "regulator_opening",
                "regulator_set_pressure_pa",
                "relative_time_s",
                "sweep_points",
                "tank_gas_temperature_k",
                "tank_heat_transfer_w_k",
                "tank_internal_volume_m3",
                "tank_pressure_pa",
                "tank_wall_temperature_k",
                "valve_time_constant_s",
                "vehicle_mass_kg",
            }
        ),
        "/api/v1/transient/pulse-mode": frozenset(
            {
                "delta_v_m_s",
                "initial_mass_kg",
                "max_points",
                "maximum_on_time_s",
                "minimum_off_time_s",
                "propellant_budget_kg",
                "pulse_off_time_s",
                "steady_mass_flow_kg_s",
                "steady_thrust_n",
                "sweep_points",
            }
        ),
        "/api/v1/transient/regulated-feed": frozenset(
            {
                "ambient_pressure_pa",
                "bottle_gas_temperature_k",
                "bottle_heat_transfer_w_k",
                "bottle_pressure_pa",
                "bottle_volume_m3",
                "bottle_wall_temperature_k",
                "demand_sweep_maximum_flow_kg_s",
                "feed_line_resistance_pa_s2_kg2",
                "initial_mass_flow_kg_s",
                "maximum_tank_pressure_pa",
                "minimum_bottle_pressure_margin_pa",
                "minimum_injector_pressure_pa",
                "minimum_propellant_mass_kg",
                "pressurant_gamma",
                "pressurant_gas_constant_j_kg_k",
                "propellant_density_kg_m3",
                "propellant_mass_kg",
                "regulator_discharge_coefficient",
                "regulator_full_open_error_pa",
                "regulator_maximum_area_m2",
                "regulator_opening",
                "regulator_set_pressure_pa",
                "relative_time_s",
                "relaxation",
                "sweep_points",
                "tank_gas_temperature_k",
                "tank_heat_transfer_w_k",
                "tank_internal_volume_m3",
                "tank_pressure_pa",
                "tank_wall_temperature_k",
                "valve_time_constant_s",
                "vehicle_mass_kg",
            }
        ),
        "/api/v1/transient/scenarios": frozenset(
            {
                "burn_duration_s",
                "chamber_pressure_pa",
                "delivered_thrust_n",
                "max_points",
                "maximum_step_s",
                "system_specific_impulse_s",
                "throttle",
            }
        ),
        "/api/v1/transient/timeline": frozenset(
            {
                "end_time_s",
                "fuel_mass_kg",
                "initial_vehicle_mass_kg",
                "max_points",
                "oxidizer_mass_kg",
            }
        ),
        "/api/v1/transient/uncertainty": frozenset(
            {
                "cant_efficiency",
                "chamber_pressure_exponent",
                "chamber_pressure_pa",
                "convergence_tolerance",
                "delivered_thrust_n",
                "histogram_bins",
                "initial_pressure_pa",
                "initial_propellant_mass_kg",
                "initial_ullage_volume_m3",
                "integration_relative_tolerance",
                "maximum_mass_step_kg",
                "maximum_supply_pressure_pa",
                "minimum_supply_pressure_pa",
                "polytropic_exponent",
                "propellant_density_kg_m3",
                "reference_supply_pressure_pa",
                "reserve_mass_kg",
                "sample_count",
                "seed",
                "specific_impulse_pressure_exponent",
                "system_specific_impulse_s",
                "thrust_pressure_exponent",
            }
        ),
        "/api/v1/transpiration-cooling": frozenset(
            {
                "coolant_specific_heat_j_kg_k",
                "coolant_temperature_k",
                "radiative_heat_flux_w_m2",
                "recovery_temperature_k",
                "target_wall_temperature_k",
                "unblown_heat_transfer_coefficient_w_m2_k",
                "wall_efficiency",
            }
        ),
        "/api/v1/two-phase-band": frozenset(
            {
                "condensed_mass_fraction",
                "ideal_specific_impulse_s",
                "ideal_thrust_n",
                "maximum_particle_coupling_efficiency",
                "minimum_particle_coupling_efficiency",
                "reference_pressure_thrust_n",
            }
        ),
        "/api/v1/uncertainty": frozenset(),
        "/api/v1/wing": frozenset(
            {
                "angle_of_attack_deg",
                "aspect_ratio",
                "section_lift_slope_per_rad",
                "taper_ratio",
                "tip_twist_deg",
            }
        ),
        "/api/v1/workspace": frozenset(),
    }
)


EXACT_INTEGER_FIELDS = MappingProxyType(
    {
        "/api/v1/verification/cavity": frozenset({"max_steps", "nodes"}),
        "/api/v1/water-equilibrium": frozenset(),
        "/api/v1/water-volume-energy": frozenset(),
        "/api/v1/water-pressure-enthalpy": frozenset(),
        "/api/v1/water-pressure-entropy": frozenset(),
        "/api/v1/acoustics/chamber-modes": frozenset(),
        "/api/v1/acoustics/limit-cycle": frozenset(),
        "/api/v1/acoustics/neutral-curve": frozenset(),
        "/api/v1/acoustics/nozzle-admittance": frozenset(),
        "/api/v1/injection/flashing": frozenset(),
        "/api/v1/injection/gas-post": frozenset(),
        "/api/v1/injection/impinging": frozenset(),
        "/api/v1/injection/passage": frozenset(),
        "/api/v1/injection/plain-orifice": frozenset(),
        "/api/v1/injection/swirl": frozenset(),
        "/api/v1/airfoil": frozenset(),
        "/api/v1/burn/export/sidera": frozenset(),
        "/api/v1/burn/report": frozenset(),
        "/api/v1/burn/simulate": frozenset(),
        "/api/v1/case-comparison": frozenset(),
        "/api/v1/chemistry-capabilities": frozenset(),
        "/api/v1/nozzle-flow": frozenset(),
        "/api/v1/frozen-gas-process": frozenset(),
        "/api/v1/frozen-gas-state": frozenset(),
        "/api/v1/combustion/finite-rate": frozenset(),
        "/api/v1/combustion": frozenset(),
        "/api/v1/combustion-losses": frozenset(),
        "/api/v1/combustion-products": frozenset(),
        "/api/v1/combustion-stability": frozenset(),
        "/api/v1/design/chamber-geometry": frozenset(),
        "/api/v1/design/feed-network": frozenset(),
        "/api/v1/design/injector-orifice": frozenset(),
        "/api/v1/design/propellant-budget": frozenset(),
        "/api/v1/design/tank-geometry": frozenset(),
        "/api/v1/design/thrust-chamber": frozenset(),
        "/api/v1/duct-flow": frozenset(),
        "/api/v1/engine-cycle": frozenset(),
        "/api/v1/engine-operating-point": frozenset(),
        "/api/v1/entry": frozenset(),
        "/api/v1/equilibrium": frozenset(),
        "/api/v1/flat-plate": frozenset(),
        "/api/v1/heat-conduction": frozenset(),
        "/api/v1/heat-convection": frozenset(),
        "/api/v1/wall-transport": frozenset(),
        "/api/v1/variable-wall-layer": frozenset(),
        "/api/v1/variable-wall-tube": frozenset(),
        "/api/v1/kit-water-rig": frozenset(),
        "/api/v1/kit-water-transient": frozenset(),
        "/api/v1/kit-water-replay": frozenset(),
        "/api/v1/heat-radiation": frozenset(),
        "/api/v1/ideal-gas": frozenset(),
        "/api/v1/integrations/sidera/capabilities": frozenset(),
        "/api/v1/isentropic": frozenset(),
        "/api/v1/isentropic-sweep": frozenset(),
        "/api/v1/launch-vehicle-aero": frozenset(),
        "/api/v1/loss-budget": frozenset(),
        "/api/v1/normal-shock": frozenset(),
        "/api/v1/nozzle": frozenset(),
        "/api/v1/nozzle-chemistry": frozenset(),
        "/api/v1/propellant-critical-flow": frozenset(),
        "/api/v1/fluid-mixture": frozenset(),
        "/api/v1/fluctuating-flame": frozenset(),
        "/api/v1/wall-life": frozenset(),
        "/api/v1/expander-engine": frozenset(),
        "/api/v1/model-error": frozenset(),
        "/api/v1/acoustics/oscillation-branch": frozenset(),
        "/api/v1/injection/gas-dome": frozenset(),
        "/api/v1/acoustics/pogo": frozenset(),
        "/api/v1/cooling-channels": frozenset(),
        "/api/v1/injection/coaxial-flame": frozenset(),
        "/api/v1/nozzle-layer": frozenset(),
        "/api/v1/nozzle-contour": frozenset(),
        "/api/v1/nozzle-off-design": frozenset(),
        "/api/v1/nozzle-thermal": frozenset(),
        "/api/v1/oblique-shock": frozenset(),
        "/api/v1/of-sweep": frozenset(),
        "/api/v1/polytropic": frozenset(),
        "/api/v1/propellant-vaporization": frozenset(),
        "/api/v1/propellants": frozenset(),
        "/api/v1/real-fluid": frozenset(),
        "/api/v1/regen-chamber": frozenset(),
        "/api/v1/rocket-equation": frozenset(),
        "/api/v1/rocket-performance": frozenset(),
        "/api/v1/sass/mission": frozenset(),
        "/api/v1/species": frozenset(),
        "/api/v1/staging": frozenset(),
        "/api/v1/stagnation": frozenset(),
        "/api/v1/supersonic-body": frozenset(),
        "/api/v1/thermal-properties": frozenset(),
        "/api/v1/thermo-process": frozenset(),
        "/api/v1/thrust": frozenset(),
        "/api/v1/transient/blowdown": frozenset(),
        "/api/v1/transient/calibration": frozenset(),
        "/api/v1/transient/electric": frozenset(),
        "/api/v1/transient/feed-line": frozenset(),
        "/api/v1/transient/pulse-mode": frozenset(),
        "/api/v1/transient/regulated-feed": frozenset(),
        "/api/v1/transient/scenarios": frozenset(),
        "/api/v1/transient/timeline": frozenset(),
        "/api/v1/transient/uncertainty": frozenset(),
        "/api/v1/transpiration-cooling": frozenset(),
        "/api/v1/two-phase-band": frozenset(),
        "/api/v1/uncertainty": frozenset({"sample_count", "seed", "sobol_base_samples"}),
        "/api/v1/wing": frozenset(),
        "/api/v1/workspace": frozenset(),
    }
)


NUMERIC_FIELDS = MappingProxyType(
    {path: NUMBER_FIELDS[path] | EXACT_INTEGER_FIELDS[path] for path in NUMBER_FIELDS}
)
