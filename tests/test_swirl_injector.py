"""Swirl injector: conservation laws, largest-flow condition, sizing and the linear response.

``numerical_response`` repeats the dynamic model without its algebra: the nonlinear film
equations, the head-end relations and the largest-flow condition are differentiated
numerically and the film is carried through the chamber with a matrix exponential.
"""

from __future__ import annotations

import cmath
import math
import unittest

import numpy as np
from scipy.integrate import quad
from scipy.linalg import expm
from scipy.optimize import minimize_scalar

from rocket_propulsion.core.errors import DomainError, RocketPropulsionError
from rocket_propulsion.injection.swirl import (
    SwirlFlow,
    SwirlInjector,
    SwirlResponse,
    _spread_delay,
    design_swirl_injector,
    ideal_filling_fraction,
    swirl_injector_flow,
    swirl_injector_response,
)

RHO, DROP = 1000.0, 1.0e6
REQUEST = {"mass_flow_kg_s": 0.1, "pressure_drop_pa": DROP, "density_kg_m3": RHO, "viscosity_pa_s": 1e-3,
           "spray_half_angle_deg": 40.0, "inlet_count": 4, "inlet_arm_ratio": 2.0, "inlet_loss_coefficient": 0.6,
           "inlet_length_ratio": 2.0, "chamber_length_ratio": 1.0, "nozzle_length_ratio": 0.5}


def design(**changes: float) -> tuple[SwirlInjector, SwirlFlow]:
    return design_swirl_injector(**{**REQUEST, **changes})


def respond(injector: SwirlInjector, flow: SwirlFlow, s: complex, loss: float, spread: float = 0.0) -> SwirlResponse:
    return swirl_injector_response(injector, flow, s, density_kg_m3=RHO, inlet_loss_coefficient=loss,
                                   transit_spread=spread)


def largest_flow(head: float, circulation: float, radius: float) -> float:
    """Largest volume flow of a film with total head ``V^2/2`` and circulation, found by search."""
    limit = 1.0 - (circulation / radius) ** 2 / (2.0 * head)

    def flow(filling: float) -> float:
        square = 2.0 * head - circulation ** 2 / (radius ** 2 * (1.0 - filling))
        return -math.pi * radius ** 2 * filling * math.sqrt(max(square, 0.0))

    result = minimize_scalar(flow, bounds=(0.0, limit), method="bounded", options={"xatol": 1e-13})
    return -result.fun


class IdealTheory(unittest.TestCase):
    def test_largest_flow_condition(self) -> None:
        """The closed form agrees with a direct search over the filling fraction."""
        for constant in (0.3, 1.0, 2.5, 8.0):
            phi = ideal_filling_fraction(constant)
            mu = math.sqrt(phi ** 3 / (2.0 - phi))
            with self.subTest(constant=constant):
                self.assertAlmostEqual(math.sqrt(2.0) * (1.0 - phi) / phi ** 1.5 / constant, 1.0, places=12)
                # V = 1, R_n = 1: Gamma = mu A.
                self.assertAlmostEqual(largest_flow(0.5, mu * constant, 1.0) / math.pi / mu, 1.0, places=10)

    def test_limits(self) -> None:
        """No swirl fills the nozzle; strong swirl opens the cone to 90 degrees."""
        self.assertEqual(ideal_filling_fraction(0.0), 1.0)
        wide = design(spray_half_angle_deg=80.0, viscosity_pa_s=0.0, inlet_loss_coefficient=0.0)[1]
        narrow = design(spray_half_angle_deg=10.0, viscosity_pa_s=0.0, inlet_loss_coefficient=0.0,
                        inlet_arm_ratio=3.0)[1]
        self.assertGreater(narrow.discharge_coefficient, 0.8)
        self.assertLess(wide.discharge_coefficient, 0.05)

    def test_conservation_in_the_nozzle_and_the_chamber(self) -> None:
        injector, flow = design(viscosity_pa_s=0.0, inlet_loss_coefficient=0.0)
        head = DROP / RHO
        core = injector.nozzle_radius_m * math.sqrt(1.0 - flow.filling_fraction)
        gamma = flow.circulation_m2_s
        self.assertAlmostEqual(gamma / (flow.inlet_velocity_m_s * injector.inlet_arm_m), 1.0, places=12)
        self.assertAlmostEqual((0.5 * flow.nozzle_axial_velocity_m_s ** 2 + 0.5 * (gamma / core) ** 2) / head, 1.0,
                               places=11)
        self.assertAlmostEqual((0.5 * flow.chamber_axial_velocity_m_s ** 2
                                + 0.5 * (gamma / flow.chamber_core_radius_m) ** 2) / head, 1.0, places=11)
        film = math.pi * (injector.chamber_radius_m ** 2 - flow.chamber_core_radius_m ** 2)
        self.assertAlmostEqual(film * flow.chamber_axial_velocity_m_s * RHO / 0.1, 1.0, places=11)
        # Critical film: the axial velocity equals the speed of the surface waves.
        speed = gamma / core ** 2 * math.sqrt(0.5 * (injector.nozzle_radius_m ** 2 - core ** 2))
        self.assertAlmostEqual(speed / flow.nozzle_axial_velocity_m_s, 1.0, places=11)
        self.assertAlmostEqual(flow.film_thickness_m, injector.nozzle_radius_m - core, places=15)


class Sizing(unittest.TestCase):
    def test_design_meets_its_targets(self) -> None:
        for angle in (25.0, 40.0, 55.0):
            for count in (2, 3, 6):
                with self.subTest(angle=angle, count=count):
                    injector, flow = design(spray_half_angle_deg=angle, inlet_count=count)
                    again = swirl_injector_flow(injector, pressure_drop_pa=DROP, density_kg_m3=RHO,
                                                viscosity_pa_s=1e-3, inlet_loss_coefficient=0.6)
                    self.assertEqual(flow, again)
                    self.assertAlmostEqual(flow.mass_flow_kg_s / 0.1, 1.0, places=11)
                    self.assertAlmostEqual(flow.spray_half_angle_deg, angle, places=9)

    def test_friction_and_channel_loss(self) -> None:
        """Friction reduces swirl, so it narrows the cone and *raises* the flow; the channel loss lowers it."""
        injector, _ = design(viscosity_pa_s=0.0, inlet_loss_coefficient=0.0)
        common = {"pressure_drop_pa": DROP, "density_kg_m3": RHO}
        ideal = swirl_injector_flow(injector, viscosity_pa_s=0.0, inlet_loss_coefficient=0.0, **common)
        viscous = swirl_injector_flow(injector, viscosity_pa_s=2e-3, inlet_loss_coefficient=0.0, **common)
        lossy = swirl_injector_flow(injector, viscosity_pa_s=0.0, inlet_loss_coefficient=1.0, **common)
        self.assertLess(viscous.effective_constant, ideal.effective_constant)
        self.assertGreater(viscous.mass_flow_kg_s, ideal.mass_flow_kg_s)
        self.assertLess(viscous.spray_half_angle_deg, ideal.spray_half_angle_deg)
        self.assertLess(lossy.mass_flow_kg_s, ideal.mass_flow_kg_s)
        self.assertAlmostEqual(lossy.spray_half_angle_deg, ideal.spray_half_angle_deg, places=10)
        self.assertAlmostEqual(ideal.discharge_coefficient, ideal.ideal_discharge_coefficient, places=13)
        # The whole drop is spent: film head plus channel loss.
        head = lossy.mass_flow_kg_s / RHO / (math.pi * injector.nozzle_radius_m ** 2 * ideal.discharge_coefficient)
        self.assertAlmostEqual((0.5 * RHO * head ** 2 + 0.5 * RHO * lossy.inlet_velocity_m_s ** 2) / DROP, 1.0,
                               places=11)

    def test_friction_factor_is_continuous_across_both_laws(self) -> None:
        """Blasius below, smooth Colebrook above; the two cross near Re = 7e4."""
        injector, _ = design()
        previous = None
        for k in range(160):
            viscosity = 1e-3 * 10.0 ** (-k / 80.0)
            flow = swirl_injector_flow(injector, pressure_drop_pa=DROP, density_kg_m3=RHO, viscosity_pa_s=viscosity,
                                       inlet_loss_coefficient=0.6)
            blasius = 0.3164 / flow.inlet_reynolds_number ** 0.25
            self.assertGreaterEqual(flow.friction_factor, blasius * (1.0 - 1e-12))
            if flow.inlet_reynolds_number < 6e4:
                self.assertAlmostEqual(flow.friction_factor / blasius, 1.0, places=12)
            if previous is not None:
                self.assertLess(abs(flow.friction_factor / previous - 1.0), 0.01)
            previous = flow.friction_factor

    def test_flow_scales_with_the_square_root_of_the_drop(self) -> None:
        injector, _ = design(viscosity_pa_s=0.0)
        flows = [swirl_injector_flow(injector, pressure_drop_pa=drop, density_kg_m3=RHO, viscosity_pa_s=0.0,
                                     inlet_loss_coefficient=0.6).mass_flow_kg_s for drop in (1e5, 4e5)]
        self.assertAlmostEqual(flows[1] / flows[0], 2.0, places=11)


def numerical_response(injector: SwirlInjector, flow: SwirlFlow, s: complex, loss: float) -> complex:
    """Response at the nozzle entrance from numerical derivatives of the nonlinear relations."""
    outer, arm = injector.chamber_radius_m, injector.inlet_arm_m
    channels = injector.inlet_count * math.pi * injector.inlet_radius_m ** 2
    core, gamma = flow.chamber_core_radius_m, flow.circulation_m2_s
    # With friction the film carries less than u_in R_in; the relation stays proportional.
    grip = gamma / (flow.inlet_velocity_m_s * arm)
    base = np.array([math.pi * (outer ** 2 - core ** 2), flow.chamber_axial_velocity_m_s, gamma])

    def radius(section: float) -> float:
        return math.sqrt(outer ** 2 - section / math.pi)

    def head(state: np.ndarray) -> float:
        return 0.5 * state[1] ** 2 + 0.5 * (state[2] / radius(state[0])) ** 2

    def film_pressure(state: np.ndarray) -> float:
        """Area-averaged static head of the film over the gas core."""
        r = np.linspace(radius(state[0]), outer, 4001)
        profile = 0.5 * state[2] ** 2 * (1.0 / r[0] ** 2 - 1.0 / r ** 2) * r
        return 2.0 * np.trapezoid(profile, r) / (outer ** 2 - r[0] ** 2)

    def gradient(function: object, at: np.ndarray) -> np.ndarray:
        rows = []
        for i in range(len(at)):
            step = np.zeros(len(at))
            step[i] = 1e-5 * at[i]
            rows.append((np.asarray(function(at + step)) - np.asarray(function(at - step))) / (2.0 * step[i]))
        return np.array(rows).T

    # S_t + (S w)_x = 0;  w_t + w w_x + <p>_x/rho = 0;  Gamma_t + w Gamma_x = 0.
    # <p_x> at fixed radius is the derivative of the averaged pressure corrected for the moving
    # inner limit, which contributes nothing because the pressure vanishes there.
    def pressure_force(state: np.ndarray) -> np.ndarray:
        inner = radius(base[0])
        r = np.linspace(inner, outer, 4001)
        local = 0.5 * state[2] ** 2 * (1.0 / radius(state[0]) ** 2 - 1.0 / r ** 2)
        return 2.0 * np.trapezoid(local * r, r) / (outer ** 2 - inner ** 2)

    self_check = film_pressure(base)
    assert abs(self_check - pressure_force(base)) < 1e-9 * abs(self_check)
    section, axial, _ = base
    force = gradient(pressure_force, base)
    flux = np.array([[axial, section, 0.0], [force[0], axial + force[1], force[2]], [0.0, 0.0, axial]])
    carry = expm(-s * np.linalg.inv(flux) * injector.chamber_length_m)
    # Unknown state at the head end and the channel velocity.
    speed = flow.inlet_velocity_m_s
    head_slope = gradient(head, base)
    nozzle = gradient(lambda x: largest_flow(x[0], x[1], injector.nozzle_radius_m), np.array([head(base), gamma]))
    end = np.array([axial, section, 0.0]) - nozzle[0] * head_slope - nozzle[1] * np.array([0.0, 0.0, 1.0])
    matrix = np.zeros((4, 4), complex)
    matrix[0] = [axial, section, 0.0, -channels]
    matrix[1] = [0.0, 0.0, 1.0, -arm * grip]
    matrix[2] = [*head_slope, s * injector.inlet_length_m + loss * speed]
    matrix[3, :3] = end @ carry
    drop = head(base) + 0.5 * loss * speed ** 2
    solution = np.linalg.solve(matrix, np.array([0.0, 0.0, drop, 0.0]))
    leaving = carry @ solution[:3]
    return complex(axial * leaving[0] + section * leaving[1]) / (section * axial)


class DynamicResponse(unittest.TestCase):
    def test_quasi_steady_limit(self) -> None:
        """``mdot ~ sqrt(dp)`` gives 1/2 for every geometry; the three waves must combine to it."""
        for angle in (20.0, 40.0, 65.0):
            for loss in (0.0, 0.6):
                injector, flow = design(spray_half_angle_deg=angle, inlet_loss_coefficient=loss)
                for s in (0j, 1e-3j):
                    for spread in (0.0, 0.3):
                        result = respond(injector, flow, s, loss, spread)
                        self.assertLess(abs(result.response - 0.5), 1e-4)
                        self.assertLess(abs(result.inlet_response - 0.5), 1e-4)

    def test_against_numerical_linearisation(self) -> None:
        for angle, loss, viscosity in ((40.0, 0.0, 0.0), (40.0, 0.6, 1e-3), (60.0, 0.3, 0.0)):
            injector, flow = design(spray_half_angle_deg=angle, inlet_loss_coefficient=loss, viscosity_pa_s=viscosity,
                                    nozzle_length_ratio=0.0)
            for s in (2j * math.pi * 60.0, 2j * math.pi * 700.0, 50.0 + 2j * math.pi * 2500.0):
                with self.subTest(angle=angle, loss=loss, s=s):
                    ours = respond(injector, flow, s, loss).response
                    self.assertLess(abs(ours - numerical_response(injector, flow, s, loss)), 2e-4 * (1.0 + abs(ours)))

    def test_nozzle_transit(self) -> None:
        """A nearly critical film carries the same flow oscillation to the exit as the critical one.

        The nozzle is taken slightly supercritical, so that all three waves run downstream and the
        linear film equations can be integrated from the entrance state.
        """
        short, flow = design(viscosity_pa_s=0.0, inlet_loss_coefficient=0.0, nozzle_length_ratio=0.0)
        long = design(viscosity_pa_s=0.0, inlet_loss_coefficient=0.0, nozzle_length_ratio=0.5)[0]
        s = 2j * math.pi * 1500.0
        entering, leaving = respond(short, flow, s, 0.0), respond(long, flow, s, 0.0)
        outer = long.nozzle_radius_m
        core = outer * math.sqrt(1.0 - flow.filling_fraction)
        section, speed = math.pi * (outer ** 2 - core ** 2), flow.nozzle_axial_velocity_m_s
        gamma = flow.circulation_m2_s
        # The swirl arrives after the transit of the vortex chamber.
        turning = entering.inlet_response * cmath.exp(-s * long.chamber_length_m / flow.chamber_axial_velocity_m_s)
        weight = 1.0 / core ** 2 - 2.0 * math.log(outer / core) / (outer ** 2 - core ** 2)
        for margin in (1e-2, 1e-3):
            wave = speed / (1.0 + margin)
            flux = np.array([[speed, section, 0.0], [wave ** 2 / section, speed, gamma * weight], [0.0, 0.0, speed]])
            # Entrance state: the flow, the swirl and the condition that the film stays critical, for which
            # any split between area and velocity gives the same outflow in the limit.
            area = 0.3 * section * entering.response
            state = np.array([area, (entering.response * section * speed - speed * area) / section, gamma * turning])
            end = expm(-s * np.linalg.inv(flux) * long.nozzle_length_m) @ state
            outflow = (speed * end[0] + section * end[1]) / (section * speed)
            self.assertLess(abs(outflow - leaving.response), 3.0 * margin)

    def test_transit_spread_is_an_average_over_delays(self) -> None:
        """The spread factor is the mean of ``exp(-s T)`` over normally distributed transit times."""
        mean, spread, s = 3.3e-3, 0.12, 30.0 + 2j * math.pi * 250.0
        direct = [quad(lambda x, part=part: part(cmath.exp(-s * mean * (1.0 + spread * x))) * math.exp(-0.5 * x * x),
                       -9.0, 9.0, limit=400)[0] / math.sqrt(2.0 * math.pi)
                  for part in (lambda z: z.real, lambda z: z.imag)]
        self.assertLess(abs(_spread_delay(s * mean, spread) - complex(*direct)), 1e-10)

    def test_spread_removes_the_narrow_peaks(self) -> None:
        """What remains at high frequency is the response of the surface waves alone."""
        injector, flow = design()
        frequencies = [5.0 * k for k in range(1, 600)]
        sharp, smooth = ([abs(respond(injector, flow, 2j * math.pi * f, 0.6, spread).response) for f in frequencies]
                         for spread in (0.0, 0.2))
        self.assertGreater(max(sharp), 1.5 * max(smooth))
        high = [abs(respond(injector, flow, 2j * math.pi * 2500.0, 0.6, spread).response
                    - respond(injector, flow, 2j * math.pi * 2500.0, 0.6, 5.0).response) for spread in (0.0, 0.2)]
        self.assertGreater(high[0], 0.1)
        self.assertLess(high[1], 1e-6)

    def test_short_injector_follows_the_pressure(self) -> None:
        injector, flow = design(chamber_length_ratio=0.0, nozzle_length_ratio=0.0, inlet_length_ratio=0.0)
        for frequency in (10.0, 1e3, 1e5):
            result = respond(injector, flow, 2j * math.pi * frequency, 0.6)
            self.assertLess(abs(result.response - 0.5), 1e-12)

    def test_channel_inertia_dominates_at_high_frequency(self) -> None:
        injector, flow = design()
        values = [abs(respond(injector, flow, 2j * math.pi * f, 0.6).inlet_response) for f in (1e4, 1e5, 1e6)]
        self.assertLess(values[2], 0.02)
        self.assertLess(values[2], values[0])


class Validation(unittest.TestCase):
    def test_bad_inputs(self) -> None:
        injector, flow = design()
        cases = (
            lambda: design(spray_half_angle_deg=90.0), lambda: design(mass_flow_kg_s=0.0),
            lambda: design(inlet_count=0), lambda: design(inlet_count=2.5), lambda: design(viscosity_pa_s=-1.0),
            lambda: SwirlInjector(1e-3, 1e-3, 4, 2e-3, 1e-3, 1e-3, 1e-2),
            lambda: SwirlInjector(5e-3, 1e-3, 4, 1e-3, 1e-3, 2e-3, 1e-2),
            lambda: swirl_injector_flow("x", pressure_drop_pa=1e6, density_kg_m3=1e3, viscosity_pa_s=0.0,
                                        inlet_loss_coefficient=0.0),
            lambda: ideal_filling_fraction(-1.0),
            lambda: respond(injector, flow, complex("nan"), 0.0), lambda: respond(injector, "flow", 1j, 0.0),
            lambda: respond(injector, flow, 1j, 0.0, -0.1),
        )
        for index, call in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(RocketPropulsionError):
                call()

    def test_friction_limit_and_warning(self) -> None:
        with self.assertRaises(DomainError) as caught:
            design(spray_half_angle_deg=80.0, inlet_arm_ratio=12.0, viscosity_pa_s=0.05)
        self.assertEqual(caught.exception.code, "spray_angle_unreachable")
        slow = design(viscosity_pa_s=2e-2)[1]
        self.assertEqual([warning.code for warning in slow.warnings], ["outside_friction_range"])


if __name__ == "__main__":
    unittest.main()
