"""Proven mode counts: functions with known zeros, hard places for a count, and chambers."""

from __future__ import annotations

import cmath
import json
import math
import random
import unittest
from dataclasses import replace
from unittest import mock

import mpmath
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

    def test_what_a_polynomial_leaves_out(self) -> None:
        """``1 + c T_15`` is one at all points where it is evaluated. The bound has to give what is missed, from the largest value on the ellipse."""
        order, share = certify._NODES, 1e-4

        class Hidden:
            def __call__(self, s):
                even = flint.arb(share) * flint.acb.chebyshev_t(s, order) + 1
                return even, abs(even)

            def bounds(self, centre):
                def bound(radius):
                    rho = radius + math.sqrt(max(radius * radius - 1.0, 0.0))  # the piece has the half-length one
                    return (1.0 + 0.5 * share * (rho ** order + rho ** -order),) * 2 if rho < 100.0 else None

                return bound

        with certify._precision(flint):
            found, longest, _ = certify._Enclosure(Hidden(), flint, 1000).polynomial(-1.0 + 0j, 1.0 + 0j, 1.0)
        self.assertGreaterEqual(longest, 2.0)
        polynomial, tail, _ = found
        self.assertLess(float(abs(polynomial(flint.arb(0.3)) - 1).upper()), 1e-15)
        self.assertTrue(share <= float(tail) <= 10.0 * share, float(tail))

    def test_discs_around_zeros(self) -> None:
        balls, _ = product_of([0.3 + 0.2j, 0.3001 + 0.2j, -0.5])
        self.assertLess(enclose_zero(balls, -0.5 + 1e-13), 1e-11)
        radius = enclose_zero(balls, 0.3 + 0.2j + 1e-13)
        self.assertLess(radius, 1e-9)
        together = enclose_zero(balls, 0.30005 + 0.2j, multiplicity=2, reach=1e-2)
        self.assertTrue(5e-5 < together < 5e-3)
        with self.assertRaises(ConvergenceError):
            enclose_zero(balls, 0.9 + 0.9j)


def layered(planes: int = 16, contraction: float = 4.0, share: float = 0.12, density: float = 3.0, arcs: float = 1.0, **changes: object) -> AcousticChamber:
    radius, sound, gas = 0.1, 1200.0, 6.0
    flame = stratified_flame(burned_density_kg_m3=gas, burned_sound_speed_m_s=sound, position_of=lambda b: 0.16 * b, planes=planes,
                             unburned=[UnburnedGas(share, density * gas, 0.6 * sound)])
    nozzle = conical_convergent(throat_radius_m=radius / math.sqrt(contraction), contraction_ratio=contraction, half_angle_deg=30.0,
                                throat_curvature_ratio=arcs, entrance_curvature_ratio=arcs)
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
                "closed": replace(face, nozzle=None, combustion=()), "fast": layered(contraction=1.4, share=0.02, arcs=0.5)}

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

    def discs(self):
        """Random centres for every chamber, with the function there, and the radii as shares of the distance from zero."""
        source = random.Random(6)
        for name, chamber in self.chambers().items():
            for order, index in ((0, 1), (1, 1), (0, 2)):
                balls, _ = self.functions(chamber, order, index, self.ANSWER if chamber.combustion else None)
                centre = complex(source.uniform(-3000.0, 3000.0), source.uniform(9000.0, 35000.0))
                around = [centre + radius * abs(centre) * source.random() ** 0.5 * cmath.exp(2j * math.pi * source.random())
                          for radius in (0.02, 0.1, 0.3) for _ in range(6)]
                yield {"chamber": name, "order": order, "index": index}, balls, centre, around

    def test_the_bound_holds_on_discs(self) -> None:
        """At the centre it is the value itself, which is what makes long pieces of the edge possible."""
        for name, balls, centre, around in self.discs():
            with certify._precision(flint), self.subTest(**name):
                bounds = balls.bounds(centre)
                value, parts = (float(item.abs_upper()) for item in balls(flint.acb(centre)))
                size, largest = bounds(1e-6 * abs(centre))
                self.assertTrue(value <= size <= 1.001 * value + 1e-3 * parts)
                self.assertTrue(parts <= largest <= 1.001 * parts)
                found = 0
                for s in around:
                    bound = bounds(abs(s - centre) * (1.0 + 1e-12))
                    if bound is not None:
                        found += 1
                        value, parts = (float(item.abs_upper()) for item in balls(flint.acb(s)))
                        self.assertTrue(value <= bound[0] and parts <= bound[1], (s, value, parts, bound))
                self.assertGreaterEqual(found, 12)

    def test_the_coordinates_stay_within_their_bounds(self) -> None:
        """A state in the two solutions at the centre, for the chamber and for the nozzle, and what follows from both for the function."""
        for name, balls, centre, around in self.discs():
            with certify._precision(flint, balls.bits), self.subTest(**name):
                bounds = balls.bounds(centre)
                sides = [(bounds.chamber_frames, bounds.along_chamber, balls.in_chamber)]
                if bounds.nozzle is not None:
                    sides.append((bounds.nozzle[0], bounds.along_nozzle, balls.nozzle))
                for s in around:
                    coordinates = []
                    for frames, along, state in sides:
                        (phi, slope), (a, b, c, d) = state(flint.acb(s)), frames.states[-1]
                        size = a * d - b * c
                        coordinates.append([certify._above(item) for item in ((d * phi - b * slope) / size, (a * slope - c * phi) / size)])
                        bound = along(abs(s - centre) * (1.0 + 1e-12))
                        if bound is not None:
                            self.assertTrue(all(exact <= most * (1.0 + 1e-9) for exact, most in zip(coordinates[-1], bound, strict=True)))
                    value, parts = (float(item.abs_lower()) for item in balls(flint.acb(s)))
                    whole, largest = bounds.joined(coordinates[0], coordinates[1] if len(coordinates) == 2 else (1.0, 0.0))
                    self.assertTrue(value <= whole and parts <= largest, (value, whole, parts, largest))

    @staticmethod
    def exact(balls, bounds, s):
        """Matrices of the steps at ``s`` in the order of the bounds, for the chamber and for the nozzle."""
        values, steps, chamber = balls.evaluated(balls.basis(s)), iter(bounds.chamber_steps), []
        for number, gas, length in balls.path():
            if number is None:
                done = 0.0
                while done < 0.999 * length:
                    step = next(steps)
                    chamber.append(balls.advance(gas, s, step.length))
                    done += step.length
            else:
                next(steps)
                a, b, c, d = values[2 + 8 * number:6 + 8 * number]
                size = a * d - b * c
                chamber.append(certify._product((d / size, -b / size, -c / size, a / size), values[6 + 8 * number:10 + 8 * number]))
        return chamber, [tuple(item(s) / size(s) for item in elements) for elements, size in balls.march]

    def test_the_even_functions_on_both_sides_of_their_series(self) -> None:
        """``cosh(q l)`` and ``sinh(q l)/q`` against sixty digits: next to zero, in the series, at its end and beyond."""
        balls, _ = self.functions(self.chambers()["closed"], 1, 1)
        length = 0.375
        with certify._precision(flint, balls.bits), mpmath.workdps(60):
            for size in (0.0, 1e-30, 1e-9, 4e-7, 0.999e-6, 1.001e-6, 1e-3, 2.0, 400.0):
                for turn in range(8):
                    square = size / length**2 * cmath.exp(1j * (0.1 + 0.25 * math.pi * turn))
                    root = mpmath.sqrt(mpmath.mpc(square))
                    exact = mpmath.cosh(root * length), mpmath.sinh(root * length) / root if root else mpmath.mpf(length)
                    for ball, value in zip(balls.even_functions(flint.acb(square), length), exact, strict=True):
                        with self.subTest(size=size, turn=turn):
                            self.assertTrue(ball.overlaps(flint.acb(*(flint.arb(mpmath.nstr(part, 55)) for part in (mpmath.re(value), mpmath.im(value))))))
                            self.assertLess(float(ball.rad()), 1e-20 * (1.0 + abs(complex(value))))

    def test_every_step_alone(self) -> None:
        """Change of the coordinates by each stretch, plane and piece of nozzle, element by element, against the matrices themselves."""
        closest = {}
        for name, balls, centre, around in self.discs():
            with certify._precision(flint, balls.bits), self.subTest(**name):
                bounds = balls.bounds(centre)
                for s in around:
                    radius = abs(s - centre) * (1.0 + 1e-12)
                    chamber, nozzle = self.exact(balls, bounds, flint.acb(s))
                    parts = [(bounds.chamber_frames, bounds.chamber_steps, chamber, bounds.shares(radius))]
                    if bounds.nozzle is not None:
                        parts.append((*bounds.nozzle, nozzle, bounds.powers(radius)))
                        self.assertEqual(len(bounds.powers(2.0)), max(len(item) for step in bounds.nozzle[1] for item in step.above))
                    for frames, steps, matrices, shares in parts:
                        for number, (step, matrix) in enumerate(zip(steps, matrices, strict=True)):
                            (a, b, c, d), before = frames.states[number + 1], frames.states[number]
                            size = a * d - b * c
                            exact = certify._product((d / size, -b / size, -c / size, a / size), certify._product(matrix, before))
                            for column, unit in enumerate(((1.0, 0.0), (0.0, 1.0))):
                                bound = step(shares, *unit)
                                if bound is None:
                                    continue
                                for row in (0, 1):
                                    found = float(abs(exact[2 * row + column]).lower())
                                    self.assertLessEqual(found, bound[row] * (1.0 + 1e-9), (type(step).__name__, number, row, column))
                                    key = type(step).__name__, row, column
                                    moved, most = float(abs(exact[2 * row + column] - unit[row]).mid()), bound[row] - unit[row]
                                    closest[key] = max(closest.get(key, 0.0), moved / most if most > 1e-12 else 0.0)
        # The bounds are not only above the change but near it, so that a forgotten part would show.
        self.assertEqual({key[0] for key in closest}, {"_Stretch", "_Crossing", "_Passage"})
        for key, share in closest.items():
            self.assertGreater(share, 0.9 if key[0] != "_Stretch" else 0.6, key)

    def test_the_state_at_the_face_and_at_the_throat(self) -> None:
        """The same for the two ends, where the coordinates start. No step follows, or one that changes nothing."""
        idle = certify._Passage(([0.0],) * 4, [0.0])
        for name, balls, centre, around in self.discs():
            with certify._precision(flint, balls.bits), self.subTest(**name):
                bounds = balls.bounds(centre)
                bounds.chamber_steps = []
                ends = [(bounds.chamber_frames, bounds.along_chamber, lambda s, balls=balls: balls.evaluated(balls.basis(s))[:2])]
                if bounds.nozzle is not None:
                    bounds.nozzle = bounds.nozzle[0], [idle]
                    sound = balls.family.chamber.nozzle_flow._throat_sound_speed
                    ends.append((bounds.nozzle[0], bounds.along_nozzle, lambda s, sound=sound: (flint.acb(1), -s / sound / sound)))
                for frames, along, state in ends:
                    a, b, c, d = frames.states[0]
                    nearest, size = 0.0, a * d - b * c
                    for s in around:
                        (phi, slope), bound = state(flint.acb(s)), along(abs(s - centre) * (1.0 + 1e-12))
                        exact = [abs(item) for item in ((d * phi - b * slope) / size, (a * slope - c * phi) / size)]
                        for item, most in zip(exact, bound, strict=True):
                            self.assertLessEqual(float(item.lower()), most * (1.0 + 1e-9))
                        nearest = max(nearest, float(exact[1].mid()) / bound[1] if bound[1] > 1e-12 else 1.0)
                    self.assertGreater(nearest, 0.9)

    def test_a_state_that_dies_out_and_grows_again(self) -> None:
        """Then the two solutions are others than the state itself, and the coordinates of the state are given."""
        with certify._precision(flint, 200):
            for impurity, itself in ((0.0, True), (1e-12, False), (1.0, True)):
                with self.subTest(impurity=impurity):
                    even, odd = flint.acb(2.3).cosh(), flint.acb(2.3).sinh()
                    phi, slope = flint.acb(1), impurity - flint.acb(1)  # exp(-z) with a little exp(z)
                    frames = certify._Frames((phi, slope), [(even, odd, odd, even)] * 20, [1.0] * 21)
                    self.assertTrue(frames.sound)
                    self.assertEqual(frames.start == (1.0, 0.0), itself)
                    self.assertLess(max(size[0] * size[3] / least for size, least in zip(frames.sizes, frames.least, strict=True)), 1e4)
                    a, b, c, d = frames.states[0]
                    for exact, bound in zip(((d * phi - b * slope) / (a * d - b * c), (a * slope - c * phi) / (a * d - b * c)), frames.start, strict=True):
                        self.assertLessEqual(float(abs(exact).lower()), bound)
                        self.assertLessEqual(bound, float(abs(exact).upper()) * (1.0 + 1e-9) + 1e-30)

    def test_a_disc_without_a_bound(self) -> None:
        """Around zero the shed vorticity has no bound, and a centre without coordinates gives none at all."""
        balls, _ = self.functions(layered(), 1, 1, self.ANSWER)
        with certify._precision(flint):
            bounds = balls.bounds(500.0 + 9000.0j)
            self.assertIsNone(bounds(9100.0))
            bounds.sound = False
            self.assertIsNone(bounds(1.0))

    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#complete_list", scope={"case": {"set": ["a chamber with layered gas, in ball arithmetic"]}}, kind="independent_numerical_test",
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

    def test_the_edges_keep_away_from_the_modes(self) -> None:
        crowded = [0.4, 1.4, 2.4, 3.4, 4.7, 5.7, 6.7, 7.7, 8.7, 9.7]  # nowhere a whole step away; at 4 it is 0.6
        for edge, outward, places, wanted in ((0.0, 1.0, [], 0.0), (0.0, 1.0, [2.5], 0.0), (0.0, 1.0, [0.5, 1.25], 3.0),
                                              (4.0, -1.0, [3.75, 3.5], 2.0), (0.0, 1.0, crowded, 4.0)):
            with self.subTest(places=places):
                self.assertEqual(certify._clear_edge(edge, outward, places, 1.0), wanted)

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

    def test_waves_that_are_short_in_the_nozzle_are_refused(self) -> None:
        """There the march through the nozzle takes more steps, by a rule that depends on the frequency."""
        chamber = layered()
        limit = certify.USUAL_REACH * chamber.sound_speed_m_s / chamber.nozzle.length_m / (2.0 * math.pi)
        with self.assertRaises(DomainError) as caught:
            certify_modes(chamber, tangential_order=0, minimum_frequency_hz=0.95 * limit, maximum_frequency_hz=1.05 * limit)
        self.assertEqual(caught.exception.code, "nozzle_frequency_limit")
        self.assertAlmostEqual(caught.exception.details["largest_angular_frequency_s"] / (2.0 * math.pi * limit), 1.0, 12)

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

    def test_every_list_is_proven_within_five_seconds(self) -> None:
        found = certified_modes.summary(self.DATA)
        self.assertEqual((found["chambers"], found["proven"], found["contradicted"], found["undecided"]), (200, 200, 0, 0))
        self.assertEqual([item["outcome"] for item in self.DATA["firings"]], ["proven"] * 5)
        self.assertEqual(found["within_five_seconds"], 200)
        self.assertGreater(found["smallest_margin"], 1e-5)  # the march through the nozzle is exact to about 1e-7
        self.assertLess(max(item["seconds"] for item in self.DATA["firings"]), 5.0)

    def test_the_cheapest_chamber_again(self) -> None:
        stored = min((row for row in self.DATA["chambers"] if row["outcome"] == "proven"), key=lambda row: row["seconds"])
        again = certified_modes.chamber(stored["number"])
        self.assertEqual((again["outcome"], again["modes"], again["pieces"]), ("proven", stored["modes"], stored["pieces"]))

    def test_the_bound_was_never_below_the_function(self) -> None:
        found = certified_modes.summary(self.DATA)
        self.assertEqual(found["discs"], 1200)
        self.assertLessEqual(found["discs_without_a_bound"], 120)
        self.assertGreater(found["smallest_excess"], 0.0)

    def test_a_wave_that_is_trapped_at_the_face(self) -> None:
        """With natural gas a mode of the second radial order lives in the dense gas at the face. It dies out by twenty orders of magnitude."""
        stored = next(item for item in self.DATA["firings"] if item["firing"] == "C")
        again = certified_modes.firing("C")
        self.assertEqual((again["outcome"], again["modes"], again["pieces"]), ("proven", stored["modes"], stored["pieces"]))


if __name__ == "__main__":
    unittest.main()
