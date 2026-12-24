"""Option ``--quick`` of the test suite: leave out the files that take long."""

from pathlib import Path

import pytest

# Files with more than about 8 s of calculation in the full run (Python 3.11, two processes).
SLOW_FILES = frozenset(["test_adversarial_epochs", "test_adversarial_json_readers", "test_adversarial_pulse_mode", "test_api_adversarial_fuzz", "test_api_combustion_dynamics", "test_api_thermal", "test_burn_discrepancy", "test_burn_input_robustness", "test_burn_multivariate_calibration", "test_burn_uncertainty", "test_cea_gate", "test_combustion_efficiency", "test_contour_flow", "test_cross_validation", "test_finite_rate_kinetics", "test_firing_comparison", "test_free_space_numerics", "test_gas_post", "test_geometry_generator_contract", "test_global_sensitivity", "test_injector_to_stability_example", "test_isentropic_area_angle_inverse", "test_isentropic_ratio_inverse", "test_kit_water_rig", "test_moc_field_axisymmetric", "test_moc_field_planar", "test_nasa_cea_data", "test_oracle_aerodynamics", "test_oracle_kinetics", "test_oracle_rocket_performance", "test_prandtl_meyer_precision", "test_regen_chamber", "test_regen_channel_geometry", "test_regen_conjugate", "test_regen_contour_contract", "test_regulated_feed_trajectory", "test_sass_adversarial", "test_sonic_complete_stage", "test_stability_examples"])


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--quick", action="store_true", help="leave out the files that take long")


def pytest_ignore_collect(collection_path: Path, config: pytest.Config) -> bool | None:
    if config.getoption("--quick") and collection_path.stem in SLOW_FILES:
        return True
    return None
