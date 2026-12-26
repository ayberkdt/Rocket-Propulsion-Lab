"""Chamber modes against exact solutions and two independent discretisations.

Independent references, written here and sharing no code with the package:

* the closed form of a chamber with face combustion and a constant nozzle
  admittance;
* ``spectral_euler``: Chebyshev collocation of the linearised Euler equations
  with *distributed* combustion;
* ``slotted_cavity``: finite volumes in (r, z) for a chamber whose wall slot
  carries the absorber impedance.
"""

from __future__ import annotations

import cmath
import math
import unittest
from dataclasses import replace
from itertools import pairwise
from unittest.mock import patch

import numpy as np
import pytest
import scipy.sparse
import scipy.sparse.linalg

from rocket_propulsion.acoustics import chamber_modes as solver
from rocket_propulsion.acoustics.absorbers import (
    AbsorberRing,
    CavityGas,
    HelmholtzResonator,
    QuarterWaveTube,
)
from rocket_propulsion.acoustics.chamber_modes import (
    AcousticChamber,
    CombustionPlane,
    chamber_modes,
    follow_mode,
    neutral_curve,
)
from rocket_propulsion.acoustics.combustion_response import (
    CombinedResponse,
    InjectionCoupledResponse,
    InjectionStream,
    SensitiveTimeLag,
)
from rocket_propulsion.acoustics.contour_roots import Rectangle, refine_zero, zeros_in_rectangle
from rocket_propulsion.acoustics.gas_profile import UnburnedGas, stratified_flame
from rocket_propulsion.acoustics.nozzle_admittance import ConvergentContour, conical_convergent
from rocket_propulsion.core.errors import ConvergenceError, RocketPropulsionError
from rocket_propulsion.core.model_registry import model
from scripts import certified_modes
from verification.euler_modes import compare

R, L, C, RHO, GAMMA = 0.1, 0.3, 1200.0, 3.0, 1.2
T1 = 1.8411837813406593
FACE = (CombustionPlane(0.0, 1.0),)


def contour(contraction: float = 3.0, radius: float = R, angle: float = 30.0) -> ConvergentContour:
    throat = radius / math.sqrt(contraction)
    return conical_convergent(throat_radius_m=throat, contraction_ratio=contraction, half_angle_deg=angle,
                              throat_curvature_ratio=1.0, entrance_curvature_ratio=0.8)


def engine(**changes: object) -> AcousticChamber:
    fields = {"radius_m": R, "length_m": L, "sound_speed_m_s": C, "density_kg_m3": RHO, "gamma": GAMMA,
              "nozzle": contour(), "combustion": FACE, **changes}
    return AcousticChamber(**fields)


class ConstantAdmittance:
    """Stand-in for the nozzle: ``y = rho c u'/p'`` does not depend on frequency."""

    minimum_growth_rate_s = -1e9

    def __init__(self, mach: float, admittance: complex) -> None:
        self.mach_number, self.admittance = mach, admittance

    def potential_at_entrance(self, s: complex, _eigenvalue: float) -> tuple[complex, complex]:
        # u' = phi', p' = -rho (s phi + U phi'): c phi' (1 + y M) = -y s phi
        return 1.0 + 0j, -self.admittance * s / C / (1.0 + self.admittance * self.mach_number)


def with_admittance(chamber: AcousticChamber, mach: float, admittance: complex) -> AcousticChamber:
    object.__setattr__(chamber, "nozzle_flow", ConstantAdmittance(mach, admittance))
    return chamber


class RigidChamber(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#closed_cylinder", scope={"case": {"set": ["closed cylinder without flow"]}},
                           oracle={"kind": "exact_solution", "revision": "zeros of the derivatives of Bessel functions"})
    def test_every_mode_of_the_closed_cylinder(self) -> None:
        """Frequencies are exact, none is missing and none is invented."""
        chamber = engine(nozzle=None, combustion=())
        roots = {0: (0.0, 3.8317059702075125, 7.015586669815619), 1: (T1, 5.331442773525033, 8.536316366346286),
                 2: (3.0542369282271404, 6.706133194158459, 9.969467823087596)}
        for order, eigenvalues in roots.items():
            expected = sorted(
                C / (2.0 * math.pi) * math.hypot(value / R, j * math.pi / L)
                for value in eigenvalues for j in range(8) if value or j)
            expected = [frequency for frequency in expected if frequency < 11900.0]
            modes = chamber_modes(chamber, tangential_order=order, maximum_frequency_hz=11900.0)
            with self.subTest(order=order):
                self.assertEqual(sum(mode.multiplicity for mode in modes), len(expected))
                for mode, frequency in zip(modes, expected):
                    self.assertAlmostEqual(mode.frequency_hz / frequency, 1.0, places=11)
                    self.assertAlmostEqual(mode.frequency_hz / mode.rigid_frequency_hz, 1.0, places=11)
                    self.assertAlmostEqual(mode.growth_rate_s / frequency, 0.0, places=9)
        first = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=5000.0)
        self.assertEqual([mode.name for mode in first], ["1T", "1T1L"])

    def test_window_edges(self) -> None:
        """A mode exactly on the upper edge is counted; one above it is not, also after a retry."""
        chamber = engine(nozzle=None, combustion=())
        edge = chamber_modes(chamber, tangential_order=0, maximum_frequency_hz=4000.0)
        self.assertEqual([mode.name for mode in edge], ["1L", "2L"])
        above = chamber_modes(chamber, tangential_order=0, minimum_frequency_hz=2500.0, maximum_frequency_hz=6000.0)
        self.assertEqual([mode.name for mode in above], ["2L", "3L"])

    def test_the_distance_to_the_zero_is_estimated(self) -> None:
        """One more step of Newton's method: far below what the registry states, and equal to a displacement that is put in."""
        stated = model("acoustics-chamber-modes").uncertainty["*"]["numerical"]
        self.assertTrue(stated["relative"])
        chamber = engine()
        for response in (None, SensitiveTimeLag(1.2, 3e-4)):
            for mode in chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=5000.0, response=response):
                s = complex(mode.growth_rate_s, 2.0 * math.pi * mode.frequency_hz)
                with self.subTest(mode=mode.name, response=response):
                    self.assertLess(mode.root_error_s, 1e-3 * stated["value"] * abs(s))
                    away = 1e-4 * abs(s) * cmath.exp(1j)
                    found = solver._newton_step(solver._Family(chamber, 1, (mode.radial_index,)), s + away, solver._Response(response, [0.0]))
                    self.assertAlmostEqual(found / abs(away), 1.0, delta=2e-3)

    def test_size_and_sound_speed_scaling(self) -> None:
        """Twice the size at the same Mach number halves frequencies and growth rates."""
        small = chamber_modes(engine(), tangential_order=1, maximum_frequency_hz=5000.0)
        large = chamber_modes(engine(radius_m=2 * R, length_m=2 * L, nozzle=contour(radius=2 * R),
                                     sound_speed_m_s=1.5 * C, density_kg_m3=0.4),
                              tangential_order=1, maximum_frequency_hz=3750.0)
        self.assertEqual(len(small), len(large))
        for a, b in zip(small, large):
            self.assertAlmostEqual(b.frequency_hz / a.frequency_hz, 0.75, places=9)
            self.assertAlmostEqual(b.growth_rate_s / a.growth_rate_s, 0.75, places=8)


class ClosedForm(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#constant_admittance", scope={"case": {"set": ["longitudinal modes, flame at the face, constant admittance"]}},
                           oracle={"kind": "exact_solution", "revision": "two plane waves"})
    def test_longitudinal_modes_with_constant_admittance(self) -> None:
        """Two waves, face combustion: ``s = (c/L) (ln(f_1 e_2/(f_2 e_1)) + 2 pi i j)/(l_1 - l_2)``."""
        for mach, y, response in ((0.1, 0.02 + 0j, 0.9 + 0.3j), (0.25, 0.1 - 0.2j, 1.4 + 0j),
                                  (0.05, 0.4 + 0.1j, -0.3 + 0.5j)):
            chamber = with_admittance(engine(gas_injection="irrotational"), mach, y)
            up, down = 1.0 / (1.0 - mach), -1.0 / (1.0 + mach)
            source = mach * GAMMA * response

            def face(l: float, mach: float = mach, source: complex = source) -> complex:
                return l * (1.0 - mach ** 2) - mach + source * (1.0 + mach * l)

            def end(l: float, mach: float = mach, y: complex = y) -> complex:
                return l * (1.0 + y * mach) + y

            log = cmath.log(face(up) * end(down) / (face(down) * end(up)))
            modes = chamber_modes(chamber, tangential_order=0, maximum_frequency_hz=7000.0,
                                  response=lambda s, value=response: value, damping_window=0.25)
            longitudinal = [mode for mode in modes if mode.radial_index == 1]
            self.assertGreaterEqual(len(longitudinal), 3)
            for mode in longitudinal:
                s = complex(mode.growth_rate_s, 2.0 * math.pi * mode.frequency_hz)
                candidates = [C / L * (log + 2j * math.pi * j) / (up - down) for j in range(-1, 9)]
                with self.subTest(mach=mach, mode=mode.name):
                    self.assertLess(min(abs(s - value) for value in candidates), 1e-10 * abs(s))

    def test_first_order_growth_rates(self) -> None:
        """``M -> 0``: ``alpha = (c/L) M [gamma Re R - (gamma + 1)/2]`` for 1L with a short nozzle.

        The nozzle takes ``Re y + M = M (gamma + 1)/2``. For a pure transverse mode the gas
        generation costs ``(c/L) M`` and combustion gives ``(c/2L) gamma M Re R``.
        """
        mach, response = 1e-4, 0.8 + 0.4j
        short = 0.5 * (GAMMA - 1.0) * mach
        chamber = with_admittance(engine(gas_injection="irrotational"), mach, short)
        mode = chamber_modes(chamber, tangential_order=0, maximum_frequency_hz=2500.0,
                             response=lambda s: response)[0]
        expected = C / L * mach * (GAMMA * response.real - 0.5 * (GAMMA + 1.0))
        self.assertAlmostEqual(mode.growth_rate_s / expected, 1.0, delta=2e-3)
        chamber = with_admittance(engine(), mach, short)
        mode = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=3700.0,
                             response=lambda s: response)[0]
        expected = 0.5 * C / L * mach * (GAMMA * response.real - 0.5 * (GAMMA - 1.0) - 2.0)
        self.assertAlmostEqual(mode.growth_rate_s / expected, 1.0, delta=2e-3)

    @pytest.mark.ykn_claim("rpl.acoustics_neutral_curve#neutral_points", scope={"case": {"set": ["first longitudinal mode, short nozzle, small Mach number"]}},
                           oracle={"kind": "exact_solution", "revision": "Crocco's limit for a vanishing Mach number"})
    def test_crocco_minimum_interaction_index(self) -> None:
        """``n_min -> (gamma + 1)/(4 gamma)`` at ``omega tau = pi`` for 1L with a short nozzle, ``M -> 0``."""
        mach = 0.0125
        chamber = with_admittance(engine(gas_injection="irrotational"), mach, 0.5 * (GAMMA - 1.0) * mach)
        mode = chamber_modes(chamber, tangential_order=0, maximum_frequency_hz=2500.0)[0]
        curve = neutral_curve(chamber, mode, relative_span=0.02, points=201)
        self.assertAlmostEqual(curve.minimum_interaction_index, (GAMMA + 1.0) / (4.0 * GAMMA), delta=2e-4)
        self.assertAlmostEqual(curve.critical_time_lag_s * 2.0 * mode.frequency_hz, 1.0, delta=0.01)


def spectral_euler(eigenvalue: float, mach: float, admittance: complex, response: complex, guess: complex,
                   points: int = 120, face_response: object = None) -> complex:
    """Eigenvalue of the linearised Euler equations with the source ``U'(z)`` spread over the chamber.

    Unknowns ``p'/rho``, ``u'`` and the transverse velocity potential; the generated gas brings
    no momentum and responds to the local pressure and, with ``face_response(s, z)``, to the
    pressure at the injector face.
    """
    k = np.arange(points + 1)
    x = np.cos(np.pi * k / points)
    edge = np.where((k == 0) | (k == points), 2.0, 1.0) * (-1.0) ** k
    grid = np.tile(x, (points + 1, 1)).T
    matrix = np.outer(edge, 1.0 / edge) / (grid - grid.T + np.eye(points + 1))
    derivative = (matrix - np.diag(matrix.sum(1))) * (-2.0 / L)
    z = 0.5 * (1.0 - x)
    u = C * mach * np.sin(0.5 * np.pi * z) ** 2
    slope = C * mach * np.pi / L * np.sin(0.5 * np.pi * z) * np.cos(0.5 * np.pi * z)
    one, zero = np.eye(points + 1), np.zeros((points + 1, points + 1))
    kappa2 = (eigenvalue / R) ** 2
    a = np.block([
        [-derivative @ np.diag(u) + np.diag(slope * GAMMA * response), -C * C * derivative, C * C * kappa2 * one],
        [-derivative, -np.diag(u) @ derivative - 2.0 * np.diag(slope), zero],
        [-one, zero, -np.diag(u) @ derivative - np.diag(slope)]]).astype(complex)
    b = np.eye(3 * (points + 1), dtype=complex)
    size = points + 1
    face, end = size + int(np.argmin(z)), size + int(np.argmax(z))
    a[[face, end], :] = 0.0
    b[[face, end], :] = 0.0
    a[face, face] = 1.0
    a[end, end], a[end, end - size] = C, -admittance
    s, vector = guess, np.ones(3 * size, complex)
    steady = a.copy()
    for _ in range(30):
        if face_response is not None:
            a = steady.copy()
            a[:size, face - size] += slope * GAMMA * np.array([face_response(s, L * station) for station in z])
        shift = s * (1.0 + 1e-9)
        for _ in range(4):
            step = np.linalg.solve(a - shift * b, b @ vector)
            following = shift + np.vdot(vector, vector) / np.vdot(vector, step)
            vector = step / np.linalg.norm(step)
        if abs(following - s) < 1e-9 * abs(s):
            break
        s = following
    return complex(following)


class DistributedCombustion(unittest.TestCase):
    def solve(self, eigenvalue_order: int, longitudinal: int, mach: float, admittance: complex,
              response: complex, injection: str = "normal",
              coupled: InjectionCoupledResponse | None = None) -> tuple[complex, complex]:
        planes = 40
        edges = [k / planes for k in range(planes + 1)]
        share = [math.sin(0.5 * math.pi * b) ** 2 - math.sin(0.5 * math.pi * a) ** 2 for a, b in pairwise(edges)]
        total = math.fsum(share)
        chamber = with_admittance(engine(gas_injection=injection, combustion=tuple(
            CombustionPlane(0.5 * L * (a + b), part / total) for (a, b), part in zip(pairwise(edges), share))),
            mach, admittance)
        name = f"{eigenvalue_order}T" * bool(eigenvalue_order) + f"{longitudinal}L" * bool(longitudinal)
        parts = (lambda s: response,) if coupled is None else (lambda s: response, coupled)
        mode = next(mode for mode in chamber_modes(
            chamber, tangential_order=eigenvalue_order, maximum_frequency_hz=4400.0 if eigenvalue_order else 2600.0,
            response=CombinedResponse(parts)) if mode.name == name)
        s = complex(mode.growth_rate_s, 2.0 * math.pi * mode.frequency_hz)
        face = None if coupled is None else (lambda s, z: coupled.at_stations(s, (z,))[0])
        return s, spectral_euler(T1 if eigenvalue_order else 0.0, mach, admittance, response, s, face_response=face)

    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#linear_euler_uniform_gas", scope={"case": {"set": ["flame along the chamber, driven by the pressure at its place"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "Chebyshev collocation of the linearised Euler equations", "shared_dependencies": []})
    def test_planes_approach_the_euler_equations(self) -> None:
        """The error of the potential between the planes is of second order in the Mach number."""
        for order, longitudinal, admittance, response in (
                (0, 1, 0.2 + 0j, 0.9 + 0.3j), (1, 0, 0.2 + 0.5j, 0.8 - 0.2j), (1, 1, 0.3 + 0j, 1.0 + 0j)):
            errors = []
            for mach in (0.1, 0.05):
                ours, reference = self.solve(order, longitudinal, mach, admittance * mach, response)
                self.assertLess(abs(ours - reference), 0.02 * max(abs(reference.real), 100.0))
                errors.append(abs(ours - reference))
            with self.subTest(order=order, longitudinal=longitudinal):
                self.assertLess(errors[1], 0.35 * errors[0])

    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#linear_euler_uniform_gas", scope={"case": {"set": ["flame along the chamber, driven from the face"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "Chebyshev collocation of the linearised Euler equations", "shared_dependencies": []})
    def test_injection_follows_the_pressure_at_the_face(self) -> None:
        """Spread combustion driven from the face, with and without travel to the flame, against Euler."""
        for order, longitudinal, admittance in ((0, 1, 0.2 + 0j), (1, 0, 0.2 + 0.5j), (1, 1, 0.3 + 0j)):
            for velocity in (None, 400.0):
                coupled = InjectionCoupledResponse((InjectionStream(lambda s: 0.8 + 0j, 1.2e-4,
                                                                    axial_velocity_m_s=velocity),))
                errors = []
                for mach in (0.1, 0.05):
                    ours, reference = self.solve(order, longitudinal, mach, admittance * mach, 0.3 + 0j, "normal",
                                                 coupled)
                    self.assertLess(abs(ours - reference), 0.03 * abs(reference.real))
                    errors.append(abs(ours - reference))
                with self.subTest(order=order, longitudinal=longitudinal, velocity=velocity):
                    self.assertLess(errors[1], 0.3 * errors[0])
                    # The same response to the local pressure is another problem, except for a mode
                    # whose pressure is the same everywhere along the axis.
                    if longitudinal or velocity:
                        local, _ = self.solve(order, longitudinal, 0.05, admittance * 0.05,
                                              0.3 + coupled(ours), "normal")
                        self.assertGreater(abs(local - reference), 10.0 * errors[1])

    def test_irrotational_injection_underestimates_the_damping_of_transverse_modes(self) -> None:
        normal, reference = self.solve(1, 0, 0.05, 0.01 + 0.025j, 0.8 - 0.2j)
        classical, _ = self.solve(1, 0, 0.05, 0.01 + 0.025j, 0.8 - 0.2j, "irrotational")
        self.assertLess(abs(normal.real - reference.real), 2.0)
        self.assertGreater(classical.real - reference.real, 50.0)


GAS = CavityGas(6.0, 800.0, 1.2, 8e-5, 0.7)


def tuned_resonator(frequency: float, end: float = 0.0, loss: float = 0.0) -> HelmholtzResonator:
    area, length = 0.25 * math.pi * 0.006 ** 2, 0.012
    volume = area / ((2.0 * math.pi * frequency / 800.0) ** 2 * (length + end))
    return HelmholtzResonator(0.006, length, volume, end, loss, GAS)


def slotted_cavity(order: int, position: float, width: float, wall: object, guess: complex, cells: int) -> complex:
    """Finite volumes on ``cells`` radial by ``3 cells`` axial cells; the slot has the admittance ``wall(s)``."""
    axial = 3 * cells
    dr, dz = R / cells, L / axial
    r = (np.arange(cells) + 0.5) * dr
    volume = np.repeat(r * dr * dz, axial)
    radial = scipy.sparse.diags([-np.arange(1, cells) * dr / dr * dz] * 2, [-1, 1], shape=(cells, cells)).tocsr()
    radial = radial - scipy.sparse.diags(np.asarray(radial.sum(axis=1)).ravel())
    line = scipy.sparse.diags([-np.ones(axial - 1)] * 2, [-1, 1], shape=(axial, axial)).tocsr()
    line = line - scipy.sparse.diags(np.asarray(line.sum(axis=1)).ravel())
    stiffness = (scipy.sparse.kron(radial, scipy.sparse.identity(axial))
                 + scipy.sparse.kron(scipy.sparse.diags(r * dr / dz), line)
                 + scipy.sparse.diags(np.repeat(order ** 2 / r * dr * dz, axial)))
    z = (np.arange(axial) + 0.5) * dz
    slot = (z > position - 0.5 * width) & (z < position + 0.5 * width)
    edge = np.zeros(cells * axial)
    edge[(cells - 1) * axial + np.flatnonzero(slot)] = R * dz
    s = guess
    for _ in range(40):
        beta = wall(s) * width / (slot.sum() * dz)
        leak = s / C * beta / (1.0 + s / C * beta * 0.5 * dr)
        shift = (s / C) ** 2
        factor = scipy.sparse.linalg.splu(
            (-(stiffness + scipy.sparse.diags(leak * edge)) - shift * scipy.sparse.diags(volume)).tocsc())
        vector = np.ones(len(volume), complex)
        for _ in range(10):
            step = factor.solve(volume * vector)
            value = shift + np.vdot(vector, vector) / np.vdot(vector, step)
            vector = step / np.linalg.norm(step)
        following = C * cmath.sqrt(value)
        following = following if following.imag > 0.0 else -following
        if abs(following - s) < 1e-9 * abs(s):
            return following
        s = following
    raise AssertionError("the reference did not converge")


class Absorbers(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#absorber_slot", scope={"case": {"set": ["slot without flow"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "finite volumes in (r, z)", "shared_dependencies": []})
    def test_slot_against_finite_volumes(self) -> None:
        rigid = T1 * C / (2.0 * math.pi * R)
        absorber, count, width = tuned_resonator(rigid), 24, 0.010
        fraction = count * absorber.aperture_area_m2 / (2.0 * math.pi * R * width)
        for position, start in ((0.005, 0.95 * rigid), (0.1, 1.15 * rigid)):
            chamber = engine(nozzle=None, combustion=(),
                             absorbers=(AbsorberRing(absorber, count, position, width),))
            modes = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=1.25 * rigid)
            guess = 2j * math.pi * start - 30.0
            coarse, fine = (slotted_cavity(1, position, width, lambda s: RHO * C * fraction / absorber.impedance(s),
                                           guess, cells) for cells in (30, 60))
            reference = (4.0 * fine - coarse) / 3.0
            with self.subTest(position=position):
                nearest = min(modes, key=lambda mode: abs(2.0 * math.pi * mode.frequency_hz - reference.imag))
                ours = complex(nearest.growth_rate_s, 2.0 * math.pi * nearest.frequency_hz)
                self.assertLess(abs(ours - reference), 3e-4 * abs(reference))
                # The absorber itself moves the mode by far more than that.
                self.assertGreater(abs(nearest.frequency_hz / nearest.rigid_frequency_hz - 1.0), 0.005)

    def test_tuned_absorbers_split_and_damp_the_mode(self) -> None:
        bare = chamber_modes(engine(), tangential_order=1, maximum_frequency_hz=3900.0)[0]
        ring = AbsorberRing(tuned_resonator(bare.frequency_hz, 0.003, 1.5), 24, 0.005, 0.010)
        self.assertEqual(bare.name, "1T")
        quiet = chamber_modes(engine(absorbers=(ring,)), tangential_order=1, maximum_frequency_hz=3900.0)
        self.assertEqual([mode.name for mode in quiet], ["1T-a", "1T-b"])
        self.assertLess(quiet[0].frequency_hz, bare.frequency_hz)
        self.assertGreater(quiet[1].frequency_hz, bare.frequency_hz)
        driven = {amplitude: chamber_modes(
            engine(absorbers=(ring,), absorber_pressure_amplitude_pa=amplitude), tangential_order=1,
            maximum_frequency_hz=3900.0, response=SensitiveTimeLag(0.8, 1.4e-4))
            for amplitude in (0.0, 1e5)}
        without = chamber_modes(engine(), tangential_order=1, maximum_frequency_hz=3900.0,
                                response=SensitiveTimeLag(0.8, 1.4e-4))[0]
        self.assertGreater(without.growth_rate_s, 0.0)
        self.assertLess(max(mode.growth_rate_s for mode in driven[1e5]), without.growth_rate_s)

    def test_modes_at_finite_amplitude_are_complete(self) -> None:
        """Newton's method from a grid of starting points finds no mode that the bands missed.

        The jet loss belongs to the frequency of each mode, so the dispersion function is not
        analytic and one count over the whole window would not do.
        """
        ring = AbsorberRing(tuned_resonator(3520.0, 0.003, 1.5), 24, 0.005, 0.010)
        low, high, damping = 2400.0, 4600.0, 0.1
        for amplitude in (3e3, 3e4, 3e5):
            chamber = engine(absorbers=(ring,), absorber_pressure_amplitude_pa=amplitude)
            listed = [complex(mode.growth_rate_s, 2.0 * math.pi * mode.frequency_hz) for mode in chamber_modes(
                chamber, tangential_order=1, minimum_frequency_hz=low, maximum_frequency_hz=high,
                damping_window=damping)]
            family = solver._Family(chamber, 1, range(1, 4), 2.0 * math.pi * high)
            constant = solver._Response(None, [0.0])
            width = damping * 2.0 * math.pi * high
            found: list[complex] = []
            for i in range(7):
                for k in range(8):
                    start = complex(-width * (i + 0.5) / 7.0, 2.0 * math.pi * (low + (high - low) * (k + 0.5) / 8.0))
                    try:
                        s = solver._tie_velocities(family, constant, start, [0.0], 1)
                    except RocketPropulsionError:
                        continue
                    if abs(s.real) < width and low < s.imag / (2.0 * math.pi) < high and all(
                            abs(s - other) > 1e-6 * abs(s) for other in found):
                        found.append(s)
            with self.subTest(amplitude=amplitude):
                self.assertGreaterEqual(len(listed), 2)
                self.assertEqual(len(found), len(listed))
                for s in found:
                    self.assertLess(min(abs(s - other) for other in listed), 1e-6 * abs(s))

    def test_vanishing_absorber_leaves_the_mode_alone(self) -> None:
        bare = chamber_modes(engine(), tangential_order=1, maximum_frequency_hz=3900.0)[0]
        tiny = HelmholtzResonator(1e-4, 0.012, 1e-7, 0.0, 1.5, GAS)
        ring = AbsorberRing(tiny, 24, 0.15, 0.010)
        mode = chamber_modes(engine(absorbers=(ring,)), tangential_order=1, maximum_frequency_hz=3900.0)[-1]
        self.assertAlmostEqual(mode.frequency_hz / bare.frequency_hz, 1.0, places=5)
        self.assertAlmostEqual(mode.growth_rate_s / bare.growth_rate_s, 1.0, places=3)

    def test_a_long_chamber_still_feels_its_nozzle(self) -> None:
        """Above its cut-on frequency an order reaches the nozzle however long the chamber is.

        The wave number alone once decided that it does not, and a rigid end took the place of the
        nozzle: 1T of the first chamber then decayed with 197 instead of 117 1/s.
        """
        tiny = HelmholtzResonator(1e-5, 0.012, 1e-9, 0.0, 1.5, GAS)
        for order, length in ((1, 0.9), (2, 0.6)):
            planes = (CombustionPlane(0.02, 0.5), CombustionPlane(0.04, 0.5))
            bare = engine(length_m=length, combustion=planes)
            damped = engine(length_m=length, combustion=planes, absorbers=(AbsorberRing(tiny, 24, 0.006, 0.010),))
            top = 1.02 * bare.rigid_frequency_hz(order, 1, 2)
            found = chamber_modes(damped, tangential_order=order, maximum_frequency_hz=top)
            for mode in chamber_modes(bare, tangential_order=order, maximum_frequency_hz=top):
                near = min(found, key=lambda other, f=mode.frequency_hz: abs(other.frequency_hz - f))
                with self.subTest(length=length, mode=mode.name):
                    self.assertAlmostEqual(near.frequency_hz, mode.frequency_hz, delta=0.02)
                    self.assertAlmostEqual(near.growth_rate_s, mode.growth_rate_s, delta=0.05)


class Passivity(unittest.TestCase):
    """Without a burning-rate response nothing feeds a mode, whatever the combustion and the absorbers."""

    def test_no_mode_grows_and_none_is_invented(self) -> None:
        """Dropping the shed vorticity from the axial momentum balance added undamped modes at ``U s_nu,eta/R``."""
        spread = tuple(CombustionPlane(0.012 + 0.03 * k, 0.125) for k in range(8))
        ring = tuned_resonator(3520.0, 0.003, 1.5)
        for name, planes in (("face", FACE), ("spread", spread)):
            for position in (0.006, 0.027):
                for amplitude in (0.0, 1.5e5):
                    chamber = engine(combustion=planes, absorbers=(AbsorberRing(ring, 24, position, 0.010),),
                                     absorber_pressure_amplitude_pa=amplitude)
                    bare = engine(combustion=planes)
                    for order in (0, 1):
                        modes = chamber_modes(chamber, tangential_order=order, maximum_frequency_hz=4600.0)
                        plain = chamber_modes(bare, tangential_order=order, maximum_frequency_hz=4600.0)
                        with self.subTest(planes=name, position=position, amplitude=amplitude, order=order):
                            self.assertLess(max(mode.growth_rate_s for mode in modes), -20.0)
                            # The absorbers add at most one mode to those of the chamber.
                            self.assertLessEqual(len(modes), len(plain) + 1)

    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#passive_chamber", scope={"case": {"set": ["uniform gas"]}},
                           oracle={"kind": "hand_derivation", "revision": "energy leaves such a chamber and none enters"})
    def test_no_mode_grows_in_a_bare_chamber(self) -> None:
        for mach_contraction in (1.6, 8.0):
            for planes in (FACE, (CombustionPlane(0.05, 0.5), CombustionPlane(0.2, 0.5))):
                chamber = engine(nozzle=contour(mach_contraction, angle=20.0), combustion=planes)
                for order in range(3):
                    for mode in chamber_modes(chamber, tangential_order=order, maximum_frequency_hz=9000.0,
                                              damping_window=0.2):
                        with self.subTest(contraction=mach_contraction, order=order, mode=mode.name):
                            self.assertLess(mode.growth_rate_s, 0.0)


class EnergyBudget(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#energy_budget", scope={"case": {"set": ["without absorbers"]}},
                           oracle={"kind": "hand_derivation", "revision": "balance of Cantrell and Hart"})
    def test_budget_closes(self) -> None:
        """The mode shape's energy fluxes reproduce the growth rate found from the frequency equation."""
        spread = (CombustionPlane(0.0, 0.4), CombustionPlane(0.05, 0.35), CombustionPlane(0.12, 0.25))
        coupled = InjectionCoupledResponse((InjectionStream(lambda s: 0.7 / (1.0 + 2e-5 * s), 1.1e-4,
                                                            axial_velocity_m_s=300.0),))
        for order, top in ((0, 6500.0), (1, 5500.0), (2, 7000.0)):
            for response in (None, SensitiveTimeLag(0.8, 1.4e-4), coupled,
                             CombinedResponse((SensitiveTimeLag(0.4, 1.4e-4), coupled))):
                modes = chamber_modes(engine(combustion=spread), tangential_order=order, maximum_frequency_hz=top,
                                      response=response)
                self.assertGreater(len(modes), 1)
                for mode in modes:
                    with self.subTest(order=order, mode=mode.name, response=response is not None):
                        b = mode.budget
                        self.assertLess(abs(b.closure), 1e-9 * abs(mode.growth_rate_s))
                        self.assertAlmostEqual(math.fsum((b.combustion_response, b.gas_generation, b.nozzle,
                                                          b.absorbers, b.closure)), mode.growth_rate_s, places=9)
                        self.assertLess(b.gas_generation, 0.0)
                        self.assertEqual(b.absorbers, 0.0)
                        if response is None:
                            self.assertEqual(b.combustion_response, 0.0)

    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#energy_budget", scope={"case": {"set": ["with absorbers"]}},
                           oracle={"kind": "hand_derivation", "revision": "balance of Cantrell and Hart with a slot"})
    def test_budget_with_absorbers(self) -> None:
        ring = AbsorberRing(tuned_resonator(3520.0, 0.003, 1.5), 24, 0.005, 0.010)
        spread = (CombustionPlane(0.012, 0.4), CombustionPlane(0.05, 0.35), CombustionPlane(0.12, 0.25))
        coupled = InjectionCoupledResponse((InjectionStream(lambda s: 0.7 + 0j, 1.1e-4),))
        for amplitude in (0.0, 1e5):
            for planes, response in ((FACE, None), (spread, coupled)):
                for mode in chamber_modes(engine(absorbers=(ring,), absorber_pressure_amplitude_pa=amplitude,
                                                 combustion=planes),
                                          tangential_order=1, maximum_frequency_hz=5200.0, response=response):
                    with self.subTest(amplitude=amplitude, mode=mode.name, driven=response is not None):
                        b = mode.budget
                        size = max(abs(b.combustion_response), abs(b.gas_generation), abs(b.absorbers))
                        self.assertLess(abs(b.closure), 1e-9 * size)
                        self.assertLess(b.absorbers, 0.0)


class SlotInAFlow(unittest.TestCase):
    """An absorber slot feels the mean pressure over its width, ``-rho (s phi + U phi')``."""

    s, kappa, width = -300.0 + 21000.0j, 53.0, 0.024

    def setUp(self) -> None:
        self.gas = solver._Gas(density=5.0, speed=1200.0, velocity=240.0, mach=0.2)
        wave, mach = self.s / 1200.0, 0.2
        beta = 1.0 - mach * mach
        root, drift = cmath.sqrt(wave * wave + beta * self.kappa ** 2) / beta, wave * mach / beta
        self.rates, self.drift = (drift + root, drift - root), drift
        self.parts = ((0.6 - 0.1j, 0.5 + 0.2j), (0.05j, 1.0 + 0j))  # amplitudes of the two waves on either side
        left, right = ((a + b, a * self.rates[0] + b * self.rates[1]) for a, b in self.parts)
        self.span = solver._Span(left, right, self.gas, self.s, self.kappa, self.width)

    def wave(self, side: int, z: float) -> tuple[complex, complex]:
        waves = [a * cmath.exp(rate * z) for a, rate in zip(self.parts[side], self.rates)]
        return sum(waves), sum(rate * wave for rate, wave in zip(self.rates, waves))

    def test_means_of_one_solution(self) -> None:
        for side in (0, 1):
            points = [((k + 0.5) / 400 - 0.5) * self.width for k in range(400)]
            answer = sum(self.s * phi + 240.0 * slope for phi, slope in (self.wave(side, z) for z in points)) / 400
            self.assertLess(abs(self.span.mean(side, self.s, 240.0) / answer - 1.0), 1e-5)
            source = sum(self.wave(side, z)[0] * cmath.exp(-2.0 * self.drift * z) for z in points) / 400
            self.assertLess(abs(self.span.source(side) / source - 1.0), 1e-5)

    def test_mean_for_a_source_in_the_same_slot(self) -> None:
        """Quadrature of Green's function; the source stands where the Wronskian has grown by ``exp(2 drift z)``."""
        count, total = 300, 0j
        points = [((k + 0.5) / count - 0.5) * self.width for k in range(count)]
        seen = [[self.s * phi + 240.0 * slope for phi, slope in (self.wave(side, z) for z in points)] for side in (0, 1)]
        sent = [[self.wave(side, z)[0] * cmath.exp(-2.0 * self.drift * z) for z in points] for side in (0, 1)]
        for i in range(count):
            for j in range(count):
                if i == j:
                    total += 0.5 * (seen[1][i] * sent[0][j] + seen[0][i] * sent[1][j])
                else:
                    total += seen[1][i] * sent[0][j] if i > j else seen[0][i] * sent[1][j]
        self.assertLess(abs(self.span.double(self.s, 240.0) * count * count / total - 1.0), 1e-4)

    def test_the_closed_near_field_agrees_with_solving_more_orders(self) -> None:
        """A wide slot at the injector face, where the flow sheds the vorticity of its near field."""
        ring = AbsorberRing(tuned_resonator(3520.0, 0.006, 1.5), 24, 0.010, 0.020)
        for injection in ("normal", "irrotational"):
            chamber = engine(absorbers=(ring,), gas_injection=injection)
            found = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=5200.0)
            with patch.object(solver, "_COUPLED_RADIAL_ORDERS", 12):
                solved = {mode.name: mode for mode in chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=5200.0)}
            for mode in found:
                with self.subTest(injection, mode=mode.name):
                    other = solved[mode.name]
                    self.assertLess(abs(mode.frequency_hz / other.frequency_hz - 1.0), 1e-4)
                    self.assertLess(abs(mode.growth_rate_s - other.growth_rate_s), 0.01 * abs(other.growth_rate_s))


class NeutralStability(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.acoustics_neutral_curve#neutral_points", scope={"case": {"set": ["points along neutral curves"]}},
                           oracle={"kind": "hand_derivation", "revision": "the point inserted into the dispersion relation"})
    def test_neutral_points_are_neutral(self) -> None:
        """Inserting the ``n`` and ``tau`` of a neutral point gives a mode with ``alpha = 0``."""
        chamber = engine()
        mode = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=3900.0)[0]
        curve = neutral_curve(chamber, mode, relative_span=0.06, points=25)
        self.assertEqual(len(curve.points), 25)
        for place, share in ((0, 0.94), (12, 1.0), (24, 1.06)):
            self.assertAlmostEqual(curve.points[place].frequency_hz / mode.frequency_hz, share, places=12)
        for point in curve.points[4:21:4]:
            lag = point.time_lag
            found = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=1.02 * point.frequency_hz,
                                  minimum_frequency_hz=0.98 * point.frequency_hz,
                                  response=SensitiveTimeLag(lag.interaction_index, lag.time_lag_s))
            with self.subTest(frequency=point.frequency_hz):
                nearest = min(found, key=lambda item: abs(item.frequency_hz - point.frequency_hz))
                self.assertAlmostEqual(nearest.frequency_hz / point.frequency_hz, 1.0, places=9)
                self.assertAlmostEqual(nearest.growth_rate_s, 0.0, places=5)

    def test_the_smallest_index_lies_between_the_points_and_is_neutral(self) -> None:
        chamber = engine()
        mode = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=3900.0)[0]
        found = []
        for points in (25, 81):
            curve = neutral_curve(chamber, mode, relative_span=0.06, points=points)
            best = min((point for point in curve.points if point.time_lag),
                       key=lambda point: point.time_lag.interaction_index)
            self.assertTrue(curve.minimum_inside_range)
            self.assertLessEqual(curve.minimum_interaction_index, best.time_lag.interaction_index)
            self.assertLess(abs(curve.critical_frequency_hz - best.frequency_hz), 0.13 * mode.frequency_hz / (points - 1))
            driven = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=1.02 * curve.critical_frequency_hz,
                                   minimum_frequency_hz=0.98 * curve.critical_frequency_hz,
                                   response=SensitiveTimeLag(curve.minimum_interaction_index, curve.critical_time_lag_s))
            nearest = min(driven, key=lambda item: abs(item.frequency_hz - curve.critical_frequency_hz))
            self.assertAlmostEqual(nearest.growth_rate_s, 0.0, places=5)
            found.append(curve.minimum_interaction_index)
        self.assertAlmostEqual(found[0] / found[1], 1.0, places=6)

    def test_a_mode_takes_the_solution_that_needs_least(self) -> None:
        """Up to here the solution was followed that needs least at the frequency of the mode; it needed 11 to 99 % more in these chambers.

        They are three of the 200 random chambers of ``scripts/certified_modes.py``. The oscillation has to become the same mode when the
        interaction index falls to zero, and with a little less than the smallest index the mode is damped for the same lag.
        """
        for number, name, needed in ((47, "1T1L", 2.507), (66, "3L", 7.082), (191, "1T3L", 6.556)):
            case = certified_modes.cases()[number]
            chamber, _ = compare.library_chamber(case, 1.0, certified_modes.PLANES)
            mode = next(item for item in chamber_modes(chamber, tangential_order=case.order, maximum_frequency_hz=7000.0) if item.name == name)
            curve = neutral_curve(chamber, mode)
            with self.subTest(chamber=number, mode=name):
                self.assertAlmostEqual(curve.minimum_interaction_index, needed, delta=0.002)
                self.assertTrue(curve.minimum_inside_range)
                best = min((point for point in curve.points if point.time_lag), key=lambda point: point.time_lag.interaction_index)
                self.assertAlmostEqual(best.time_lag.interaction_index / needed, 1.0, delta=0.01)
                growth = [self.followed(chamber, mode, share * curve.minimum_interaction_index, curve.critical_time_lag_s) for share in (0.99, 1.01)]
                self.assertLess(growth[0].real, 0.0)
                self.assertGreater(growth[1].real, 0.0)
                self.assertAlmostEqual(growth[1].imag / (2.0 * math.pi * curve.critical_frequency_hz), 1.0, delta=0.02)

    @staticmethod
    def followed(chamber: AcousticChamber, mode: solver.ChamberMode, index: float, lag: float) -> complex:
        """The mode when the interaction index grows from zero in small steps."""
        family = solver._family_of(chamber, mode, 1.05)
        s = complex(mode.growth_rate_s, 2.0 * math.pi * mode.frequency_hz)
        for k in range(1, 201):
            def function(z: complex, share: float = k / 200.0) -> complex:
                return family.dispersion(z, family.quiet._replace(local=share * index * (1.0 - cmath.exp(-z * lag))))

            s = refine_zero(function, s, 0.02 * abs(s))
        return s

    def test_all_responses_below_an_index_are_found(self) -> None:
        """Against the zeros of the dispersion function itself in a square, with one plane and with many, and with absorbers."""
        flame = stratified_flame(planes=12, burned_density_kg_m3=RHO, burned_sound_speed_m_s=C, position_of=lambda b: 0.2 * b,
                                 unburned=[UnburnedGas(0.1, 9.0, 700.0)])
        layered = engine(combustion=flame.combustion, layers=flame.layers)
        ring = AbsorberRing(tuned_resonator(3520.0, 0.006, 1.5), 24, 0.22, 0.010)
        for name, chamber in (("face", engine()), ("layered", layered), ("absorbers", replace(layered, absorbers=(ring,)))):
            mode = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=3900.0)[0]
            family = solver._family_of(chamber, mode, 1.05)
            for share, largest in ((0.96, 0.8), (1.0, 1.5), (1.04, 6.0)):
                frequency = share * mode.frequency_hz
                found = solver._responses_below(family, frequency, largest)
                s = 2j * math.pi * frequency
                zeros = zeros_in_rectangle(lambda value, family=family, s=s: family.dispersion(s, family.quiet._replace(local=value)),
                                           Rectangle(-0.01 * largest, 2.01 * largest, -1.01 * largest, 1.01 * largest), maximum_evaluations=40000)
                expected = [zero.value for zero in zeros if abs(zero.value - largest) < largest]
                with self.subTest(chamber=name, share=share, largest=largest):
                    self.assertEqual(len(found), len(expected))
                    for value in expected:
                        self.assertLess(min(abs(other - value) for other in found), 1e-6 * largest)

    def test_neutral_points_with_absorbers_are_neutral_at_the_same_amplitude(self) -> None:
        ring = AbsorberRing(tuned_resonator(3520.0, 0.003, 1.5), 24, 0.005, 0.010)
        chamber = engine(absorbers=(ring,), absorber_pressure_amplitude_pa=1e5)
        mode = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=3900.0)[-1]
        curve = neutral_curve(chamber, mode, relative_span=0.04, points=9)
        for point in curve.points[1:8:3]:
            lag = point.time_lag
            found = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=1.02 * point.frequency_hz,
                                  minimum_frequency_hz=0.98 * point.frequency_hz,
                                  response=SensitiveTimeLag(lag.interaction_index, lag.time_lag_s))
            with self.subTest(frequency=point.frequency_hz):
                nearest = min(found, key=lambda item: abs(item.frequency_hz - point.frequency_hz))
                self.assertAlmostEqual(nearest.frequency_hz / point.frequency_hz, 1.0, places=9)
                self.assertAlmostEqual(nearest.growth_rate_s, 0.0, places=4)

    def test_a_curve_that_the_secant_loses_is_found_by_the_complete_search(self) -> None:
        """Layered gas with absorbers: up to 0.10.0 the first-order guess led to a refusal here.

        The parameters are rounded values of a random engine of the audit script
        ``neutral_failures.py`` (stream density 14 kg/m3, resonators tuned 28 % too high).
        """
        radius = 0.057463
        nozzle = conical_convergent(throat_radius_m=radius / math.sqrt(3.37), contraction_ratio=3.37,
                                    half_angle_deg=30.0, throat_curvature_ratio=1.0, entrance_curvature_ratio=0.8)
        flame = stratified_flame(planes=24, burned_density_kg_m3=2.8412, burned_sound_speed_m_s=1627.7,
                                 position_of=lambda burned: 0.0081597 + 0.0266623 * burned,
                                 unburned=[UnburnedGas(0.15136, 13.746, 859.24)])
        gas = CavityGas(1.1984 * 6.2812e6 / 1139.4 ** 2, 1139.4, 1.1984, 8.0e-5, 0.7)
        tube = QuarterWaveTube(diameter_m=0.002718, length_m=0.027266, end_correction_m=0.4 * 0.002718,
                               loss_coefficient=1.5, gas=gas)
        chamber = AcousticChamber(radius, 0.35031, 1627.7, 2.8412, 1.1984, nozzle, flame.combustion,
                                  layers=flame.layers, absorbers=(AbsorberRing(tube, 36, 0.00408, 0.0081597),),
                                  absorber_pressure_amplitude_pa=62812.0)
        modes = chamber_modes(chamber, tangential_order=1, minimum_frequency_hz=9000.0, maximum_frequency_hz=10200.0)
        mode = next(item for item in modes if abs(item.frequency_hz - 9687.5) < 5.0)
        curve = neutral_curve(chamber, mode, relative_span=0.06, points=31)
        self.assertGreater(len(curve.points), 25)
        point = min((item for item in curve.points if item.time_lag),
                    key=lambda item: item.time_lag.interaction_index)
        lag = point.time_lag
        found = chamber_modes(chamber, tangential_order=1, minimum_frequency_hz=0.98 * point.frequency_hz,
                              maximum_frequency_hz=1.02 * point.frequency_hz,
                              response=SensitiveTimeLag(lag.interaction_index, lag.time_lag_s))
        nearest = min(found, key=lambda item: abs(item.frequency_hz - point.frequency_hz) + abs(item.growth_rate_s))
        self.assertAlmostEqual(nearest.frequency_hz / point.frequency_hz, 1.0, places=8)
        self.assertAlmostEqual(nearest.growth_rate_s, 0.0, places=3)

    def test_absorbers_raise_the_minimum_interaction_index(self) -> None:
        chamber = engine()
        mode = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=3900.0)[0]
        bare = neutral_curve(chamber, mode, relative_span=0.05, points=21).minimum_interaction_index
        ring = AbsorberRing(tuned_resonator(mode.frequency_hz, 0.003, 1.5), 24, 0.005, 0.010)
        damped = engine(absorbers=(ring,), absorber_pressure_amplitude_pa=3e5)
        same = chamber_modes(damped, tangential_order=1, maximum_frequency_hz=3900.0)[0]
        self.assertGreater(neutral_curve(damped, same, relative_span=0.05, points=21).minimum_interaction_index,
                           1.1 * bare)


class FollowedModes(unittest.TestCase):
    def test_a_followed_mode_is_the_counted_one(self) -> None:
        ring = AbsorberRing(tuned_resonator(3520.0, 0.003, 1.5), 24, 0.005, 0.010)
        before, after = SensitiveTimeLag(0.6, 1.4e-4), SensitiveTimeLag(0.605, 1.41e-4)
        for name, chamber in (("bare", engine()), ("absorbers", engine(absorbers=(ring,))),
                              ("finite amplitude", engine(absorbers=(ring,), absorber_pressure_amplitude_pa=1e5))):
            for order in (0, 1):
                old, new = (chamber_modes(chamber, tangential_order=order, maximum_frequency_hz=3900.0, response=response)
                            for response in (before, after))
                self.assertEqual([mode.name for mode in old], [mode.name for mode in new])
                for mode, counted in zip(old, new):
                    s = follow_mode(chamber, mode, response=after)
                    with self.subTest(chamber=name, mode=mode.name):
                        self.assertNotAlmostEqual(mode.growth_rate_s, counted.growth_rate_s, places=2)
                        self.assertAlmostEqual(s.real, counted.growth_rate_s, delta=1e-5)
                        self.assertAlmostEqual(s.imag / (2.0 * math.pi), counted.frequency_hz, delta=1e-5)

    def test_a_mode_that_moves_far_is_lost(self) -> None:
        mode = chamber_modes(engine(), tangential_order=1, maximum_frequency_hz=3900.0)[0]
        with self.assertRaises(ConvergenceError) as caught:
            follow_mode(engine(sound_speed_m_s=1100.0), mode)
        self.assertEqual(caught.exception.code, "mode_lost")

    def test_the_search_stops_at_the_stated_decay(self) -> None:
        everything = chamber_modes(engine(), tangential_order=0, maximum_frequency_hz=5000.0)
        limit = min(mode.growth_rate_s for mode in everything) + 1.0
        some = chamber_modes(engine(), tangential_order=0, maximum_frequency_hz=5000.0, minimum_growth_rate_s=limit)
        self.assertEqual([mode.name for mode in some],
                         [mode.name for mode in everything if mode.growth_rate_s > limit])
        self.assertLess(len(some), len(everything))


class Validation(unittest.TestCase):
    def test_bad_inputs(self) -> None:
        ring = AbsorberRing(tuned_resonator(3500.0), 24, 0.05, 0.010)
        mode = chamber_modes(engine(), tangential_order=1, maximum_frequency_hz=3900.0)[0]
        cases = (
            lambda: engine(radius_m=0.0), lambda: engine(gamma=1.0), lambda: engine(combustion=()),
            lambda: engine(nozzle=None), lambda: engine(nozzle=contour(radius=0.11)),
            lambda: engine(combustion=(CombustionPlane(0.0, 0.5),)),
            lambda: engine(combustion=(CombustionPlane(0.1, 0.5), CombustionPlane(0.05, 0.5))),
            lambda: engine(combustion=(CombustionPlane(L, 1.0),)),
            lambda: engine(combustion=(CombustionPlane(0.05, 1.0),), absorbers=(ring,)),
            lambda: engine(absorbers=(ring, ring)), lambda: engine(absorbers=(ring,) * 5),
            lambda: engine(gas_injection="swirl"), lambda: engine(absorber_pressure_amplitude_pa=-1.0),
            lambda: chamber_modes(engine(), tangential_order=-1, maximum_frequency_hz=3000.0),
            lambda: chamber_modes(engine(), tangential_order=1, maximum_frequency_hz=3000.0,
                                  minimum_frequency_hz=4000.0),
            lambda: chamber_modes(engine(), tangential_order=1, maximum_frequency_hz=3000.0, response=1.0),
            lambda: chamber_modes(engine(), tangential_order=1, maximum_frequency_hz=3900.0, minimum_growth_rate_s=0.0),
            lambda: follow_mode(engine(), "1T"), lambda: follow_mode("x", mode),
            lambda: follow_mode(engine(), mode, response=1.0), lambda: follow_mode(engine(), replace(mode, multiplicity=2)),
            lambda: chamber_modes("x", tangential_order=1, maximum_frequency_hz=3000.0),
            lambda: neutral_curve(engine(nozzle=None, combustion=()), mode),
            lambda: neutral_curve(engine(), mode, relative_span=0.5),
            lambda: neutral_curve(engine(), "1T"),
        )
        for index, call in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(RocketPropulsionError):
                call()


if __name__ == "__main__":
    unittest.main()
