"""Check the nickel-calibrated angular mixing closure on the earlier copper water rig."""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from statistics import mean

from rocket_propulsion.heat_transfer.annular_wall import LinearWallConductivity, SectorHeatedWall
from rocket_propulsion.heat_transfer.kit_water_rig import (
    KIT_CALIBRATED_ANGULAR_MIXING_RATIO,
    kit_heater_fluxes,
    kit_water_geometry,
)
from rocket_propulsion.heat_transfer.wall_tube import TubeBulkState, _film_station
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/reference_data/thermal_experiment/kit_copper_water.json"
OUTPUT = ROOT / "verification/kit_copper_water"
REFERENCE_PRESSURE_PA = 150000.0
COPPER_CONDUCTIVITY = LinearWallConductivity(254.746, 0.159, (283.15, 333.15))
RING_ANGLES = tuple(range(0, 360, 30))


def _theta(wall: SectorHeatedWall, radius: float, bulk: float, film: float, angles: tuple[int, ...]) -> list[float]:
    excess = wall.mean_state(radius, bulk, film).inner_temperature_k - bulk
    points = wall.temperatures_at(radius, bulk, film, angles, depth_from_inner_surface_m=0.0)
    return [(point.temperature_k - bulk) / excess for point in points]


def _virtual_reduction(
    wall: SectorHeatedWall, radius: float, bulk: float, film: float, depth: float, angles: tuple[int, ...],
) -> list[float]:
    mean_state = wall.mean_state(radius, bulk, film)
    junctions = wall.temperatures_at(radius, bulk, film, RING_ANGLES, depth_from_inner_surface_m=depth)
    # The publication's reconstruction assumes uniform flux within each powered shell.
    reduction_wall = replace(wall, conductivity_w_m_k=mean_state.conductivity_w_m_k,
                             conductivity_curve=None, sector_gap_degrees=0.0)
    result = reduction_wall.reduce_uniform_sensor_ring(radius, depth, [p.temperature_k for p in junctions], modes=4)
    excess = mean(result.inner_surfaces_k) - bulk
    return [(result.inner_surfaces_k[angle // 30] - bulk) / excess for angle in angles]


def _mae(reference: list[float], predictions: list[float]) -> float:
    return mean(abs(a - b) for a, b in zip(reference, predictions, strict=True))


def _profile(fixture: dict, row: dict, phi: tuple[int, ...], wall: SectorHeatedWall, radius: float,
             bulk: float, film: float, observed_film: float, junction_depth: float) -> dict:
    # The unheated plot restarts at zero on the edge where the heated
    # plot ends. The shared endpoint values identify the orientation.
    angles = (*phi, *(180 + angle for angle in phi))
    reference = [
        1.0 + (fixture[f"{half}_axis_theta_1_row"] - y) / fixture[f"{half}_axis_pixels_per_theta"]
        for half in ("heated", "unheated")
        for y in row[half]
    ]
    mixed = replace(wall, angular_fluid_mixing_ratio=KIT_CALIBRATED_ANGULAR_MIXING_RATIO)
    predictions = {
        "uniform_film": _theta(wall, radius, bulk, film, angles),
        "nickel_mixing": _theta(mixed, radius, bulk, film, angles),
        "nickel_mixing_continuous_contact": _theta(replace(mixed, sector_gap_degrees=0.0), radius, bulk, film, angles),
        "nickel_mixing_virtual_reduction": _virtual_reduction(mixed, radius, bulk, film, junction_depth, angles),
        "observed_mean_uniform_film": _theta(wall, radius, bulk, observed_film, angles),
        "observed_mean_nickel_mixing": _theta(mixed, radius, bulk, observed_film, angles),
    }
    flux = wall.sector_heat_flux_inner_reference_w_m2[0]
    tilted = replace(mixed, sector_heat_flux_inner_reference_w_m2=(2 * flux, flux, 0.0, 0.0, 0.0, 0.0))
    imbalance_response = [
        value - symmetric for value, symmetric in zip(
            _theta(tilted, radius, bulk, film, angles), predictions["nickel_mixing"], strict=True,
        )
    ]
    sides = len(phi)
    mirrored = reference[:sides][::-1] + reference[sides:][::-1]
    # For any reflection-symmetric prediction, the sum of absolute errors
    # at a pair is at least the measured difference between those points.
    symmetry_floor = _mae(reference, mirrored) / 2
    return {
        "figure_angles_deg": phi,
        "model_angles_deg": angles,
        "reference_theta": reference,
        "digitization_tolerance_theta": [
            fixture["marker_center_tolerance_px"] / fixture[f"{half}_axis_pixels_per_theta"]
            for half in ("heated", "unheated")
        ],
        "predictions_theta": predictions,
        "sector_imbalance_response_theta": imbalance_response,
        "mae_theta": {name: _mae(reference, values) for name, values in predictions.items()},
        "symmetry_mae_floor_theta": symmetry_floor,
    }


def _assess_sector_imbalance(profiles: list[dict]) -> None:
    for holdout in profiles:
        # Fit the heated-side mirror differences on the other complete runs.
        # The linear annular solve preserves mean flux for this redistribution.
        numerator = denominator = 0.0
        for train in profiles:
            if train is holdout:
                continue
            heated = train["reference_theta"][: len(train["figure_angles_deg"])]
            basis = train["sector_imbalance_response_theta"][: len(heated)]
            for i in range(len(heated) // 2):
                j = -1 - i
                response = basis[i] - basis[j]
                numerator += response * (heated[i] - heated[j])
                denominator += response**2
        fraction = max(-1.0, min(1.0, numerator / denominator))
        baseline = holdout["predictions_theta"]["nickel_mixing"]
        result = [value + fraction * change for value, change in zip(
            baseline, holdout["sector_imbalance_response_theta"], strict=True,
        )]
        reference = holdout["reference_theta"]
        sides = len(holdout["figure_angles_deg"])
        holdout["predictions_theta"]["unequal_heater_candidate"] = result
        holdout["sector_imbalance_holdout"] = {
            "outer_sector_fraction": fraction,
            "heated_mae_theta": {"equal": _mae(reference[:sides], baseline[:sides]),
                                 "unequal": _mae(reference[:sides], result[:sides])},
            "unheated_mae_theta": {"equal": _mae(reference[sides:], baseline[sides:]),
                                   "unequal": _mae(reference[sides:], result[sides:])},
        }


def verify() -> dict:
    from scipy.optimize import brentq

    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    profiles = fixture["profiles"]
    displayed_angles = tuple(profiles["figure_angles_deg"])
    profile_rows = {row["reynolds"]: row for row in profiles["rows"]}
    diameter = fixture["inner_diameter_m"]
    junction_depth = fixture["junction_depth_m"]
    axial_ratio = fixture["observation_distance_to_diameter"]
    # Match the local thermal entrance factor used by solve_wall_tube.
    entry_factor = 1.0 + (1.0 / axial_ratio) ** (2.0 / 3.0) / 3.0
    isobar = wall_fluid_isobar("water", REFERENCE_PRESSURE_PA)
    results = []
    for series in fixture["nusselt"]:
        layout = series["layout"]
        flux = series["nominal_active_flux_w_m2"]
        wall = SectorHeatedWall(
            fixture["wall_thickness_m"], COPPER_CONDUCTIVITY.at_temperature(293.15)[0],
            kit_heater_fluxes(layout, flux), conductivity_curve=COPPER_CONDUCTIVITY,
            sector_gap_degrees=kit_water_geometry().nominal_heater_gap_degrees,
        )
        for reynolds, re_uncertainty, prandtl, pr_uncertainty, nusselt, nu_uncertainty in series["rows"]:
            def prandtl_residual(temperature: float, reference: float = prandtl) -> float:
                return isobar.at_temperature(temperature).prandtl_number - reference

            temperature = brentq(prandtl_residual, 283.15, 333.15)
            props = isobar.at_temperature(temperature)
            mass_flux = reynolds * props.viscosity_pa_s / diameter
            bulk = TubeBulkState(temperature, REFERENCE_PRESSURE_PA, mass_flux / props.density_kg_m3, props)
            # Use the reported Re and Pr at the station. No inferred inlet history is required.
            full = _film_station(axial_ratio * diameter, bulk, isobar, wall, diameter, mass_flux)
            local = _film_station(axial_ratio * diameter, bulk, isobar, wall, diameter, mass_flux, entry_factor)
            row = {
                "layout": layout, "nominal_active_flux_w_m2": flux,
                "reynolds": reynolds, "reynolds_expanded_uncertainty": re_uncertainty,
                "prandtl": prandtl, "prandtl_expanded_uncertainty": pr_uncertainty,
                "property_temperature_k": temperature,
                "reference_nusselt": nusselt, "nusselt_expanded_uncertainty": nu_uncertainty,
                "nusselt_fully_developed": full.nusselt, "nusselt_with_entry": local.nusselt,
            }
            if layout == "top" and flux == profiles["nominal_active_flux_w_m2"]:
                row["profile"] = _profile(
                    profiles, profile_rows[reynolds], displayed_angles, wall, diameter / 2, temperature,
                    local.heat_transfer_coefficient_w_m2_k, nusselt * props.conductivity_w_m_k / diameter, junction_depth,
                )
            results.append(row)
    _assess_sector_imbalance([row["profile"] for row in results if "profile" in row])
    return {
        "source": fixture["source"], "property_pressure_pa": REFERENCE_PRESSURE_PA,
        "entry_factor": entry_factor, "angular_mixing_ratio": KIT_CALIBRATED_ANGULAR_MIXING_RATIO,
        "results": results,
    }


def _markdown(report: dict) -> str:
    lines = [
        "# KIT copper water-rig cross-check", "",
        ("The copper tube has a 16 mm bore, a 1.8 mm wall, and 0.75 mm junction depth. "
         "The publication reports water results at the third plane, 60 diameters after heating starts. "
         "Copper conductivity is evaluated with the measured relation in thesis Eq. (B.16)."),
        "",
        ("The local film model uses the measured Reynolds and Prandtl numbers. Water property temperature "
         "is inferred from Prandtl number at an assumed 150 kPa. The active fluxes follow Tables 2 and 3 "
         "(46 and 64 kW/m²). The paper's main text lists 66 kW/m² for the second setting."),
        "",
        "| Heating | Runs | Fully developed Nu MAPE | With entry Nu MAPE | Within reported Nu bands, with entry |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for layout in ("all", "top"):
        rows = [row for row in report["results"] if row["layout"] == layout]
        reference = [row["reference_nusselt"] for row in rows]
        full, entry = [
            100.0 * mean(abs(row[key] - nu) / nu for row, nu in zip(rows, reference, strict=True))
            for key in ("nusselt_fully_developed", "nusselt_with_entry")
        ]
        coverage = sum(abs(row["nusselt_with_entry"] - row["reference_nusselt"]) <= row["nusselt_expanded_uncertainty"]
                       for row in rows)
        lines.append(f"| {layout} | {len(rows)} | {full:.2f}% | {entry:.2f}% | {coverage}/{len(rows)} |")
    lines += [
        "",
        ("The upper-half profiles have ten digitized interior points per run. The two sector models use the "
         "same mean film and nominal heater geometry. The nickel coefficient is used unchanged. "
         "The measured-Nu comparison uses the reported mean heat-transfer result as an effective film."),
        "",
        "| Reported Re | Uniform film MAE | Nickel mixing MAE | Measured Nu, uniform → mixing MAE | Symmetric model lower bound |",
        "| ---: | ---: | ---: | ---: | ---: |",
    ]
    profiles = [row for row in report["results"] if "profile" in row]
    for row in profiles:
        profile = row["profile"]
        mae = profile["mae_theta"]
        lines.append(
            f"| {row['reynolds']:,} | {mae['uniform_film']:.3f} | {mae['nickel_mixing']:.3f} | "
            f"{mae['observed_mean_uniform_film']:.3f} → {mae['observed_mean_nickel_mixing']:.3f} | "
            f"{profile['symmetry_mae_floor_theta']:.3f} |"
        )
    averaged = {
        variant: mean(row["profile"]["mae_theta"][variant] for row in profiles)
        for variant in ("uniform_film", "nickel_mixing", "nickel_mixing_continuous_contact", "nickel_mixing_virtual_reduction")
    }
    symmetry_floor = mean(row["profile"]["symmetry_mae_floor_theta"] for row in profiles)
    lines += [
        "",
        (f"The mean profile error decreases from {averaged['uniform_film']:.3f} to {averaged['nickel_mixing']:.3f}. "
         f"With continuous heater contact it is {averaged['nickel_mixing_continuous_contact']:.3f}. "
         f"The virtual junction reduction gives {averaged['nickel_mixing_virtual_reduction']:.3f}. "
         f"The mean reflection bound is {symmetry_floor:.3f}."),
        "",
        ("Profile MAE is in normalized wall temperature units. Reading the marker centers contributes an "
         "estimated 0.006–0.007 in those units. The published temperature profiles were reconstructed from "
         "embedded junctions. The evidence also compares continuous heater contact and virtual fourth-order "
         "reduction of simulated junction temperatures."),
        "",
        "## Unequal heater sensitivity",
        "",
        ("The candidate transfers a common fraction of power from one outer active sector to the other, "
         "keeping total power and the nickel mixing coefficient fixed. Each fold estimates that fraction "
         "from the heated-side mirror differences in the other three runs. The held-out run and every "
         "unheated observation are excluded from fitting."),
        "",
        "| Held-out Re | Outer-sector change | Heated MAE, equal → unequal | Unheated MAE, equal → unequal |",
        "| ---: | ---: | ---: | ---: |",
    ]
    for row in profiles:
        trial = row["profile"]["sector_imbalance_holdout"]
        heated, unheated = trial["heated_mae_theta"], trial["unheated_mae_theta"]
        lines.append(
            f"| {row['reynolds']:,} | ±{100 * trial['outer_sector_fraction']:.1f}% | "
            f"{heated['equal']:.3f} → {heated['unequal']:.3f} | {unheated['equal']:.3f} → {unheated['unequal']:.3f} |"
        )
    lines += [
        "",
        ("The reflection bound follows directly from the measured difference within each mirror pair. "
         "The heater sensitivity represents an effective net heat input imbalance. The experiment describes "
         "heater inequalities. Identifying their cause requires the sector power, wall contact or raw "
         "junction records. These data cover four conditions in the same copper apparatus."),
        "",
        ("[Tables 2–3 and Figs. 7–8](https://doi.org/10.1016/j.ijheatmasstransfer.2022.122734) · "
         "[Copper conductivity, Eq. (B.16)](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=210) · "
         "[Numerical evidence](evidence.json)"),
    ]
    return "\n".join(lines) + "\n"


def _plot(report: dict, output: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    profiles = [row for row in report["results"] if "profile" in row]
    fig, axes = plt.subplots(2, 2, figsize=(10, 6.5), sharex=True, sharey=True, layout="constrained")
    for axis, row in zip(axes.flat, profiles, strict=True):
        profile = row["profile"]
        axis.axvspan(0, 180, color="#ffe9d2", alpha=0.5, linewidth=0)
        order = sorted(range(len(profile["model_angles_deg"])), key=profile["model_angles_deg"].__getitem__)
        angles = [profile["model_angles_deg"][index] for index in order]
        for variant, color, linestyle, label in (
            ("uniform_film", "#8b5d22", "--", "Uniform film"),
            ("nickel_mixing", "#176d85", "-", "Nickel mixing"),
            ("unequal_heater_candidate", "#744d99", "-.", "Nickel mixing, unequal heaters"),
        ):
            values = [profile["predictions_theta"][variant][index] for index in order]
            axis.plot(angles[:5], values[:5], color=color, linestyle=linestyle, label=label)
            axis.plot(angles[5:], values[5:], color=color, linestyle=linestyle)
        axis.scatter(angles, [profile["reference_theta"][index] for index in order],
                     color="#242c34", s=18, zorder=3, label="Published measurement")
        axis.set(title=f"Re {row['reynolds']:,}", xlim=(0, 360), ylim=(0.25, 1.75), xticks=range(0, 361, 60))
        axis.grid(axis="y", color="#cbd3db", linewidth=0.5)
        axis.spines[["top", "right"]].set_visible(False)
    axes[0, 0].legend(loc="lower left", frameon=False, fontsize=8)
    fig.suptitle("Copper water rig with upper-half heating", fontsize=14)
    fig.supxlabel("Azimuth (°)")
    fig.supylabel("Normalized inner-wall temperature")
    fig.savefig(output, dpi=180, facecolor="white")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot", action="store_true", help="Render the angular profiles with Matplotlib.")
    args = parser.parse_args()
    report = verify()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "summary.md").write_text(_markdown(report), encoding="utf-8")
    (OUTPUT / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    if args.plot:
        _plot(report, OUTPUT / "wall-profiles.png")
    print(f"Checked {len(report['results'])} published copper water runs.")


if __name__ == "__main__":
    main()
