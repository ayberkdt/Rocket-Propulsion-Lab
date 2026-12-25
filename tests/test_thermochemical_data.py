"""The second set of species data: complete, consistent with the first, and never mixed up with it."""

from __future__ import annotations

import importlib.util
import json
import unittest

from rocket_propulsion.api.answers import answer
from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.errors import InputError
from rocket_propulsion.core.model_registry import model, model_ids
from rocket_propulsion.thermochemistry import (
    get_propellant_pair,
    get_species,
    reactants_for_mass_ratio,
    solve_rocket_performance,
    species_catalog,
)
from rocket_propulsion.thermochemistry.kinetics import _compile
from rocket_propulsion.thermochemistry.kinetics_mechanisms import gri30_h2o2_mechanism
from rocket_propulsion.thermochemistry.species import (
    require_first_data_set,
    thermochemical_data,
    thermochemical_data_set,
)
from scripts import import_tm4513, thermochemical_data_study

STORED = json.loads(thermochemical_data_study.OUTPUT.read_text("utf-8"))


def performance(pair: str):
    propellants = get_propellant_pair(pair)
    return solve_rocket_performance(
        reactants=reactants_for_mass_ratio(propellants, propellants.reference_oxidizer_fuel_ratio),
        chamber_pressure_pa=7.0e6, area_ratios=(40.0,))


class Catalogue(unittest.TestCase):
    def test_same_species_with_other_coefficients(self) -> None:
        first = species_catalog()
        with thermochemical_data("nasa-tm-4513"):
            second = species_catalog()
        self.assertEqual(set(first), set(second))
        for name, own in first.items():
            other = second[name]
            with self.subTest(species=name):
                self.assertEqual(dict(own.formula), dict(other.formula))
                self.assertNotEqual(own.intervals, other.intervals)
                self.assertIn("TM-4513", other.source)
                one, two = own.properties(300.0), other.properties(300.0)
                from_reference = 1.85 * two.cp_molar_j_mol_k
                self.assertAlmostEqual(two.enthalpy_molar_j_mol - from_reference, other.heat_of_formation_j_mol_298, delta=2.0)
                # Both are fits to the same functions, from different spectroscopic data.
                self.assertAlmostEqual(one.cp_molar_j_mol_k / two.cp_molar_j_mol_k, 1.0, delta=2.5e-3)
                self.assertAlmostEqual(one.entropy_molar_j_mol_k / two.entropy_molar_j_mol_k, 1.0, delta=2.0e-4)

    def test_elements_keep_their_reference_state(self) -> None:
        with thermochemical_data("nasa-tm-4513"):
            for name in ("H2", "O2", "N2"):
                self.assertAlmostEqual(get_species(name).heat_of_formation_j_mol_298, 0.0, delta=0.5)

    @unittest.skipUnless(importlib.util.find_spec("cantera"), "Cantera is not installed")
    def test_the_stored_file_is_the_copy_in_cantera(self) -> None:
        stored = json.loads(import_tm4513.OUTPUT.read_text("utf-8"))
        again = import_tm4513.document()
        self.assertEqual(again["species"], stored["species"])


class Choice(unittest.TestCase):
    def test_the_choice_ends_with_the_block(self) -> None:
        before = performance("LOX_LH2")
        with thermochemical_data("nasa-tm-4513"):
            self.assertEqual(thermochemical_data_set(), "nasa-tm-4513")
            inside = performance("LOX_LH2")
            with thermochemical_data("nasa-glenn"):
                self.assertEqual(performance("LOX_LH2"), before)
            with self.assertRaises(RuntimeError), thermochemical_data("nasa-glenn"):
                raise RuntimeError
            self.assertEqual(thermochemical_data_set(), "nasa-tm-4513")
        self.assertEqual(thermochemical_data_set(), "nasa-glenn")
        self.assertEqual(performance("LOX_LH2"), before)
        self.assertGreater(inside.chamber.temperature_k, before.chamber.temperature_k + 1.0)
        with self.assertRaises(InputError), thermochemical_data("janaf"):  # type: ignore[arg-type]
            pass

    def test_a_compiled_mechanism_belongs_to_its_data(self) -> None:
        mechanism = gri30_h2o2_mechanism()
        first = _compile(mechanism).thermo(2500.0)
        with thermochemical_data("nasa-tm-4513"):
            self.assertNotEqual(_compile(mechanism).thermo(2500.0), first)
        self.assertEqual(_compile(mechanism).thermo(2500.0), first)

    def test_cea_brings_its_own_data(self) -> None:
        require_first_data_set("NASA CEA")
        with thermochemical_data("nasa-tm-4513"), self.assertRaises(InputError) as caught:
            require_first_data_set("NASA CEA")
        self.assertEqual(caught.exception.code, "data_set_not_applicable")


class Results(unittest.TestCase):
    def test_every_route_with_chemistry_takes_the_choice(self) -> None:
        for name in model_ids():
            described = model(name)
            if not any(item["name"] == "thermodynamic_data" for item in described.inputs):
                continue
            path = described.routes[0]
            request = {"/api/v1/combustion": {"pressure_pa": 7.0e6, "streams": [
                {"species": {"H2": 1.0, "O2": 0.4}, "temperature_k": 300.0, "mass_flow_kg_s": 1.0}]},
                "/api/v1/equilibrium": {"mode": "hp", "pressure_pa": 7.0e6, "reactants": {"H2": 2.0, "O2": 1.0}},
                "/api/v1/combustion-losses": {"compute_kinetics": False}}.get(path, {})
            with self.subTest(path=path):
                try:
                    first = answer(path, request)
                except InputError as error:
                    self.skipTest(f"{path} needs other fields: {error}")
                self.assertEqual(first["record"]["defaults"]["thermodynamic_data"], "nasa-glenn")
                same = answer(path, {**request, "thermodynamic_data": "nasa-glenn"})
                self.assertEqual(first["record"]["output_digest"], same["record"]["output_digest"])
                second = answer(path, {**request, "thermodynamic_data": "nasa-tm-4513"})
                self.assertNotEqual(first["record"]["output_digest"], second["record"]["output_digest"])
                with self.assertRaises(InputError):
                    dispatch_calculation(path, {**request, "thermodynamic_data": "other"})

    def test_the_registry_quotes_the_study(self) -> None:
        """The recorded contribution of the data is the largest change that the study found."""
        for name, output, study, quantity in (
                ("rocket-performance", "vacuum_specific_impulse_s", "performance", "vacuum_specific_impulse_s"),
                ("regen-chamber", "total_heat_load_w", "cooling", "heat_load_w"),
                ("regen-chamber", "maximum_hot_wall_temperature_k", "cooling", "highest_wall_temperature_k"),
                ("acoustics-chamber-modes", "frequency_hz", "modes", "mode_frequency_hz")):
            stored = STORED[study]["changes"][quantity]
            entry = model(name).uncertainty[output]["data"]
            with self.subTest(model=name, output=output):
                self.assertEqual(entry["form"], "interval")
                self.assertAlmostEqual(entry["lower"], stored["lowest"], places=12)
                self.assertAlmostEqual(entry["upper"], stored["highest"], places=12)

    def test_the_study_covers_three_propellants(self) -> None:
        for pair in ("LOX_LH2", "LOX_CH4", "LOX_RP1"):
            first = performance(pair)
            with thermochemical_data("nasa-tm-4513"):
                second = performance(pair)
            change = second.exits[0].vacuum_specific_impulse_s / first.exits[0].vacuum_specific_impulse_s - 1.0
            stored = STORED["performance"]["changes"]["vacuum_specific_impulse_s"]
            with self.subTest(pair=pair):
                self.assertTrue(stored["lowest"] <= change <= stored["highest"])


if __name__ == "__main__":
    unittest.main()
