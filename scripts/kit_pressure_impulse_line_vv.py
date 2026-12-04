"""Check distributed impulse lines against a continuous model and published data."""

from __future__ import annotations

import cmath
import json
from dataclasses import replace
from itertools import pairwise
from math import pi, sin

import numpy as np
from scipy.linalg import expm
from scipy.special import ive

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.constants import STANDARD_GRAVITY_M_S2
from rocket_propulsion.heat_transfer.kit_pressure_sensor import (
    KITPressureImpulseLine,
    KITPressureLineSection,
    KITPressureWallCreepTerm,
    _ImpulseLinePairPressure,
    _ImpulseLinePressure,
)
from rocket_propulsion.heat_transfer.kit_water_replay import DRIVER_CHANNELS
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar
from scripts.kit_pressure_sensor_vv import FIXTURE, ROOT

OUTPUT = ROOT / "verification/kit_pressure_impulse_line"
TEMPERATURE_K = 293.15
REFERENCE_PRESSURE_PA = 150000.0
WATER_ISOBAR = wall_fluid_isobar("water", REFERENCE_PRESSURE_PA)
WATER = WATER_ISOBAR.at_temperature(TEMPERATURE_K)
INLET_NEEDLE = KITPressureLineSection(0.013, 0.0007)
WALL_TEST_SOURCE = "https://doi.org/10.1299/jfst.4.234"


def _instrument(config: KITPressureImpulseLine, initial: float = 0.0) -> _ImpulseLinePressure:
    temperature = config.liquid_temperature_k or TEMPERATURE_K
    return _ImpulseLinePressure(config, WATER_ISOBAR.at_temperature(temperature), temperature, REFERENCE_PRESSURE_PA, initial,
                                np, expm, fluid_at_temperature=WATER_ISOBAR.at_temperature)


def _continuous_chain(config: KITPressureImpulseLine, frequency_hz: float) -> np.ndarray:
    frequency = 2j * pi * frequency_hz
    chain = np.eye(2, dtype=complex)
    for section in (*config.upstream_sections, config, *config.downstream_sections):
        water = WATER_ISOBAR.at_temperature(section.liquid_temperature_k or config.liquid_temperature_k or TEMPERATURE_K)
        radius = section.inner_diameter_m / 2.0
        area = pi * radius**2
        speed = section.effective_wave_speed_m_s or water.sound_speed_m_s
        inertia = frequency * water.density_kg_m3 * section.length_m / area
        if config.viscous_radial_modes:
            diffusion_rate = water.viscosity_pa_s / water.density_kg_m3 / radius**2
            argument = cmath.sqrt(frequency / diffusion_rate)
            series = inertia * ive(0, argument) / ive(2, argument)
        else:
            series = 8.0 * pi * water.viscosity_pa_s * section.length_m / area**2 + inertia
        instantaneous = area / (water.density_kg_m3 * speed**2) + (section.instantaneous_wall_area_compliance_m2_pa or 0.0)
        if section.wall_youngs_modulus_pa is not None:
            instantaneous += area * section.inner_diameter_m / (section.wall_youngs_modulus_pa * section.wall_thickness_m)
        retarded = sum(term.area_compliance_m2_pa / (1.0 + frequency * term.retardation_time_s)
                       for term in section.wall_creep_terms)
        shunt = frequency * section.length_m * (instantaneous + retarded)
        wavenumber = cmath.sqrt(series * shunt)
        diagonal = cmath.cosh(wavenumber)
        coupling = cmath.sinh(wavenumber) / wavenumber
        chain = chain @ np.array([[diagonal, series * coupling], [shunt * coupling, diagonal]])
    return chain


def _continuous_response(line: _ImpulseLinePressure, config: KITPressureImpulseLine, frequency_hz: float) -> complex:
    chain = _continuous_chain(config, frequency_hz)
    load = 2j * pi * frequency_hz * line.properties.added_terminal_compliance_m3_pa
    return 1.0 / (chain[0, 0] + load * chain[0, 1])


def _first_crossing(times: list[float], readings: list[float], target: float = 0.1) -> float:
    upper = next(i for i, value in enumerate(readings) if value >= target)
    return times[upper - 1] + ((target - readings[upper - 1]) / (readings[upper] - readings[upper - 1])) * (
        times[upper] - times[upper - 1]
    )


def _wall_creep_benchmark() -> dict:
    # Fig. 4 pressure-area slope at 5.6 kPa and the measured Voigt time.
    creep = KITPressureWallCreepTerm(0.1804e-9, 0.0025)
    length, diameter = 2.04, 0.009
    frequencies = np.linspace(0.5, 5.5, 101)
    convergence = []
    for cells in (8, 16, 32):
        config = KITPressureImpulseLine(length, diameter, axial_cells=cells, viscous_radial_modes=16, wall_creep_terms=(creep,))
        line = _instrument(config)
        expected = np.array([_continuous_response(line, config, frequency) for frequency in frequencies])
        observed = np.array([line.transfer(frequency) for frequency in frequencies])
        convergence.append({"cells": cells, "maximum_complex_gain_error": float(np.max(np.abs(observed - expected)))})
    elastic_config = KITPressureImpulseLine(length, diameter, viscous_radial_modes=16,
                                           instantaneous_wall_area_compliance_m2_pa=creep.area_compliance_m2_pa)
    elastic_line = _instrument(elastic_config)
    elastic = np.array([_continuous_response(elastic_line, elastic_config, frequency) for frequency in frequencies])
    elastic_peak, creep_peak = int(np.argmax(np.abs(elastic))), int(np.argmax(np.abs(expected)))
    return {"source": WALL_TEST_SOURCE, "length_m": length, "diameter_m": diameter,
            "wall_area_compliance_m2_pa": creep.area_compliance_m2_pa, "retardation_time_s": creep.retardation_time_s,
            "frequencies_hz": frequencies.tolist(), "axial_convergence": convergence,
            "elastic_peak_hz": float(frequencies[elastic_peak]), "retarded_peak_hz": float(frequencies[creep_peak]),
            "elastic_peak_gain": float(abs(elastic[elastic_peak])), "retarded_peak_gain": float(abs(expected[creep_peak]))}


def _paired_line_benchmark() -> dict:
    high = KITPressureImpulseLine(0.05, 0.001, effective_wave_speed_m_s=40.0)
    low = replace(high, length_m=0.25)
    diaphragm = 1e-14
    frequencies = np.linspace(5.0, 60.0, 23)
    errors = []
    for cells in (8, 16, 32):
        pair = _ImpulseLinePairPressure(_instrument(replace(high, axial_cells=cells)), _instrument(replace(low, axial_cells=cells)),
                                        diaphragm, REFERENCE_PRESSURE_PA, 0.0, np, expm)
        deviations = []
        for frequency in frequencies:
            shunt = 2j * pi * frequency * diaphragm * np.array([[1.0, -1.0], [-1.0, 1.0]])
            top = np.array([_continuous_chain(config, frequency)[0] for config in (high, low)])
            mapping = np.diag(top[:, 0]) + np.diag(top[:, 1]) @ shunt
            expected = np.linalg.solve(mapping.T, np.array([1.0, -1.0]))
            deviations.append(float(np.max(np.abs(pair.transfer(frequency) - expected))))
        errors.append({"axial_cells_per_leg": cells, "maximum_complex_gain_error": max(deviations)})

    matched = _ImpulseLinePairPressure(_instrument(high), _instrument(high), diaphragm, REFERENCE_PRESSURE_PA, 0.0, np, expm)
    step_pressure = 500.0
    dt = 0.00025
    steps = 480
    signals: dict[str, list[float]] = {"matched_pa": [matched.value], "unequal_pa": [pair.value]}
    for _ in range(steps):
        for line, trace in ((matched, signals["matched_pa"]), (pair, signals["unequal_pa"])):
            line.advance(0.0, 0.0, dt, REFERENCE_PRESSURE_PA + step_pressure)
            trace.append(line.value)
    return {"upstream_length_m": high.length_m, "downstream_length_m": low.length_m,
            "inner_diameter_m": high.inner_diameter_m, "wave_speed_m_s": high.effective_wave_speed_m_s,
            "diaphragm_compliance_m3_pa": diaphragm, "common_pressure_step_pa": step_pressure,
            "time_s": [i * dt for i in range(steps + 1)], "axial_convergence": errors,
            "peak_matched_pa": max(map(abs, signals["matched_pa"])), "peak_unequal_pa": max(map(abs, signals["unequal_pa"])),
            **signals}


def _dense_tap_fixture(sample_rate_hz: int = 100000) -> tuple[dict, tuple[float, ...], dict[float, float]]:
    duration = 0.04
    pressure = {i / sample_rate_hz: REFERENCE_PRESSURE_PA + 130.0 * sin(2.0 * pi * 37.0 * i / sample_rate_hz)
                + 30.0 * sin(2.0 * pi * 1173.0 * i / sample_rate_hz) for i in range(int(duration * sample_rate_hz) + 1)}
    observations = tuple(sorted(pressure.keys() | {0.006437, duration}))
    samples = [{"time_s": 0.0, "channel": channel, "value": value}
               for channel, value in zip(DRIVER_CHANNELS, (291.0, 0.12, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0), strict=True)]
    samples.extend({"time_s": t, "channel": "pressure.raw_taps_pa", "value": 0.0} for t in observations)
    samples.extend({"time_s": t, "channel": "pressure.upstream_tap_absolute_pa", "value": value} for t, value in pressure.items())
    high = {"length_m": 0.05, "inner_diameter_m": 0.001, "effective_wave_speed_m_s": 40.0, "axial_cells": 4}
    adapter = {"tap_bore_diameter_m": 0.022, "straight_length_m": 0.12}
    payload = {"duration_s": duration, "time_step_s": 0.004, "axial_cells": 8, "radial_cells": 2, "harmonics": 8,
               "heater_contact_resistance_m2_k_w": 3.2258e-5, "inlet_pressure_pa": REFERENCE_PRESSURE_PA,
               "ambient_temperature_k": TEMPERATURE_K, "pressure_taps": {"upstream_adapter": adapter, "downstream_adapter": adapter},
               "samples": samples, "pressure_impulse_line": {"pressure.raw_taps_pa": {
                   "upstream": high, "downstream": {**high, "length_m": 0.25}, "diaphragm_compliance_m3_pa": 1e-14,
               }}}
    return payload, observations, pressure


def _hydrostatic_benchmark() -> dict:
    level = KITPressureImpulseLine(0.75, 0.001)
    down = replace(level, elevation_change_m=-0.05)
    warm_temperature = 323.15
    warm = WATER_ISOBAR.at_temperature(warm_temperature)
    returning = KITPressureLineSection(0.4, 0.001, elevation_change_m=-0.25, liquid_temperature_k=warm_temperature)
    rising = KITPressureImpulseLine(0.35, 0.001, elevation_change_m=0.25, downstream_sections=(returning,))
    cases = (
        ("Two equal drops", down, down, 0.0),
        ("Upstream port 50 mm lower", down, level, 0.05 * STANDARD_GRAVITY_M_S2 * WATER.density_kg_m3),
        ("Cold ascent and warm descent to the same elevation", rising, level,
         STANDARD_GRAVITY_M_S2 * 0.25 * (warm.density_kg_m3 - WATER.density_kg_m3)),
    )
    results = []
    for name, high, low, expected in cases:
        probe = _ImpulseLinePairPressure(_instrument(high), _instrument(low), 1e-14, REFERENCE_PRESSURE_PA, 0.0, np, expm)
        initial = probe.value
        probe.advance(0.0, 0.0, 3.0, REFERENCE_PRESSURE_PA + 500.0)
        results.append({"geometry": name, "analytical_head_pa": expected, "initial_indication_pa": initial,
                        "settled_indication_pa": probe.value})
    return {"cold_temperature_k": TEMPERATURE_K, "warm_temperature_k": warm_temperature,
            "trials": results}


def _terminal_gas_benchmark() -> dict:
    geometry = KITPressureImpulseLine(0.15, 0.001, axial_cells=4, effective_wave_speed_m_s=45.0)
    volume, exponent, diaphragm = 5e-9, 1.2, 1e-14
    high = _instrument(replace(geometry, trapped_gas_volume_m3=volume, gas_compression_exponent=exponent))
    low = _instrument(geometry)
    trials = []
    for step in (5.0, 40000.0):
        linear = _ImpulseLinePairPressure(high, low, diaphragm, REFERENCE_PRESSURE_PA, 0.0, np, expm)
        gas = _ImpulseLinePairPressure(high, low, diaphragm, REFERENCE_PRESSURE_PA, 0.0, np, expm, terminal_gas_model="polytropic")
        linear_readings, gas_readings = [], []
        for _ in range(120):
            linear.advance(0.0, 0.0, 0.00025, REFERENCE_PRESSURE_PA + step)
            gas.advance(0.0, 0.0, 0.00025, REFERENCE_PRESSURE_PA + step)
            linear_readings.append(linear.value)
            gas_readings.append(gas.value)
        trials.append({"common_step_pa": step, "linear_peak_pa": max(map(abs, linear_readings)),
                       "polytropic_peak_pa": max(map(abs, gas_readings)),
                       "maximum_trace_difference_pa": max(abs(a - b) for a, b in zip(linear_readings, gas_readings, strict=True)),
                       "equilibrium_gas_volume_fraction": (REFERENCE_PRESSURE_PA / (REFERENCE_PRESSURE_PA + step))**(1.0 / exponent)})
    return {"reference_absolute_pa": REFERENCE_PRESSURE_PA, "initial_volume_m3": volume, "exponent": exponent,
            "duration_s": 0.03, "trials": trials}


def _dense_tap_benchmark() -> dict:
    payload, observations, pressure = _dense_tap_fixture()
    report = dispatch_calculation("/api/v1/kit-water-replay", payload)
    points = report["channels"][0]["points"]
    raw_dp = points[0]["physical_prediction"]
    line = payload["pressure_impulse_line"]["pressure.raw_taps_pa"]
    upstream = _instrument(KITPressureImpulseLine(**line["upstream"]))
    downstream = _instrument(KITPressureImpulseLine(**line["downstream"]))
    pair = _ImpulseLinePairPressure(upstream, downstream, line["diaphragm_compliance_m3_pa"], REFERENCE_PRESSURE_PA, raw_dp, np, expm)
    independently_aligned = {0.0: pair.value}
    held = REFERENCE_PRESSURE_PA
    for begin, end in pairwise(sorted(pressure.keys() | set(observations))):
        held = pressure.get(begin, held)
        pair.advance(raw_dp, raw_dp, end - begin, held)
        if end in observations:
            independently_aligned[end] = pair.value
    disagreement = max(abs(p["predicted"] - independently_aligned[p["time_s"]]) for p in points)
    return {"sample_rate_hz": 100000, "pressure_samples": len(pressure), "thermal_steps": report["integration_steps"],
            "pressure_observations": len(points), "off_grid_observation_time_s": 0.006437,
            "maximum_pressure_disagreement_pa": disagreement,
            "maximum_physical_dp_drift_pa": max(abs(p["physical_prediction"] - raw_dp) for p in points),
            "flow_ramp_refinement": _dense_tap_flow_refinement(payload)}


def _dense_tap_flow_refinement(payload: dict) -> dict:
    flow_updates = [{"channel": "water.mass_flow_kg_s", "time_s": time, "value": rate}
                    for time, rate in ((0.015, 0.18), (0.04, 0.14))]
    controls = {**payload, "samples": [*payload["samples"], *flow_updates], "mass_flow_interpolation": "linear",
                "pressure_observation_model": "lumped_inertial"}
    trials = []
    for dt in (0.004, 0.002, 0.001, 0.00025):
        report = dispatch_calculation("/api/v1/kit-water-replay", {**controls, "time_step_s": dt})
        points = np.array([point["predicted"] for point in report["channels"][0]["points"]])
        trials.append((dt, report["integration_steps"], points))
    reference_dt, reference_steps, reference = trials[-1]
    return {"reference_step_s": reference_dt, "reference_steps": reference_steps,
            "trials": [{"maximum_thermal_step_s": dt, "thermal_steps": steps,
                        "maximum_indicated_difference_pa": float(np.max(np.abs(points - reference)))}
                       for dt, steps, points in trials[:-1]]}


def verify() -> dict:
    analytical_trials = []
    for modes, needle in ((0, ()), (16, ()), (16, (INLET_NEEDLE,))):
        for cells in (8, 16, 32):
            config = KITPressureImpulseLine(0.4, 0.002, effective_wave_speed_m_s=45.0, viscous_radial_modes=modes,
                                            trapped_gas_volume_m3=2.5e-7, axial_cells=cells, upstream_sections=needle)
            line = _instrument(config)
            frequencies = np.linspace(2.0, 30.0, 29)
            errors = [abs(line.transfer(frequency) - _continuous_response(line, config, frequency)) for frequency in frequencies]
            analytical_trials.append({"axial_cells": cells, "viscous_radial_modes": modes,
                                      "inlet_needle": bool(needle),
                                      "maximum_complex_gain_error": max(errors), "dc_gain": abs(line.transfer(0.0))})
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    times = fixture["time_s"]
    frequencies = np.array(fixture["frequency_hz"])
    measured_reference = fixture["reference_normalized_pressure"]
    reference_crossing = _first_crossing(times, measured_reference)
    tests = []
    for row in fixture["configurations"]:
        length = row["tube_length_mm"] / 1000.0
        recorded = row["indicated_normalized_pressure"]
        transit = _first_crossing(times, recorded) - reference_crossing
        measured_amplitude = np.array(row["amplitude_ratio"])
        observed_peak = int(np.argmax(measured_amplitude))
        for modes, needle in ((0, ()), (16, ()), (16, (INLET_NEEDLE,))):
            config = KITPressureImpulseLine(length, 0.001, effective_wave_speed_m_s=length / transit,
                                            axial_cells=32, viscous_radial_modes=modes, upstream_sections=needle)
            line = _instrument(config, measured_reference[0])
            response = np.array([line.transfer(frequency) for frequency in frequencies])
            amplitude = np.abs(response)
            phase_deg = np.degrees(np.unwrap(np.angle(response)))
            predicted = [line.value]
            for i in range(1, len(times)):
                line.advance(measured_reference[i - 1], measured_reference[i], times[i] - times[i - 1])
                predicted.append(line.value)
            predicted_peak = int(np.argmax(amplitude))
            tests.append({
                "tube_length_mm": row["tube_length_mm"], "group_speed_from_step_m_s": length / transit,
                "viscous_radial_modes": modes, "axial_cells": config.axial_cells, "inlet_needle": bool(needle),
                "measured_peak_frequency_hz": float(frequencies[observed_peak]),
                "modeled_peak_frequency_hz": float(frequencies[predicted_peak]),
                "measured_peak_amplitude_ratio": float(measured_amplitude[observed_peak]),
                "modeled_peak_amplitude_ratio": float(amplitude[predicted_peak]),
                "step_rmse": float(np.sqrt(np.mean((np.array(predicted) - recorded)**2))),
                "frequency_hz": frequencies.tolist(), "modeled_amplitude_ratio": amplitude.tolist(),
                "modeled_phase_deg": phase_deg.tolist(), "modeled_step": predicted,
            })
    return {"source": fixture["source"], "inlet_needle_length_m": INLET_NEEDLE.length_m,
            "inlet_needle_inner_diameter_m": INLET_NEEDLE.inner_diameter_m,
            "analytic": analytical_trials, "silicone_trials": tests, "step_times_s": times,
            "wall_creep": _wall_creep_benchmark(), "unequal_pair": _paired_line_benchmark(),
            "dense_tap_replay": _dense_tap_benchmark(), "hydrostatic_head": _hydrostatic_benchmark(),
            "terminal_gas": _terminal_gas_benchmark()}


def _summary(evidence: dict) -> str:
    lines = [
        "# KIT impulse-line dynamics", "",
        ("The conservative pressure-and-flow cells use liquid inertia, laminar flow resistance and compressibility. "
         "The continuous reference includes terminal compliance and cascades the exact harmonic impedance "
         "of each tube section. The modal implementation also has a separate radial convergence test "
         "against the closed-form Bessel impedance at fixed axial resolution. "
         "The reported error is the largest complex gain difference between 2 and 30 Hz."), "",
        "| Main tube cells | Viscous radial modes | Inlet needle | Maximum complex gain error |",
        "| ---: | ---: | :--- | ---: |",
    ]
    for result in evidence["analytic"]:
        lines.append(f"| {result['axial_cells']} | {result['viscous_radial_modes']} | "
                     f"{'Included' if result['inlet_needle'] else 'Omitted'} | {result['maximum_complex_gain_error']:.3g} |")
    lines.extend([
        "",
        ("The silicone comparison uses Fig. 7 step records to estimate the propagation speed from the reference-to-line "
         "delay at 10% of the normalized pressure step. The 0.5 ms digitized sample interval limits that estimate. "
         "Each model keeps the same viscosity and silicone wave speed and a closed end without added terminal compliance. "
         "The needle case uses the published 13 mm length and 0.7 mm bore with the rigid-wall approximation. "
         "Figure 8 supplies the amplitude curves used for comparison. Fluid and load parameters are fixed across cases."), "",
        "| Tube | Inferred speed | Viscous radial modes | Inlet needle | Measured peak | Modeled peak | Measured gain | Modeled gain | Step RMSE |",
        "| ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for result in evidence["silicone_trials"]:
        lines.append(f"| {result['tube_length_mm']} mm | {result['group_speed_from_step_m_s']:.1f} m/s | "
                     f"{result['viscous_radial_modes']} | {'Included' if result['inlet_needle'] else 'Omitted'} | "
                     f"{result['measured_peak_frequency_hz']:.1f} Hz | {result['modeled_peak_frequency_hz']:.1f} Hz | "
                     f"{result['measured_peak_amplitude_ratio']:.2f} | {result['modeled_peak_amplitude_ratio']:.2f} | "
                     f"{result['step_rmse']:.3f} |")
    wall = evidence["wall_creep"]
    lines.extend([
        "",
        ("Including the inlet needle reduces peak frequency, gain and step error for both lengths. "
         "Jentzsch et al. report unknown silicone modulus. The bore transition, the flexible sensor adapter, "
         "the wall and the sensor cavity may contribute to the remaining difference."), "",
        "## Retarded wall compliance", "",
        (f"The closed-end comparison uses a separate published silicone tube, {wall['length_m']:g} m long "
         f"with a {1000 * wall['diameter_m']:g} mm bore. Its independently measured quasi-static area compliance "
         f"is approximately {wall['wall_area_compliance_m2_pa'] * 1e9:g} mm²/kPa and the reported Voigt time "
         f"is {1000 * wall['retardation_time_s']:g} ms. The same relaxed area compliance is used in the elastic "
         "and retarded cases. The closed-end boundary differs from the paper's resistive outlet. The material inputs "
         "belong to this tube. Installed KIT line dimensions, wall properties and pressure traces remain necessary for rig validation."), "",
        (f"The continuous closed-end calculation gives an elastic peak gain of {wall['elastic_peak_gain']:.3g} "
         f"at {wall['elastic_peak_hz']:.2f} Hz and a retarded peak gain of {wall['retarded_peak_gain']:.3g} "
         f"at {wall['retarded_peak_hz']:.2f} Hz over 0.5–5.5 Hz."), "",
        "| Axial cells | Maximum complex gain error with wall creep |",
        "| ---: | ---: |",
    ])
    for result in wall["axial_convergence"]:
        lines.append(f"| {result['cells']} | {result['maximum_complex_gain_error']:.3g} |")
    pair = evidence["unequal_pair"]
    lines.extend([
        "", "## Separate pressure legs", "",
        (f"A synthetic {pair['common_pressure_step_pa']:g} Pa step is applied to both taps with zero tap differential. "
         f"The unequal lines are {pair['upstream_length_m']:g} m and {pair['downstream_length_m']:g} m long. "
         f"The matched pair uses the shorter length on both sides. The peak indicated differential is "
         f"{pair['peak_matched_pa']:.3g} Pa for the matched pair and {pair['peak_unequal_pa']:.1f} Pa for the unequal pair. "
         "These are modeled signals for the stated geometry and input. The analytical comparison couples the "
         "continuous lines through diaphragm volume balance at 5–60 Hz."), "",
        "| Axial cells per leg | Maximum complex gain error |", "| ---: | ---: |",
    ])
    for result in pair["axial_convergence"]:
        lines.append(f"| {result['axial_cells_per_leg']} | {result['maximum_complex_gain_error']:.3g} |")
    dense = evidence["dense_tap_replay"]
    lines.extend([
        "", "## High-rate tap input and output replay", "",
        (f"A synthetic isothermal replay with constant flow supplies {dense['pressure_samples']:,} upstream pressure samples "
         f"at {dense['sample_rate_hz'] / 1000:g} kHz. The instrument reports {dense['pressure_observations']:,} comparisons, "
         f"including one asynchronous observation. The physical solver takes {dense['thermal_steps']} thermal steps. "
         "Against a direct instrument reference stepped at every pressure sample "
         f"and observation timestamp, the largest indicated pressure difference is {dense['maximum_pressure_disagreement_pa']:.3g} Pa. "
         "The comparison uses the same physical tap differential throughout the isothermal run."),
    ])
    flow = dense["flow_ramp_refinement"]
    lines.extend([
        "", ("A second replay uses the same absolute pressure input and adds a piecewise-linear flow ramp from 0.12 "
             f"to 0.18 and then 0.14 kg/s, with the process inertia term enabled. The {flow['reference_step_s'] * 1000:g} ms "
             f"numerical reference takes {flow['reference_steps']} thermal steps."), "",
        "| Maximum thermal step | Thermal steps | Maximum indicated difference |", "| ---: | ---: | ---: |",
    ])
    for trial in flow["trials"]:
        lines.append(f"| {trial['maximum_thermal_step_s'] * 1000:g} ms | {trial['thermal_steps']} | "
                     f"{trial['maximum_indicated_difference_pa']:.3g} Pa |")
    head = evidence["hydrostatic_head"]
    lines.extend([
        "", "## Hydrostatic pressure head", "",
        (f"The water columns use {head['cold_temperature_k'] - 273.15:g} °C water. The warm descent uses "
         f"{head['warm_temperature_k'] - 273.15:g} °C water on a 250 mm vertical return. The tap pressures start equal "
         "and receive the same 500 Pa step. The analytical indication sums the signed density-weighted heights."), "",
        "| Geometry | Analytical head | Initial indication | Indication after 3 s |", "| :--- | ---: | ---: | ---: |",
    ])
    for trial in head["trials"]:
        lines.append(f"| {trial['geometry']} | {trial['analytical_head_pa']:.3f} Pa | "
                     f"{trial['initial_indication_pa']:.3f} Pa | {trial['settled_indication_pa']:.3f} Pa |")
    lines.extend([
        "", ("KIT Fig. 3.1 documents the pressure chambers. The installed impulse-line elevations and fill-liquid "
             "temperatures are required to apply this calculation on the rig."),
    ])
    gas = evidence["terminal_gas"]
    lines.extend([
        "", "## Pressure-dependent terminal gas", "",
        (f"The upstream port starts with {gas['initial_volume_m3'] * 1e9:g} µL of trapped gas at "
         f"{gas['reference_absolute_pa'] / 1000:g} kPa absolute and uses a polytropic exponent of {gas['exponent']:g}. "
         f"The synthetic runs share the same tap input on both sides and compare the peak absolute indication "
         f"over {gas['duration_s'] * 1000:g} ms. An independent regression solves the same cavity using stored "
         "liquid volume and a scalar volume balance. Actual pocket volume and compression behaviour are needed for rig validation."), "",
        "| Common tap step | Linearized peak | Polytropic peak | Maximum trace difference | Equilibrium gas volume |",
        "| ---: | ---: | ---: | ---: | ---: |",
    ])
    for trial in gas["trials"]:
        lines.append(f"| {trial['common_step_pa']:g} Pa | {trial['linear_peak_pa']:.5g} Pa | {trial['polytropic_peak_pa']:.5g} Pa | "
                     f"{trial['maximum_trace_difference_pa']:.5g} Pa | {100 * trial['equilibrium_gas_volume_fraction']:.3f}% |")
    lines.extend([
        "",
        ("[Water-filled transducer experiment](https://link.springer.com/article/10.1007/s00348-024-03854-5) "
         "· [KIT pressure chamber drawing](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=54) "
         "· [Polytropic air pocket in a water pipe](https://www.mdpi.com/2073-4441/10/11/1698) "
         "· [Transmitter installation guidance](https://www.emerson.com/is/content/emerson/en/measurement-instrumentation/technical/products/pressure/documents/doc-rosemount-3051s-00809-0200-4802.pdf#page=35) "
         "· [Common-mode pressure in impulse lines](https://www.emerson.com/content/dam/emerson/en/measurement-instrumentation/technical/products/pressure/documents/dl-rmt-3051-pressure-transmitter-76002.pdf#page=132) "
         f"· [Silicone material measurements]({wall['source']}) "
         "· [Womersley harmonic pipe solution](https://pmc.ncbi.nlm.nih.gov/articles/PMC1365740/) "
         "· [Bessel product expansion](https://dlmf.nist.gov/10.21.E15) "
         "· [Tube and cavity response](https://resolver.tudelft.nl/uuid:e88af84e-120f-4c27-8123-3225c2acd4ad) "
         "· [Run data](evidence.json)"),
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    evidence = verify()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(evidence, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    report = _summary(evidence)
    (OUTPUT / "summary.md").write_text(report, encoding="utf-8")
    print(report)
