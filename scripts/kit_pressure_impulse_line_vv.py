"""Check distributed impulse lines against a continuous model and published data."""

from __future__ import annotations

import cmath
import json
from math import pi

import numpy as np
from scipy.linalg import expm
from scipy.special import ive

from rocket_propulsion.heat_transfer.kit_pressure_sensor import (
    KITPressureImpulseLine,
    _ImpulseLinePressure,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar
from scripts.kit_pressure_sensor_vv import FIXTURE, ROOT

OUTPUT = ROOT / "verification/kit_pressure_impulse_line"
TEMPERATURE_K = 293.15
REFERENCE_PRESSURE_PA = 150000.0
WATER = wall_fluid_isobar("water", REFERENCE_PRESSURE_PA).at_temperature(TEMPERATURE_K)


def _instrument(config: KITPressureImpulseLine, initial: float = 0.0) -> _ImpulseLinePressure:
    return _ImpulseLinePressure(config, WATER, TEMPERATURE_K, REFERENCE_PRESSURE_PA, initial, np, expm)


def _continuous_response(line: _ImpulseLinePressure, config: KITPressureImpulseLine, frequency_hz: float) -> complex:
    properties = line.properties
    frequency = 2j * pi * frequency_hz
    inertia = frequency * properties.line_inertance_pa_s2_m3
    if config.viscous_radial_modes:
        diffusion_rate = WATER.viscosity_pa_s / WATER.density_kg_m3 / (config.inner_diameter_m / 2.0)**2
        argument = cmath.sqrt(frequency / diffusion_rate)
        series = inertia * ive(0, argument) / ive(2, argument)
    else:
        series = properties.line_flow_resistance_pa_s_m3 + inertia
    wavenumber = cmath.sqrt(series * frequency * properties.line_compliance_m3_pa)
    load = frequency * properties.added_terminal_compliance_m3_pa
    return 1.0 / (cmath.cosh(wavenumber) + series * load * cmath.sinh(wavenumber) / wavenumber)


def _first_crossing(times: list[float], readings: list[float], target: float = 0.1) -> float:
    upper = next(i for i, value in enumerate(readings) if value >= target)
    return times[upper - 1] + ((target - readings[upper - 1]) / (readings[upper] - readings[upper - 1])) * (
        times[upper] - times[upper - 1]
    )


def verify() -> dict:
    analytical_trials = []
    for modes in (0, 16):
        for cells in (8, 16, 32):
            config = KITPressureImpulseLine(0.4, 0.002, effective_wave_speed_m_s=45.0, viscous_radial_modes=modes,
                                            trapped_gas_volume_m3=2.5e-7, axial_cells=cells)
            line = _instrument(config)
            frequencies = np.linspace(2.0, 30.0, 29)
            errors = [abs(line.transfer(frequency) - _continuous_response(line, config, frequency)) for frequency in frequencies]
            analytical_trials.append({"axial_cells": cells, "viscous_radial_modes": modes,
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
        for modes in (0, 16):
            config = KITPressureImpulseLine(length, 0.001, effective_wave_speed_m_s=length / transit,
                                            axial_cells=32, viscous_radial_modes=modes)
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
                "viscous_radial_modes": modes, "axial_cells": config.axial_cells,
                "measured_peak_frequency_hz": float(frequencies[observed_peak]),
                "modeled_peak_frequency_hz": float(frequencies[predicted_peak]),
                "measured_peak_amplitude_ratio": float(measured_amplitude[observed_peak]),
                "modeled_peak_amplitude_ratio": float(amplitude[predicted_peak]),
                "step_rmse": float(np.sqrt(np.mean((np.array(predicted) - recorded)**2))),
                "frequency_hz": frequencies.tolist(), "modeled_amplitude_ratio": amplitude.tolist(),
                "modeled_phase_deg": phase_deg.tolist(), "modeled_step": predicted,
            })
    return {"source": fixture["source"], "analytic": analytical_trials, "silicone_trials": tests, "step_times_s": times}


def _summary(evidence: dict) -> str:
    lines = [
        "# KIT impulse-line dynamics", "",
        ("The conservative pressure-and-flow cells use liquid inertia, laminar flow resistance and compressibility. "
         "The continuous reference includes terminal compliance and uses the exact harmonic pipe impedance "
         "for each viscous closure. The modal implementation also has a separate radial convergence test "
         "against the closed-form Bessel impedance at fixed axial resolution. "
         "The reported error is the largest complex gain difference between 2 and 30 Hz."), "",
        "| Axial cells | Viscous radial modes | Maximum complex gain error |",
        "| ---: | ---: | ---: |",
    ]
    for result in evidence["analytic"]:
        lines.append(f"| {result['axial_cells']} | {result['viscous_radial_modes']} | {result['maximum_complex_gain_error']:.3g} |")
    lines.extend([
        "",
        ("The silicone comparison uses Fig. 7 step records to estimate the propagation speed from the reference-to-line "
         "delay at 10% of the normalized pressure step. The 0.5 ms digitized sample interval limits that estimate. "
         "Each model uses the same viscosity and wave speed and a closed end without added terminal compliance. "
         "The comparison uses the Fig. 8 amplitude curves without adjusting the viscous parameters."), "",
        "| Tube | Inferred speed | Viscous radial modes | Measured peak | Modeled peak | Measured gain | Modeled gain | Step RMSE |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for result in evidence["silicone_trials"]:
        lines.append(f"| {result['tube_length_mm']} mm | {result['group_speed_from_step_m_s']:.1f} m/s | "
                     f"{result['viscous_radial_modes']} | "
                     f"{result['measured_peak_frequency_hz']:.1f} Hz | {result['modeled_peak_frequency_hz']:.1f} Hz | "
                     f"{result['measured_peak_amplitude_ratio']:.2f} | {result['modeled_peak_amplitude_ratio']:.2f} | "
                     f"{result['step_rmse']:.3f} |")
    lines.extend([
        "",
        ("Frequency-dependent shear moves both resonance peaks toward the measured frequencies and gains. "
         "The remaining mismatch can also reflect viscoelastic silicone, the 13 mm inlet needle, the flexible "
         "sensor adapter and the cavity. Installed KIT line dimensions and dynamic measurements remain necessary "
         "for validation on the KIT rig."), "",
        ("[Water-filled transducer experiment](https://link.springer.com/article/10.1007/s00348-024-03854-5) "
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
