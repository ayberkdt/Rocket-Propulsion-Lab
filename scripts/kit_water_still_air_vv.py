"""Check the KIT still-air boundary against independent cylinder measurements."""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from math import pi
from statistics import mean

from rocket_propulsion.core.constants import (
    STEFAN_BOLTZMANN_W_M2_K4,
    USSA1976_SEA_LEVEL_PRESSURE_PA,
)
from rocket_propulsion.heat_transfer.kit_heater import (
    KITElectricalHeater,
    KITHeaterExterior,
    _StillAirCylinder,
)
from rocket_propulsion.heat_transfer.kit_water_rig import kit_heater_fluxes
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientStage,
    solve_kit_water_transient,
)
from scripts.kit_water_pressure_vv import FIXTURES, ROOT

OUTPUT = ROOT / "verification/kit_water_heater_exterior/still-air.json"
CORRELATION_SOURCE = "https://doi.org/10.1016/0017-9310(75)90222-7"
EXPERIMENT_SOURCE = "https://www.tj.kyushu-u.ac.jp/evergreen/contents/EG2023-10_2_content/pdf/p888-896.pdf#page=9"
ROOM_K = 293.15
FIXED_H = 5.0

# Mahdi et al., Appendix A, Tables A1 and A2. Rows give surface and air
# temperatures in °C, current, voltage, reported convective h, and convective watts.
CYLINDERS = (
    (0.0111, 1.002, 0.35, (
        (41.0, 22.2, 0.5, 20.13, 8.468, 8.58),
        (75.0, 23.4, 1.0, 36.95, 10.9, 32.1),
        (117.0, 22.5, 1.2, 44.5, 12.68, 42.59),
    )),
    (0.00786, 0.99, 0.35, (
        (55.0, 22.5, 0.5, 23.0, 10.58, 9.572),
        (77.0, 22.8, 0.7, 31.03, 12.03, 18.13),
        (133.0, 22.2, 1.0, 51.85, 14.38, 42.3),
    )),
    (0.00656, 1.005, 0.40, (
        (48.0, 22.0, 0.4, 20.87, 10.47, 6.91),
        (80.0, 22.5, 0.7, 33.93, 12.77, 20.02),
        (95.0, 22.0, 0.8, 40.62, 13.56, 27.41),
    )),
)


def _independent_cylinders() -> dict:
    rows = []
    for diameter, length, emissivity, settings in CYLINDERS:
        area = pi * diameter * length
        for surface_c, ambient_c, current, volts, published_h, published_q in settings:
            surface, ambient = surface_c + 273.15, ambient_c + 273.15
            delta = surface - ambient
            radiative_loss = area * emissivity * STEFAN_BOLTZMANN_W_M2_K4 * (surface**4 - ambient**4)
            electrical_h = (current * volts - radiative_loss) / (area * delta)
            prediction = _StillAirCylinder(diameter, ambient, USSA1976_SEA_LEVEL_PRESSURE_PA).coefficient(surface)
            rows.append({
                "diameter_m": diameter, "length_m": length, "emissivity": emissivity,
                "surface_k": surface, "ambient_k": ambient, "current_a": current, "voltage_v": volts,
                "published_convective_w": published_q, "published_coefficient_w_m2_k": published_h,
                "coefficient_from_electrical_balance_w_m2_k": electrical_h, "predicted_coefficient_w_m2_k": prediction,
                "published_heat_discrepancy_fraction": (published_h * area * delta - published_q) / published_q,
            })
    scores = {}
    for target in ("published_coefficient_w_m2_k", "coefficient_from_electrical_balance_w_m2_k"):
        scores[target] = {
            "fixed_mae_w_m2_k": mean(abs(FIXED_H - row[target]) for row in rows),
            "still_air_mae_w_m2_k": mean(abs(row["predicted_coefficient_w_m2_k"] - row[target]) for row in rows),
        }
    return {"source": EXPERIMENT_SOURCE, "assumed_air_pressure_pa": USSA1976_SEA_LEVEL_PRESSURE_PA,
            "runs": rows, "comparison": scores}


def _kit_case(task: tuple[dict, bool]) -> dict:
    row, still_air = task
    exterior = (KITHeaterExterior(emissivity=0.8, convection_model="still_air_horizontal_cylinder") if still_air
                else KITHeaterExterior(FIXED_H, 0.8))
    fluxes = kit_heater_fluxes(row["layout"], row["nominal_flux_w_m2"])
    stage = KITTransientStage(0.0, row["inlet_temperature_k"], row["mass_flow_kg_s"], fluxes)
    run = solve_kit_water_transient(
        [stage], duration_s=2400.0, time_step_s=6.0, sample_interval_s=60.0,
        axial_cells=24, radial_cells=4, harmonics=10, ambient_temperature_k=ROOM_K,
        electrical_heater=KITElectricalHeater(3.2258e-5, exterior=exterior, radial_model="quasi_steady",
                                             axial_cells_per_piece=2),
    )
    frame = run.frames[-1]
    heater = frame.electrical_heaters
    assert heater is not None and heater.exterior_surface_temperatures_k is not None
    film = heater.exterior_convection_coefficients_w_m2_k
    loss = heater.exterior_heat_loss_by_axial_cell_w
    assert film is not None and loss is not None
    skin = heater.exterior_surface_temperatures_k
    return {
        "sheet": row["sheet"], "row": row["row"], "heating": row["layout"], "convection": exterior.convection_model,
        "nominal_power_w": frame.heater_power_w, "film_range_w_m2_k": [min(film), max(film)],
        "skin_range_k": [min(map(min, skin)), max(map(max, skin))], "exterior_net_loss_w": sum(map(sum, loss)),
        "water_outlet_error_k": frame.outlet_temperature_k - row["outlet_temperature_k"],
        "pm9_error_k": mean(frame.planes[8].inner_temperature_k) - row["inner_wall_mean_k"],
        "water_outlet_drift_60_s_k": frame.outlet_temperature_k - run.frames[-2].outlet_temperature_k,
        "largest_absolute_energy_residual_j": run.largest_absolute_energy_residual_j,
    }


def verify() -> dict:
    uniform = json.loads((FIXTURES / "kit_water.json").read_text(encoding="utf-8"))
    sector = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))
    rows = (
        next(row for row in uniform["runs"] if row["row"] == 9) | {"layout": "all", "sheet": uniform["source"]["sheet"]},
        next(row for row in sector["runs"] if row["layout"] == "top" and row["row"] == 60),
    )
    tasks = [(row, still_air) for row in rows for still_air in (False, True)]
    with ProcessPoolExecutor(max_workers=2) as workers:
        cases = list(workers.map(_kit_case, tasks))
    return {"correlation": CORRELATION_SOURCE, "kit_room_temperature_k": ROOM_K, "kit_exterior_emissivity": 0.8,
            "fixed_coefficient_w_m2_k": FIXED_H, "independent_air_experiment": _independent_cylinders(),
            "kit_cases": cases}


if __name__ == "__main__":
    report = verify()
    OUTPUT.write_text(json.dumps(report, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    for case in report["kit_cases"]:
        print(case)
