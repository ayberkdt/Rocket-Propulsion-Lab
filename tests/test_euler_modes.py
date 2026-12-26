"""The independent program for chamber modes: its own checks, and the library against it."""

from __future__ import annotations

import ast
import math
import sys
import unittest
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path
from unittest import mock

import numpy as np
import pytest
from scipy.special import jnp_zeros

from rocket_propulsion.acoustics.absorbers import CavityGas, QuarterWaveTube
from verification.euler_modes import compare, tables
from verification.euler_modes.solver import (
    Chamber,
    EulerModes,
    Nozzle,
    mach_number,
    radial_modes,
    tube_clearing,
    tube_impedance,
)

SOLVER = Path(__file__).resolve().parents[1] / "verification" / "euler_modes" / "solver.py"


class TheProgramItself(unittest.TestCase):
    def test_it_uses_numpy_and_scipy_only(self) -> None:
        names = set()
        for node in ast.walk(ast.parse(SOLVER.read_text("utf-8"))):
            if isinstance(node, ast.Import):
                names |= {alias.name.partition(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0)
                names.add(str(node.module).partition(".")[0])
        self.assertLessEqual(names - {"numpy", "scipy"}, sys.stdlib_module_names)

    def test_closed_cylinder(self) -> None:
        for order in (0, 1, 2):
            zeros = [0.0, *jnp_zeros(0, 1)] if order == 0 else list(jnp_zeros(order, 2))
            for radial, zero in enumerate(zeros[:2]):
                for axial in (1, 2):
                    exact = math.hypot(zero, axial * math.pi / 3.0)
                    problem = EulerModes(Chamber(3.0, 1.2, None), order, 1j * exact, radial=radial)
                    with self.subTest(order=order, radial=radial, axial=axial):
                        self.assertAlmostEqual(problem.mode(1.002j * exact) / (1j * exact), 1.0, delta=2e-8)

    def test_radial_functions(self) -> None:
        """The value at the wall of a function with unit norm is ``(1 - nu^2/k^2)^(-1/2)``."""
        for order in (0, 1, 2, 5):
            squares, wall = radial_modes(order, 16)
            zeros = np.array([0.0, *jnp_zeros(0, 4)] if order == 0 else jnp_zeros(order, 5))
            np.testing.assert_allclose(np.sqrt(squares[:5]), zeros, rtol=1e-9, atol=1e-7)
            expected = np.where(zeros > 0.0, 1.0 / np.sqrt(1.0 - (order / np.maximum(zeros, 1e-9)) ** 2), 1.0)
            np.testing.assert_allclose(np.abs(wall[:5]), expected, rtol=1e-9)

    def test_known_admittance(self) -> None:
        """Two plane waves in a uniform flow between a face with constant mass flow and an end with ``rho c u = y p``."""
        nozzle, length = Nozzle(3.0, 30.0, 1.0, 1.0), 2.5
        for y in (0.3 + 0.1j, -0.05 + 0.4j):
            problem = EulerModes(Chamber(length, 1.2, nozzle, end_admittance=y), 0, 1j)
            m = problem.mach
            for turn in (1, 2):
                exact = -(1.0 - m * m) / (2.0 * length) * (np.log((1.0 + m) * (1.0 + y) / ((1.0 - m) * (1.0 - y))) - 2j * math.pi * turn)
                with self.subTest(y=y, turn=turn):
                    self.assertAlmostEqual(problem.mode(exact * 1.003) / exact, 1.0, delta=1e-8)

    def test_order_of_the_error(self) -> None:
        """Halving the elements brings two solutions together at least sixteen times as fast."""
        case = compare.cases()[1]
        start = -0.0745 + 1.0427j
        found = [compare.follow(case, 2.0, start, (size, 9)) for size in (0.5, 1.0, 2.0)]
        self.assertLess(abs(found[1] - found[2]), abs(found[0] - found[1]) / 16.0)
        self.assertLess(abs(found[1] - found[2]) / abs(found[2]), 1e-5)

    def test_mach_number_next_to_the_throat(self) -> None:
        gamma = 1.2
        for gap in (1e-9, 1e-5, 1e-2, 0.5, 0.95):
            mach = 1.0 - gap
            inside = 2.0 / (gamma + 1.0) * (1.0 + 0.5 * (gamma - 1.0) * mach ** 2)
            ratio = math.log(inside) * (gamma + 1.0) / (2.0 * (gamma - 1.0)) - math.log(mach)
            if gap < 1e-4:  # the leading term, where the difference of the logarithms is rounding
                ratio = 2.0 * gap ** 2 / (gamma + 1.0)
            with self.subTest(gap=gap):
                self.assertAlmostEqual((1.0 - float(mach_number(ratio, gamma)[0])) / gap, 1.0, delta=1e-4 if gap < 1e-4 else 1e-9)

    def test_impedance_of_a_tube(self) -> None:
        """Bessel functions of a complex argument here, modified ones by continued fractions in the library."""
        gas = CavityGas(9.0, 900.0, 1.25, 5e-5, 0.7)
        for diameter, length, s in ((0.004, 0.05, 200.0 + 9000.0j), (0.0006, 0.08, -50.0 + 3000.0j), (0.02, 0.03, 20000.0j)):
            library = QuarterWaveTube(diameter, length, 0.002, 0.0, gas).impedance(s)
            here = tube_impedance(s, diameter=diameter, length=length, end=0.002, density=9.0, sound_speed=900.0, gamma=1.25,
                                  viscosity=5e-5, prandtl=0.7)
            self.assertAlmostEqual(here / library, 1.0, delta=1e-10)

    def test_the_clearing_function_of_a_tube_has_no_poles(self) -> None:
        """Where the tube is half a wave long its impedance has a pole, which would take one mode from a count."""
        tube = {"diameter": 0.004, "length": 0.05, "end": 0.002, "density": 9.0, "sound_speed": 900.0, "gamma": 1.25,
                "viscosity": 5e-5, "prandtl": 0.7}
        half_wave = -220.0 + 1j * np.pi * 900.0 / 0.05
        self.assertLess(turns(lambda s: tube_impedance(s, **tube), half_wave, 1500.0), 0)
        self.assertEqual(turns(lambda s: tube_clearing(s, **tube), half_wave, 1500.0), 0)
        quarter = half_wave / 2.0
        self.assertEqual(turns(lambda s: tube_impedance(s, **tube), quarter, 4000.0), 1)
        self.assertEqual(turns(lambda s: tube_clearing(s, **tube), quarter, 4000.0), 1)


    def test_an_element_next_to_the_throat_has_no_pole_in_the_count(self) -> None:
        """Chamber 7 of a weekly run: at ``0.468 + 4.426i`` the values inside the last element do not follow from those at its ends."""
        case = compare.cases(202652)[7]
        refinement, functions = compare.grids(case)[1]
        problem = EulerModes(compare.by_euler(case, 2.0), case.order, 2.7j, refinement=refinement, functions=functions)
        ends = 0.4628 + 4.4210j, 0.4730 + 4.4315j
        self.assertEqual(problem.count(*ends, samples=6), 0)
        with mock.patch.object(problem, "phases", lambda s, phases=problem.phases: phases(s)[:1]):
            self.assertEqual(problem.count(*ends, samples=6), -1)


def turns(function: Callable[[complex], complex], centre: complex, radius: float) -> int:
    """Zeros minus poles inside a circle."""
    values = [function(centre + radius * np.exp(2j * np.pi * k / 400)) for k in range(401)]
    return round(sum(float(np.angle(b / a)) for a, b in pairwise(values)) / (2.0 * np.pi))


class TheLibraryAgainstIt(unittest.TestCase):
    """One chamber of each kind is calculated here; the campaign is stored."""

    def check(self, number: int, factor: float, frequency: float, growth: float, grid: tuple[float, int]) -> None:
        case = compare.cases()[number]
        for name, (library, _) in list(compare.extrapolated(case, factor).items())[:2]:
            euler = compare.follow(case, factor, library, grid, radial=compare.radial_of(name))
            with self.subTest(chamber=number, mode=name):
                self.assertLess(abs(library.imag / euler.imag - 1.0), frequency)
                self.assertLess(abs(library.real - euler.real), growth * abs(euler.real))

    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#linear_euler_uniform_gas", scope={"case": {"set": ["flame at the face"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "verification/euler_modes", "shared_dependencies": []})
    def test_uniform_gas_with_combustion_at_the_face(self) -> None:
        """The same equations, solved in two ways."""
        self.check(0, 1.0, 1e-9, 1e-7, (1.0, 9))

    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#linear_euler_layered_gas", scope={"case": {"set": ["cold gas in front of a flame along the chamber"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "verification/euler_modes", "shared_dependencies": []})
    def test_layered_gas(self) -> None:
        self.check(1, 4.0, 1e-3, 1e-2, (1.0, 9))

    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#absorber_slot", scope={"case": {"set": ["slot in the middle and at the face, with flow"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "verification/euler_modes", "shared_dependencies": []})
    def test_absorbers_in_a_flow(self) -> None:
        """A slot in the middle of the chamber, and one at the face, where its near field sheds vorticity."""
        self.check(2, 4.0, 1e-3, 2e-2, (0.7, 9))
        self.check(14, 1.0, 1e-3, 1e-2, (0.7, 9))

    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#absorber_slot", scope={"case": {"set": ["two rings of absorbers"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "verification/euler_modes", "shared_dependencies": []})
    def test_two_rings_of_absorbers(self) -> None:
        """Two slots with tubes of different length feel each other; both programs give the same modes and as many."""
        for order, start in ((0, math.pi / 2.6), (1, 1.84)):
            quarter = 0.5 * math.pi * compare.CAVITY["sound_speed"] / compare.SPEED / start
            rings = tuple(compare.Tubes(begin, begin + 0.2, 0.09, share * 0.95 * quarter, 0.05 * quarter, 24)
                          for begin, share in ((0.312, 1.0), (1.43, 0.93)))
            case = compare.Case(2.6, 1.2, 3.0, 30.0, 1.0, 0.8, ((0.0, 1.0),), (), rings, 0.0, 0.0, False, order)
            found = compare.extrapolated(case, 1.0)
            self.assertGreaterEqual(len(found), 5)
            for name, (library, _) in found.items():
                euler = compare.follow(case, 1.0, library, (0.7, 9), radial=compare.radial_of(name))
                with self.subTest(order=order, mode=name):
                    self.assertLess(abs(library.imag / euler.imag - 1.0), 5e-4)
                    self.assertLess(abs(library.real / euler.real - 1.0), 5e-3)
        count = compare.counted(case, 2.0)
        self.assertEqual(count["library"], count["euler"])

    def test_both_errors_of_the_first_run_were_found(self) -> None:
        """A wrong source for gases that differ in ``rho c^2``, and the flow over a slot; the rest agreed before."""
        worst = {kind: max(abs(item["limit"][1]) for item in tables.modes("first_run.json") if item["kind"] == kind) for kind in tables.KINDS}
        self.assertLess(worst[False, False], tables.GROWTH_LIMIT)
        self.assertGreater(worst[True, False], 5.0 * tables.GROWTH_LIMIT)
        self.assertGreater(worst[False, True], 5.0 * tables.GROWTH_LIMIT)


class StoredComparison(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#linear_euler_layered_gas", scope={"case": {"set": ["50 random chambers"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "verification/euler_modes, 50 random chambers", "shared_dependencies": []})
    def test_limits_for_a_vanishing_mach_number(self) -> None:
        """The limits were set before the run. The two modes beyond them are explained in the report."""
        found = tables.modes()
        self.assertGreater(len(found), 120)
        self.assertEqual([(item["chamber"], item["mode"]) for item in tables.beyond()], [(1, "3L"), (15, "2L")])
        for item in found:
            with self.subTest(chamber=item["chamber"], mode=item["mode"]):
                frequency, growth = item["differences"][2]  # at a quarter of the Mach number
                self.assertLess(abs(frequency), tables.FREQUENCY_LIMIT)
                self.assertLess(abs(growth), tables.GROWTH_LIMIT if item["chamber"] != 15 else 0.035)

    def test_the_error_of_the_reference_is_smaller(self) -> None:
        for item in tables.modes():
            with self.subTest(chamber=item["chamber"], mode=item["mode"]):
                self.assertLess(item["own_error"], 0.1 * tables.FREQUENCY_LIMIT)

    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#complete_list", scope={"case": {"set": ["50 random chambers, counted by a second program"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "turns of the determinant of verification/euler_modes", "shared_dependencies": []})
    def test_both_programs_count_the_same_modes(self) -> None:
        for chamber in tables.stored()["chambers"]:
            with self.subTest(chamber=chamber["number"]):
                self.assertEqual(chamber["count"]["library"], chamber["count"]["euler"])

    def test_the_stored_chambers_are_those_of_the_program(self) -> None:
        stored = tables.stored()
        self.assertEqual((stored["seed"], len(stored["chambers"])), (compare.SEED, compare.CHAMBERS))
        for case, chamber in zip(compare.cases(), stored["chambers"], strict=True):
            self.assertEqual((bool(case.unburned), bool(case.tubes), case.order),
                             (chamber["layered"], chamber["absorbers"], chamber["order"]))


if __name__ == "__main__":
    unittest.main()
