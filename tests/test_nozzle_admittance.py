"""Nozzle admittance against exact limits, an exact solution and an independent integration.

The reference solutions below share no code with the module:

* ``exact_linear_velocity``: for ``U = a x`` and a longitudinal mode the problem is
  hypergeometric (Tsien 1952, Marble and Candel 1977). It is written here in the
  variable ``z = (U/c_t)^2`` and evaluated with mpmath.
* ``primitive_variables``: the linearised Euler equations of the three-dimensional
  problem in mass-flow, total-enthalpy and transverse-velocity perturbations,
  integrated with an eighth-order Runge-Kutta method from a series at the throat.
"""

from __future__ import annotations

import cmath
import math
import random
import unittest
from itertools import pairwise

import mpmath as mp
import pytest
from scipy.integrate import solve_ivp

from rocket_propulsion.acoustics.nozzle_admittance import (
    ConvergentContour,
    SupercriticalNozzle,
    conical_convergent,
)
from rocket_propulsion.core.errors import DomainError, RocketPropulsionError

T1, T2, R1 = 1.8411837813406593, 3.0542369282271404, 3.8317059702075125


def cone(angle: float = 30.0, contraction: float = 3.0, throat: float = 1.0,
         entrance: float = 0.8, radius: float = 0.05) -> ConvergentContour:
    return conical_convergent(throat_radius_m=radius, contraction_ratio=contraction, half_angle_deg=angle,
                              throat_curvature_ratio=throat, entrance_curvature_ratio=entrance)


def linear_velocity_contour(gamma: float, mach: float, throat_x: float, throat_radius: float) -> ConvergentContour:
    """Wall of the nozzle whose steady velocity is proportional to ``x`` (``U = c_t x/x_t``)."""
    half = 0.5 * (gamma - 1.0)

    def excess(xi: float) -> float:
        e = xi / throat_x
        return math.expm1(0.5 * (-math.log1p(-e) - math.log1p(half * e * (2.0 - e)) / (gamma - 1.0)))

    speed = mach * math.sqrt((gamma + 1.0) / 2.0 / (1.0 + half * mach * mach))  # U/c_t at the entrance
    return ConvergentContour(throat_radius, 2.0 * throat_x ** 2 / ((gamma + 1.0) * throat_radius),
                             (0.0, throat_x * (1.0 - speed)), excess)


def exact_linear_velocity(gamma: float, mach: float, throat_speed: float, throat_x: float, s: complex) -> complex:
    with mp.workdps(30):
        a = throat_speed / throat_x
        sound = throat_speed * math.sqrt((gamma + 1.0) / 2.0 / (1.0 + 0.5 * (gamma - 1.0) * mach * mach))
        speed = mach * sound
        z = mp.mpf(speed / throat_speed) ** 2
        big = mp.mpc(s) / a
        total, product = 1 + 2 * big / (gamma + 1), big * (2 + big) / (2 * (gamma + 1))
        root = mp.sqrt(total ** 2 - 4 * product)
        first, second, third = (total + root) / 2, (total - root) / 2, 2 + 2 * big / (gamma + 1)
        value = mp.hyp2f1(first, second, third, 1 - z)
        slope = -first * second / third * mp.hyp2f1(first + 1, second + 1, third + 1, 1 - z)
        x = speed / a
        relative = 2 * x / throat_x ** 2 * slope / value
        return complex(mach * ((s + (gamma - 1) * a) - (sound ** 2 - speed ** 2) / speed * relative) / (s + 2 * a))


def primitive_variables(nozzle: SupercriticalNozzle, s: complex, eigenvalue: float) -> complex:
    """Admittance from ``m = u/U + q/c^2``, ``H = q + U u`` and the transverse potential ``W``."""
    contour, g = nozzle.contour, nozzle.gamma
    rt = contour.throat_radius_m
    sound0 = nozzle.chamber_sound_speed_m_s * math.sqrt(1.0 + 0.5 * (g - 1.0) * nozzle.mach_number ** 2)

    def state(xi: float) -> tuple[float, float, float]:
        area = (1.0 + contour.radius_excess(xi)) ** 2
        low, high = 1e-9, 1.0
        for _ in range(100):
            mach = 0.5 * (low + high)
            ratio = (2.0 / (g + 1.0) * (1.0 + 0.5 * (g - 1.0) * mach * mach)) ** (0.5 * (g + 1.0) / (g - 1.0)) / mach
            low, high = (mach, high) if ratio > area else (low, mach)
        return rt * math.sqrt(area), mach, sound0 / math.sqrt(1.0 + 0.5 * (g - 1.0) * mach * mach)

    def slopes(xi: float, y: list[float]) -> list[float]:
        m, total, w = complex(y[0], y[1]), complex(y[2], y[3]), complex(y[4], y[5])
        radius, mach, sound = state(xi)
        speed = mach * sound
        u = (m - total / sound ** 2) * speed / (1.0 - mach * mach)
        q = total - speed * u
        parts = (-((eigenvalue / radius) ** 2 * w - s * q / sound ** 2) / speed, s * u, (s * w + q) / speed)
        return [part for value in parts for part in (value.real, value.imag)]

    c = sound0 * math.sqrt(2.0 / (g + 1.0))
    gradient = nozzle.throat_velocity_gradient_s
    k2 = (eigenvalue / rt) ** 2
    w0, total0 = 1.0 + 0j, -s
    u0 = (k2 * w0 / c - s * total0 / c ** 3 - total0 * (g - 1.0) * gradient / c ** 3) / (
        -(g + 1.0) * gradient / c ** 2 - 2.0 * s / c ** 2)
    q0 = total0 - c * u0
    initial = (total0 / c ** 2, total0, w0)
    rates = ((k2 * w0 - s * q0 / c ** 2) / c, -s * u0, -(s * w0 + q0) / c)
    results = []
    for start in (2e-4 * rt, 1e-4 * rt):
        y = [part for value, rate in zip(initial, rates)
             for part in ((value - rate * start).real, (value - rate * start).imag)]
        marks = [start, *contour.breakpoints_m[1:]]
        for a, b in pairwise(marks):
            y = list(solve_ivp(slopes, (a, b), y, method="DOP853", rtol=1e-11, atol=1e-13).y[:, -1])
        _, mach, sound = state(contour.length_m)
        speed = mach * sound
        m, total = complex(y[0], y[1]), complex(y[2], y[3])
        u = (m - total / sound ** 2) * speed / (1.0 - mach * mach)
        results.append(sound * u / (total - speed * u))
    return (4.0 * results[1] - results[0]) / 3.0  # the start is second order


class SteadyFlow(unittest.TestCase):
    def test_area_mach_relation_and_throat_gradient(self) -> None:
        for gamma in (1.12, 1.2, 1.4):
            for contraction in (1.3, 3.0, 12.0):
                with self.subTest(gamma=gamma, contraction=contraction):
                    nozzle = SupercriticalNozzle(cone(20.0, contraction, 1.0, 0.0), gamma, 1200.0)
                    m = nozzle.mach_number
                    area = (2.0 / (gamma + 1.0) * (1.0 + 0.5 * (gamma - 1.0) * m * m)) ** (
                        0.5 * (gamma + 1.0) / (gamma - 1.0)) / m
                    self.assertAlmostEqual(area / contraction, 1.0, places=12)
                    self.assertLess(m, 1.0)
        # dU/dx at the throat from a difference quotient of the area-Mach relation.
        nozzle = SupercriticalNozzle(cone(), 1.2, 1200.0)
        contour, c_t = nozzle.contour, 1200.0 * math.sqrt((1.0 + 0.1 * nozzle.mach_number ** 2) / 1.1)
        near = ConvergentContour(contour.throat_radius_m, contour.throat_curvature_radius_m,
                                 (0.0, 1e-3 * contour.throat_radius_m), contour.radius_excess)
        m = SupercriticalNozzle(near, 1.2, 1200.0).mach_number
        speed = m * c_t * math.sqrt(1.1 / (1.0 + 0.1 * m * m))
        self.assertAlmostEqual((c_t - speed) / (1e-3 * contour.throat_radius_m)
                               / nozzle.throat_velocity_gradient_s, 1.0, places=2)

    def test_contour_is_smooth_and_has_the_stated_contraction(self) -> None:
        contour = cone(25.0, 6.0, 0.9, 1.1)
        self.assertAlmostEqual(contour.contraction_ratio, 6.0, places=12)
        self.assertEqual(len(contour.breakpoints_m), 4)
        step = 1e-7
        for mark in contour.breakpoints_m[1:-1]:
            before = (contour.radius_excess(mark) - contour.radius_excess(mark - step)) / step
            after = (contour.radius_excess(mark + step) - contour.radius_excess(mark)) / step
            self.assertAlmostEqual(before, after, places=3)
            self.assertAlmostEqual(before * contour.throat_radius_m, math.tan(math.radians(25.0)), places=3)

    def test_inconsistent_geometry_is_refused_with_the_limit(self) -> None:
        with self.assertRaises(DomainError) as caught:
            cone(60.0, 1.5, 1.0, 1.0)
        self.assertEqual(caught.exception.code, "geometry_inconsistent")
        limit = caught.exception.details["maximum_curvature_ratio_sum"]
        cone(60.0, 1.5, 0.5 * limit, 0.499999 * limit)


class ExactSolutions(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.acoustics_nozzle_admittance#closed_forms", scope={"case": {"set": ["waves long against the nozzle"]}}, oracle={"kind": "exact_solution", "revision": "compact nozzle"})
    def test_compact_nozzle(self) -> None:
        """``y -> M (gamma - 1)/2`` when the wave is long against the nozzle."""
        for gamma in (1.15, 1.2, 1.3):
            for contraction in (2.0, 5.0):
                with self.subTest(gamma=gamma, contraction=contraction):
                    nozzle = SupercriticalNozzle(cone(30.0, contraction, 0.5, 0.0), gamma, 1100.0)
                    y = nozzle.evaluate(1e-4j, 0.0).specific_admittance
                    self.assertAlmostEqual(y.real, 0.5 * (gamma - 1.0) * nozzle.mach_number, places=10)
                    self.assertAlmostEqual(y.imag, 0.0, places=7)

    @pytest.mark.ykn_claim("rpl.acoustics_nozzle_admittance#closed_forms", scope={"case": {"set": ["velocity that rises linearly along the nozzle"]}},
                           oracle={"kind": "exact_solution", "revision": "hypergeometric solution for a linear velocity"})
    def test_linear_velocity_nozzle(self) -> None:
        gamma, speed, throat_x = 1.2, 1000.0, 0.1
        for mach in (0.1, 0.2, 0.4):
            nozzle = SupercriticalNozzle(
                linear_velocity_contour(gamma, mach, throat_x, 0.03), gamma,
                speed * math.sqrt((gamma + 1.0) / 2.0 / (1.0 + 0.5 * (gamma - 1.0) * mach * mach)), 40)
            self.assertAlmostEqual(nozzle.mach_number, mach, places=12)
            self.assertAlmostEqual(nozzle.throat_velocity_gradient_s / (speed / throat_x), 1.0, places=12)
            for s in (500j, 5000j, 30000j, 800 + 12000j, -800 + 12000j):
                with self.subTest(mach=mach, s=s):
                    y = nozzle.evaluate(s, 0.0).specific_admittance
                    self.assertLess(abs(y - exact_linear_velocity(gamma, mach, speed, throat_x, s)), 1e-7)

    @pytest.mark.ykn_claim("rpl.acoustics_nozzle_admittance#three_dimensional_modes", scope={"case": {"set": ["transverse modes in conical nozzles"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "integration in mass flow, enthalpy and transverse velocity (SciPy)", "shared_dependencies": []})
    def test_three_dimensional_modes_against_primitive_variables(self) -> None:
        for angle, contraction, throat, entrance in ((30.0, 3.0, 1.0, 1.0), (15.0, 5.0, 0.44, 1.2)):
            nozzle = SupercriticalNozzle(cone(angle, contraction, throat, entrance), 1.2, 1100.0, 24)
            for s, eigenvalue in ((20000j, T1), (300 + 30000j, T2), (12000j, 0.0), (-500 + 45000j, R1)):
                with self.subTest(angle=angle, s=s):
                    y = nozzle.evaluate(s, eigenvalue).specific_admittance
                    self.assertLess(abs(y - primitive_variables(nozzle, s, eigenvalue)), 1e-7 * (1.0 + abs(y)))


class Physics(unittest.TestCase):
    def setUp(self) -> None:
        self.nozzle = SupercriticalNozzle(cone(), 1.2, 1200.0)

    def test_net_energy_leaves_through_the_nozzle(self) -> None:
        """The nozzle is passive at every steady frequency, also where ``Re y`` is negative."""
        negative = 0
        for eigenvalue in (0.0, T1, T2, R1):
            for frequency in range(500, 12001, 500):
                result = self.nozzle.evaluate(2j * math.pi * frequency, eigenvalue)
                self.assertGreater(result.net_energy_flux, 0.0)
                negative += result.specific_admittance.real < 0.0
        self.assertGreater(negative, 0)

    def test_similar_nozzles_have_the_same_admittance(self) -> None:
        """``y`` depends on geometry ratios, ``gamma`` and ``s r_t/c`` only."""
        large = SupercriticalNozzle(cone(radius=0.4), 1.2, 900.0)
        s = -200 + 21000j
        scaled = s * (0.05 / 0.4) * (900.0 / 1200.0)
        a = self.nozzle.evaluate(s, T1).specific_admittance
        self.assertLess(abs(a - large.evaluate(scaled, T1).specific_admittance), 1e-12)

    def test_schwarz_symmetry_of_the_potential(self) -> None:
        phi, slope = self.nozzle.potential_at_entrance(300 + 15000j, T1)
        mirrored = self.nozzle.potential_at_entrance(300 - 15000j, T1)
        self.assertLess(abs(phi.conjugate() - mirrored[0]), 1e-12 * abs(phi))
        self.assertLess(abs(slope.conjugate() - mirrored[1]), 1e-12 * abs(slope))

    def test_reflection_station_lies_inside_the_nozzle(self) -> None:
        """A long longitudinal wave is reflected between the entrance and the throat."""
        result = self.nozzle.evaluate(2j * math.pi * 800.0, 0.0)
        self.assertGreater(result.length_extension_m, 0.3 * self.nozzle.contour.length_m)
        self.assertLess(result.length_extension_m, self.nozzle.contour.length_m)

    def test_evanescent_limit(self) -> None:
        """A mode far below cut-off decays as ``exp(-q x)`` of the local uniform duct.

        The correction is of the order ``1/s_nu,eta``, the first WKB term.
        """
        errors = []
        for eigenvalue in (50.0, 100.0, 200.0):
            nozzle = SupercriticalNozzle(cone(), 1.2, 1200.0, 100)
            s, mach = 2j * math.pi * 2000.0, nozzle.mach_number
            kappa, beta = eigenvalue / nozzle.contour.entrance_radius_m, 1.0 - mach * mach
            rate = s / 1200.0 * mach / beta - cmath.sqrt((s / 1200.0) ** 2 + beta * kappa ** 2) / beta
            phi, slope = nozzle.potential_at_entrance(s, eigenvalue)
            errors.append(abs(slope / phi / rate - 1.0))
        self.assertLess(errors[0], 1e-3)
        for coarse, fine in pairwise(errors):
            self.assertLess(fine, 0.3 * coarse)

    def test_default_steps_over_random_nozzles(self) -> None:
        """Also with a long cone behind a short throat arc, where equal steps lost four digits."""
        generator = random.Random(11)
        errors = []
        while len(errors) < 60:
            contraction, angle = 10.0 ** generator.uniform(0.15, 1.3), generator.uniform(8.0, 60.0)
            room = (math.sqrt(contraction) - 1.0) / (1.0 - math.cos(math.radians(angle)))
            throat = min(generator.uniform(0.2, 1.5), 0.9 * room)
            contour = cone(angle, contraction, throat, min(generator.uniform(0.0, 2.0), 0.99 * (room - throat)))
            wave = generator.uniform(0.2, 8.0) / contour.length_m
            s = 1200.0 * wave * complex(generator.uniform(-0.05, 0.1), 1.0)
            eigenvalue = generator.choice((0.0, T1, T2, R1))
            fine = SupercriticalNozzle(contour, generator.uniform(1.1, 1.4), 1200.0, 60)
            if s.real < 0.5 * fine.minimum_growth_rate_s:
                continue
            exact = fine.evaluate(s, eigenvalue).specific_admittance
            plain = SupercriticalNozzle(contour, fine.gamma, 1200.0).evaluate(s, eigenvalue).specific_admittance
            errors.append(abs(plain - exact) / (1.0 + abs(exact)))
        self.assertLess(max(errors), 1e-4)
        self.assertLess(sorted(errors)[30], 1e-6)

    def test_refinement(self) -> None:
        self.assertLess(self.nozzle.refinement_error(25000j, T1), 1e-6)
        coarse = SupercriticalNozzle(cone(), 1.2, 1200.0, 4)
        self.assertGreater(coarse.refinement_error(25000j, T1), 5.0 * self.nozzle.refinement_error(25000j, T1))

    def test_short_waves_get_more_steps(self) -> None:
        """Up to 0.10.0 every wave had about thirty steps, and between ``|s| L/c = 30`` and 100 errors reached 7 %."""
        chance = random.Random(5)
        errors: list[float] = []
        while len(errors) < 60:
            contraction, reach = 10.0 ** chance.uniform(0.15, 1.1), 10.0 ** chance.uniform(1.0, 2.0)
            try:
                contour = conical_convergent(throat_radius_m=0.05, contraction_ratio=contraction, half_angle_deg=chance.uniform(15.0, 60.0),
                                             throat_curvature_ratio=chance.uniform(0.4, 2.0), entrance_curvature_ratio=chance.uniform(0.2, 2.0))
            except RocketPropulsionError:
                continue
            nozzle, fine = (SupercriticalNozzle(contour, 1.2, 1200.0, steps) for steps in (10, 40))
            omega = reach * 1200.0 / contour.length_m
            if -0.05 * omega < 0.5 * nozzle.minimum_growth_rate_s:
                continue
            s = omega * complex(chance.uniform(-0.05, 0.05), 1.0)
            eigenvalue = chance.uniform(0.0, 1.2) * omega * contour.entrance_radius_m / 1200.0
            exact = fine.evaluate(s, eigenvalue).specific_admittance
            errors.append(abs(nozzle.evaluate(s, eigenvalue).specific_admittance - exact) / (1.0 + abs(exact)))
        self.assertLess(max(errors), 5e-5)

    def test_frequencies_beyond_the_largest_number_of_steps_are_refused(self) -> None:
        top = 1200.0 / self.nozzle.contour.length_m
        self.nozzle.evaluate(399.0j * top, T1)
        with self.assertRaises(DomainError) as caught:
            self.nozzle.evaluate(401.0j * top, T1)
        self.assertEqual(caught.exception.code, "nozzle_frequency_limit")

    def test_decay_beyond_the_regular_solution_is_refused(self) -> None:
        limit = self.nozzle.minimum_growth_rate_s
        self.assertLess(limit, 0.0)
        self.nozzle.evaluate(0.9 * limit + 10000j, T1)
        with self.assertRaises(DomainError) as caught:
            self.nozzle.evaluate(limit + 10000j, T1)
        self.assertEqual(caught.exception.code, "nozzle_decay_limit")


class Validation(unittest.TestCase):
    def test_bad_inputs(self) -> None:
        contour = cone()
        nozzle = SupercriticalNozzle(contour, 1.2, 1200.0)
        cases = (
            lambda: cone(contraction=1.0), lambda: cone(angle=90.0), lambda: cone(throat=0.0),
            lambda: cone(entrance=-0.1), lambda: cone(radius=float("nan")),
            lambda: SupercriticalNozzle(contour, 1.0, 1200.0), lambda: SupercriticalNozzle(contour, 1.2, 0.0),
            lambda: SupercriticalNozzle(contour, 1.2, 1200.0, 3), lambda: SupercriticalNozzle("x", 1.2, 1200.0),
            lambda: nozzle.evaluate(-1000j, 0.0), lambda: nozzle.evaluate(complex("nan"), 0.0),
            lambda: nozzle.evaluate(1000j, -1.0),
            lambda: ConvergentContour(0.05, 0.05, (0.0,), contour.radius_excess),
            lambda: ConvergentContour(0.05, 0.05, (0.0, 0.1), 1.0),
            lambda: SupercriticalNozzle(ConvergentContour(0.05, 0.05, (0.0, 0.1), lambda xi: -xi), 1.2, 1200.0),
        )
        for index, call in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(RocketPropulsionError):
                call()


if __name__ == "__main__":
    unittest.main()
