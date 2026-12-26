"""Option ``--quick`` of the test suite, which leaves out the files that take long, and the inputs that Hypothesis draws.

Every run tries the same inputs. ``HYPOTHESIS_PROFILE=nightly`` draws new ones, and more of them.
"""

import os
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings

settings.register_profile("fixed", max_examples=100, derandomize=True, deadline=None, database=None,
                          suppress_health_check=[HealthCheck.too_slow])
settings.register_profile("nightly", max_examples=1000, deadline=None, database=None,
                          suppress_health_check=[HealthCheck.too_slow])
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "fixed"))

# Files with more than about 10 s of calculation in the full run (two processes).
SLOW_FILES = frozenset([
    "test_acoustic_parts", "test_adversarial_epochs", "test_adversarial_json_readers", "test_adversarial_pulse_mode",
    "test_api_acoustics", "test_api_adversarial_fuzz", "test_api_combustion_dynamics", "test_api_engines",
    "test_api_extreme_pairs", "test_api_layers", "test_api_thermal", "test_benchmarks", "test_burn_input_robustness",
    "test_burn_uncertainty", "test_burn_variational", "test_calibration_prediction", "test_cavity_benchmark",
    "test_cea_gate", "test_certify", "test_certify_index", "test_chain", "test_chamber_modes",
    "test_combustion_efficiency", "test_contour_flow", "test_cooling_design", "test_cross_validation",
    "test_euler_modes", "test_evidence", "test_finite_rate_kinetics", "test_flamelets", "test_free_space_numerics",
    "test_gas_post", "test_global_sensitivity", "test_grid_error", "test_injector_to_stability_example",
    "test_isentropic_area_angle_inverse", "test_isentropic_ratio_inverse", "test_kit_water_replay",
    "test_kit_water_rig", "test_kit_water_transient", "test_knowledge", "test_layer_cooling", "test_layered_gas",
    "test_lunaris_integration", "test_manufactured_solutions", "test_measured_flame_tables",
    "test_moc_field_axisymmetric", "test_moc_field_planar", "test_model_error", "test_mutation_lists",
    "test_nasa_cea_data", "test_nozzle_kinetics_cantera", "test_nozzle_layer", "test_oracle_aerodynamics",
    "test_oracle_kinetics", "test_performance_contract", "test_prandtl_meyer_precision", "test_properties",
    "test_records", "test_regen_channel_geometry", "test_regen_conjugate", "test_regulated_feed_trajectory",
    "test_reported_numbers", "test_research_searches", "test_research_tuning", "test_sass_adversarial",
    "test_sensitivity", "test_sonic_complete_stage", "test_spray_response", "test_stability_examples",
    "test_stored_answers", "test_thermochemical_data", "test_transfer_function", "test_validation",
])


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--quick", action="store_true", help="leave out the files that take long")


def pytest_ignore_collect(collection_path: Path, config: pytest.Config) -> bool | None:
    if config.getoption("--quick") and collection_path.stem in SLOW_FILES:
        return True
    return None
