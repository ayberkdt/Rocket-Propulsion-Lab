"""Proven bounds of the smallest interaction index: polynomials with known zeros, chambers, and curves that are wrong on purpose."""

from __future__ import annotations

import cmath
import json
import math
import random
import unittest
from dataclasses import replace

import pytest

from rocket_propulsion.acoustics import certify, certify_index
from rocket_propulsion.acoustics.absorbers import AbsorberRing
from rocket_propulsion.acoustics.certify_index import certify_interaction_index
from rocket_propulsion.acoustics.chamber_modes import _Family, chamber_modes, neutral_curve
from rocket_propulsion.acoustics.combustion_response import SensitiveTimeLag
from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.thermochemistry.combustion_instability import transverse_eigenvalue
from scripts import certified_modes
from tests.test_certify import layered
from tests.test_chamber_modes import engine, tuned_resonator
from verification.euler_modes import compare

flint = pytest.importorskip("flint", reason="python-flint is not installed")


class Polynomials(unittest.TestCase):
    def test_zeros_inside_and_outside_the_disc(self) -> None:
        source = random.Random(4)
        for number in range(200):
            zeros = [source.choice([0.3, 0.999, 1.001, 1.5, 4.0]) * cmath.exp(2j * math.pi * source.random()) for _ in range(source.randint(1, 9))]
            with self.subTest(number=number), certify._precision(flint):
                polynomial = flint.acb_poly([complex(source.gauss(0, 1), source.gauss(0, 1))])
                for zero in zeros:
                    polynomial *= flint.acb_poly([-flint.acb(zero), 1])
                self.assertIs(certify_index._zero_in_disc(polynomial.coeffs()), any(abs(zero) < 1.0 for zero in zeros))

    def test_a_zero_on_the_circle_is_not_decided(self) -> None:
        with certify._precision(flint):
            for others in ([], [2.0], [0.0 + 3.0j, -1.7]):
                polynomial = flint.acb_poly([1])
                for zero in [1.0j, *others]:
                    polynomial *= flint.acb_poly([-flint.acb(zero), 1])
                spread = flint.arb(0, 1e-20)
                self.assertIsNone(certify_index._zero_in_disc([item + flint.acb(spread, spread) for item in polynomial.coeffs()]))


class Chambers(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.chamber = layered(planes=6)
        cls.modes = chamber_modes(cls.chamber, tangential_order=1, maximum_frequency_hz=5000.0)
        cls.curves = [neutral_curve(cls.chamber, mode, points=21) for mode in cls.modes[:3]]

    def test_the_smallest_index_is_enclosed(self) -> None:
        for curve in self.curves:
            with self.subTest(mode=curve.mode.name):
                proof = certify_interaction_index(self.chamber, curve, gap=1e-4)
                least = curve.minimum_interaction_index
                self.assertAlmostEqual(proof.insufficient_index / least, 1.0 - 1e-4, 12)
                self.assertAlmostEqual(proof.sufficient_index / least, 1.0, 12)
                self.assertLess(proof.insufficient_index, proof.sufficient_index)
                self.assertEqual((proof.minimum_frequency_hz, proof.maximum_frequency_hz), (curve.points[0].frequency_hz, curve.points[-1].frequency_hz))

    def test_the_modes_say_the_same(self) -> None:
        """With 1 % less than the proven index the mode is damped for every lag, and with 1 % more it grows for that of the curve."""
        curve = self.curves[0]
        proof = certify_interaction_index(self.chamber, curve)

        def largest_growth(index: float, lag: float) -> float:
            found = chamber_modes(self.chamber, tangential_order=1, minimum_frequency_hz=proof.minimum_frequency_hz,
                                  maximum_frequency_hz=proof.maximum_frequency_hz, response=SensitiveTimeLag(index, lag))
            return max((mode.growth_rate_s for mode in found), default=-math.inf)

        for k in range(12):
            self.assertLess(largest_growth(0.99 * proof.insufficient_index, (k + 0.5) / 12.0 / curve.mode.frequency_hz), 0.0)
        self.assertGreater(largest_growth(1.01 * proof.sufficient_index, curve.critical_time_lag_s), 0.0)

    def test_a_curve_with_too_large_an_index_is_contradicted(self) -> None:
        curve = replace(self.curves[0], minimum_interaction_index=1.01 * self.curves[0].minimum_interaction_index)
        with self.assertRaises(ConvergenceError) as caught:
            certify_interaction_index(self.chamber, curve)
        self.assertEqual(caught.exception.code, "smaller_index")
        details = caught.exception.details
        self.assertAlmostEqual(details["frequency_hz"], curve.critical_frequency_hz, delta=0.01 * curve.critical_frequency_hz)
        self.assertTrue(0.999 < details["interaction_index"] / self.curves[0].minimum_interaction_index < 1.01)

    def test_the_lag_of_the_curve_is_only_a_start(self) -> None:
        """The response that sustains the mode is found again and proven, also from a lag that is wrong."""
        curve = self.curves[0]
        proof = certify_interaction_index(self.chamber, replace(curve, critical_time_lag_s=1.2 * curve.critical_time_lag_s))
        self.assertAlmostEqual(proof.sufficient_index / curve.minimum_interaction_index, 1.0, 12)

    def test_the_coefficients_are_those_of_the_library(self) -> None:
        """The polynomial at one frequency against the dispersion function of the library for other responses, and on a piece."""
        family, eigenvalue = _Family(self.chamber, 1, (1,)), transverse_eigenvalue(1, 1)
        work = certify_index._Responses(family, eigenvalue, 0.7, flint, 1000)
        omega = 2.0 * math.pi * self.modes[0].frequency_hz
        with certify._precision(flint, work.bits):
            polynomial = flint.acb_poly(work.at(1j * omega))
            (along, tails), _, _ = work.along(1j * (omega - 40.0), 1j * (omega + 40.0), 100.0)
            for response in (0j, 0.4 - 0.3j, -1.2 + 2.0j):
                z = 1 - flint.acb(response) / 0.7
                wanted = family.dispersion(1j * omega, family.quiet._replace(local=response)) * math.exp(eigenvalue / self.chamber.radius_m * self.chamber.length_m)
                self.assertAlmostEqual(complex(polynomial(z)) / wanted, 1.0, delta=1e-10)
                there = sum((item(flint.arb(0)) + tail) * z ** k for k, (item, tail) in enumerate(zip(along, tails, strict=True)))
                self.assertTrue(there.overlaps(polynomial(z)))
            self.assertAlmostEqual(work.smallest_index(1j * omega), min(
                abs(r) ** 2 / (2.0 * r.real) for r in (complex(0.7 * (1 - zero)) for zero in polynomial.roots()) if r.real > 0.0), 9)

    def test_a_neighbouring_mode_in_the_range(self) -> None:
        """Chamber 5 of the stored study: at the lower end of the range of 2T1L the mode 2T needs less."""
        case = certified_modes.cases()[5]
        built, _ = compare.library_chamber(case, 1.0, certified_modes.PLANES)
        modes = {mode.name: mode for mode in chamber_modes(built, tangential_order=case.order, maximum_frequency_hz=6000.0)}
        curve = neutral_curve(built, modes["2T1L"])
        with self.assertRaises(ConvergenceError) as caught:
            certify_interaction_index(built, curve)
        details = caught.exception.details
        lower = neutral_curve(built, modes["2T"])
        near = min(lower.points, key=lambda point: abs(point.frequency_hz - details["frequency_hz"]))
        self.assertAlmostEqual(near.time_lag.interaction_index, details["interaction_index"], delta=0.02)
        narrow = neutral_curve(built, modes["2T1L"], relative_span=0.03)
        self.assertGreater(certify_interaction_index(built, narrow).insufficient_index, 0.476)

    def test_refusals(self) -> None:
        ring = AbsorberRing(tuned_resonator(1.0), 12, 0.5 * self.chamber.length_m, 0.02 * self.chamber.length_m)
        curve = self.curves[0]
        for chamber, wanted, code in ((replace(self.chamber, absorbers=(ring,)), curve, "no_ball_arithmetic"),
                                      (self.chamber, replace(curve, minimum_interaction_index=None), "physical_domain")):
            with self.subTest(code=code), self.assertRaises(DomainError) as caught:
                certify_interaction_index(chamber, wanted)
            self.assertEqual(caught.exception.code, code)
        with self.assertRaises(DomainError):
            certify_interaction_index(self.chamber, curve, gap=0.9)
        with self.assertRaises(DomainError):
            certify_interaction_index(engine(nozzle=None, combustion=()), curve)
        fast = replace(curve, points=tuple(replace(point, frequency_hz=30.0 * point.frequency_hz) for point in curve.points))
        with self.assertRaises(DomainError) as caught:
            certify_interaction_index(self.chamber, fast)
        self.assertEqual(caught.exception.code, "nozzle_frequency_limit")
        with self.assertRaises(ConvergenceError) as undecided:
            certify_interaction_index(self.chamber, neutral_curve(self.chamber, self.modes[0], relative_span=0.3), maximum_evaluations=100)
        self.assertEqual(undecided.exception.code, "undecided")


class Study(unittest.TestCase):
    """``verification/certified_modes.json``: the smallest index for the modes of the same 200 random chambers."""

    DATA = json.loads(certified_modes.OUTPUT.read_text("utf-8"))

    def test_every_index_is_proven_or_a_neighbour_needs_less(self) -> None:
        found = certified_modes.index_summary(self.DATA)
        self.assertEqual((found["chambers"], found["undecided"], found["unexplained"]), (certified_modes.CHAMBERS, 0, 0))
        self.assertGreaterEqual(found["proven"], 0.95 * found["curves"])

    def test_two_chambers_again(self) -> None:
        for number in (5, 6):
            stored = [{key: value for key, value in row.items() if key != "seconds"} for row in self.DATA["indices"] if row["number"] == number]
            again = [{key: value for key, value in row.items() if key != "seconds"} for row in certified_modes.indices(number)]
            self.assertEqual([row["outcome"] for row in again], [row["outcome"] for row in stored])
            for one, two in zip(again, stored, strict=True):
                self.assertAlmostEqual(one["interaction_index"] / two["interaction_index"], 1.0, 9)


if __name__ == "__main__":
    unittest.main()
