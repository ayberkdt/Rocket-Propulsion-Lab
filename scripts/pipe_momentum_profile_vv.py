"""Compare smooth-pipe momentum closures and their effect on uniform heating."""

from __future__ import annotations

import json
from math import log, sqrt
from statistics import mean

from rocket_propulsion.examples.kit_water.tube_angular_film import (
    _cess_pipe_eddy_viscosity_ratio,
    _pipe_eddy_viscosity_ratio,
    fully_developed_tube_angular_film,
    fully_developed_tube_momentum_profile,
)
from scripts.kit_water_angular_film_vv import CHF_FIXTURE, _linear_interval, _wall_layer_law
from scripts.kit_water_pressure_vv import FIXTURES, ROOT

MOMENTUM_FIXTURE = FIXTURES / "pirozzoli_wei_pipe_momentum.json"
OUTPUT = ROOT / "verification/kit_water_angular_film/pipe_momentum_evidence.json"
MODELS = ("mixing_length", "cess")


def _momentum_results(reference: dict) -> dict:
    tau, reynolds = reference["friction_reynolds"], reference["bulk_reynolds"]
    observed_bulk_velocity = reynolds / (2.0 * tau)
    observed_darcy = 8.0 / observed_bulk_velocity**2
    samples = reference["rows"]
    results = {}
    for model in MODELS:
        fine = fully_developed_tube_momentum_profile(tau, momentum_model=model, radial_cells=512)
        coarse = fully_developed_tube_momentum_profile(tau, momentum_model=model, radial_cells=256)
        speeds = ((0.0, fine.axial_velocity_plus[0]),
                  *zip(fine.radius_fractions, fine.axial_velocity_plus, strict=True), (1.0, 0.0))
        rows = []
        for face_y, cell_y, reference_velocity, reynolds_shear, viscous_shear in samples:
            x = 1.0 - face_y / tau
            viscosity = (_cess_pipe_eddy_viscosity_ratio(x, face_y, tau) if model == "cess"
                         else _pipe_eddy_viscosity_ratio(x, face_y))
            left, right, fraction = _linear_interval(speeds, 1.0 - cell_y / tau)
            modeled_velocity = left[1] + (right[1] - left[1]) * fraction
            rows.append({
                "face_y_plus": face_y,
                "cell_y_plus": cell_y,
                "reference_axial_velocity_plus": reference_velocity,
                "modeled_axial_velocity_plus": modeled_velocity,
                "reference_eddy_viscosity_over_molecular": reynolds_shear / viscous_shear,
                "modeled_eddy_viscosity_over_molecular": viscosity,
                "total_viscosity_log_absolute_error": abs(log((1.0 + viscosity) / (1.0 + reynolds_shear / viscous_shear))),
            })
        results[model] = {
            "bulk_velocity_plus": fine.bulk_velocity_plus,
            "bulk_reynolds_relative_error": fine.bulk_reynolds / reynolds - 1.0,
            "darcy_friction_factor": fine.darcy_friction_factor,
            "darcy_relative_error_at_fixed_wall_shear": fine.darcy_friction_factor / observed_darcy - 1.0,
            "velocity_rmse_plus": sqrt(mean((row["modeled_axial_velocity_plus"] - row["reference_axial_velocity_plus"])**2
                                            for row in rows)),
            "buffer_total_viscosity_log_mae": mean(row["total_viscosity_log_absolute_error"]
                                                  for row in rows if 5.0 <= row["face_y_plus"] <= 30.0),
            "outer_total_viscosity_log_mae": mean(row["total_viscosity_log_absolute_error"]
                                                 for row in rows if 0.2 * tau <= row["face_y_plus"] <= 0.85 * tau),
            "bulk_velocity_radial_refinement_change": abs(fine.bulk_velocity_plus - coarse.bulk_velocity_plus),
            "samples": rows,
        }
    return {
        "reference_bulk_reynolds": reynolds, "friction_reynolds": tau, "reference_darcy_friction_factor": observed_darcy,
        "maximum_reference_total_shear_residual": max(abs(1.0 - row[0] / tau - row[3] - row[4]) for row in samples),
        "models": results,
    }


def _thermal_results(reference: dict) -> dict:
    results = {}
    tau, prandtl = reference["friction_reynolds"], reference["prandtl"]
    for momentum_model in MODELS:
        for thermal_model, law in (("kays", None), ("wall_layer", _wall_layer_law(tau))):
            film = fully_developed_tube_angular_film(
                1.0, 1.0, prandtl, tau, 1, radial_cells=512, eddy_diffusivity_law=law, momentum_model=momentum_model,
            )
            nusselt = 2.0 * film.mean_w_m2_k
            results[f"{momentum_model}_{thermal_model}"] = {
                "nusselt": nusselt, "nusselt_relative_error": nusselt / reference["nusselt"] - 1.0,
            }
    return {
        "bulk_reynolds": reference["bulk_reynolds"], "friction_reynolds": tau, "prandtl": prandtl,
        "reference_nusselt": reference["nusselt"], "models": results,
    }


def verify() -> dict:
    momentum = json.loads(MOMENTUM_FIXTURE.read_text(encoding="utf-8"))
    heat = json.loads(CHF_FIXTURE.read_text(encoding="utf-8"))
    momentum_results = [_momentum_results(case) for case in momentum["cases"]]
    heat_results = [_thermal_results(case) for case in heat["cases"]]
    return {
        "reference": momentum["source"],
        "cess_equation_reference": "https://arxiv.org/abs/2604.09454",
        "pipe_karman_constant_reference": "https://doi.org/10.1017/jfm.2021.727",
        "momentum": momentum_results, "thermal": heat_results,
        "mean_absolute_nusselt_relative_error": {
            name: mean(abs(case["models"][name]["nusselt_relative_error"]) for case in heat_results)
            for name in heat_results[0]["models"]
        },
    }


if __name__ == "__main__":
    report = verify()
    OUTPUT.write_text(json.dumps(report, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["mean_absolute_nusselt_relative_error"], indent=2))
