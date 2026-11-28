"""Verification of the Cantera reactor adapter and its returned balances."""

from __future__ import annotations

import sys
import unittest
from math import fsum
from pathlib import Path
from unittest.mock import patch

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.errors import DomainError, FeatureUnavailableError, InputError
from rocket_propulsion.thermochemistry import finite_rate_available, solve_finite_rate_reactor

METHANE_AIR = {"CH4": 1.0 / 10.52, "O2": 2.0 / 10.52, "N2": 7.52 / 10.52}
CONDITIONS = {"temperature_k": 1150.0, "pressure_pa": 101325.0}


class FiniteRateInputTests(unittest.TestCase):
    def test_optional_backend_has_structured_missing_feature_error(self) -> None:
        with patch.dict(sys.modules, {"cantera": None}):
            self.assertFalse(finite_rate_available())
            with self.assertRaises(FeatureUnavailableError):
                solve_finite_rate_reactor(METHANE_AIR, **CONDITIONS, sample_times_s=(0.01,))

    def test_rejects_invalid_constraints_before_backend_selection(self) -> None:
        for times in ((0.0,), (0.1, 0.1), (0.2, 0.1), (float("inf"),)):
            with self.subTest(times=times), self.assertRaises(InputError):
                solve_finite_rate_reactor(METHANE_AIR, **CONDITIONS, sample_times_s=times)
        with self.assertRaisesRegex(DomainError, "sum to one"):
            solve_finite_rate_reactor({"CH4": 0.7}, **CONDITIONS, sample_times_s=(0.01,))


@unittest.skipUnless(finite_rate_available(), "Cantera 3.2 kinetics extra is not installed.")
class FiniteRateVerificationTests(unittest.TestCase):
    @staticmethod
    def _reference_gas():
        import cantera as ct

        path = Path(ct.__file__).resolve().parent / "data" / "gri30.yaml"
        gas = ct.Solution(str(path), transport_model=None)
        gas.TPX = CONDITIONS["temperature_k"], CONDITIONS["pressure_pa"], METHANE_AIR
        return gas

    def test_inert_closed_reactor_preserves_the_complete_state(self) -> None:
        for constraint in ("constant_pressure", "constant_volume"):
            with self.subTest(constraint=constraint):
                result = solve_finite_rate_reactor(
                    {"AR": 1.0},
                    temperature_k=620,
                    pressure_pa=150_000.0,
                    sample_times_s=(1e-6, 0.01, 0.05),
                    constraint=constraint,
                )
                self.assertEqual(result.provider, "Cantera")
                self.assertRegex(result.mechanism_sha256, r"^[0-9a-f]{64}$")
                self.assertGreater(result.integrator_steps, 0)
                initial = result.states[0]
                for state in result.states:
                    self.assertAlmostEqual(state.temperature_k, 620, delta=1e-9)
                    self.assertAlmostEqual(state.pressure_pa, 150_000, delta=1e-6)
                    self.assertAlmostEqual(
                        state.specific_volume_m3_kg, initial.specific_volume_m3_kg, delta=1e-12
                    )
                    self.assertEqual(dict(state.mass_fractions)["AR"], 1.0)
                self.assertLess(result.residuals.energy_relative, 1e-12)

    def test_reacting_temperature_slope_matches_independent_energy_equation(self) -> None:
        duration = 1e-6
        for constraint, at_pressure in (("constant_pressure", True), ("constant_volume", False)):
            with self.subTest(constraint=constraint):
                gas = self._reference_gas()
                energies = (
                    gas.partial_molar_enthalpies if at_pressure else gas.partial_molar_int_energies
                )
                capacity = gas.cp_mass if at_pressure else gas.cv_mass
                expected_slope = -fsum(energies * gas.net_production_rates) / (
                    gas.density * capacity
                )
                result = solve_finite_rate_reactor(
                    METHANE_AIR,
                    **CONDITIONS,
                    sample_times_s=(duration,),
                    constraint=constraint,
                    relative_tolerance=1e-11,
                    absolute_tolerance=1e-17,
                )
                initial, state = result.states
                observed = (state.temperature_k - initial.temperature_k) / duration
                self.assertAlmostEqual(observed, expected_slope, delta=0.03 * abs(expected_slope))

    def test_adiabatic_refinement_and_independent_equilibrium_endpoint(self) -> None:
        times = (0.01, 0.03, 0.10, 1.0)
        for constraint, kind in (("constant_pressure", "HP"), ("constant_volume", "UV")):
            with self.subTest(constraint=constraint):
                gas = self._reference_gas()
                gas.equilibrate(kind, rtol=1e-10)
                nominal = solve_finite_rate_reactor(
                    METHANE_AIR,
                    **CONDITIONS,
                    sample_times_s=times,
                    constraint=constraint,
                )
                refined = solve_finite_rate_reactor(
                    METHANE_AIR,
                    **CONDITIONS,
                    sample_times_s=times,
                    constraint=constraint,
                    relative_tolerance=1e-11,
                    absolute_tolerance=1e-17,
                )
                self.assertEqual(tuple(item.time_s for item in nominal.states), (0.0, *times))
                for state, fine in zip(nominal.states, refined.states, strict=True):
                    self.assertAlmostEqual(state.temperature_k, fine.temperature_k, delta=2e-4)
                    self.assertAlmostEqual(
                        fsum(dict(state.mass_fractions).values()), 1.0, delta=1e-10
                    )
                    self.assertGreaterEqual(min(dict(state.mass_fractions).values()), 0.0)
                self.assertAlmostEqual(nominal.states[-1].temperature_k, gas.T, delta=1e-3)
                self.assertLess(nominal.residuals.energy_relative, 5e-9)
                self.assertLess(nominal.residuals.element_mass_fraction_absolute, 1e-10)
                self.assertLess(nominal.residuals.boundary_relative, 1e-10)

    def test_isothermal_reactor_reports_signed_heat_on_correct_energy_basis(self) -> None:
        for constraint, field in (
            ("constant_pressure", "enthalpy_j_kg"),
            ("constant_volume", "internal_energy_j_kg"),
        ):
            with self.subTest(constraint=constraint):
                result = solve_finite_rate_reactor(
                    METHANE_AIR,
                    **CONDITIONS,
                    sample_times_s=(0.01, 0.2),
                    constraint=constraint,
                    thermal_mode="isothermal",
                )
                initial, *states = result.states
                self.assertIsNone(result.residuals.energy_relative)
                self.assertLess(result.residuals.temperature_relative, 1e-12)
                for state in states:
                    self.assertAlmostEqual(state.temperature_k, initial.temperature_k, delta=1e-9)
                    self.assertAlmostEqual(
                        state.heat_transfer_j_kg,
                        getattr(state, field) - getattr(initial, field),
                        delta=1e-8,
                    )
                self.assertLess(states[-1].heat_transfer_j_kg, -1000.0)

    def test_reactor_route_and_temperature_domain(self) -> None:
        result = dispatch_calculation(
            "/api/v1/combustion/finite-rate",
            {
                "composition": {"AR": 1.0},
                "temperature_k": 500,
                "pressure_pa": 100000,
                "basis": "mass",
                "sample_times_s": [0.01, 0.03],
            },
        )
        self.assertEqual(result["states"][-1]["time_s"], 0.03)
        self.assertEqual(result["mechanism"], "gri30.yaml")
        with self.assertRaisesRegex(DomainError, "outside the mechanism"):
            solve_finite_rate_reactor(
                METHANE_AIR, temperature_k=3010, pressure_pa=101325, sample_times_s=(0.01,)
            )
