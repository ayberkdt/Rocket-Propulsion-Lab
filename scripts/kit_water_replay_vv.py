"""Verify input timing, geometry channels and known residuals with a synthetic KIT trace."""

from __future__ import annotations

import json
from dataclasses import asdict
from itertools import pairwise
from math import cos, exp, pi, sin, sqrt
from pathlib import Path

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.heat_transfer.kit_heater import KITElectricalHeater
from rocket_propulsion.heat_transfer.kit_water_replay import DRIVER_CHANNELS, MIXED_OUTLET_CHANNEL
from rocket_propulsion.heat_transfer.kit_water_rig import (
    KITPressureAdapter,
    KITPressureTaps,
    kit_heater_fluxes_from_power,
)
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientStage,
    solve_kit_water_transient,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar

OUTPUT = Path(__file__).resolve().parents[1] / "verification/kit_water_replay"
ORIGIN = 1200.0
WATER_CHANNEL = "water.outlet_temperature_k"
WALL_CHANNEL = "pm.9.90.junction_temperature_k"
HEATER_CHANNEL = "heater.2.piece.2.temperature_k"
PRESSURE_CHANNEL = "pressure.raw_taps_pa"


def _scenario() -> tuple[dict, dict]:
    import numpy as np
    from scipy.integrate import solve_ivp

    prehistory = 32.0
    duration = 24.0
    times = (0.0, 2.0, 5.5, 9.25, 14.0, 19.0, duration)
    driver_values = [(-prehistory, 291.0, 0.12, (0.0,) * 6),
                     (-29.0, 291.0, 0.12, (600.0, 750.0, 700.0, 0.0, 0.0, 0.0)),
                     (-5.0, 291.0, 0.12, (0.0,) * 6),
                     (3.25, 291.0, 0.12, (700.0, 850.0, 740.0, 0.0, 0.0, 0.0)),
                     (13.0, 291.5, 0.14, (700.0, 850.0, 740.0, 0.0, 0.0, 0.0)),
                     (18.0, 291.5, 0.14, (0.0,) * 6)]
    stages = [KITTransientStage(time + prehistory, inlet, flow, kit_heater_fluxes_from_power(powers))
              for time, inlet, flow, powers in driver_values]
    heater_resistance = 3.2258e-5
    taps = KITPressureTaps(KITPressureAdapter(0.022, 0.12, 40e-6, 0.4), KITPressureAdapter(0.022, 0.05, 40e-6, 0.25))
    resolution = {"axial_cells": 16, "radial_cells": 4, "harmonics": 12, "time_step_s": 0.25}
    total_duration = prehistory + duration
    trace_times = tuple(i * resolution["time_step_s"] for i in range(round(total_duration / resolution["time_step_s"]) + 1))
    run = solve_kit_water_transient(stages, duration_s=total_duration, sample_times_s=trace_times,
                                   electrical_heater=KITElectricalHeater(heater_resistance), pressure_taps=taps, **resolution)
    frames = {frame.time_s: frame for frame in run.frames}
    wall_tau = 2.0
    wall_mount_fraction, wall_mount_k = 0.04, 288.15
    mixed_tau = 0.75
    wall_trace = [frame.planes[8].junction_temperature_k[3] for frame in run.frames]

    def sensor_response(trace: list[float], tau: float) -> list[float]:
        solution = solve_ivp(
            lambda time, value: (np.interp(time, trace_times, trace) - value) / tau,
            (0.0, total_duration), [trace[0]], t_eval=[time + prehistory for time in times],
            rtol=1e-11, atol=1e-10, max_step=0.02,
        )
        assert solution.success
        return solution.y[0].tolist()

    isobar = wall_fluid_isobar("water", 150000.0)
    outlet_enthalpies = [isobar.at_temperature(frame.outlet_temperature_k).enthalpy_j_kg for frame in run.frames]
    installed_liquid_volume = 2.5e-4  # Synthetic scenario, independent of the actual KIT installation.
    inventory = installed_liquid_volume * isobar.at_temperature(291.0).density_kg_m3
    masses = np.r_[0.0, np.cumsum([
        (end - start) * next(stage.mass_flow_kg_s for stage in reversed(stages) if stage.time_s <= start)
        for start, end in pairwise(trace_times)
    ])]
    mixed_trace = [isobar.temperature_at_enthalpy(float(value))
                   for value in np.interp(masses - inventory, masses, outlet_enthalpies)]
    wall_sensor = sensor_response(
        [(1.0 - wall_mount_fraction) * temperature + wall_mount_fraction * wall_mount_k for temperature in wall_trace], wall_tau,
    )
    mixed_sensor = sensor_response(mixed_trace, mixed_tau)
    driver_uncertainties = (0.04, 0.002, *(2.0,) * 6)
    samples = [{"time_s": ORIGIN + time, "channel": channel, "value": value, "expanded_uncertainty": uncertainty}
               for time, inlet, flow, powers in driver_values
               for channel, value, uncertainty in zip(DRIVER_CHANNELS, (inlet, flow, *powers), driver_uncertainties, strict=True)]
    injected = {WATER_CHANNEL: (0.12, 0.20, 0.25), WALL_CHANNEL: (-0.22, 0.20, 0.0),
                HEATER_CHANNEL: (0.35, 0.50, -0.125), PRESSURE_CHANNEL: (8.0, 12.0, 0.0),
                MIXED_OUTLET_CHANNEL: (0.08, 0.10, 0.375)}

    for i, time in enumerate(times):
        frame = frames[time + prehistory]
        assert frame.electrical_heaters is not None and frame.pressure_taps is not None
        observations = {
            WATER_CHANNEL: frame.outlet_temperature_k,
            WALL_CHANNEL: wall_sensor[i],
            HEATER_CHANNEL: frame.electrical_heaters.axial_piece_temperatures_k[1][1],
            PRESSURE_CHANNEL: frame.pressure_taps.predicted_raw_differential_pa,
            MIXED_OUTLET_CHANNEL: mixed_sensor[i],
        }
        for j, (channel, value) in enumerate(observations.items()):
            if (i + j) % 4 == 3:
                continue
            bias, uncertainty, correction = injected[channel]
            samples.append({"time_s": ORIGIN + time - correction, "channel": channel,
                            "value": value + bias, "expanded_uncertainty": uncertainty})
    samples.append({"time_s": ORIGIN + duration + 2.0, "channel": WATER_CHANNEL, "value": 291.0})
    scenario = {"source": "Synthetic KIT replay validation", "duration_s": duration, "time_origin_s": ORIGIN,
                "prehistory_duration_s": prehistory,
                "outlet_hold_up_volume_m3": installed_liquid_volume,
                "maximum_calorimetry_gap_s": 6.0, "include_diagnostics": True,
                "heater_contact_resistance_m2_k_w": heater_resistance,
                "pressure_taps": asdict(taps), "clock_offsets_s": {key: values[2] for key, values in injected.items() if values[2]},
                "temperature_sensor_response": {WALL_CHANNEL: {"time_constant_s": wall_tau,
                                                               "mount_conductance_fraction": wall_mount_fraction,
                                                               "mount_temperature_k": wall_mount_k},
                                                MIXED_OUTLET_CHANNEL: {"time_constant_s": mixed_tau}},
                "samples": sorted(samples, key=lambda sample: (sample["time_s"], sample["channel"])), **resolution}
    return scenario, injected


def _pressure_step_verification() -> dict:
    channel = "pressure.nickel_span_pa"
    switch = 0.5
    times = (0.0, switch, 0.625, 0.875, 1.5)
    samples = [{"time_s": 0.0, "channel": name, "value": value}
               for name, value in zip(DRIVER_CHANNELS, (291.0, 0.12, *(0.0,) * 6), strict=True)]
    samples.append({"time_s": switch, "channel": DRIVER_CHANNELS[1], "value": 0.20})
    observed = [{"time_s": time, "channel": channel, "value": 0.0} for time in times]
    options = {"duration_s": times[-1], "heater_contact_resistance_m2_k_w": 3.2258e-5,
               "time_step_s": 0.25, "axial_cells": 8, "harmonics": 8}
    endpoint = "/api/v1/kit-water-replay"
    baseline = dispatch_calculation(endpoint, {**options, "samples": samples + observed})
    initial, final = [point["predicted"] for point in baseline["channels"][0]["points"][:2]]
    frequency, damping = 1.25, 0.25
    angular = 2 * pi * frequency
    damped = angular * sqrt(1 - damping**2)
    for row, time in zip(observed, times, strict=True):
        elapsed = max(0.0, time - switch)
        row["value"] = initial + (final - initial) * (
            1 - exp(-damping * angular * elapsed)
            * (cos(damped * elapsed) + damping * angular / damped * sin(damped * elapsed))
        )
    report = dispatch_calculation(endpoint, {
        **options, "samples": samples + observed,
        "pressure_sensor_response": {channel: {"natural_frequency_hz": frequency, "damping_ratio": damping}},
    })
    (result,) = report["channels"]
    assert result["rmse"] < 1e-8
    assert abs(result["points"][1]["predicted"] - initial) < 1e-8
    assert report["integration_steps"] == baseline["integration_steps"]
    return result


def main() -> None:
    scenario, injected = _scenario()
    report = dispatch_calculation("/api/v1/kit-water-replay", scenario)
    pressure_step = _pressure_step_verification()
    assert report["driver_stage_count"] == 6 and report["observations_outside_window"] == 1
    diagnostics = report["diagnostics"]
    assert [entry["time_s"] for entry in diagnostics["power_commands"]] == [0.0, 3.25, 18.0, 24.0]
    assert 18.0 not in [frame["time_s"] for frame in diagnostics["frames"]]
    assert diagnostics["frames"][0]["commanded_electrical_power_w"] == 0.0
    assert diagnostics["frames"][0]["modeled_nickel_contact_power_w"] > 0.0
    cold_report = dispatch_calculation("/api/v1/kit-water-replay", {**scenario, "prehistory_duration_s": 0.0})
    lines = ["# KIT telemetry replay verification", "",
             ("The replay uses synthetic observations generated by the KIT solver with injected offsets. It verifies "
              "channel mapping, exact-time sampling, zero-order-held command replay and residual statistics. "
              "The fixture provides a code check and contains no apparatus measurements."), "",
             "| Channel | Matched points | Expected model-minus-measurement bias | Computed bias | Within declared band |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for channel in report["channels"]:
        injected_bias, uncertainty, _ = injected[channel["channel"]]
        assert abs(channel["bias"] + injected_bias) < 1e-6
        assert channel["within_reported_uncertainty"] == channel["count"] * (abs(injected_bias) <= uncertainty)
        lines.append(f"| {channel['channel']} | {channel['count']} | {-injected_bias:+.3f} {channel['unit']} | "
                     f"{channel['bias']:+.3f} {channel['unit']} | {channel['within_reported_uncertainty']}/{channel['uncertainty_count']} |")
    wall = next(channel for channel in report["channels"] if channel["channel"] == WALL_CHANNEL)
    cold_wall = next(channel for channel in cold_report["channels"] if channel["channel"] == WALL_CHANNEL)
    mixed = next(channel for channel in report["channels"] if channel["channel"] == MIXED_OUTLET_CHANNEL)
    transport = report["outlet_transport"]
    initial = report["comparison_start_state"]
    calorimetry = {row["outlet_channel"]: row for row in report["recorded_calorimetry"]}
    water_energy = calorimetry[WATER_CHANNEL]
    assert water_energy["integrated_duration_s"] == 15.5 and water_energy["skipped_gap_duration_s"] == 8.5
    assert calorimetry[MIXED_OUTLET_CHANNEL]["nickel_model"] is None
    assert abs(water_energy["nickel_model"]["modeled_balance_residual_j"]) < 1e-5
    energy_ranges = water_energy["measurement_ranges"]
    electrical_band = energy_ranges["electrical_energy"]
    water_band = energy_ranges["water_enthalpy_gain"]
    assert electrical_band["lower_j"] < water_energy["recorded_electrical_energy_j"] < electrical_band["upper_j"]
    assert water_band["lower_j"] < water_energy["recorded_water_enthalpy_gain_j"] < water_band["upper_j"]
    unbiased_samples = [
        {**sample, "value": sample["value"] - injected[WATER_CHANNEL][0]}
        if sample["channel"] == WATER_CHANNEL else sample
        for sample in scenario["samples"]
    ]
    unbiased = dispatch_calculation("/api/v1/kit-water-replay", {**scenario, "samples": unbiased_samples})
    unbiased_energy = next(row for row in unbiased["recorded_calorimetry"] if row["outlet_channel"] == WATER_CHANNEL)
    assert unbiased_energy["nickel_model"] == water_energy["nickel_model"]
    assert max(abs(point["residual"] + injected[WALL_CHANNEL][0]) for point in wall["points"]) < 1e-6
    assert max(abs(point["residual"] + injected[MIXED_OUTLET_CHANNEL][0]) for point in mixed["points"]) < 2e-5
    lines += ["", "The replay verifies one observation outside the declared run and three independently shifted clocks.", "",
              ("The aligned command trace includes the 18 s switch-off while the model contact-power samples remain "
               "at the comparison timestamps. At the comparison start the command is zero and residual heat flows "
               f"into the nickel at {diagnostics['frames'][0]['modeled_nickel_contact_power_w']:.1f} W."), "",
              (f"The PM9 fixture uses a 2 s sensor time constant, 4% coupling to a 288.15 K mount and a separately integrated reference. "
               f"Its physical-temperature RMSE is {wall['physical_rmse']:.3f} K and the indicated-temperature RMSE "
               f"is {wall['rmse']:.3f} K with a known −0.220 K measurement offset."), "",
              (f"The comparison starts five seconds after the first heater pulse ends. The preceding "
               f"{report['prehistory_duration_s']:g} seconds of driver history leave "
               f"{initial['stored_heater_energy_j'] / 1000:.2f} kJ in the aluminum and "
               f"{initial['stored_nickel_energy_j'] / 1000:.2f} kJ in the nickel at the comparison start. "
               f"With a fresh uniform start the PM9 sensor RMSE is {cold_wall['rmse']:.3f} K."), "",
              (f"The synthetic outlet path contains {transport['liquid_volume_m3'] * 1e6:g} mL of water. Its nominal "
               f"residence time at the first recorded flow is {transport['initial_flow_residence_time_s']:.3f} s. "
               f"The post-mixer comparison includes the subsequent flow change and a separate 0.75 s sensor response. "
               f"Its indication RMSE is {mixed['rmse']:.3f} K with an injected +0.080 K measurement offset."), "",
              ("The recorded-energy audit includes 15.5 s and skips an 8.5 s outlet measurement gap. "
               f"Electrical input across the retained intervals is {water_energy['recorded_electrical_energy_j'] / 1000:.3f} kJ. "
               f"The measured nickel outlet implies {water_energy['recorded_water_enthalpy_gain_j'] / 1000:.3f} kJ "
               f"carried by the water. The model carries "
               f"{water_energy['nickel_model']['modeled_water_enthalpy_gain_j'] / 1000:.3f} kJ across the same intervals."), "",
              (f"With the supplied synthetic measurement bands, the electrical input ranges from "
               f"{electrical_band['lower_j'] / 1000:.3f} to {electrical_band['upper_j'] / 1000:.3f} kJ. "
               f"The water energy ranges from {water_band['lower_j'] / 1000:.3f} to "
               f"{water_band['upper_j'] / 1000:.3f} kJ. The bounds use the held input trace and outlet interpolation."), "",
              (f"Removing the known +0.120 K synthetic outlet offset gives "
               f"{unbiased_energy['recorded_water_enthalpy_gain_j'] / 1000:.3f} kJ. The remaining difference of "
               f"{abs(unbiased_energy['recorded_water_enthalpy_gain_j'] - unbiased_energy['nickel_model']['modeled_water_enthalpy_gain_j']):.1f} J "
               "compares integration of the sparse outlet samples with the solver's internal flux history."), "",
              "## Differential-pressure step verification", "",
              ("The isothermal unheated tube receives a held flow step at 0.5 s. The synthetic sensor target uses "
               "the analytic underdamped step response with a 1.25 Hz natural frequency and damping ratio 0.25. "
               f"The physical differential jumps to {pressure_step['points'][1]['physical_prediction']:.1f} Pa "
               f"while the indication is still {pressure_step['points'][1]['predicted']:.1f} Pa. "
               f"The indicated RMSE against the analytic trace is {pressure_step['rmse']:.3g} Pa. "
               "This test uses assumed sensor coefficients."), "",
              "[Loadable synthetic fixture](synthetic-input.json) · [Run-level report](evidence.json)"]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "synthetic-input.json").write_text(json.dumps(scenario, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (OUTPUT / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (OUTPUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Verified {report['observation_count']} synthetic observations across {len(report['channels'])} channels.")


if __name__ == "__main__":
    main()
