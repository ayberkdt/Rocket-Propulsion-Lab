"""Check which KIT water measurements can separate three thermal inputs."""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from math import cos, exp, radians, sqrt
from statistics import mean

import numpy as np

from rocket_propulsion.heat_transfer.kit_heater import KITElectricalHeater, KITHeaterExterior
from rocket_propulsion.heat_transfer.kit_water_rig import (
    KIT_SOURCE,
    kit_heater_fluxes,
    kit_water_geometry,
)
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientStage,
    solve_kit_water_transient,
)
from scripts.kit_water_pressure_vv import FIXTURES, INLET_PRESSURE_PA, ROOT

OUTPUT = ROOT / "verification/kit_water_measurement_sensitivity"
CASE_IDS = (("top", 60), ("bottom", 28))
PARAMETERS = ("electric_power", "pad_resistance", "exterior_exchange")
SIGNALS = ("outlet", "pm9_mean", "pm9_angular_mode", "heater_1b", "heater_1e", "heater_2b", "heater_2e")
LOG_STEPS = (0.08, 0.04)
DURATION_S = 2400.0
OUTPUT_INTERVAL_S = 30.0


def _evaluate(task: tuple[dict, int, float]) -> dict:
    row, parameter_index, perturbation = task
    factors = [1.0] * len(PARAMETERS)
    if parameter_index >= 0:
        factors[parameter_index] = exp(perturbation)
    power, pad, exterior = factors
    inlet, flow = row["inlet_temperature_k"], row["mass_flow_kg_s"]
    stage = KITTransientStage(0.0, inlet, flow, kit_heater_fluxes(row["layout"], power * row["nominal_flux_w_m2"]))
    result = solve_kit_water_transient(
        [stage], duration_s=DURATION_S, time_step_s=10.0, sample_interval_s=OUTPUT_INTERVAL_S,
        inlet_pressure_pa=INLET_PRESSURE_PA, axial_cells=24, radial_cells=3, harmonics=12,
        ambient_temperature_k=293.15,
        electrical_heater=KITElectricalHeater(
            pad * 3.2258e-5, axial_cells_per_piece=4, radial_model="two_layer",
            exterior=KITHeaterExterior(5.0 * exterior, 0.5 * exterior),
            thermocouple_datum_edges=("upstream", "downstream"),
        ),
    )
    earlier, final = result.frames[-2:]
    angles = kit_water_geometry().wall_planes[8].azimuths_deg
    crown_angle = 90.0 if row["layout"] == "top" else 270.0
    sector_index = 1 if row["layout"] == "top" else 4

    def readings(frame):
        pm9 = frame.planes[8].inner_temperature_k
        angular_mode = 2.0 * mean(value * cos(radians(angle - crown_angle)) for angle, value in zip(angles, pm9, strict=True))
        assert frame.electrical_heaters is not None
        thermocouples = frame.electrical_heaters.thermocouple_temperatures_k
        assert thermocouples is not None
        return [frame.outlet_temperature_k, mean(pm9), angular_mode, *(bore[sector_index] for bore in thermocouples)]

    before, after = readings(earlier), readings(final)
    return {
        "case": row["layout"], "parameter_index": parameter_index, "log_perturbation": perturbation,
        "values": after, "maximum_final_signal_drift_k": max(abs(a - b) for a, b in zip(after, before, strict=True)),
        "maximum_energy_residual_j": result.largest_absolute_energy_residual_j,
    }


def _spectrum(matrix: np.ndarray) -> dict:
    _, singular, directions = np.linalg.svd(matrix, full_matrices=False)
    direction = directions[-1]
    direction = direction * np.sign(direction[np.argmax(np.abs(direction))])
    return {"singular_values_k": singular.tolist(), "weakest_k_per_sensor_for_ten_percent_log_change":
            0.1 * float(singular[-1]) / sqrt(matrix.shape[0]), "weakest_direction": direction.tolist()}


def _analyze(trials: list[dict]) -> dict:
    lookup = {(item["case"], item["parameter_index"], item["log_perturbation"]): item["values"] for item in trials}
    jacobians = {}
    step_changes = {}
    for name, _ in CASE_IDS:
        matrices = []
        for step in LOG_STEPS:
            columns = []
            for index in range(len(PARAMETERS)):
                plus = np.asarray(lookup[name, index, step])
                minus = np.asarray(lookup[name, index, -step])
                columns.append((plus - minus) / (2.0 * step))
            matrices.append(np.column_stack(columns))
        coarse, fine = matrices
        jacobians[name] = fine
        step_changes[name] = np.max(np.abs(coarse - fine), axis=0).tolist()
    basic = np.concatenate([matrix[:3] for matrix in jacobians.values()], axis=0)
    with_heaters = np.concatenate(list(jacobians.values()), axis=0)
    return {
        "jacobians_k_per_log_parameter": {name: matrix.tolist() for name, matrix in jacobians.items()},
        "maximum_derivative_changes_from_halving_log_step": step_changes,
        "outlet_pm9": _spectrum(basic),
        "outlet_pm9_with_heaters": _spectrum(with_heaters),
        "outlet_pm9_with_known_power": _spectrum(basic[:, 1:]),
        "outlet_pm9_with_heaters_and_known_power": _spectrum(with_heaters[:, 1:]),
    }


def verify() -> dict:
    rows = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))["runs"]
    selected = [next(row for row in rows if row["layout"] == name and row["row"] == number) for name, number in CASE_IDS]
    tasks = [(row, -1, 0.0) for row in selected]
    tasks.extend((row, index, sign * step) for row in selected for index in range(len(PARAMETERS))
                 for step in LOG_STEPS for sign in (-1.0, 1.0))
    with ProcessPoolExecutor(max_workers=4) as pool:
        trials = list(pool.map(_evaluate, tasks))
    return {"parameters": PARAMETERS, "signals": SIGNALS, "cases": CASE_IDS, "trials": trials, "analysis": _analyze(trials)}


def _summary(evidence: dict) -> str:
    analysis = evidence["analysis"]
    sensor_sets = (
        ("Outlet and PM9", "outlet_pm9"),
        ("Outlet, PM9 and heater bores", "outlet_pm9_with_heaters"),
        ("Outlet and PM9 with metered power", "outlet_pm9_with_known_power"),
        ("Outlet, PM9 and heater bores with metered power", "outlet_pm9_with_heaters_and_known_power"),
    )
    lines = [
        "# KIT sensitivity to electrical power, pad resistance and exterior heat exchange", "",
        ("Nominal upper-half row 60 and lower-half row 28 supply the inlet and water flow. "
         "The reference uses the published nominal power, a uniform pad resistance of 3.2258×10⁻⁵ m²·K/W, "
         "and trial air-side conditions of 5 W/(m²·K) and emissivity 0.5. The exterior column scales both air-side "
         "coefficients together. The calculation uses no parameter estimation from the measured temperatures."), "",
        ("The first set uses the water outlet, the mean inner nickel temperature at PM9 and its first azimuthal "
         "mode projected toward the hot crown. The expanded set adds four virtual B–B and E–E temperatures in one heated "
         "sector of each run. Those channels use the existing source-layer observation. Treating electrical power "
         "as independently metered removes that input from the matrix."), "",
        "| Signals across both runs | Parameters | Singular values (K per log parameter) | Weakest mode, RMS per signal at Δlog 0.1 |",
        "| --- | ---: | --- | ---: |",
    ]
    for label, key in sensor_sets:
        item = analysis[key]
        singular = ", ".join(f"{value:.3g}" for value in item["singular_values_k"])
        lines.append(f"| {label} | {len(item['singular_values_k'])} | {singular} | "
                     f"{item['weakest_k_per_sensor_for_ten_percent_log_change']:.3g} K |")
    drift = max(item["maximum_final_signal_drift_k"] for item in evidence["trials"])
    residual = max(item["maximum_energy_residual_j"] for item in evidence["trials"])
    jacobians = np.asarray(tuple(analysis["jacobians_k_per_log_parameter"].values()))
    pad_in_basic = 0.1 * float(np.max(np.abs(jacobians[:, :3, 1])))
    pad_in_probes = 0.1 * float(np.max(np.abs(jacobians[:, 3:, 1])))
    lines.extend([
        "",
        (f"A 0.1 log change in pad resistance gives at most {pad_in_basic:.4f} K in an outlet or PM9 signal "
         f"and {pad_in_probes:.3f} K in a modeled heater probe. This is the local linear response at the trial conditions."), "",
        ("This comparison gives each signal equal weight and holds the physical model and the central input "
         "conditions fixed. Measurement covariance, installation properties and the true heater probe responses "
         "are needed to estimate real parameter uncertainty."), "",
        (f"The largest steady-window drift over {OUTPUT_INTERVAL_S:g} s is {drift:.4f} K. "
         f"The largest energy residual is {residual:.2e} J. The JSON includes both perturbation sizes, "
         "each input-to-signal derivative and the weakest parameter combinations."), "",
        (f"[KIT heater drawing]({KIT_SOURCE}#page=250) · [Water workbook](https://doi.org/10.35097/1421) "
         "· [Trial data and matrices](evidence.json)"),
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    evidence = verify()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(evidence, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    report = _summary(evidence)
    (OUTPUT / "summary.md").write_text(report, encoding="utf-8")
    print(report)
