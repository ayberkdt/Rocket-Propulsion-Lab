"""Check the numerical errors that grid-based results state, on random cases and a much finer grid.

    PYTHONPATH=src python -m scripts.grid_error_calibration wall_section
    PYTHONPATH=src python -m scripts.grid_error_calibration all --write

A result that comes from a grid states an error computed from two grids. That is an
estimate. Here every estimate is held against the change to a grid four times finer than
the default (for the kinetics, to a tenth of the tolerance), on seeded random cases, and
the share of cases in which the estimate is large enough is counted. The report also names the factor on the difference of the two
grids that would have held 95 % of the values, so that a factor in the code can be judged.
``--write`` stores the summary in ``verification/grid_error.json``; ``tests/test_grid_error.py``
repeats a small part of it.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
from collections.abc import Callable, Iterator
from multiprocessing import Pool
from pathlib import Path
from typing import Any, NamedTuple

from rocket_propulsion.api import acoustics_routes
from rocket_propulsion.core.errors import RocketPropulsionError
from rocket_propulsion.geometry import (
    generate_moc_nozzle,
    generate_nozzle_contour,
    generate_rao_contour,
)
from rocket_propulsion.geometry.contour_flow import solve_contour_flow
from rocket_propulsion.heat_transfer import conduction, regen_chamber
from rocket_propulsion.heat_transfer.channel_wall import (
    CELLS,
    solve_channel_wall_section,
    wall_grid_error,
)
from rocket_propulsion.heat_transfer.channel_wall import GRID_FACTOR as WALL_FACTOR
from rocket_propulsion.thermochemistry import get_propellant_pair, reactants_for_mass_ratio
from rocket_propulsion.thermochemistry.nozzle_kinetics import (
    TOLERANCE_FACTOR,
    HyperbolicNozzle,
    kinetics_error,
    solve_nozzle_kinetics,
)

OUTPUT = Path(__file__).resolve().parents[1] / "verification" / "grid_error.json"

#: One value of one case: its quantity, the relative error against the fine grid, and the relative error stated.
Value = tuple[str, float, float]


def _rounded(value: float) -> float:
    return float(f"{value:.3g}")


def summarize(errors: list[float], stated: list[float], factor: float | None = None) -> dict[str, float | int]:
    """Quantiles of the true relative errors, the share that the stated errors hold, and the factor for 95 %.

    An error of rounding, below 1e-12, counts as held.
    """
    ordered = sorted(errors)

    def at(values: list[float], share: float) -> float:
        return values[min(len(values) - 1, int(share * len(values)))]

    answer: dict[str, float | int] = {
        "values": len(errors), "median_error": _rounded(at(ordered, 0.5)), "error_95_percent": _rounded(at(ordered, 0.95)),
        "largest_error": _rounded(ordered[-1]), "median_stated_error": _rounded(sorted(stated)[len(stated) // 2]),
        "held_by_stated_error": round(sum(e <= s + 1.0e-12 for e, s in zip(errors, stated)) / len(errors), 4)}
    if factor is not None:
        needed = sorted(0.0 if e <= 1.0e-12 else (factor * e / s if s > 0.0 else math.inf) for e, s in zip(errors, stated))
        answer |= {"factor": factor, "factor_for_95_percent": _rounded(at(needed, 0.95))}
    return answer


def random_contour(rng: random.Random) -> tuple[Any, float]:
    """Bell, cone or characteristic nozzle of area ratio 3 to 100."""
    gamma, ratio = rng.uniform(1.12, 1.4), math.exp(rng.uniform(math.log(3.0), math.log(100.0)))
    kind = rng.choice(("rao", "rao", "rao", "conical", "preliminary", "moc"))
    common = {"throat_area_m2": 0.01, "area_ratio": ratio, "gamma": gamma}
    if kind == "rao":
        return generate_rao_contour(**common, length_fraction=rng.uniform(0.65, 0.95),
                                    throat_angle_deg=rng.uniform(22.0, 40.0),
                                    exit_angle_deg=rng.uniform(3.0, 14.0)), gamma
    if kind == "conical":
        return generate_nozzle_contour(**common, contour="conical", half_angle_deg=rng.uniform(6.0, 20.0)), gamma
    if kind == "preliminary":
        return generate_nozzle_contour(**common, contour="preliminary",
                                       bell_length_fraction=rng.uniform(0.7, 0.95)), gamma
    return generate_moc_nozzle(**common).contour, gamma


def contour(rng: random.Random) -> list[Value]:
    """Exit values of :func:`solve_contour_flow` against 128 cells over the radius (default 32)."""
    shape, gamma = random_contour(rng)
    result, fine = solve_contour_flow(shape, gamma), solve_contour_flow(shape, gamma, radial_cells=128)
    values = [(name, abs(getattr(result, name) / getattr(fine, name) - 1.0),
               getattr(result, f"{name}_error") / getattr(result, name))
              for name in ("divergence_efficiency", "mean_exit_mach")]
    values += [("local_mach", abs(sample.mach / reference.mach - 1.0), sample.mach_error / sample.mach)
               for sample, reference in zip(result.exit_samples, fine.exit_samples, strict=True)]
    return values + [("wall_pressure", abs(sample.pressure_total_ratio / reference.pressure_total_ratio - 1.0),
                      sample.pressure_total_ratio_error / sample.pressure_total_ratio)
                     for sample, reference in zip(result.wall_samples, fine.wall_samples, strict=True)]


def random_section(rng: random.Random) -> dict[str, float]:
    """Channel of a cooled wall, half of them with a closeout."""
    pitch = rng.uniform(1.0e-3, 4.0e-3)
    section = {
        "pitch_m": pitch, "channel_width_m": pitch * rng.uniform(0.3, 0.7),
        "channel_height_m": rng.uniform(1.0e-3, 5.0e-3), "hot_wall_thickness_m": rng.uniform(0.5e-3, 1.5e-3),
        "thermal_conductivity_w_m_k": rng.choice((20.0, 60.0, 150.0, 320.0, 380.0)),
        "gas_coefficient_w_m2_k": 10.0 ** rng.uniform(3.3, 4.5),
        "recovery_temperature_k": rng.uniform(2200.0, 3600.0),
        "coolant_coefficient_w_m2_k": 10.0 ** rng.uniform(4.0, 5.3),
        "coolant_temperature_k": rng.uniform(100.0, 500.0),
        "radiative_heat_flux_w_m2": rng.choice((0.0, rng.uniform(0.0, 3.0e6)))}
    if rng.random() < 0.5:
        section |= {"closeout_thickness_m": rng.uniform(0.5e-3, 2.0e-3),
                    "closeout_conductivity_w_m_k": rng.choice((15.0, 90.0, 320.0))}
    return section


def wall_section(rng: random.Random) -> list[Value]:
    """:func:`solve_channel_wall_section` against four times the cells in each direction."""
    section = random_section(rng)
    result = solve_channel_wall_section(**section)
    stated = wall_grid_error(result, **section)
    fine = solve_channel_wall_section(**section, **{name: 4 * count for name, count in CELLS.items()})
    return [(name, abs(getattr(result, name) / getattr(fine, name) - 1.0), getattr(stated, name) / getattr(result, name))
            for name in ("peak_hot_wall_temperature_k", "mean_hot_wall_temperature_k",
                         "mean_coolant_wall_temperature_k", "mean_heat_flux_w_m2")]


def random_cooling(rng: random.Random) -> dict[str, Any]:
    """Conical chamber of 2 to 12 MPa cooled by its fuel, with 161 stations.

    One case in five conducts heat along the wall.
    """
    pair, coolant = rng.choice((("LOX_CH4", "methane"), ("LOX_LH2", "parahydrogen")))
    pressure, throat_area = rng.uniform(2.0e6, 12.0e6), math.exp(rng.uniform(math.log(5.0e-4), math.log(3.0e-2)))
    radius = math.sqrt(throat_area / math.pi)
    gas = regen_chamber.hot_gas_from_propellant(propellant_pair=pair, chamber_pressure_pa=pressure,
                                                throat_radius_of_curvature_m=rng.uniform(0.5, 1.5) * radius)
    shape = generate_nozzle_contour(contour="conical", throat_area_m2=throat_area, area_ratio=rng.uniform(3.0, 30.0),
                                    gamma=gas.gamma, chamber_radius_ratio=rng.uniform(1.4, 2.4), station_count=161)
    wall = rng.uniform(0.6e-3, 1.2e-3)
    pitch = rng.uniform(1.2e-3, 3.0e-3)
    count = max(4, round(2.0 * math.pi * (radius + wall) / pitch))
    pitch = 2.0 * math.pi * (radius + wall) / count
    fuel = pressure * throat_area / gas.characteristic_velocity_m_s / (
        1.0 + get_propellant_pair(pair).reference_oxidizer_fuel_ratio)
    return {
        "contour": shape, "gas": gas,
        "channels": regen_chamber.CoolingChannels(count, pitch * rng.uniform(0.35, 0.65), rng.uniform(1.0e-3, 6.0e-3),
                                                  wall, roughness_m=rng.choice((0.0, 1.0e-6, 5.0e-6))),
        "coolant": regen_chamber.Coolant(
            fluid=coolant, inlet_temperature_k=rng.uniform(115.0, 200.0) if coolant == "methane" else rng.uniform(30.0, 80.0),
            inlet_pressure_pa=pressure * rng.uniform(1.6, 3.0), mass_flow_kg_s=fuel * rng.uniform(0.7, 1.5)),
        "wall_material": "grcop-84", "axial_conduction": rng.random() < 0.2}


def cooling_march(rng: random.Random) -> list[Value]:
    """:func:`solve_regen_chamber` with 41 stations against 161 on the same contour."""
    case = random_cooling(rng)
    halved = regen_chamber.every_second_station
    fine = regen_chamber.solve_regen_chamber(**case)
    case["contour"] = halved(halved(regen_chamber.snapshot_thermal_contour(case["contour"])))
    result = regen_chamber.solve_regen_chamber(**case)
    stated = regen_chamber.cooling_grid_error(result, **case)
    return [(name, abs(getattr(result, name) / getattr(fine, name) - 1.0), getattr(stated, name) / getattr(result, name))
            for name in ("maximum_hot_wall_temperature_k", "total_heat_load_w", "coolant_outlet_temperature_k",
                         "coolant_pressure_drop_pa")]


def random_chamber(rng: random.Random) -> dict[str, Any]:
    """Request for the modes of a chamber with a long flame, two in three of them in layered gas."""
    pair, radius = rng.choice(("LOX_CH4", "LOX_LH2", "LOX_RP1")), math.exp(rng.uniform(math.log(0.03), math.log(0.25)))
    layered = pair != "LOX_RP1" and rng.random() < 2.0 / 3.0
    length = radius * rng.uniform(1.5, 5.0)
    request: dict[str, Any] = {
        "propellant_pair": pair, "chamber_pressure_pa": rng.uniform(2.0e6, 15.0e6), "chamber_radius_m": radius,
        "chamber_length_m": length, "contraction_ratio": rng.uniform(1.6, 6.0),
        "convergent_half_angle_deg": rng.uniform(20.0, 45.0), "gas_profile": "layered" if layered else "uniform",
        "combustion_planes": 20, "combustion_distribution": rng.choice(("uniform", "vaporization")),
        "combustion_length_m": length * rng.uniform(0.1, 0.9), "generalized_length_m": rng.uniform(0.1, 0.5)}
    first = 1.84 * 1250.0 / (2.0 * math.pi * radius)
    if rng.random() < 0.6:
        request |= {"response_model": "time_lag", "interaction_index": rng.uniform(0.2, 0.8),
                    "sensitive_time_lag_s": rng.uniform(0.2, 1.0) / first}
    return request


def combustion_planes(rng: random.Random) -> list[Value]:
    """Modes and smallest interaction indices of a chamber with 20 planes of heat release against 80."""
    request = random_chamber(rng)
    curves = acoustics_routes.neutral_curve_route(request)["curves"]
    finer = {curve["mode"]: curve["minimum_interaction_index"] for curve in
             acoustics_routes.neutral_curve_route({**request, "combustion_planes": 80})["curves"]}
    result = acoustics_routes.chamber_modes_route(request)["modes"]
    fine = {mode["name"]: mode
            for mode in acoustics_routes.chamber_modes_route({**request, "combustion_planes": 80})["modes"]}
    values = [("minimum_interaction_index", abs(curve["minimum_interaction_index"] / finer[curve["mode"]] - 1.0),
               curve["minimum_interaction_index_numerical_error"] / curve["minimum_interaction_index"])
              for curve in curves if curve["minimum_interaction_index"] and finer.get(curve["mode"])]
    for mode in result:
        reference = fine.get(mode["name"])
        if reference is None or mode["frequency_numerical_error_hz"] is None:
            values.append(("mode_without_partner", 1.0, 0.0))
            continue
        frequency = mode["frequency_hz"]
        values += [("frequency", abs(frequency / reference["frequency_hz"] - 1.0),
                    mode["frequency_numerical_error_hz"] / frequency),
                   ("growth_rate_over_angular_frequency",
                    abs(mode["growth_rate_s"] - reference["growth_rate_s"]) / (2.0 * math.pi * frequency),
                    mode["growth_rate_numerical_error_s"] / (2.0 * math.pi * frequency))]
    return values


def nozzle_kinetics(rng: random.Random) -> list[Value]:
    """:func:`solve_nozzle_kinetics` with its default tolerances against ten and a hundred times smaller ones.

    One case in ten starts in the chamber and seeks its own mass flow, which costs a minute.
    """
    case: dict[str, Any] = {
        "reactants": reactants_for_mass_ratio(get_propellant_pair("LOX_LH2"), rng.uniform(3.0, 8.0)),
        "chamber_pressure_pa": math.exp(rng.uniform(math.log(1.0e6), math.log(2.0e7))),
        "nozzle": HyperbolicNozzle(math.exp(rng.uniform(math.log(0.005), math.log(0.15))), rng.uniform(2.0, 6.0),
                                   math.exp(rng.uniform(math.log(5.0), math.log(100.0))), rng.uniform(20.0, 45.0),
                                   rng.uniform(10.0, 25.0)),
        "start": "chamber" if rng.random() < 0.1 else "equilibrium_throat"}
    result = solve_nozzle_kinetics(**case)
    stated = kinetics_error(result, **case)
    fine = solve_nozzle_kinetics(**case, rtol=1.0e-7, mass_flow_tolerance=1.0e-8)
    fractions = max(abs(value - dict(other.mole_fractions)[name])
                    for station, other in zip(result.profile, fine.profile, strict=True)
                    for name, value in station.mole_fractions)
    return [("vacuum_specific_impulse_s", abs(result.vacuum_specific_impulse_s / fine.vacuum_specific_impulse_s - 1.0),
             stated.vacuum_specific_impulse_s / result.vacuum_specific_impulse_s),
            ("exit_temperature_k", abs(result.exit.temperature_k / fine.exit.temperature_k - 1.0),
             stated.exit_temperature_k / result.exit.temperature_k),
            ("mole_fraction", fractions, stated.mole_fraction)]


def random_wall(rng: random.Random) -> tuple[tuple[Any, ...], dict[str, Any]]:
    """Wall of one or two layers that is suddenly heated on its outer side, with 40 cells per layer and 200 steps."""
    layers = [conduction.WallLayer(math.exp(rng.uniform(math.log(5.0e-4), math.log(2.0e-2))), rng.uniform(1.0, 380.0),
                                   rng.uniform(1.5e6, 4.0e6)) for _ in range(rng.choice((1, 1, 2)))]
    kind = rng.choice(("plane", "cylinder", "sphere"))
    geometry = conduction.WallGeometry(kind, 0.0 if kind == "plane" else rng.uniform(0.01, 0.3))
    start = rng.uniform(100.0, 400.0)
    heated = rng.choice((
        conduction.SurfaceConvection(10.0 ** rng.uniform(2.5, 4.5), rng.uniform(1000.0, 3500.0)),
        conduction.SurfaceHeatFlux(10.0 ** rng.uniform(5.0, 7.0))))
    cooled = rng.choice((None, conduction.SurfaceConvection(10.0 ** rng.uniform(3.0, 5.0), start),
                         conduction.SurfaceTemperature(start)))
    # Time in which heat crosses the whole wall.
    crossing = sum(math.sqrt(layer.thickness_m ** 2 * float(layer.volumetric_heat_capacity)  # type: ignore[arg-type]
                             / float(layer.thermal_conductivity)) for layer in layers) ** 2  # type: ignore[arg-type]
    return (layers, geometry, heated, cooled), {
        "initial_temperature_k": start, "time_step_s": crossing * 10.0 ** rng.uniform(-1.3, 0.5) / 200, "step_count": 200,
        "cells_per_layer": 40}


def transient_conduction(rng: random.Random) -> list[Value]:
    """:func:`solve_transient_wall` against four times the cells and four times the steps."""
    arguments, options = random_wall(rng)
    result = conduction.solve_transient_wall(*arguments, **options)
    stated = conduction.transient_grid_error(result, *arguments, **options)
    fine = conduction.solve_transient_wall(*arguments, **{
        **options, "cells_per_layer": 160, "step_count": 800, "time_step_s": 0.25 * options["time_step_s"]})
    rise = max(abs(value - options["initial_temperature_k"]) for value in fine.outer_surface_temperatures_k)
    pairs = [(result.outer_surface_temperatures_k, fine.outer_surface_temperatures_k[::4]),
             (result.inner_surface_temperatures_k, fine.inner_surface_temperatures_k[::4])]
    largest = max(abs(a - b) for own, other in pairs for a, b in zip(own, other, strict=True))
    return [("final_outer_surface", abs(pairs[0][0][-1] - pairs[0][1][-1]) / rise, stated.final_outer_surface_k / rise),
            ("final_inner_surface", abs(pairs[1][0][-1] - pairs[1][1][-1]) / rise, stated.final_inner_surface_k / rise),
            ("largest_surface", largest / rise, stated.largest_surface_k / rise),
            ("stored_energy", abs(result.stored_energy_change_j / fine.stored_energy_change_j - 1.0),
             abs(stated.stored_energy_j / result.stored_energy_change_j))]


class Check(NamedTuple):
    """A function of one random case, the reference that it uses and the factor in the code, for all quantities or by name."""

    case: Callable[[random.Random], list[Value]]
    reference: str
    factor: float | dict[str, float] | None = None

    def factor_of(self, quantity: str) -> float | None:
        return self.factor.get(quantity) if isinstance(self.factor, dict) else self.factor


CHECKS = {
    "contour": Check(contour, "128 cells over the radius"),
    "wall_section": Check(wall_section, "four times the cells in each direction", WALL_FACTOR),
    "cooling_march": Check(cooling_march, "161 stations", regen_chamber.GRID_FACTOR),
    "combustion_planes": Check(combustion_planes, "80 planes of heat release", {
        "frequency": acoustics_routes.PLANE_FACTOR, "growth_rate_over_angular_frequency": acoustics_routes.PLANE_FACTOR,
        "minimum_interaction_index": acoustics_routes.PLANE_FACTOR * acoustics_routes.INDEX_FACTOR}),
    "nozzle_kinetics": Check(nozzle_kinetics, "a tenth of the tolerance", TOLERANCE_FACTOR),
    "transient_conduction": Check(transient_conduction, "four times the cells and the steps",
                                  conduction.TRANSIENT_GRID_FACTOR),
}


def one_case(task: tuple[str, int, int]) -> list[Value] | None:
    """The values of one case; None if the calculation refuses it."""
    name, seed, index = task
    try:
        return CHECKS[name].case(random.Random(f"{name} {seed} {index}"))
    except RocketPropulsionError:
        return None


def run(name: str, cases: int = 200, seed: int = 101, jobs: int = 1) -> dict[str, Any]:
    """Compare ``cases`` random cases of one kind of result with a finer grid."""
    found: dict[str, tuple[list[float], list[float]]] = {}
    refused = done = tried = 0

    def answers() -> Iterator[list[Value] | None]:
        nonlocal tried
        if jobs == 1:
            while True:
                tried += 1
                yield one_case((name, seed, tried))
        with Pool(jobs) as pool:
            while True:
                batch = range(tried + 1, tried + 1 + cases - done)
                tried += len(batch)
                yield from pool.map(one_case, [(name, seed, index) for index in batch], chunksize=1)

    for values in answers():
        if values is None:
            refused += 1
            if refused > 3 * cases:
                raise RuntimeError(f"{name}: too many cases are refused")
            continue
        done += 1
        for quantity, error, stated in values:
            errors, bounds = found.setdefault(quantity, ([], []))
            errors.append(error)
            bounds.append(stated)
        if done == cases:
            break
    check = CHECKS[name]
    return {"cases": cases, "refused": refused, "seed": seed, "reference": check.reference,
            "quantities": {quantity: summarize(*values, factor=check.factor_of(quantity)) for quantity, values in found.items()}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("check", choices=[*CHECKS, "all"])
    parser.add_argument("--cases", type=int, default=200)
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--write", action="store_true", help=f"store the summary in {OUTPUT.name}")
    arguments = parser.parse_args()
    for name in list(CHECKS) if arguments.check == "all" else [arguments.check]:
        result = run(name, arguments.cases, jobs=arguments.jobs)
        print(json.dumps({name: result}, indent=1), flush=True)
        if arguments.write:
            stored = json.loads(OUTPUT.read_text("utf-8")) if OUTPUT.exists() else {}
            stored[name] = result
            OUTPUT.write_text(json.dumps({key: stored[key] for key in CHECKS if key in stored}, indent=1) + "\n",
                              encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
