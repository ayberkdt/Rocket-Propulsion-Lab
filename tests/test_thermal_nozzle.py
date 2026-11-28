"""Analytic, published-reference, and numerical V&V for variable-cp nozzle flow."""

import unittest
from dataclasses import asdict
from math import exp, log, sqrt
from unittest.mock import patch

from rocket_propulsion.api.routes import calculation_metadata, dispatch_calculation
from rocket_propulsion.compressible import NozzleAreaStation, solve_thermally_perfect_nozzle
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.numerics import solve_bracketed_newton
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.thermochemistry import (
    UNIVERSAL_GAS_CONSTANT_J_MOL_K,
    Mixture,
    MixtureComponent,
    NasaPolynomialInterval,
    Species,
    get_species,
)

P0 = 200_000.0
T0 = 1500.0
AT = 0.01
R = UNIVERSAL_GAS_CONSTANT_J_MOL_K / 0.028
GAMMA = 1.4
AIR = Mixture.from_fractions({"N2": 0.8, "O2": 0.2})


def _species(fit, *, name="TEST", molar_mass=0.028):
    return Species(
        name,
        name,
        (("N", 2.0),),
        molar_mass,
        0.0,
        (fit,),
        "test gas",
        "urn:rocket-propulsion:test:manufactured-polynomial",
    )


def _polynomial_mixture(cp_constant, cp_linear=0.0):
    fit = NasaPolynomialInterval(
        60.0,
        5000.0,
        (0.0, 0.0, cp_constant, cp_linear, 0.0, 0.0, 0.0, 0.0, 0.0),
    )
    return Mixture((MixtureComponent(_species(fit), 1.0, 1.0),))


def _profile(exit_ratio=3.0):
    return (
        NozzleAreaStation(-0.3, 2.0 * AT),
        NozzleAreaStation(0.0, AT),
        NozzleAreaStation(0.2, 1.15 * AT),
        NozzleAreaStation(0.4, 1.45 * AT),
        NozzleAreaStation(0.6, (1.0 + 0.45 * (exit_ratio - 1.0)) * AT),
        NozzleAreaStation(1.0, exit_ratio * AT),
    )


def _run(pressure=0.0, *, mixture=AIR, geometry=None, temperature=T0, reservoir_pressure=P0):
    return solve_thermally_perfect_nozzle(
        mixture=mixture,
        stations=_profile() if geometry is None else geometry,
        stagnation_pressure_pa=reservoir_pressure,
        stagnation_temperature_k=temperature,
        back_pressure_pa=pressure,
    )


def _reference_bisection(function, lower, upper):
    """Independent sign bisection for manufactured solutions in the tests."""

    low_sign = function(lower) < 0.0
    for _ in range(90):
        midpoint = (lower + upper) / 2.0
        if (function(midpoint) < 0.0) == low_sign:
            lower = midpoint
        else:
            upper = midpoint
    return (lower + upper) / 2.0


class ThermalNozzleAnalyticTests(unittest.TestCase):
    def setUp(self):
        self.constant_air = _polynomial_mixture(3.5)
        self.geometry = (
            NozzleAreaStation(-1.0, 1.8 * AT),
            NozzleAreaStation(0.0, AT),
            NozzleAreaStation(1.0, 1.6875 * AT),
        )

    def test_calorically_perfect_mach_two_and_critical_mass_flux(self):
        result = _run(mixture=self.constant_air, geometry=self.geometry)
        self.assertAlmostEqual(result.throat.mach, 1.0, places=11)
        self.assertAlmostEqual(result.throat.temperature_k / T0, 5 / 6, places=11)
        self.assertAlmostEqual(result.exit.mach, 2.0, places=10)
        self.assertAlmostEqual(result.exit.temperature_k / T0, 5 / 9, places=11)
        self.assertAlmostEqual(result.exit.pressure_pa / P0, (5 / 9) ** 3.5, places=11)
        exact_flux = P0 / sqrt(R * T0) * sqrt(GAMMA) * (2 / (GAMMA + 1)) ** 3
        self.assertAlmostEqual(result.mass_flow_kg_s / (AT * exact_flux), 1.0, places=10)

    def test_calorically_perfect_normal_shock_matches_rankine_hugoniot(self):
        upstream_ratio = (5 / 9) ** 3.5
        result = _run(4.5 * P0 * upstream_ratio, mixture=self.constant_air, geometry=self.geometry)
        self.assertEqual(result.regime, "shock_at_exit")
        shock = result.shock
        self.assertAlmostEqual(shock.upstream.mach, 2.0, places=10)
        self.assertAlmostEqual(shock.downstream.mach, sqrt(1 / 3), places=10)
        self.assertAlmostEqual(shock.downstream.pressure_pa / shock.upstream.pressure_pa, 4.5)
        self.assertAlmostEqual(shock.downstream.density_kg_m3 / shock.upstream.density_kg_m3, 8 / 3)
        self.assertAlmostEqual(
            shock.downstream.temperature_k / shock.upstream.temperature_k, 27 / 16
        )
        self.assertAlmostEqual(shock.stagnation_pressure_ratio, 0.7208738615, places=9)

    def test_manufactured_linear_cp_isentropic_solution(self):
        cp0, cp1 = 3.0, 0.001
        chamber, outlet = 1800.0, 1100.0
        mixture = _polynomial_mixture(cp0, cp1)

        def properties(t):
            h_drop = R * (cp0 * (chamber - t) + 0.5 * cp1 * (chamber**2 - t**2))
            gamma = (cp0 + cp1 * t) / (cp0 - 1 + cp1 * t)
            pressure = P0 * exp(cp0 * log(t / chamber) + cp1 * (t - chamber))
            velocity = sqrt(2 * h_drop)
            return pressure, velocity, gamma

        sonic = _reference_bisection(
            lambda t: properties(t)[1] ** 2 - properties(t)[2] * R * t,
            outlet,
            chamber,
        )
        pstar, ustar, gstar = properties(sonic)
        pexit, uexit, gexit = properties(outlet)
        exit_ratio = (pstar * ustar / sonic) / (pexit * uexit / outlet)
        geometry = self.geometry[:-1] + (NozzleAreaStation(1.0, exit_ratio * AT),)
        result = _run(pexit, mixture=mixture, temperature=chamber, geometry=geometry)
        self.assertAlmostEqual(result.throat.temperature_k, sonic, places=7)
        self.assertAlmostEqual(result.exit.temperature_k, outlet, places=7)
        self.assertAlmostEqual(result.exit.mach, uexit / sqrt(gexit * R * outlet), places=9)
        self.assertAlmostEqual(result.throat.gamma, gstar, places=10)
        self.assertAlmostEqual(result.exit.gamma, gexit, places=10)
        self.assertEqual(result.regime, "matched")

    def test_nasa_air_table_mach_two_isentropic_and_shock(self):
        # Witte et al., NASA NTRS 20040110856, Table 3. The bundled NASA Glenn
        # N2/O2/CO2 fits are newer than the original TPG air fits.
        argon = _species(
            NasaPolynomialInterval(80.0, 6000.0, (0, 0, 2.5, 0, 0, 0, 0, 0, 0)),
            name="Ar",
            molar_mass=0.039948,
        )
        gases = (get_species("N2"), get_species("O2"), argon, get_species("CO2"))
        masses = (0.7553, 0.2314, 0.0129, 0.0004)
        moles = tuple(amount / gas.molecular_mass_kg_mol for amount, gas in zip(masses, gases))
        mixture = Mixture(
            tuple(
                MixtureComponent(gas, mole / sum(moles), mass)
                for gas, mass, mole in zip(gases, masses, moles)
            )
        )
        geometry = self.geometry[:-1] + (NozzleAreaStation(1.0, 1.684 * AT),)
        result = _run(mixture=mixture, temperature=400.0, geometry=geometry)
        self.assertAlmostEqual(result.exit.mach, 2.000, delta=0.004)
        self.assertAlmostEqual(result.exit.temperature_k, 222.3, delta=0.35)
        self.assertAlmostEqual(result.exit.pressure_pa / P0 / 0.1277, 1.0, delta=0.005)
        shock = _run(
            result.thresholds.shock_at_exit_back_pressure_pa,
            mixture=mixture,
            temperature=400.0,
            geometry=geometry,
        ).shock
        for actual, expected in (
            (shock.downstream.mach, 0.5777),
            (shock.downstream.pressure_pa / shock.upstream.pressure_pa, 4.505),
            (shock.downstream.density_kg_m3 / shock.upstream.density_kg_m3, 2.670),
        ):
            with self.subTest(expected=expected):
                self.assertAlmostEqual(actual / expected, 1.0, delta=0.005)

    def test_nasa_tp3447_high_temperature_nitrogen_expansion_and_shock(self):
        # NASA TP-3447, Table 15 p. 55, T0 = 3000 K. A/A* is rounded in the table.
        mixture = Mixture.from_fractions({"N2": 1.0})
        for area, mach, t, p_ratio, mach2, pressure_jump, total_ratio in (
            (1.994, 2.116, 1800.0, 0.1069, 0.5423, 4.962, 0.6390),
            (4.774, 2.927, 1300.0, 0.02727, 0.4565, 9.714, 0.3025),
        ):
            with self.subTest(area=area):
                geometry = self.geometry[:-1] + (NozzleAreaStation(1.0, area * AT),)
                result = _run(mixture=mixture, temperature=3000.0, geometry=geometry)
                self.assertAlmostEqual(result.exit.mach / mach, 1.0, delta=0.001)
                self.assertAlmostEqual(result.exit.temperature_k / t, 1.0, delta=0.001)
                self.assertAlmostEqual(result.exit.pressure_pa / P0 / p_ratio, 1.0, delta=0.001)
                shock = _run(
                    result.thresholds.shock_at_exit_back_pressure_pa,
                    mixture=mixture,
                    temperature=3000.0,
                    geometry=geometry,
                ).shock
                self.assertAlmostEqual(shock.downstream.mach / mach2, 1.0, delta=0.001)
                self.assertAlmostEqual(
                    shock.downstream.pressure_pa / shock.upstream.pressure_pa / pressure_jump,
                    1.0,
                    delta=0.001,
                )
                self.assertAlmostEqual(
                    shock.stagnation_pressure_ratio / total_ratio, 1.0, delta=0.001
                )


class ThermalNozzleRegimeTests(unittest.TestCase):
    def test_pressure_regime_order_and_boundary_states(self):
        boundaries = _run().thresholds
        design = boundaries.design_exit_pressure_pa
        shock_exit = boundaries.shock_at_exit_back_pressure_pa
        choke = boundaries.just_choked_back_pressure_pa
        self.assertLess(0, design)
        self.assertLess(design, shock_exit)
        self.assertLess(shock_exit, choke)
        for pressure, name in (
            (0, "underexpanded"),
            (design, "matched"),
            ((design + shock_exit) / 2, "overexpanded"),
            (shock_exit, "shock_at_exit"),
            ((shock_exit + choke) / 2, "internal_normal_shock"),
            (choke, "choked_subsonic"),
            ((choke + P0) / 2, "subsonic"),
            (P0, "no_flow"),
        ):
            with self.subTest(regime=name):
                result = _run(pressure)
                self.assertEqual(result.regime, name)
                if result.residuals.back_pressure_relative is not None:
                    self.assertLess(result.residuals.back_pressure_relative, 1.0e-9)

    def test_profile_conserves_mass_energy_and_isentropic_entropy(self):
        for temperature in (600.0, 1000.0, 1550.0, 2350.0):
            initial = _run(temperature=temperature)
            limits = initial.thresholds
            for pressure in (
                0.0,
                (limits.shock_at_exit_back_pressure_pa + limits.just_choked_back_pressure_pa) / 2,
                P0 * 0.995,
            ):
                with self.subTest(temperature=temperature, pressure=pressure):
                    result = _run(pressure, temperature=temperature)
                    self.assertLess(result.residuals.mass_relative, 5e-10)
                    self.assertLess(result.residuals.energy_scaled, 5e-10)
                    self.assertLess(result.residuals.isentropic_entropy_over_r, 5e-10)
                    for station in result.stations:
                        self.assertAlmostEqual(
                            station.pressure_pa
                            / (
                                station.density_kg_m3
                                * result.gas_constant_j_kg_k
                                * station.temperature_k
                            ),
                            1.0,
                            places=12,
                        )

    def test_internal_shock_obeys_entropy_and_momentum_jump(self):
        result = _run(145_000.0)
        shock = result.shock
        self.assertGreater(shock.upstream.mach, 1.0)
        self.assertLess(shock.downstream.mach, 1.0)
        self.assertGreater(shock.downstream.temperature_k, shock.upstream.temperature_k)
        self.assertGreater(shock.downstream.pressure_pa, shock.upstream.pressure_pa)
        self.assertGreater(shock.entropy_increase_j_kg_k, 0.0)
        self.assertLess(shock.stagnation_pressure_ratio, 1.0)
        self.assertLess(shock.mass_relative_residual, 5e-10)
        self.assertLess(shock.momentum_relative_residual, 5e-10)
        self.assertLess(shock.energy_scaled_residual, 5e-10)
        indices = [
            index for index, item in enumerate(result.stations) if item.region.startswith("shock")
        ]
        self.assertEqual(indices, [indices[0], indices[0] + 1])
        self.assertEqual(result.stations[indices[0]].x_m, result.stations[indices[1]].x_m)
        self.assertAlmostEqual(
            shock.downstream.entropy_j_kg_k - shock.upstream.entropy_j_kg_k,
            shock.entropy_increase_j_kg_k,
            places=9,
        )

    def test_shock_moves_upstream_with_increasing_back_pressure(self):
        results = [_run(value) for value in (85_000, 105_000, 155_000, 185_000)]
        positions = [result.shock.upstream.x_m for result in results]
        losses = [result.shock.entropy_increase_j_kg_k for result in results]
        self.assertEqual(positions, sorted(positions, reverse=True))
        self.assertEqual(losses, sorted(losses, reverse=True))
        self.assertEqual(len(set(positions)), len(positions))

    def test_weak_shock_continuously_approaches_choking(self):
        boundary = _run().thresholds.just_choked_back_pressure_pa
        result = _run(boundary - 0.001)
        self.assertEqual(result.regime, "internal_normal_shock")
        self.assertAlmostEqual(result.throat.mach, 1.0, places=10)
        self.assertGreater(result.shock.upstream.x_m, result.throat.x_m)
        self.assertLess(result.shock.upstream.x_m - result.throat.x_m, 0.003)
        self.assertLess(result.shock.entropy_increase_j_kg_k, 0.01)

    def test_no_flow_and_near_stagnant_flow_are_well_conditioned(self):
        zero = _run(P0)
        self.assertEqual(zero.mass_flow_kg_s, 0.0)
        self.assertTrue(all(state.region == "stagnant" for state in zero.stations))
        for temperature in (205.0, 1000.0, 1000.001, T0):
            with self.subTest(temperature=temperature):
                flow = _run(P0 - 1e-6, temperature=temperature)
                self.assertGreater(flow.mass_flow_kg_s, 0.0)
                self.assertLess(flow.throat.mach, 1.0e-4)
                self.assertLess(flow.residuals.mass_relative, 1.0e-9)
                self.assertAlmostEqual(flow.exit.pressure_pa, P0 - 1e-6, places=8)

    def test_cold_polynomial_limit_allows_only_feasible_branches(self):
        subsonic = _run(198_000, temperature=320.0)
        shock = _run(190_000, temperature=320.0)
        self.assertEqual(subsonic.regime, "subsonic")
        self.assertEqual(shock.regime, "internal_normal_shock")
        self.assertIsNone(subsonic.thresholds.design_exit_pressure_pa)
        self.assertIsNone(subsonic.thresholds.shock_at_exit_back_pressure_pa)
        with self.assertRaises(DomainError) as caught:
            _run(0.0, temperature=320.0)
        self.assertEqual(caught.exception.code, "nozzle_temperature_domain")

    def test_rejects_nonphysical_pressure_and_bad_profile(self):
        for geometry, pressure in (
            ((_profile()[0], _profile()[1]), 0.0),
            ((_profile()[0], _profile()[1], _profile()[1], _profile()[-1]), 0.0),
            (tuple(reversed(_profile())), 0.0),
            (_profile(), P0 * 1.01),
            (_profile(), -0.001),
        ):
            with self.subTest(pressure=pressure), self.assertRaises(DomainError):
                _run(pressure, geometry=geometry)


class ThermalNozzleNumericsTests(unittest.TestCase):
    def test_analytic_newton_uses_fewer_property_evaluations_than_bisection(self):
        accelerated = _run(145_000.0)

        def force_bisection(evaluate, lower, upper):
            return solve_bracketed_newton(lambda point: (evaluate(point)[0], 0.0), lower, upper)

        with patch(
            "rocket_propulsion.compressible.thermally_perfect_nozzle.solve_bracketed_newton",
            side_effect=force_bisection,
        ):
            bisected = _run(145_000.0)
        self.assertAlmostEqual(
            accelerated.shock.upstream.x_m, bisected.shock.upstream.x_m, places=8
        )
        self.assertAlmostEqual(
            accelerated.exit.temperature_k, bisected.exit.temperature_k, places=7
        )
        self.assertLess(
            accelerated.thermodynamic_evaluations, bisected.thermodynamic_evaluations / 2
        )
        self.assertLess(accelerated.shock_position_iterations, bisected.shock_position_iterations)

    def test_shock_position_pressure_derivative_matches_finite_difference(self):
        checked = []

        def compare_derivative(evaluate, lower, upper):
            root = solve_bracketed_newton(evaluate, lower, upper)
            # Only shock position is solved in log(A/A*), with bounds [0, log(3)].
            if lower == 0 and abs(upper - log(3)) < 1e-12:
                step = 1e-5
                _, analytic = evaluate(root.value)
                finite_difference = (
                    evaluate(root.value + step)[0] - evaluate(root.value - step)[0]
                ) / (2 * step)
                self.assertLess(analytic, 0)
                self.assertAlmostEqual(analytic, finite_difference, places=6)
                checked.append(analytic)
            return root

        with patch(
            "rocket_propulsion.compressible.thermally_perfect_nozzle.solve_bracketed_newton",
            side_effect=compare_derivative,
        ):
            _run(145_000.0)
        self.assertEqual(len(checked), 1)

    def test_axial_shock_location_converges_with_area_sampling(self):
        def geometry(count):
            return (
                NozzleAreaStation(-1.0, 2.0 * AT),
                *(
                    NozzleAreaStation(i / count, AT * (1 + 2 * (i / count) ** 2))
                    for i in range(count + 1)
                ),
            )

        coarse = _run(145_000.0, geometry=geometry(4))
        fine = _run(145_000.0, geometry=geometry(32))
        exact_x = sqrt((fine.shock.upstream.area_m2 / AT - 1) / 2)
        self.assertAlmostEqual(coarse.shock.upstream.area_m2, fine.shock.upstream.area_m2)
        self.assertLess(abs(fine.shock.upstream.x_m - exact_x), 0.001)
        self.assertLess(
            abs(fine.shock.upstream.x_m - exact_x), abs(coarse.shock.upstream.x_m - exact_x) / 5
        )

    def test_pressure_and_area_scaling_preserve_dimensionless_flow(self):
        reference = _run(145_000.0)
        scale = 3.0
        scaled = _run(
            scale * 145_000.0,
            reservoir_pressure=scale * P0,
            geometry=tuple(NozzleAreaStation(item.x_m, 2 * item.area_m2) for item in _profile()),
        )
        self.assertAlmostEqual(scaled.mass_flow_kg_s / reference.mass_flow_kg_s, 2 * scale)
        self.assertAlmostEqual(scaled.exit.temperature_k, reference.exit.temperature_k)
        self.assertAlmostEqual(scaled.exit.mach, reference.exit.mach)
        self.assertAlmostEqual(scaled.shock.upstream.x_m, reference.shock.upstream.x_m)

    def test_polynomial_analytic_derivatives_and_stable_changes(self):
        fit = get_species("N2").intervals[1]
        temperature = 1350.0
        offset = 0.01
        estimated_slope = (
            fit.cp_molar_j_mol_k(temperature + offset) - fit.cp_molar_j_mol_k(temperature - offset)
        ) / (2 * offset)
        self.assertAlmostEqual(
            fit.cp_derivative_molar_j_mol_k2(temperature), estimated_slope, places=9
        )
        tiny = -1e-10
        delta_h, delta_s = fit.changes_over_r(temperature, tiny)
        cp_over_r = fit.cp_molar_j_mol_k(temperature) / UNIVERSAL_GAS_CONSTANT_J_MOL_K
        self.assertAlmostEqual(delta_h / tiny, cp_over_r, places=11)
        self.assertAlmostEqual(delta_s / tiny, cp_over_r / temperature, places=13)


class ThermalNozzleApiTests(unittest.TestCase):
    def test_area_records_from_contour_can_be_used_directly(self):
        contour = generate_nozzle_contour(
            throat_area_m2=AT,
            area_ratio=3.0,
            contour="conical",
            station_count=41,
        )
        result = dispatch_calculation(
            "/api/v1/nozzle-flow",
            {
                "composition": {"N2": 0.8, "O2": 0.2},
                "stations": [asdict(station) for station in contour.stations],
                "stagnation_temperature_k": T0,
                "stagnation_pressure_pa": P0,
                "back_pressure_pa": 145_000.0,
            },
        )
        self.assertEqual(result["regime"], "internal_normal_shock")
        self.assertGreater(len(result["stations"]), len(contour.stations))
        self.assertAlmostEqual(result["exit"]["pressure_pa"], 145_000.0, places=5)
        self.assertEqual(calculation_metadata("/api/v1/nozzle-flow")["units"]["x_m"], "m")

    def test_rejects_missing_composition_and_invalid_geometry_records(self):
        for payload, field in (({}, "composition"), ({"composition": {"N2": 1.0}}, "stations")):
            with self.subTest(field=field), self.assertRaises(InputError) as caught:
                dispatch_calculation("/api/v1/nozzle-flow", payload)
            self.assertEqual(caught.exception.field, field)
