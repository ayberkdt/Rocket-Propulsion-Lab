"""The normal shock inside a nozzle, from two other directions.

The library looks for the area at which a shock gives the wanted pressure at the exit. Here the same state comes from

* closed-form relations that start at the exit: mass flow and pressure there give its Mach number from a quadratic equation, the lost
  total pressure gives the strength of the shock, and that gives the area where it stands;
* the unsteady Euler equations of a slender nozzle, marched until nothing changes. They know no shock relation: the shock appears by itself.
"""

from __future__ import annotations

import unittest

import pytest

from rocket_propulsion.compressible import calculate_off_design_nozzle, nozzle_regime_thresholds

mpmath = pytest.importorskip("mpmath")
np = pytest.importorskip("numpy")


def from_the_exit(area_ratio: float, gamma: float, pressure_ratio: float) -> dict[str, float]:
    """Shock in a nozzle whose exit pressure is ``pressure_ratio`` of the chamber pressure, with forty digits."""
    with mpmath.workdps(40):
        g, ratio, area = mpmath.mpf(gamma), mpmath.mpf(pressure_ratio), mpmath.mpf(area_ratio)
        # The flow through the throat fixes p A sqrt(M^2 (1 + (g-1)/2 M^2)) at the exit, whatever happened in between.
        flow = (2 / (g + 1)) ** ((g + 1) / (2 * (g - 1))) / (ratio * area)
        exit_mach = mpmath.sqrt((mpmath.sqrt(1 + 2 * (g - 1) * flow ** 2) - 1) / (g - 1))
        loss = ratio * (1 + (g - 1) / 2 * exit_mach ** 2) ** (g / (g - 1))

        def total(mach: mpmath.mpf) -> mpmath.mpf:
            """Total pressure behind a normal shock over that in front of it."""
            return (((g + 1) * mach ** 2 / ((g - 1) * mach ** 2 + 2)) ** (g / (g - 1))
                    * ((g + 1) / (2 * g * mach ** 2 - (g - 1))) ** (1 / (g - 1)))

        low, high = mpmath.mpf(1), mpmath.mpf(60)
        for _ in range(140):
            before = (low + high) / 2
            low, high = (before, high) if total(before) > loss else (low, before)
        behind = mpmath.sqrt((1 + (g - 1) / 2 * before ** 2) / (g * before ** 2 - (g - 1) / 2))
        place = (2 / (g + 1) * (1 + (g - 1) / 2 * before ** 2)) ** ((g + 1) / (2 * (g - 1))) / before
        return {"area_ratio": float(place), "upstream_mach": float(before), "downstream_mach": float(behind), "exit_mach": float(exit_mach),
                "stagnation_pressure_ratio": float(loss)}


def marched(area_ratio: float, gamma: float, pressure_ratio: float, cells: int = 300, steps: int = 6000) -> tuple[float, float, float]:
    """Area at which the flow turns subsonic, the change of area over one cell there, and the Mach number at the exit.

    Finite volumes with limited slopes and the flux of Harten, Lax and van Leer, two stages for each step and a step of its own for each cell. Pressure
    and density of the chamber are one, and so is the area of the throat, which lies at a quarter of the length.
    """
    edges = np.linspace(0.0, 1.0, cells + 1)

    def area(x):
        return np.where(x < 0.25, 1.0 + 2.0 * (1.0 - 4.0 * x) ** 2, 1.0 + (area_ratio - 1.0) * ((x - 0.25) / 0.75) ** 2)

    middle, width = 0.5 * (edges[1:] + edges[:-1]), 1.0 / cells
    face = area(edges)
    volume = np.diff(edges) * (face[1:] + face[:-1]) / 2.0
    pressure = np.where(middle < 0.8, 1.0 - 0.9 * middle, pressure_ratio)
    state = np.array([pressure ** (1.0 / gamma), np.full(cells, 0.5), pressure])  # density, velocity, pressure

    def conserved(primitive):
        density, speed, force = primitive
        return np.array([density, density * speed, force / (gamma - 1.0) + 0.5 * density * speed ** 2])

    def change(primitive):
        density, speed, force = primitive
        # Chamber: total pressure and temperature with the speed of the first cell. Exit: the outer pressure.
        heat = 1.0 - 0.5 * (gamma - 1.0) / gamma * speed[0] ** 2
        inlet = np.array([heat ** (1.0 / (gamma - 1.0)), speed[0], heat ** (gamma / (gamma - 1.0))])
        outlet = np.array([density[-1], speed[-1], pressure_ratio])
        wide = np.column_stack([inlet, inlet, primitive, outlet, outlet])
        steps_between = np.diff(wide, axis=1)
        before, after = steps_between[:, :-1], steps_between[:, 1:]
        slope = np.where(before * after > 0.0, np.where(np.abs(before) < np.abs(after), before, after), 0.0)
        left, right = wide[:, 1:-2] + 0.5 * slope[:, :-1], wide[:, 2:-1] - 0.5 * slope[:, 1:]
        sound_left, sound_right = (np.sqrt(gamma * side[2] / side[0]) for side in (left, right))
        slowest = np.minimum(np.minimum(left[1] - sound_left, right[1] - sound_right), 0.0)
        fastest = np.maximum(np.maximum(left[1] + sound_left, right[1] + sound_right), 0.0)

        def flux(side):
            total = conserved(side)
            return total * side[1] + np.array([np.zeros(cells + 1), side[2], side[2] * side[1]])

        through = (fastest * flux(left) - slowest * flux(right) + slowest * fastest * (conserved(right) - conserved(left))) / (fastest - slowest)
        gained = -np.diff(through * face, axis=1)
        gained[1] += force * np.diff(face)
        return gained / volume, 0.45 * width / (np.abs(speed) + np.sqrt(gamma * force / density))

    def primitive_of(total):
        speed = total[1] / total[0]
        return np.array([total[0], speed, np.maximum((gamma - 1.0) * (total[2] - 0.5 * total[1] * speed), 1e-6)])

    for _ in range(steps):
        total = conserved(state)
        rate, step = change(state)
        halfway = primitive_of(total + step * rate)
        state = primitive_of(0.5 * (total + conserved(halfway) + step * change(halfway)[0]))
    mach = state[1] / np.sqrt(gamma * state[2] / state[0])
    last = int(np.flatnonzero(mach > 1.0)[-1])
    place = middle[last] + width * (mach[last] - 1.0) / (mach[last] - mach[last + 1])
    return float(area(place)), float(area(place + width) - area(place)), float(mach[-1])


CHAMBER = {"chamber_pressure_pa": 7e6, "chamber_temperature_k": 3500.0, "throat_area_m2": 0.01, "gas_constant_j_kg_k": 355.0}


class InternalShock(unittest.TestCase):

    def solve(self, area_ratio: float, gamma: float, share: float):
        """Between a shock at the throat (0) and one at the exit (1)."""
        ends = nozzle_regime_thresholds(chamber_pressure_pa=7e6, area_ratio=area_ratio, gamma=gamma)
        back = (1.0 - share) * ends.just_choked_back_pressure_pa + share * ends.shock_at_exit_back_pressure_pa
        found = calculate_off_design_nozzle(**CHAMBER, area_ratio=area_ratio, gamma=gamma, ambient_pressure_pa=back)
        self.assertEqual(found.regime, "internal-normal-shock")
        return found.shock, back / 7e6

    @pytest.mark.ykn_claim("rpl.nozzle_off_design#internal_shock", scope={"case": {"set": ["closed-form relations"]}},
                           oracle={"kind": "exact_solution", "revision": "relations that start at the exit, with forty digits"})
    def test_relations_that_start_at_the_exit(self) -> None:
        for gamma in (1.12, 1.22, 1.4, 5.0 / 3.0):
            for area_ratio in (1.5, 6.0, 40.0):
                for share in (0.03, 0.5, 0.97):
                    shock, back = self.solve(area_ratio, gamma, share)
                    expected = from_the_exit(area_ratio, gamma, back)
                    found = {"area_ratio": shock.area_ratio, "upstream_mach": shock.upstream_mach, "downstream_mach": shock.downstream_mach,
                             "exit_mach": shock.downstream_exit_mach, "stagnation_pressure_ratio": shock.stagnation_pressure_ratio}
                    for name, value in expected.items():
                        with self.subTest(gamma=gamma, area_ratio=area_ratio, share=share, name=name):
                            self.assertAlmostEqual(found[name] / value, 1.0, delta=1e-8)

    @pytest.mark.ykn_claim("rpl.nozzle_off_design#internal_shock", scope={"case": {"set": ["unsteady Euler equations on 300 cells"]}},
                           oracle={"kind": "independent_implementation", "revision": "unsteady Euler equations of a slender nozzle on 300 cells"})
    def test_the_euler_equations_put_it_at_the_same_place(self) -> None:
        for gamma, area_ratio, share in ((1.4, 3.0, 0.4), (1.22, 6.0, 0.6)):
            with self.subTest(gamma=gamma, area_ratio=area_ratio):
                shock, back = self.solve(area_ratio, gamma, share)
                place, cell, exit_mach = marched(area_ratio, gamma, back)
                self.assertLess(abs(place - shock.area_ratio), 1.5 * cell)
                self.assertAlmostEqual(exit_mach / shock.downstream_exit_mach, 1.0, delta=0.01)


if __name__ == "__main__":
    unittest.main()
