"""Drop-size distributions against quadrature, and combustion planes from the vaporization curve."""

from __future__ import annotations

import math
import unittest

from scipy.integrate import quad

from rocket_propulsion.core.errors import DomainError, RocketPropulsionError
from rocket_propulsion.injection.spray import (
    LogNormalSpray,
    RosinRammlerSpray,
    vaporization_planes,
    vaporization_station,
)
from rocket_propulsion.thermochemistry.vaporization import percent_vaporized


class Distributions(unittest.TestCase):
    SPRAYS = (RosinRammlerSpray(100e-6, 3.5), RosinRammlerSpray(60e-6, 5.0), LogNormalSpray(80e-6, 1.6),
              LogNormalSpray(80e-6, 2.3))

    def test_mean_diameters_against_quadrature(self) -> None:
        """``D_pq`` from its definition, integrated over the volume fraction ``Q``."""
        for spray in self.SPRAYS:
            def moment(order: float, spray: object = spray) -> float:
                # Q = Phi(x) removes the end-point singularities of the inverse distribution.
                def integrand(x: float) -> float:
                    fraction = 0.5 * math.erfc(-x / math.sqrt(2.0))
                    if not 0.0 < fraction < 1.0:
                        return 0.0
                    return (spray.diameter_at(fraction) / 1e-4) ** (order - 3.0) * math.exp(-0.5 * x * x)
                return quad(integrand, -8.0, 8.0, limit=400, epsabs=0.0, epsrel=1e-11)[0] / math.sqrt(2.0 * math.pi)
            for p, q in ((3.0, 2.0), (3.0, 1.0), (4.0, 3.0), (2.0, 1.0)):
                with self.subTest(spray=spray, p=p, q=q):
                    exact = 1e-4 * (moment(p) / moment(q)) ** (1.0 / (p - q))
                    self.assertAlmostEqual(spray.mean_diameter(p, q) / exact, 1.0, places=5)

    def test_inverse_and_median(self) -> None:
        for spray in self.SPRAYS:
            for fraction in (0.001, 0.1, 0.5, 0.9, 0.999):
                self.assertAlmostEqual(spray.volume_fraction_below(spray.diameter_at(fraction)), fraction, places=12)
        self.assertAlmostEqual(LogNormalSpray(80e-6, 1.6).diameter_at(0.5), 80e-6, places=15)
        self.assertAlmostEqual(RosinRammlerSpray(100e-6, 2.0).volume_fraction_below(100e-6), 1.0 - math.exp(-1.0),
                               places=14)

    def test_sauter_mean_constructors(self) -> None:
        self.assertAlmostEqual(RosinRammlerSpray.from_sauter_mean(70e-6, 2.5).mean_diameter(3, 2) / 70e-6, 1.0,
                               places=12)
        self.assertAlmostEqual(LogNormalSpray.from_sauter_mean(70e-6, 2.3).mean_diameter(3, 2) / 70e-6, 1.0,
                               places=12)

    def test_mean_diameters_are_ordered(self) -> None:
        for spray in self.SPRAYS:
            values = [spray.mean_diameter(p, q) for p, q in ((2, 1), (3, 1), (3, 2), (4, 3))]
            self.assertEqual(values, sorted(values))

    def test_diverging_moment_is_refused(self) -> None:
        with self.assertRaises(DomainError) as caught:
            RosinRammlerSpray(100e-6, 1.5).mean_diameter(1.0, 0.0)
        self.assertEqual(caught.exception.code, "moment_diverges")


class CombustionDistribution(unittest.TestCase):
    def test_planes_follow_the_curve(self) -> None:
        length, reach = 0.25, 0.20
        result = vaporization_planes(chamber_length_m=length, generalized_length_m=reach, planes=10)
        self.assertAlmostEqual(result.vaporized_fraction, percent_vaporized(reach) / 100.0, places=14)
        self.assertAlmostEqual(math.fsum(plane.fraction for plane in result.planes), 1.0, places=12)
        for k, plane in enumerate(result.planes):
            here = percent_vaporized(reach * plane.position_m / length) / percent_vaporized(reach)
            self.assertAlmostEqual(here, (k + 0.5) / 10.0, places=11)

    def test_a_single_plane_stands_where_half_has_vaporized(self) -> None:
        (plane,) = vaporization_planes(chamber_length_m=0.25, generalized_length_m=0.20, planes=1).planes
        self.assertEqual(plane.fraction, 1.0)
        self.assertAlmostEqual(percent_vaporized(0.20 * plane.position_m / 0.25), 0.5 * percent_vaporized(0.20), places=10)

    def test_station_inverts_the_curve(self) -> None:
        length, reach = 0.25, 0.20
        shares = [0.0, 0.1, 0.45, 0.9, 1.0]
        places = [vaporization_station(share, chamber_length_m=length, generalized_length_m=reach) for share in shares]
        self.assertEqual((places[0], places[-1]), (0.0, length))
        for share, place in zip(shares[1:], places[1:]):
            self.assertAlmostEqual(percent_vaporized(reach * place / length) / percent_vaporized(reach), share, places=11)
        for bad in (-0.1, 1.1, True):
            with self.subTest(share=bad), self.assertRaises(RocketPropulsionError):
                vaporization_station(bad, chamber_length_m=length, generalized_length_m=reach)

    def test_finer_drops_burn_closer_to_the_face(self) -> None:
        centre = {}
        for reach in (0.05, 0.5, 2.0):
            planes = vaporization_planes(chamber_length_m=0.25, generalized_length_m=reach, planes=20).planes
            centre[reach] = math.fsum(plane.fraction * plane.position_m for plane in planes)
        self.assertGreater(centre[0.05], centre[0.5])
        self.assertGreater(centre[0.5], centre[2.0])


class Validation(unittest.TestCase):
    def test_bad_inputs(self) -> None:
        spray = LogNormalSpray(80e-6, 1.6)
        cases = (
            lambda: RosinRammlerSpray(0.0, 2.0), lambda: RosinRammlerSpray(1e-4, -1.0),
            lambda: RosinRammlerSpray.from_sauter_mean(1e-4, 1.0), lambda: LogNormalSpray(1e-4, 1.0),
            lambda: spray.mean_diameter(3, 3), lambda: spray.diameter_at(1.0), lambda: spray.diameter_at(0.0),
            lambda: spray.volume_fraction_below(0.0),
            lambda: vaporization_planes(chamber_length_m=0.2, generalized_length_m=5.0, planes=5),
            lambda: vaporization_planes(chamber_length_m=0.2, generalized_length_m=0.2, planes=0),
            lambda: vaporization_planes(chamber_length_m=0.2, generalized_length_m=3e-4, planes=20),
        )
        for index, call in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(RocketPropulsionError):
                call()


if __name__ == "__main__":
    unittest.main()
