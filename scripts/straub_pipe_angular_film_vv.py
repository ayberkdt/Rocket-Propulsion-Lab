"""Replay published half-heated pipe cases with a local RADAR archive."""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
from itertools import pairwise
from math import cos, fsum, pi, sin
from pathlib import Path
from statistics import mean
from tarfile import open as open_tar
from zipfile import ZipFile

from rocket_propulsion.examples.kit_water.tube_angular_film import fully_developed_tube_angular_film
from scripts.kit_water_angular_film_vv import (
    DNS_FIXTURE,
    EddyLaw,
    _dns_ratio_law,
    _linear_interval,
    _wall_layer_law,
)

DOI = "https://doi.org/10.35097/1167"
SHA256 = "08a4779872189e729c0a8c040d666659d675f9834bc8d592146afc17128456e2"
ROOT = "database_inhomogeneous"
REYNOLDS_CASES = ((5_300, "Reb5300_DNS"), (11_700, "Reb11700"), (19_000, "Reb19000"), (37_700, "Reb37700"))
HEATING_CASES = ("halfconst", "halfsin")
PRANDTL = 0.71
HARMONICS = 2048


def _read_table(source: ZipFile, filename: str) -> tuple[tuple[float, ...], ...]:
    lines = source.read(f"{ROOT}/{filename}").decode("ascii").splitlines()
    return tuple(tuple(map(float, line.split())) for line in lines if line.strip() and not line.startswith("#"))


def _diffusivity_law(radial: tuple, tangent: tuple) -> EddyLaw:
    def law(_radius: float, y_plus: float, _kays: float) -> tuple[float, float]:
        left, right, fraction = _linear_interval(radial, y_plus)
        radial_eddy = left[1] + fraction * (right[1] - left[1])
        left, right, fraction = _linear_interval(tangent, y_plus)
        tangential_eddy = left[2] + fraction * (right[2] - left[2])
        return radial_eddy, tangential_eddy

    return law


def _flux_modes(heating: str, count: int) -> tuple[float, ...]:
    """Return cosine coefficients measured from the center of the hot half."""
    if heating == "halfconst":
        return tuple(4.0 * sin(n * pi / 2.0) / (pi * n) if n % 2 else 0.0 for n in range(1, count + 1))
    return (pi / 2.0, *(-2.0 * cos(n * pi / 2.0) / (n**2 - 1.0) if n % 2 == 0 else 0.0
                        for n in range(2, count + 1)))


def _arc_mean(angles: tuple[float, ...], values: tuple[float, ...]) -> float:
    return fsum((right - left) * 0.5 * (a + b)
                for (left, right), (a, b) in zip(pairwise(angles), pairwise(values), strict=True)) / pi


def _project(basis: tuple[float, ...], modes: tuple[float, ...]) -> float:
    return fsum(weight * value for weight, value in zip(basis, modes, strict=True))


def _wall_results(
    angles: tuple[float, ...], observed: tuple[float, ...], basis: tuple[tuple[float, ...], ...],
    q_modes: tuple[float, ...], re_tau: float, law: EddyLaw | None,
) -> dict:
    fine = fully_developed_tube_angular_film(1.0, 1.0, PRANDTL, re_tau, HARMONICS, radial_cells=256,
                                            eddy_diffusivity_law=law)
    coarse = fully_developed_tube_angular_film(1.0, 1.0, PRANDTL, re_tau, HARMONICS, radial_cells=128,
                                              eddy_diffusivity_law=law)
    scale = PRANDTL * re_tau
    modes = tuple(scale * flux / h for flux, h in zip(q_modes, fine.harmonic_w_m2_k, strict=True))
    coarse_modes = tuple(scale * flux / h for flux, h in zip(q_modes, coarse.harmonic_w_m2_k, strict=True))
    wall = tuple(scale / fine.mean_w_m2_k + _project(row, modes) for row in basis)
    coarse_radial = tuple(scale / coarse.mean_w_m2_k + _project(row, coarse_modes) for row in basis)
    tail = modes[HARMONICS // 2:]
    angular_tail = tuple(abs(_project(row[HARMONICS // 2:], tail)) for row in basis)
    errors = tuple(a - b for a, b in zip(wall, observed, strict=True))
    bias = _arc_mean(angles, errors)
    return {
        "global_nusselt": 2.0 * fine.mean_w_m2_k,
        "wall_profile_mae_plus": _arc_mean(angles, tuple(map(abs, errors))),
        "centered_wall_profile_mae_plus": _arc_mean(angles, tuple(abs(e - bias) for e in errors)),
        "mean_wall_bias_plus": bias,
        "first_wall_harmonic_plus": modes[0],
        "unheated_midpoint_plus": wall[-1],
        "radial_refinement_max_plus": max(abs(a - b) for a, b in zip(wall, coarse_radial, strict=True)),
        "angular_refinement_max_plus": max(angular_tail),
        "angular_refinement_mae_plus": _arc_mean(angles, angular_tail),
    }


def _case_results(source: ZipFile, folder: str, reynolds: int, ratio: EddyLaw) -> dict:
    nusselt = _read_table(source, f"{folder}/nuss_azimuth.dat")
    profiles = {}
    for heating in HEATING_CASES:
        samples = _read_table(source, f"{folder}/{heating}071/alphat_avg.dat")
        # Eddy diffusion vanishes at the wall. The archived endpoint includes roundoff.
        profiles[heating] = ((0.0, 0.0, 0.0), *samples[1:])
    re_tau = profiles["halfconst"][-1][0]
    if profiles["halfsin"][-1][0] != re_tau:
        raise ValueError(f"Friction Reynolds numbers differ across heating cases in {folder}")

    cases = {}
    for index, heating in enumerate(HEATING_CASES):
        samples = _read_table(source, f"{folder}/{heating}071/Theta_wall.dat")
        angles = tuple(pi / 2.0 - phi for phi, *_ in samples)
        hot_flux = (2.0 for _ in angles) if heating == "halfconst" else (pi * cos(angle) for angle in angles)
        expected_flux = (hot if angle <= pi / 2.0 else 0.0 for hot, angle in zip(hot_flux, angles, strict=True))
        flux_mismatch = max(abs(expected - row[1]) for expected, row in zip(expected_flux, samples, strict=True))
        if flux_mismatch > 1e-12:
            raise ValueError(f"Archived wall heat flux does not match the {heating} benchmark")
        # The source uses bulk minus wall temperature, with positive input heat flux.
        observed = tuple(-wall_plus for _, _, _, wall_plus, _ in samples)
        reference_nu = nusselt[index][0]
        reference_mean = 2.0 * PRANDTL * re_tau / reference_nu
        reference_harmonic = 2.0 * _arc_mean(angles, tuple(t * cos(a) for t, a in zip(observed, angles, strict=True)))
        matched, opposite = (profiles[key] for key in (heating, HEATING_CASES[1 - index]))
        scalar = tuple((distance, radial, radial) for distance, radial, _ in matched)
        laws = (
            ("kays", None), ("kays_antoranz_ratio", ratio),
            ("wall_layer", _wall_layer_law(re_tau)), ("wall_layer_antoranz_ratio", _wall_layer_law(re_tau, ratio)),
            ("published_radial_isotropic", _diffusivity_law(matched, scalar)),
            ("published_same_heating", _diffusivity_law(matched, matched)),
            ("published_other_heating", _diffusivity_law(opposite, opposite)),
            ("published_other_radial", _diffusivity_law(opposite, matched)),
            ("published_other_tangential", _diffusivity_law(matched, opposite)),
        )
        q_modes = _flux_modes(heating, HARMONICS)
        basis = tuple(tuple(cos(n * angle) for n in range(1, HARMONICS + 1)) for angle in angles)
        cases[heating] = {
            "reference_points": len(angles),
            "reference_global_nusselt": reference_nu,
            "mean_wall_vs_nusselt_consistency_plus": _arc_mean(angles, observed) - reference_mean,
            "reference_first_wall_harmonic_plus": reference_harmonic,
            "reference_unheated_midpoint_plus": observed[-1],
            "models": {name: _wall_results(angles, observed, basis, q_modes, re_tau, law) for name, law in laws},
        }

    const = _diffusivity_law(profiles["halfconst"], profiles["halfconst"])
    sine = _diffusivity_law(profiles["halfsin"], profiles["halfsin"])
    ratios = {}
    for position in (1.0, 4.0, 10.0, 20.0, 50.0):
        radial_const, tangent_const = const(0.0, position, 0.0)
        radial_sine, tangent_sine = sine(0.0, position, 0.0)
        ratios[position] = {"radial_halfconst_over_halfsin": radial_const / radial_sine,
                            "tangential_halfconst_over_halfsin": tangent_const / tangent_sine}
    return {"bulk_reynolds": reynolds, "friction_reynolds": re_tau, "archive_case": folder,
            "diffusivity_ratios_by_wall_distance_plus": ratios, "heating_cases": cases}


@contextmanager
def _open_archive(archive: Path) -> Iterator[ZipFile]:
    with archive.open("rb") as handle:
        checksum = sha256(handle.read()).hexdigest()
        if checksum != SHA256:
            raise ValueError(f"Expected the original RADAR archive for {DOI}, got SHA-256 {checksum}")
        handle.seek(0)
        with open_tar(fileobj=handle) as bag:
            member = bag.extractfile("10.35097-1167/data/dataset/database.zip")
            if member is None:
                raise ValueError("RADAR archive does not contain database.zip")
            with member, ZipFile(BytesIO(member.read())) as source:
                yield source


def verify(archive: Path) -> dict:
    with _open_archive(archive) as source:
        ratio = _dns_ratio_law(json.loads(DNS_FIXTURE.read_text(encoding="utf-8")))
        cases = [_case_results(source, folder, reynolds, ratio) for reynolds, folder in REYNOLDS_CASES]
    comparisons = [model for case in cases for model in case["heating_cases"].values()]
    return {
        "doi": DOI, "archive_sha256": SHA256, "prandtl": PRANDTL,
        "mean_centered_wall_mae_plus": {
            name: mean(case["models"][name]["centered_wall_profile_mae_plus"] for case in comparisons)
            for name in comparisons[0]["models"]
        },
        "cases": cases,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="original Straub et al. RADAR tar archive")
    parser.add_argument("--output", type=Path, help="path for the complete JSON comparison")
    args = parser.parse_args()
    evidence = verify(args.archive)
    if args.output is not None:
        args.output.write_text(json.dumps(evidence, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(evidence["mean_centered_wall_mae_plus"], indent=2))
