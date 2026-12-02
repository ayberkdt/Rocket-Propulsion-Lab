"""Time representative KIT calculations and fingerprint every returned value."""

from __future__ import annotations

import argparse
import cProfile
import json
import platform
import pstats
from hashlib import sha256
from importlib.metadata import version
from os import environ
from pathlib import Path
from statistics import median
from time import perf_counter

from rocket_propulsion.api.routes import dispatch_calculation

ROOT = Path(__file__).resolve().parents[1]
TRANSIENT = "/api/v1/kit-water-transient"


def _scenarios() -> dict[str, tuple[str, dict]]:
    inlet, flow = 291.0, 0.12
    direct = {
        "duration_s": 14.0, "sample_interval_s": 1.0, "axial_cells": 32, "radial_cells": 4, "harmonics": 12,
        "ambient_heat_transfer_coefficient_w_m2_k": 8.0,
        "stages": [
            {"time_s": 0.0, "inlet_temperature_k": inlet, "mass_flow_kg_s": flow, "heater_powers_w": [0.0] * 6},
            {"time_s": 1.0, "inlet_temperature_k": inlet, "mass_flow_kg_s": flow,
             "heater_powers_w": [1100.0, 950.0, 1050.0, 0.0, 0.0, 0.0]},
            {"time_s": 8.0, "inlet_temperature_k": 292.0, "mass_flow_kg_s": 0.19,
             "heater_powers_w": [0.0, 0.0, 0.0, 950.0, 1050.0, 1100.0]},
        ],
    }
    recorded = json.loads((ROOT / "verification/kit_water_replay/synthetic-input.json").read_text(encoding="utf-8"))
    replay = {
        **recorded, "pressure_friction_model": "colebrook", "nickel_absolute_roughness_m": 1.5e-6,
        "film_flow_time_constant_s": 0.4, "advection_scheme": "limited_remap",
        "mass_flow_interpolation": "linear", "pressure_observation_model": "lumped_inertial",
        "pressure_sensor_response": {"pressure.raw_taps_pa": {"natural_frequency_hz": 2.0, "damping_ratio": 0.45}},
    }
    separator = {
        "duration_s": 8.0, "power_on_time_s": 0.0, "sample_interval_s": 1.0, "harmonics": 12,
        "axial_cells": 24, "radial_cells": 4, "heater_input_mode": "electrical",
        "heater_contact_resistances_by_sector_m2_k_w": [1.29e-5, 3.23e-5, 8.39e-5, 3.23e-5, 3.23e-5, 3.23e-5],
        "heater_separator_conductance_w_k": 7.66, "heater_separator_heat_capacity_j_k": 302.3,
    }
    return {
        "direct_upwind": (TRANSIENT, direct),
        "electrical_replay_remap": ("/api/v1/kit-water-replay", replay),
        "electrical_separator_storage": (TRANSIENT, separator),
    }


def measure(repeats: int, profile: str | None = None) -> dict:
    scenarios = _scenarios()
    if profile is not None:
        profiler = cProfile.Profile()
        endpoint, payload = scenarios[profile]
        dispatch_calculation(endpoint, payload)
        profiler.runcall(dispatch_calculation, endpoint, payload)
        pstats.Stats(profiler).strip_dirs().sort_stats("cumulative").print_stats(24)
    results = {}
    for name, (endpoint, payload) in scenarios.items():
        response = dispatch_calculation(endpoint, payload)
        expected = json.dumps(response, sort_keys=True, separators=(",", ":"), allow_nan=False)
        elapsed = []
        for _ in range(repeats):
            start = perf_counter()
            response = dispatch_calculation(endpoint, payload)
            elapsed.append(perf_counter() - start)
            repeat = json.dumps(response, sort_keys=True, separators=(",", ":"), allow_nan=False)
            if expected != repeat:
                raise RuntimeError(f"{name} returned different values on repeat runs.")
        results[name] = {
            "samples_s": elapsed, "median_s": median(elapsed),
            "result_sha256": sha256(expected.encode("utf-8")).hexdigest(),
            "integration_steps": response["integration_steps"],
        }
    return {
        "python": platform.python_version(), "platform": platform.platform(),
        "numpy": version("numpy"), "scipy": version("scipy"),
        "threads": {key: environ.get(key) for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS")},
        "repeats": repeats, "cases": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--profile", choices=tuple(_scenarios()))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("Run each case at least once.")
    report = measure(args.repeats, args.profile)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
