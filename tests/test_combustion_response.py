"""Burning-rate responses: sensitive time lag, its inverse and injection coupling."""

from __future__ import annotations

import cmath
import math
import unittest

from rocket_propulsion.acoustics.combustion_response import (
    CombinedResponse,
    InjectionCoupledResponse,
    InjectionStream,
    SensitiveTimeLag,
    split_response,
    time_lag_parameters,
)
from rocket_propulsion.core.errors import RocketPropulsionError


class TimeLag(unittest.TestCase):
    def test_maximum_and_zero_of_the_response(self) -> None:
        """``R = 2 n`` at half a period of lag and 0 at a whole period."""
        response = SensitiveTimeLag(0.7, 2e-4)
        self.assertAlmostEqual(abs(response(1j * math.pi / 2e-4) - 1.4), 0.0, places=12)
        self.assertAlmostEqual(abs(response(2j * math.pi / 2e-4)), 0.0, places=12)
        self.assertEqual(response(0j), 0j)

    def test_inverse(self) -> None:
        for index in (0.3, 1.0, 2.5):
            for product in (0.4, 2.0, 3.1, 5.8):  # omega tau within one period
                frequency = 2500.0
                lag = product / (2.0 * math.pi * frequency)
                value = SensitiveTimeLag(index, lag)(2j * math.pi * frequency)
                with self.subTest(index=index, product=product):
                    back = time_lag_parameters(value, frequency)
                    self.assertAlmostEqual(back.interaction_index, index, places=11)
                    self.assertAlmostEqual(back.time_lag_s / lag, 1.0, places=11)
                    later = time_lag_parameters(value, frequency, cycle=2)
                    self.assertAlmostEqual(later.time_lag_s - back.time_lag_s, 2.0 / frequency, places=15)

    def test_no_positive_index_gives_a_damping_response(self) -> None:
        self.assertIsNone(time_lag_parameters(-0.2 + 0.4j, 1000.0))
        self.assertIsNone(time_lag_parameters(0j, 1000.0))


class InjectionCoupling(unittest.TestCase):
    def test_sign_and_lag(self) -> None:
        """A higher pressure lowers the injected flow, which burns one lag later."""
        stream = InjectionStream(lambda s: 0.4 + 0j, 1e-4)
        response = InjectionCoupledResponse((stream,))
        self.assertAlmostEqual(abs(response(0j) + 0.4), 0.0, places=15)  # quasi-steady: stabilising
        half_period = 1j * math.pi / 1e-4
        self.assertAlmostEqual(abs(response(half_period) - 0.4), 0.0, places=14)  # half a period later: driving

    def test_streams_add_and_combine(self) -> None:
        a = InjectionStream(lambda s: 0.3 / (1.0 + 1e-4 * s), 1e-4)
        b = InjectionStream(lambda s: 0.2 + 0j, 3e-4)
        s = 100 + 9000j
        both = InjectionCoupledResponse((a, b))(s)
        self.assertAlmostEqual(abs(both - InjectionCoupledResponse((a,))(s) - InjectionCoupledResponse((b,))(s)),
                               0.0, places=15)
        lag = SensitiveTimeLag(0.5, 2e-4)
        self.assertAlmostEqual(abs(CombinedResponse((lag, InjectionCoupledResponse((a, b))))(s) - both - lag(s)),
                               0.0, places=15)
        self.assertAlmostEqual(abs(both + 0.3 / (1.0 + 1e-4 * s) * cmath.exp(-1e-4 * s)
                                   + 0.2 * cmath.exp(-3e-4 * s)), 0.0, places=15)


    def test_travel_to_the_flame_adds_to_the_lag(self) -> None:
        still = InjectionStream(lambda s: 0.4 + 0j, 1e-4)
        moving = InjectionStream(lambda s: 0.2 + 0j, 1e-4, axial_velocity_m_s=50.0)
        self.assertEqual(still.lag_at(0.2), 1e-4)
        self.assertAlmostEqual(moving.lag_at(0.01), 3e-4, places=15)
        s = 200.0 + 8000j
        face, away = InjectionCoupledResponse((still, moving)).at_stations(s, (0.0, 0.01))
        self.assertEqual(face, InjectionCoupledResponse((still, moving))(s))
        self.assertAlmostEqual(abs(away + 0.4 * cmath.exp(-1e-4 * s) + 0.2 * cmath.exp(-3e-4 * s)), 0.0, places=15)

    def test_split_by_the_pressure_that_is_followed(self) -> None:
        """A time lag answers the pressure at the flame, an injector that at its own exit."""
        lag = SensitiveTimeLag(0.5, 2e-4)
        coupled = InjectionCoupledResponse((InjectionStream(lambda s: 0.4 + 0j, 1e-4),))
        self.assertEqual(split_response(None), ((), ()))
        self.assertEqual(split_response(lag), ((lag,), ()))
        self.assertEqual(split_response(coupled), ((), (coupled,)))
        self.assertEqual(split_response(CombinedResponse((coupled, CombinedResponse((lag, coupled))))),
                         ((lag,), (coupled, coupled)))


class Validation(unittest.TestCase):
    def test_bad_inputs(self) -> None:
        cases = (
            lambda: SensitiveTimeLag(-0.1, 1e-4), lambda: SensitiveTimeLag(0.1, float("inf")),
            lambda: InjectionStream(1.0, 1e-4), lambda: InjectionStream(abs, -1e-4),
            lambda: InjectionStream(abs, 1e-4, axial_velocity_m_s=0.0),
            lambda: InjectionCoupledResponse(()), lambda: InjectionCoupledResponse((1,)),
            lambda: CombinedResponse(()), lambda: CombinedResponse((3,)),
            lambda: time_lag_parameters(1.0, 0.0), lambda: time_lag_parameters(complex("inf"), 10.0),
            lambda: time_lag_parameters(1.0, 10.0, cycle=-1),
        )
        for index, call in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(RocketPropulsionError):
                call()


if __name__ == "__main__":
    unittest.main()
