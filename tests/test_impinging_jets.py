"""Impinging jets: conservation of mass and momentum, the growth integral and the momentum balance."""

from __future__ import annotations

import math
import unittest

import pytest
from scipy.integrate import quad

from rocket_propulsion.core.errors import RocketPropulsionError
from rocket_propulsion.injection.impinging import Jet, like_doublet, sheet_thickness, unlike_doublet

CASE = {"jet_diameter_m": 0.6e-3, "jet_velocity_m_s": 18.0, "half_angle_deg": 30.0,
        "liquid_density_kg_m3": 998.0, "liquid_viscosity_pa_s": 1e-3, "surface_tension_n_m": 0.0728,
        "gas_density_kg_m3": 1.2}


class Sheet(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.injection_impinging#sheet_balance", scope={"case": {"set": ["equal jets"]}},
                           oracle={"kind": "hand_derivation", "revision": "integrals over the azimuth"})
    def test_mass_and_momentum_of_both_jets(self) -> None:
        """``int h r dphi = 2 (pi d^2/4)`` and its axial momentum is that of the jets."""
        for angle in (15.0, 30.0, 45.0, 90.0):
            def section(phi: float, angle: float = angle) -> float:
                return 0.01 * sheet_thickness(jet_diameter_m=1e-3, half_angle_deg=angle, radius_m=0.01,
                                              azimuth_deg=math.degrees(phi))
            jets = 2.0 * 0.25 * math.pi * 1e-6
            with self.subTest(angle=angle):
                mass = quad(section, 0.0, 2.0 * math.pi, epsabs=1e-16)[0]
                axial = quad(lambda phi: section(phi) * math.cos(phi), 0.0, 2.0 * math.pi, epsabs=1e-16)[0]
                self.assertAlmostEqual(mass / jets, 1.0, places=9)
                self.assertAlmostEqual(axial / jets, math.cos(math.radians(angle)), places=9)


class Breakup(unittest.TestCase):
    def test_published_correlation_form(self) -> None:
        """The derivation reproduces the exponents and, within rounding, the published constant 2.62/12^(1/3)."""
        for gas in (0.3, 1.2, 12.0):
            for angle in (20.0, 30.0, 45.0):
                result = like_doublet(**{**CASE, "gas_density_kg_m3": gas, "half_angle_deg": angle})
                theta = math.radians(angle)
                shape = (1.0 - math.cos(theta)) ** 2 / math.sin(theta) ** 3
                group = result.weber_number * shape
                density = gas / 998.0
                self.assertAlmostEqual(result.breakup_length_m / 0.6e-3 * density ** (2 / 3) * group ** (1 / 3), 5.451,
                                       places=3)
                drop = result.drop_diameter_m / 0.6e-3 * density ** (1 / 6) * group ** (1 / 3)
                self.assertAlmostEqual(drop / (2.62 / 12.0 ** (1 / 3)), 1.0, delta=0.005)

    def test_wave_growth_reaches_exp_12(self) -> None:
        """Quadrature of ``beta = rho_g U^2/sqrt(2 rho_l sigma h)`` along the centre line."""
        result = like_doublet(**CASE)

        def rate(r: float) -> float:
            h = sheet_thickness(jet_diameter_m=0.6e-3, half_angle_deg=30.0, radius_m=r, azimuth_deg=0.0)
            return 1.2 * 18.0 ** 2 / math.sqrt(2.0 * 998.0 * 0.0728 * h) / 18.0

        self.assertAlmostEqual(quad(rate, 1e-12, result.breakup_length_m)[0], 12.0, places=6)

    def test_most_amplified_wave(self) -> None:
        """The wavelength maximises ``beta^2 = (2 rho_g U^2 k - 2 sigma k^2)/(rho_l h)``."""
        result = like_doublet(**CASE)
        best = 2.0 * math.pi / result.wavelength_m

        def square(k: float) -> float:
            return 2.0 * 1.2 * 18.0 ** 2 * k - 2.0 * 0.0728 * k * k

        for factor in (0.99, 1.01):
            self.assertLess(square(factor * best), square(best))
        self.assertAlmostEqual(math.sqrt(square(best) / (998.0 * result.sheet_thickness_at_breakup_m)),
                               1.2 * 18.0 ** 2 / math.sqrt(2.0 * 998.0 * 0.0728 * result.sheet_thickness_at_breakup_m),
                               places=6)

    def test_volume_of_the_ligament(self) -> None:
        result = like_doublet(**CASE)
        self.assertAlmostEqual(0.25 * math.pi * result.ligament_diameter_m ** 2
                               / (0.5 * result.wavelength_m * result.sheet_thickness_at_breakup_m), 1.0, places=12)
        # Rayleigh: one drop per 4.51... = sqrt(2) pi diameters of ligament.
        self.assertAlmostEqual(math.pi / 6.0 * result.drop_diameter_m ** 3
                               / (0.25 * math.pi * result.ligament_diameter_m ** 2
                                  * math.sqrt(2.0) * math.pi * result.ligament_diameter_m), 1.0, places=12)

    def test_warnings(self) -> None:
        self.assertEqual(like_doublet(**CASE).warnings, ())
        fast = like_doublet(**{**CASE, "jet_velocity_m_s": 80.0, "gas_density_kg_m3": 30.0})
        self.assertEqual({warning.code for warning in fast.warnings}, {"outside_measured_weber_range", "short_waves"})


class UnlikeJets(unittest.TestCase):
    def test_momentum_vectors(self) -> None:
        a, b = Jet(0.06, 1140.0, 1.6e-3, 25.0), Jet(0.025, 800.0, 1.1e-3, 35.0)
        result = unlike_doublet(a, b)
        across = 0.06 * a.velocity_m_s * math.sin(math.radians(25.0)) - 0.025 * b.velocity_m_s * math.sin(
            math.radians(35.0))
        along = 0.06 * a.velocity_m_s * math.cos(math.radians(25.0)) + 0.025 * b.velocity_m_s * math.cos(
            math.radians(35.0))
        self.assertAlmostEqual(math.tan(math.radians(result.resultant_angle_deg)), across / along, places=12)
        self.assertAlmostEqual(result.resultant_velocity_m_s, math.hypot(across, along) / 0.085, places=10)
        mirrored = unlike_doublet(b, a)
        self.assertAlmostEqual(mirrored.resultant_angle_deg, -result.resultant_angle_deg, places=12)
        self.assertAlmostEqual(mirrored.rupe_number * result.rupe_number, 1.0, places=12)

    def test_equal_jets_leave_along_the_axis(self) -> None:
        jet = Jet(0.05, 1000.0, 1.5e-3, 30.0)
        result = unlike_doublet(jet, jet)
        self.assertEqual(result.resultant_angle_deg, 0.0)
        self.assertAlmostEqual(result.rupe_number, 1.0, places=14)
        self.assertAlmostEqual(result.resultant_velocity_m_s / jet.velocity_m_s, math.cos(math.radians(30.0)), places=12)

    def test_balanced_diameter(self) -> None:
        a, b = Jet(0.06, 1140.0, 1.6e-3, 25.0), Jet(0.025, 800.0, 1.1e-3, 35.0)
        diameter = unlike_doublet(a, b).balanced_diameter_1_m
        self.assertAlmostEqual(unlike_doublet(Jet(0.06, 1140.0, diameter, 25.0), b).rupe_number, 1.0, places=11)


class Validation(unittest.TestCase):
    def test_bad_inputs(self) -> None:
        jet = Jet(0.05, 1000.0, 1.5e-3, 30.0)
        cases = [lambda key=key: like_doublet(**{**CASE, key: 0.0}) for key in CASE]
        cases += [lambda: like_doublet(**{**CASE, "half_angle_deg": 91.0}), lambda: Jet(0.05, 1000.0, 1.5e-3, 90.0),
                  lambda: Jet(0.0, 1000.0, 1.5e-3, 30.0), lambda: unlike_doublet(jet, "jet"),
                  lambda: sheet_thickness(jet_diameter_m=1e-3, half_angle_deg=30.0, radius_m=0.0, azimuth_deg=0.0)]
        for index, call in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(RocketPropulsionError):
                call()


if __name__ == "__main__":
    unittest.main()
