"""Independent chemical and differential checks on local ideal-gas equilibrium."""

import os
import random
import unittest
from dataclasses import replace
from fractions import Fraction
from itertools import combinations
from math import exp, fsum, log, sqrt

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.thermochemistry import (
    UNIVERSAL_GAS_CONSTANT_J_MOL_K,
    CeaEquilibriumProvider,
    CeaSubprocessAdapter,
    EquilibriumProblem,
    LocalEquilibriumProvider,
    get_species,
)
from rocket_propulsion.thermochemistry.starting_mixtures import (
    Formulas,
    LinearStart,
    Mixtures,
    integer_inverse,
)

R = UNIVERSAL_GAS_CONSTANT_J_MOL_K
P_REF = 100_000.0


def _g_standard(species, temperature):
    properties = get_species(species).properties(temperature)
    return properties.enthalpy_molar_j_mol - temperature * properties.entropy_molar_j_mol_k


def _fractions(result):
    return {item.species: item.mole_fraction for item in result.species}


class GibbsAnalyticTests(unittest.TestCase):
    def setUp(self):
        self.provider = LocalEquilibriumProvider()

    def test_diatomic_dissociation_matches_closed_form_tp_including_tiny_traces(self):
        for temp in (200.0, 298.15, 800.0, 2500.0, 4000.0, 6000.0):
            for pressure in (1.0e-9, 100_000.0, 1.0e9):
                with self.subTest(temp=temp, pressure=pressure):
                    k = exp(-(2 * _g_standard("H", temp) - _g_standard("H2", temp)) / (R * temp))
                    q = k * P_REF / pressure
                    expected = 2.0 / (1.0 + sqrt(1.0 + 4.0 / q))
                    result = self.provider.solve(
                        EquilibriumProblem.tp(
                            {"H2": 1.0},
                            temperature_k=temp,
                            pressure_pa=pressure,
                        )
                    )
                    self.assertAlmostEqual(_fractions(result)["H"] / expected, 1.0, places=9)
                    self.assertLess(result.optimality.chemical_stationarity_rt, 1e-10)

    def test_diatomic_dissociation_matches_closed_form_tv(self):
        for temperature, volume in ((450.0, 0.01), (3400, 0.2), (5600, 2e5)):
            with self.subTest(temperature=temperature, volume=volume):
                k = exp(
                    -(2 * _g_standard("H", temperature) - _g_standard("H2", temperature))
                    / (R * temperature)
                )
                c = k * P_REF * volume / (R * temperature)
                # n_H² = c*(N_atoms - n_H)/2 for a two-mole atom inventory.
                expected = 4.0 * c / (c + sqrt(c) * sqrt(c + 16.0))
                result = self.provider.solve(
                    EquilibriumProblem.tv(
                        {"H2": 1.0},
                        temperature_k=temperature,
                        volume_m3=volume,
                    )
                )
                actual = next(item.moles for item in result.species if item.species == "H")
                self.assertAlmostEqual(actual / expected, 1.0, places=9)
                self.assertLess(result.residuals.volume_relative, 1.0e-10)
                self.assertEqual(result.convergence.pressure_iterations, 0)

    def test_affinity_and_gibbs_minimum_against_feasible_displacements(self):
        temperature, pressure = 4000.0, P_REF
        result = self.provider.solve(
            EquilibriumProblem.tp(
                {"H2": 1.0},
                temperature_k=temperature,
                pressure_pa=pressure,
            )
        )
        by_key = {item.species: item.moles for item in result.species}
        standard = {key: _g_standard(key, temperature) for key in by_key}

        def gibbs(h_atoms):
            amounts = {"H": h_atoms, "H2": 1 - h_atoms / 2}
            total = fsum(amounts.values())
            return fsum(
                n * (standard[key] + R * temperature * log(n / total)) for key, n in amounts.items()
            )

        total = result.total_moles
        mu_h = standard["H"] + R * temperature * log(by_key["H"] / total)
        mu_h2 = standard["H2"] + R * temperature * log(by_key["H2"] / total)
        self.assertLess(abs((2 * mu_h - mu_h2) / (R * temperature)), 1.0e-10)
        self.assertAlmostEqual(result.gibbs_energy_j / gibbs(by_key["H"]), 1.0, places=11)
        for shift in (-0.08, -0.005, 0.005, 0.08):
            self.assertLess(result.gibbs_energy_j, gibbs(by_key["H"] + shift))

    def test_structural_zero_does_not_replace_physical_trace(self):
        constrained = self.provider.solve(
            EquilibriumProblem.tp(
                {"H2O": 1.0},
                temperature_k=300.0,
                pressure_pa=P_REF,
                candidate_species=("H2O", "H2", "h2"),
            )
        )
        self.assertEqual(_fractions(constrained), {"H2O": 1.0})
        self.assertEqual(constrained.optimality.structurally_excluded_species, ("H2",))
        unconstrained = self.provider.solve(
            EquilibriumProblem.tp(
                {"H2O": 1.0},
                temperature_k=300.0,
                pressure_pa=P_REF,
            )
        )
        self.assertGreater(_fractions(unconstrained)["H2"], 0.0)
        self.assertLess(_fractions(unconstrained)["H2"], 1e-20)

    def test_combined_element_span_can_still_be_infeasible(self):
        for candidates in (("OH",), ("OH", "O2")):
            with self.subTest(candidates=candidates):
                with self.assertRaises(DomainError) as caught:
                    self.provider.solve(
                        EquilibriumProblem.tp(
                            {"H2O": 1.0},
                            temperature_k=650.0,
                            pressure_pa=P_REF,
                            candidate_species=candidates,
                        )
                    )
                self.assertEqual(caught.exception.code, "equilibrium_infeasible_elements")

    def test_disconnected_and_rich_element_blocks_preserve_inventory(self):
        result = self.provider.solve(
            EquilibriumProblem.tp(
                {"N2": 1e-18, "CO2": 0.9, "CH4": 0.1, "H2O": 0.5},
                pressure_pa=2e5,
                temperature_k=240.0,
                candidate_species=("H2", "O2", "H2O", "OH", "H", "O", "N2", "CO", "CO2", "CH4"),
            )
        )
        nitrogen = next(item for item in result.species if item.species == "N2")
        self.assertAlmostEqual(nitrogen.moles / 1e-18, 1.0, places=9)
        self.assertLess(result.residuals.maximum_element_relative, 5.0e-10)
        self.assertLess(result.optimality.chemical_stationarity_rt, 1.0e-10)


def _determinant(matrix):
    """Expansion along the first row, in exact fractions."""
    if not matrix:
        return Fraction(1)
    return sum(((-1) ** j * value * _determinant([row[:j] + row[j + 1:] for row in matrix[1:]])
                for j, value in enumerate(matrix[0]) if value), Fraction(0))


class GibbsBasisTests(unittest.TestCase):
    """Bases of the element balance against determinants."""

    def test_integer_inverse(self):
        source = random.Random(8)
        for size in (1, 2, 3, 4, 5):
            for _ in range(60):
                matrix = [[source.choice((0, 0, 1, 1, 2, 3, -1, 7)) for _ in range(size)] for _ in range(size)]
                determinant, result = _determinant(matrix), integer_inverse(matrix)
                if determinant == 0:
                    self.assertIsNone(result)
                    continue
                denominator, numerators = result
                self.assertGreater(denominator, 0)
                for i in range(size):
                    for j in range(size):
                        product = sum(matrix[i][k] * numerators[k][j] for k in range(size))
                        self.assertEqual(product, denominator * (i == j))

    def test_every_feasible_basis_is_found(self):
        # C, H, N and O; the formula of one fuel is not a whole number.
        columns = tuple(tuple(map(Fraction, column)) for column in (
            (1, 0, 0, 1), (1, 0, 0, 2), (0, 2, 0, 1), (0, 2, 0, 0), (0, 0, 2, 0), (0, 0, 1, 1), (0, 0, 0, 2),
            (1, "39/20", 0, 0), (0, 3, 1, 0), (1, 1, 1, 0)))
        inventory = tuple(map(Fraction, ("1/3", "6/5", 1, "4/7")))
        formulas = Formulas(columns)
        self.assertEqual(formulas.independent, (0, 1, 2, 3))
        expected = {}
        for indices in combinations(range(len(columns)), 4):
            matrix = [[columns[j][i] for j in indices] for i in range(4)]
            determinant = _determinant(matrix)
            if determinant:
                expected[indices] = tuple(
                    _determinant([row[:k] + [inventory[i]] + row[k + 1:] for i, row in enumerate(matrix)]) / determinant
                    for k in range(4))
        self.assertEqual([basis.indices for basis in formulas.bases], list(expected))
        mixtures = Mixtures(formulas, inventory)
        vertices, support = mixtures.corners, mixtures.possible
        feasible = {indices: amounts for indices, amounts in expected.items() if min(amounts) >= 0}
        self.assertEqual([vertex.basis.indices for vertex in vertices], list(feasible))
        for vertex in vertices:
            amounts = feasible[vertex.basis.indices]
            self.assertEqual(vertex.amounts, tuple(map(float, amounts)))
            for column, coordinates in zip(columns, vertex.basis.coordinates, strict=True):
                for i in range(4):
                    rebuilt = sum(columns[j][i] * Fraction(c) for j, c in zip(vertex.basis.indices, coordinates, strict=True))
                    self.assertAlmostEqual(float(rebuilt), float(column[i]), places=14)
        self.assertEqual(set(support), {i for indices, amounts in feasible.items()
                                        for i, amount in zip(indices, amounts, strict=True) if amount})

    def test_the_simplex_method_finds_the_corner_of_least_energy(self):
        # Species of random formulas over one to four elements, with one of nothing else for each element.
        source = random.Random(26)
        for _ in range(300):
            elements = source.randint(1, 4)
            columns = [tuple(Fraction(source.choice((1, 2, 2, 4)) if i == element else 0) for i in range(elements)) for element in range(elements)]
            while len(columns) < elements + 6:
                column = tuple(Fraction(source.choice((0, 0, 1, 1, 2, 3))) for _ in range(elements))
                if any(column):
                    columns.append(column)
            source.shuffle(columns)
            mixtures = Mixtures(Formulas(tuple(columns)), tuple(Fraction(source.randint(1, 40), source.randint(1, 40)) for _ in range(elements)))
            self.assertEqual(mixtures.possible, tuple(range(len(columns))))
            self.assertEqual(mixtures.possible, tuple(sorted({index for corner in mixtures.corners for index in corner.present})))
            start = mixtures.linear_start()
            for _ in range(4):  # each solution begins with the last one
                costs = [source.uniform(-30.0, 30.0) for _ in columns]

                def energy(corner, costs=costs):
                    return sum(costs[index] * amount for index, amount in zip(corner.basis.indices, corner.amounts, strict=True))

                least = min(map(energy, mixtures.corners))
                found = mixtures.of(mixtures.formulas.basis(start.solve(costs)))
                self.assertAlmostEqual(energy(found), least, delta=1e-9 * sum(map(abs, costs)) * max(found.amounts))

    def test_a_start_that_fails_leads_to_the_other_corners(self):
        columns = tuple(tuple(map(Fraction, column)) for column in ((2, 0), (0, 2), (2, 1), (1, 1), (1, 0), (0, 1)))
        mixtures = Mixtures(Formulas(columns), (Fraction(2), Fraction(1)))
        base = (0.0, 0.0, 9.0, 3.0, -20.0, -20.0)
        in_order = sorted(mixtures.corners, key=lambda corner: corner.energy(base, True))
        self.assertEqual(list(mixtures.starts(base, True, None)), in_order)
        with_simplex = list(mixtures.starts(base, True, mixtures.linear_start()))
        self.assertEqual(with_simplex[0].present, (2,))
        self.assertEqual(len(with_simplex), len(in_order))
        self.assertEqual({id(corner) for corner in with_simplex}, {id(corner) for corner in in_order})

        class Lost(LinearStart):
            def solve(self, costs):
                return None

        self.assertEqual(list(mixtures.starts(base, True, Lost([[1.0]], (0,)))), in_order)

    def test_without_pure_species_every_corner_is_looked_at(self):
        # Carbon with one or two oxygen atoms: at two oxygen atoms for each carbon only carbon dioxide is left.
        columns = tuple(tuple(map(Fraction, column)) for column in ((1, 1), (1, 2)))
        formulas = Formulas(columns)
        self.assertIsNone(formulas.pure)
        self.assertEqual(Mixtures(formulas, (Fraction(1), Fraction(2))).possible, (1,))
        self.assertEqual(Mixtures(formulas, (Fraction(1), Fraction(3, 2))).possible, (0, 1))
        self.assertEqual(Mixtures(formulas, (Fraction(1), Fraction(3))).possible, ())


class GibbsClosureTests(unittest.TestCase):
    def setUp(self):
        self.provider = LocalEquilibriumProvider()

    def test_low_temperature_hp_and_uv_close_nitrogen_energy(self):
        for mode in ("HP", "UV"):
            for temp in (240.0, 400.0, 1200.0):
                with self.subTest(mode=mode, temp=temp):
                    volume = R * temp * 2 / P_REF
                    problem = (
                        EquilibriumProblem.hp(
                            {"N2": 2}, pressure_pa=P_REF, reactant_temperature_k=temp
                        )
                        if mode == "HP"
                        else EquilibriumProblem.uv(
                            {"N2": 2}, volume_m3=volume, reactant_temperature_k=temp
                        )
                    )
                    actual = self.provider.solve(problem)
                    self.assertAlmostEqual(actual.temperature_k, temp, places=6)
                    self.assertLess(actual.residuals.energy_relative, 5.0e-10)
                    self.assertEqual(actual.convergence.pressure_iterations, 0)

    def test_energy_and_entropy_inverse_accept_exact_temperature_endpoints(self):
        for scale in (1.0e-18, 1.0, 1.0e18):
            for t in (200.0, 6000.0):
                composition = {"N2": scale}
                bound = self.provider.solve(
                    EquilibriumProblem.tp(
                        composition,
                        temperature_k=t,
                        pressure_pa=2.0e5,
                    )
                )
                problems = (
                    EquilibriumProblem.hp(
                        composition, pressure_pa=bound.pressure_pa,
                        target_enthalpy_j=bound.enthalpy_j,
                    ),
                    EquilibriumProblem.uv(
                        composition, volume_m3=bound.volume_m3,
                        target_internal_energy_j=bound.internal_energy_j,
                    ),
                    EquilibriumProblem.sp(
                        composition,
                        pressure_pa=bound.pressure_pa,
                        target_entropy_j_k=bound.entropy_j_k,
                    ),
                    EquilibriumProblem.sv(
                        composition, volume_m3=bound.volume_m3, target_entropy_j_k=bound.entropy_j_k
                    ),
                )
                for problem in problems:
                    with self.subTest(scale=scale, t=t, mode=problem.problem_type):
                        state = self.provider.solve(problem)
                        self.assertEqual(state.temperature_k, t)
                        self.assertEqual(state.convergence.temperature_iterations, 0)
                        self.assertLess(state.convergence.maximum_residual, 5e-10)

    def test_assigned_entropies_and_energies_round_trip_reactive_state(self):
        composition = {"O2": 1.0, "N2": 0.4}
        assigned = self.provider.solve(
            EquilibriumProblem.tp(
                composition,
                temperature_k=4200.0,
                pressure_pa=1.7e5,
            )
        )
        for problem in (
            EquilibriumProblem.hp(
                composition, pressure_pa=assigned.pressure_pa, target_enthalpy_j=assigned.enthalpy_j
            ),
            EquilibriumProblem.uv(
                composition,
                volume_m3=assigned.volume_m3,
                target_internal_energy_j=assigned.internal_energy_j,
            ),
            EquilibriumProblem.sp(
                composition,
                pressure_pa=assigned.pressure_pa,
                target_entropy_j_k=assigned.entropy_j_k,
            ),
            EquilibriumProblem.sv(
                composition, volume_m3=assigned.volume_m3, target_entropy_j_k=assigned.entropy_j_k
            ),
        ):
            with self.subTest(mode=problem.problem_type):
                solved = self.provider.solve(problem)
                self.assertAlmostEqual(solved.temperature_k, 4200.0, places=5)
                self.assertAlmostEqual(solved.pressure_pa / assigned.pressure_pa, 1.0, places=9)
                self.assertLess(solved.convergence.maximum_residual, 5e-10)

    def test_equilibrium_analytic_cp_and_cv_match_isolated_finite_differences(self):
        composition = {"O2": 1.0}
        temperature, pressure, step = 4200.0, 80_000.0, 0.02
        reference = self.provider.solve(
            EquilibriumProblem.tp(
                composition,
                temperature_k=temperature,
                pressure_pa=pressure,
            )
        )
        for mode in ("TP", "TV"):
            with self.subTest(mode=mode):
                solve = (
                    (
                        lambda t: self.provider.solve(
                            EquilibriumProblem.tp(
                                composition,
                                temperature_k=t,
                                pressure_pa=pressure,
                            )
                        )
                    )
                    if mode == "TP"
                    else (
                        lambda t: self.provider.solve(
                            EquilibriumProblem.tv(
                                composition,
                                temperature_k=t,
                                volume_m3=reference.volume_m3,
                            )
                        )
                    )
                )
                lo, hi = solve(temperature - step), solve(temperature + step)
                energy = "enthalpy_j" if mode == "TP" else "internal_energy_j"
                difference = (getattr(hi, energy) - getattr(lo, energy)) / (
                    2 * step * reference.total_mass_kg
                )
                if mode == "TP":
                    cap, frozen = (
                        reference.thermal_response.cp_equilibrium_j_kg_k,
                        reference.cp_j_kg_k,
                    )
                else:
                    cap, frozen = (
                        reference.thermal_response.cv_equilibrium_j_kg_k,
                        reference.cv_j_kg_k,
                    )
                self.assertGreater(cap, frozen)
                self.assertAlmostEqual(cap / difference, 1.0, places=7)
                self.assertAlmostEqual(
                    (hi.entropy_j_k - lo.entropy_j_k)
                    / (2 * step * reference.total_mass_kg)
                    * temperature
                    / cap,
                    1.0,
                    places=7,
                )

    def test_equilibrium_compressibilities_sound_and_joule_thomson_follow_definitions(self):
        composition = {"O2": 1.0}
        t, p, dp, dt = 4200.0, 2.0e5, 20.0, 0.01
        solve = self.provider.solve
        base = solve(EquilibriumProblem.tp(composition, temperature_k=t, pressure_pa=p))
        response = base.thermal_response
        lo, hi = (
            solve(EquilibriumProblem.tp(composition, temperature_k=t, pressure_pa=q))
            for q in (p - dp, p + dp)
        )
        k_t = -(hi.volume_m3 - lo.volume_m3) / (2 * dp * base.volume_m3)
        self.assertAlmostEqual(response.isothermal_compressibility_1_pa / k_t, 1.0, places=7)
        lo, hi = (
            solve(EquilibriumProblem.tp(composition, temperature_k=q, pressure_pa=p))
            for q in (t - dt, t + dt)
        )
        expansion = (hi.volume_m3 - lo.volume_m3) / (2 * dt * base.volume_m3)
        self.assertAlmostEqual(response.thermal_expansion_1_k / expansion, 1.0, places=7)
        lo, hi = (
            solve(
                EquilibriumProblem.sp(
                    composition, pressure_pa=q, target_entropy_j_k=base.entropy_j_k
                )
            )
            for q in (p - dp, p + dp)
        )
        speed = sqrt(2 * dp / (hi.total_mass_kg / hi.volume_m3 - lo.total_mass_kg / lo.volume_m3))
        self.assertAlmostEqual(response.speed_of_sound_m_s / speed, 1.0, places=7)
        lo, hi = (
            solve(
                EquilibriumProblem.hp(composition, pressure_pa=q, target_enthalpy_j=base.enthalpy_j)
            )
            for q in (p - dp, p + dp)
        )
        jt = (hi.temperature_k - lo.temperature_k) / (2 * dp)
        self.assertAlmostEqual(response.joule_thomson_k_pa / jt, 1.0, places=7)

    def test_inert_equilibrium_recovers_frozen_response(self):
        result = self.provider.solve(
            EquilibriumProblem.tp(
                {"N2": 1},
                pressure_pa=0.7e5,
                temperature_k=750.0,
            )
        )
        response = result.thermal_response
        self.assertAlmostEqual(response.cp_equilibrium_j_kg_k, result.cp_j_kg_k)
        self.assertAlmostEqual(response.cv_equilibrium_j_kg_k, result.cv_j_kg_k)
        self.assertAlmostEqual(response.isentropic_exponent, result.gamma)
        self.assertAlmostEqual(response.thermal_expansion_1_k, 1 / result.temperature_k)
        self.assertEqual(response.joule_thomson_k_pa, 0.0)

    def test_potentials_legendre_relations_and_mass_fractions(self):
        result = self.provider.solve(
            EquilibriumProblem.tv(
                {"N2": 0.7, "CO2": 0.3},
                temperature_k=1200,
                volume_m3=0.004,
            )
        )
        ts = result.temperature_k * result.entropy_j_k
        self.assertAlmostEqual(
            result.enthalpy_j - result.internal_energy_j,
            result.pressure_pa * result.volume_m3,
            places=8,
        )
        self.assertAlmostEqual(result.gibbs_energy_j + ts, result.enthalpy_j, places=7)
        self.assertAlmostEqual(result.helmholtz_energy_j + ts, result.internal_energy_j, places=7)
        self.assertAlmostEqual(sum(item.mass_fraction for item in result.species), 1.0)

    def test_scaling_atoms_and_volume_preserves_intensive_solution(self):
        for scale in (1.0e-22, 1.0e-10, 1.0, 1.0e12, 1.0e22):
            with self.subTest(scale=scale):
                actual = self.provider.solve(
                    EquilibriumProblem.tv(
                        {"N2": 0.75 * scale, "O2": 0.25 * scale},
                        temperature_k=3700,
                        volume_m3=0.04 * scale,
                    )
                )
                if scale == 1.0e-22:
                    reference = actual
                self.assertAlmostEqual(actual.pressure_pa / reference.pressure_pa, 1.0, places=9)
                for item in actual.species:
                    self.assertAlmostEqual(
                        item.mole_fraction, _fractions(reference)[item.species], places=9
                    )

    def test_seeded_trace_inventory_pressure_and_temperature_matrix(self):
        generator = random.Random(42177)
        species = ("H2", "O2", "H2O", "OH", "H", "O", "N2", "CO", "CO2", "CH4")
        for i in range(160):
            reactants = {
                key: 10 ** generator.uniform(-22, 12)
                for key in generator.sample(species, generator.randint(1, 5))
            }
            temperature = generator.uniform(200.0, 6000.0)
            pressure = 10 ** generator.uniform(-12, 9)
            if i % 4 == 0:
                temperature = 200.0
            with self.subTest(i=i):
                a = self.provider.solve(
                    EquilibriumProblem.tp(
                        reactants,
                        temperature_k=temperature,
                        pressure_pa=pressure,
                        candidate_species=species,
                    )
                )
                b = self.provider.solve(
                    EquilibriumProblem.tv(
                        reactants,
                        temperature_k=temperature,
                        volume_m3=a.volume_m3,
                        candidate_species=species,
                    )
                )
                self.assertAlmostEqual(a.pressure_pa / b.pressure_pa, 1.0, places=9)
                self.assertLess(b.convergence.maximum_residual, 5e-10)

    def test_invalid_volume_schema_temperature_and_energy_are_structured(self):
        base = EquilibriumProblem.uv({"N2": 1}, volume_m3=0.01)
        for problem, code in (
            (replace(base, volume_m3=float("nan")), "physical_domain"),
            (replace(base, target_internal_energy_j=float("inf")), "physical_domain"),
            (replace(base, target_internal_energy_j=1e15), "equilibrium_state_not_bracketed"),
            (replace(base, schema_version="9"), "unsupported_schema"),
            (
                EquilibriumProblem.tp({"N2": 1}, temperature_k=6010, pressure_pa=1e5),
                "equilibrium_temperature_domain",
            ),
        ):
            with self.subTest(code=code), self.assertRaises(DomainError) as caught:
                self.provider.solve(problem)
            self.assertEqual(caught.exception.code, code)

    def test_entropy_modes_dispatch_and_report_evidence(self):
        solve = LocalEquilibriumProvider().solve
        base = solve(EquilibriumProblem.tp({"N2": 1}, temperature_k=650, pressure_pa=2e5))
        payload = {
            "problem_type": "SP",
            "reactants": {"N2": 1},
            "pressure_pa": 2e5,
            "target_entropy_j_k": base.entropy_j_k,
        }
        report = dispatch_calculation("/api/v1/equilibrium", payload)
        self.assertAlmostEqual(report["temperature_k"], 650.0, places=6)
        self.assertLess(report["residuals"]["entropy_relative"], 5e-10)
        self.assertIn("chemical_stationarity_rt", report["optimality"])
        with self.assertRaises(InputError) as caught:
            dispatch_calculation("/api/v1/equilibrium", payload | {"provider": "cea"})
        self.assertEqual(caught.exception.code, "provider_not_supported_for_route")


@unittest.skipUnless(os.environ.get("RPLAB_CEA_EXECUTABLE"), "NASA CEA CLI is not configured.")
class GibbsExternalReferenceTests(unittest.TestCase):
    def test_dissociating_gas_pressure_and_volume_match_nasa_cea(self):
        local = LocalEquilibriumProvider()
        external = CeaEquilibriumProvider(CeaSubprocessAdapter.from_environment())
        for pressure, temperature in ((70_000.0, 4100.0), (300_000.0, 5100.0)):
            tp = EquilibriumProblem.tp(
                {"O2": 1.0},
                pressure_pa=pressure,
                temperature_k=temperature,
                candidate_species=("O2", "O"),
            )
            root = local.solve(tp)
            tv = EquilibriumProblem.tv(
                {"O2": 1.0},
                volume_m3=root.volume_m3,
                temperature_k=temperature,
                candidate_species=("O2", "O"),
            )
            for case in (tp, tv):
                with self.subTest(pressure=pressure, mode=case.problem_type):
                    computed, reference = local.solve(case), external.solve(case)
                    self.assertAlmostEqual(
                        computed.pressure_pa / reference.pressure_pa, 1.0, delta=0.001
                    )
                    self.assertAlmostEqual(
                        computed.enthalpy_j / reference.enthalpy_j, 1.0, delta=0.001
                    )
                    self.assertAlmostEqual(
                        _fractions(computed)["O"], _fractions(reference)["O"], delta=2e-4
                    )
                    self.assertAlmostEqual(
                        computed.thermal_response.cp_equilibrium_j_kg_k / reference.cp_j_kg_k,
                        1.0,
                        delta=0.002,
                    )
                    self.assertAlmostEqual(
                        computed.thermal_response.cv_equilibrium_j_kg_k / reference.cv_j_kg_k,
                        1.0,
                        delta=0.002,
                    )
                    self.assertAlmostEqual(
                        computed.thermal_response.isentropic_exponent / reference.gamma,
                        1.0,
                        delta=0.002,
                    )
