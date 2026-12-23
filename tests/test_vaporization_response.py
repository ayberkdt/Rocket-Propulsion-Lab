"""Vaporization response: limits, published values, and a direct solution of the drop equations."""

import cmath
import math
import unittest

from rocket_propulsion.acoustics.vaporization_response import (
    VaporizationResponse,
    heat_storage_ratio,
)
from rocket_propulsion.core.errors import RocketPropulsionError


def peak(response: VaporizationResponse) -> tuple[float, float, float]:
    """Largest real part, its frequency and that of the change of sign, as ``omega t_v``."""
    grid = [0.01 * 1.01 ** k for k in range(900)]
    values = [response(1j * x / response.mean_lifetime_s).real for x in grid]
    top = max(range(len(grid)), key=values.__getitem__)
    return values[top], grid[top], next(x for x, value in zip(grid[top:], values[top:]) if value < 0.0)


class PublishedValues(unittest.TestCase):
    def test_transfer_exponents_of_the_report(self) -> None:
        # NASA TN D-3749 lists beta = 1.36 for heptane and 4.143 for oxygen.
        for ratio, beta in ((0.44367, 1.36), (0.90821, 4.143)):
            self.assertAlmostEqual(VaporizationResponse(1e-3, ratio, 1.0).transfer_exponent, beta, delta=1e-3)

    def test_linear_peak_of_heptane(self) -> None:
        # Heptane at 0.92 MPa vapour pressure, about 460 K; the report states a peak of 0.42.
        storage = heat_storage_ratio(liquid_heat_capacity_j_kg_k=2900.0, latent_heat_j_kg=230e3, temperature_k=460.0,
                                     vapor_gas_constant_j_kg_k=8.314462618 / 0.1002)
        self.assertAlmostEqual(storage, 0.96, delta=0.02)
        value, place, sign = peak(VaporizationResponse(1e-3, 0.44367, storage))
        self.assertAlmostEqual(value, 0.42, delta=0.01)
        # Place of the peak and of the change of sign over the half-life: 0.4 and 1.4 in the numerical part.
        self.assertAlmostEqual(4.5 * place / (2.0 * math.pi), 0.4, delta=0.1)
        self.assertAlmostEqual(4.5 * sign / (2.0 * math.pi), 1.4, delta=0.4)


class DropEquations(unittest.TestCase):
    def test_against_a_time_integration(self) -> None:
        response = VaporizationResponse(2e-4, 0.6, 0.7)
        beta, lifetime, storage = response.transfer_exponent, 2e-4, 0.7 * 2e-4
        for frequency in (300.0, 1500.0, 6000.0):
            omega, steps = 2.0 * math.pi * frequency, 4000
            h = 1.0 / (frequency * steps)

            def rates(t: float, mass: complex, vapor: complex, omega: float = omega) -> tuple[complex, complex, complex]:
                pressure = cmath.exp(1j * omega * t)
                rate = 0.5 * mass + 0.5 * pressure + beta * (vapor - pressure)
                return -rate / lifetime, (0.5 * mass + 0.5 * pressure - rate) / storage, rate

            mass = vapor = 0j
            periods = max(6, round(12.0 * lifetime * frequency) + 4)
            for k in range(periods * steps):
                t = k * h
                a = rates(t, mass, vapor)
                b = rates(t + 0.5 * h, mass + 0.5 * h * a[0], vapor + 0.5 * h * a[1])
                mass, vapor = mass + h * b[0], vapor + h * b[1]
            t = periods * steps * h
            with self.subTest(frequency=frequency):
                self.assertAlmostEqual(rates(t, mass, vapor)[2] / cmath.exp(1j * omega * t), response(1j * omega),
                                       delta=2e-3)

    def test_limits(self) -> None:
        response = VaporizationResponse(1e-3, 0.5, 0.8)
        self.assertLess(abs(response(1e-6j)), 1e-6)
        self.assertAlmostEqual(response(1e9j), 0.5 - response.transfer_exponent, delta=1e-5)

    def test_half_life(self) -> None:
        self.assertAlmostEqual(VaporizationResponse.from_half_life(4.5e-3, 0.5, 0.8).mean_lifetime_s, 1e-3, delta=1e-15)

    def test_bad_inputs(self) -> None:
        for bad in ((0.0, 0.5, 1.0), (1e-3, 1.0, 1.0), (1e-3, 0.0, 1.0), (1e-3, 0.5, -1.0), (True, 0.5, 1.0)):
            with self.subTest(bad=bad), self.assertRaises(RocketPropulsionError):
                VaporizationResponse(*bad)


if __name__ == "__main__":
    unittest.main()
