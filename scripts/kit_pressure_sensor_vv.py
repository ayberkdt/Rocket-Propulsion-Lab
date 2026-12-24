"""Check the replay pressure response against published transducer measurements."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from rocket_propulsion.examples.kit_water.pressure_sensor import (
    KITPressureSensorResponse,
    _FilteredPressure,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/reference_data/thermal_experiment/jentzsch_pressure.json"
OUTPUT = ROOT / "verification/kit_pressure_sensor"


def verify() -> dict:
    import numpy as np
    from scipy.linalg import expm
    from scipy.optimize import least_squares

    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    frequencies = np.array(fixture["frequency_hz"])
    times = np.array(fixture["time_s"])
    reference = np.array(fixture["reference_normalized_pressure"])
    configurations = []

    def rmse(error) -> float:
        return float(np.sqrt(np.mean(error**2)))

    def transfer(parameters):
        natural, damping = np.exp(parameters)
        ratio = frequencies / natural
        return 1.0 / (1.0 - ratio**2 + 2j * damping * ratio)

    def amplitude_residual(parameters, fit_band, measured):
        return np.log(np.abs(transfer(parameters)[fit_band])) - np.log(measured[fit_band])

    def step_prediction(natural: float, damping: float, transport_delay: float):
        probe = _FilteredPressure(
            KITPressureSensorResponse(natural, damping, transport_delay_s=transport_delay),
            float(reference[0]), np, expm,
        )
        values = [probe.value]
        for index in range(1, len(times)):
            probe.advance(float(reference[index - 1]), float(reference[index]), float(times[index] - times[index - 1]))
            values.append(probe.value)
        return np.array(values)

    for row in fixture["configurations"]:
        amplitude = np.array(row["amplitude_ratio"])
        measured_phase = np.array(row["phase_deg"])
        measured_step = np.array(row["indicated_normalized_pressure"])
        resonance = float(frequencies[np.argmax(amplitude)])
        amplitude_fit = frequencies <= 1.45 * resonance
        delay_fit = frequencies <= resonance

        fit = least_squares(amplitude_residual, np.log([resonance, 0.2]), args=(amplitude_fit, amplitude))
        if not fit.success:
            raise RuntimeError(f"Amplitude fit failed for the {row['tube_length_mm']} mm tube.")
        natural, damping = np.exp(fit.x)
        response = transfer(fit.x)
        phase = np.angle(response, deg=True)
        phase_per_second = 360.0 * frequencies[delay_fit]
        delay = max(0.0, float(phase_per_second @ (phase - measured_phase)[delay_fit] / (phase_per_second @ phase_per_second)))
        delayed_phase = phase - 360.0 * frequencies * delay

        instant = step_prediction(float(natural), float(damping), 0.0)
        delayed = step_prediction(float(natural), float(damping), delay)
        configurations.append({
            "tube_length_mm": row["tube_length_mm"],
            "calibration": {"natural_frequency_hz": float(natural), "damping_ratio": float(damping), "transport_delay_s": delay},
            "measured_resonance_hz": resonance,
            "amplitude_fit_upper_hz": float(frequencies[amplitude_fit][-1]),
            "amplitude_fit_rmse": rmse(np.abs(response)[amplitude_fit] - amplitude[amplitude_fit]),
            "phase_holdout_rmse_deg": {"second_order": rmse((phase - measured_phase)[~delay_fit]),
                                       "with_delay": rmse((delayed_phase - measured_phase)[~delay_fit])},
            "step_rmse": {"reference_only": rmse(reference - measured_step), "second_order": rmse(instant - measured_step),
                          "with_delay": rmse(delayed - measured_step)},
            "frequency": {"measured_amplitude": amplitude.tolist(), "fitted_amplitude": np.abs(response).tolist(),
                          "measured_phase_deg": measured_phase.tolist(), "phase_deg": phase.tolist(),
                          "delayed_phase_deg": delayed_phase.tolist()},
            "step": {"measured": measured_step.tolist(), "second_order": instant.tolist(), "with_delay": delayed.tolist()},
        })
    return {
        "source": fixture["source"], "frequency_hz": fixture["frequency_hz"], "time_s": fixture["time_s"],
        "reference_step": fixture["reference_normalized_pressure"], "configurations": configurations,
    }


def _markdown(report: dict) -> str:
    lines = [
        "# Water-filled pressure transducer response", "",
        ("The 150 and 300 mm silicone lines have 1 mm inner diameter and 1 mm wall thickness. The reference "
         "sensor was flush-mounted in the calibration vessel. The numerical input is digitized from the "
         "vector paths in published Figs. 7 and 8. The source publishes normalized pressure and frequency "
         "curves. The extraction reproduces those plotted curves at fixed sampling points."),
        "",
        ("Natural frequency and damping come from a unity-DC-gain fit to the log amplitude through 1.45 times "
         "the observed resonance. The optional delay comes from phase up to the observed resonance. Phase "
         "above that frequency through 120 Hz and the plotted time history are excluded from the fitting. "
         "The two figures describe the same experimental configurations."),
        "",
        "| Tube | Fitted natural frequency | Damping | Fitted delay | Phase holdout RMSE, without → with delay | Step RMSE, without → with delay |",
        "| ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in report["configurations"]:
        config = row["calibration"]
        phase, step = row["phase_holdout_rmse_deg"], row["step_rmse"]
        lines.append(f"| {row['tube_length_mm']} mm | {config['natural_frequency_hz']:.2f} Hz | {config['damping_ratio']:.3f} | "
                     f"{1000 * config['transport_delay_s']:.2f} ms | {phase['second_order']:.1f} → {phase['with_delay']:.1f}° | "
                     f"{step['second_order']:.4f} → {step['with_delay']:.4f} |")
    lines += [
        "",
        ("The step RMSE is in normalized pressure units. The frequency-domain fit is an effective approximation "
         "near the first resonance. The measurements include higher-frequency features that a single "
         "second-order response and constant delay cannot represent. The fitted values apply to the two "
         "published silicone lines. KIT requires its own installed sensor calibration."),
        "",
        ("[Digitized numeric evidence](evidence.json) · "
         "[Source experiment, Figs. 7 and 8](https://doi.org/10.1007/s00348-024-03854-5)"),
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot", action="store_true", help="Render the time and phase comparisons with Matplotlib.")
    args = parser.parse_args()
    report = verify()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (OUTPUT / "summary.md").write_text(_markdown(report), encoding="utf-8")
    if args.plot:
        _plot(report, OUTPUT / "response.png")
    print(f"Checked {len(report['configurations'])} published pressure transducer configurations.")


def _plot(report: dict, output: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(11, 6.9), layout="constrained")
    frequency = report["frequency_hz"]
    time_ms = [1000 * value for value in report["time_s"]]
    for column, row in enumerate(report["configurations"]):
        time, phase = axes[:, column]
        time.set_title(f"{row['tube_length_mm']} mm water-filled silicone line", fontweight="semibold")
        time.plot(time_ms, report["reference_step"], color="#82919b", linewidth=1.0, linestyle=":", label="Flush reference")
        time.plot(time_ms, row["step"]["measured"], color="#222831", linewidth=1.2, label="Published measurement")
        time.plot(time_ms, row["step"]["second_order"], color="#bd6a20", linestyle="--", linewidth=1.2, label="Second order")
        time.plot(time_ms, row["step"]["with_delay"], color="#166e88", linewidth=1.4, label="Second order + delay")
        time.set(xlabel="Time (ms)", ylabel="Normalized pressure", xlim=(0, time_ms[-1]), ylim=(-0.08, 1.68))
        curve = row["frequency"]
        phase.semilogx(frequency, curve["measured_phase_deg"], color="#222831", linewidth=1.2)
        phase.semilogx(frequency, curve["phase_deg"], color="#bd6a20", linestyle="--", linewidth=1.2)
        phase.semilogx(frequency, curve["delayed_phase_deg"], color="#166e88", linewidth=1.4)
        phase.axvspan(row["measured_resonance_hz"], frequency[-1], color="#d4dfe5", alpha=0.4)
        phase.set(xlabel="Frequency (Hz)", ylabel="Phase (°)", xlim=(frequency[0], frequency[-1]), ylim=(-350, 10))
        for axis in (time, phase):
            axis.grid(color="#d8dde1", linewidth=0.55, alpha=0.7)
            axis.spines[["top", "right"]].set_visible(False)
    axes[0, 1].legend(loc="lower right", fontsize=9, frameon=False)
    fig.suptitle("Water pressure sensor response\nShaded region was excluded from the delay fit", fontsize=13)
    fig.savefig(output, dpi=180, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
