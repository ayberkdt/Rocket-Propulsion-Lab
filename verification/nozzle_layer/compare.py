"""Compare the boundary layer of the library with the second solver.

    PYTHONPATH=src python -m verification.nozzle_layer.compare --write

Eight layers in nozzles with a perfect gas are solved by both programs: three closures and the laminar layer, walls from cold
to hot, a large and a very small nozzle, combustion gas and air. ``comparison.json`` holds the results of the second solver,
so that ``tests/test_nozzle_layer.py`` can compare the library again without solving them. It takes some ten minutes.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from math import cos, pi, radians, sin, sqrt, tan
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

from rocket_propulsion.heat_transfer.layer_gas import LayerGas, perfect_layer_gas
from rocket_propulsion.heat_transfer.nozzle_layer import (
    LayerEdge,
    NozzleLayer,
    nozzle_edge,
    solve_nozzle_layer,
)

from .solver import solve, tabulated_flow

OUTPUT = Path(__file__).resolve().parent / "comparison.json"
#: Every so many stations of the library are compared.
EVERY = 8
SPACING, NODES, STREAMLINES = 0.03, 160, 240
NAMES = {"wall_heat": "heat_flux_w_m2", "shear": "wall_shear_pa", "momentum": "momentum_thickness_m"}


@dataclass(frozen=True)
class Case:
    """A nozzle with the shape of :func:`wall`, made larger by ``scale``."""

    name: str
    closure: str = "mixing_length"
    pressure: float = 7.0e6
    wall: float = 800.0
    scale: float = 1.0
    gamma: float = 1.2
    gas_constant: float = 370.0
    temperature: float = 3500.0
    viscosity: float = 1.0e-4
    exponent: float = 0.6
    prandtl: float = 0.6

    @property
    def specific_heat(self) -> float:
        return self.gamma * self.gas_constant / (self.gamma - 1.0)


CASES = (
    Case("combustion gas, 7 MPa"),
    Case("laminar", closure="laminar"),
    Case("two layers", closure="two_layer"),
    Case("two layers, sublayer with the values of the wall", closure="two_layer_wall"),
    Case("cold wall, 20 MPa", pressure=20.0e6, wall=450.0),
    Case("hot wall", wall=2600.0),
    Case("throat of 5 mm, 4 MPa", pressure=4.0e6, scale=0.1, wall=600.0),
    Case("air", pressure=1.0e6, wall=420.0, scale=0.5, gamma=1.4, gas_constant=287.0, temperature=850.0, viscosity=3.7e-5,
         exponent=0.7, prandtl=0.7),
)


def wall() -> tuple[list[float], list[float]]:
    """Chamber of 0.1 m and throat of 0.05 m radius, with a cone of 15 degrees behind it."""
    chamber, throat, corner, angle = 0.1, 0.05, 0.02, radians(15.0)
    end = corner * sin(angle)
    points = [(-0.35 + 0.25 * k / 20, chamber) for k in range(21)]
    points += [(-0.1 + 0.1 * k / 40, throat + (chamber - throat) * 0.5 * (1.0 + cos(pi * k / 40))) for k in range(1, 41)]
    for k in range(1, 61):
        x = 0.4 * k / 60
        points.append((x, throat + corner - sqrt(corner**2 - x * x) if x < end
                       else throat + corner * (1.0 - cos(angle)) + (x - end) * tan(angle)))
    return [x for x, _ in points], [r for _, r in points]


def by_library(case: Case) -> tuple[LayerGas, LayerEdge, NozzleLayer]:
    gas = perfect_layer_gas(specific_heat_j_kg_k=case.specific_heat, gas_constant_j_kg_k=case.gas_constant,
                            chamber_temperature_k=case.temperature, viscosity_pa_s=case.viscosity,
                            viscosity_exponent=case.exponent, prandtl_number=case.prandtl,
                            lowest_temperature_k=0.07 * case.temperature)
    x, r = wall()
    edge = nozzle_edge(gas, case.pressure, [case.scale * v for v in x], [case.scale * v for v in r], spacing=SPACING)
    return gas, edge, solve_nozzle_layer(gas, edge, case.wall, closure=case.closure, nodes=NODES)


def by_second_solver(case: Case, edge: LayerEdge, places: np.ndarray, count: int = STREAMLINES) -> dict[str, np.ndarray]:
    """Heat flux, shear and momentum thickness from the same start as in the library."""
    heat, constant = case.specific_heat, case.gas_constant
    flow = tabulated_flow(np.array(edge.distance_m), np.array(edge.radius_m), np.array(edge.cosine), np.array(edge.pressure_pa),
                          density=lambda h, p: p * heat / (constant * np.maximum(h, 1.0)),
                          viscosity=lambda h, p: case.viscosity * (np.maximum(h, 1.0) / heat / case.temperature) ** case.exponent,
                          prandtl=lambda h, p: np.full_like(h, case.prandtl), total_enthalpy=heat * case.temperature,
                          wall_enthalpy=heat * case.wall)
    kinematic, velocity = edge.viscosity_pa_s[0] / edge.density_kg_m3[0], edge.velocity_m_s[0]
    thickness = min(60.0 * kinematic / velocity, 0.664 * sqrt(0.2 * edge.distance_m[1] * kinematic / velocity))
    start = (thickness / 0.664) ** 2 * velocity / kinematic
    return solve(flow, start, edge.distance_m[-1], thickness, places, velocity=velocity, closure=case.closure, count=count,
                 largest_flow=0.125 * edge.density_kg_m3[0] * velocity * edge.radius_m[0] ** 2, tolerance=1e-5)


def compare(number: int) -> dict[str, Any]:
    case = CASES[number]
    _, edge, layer = by_library(case)
    chosen = layer.stations[EVERY::EVERY]
    places = np.array([item.distance_m for item in chosen])
    fine = by_second_solver(case, edge, places)
    found: dict[str, Any] = {"name": case.name, "x_m": [item.x_m for item in chosen]}
    for name, field in NAMES.items():
        ours = np.array([getattr(item, field) for item in chosen])
        found[name] = {"second_solver": [float(v) for v in fine[name]],
                       "largest_difference": float(np.max(np.abs(ours / fine[name] - 1.0))),
                       "median_difference": float(np.median(np.abs(ours / fine[name] - 1.0)))}
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--write", action="store_true", help=f"store the numbers in {OUTPUT.name}")
    arguments = parser.parse_args()
    found = []
    with Pool(2) as pool:
        for item in pool.imap(compare, range(len(CASES))):
            found.append(item)
            print(item["name"], *(f"{name} median {100 * item[name]['median_difference']:.2f} %, largest "
                                  f"{100 * item[name]['largest_difference']:.2f} %;" for name in NAMES), flush=True)
    if arguments.write:
        text = json.dumps({"spacing": SPACING, "nodes": NODES, "streamlines": STREAMLINES, "cases": found}, indent=1) + "\n"
        OUTPUT.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
