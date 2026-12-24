"""Hand-calculation and refusal tests of the steady design chain (``rocket_propulsion.design``).

Every expected value below is written out from the governing relation with
round inputs chosen so that the arithmetic can be followed by hand; the
geometric integrals (frustum volume, spheroidal dome area) are also checked
against an independent numerical quadrature.
"""

from __future__ import annotations

import unittest
from math import atanh, cos, log10, pi, sin, sqrt

from rocket_propulsion.api.routes import ROUTE_METADATA, dispatch_calculation
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.design import (
    FeedComponent,
    ResidualStatement,
    StatedTerm,
    close_feed_pressure,
    conical_frustum_volume,
    dome_area,
    propellant_budget,
    size_cylindrical_conical_chamber,
    size_cylindrical_tank,
    size_injector_orifice,
    size_spherical_tank,
    size_thrust_chamber,
    solve_feed_line,
    split_by_hole_count,
    split_by_hole_diameter,
    tank_volumes,
)

G0 = 9.80665


def simpson(function, lower: float, upper: float, intervals: int = 2000) -> float:
    """Composite Simpson rule, used as an independent check of closed forms."""
    step = (upper - lower) / intervals
    total = function(lower) + function(upper)
    for index in range(1, intervals):
        total += (4 if index % 2 else 2) * function(lower + index * step)
    return total * step / 3.0


def term(key: str, status: str, value: float | None = None, reason: str = "") -> StatedTerm:
    return StatedTerm(key=key, status=status, value=value, reason=reason)  # type: ignore[arg-type]


class InjectorOrificeTests(unittest.TestCase):
    # mdot = 1 kg/s, rho = 1000 kg/m^3, dp = 2e5 Pa, Cd = 0.5:
    # sqrt(2 rho dp) = sqrt(4e8) = 2e4, so A = 1 / (0.5 * 2e4) = 1e-4 m^2;
    # v = 0.5 sqrt(2 * 2e5 / 1000) = 0.5 * 20 = 10 m/s; Q = 1e-3 m^3/s.
    def sizing(self):
        return size_injector_orifice(mass_flow_kg_s=1.0, density_kg_m3=1000.0,
                                     pressure_drop_pa=2.0e5, discharge_coefficient=0.5)

    def test_area_velocity_and_flow_match_the_hand_calculation(self):
        sizing = self.sizing()
        self.assertAlmostEqual(sizing.flow_area_m2, 1.0e-4, delta=1e-18)
        self.assertAlmostEqual(sizing.effective_area_m2, 0.5e-4, delta=1e-18)
        self.assertAlmostEqual(sizing.injection_velocity_m_s, 10.0, places=12)
        self.assertAlmostEqual(sizing.volumetric_flow_m3_s, 1.0e-3, places=15)
        self.assertLess(abs(sizing.mass_flow_closure), 1e-15)
        self.assertLess(abs(sizing.velocity_closure), 1e-15)

    def test_stated_count_gives_the_equal_hole_diameter(self):
        holes = split_by_hole_count(self.sizing(), 4)
        # 4 holes of 2.5e-5 m^2: d = sqrt(4 * 2.5e-5 / pi).
        self.assertAlmostEqual(holes.hole_diameter_m, sqrt(1.0e-4 / pi), places=15)
        self.assertEqual(holes.whole_hole_count, 4)
        self.assertAlmostEqual(holes.whole_hole_pressure_drop_pa, 2.0e5, places=6)

    def test_whole_hole_rounding_lowers_drop_and_velocity(self):
        # a_hole = 3e-5 m^2: N = 1e-4 / 3e-5 = 3.333..., built with 4 holes,
        # A_whole = 1.2e-4, dp_whole = 2e5 / 1.2^2 = 138888.9 Pa, v = 10 / 1.2.
        diameter = sqrt(4.0 * 3.0e-5 / pi)
        holes = split_by_hole_diameter(self.sizing(), diameter)
        self.assertAlmostEqual(holes.hole_count, 10.0 / 3.0, places=10)
        self.assertEqual(holes.whole_hole_count, 4)
        self.assertAlmostEqual(holes.whole_hole_flow_area_m2, 1.2e-4, delta=1e-17)
        self.assertAlmostEqual(holes.whole_hole_pressure_drop_pa, 2.0e5 / 1.44, places=6)
        self.assertAlmostEqual(holes.whole_hole_injection_velocity_m_s, 10.0 / 1.2, places=10)
        self.assertEqual(holes.warnings, ())

    def test_count_within_rounding_of_a_whole_number_is_that_number(self):
        diameter = sqrt(4.0 * 2.5e-5 / pi)  # exactly four holes up to rounding
        holes = split_by_hole_diameter(self.sizing(), diameter)
        self.assertEqual(holes.whole_hole_count, 4)

    def test_hole_larger_than_the_area_is_one_hole_with_a_warning(self):
        holes = split_by_hole_diameter(self.sizing(), 0.02)
        self.assertEqual(holes.whole_hole_count, 1)
        self.assertEqual(holes.warnings[0].code, "hole_larger_than_required_area")
        self.assertLess(holes.whole_hole_pressure_drop_pa, 2.0e5)

    def test_refusals(self):
        good = {"mass_flow_kg_s": 1.0, "density_kg_m3": 1000.0, "pressure_drop_pa": 2e5,
                "discharge_coefficient": 0.5}
        for field, bad in (("mass_flow_kg_s", 0.0), ("mass_flow_kg_s", -1.0),
                           ("density_kg_m3", 0.0), ("pressure_drop_pa", -5.0),
                           ("discharge_coefficient", 0.0), ("discharge_coefficient", 1.01),
                           ("pressure_drop_pa", float("nan")), ("density_kg_m3", float("inf")),
                           ("mass_flow_kg_s", True), ("mass_flow_kg_s", "1")):
            with self.subTest(field=field, value=bad), self.assertRaises(DomainError) as raised:
                size_injector_orifice(**{**good, field: bad})
            self.assertEqual(raised.exception.field, field)
        sizing = self.sizing()
        for bad in (0, -3, 2.0, True):
            with self.subTest(hole_count=bad), self.assertRaises(DomainError):
                split_by_hole_count(sizing, bad)  # type: ignore[arg-type]
        for bad in (0.0, -1e-3, float("nan")):
            with self.subTest(hole_diameter=bad), self.assertRaises(DomainError):
                split_by_hole_diameter(sizing, bad)
        with self.assertRaises(DomainError):
            split_by_hole_count("not a sizing", 3)  # type: ignore[arg-type]


class ChamberGeometryTests(unittest.TestCase):
    # At = pi 0.02^2 (Rt = 0.02 m), eps_c = 4 (Rc = 0.04 m), theta = 45 deg:
    # L_conv = 0.02 m; V_conv = pi/3 * 0.02 * (0.0016 + 0.0008 + 0.0004)
    # = pi * 1.8667e-5 m^3. L* = 1 m: Vc = At = pi * 4e-4 m^3;
    # L_cyl = (4e-4 - 1.8667e-5) / 1.6e-3 = 0.238333 m.
    THROAT = pi * 0.02 ** 2

    def geometry(self, l_star: float = 1.0):
        return size_cylindrical_conical_chamber(
            throat_area_m2=self.THROAT, characteristic_length_m=l_star, contraction_ratio=4.0,
            convergent_half_angle_deg=45.0)

    def test_dimensions_match_the_hand_calculation(self):
        geometry = self.geometry()
        frustum = 0.02 * 0.0028 / 3.0
        self.assertAlmostEqual(geometry.throat_radius_m, 0.02, places=15)
        self.assertAlmostEqual(geometry.chamber_radius_m, 0.04, places=15)
        self.assertAlmostEqual(geometry.convergent_length_m, 0.02, places=15)
        self.assertAlmostEqual(geometry.convergent_volume_m3, pi * frustum, places=17)
        self.assertAlmostEqual(geometry.cylinder_length_m, (4e-4 - frustum) / 1.6e-3, places=13)
        self.assertAlmostEqual(geometry.injector_to_throat_length_m,
                               (4e-4 - frustum) / 1.6e-3 + 0.02, places=13)
        self.assertLess(abs(geometry.characteristic_length_closure), 1e-14)
        self.assertLess(abs(geometry.contraction_closure), 1e-14)

    def test_frustum_factor_one_third_matches_quadrature_and_the_cylinder_limit(self):
        length, big, small = 0.3, 0.12, 0.05
        quadrature = simpson(lambda z: pi * (small + (big - small) * z / length) ** 2, 0.0, length)
        self.assertAlmostEqual(conical_frustum_volume(length, big, small), quadrature, places=14)
        # Equal radii: a cylinder, pi R^2 L. The printed form without 1/3 would give three times it.
        self.assertAlmostEqual(conical_frustum_volume(length, big, big), pi * big ** 2 * length,
                               places=15)

    def test_too_small_l_star_is_refused_with_the_smallest_admissible_value(self):
        with self.assertRaises(DomainError) as raised:
            self.geometry(0.04)
        error = raised.exception
        self.assertEqual(error.code, "convergent_exceeds_chamber_volume")
        self.assertAlmostEqual(error.details["minimum_characteristic_length_m"],
                               0.02 * 0.0028 / 3.0 / 4e-4, places=12)

    def test_l_star_at_the_boundary_gives_a_zero_cylinder(self):
        minimum = (pi * 0.02 * 0.0028 / 3.0) / self.THROAT
        geometry = self.geometry(minimum)
        self.assertGreaterEqual(geometry.cylinder_length_m, 0.0)
        self.assertLess(geometry.cylinder_length_m, 1e-12)

    def test_refusals(self):
        good = {"throat_area_m2": self.THROAT, "characteristic_length_m": 1.0,
                "contraction_ratio": 4.0, "convergent_half_angle_deg": 45.0}
        for field, bad in (("throat_area_m2", 0.0), ("characteristic_length_m", -1.0),
                           ("contraction_ratio", 1.0), ("contraction_ratio", 0.5),
                           ("convergent_half_angle_deg", 0.0),
                           ("convergent_half_angle_deg", 90.0),
                           ("convergent_half_angle_deg", float("nan"))):
            with self.subTest(field=field, value=bad), self.assertRaises(DomainError) as raised:
                size_cylindrical_conical_chamber(**{**good, field: bad})
            self.assertEqual(raised.exception.field, field)


# c* = 1600 m/s and Isp = 300 s with efficiencies 0.95 and 0.98: c* delivered 1520 m/s,
# Isp delivered 279.3 s. F = 10 kN: mdot = 1e4 / (g0 279.3) = 3.6509 kg/s, at 5 MPa
# At = mdot 1520 / 5e6 = 1.1099e-3 m^2; O/F = 3 splits the flow 3:1.
THRUST_CHAMBER = {
    "chamber_pressure_pa": 5.0e6, "oxidizer_fuel_ratio": 3.0, "characteristic_velocity_m_s": 1600.0,
    "vacuum_specific_impulse_s": 300.0, "characteristic_velocity_efficiency": 0.95,
    "thrust_coefficient_efficiency": 0.98, "contraction_ratio": 4.0, "characteristic_length_m": 1.0,
    "convergent_half_angle_deg": 45.0}


class ThrustChamberTests(unittest.TestCase):
    def test_flows_and_throat_match_the_hand_calculation(self):
        chamber = size_thrust_chamber(**THRUST_CHAMBER, vacuum_thrust_n=1.0e4)
        flow = 1.0e4 / (G0 * 279.3)
        self.assertAlmostEqual(chamber.mass_flow_kg_s, flow, places=12)
        self.assertAlmostEqual(chamber.geometry.throat_area_m2, flow * 1520.0 / 5.0e6, places=15)
        self.assertAlmostEqual(chamber.oxidizer_flow_kg_s, 0.75 * flow, places=12)
        self.assertAlmostEqual(chamber.oxidizer_flow_kg_s + chamber.fuel_flow_kg_s, flow, places=12)
        self.assertAlmostEqual(chamber.vacuum_thrust_n, 1.0e4, places=8)

    def test_a_stated_mass_flow_gives_the_thrust(self):
        chamber = size_thrust_chamber(**THRUST_CHAMBER, mass_flow_kg_s=2.0)
        self.assertAlmostEqual(chamber.vacuum_thrust_n, 2.0 * G0 * 279.3, places=9)
        self.assertAlmostEqual(chamber.geometry.throat_area_m2, 2.0 * 1520.0 / 5.0e6, places=15)

    def test_refusals(self):
        for changes in ({}, {"vacuum_thrust_n": 1e4, "mass_flow_kg_s": 1.0}):
            with self.subTest(changes=changes), self.assertRaises(InputError) as raised:
                size_thrust_chamber(**THRUST_CHAMBER, **changes)
            self.assertEqual(raised.exception.code, "sizing_mode")
        for field, bad in (("chamber_pressure_pa", 0.0), ("oxidizer_fuel_ratio", -1.0),
                           ("characteristic_velocity_efficiency", 1.01), ("thrust_coefficient_efficiency", 0.0),
                           ("characteristic_velocity_m_s", float("nan")), ("contraction_ratio", 1.0),
                           ("characteristic_length_m", 1e-3)):
            with self.subTest(field=field, value=bad), self.assertRaises(DomainError) as raised:
                size_thrust_chamber(**{**THRUST_CHAMBER, field: bad}, vacuum_thrust_n=1e4)
            self.assertEqual(raised.exception.field, field)


class TankGeometryTests(unittest.TestCase):
    def test_ullage_as_fraction_and_as_volume(self):
        # m = 100 kg, rho = 1000: V_l = 0.1 m^3; u = 0.2 gives V_t = 0.125, V_u = 0.025.
        by_fraction = tank_volumes(liquid_mass_kg=100.0, density_kg_m3=1000.0, ullage_fraction=0.2)
        self.assertAlmostEqual(by_fraction.tank_volume_m3, 0.125, places=15)
        self.assertAlmostEqual(by_fraction.ullage_volume_m3, 0.025, places=15)
        self.assertAlmostEqual(by_fraction.fill_fraction, 0.8, places=15)
        by_volume = tank_volumes(liquid_mass_kg=100.0, density_kg_m3=1000.0, ullage_volume_m3=0.025)
        self.assertAlmostEqual(by_volume.ullage_fraction, 0.2, places=15)
        self.assertAlmostEqual(by_volume.tank_volume_m3, 0.125, places=15)
        zero = tank_volumes(liquid_mass_kg=100.0, density_kg_m3=1000.0, ullage_fraction=0.0)
        self.assertEqual(zero.ullage_volume_m3, 0.0)

    def test_sphere(self):
        geometry = size_spherical_tank(volume_m3=4.0 / 3.0 * pi)
        self.assertAlmostEqual(geometry.radius_m, 1.0, places=14)
        self.assertAlmostEqual(geometry.surface_area_m2, 4.0 * pi, places=13)

    def test_hemispherical_cylinder_with_the_diameter_fixed(self):
        # R = 1, k = 1, barrel 2: V = 2 pi + 4 pi / 3 = 10 pi / 3; A = 4 pi + 4 pi.
        geometry = size_cylindrical_tank(volume_m3=10.0 * pi / 3.0, dome_height_ratio=1.0,
                                         diameter_m=2.0)
        self.assertAlmostEqual(geometry.barrel_length_m, 2.0, places=13)
        self.assertAlmostEqual(geometry.total_length_m, 4.0, places=13)
        self.assertAlmostEqual(geometry.surface_area_m2, 8.0 * pi, places=12)

    def test_oblate_domes_with_the_length_fixed(self):
        # R = 1, k = 0.5, barrel 1: L_t = 2; V = pi + 2 * (2/3) pi * 0.5 = 5 pi / 3.
        geometry = size_cylindrical_tank(volume_m3=5.0 * pi / 3.0, dome_height_ratio=0.5,
                                         total_length_m=2.0)
        self.assertAlmostEqual(geometry.radius_m, 1.0, places=11)
        self.assertAlmostEqual(geometry.barrel_length_m, 1.0, places=10)
        self.assertLess(abs(geometry.volume_closure), 1e-11)
        self.assertIsNotNone(geometry.iterations)

    def test_largest_volume_for_a_length_is_two_domes(self):
        # L_t = 2, k = 0.5: V_max = pi 8 / (6 * 0.25) = 16 pi / 3 at R = 2, no barrel.
        geometry = size_cylindrical_tank(volume_m3=16.0 * pi / 3.0, dome_height_ratio=0.5,
                                         total_length_m=2.0)
        self.assertAlmostEqual(geometry.radius_m, 2.0, places=12)
        self.assertAlmostEqual(geometry.barrel_length_m, 0.0, places=12)

    def test_a_very_flat_dome_has_the_area_of_its_base(self):
        for ratio in (1e-300, 1e-12, 1e-8):
            self.assertAlmostEqual(dome_area(2.0, ratio) / (pi * 4.0), 1.0, delta=1e-14)

    def test_dome_area_matches_quadrature(self):
        for k in (1.0, 0.75, 0.5, 0.2, 1.0 - 1.0e-9):  # the last one takes the series branch
            radius, height = 1.3, 1.3 * k
            quadrature = simpson(
                lambda t, r=radius, h=height: 2.0 * pi * r * cos(t)
                * sqrt(r * r * sin(t) ** 2 + h * h * cos(t) ** 2), 0.0, pi / 2.0)
            with self.subTest(k=k):
                self.assertAlmostEqual(dome_area(radius, k), quadrature, places=9)
        e = sqrt(1.0 - 0.25)
        self.assertAlmostEqual(dome_area(1.0, 0.5), pi + pi * 0.25 * atanh(e) / e, places=14)
        self.assertAlmostEqual(dome_area(1.0, 1.0), 2.0 * pi, places=14)

    def test_refusals(self):
        with self.assertRaises(InputError) as raised:
            tank_volumes(liquid_mass_kg=1.0, density_kg_m3=1.0)
        self.assertEqual(raised.exception.code, "ullage_statement")
        with self.assertRaises(InputError):
            tank_volumes(liquid_mass_kg=1.0, density_kg_m3=1.0, ullage_fraction=0.1,
                         ullage_volume_m3=0.1)
        for kwargs in ({"ullage_fraction": 1.0}, {"ullage_fraction": -0.1},
                       {"ullage_volume_m3": -1.0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(DomainError):
                tank_volumes(liquid_mass_kg=1.0, density_kg_m3=1.0, **kwargs)
        for field in ("liquid_mass_kg", "density_kg_m3"):
            with self.subTest(field=field), self.assertRaises(DomainError):
                tank_volumes(**{"liquid_mass_kg": 1.0, "density_kg_m3": 1.0, field: 0.0},
                             ullage_fraction=0.1)
        with self.assertRaises(DomainError):
            size_spherical_tank(volume_m3=0.0)
        with self.assertRaises(DomainError) as raised:
            size_spherical_tank(volume_m3=4.0 / 3.0 * pi, envelope_diameter_m=1.5)
        self.assertEqual(raised.exception.code, "envelope_exceeded")
        with self.assertRaises(InputError) as raised:
            size_cylindrical_tank(volume_m3=1.0, dome_height_ratio=1.0)
        self.assertEqual(raised.exception.code, "sizing_mode")
        with self.assertRaises(InputError):
            size_cylindrical_tank(volume_m3=1.0, dome_height_ratio=1.0, diameter_m=1.0,
                                  total_length_m=1.0)
        for k in (0.0, 1.5, -0.2):
            with self.subTest(k=k), self.assertRaises(DomainError):
                size_cylindrical_tank(volume_m3=1.0, dome_height_ratio=k, diameter_m=1.0)
        with self.assertRaises(DomainError) as raised:  # domes of R = 1 hold 4 pi / 3 > 4
            size_cylindrical_tank(volume_m3=4.0, dome_height_ratio=1.0, diameter_m=2.0)
        self.assertEqual(raised.exception.code, "diameter_too_large")
        with self.assertRaises(DomainError) as raised:  # V_max = 16 pi / 3 < 17
            size_cylindrical_tank(volume_m3=17.0, dome_height_ratio=0.5, total_length_m=2.0)
        self.assertEqual(raised.exception.code, "length_too_short")
        with self.assertRaises(DomainError) as raised:
            size_cylindrical_tank(volume_m3=10.0 * pi / 3.0, dome_height_ratio=1.0, diameter_m=2.0,
                                  envelope_length_m=3.9)
        self.assertEqual(raised.exception.field, "envelope_length_m")
        with self.assertRaises(DomainError):
            size_cylindrical_tank(volume_m3=1.0, dome_height_ratio=1.0, diameter_m=0.5,
                                  envelope_diameter_m=0.0)


class PropellantBudgetTests(unittest.TestCase):
    def budget(self, **changes):
        inputs = {
            "mass_flow_kg_s": 2.0, "burn_time_s": 10.0,
            "reserve": term("reserve", "resolved", 1.0),
            "allowances": [term("start_transient", "resolved", 0.5)],
            "residual": ResidualStatement("expulsion_efficiency", 0.8),
            "boiloff": term("boiloff", "resolved", 2.0),
        }
        return propellant_budget(**{**inputs, **changes})

    def test_expulsion_efficiency_mode(self):
        # usable 20; available 20 + 0.5 + 1 = 21.5; present 21.5 / 0.8 = 26.875;
        # residual 5.375; loaded 26.875 + 2 = 28.875.
        budget = self.budget()
        self.assertEqual(budget.usable_kg, 20.0)
        self.assertEqual(budget.available_kg, 21.5)
        self.assertAlmostEqual(budget.present_kg, 26.875, places=13)
        self.assertAlmostEqual(budget.residual_kg, 5.375, places=13)
        self.assertAlmostEqual(budget.loaded_kg, 28.875, places=13)
        self.assertAlmostEqual(budget.minimum_known_loaded_kg, 28.875, places=13)
        self.assertEqual(budget.unresolved, ())
        self.assertLess(abs(budget.balance_closure), 1e-15)
        self.assertLess(abs(budget.efficiency_closure), 1e-15)

    def test_residual_mass_mode(self):
        # Residual parts 1.0 + 0.5: present 23, eta = 21.5 / 23, loaded 25.
        residual = ResidualStatement("residual_mass", terms=(term("tank", "resolved", 1.0),
                                                             term("trapped_line", "resolved", 0.5)))
        budget = self.budget(residual=residual)
        self.assertEqual(budget.residual_kg, 1.5)
        self.assertEqual(budget.present_kg, 23.0)
        self.assertAlmostEqual(budget.expulsion_efficiency, 21.5 / 23.0, places=15)
        self.assertEqual(budget.loaded_kg, 25.0)

    def test_not_applicable_terms_add_zero(self):
        budget = self.budget(reserve=term("reserve", "not_applicable", reason="test article"),
                             allowances=[],
                             boiloff=term("boiloff", "not_applicable", reason="storable"))
        self.assertEqual(budget.reserve_kg, 0.0)
        self.assertEqual(budget.allowances_kg, 0.0)
        self.assertEqual(budget.loaded_kg, 25.0)

    def test_unresolved_terms_stay_unresolved_never_zero(self):
        budget = self.budget(allowances=[term("chill_down", "unresolved", reason="not measured")])
        self.assertIsNone(budget.available_kg)
        self.assertIsNone(budget.allowances_kg)
        self.assertIsNone(budget.present_kg)
        self.assertIsNone(budget.loaded_kg)
        self.assertEqual(budget.unresolved, ("chill_down",))
        # Known: available 21; residual at eta 0.8 is 21 / 0.8 - 21 = 5.25; boil-off 2.
        self.assertAlmostEqual(budget.minimum_known_loaded_kg, 21.0 + 5.25 + 2.0, places=13)
        unresolved_residual = self.budget(residual=ResidualStatement("unresolved", reason="no data"))
        self.assertIsNone(unresolved_residual.residual_kg)
        self.assertIsNone(unresolved_residual.loaded_kg)
        self.assertIn("residual", unresolved_residual.unresolved)
        self.assertAlmostEqual(unresolved_residual.minimum_known_loaded_kg, 23.5, places=13)
        part = ResidualStatement("residual_mass", terms=(term("tank", "resolved", 1.0),
                                                         term("line", "unresolved", reason="?")))
        self.assertIsNone(self.budget(residual=part).residual_kg)
        boiloff = self.budget(boiloff=term("boiloff", "unresolved", reason="hold time unknown"))
        self.assertIsNone(boiloff.boiloff_kg)
        self.assertIsNone(boiloff.loaded_kg)
        self.assertEqual(boiloff.unresolved, ("boiloff",))
        self.assertIsNotNone(boiloff.present_kg)

    def test_term_refusals(self):
        for args in (("k", "maybe", None, "x"), ("k", "resolved", None, ""),
                     ("k", "unresolved", 1.0, "x"), ("k", "not_applicable", None, " ")):
            with self.subTest(args=args), self.assertRaises(InputError):
                term(*args)
        for value in (-1.0, float("nan"), float("inf")):
            with self.subTest(value=value), self.assertRaises(DomainError):
                term("k", "resolved", value)
        with self.assertRaises(DomainError):
            term("", "resolved", 1.0)

    def test_residual_statement_refusals(self):
        bad = (lambda: ResidualStatement("guess"),  # type: ignore[arg-type]
               lambda: ResidualStatement("expulsion_efficiency"),
               lambda: ResidualStatement("residual_mass", 0.9),
               lambda: ResidualStatement("residual_mass"),
               lambda: ResidualStatement("expulsion_efficiency", 0.9,
                                         terms=(term("t", "resolved", 1.0),)),
               lambda: ResidualStatement("unresolved"),
               lambda: ResidualStatement("residual_mass", terms=(term("t", "resolved", 1.0),
                                                                 term("t", "resolved", 2.0))))
        for index, build in enumerate(bad):
            with self.subTest(case=index), self.assertRaises(InputError):
                build()
        for eta in (0.0, 1.01, -0.5):
            with self.subTest(eta=eta), self.assertRaises(DomainError):
                ResidualStatement("expulsion_efficiency", eta)

    def test_budget_refusals(self):
        for field, value in (("mass_flow_kg_s", 0.0), ("burn_time_s", -1.0)):
            with self.subTest(field=field), self.assertRaises(DomainError):
                self.budget(**{field: value})
        with self.assertRaises(InputError):
            self.budget(allowances=[term("reserve", "resolved", 1.0)])  # duplicate key
        with self.assertRaises(InputError):
            self.budget(reserve=1.0)
        with self.assertRaises(InputError):
            self.budget(residual=0.8)
        with self.assertRaises(InputError):
            self.budget(allowances=[1.0])


class FeedNetworkTests(unittest.TestCase):
    # mdot = 1 kg/s, rho = 1000, D = 0.02 m: rho v^2 / 2 = 8 mdot^2 / (rho pi^2 D^4).
    DYNAMIC = 8.0 / (1000.0 * pi ** 2 * 0.02 ** 4)

    def line(self, components, viscosity=None):
        return solve_feed_line(mass_flow_kg_s=1.0, density_kg_m3=1000.0,
                               viscosity_pa_s=viscosity, components=components)

    def test_local_loss_valve_filter_and_velocity_head(self):
        line = self.line([FeedComponent("local_loss", loss_coefficient=0.5, diameter_m=0.02),
                          FeedComponent("valve", loss_coefficient=2.0, diameter_m=0.02),
                          FeedComponent("filter", pressure_drop_pa=1.0e4),
                          FeedComponent("velocity_head", diameter_m=0.02)])
        drops = [c.pressure_drop_pa for c in line.components]
        self.assertAlmostEqual(drops[0], 0.5 * self.DYNAMIC, places=8)
        self.assertAlmostEqual(drops[1], 2.0 * self.DYNAMIC, places=8)
        self.assertEqual(drops[2], 1.0e4)
        self.assertAlmostEqual(drops[3], self.DYNAMIC, places=8)
        self.assertAlmostEqual(line.total_drop_pa, 3.5 * self.DYNAMIC + 1.0e4, places=7)
        self.assertTrue(line.ends_with_velocity_head)
        self.assertLess(line.max_continuity_closure, 1e-14)

    def test_laminar_pipe(self):
        # v = 4 / (1000 pi 4e-4) = 3.18310 m/s; mu chosen for Re = 1000, f = 64 / 1000.
        velocity = 4.0 / (1000.0 * pi * 0.02 ** 2)
        mu = 1000.0 * velocity * 0.02 / 1000.0
        line = self.line([FeedComponent("pipe", length_m=1.0, diameter_m=0.02, roughness_m=0.0)],
                         viscosity=mu)
        pipe = line.components[0]
        self.assertAlmostEqual(pipe.reynolds, 1000.0, places=9)
        self.assertAlmostEqual(pipe.friction_factor, 0.064, places=14)
        self.assertEqual(pipe.regime, "laminar")
        self.assertAlmostEqual(pipe.pressure_drop_pa, 0.064 * 50.0 * self.DYNAMIC, places=7)

    def test_turbulent_pipe_satisfies_colebrook(self):
        line = self.line([FeedComponent("pipe", length_m=3.0, diameter_m=0.02,
                                        roughness_m=1.0e-5)], viscosity=1.0e-3)
        pipe = line.components[0]
        reynolds = 1000.0 * (4.0 / (1000.0 * pi * 0.02 ** 2)) * 0.02 / 1.0e-3
        self.assertAlmostEqual(pipe.reynolds, reynolds, places=6)
        self.assertEqual(pipe.regime, "turbulent")
        f = pipe.friction_factor
        residual = 1.0 / sqrt(f) + 2.0 * log10(5.0e-4 / 3.71 + 2.51 / (reynolds * sqrt(f)))
        self.assertLess(abs(residual), 1e-9)
        self.assertAlmostEqual(pipe.pressure_drop_pa, f * 150.0 * self.DYNAMIC, places=6)

    def test_static_head_climb_and_descent(self):
        line = self.line([FeedComponent("static_head", rise_m=2.0, acceleration_m_s2=G0),
                          FeedComponent("static_head", rise_m=-0.5, acceleration_m_s2=G0)])
        self.assertAlmostEqual(line.components[0].pressure_drop_pa, 1000.0 * G0 * 2.0, places=9)
        self.assertAlmostEqual(line.components[1].pressure_drop_pa, -1000.0 * G0 * 0.5, places=9)

    def test_unresolved_pipes_and_components_are_never_zero(self):
        transitional_mu = 1000.0 * (4.0 / (1000.0 * pi * 0.02 ** 2)) * 0.02 / 2500.0
        cases = {
            "transitional": (transitional_mu, "transitional"),
            "above_range": (1.0e-9, "above_range"),
            "no_viscosity": (None, ""),
        }
        pipe = FeedComponent("pipe", length_m=1.0, diameter_m=0.02, roughness_m=0.0)
        for name, (mu, regime) in cases.items():
            line = self.line([pipe, FeedComponent("filter", pressure_drop_pa=10.0)], viscosity=mu)
            with self.subTest(case=name):
                self.assertIsNone(line.components[0].pressure_drop_pa)
                self.assertEqual(line.components[0].regime, regime)
                self.assertTrue(line.components[0].reason)
                self.assertIsNone(line.total_drop_pa)
                self.assertEqual(line.resolved_sum_pa, 10.0)
                self.assertEqual(line.unresolved, (0,))
        line = self.line([FeedComponent("unresolved", reason="regulator not chosen")])
        self.assertIsNone(line.total_drop_pa)
        self.assertEqual(line.components[0].reason, "regulator not chosen")

    def test_closure_counts_each_drop_once(self):
        line = self.line([FeedComponent("valve", loss_coefficient=2.0, diameter_m=0.02)])
        closure = close_feed_pressure(
            feed=line, chamber_pressure_pa=2.0e6, injector_pressure_drop_pa=5.0e5,
            ledger=[term("cooling_jacket", "resolved", 3.0e5), term("margin", "resolved", 1.0e5),
                    term("dynamic_head", "resolved", 5.0e3)],
            tank_pressure_pa=3.0e6)
        self.assertEqual(closure.injector_inlet_required_pa, 2.905e6)
        self.assertAlmostEqual(closure.tank_outlet_required_pa, 2.905e6 + 2.0 * self.DYNAMIC,
                               places=6)
        self.assertAlmostEqual(closure.tank_margin_pa, 3.0e6 - 2.905e6 - 2.0 * self.DYNAMIC,
                               places=6)
        self.assertEqual(closure.unresolved, ())

    def test_unresolved_ledger_or_line_leaves_the_requirement_unresolved(self):
        line = self.line([FeedComponent("filter", pressure_drop_pa=1.0e4),
                          FeedComponent("unresolved", reason="valve not chosen")])
        closure = close_feed_pressure(
            feed=line, chamber_pressure_pa=2.0e6, injector_pressure_drop_pa=5.0e5,
            ledger=[term("cooling_jacket", "unresolved", reason="channels not sized")],
            tank_pressure_pa=3.0e6)
        self.assertIsNone(closure.injector_inlet_required_pa)
        self.assertIsNone(closure.tank_outlet_required_pa)
        self.assertIsNone(closure.tank_margin_pa)
        self.assertEqual(closure.injector_inlet_known_pa, 2.5e6)
        self.assertEqual(closure.tank_outlet_resolved_sum_pa, 2.51e6)
        self.assertEqual(closure.unresolved, ("cooling_jacket", "feed[1]"))

    def test_closure_refusals(self):
        with_head = self.line([FeedComponent("velocity_head", diameter_m=0.02)])
        with self.assertRaises(InputError) as raised:
            close_feed_pressure(feed=with_head, chamber_pressure_pa=2e6,
                                injector_pressure_drop_pa=5e5,
                                ledger=[term("dynamic_head", "resolved", 5e3)])
        self.assertEqual(raised.exception.code, "double_counted")
        with self.assertRaises(InputError):  # unresolved still counts as present
            close_feed_pressure(feed=with_head, chamber_pressure_pa=2e6,
                                injector_pressure_drop_pa=5e5,
                                ledger=[term("dynamic_head", "unresolved", reason="?")])
        ok = close_feed_pressure(feed=with_head, chamber_pressure_pa=2e6,
                                 injector_pressure_drop_pa=5e5,
                                 ledger=[term("dynamic_head", "not_applicable", reason="in line")])
        self.assertAlmostEqual(ok.tank_outlet_required_pa, 2.5e6 + self.DYNAMIC, places=6)
        for key in ("feed_line", "valves", "injector"):
            with self.subTest(key=key), self.assertRaises(InputError) as raised:
                close_feed_pressure(feed=with_head, chamber_pressure_pa=2e6,
                                    injector_pressure_drop_pa=5e5,
                                    ledger=[term(key, "resolved", 1.0)])
            self.assertEqual(raised.exception.code, "ledger_key")
        with self.assertRaises(InputError):
            close_feed_pressure(feed=with_head, chamber_pressure_pa=2e6,
                                injector_pressure_drop_pa=5e5,
                                ledger=[term("margin", "resolved", 1.0),
                                        term("margin", "resolved", 2.0)])
        for field in ("chamber_pressure_pa", "injector_pressure_drop_pa", "tank_pressure_pa"):
            kwargs = {"chamber_pressure_pa": 2e6, "injector_pressure_drop_pa": 5e5,
                      "tank_pressure_pa": 3e6, field: 0.0}
            with self.subTest(field=field), self.assertRaises(DomainError):
                close_feed_pressure(feed=with_head, ledger=[], **kwargs)
        with self.assertRaises(InputError):
            close_feed_pressure(feed="line", chamber_pressure_pa=2e6,  # type: ignore[arg-type]
                                injector_pressure_drop_pa=5e5, ledger=[])

    def test_component_and_line_refusals(self):
        bad_components = (
            lambda: FeedComponent("pump"),
            lambda: FeedComponent("pipe", length_m=1.0, diameter_m=0.02),
            lambda: FeedComponent("valve", loss_coefficient=1.0, diameter_m=0.02, length_m=1.0),
            lambda: FeedComponent("unresolved"),
        )
        for index, build in enumerate(bad_components):
            with self.subTest(case=index), self.assertRaises(InputError):
                build()
        for kwargs in ({"kind": "pipe", "length_m": 0.0, "diameter_m": 0.02, "roughness_m": 0.0},
                       {"kind": "pipe", "length_m": 1.0, "diameter_m": 0.02, "roughness_m": 0.002},
                       {"kind": "valve", "loss_coefficient": -1.0, "diameter_m": 0.02},
                       {"kind": "filter", "pressure_drop_pa": -1.0},
                       {"kind": "static_head", "rise_m": 1.0, "acceleration_m_s2": 0.0},
                       {"kind": "velocity_head", "diameter_m": float("nan")}):
            with self.subTest(kwargs=kwargs), self.assertRaises(DomainError):
                FeedComponent(**kwargs)
        with self.assertRaises(InputError) as raised:
            self.line([FeedComponent("velocity_head", diameter_m=0.02),
                       FeedComponent("filter", pressure_drop_pa=1.0)])
        self.assertEqual(raised.exception.code, "topology_invalid")
        with self.assertRaises(InputError) as raised:
            self.line([])
        self.assertEqual(raised.exception.code, "network_empty")
        with self.assertRaises(InputError):
            self.line(["pipe"])
        for field, value in (("mass_flow_kg_s", 0.0), ("density_kg_m3", -1.0),
                             ("viscosity_pa_s", 0.0)):
            kwargs = {"mass_flow_kg_s": 1.0, "density_kg_m3": 1000.0, "viscosity_pa_s": 1e-3,
                      field: value}
            with self.subTest(field=field), self.assertRaises(DomainError):
                solve_feed_line(components=[FeedComponent("filter", pressure_drop_pa=1.0)],
                                **kwargs)


THRUST_REQUEST = {
    "propellant_pair": "LOX_CH4", "chamber_pressure_pa": 7.0e6, "oxidizer_fuel_ratio": 3.4, "area_ratio": 25.0,
    "vacuum_thrust_n": 1.0e5, "characteristic_velocity_efficiency": 0.97, "thrust_coefficient_efficiency": 0.98,
    "contraction_ratio": 3.0, "characteristic_length_m": 1.0, "convergent_half_angle_deg": 30.0,
    "element_count": 90, "oxidizer_temperature_k": 95.0, "fuel_temperature_k": 250.0}


class DesignRouteTests(unittest.TestCase):
    def test_every_design_route_is_registered_with_metadata(self):
        for name in ("thrust-chamber", "injector-orifice", "chamber-geometry", "tank-geometry",
                     "propellant-budget", "feed-network"):
            with self.subTest(route=name):
                metadata = ROUTE_METADATA[f"/api/v1/design/{name}"]
                self.assertIn("ROCKETFORGE-2026", metadata.references)

    def test_injector_route(self):
        body = dispatch_calculation("/api/v1/design/injector-orifice", {
            "mass_flow_kg_s": 1.0, "density_kg_m3": 1000.0, "pressure_drop_pa": 2e5,
            "discharge_coefficient": 0.5, "hole_diameter_m": sqrt(4.0 * 3.0e-5 / pi)})
        self.assertAlmostEqual(body["sizing"]["flow_area_m2"], 1e-4, delta=1e-18)
        self.assertEqual(body["holes"]["whole_hole_count"], 4)
        with self.assertRaises(InputError) as raised:
            dispatch_calculation("/api/v1/design/injector-orifice", {
                "mass_flow_kg_s": 1.0, "density_kg_m3": 1000.0, "pressure_drop_pa": 2e5})
        self.assertEqual(raised.exception.field, "discharge_coefficient")
        with self.assertRaises(InputError):
            dispatch_calculation("/api/v1/design/injector-orifice", {
                "mass_flow_kg_s": 1.0, "density_kg_m3": 1000.0, "pressure_drop_pa": 2e5,
                "discharge_coefficient": 0.5, "hole_count": 2.5})

    def test_thrust_chamber_route(self):
        body = dispatch_calculation("/api/v1/design/thrust-chamber", THRUST_REQUEST)
        ideal = dispatch_calculation("/api/v1/rocket-performance", {
            "propellant_pair": "LOX_CH4", "chamber_pressure_pa": 7.0e6, "oxidizer_fuel_ratio": 3.4,
            "area_ratios": [25.0]})["result"]
        chamber = body["chamber"]
        self.assertAlmostEqual(chamber["characteristic_velocity_m_s"],
                               0.97 * ideal["characteristic_velocity_m_s"], places=9)
        self.assertAlmostEqual(chamber["vacuum_thrust_n"], 1.0e5, places=6)
        oxidizer, fuel = body["propellants"]["oxidizer"], body["propellants"]["fuel"]
        self.assertEqual((oxidizer["state"]["phase"], fuel["state"]["phase"]), ("liquid", "gas"))
        self.assertAlmostEqual(90 * (oxidizer["element_mass_flow_kg_s"] + fuel["element_mass_flow_kg_s"]),
                               chamber["mass_flow_kg_s"], places=9)
        kerosene = dispatch_calculation("/api/v1/design/thrust-chamber", {
            **THRUST_REQUEST, "propellant_pair": "LOX_RP1", "oxidizer_fuel_ratio": 2.7, "oxidizer_temperature_k": None})
        self.assertIsNone(kerosene["propellants"]["fuel"]["fluid"])
        self.assertIsNone(kerosene["propellants"]["oxidizer"]["state"])

    def test_the_acoustic_chamber_has_the_same_gas_and_flow(self):
        """The efficiency goes over as a factor on the sound speed.

        The flows differ by 4 %: the acoustic chamber expands with a frozen exponent (2 %) and
        neglects the square of the Mach number in the density (2 %). A stated flow closes the gap.
        """
        body = dispatch_calculation("/api/v1/design/thrust-chamber", THRUST_REQUEST)
        geometry = body["chamber"]["geometry"]
        fields = {
            "propellant_pair": "LOX_CH4", "chamber_pressure_pa": 7.0e6, "oxidizer_fuel_ratio": 3.4,
            "sound_speed_factor": 0.97, "contraction_ratio": 3.0, "convergent_half_angle_deg": 30.0,
            "chamber_radius_m": geometry["chamber_radius_m"], "chamber_length_m": geometry["cylinder_length_m"]}
        chamber = dispatch_calculation("/api/v1/acoustics/chamber-modes", fields)["chamber"]
        self.assertAlmostEqual(chamber["sound_speed_m_s"] / body["gas"]["sound_speed_m_s"], 1.0, places=12)
        self.assertAlmostEqual(chamber["density_kg_m3"] / body["gas"]["density_kg_m3"], 1.0, places=12)
        flow = body["chamber"]["mass_flow_kg_s"]
        self.assertAlmostEqual(chamber["mass_flow_kg_s"] / flow, 1.0, delta=0.05)
        for stated, mismatch in ((flow, False), (1.5 * flow, True)):
            result = dispatch_calculation("/api/v1/acoustics/chamber-modes", {**fields, "mass_flow_kg_s": stated})
            self.assertEqual(result["chamber"]["mass_flow_kg_s"], stated)
            self.assertEqual("flow_mismatch" in [warning["code"] for warning in result["warnings"]], mismatch)

    def test_thrust_chamber_refusals(self):
        for changes, field in (({"element_count": 2.5}, "element_count"), ({"element_count": 0}, "element_count"),
                               ({"vacuum_thrust_n": None}, "vacuum_thrust_n"), ({"mass_flow_kg_s": 3.0}, "vacuum_thrust_n"),
                               ({"propellant_pair": None}, "propellant_pair"), ({"area_ratio": 1.0}, "area_ratios"),
                               ({"contraction_ratio": None}, "contraction_ratio")):
            with self.subTest(changes=changes), self.assertRaises((InputError, DomainError)) as raised:
                dispatch_calculation("/api/v1/design/thrust-chamber", {**THRUST_REQUEST, **changes})
            self.assertEqual(raised.exception.field, field)

    def test_chamber_and_tank_routes(self):
        body = dispatch_calculation("/api/v1/design/chamber-geometry", {
            "throat_area_m2": pi * 0.02 ** 2, "characteristic_length_m": 1.0,
            "contraction_ratio": 4.0, "convergent_half_angle_deg": 45.0})
        self.assertAlmostEqual(body["geometry"]["convergent_length_m"], 0.02, places=14)
        body = dispatch_calculation("/api/v1/design/tank-geometry", {
            "shape": "cylinder", "liquid_mass_kg": 1000.0 * 10.0 * pi / 3.0,
            "density_kg_m3": 1000.0, "ullage_fraction": 0.0, "dome_height_ratio": 1.0,
            "diameter_m": 2.0})
        self.assertAlmostEqual(body["geometry"]["barrel_length_m"], 2.0, places=12)
        with self.assertRaises(InputError):
            dispatch_calculation("/api/v1/design/tank-geometry", {
                "shape": "sphere", "liquid_mass_kg": 1.0, "density_kg_m3": 1.0,
                "ullage_fraction": 0.1, "diameter_m": 1.0})
        with self.assertRaises(InputError) as raised:
            dispatch_calculation("/api/v1/design/tank-geometry", {
                "shape": "cylinder", "liquid_mass_kg": 1.0, "density_kg_m3": 1.0,
                "ullage_fraction": 0.1, "diameter_m": 1.0})
        self.assertEqual(raised.exception.field, "dome_height_ratio")

    def test_budget_and_feed_routes(self):
        body = dispatch_calculation("/api/v1/design/propellant-budget", {
            "mass_flow_kg_s": 2.0, "burn_time_s": 10.0,
            "reserve": {"key": "reserve", "status": "resolved", "value": 1.0},
            "allowances": [{"key": "start", "status": "unresolved", "reason": "not measured"}],
            "residual": {"mode": "expulsion_efficiency", "expulsion_efficiency": 0.8},
            "boiloff": {"key": "boiloff", "status": "resolved", "value": 2.0}})
        self.assertIsNone(body["budget"]["loaded_kg"])
        self.assertEqual(body["budget"]["unresolved"], ["start"])
        body = dispatch_calculation("/api/v1/design/feed-network", {
            "mass_flow_kg_s": 1.0, "density_kg_m3": 1000.0,
            "components": [{"kind": "valve", "loss_coefficient": 2.0, "diameter_m": 0.02}],
            "chamber_pressure_pa": 2e6, "injector_pressure_drop_pa": 5e5,
            "ledger": [{"key": "margin", "status": "resolved", "value": 1e5}]})
        self.assertAlmostEqual(body["closure"]["tank_outlet_required_pa"],
                               2.6e6 + 2.0 * FeedNetworkTests.DYNAMIC, places=6)
        with self.assertRaises(InputError):
            dispatch_calculation("/api/v1/design/feed-network", {
                "mass_flow_kg_s": 1.0, "density_kg_m3": 1000.0,
                "components": [{"kind": "valve", "loss_coefficient": 2.0, "diameter_m": 0.02,
                                "length_m": 3.0}],
                "chamber_pressure_pa": 2e6, "injector_pressure_drop_pa": 5e5, "ledger": []})


if __name__ == "__main__":
    unittest.main()
