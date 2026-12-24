"""Parts of the acoustic models that no other test looked at.

Random faults in the source (``scripts/physics_faults.py``) showed which ones: branches for small numbers and for
nearly singular equations, sums whose tail counts little, and the search window of a chamber larger than those in the
other tests. Each part is held against a calculation made here.
"""

from __future__ import annotations

import cmath
import math
import random
import unittest
from decimal import Decimal, localcontext
from unittest.mock import patch

from scipy.special import jnp_zeros
from test_chamber_modes import L, R, contour, engine

from rocket_propulsion.acoustics import chamber_modes as solver
from rocket_propulsion.acoustics import nozzle_admittance
from rocket_propulsion.acoustics.absorbers import AbsorberRing, CavityGas, HelmholtzResonator
from rocket_propulsion.acoustics.chamber_modes import chamber_modes, transverse_eigenvalue


def resonator(size: float) -> HelmholtzResonator:
    """An opening 6 mm wide and 12 mm long times ``size``; the viscosity grows alike, so the losses stay similar."""
    area = 0.25 * math.pi * 0.006**2
    volume = area / ((2.0 * math.pi * 3520.0 / 800.0) ** 2 * 0.015)
    return HelmholtzResonator(0.006 * size, 0.012 * size, volume * size**3, 0.003 * size, 1.5, CavityGas(6.0, 800.0, 1.2, 8e-5 * size, 0.7))


class Absorbers(unittest.TestCase):
    def test_share_of_the_slot_that_is_open(self) -> None:
        ring = AbsorberRing(resonator(1.0), 24, 0.02, 0.010)
        self.assertAlmostEqual(ring.open_area_fraction(0.1), 24 * 0.25 * math.pi * 0.006**2 / (2.0 * math.pi * 0.1 * 0.010), places=14)

    def test_a_large_chamber_has_the_modes_of_a_small_one(self) -> None:
        """Eight times the size, 1.6 m across: every frequency and every growth rate is one eighth."""
        def modes(size: float) -> list[tuple[float, float]]:
            chamber = engine(radius_m=R * size, length_m=L * size, nozzle=contour(radius=R * size),
                             absorbers=(AbsorberRing(resonator(size), 24, 0.02 * size, 0.010 * size),))
            return [(mode.frequency_hz * size, mode.growth_rate_s * size)
                    for mode in chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=5200.0 / size)]

        small, large = modes(1.0), modes(8.0)
        self.assertGreaterEqual(len(small), 3)
        self.assertEqual(len(small), len(large))
        for a, b in zip(small, large, strict=True):
            self.assertAlmostEqual(b[0] / a[0], 1.0, places=9)
            self.assertAlmostEqual(b[1] / a[1], 1.0, places=7)

    def test_a_mode_is_followed_with_the_orders_that_a_few_absorbers_excite(self) -> None:
        """Three absorbers couple 1T with the tangential order 2, which propagates above 5.8 kHz.

        A mode that is followed without a change stays where it is, if the window ended just above it.
        """
        chamber = engine(absorbers=(AbsorberRing(resonator(1.0), 3, 0.02, 0.010),))
        highest = [mode.frequency_hz for mode in chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=7500.0) if mode.frequency_hz > 4600.0]
        self.assertGreater(len(highest), 1)
        for frequency in highest:
            mode = chamber_modes(chamber, tangential_order=1, minimum_frequency_hz=0.9 * frequency, maximum_frequency_hz=1.02 * frequency)[-1]
            followed = solver.follow_mode(chamber, mode)
            with self.subTest(mode.name):
                self.assertAlmostEqual(followed.imag / (2.0 * math.pi * mode.frequency_hz), 1.0, delta=3e-6)
                self.assertAlmostEqual(followed.real / mode.growth_rate_s, 1.0, delta=1e-4)

    def test_what_the_window_does_to_a_chamber_with_few_absorbers(self) -> None:
        """More azimuthal orders are coupled when the window reaches higher. The guide states how much that changes."""
        def second_mode(absorbers: int, top: float) -> float:
            chamber = engine(absorbers=(AbsorberRing(resonator(1.0), absorbers, 0.02, 0.010),))
            return next(mode for mode in chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=top) if mode.name == "1T-b").growth_rate_s

        self.assertAlmostEqual(second_mode(3, 3900.0), -250.1, delta=0.1)
        self.assertAlmostEqual(second_mode(3, 14000.0), -280.2, delta=0.1)
        self.assertAlmostEqual(second_mode(12, 14000.0), second_mode(12, 3900.0), places=6)

    def test_near_field_of_a_slot(self) -> None:
        """The sum over radial orders with the eigenvalues of SciPy, where the library takes an expansion.

        The library ends the sum for the loss at 1500 orders. For a slot at the face the others would add 0.3 % of it
        here and change growth rates by less than 0.1 %.
        """
        radius, width = 0.1, 0.01
        for order in (0, 1, 2):
            eigenvalues = [0.0, *jnp_zeros(0, 1000)] if order == 0 else [*jnp_zeros(order, 1001)]
            self.assertAlmostEqual(eigenvalues[3], transverse_eigenvalue(order, 4), places=9)
            for start, normal in ((0.0, True), (0.03, False)):
                mass = loss = 0.0
                for value in eigenvalues[3:]:
                    decay = value / radius
                    norm = 2.0 / (radius * (1.0 - (order / value) ** 2))
                    x = decay * width
                    mean = -math.expm1(-x) / x
                    image = (mean * math.exp(-decay * start)) ** 2
                    mass += norm / (2.0 * decay) * (2.0 * (1.0 - mean) / x + image)
                    loss += 0.5 * norm * image * (1.0 if normal else -1.0)
                # The orders beyond 1001 count by 1/q^2, with q R close to a multiple of pi.
                rest = [1.0 / (index + 0.5 * order - 0.75) ** 2 for index in range(1002, 200_000)]
                mass += 2.0 * radius / (math.pi**2 * width) * math.fsum(rest)
                if start == 0.0:
                    loss += radius / (math.pi * width) ** 2 * math.fsum(rest[:1500 - 1001])
                found = solver._near_field(order, 3, radius, width, start, normal)
                with self.subTest(order=order, start=start):
                    self.assertAlmostEqual(found[0] / mass, 1.0, delta=5e-5)
                    self.assertAlmostEqual(found[1] / loss, 1.0, delta=5e-5)


class SmallNumbersAndNearlySingularEquations(unittest.TestCase):
    def test_mean_of_an_exponential(self) -> None:
        for size in (0.0, 1e-9, 1e-4, 0.0099, 0.0101, 0.3, 1.0):
            for turn in range(8):
                z = cmath.rect(size, turn * math.pi / 4.0)
                series = sum(z**k / math.factorial(k + 1) for k in range(24))
                self.assertLess(abs(solver._mean_exponential(z) - series), 2e-13, z)

    def test_vector_of_a_singular_matrix(self) -> None:
        chance = random.Random(4)
        for size in (2, 3, 4):
            for _ in range(10):
                matrix = [[complex(chance.gauss(0, 1), chance.gauss(0, 1)) for _ in range(size)] for _ in range(size)]
                wanted = [complex(chance.gauss(0, 1), chance.gauss(0, 1)) for _ in range(size)]
                for row in matrix:  # the last column makes the product zero
                    row[-1] = -sum(a * b for a, b in zip(row[:-1], wanted[:-1], strict=True)) / wanted[-1]
                vector = solver._null_vector(matrix)
                self.assertAlmostEqual(max(abs(value) for value in vector), 1.0, places=12)
                for row in matrix:
                    self.assertLess(abs(sum(a * b for a, b in zip(row, vector, strict=True))), 1e-11)

    def test_mach_number_of_a_contour(self) -> None:
        """``1 - M`` against the area relation in forty digits, from the throat to an area of 90 000."""
        chance = random.Random(1)
        nozzle_admittance._subsonic_mach_deficit(1.0419356069430758e-10, 1.514078541714427)  # with a wrong slope the search did not end here
        with localcontext() as context:
            context.prec = 40
            for _ in range(200):
                excess, gamma = 10.0 ** chance.uniform(-15.0, 2.5), chance.uniform(1.05, 1.67)
                found = nozzle_admittance._subsonic_mach_deficit(excess, gamma)
                deficit, g = Decimal(found), Decimal(gamma)
                for _ in range(8):  # Newton's method from the result of the library
                    mach = 1 - deficit
                    inside = 1 + (g - 1) / 2 * mach**2
                    left = (g + 1) / (2 * (g - 1)) * (2 * inside / (g + 1)).ln() - mach.ln() - 2 * (1 + Decimal(excess)).ln()
                    deficit -= left / (deficit * (2 - deficit) / (mach * inside))
                self.assertLess(abs(float(Decimal(found) / deficit) - 1.0), 1e-14 + 1e-15 / float(deficit), (excess, gamma))

    def test_a_singular_block_in_a_step_through_the_nozzle(self) -> None:
        """The solution depends analytically on the frequency, so its value is the mean over a circle around it.

        At the centre the first block of one step is singular, and the step is solved with pivoting. On the circle all
        blocks are eliminated in the ordinary way.
        """
        flow = engine(nozzle=contour(angle=30.0)).nozzle_flow
        constant, tried = nozzle_admittance._C[0][0], 0
        with patch.object(nozzle_admittance, "_pivoted_step", wraps=nozzle_admittance._pivoted_step) as pivoted:
            for eigenvalue in (0.0, 1.8411837813406593, 5.331442773525033, 8.536316366346286):
                for p, b, u, v, *_ in flow._stations:  # (constant + p s)^2 = b (u s^2 + v k^2)
                    square, half = p * p - b * u, constant * p
                    part = half * half - square * (constant * constant - b * v * eigenvalue**2)
                    for s in ((-half + sign * math.sqrt(part)) / square for sign in (1.0, -1.0) if part >= 0.0):
                        if not 0.94 * flow.minimum_growth_rate_s < s < 0.0:
                            continue
                        pivoted.reset_mock()
                        centre = flow.potential_at_entrance(complex(s), eigenvalue)
                        self.assertEqual(pivoted.call_count, 1)
                        circle = [flow.potential_at_entrance(s + cmath.rect(300.0, math.pi * (k + 0.5) / 12), eigenvalue) for k in range(24)]
                        self.assertEqual(pivoted.call_count, 1)
                        for side in (0, 1):
                            self.assertLess(abs(centre[side] * 24 / sum(value[side] for value in circle) - 1.0), 1e-9, (s, eigenvalue))
                        tried += 1
        self.assertGreater(tried, 3)


if __name__ == "__main__":
    unittest.main()
