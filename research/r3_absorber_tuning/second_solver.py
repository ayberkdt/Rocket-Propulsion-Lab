"""The limits of stability that the study rests on, tried with the independent solver of the linearised Euler equations.

    PYTHONPATH=src python -m research.r3_absorber_tuning.second_solver [--engines N]

For an engine with locked streams the library gives the smallest interaction index and its time lag. With both, the
second program has to find a mode that neither grows nor decays. The chamber, the flow and the slot are calculated by
:mod:`verification.euler_modes.solver`; the impedance of the tubes, which has checks of its own, is that of the library.
"""

from __future__ import annotations

import argparse
import cmath
import json
import math
from multiprocessing import Pool
from typing import Any

from rocket_propulsion.acoustics.chamber_modes import AcousticChamber, chamber_modes, neutral_curve
from verification.euler_modes.solver import Chamber, EulerModes, Nozzle, Slot

from .engines import POINTS, SPAN, Drawn, Engine, engines, first_tangential
from .study import RESULT, SEED, declaration


def in_units(engine: Engine, chamber: AcousticChamber, stretch: float, index: float, lag_s: float, frequency_hz: float) -> Chamber:
    """The chamber for the second program: lengths in chamber radii, speeds in those of the burned gas."""
    radius, speed = engine.radius, engine.speed
    slots = []
    for ring in chamber.absorbers:
        velocity = ring.absorber.velocity_amplitude(frequency_hz, chamber.absorber_pressure_amplitude_pa)
        width = ring.slot_width_m / radius
        begin = ring.axial_position_m / radius - 0.5 * width
        share = ring.count * ring.absorber.aperture_area_m2 / (2.0 * math.pi * radius * ring.slot_width_m)

        def admittance(s: complex, ring: Any = ring, share: float = share, velocity: float = velocity) -> complex:
            return complex(share * engine.density * speed / ring.absorber.impedance(s * speed / radius, velocity))

        slots.append(Slot(max(begin, 0.0), begin + width, admittance))
    delay = lag_s * speed / radius
    unburned = ((1.0 / (1.0 + engine.drawn.mixture_ratio), engine.fuel.density_kg_m3 / engine.density, engine.fuel.sound_speed_m_s / speed),)
    return Chamber(engine.length / radius, engine.gamma, Nozzle(engine.drawn.contraction_ratio, 30.0, 1.0, 0.8),
                   ((engine.slot / radius, 0.0), (stretch * engine.flame / radius, 1.0)), unburned, tuple(slots),
                   lambda s: index * (1.0 - cmath.exp(-s * delay)))


def limit(job: tuple[Drawn, float, float | None]) -> dict[str, Any]:
    """Growth rate of the second program at the limit that the library gives, over the damping of the bare mode."""
    drawn, stretch, tuning = job
    engine = Engine(drawn)
    bare = engine.chamber("locked", stretch)
    near = first_tangential(bare)
    damping = -chamber_modes(bare, tangential_order=1, maximum_frequency_hz=1.05 * near)[0].growth_rate_s
    nominal = first_tangential(engine.chamber("locked", 1.0))
    chamber = bare if tuning is None else engine.with_tubes(bare, tuning * nominal)
    curves = [neutral_curve(chamber, mode, points=POINTS, relative_span=SPAN) for mode in
              chamber_modes(chamber, tangential_order=1, minimum_frequency_hz=0.55 * near, maximum_frequency_hz=1.35 * near)]
    lowest = min((curve for curve in curves if curve.minimum_interaction_index is not None), key=lambda curve: curve.minimum_interaction_index or math.inf)
    index, lag, frequency = lowest.minimum_interaction_index, lowest.critical_time_lag_s, lowest.critical_frequency_hz
    assert index is not None and lag is not None and frequency is not None
    unit = engine.speed / engine.radius
    start = 2j * math.pi * frequency / unit
    found = EulerModes(in_units(engine, chamber, stretch, index, lag, frequency), 1, start, functions=14).mode(start) * unit
    return {"flame": stretch, "tuning": tuning, "index": index, "frequency_hz": frequency, "damping_of_the_bare_mode_1_s": damping,
            "growth_rate_1_s": found.real, "frequency_of_the_second_program_hz": found.imag / (2.0 * math.pi),
            "growth_over_damping": found.real / damping}


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--engines", type=int, default=5)
    arguments = parser.parse_args()
    lengths = declaration()["calculation"]["flame_lengths"]
    jobs = [(drawn, stretch, tuning) for drawn in engines(arguments.engines, SEED) for stretch in (lengths[0], 1.0, lengths[-1])
            for tuning in (None, 1.0, 1.14)]
    with Pool() as pool:
        rows = pool.map(limit, jobs, chunksize=1)
    print(json.dumps({"largest": max(abs(row["growth_over_damping"]) for row in rows), "rows": rows}, indent=1))
    if RESULT.exists():
        stored = json.loads(RESULT.read_text("utf-8"))
        stored["second_solver"] = {"limits": len(rows), "largest_growth_over_damping": max(abs(row["growth_over_damping"]) for row in rows), "rows": rows}
        RESULT.write_text(json.dumps(stored, indent=1) + "\n", "utf-8")


if __name__ == "__main__":
    main()
