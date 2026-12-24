"""Create a source-bound inventory and an explicitly unachieved hardware evidence ledger.

References: NASA-7009B data pedigree, verification/validation domains and reporting;
NASA ESTO hardware TRL5. This is a gap ledger, not an automated readiness assessor.
"""

import ast
import hashlib
import json
import platform
import sys
from dataclasses import asdict
from pathlib import Path

from rocket_propulsion.studies.sass import REFERENCES, list_thrusters, nominal_operating_point

ROOT = Path(__file__).resolve().parents[1]
FEED_REVIEW = {
    "feed_system.py": {"IdealPressurantGas.__post_init__", "IdealPressurantGas.specific_heat_cv_j_kg_k",
        "IdealPressurantGas.specific_heat_cp_j_kg_k", "RegulatedFeedSystem._regulator_flow",
        "RegulatedFeedSystem._ullage_volume", "RegulatedFeedSystem._pressures",
        "RegulatedFeedSystem.initial_state", "RegulatedFeedSystem.evaluate",
        "RegulatedFeedDerivative.__post_init__", "FeedPressurePartials.__post_init__",
        "RegulatedFeedEvaluation.__post_init__"},
    "feed_line.py": {"DynamicFeedLine.evaluate", "DynamicFeedLinePartials.__post_init__",
                     "DynamicFeedLineDerivative.__post_init__",
                     "DynamicFeedLineEvaluation.__post_init__",
                     "evaluate_dynamic_feed_propulsion",
                     "DynamicFeedPropulsionEvaluation.reverse_flow_event_extension"},
    "bipropellant.py": {"BipropellantDynamicFeedCoupling.evaluate",
                       "BipropellantDynamicFeedEvaluation.reverse_flow_event_extension",
                       "BipropellantDynamicFeedConfiguration.__post_init__",
                       "BipropellantDynamicFeedState.__post_init__",
                       "BipropellantMixtureRatioEventSurface.__post_init__",
                       "BipropellantMixtureRatioEventSurface.value",
                       "BipropellantDynamicFeedCoupling.__post_init__",
                       "_finite_quotient", "_mixture_ratio_partial",
                       "_finite_columns", "_finite_pairs",
                       "BipropellantCoupledPartials.__post_init__",
                       "BipropellantDynamicFeedEvaluation.__post_init__"},
    "exact.py": {"exact_fraction", "finite_rational"},
}
BRIDGE_FLOW_REVIEW = {"_mass_profile", "_mass_profile.channel",
                     "PropagatorPropulsionBridge._evaluate",
                     "PropagatorPropulsionBridge._evaluate.state_parameter_partials",
                     "PropagatorPropulsionBridge._evaluate.state_condition_partials"}
PULSE_REVIEW = {"PulseModeThruster.plan_delta_v" + suffix for suffix in (
    "", ".delta_v", ".widest", ".low_end", ".high_end")}
PULSE_REVIEW.add("PulseModeThruster._solve_budget_width")
API_REVIEW = {
    "api/capabilities.py": {"_failed_probe", "SideraCapabilityProbe", "SideraCapabilityProbe.__init__",
                            "SideraCapabilityProbe._run", "SideraCapabilityProbe.snapshot"},
    "api/routes.py": {"sidera_capabilities_route"},
}
DIRECTION_REVIEW = {
    "propagator.py": {"PropagatorPropulsionBridge._evaluate"},
    "direction.py": {"_DirectionGeometry", "_DirectionGeometry.project", "_DirectionGeometry.jacobian",
                     "direction_geometry"},
    "throttleable.py": {"ThrottleableEngineModel.evaluate"},
    "electric.py": {"PowerLimitedPropulsionModel.evaluate"},
}
THROTTLE_FLOW_REVIEW = {"ThrottleableEngineModel.__post_init__", "ThrottleableEngineModel.evaluate",
                        "ThrottleableEngineModel.mass_closure"}
NUMERICAL_POLICY_REVIEW = {
    "serialization.py": {"_require_numerical_policies"},
    "propagator.py": {"PropagatorPropulsionBridge.from_dict"},
    "electric.py": {"PowerLimitedPropulsionModel.from_dict"},
    "throttleable.py": {"ThrottleableEngineModel.from_dict"},
}
CUBIC_REVIEW = {
    "exact.py": {"finite_ratio"},
    "interpolation.py": {"pchip_slopes", "_pchip_rational_slopes",
                         "_pchip_rational_slopes.end_slope", "_hermite_coefficients", "_hermite_segment"},
    "throttleable.py": {"MonotoneCubicCurve.__post_init__", "MonotoneCubicCurve.evaluate",
                        "MonotoneCubicCurve._evaluate_checked", "MonotoneCubicCurve._value_checked",
                        "ThrottleableEngineModel.manifest"},
    "pulse_mode.py": {"PulseModeThruster._raw", "PulseModeThruster._raw_values", "PulseModeThruster.manifest",
                      "PulseModeThruster.from_dict"},
    "performance_surface.py": {"RectilinearPerformanceSurface._hermite_derivatives",
                               "RectilinearPerformanceSurface._evaluate_hermite",
                               "RectilinearPerformanceSurface.evaluate",
                               "RectilinearPerformanceSurface.to_dict",
                               "RectilinearPerformanceSurface.from_dict"},
}
MULTILINEAR_REVIEW = {
    "interpolation.py": {"_multilinear_terms"},
    "performance_surface.py": {"RectilinearPerformanceSurface.evaluate",
                               "RectilinearPerformanceSurface.to_dict",
                               "RectilinearPerformanceSurface.from_dict"},
    "stream_performance.py": {"RectilinearStreamPerformanceSurface.evaluate",
                              "RectilinearStreamPerformanceSurface.to_dict",
                              "RectilinearStreamPerformanceSurface.from_dict"},
}
INVENTORY_CLOSURE_REVIEW = {
    "mass_closure.py": {"_inventory_ledger", "_closure_ratio"},
    "propagator.py": {"PropellantMassClosure.__post_init__", "PropellantMassClosure.is_closed",
                      "PropagatorPropulsionBridge.mass_closure"},
    "electric.py": {"PowerLimitedPropulsionModel.mass_closure"},
    "throttleable.py": {"ThrottleableEngineModel.mass_closure"},
}
CONSTANT_BURN_REVIEW = {"_negative_exponential", "_mass_log", "_target_duration", "simulate_constant_burn"}
PROFILE_BURN_REVIEW = {
    "models.py": {"ThrottleSegment.__post_init__", "ThrottleSegment.exposure_s",
                  "ThrottleSchedule.__post_init__", "ThrottleSchedule.total_duration_s", "ThrottleSchedule.total_exposure_s"},
    "profiles.py": {"ScheduleInterval.__post_init__", "ScheduleInterval.duration_s", "ScheduleInterval.exposure_s",
                    "ScheduleInterval.throttle_first_moment_s2", "_ScheduleSlice", "_ScheduleSlice.exposure",
                    "_ScheduleSlice.moment", "_schedule_totals", "_schedule_slices", "_schedule_integrals",
                    "_sqrt_fraction", "_inverse_exposure", "resolved_schedule_intervals", "integrated_throttle",
                    "throttle_first_moment", "time_for_integrated_throttle", "ProfiledPerformanceProvider.discontinuities_s"},
    "profile_integration.py": {"_required_exposure", "_tank_rates", "_tank_masses_at_exposure", "_residual_upper",
                               "_point", "_build_profile", "_profile_cutoff", "simulate_profiled_burn"},
    "integration.py": {"_negative_exponential", "_mass_log", "_target_duration"},
}
ADAPTER_DIRECTION_REVIEW = {
    "integrations/direction.py": {"_directed_vector", "_stored_unit_direction"},
    "integrations/sidera.py": {"_normalized_direction", "_validated_export_inputs", "export_sidera_artifact",
                               "to_native_finite_burn", "to_native_maneuver_plan"},
    "integrations/sidera_ensemble.py": {"_unit_direction", "SideraEnsembleBurnJob.__post_init__",
                                       "SideraEnsembleHandoff.to_dict", "SideraEnsembleHandoff.from_dict",
                                       "export_sidera_ensemble_handoff"},
    "integrations/lunaris.py": {"lunaris_impulsive_equivalents", "LunarisImpulsiveEquivalent.to_lunaris"},
    "propulsion/burns/direction.py": {"direction_geometry", "_DirectionGeometry.project"},
}


RECORD_CONTRACT_CLASSES = {
    'PropellantFlow', 'EngineOperatingPoint', 'TankDefinition', 'BurnTarget', 'BurnDefinition',
    'PropulsionState', 'BurnProfilePoint', 'ThrottleSegment', 'ThrottleSchedule',
    'ProfiledBurnPoint', 'BurnSummary', 'IntegrationEvidence', 'BurnResult', 'ProfiledBurnResult',
}
RECORD_CONTRACT_REVIEW = {
    'models.py': RECORD_CONTRACT_CLASSES | {name+'.__post_init__' for name in RECORD_CONTRACT_CLASSES}
        | {'PropellantRole', 'FlowDestination', 'BurnTargetKind', 'CutoffReason',
           '_finite_nonnegative', '_finite_positive', '_boolean', '_enum', '_utf8',
           '_model_fields', '_model_strings', '_inventory_pairs', '_point_contract', '_result_contract'},
    'serialization.py': {'burn_result_to_dict', 'burn_result_to_json', '_record_data', '_array',
                         'burn_result_from_dict', 'burn_result_from_dict.record',
                         '_unique_object', '_reject_constant', 'burn_result_from_json'},
}

FREE_SPACE_REVIEW = {
    'gauss_legendre', '_gauss_legendre_rule', '_gauss_legendre_rule.legendre', '_decimal',
    '_mass_intervals', '_mass_intervals.mass_at', '_quadrature', '_bernstein_enclosure',
    '_mass_log_enclosure', '_upper_output', 'FreeSpaceBurnMetrics',
    '_reference_integrals', '_exact_integrals', '_constant_exhaust',
    '_range_output', '_range_output.rounded',
    'FreeSpaceBurnMetrics.__post_init__', 'free_space_burn_metrics',
}
REGENERATIVE_REVIEW = {
    'thermodynamics/regenerative.py': {'RegenerativeInputs','RegenerativeInputs.__post_init__','_warnings',
        'RegenerativeCoolingResult','RegenerativeCoolingResult.__post_init__','_solve','calculate_regenerative_cooling'},
    'thermodynamics/regenerative_numerics.py': {'_ledgers','_exact_argument','_decimal_log_integer','_argument_bounds',
        '_friction_basis','_friction_bounds','_optional_output','_values','_values.pressure_bounds'},
    'api/routes.py': {'calculate_nozzle_thermal_route'},
}
GEOMETRY_EXPORT_REVIEW = {
    'geometry/export.py': {'_owned', 'ContourExportInputs', 'ContourExportInputs.__post_init__',
        'ContourExportBundle', 'ContourExportBundle.__post_init__', '_csv', '_svg', '_svg.point',
        '_dxf', '_normal_and_triangle', '_stl', '_render', 'export_nozzle_contour'},
    'geometry/export_numerics.py': {'_rounding_cell', '_check_geometry', '_ring', '_unit_normal'},
    'api/routes.py': {'calculate_nozzle_contour_route'},
}
MOC_UNIT_REVIEW = {
    'geometry/moc_unit_process.py': {'_owned','MocFlowPoint','MocFlowPoint.__post_init__',
        'MocUnitInputs','MocUnitInputs.__post_init__','_coefficients','_intersection','_midpoint_equations',
        '_coordinate_cell_radius','_residual','_upper_residual','_point_from_velocity','_check_output_topology','_solve',
        'MocUnitResult','MocUnitResult.__post_init__','solve_moc_interior_point'},
}
MOC_BOUNDARY_REVIEW = {
    'geometry/moc_boundary.py': {'_common','MocAxisInputs','MocAxisInputs.__post_init__',
        'MocWallSegment','MocWallSegment.__post_init__','MocWallInputs','MocWallInputs.__post_init__',
        '_axis_derivative_terms','_axis_rows','_axis_metrics','_axis_topology','_optional_source','_pack','_solve_axis',
        '_wall_slope','_wall_angle','_wall_position','_wall_topology','_wall_rows','_wall_metrics','_solve_wall',
        'MocBoundaryResult','MocBoundaryResult.__post_init__','solve_moc_axis_point','solve_moc_wall_point'},
}
MOC_DEPARTURE_REVIEW = {
    'geometry/moc_axis_departure.py': {'MocAxisDepartureInputs','MocAxisDepartureInputs.__post_init__',
        '_parents','_axis_expansion','_rows','_metrics','_private_topology','_stored_topology','_pack','_solve',
        'MocAxisDepartureResult','MocAxisDepartureResult.__post_init__','solve_moc_axis_departure'},
}
MOC_FIELD_REVIEW = {
    'geometry/moc_field.py': {'_bounded', 'MocFieldInputs', 'MocFieldInputs.__post_init__',
        '_cross', '_check_cell', '_cells', '_check_front', '_flux_state', '_edge_flux',
        '_mass_metrics', '_solve', 'MocFieldResult', 'MocFieldResult.__post_init__', 'solve_moc_field'},
}
NASA9_CATALOGUE_REVIEW = {
    'thermochemistry/nasa_polynomials.py': {'_rounded','_export','_exact_terms','_owned_intervals',
        'NasaPolynomialInterval','NasaPolynomialInterval.__post_init__','NasaPolynomialInterval.contains',
        'NasaPolynomialInterval._temperature','NasaPolynomialInterval._terms',
        'NasaPolynomialInterval.cp_molar_j_mol_k','NasaPolynomialInterval.enthalpy_molar_j_mol',
        'NasaPolynomialInterval.entropy_molar_j_mol_k'},
    'thermochemistry/species.py': {'Species','Species.__post_init__','Species.minimum_temperature_k',
        'Species.maximum_temperature_k','Species._interval','Species.properties','_species_properties',
        '_parse_species','_catalogue_document','_catalogue_document.build','_species_catalog',
        'species_catalog','get_species'},
}
MIXTURE_FORWARD_REVIEW = {
    'thermochemistry/mixtures.py': {'_owned_species','_bounded','_basis','_positive','_canonical',
        'MixtureComponent','MixtureComponent.__post_init__','Mixture','Mixture.__post_init__',
        'Mixture._display_inputs','Mixture.from_fractions','Mixture.molecular_mass_kg_mol',
        'Mixture.minimum_temperature_k','Mixture.maximum_temperature_k','Mixture.properties',
        'MixtureProperties','MixtureProperties.__post_init__'},
    'thermochemistry/mixture_numerics.py': {'_rational','_composition','_coalesced','_ledger','_log_basis',
        '_log_basis.add','_integer_log','_log_export','_forward'},
}
HALL_THROAT_REVIEW = {
    'geometry/hall_throat.py': {'HallThroatModel', 'HallThroatModel.__post_init__', '_coefficients',
        'HallThroatInputs', 'HallThroatInputs.__post_init__', '_upper', '_signed_root', '_optional',
        '_ledgers', '_evaluate', 'HallThroatResult', 'HallThroatResult.__post_init__', 'evaluate_hall_throat',
        '_add', '_scale', '_multiply', '_at', '_sonic_polynomial', '_positive_on_interval',
        'HallSonicInputs', 'HallSonicInputs.__post_init__', '_float_bounds', '_root_bounds', '_radial_bounds',
        '_locate', 'HallSonicResult', 'HallSonicResult.__post_init__', 'locate_hall_sonic_point'},
}
BARTZ_REVIEW = {
    'thermodynamics/heat_transfer.py': {'_owned','BartzContourStation','BartzContourStation.__post_init__',
        '_rounding_cell','BartzContour','BartzContour.__post_init__','_contour','BartzInputs','BartzInputs.__post_init__',
        'HeatFluxStation','HeatFluxStation.__post_init__','_warnings','BartzHeatTransferResult',
        'BartzHeatTransferResult.__post_init__','_solve','calculate_bartz_heat_transfer'},
    'thermodynamics/bartz_numerics.py': {'_power','_signed_output','_profile','_peak_index','_profile_exports'},
    'api/routes.py': {'calculate_nozzle_thermal_route'},
}
STAGING_REVIEW = {
    'propulsion/staging.py': {'StageDefinition', 'StageDefinition.__post_init__', '_stage',
        'StagingInputs', 'StagingInputs.__post_init__', '_inputs', '_units', '_literal_fields',
        'StageSolution', 'StageSolution.__post_init__', 'StagingOptimizationResult',
        'StagingOptimizationResult.__post_init__', '_solve', '_mass_factor', '_mass_factor.evaluate', 'optimize_staging'},
    'propulsion/staging_numerics.py': {'_exponent', '_feasible', '_state', '_increment_identity',
        '_compare_increment', '_allocate', '_ledger', '_objective_polynomial', '_grid_difference',
        '_grid_difference.evaluate', '_exports', '_exports.fraction'},
    'api/routes.py': {'calculate_staging_route'},
}
TWO_PHASE_REVIEW = {
    'propulsion/two_phase.py': {'TwoPhaseInputs', 'TwoPhaseInputs.__post_init__', '_retained_inputs',
        '_two_phase_warnings', 'TwoPhasePerformanceBand', 'TwoPhasePerformanceBand.__post_init__',
        '_nonpositive_algebraic', '_endpoint', '_band_values', 'calculate_two_phase_band'},
    'api/routes.py': {'calculate_two_phase_band_route'},
}
LOSS_FACTOR_REVIEW = {
    'propulsion/losses.py': {'_checked_correlation', 'LossBudgetInputs', 'LossBudgetInputs.__post_init__',
        '_owned', 'LossTerm', 'LossTerm.__post_init__', 'PerformanceLossBudget',
        'PerformanceLossBudget.__post_init__', '_ledgers', '_term_values', '_relative_variances',
        '_budget_values', 'calculate_loss_budget'},
    'api/routes.py': {'calculate_loss_budget_route'},
}
CYCLE_COMPONENT_REVIEW = {
    'propulsion/cycles.py': {'EngineCycleInputs','EngineCycleInputs.__post_init__',
        'EngineCycleResult','EngineCycleResult.__post_init__','_cycle_warnings',
        '_cycle_values','calculate_engine_cycle'},
    'core/exact.py': {'integer_root'},
    'propulsion/cycle_numerics.py': {'_exact_turbine_work','_work_bounds',
        '_work_relation','_power_feasible','_fraction_outputs','_dependent_bounds',
        'component_power_outputs','component_power_outputs.<lambda@126:41>',
        'component_power_outputs.bounds','component_power_outputs.<lambda@138:53>'},
    'api/routes.py': {'calculate_engine_cycle_route'},
}
PERFORMANCE_REVIEW = {
    'propulsion/performance.py': {'RocketEquationResult', 'RocketEquationResult.__post_init__',
        'ThrustResult', 'ThrustResult.__post_init__', '_positive', '_performance_values',
        '_rocket_values', 'calculate_rocket_equation', '_thrust_values', 'calculate_thrust'},
    'core/exact.py': {'positive_enclosed_output'},
    'propulsion/performance_numerics.py': {'_scaled_log',
        '_scaled_log.evaluate', '_exp_interval', '_scaled_exp', '_scaled_exp.evaluate',
        '_scaled_exp_complement', '_scaled_exp_complement.evaluate', '_inverse_mass_outputs'},
    'api/routes.py': {'calculate_rocket_equation_route', 'calculate_thrust_route'},
}
STUDY_SAMPLING_REVIEW = {
    'studies/sampling.py': {'_FrozenValues', '_FrozenValues.__new__',
        '_FrozenValues.__init__', '_FrozenValues._immutable', '_FrozenValues.copy',
        '_FrozenValues.__deepcopy__', '_FrozenValues.__reduce_ex__', '_owned_values',
        'ParameterRange', 'ParameterRange.__post_init__', 'SweepPoint', 'SweepPoint.__post_init__',
        'SensitivityRecord', 'SensitivityRecord.__post_init__', 'UncertaintyResult',
        'UncertaintyResult.__post_init__', '_validate_ranges', '_count', '_controls',
        '_method', '_affine', 'latin_hypercube_samples', 'monte_carlo_samples',
        '_evaluator', 'parameter_sweep', '_percentile', '_correlation', '_summaries',
        '_sensitivities', '_sensitivities.<lambda@272:26>', '_warnings', 'propagate_uncertainty'},
    'api/routes.py': {'_number', '_study_request_integer', '_uncertainty_delta_v',
        '_validate_uncertainty_physical_ranges', 'calculate_uncertainty_route'},
}
SAMPLE_SUMMARY_REVIEW = {
    'propulsion/burns/sample_statistics.py': {'_SampleLedger', 'sample_ledger',
        'linear_quantile', '_affine_sqrt_output', '_affine_sqrt_output.compare',
        'pearson', '_relative_exact', '_deviation_relative_change'},
    'propulsion/burns/uncertainty.py': {'PropulsionMetricStatistics.__post_init__',
        'PropulsionSensitivity.__post_init__', 'SamplingConvergenceEvidence.__post_init__',
        'BlowdownUncertaintySample.__post_init__', 'BlowdownUncertaintyResult.__post_init__',
        '_percentile', '_statistics', '_correlation', '_relative_change',
        '_sampling_convergence', '_sensitivity_records', '_validate_uncertainty_result',
        'simulate_blowdown_uncertainty'},
}
MARGINAL_SAMPLER_REVIEW = {
    'core/exact.py': {'Intervals', 'Intervals.__init__', 'Intervals.rational', 'Intervals.add', 'Intervals.sub',
        'Intervals.mul', 'Intervals.div', 'log_interval'},
    'propulsion/burns/marginal_numerics.py': {'_sign', '_key', '_from_key',
        '_checked_inverse_result', '_inverse_grid', '_certified_sign', '_gaussian_series_point',
        '_gaussian_limit', '_gaussian_primitive', '_GaussianProbability',
        '_GaussianProbability.__init__', '_GaussianProbability.interval',
        '_target_interval', '_compare_rational_probability', '_normal_quantile',
        '_normal_quantile.compare', '_hint_float',
        '_normal_compare', '_normal_compare.difference', '_log_compare',
        '_log_compare.difference', 'marginal_value', 'marginal_value.compare'},
    'propulsion/burns/uncertainty.py': {'UncertainParameter.__post_init__',
        'UncertainParameter.value_at_probability', 'CorrelationModel.__post_init__',
        'UncertaintyDraw.__post_init__', '_cholesky', '_open_random',
        '_stratum_probability', '_unit_samples', 'sample_uncertain_parameters',
        '_custom_parameter_value'},
    'propulsion/burns/ensemble.py': {'_perturb_artifact'},
    'propulsion/burns/ensemble_serialization.py': {'hierarchical_ensemble_to_dict',
        'hierarchical_ensemble_from_dict'},
    'propulsion/burns/ensemble_documents.py': {'_ensemble_document'},
}
PROBABILITY_NUMERICS_REVIEW = {
    'core/exact.py': {'sqrt_output'},
    'propulsion/burns/probability_numerics.py': {'_WeightedLedger',
        '_WeightedLedger.quantile', '_weight_ledger', '_quantiles', '_sample_moments',
        '_relative_change', '_joint_weight'},
    'propulsion/burns/ensemble.py': {'ConditionalPropulsionRealization.__post_init__',
        '_scale_ledger', '_scale_values', '_weighted_percentile', '_weighted_statistics',
        '_variance_decomposition', '_mean_and_deviation', '_relative_difference',
        '_impulses_for_draws', 'build_hierarchical_propulsion_ensemble'},
    'propulsion/burns/scenarios.py': {'_weighted_percentile', '_metric_statistics',
        'build_propulsion_scenario_ensemble'},
    'propulsion/burns/ensemble_serialization.py': {'_validate_semantics',
        'hierarchical_ensemble_to_dict', 'hierarchical_ensemble_from_dict'},
    'propulsion/burns/ensemble_documents.py': {'_ensemble_document'},
}
ENSEMBLE_DOCUMENT_REVIEW = {
    'propulsion/burns/ensemble_documents.py': {'_integer', '_record', '_definition',
        '_ensemble_document', 'handoff_document'},
    'propulsion/burns/ensemble_serialization.py': {'_parameter_from_dict', '_correlation_from_dict',
        '_definition_from_dict', '_validate_semantics', 'hierarchical_ensemble_from_dict',
        'hierarchical_ensemble_from_json', 'hierarchical_ensemble_to_dict',
        'hierarchical_ensemble_to_json', 'hierarchical_ensemble_hash'},
    'propulsion/burns/ensemble.py': {'ScenarioConditionalUncertainty.__post_init__',
        'ConditionalPropulsionRealization.__post_init__', 'HierarchicalMetricStatistics.__post_init__',
        'ScenarioMetricContribution.__post_init__', 'HierarchicalVarianceDecomposition.__post_init__',
        'ConditionalSamplingEvidence.__post_init__', 'HierarchicalPropulsionEnsemble.__post_init__',
        'build_hierarchical_propulsion_ensemble', '_derived_seed'},
    'integrations/sidera_ensemble.py': {'SideraEnsembleBurnJob.__post_init__',
        'SideraEnsembleBurnJob.t_end_s', 'SideraEnsembleHandoff.__post_init__',
        'SideraEnsembleHandoff.from_dict', 'SideraEnsembleHandoff.from_json',
        'SideraEnsembleHandoff.to_dict', 'SideraEnsembleHandoff.to_json'},
}
ELECTRIC_MODE_REVIEW = {
    'propulsion/burns/power_modes.py': {'_mode_index', '_select_mode', '_ceil_power',
        '_below_power', '_mode_roots'},
    'propulsion/burns/electric.py': {'_mode_data', '_law_surfaces',
        'PowerSwitchSurface.__post_init__', 'PowerSwitchSurface.threshold_exact_w',
        'PowerSwitchSurface.value', 'DiscreteThrottlePath.from_table',
        'DiscreteThrottlePath.from_table.score', 'DiscreteThrottlePath.select_level',
        'DiscreteThrottlePath.switching_surfaces', 'FixedEfficiencyThrottle.select_level',
        'FixedEfficiencyThrottle.switching_surfaces', 'FixedEfficiencyThrottle.kink_surfaces',
        'PowerLimitedPropulsionModel.select_level', 'PowerLimitedPropulsionModel.switching_surfaces',
        'PowerLimitedPropulsionModel.evaluate', 'PowerLimitedPropulsionModel.manifest',
        '_operating_point_ledger'},
    'propulsion/burns/power_documents.py': {'_power_document'},
}
POWER_CONTRACT_REVIEW = {
    'propulsion/burns/power_documents.py': {'_parameters', '_table_document', '_power_document',
                                         '_curve_document', '_throttle_document'},
    'propulsion/burns/electric.py': {'_level_efficiency', '_fixed_gain', '_ExactLevelPoint',
        '_ExactLevelPoint.export', '_operating_point_ledger',
        'ElectricThrottleLevel.__post_init__', 'ElectricThrottleLevel.specific_impulse_s',
        'ElectricThrottleLevel.total_efficiency', 'ElectricThrottleTable.__post_init__',
        'ElectricThrottleTable.from_dict', 'ElectricThrottleTable.to_dict',
        'DiscreteThrottlePath.__post_init__', 'DiscreteThrottlePath.operating_point',
        'FixedEfficiencyThrottle.__post_init__', 'FixedEfficiencyThrottle.thrust_per_watt_n_w',
        'FixedEfficiencyThrottle.operating_point', 'PowerLimitedPropulsionModel.__post_init__',
        'PowerLimitedPropulsionModel.effective_power_w', 'PowerLimitedPropulsionModel.evaluate',
        'PowerLimitedPropulsionModel.from_dict', 'PowerLimitedPropulsionModel.to_dict',
        'PowerLimitedPropulsionModel.manifest'},
    'propulsion/burns/throttleable.py': {'ThrottleableEngineModel.__post_init__',
        'ThrottleableEngineModel.from_dict', 'ThrottleableEngineModel.manifest'},
    'propulsion/burns/exchange_documents.py': {'_metadata', '_bridge_document'},
}
EXCHANGE_DOCUMENT_REVIEW = {
    'propulsion/burns/exchange_documents.py': {'_object', '_array', '_string', '_number',
        '_strings', '_boolean', '_same', '_metadata', '_surface_document',
        '_bridge_document', '_timeline_document'},
    'propulsion/burns/propagator.py': {'PropagatorPropulsionBridge.from_dict',
        'PropagatorPropulsionBridge.to_dict', 'PropagatorPropulsionBridge.manifest'},
    'propulsion/burns/timeline.py': {'PropulsionTimeline.from_dict',
        'PropulsionTimeline.to_dict', 'PropulsionTimeline.manifest'},
    'propulsion/burns/performance_surface.py': {'RectilinearPerformanceSurface.from_dict',
        'RectilinearPerformanceSurface.to_dict'},
    'propulsion/burns/stream_performance.py': {'RectilinearStreamPerformanceSurface.from_dict',
        'RectilinearStreamPerformanceSurface.to_dict'},
}
CORE_NORMALIZATION_REVIEW = {
    'core/validation.py': {'real', 'integer', '_text_value', 'text', 'ordered_items',
        'vector3', 'real_tuple', 'real_mapping', 'records', 'strings', 'name_value_pairs',
        'real_matrix', '_scalar_kind', 'coerce_fields', 'json_text', 'finite_float_text'},
    'propulsion/burns/tabulated_documents.py': {'_utf8'},
    'propulsion/burns/tabulated.py': {'TabulatedBurnSegment.__post_init__',
        'TabulatedBurnArtifact.__post_init__', 'TabulatedBurnArtifact.from_dict',
        'tabulated_artifact_from_csv'},
    'propulsion/burns/models.py': {'_enum', 'PropellantFlow.__post_init__', 'BurnSummary.__post_init__'},
}
TABULATED_DOCUMENT_REVIEW = {
    'core/validation.py': {'finite_float_text', '_document_float', '_unique_document_object',
        '_reject_document_constant', '_check_document_values', 'read_json_document'},
    'propulsion/burns/tabulated_documents.py': {'_utf8', '_object', '_array', '_number',
                                               '_validate_document'},
    'propulsion/burns/tabulated.py': {'_flow_pairs', '_canonical_json_bytes',
        'TabulatedBurnSegment.__post_init__', 'TabulatedBurnArtifact.__post_init__',
        'TabulatedBurnArtifact._history_dict', 'TabulatedBurnArtifact.to_dict',
        'TabulatedBurnArtifact.to_json', 'TabulatedBurnArtifact.from_dict',
        'TabulatedBurnArtifact.from_json', '_csv_point', '_csv_point.number',
        'tabulated_artifact_from_csv'},
}
NATIVE_RESERVE_REVIEW = {
    'integrations/native_mass.py': {'_scale', '_consumption', '_ordered', '_from_ordered',
        '_greatest_safe', '_upper_bound', '_Cut', '_cutoff', '_cutoff.coordinate', '_cutoff.safe'},
    'integrations/lunaris.py': {'LunarisBurnWindow', 'LunarisBurnWindow.__post_init__',
        '_consumed_by', '_time_to_consume', 'lunaris_burn_windows',
        'lunaris_burn_windows.consumed_at', 'lunaris_burn_windows.mass_at',
        'LunarisFiniteBurnDynamics.__init__', 'LunarisFiniteBurnDynamics.predicted_mass_kg',
        'LunarisFiniteBurnDynamics._predicted_mass', 'LunarisFiniteBurnDynamics._stopped',
        'LunarisFiniteBurnDynamics._wrap', 'LunarisFiniteBurnDynamics._wrap.rhs'},
    'propulsion/burns/time_coordinates.py': {'profile_boundaries', 'clock_table', 'epoch_profile_time'},
    'propulsion/burns/timeline.py': {'PropulsionTimeline._evaluate'},
    'propulsion/burns/propagator.py': {'PropagatorPropulsionBridge._evaluate',
                                    'PropagatorPropulsionBridge.manifest'},
}
TIME_COORDINATE_REVIEW = {
    'propulsion/burns/time_coordinates.py': {'_epoch_table','epoch_profile_time',
                                          'profile_boundaries','clock_table'},
    'propulsion/burns/tabulated.py': {'TabulatedBurnArtifact.__post_init__',
        'TabulatedBurnArtifact.boundary_tolerance_s','TabulatedBurnArtifact.segment_index_at',
        'TabulatedBurnArtifact._segment_index_at','TabulatedBurnArtifact._snap_to_boundary',
        'TabulatedBurnArtifact.snap_to_boundary','TabulatedBurnArtifact.is_boundary_time',
        'TabulatedBurnArtifact._is_boundary_time','TabulatedBurnSegment._fraction_at',
        'TabulatedBurnArtifact._history_dict','TabulatedBurnArtifact.from_dict'},
    'propulsion/burns/propagator.py': {'PropagatorPropulsionBridge.evaluate',
        'PropagatorPropulsionBridge.evaluate_at_epoch','PropagatorPropulsionBridge._evaluate',
        'PropagatorPropulsionBridge.time_event_jump_at_epoch','PropagatorPropulsionBridge._jump_from_evaluations',
        'PropagatorPropulsionBridge.time_event_jump',
        'PropagatorPropulsionBridge._segment_at','PropagatorPropulsionBridge.manifest'},
    'propulsion/burns/timeline.py': {'ScheduledBurn.cutoff_time_s', 'PropulsionTimeline.__post_init__',
        'PropulsionTimeline.events','PropulsionTimeline.evaluate','PropulsionTimeline._evaluate',
        'PropulsionTimeline.manifest',
        'PropulsionTimeline.from_dict'},
    'integrations/lunaris.py': {'lunaris_burn_windows','lunaris_segmentation_times','_merged_times',
        'LunarisFiniteBurnDynamics.__init__','LunarisFiniteBurnDynamics.predicted_mass_kg',
        'LunarisFiniteBurnDynamics._stopped','LunarisFiniteBurnDynamics._wrap',
        'LunarisFiniteBurnDynamics._wrap.rhs'},
}
TABULATED_LEDGER_REVIEW = {
    '_segment_ledger', '_artifact_ledger', 'TabulatedBurnSegment.__post_init__',
    'TabulatedBurnSegment._validate_stream_closure', 'TabulatedBurnSegment._integral',
    'TabulatedBurnSegment._local_first_moment', 'TabulatedBurnSegment.delivered_impulse_n_s',
    'TabulatedBurnSegment.axial_impulse_n_s', 'TabulatedBurnSegment.propellant_mass_kg',
    'TabulatedBurnSegment.delivered_thrust_first_moment_n_s2', 'TabulatedBurnSegment._fraction_at',
    'TabulatedBurnSegment._axial_at', 'TabulatedBurnSegment.state_at',
    'TabulatedBurnSegment.state_at.interpolate', 'TabulatedBurnArtifact.__post_init__',
    'TabulatedBurnArtifact.delivered_total_impulse_n_s', 'TabulatedBurnArtifact.axial_total_impulse_n_s',
    'TabulatedBurnArtifact.consumed_propellant_kg', 'TabulatedBurnArtifact.thrust_centroid_time_s',
    'TabulatedBurnArtifact.system_equivalent_specific_impulse_s', 'TabulatedBurnArtifact.artifact_hash',
    'TabulatedBurnArtifact._history_dict', 'TabulatedBurnArtifact.to_dict', 'TabulatedBurnArtifact.to_json',
    'TabulatedBurnArtifact.from_dict', 'scale_tabulated_artifact', 'scale_tabulated_artifact.scaled',
    'scale_tabulated_artifact.scaled_streams', 'tabulated_artifact_from_profiled_burn',
    'tabulated_artifact_from_profiled_burn.flows', 'tabulated_artifact_from_csv',
}


def symbols(nodes, prefix=""):
    """Visit explicit declarations/lambdas through all AST children and control flow."""
    for node in nodes:
        child_prefix = prefix
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + node.name
            yield name, node
            child_prefix = name + '.'
        elif isinstance(node, ast.Lambda):
            name = prefix + f'<lambda@{node.lineno}:{node.col_offset}>'
            yield name, node
            child_prefix = name + '.'
        yield from symbols(ast.iter_child_nodes(node), child_prefix)


def _review_scopes(path, name):
    """Retain overlapping documented scopes instead of hiding earlier reviews."""
    scopes = (["source_trace_and_software_verification_only"]
              if "studies/sass/" in path.as_posix() else [])
    groups = (
        (MIXTURE_FORWARD_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_owned_frozen_ideal_mixture_exact_composition_coprime_log_enclosures_and_forward_record_replay_only_no_inverse_equilibrium_or_hardware_qualification'),
        (NASA9_CATALOGUE_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_source_checked_nasa9_gas_coefficients_defining_R_owned_catalogue_and_enclosed_fit_exports_only_no_inverse_mixture_equilibrium_or_hardware_qualification'),
        (HALL_THROAT_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_constant_gamma_Hall_order1_order2_polynomial_primary_equations_full_PDE_defects_and_bracketed_sonic_curve_only_no_complete_initializer_or_physical_qualification'),
        (MOC_FIELD_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_supersonic_axis_to_straight_wall_staggered_field_complete_cell_tessellation_signed_radial_refinement_and_polyline_mass_audit_only_no_sonic_start_nozzle_design_or_hardware_qualification'),
        (MOC_DEPARTURE_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_owned_axis_departure_second_order_radial_regularity_signed_oracles_and_coupled_stencil_stability_only_no_full_field_or_hardware_qualification'),
        (MOC_BOUNDARY_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_constant_gamma_axis_regularity_and_prescribed_finite_wall_characteristic_boundaries_with_signed_radial_oracles_only_no_full_field_or_hardware_qualification'),
        (MOC_UNIT_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_constant_gamma_interior_cartesian_characteristic_unit_process_with_cylindrical_source_manufactured_radial_oracles_and_coordinate_cells_only_no_full_nozzle_or_physical_qualification'),
        (GEOMETRY_EXPORT_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_sampled_fluid_domain_export_vertex_round_trips_exact_cross_normals_owned_replay_and_scope_only_no_flow_or_manufacturing_qualification'),
        (REGENERATIVE_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_prescribed_coolant_exact_energy_laminar_ledgers_enclosed_turbulent_exports_exact_limit_regime_decisions_and_owned_records_only_no_physical_qualification'),
        (BARTZ_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_prescribed_signed_bartz_profile_owned_geometry_directed_exports_and_reconstructed_surface_integral_only_no_physical_qualification'),
        (STAGING_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_conditional_finite_grid_staging_capacity_convex_increment_ordering_mass_ledgers_and_owned_records_only_no_continuous_or_hardware_qualification'),
        (TWO_PHASE_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_conditional_two_phase_exit_state_ledgers_algebraic_exports_owned_records_and_api_only_no_physical_bound_qualification'),
        (LOSS_FACTOR_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_loss_factor_basis_exact_attribution_owned_records_and_first_order_covariance_proxy_only'),
        (CYCLE_COMPONENT_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_preliminary_cycle_routed_component_ledgers_capacity_records_and_api_only_no_hardware_closure'),
        (PERFORMANCE_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_ideal_rocket_and_steady_thrust_exact_ledgers_enclosed_exports_and_retained_records_only'),
        (STUDY_SAMPLING_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_generic_study_affine_draws_owned_records_empirical_summaries_and_uncertainty_api_only'),
        (SAMPLE_SUMMARY_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_blowdown_sample_summary_arithmetic_retained_records_and_stability_only_no_coverage_claim'),
        (MARGINAL_SAMPLER_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_bounded_quantile_references_sampler_boundaries_and_policy_identity_only_extreme_tails_open'),
        (PROBABILITY_NUMERICS_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_normalized_probability_moments_quantiles_and_checked_statistical_exports_only'),
        (ENSEMBLE_DOCUMENT_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_ensemble_raw_records_normalization_and_internal_identity_contracts_only'),
        (ELECTRIC_MODE_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_exact_power_relay_roots_and_declared_frontier_policy_only'),
        (POWER_CONTRACT_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_power_throttle_raw_documents_literal_identity_and_electric_arithmetic_only'),
        (EXCHANGE_DOCUMENT_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_bridge_timeline_and_performance_map_raw_schema_and_metadata_consistency_only'),
        (CORE_NORMALIZATION_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_programmatic_scalar_container_and_literal_record_normalization_only'),
        (TABULATED_DOCUMENT_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_tabulated_raw_schema_csv_and_shared_json_text_boundary_only'),
        (NATIVE_RESERVE_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_native_mass_ledger_guarded_cutoff_and_accepted_rhs_start_only'),
        (TIME_COORDINATE_REVIEW.get(path.relative_to(ROOT / 'src/rocket_propulsion').as_posix(),set()),
         'targeted_time_coordinate_ownership_and_epoch_event_mapping_only'),
        (FREE_SPACE_REVIEW if path.name == 'burn_metrics.py' else set(),
         'targeted_free_space_quadrature_and_directed_numerical_enclosure_only'),
        (TABULATED_LEDGER_REVIEW if path.name == 'tabulated.py' else
         {'PropagatorPropulsionBridge._evaluate', 'PropagatorPropulsionBridge.manifest'}
         if path.name == 'propagator.py' else set(),
         'targeted_tabulated_ledgers_producers_and_numeric_mode_boundaries_only'),
        (RECORD_CONTRACT_REVIEW.get(path.name, set()),
         'targeted_public_burn_record_and_artifact_boundary_verification_only'),
        ({"_role", "_checked_streams", "_checked_tanks", "_group_rates", "_checked_inventory",
          "flow_by_tank", "validate_tank_coverage", "tank_duration_limit", "tank_masses_at"}
         if path.name == "inventory.py" else set(),
         "targeted_direct_constant_inventory_helper_verification_only"),
        (FEED_REVIEW.get(path.name, set()), "targeted_feed_physics_and_software_verification_only"),
        (INVENTORY_CLOSURE_REVIEW.get(path.name, set()), "targeted_inventory_residual_and_decision_verification_only"),
        (CONSTANT_BURN_REVIEW if path.name == "integration.py" else set(), "targeted_constant_burn_numerical_verification_only"),
        (PROFILE_BURN_REVIEW.get(path.name, set()), "targeted_profile_burn_numerical_verification_only"),
        (ADAPTER_DIRECTION_REVIEW.get(path.relative_to(ROOT / "src/rocket_propulsion").as_posix(), set()),
         "targeted_adapter_direction_and_native_boundary_verification_only"),
        (MULTILINEAR_REVIEW.get(path.name, set()), "targeted_multilinear_map_arithmetic_verification_only"),
        (CUBIC_REVIEW.get(path.name, set()), "targeted_pchip_and_cubic_interpolation_verification_only"),
        (THROTTLE_FLOW_REVIEW if path.name == "throttleable.py" else set(),
         "targeted_throttle_flow_ledger_and_inventory_verification_only"),
        (NUMERICAL_POLICY_REVIEW.get(path.name, set()), "targeted_numerical_policy_document_verification_only"),
        (BRIDGE_FLOW_REVIEW if path.name == "propagator.py" else set(),
         "targeted_bridge_mass_flow_and_sensitivity_verification_only"),
        (DIRECTION_REVIEW.get(path.name, set()), "targeted_direction_geometry_and_projection_verification_only"),
        (PULSE_REVIEW if path.name == "pulse_mode.py" else set(), "targeted_pulse_search_and_software_verification_only"),
        (API_REVIEW.get(path.relative_to(ROOT / "src/rocket_propulsion").as_posix(), set()),
         "targeted_optional_dependency_http_verification_only"),
    )
    scopes.extend(label for names, label in groups if name in names)
    return scopes


def main():
    """Bind the audit inventory to exact source bytes and report unclosed gates."""
    inventory = []
    for path in sorted((ROOT / "src/rocket_propulsion").rglob("*.py")):
        data = path.read_bytes()
        tree = ast.parse(data.decode("utf-8"))
        for name, node in symbols(tree.body):
            doc = '' if isinstance(node, ast.Lambda) else ast.get_docstring(node) or ''
            historical_scopes = _review_scopes(path, name)
            scopes = (['targeted_sampled_callback_bisection_protocol_only_no_root_or_physical_enclosure']
                      if path.relative_to(ROOT / 'src/rocket_propulsion').as_posix() == 'core/numerics.py'
                      else ['targeted_element_potential_residual_and_finite_difference_reuse_only_no_global_solver_or_physical_qualification']
                      if path.relative_to(ROOT / 'src/rocket_propulsion').as_posix() == 'thermochemistry/equilibrium.py'
                      and name in ('LocalEquilibriumProvider._composition_at_tp.newton',
                                   'LocalEquilibriumProvider._composition_at_tp.residuals')
                      else [])
            inventory.append({"file": path.relative_to(ROOT).as_posix(), "line": node.lineno,
                              "symbol": name, "kind": type(node).__name__, "column": node.col_offset,
                              "source_sha256": hashlib.sha256(data).hexdigest(),
                              "registered_sass_references": [r.key for r in REFERENCES
                                                            if r.key in doc],
                              "review_status": scopes[0] if scopes else (
                                  "historical_review_requires_revalidation_on_current_tree"
                                  if historical_scopes else "not_reaudited_in_this_change"),
                              "review_scopes": scopes,
                              "historical_review_scopes": historical_scopes,
                              "current_test_evidence": "not_inferred_by_inventory",
                              "empirical_validation": "not_demonstrated"})
    catalog = []
    for item in list_thrusters():
        row = {"record": asdict(item), "joint_measurement_uncertainty": "missing",
               "motor_and_feed_validation": "missing", "qualification_use": "prohibited"}
        if item.field("thrust").kind == item.field("isp").kind == "nominal":
            point = nominal_operating_point(item.key)
            values = dict(point.values)
            row["flow_relative_discrepancy"] = (
                values["reported_flow_relative_difference"].value
                if "reported_flow_relative_difference" in values else None)
        catalog.append(row)
    dossier = {
        "scope": "motor and feed system; design and mission requirements undefined (user-confirmed)",
        "hardware_readiness": "not_assessed", "trl5_achieved": False,
        "qualification_evidence": False,
        "review_policy": "Named historical scopes are retained as history, not renewed evidence. Only the documented shared-root protocol and element-potential finite-difference column reuse have current scoped reviews; run status is separate.",
        "runtime": {"python": sys.version, "platform": platform.platform()},
        "inventory_summary": {"symbols_total": len(inventory),
                              "scope": "Explicit Python AST class/function/async-function/lambda declarations under src/rocket_propulsion, including control-flow bodies and signatures. Lambda identities use static containment plus line/column; generated/runtime callables, scripts outside this source tree and other languages are not enumerated.",
                              "sass_symbols": sum("studies/sass/" in x["file"] for x in inventory)},
        "inventory": inventory, "catalog": catalog,
        "gates": [
            {"id": identifier, "status": "unmet", "needed": needed}
            for identifier, needed in (
                ("CONFIGURATION", "selected engine, propellants, feed schematic, controlled BOM and interfaces"),
                ("RELEVANT_ENVIRONMENT", "mission-derived pressures, thermal, vacuum, duty and coupled loads"),
                ("ACCEPTANCE", "approved requirements, critical performance, limits and uncertainty policy"),
                ("TEST_ARTICLE", "identified brassboard and realistic support hardware with configuration records"),
                ("MEASUREMENT", "calibrated sensors, DAQ timing and traceable measurement uncertainty budget"),
                ("DEMONSTRATION", "integrated relevant-environment operation with archived measured results"),
                ("MODEL_VALIDATION", "independent holdout comparison within an explicitly bounded validation domain"),
                ("SCALING", "documented analytical agreement and scaling requirements for subsequent phases"),
                ("REVIEW", "independent technical review, discrepancy closure and readiness assessment"),
            )],
        "references": [asdict(r) for r in REFERENCES if r.key in {"NASA-7009B", "NASA-TRL"}],
    }
    native_manifest = ROOT / "docs/assurance/lunaris_impulse_patch.json"
    if native_manifest.exists():
        native = json.loads(native_manifest.read_text())
        live_digest = hashlib.sha256(Path(native["live_path"]).read_bytes()).hexdigest()
        dossier["external_native_reviews"] = [{
            "file": native["live_path"],
            "symbols": ["_impulse_norm_and_mass", "apply_impulsive_maneuver"],
            "review_scope": "targeted_native_impulse_arithmetic_and_output_contract_only",
            "live_source_sha256": live_digest,
            "reviewed_candidate_sha256": native["candidate_source_sha256"],
            "live_source_matches_reviewed_candidate": live_digest == native["candidate_source_sha256"],
            "empirical_validation": "not_demonstrated",
            "package_wide_correctness": "not_established",
        }]
    output = ROOT / "output/assurance/audit.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(dossier, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(dossier["inventory_summary"]))
    print("Hardware readiness: not assessed; TRL5 evidence gates unmet: 9")


if __name__ == "__main__":
    main()
