"""Reference and conservation checks for the perfect-gas compressible solvers."""

import unittest
from decimal import Decimal, localcontext
from math import atan2, cos, degrees, isclose, nextafter, radians, sin, sqrt

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.compressible import (
    calculate_fanno,
    calculate_isentropic,
    calculate_normal_shock,
    calculate_oblique_shock,
    calculate_rayleigh,
    mach_from_fanno_friction,
    mach_from_isentropic,
    mach_from_rayleigh_deficit,
)
from rocket_propulsion.core.errors import DomainError


class CompressibleVerificationTests(unittest.TestCase):
    def assert_relative(self, actual: float, reference: float, tolerance: float = 2e-13) -> None:
        self.assertTrue(
            isclose(actual, reference, rel_tol=tolerance),
            f"actual={actual:.17g}, reference={reference:.17g}, tolerance={tolerance:.3g}",
        )

    def test_isentropic_ratio_inverse_across_mach_and_gamma(self) -> None:
        ratios = (
            "pressure_total_ratio",
            "density_total_ratio",
            "temperature_total_ratio",
            "pressure_critical_ratio",
            "density_critical_ratio",
            "temperature_critical_ratio",
        )
        for gamma in (1.0000000001, 1.15, 1.4, 5 / 3):
            for mach in (0.03, 0.4, 0.99, 1.0, 1.01, 2.0, 5.0, 20.0):
                state = calculate_isentropic(mach, gamma)
                for ratio in ratios:
                    with self.subTest(mach=mach, gamma=gamma, ratio=ratio):
                        tolerance = (
                            5e-3 if gamma < 1.0001 and ratio.startswith("temperature") else 2e-12
                        )
                        self.assert_relative(
                            mach_from_isentropic(ratio, getattr(state, ratio), gamma),
                            mach,
                            tolerance,
                        )

    def test_isentropic_total_ratio_analytic_inverse_outside_old_bounds(self) -> None:
        for value in (1e-30, 1e-100, 1e-320):
            with self.subTest(value=value), localcontext() as context:
                context.prec = 80
                energy_weight = (Decimal.from_float(1.4) - 1) / 2
                expected = ((1 / Decimal(value) - 1) / energy_weight).sqrt()
                self.assert_relative(
                    mach_from_isentropic("temperature_total_ratio", value), float(expected)
                )
        with self.assertRaises(DomainError):
            mach_from_isentropic("pressure_total_ratio", 1.0)

    def test_sonic_area_branches_match_high_precision_reference_for_one_ulp(self) -> None:
        target = nextafter(1.0, 2.0)
        for gamma in (1.15, 1.4, 5 / 3):
            for branch in ("subsonic", "supersonic"):
                with self.subTest(gamma=gamma, branch=branch), localcontext() as context:
                    context.prec = 80
                    weight = (Decimal(gamma) - 1) / (Decimal(gamma) + 1)
                    lower, upper = map(
                        Decimal, (0.99, 1.0) if branch == "subsonic" else (1.0, 1.01)
                    )
                    for _ in range(100):
                        point = (lower + upper) / 2
                        area = ((1 + weight * (point**2 - 1)).ln() / (2 * weight)).exp() / point
                        if (area > Decimal(target)) == (branch == "subsonic"):
                            lower = point
                        else:
                            upper = point
                    expected = float((lower + upper) / 2)
                    result = mach_from_isentropic(f"area_ratio_{branch}", target, gamma)
                    self.assertLessEqual(abs(result - expected), 5e-16)

    def test_area_and_expansion_inverse_beyond_previous_mach_limits(self) -> None:
        for mach in (1e-12, 2e3, 2e5):
            state = calculate_isentropic(mach)
            branch = "subsonic" if mach < 1.0 else "supersonic"
            with self.subTest(mach=mach):
                self.assert_relative(
                    mach_from_isentropic(f"area_ratio_{branch}", state.area_critical_ratio), mach
                )
                if state.prandtl_meyer_deg is not None:
                    self.assert_relative(
                        mach_from_isentropic("prandtl_meyer_deg", state.prandtl_meyer_deg),
                        mach,
                        4e-11,
                    )

    def test_prandtl_meyer_weak_expansion_matches_decimal_arctangents(self) -> None:
        def arctan(x: Decimal) -> Decimal:
            return sum((-1) ** term * x ** (2 * term + 1) / (2 * term + 1) for term in range(24))

        for mach in (nextafter(1.0, 2.0), 1.0 + 1e-10, 1.0 + 1e-6, 1.0049):
            for gamma in (1.15, 1.4, 5 / 3):
                with self.subTest(mach=mach, gamma=gamma), localcontext() as context:
                    context.prec = 80
                    root = (Decimal(mach) ** 2 - 1).sqrt()
                    weight = ((Decimal(gamma) - 1) / (Decimal(gamma) + 1)).sqrt()
                    expected = degrees(float(arctan(weight * root) / weight - arctan(root)))
                    angle = calculate_isentropic(mach, gamma).prandtl_meyer_deg
                    self.assert_relative(angle, expected)
                    self.assertLessEqual(
                        abs(mach_from_isentropic("prandtl_meyer_deg", angle, gamma) - mach), 5e-16
                    )

    def test_normal_shock_cubic_loss_has_positive_high_precision_value(self) -> None:
        for mach in (nextafter(1.0, 2.0), 1.0 + 1e-7, 1.01, 1.039, 1.04, 1.4, 3.0, 20.0):
            for gamma in (1.0000000001, 1.15, 1.4, 5 / 3):
                with self.subTest(mach=mach, gamma=gamma), localcontext() as context:
                    context.prec = 110
                    g, m2 = Decimal(gamma), Decimal(mach) ** 2
                    pressure = (2 * g * m2 - (g - 1)) / (g + 1)
                    density = (g + 1) * m2 / ((g - 1) * m2 + 2)
                    total_pressure = ((g * density.ln() - pressure.ln()) / (g - 1)).exp()
                    result = calculate_normal_shock(mach, gamma)
                    self.assert_relative(result.stagnation_pressure_ratio, float(total_pressure))
                    self.assert_relative(
                        result.stagnation_pressure_loss_fraction, float(1 - total_pressure), 5e-12
                    )
                    self.assertGreater(result.stagnation_pressure_loss_fraction, 0.0)
                    self.assertLessEqual(result.stagnation_pressure_ratio, 1.0)

    def test_normal_shock_conserves_mass_momentum_and_energy(self) -> None:
        for mach in (1.0 + 1e-8, 1.03, 1.2, 2.0, 5.0, 40.0):
            for gamma in (1.05, 1.27, 1.4, 5 / 3):
                with self.subTest(mach=mach, gamma=gamma):
                    state = calculate_normal_shock(mach, gamma)
                    velocity_ratio = state.downstream_mach * sqrt(state.temperature_ratio) / mach
                    self.assert_relative(state.density_ratio * velocity_ratio, 1.0)
                    self.assert_relative(
                        state.pressure_ratio + gamma * mach**2 * velocity_ratio,
                        1.0 + gamma * mach**2,
                    )
                    kinetic = 0.5 * (gamma - 1.0) * mach**2
                    self.assert_relative(
                        state.temperature_ratio + kinetic * velocity_ratio**2, 1.0 + kinetic
                    )

    def test_oblique_shock_recovers_prescribed_geometry_and_tangential_velocity(self) -> None:
        for mach, gamma, weak, strong in (
            (2.0, 1.4, 40, 80),
            (3.0, 1.3, 35, 83),
            (8.0, 5 / 3, 32, 82),
        ):
            for branch, wave_angle in (("weak", weak), ("strong", strong)):
                with self.subTest(mach=mach, gamma=gamma, branch=branch):
                    beta = radians(wave_angle)
                    normal, tangent = mach * sin(beta), mach * cos(beta)
                    density = (gamma + 1.0) * normal**2 / (2.0 + (gamma - 1.0) * normal**2)
                    down_normal = normal / density
                    theta = degrees(
                        atan2(tangent * (normal - down_normal), tangent**2 + normal * down_normal)
                    )
                    result = calculate_oblique_shock(
                        upstream_mach=mach, turning_angle_deg=theta, gamma=gamma, branch=branch
                    )
                    self.assert_relative(result.wave_angle_deg, wave_angle)
                    self.assert_relative(
                        result.downstream_mach
                        * sqrt(result.temperature_ratio)
                        * cos(radians(result.wave_angle_deg - theta)),
                        tangent,
                    )

    def test_oblique_shock_branches_join_at_detachment(self) -> None:
        peak = calculate_oblique_shock(
            upstream_mach=2.0, turning_angle_deg=5
        ).maximum_turning_angle_deg
        self.assert_relative(peak, 22.97353176093794)
        weak, strong = (
            calculate_oblique_shock(upstream_mach=2.0, turning_angle_deg=peak, branch=branch)
            for branch in ("weak", "strong")
        )
        self.assertEqual(weak.wave_angle_deg, strong.wave_angle_deg)
        self.assert_relative(weak.wave_angle_deg, 64.6689798305795)
        with self.assertRaisesRegex(DomainError, "Detached shock"):
            calculate_oblique_shock(upstream_mach=2.0, turning_angle_deg=nextafter(peak, 90.0))

    def test_oblique_shock_remains_attached_at_nearly_sonic_mach(self) -> None:
        kwargs = {"upstream_mach": nextafter(1.0, 2.0), "turning_angle_deg": 8.0e-23}
        weak = calculate_oblique_shock(**kwargs)
        strong = calculate_oblique_shock(**kwargs, branch="strong")
        self.assertLess(weak.wave_angle_deg, strong.wave_angle_deg)
        self.assertGreater(weak.stagnation_pressure_loss_fraction, 0.0)
        self.assertGreater(
            strong.stagnation_pressure_loss_fraction, weak.stagnation_pressure_loss_fraction
        )

    def test_duct_sonic_margins_match_high_precision_reference(self) -> None:
        for mach in (1.0 - 1e-10, 1.0 + 1e-10, 1.0 - 1e-5, 1.0 + 1e-5, 0.15, 0.5, 2, 12):
            for gamma in (1.1, 1.4, 5 / 3):
                with self.subTest(mach=mach, gamma=gamma), localcontext() as context:
                    context.prec = 85
                    g, m2 = Decimal(gamma), Decimal(mach) ** 2
                    energy = 2 + (g - 1) * m2
                    fanno = (1 - m2) / (g * m2) + (g + 1) / (2 * g) * ((g + 1) * m2 / energy).ln()
                    rayleigh = 1 - (g + 1) * m2 * energy / (1 + g * m2) ** 2
                    fanno_entropy = (g + 1) / (2 * (g - 1)) * (energy / (g + 1)).ln() - m2.ln() / 2
                    rayleigh_entropy = ((g + 1) * ((1 + g * m2) / (g + 1)).ln() - g * m2.ln()) / (
                        g - 1
                    )
                    fanno_state = calculate_fanno(mach, gamma)
                    rayleigh_state = calculate_rayleigh(mach, gamma)
                    self.assert_relative(fanno_state.friction_parameter_to_sonic, float(fanno))
                    self.assert_relative(
                        fanno_state.entropy_difference_over_r, float(fanno_entropy)
                    )
                    self.assert_relative(
                        rayleigh_state.stagnation_temperature_deficit_fraction, float(rayleigh)
                    )
                    self.assert_relative(
                        rayleigh_state.entropy_difference_over_r, float(rayleigh_entropy)
                    )

    def test_duct_flows_conserve_mass_and_their_energy_or_momentum_invariants(self) -> None:
        for mach in (0.1, 0.4, 0.99, 1.0, 1.02, 2.0, 5.0, 20.0):
            for gamma in (1.1, 1.4, 5 / 3):
                with self.subTest(mach=mach, gamma=gamma):
                    fanno, rayleigh = calculate_fanno(mach, gamma), calculate_rayleigh(mach, gamma)
                    for state in (fanno, rayleigh):
                        self.assert_relative(
                            state.density_critical_ratio * state.velocity_critical_ratio, 1.0
                        )
                        self.assert_relative(
                            state.density_critical_ratio * state.temperature_critical_ratio,
                            state.pressure_critical_ratio,
                        )
                    self.assert_relative(
                        fanno.temperature_critical_ratio * (2 + (gamma - 1) * mach**2), gamma + 1
                    )
                    self.assert_relative(
                        rayleigh.pressure_critical_ratio + gamma * rayleigh.velocity_critical_ratio,
                        1 + gamma,
                    )

    def test_duct_inverse_round_trips_both_branches(self) -> None:
        for mach in (0.03, 0.5, 1.0 - 1e-10, 1.0, 1.0 + 1e-10, 1.3, 3.0, 20.0):
            for gamma in (1.05, 1.4, 5 / 3, 3.0):
                with self.subTest(mach=mach, gamma=gamma):
                    branch = "subsonic" if mach < 1.0 else "supersonic"
                    fanno = calculate_fanno(mach, gamma)
                    rayleigh = calculate_rayleigh(mach, gamma)
                    self.assert_relative(
                        mach_from_fanno_friction(fanno.friction_parameter_to_sonic, branch, gamma),
                        mach,
                    )
                    self.assert_relative(
                        mach_from_rayleigh_deficit(
                            rayleigh.stagnation_temperature_deficit_fraction, branch, gamma
                        ),
                        mach,
                    )

    def test_duct_inverse_rejects_branch_asymptotes(self) -> None:
        with self.assertRaisesRegex(DomainError, "infinite-Mach limit"):
            mach_from_fanno_friction(0.9, "supersonic")
        with self.assertRaisesRegex(DomainError, "branch limit"):
            mach_from_rayleigh_deficit((1.0 / 1.4) ** 2, "supersonic")
        with self.assertRaisesRegex(DomainError, "branch limit"):
            mach_from_rayleigh_deficit(1.0, "subsonic")
        with self.assertRaisesRegex(DomainError, "Duct-flow branch"):
            mach_from_fanno_friction(0.1, "")

    def test_out_of_range_ratios_report_domain_errors(self) -> None:
        for calculate in (calculate_fanno, calculate_rayleigh, calculate_isentropic):
            with (
                self.subTest(model=calculate.__name__),
                self.assertRaisesRegex(DomainError, "floating-point range"),
            ):
                calculate(1.0e308)
        with self.assertRaisesRegex(DomainError, "floating-point range"):
            calculate_normal_shock(1.0e308)
        with self.assertRaisesRegex(DomainError, "floating-point range"):
            calculate_oblique_shock(upstream_mach=1.0e308, turning_angle_deg=5.0)
        with self.assertRaisesRegex(DomainError, "floating-point range"):
            mach_from_isentropic("mach_angle_deg", 1e-322)
        self.assertEqual(mach_from_fanno_friction(nextafter(0.0, 1.0), "subsonic"), 1.0)

    def test_json_routes_expose_choking_margins_and_shock_losses(self) -> None:
        for model, input_kind in (
            ("fanno", "friction_parameter_to_sonic"),
            ("rayleigh", "stagnation_temperature_deficit_fraction"),
        ):
            with self.subTest(model=model):
                state = dispatch_calculation("/api/v1/duct-flow", {"model": model, "mach": 0.4})
                recovered = dispatch_calculation(
                    "/api/v1/duct-flow",
                    {
                        "model": model,
                        "input_kind": input_kind,
                        "value": state[input_kind],
                        "branch": "subsonic",
                    },
                )
                self.assert_relative(recovered["mach"], 0.4)
        shock = dispatch_calculation("/api/v1/normal-shock", {"upstream_mach": 1.0 + 1e-7})
        self.assertEqual(shock["stagnation_pressure_ratio"], 1.0)
        self.assertGreater(shock["stagnation_pressure_loss_fraction"], 0.0)
