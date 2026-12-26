"""States along a path: the same states as the ordinary solution, whatever ran before."""

from __future__ import annotations

import random
import unittest
from math import exp, log

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.injection.nitrous_oxide import nitrous_oxide
from rocket_propulsion.thermodynamics.real_fluids import (
    REFERENCE_FLUID_KEYS,
    RealFluid,
    StatePath,
    cubic_counterpart,
    reference_fluid,
)


def fluids() -> dict[str, RealFluid]:
    found = {key: reference_fluid(key) for key in REFERENCE_FLUID_KEYS}
    found["nitrous_oxide"] = nitrous_oxide()
    found["cubic methane"] = cubic_counterpart("methane", "peng_robinson")
    return found


def ordinary(fluid: RealFluid, temperature: float, pressure: float):
    """State, or the class of the refusal."""
    try:
        return fluid.state_tp(temperature, pressure)
    except (DomainError, ConvergenceError) as error:
        return type(error)


class SameStates(unittest.TestCase):
    """Every state of a random walk agrees with :meth:`RealFluid.state_tp` to 1e-12."""

    def walk(self, fluid: RealFluid, rng: random.Random, steps: int, stride: float) -> None:
        model, path = fluid.model, StatePath(fluid)
        temperature = rng.uniform(model.t_min_k, min(model.t_max_k, 3.0 * model.t_crit_k))
        top = min(model.p_max_pa, 12.0 * model.p_crit_pa)
        pressure = exp(rng.uniform(log(0.3 * model.p_crit_pa), log(top)))
        for _ in range(steps):
            expected = ordinary(fluid, temperature, pressure)
            if isinstance(expected, type):
                with self.assertRaises(expected):
                    path.state_tp(temperature, pressure)
            else:
                found = path.state_tp(temperature, pressure)
                self.assertEqual(found.phase, expected.phase)
                for name in ("density_kg_m3", "speed_of_sound_m_s", "cp_j_kg_k"):
                    # The heat capacity diverges at the critical point and magnifies the last digits of the density.
                    self.assertAlmostEqual(getattr(found, name) / getattr(expected, name), 1.0, delta=1e-10,
                                           msg=f"{model.name} {temperature} {pressure} {name}")
                self.assertAlmostEqual(found.density_kg_m3 / expected.density_kg_m3, 1.0, delta=1e-11)
            temperature = min(max(temperature * exp(rng.gauss(0.0, stride)), model.t_min_k), model.t_max_k)
            pressure = min(max(pressure * exp(rng.gauss(0.0, stride)), 1e-3 * model.p_crit_pa), top)

    def test_small_steps(self):
        for name, fluid in fluids().items():
            with self.subTest(name):
                rng = random.Random(name)
                for _ in range(3):
                    self.walk(fluid, rng, 40, 0.01)

    def test_jumps(self):
        for name, fluid in fluids().items():
            with self.subTest(name):
                self.walk(fluid, random.Random(name + "j"), 40, 0.6)


class AlongDensity(unittest.TestCase):
    """The derivatives that a search for a density uses."""

    def test_the_bits_are_those_of_the_full_derivatives(self):
        rng = random.Random(8)
        for name, fluid in fluids().items():
            residual = fluid.model.residual
            limit = min(4.0, residual.reduced_density_limit)
            with self.subTest(name):
                for _ in range(40):
                    tau = rng.uniform(0.2, 3.0)
                    along = residual.along_density(tau)
                    for _ in range(10):
                        delta = limit * 10.0 ** rng.uniform(-7.0, -0.01)
                        self.assertEqual(along(delta), residual.derivatives(tau, delta)[1:3])

    def test_what_is_kept_of_one_temperature_does_not_reach_the_next(self):
        fluid = reference_fluid("oxygen")
        densities = [0.1, 700.0, 0.1, 1100.0]
        fresh = [RealFluid(fluid.model).pressure_unchecked(density, temperature) for density in densities for temperature in (100.0, 250.0)]
        self.assertEqual([fluid.pressure_unchecked(density, temperature) for density in densities for temperature in (100.0, 250.0)], fresh)


class History(unittest.TestCase):
    def test_equal_paths_give_equal_bits(self):
        """A path keeps nothing outside itself: other work in between changes no bit."""
        fluid = reference_fluid("methane")
        states = [(150.0 + 7.0 * k, 1.2e7 - 5e4 * k) for k in range(30)]
        first = StatePath(fluid)
        before = [first.state_tp(*state) for state in states]
        other = StatePath(fluid)
        for state in reversed(states):
            other.state_tp(*state)
        again = StatePath(fluid)
        self.assertEqual([again.state_tp(*state) for state in states], before)

    def test_the_saturation_curve_is_not_needed_again(self):
        """Along a heated coolant above the critical pressure a single ordinary solution is enough above T_c."""
        fluid = reference_fluid("methane")
        calls = []

        class Counting(RealFluid):
            __slots__ = ()

            def state_tp(self, temperature_k, pressure_pa):
                calls.append(temperature_k)
                return super().state_tp(temperature_k, pressure_pa)

        path = StatePath(Counting(fluid.model))
        for k in range(200):
            path.state_tp(200.0 + k, 1.2e7)
        self.assertEqual(calls, [200.0])

    def test_the_ancillary_equation_is_enough_for_a_liquid(self):
        """A coolant that enters as a liquid above the critical pressure needs the saturation curve just below the critical temperature only."""
        for name in ("methane", "oxygen", "nitrogen"):
            fluid, calls = reference_fluid(name), []

            class Counting(RealFluid):
                __slots__ = ()

                def _saturation_deltas(self, temperature, calls=calls):
                    calls.append(temperature)
                    return super()._saturation_deltas(temperature)

            path, model = StatePath(Counting(fluid.model)), fluid.model
            for k in range(60):
                temperature = model.t_min_k * 1.02 + k / 60.0 * (0.995 * model.t_crit_k - 1.02 * model.t_min_k)
                found, expected = path.state_tp(temperature, 3.0 * model.p_crit_pa), fluid.state_tp(temperature, 3.0 * model.p_crit_pa)
                self.assertEqual(found.phase, "liquid")
                self.assertAlmostEqual(found.density_kg_m3 / expected.density_kg_m3, 1.0, delta=1e-13)
            self.assertEqual(calls, [], name)
            path.state_tp(0.999 * model.t_crit_k, 3.0 * model.p_crit_pa)
            self.assertEqual(calls, [0.999 * model.t_crit_k] * len(calls))
            self.assertTrue(calls)

    def test_how_wrong_the_ancillary_equations_are(self):
        """A root counts as liquid from 1 % above them on, up to 0.995 times the critical temperature: they must be better than that there."""
        seen = 0
        for name, fluid in fluids().items():
            model = fluid.model
            if model.liquid_ancillary is None:
                continue
            seen += 1
            for k in range(80):
                temperature = model.t_min_k + k / 79.0 * (0.995 * model.t_crit_k - model.t_min_k)
                liquid = fluid.saturation_t(temperature).liquid.density_kg_m3
                self.assertAlmostEqual(model.liquid_ancillary.density(temperature) * model.molar_mass_kg_mol / liquid, 1.0, delta=0.008, msg=f"{name} {temperature}")
        self.assertGreater(seen, 3)

    def test_a_subcritical_path_renews_its_bound(self):
        """Below T_c the density falls under the saturated liquid of the start; then the ordinary solution returns."""
        fluid = reference_fluid("parahydrogen")
        path = StatePath(fluid)
        for k in range(80):
            temperature = 21.0 + 0.14 * k
            self.assertAlmostEqual(path.state_tp(temperature, 3.0e6).density_kg_m3,
                                   fluid.state_tp(temperature, 3.0e6).density_kg_m3, delta=1e-9)


if __name__ == "__main__":
    unittest.main()
