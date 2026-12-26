"""Pogo model against the worked example of its report, a second calculation and energy arguments.

* the printed table of NASA TN D-5394, as far as it agrees with its own inputs;
* eigenvalues of the same system in the time domain, with the feed line cut into cells and extrapolated to none (SciPy);
* closed-form roots of simple systems, among them the instability that a mass flow gain factor causes;
* passive systems, whose oscillations cannot grow.
"""

from __future__ import annotations

import cmath
import itertools
import json
import math
import random
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import numpy as np
import pytest
from scipy.linalg import eig

from rocket_propulsion.acoustics.pogo import (
    Accumulator,
    FeedSystem,
    PogoMode,
    PogoSystem,
    StructuralMode,
    circle_of_feedback,
    critical_damping,
    duct_area_for_flow,
    feed_feedback,
    gas_accumulator,
    neutral_damping_factor,
    pogo_modes,
    pogo_notes,
    structural_area,
    thrust_response,
)
from rocket_propulsion.core.errors import DomainError, InputError

REPORT = json.loads((Path(__file__).parent / "reference_data" / "pogo_lewis_1969.json").read_text("utf-8"))
NAMES = ("oxygen", "fuel")


def vehicle(k: int, damping: float = 0.015) -> PogoSystem:
    """The vehicle of the report at one of its five times, in inch, pound force and second."""
    feeds = []
    for name in NAMES:
        fixed, table = REPORT["fixed"][name], REPORT[name]
        feeds.append(FeedSystem(name, fixed["density"], fixed["line_area"], fixed["line_length"], fixed["sound_speed"],
                                table["liquid_level"][k], table["pump_gain"][k], fixed["resistance"], fixed["inertance"],
                                table["cavitation_compliance"][k], fixed["chamber_partial_resistance"]))
    structure = REPORT["structure"]
    mode = StructuralMode(structure["angular_frequency"][k], structure["modal_mass"][k], damping, (1.0, 1.0),
                          tuple(REPORT[name]["liquid_mode_factor"][k] for name in NAMES))
    return PogoSystem((mode,), tuple(feeds), 285.0, 0.0025)


def cells(system: PogoSystem, count: int) -> np.ndarray:
    """Eigenvalues of ``E dy/dt = A y`` with every feed line cut into cells."""
    return oscillations(system, count)[0]


def oscillations(system: PogoSystem, count: int) -> tuple[np.ndarray, list[dict[tuple, complex]]]:
    """Eigenvalues of ``E dy/dt = A y`` with every feed line cut into cells, and the amplitudes of each.

    Unknowns are velocity and displacement of the structure, flows between and pressures in the cells, suction pressures,
    pump flows, flows into and volumes in the accumulators, and the chamber pressure. Nothing is eliminated.
    """
    names: list[tuple] = [(kind, k) for k in range(len(system.modes)) for kind in "vx"]
    lengths = [count if feed.sound_speed_m_s else 0 for feed in system.feeds]
    for j, feed in enumerate(system.feeds):
        names += [("Q", j, i) for i in range(lengths[j] + 1)] + [("p", j, i) for i in range(1, lengths[j] + 1)]
        names += [("s", j), ("pump", j)] + [(kind, j, a) for a in range(len(feed.accumulators)) for kind in "qw"]
    at = {name: place for place, name in enumerate([*names, ("chamber",)])}
    e, a = np.zeros((len(at), len(at))), np.zeros((len(at), len(at)))
    chamber = at["chamber",]
    e[chamber, chamber], a[chamber, chamber] = system.chamber_time_constant_s, -1.0
    for k, mode in enumerate(system.modes):
        row, place = at["v", k], at["x", k]
        mass, omega = mode.modal_mass_kg, mode.angular_frequency_rad_s
        e[row, row], a[row, place], a[row, row] = mass, -mass * omega**2, -2.0 * mode.damping_ratio * omega * mass
        a[row, chamber] = system.thrust_per_pressure_m2
        e[place, place] = a[place, row] = 1.0
        for j, feed in enumerate(system.feeds):
            a[row, at["s", j]] = -feed.line_area_m2 * mode.pump_shapes[j]
            # The liquid that leaves the tank takes its momentum along, and the tank feels it.
            e[row, at["Q", j, 0]] = -feed.density_kg_m3 * feed.liquid_level_m * mode.liquid_shapes[j]
    for j, feed in enumerate(system.feeds):
        n, rho, area = lengths[j], feed.density_kg_m3, feed.line_area_m2
        step = feed.line_length_m / max(n, 1)
        for i in range(n + 1):
            row = at["Q", j, i]
            e[row, row] = rho * step / area * (0.5 if n and i in (0, n) else 1.0)
            if i > 0:
                a[row, at["p", j, i]] = 1.0
            a[row, at["p", j, i + 1] if i < n else at["s", j]] = -1.0
        for k, mode in enumerate(system.modes):
            e[at["Q", j, 0], at["v", k]] -= rho * feed.liquid_level_m * mode.liquid_shapes[j]
        for i in range(1, n + 1):
            row = at["p", j, i]
            e[row, row] = area * step / (rho * feed.sound_speed_m_s**2)
            a[row, at["Q", j, i - 1]], a[row, at["Q", j, i]] = 1.0, -1.0
        suction, pump = at["s", j], at["pump", j]
        entering = {at["Q", j, n]: 1.0, **{at["v", k]: area * mode.pump_shapes[j] for k, mode in enumerate(system.modes)},
                    **{at["q", j, i]: -1.0 for i in range(len(feed.accumulators))}}
        e[suction, suction], a[suction, pump] = feed.cavitation_compliance_m3_pa, -1.0
        for column, value in entering.items():
            a[suction, column], e[suction, column] = value, feed.mass_flow_gain_s * value
        e[pump, pump], a[pump, suction] = feed.inertance_kg_m4, feed.pump_gain
        a[pump, pump], a[pump, chamber] = -feed.resistance_pa_s_m3, -1.0
        a[chamber, pump] = feed.chamber_resistance_pa_s_m3
        for i, item in enumerate(feed.accumulators):
            flow, volume = at["q", j, i], at["w", j, i]
            e[flow, flow], a[flow, suction] = item.inertance_kg_m4, 1.0
            a[flow, volume], a[flow, flow] = -1.0 / item.compliance_m3_pa, -item.resistance_pa_s_m3
            e[volume, volume] = a[volume, flow] = 1.0
    for axis in (1, 0):  # rows, then columns near one at 100 rad/s
        largest = np.maximum(100.0 * np.abs(e).max(axis), np.abs(a).max(axis))
        shape = (-1, 1) if axis == 1 else (1, -1)
        e, a = e / largest.reshape(shape), a / largest.reshape(shape)
    values, vectors = eig(a, e)
    finite = np.isfinite(values)
    return values[finite], [{name: column[place] / largest[place] for name, place in at.items()} for column in vectors.T[finite]]


def energies(system: PogoSystem, count: int, amplitude: dict[tuple, complex]) -> tuple[float, float]:
    """Mean energy of the structure and of everything in the feed systems for one oscillation, element by element."""
    structure = sum(0.5 * mode.modal_mass_kg * (abs(amplitude["v", k]) ** 2 + (mode.angular_frequency_rad_s * abs(amplitude["x", k])) ** 2)
                    for k, mode in enumerate(system.modes))
    feeds = 0.0
    for j, feed in enumerate(system.feeds):
        n = count if feed.sound_speed_m_s else 0
        step, area = feed.line_length_m / max(n, 1), feed.line_area_m2
        feeds += sum(0.5 * feed.density_kg_m3 * step / area * (0.5 if n and i in (0, n) else 1.0) * abs(amplitude["Q", j, i]) ** 2 for i in range(n + 1))
        feeds += sum(0.5 * area * step / (feed.density_kg_m3 * feed.sound_speed_m_s**2) * abs(amplitude["p", j, i]) ** 2 for i in range(1, n + 1))
        feeds += 0.5 * (feed.inertance_kg_m4 * abs(amplitude["pump", j]) ** 2 + feed.cavitation_compliance_m3_pa * abs(amplitude["s", j]) ** 2)
        for i, item in enumerate(feed.accumulators):
            feeds += 0.5 * (item.inertance_kg_m4 * abs(amplitude["q", j, i]) ** 2 + abs(amplitude["w", j, i]) ** 2 / item.compliance_m3_pa)
    return structure, feeds


def anything(chance: random.Random) -> PogoSystem:
    """A vehicle with one to three modes, one or two feed systems and up to two accumulators in each."""
    between = chance.uniform

    def branch() -> Accumulator:
        return Accumulator(10 ** between(-9, -6.5), 10 ** between(3, 5.5) if chance.random() < 0.6 else 0.0,
                           10 ** between(4, 7) if chance.random() < 0.6 else 0.0)

    feeds = tuple(FeedSystem(
        f"feed {j}", chance.choice((70.0, 800.0, 1140.0)), 10 ** between(-2.3, -0.8), between(0.5, 15.0),
        chance.choice((None, between(300.0, 1200.0))), between(0.0, 12.0), between(1.0, 5.0), 10 ** between(5, 7.5),
        10 ** between(3, 5), 10 ** between(-9, -6.5), 10 ** between(5, 7.5), chance.choice((0.0, between(-0.003, 0.006))),
        tuple(branch() for _ in range(chance.choice((0, 1, 2))))) for j in range(chance.choice((1, 2))))
    modes = tuple(StructuralMode(between(30.0, 200.0), 10 ** between(2.5, 5.5), between(0.0, 0.02),
                                 tuple(between(-1.5, 1.5) for _ in feeds), tuple(between(-1.5, 1.5) for _ in feeds))
                  for _ in range(chance.choice((1, 2, 3))))
    return PogoSystem(modes, feeds, 10 ** between(-1.5, 0.0), between(0.0, 0.006))


#: Line of 4 m with a pump that passes no flow: the suction pressure rings alone. Its inertance is 1e5 kg/m4.
FEED = FeedSystem("oxygen", 1000.0, 0.04, 4.0, None, 0.0, 1.0, 1.0e14, 0.0, 4.0e-9, 0.0)
HEAVY = StructuralMode(60.0, 1.0e12, 0.01, (0.0,), (0.0,))


class Report(unittest.TestCase):
    """Table II of NASA TN D-5394. Its misprints are listed in the data file."""

    def rows(self, name: str, k: int):
        area = None if name == "oxygen" else REPORT["results"]["fuel"]["area"][k]
        return feed_feedback(vehicle(k), NAMES.index(name), structural_area_m2=area)

    @pytest.mark.ykn_claim("rpl.pogo#report", scope={"case": {"set": ["columns at 0 and 80 s"]}}, oracle={"kind": "hand_derivation", "revision": "NASA TN D-5394, Table II"})
    def test_whole_columns(self):
        """At 0 and 80 s the table is free of contradictions: every number, to the last digit or 2 %."""
        fields = {"area": ("structural_area_m2", 0.5), "effective_resistance": ("effective_resistance_pa_s_m3", 5e-4),
                  "effective_reactance": ("effective_reactance_pa_s_m3", 5e-4), "scale_factor": ("scale", 5e-5),
                  "amplitude": ("amplitude", 0.01), "phase_deg": ("phase_deg", 0.4), "xi_max": ("largest_feedback", 1e-5),
                  "xi_min": ("smallest_feedback", 1e-5), "susceptance": ("susceptance_m3_pa_s", 0.5),
                  "detuning_deg": ("detuning_deg", 0.1), "xi": ("feedback", 1e-5)}
        for name in NAMES:
            for k in (0, 2):
                found = self.rows(name, k)
                for column, (field, last_digit) in fields.items():
                    printed, value = REPORT["results"][name][column][k], getattr(found, field)
                    with self.subTest(name=name, time=REPORT["times_s"][k], column=column):
                        self.assertAlmostEqual(value, printed, delta=max(last_digit, 0.02 * abs(printed)))

    def test_impedances_at_all_times(self):
        for name in NAMES:
            for k in range(5):
                found, printed = self.rows(name, k), REPORT["results"][name]
                with self.subTest(name=name, k=k):
                    self.assertAlmostEqual(found.structural_area_m2, printed["area"][k], delta=0.51)
                    self.assertAlmostEqual(found.effective_resistance_pa_s_m3, printed["effective_resistance"][k], delta=6e-4)
                    self.assertAlmostEqual(found.effective_reactance_pa_s_m3, printed["effective_reactance"][k], delta=7e-4)
                    if (name, k) != ("oxygen", 4):
                        self.assertAlmostEqual(found.susceptance_m3_pa_s, printed["susceptance"][k], delta=0.5)
                        self.assertAlmostEqual(found.detuning_deg, printed["detuning_deg"][k], delta=4.0)

    @pytest.mark.ykn_claim("rpl.pogo#report", scope={"case": {"set": ["contradictions of the table"]}}, oracle={"kind": "hand_derivation", "revision": "equations of the report with its printed inputs"})
    def test_the_named_contradictions_are_real(self):
        """The printed inputs, put into the printed equations by hand, do not give the printed results."""
        structure, results = REPORT["structure"], REPORT["results"]
        for name, own in (("oxygen", 0.034), ("fuel", 0.030)):
            scale = 285.0 * results[name]["area"][1] * own / (2.0 * structure["angular_frequency"][1] * structure["modal_mass"][1])
            self.assertAlmostEqual(scale / results[name]["scale_factor"][1], 1.085, delta=0.005)
        for k, right in ((1, 2.45), (3, 0.51)):
            area, r, x = (results["oxygen"][key][k] for key in ("area", "effective_resistance", "effective_reactance"))
            self.assertAlmostEqual(area * (r * r + x * x) / (285.0 * 0.034 * r), right, delta=0.01)
            self.assertGreater(results["oxygen"]["retarding"][k], 1.09 * right)
        self.assertAlmostEqual(148.0 * 1.5 - 36.0 / (148.0 * 1.06e-4 * 30.0), 145.5, delta=0.1)
        self.assertAlmostEqual((complex(1.0, -0.197 / 0.195) / complex(1.0, 148.0 * 0.0025)).imag, -1.21, delta=0.005)

    def test_accumulator(self):
        """Pages 32 to 34: the susceptance of the worst detuning, the accumulator that causes it, and what damping gains."""
        given = REPORT["accumulator_at_78_percent"]
        omega = given["angular_frequency"]
        square = given["effective_resistance"] ** 2 + given["effective_reactance"] ** 2
        total = (given["effective_reactance"] - math.tan(math.radians(given["detuning_deg"])) * given["effective_resistance"]) / square
        self.assertAlmostEqual(total, given["total_susceptance"], delta=0.5)
        branch = Accumulator(given["C"], given["L"])
        admittance = 1j * omega * branch.compliance_m3_pa / branch.denominator(1j * omega)
        self.assertAlmostEqual(admittance.imag, given["accumulator_susceptance"], delta=1.0)
        self.assertAlmostEqual(admittance.real, 0.0, delta=1e-12)
        for key, (conductance, _) in given["damped_admittance"].items():
            reduction = given["effective_resistance"] / (given["effective_resistance"] + conductance * square)
            self.assertAlmostEqual(reduction, given["damped_lambda"][key], delta=0.01)

    def test_the_sum_of_both_is_the_exact_coupling_where_it_is_weak(self):
        """The design numbers leave the other propellant out; at 80 s that changes the critical damping by a seventh."""
        system = vehicle(2)
        parts = math.fsum(feed_feedback(system, j).feedback for j in range(2))
        self.assertAlmostEqual(critical_damping(system) / parts, 0.864, delta=0.005)

    def test_one_feed_system_without_lag(self):
        """What the design numbers neglect is then absent: with accumulators, loss and a line that carries sound they are the exact coupling."""
        chance, checked = random.Random(20261226), 0
        for _ in range(200):
            system = anything(chance)
            alone = PogoSystem((replace(system.modes[0], pump_shapes=system.modes[0].pump_shapes[:1], liquid_shapes=system.modes[0].liquid_shapes[:1]),),
                               (replace(system.feeds[0], mass_flow_gain_s=0.0),), system.thrust_per_pressure_m2, 0.0)
            exact = critical_damping(alone)
            self.assertAlmostEqual(feed_feedback(alone, 0).feedback, exact, delta=1e-10 * abs(exact) + 1e-18)
            checked += len(alone.feeds[0].accumulators) == 2 and alone.feeds[0].sound_speed_m_s is not None
        self.assertGreater(checked, 20)

    def test_the_vehicle_is_unstable_late_in_flight(self):
        growth = [max(mode.growth_rate_1_s for mode in pogo_modes(vehicle(k))) for k in range(5)]
        self.assertEqual([value > 0.0 for value in growth], [False, False, False, True, False])


    def test_the_simple_rule_asks_for_too_little_where_a_line_rings_close_to_the_structure(self):
        """At 95 s the rule of the report asks for a damping of 2.1 %, the roots for 3.0 %. Until 80 s both agree within 1 %."""
        for k, expected in ((0, 1.0), (1, 1.0), (2, 1.0), (3, 1.46)):
            system = vehicle(k)
            factor = neutral_damping_factor(system)
            assert factor is not None
            needed = factor * system.modes[0].damping_ratio
            with self.subTest(time=REPORT["times_s"][k]):
                self.assertAlmostEqual(needed / critical_damping(system), expected, delta=0.01)
        self.assertAlmostEqual(needed, 0.030, delta=5e-4)


class SecondCalculation(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.pogo#eigenvalues", scope={"case": {"set": ["15 random vehicles"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "lines cut into cells, generalised eigenvalues (SciPy)"})
    def test_eigenvalues_in_the_time_domain(self):
        """Every root is an eigenvalue of the system cut into cells, and every such eigenvalue in the window is found."""
        chance = random.Random(20261226)
        for case in range(15):
            system = anything(chance)
            naturals = [mode.angular_frequency_rad_s for mode in system.modes]
            low, high = 0.5 * min(naturals), 2.0 * max(naturals)
            coarse, fine = cells(system, 24), cells(system, 48)
            best = np.array([z + (z - coarse[np.argmin(abs(coarse - z))]) / 3.0 for z in fine])
            found = np.array([mode.root_1_s for mode in pogo_modes(system)])
            with self.subTest(case=case):
                for root in found:
                    self.assertLess(abs(best - root).min() / abs(root), 1e-4)
                inside = [z for z in best if 1.01 * low < z.imag < 0.99 * high and abs(z.real) < 0.249 * high]
                for other in inside:
                    self.assertLess(abs(found - other).min() / abs(other), 1e-4)

    def test_share_of_the_structure(self):
        """The energy of every mass, spring, cell and bubble, summed one by one. A line with waves is exact only where the oscillation neither grows nor decays."""
        chance, checked = random.Random(11), 0
        for case in range(16):
            system = anything(chance)
            if case % 2 == 0:
                system = replace(system, feeds=tuple(replace(feed, sound_speed_m_s=None) for feed in system.feeds))
            values, amplitudes = oscillations(system, 40)
            for mode in pogo_modes(system):
                place = int(np.argmin(abs(values - mode.root_1_s)))
                structure, feeds = energies(system, 40, amplitudes[place])
                travel = max((feed.line_length_m / feed.sound_speed_m_s if feed.sound_speed_m_s else 0.0) for feed in system.feeds)
                with self.subTest(case=case, frequency=round(mode.frequency_hz, 2)):
                    self.assertAlmostEqual(mode.structural_share, structure / (structure + feeds), delta=1e-6 if travel == 0.0 else 2e-3 + abs(mode.growth_rate_1_s) * travel)
                checked += 1
        self.assertGreater(checked, 30)

    def test_share_where_the_line_rings_with_the_structure(self):
        """A blocked line tuned to the structure: each mode of the pair has half of its energy in either, found by hand from the frequency.

        The balance of the structure gives the pressure ``p`` at the blocked pump, where the liquid moves with the structure, velocity ``v``. Steady waves in the
        line then hold ``V |p|^2/(2 rho a^2) + rho V |v|^2/2``.
        """
        speed, natural, mass = 300.0, 60.0, 4.0e4
        line = replace(FEED, sound_speed_m_s=speed, line_length_m=0.5 * math.pi * speed / natural, cavitation_compliance_m3_pa=0.0)
        system = PogoSystem((StructuralMode(natural, mass, 0.0, (1.0,), (0.0,)),), (line,), 0.0, 0.0)
        modes = pogo_modes(system)
        self.assertEqual(len(modes), 2)
        for mode in modes:
            omega = 2.0 * math.pi * mode.frequency_hz
            pressure = mass * abs(natural**2 - omega**2) / (omega * line.line_area_m2)  # per velocity of the gimbal point
            volume, density = line.line_area_m2 * line.line_length_m, line.density_kg_m3
            inside = 0.5 * volume * (pressure**2 / (density * speed**2) + density)
            outside = 0.5 * mass * (1.0 + (natural / omega) ** 2)
            self.assertAlmostEqual(mode.structural_share, outside / (outside + inside), delta=1e-6)
            self.assertAlmostEqual(mode.structural_share, 0.5, delta=0.1)
            self.assertAlmostEqual(mode.growth_rate_1_s, 0.0, delta=1e-5)

    def test_neutral_damping(self):
        """With the damping of the neutral factor the most dangerous eigenvalue lies on the axis."""
        system = vehicle(3)
        factor = neutral_damping_factor(system)
        self.assertAlmostEqual(factor, 1.9913, delta=1e-3)
        roots = cells(vehicle(3, 0.015 * factor), 60)
        self.assertAlmostEqual(max(roots[(roots.imag > 60.0) & (roots.imag < 250.0)].real), 0.0, delta=0.01)
        # The rule of the report, first order in the coupling, asks for a third less here.
        self.assertAlmostEqual(critical_damping(system) / (0.015 * factor), 0.687, delta=0.002)


class Physics(unittest.TestCase):
    def test_structure_alone(self):
        system = PogoSystem((replace(HEAVY, damping_ratio=0.02),), (replace(FEED, resistance_pa_s_m3=1.0e6),), 0.5, 0.002)
        mode = min(pogo_modes(system), key=lambda item: abs(item.root_1_s - 60.0j))
        self.assertAlmostEqual(mode.growth_rate_1_s, -1.2, delta=1e-9)
        self.assertAlmostEqual(mode.root_1_s.imag, 60.0 * math.sqrt(1.0 - 0.02**2), delta=1e-9)
        self.assertAlmostEqual(mode.damping_ratio, 0.02, delta=1e-10)
        self.assertAlmostEqual(mode.structural_share, 1.0, delta=1e-9)

    def test_the_line_at_low_frequencies(self):
        """``cosh z = 1 + z^2/2 + z^4/24`` and ``sinh(z)/z = 1 + z^2/6 + z^4/120`` near zero, and at zero the line moves as one mass."""
        feed = replace(FEED, sound_speed_m_s=800.0)
        self.assertEqual(feed.line(0.0), (1.0, 1.0))
        self.assertEqual(replace(feed, sound_speed_m_s=None).line(50.0j), (1.0, 1.0))
        for size in (1e-160, 1e-9, 1e-4, 1e-3, 1e-2):
            z = size * complex(0.6, 0.8)
            for value, paper in zip(feed.line(z * 800.0 / feed.line_length_m), (1.0 + z**2 / 2.0 + z**4 / 24.0, 1.0 + z**2 / 6.0 + z**4 / 120.0), strict=True):
                self.assertAlmostEqual(value, paper, delta=1e-14)

    def test_line_between_tank_and_blocked_pump(self):
        """Open and closed end: a quarter of a wave, three quarters and so on, if nothing gives way at the pump."""
        system = PogoSystem((HEAVY,), (replace(FEED, sound_speed_m_s=800.0, cavitation_compliance_m3_pa=0.0),), 0.0, 0.0)
        found = [mode.frequency_hz for mode in pogo_modes(system, lowest_hz=20.0, highest_hz=300.0)]
        np.testing.assert_allclose(found, [50.0, 150.0, 250.0], rtol=1e-9)

    def test_bubbles_and_accumulator_lower_the_frequency_of_the_line(self):
        """Inertance of the line against all compliances: ``1/sqrt(L C)``."""
        inertance, more = 1.0e5, Accumulator(12.0e-9)
        for extra, whole in (((), 4.0e-9), ((more,), 16.0e-9), ((more, more), 28.0e-9)):
            system = PogoSystem((HEAVY,), (replace(FEED, accumulators=extra),), 0.0, 0.0)
            mode = min(pogo_modes(system, highest_hz=20.0, lowest_hz=1.0), key=lambda item: item.structural_share)
            self.assertAlmostEqual(mode.root_1_s.imag * math.sqrt(inertance * whole), 1.0, delta=1e-6)

    def test_mass_flow_gain_drives_the_line(self):
        """``L C s^2 - M s + 1 = 0`` for a pump that passes no flow: a positive factor lets the line grow by itself."""
        for gain in (0.002, -0.002):
            system = PogoSystem((HEAVY,), (replace(FEED, mass_flow_gain_s=gain),), 0.0, 0.0)
            mode = min(pogo_modes(system, lowest_hz=2.0, highest_hz=20.0), key=lambda item: item.structural_share)
            self.assertAlmostEqual(mode.growth_rate_1_s, gain / (2.0 * 1.0e5 * 4.0e-9), delta=1e-5)

    @pytest.mark.ykn_claim("rpl.pogo#passive_systems", scope={"case": {"set": ["without thrust"]}}, oracle={"kind": "hand_derivation", "revision": "energy of a passive system"})
    def test_passive_systems_do_not_grow(self):
        """Without thrust and with pumps that add nothing the liquid can only take energy from the structure."""
        chance = random.Random(5)
        for _ in range(12):
            system = anything(chance)
            feeds = tuple(replace(feed, pump_gain=1.0, mass_flow_gain_s=0.0, chamber_resistance_pa_s_m3=0.0)
                          for feed in system.feeds)
            quiet = replace(system, feeds=feeds, thrust_per_pressure_m2=0.0)
            self.assertLessEqual(max(mode.growth_rate_1_s for mode in pogo_modes(quiet)), 1e-9)
            for k in range(len(quiet.modes)):
                self.assertLessEqual(thrust_response(quiet, 77.0j, k).real, 1e-9 * abs(thrust_response(quiet, 77.0j, k)))

    @pytest.mark.ykn_claim("rpl.pogo#passive_systems", scope={"case": {"set": ["without losses"]}}, oracle={"kind": "hand_derivation", "revision": "energy of a system without losses"})
    def test_lossless_systems_neither_grow_nor_decay(self):
        chance = random.Random(6)
        for _ in range(8):
            system = anything(chance)
            feeds = tuple(replace(feed, pump_gain=1.0, mass_flow_gain_s=0.0, chamber_resistance_pa_s_m3=0.0,
                                  resistance_pa_s_m3=0.0, accumulators=tuple(
                                      replace(item, resistance_pa_s_m3=0.0) for item in feed.accumulators))
                          for feed in system.feeds)
            modes = tuple(replace(mode, damping_ratio=0.0) for mode in system.modes)
            for mode in pogo_modes(PogoSystem(modes, feeds, 0.0, system.chamber_time_constant_s)):
                self.assertAlmostEqual(mode.growth_rate_1_s / mode.root_1_s.imag, 0.0, delta=1e-8)

    def test_first_order_growth(self):
        """A light coupling: the growth rate is the critical damping less the damping of the structure."""
        for damping in (0.0, 2.0e-4):
            light = replace(vehicle(2, damping), modes=(replace(vehicle(2, damping).modes[0], modal_mass_kg=1.0e5),))
            mode = max(pogo_modes(light), key=lambda item: item.structural_share)
            self.assertAlmostEqual(mode.growth_rate_1_s / 104.0, critical_damping(light) - damping, delta=2e-8)

    def test_a_long_line_becomes_a_mass_when_it_stiffens(self):
        """The error of the rigid line falls with the square of ``omega l / a``."""
        base = vehicle(2)
        rigid = min(pogo_modes(base.with_feed(1, sound_speed_m_s=None)), key=lambda item: abs(item.root_1_s - 104j)).root_1_s
        errors = [abs(min(pogo_modes(base.with_feed(1, sound_speed_m_s=speed)), key=lambda item: abs(item.root_1_s - 104j)).root_1_s
                      - rigid) for speed in (4.0e5, 8.0e5)]
        self.assertAlmostEqual(errors[0] / errors[1], 4.0, delta=0.05)


class Design(unittest.TestCase):
    def test_circle(self):
        """Without loss at the pump inlet, and with an accumulator whose resistance makes the circle smaller."""
        for system in (vehicle(2), vehicle(2).with_feed(0, accumulators=(Accumulator(1.0, 1.0e-4, 0.01),))):
            result = feed_feedback(system, 0)
            circle = circle_of_feedback(result, 721)
            self.assertAlmostEqual(max(x for x, _ in circle), result.largest_feedback, delta=1e-7)
            self.assertAlmostEqual(min(x for x, _ in circle), result.smallest_feedback, delta=1e-7)
            self.assertLess(min(math.hypot(x - result.feedback, 0.0) for x, _ in circle), 2e-5)
            # It passes through zero, where the inlet is detuned by a right angle, and stands on the diameter in the direction of the phase.
            phase, across = math.radians(result.phase_deg), result.scale * result.reduction * result.amplitude
            centre = 0.5 * across * complex(math.cos(phase), math.sin(phase))
            points = [complex(*point) for point in circle]
            for point in points:
                self.assertAlmostEqual(abs(point - centre) / across, 0.5, delta=1e-12)
            for point in (points[0], points[-1]):
                self.assertLess(abs(point), 1e-12 * across)
            for degrees in (-60, 0, 45):  # the angle from the diameter is the detuning, a quarter of a degree from point to point
                self.assertAlmostEqual(cmath.phase(points[360 + 4 * degrees] / centre), math.radians(degrees), delta=1e-9)
            self.assertEqual(len(circle_of_feedback(result)), 73)
        self.assertLess(result.reduction, 0.9)

    def test_an_accumulator_makes_the_vehicle_stable(self):
        """Compliance at the oxygen pump detunes the inlet: enough of it moves the system away from the worst point."""
        system = vehicle(3)
        self.assertGreater(neutral_damping_factor(system), 1.0)
        helped = system.with_feed(0, accumulators=(Accumulator(5.0),))
        self.assertLess(max(mode.growth_rate_1_s for mode in pogo_modes(helped)), 0.0)

    def test_gas_accumulator(self):
        """``V/(gamma p)`` and ``rho l/S``."""
        found = gas_accumulator(0.02, 4.0e5, heat_capacity_ratio=1.25, duct_area_m2=0.01, duct_length_m=0.3,
                                liquid_density_kg_m3=1100.0, resistance_pa_s_m3=7.0)
        self.assertAlmostEqual(found.compliance_m3_pa, 4.0e-8, delta=1e-20)
        self.assertAlmostEqual(found.inertance_kg_m4, 33000.0, delta=1e-9)
        self.assertEqual((found.resistance_pa_s_m3, gas_accumulator(1.0, 1.0e5).inertance_kg_m4), (7.0, 0.0))

    def test_duct(self):
        """The jet loss ``8/(3 pi) sigma rho Q/(2 S^2)`` of an oscillation is a quarter of ``|Z'|`` at the area found."""
        area = duct_area_for_flow(loss_coefficient=1.5, density_kg_m3=1100.0, structural_area_m2=0.07,
                                  gimbal_acceleration_m_s2=5.0, effective_impedance_pa_s_m3=2.0e6, angular_frequency_rad_s=100.0)
        flow = 0.07 * 5.0 / 100.0
        self.assertAlmostEqual(8.0 / (3.0 * math.pi) * 1.5 * 1100.0 * flow / (2.0 * area**2), 0.25 * 2.0e6, delta=1.0)

    def test_structural_area(self):
        self.assertAlmostEqual(structural_area(vehicle(0), 0), 336.0, delta=1e-9)

    def test_neutral_factor_at_its_ends(self):
        self.assertEqual(neutral_damping_factor(vehicle(4)), 0.0)
        driven = PogoSystem((HEAVY,), (replace(FEED, mass_flow_gain_s=0.002),), 0.0, 0.0)
        self.assertIsNone(neutral_damping_factor(driven, lowest_hz=2.0, highest_hz=20.0))
        with self.assertRaises(DomainError):
            neutral_damping_factor(vehicle(2, 0.0))

    def test_notes(self):
        system = vehicle(3)
        codes = [note.code for note in pogo_notes(system, pogo_modes(system))]
        self.assertEqual(codes, ["linear_model", "pogo_unstable", "line_as_one_mass"])
        early = vehicle(0)
        modes = pogo_modes(early)
        notes = pogo_notes(early, modes)
        self.assertEqual([note.code for note in notes], ["linear_model", "line_as_one_mass"])
        # At the fastest mode a line shorter than a tenth of half a wave moves as one mass.
        needed = 10.0 * early.feeds[0].line_length_m * max(abs(mode.root_1_s) for mode in modes) / math.pi
        self.assertIn(f"exceeds {needed:.0f} m/s", notes[1].message)
        # Of several growing modes the fastest is named.
        both = [PogoMode(complex(growth, 2.0 * math.pi * hertz), hertz, growth, -0.01, 0.5) for growth, hertz in ((0.5, 11.0), (3.0, 17.0), (1.0, 23.0))]
        self.assertIn("The mode at 17 Hz grows with 3 1/s", pogo_notes(system, both)[1].message)


class Refusals(unittest.TestCase):
    def test_inputs(self):
        system = vehicle(0)
        for wrong in (lambda: StructuralMode(60.0, 1.0, 0.01, (1.0,), ()), lambda: StructuralMode(0.0, 1.0, 0.01, (1.0,), (1.0,)),
                      lambda: Accumulator(0.0), lambda: Accumulator(1.0, -1.0), lambda: replace(FEED, pump_gain=0.0),
                      lambda: replace(FEED, sound_speed_m_s=-1.0), lambda: gas_accumulator(1.0, 1.0, heat_capacity_ratio=0.9),
                      lambda: pogo_modes(system, lowest_hz=30.0, highest_hz=20.0), lambda: thrust_response(system, 0.0),
                      lambda: thrust_response(system, 1.0j, 3), lambda: circle_of_feedback(feed_feedback(system, 0), 2),
                      lambda: feed_feedback(system.with_feed(0, mass_flow_gain_s=0.001), 0),
                      lambda: feed_feedback(system.with_feed(0, chamber_resistance_pa_s_m3=0.0), 0)):
            with self.assertRaises(DomainError):
                wrong()
        for wrong in (lambda: PogoSystem((), (FEED,), 1.0, 0.0), lambda: PogoSystem((HEAVY,), (FEED, FEED), 1.0, 0.0),
                      lambda: replace(FEED, accumulators=(1.0,))):
            with self.assertRaises(InputError):
                wrong()

    def test_the_window_of_the_search(self):
        """From half the lowest to twice the highest frequency of the structure, and a quarter of that angular frequency to either side of the axis."""
        two = PogoSystem((replace(HEAVY, angular_frequency_rad_s=40.0), HEAVY), (FEED,), 0.0, 0.0)
        for asked, window in (({}, (-30.0, 30.0, 20.0, 120.0)),
                              ({"lowest_hz": 5.0, "highest_hz": 10.0}, (-5.0 * math.pi, 5.0 * math.pi, 10.0 * math.pi, 20.0 * math.pi)),
                              ({"largest_growth_1_s": 3.0, "largest_decay_1_s": 7.0}, (-7.0, 3.0, 20.0, 120.0))):
            with mock.patch("rocket_propulsion.acoustics.pogo.zeros_in_rectangle", return_value=[]) as search:
                pogo_modes(two, **asked)
            found = search.call_args.args[1]
            np.testing.assert_allclose((found.real_minimum, found.real_maximum, found.imag_minimum, found.imag_maximum), window, rtol=1e-12)

    def test_a_line_with_many_waves(self):
        """Thirty half waves at the top of the window are the limit. Up to there every resonance of the line is found; the error names the line."""
        system = vehicle(0)
        top = system.modes[0].angular_frequency_rad_s / math.pi  # of the default window, in Hz
        half_wave = system.feeds[1].sound_speed_m_s / (2.0 * top)
        light = system.with_feed(1, line_length_m=29.9 * half_wave, line_area_m2=1e-3 * system.feeds[1].line_area_m2)
        found = [mode.frequency_hz for mode in pogo_modes(light) if mode.structural_share < 0.5]
        # Open at the tank and, as thin as it is, held by the pump: resonances half a wave apart, 22 of them between 7.5 and 29.9.
        self.assertEqual(len(found), 22)
        for one, two in itertools.pairwise(found):
            self.assertAlmostEqual((two - one) * 29.9 / top, 1.0, delta=0.05)
        for length in (30.1 * half_wave, 1e300):
            with self.assertRaises(DomainError) as caught:
                pogo_modes(system.with_feed(1, line_length_m=length))
            self.assertEqual((caught.exception.code, caught.exception.field), ("many_line_waves", "fuel_line_length_m"))

    def test_numbers_that_no_calculation_can_hold(self):
        wide, fast, stiff = (vehicle(0).with_feed(k, **change) for k, change in (
            (0, {"line_area_m2": 1e300}), (1, {"sound_speed_m_s": 1e300}), (1, {"resistance_pa_s_m3": 1e300})))
        for wrong in (lambda: pogo_modes(wide), lambda: neutral_damping_factor(wide), lambda: critical_damping(fast), lambda: feed_feedback(stiff, 1),
                      lambda: critical_damping(vehicle(0).with_feed(1, line_area_m2=1e300))):
            with self.assertRaises(DomainError) as caught:
                wrong()
            self.assertEqual((caught.exception.code, caught.exception.field), ("numeric_range", "system"))

    def test_modes_that_leave_the_window(self):
        """The liquid of a line that is far too wide weighs more than the vehicle and takes its mode along. That says nothing about its damping."""
        wide = vehicle(0).with_feed(1, line_area_m2=1e7)
        self.assertEqual(pogo_modes(wide), ())
        with self.assertRaises(DomainError) as caught:
            neutral_damping_factor(wide)
        self.assertEqual(caught.exception.code, "no_mode_in_window")

    def test_undamped_resonance(self):
        """A lossless branch that resonates with the pump inlet gives no finite answer there."""
        lossless = replace(FEED, resistance_pa_s_m3=0.0, inertance_kg_m4=1.0e5, cavitation_compliance_m3_pa=0.0)
        system = PogoSystem((replace(HEAVY, pump_shapes=(1.0,)),), (lossless,), 0.0, 0.0)
        # Line and pump in series have no resonance; the compliance between them has one at sqrt(2/(L C)) = 100 rad/s.
        ringing = system.with_feed(0, cavitation_compliance_m3_pa=2.0e-9)
        self.assertTrue(math.isfinite(abs(thrust_response(system, 100.0j))))
        self.assertGreater(abs(thrust_response(ringing, 100.001j)), 1e3 * abs(thrust_response(ringing, 50.0j)))
        with self.assertRaises(DomainError) as caught:
            thrust_response(ringing, 100.0j)
        self.assertEqual(caught.exception.code, "undamped_resonance")


if __name__ == "__main__":
    unittest.main()
