"""Order of accuracy of four solvers on solutions that are chosen beforehand.

    PYTHONPATH=src python -m scripts.manufactured_solutions
    PYTHONPATH=src python -m scripts.manufactured_solutions --write

The contour flow, the wall section, the cooling march and the chamber filled with
layered gas have no textbook solution with all of their terms at work. A solution is
therefore chosen first, and the sources, wall data or gas that belong to it are derived
from it [1]_. The solver must then come closer to the chosen solution at the rate that its
scheme promises: a wrong or missing term leaves an error that does not fall.

* *Contour flow*: smooth velocity and pressure in a nozzle with a curved wall, with sources
  of mass and of both momenta. Second order.
* *Wall section*: a temperature field with radiation, two conductivities and all five cooled
  or heated faces. Second order.
* *Cooling march*: a wall flux that depends on the radius only, so that the heat is an
  elementary integral; the coolant pressure comes from a separate fine integration. First order.
* *Layered chamber*: the transverse mode ``p = sech(k x)``, trapped in cold gas at the injector
  face. The gas that carries it has the squared sound speed
  ``c_0^2 2 ln cosh(k x)/tanh^2(k x)``, and its frequency is ``sqrt(2) c_0 k/(2 pi)``. Second order.

``--write`` stores errors and orders in ``verification/manufactured_solutions.json``.
``tests/test_manufactured_solutions.py`` repeats the two coarser grids and shows that
deliberately broken copies of the solvers fail.

References
----------
.. [1] ROY-2005. C. J. Roy, "Review of code and solution verification procedures for
       computational simulation", J. Computational Physics 205, 131-156, 2005.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from functools import lru_cache
from itertools import pairwise
from math import cos, cosh, exp, fsum, log, log2, pi, sin, sqrt, tanh
from pathlib import Path
from types import ModuleType
from typing import Any, NamedTuple
from unittest import mock

from rocket_propulsion.acoustics import chamber_modes, gas_profile
from rocket_propulsion.geometry import contour_flow
from rocket_propulsion.heat_transfer import channel_wall, convection, regen_chamber
from rocket_propulsion.thermodynamics.heat_transfer import BartzContour, BartzContourStation
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid, transport_from_state

OUTPUT = Path(__file__).resolve().parents[1] / "verification" / "manufactured_solutions.json"

#: Gauss points and weights on (-1, 1), exact to the fifth power.
_GAUSS = ((-sqrt(0.6), 5.0 / 9.0), (0.0, 8.0 / 9.0), (sqrt(0.6), 5.0 / 9.0))


def _integral(function: Callable[[float], float], low: float, high: float) -> float:
    half, middle = 0.5 * (high - low), 0.5 * (high + low)
    return half * fsum(weight * function(middle + half * point) for point, weight in _GAUSS)


def _slope(function: Callable[[float], float], at: float, step: float) -> float:
    """Central difference of fourth order."""
    return (8.0 * (function(at + step) - function(at - step)) - function(at + 2.0 * step)
            + function(at - 2.0 * step)) / (12.0 * step)


# Contour flow ------------------------------------------------------------------------------------------------------------

_GAMMA, _LENGTH = 1.2, 2.0


class _SmoothWall:
    """Curved wall ``R = 1 + 0.2 x + 0.06 x^2`` in throat radii."""

    x, r, scale = (0.0, _LENGTH), (1.0, 1.0 + 0.2 * _LENGTH + 0.06 * _LENGTH ** 2), 1.0

    def radius(self, x: float) -> float:
        return 1.0 + 0.2 * x + 0.06 * x * x

    def at(self, x: float) -> tuple[float, float]:
        return self.radius(x), 0.2 + 0.12 * x


_WALL = _SmoothWall()


def _chosen_flow(x: float, r: float) -> tuple[float, float, float, float]:
    """Density, both velocities and pressure. The flow follows the wall and has the total enthalpy of the solver."""
    wall, slope = _WALL.at(x)
    part = (r / wall) ** 2
    u = 1.5 + 0.2 * x - 0.15 * part
    v = slope * r / wall * u * (0.7 + 0.3 * part)
    p = 0.2 * exp(-0.5 * x) * (1.0 - 0.2 * part)
    return _GAMMA * p / ((_GAMMA - 1.0) * (1.0 / (_GAMMA - 1.0) - 0.5 * (u * u + v * v))), u, v, p


def _axial_flux(x: float, r: float) -> tuple[float, float, float]:
    density, u, v, p = _chosen_flow(x, r)
    return density * u * r, (density * u * u + p) * r, density * u * v * r


def _radial_flux(x: float, r: float) -> tuple[float, float, float]:
    density, u, v, p = _chosen_flow(x, r)
    return density * v * r, density * u * v * r, (density * v * v + p) * r


def _flow_source(which: int, x: float, r: float) -> float:
    """What must be added to one conservation law, times the radius."""
    source = (_slope(lambda at: _axial_flux(at, r)[which], x, 2e-3)
              + _slope(lambda at: _radial_flux(x, at)[which], r, 2e-3))
    return source - _chosen_flow(x, r)[3] if which == 2 else source


def contour_flow_errors(cells: int, solver: ModuleType = contour_flow) -> dict[str, float]:
    """Errors of the march at the exit for the chosen flow."""

    class March(solver._March):  # type: ignore[name-defined, misc]
        def __init__(self) -> None:
            self.gamma, self.cells, self.wall = _GAMMA, cells, _WALL
            self.enthalpy = 1.0 / (_GAMMA - 1.0)
            self.edges = [k / cells for k in range(cells + 1)]
            self.mass, self.axial, self.radial = self.exact(0.0)
            self.at_wall, self.wall_pressure = 0.0, []

        def exact(self, x: float) -> list[list[float]]:
            wall = _WALL.radius(x)
            return [[_integral(lambda r, which=which: _axial_flux(x, r)[which], a * wall, b * wall)  # type: ignore[misc]
                     for a, b in pairwise(self.edges)] for which in range(3)]

        def rates(self, x: float, *state: list[float]) -> tuple[Any, ...]:
            *changes, step = super().rates(x, *state)
            wall = _WALL.radius(x)
            for which, change in enumerate(changes):
                for k, (a, b) in enumerate(pairwise(self.edges)):
                    change[k] += _integral(lambda r, which=which: _flow_source(which, x, r),  # type: ignore[misc]
                                           a * wall, b * wall)
            return (*changes, step)

    march = March()
    march.run()
    exact = march.exact(_LENGTH)
    axial = fsum(exact[1])
    pressure = _GAMMA * _chosen_flow(_LENGTH, _WALL.radius(_LENGTH))[3]
    return {"mass flux": fsum(abs(a - b) for a, b in zip(march.mass, exact[0])) / fsum(exact[0]),
            "axial momentum": fsum(abs(a - b) for a, b in zip(march.axial, exact[1])) / axial,
            "radial momentum": fsum(abs(a - b) for a, b in zip(march.radial, exact[2])) / axial,
            "wall pressure": abs(march.wall_pressure[-1][1] / pressure - 1.0)}


# Wall section ------------------------------------------------------------------------------------------------------------

_PITCH, _WIDTH, _HEIGHT, _THICKNESS, _CLOSEOUT = 2.4e-3, 1.2e-3, 3.0e-3, 0.8e-3, 1.0e-3
#: A poor conductor and strong films, so that no resistance hides another one.
_CONDUCTIVITY, _CLOSEOUT_CONDUCTIVITY = 40.0, 15.0
_FILMS = {"gas": 2.0e4, "coolant": 5.0e4, "outer": 1.0e4}
_FLUIDS = {"gas": 3200.0, "coolant": 150.0, "outer": 300.0}
_RADIATION = 4.0e6


class _ChosenWall:
    """``T = G(z) + F(z) cos(2 pi y/W)``: no flux through the two planes of symmetry.

    In the closeout both functions go on with the same value and the slope that keeps the flux.
    """

    bond, top = _THICKNESS + _HEIGHT, _THICKNESS + _HEIGHT + _CLOSEOUT
    wave = 2.0 * pi / _PITCH

    def parts(self, z: float) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        """Value and two derivatives of ``G`` and ``F``."""
        if z > self.bond:
            answer = []
            for (value, slope, _), bend in zip(self.metal(self.bond), (4.0e7, -2.0e7)):
                rise = slope * _CONDUCTIVITY / _CLOSEOUT_CONDUCTIVITY
                away = z - self.bond
                answer.append((value + rise * away + bend * away * away, rise + 2.0 * bend * away, 2.0 * bend))
            return answer[0], answer[1]
        return self.metal(z)

    @staticmethod
    def metal(z: float) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        a, b = 500.0, 900.0
        return ((400.0 + 350.0 * exp(-a * z), -a * 350.0 * exp(-a * z), a * a * 350.0 * exp(-a * z)),
                (150.0 * cos(b * z), -b * 150.0 * sin(b * z), -b * b * 150.0 * cos(b * z)))

    def temperature(self, y: float, z: float) -> float:
        (g, _, _), (f, _, _) = self.parts(z)
        return g + f * cos(self.wave * y)

    def gradient(self, y: float, z: float) -> tuple[float, float]:
        (_, g, _), (f, slope, _) = self.parts(z)
        return -self.wave * f * sin(self.wave * y), g + slope * cos(self.wave * y)

    def source(self, y: float, z: float) -> float:
        """Heat to be released per volume."""
        (_, _, g), (f, _, bend) = self.parts(z)
        conductivity = _CLOSEOUT_CONDUCTIVITY if z > self.bond else _CONDUCTIVITY
        return -conductivity * (g + (bend - self.wave ** 2 * f) * cos(self.wave * y))


def wall_section_errors(level: int, solver: ModuleType = channel_wall) -> dict[str, float]:
    """Error of the cell temperatures with ``level`` times 3, 2, 2, 4 and 1 cells."""
    chosen = _ChosenWall()
    channel, land, wall, height, closeout = 3 * level, 2 * level, 2 * level, 4 * level, level
    columns = [(0.5 * _WIDTH / channel * k, 0.5 * _WIDTH / channel * (k + 1)) for k in range(channel)] + [
        (0.5 * _WIDTH + 0.5 * (_PITCH - _WIDTH) / land * k, 0.5 * _WIDTH + 0.5 * (_PITCH - _WIDTH) / land * (k + 1))
        for k in range(land)]
    rows, low = [], 0.0
    for length, count in ((_THICKNESS, wall), (_HEIGHT, height), (_CLOSEOUT, closeout)):
        rows += [(low + length / count * k, low + length / count * (k + 1)) for k in range(count)]
        low += length
    top = wall + height
    cells = [(j, i) for j in range(top + closeout) for i in range(channel + land) if not wall <= j < top or i >= channel]
    solution: list[float] = []

    def surface(area: float, half: float, conductivity: float, film: str, y: float, z: float, outward: float) -> float:
        """Difference of the right-hand side between the fluid of the chosen solution and the one of the solver."""
        conductance = area / (half / conductivity + 1.0 / _FILMS[film])
        fluid = chosen.temperature(y, z) + conductivity * outward / _FILMS[film]
        imposed = _FLUIDS[film] + (_RADIATION / _FILMS["gas"] if film == "gas" else 0.0)
        return conductance * (fluid - imposed)

    def solve(diagonal: list[float], bands: list[list[float]], rhs: list[float]) -> list[float]:
        assert len(rhs) == len(cells)
        changed = []
        for (j, i), value in zip(cells, rhs):
            (left, right), (bottom, roof) = columns[i], rows[j]
            y, z, dy, dz = 0.5 * (left + right), 0.5 * (bottom + roof), right - left, roof - bottom
            conductivity = _CLOSEOUT_CONDUCTIVITY if j >= top else _CONDUCTIVITY
            value += _integral(lambda at, z=z: _integral(lambda up: chosen.source(at, up), bottom, roof),  # type: ignore[misc]  # noqa: B023
                               left, right)
            if j == 0:
                value += surface(dy, 0.5 * dz, conductivity, "gas", y, 0.0, -chosen.gradient(y, 0.0)[1])
            if j == wall - 1 and i < channel:
                value += surface(dy, 0.5 * dz, conductivity, "coolant", y, _THICKNESS, chosen.gradient(y, _THICKNESS)[1])
            if wall <= j < top and i == channel:
                value += surface(dz, 0.5 * dy, conductivity, "coolant", left, z, -chosen.gradient(left, z)[0])
            if j == top and i < channel:
                above = chosen.bond * (1.0 + 1e-15)
                value += surface(dy, 0.5 * dz, conductivity, "coolant", y, above, -chosen.gradient(y, above)[1])
            if j == top + closeout - 1:
                value += surface(dy, 0.5 * dz, conductivity, "outer", y, chosen.top, chosen.gradient(y, chosen.top)[1])
            changed.append(value)
        solution[:] = original(diagonal, bands, changed)
        return solution

    original = solver._banded_cholesky_solve
    with mock.patch.object(solver, "_banded_cholesky_solve", solve):
        solver.solve_channel_wall_section(
            pitch_m=_PITCH, channel_width_m=_WIDTH, channel_height_m=_HEIGHT, hot_wall_thickness_m=_THICKNESS,
            thermal_conductivity_w_m_k=_CONDUCTIVITY, gas_coefficient_w_m2_k=_FILMS["gas"],
            recovery_temperature_k=_FLUIDS["gas"], coolant_coefficient_w_m2_k=_FILMS["coolant"],
            coolant_temperature_k=_FLUIDS["coolant"], radiative_heat_flux_w_m2=_RADIATION,
            closeout_thickness_m=_CLOSEOUT, closeout_conductivity_w_m_k=_CLOSEOUT_CONDUCTIVITY,
            outer_coefficient_w_m2_k=_FILMS["outer"], outer_temperature_k=_FLUIDS["outer"],
            cells_channel=channel, cells_land=land, cells_wall=wall, cells_height=height, cells_closeout=closeout)
    square = area = largest = 0.0
    for (j, i), value in zip(cells, solution):
        (left, right), (bottom, roof) = columns[i], rows[j]
        error = value - chosen.temperature(0.5 * (left + right), 0.5 * (bottom + roof))
        size = (right - left) * (roof - bottom)
        square, area, largest = square + error * error * size, area + size, max(largest, abs(error))
    return {"root mean square temperature": sqrt(square / area) / 350.0, "largest temperature error": largest / 350.0}


# Cooling march -----------------------------------------------------------------------------------------------------------

_THROAT, _CHAMBER_RADIUS, _EXIT_RADIUS = 0.03, 0.055, 0.075
_CYLINDER, _CONVERGENT, _DIVERGENT = 0.10, pi / 6.0, pi / 12.0
_FLUX, _POWER = 2.0e7, 1.6
_COOLANT_FLOW, _INLET = 2.5, (120.0, 1.6e7)
_CHANNELS, _SIDE = 60, 1.4e-3


def _cooled_contour(intervals: int) -> BartzContour:
    """Cylinder and two cones with ``intervals`` pieces each. The Mach numbers only mark the side of the throat."""
    entrance = -(_CHAMBER_RADIUS - _THROAT) / tan_(_CONVERGENT)
    stations = [(entrance - _CYLINDER * (1.0 - k / intervals), _CHAMBER_RADIUS) for k in range(intervals)]
    stations += [(entrance * (1.0 - k / intervals), _CHAMBER_RADIUS + (_THROAT - _CHAMBER_RADIUS) * k / intervals)
                 for k in range(intervals)]
    stations += [((_EXIT_RADIUS - _THROAT) / tan_(_DIVERGENT) * k / intervals,
                  _THROAT + (_EXIT_RADIUS - _THROAT) * k / intervals) for k in range(intervals + 1)]
    return BartzContour(throat_radius_m=_THROAT, stations=tuple(
        BartzContourStation(x, r, (r / _THROAT) ** 2, 1.0 if r == _THROAT else (0.3 if x < 0.0 else 2.5))
        for x, r in stations))


def tan_(angle: float) -> float:
    """Tangent of a half angle of the contour."""
    return sin(angle) / cos(angle)


def _exact_heat() -> float:
    """``q = q_t (r_t/r)^1.6`` over the cylinder and both cones."""
    def cone(radius: float, angle: float) -> float:
        rest = 2.0 - _POWER
        return 2.0 * pi * _FLUX * _THROAT ** _POWER * (radius ** rest - _THROAT ** rest) / (rest * sin(angle))

    return (_FLUX * (_THROAT / _CHAMBER_RADIUS) ** _POWER * 2.0 * pi * _CHAMBER_RADIUS * _CYLINDER
            + cone(_CHAMBER_RADIUS, _CONVERGENT) + cone(_EXIT_RADIUS, _DIVERGENT))


@lru_cache(maxsize=4)
def _reference_pressure(steps: int = 200) -> float:
    """Outlet pressure of the coolant from Heun's method on ``p + G^2/rho``, written apart from the march."""
    fluid = reference_fluid("methane")
    flux = _COOLANT_FLOW / (_CHANNELS * _SIDE * _SIDE)
    temperature, pressure = _INLET
    state = fluid.state_tp(temperature, pressure)
    enthalpy, momentum = state.enthalpy_j_kg, pressure + flux * flux / state.density_kg_m3
    pieces = (((_EXIT_RADIUS, _THROAT), (_EXIT_RADIUS - _THROAT) / sin(_DIVERGENT)),
              ((_THROAT, _CHAMBER_RADIUS), (_CHAMBER_RADIUS - _THROAT) / sin(_CONVERGENT)),
              ((_CHAMBER_RADIUS, _CHAMBER_RADIUS), _CYLINDER))

    def settle(enthalpy: float, momentum: float) -> Any:
        nonlocal temperature, pressure
        for _ in range(100):
            found = fluid.state_tp(temperature, pressure)
            temperature -= (found.enthalpy_j_kg - enthalpy) / found.cp_j_kg_k
            updated = momentum - flux * flux / found.density_kg_m3
            if abs(updated - pressure) < 1e-10 * pressure and abs(found.enthalpy_j_kg - enthalpy) < 1e-4:
                return fluid.state_tp(temperature, updated)
            pressure = updated
        raise RuntimeError("the reference integration did not settle")

    def losses(state: Any, radius: float) -> tuple[float, float]:
        reynolds = flux * _SIDE / transport_from_state("methane", state).viscosity_pa_s
        friction = convection.chen_friction_factor(reynolds, 0.0).value
        return (_FLUX * (_THROAT / radius) ** _POWER * 2.0 * pi * radius / _COOLANT_FLOW,
                -friction / _SIDE * flux * flux / (2.0 * state.density_kg_m3))

    for (start, end), length in pieces:
        step = length / steps
        for k in range(steps):
            here, there = start + (end - start) * k / steps, start + (end - start) * (k + 1) / steps
            first = losses(settle(enthalpy, momentum), here)
            second = losses(settle(enthalpy + step * first[0], momentum + step * first[1]), there)
            enthalpy += 0.5 * step * (first[0] + second[0])
            momentum += 0.5 * step * (first[1] + second[1])
    settle(enthalpy, momentum)
    return pressure


def cooling_march_errors(intervals: int, solver: ModuleType = regen_chamber,
                         reference: float | None = None) -> dict[str, float]:
    """Errors of heat and coolant state for the chosen flux. ``reference`` is the outlet pressure."""
    recovery = 3500.0

    def chosen_flux(_gas: Any, *, throat_radius_m: float, area_ratio: float, mach: float,
                    wall_temperature_k: float) -> tuple[float, float]:
        flux = _FLUX * area_ratio ** (-0.5 * _POWER)
        return flux / max(recovery - wall_temperature_k, 1e-6), recovery

    gas = solver.HotGas(chamber_temperature_k=3500.0, chamber_pressure_pa=7.0e6, gamma=1.15,
                        specific_heat_j_kg_k=2300.0, viscosity_pa_s=1.0e-4, prandtl_number=0.6, characteristic_velocity_m_s=1800.0,
                        throat_radius_of_curvature_m=_THROAT)
    with mock.patch.object(solver, "bartz_coefficient", chosen_flux):
        result = solver.solve_regen_chamber(
            contour=_cooled_contour(intervals), gas=gas,
            channels=solver.CoolingChannels(_CHANNELS, _SIDE, _SIDE, 1.0e-3, roughness_m=0.0),
            coolant=solver.Coolant(fluid="methane", inlet_temperature_k=_INLET[0], inlet_pressure_pa=_INLET[1],
                                   mass_flow_kg_s=_COOLANT_FLOW),
            wall_material="grcop-84")
    fluid = reference_fluid("methane")
    rise = (fluid.state_tp(result.coolant_outlet_temperature_k, result.coolant_outlet_pressure_pa).enthalpy_j_kg
            - fluid.state_tp(*_INLET).enthalpy_j_kg)
    heat = _exact_heat()
    drop = _INLET[1] - (_reference_pressure() if reference is None else reference)
    return {"heat load": abs(result.total_heat_load_w / heat - 1.0),
            "enthalpy rise of the coolant": abs(rise * _COOLANT_FLOW / heat - 1.0),
            "pressure drop of the coolant": abs((_INLET[1] - result.coolant_outlet_pressure_pa) / drop - 1.0)}


# Layered chamber ---------------------------------------------------------------------------------------------------------

_RADIUS, _CHAMBER_LENGTH, _FACE_SOUND_SPEED = 0.10, 0.20, 500.0
_FIRST_TANGENTIAL = 1.8411837813406593


class _ChosenEnd:
    """Stands in for the nozzle: closes the chamber with the slope of the chosen mode, without mean flow."""

    minimum_growth_rate_s, mach_number = -1e9, 0.0

    def __init__(self, slope: float) -> None:
        self.slope = slope

    def potential_at_entrance(self, _s: complex, _eigenvalue: float) -> tuple[complex, complex]:
        return 1.0 + 0j, complex(self.slope)


def layered_chamber_errors(planes: int, profiles: ModuleType = gas_profile) -> dict[str, float]:
    """Error of the frequency of the trapped transverse mode with ``planes`` layers of gas."""
    k = _FIRST_TANGENTIAL / _RADIUS

    def volume(x: float) -> float:
        """Specific volume over that at the face; also the square of the ratio of the sound speeds."""
        return 1.0 + (k * x) ** 2 / 2.0 if k * x < 1e-3 else 2.0 * log(cosh(k * x)) / tanh(k * x) ** 2

    rows = 400
    places = [_CHAMBER_LENGTH * j / (rows - 1) for j in range(rows)]
    volumes = [volume(x) for x in places]
    flame = profiles.tabulated_flame(
        positions_m=places, burned_fractions=[j / (rows - 1) for j in range(rows)],
        densities_kg_m3=[10.0 / value for value in volumes],
        sound_speeds_m_s=[_FACE_SOUND_SPEED * sqrt(value) for value in volumes],
        velocities_m_s=[value * j / (rows - 1) for j, value in enumerate(volumes)], planes=planes)
    chamber = chamber_modes.AcousticChamber(
        radius_m=_RADIUS, length_m=_CHAMBER_LENGTH, sound_speed_m_s=_FACE_SOUND_SPEED * sqrt(volumes[-1]),
        density_kg_m3=10.0 / volumes[-1], gamma=1.2, nozzle=None, combustion=(), layers=())
    # The public class ties combustion and layers to a nozzle; this chamber has the first two and a chosen end.
    for name, value in (("combustion", flame.combustion), ("layers", flame.layers),
                        ("nozzle_flow", _ChosenEnd(-k * tanh(k * _CHAMBER_LENGTH)))):
        object.__setattr__(chamber, name, value)
    exact = sqrt(2.0) * _FACE_SOUND_SPEED * k / (2.0 * pi)
    modes = chamber_modes.chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=1.2 * exact)
    return {"frequency": min((abs(mode.frequency_hz / exact - 1.0) for mode in modes), default=1.0)}


class Study(NamedTuple):
    """One solver with its four grids and the order that its scheme promises."""

    errors: Callable[[int], dict[str, float]]
    grids: tuple[int, int, int, int]
    grid_name: str
    design_order: float


STUDIES = {
    "contour_flow": Study(contour_flow_errors, (8, 16, 32, 64), "cells over the radius", 2.0),
    "wall_section": Study(wall_section_errors, (1, 2, 4, 8), "times 5 cells across and 7 along the section", 2.0),
    "cooling_march": Study(cooling_march_errors, (5, 10, 20, 40), "intervals on each of three pieces", 1.0),
    "layered_chamber": Study(layered_chamber_errors, (10, 20, 40, 80), "planes of heat release", 2.0),
}

#: An observed order may lie this far below the order of the scheme.
MARGIN = 0.2


def run(name: str) -> dict[str, Any]:
    """Errors on all grids and the observed order between neighbours."""
    study = STUDIES[name]
    found = [study.errors(grid) for grid in study.grids]
    quantities = {}
    for quantity in found[0]:
        errors = [errors[quantity] for errors in found]
        orders = [log2(a / b) for a, b in pairwise(errors)]
        quantities[quantity] = {"errors": [float(f"{error:.3g}") for error in errors],
                                "orders": [round(order, 2) for order in orders],
                                "reached": orders[-1] >= study.design_order - MARGIN}
    answer = {"grids": list(study.grids), "grid": study.grid_name, "design_order": study.design_order,
              "quantities": quantities}
    if name == "cooling_march":
        answer["reference_outlet_pressure_pa"] = _reference_pressure()
    return answer


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("study", nargs="*", choices=[*STUDIES, []], default=[])
    parser.add_argument("--write", action="store_true", help=f"store the result in {OUTPUT.name}")
    arguments = parser.parse_args()
    results = {name: run(name) for name in arguments.study or STUDIES}
    print(json.dumps(results, indent=1))
    if arguments.write:
        OUTPUT.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
