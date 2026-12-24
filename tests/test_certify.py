"""Proven mode counts: functions with known zeros, hard places for a count, and chambers."""

from __future__ import annotations

import cmath
import json
import math
import random
import unittest
from dataclasses import replace
from unittest import mock

import pytest

from rocket_propulsion.acoustics import certify
from rocket_propulsion.acoustics.absorbers import AbsorberRing
from rocket_propulsion.acoustics.certify import certified_count, certify_modes, enclose_zero
from rocket_propulsion.acoustics.chamber_modes import (
    AcousticChamber,
    CombustionPlane,
    _Drive,
    _Family,
    chamber_modes,
)
from rocket_propulsion.acoustics.combustion_response import (
    CombinedResponse,
    FixedFlameTemperature,
    InjectionCoupledResponse,
    InjectionStream,
    SensitiveTimeLag,
)
from rocket_propulsion.acoustics.contour_roots import Rectangle, count_zeros, zeros_in_rectangle
from rocket_propulsion.acoustics.gas_profile import UnburnedGas, stratified_flame
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent
from rocket_propulsion.acoustics.transfer_function import fit_transfer_function
from rocket_propulsion.core.errors import ConvergenceError, DomainError, FeatureUnavailableError
from rocket_propulsion.thermochemistry.combustion_instability import transverse_eigenvalue
from scripts import certified_modes
from tests.test_chamber_modes import L, engine, tuned_resonator

flint = pytest.importorskip("flint", reason="python-flint is not installed")
SQUARE = Rectangle(-1.0, 1.0, -1.0, 1.0)


def product_of(zeros, poles=()):
    """Rational function with these zeros and poles, for balls and for floating-point numbers."""
    def balls(s):
        value = flint.acb(1)
        for zero in zeros:
            value *= s - flint.acb(zero)
        for pole in poles:
            value /= s - flint.acb(pole)
        return value, abs(value)

    def floats(s):
        return math.prod((s - zero for zero in zeros), start=1.0 + 0j) / math.prod((s - pole for pole in poles), start=1.0 + 0j)

    return balls, floats


def delays(source):
    """``1 + 0.3 s + sum a_k exp(-s t_k)`` with up to five delays, which turns many times along the window."""
    weights = [complex(source.gauss(0, 1), source.gauss(0, 1)) for _ in range(source.randint(2, 5))]
    lags = [source.uniform(0.0, source.choice([3.0, 30.0])) for _ in weights]

    def balls(s):
        value = 1 + 0.3 * s + sum((flint.acb(a) * (-s * lag).exp() for a, lag in zip(weights, lags, strict=True)), flint.acb(0))
        return value, abs(value)

    def floats(s):
        return 1.0 + 0.3 * s + sum(a * cmath.exp(-s * lag) for a, lag in zip(weights, lags, strict=True))

    return balls, floats, Rectangle(-0.05, 0.4, source.uniform(0.1, 0.5), source.uniform(2.0, 3.5))


class KnownFunctions(unittest.TestCase):
    def test_polynomials_with_clusters_and_multiple_zeros(self) -> None:
        source = random.Random(3)
        for number in range(12):
            zeros = []
            while len(zeros) < 6:
                place = complex(source.uniform(-1.4, 1.4), source.uniform(-1.4, 1.4))
                if min(abs(abs(place.real) - 1.0), abs(abs(place.imag) - 1.0)) > 0.02:
                    copies, apart = source.choice([1, 1, 2, 3]), source.choice([0.0, 1e-9, 1e-6, 1e-3])
                    zeros += [place + apart * cmath.exp(2j * math.pi * k / copies) * (copies > 1) for k in range(copies)]
            balls, floats = product_of(zeros)
            inside = sum(SQUARE.contains(zero) for zero in zeros)
            with self.subTest(number=number):
                self.assertEqual(certified_count(balls, SQUARE).zeros, inside)
                self.assertEqual(count_zeros(floats, SQUARE), inside)

    def test_functions_with_delays_agree_with_the_plain_count(self) -> None:
        source = random.Random(2)
        for number in range(12):
            balls, floats, window = delays(source)
            with self.subTest(number=number):
                self.assertEqual(certified_count(balls, window).zeros, count_zeros(floats, window, maximum_evaluations=200000))

    def test_a_zero_next_to_the_edge(self) -> None:
        """A millionth of the window inside or outside is told apart; on the edge nothing is claimed."""
        for place, expected in ((1.0 - 1e-6, 1), (1.0 + 1e-6, 0)):
            with self.subTest(place=place):
                self.assertEqual(certified_count(product_of([place])[0], SQUARE).zeros, expected)
        with self.assertRaises(ConvergenceError) as caught:
            certified_count(product_of([1.0 + 0.3j])[0], SQUARE)
        self.assertEqual(caught.exception.code, "undecided")

    def test_a_pole_lowers_the_count(self) -> None:
        """The argument principle counts zeros less poles. This is said in the documentation; it cannot be seen from outside."""
        self.assertEqual(certified_count(product_of([0.2, 0.5j], [-0.4 + 0.1j])[0], SQUARE).zeros, 1)
        self.assertEqual(certified_count(product_of([0.2], [1.3 + 1.3j])[0], SQUARE).zeros, 1)

    def test_a_branch_cut_gives_no_certificate(self) -> None:
        def root(s):
            value = s.sqrt(analytic=True) - 0.5
            return value, abs(value)

        with self.assertRaises(ConvergenceError) as caught:
            certified_count(root, SQUARE, maximum_evaluations=20000)
        self.assertEqual(caught.exception.code, "undecided")
        self.assertEqual(certified_count(root, Rectangle(0.1, 1.0, -1.0, 1.0)).zeros, 1)

    def test_discs_around_zeros(self) -> None:
        balls, _ = product_of([0.3 + 0.2j, 0.3001 + 0.2j, -0.5])
        self.assertLess(enclose_zero(balls, -0.5 + 1e-13), 1e-11)
        radius = enclose_zero(balls, 0.3 + 0.2j + 1e-13)
        self.assertLess(radius, 1e-9)
        together = enclose_zero(balls, 0.30005 + 0.2j, multiplicity=2, reach=1e-2)
        self.assertTrue(5e-5 < together < 5e-3)
        with self.assertRaises(ConvergenceError):
            enclose_zero(balls, 0.9 + 0.9j)


def layered(planes: int = 16, contraction: float = 4.0, share: float = 0.12, density: float = 3.0, **changes: object) -> AcousticChamber:
    radius, sound, gas = 0.1, 1200.0, 6.0
    flame = stratified_flame(burned_density_kg_m3=gas, burned_sound_speed_m_s=sound, position_of=lambda b: 0.16 * b, planes=planes,
                             unburned=[UnburnedGas(share, density * gas, 0.6 * sound)])
    nozzle = conical_convergent(throat_radius_m=radius / math.sqrt(contraction), contraction_ratio=contraction, half_angle_deg=30.0,
                                throat_curvature_ratio=1.0, entrance_curvature_ratio=1.0)
    return AcousticChamber(radius, 0.3, sound, gas, 1.2, nozzle, flame.combustion, layers=flame.layers, **changes)


class Chambers(unittest.TestCase):
    ANSWER = CombinedResponse((SensitiveTimeLag(0.8, 2.1e-4), FixedFlameTemperature(1.2)))

    def functions(self, chamber: AcousticChamber, order: int, index: int, response: object = None):
        eigenvalue = transverse_eigenvalue(order, index)
        kappa = eigenvalue / chamber.radius_m
        family = _Family(chamber, order, (index,))
        balls = certify._BallChamber(family, eigenvalue, kappa, certify._parts(response))

        def floats(s: complex) -> complex:
            drive = _Drive(response(s) if response else 0j, (0j,) * len(family.planes))
            return family.dispersion(s, drive) * math.exp(kappa * chamber.length_m)

        return balls, floats

    def chambers(self):
        face = replace(layered(), combustion=(CombustionPlane(0.0, 1.0),), layers=())
        mixed = replace(layered(), combustion=(CombustionPlane(0.0, 0.4), CombustionPlane(0.1, 0.6)), layers=())
        return {"layered": layered(), "face": face, "mixed": mixed, "irrotational": replace(mixed, gas_injection="irrotational"),
                "closed": replace(face, nozzle=None, combustion=())}

    def test_the_function_is_that_of_the_library(self) -> None:
        source = random.Random(5)
        for name, chamber in self.chambers().items():
            for order, index in ((0, 1), (0, 2), (1, 1), (2, 1)):
                for response in (None, self.ANSWER) if chamber.combustion else (None,):
                    balls, floats = self.functions(chamber, order, index, response)
                    s = complex(source.uniform(-3000.0, 3000.0), source.uniform(6000.0, 40000.0))
                    with certify._precision(flint), self.subTest(chamber=name, order=order, index=index, answer=response is not None):
                        value = complex(balls(flint.acb(s))[0])
                        # the plain function loses digits where a wave dies out along the chamber
                        self.assertAlmostEqual(value / floats(s), 1.0, delta=1e-7 if index == 2 else 1e-10)

    def test_the_bound_holds_on_discs(self) -> None:
        source = random.Random(6)
        for name, chamber in self.chambers().items():
            for order, index in ((0, 1), (1, 1), (0, 2)):
                balls, _ = self.functions(chamber, order, index, self.ANSWER if chamber.combustion else None)
                centre = complex(source.uniform(-3000.0, 3000.0), source.uniform(9000.0, 35000.0))
                with certify._precision(flint), self.subTest(chamber=name, order=order, index=index):
                    bounds, found = balls.bounds(centre), 0
                    for radius in (10.0, 300.0, 1200.0):
                        bound = bounds(radius)
                        if bound is None or not bound.is_finite():
                            continue
                        found += 1
                        for _ in range(12):
                            s = centre + radius * source.random() ** 0.5 * cmath.exp(2j * math.pi * source.random())
                            self.assertLess(float(balls(flint.acb(s))[1].abs_upper()), float(bound) * (1.0 + 1e-12))
                    self.assertGreaterEqual(found, 2)

    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#complete_list", kind="independent_numerical_test",
                           oracle={"kind": "certified_bound", "revision": "argument principle in ball arithmetic (Arb)", "shared_dependencies": ["plane conditions of chamber_modes"]})
    def test_a_layered_chamber(self) -> None:
        for order, response in ((0, None), (1, self.ANSWER)):
            certificate = certify_modes(layered(), tangential_order=order, maximum_frequency_hz=4500.0, response=response)
            listed = chamber_modes(layered(), tangential_order=order, maximum_frequency_hz=4500.0, response=response)
            with self.subTest(order=order):
                self.assertEqual([item.mode.name for item in certificate.modes][:len(listed)], [mode.name for mode in listed])
                self.assertEqual(sum(count.zeros for count in certificate.counts), len(certificate.modes))
                self.assertTrue(all(0.0 < item.radius_s < 1e-3 for item in certificate.modes))
                self.assertGreater(certificate.nozzle_margin, 1e-9)

    def test_a_closed_chamber(self) -> None:
        certificate = certify_modes(self.chambers()["closed"], tangential_order=1, maximum_frequency_hz=5000.0)
        self.assertEqual(certificate.nozzle_margin, math.inf)
        self.assertGreater(len(certificate.modes), 1)

    def test_a_table_as_response(self) -> None:
        frequencies = [800.0 + 260.0 * k for k in range(16)]
        lag = SensitiveTimeLag(0.7, 1.8e-4)
        values = [lag(2j * math.pi * f) for f in frequencies]
        response = fit_transfer_function(frequencies, [abs(v) for v in values], [math.degrees(cmath.phase(v)) for v in values])
        certificate = certify_modes(layered(), tangential_order=1, maximum_frequency_hz=3500.0, response=response, damping_window=0.05)
        self.assertGreaterEqual(len(certificate.modes), 1)

    def test_a_missing_mode_is_noticed(self) -> None:
        with (mock.patch.object(certify, "chamber_modes", lambda *a, **k: chamber_modes(*a, **k)[1:]),
              self.assertRaises(ConvergenceError) as caught):
            certify_modes(layered(), tangential_order=0, maximum_frequency_hz=4500.0, minimum_frequency_hz=900.0)
        self.assertEqual(caught.exception.code, "count_mismatch")

    def test_what_has_no_ball_version_is_refused(self) -> None:
        injector = InjectionCoupledResponse((InjectionStream(lambda s: 0.5 + 0j, 1e-4),))
        ring = AbsorberRing(tuned_resonator(1.0), 12, 0.5 * L, 0.02 * L)
        for number, (chamber, response) in enumerate(((layered(), injector), (layered(), lambda s: 0.3 + 0j),
                                                      (engine(absorbers=(ring,)), None))):
            with self.subTest(number=number), self.assertRaises(DomainError) as caught:
                certify_modes(chamber, tangential_order=0, maximum_frequency_hz=4000.0, response=response)
            self.assertEqual(caught.exception.code, "no_ball_arithmetic")

    def test_without_the_package(self) -> None:
        with (mock.patch.object(certify, "import_module", side_effect=ImportError("no module named flint")),
              self.assertRaises(FeatureUnavailableError)):
            certify_modes(layered(), tangential_order=0, maximum_frequency_hz=4000.0)

    def test_the_precision_of_the_caller_is_kept(self) -> None:
        before = flint.ctx.prec
        certified_count(product_of([0.3])[0], SQUARE)
        self.assertEqual(flint.ctx.prec, before)


class PlainCount(unittest.TestCase):
    """The plain list against the certificate for functions with many turns."""

    def test_the_list_adds_up(self) -> None:
        source = random.Random(8)
        for number in range(6):
            balls, floats, window = delays(source)
            zeros = zeros_in_rectangle(floats, window, maximum_evaluations=200000)
            with self.subTest(number=number):
                self.assertEqual(sum(zero.multiplicity for zero in zeros), certified_count(balls, window).zeros)
                for zero in zeros[:3]:
                    self.assertLess(enclose_zero(balls, zero.value, multiplicity=zero.multiplicity), 1e-6 * abs(zero.value))


class StoredCampaign(unittest.TestCase):
    """``verification/certified_modes.json``: 200 random chambers with layered gas and five firings."""

    DATA = json.loads(certified_modes.OUTPUT.read_text("utf-8"))

    def test_no_list_is_contradicted_and_few_stay_open(self) -> None:
        found = certified_modes.summary(self.DATA)
        self.assertEqual((found["chambers"], found["contradicted"]), (200, 0))
        self.assertEqual(found["proven"] + found["undecided"], 200)
        self.assertLessEqual(found["undecided"], 4)
        self.assertEqual([item["outcome"] for item in self.DATA["firings"]], ["proven"] * 5)

    def test_the_cheapest_chamber_again(self) -> None:
        stored = min((row for row in self.DATA["chambers"] if row["outcome"] == "proven"), key=lambda row: row["seconds"])
        again = certified_modes.chamber(stored["number"])
        self.assertEqual((again["outcome"], again["modes"], again["pieces"]), ("proven", stored["modes"], stored["pieces"]))


if __name__ == "__main__":
    unittest.main()
