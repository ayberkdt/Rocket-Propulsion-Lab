"""Chamber modes in gas whose density changes along the axis, against independent solutions.

References written here, sharing no code with the package:

* ``layered_euler``: Chebyshev collocation of the complete linearised Euler
  equations (pressure, both velocities and density, so vorticity and entropy
  waves are included) for a smooth density and velocity profile, with an
  optional viscosity for the waves that drift with the flow;
* ``slotted_layers``: finite volumes in (r, z) for a closed chamber with an
  absorber slot in gas of varying density;
* ``closed_duct``: finite volumes for the closed chamber.
"""

from __future__ import annotations

import math
import random
import unittest
from itertools import pairwise

import numpy as np
import pytest
import scipy.linalg
import scipy.sparse
import scipy.sparse.linalg

from rocket_propulsion.acoustics import nozzle_admittance as nozzles
from rocket_propulsion.acoustics.absorbers import (
    AbsorberRing,
    CavityGas,
    HelmholtzResonator,
    QuarterWaveTube,
)
from rocket_propulsion.acoustics.chamber_modes import (
    AcousticChamber,
    CombustionPlane,
    GasLayer,
    chamber_modes,
    neutral_curve,
)
from rocket_propulsion.acoustics.combustion_response import (
    CombinedResponse,
    FixedFlameTemperature,
    InjectionCoupledResponse,
    InjectionStream,
)
from rocket_propulsion.core.errors import RocketPropulsionError
from tests.test_chamber_modes import (
    GAMMA,
    RHO,
    T1,
    C,
    L,
    R,
    contour,
    engine,
    tuned_resonator,
    with_admittance,
)


class Profile:
    """Specific volume and velocity that rise smoothly from the face to ``width * L``."""

    def __init__(self, mach: float, cold_volume: float, face_velocity: float = 0.0, width: float = 1.0) -> None:
        self.mach, self.cold, self.face, self.width = mach, cold_volume, face_velocity, width

    def rise(self, z):
        return np.sin(0.5 * np.pi * np.clip(np.asarray(z, float) / (self.width * L), 0.0, 1.0)) ** 2

    def slope(self, z):
        x = 0.5 * np.pi * np.clip(np.asarray(z, float) / (self.width * L), 0.0, 1.0)
        return np.pi / (self.width * L) * np.sin(x) * np.cos(x)

    def velocity(self, z):
        return C * self.mach * (self.face + (1.0 - self.face) * self.rise(z))

    def volume(self, z):
        return self.cold + (1.0 - self.cold) * self.rise(z)

    def chamber(self, planes: int, admittance: complex, **changes) -> AcousticChamber:
        edges = np.linspace(0.0, self.width * L, planes + 1)
        layers = [GasLayer(1.0 / float(self.volume(z)), math.sqrt(float(self.volume(z))),
                           float(self.velocity(z)) / (C * self.mach) if self.mach else 0.0) for z in edges]
        layers[-1] = GasLayer(1.0, 1.0, 1.0)
        combustion = tuple(CombustionPlane(0.5 * (a + b), 1.0 / planes) for a, b in pairwise(edges))
        return with_admittance(engine(combustion=combustion, layers=tuple(layers), **changes), self.mach, admittance)


def layered_euler(profile: Profile, eigenvalue: float, admittance: complex, response: complex, guess: complex,
                  face_response=None, viscosity: float = 0.0, points: int = 70) -> complex:
    """Mode of the complete linearised equations; the burned gas is generated at constant enthalpy.

    Unknowns ``p'/p``, ``u'``, the transverse potential and ``rho'/rho``.
    """
    k = np.arange(points + 1)
    x = np.cos(np.pi * k / points)
    edge = np.where((k == 0) | (k == points), 2.0, 1.0) * (-1.0) ** k
    grid = np.tile(x, (points + 1, 1)).T
    derivative = np.outer(edge, 1.0 / edge) / (grid - grid.T + np.eye(points + 1))
    derivative = (derivative - np.diag(derivative.sum(1))) * (-2.0 / L)
    z, size = 0.5 * (1.0 - x) * L, points + 1
    u, du, volume = profile.velocity(z), C * profile.mach * (1.0 - profile.face) * profile.slope(z), profile.volume(z)
    rho = RHO / volume
    drho = -RHO * (1.0 - profile.cold) * profile.slope(z) / volume ** 2
    source, pressure, kappa2 = rho * du + u * drho, RHO * C * C / GAMMA, (eigenvalue / R) ** 2
    one, zero, diag = np.eye(size), np.zeros((size, size)), np.diag
    drift = -diag(u) @ derivative + viscosity * derivative @ derivative
    a = np.block([
        [-diag(u) @ derivative - diag(GAMMA * du * (1.0 - response)), -GAMMA * derivative, GAMMA * kappa2 * one, zero],
        [-diag(pressure / rho) @ derivative - diag(source * u * response / rho), drift - diag(du + source / rho),
         zero, -diag(u * du)],
        [-diag(pressure / rho), zero, drift - diag(source / rho), zero],
        [diag(source * response / rho), -derivative - diag(drho / rho), kappa2 * one,
         drift - diag(u * drho / rho + du)]]).astype(complex)
    first, last = int(np.argmin(z)), int(np.argmax(z))
    b = np.eye(4 * size, dtype=complex)

    def condition(matrix, row, terms):
        matrix[row, :] = 0.0
        b[row, :] = 0.0
        for column, value in terms:
            matrix[row, column] += value

    s, vector = guess, np.ones(4 * size, complex)
    for _ in range(40):
        matrix = a.copy()
        if face_response is not None:
            driven = np.array([face_response(s, station) for station in z])
            matrix[:size, first] += GAMMA * du * driven
            matrix[size:2 * size, first] -= source * u * driven / rho
            matrix[3 * size:, first] += source * driven / rho
        # Gas injected at the face: constant mass flow, no transverse velocity, isentropic density.
        condition(matrix, size + first, [(size + first, 1.0), (first, u[first] / GAMMA)])
        if u[first] > 0.0:
            condition(matrix, 2 * size + first, [(2 * size + first, 1.0)])
            condition(matrix, 3 * size + first, [(3 * size + first, 1.0), (first, -1.0 / GAMMA)])
        condition(matrix, size + last, [(size + last, C), (last, -admittance * pressure / RHO)])
        if viscosity:
            for block in (2, 3):
                condition(matrix, block * size + last,
                          [(block * size + j, derivative[last, j]) for j in range(size)])
        shift = s * (1.0 + 1e-9)
        for _ in range(4):
            step = np.linalg.solve(matrix - shift * b, b @ vector)
            following = shift + np.vdot(vector, vector) / np.vdot(vector, step)
            vector = step / np.linalg.norm(step)
        if abs(following - s) < 1e-9 * abs(s):
            break
        s = following
    return complex(following)


CLASSICAL = -(GAMMA - 1.0) / GAMMA


def solve(profile: Profile, order: int, longitudinal: int, admittance: complex, *parts, planes: int = 60) -> complex:
    """The mode of the layered model; the burned gas is generated at constant enthalpy here too."""
    chamber = profile.chamber(planes, admittance)
    name = f"{order}T" * bool(order) + f"{longitudinal}L" * bool(longitudinal)
    top = 1.35 * chamber.rigid_frequency_hz(order, 1, longitudinal)
    mode = next(mode for mode in chamber_modes(
        chamber, tangential_order=order, maximum_frequency_hz=top, damping_window=0.2,
        response=CombinedResponse((FixedFlameTemperature(GAMMA), *parts))) if mode.name == name)
    return complex(mode.growth_rate_s, 2.0 * math.pi * mode.frequency_hz)


class UniformLimit(unittest.TestCase):
    def test_layers_of_equal_gas_change_nothing(self) -> None:
        planes = tuple(CombustionPlane(0.02 + 0.03 * k, 0.25) for k in range(4))
        plain = engine(combustion=planes)
        layered = engine(combustion=planes, layers=tuple(GasLayer(1.0, 1.0, 0.25 * k) for k in range(5)))
        for order in (0, 1):
            for one, two in zip(chamber_modes(plain, tangential_order=order, maximum_frequency_hz=5000.0),
                                chamber_modes(layered, tangential_order=order, maximum_frequency_hz=5000.0),
                                strict=True):
                self.assertEqual(one.name, two.name)
                self.assertAlmostEqual(one.frequency_hz, two.frequency_hz, delta=1e-8 * one.frequency_hz)
                self.assertAlmostEqual(one.growth_rate_s, two.growth_rate_s, delta=1e-6)


class AgainstEuler(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#linear_euler_layered_gas", scope={"case": {"set": ["gases of equal and of different rho c^2"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "collocation of the linearised Euler equations, equal rho c^2", "shared_dependencies": []})
    def test_the_error_falls_with_the_square_of_the_mach_number(self) -> None:
        for order, longitudinal, admittance in ((0, 1, 0.2 + 0j), (1, 0, 0.2 + 0.5j), (1, 1, 0.3 + 0j)):
            for cold, width in ((0.25, 1.0), (0.15, 0.4)):
                errors = []
                for mach in (0.1, 0.05):
                    profile = Profile(mach, cold, 0.0, width)
                    ours = solve(profile, order, longitudinal, admittance * mach, lambda s: 0.9 + 0.3j)
                    reference = layered_euler(profile, T1 if order else 0.0, admittance * mach, 0.9 + 0.3j, ours)
                    errors.append(abs(ours - reference))
                with self.subTest(order=order, longitudinal=longitudinal, cold=cold):
                    self.assertLess(errors[0], 0.002 * abs(ours))
                    self.assertLess(errors[1], 0.32 * errors[0])

    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#linear_euler_layered_gas", scope={"case": {"set": ["layered gas, flame driven from the face"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "collocation of the linearised Euler equations, equal rho c^2", "shared_dependencies": []})
    def test_combustion_driven_from_the_face(self) -> None:
        coupled = InjectionCoupledResponse((InjectionStream(lambda s: 0.8 + 0j, 1.2e-4, axial_velocity_m_s=400.0),))
        for order, longitudinal, admittance in ((0, 1, 0.2 + 0j), (1, 0, 0.2 + 0.5j)):
            errors = []
            for mach in (0.1, 0.05):
                profile = Profile(mach, 0.25)
                ours = solve(profile, order, longitudinal, admittance * mach, lambda s: 0.3 + 0j, coupled)
                reference = layered_euler(profile, T1 if order else 0.0, admittance * mach, 0.3 + 0j, ours,
                                          lambda s, z: coupled.at_stations(s, (z,))[0])
                errors.append(abs(ours - reference))
            with self.subTest(order=order):
                self.assertLess(errors[0], 0.002 * abs(ours))
                # What is left of a very small error belongs to the finite number of planes.
                self.assertLess(errors[1], 0.32 * errors[0] + 3e-5 * abs(ours))

    def test_gas_injected_at_the_face(self) -> None:
        """The model leaves out the vorticity wave shed at the face, which any turbulence removes."""
        profile = Profile(0.1, 0.25, 0.1)
        ours = solve(profile, 1, 1, 0.03 + 0j, lambda s: 0.9 + 0.3j, planes=100)
        without, small = (layered_euler(profile, T1, 0.03 + 0j, 0.9 + 0.3j, ours, viscosity=value, points=200)
                          for value in (0.0, 0.002))
        self.assertLess(abs(small - ours), 3.0)
        self.assertGreater(abs(without - ours), 50.0)


def closed_duct(profile: Profile, eigenvalue: float, cells: int = 3000) -> np.ndarray:
    h = L / cells
    square = C * C * profile.volume((np.arange(cells) + 0.5) * h)
    between = 2.0 * square[1:] * square[:-1] / (square[1:] + square[:-1]) / h ** 2
    diagonal = square * (eigenvalue / R) ** 2
    diagonal[:-1] += between
    diagonal[1:] += between
    values = scipy.linalg.eigh_tridiagonal(diagonal, -between, eigvals_only=True, select="i", select_range=(0, 3))
    return np.sqrt(np.maximum(values, 0.0)) / (2.0 * np.pi)


class ClosedChamber(unittest.TestCase):
    def test_frequencies_and_their_order(self) -> None:
        profile = Profile(0.0, 0.15, 0.0, 0.5)
        chamber = profile.chamber(400, 0.0)
        for order, eigenvalue in ((0, 0.0), (1, T1)):
            for nodes, reference in enumerate(closed_duct(profile, eigenvalue)):
                with self.subTest(order=order, nodes=nodes):
                    self.assertAlmostEqual(chamber.rigid_frequency_hz(order, 1, nodes), reference,
                                           delta=0.05 if order or nodes else 0.2)

    def test_a_transverse_mode_collects_in_the_cold_gas(self) -> None:
        """Cold gas lowers 1T far more than 1L, and the nozzle hardly damps it any more."""
        profile = Profile(0.08, 0.2, 0.0, 0.6)
        cold = {}
        for order in (0, 1):
            layered = profile.chamber(30, 0.02 + 0j)
            uniform = with_admittance(engine(combustion=layered.combustion), 0.08, 0.02 + 0j)
            for name, chamber in (("layered", layered), ("uniform", uniform)):
                cold[order, name] = chamber_modes(chamber, tangential_order=order, maximum_frequency_hz=3700.0)[0]
        self.assertLess(cold[1, "layered"].frequency_hz, 0.75 * cold[1, "uniform"].frequency_hz)
        self.assertGreater(cold[0, "layered"].frequency_hz, 0.80 * cold[0, "uniform"].frequency_hz)
        self.assertLess(abs(cold[1, "layered"].budget.nozzle), 0.2 * abs(cold[1, "uniform"].budget.nozzle))


def slotted_layers(order: int, profile: Profile, position: float, width: float, wall, guess: complex,
                   cells: int) -> complex:
    """Finite volumes on ``cells`` radial by ``3 cells`` axial cells; the slot has the admittance ``wall(s)``."""
    axial = 3 * cells
    dr, dz = R / cells, L / axial
    r, z = (np.arange(cells) + 0.5) * dr, (np.arange(axial) + 0.5) * dz
    density = 1.0 / profile.volume(z)
    faces = 0.5 * (density[1:] + density[:-1])
    volume = np.repeat(r * dr * dz, axial)

    def laplacian(weights):
        matrix = scipy.sparse.diags([-weights] * 2, [-1, 1]).tocsr()
        return matrix - scipy.sparse.diags(np.asarray(matrix.sum(axis=1)).ravel())

    stiffness = (scipy.sparse.kron(laplacian(np.arange(1, cells) * dz), scipy.sparse.diags(1.0 / density))
                 + scipy.sparse.kron(scipy.sparse.diags(r * dr / dz), laplacian(1.0 / faces))
                 + scipy.sparse.diags(np.repeat(order ** 2 / r * dr * dz, axial) * np.tile(1.0 / density, cells)))
    slot = (z > position - 0.5 * width) & (z < position + 0.5 * width)
    edge = np.zeros(cells * axial)
    edge[(cells - 1) * axial + np.flatnonzero(slot)] = R * dz
    half = np.tile(density, cells) * 0.5 * dr

    def mismatch(s: complex) -> complex:
        beta = wall(s) * width / (slot.sum() * dz)
        leak = s / C * beta / (1.0 + s / C * beta * half)
        shift = (s / C) ** 2 * (1.0 + 1e-7)
        factor = scipy.sparse.linalg.splu(
            (-(stiffness + scipy.sparse.diags(leak * edge)) - shift * scipy.sparse.diags(volume)).tocsc())
        vector = np.ones(len(volume), complex)
        for _ in range(12):
            step = factor.solve(volume * vector)
            value = shift + np.vdot(vector, vector) / np.vdot(vector, step)
            vector = step / np.linalg.norm(step)
        return value - (s / C) ** 2

    one, two = guess, guess * (1.0 + 1e-4)
    at_one, at_two = mismatch(one), mismatch(two)
    for _ in range(25):
        following = two - at_two * (two - one) / (at_two - at_one)
        one, at_one, two = two, at_two, following
        if abs(two - one) < 1e-9 * abs(two):
            return two
        at_two = mismatch(two)
    raise AssertionError("the reference did not converge")


class AbsorbersInLayeredGas(unittest.TestCase):
    def test_slot_against_finite_volumes(self) -> None:
        width = 0.012
        profile = Profile(0.0, 0.25)
        for position in (0.5 * width, 0.10):
            edges = np.linspace(0.0, L, 49)
            centres = [0.5 * (a + b) for a, b in pairwise(edges)]
            layers, planes = [GasLayer(1.0 / 0.25, 0.5, 0.0)], []
            for centre, end in zip(centres, edges[1:]):
                if abs(centre - position) < 0.5 * width:  # no combustion inside the slot
                    centre = position + 0.5 * width if centre > position or position < width else position - 0.5 * width
                volume = float(profile.volume(end))
                if planes and planes[-1] == centre:
                    planes.pop()
                    layers.pop()
                planes.append(centre)
                layers.append(GasLayer(1.0 / volume, math.sqrt(volume), 1.0 if end == L else 0.0))
            layers[-1] = GasLayer(1.0, 1.0, 1.0)
            fields = {"combustion": tuple(CombustionPlane(z, 1.0 / len(planes)) for z in planes),
                      "layers": tuple(layers)}
            bare = with_admittance(engine(**fields), 0.0, 0.0)
            frequency = bare.rigid_frequency_hz(1, 1, 0)
            resonator = tuned_resonator(1.05 * frequency)
            chamber = with_admittance(engine(absorbers=(AbsorberRing(resonator, 20, position, width),), **fields),
                                      0.0, 0.0)
            share = 20 * resonator.aperture_area_m2 / (2.0 * math.pi * R * width)
            modes = chamber_modes(chamber, tangential_order=1, minimum_frequency_hz=0.6 * frequency,
                                  maximum_frequency_hz=1.35 * frequency)
            self.assertEqual(len(modes), 2)

            def wall(s: complex, scale: float = RHO * C * share, absorber: HelmholtzResonator = resonator) -> complex:
                return scale / absorber.impedance(s, 0.0)

            for mode in modes:
                ours = complex(mode.growth_rate_s, 2.0 * math.pi * mode.frequency_hz)
                coarse, fine = (slotted_layers(1, profile, position, width, wall, ours, cells) for cells in (50, 100))
                with self.subTest(position=position, mode=mode.name):
                    self.assertLess(abs(ours - (fine + (fine - coarse) / 3.0)), 5e-4 * abs(ours))


def random_chamber(source: random.Random, slotted: bool, planes: int = 12) -> AcousticChamber:
    radius, contraction = source.uniform(0.03, 0.25), source.uniform(2.4, 6.0)
    length = radius * source.uniform(1.5, 6.0)
    nozzle = nozzles.conical_convergent(
        throat_radius_m=radius / math.sqrt(contraction), contraction_ratio=contraction,
        half_angle_deg=source.uniform(18.0, 32.0), throat_curvature_ratio=1.0, entrance_curvature_ratio=0.8)
    cold, face = 10.0 ** source.uniform(-1.0, 0.0), source.choice((0.0, source.uniform(0.0, 0.3)))
    flame, power = length * source.uniform(0.15, 0.95), source.uniform(0.5, 2.0)
    burned = [k / planes for k in range(planes + 1)]
    volumes = [cold + (1.0 - cold) * b ** power for b in burned]
    layers = tuple(GasLayer(1.0 / v, math.sqrt(v), face + (1.0 - face) * b) for v, b in zip(volumes, burned))
    width = 0.06 * radius
    start = 1.01 * width if slotted else 0.0
    combustion = tuple(CombustionPlane(start + (flame - start) * (k + 0.5) / planes, 1.0 / planes)
                       for k in range(planes))
    rings = ()
    if slotted:
        tuned = 1200.0 * T1 / (2.0 * math.pi * radius) * source.uniform(0.5, 1.1)
        rings = (AbsorberRing(QuarterWaveTube(0.05 * radius, 200.0 / tuned, 0.02 * radius, 1.5,
                                              CavityGas(5.0, 800.0, 1.2, 8e-5, 0.7)), 24, 0.5 * width, width),)
    return AcousticChamber(radius, length, 1200.0, 3.0, source.uniform(1.12, 1.3), nozzle, combustion, rings,
                           layers=layers)


class Passivity(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#passive_chamber", scope={"case": {"set": ["layered gas"]}},
                           oracle={"kind": "hand_derivation", "revision": "energy leaves such a chamber and none enters"})
    def test_no_mode_grows_without_a_response_and_the_budget_closes(self) -> None:
        source, seen = random.Random(20), 0
        for case in range(28):
            chamber = random_chamber(source, slotted=case % 4 == 3)
            order = source.choice((0, 1, 1, 2))
            base = chamber.rigid_frequency_hz(order, 1, 0 if order else 1)
            for mode in chamber_modes(chamber, tangential_order=order, damping_window=0.3,
                                      maximum_frequency_hz=(1.6 if chamber.absorbers else 2.4) * base):
                seen += 1
                with self.subTest(case=case, mode=mode.name):
                    self.assertLess(mode.growth_rate_s, 0.0)
                    self.assertLess(abs(mode.budget.closure), 2e-3 * mode.frequency_hz)
                    if not chamber.absorbers:
                        self.assertLess(abs(mode.budget.closure), 1e-6 * mode.frequency_hz)
        self.assertGreater(seen, 100)


class NeutralStability(unittest.TestCase):
    def test_neutral_points_are_neutral(self) -> None:
        chamber = Profile(0.1, 0.25, 0.05, 0.7).chamber(16, 0.03 + 0.02j)
        mode = next(mode for mode in chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=3000.0)
                    if mode.name == "1T")
        curve = neutral_curve(chamber, mode, points=5)
        self.assertIsNotNone(curve.minimum_interaction_index)
        for point in curve.points:
            found = min(chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=3000.0,
                                      response=lambda s, value=point.response: value),
                        key=lambda item: abs(item.frequency_hz - point.frequency_hz))
            self.assertAlmostEqual(found.growth_rate_s, 0.0, delta=1e-4)
            self.assertAlmostEqual(found.frequency_hz, point.frequency_hz, delta=1e-4)


class Validation(unittest.TestCase):
    def test_bad_layers(self) -> None:
        planes = (CombustionPlane(0.05, 0.5), CombustionPlane(0.10, 0.5))
        good = (GasLayer(3.0, 0.6, 0.1), GasLayer(2.0, 0.8, 0.5), GasLayer(1.0, 1.0, 1.0))
        engine(combustion=planes, layers=good)
        for changes in ({"layers": good[:2]}, {"layers": (*good[:2], GasLayer(1.1, 1.0, 1.0))},
                        {"layers": (good[1], good[0], good[2])}, {"layers": good, "gas_injection": "irrotational"},
                        {"layers": good, "combustion": (CombustionPlane(0.0, 0.5), planes[1])},
                        {"layers": "hot"}):
            with self.subTest(changes=changes), self.assertRaises(RocketPropulsionError):
                engine(**{"combustion": planes, **changes})
        for bad in ((0.0, 1.0, 0.0), (1.0, -1.0, 0.0), (1.0, 1.0, -0.1), (True, 1.0, 0.0)):
            with self.subTest(bad=bad), self.assertRaises(RocketPropulsionError):
                GasLayer(*bad)

    def test_the_contour_helper_matches_the_chamber(self) -> None:
        self.assertAlmostEqual(contour().entrance_radius_m, R, delta=1e-12)


if __name__ == "__main__":
    unittest.main()
