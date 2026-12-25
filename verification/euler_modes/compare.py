"""Compare the library with the independent program on random chambers.

    PYTHONPATH=src python -m verification.euler_modes.compare --write

Fifty chambers are drawn: with uniform and with layered gas, with and without absorbers, with and without a
response of the flame. Each is solved for three Mach numbers, because the library drops terms of the order of the
squared Mach number. ``comparison.json`` holds the result.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from multiprocessing import Pool
from pathlib import Path
from typing import Any

from rocket_propulsion.acoustics.absorbers import AbsorberRing, CavityGas, QuarterWaveTube
from rocket_propulsion.acoustics.chamber_modes import (
    AcousticChamber,
    CombustionPlane,
    chamber_modes,
)
from rocket_propulsion.acoustics.combustion_response import (
    InjectionCoupledResponse,
    InjectionStream,
    SensitiveTimeLag,
)
from rocket_propulsion.acoustics.gas_profile import UnburnedGas, stratified_flame
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent

from .solver import Chamber, EulerModes, Nozzle, Slot, tube_clearing, tube_impedance

FOLDER = Path(__file__).resolve().parent
OUTPUT = FOLDER / "comparison.json"
#: Chambers of each kind: (layered gas, absorbers).
KINDS = ((False, False), (True, False), (False, True), (True, True))
CHAMBERS, SEED, MODES = 50, 20261224, 3
#: Factors on the contraction ratio; the Mach number falls almost as fast.
CONTRACTIONS = (1.0, 2.0, 4.0)
#: Burned gas and chamber radius in SI units. The results do not depend on them.
DENSITY, SPEED, RADIUS = 6.0, 1200.0, 0.1
CAVITY = {"density": 9.0, "sound_speed": 900.0, "gamma": 1.25, "viscosity": 5e-5, "prandtl": 0.7}


@dataclass(frozen=True)
class Tubes:
    """A ring of quarter-wave tubes: slot and tube in chamber radii."""

    begin: float
    end: float
    diameter: float
    length: float
    correction: float
    count: int


@dataclass(frozen=True)
class Case:
    """One chamber in chamber radii and burned-gas units; both programs are set up from it."""

    length: float
    gamma: float
    contraction: float
    angle: float
    throat_arc: float
    entrance_arc: float
    burned: tuple[tuple[float, float], ...]
    unburned: tuple[tuple[float, float, float], ...]
    tubes: tuple[Tubes, ...]
    index: float
    lag: float
    from_face: bool
    order: int


def draw(source: random.Random, layered: bool, absorbers: bool, answering: bool) -> Case:
    """A random chamber of one kind."""
    length = source.uniform(2.0, 5.0)
    order = source.choice((0, 1, 1, 2))
    tubes = []
    if absorbers:
        width = source.uniform(0.08, 0.25)
        begin = source.choice((0.0, source.uniform(0.3, 0.6) * length))
        frequency = source.uniform(0.85, 1.15) * {0: math.pi / length, 1: 1.84, 2: 3.05}[order]
        diameter = source.uniform(0.05, 0.9 * width)
        quarter = 0.5 * math.pi * CAVITY["sound_speed"] / SPEED / frequency
        most = min(40, int(2.0 * math.pi / (1.15 * diameter)))
        tubes.append(Tubes(begin, begin + width, diameter, 0.95 * quarter, 0.05 * quarter, source.randint(min(12, most), most)))
    burned: tuple[tuple[float, float], ...] = ((0.0, 1.0),)
    unburned: tuple[tuple[float, float, float], ...] = ()
    if layered or source.random() < 0.7:
        end = source.uniform(0.25, 0.9) * length
        inside = source.uniform(0.3, 0.7)
        points = [(0.0, 0.0), (inside * end, source.uniform(0.3, 0.8)), (end, 1.0)]
        for ring in tubes:  # no propellant burns inside a slot
            points = _spared(points, ring.begin, ring.end)
        burned = tuple(points)
    if layered:
        for _ in range(source.choice((1, 1, 2))):
            density = source.uniform(1.5, 8.0)
            unburned += ((source.uniform(0.04, 0.2), density, math.sqrt(source.uniform(0.5, 2.2) / density)),)
    index, lag = 0.0, 0.0
    if answering:
        index = source.uniform(0.2, 1.2)
        lag = source.uniform(0.2, 1.8) * math.pi / {0: math.pi / length, 1: 1.84, 2: 3.05}[order]
    return Case(length, source.uniform(1.12, 1.26), source.uniform(2.5, 5.0), source.uniform(20.0, 40.0), source.uniform(0.6, 1.5),
                source.uniform(0.5, 1.5), burned, unburned, tuple(tubes), index, lag, source.random() < 0.5, order)


def _spared(points: Sequence[tuple[float, float]], begin: float, end: float) -> list[tuple[float, float]]:
    """The burned share with a pause between two stations; what burned there burns behind it."""
    def share(z: float) -> float:
        for (z1, b1), (z2, b2) in itertools.pairwise(points):
            if z <= z2:
                return b1 + (z - z1) / (z2 - z1) * (b2 - b1)
        return 1.0

    if begin >= points[-1][0]:
        return list(points)
    stay = share(begin)
    after = [(z, b) for z, b in points if z > end + 1e-3 and b > stay + 1e-3]
    if not after:
        after = [(end + 0.3, 1.0)]
    return [*[(z, b) for z, b in points if z < begin - 1e-9], (begin, stay), (end, stay), *after]


def cases(seed: int = SEED) -> list[Case]:
    """The chambers of the comparison, or others with another seed."""
    source = random.Random(seed)
    return [draw(source, *KINDS[number % 4], answering=(number // 4) % 2 == 1) for number in range(CHAMBERS)]


# The library.

def window(case: Case) -> tuple[float, float]:
    """Lowest and highest angular frequency that is searched: up to the third axial order."""
    first = {0: math.pi / case.length, 1: 1.0, 2: 2.0}[case.order]
    return 0.4 * first, math.hypot({0: 0.0, 1: 1.85, 2: 3.06}[case.order], 3.2 * math.pi / case.length)


def library_chamber(case: Case, factor: float, planes: int, answering: bool = True) -> tuple[AcousticChamber, Any]:
    """The chamber of a case for the library, and the response of its flame."""
    throat = RADIUS / math.sqrt(case.contraction * factor)
    nozzle = conical_convergent(throat_radius_m=throat, contraction_ratio=case.contraction * factor, half_angle_deg=case.angle,
                                throat_curvature_ratio=case.throat_arc, entrance_curvature_ratio=case.entrance_arc)
    layers: tuple[Any, ...] = ()
    if len(case.burned) == 1:
        combustion: tuple[CombustionPlane, ...] = (CombustionPlane(0.0, 1.0),)
    else:
        flame = stratified_flame(
            burned_density_kg_m3=DENSITY, burned_sound_speed_m_s=SPEED, position_of=lambda b: RADIUS * _where(case.burned, b),
            unburned=[UnburnedGas(share, density * DENSITY, speed * SPEED) for share, density, speed in case.unburned], planes=planes)
        combustion, layers = flame.combustion, flame.layers
    gas = CavityGas(CAVITY["density"], CAVITY["sound_speed"], CAVITY["gamma"], CAVITY["viscosity"], CAVITY["prandtl"])
    rings = tuple(AbsorberRing(QuarterWaveTube(ring.diameter * RADIUS, ring.length * RADIUS, ring.correction * RADIUS, 0.0, gas),
                               ring.count, 0.5 * (ring.begin + ring.end) * RADIUS, (ring.end - ring.begin) * RADIUS)
                  for ring in case.tubes)
    chamber = AcousticChamber(RADIUS, case.length * RADIUS, SPEED, DENSITY, case.gamma, nozzle, combustion, absorbers=rings,
                              layers=layers)
    if not case.index or not answering:
        return chamber, None
    lag = case.lag * RADIUS / SPEED
    return chamber, (InjectionCoupledResponse((InjectionStream(lambda s: complex(case.index), lag),)) if case.from_face
                     else SensitiveTimeLag(case.index, lag))


def by_library(case: Case, factor: float, planes: int, answering: bool = True, wider: float = 1.0) -> dict[str, complex]:
    """Modes of the library in units of sound speed over radius."""
    chamber, response = library_chamber(case, factor, planes, answering)
    lowest, highest = window(case)
    unit = SPEED / RADIUS
    found = chamber_modes(chamber, tangential_order=case.order, minimum_frequency_hz=lowest / wider * unit / (2.0 * math.pi),
                          maximum_frequency_hz=highest * wider * unit / (2.0 * math.pi), response=response)
    return {mode.name: complex(mode.growth_rate_s, 2.0 * math.pi * mode.frequency_hz) / unit for mode in found}


def _where(points: Sequence[tuple[float, float]], share: float) -> float:
    """First station at which a share of the propellant has burned."""
    for (z1, b1), (z2, b2) in itertools.pairwise(points):
        if b2 > b1 and share <= b2:
            return z1 + (share - b1) / (b2 - b1) * (z2 - z1)
    return points[-1][0]


def extrapolated(case: Case, factor: float, answering: bool = True) -> dict[str, tuple[complex, float]]:
    """Modes for infinitely many planes of combustion, and the change that this last step brought."""
    if len(case.burned) == 1:
        return {name: (s, 0.0) for name, s in by_library(case, factor, 4, answering).items()}
    coarse, fine = (by_library(case, factor, planes, answering) for planes in (50, 100))
    return {name: (s + (s - coarse[name]) / 3.0, abs(s - coarse[name]) / 3.0 / abs(s)) for name, s in fine.items()
            if name in coarse}


# The independent program.

def by_euler(case: Case, factor: float, answering: bool = True, echo: bool = False) -> Chamber:
    """The chamber of a case for the independent program."""
    slots = []
    for ring in case.tubes:
        open_area = ring.count * 0.25 * math.pi * ring.diameter ** 2 / (2.0 * math.pi * (ring.end - ring.begin))

        tube = {"diameter": ring.diameter * RADIUS, "length": ring.length * RADIUS, "end": ring.correction * RADIUS, **CAVITY}

        def admittance(s: complex, tube: dict[str, float] = tube, open_area: float = open_area) -> complex:
            return open_area * DENSITY * SPEED / tube_impedance(s * SPEED / RADIUS, **tube)

        def clearing(s: complex, tube: dict[str, float] = tube) -> complex:
            return tube_clearing(s * SPEED / RADIUS, **tube)

        slots.append(Slot(ring.begin, ring.end, admittance, clearing=clearing))
    answer: Callable[[complex], complex] | None = None
    if case.index and answering:
        answer = ((lambda s: -case.index * complex(math.e) ** (-s * case.lag)) if case.from_face
                  else (lambda s: case.index * (1.0 - complex(math.e) ** (-s * case.lag))))
    return Chamber(case.length, case.gamma, Nozzle(case.contraction * factor, case.angle, case.throat_arc, case.entrance_arc),
                   case.burned, case.unburned, tuple(slots), None if case.from_face else answer, answer if case.from_face else None,
                   echo=echo)


def grids(case: Case) -> tuple[tuple[float, int], tuple[float, int]]:
    """Refinement and number of radial functions: the solution, and the one that shows its error."""
    return ((1.0, 14), (0.7, 11)) if case.tubes else ((1.5, 9), (1.0, 9))


def follow(case: Case, factor: float, start: complex, grid: tuple[float, int], answering: bool = True, echo: bool = False,
           radial: int = 0) -> complex:
    """Mode of the independent program next to a value."""
    problem = EulerModes(by_euler(case, factor, answering, echo), case.order, start, refinement=grid[0], functions=grid[1],
                         radial=radial)
    return problem.mode(start)


def counted(case: Case, factor: float) -> dict[str, Any]:
    """Number of growing and of slowly decaying modes in the window by both programs.

    A mode that decays fast while the gas flows through the chamber is left out: in the Euler equations a drifting
    wave then grows downstream so much that its weak sound closes a loop of its own.
    """
    lowest, highest = window(case)
    refinement, functions = grids(case)[1]
    problems = [EulerModes(by_euler(case, factor), case.order, complex(0.0, 0.5 * (lowest + highest)), refinement=refinement,
                           functions=functions, radial=radial) for radial in range(1 if case.tubes else 2)]
    found = list(by_library(case, factor, 100, wider=1.3).values())
    edges = [-2.0 / problems[0].residence_time(), lowest, 0.1 * highest, highest]
    for place, away in ((0, 1.0), (1, -1.0), (2, 1.0), (3, 1.0)):  # an edge next to a mode is moved
        while any(abs((s.real if place % 2 == 0 else s.imag) - edges[place]) < (2e-3 if place == 0 else 0.01) * highest
                  for s in found):
            edges[place] += (5e-4 if place == 0 else 4e-3) * away * highest
    inside = [s for s in found if edges[0] < s.real < edges[2] and edges[1] < s.imag < edges[3]]
    total = sum(problem.count(complex(edges[0], edges[1]), complex(edges[2], edges[3])) for problem in problems)
    return {"window": edges, "library": len(inside), "euler": total}


def radial_of(name: str) -> int:
    """Radial order in the name of a mode: ``1T2R`` has 2."""
    head = name.split("-")[0]
    return int(head[head.index("R") - 1]) if "R" in head else 0


def solve(number: int, seed: int = SEED) -> dict[str, Any]:
    """Both programs for one chamber and all Mach numbers."""
    case = cases(seed)[number]
    rows = []
    for factor in CONTRACTIONS:
        found = extrapolated(case, factor)
        # What a growth rate near zero is compared with: the damping of the same mode without an answer of the flame.
        passive = by_library(case, factor, 50, answering=False) if case.index else {}
        mach = EulerModes(by_euler(case, factor), case.order, 1j).mach
        for name, (library, planes) in list(found.items())[:MODES]:
            radial = radial_of(name)
            euler = follow(case, factor, library, grids(case)[0], radial=radial)
            coarse = follow(case, factor, euler, grids(case)[1], radial=radial)
            row = {"mode": name, "mach": mach, "library": _pair(library), "euler": _pair(euler),
                   "error_of_the_planes": planes, "error_of_the_reference": float(abs(coarse - euler) / abs(euler))}
            if name in passive:
                row["damping"] = abs(passive[name].real)
            if not case.tubes:
                row["with_echo"] = _echo(case, factor, euler, radial)
            rows.append(row)
    return {"number": number, "layered": bool(case.unburned), "absorbers": bool(case.tubes),
            "spread_combustion": len(case.burned) > 1, "answer": ("face" if case.from_face else "local") if case.index else "none",
            "order": case.order, "count": counted(case, 2.0), "rows": rows}


def _echo(case: Case, factor: float, start: complex, radial: int) -> list[float] | None:
    """The mode when vorticity and entropy make sound in the nozzle; None if it cannot be followed."""
    try:
        found = follow(case, factor, start, grids(case)[1], echo=True, radial=radial)
    except ArithmeticError:
        return None
    return _pair(found)


def _pair(value: complex) -> list[float]:
    return [float(value.real), float(value.imag)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help=f"store the numbers in {OUTPUT.name}")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--chambers", type=int, default=CHAMBERS)
    arguments = parser.parse_args()
    found = []
    with Pool(2) as pool:
        for item in pool.imap(solve, range(arguments.chambers)):
            found.append(item)
            print(f"chamber {item['number']} done", flush=True)
    if arguments.write:
        text = json.dumps({"seed": SEED, "chambers": found}, indent=1) + "\n"
        arguments.output.write_text(text, encoding="utf-8", newline="\n")
    for chamber in found:
        for row in chamber["rows"]:
            one, two = complex(*row["library"]), complex(*row["euler"])
            print(chamber["number"], "layered" if chamber["layered"] else "uniform", "tubes" if chamber["absorbers"] else "-",
                  chamber["answer"], row["mode"], f"M={row['mach']:.3f}", f"{two:.5f}", f"df={100 * (one.imag / two.imag - 1):+.3f}%",
                  f"da={one.real - two.real:+.2e}", f"{100 * (one.real / two.real - 1):+.2f}%", f"planes {row['error_of_the_planes']:.0e}",
                  f"ref {row['error_of_the_reference']:.0e}")


if __name__ == "__main__":
    main()
