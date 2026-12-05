"""V&V for CEA cases with inline reactants or nonbundled gas species."""

import os
import unittest
from dataclasses import replace
from unittest.mock import patch

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.constants import NASA_GLENN_2002_GAS_CONSTANT_J_MOL_K
from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.thermochemistry import (
    CeaEquilibriumProblem,
    CeaEquilibriumProvider,
    CeaReactantAmount,
    CeaSpeciesDefinition,
    CeaSubprocessAdapter,
    get_species,
    render_cea_equilibrium_input,
)

P = 200_000.0
T = 750.0
R = NASA_GLENN_2002_GAS_CONSTANT_J_MOL_K
N2 = get_species("N2")
H = N2.properties(T).enthalpy_molar_j_mol
V = R * T / P
INLINE = CeaSpeciesDefinition(
    key="BatchN2",
    formula=(("N", 2.0),),
    molecular_mass_kg_mol=N2.molecular_mass_kg_mol,
)


def _inline_problem(kind="HP", *, enthalpy=H):
    return CeaEquilibriumProblem(
        problem_type=kind,
        reactants=(
            CeaReactantAmount(
                species=INLINE.key,
                moles=1.0,
                temperature_k=T,
                inline_formula=True,
                enthalpy_molar_j_mol=enthalpy,
            ),
        ),
        pressure_pa=P,
        temperature_k=T,
        volume_m3=V,
        candidate_species=("N2",),
        species_definitions=(INLINE,),
    )


def _inline_payload(kind="HP", *, enthalpy=H):
    return {
        "provider": "cea",
        "problem_type": kind,
        "reactants": [
            {
                "species": "BatchN2",
                "moles": 1.0,
                "temperature_k": T,
                "inline_formula": True,
            }
            | ({"enthalpy_molar_j_mol": enthalpy} if enthalpy is not None else {})
        ],
        "pressure_pa": P,
        "temperature_k": T,
        "volume_m3": V,
        "candidate_species": ["N2"],
        "species_definitions": {
            "BatchN2": {"formula": {"N": 2}, "molecular_mass_kg_mol": N2.molecular_mass_kg_mol}
        },
    }


class CeaCustomDeckTests(unittest.TestCase):
    def test_inline_hp_writes_formula_and_enthalpy_in_joules_per_mole(self):
        deck = render_cea_equilibrium_input(_inline_problem())
        self.assertIn("name = BatchN2 N 2 moles=1 t,k=750", deck)
        self.assertIn(f"h,j/mol={H:.12g}", deck)
        self.assertIn("only N2", deck)

    def test_inline_uv_converts_enthalpy_to_internal_energy_and_density(self):
        deck = render_cea_equilibrium_input(_inline_problem("UV"))
        self.assertIn(f"u,j/mol={H - R * T:.12g}", deck)
        self.assertIn(f"rho,kg/m**3={N2.molecular_mass_kg_mol / V:.12g}", deck)
        self.assertIn(f"u/r={(H - R * T) / N2.molecular_mass_kg_mol / (1000 * R):.12g}", deck)

    def test_assigned_temperature_modes_accept_inline_formula_without_energy(self):
        for mode in ("TP", "TV"):
            with self.subTest(mode=mode):
                deck = render_cea_equilibrium_input(_inline_problem(mode, enthalpy=None))
                self.assertIn("name = BatchN2 N 2 moles=1", deck)
                self.assertNotIn(",j/mol=", deck)

    def test_rejects_inline_energy_in_inapplicable_or_incomplete_cases(self):
        for problem in (_inline_problem("TP"), _inline_problem("HP", enthalpy=None)):
            with self.subTest(mode=problem.problem_type), self.assertRaises(InputError) as caught:
                render_cea_equilibrium_input(problem)
            self.assertEqual(caught.exception.field, "enthalpy_molar_j_mol")

    def test_preserves_cea_library_case_for_unbundled_species(self):
        argon = CeaSpeciesDefinition(
            key="Ar",
            formula=(("AR", 1),),
            molecular_mass_kg_mol=0.039948,
        )
        problem = replace(
            _inline_problem("TP", enthalpy=None),
            reactants=(CeaReactantAmount(species="ar", moles=1.0),),
            candidate_species=("ar",),
            species_definitions=(argon,),
        )
        deck = render_cea_equilibrium_input(problem)
        self.assertIn("name = Ar moles=1", deck)
        self.assertIn("only Ar", deck)
        self.assertEqual(argon.formula, (("Ar", 1),))

    def test_individual_inlet_temperatures_and_total_energy_override(self):
        problem = replace(
            _inline_problem(),
            reactants=(
                CeaReactantAmount(species="N2", moles=0.2, temperature_k=400.0),
                CeaReactantAmount(species="O2", moles=0.8, temperature_k=1100.0),
            ),
            candidate_species=("N2", "O2"),
            target_enthalpy_j=0.0,
        )
        deck = render_cea_equilibrium_input(problem)
        self.assertIn("name = N2 moles=0.2 t,k=400", deck)
        self.assertIn("name = O2 moles=0.8 t,k=1100", deck)
        self.assertIn("h/r=0", deck)

    def test_narrow_product_pool_composes_inlet_energy_and_element_amounts(self):
        reactants = (
            CeaReactantAmount(species="N2", moles=0.25, temperature_k=450.0),
            CeaReactantAmount(
                species="BatchN2", moles=0.75, temperature_k=1050.0, enthalpy_molar_j_mol=24_000.0
            ),
        )
        problem = replace(_inline_problem(), reactants=reactants)
        enthalpy = 0.25 * N2.properties(450.0).enthalpy_molar_j_mol + 0.75 * 24_000.0
        for kind, symbol, target in (
            ("HP", "h", enthalpy),
            ("UV", "u", enthalpy - R * 900.0),
        ):
            with self.subTest(kind=kind):
                deck = render_cea_equilibrium_input(replace(problem, problem_type=kind))
                self.assertEqual(deck.count("name = "), 1)
                self.assertIn("N 2 moles=1 t,k=900", deck)
                self.assertIn(f"{symbol},j/mol={target:.12g}", deck)

    def test_rejects_invalid_or_duplicate_gas_definitions(self):
        for overrides in (
            {"key": "Batch\nend"},
            {"key": "n2"},
            {"formula": ()},
            {"formula": (("N", 1), ("n", 1))},
            {"formula": (("N", -1),)},
            {"molecular_mass_kg_mol": 0.0},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(DomainError):
                replace(INLINE, **overrides)
        with self.assertRaises(InputError):
            replace(_inline_problem(), species_definitions=(INLINE, replace(INLINE, key="batchn2")))

    def test_cea_api_validates_structured_input_before_subprocess(self):
        payload = _inline_payload()
        for change, field in (
            ({"provider": "local"}, "provider"),
            ({"reactants": [{"species": "BatchN2", "moles": 0}]}, "moles"),
            (
                {"reactants": [{"species": "BatchN2", "moles": 1, "inline_formula": "yes"}]},
                "inline_formula",
            ),
            ({"species_definitions": {"BatchN2": {"formula": "N2"}}}, "formula"),
        ):
            with self.subTest(field=field):
                with self.assertRaises(DomainError) as caught:
                    dispatch_calculation("/api/v1/equilibrium", payload | change)
                self.assertEqual(caught.exception.field, field)

    def test_new_element_requires_a_matching_product_in_the_candidate_pool(self):
        argon = CeaSpeciesDefinition(
            key="Ar",
            formula=(("Ar", 1),),
            molecular_mass_kg_mol=0.039948,
        )
        problem = replace(
            _inline_problem("TP", enthalpy=None),
            reactants=(CeaReactantAmount(species="Ar", moles=1),),
            species_definitions=(argon,),
        )
        adapter = CeaSubprocessAdapter(None)
        with patch.object(adapter, "run") as run, self.assertRaises(DomainError) as caught:
            CeaEquilibriumProvider(adapter).solve(problem)
        run.assert_not_called()
        self.assertEqual(caught.exception.code, "incomplete_element_basis")


@unittest.skipUnless(os.environ.get("RPLAB_CEA_EXECUTABLE"), "NASA CEA CLI is not configured.")
class CeaCustomExternalTests(unittest.TestCase):
    def test_native_inline_reactant_through_structured_api_in_all_four_modes(self):
        for kind in ("TP", "TV", "HP", "UV"):
            with self.subTest(kind=kind):
                assigned = H if kind in ("HP", "UV") else None
                result = dispatch_calculation(
                    "/api/v1/equilibrium", _inline_payload(kind, enthalpy=assigned)
                )
                self.assertAlmostEqual(result["temperature_k"], T, delta=0.2)
                self.assertAlmostEqual(result["pressure_pa"], P, delta=200.0)
                self.assertEqual(result["species"][0]["species"], "N2")
                self.assertAlmostEqual(result["total_mass_kg"], N2.molecular_mass_kg_mol)
                self.assertLess(result["convergence"]["maximum_residual"], 0.001)

    def test_native_per_reactant_energy_closure_uses_individual_temperatures(self):
        oxygen = get_species("O2")
        target = (
            N2.properties(850.0).enthalpy_molar_j_mol
            + oxygen.properties(650.0).enthalpy_molar_j_mol
        )
        result = dispatch_calculation(
            "/api/v1/equilibrium",
            {
                "provider": "cea",
                "problem_type": "HP",
                "pressure_pa": P,
                "reactants": [
                    {"species": "N2", "moles": 1, "temperature_k": 850.0},
                    {"species": "O2", "moles": 1, "temperature_k": 650.0},
                ],
                "candidate_species": ["N2", "O2"],
            },
        )
        self.assertAlmostEqual(result["enthalpy_j"] / target, 1.0, delta=1e-4)
        self.assertLess(result["residuals"]["energy_relative"], 1e-4)

    def test_native_narrow_product_pool_preserves_two_conditioned_streams(self):
        target_h = (
            0.25 * N2.properties(450.0).enthalpy_molar_j_mol
            + 0.75 * N2.properties(1050.0).enthalpy_molar_j_mol
        )
        for mode, energy_field, energy in (
            ("HP", "enthalpy_j", target_h),
            ("UV", "internal_energy_j", target_h - R * 900.0),
        ):
            with self.subTest(mode=mode):
                result = dispatch_calculation(
                    "/api/v1/equilibrium",
                    {
                        "provider": "cea",
                        "problem_type": mode,
                        "pressure_pa": P,
                        "volume_m3": V,
                        "reactants": [
                            {"species": "N2", "moles": 0.25, "temperature_k": 450},
                            {"species": "N2", "moles": 0.75, "temperature_k": 1050},
                        ],
                        "candidate_species": ["N2"],
                    },
                )
                self.assertAlmostEqual(result[energy_field] / energy, 1.0, delta=1e-4)
                self.assertEqual(result["element_moles"], (("N", 2.0),))
                self.assertLess(result["residuals"]["energy_relative"], 1e-4)

    def test_native_external_species_metadata_uses_installed_library_calorics(self):
        result = dispatch_calculation(
            "/api/v1/equilibrium",
            {
                "provider": "cea",
                "problem_type": "TP",
                "pressure_pa": P,
                "temperature_k": 500.0,
                "reactants": {"ar": 1.0},
                "candidate_species": ["ar"],
                "species_definitions": {
                    "Ar": {"formula": {"Ar": 1}, "molecular_mass_kg_mol": 0.039948}
                },
            },
        )
        self.assertEqual(result["species"][0]["species"], "Ar")
        self.assertAlmostEqual(result["gamma"], 5 / 3, delta=1e-4)
        self.assertAlmostEqual(result["cp_j_kg_k"] / (2.5 * R / 0.039948), 1.0, delta=1e-4)

    def test_native_rejects_inconsistent_case_defined_molar_mass(self):
        problem = replace(
            _inline_problem("TP", enthalpy=None),
            species_definitions=(replace(INLINE, molecular_mass_kg_mol=0.031),),
        )
        with self.assertRaises(ConvergenceError) as caught:
            CeaEquilibriumProvider(CeaSubprocessAdapter.from_environment()).solve(problem)
        self.assertEqual(caught.exception.code, "cea_closure_failure")
