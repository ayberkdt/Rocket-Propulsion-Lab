"""Temperature-dependent gas identities and independently checked state inversions."""

import unittest
from math import fsum, log, nextafter, sqrt

from rocket_propulsion.api.routes import calculation_metadata, dispatch_calculation
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.thermochemistry import Mixture, get_species
from rocket_propulsion.thermodynamics import (
    calculate_frozen_gas_process,
    calculate_isentropic_process,
    calculate_polytropic_process,
    calculate_stagnation_state,
    complete_frozen_gas_state,
)


class FrozenGasStateTests(unittest.TestCase):
    def setUp(self):
        self.mixture = Mixture.from_fractions({"N2": 0.72, "O2": 0.19, "CO2": 0.09})
        self.t = 1375.0
        self.p = 430_000.0

    def state(self, temperature=None, pressure=None):
        return complete_frozen_gas_state(
            self.mixture,
            temperature_k=self.t if temperature is None else temperature,
            pressure_pa=self.p if pressure is None else pressure,
        )

    def test_potentials_and_chemical_potentials_obey_euler_and_legendre_identities(self):
        a = self.state()
        ts = a.temperature_k * a.entropy_j_kg_k
        self.assertAlmostEqual(
            a.enthalpy_j_kg - a.internal_energy_j_kg,
            a.pressure_pa * a.specific_volume_m3_kg,
            places=8,
        )
        self.assertAlmostEqual(a.gibbs_energy_j_kg + ts, a.enthalpy_j_kg, places=8)
        self.assertAlmostEqual(a.helmholtz_energy_j_kg + ts, a.internal_energy_j_kg, places=8)
        molar_sum = fsum(
            item.chemical_potential_j_mol * item.mole_fraction for item in a.chemical_potentials
        )
        self.assertAlmostEqual(molar_sum / a.molecular_mass_kg_mol, a.gibbs_energy_j_kg, places=8)

    def test_pressure_invariance_and_ideal_mixing_entropy(self):
        a, b = self.state(), self.state(pressure=7 * self.p)
        self.assertEqual(a.enthalpy_j_kg, b.enthalpy_j_kg)
        self.assertEqual(a.internal_energy_j_kg, b.internal_energy_j_kg)
        self.assertAlmostEqual(
            b.entropy_j_kg_k - a.entropy_j_kg_k, -a.gas_constant_j_kg_k * log(7.0), places=10
        )
        activities = {item.species: item.chemical_potential_j_mol for item in a.chemical_potentials}
        for item in b.chemical_potentials:
            self.assertAlmostEqual(
                item.chemical_potential_j_mol - activities[item.species],
                b.gas_constant_j_kg_k * b.molecular_mass_kg_mol * self.t * log(7.0),
                places=8,
            )

    def test_all_seven_state_pairs_round_trip_across_dataset_range(self):
        for temperature in (200.0, 250.0, 999.99, 1000.0, 1000.01, 1400.0, 4500.0, 6000.0):
            at = self.state(temperature)
            for pair, values in (
                ("TP", {"temperature_k": temperature, "pressure_pa": at.pressure_pa}),
                ("TD", {"temperature_k": temperature, "density_kg_m3": at.density_kg_m3}),
                ("PH", {"pressure_pa": at.pressure_pa, "enthalpy_j_kg": at.enthalpy_j_kg}),
                ("PS", {"pressure_pa": at.pressure_pa, "entropy_j_kg_k": at.entropy_j_kg_k}),
                (
                    "DU",
                    {
                        "density_kg_m3": at.density_kg_m3,
                        "internal_energy_j_kg": at.internal_energy_j_kg,
                    },
                ),
                ("DS", {"density_kg_m3": at.density_kg_m3, "entropy_j_kg_k": at.entropy_j_kg_k}),
                ("HS", {"enthalpy_j_kg": at.enthalpy_j_kg, "entropy_j_kg_k": at.entropy_j_kg_k}),
            ):
                with self.subTest(pair=pair, temperature=temperature):
                    actual = complete_frozen_gas_state(self.mixture, input_pair=pair, **values)
                    self.assertAlmostEqual(actual.temperature_k, temperature, delta=2e-4)
                    self.assertAlmostEqual(actual.pressure_pa / at.pressure_pa, 1.0, delta=1e-6)

    def test_maxwell_relation_with_centered_pressure_and_temperature_differences(self):
        a = self.state()
        dp, dt = 5.0, 0.002
        low = self.state(pressure=self.p - dp)
        high = self.state(pressure=self.p + dp)
        numerical_ds_dp = (high.entropy_j_kg_k - low.entropy_j_kg_k) / (2 * dp)
        low = self.state(self.t - dt)
        high = self.state(self.t + dt)
        numerical_dv_dt = (high.specific_volume_m3_kg - low.specific_volume_m3_kg) / (2 * dt)
        self.assertAlmostEqual(numerical_ds_dp / a.ds_dp_at_t_j_kg_k_pa, 1, places=8)
        self.assertAlmostEqual(-numerical_dv_dt / a.ds_dp_at_t_j_kg_k_pa, 1, places=8)

    def test_heat_capacities_and_cp_slope_with_centered_differences(self):
        a = self.state()
        dt = 0.01
        tv = lambda t: complete_frozen_gas_state(
            self.mixture, input_pair="TD", temperature_k=t, density_kg_m3=a.density_kg_m3
        )
        low, high = tv(self.t - dt), tv(self.t + dt)
        for actual, expected in (
            ((high.internal_energy_j_kg - low.internal_energy_j_kg) / (2 * dt), a.cv_j_kg_k),
            ((high.enthalpy_j_kg - low.enthalpy_j_kg) / (2 * dt), a.cp_j_kg_k),
            ((high.cp_j_kg_k - low.cp_j_kg_k) / (2 * dt), a.dcp_dt_j_kg_k2),
            ((high.entropy_j_kg_k - low.entropy_j_kg_k) / (2 * dt), a.ds_dt_at_rho_j_kg_k2),
            ((high.pressure_pa - low.pressure_pa) / (2 * dt), a.dp_dt_at_rho_pa_k),
        ):
            with self.subTest(expected=expected):
                self.assertAlmostEqual(actual / expected, 1.0, places=7)

    def test_speed_of_sound_and_fundamental_derivative_along_isentrope(self):
        a = self.state()
        drho = 1e-4 * a.density_kg_m3
        ds = lambda rho: complete_frozen_gas_state(
            self.mixture,
            input_pair="DS",
            density_kg_m3=rho,
            entropy_j_kg_k=a.entropy_j_kg_k,
        )
        low, high = ds(a.density_kg_m3 - drho), ds(a.density_kg_m3 + drho)
        dpdrho = (high.pressure_pa - low.pressure_pa) / (2 * drho)
        dadrho = (high.speed_of_sound_m_s - low.speed_of_sound_m_s) / (2 * drho)
        self.assertAlmostEqual(sqrt(dpdrho) / a.speed_of_sound_m_s, 1.0, places=7)
        self.assertAlmostEqual(
            1 + a.density_kg_m3 * dadrho / a.speed_of_sound_m_s, a.fundamental_derivative, places=7
        )
        self.assertAlmostEqual(
            a.isentropic_compressibility_1_pa, 1 / (a.density_kg_m3 * a.speed_of_sound_m_s**2)
        )

    def test_mass_basis_and_aliases_resolve_to_one_composition(self):
        m = Mixture.from_fractions({"N2": 0.3, "n2": 0.5, "CO2": 0.20000000001})
        self.assertEqual(len(m.components), 2)
        w = Mixture.from_fractions(
            {item.species.key: item.mass_fraction for item in m.components},
            basis="mass",
        )
        for old, new in zip(m.components, w.components, strict=True):
            self.assertAlmostEqual(new.mole_fraction, old.mole_fraction)
        self.assertAlmostEqual(w.properties(900).enthalpy_j_kg, m.properties(900).enthalpy_j_kg)

    def test_invalid_input_pairs_and_numerical_domains_are_typed(self):
        for arguments, code in (
            ({"input_pair": "XX", "temperature_k": 300, "pressure_pa": 100000}, "invalid_input"),
            ({"temperature_k": 300.0, "pressure_pa": 1e5, "density_kg_m3": 1}, "invalid_input"),
            ({"temperature_k": float("nan"), "pressure_pa": 1e5}, "physical_domain"),
            ({"temperature_k": 300.0, "pressure_pa": 0}, "physical_domain"),
            (
                {"input_pair": "PH", "pressure_pa": 1e5, "enthalpy_j_kg": 1e10},
                "frozen_state_not_bracketed",
            ),
            (
                {
                    "input_pair": "HS",
                    "enthalpy_j_kg": self.state().enthalpy_j_kg,
                    "entropy_j_kg_k": -1e12,
                },
                "physical_domain",
            ),
        ):
            with self.subTest(arguments=arguments), self.assertRaises(DomainError) as caught:
                complete_frozen_gas_state(self.mixture, **arguments)
            self.assertEqual(caught.exception.code, code)

    def test_pure_nitrogen_matches_nasa_polynomial_and_ideal_equation_of_state(self):
        species = get_species("N2").properties(self.t)
        a = complete_frozen_gas_state(
            Mixture.from_fractions({"N2": 1.0}),
            pressure_pa=self.p,
            temperature_k=self.t,
        )
        self.assertAlmostEqual(a.cp_j_kg_k, species.cp_j_kg_k)
        self.assertAlmostEqual(a.enthalpy_j_kg, species.enthalpy_j_kg)
        self.assertAlmostEqual(a.pressure_pa, a.density_kg_m3 * a.gas_constant_j_kg_k * self.t)
        self.assertAlmostEqual(a.gamma, species.gamma)


class FrozenProcessTests(unittest.TestCase):
    def setUp(self):
        self.gas = Mixture.from_fractions({"N2": 0.7, "CO2": 0.3})

    def test_reversible_pressure_changes_close_entropy_and_reverse(self):
        forward = calculate_frozen_gas_process(
            self.gas,
            inlet_temperature_k=850,
            inlet_pressure_pa=1e5,
            outlet_pressure_pa=6e5,
        )
        reverse = calculate_frozen_gas_process(
            self.gas,
            inlet_temperature_k=forward.outlet.temperature_k,
            inlet_pressure_pa=6e5,
            outlet_pressure_pa=1e5,
        )
        self.assertEqual(forward.process, "compression")
        self.assertEqual(reverse.process, "expansion")
        self.assertAlmostEqual(forward.entropy_generation_j_kg_k, 0, places=7)
        self.assertAlmostEqual(reverse.outlet.temperature_k, 850, places=6)
        self.assertAlmostEqual(
            forward.specific_work_input_j_kg + reverse.specific_work_input_j_kg, 0, places=6
        )

    def test_irreversible_efficiency_matches_work_definition_in_both_directions(self):
        for inlet_p, outlet_p in ((1e5, 5e5), (5e5, 1e5)):
            with self.subTest(inlet_p=inlet_p):
                result = calculate_frozen_gas_process(
                    self.gas,
                    inlet_temperature_k=1000,
                    inlet_pressure_pa=inlet_p,
                    outlet_pressure_pa=outlet_p,
                    efficiency=0.77,
                )
                ideal_work = result.isentropic_outlet.enthalpy_j_kg - result.inlet.enthalpy_j_kg
                expected = ideal_work / 0.77 if outlet_p > inlet_p else ideal_work * 0.77
                self.assertAlmostEqual(result.specific_work_input_j_kg, expected, places=5)
                self.assertGreater(result.entropy_generation_j_kg_k, 0)

    def test_frozen_api_state_and_process_return_si_metadata(self):
        composition = {"N2": 1.0}
        result = dispatch_calculation(
            "/api/v1/frozen-gas-state",
            {
                "composition": composition,
                "temperature_k": 950.0,
                "pressure_pa": 2e5,
            },
        )
        self.assertEqual(result["chemical_potentials"][0]["species"], "N2")
        self.assertEqual(
            calculation_metadata("/api/v1/frozen-gas-state")["units"]["chemical_potential_j_mol"],
            "J/mol",
        )
        process = dispatch_calculation(
            "/api/v1/frozen-gas-process",
            {
                "composition": composition,
                "inlet_temperature_k": 950,
                "inlet_pressure_pa": 2e5,
                "outlet_pressure_pa": 1e5,
            },
        )
        self.assertEqual(process["process"], "expansion")
        self.assertLess(process["specific_work_input_j_kg"], 0)
        with self.assertRaises(InputError):
            dispatch_calculation(
                "/api/v1/frozen-gas-state", {"temperature_k": 950, "pressure_pa": 2e5}
            )

    def test_variable_cp_polytropic_first_law_and_path_agree_with_reference_quadrature(self):
        result = calculate_polytropic_process(
            inlet_pressure_pa=1e5,
            outlet_pressure_pa=7e5,
            inlet_temperature_k=850,
            exponent=1.42,
            point_count=401,
            mixture=self.gas,
        )
        # The work can be obtained independently from integration of p dv.
        from itertools import pairwise

        integral = fsum(
            0.5
            * (a.pressure_pa + b.pressure_pa)
            * (b.specific_volume_m3_kg - a.specific_volume_m3_kg)
            for a, b in pairwise(result.path)
        )
        self.assertAlmostEqual(integral / result.boundary_work_by_gas_j_kg, 1.0, delta=2e-5)
        self.assertAlmostEqual(
            result.heat_into_gas_j_kg - result.boundary_work_by_gas_j_kg,
            result.internal_energy_change_j_kg,
            places=6,
        )
        a = self.gas.properties(result.inlet_temperature_k, pressure_pa=result.inlet_pressure_pa)
        b = self.gas.properties(result.outlet_temperature_k, pressure_pa=result.outlet_pressure_pa)
        self.assertAlmostEqual(
            result.enthalpy_change_j_kg / (b.enthalpy_j_kg - a.enthalpy_j_kg), 1.0, places=7
        )
        self.assertAlmostEqual(
            result.entropy_change_j_kg_k, b.entropy_j_kg_k - a.entropy_j_kg_k, places=4
        )
        self.assertAlmostEqual(result.path[-1].entropy_change_j_kg_k, result.entropy_change_j_kg_k)

    def test_integrated_nasa_intervals_reverse_and_retain_near_zero_caloric_difference(self):
        h, s = self.gas.reference_changes(850.0, 490.0)
        h_rev, s_rev = self.gas.reference_changes(1340.0, -490.0)
        self.assertAlmostEqual(h + h_rev, 0, places=8)
        self.assertAlmostEqual(s + s_rev, 0, places=10)
        tiny = 1.0e-12
        cp = self.gas.properties(1450.0).cp_j_kg_k
        dh, ds = self.gas.reference_changes(1450.0, tiny)
        self.assertAlmostEqual(dh / tiny, cp, places=9)
        self.assertAlmostEqual(ds / tiny, cp / 1450.0, places=12)

    def test_polytropic_work_is_continuous_on_both_sides_of_n_equal_one(self):
        options = {
            "inlet_pressure_pa": 1e5,
            "outlet_pressure_pa": 5e5,
            "inlet_temperature_k": 900,
            "mixture": self.gas,
        }
        exact = calculate_polytropic_process(**options, exponent=1.0)
        for n in (1 - 1e-12, 1 + 1e-12):
            with self.subTest(n=n):
                limit = calculate_polytropic_process(**options, exponent=n)
                self.assertAlmostEqual(
                    limit.boundary_work_by_gas_j_kg / exact.boundary_work_by_gas_j_kg,
                    1.0,
                    places=10,
                )
                self.assertNotEqual(limit.internal_energy_change_j_kg, 0)
        self.assertEqual(exact.internal_energy_change_j_kg, 0)
        self.assertEqual(exact.heat_into_gas_j_kg, exact.boundary_work_by_gas_j_kg)

    def test_stagnation_preserves_entropy_and_energy_including_zero_mach(self):
        p, t = 120_000.0, 1100.0
        for mach in (0.0, 1.8):
            with self.subTest(mach=mach):
                answer = calculate_stagnation_state(
                    mach=mach,
                    static_pressure_pa=p,
                    static_temperature_k=t,
                    mixture=self.gas,
                )
                s_in = self.gas.properties(t, pressure_pa=p).entropy_j_kg_k
                s_out = self.gas.properties(
                    answer.stagnation_temperature_k,
                    pressure_pa=answer.stagnation_pressure_pa,
                ).entropy_j_kg_k
                self.assertAlmostEqual(s_in, s_out, places=7)
                self.assertAlmostEqual(
                    answer.stagnation_enthalpy_j_kg - answer.static_enthalpy_j_kg,
                    answer.velocity_m_s**2 / 2,
                    places=5,
                )
                if mach == 0:
                    self.assertEqual(answer.stagnation_temperature_k, t)
                    self.assertEqual(answer.stagnation_pressure_pa, p)
        legacy = calculate_stagnation_state(mach=0.0, static_pressure_pa=p, static_temperature_k=t)
        self.assertEqual(legacy.dynamic_pressure_pa, 0.0)

    def test_legacy_pressure_work_remains_resolved_one_ulp_from_equal_pressures(self):
        p = 2.5e5
        result = calculate_isentropic_process(
            inlet_pressure_pa=p,
            outlet_pressure_pa=nextafter(p, float("inf")),
            inlet_temperature_k=500.0,
        )
        self.assertGreater(result.specific_work_j_kg, 0.0)
        self.assertAlmostEqual(result.entropy_change_j_kg_k, 0.0, places=12)

    def test_existing_thermal_api_endpoints_accept_variable_cp_composition(self):
        payload = {
            "composition": {"N2": 0.7, "CO2": 0.3},
            "inlet_temperature_k": 950,
            "inlet_pressure_pa": 1e5,
            "outlet_pressure_pa": 8e5,
        }
        process = dispatch_calculation("/api/v1/thermo-process", payload)
        exact = dispatch_calculation("/api/v1/frozen-gas-process", payload)
        self.assertEqual(process["actual_outlet_temperature_k"], exact["outlet"]["temperature_k"])
        poly = dispatch_calculation("/api/v1/polytropic", payload | {"exponent": 1.4})
        self.assertNotAlmostEqual(poly["heat_into_gas_j_kg"], 0.0)
        at_rest = dispatch_calculation(
            "/api/v1/stagnation",
            {
                "composition": payload["composition"],
                "mach": 0.0,
                "static_pressure_pa": 1e5,
                "static_temperature_k": 950,
            },
        )
        self.assertEqual(at_rest["stagnation_temperature_k"], 950.0)
