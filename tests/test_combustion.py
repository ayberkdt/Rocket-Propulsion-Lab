"""Combustion verification against independent data, balances and providers."""

from __future__ import annotations

import json
import os
import unittest
from dataclasses import replace
from math import fsum
from pathlib import Path

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.thermochemistry import (
    UNIVERSAL_GAS_CONSTANT_J_MOL_K,
    CeaEquilibriumProvider,
    CeaSubprocessAdapter,
    CombustionStream,
    LocalEquilibriumProvider,
    Mixture,
    compare_nozzle_chemistry,
    get_species,
    solve_combustion,
    species_catalog,
)

REFERENCE = Path(__file__).parent / "reference_data" / "combustion_cantera.json"


def _stream(temperature_k: float, **moles: float) -> CombustionStream:
    total = fsum(moles.values())
    mixture = Mixture.from_fractions({key: value / total for key, value in moles.items()})
    mass = fsum(value * get_species(key).molecular_mass_kg_mol for key, value in moles.items())
    return CombustionStream(mixture=mixture, mass_kg=mass, temperature_k=temperature_k)


def _case_streams(case: dict) -> tuple[CombustionStream, ...]:
    return tuple(_stream(item["temperature_k"], **item["moles"]) for item in case["streams"])


class CombustionReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = json.loads(REFERENCE.read_text(encoding="utf-8"))
        cls.cases = cls.fixture["cases"]

    def test_all_four_modes_and_three_product_sets_against_cantera(self) -> None:
        self.assertEqual(
            {case["matched_species"]["standard"]["mode"] for case in self.cases},
            {"TP", "TV", "HP", "UV"},
        )
        for case in self.cases:
            streams = _case_streams(case)
            for name, reference in case["matched_species"].items():
                with self.subTest(case=case["id"], products=name):
                    result = solve_combustion(streams, product_set=name, **case["control"])
                    products = result.products
                    self.assertEqual(products.problem_type, reference["mode"])
                    self.assertAlmostEqual(
                        products.temperature_k, reference["temperature_k"], delta=2.5
                    )
                    self.assertLess(abs(products.pressure_pa / reference["pressure_pa"] - 1), 1e-3)
                    self.assertAlmostEqual(
                        result.heat_transfer_j,
                        reference["heat_transfer_j"],
                        delta=3e-4 * max(abs(reference["heat_transfer_j"]), 1.0),
                    )
                    fractions = {item.species: item.mole_fraction for item in products.species}
                    expected = reference["mole_fractions"]
                    self.assertLess(
                        max(
                            abs(fractions.get(key, 0) - expected.get(key, 0))
                            for key in fractions.keys() | expected.keys()
                        ),
                        8e-4,
                    )
                    self.assertLess(result.residuals.mass_relative, 2e-10)
                    self.assertLess(result.residuals.element_relative, 2e-10)
                    self.assertLess(result.residuals.ideal_gas_relative, 2e-10)
                    if result.heat_is_prescribed:
                        self.assertLess(result.residuals.energy_relative, 5e-10)
                    else:
                        self.assertIsNone(result.residuals.energy_relative)
                        self.assertLess(result.residuals.outlet_temperature_relative, 1e-12)

    def test_default_nitrogen_chemistry_reduces_deviation_from_full_mechanism(self) -> None:
        maximum = {"core": 0.0, "standard": 0.0}
        for case in self.cases:
            streams = _case_streams(case)
            temperature = case["full_gri_mech"]["temperature_k"]
            for name, previous in maximum.items():
                result = solve_combustion(streams, product_set=name, **case["control"])
                maximum[name] = max(previous, abs(result.products.temperature_k - temperature))
        self.assertLess(maximum["standard"], 2.1)
        self.assertLess(maximum["standard"], 0.2 * maximum["core"])

    def test_methane_heat_release_agrees_with_nist_gas_product_reference(self) -> None:
        # NIST WebBook, CH4: Prosen and Rossini (1945), -890.35 kJ/mol.
        # Use the CODATA water formation enthalpies to move liquid product
        # water to gas at the same reference temperature.
        nist_heat_j = 1000 * (-890.35 + 2 * (-241.826 + 285.830))
        result = solve_combustion(
            (_stream(298.15, CH4=1.0), _stream(298.15, O2=2.0, N2=7.52)),
            pressure_pa=100_000.0,
            outlet_temperature_k=298.15,
        )
        self.assertAlmostEqual(result.heat_transfer_j, nist_heat_j, delta=500.0)
        totals = {species.species: species.moles for species in result.products.species}
        self.assertAlmostEqual(totals["CO2"], 1.0, delta=1e-9)
        self.assertAlmostEqual(totals["H2O"], 2.0, delta=1e-9)

    @unittest.skipUnless(os.environ.get("RPLAB_CEA_EXECUTABLE"), "NASA CEA CLI is not configured.")
    def test_cea_cross_check_through_all_four_combustion_modes(self) -> None:
        cea = CeaEquilibriumProvider(CeaSubprocessAdapter.from_environment())
        cases = {
            "methane-air-cooled-preheat",
            "methane-air-rigid-heated",
            "methane-air-prescribed-pressure-temperature",
            "methane-air-prescribed-volume-temperature",
        }
        for case in self.cases:
            if case["id"] not in cases:
                continue
            with self.subTest(case=case["id"]):
                streams = _case_streams(case)
                result = solve_combustion(
                    streams, product_set="extended", provider=cea, **case["control"]
                )
                local = solve_combustion(streams, product_set="extended", **case["control"])
                self.assertAlmostEqual(
                    result.products.temperature_k, local.products.temperature_k, delta=0.06
                )
                self.assertLess(
                    abs(result.products.pressure_pa / local.products.pressure_pa - 1), 3e-4
                )
                self.assertAlmostEqual(result.heat_transfer_j, local.heat_transfer_j, delta=8.0)
                self.assertLess(result.residuals.element_relative, 5e-5)
                self.assertLess(result.residuals.ideal_gas_relative, 1e-3)


class CombustionBalanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.streams = (_stream(350, CH4=1.0), _stream(520, O2=2.0, N2=7.52))

    def test_prescribed_heat_and_temperature_are_inverses(self) -> None:
        for boundary in ({"pressure_pa": 120_000.0}, {"volume_m3": 0.25}):
            with self.subTest(boundary=boundary):
                adiabatic = solve_combustion(self.streams, **boundary)
                cooled = solve_combustion(self.streams, heat_transfer_j=-15000.0, **boundary)
                self.assertLess(cooled.products.temperature_k, adiabatic.products.temperature_k)
                inverse = solve_combustion(
                    self.streams, **boundary, outlet_temperature_k=cooled.products.temperature_k
                )
                self.assertAlmostEqual(inverse.heat_transfer_j, -15000.0, delta=5e-5)
                self.assertAlmostEqual(
                    inverse.products.pressure_pa, cooled.products.pressure_pa, delta=1e-5
                )
                self.assertEqual(
                    cooled.energy_basis,
                    "enthalpy" if "pressure_pa" in boundary else "internal_energy",
                )

    def test_rigid_vessel_internal_energy_uses_each_inlet_temperature(self) -> None:
        result = solve_combustion(self.streams, volume_m3=0.28)
        offset = UNIVERSAL_GAS_CONSTANT_J_MOL_K * (350.0 + 520.0 * (2.0 + 7.52))
        self.assertAlmostEqual(
            result.inlet_enthalpy_j - result.inlet_internal_energy_j, offset, delta=1e-9
        )
        self.assertAlmostEqual(
            result.products.internal_energy_j, result.inlet_internal_energy_j, delta=2e-5
        )
        self.assertNotAlmostEqual(result.products.enthalpy_j, result.inlet_enthalpy_j, delta=10.0)

    def test_inlet_basis_split_order_and_extensive_scaling(self) -> None:
        original = solve_combustion(self.streams, heat_transfer_j=2000.0, volume_m3=0.31)
        fuel, air = self.streams
        mass_fractions = {item.species.key: item.mass_fraction for item in air.mixture.components}
        rebased = replace(air, mixture=Mixture.from_fractions(mass_fractions, basis="mass"))
        scaled_streams = (
            replace(rebased, mass_kg=2.0 * rebased.mass_kg),
            replace(fuel, mass_kg=6.0 * fuel.mass_kg),
            replace(rebased, mass_kg=4.0 * rebased.mass_kg),
        )
        scaled = solve_combustion(scaled_streams, heat_transfer_j=12000.0, volume_m3=6 * 0.31)
        self.assertAlmostEqual(
            scaled.products.temperature_k, original.products.temperature_k, places=8
        )
        self.assertAlmostEqual(scaled.products.pressure_pa, original.products.pressure_pa, places=6)
        self.assertAlmostEqual(scaled.inlet_mass_kg, 6.0 * original.inlet_mass_kg, places=12)
        self.assertAlmostEqual(
            scaled.heat_transfer_j_kg_inlet, original.heat_transfer_j_kg_inlet, places=8
        )

    def test_extended_catalog_is_traceable_without_changing_legacy_default(self) -> None:
        self.assertEqual(len(species_catalog()), 10)
        self.assertEqual(
            set(species_catalog(extended=True)) - set(species_catalog()),
            {"N", "NO", "NO2", "N2O", "HO2", "H2O2"},
        )
        nitrogen = get_species("N")
        self.assertAlmostEqual(
            nitrogen.properties(600.0).cp_molar_j_mol_k,
            2.5 * UNIVERSAL_GAS_CONSTANT_J_MOL_K,
            places=12,
        )
        for name in set(species_catalog(extended=True)) - set(species_catalog()):
            with self.subTest(species=name):
                species = get_species(name)
                lower = species.properties(1000.0 - 1e-6)
                higher = species.properties(1000.0 + 1e-6)
                self.assertAlmostEqual(
                    higher.enthalpy_molar_j_mol, lower.enthalpy_molar_j_mol, delta=2e-4
                )
                self.assertIn("v3.3.4", species.source_url)
        with self.assertRaises(DomainError):
            solve_combustion(
                self.streams,
                pressure_pa=100_000,
                outlet_temperature_k=298.15,
                product_set="extended",
            )

    def test_refuses_wrong_or_unreachable_constraints(self) -> None:
        for control in (
            {},
            {"pressure_pa": 1e5, "volume_m3": 0.25},
            {"pressure_pa": 1e5, "heat_transfer_j": 0.0, "outlet_temperature_k": 1800},
            {"pressure_pa": 1e5, "product_set": "core", "candidate_species": ("H2", "O2")},
            {"pressure_pa": 1e5, "product_set": 4},
        ):
            with self.subTest(control=control), self.assertRaises(InputError):
                solve_combustion(self.streams, **control)
        with self.assertRaisesRegex(DomainError, "outside the model temperature range"):
            solve_combustion(self.streams, pressure_pa=1e5, heat_transfer_j=1e12)

    def test_independent_audit_rejects_corrupted_provider_energy_or_composition(self) -> None:
        class InconsistentProvider(LocalEquilibriumProvider):
            def __init__(self, corrupt: str) -> None:
                self.corrupt = corrupt

            def solve(self, problem):
                actual = super().solve(problem)
                if self.corrupt == "energy":
                    return replace(actual, enthalpy_j=actual.enthalpy_j + 10000)
                return replace(
                    actual, species=tuple(item for item in actual.species if item.species != "CO2")
                )

        for corrupt in ("energy", "species"):
            with (
                self.subTest(corrupt=corrupt),
                self.assertRaisesRegex(ConvergenceError, "failed the specified balance"),
            ):
                solve_combustion(
                    self.streams, pressure_pa=1e5, provider=InconsistentProvider(corrupt)
                )

    def test_api_accepts_mass_basis_and_exposes_residuals(self) -> None:
        result = dispatch_calculation(
            "/api/v1/combustion",
            {
                "pressure_pa": "101325",
                "outlet_temperature_k": 1700,
                "streams": [
                    {"mass_kg": 0.01604, "temperature_k": 325, "composition": {"CH4": 1}},
                    {
                        "mass_kg": 0.30,
                        "temperature_k": 440,
                        "basis": "mass",
                        "composition": {"O2": 0.233, "N2": 0.767},
                    },
                ],
            },
        )
        self.assertEqual(result["product_set"], "standard")
        self.assertEqual(result["products"]["temperature_k"], 1700.0)
        self.assertLess(result["heat_transfer_j"], 0.0)
        self.assertEqual(result["residuals"]["outlet_temperature_relative"], 0.0)
        self.assertEqual(dispatch_calculation("/api/v1/species", {"extended": True})["count"], 16)

    def test_molar_input_and_mass_fraction_input_are_identical(self) -> None:
        result = dispatch_calculation(
            "/api/v1/combustion",
            {
                "pressure_pa": 101325,
                "streams": [
                    {"temperature_k": 350, "moles": {"CH4": 1.0}},
                    {"temperature_k": 520, "moles": {"O2": 2.0, "N2": 7.52}},
                ],
            },
        )
        by_mass = solve_combustion(self.streams, pressure_pa=101325)
        self.assertAlmostEqual(
            result["products"]["temperature_k"], by_mass.products.temperature_k, delta=1e-8
        )
        self.assertAlmostEqual(result["inlet_moles"], 10.52, places=12)

    def test_existing_chamber_path_uses_the_combustion_balance_audit(self) -> None:
        class BrokenProvider(LocalEquilibriumProvider):
            def solve(self, problem):
                result = super().solve(problem)
                return replace(result, enthalpy_j=result.enthalpy_j + 300_000.0)

        with self.assertRaisesRegex(ConvergenceError, "failed the specified balance"):
            compare_nozzle_chemistry(
                reactants={"H2": 2.0, "O2": 1.0},
                chamber_pressure_pa=100_000.0,
                area_ratio=3.0,
                provider=BrokenProvider(),
            )
