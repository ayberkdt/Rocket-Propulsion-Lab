"""Verify the split between pipe-wall conduction and fluid modal transport."""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from math import cosh, log1p, sinh
from pathlib import Path
from statistics import mean

from rocket_propulsion.examples.kit_water.tube_angular_film import (
    _cess_pipe_eddy_viscosity_ratio,
    _kays_eddy_diffusivity_ratio,
    _pipe_eddy_viscosity_ratio,
    fully_developed_tube_angular_film,
)
from rocket_propulsion.heat_transfer.annular_wall import annular_wall_frequency_response
from scripts.kit_water_angular_film_vv import _linear_interval
from scripts.kit_water_pressure_vv import FIXTURES, ROOT
from scripts.straub_pipe_angular_film_vv import DOI as STRAUB_DOI
from scripts.straub_pipe_angular_film_vv import SHA256 as STRAUB_SHA256
from scripts.straub_pipe_angular_film_vv import _open_archive, _read_table

REFERENCE = FIXTURES / "neuhauser_conjugate_pipe.json"
OUTPUT = ROOT / "verification/kit_water_angular_film/neuhauser_conjugate_evidence.json"


def _published_prandtl_law(
    source: dict, re_tau: float, *, viscosity_law: Callable[[float, float], float] = _pipe_eddy_viscosity_ratio,
    shared_mode: int | None = None,
) -> Callable[[int, float, float, float], tuple[float, float]]:
    profiles = {}
    for order, profile in source["modes"].items():
        rows = tuple(map(tuple, profile["rows"]))
        axis = mean(rows[-1][1:])
        profiles[int(order)] = (*rows, (re_tau, axis, axis))

    def law(order: int, radius: float, y_plus: float, scalar_eddy: float) -> tuple[float, float]:
        rows = profiles.get(order if shared_mode is None else shared_mode)
        if rows is None:
            return scalar_eddy, scalar_eddy
        y, pr_r, pr_theta = rows[0]
        if y_plus < y:
            pr_r *= y_plus / y
            pr_theta *= (y_plus / y)**2
        else:
            left, right, fraction = _linear_interval(rows, y_plus)
            pr_r = left[1] + (right[1] - left[1]) * fraction
            pr_theta = left[2] + (right[2] - left[2]) * fraction
        viscosity = viscosity_law(radius, y_plus)
        return viscosity / pr_r, viscosity / pr_theta

    return law


def _straub_viscosity_law(archive: Path) -> Callable[[float, float], float]:
    with _open_archive(archive) as source:
        samples = _read_table(source, "Reb5300_DNS/nut.dat")
    # Direct estimates at the axis divide two quantities tending to zero.
    # Keep the last resolved value inside 97% of the wall-to-axis distance.
    axis = samples[-1][0]
    resolved = tuple((y, viscosity) for y, viscosity in samples if 0 < y < 0.97 * axis)

    def viscosity(radius: float, _y_plus: float) -> float:
        y_dns = (1.0 - radius) * axis
        first, first_viscosity = resolved[0]
        if y_dns < first:
            return first_viscosity * (y_dns / first)**3
        left, right, fraction = _linear_interval(resolved, min(y_dns, resolved[-1][0]))
        return left[1] + (right[1] - left[1]) * fraction

    return viscosity


def _conjugate_gains(
    fluid_admittance: float, conductivity_ratio: float, thickness_ratio: float, order: int, temperature_scale: float,
    sample_depth_ratio: float,
) -> tuple[float, float, float]:
    # Choose unit bore radius, molecular conductivity and external heat flux
    # per unit bore area. The reference case uses the same integrated power
    # per angle after rescaling the flux from the exterior to the bore.
    wall = annular_wall_frequency_response(
        1.0, thickness_ratio, conductivity_ratio, 1.0, 0.0,
        sample_depth_m=thickness_ratio, angular_order=order,
    )
    source_gain = wall.sample_temperature_per_inner_temperature.real
    inner = source_gain / (fluid_admittance + wall.heat_flux_into_wall_per_inner_temperature_w_m2_k.real)
    span = order * log1p(thickness_ratio)
    sample = order * log1p(sample_depth_ratio)
    solid = (inner * cosh(span - sample) + sinh(sample) / (conductivity_ratio * order)) / cosh(span)
    return temperature_scale * inner, temperature_scale * solid, inner * fluid_admittance


def _mode_comparison(source: dict, viscosity: Callable[[float, float], float]) -> list[dict]:
    re_tau = source["figure_5_friction_reynolds_from_radius_axis"]
    thickness = source["outer_to_inner_radius_ratio"] - 1.0
    prandtl_profiles = source["figure_7_isoflux_turbulent_prandtl_radial_and_tangential"]
    modal_law = _published_prandtl_law(prandtl_profiles, re_tau)
    shared_law = _published_prandtl_law(prandtl_profiles, re_tau, shared_mode=1)
    modal_dns = _published_prandtl_law(prandtl_profiles, re_tau, viscosity_law=viscosity)
    shared_dns = _published_prandtl_law(prandtl_profiles, re_tau, viscosity_law=viscosity, shared_mode=1)

    def cess_viscosity(radius: float, y_plus: float) -> float:
        return _cess_pipe_eddy_viscosity_ratio(radius, y_plus, re_tau)

    modal_cess = _published_prandtl_law(prandtl_profiles, re_tau, viscosity_law=cess_viscosity)
    records = []
    for row in source["figure_5_pages_and_samples"]["cases"]:
        prandtl, order = row["prandtl"], row["harmonic"]
        scale = prandtl * re_tau
        bare, *solid_cases = row["curves"]
        from_bare = scale / bare["interface_gain_plus"]
        args = 1.0, 1.0, prandtl, re_tau, order
        kays = fully_developed_tube_angular_film(*args, radial_cells=256)
        kays_cess = fully_developed_tube_angular_film(*args, radial_cells=256, momentum_model="cess")

        def kays_dns(radius: float, y_plus: float, _scalar: float, pr: float = prandtl) -> tuple[float, float]:
            diffusivity = _kays_eddy_diffusivity_ratio(viscosity(radius, y_plus), pr)
            return diffusivity, diffusivity

        kays_with_dns = fully_developed_tube_angular_film(*args, radial_cells=256, eddy_diffusivity_law=kays_dns)
        laws = {"isoflux_reference": from_bare, "kays": kays.harmonic_w_m2_k[-1],
                "kays_dns_momentum": kays_with_dns.harmonic_w_m2_k[-1], "kays_cess_momentum": kays_cess.harmonic_w_m2_k[-1]}
        if prandtl == prandtl_profiles["prandtl"] and str(order) in prandtl_profiles["modes"]:
            for name, law in (
                ("published_mode_1", shared_law), ("published_mode_specific", modal_law),
                ("published_mode_1_dns_momentum", shared_dns), ("published_mode_specific_dns_momentum", modal_dns),
                ("published_mode_specific_cess_momentum", modal_cess),
            ):
                film = fully_developed_tube_angular_film(*args, radial_cells=256, harmonic_eddy_diffusivity_law=law)
                laws[name] = film.harmonic_w_m2_k[-1]
        comparisons = []
        for solid in solid_cases:
            ratio = solid["conductivity_ratio"]
            observed_bore = solid["interface_gain_plus"]
            observed_solid = solid["solid_gain_plus_at_y_minus_5"]
            predicted = {}
            for name, fluid_admittance in laws.items():
                bore, sample, flux = _conjugate_gains(fluid_admittance, ratio, thickness, order, scale, 5.0 / re_tau)
                predicted[name] = {
                    "interface_gain_plus": bore, "solid_gain_plus": sample, "interface_to_external_flux_mode": flux,
                    "interface_relative_error": bore / observed_bore - 1.0,
                    "solid_relative_error": sample / observed_solid - 1.0,
                }
            comparisons.append({
                "case": solid["case"], "conductivity_ratio": ratio, "thermal_activity_ratio": solid["thermal_activity_ratio"],
                "reference_interface_gain_plus": observed_bore, "reference_solid_gain_plus": observed_solid, "models": predicted,
            })
        records.append({
            "prandtl": prandtl, "harmonic": order, "isoflux_reference_gain_plus": bare["interface_gain_plus"],
            "isoflux_models_gain_plus": {name: scale / h for name, h in laws.items()},
            "solid_cases": comparisons,
        })
    return records


def _scores(observations: list[dict]) -> dict:
    scores = {}
    for name in observations[0]["models"]:
        predictions = [case["models"][name] for case in observations if name in case["models"]]
        scores[name] = {
            "compared_cases": len(predictions),
            "interface_mean_absolute_relative_error": mean(abs(row["interface_relative_error"]) for row in predictions),
            "solid_mean_absolute_relative_error": mean(abs(row["solid_relative_error"]) for row in predictions),
        }
    return scores


def verify(straub_archive: Path) -> dict:
    source = json.loads(REFERENCE.read_text(encoding="utf-8"))
    viscosity = _straub_viscosity_law(straub_archive)
    re_tau = source["figure_5_friction_reynolds_from_radius_axis"]
    comparisons = _mode_comparison(source, viscosity)
    scores = {
        prandtl: _scores([case for row in comparisons if row["prandtl"] == prandtl for case in row["solid_cases"]])
        for prandtl in (0.025, 0.71)
    }
    matched = [case for row in comparisons if row["prandtl"] == 0.71 and row["harmonic"] in (1, 2)
               for case in row["solid_cases"]]
    momentum_comparison = []
    for y_plus in (5.0, 15.0, 30.0, 60.0, 90.0, 120.0, 160.0):
        radius = 1.0 - y_plus / re_tau
        momentum_comparison.append({
            "y_plus": y_plus, "modeled_eddy_viscosity_over_molecular": _pipe_eddy_viscosity_ratio(radius, y_plus),
            "dns_eddy_viscosity_over_molecular": viscosity(radius, y_plus),
        })
    return {"source": source["source"], "dataset": source["dataset"],
            "momentum_dataset": STRAUB_DOI, "momentum_archive_sha256": STRAUB_SHA256,
            "figure_5_friction_reynolds": re_tau, "scores": scores, "scores_on_modes_with_prandtl_profiles": _scores(matched),
            "momentum_comparison": momentum_comparison, "mode_responses": comparisons}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("straub_archive", type=Path, help="original Straub et al. RADAR tar archive")
    report = verify(parser.parse_args().straub_archive)
    OUTPUT.write_text(json.dumps(report, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["scores"], indent=2))
