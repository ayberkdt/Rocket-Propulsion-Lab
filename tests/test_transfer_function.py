"""Response from a table: known flames recovered, modes unchanged, errors that hold, bad tables."""

from __future__ import annotations

import cmath
import math
import random
import unittest

import pytest

from rocket_propulsion.acoustics.chamber_modes import CombustionPlane, chamber_modes
from rocket_propulsion.acoustics.combustion_response import SensitiveTimeLag
from rocket_propulsion.acoustics.transfer_function import fit_transfer_function
from rocket_propulsion.acoustics.vaporization_response import VaporizationResponse
from rocket_propulsion.core.errors import ConvergenceError, RocketPropulsionError
from tests.test_chamber_modes import engine


def table(response, start: float = 300.0, step: float = 100.0, stop: float = 5500.0, *, scatter: float = 0.0,
          seed: int = 0):
    """Gain and phase of a response; ``scatter`` is relative for the gain and in rad for the phase."""
    source = random.Random(seed)
    frequencies = [start + step * k for k in range(int((stop - start) / step) + 1)]
    values = [response(2j * math.pi * frequency) for frequency in frequencies]
    return (frequencies, [abs(value) * (1.0 + source.gauss(0.0, scatter)) for value in values],
            [math.degrees(cmath.phase(value) + source.gauss(0.0, scatter)) for value in values])


def mean_errors(fitted, response, decay: float) -> tuple[float, float]:
    """Root-mean-square true and standard error over the table at one decay rate."""
    low, high = fitted.minimum_frequency_hz, fitted.maximum_frequency_hz
    points = [complex(-decay, 2.0 * math.pi * (low + (high - low) * (k + 0.5) / 20.0)) for k in range(20)]
    true = sum(abs(fitted(s) - response(s)) ** 2 for s in points)
    return math.sqrt(true / 20.0), math.sqrt(sum(fitted.standard_error(s) ** 2 for s in points) / 20.0)


class Recovery(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.flame_transfer_function#recovery", scope={"case": {"set": ["table of a known flame"]}}, oracle={"kind": "exact_solution", "revision": "sensitive time lag"})
    def test_modes_of_a_tabulated_flame_are_those_of_its_formula(self) -> None:
        chamber = engine(combustion=(CombustionPlane(0.02, 0.5), CombustionPlane(0.08, 0.5)))
        for name, response, tolerance in (("time lag", SensitiveTimeLag(1.2, 1.37e-4), 1.0),
                                          ("long time lag", SensitiveTimeLag(0.9, 4.1e-4), 1.0),
                                          ("vaporization", VaporizationResponse(1e-4, 0.45, 0.9), 3.0)):
            fitted = fit_transfer_function(*table(response))
            self.assertLess(fitted.maximum_error, 0.01)
            for order in (0, 1):
                found = chamber_modes(chamber, tangential_order=order, maximum_frequency_hz=5000.0,
                                      response=fitted, damping_window=0.05)
                exact = chamber_modes(chamber, tangential_order=order, maximum_frequency_hz=5000.0,
                                      response=response, damping_window=0.05)
                self.assertEqual([mode.name for mode in found], [mode.name for mode in exact])
                for one, two in zip(found, exact):
                    with self.subTest(flame=name, mode=one.name):
                        self.assertAlmostEqual(one.frequency_hz, two.frequency_hz, delta=2e-4 * two.frequency_hz)
                        self.assertAlmostEqual(one.growth_rate_s, two.growth_rate_s, delta=tolerance)

    def test_scatter_does_not_blow_up(self) -> None:
        response = SensitiveTimeLag(1.0, 2e-4)
        fitted = fit_transfer_function(*table(response, step=50.0, scatter=0.03))
        for frequency in (500.0, 2000.0, 4000.0):
            for growth in (-1000.0, -300.0, 0.0, 300.0):
                s = complex(growth, 2.0 * math.pi * frequency)
                self.assertLess(abs(fitted(s) - response(s)), 0.08)
        self.assertLess(sum(abs(weight) for weight in fitted.weights), 6.0)

    def test_the_lowest_frequency_of_a_table_does_not_decide_what_it_is_good_for(self) -> None:
        response = SensitiveTimeLag(1.0, 2e-4)
        fits = [fit_transfer_function(*table(response, start=start, step=100.0, scatter=0.02))
                for start in (100.0, 1000.0)]
        for fitted in fits:
            self.assertLess(fitted.minimum_growth_rate_s, -1500.0)
            self.assertLess(mean_errors(fitted, response, 1500.0)[0], 0.1)

    def test_a_late_answer_shortens_the_reach(self) -> None:
        """A second answer after 2 ms needs a long memory, and fast decay amplifies its error."""
        early = SensitiveTimeLag(1.0, 2e-4)

        def late(s: complex) -> complex:
            return early(s) + 0.4 * cmath.exp(-2e-3 * s + 0.5 * (8e-5 * s) ** 2)

        fits = {response: fit_transfer_function(*table(response, scatter=0.02)) for response in (early, late)}
        self.assertGreater(fits[late].memory_s, 2e-3)
        self.assertGreater(fits[late].minimum_growth_rate_s, 0.7 * fits[early].minimum_growth_rate_s)
        self.assertLess(mean_errors(fits[late], late, 300.0)[0], 0.06)

    @pytest.mark.ykn_claim("rpl.flame_transfer_function#recovery", scope={"case": {"set": ["24 tables with scatter"]}},
                           oracle={"kind": "manufactured_universe", "revision": "tables with known scatter"})
    def test_the_standard_error_holds(self) -> None:
        """Over 24 tables the true error is as large as stated, at steady and at decaying oscillation."""
        source, ratios = random.Random(4), []
        for seed in range(24):
            response = SensitiveTimeLag(source.uniform(0.3, 1.5), 10.0 ** source.uniform(-4.3, -3.4))
            scatter = source.choice([0.02, 0.05])
            rows = table(response, step=200.0, scatter=scatter, seed=seed)
            fitted = fit_transfer_function(*rows)
            for decay in (0.0, 600.0, -fitted.minimum_growth_rate_s):
                true, stated = mean_errors(fitted, response, decay)
                ratios.append(true / stated)
            self.assertLess(stated, 0.105 * max(rows[1]))
        ratios.sort()
        self.assertTrue(0.5 < ratios[len(ratios) // 2] < 1.3, ratios[len(ratios) // 2])
        self.assertLess(ratios[int(0.9 * len(ratios))], 2.0)

    def test_rows_are_judged_by_their_mean(self) -> None:
        """One row of a measured table may be far off without making the table useless."""
        response = SensitiveTimeLag(1.0, 2e-4)
        frequencies, gains, phases = table(response, step=150.0, scatter=0.02)
        gains[10] *= 1.4
        fitted = fit_transfer_function(frequencies, gains, phases)
        self.assertGreater(fitted.maximum_error, 0.1)
        self.assertLess(fitted.rms_error, 0.1)
        self.assertLess(mean_errors(fitted, response, 300.0)[0], 0.12)
        with self.assertRaises(ConvergenceError):
            fit_transfer_function(frequencies, gains, phases, accepted_error=0.03)

    def test_a_stated_penalty_is_used(self) -> None:
        response = SensitiveTimeLag(1.0, 2e-4)
        self.assertEqual(fit_transfer_function(*table(response), smoothing=3e-3).smoothing, 3e-3)

    def test_range_and_memory(self) -> None:
        fitted = fit_transfer_function(*table(SensitiveTimeLag(1.0, 2e-4)))
        self.assertTrue(fitted.covers(300.0) and fitted.covers(5500.0))
        self.assertFalse(fitted.covers(200.0) or fitted.covers(6000.0))
        self.assertLessEqual(fitted.memory_s, 0.5 / 100.0 + fitted.lag_step_s)


class Refusals(unittest.TestCase):
    def test_a_lag_that_the_table_cannot_resolve(self) -> None:
        good = table(SensitiveTimeLag(1.0, 2e-4))
        with self.assertRaises(RocketPropulsionError):
            fit_transfer_function(*good, memory_s=0.01)
        with self.assertRaises(ConvergenceError) as caught:
            fit_transfer_function(*good, memory_s=5e-5)
        self.assertEqual(caught.exception.code, "transfer_function_misfit")

    def test_bad_tables(self) -> None:
        f, g, p = [500.0, 600.0, 700.0, 800.0], [1.0] * 4, [0.0] * 4
        for bad in ((f[:3], g[:3], p[:3]), (f, g[:3], p), (f[::-1], g, p), ([0.0, *f[1:]], g, p), (f, [-1.0, *g[1:]], p),
                    (f, [0.0] * 4, p), (f, g, [math.nan, 0.0, 0.0, 0.0]), ("abc", g, p)):
            with self.subTest(bad=bad), self.assertRaises(RocketPropulsionError):
                fit_transfer_function(*bad)
        with self.assertRaises(RocketPropulsionError):
            fit_transfer_function(f, g, p, smoothing=2.0)


if __name__ == "__main__":
    unittest.main()
