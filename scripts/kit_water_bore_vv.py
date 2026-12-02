"""Evaluate an isothermal bore fit against separate KIT water experiments."""

from __future__ import annotations

import json
from math import pi
from statistics import mean

from scipy.optimize import brentq

from rocket_propulsion.heat_transfer.kit_water_rig import (
    KITNickelDimensions,
    KITWaterRigResult,
    kit_water_geometry,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar
from scripts.kit_water_pressure_transfer_vv import HIGH_REYNOLDS, _read
from scripts.kit_water_pressure_vv import (
    FIXTURES,
    INLET_PRESSURE_PA,
    ROOT,
    _condition_on_outlet,
    _rig,
)

OUTPUT = ROOT / "verification/kit_water_bore"
LAWS = ("filonenko", "colebrook_smooth")


def _isothermal_references(fixture: dict) -> list[dict]:
    temperature = fixture["source"]["bulk_temperature_k"]
    properties = wall_fluid_isobar("water", INLET_PRESSURE_PA).at_temperature(temperature)
    geometry = kit_water_geometry()
    diameter = geometry.inner_diameter_m
    references = []
    for row in fixture["observations"]:
        reynolds = row["reynolds"]
        flow = reynolds * pi * diameter * properties.viscosity_pa_s / 4.0
        mass_flux = 4.0 * flow / (pi * diameter**2)
        darcy_scale = geometry.effective_heated_length_m / diameter * mass_flux**2 / (2 * properties.density_kg_m3)
        references.append({
            "reynolds": reynolds, "inlet_temperature_k": temperature, "mass_flow_kg_s": flow,
            "reference_pa": row["experimental_darcy_factor"] * darcy_scale,
            "band_pa": row["plotted_half_interval"] * darcy_scale,
        })
    return references


def _iso_pressure(row: dict, model: str, dimensions: KITNickelDimensions | None, cells: int) -> float:
    rig = _rig(row["inlet_temperature_k"], row["mass_flow_kg_s"], "all", 0.0, cells, model,
               nickel_dimensions=dimensions)
    return rig.pressure_reduction.nickel_only_reduced_differential_pa


def _fit_bore(rows: list[dict], model: str, cells: int) -> KITNickelDimensions:
    def mean_relative_residual(bore_m: float) -> float:
        dimensions = KITNickelDimensions(bore_m)
        return mean(_iso_pressure(row, model, dimensions, cells) / row["reference_pa"] - 1.0 for row in rows)

    nominal = kit_water_geometry().inner_diameter_m
    bore = brentq(mean_relative_residual, nominal - 0.0005, nominal + 0.0005, xtol=1e-10)
    return KITNickelDimensions(bore)


def _score(rows: list[dict], prediction: str) -> dict:
    residual = [row[prediction] - row["reference_pa"] for row in rows]
    return {
        "count": len(rows), "bias_pa": mean(residual), "mae_pa": mean(map(abs, residual)),
        "within_band": sum(abs(value) <= row["band_pa"] for value, row in zip(residual, rows, strict=True)),
    }


def _heated_predictions(
    row: dict, model: str, dimensions: KITNickelDimensions, cells: int,
) -> dict:
    inlet, flow, outlet = (row[key] for key in ("inlet_temperature_k", "mass_flow_kg_s", "outlet_temperature_k"))
    nominal = _condition_on_outlet(inlet, flow, outlet, "all", cells, model=model)
    fitted = _condition_on_outlet(inlet, flow, outlet, "all", cells, nickel_dimensions=dimensions, model=model)

    def pm9_mean(rig: KITWaterRigResult) -> float:
        return mean(point.temperature_k for point in rig.planes[8].inner_surface)

    return {
        "source_row": row["row"], "reynolds": row["reference_reynolds"],
        "reference_pa": row["pressure_drop_pa"], "band_pa": row["pressure_drop_expanded_uncertainty_pa"],
        "nominal_pa": nominal.pressure_reduction.nickel_only_reduced_differential_pa,
        "fitted_pa": fitted.pressure_reduction.nickel_only_reduced_differential_pa,
        "outlet_target_k": outlet,
        "fitted_outlet_k": fitted.downstream_unheated.outlet.temperature_k,
        "net_water_heat_change_w": fitted.heat_to_water_w - nominal.heat_to_water_w,
        "pm9_inner_mean_change_k": pm9_mean(fitted) - pm9_mean(nominal),
    }


def verify(cells: int = 24) -> dict:
    fixture = _read(FIXTURES / "kit_isothermal_friction.json")
    isothermal = _isothermal_references(fixture)
    heated = [
        row for row in _read(FIXTURES / "kit_water.json")["runs"] if row["reference_reynolds"] >= HIGH_REYNOLDS
    ]
    training = [row for row in isothermal if row["reynolds"] >= HIGH_REYNOLDS]
    variants = {}
    for law in LAWS:
        dimensions = _fit_bore(training, law, cells)
        iso_rows = [
            {**row, "nominal_pa": _iso_pressure(row, law, None, cells),
             "fitted_pa": _iso_pressure(row, law, dimensions, cells)}
            for row in isothermal
        ]
        warm_rows = [_heated_predictions(row, law, dimensions, cells) for row in heated]
        groups = {
            "calibration": [row for row in iso_rows if row["reynolds"] >= HIGH_REYNOLDS],
            "isothermal_holdout": [row for row in iso_rows if row["reynolds"] < HIGH_REYNOLDS],
            "heated_holdout": warm_rows,
        }
        variants[law] = {
            "fitted_bore_mm": 1000.0 * dimensions.inner_diameter_m,
            "scores": {group: {key: _score(rows, key) for key in ("nominal_pa", "fitted_pa")}
                       for group, rows in groups.items()},
            "isothermal_runs": iso_rows, "heated_runs": warm_rows,
        }
    return {"cells": cells, "reynolds_split": HIGH_REYNOLDS, "figure_source": fixture["source"], "variants": variants}


def _mesh_sensitivity(reference: dict, refinements: tuple[dict, ...]) -> list[dict]:
    results = []
    for refined in refinements:
        for law, variant in reference["variants"].items():
            finer = refined["variants"][law]
            predictions = zip(variant["heated_runs"], finer["heated_runs"], strict=True)
            results.append({
                "nominal_axial_cells": refined["cells"], "friction_law": law,
                "absolute_bore_change_um": 1000.0 * abs(variant["fitted_bore_mm"] - finer["fitted_bore_mm"]),
                "maximum_heated_fit_pressure_change_pa": max(
                    abs(coarse["fitted_pa"] - fine["fitted_pa"]) for coarse, fine in predictions
                ),
            })
    return results


def _markdown(report: dict) -> str:
    lines = [
        "# KIT water bore sensitivity", "",
        ("The Appendix E.2 drawing gives a nominal 17.1 mm inner diameter and a 19.6 mm outer diameter "
         "for the instrumented wall. Figure 3.1 locates both tap chambers. The installed tap-adapter "
         "lengths and bore dimensions, raw tap signal, and a nickel bore survey were unavailable. "
         "Both models use the same nominal 17.1 mm bore in the archival nickel pressure subtraction."), "",
        ("The four isothermal points above Reynolds number 30,000 set one effective bore per friction "
         "law by zeroing the mean relative nickel-only reduced pressure residual. Plot-derived "
         "pressure uses the reported Darcy factor and Reynolds number with nominal geometry. The "
         "outer diameter stays at 19.6 mm. The 13 lower-Reynolds isothermal points and 17 high-flow "
         "heated workbook runs are held out. The heated model uses each measured flow and inlet and "
         "outlet temperature, with heat input inferred independently of pressure."), "",
        "| Pressure law | Effective bore | Group | Nominal MAE | Fitted MAE | Within band, nominal → fitted |",
        "| --- | ---: | --- | ---: | ---: | ---: |",
    ]
    labels = {"calibration": "High-flow isothermal fit", "isothermal_holdout": "Other isothermal",
              "heated_holdout": "Heated high-flow"}
    for law, variant in report["variants"].items():
        for group, scores in variant["scores"].items():
            nominal, fitted = scores["nominal_pa"], scores["fitted_pa"]
            lines.append(
                f"| {law.replace('_', ' ')} | {variant['fitted_bore_mm']:.3f} mm | {labels[group]} | "
                f"{nominal['mae_pa']:.1f} Pa | {fitted['mae_pa']:.1f} Pa | "
                f"{nominal['within_band']}/{nominal['count']} → {fitted['within_band']}/{fitted['count']} |",
            )
    lines.extend(["", "The isothermal bands use digitized plot intervals. Heated bands use the reported expanded uncertainty.", ""])
    for law, variant in report["variants"].items():
        rows = variant["heated_runs"]
        bias = variant["scores"]["heated_holdout"]["fitted_pa"]["bias_pa"]
        max_thermal_shift = max(abs(row["pm9_inner_mean_change_k"]) for row in rows)
        lines.append(
            f"The fitted {law.replace('_', ' ')} heated bias is {bias:+.1f} Pa. "
            f"The largest associated shift in PM9 mean inner-wall temperature is {max_thermal_shift:.3f} K.",
        )
    if mesh := report.get("mesh_sensitivity"):
        sizes = ", ".join(str(size) for size in sorted({row["nominal_axial_cells"] for row in mesh}))
        max_pressure_change = max(row["maximum_heated_fit_pressure_change_pa"] for row in mesh)
        max_bore_change = max(row["absolute_bore_change_um"] for row in mesh)
        lines.extend([
            "",
            (f"Refinement from {report['cells']} to {sizes} nominal axial cells changes individual fitted "
             f"heated pressures by at most {max_pressure_change:.3f} Pa across both laws. "
             f"The largest absolute fitted-bore change is {max_bore_change:.6f} µm."),
        ])
    lines.extend([
        "",
        ("The fitted bore represents an equivalent pressure correction. Its transfer depends on the friction law "
         "and confounds geometry, flow calibration, and tap reduction. Use surveyed dimensions for apparatus "
         "predictions. Resolving those effects requires the installed bore and tap survey plus raw tap "
         "pressure and synchronized flow measurements."), "",
        ("[KIT thesis, Fig. 3.1, §3.4 and E.2](https://publikationen.bibliothek.kit.edu/1000171445/153051136) "
         "· [Heated workbook](https://doi.org/10.35097/1421) · [Run-level results](evidence.json)"),
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    evidence = verify()
    evidence["mesh_sensitivity"] = _mesh_sensitivity(evidence, (verify(48), verify(96)))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    (OUTPUT / "summary.md").write_text(_markdown(evidence), encoding="utf-8")
