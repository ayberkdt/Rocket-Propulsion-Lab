"""Paraffin and HTPB as reactants: their records, a replaced enthalpy, and the adapter to NASA CEA."""

from __future__ import annotations

import dataclasses
import unittest

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.thermochemistry import (
    EquilibriumProblem,
    LocalEquilibriumProvider,
    cea_library_info,
    get_reactant,
    get_species,
    solve_cea_rocket,
)
from rocket_propulsion.thermochemistry.condensed_equilibrium import (
    solve_condensed_rocket_performance,
)

ATOMS = {element: get_species(element).molecular_mass_kg_mol for element in ("C", "H", "N", "O")}


def burnt(fuel: str, ratio: float, **options):
    """Performance with liquid oxygen at 40 bar and an area ratio of 20."""
    moles = {fuel: 1.0, "O2(L)": ratio * get_reactant(fuel).molecular_mass_kg_mol / get_reactant("O2(L)").molecular_mass_kg_mol}
    return solve_condensed_rocket_performance(reactants=moles, chamber_pressure_pa=4.0e6, area_ratios=(20.0,), **options).performance


class Records(unittest.TestCase):
    def test_the_molar_mass_is_that_of_the_composition(self) -> None:
        """NASA prints the mass of paraffin with three decimals, which misses a balance of masses by 3e-7."""
        for key in ("Paraffin", "HTPB", "RP-1"):
            record = get_reactant(key)
            with self.subTest(key=key):
                self.assertAlmostEqual(record.molecular_mass_kg_mol / sum(count * ATOMS[element] for element, count in record.formula),
                                       1.0, delta=1.0e-9)

    def test_the_gas_only_solver_accepts_them(self) -> None:
        for key, ratio in (("Paraffin", 2.6), ("HTPB", 2.4)):
            moles = {key: 1.0, "O2(L)": ratio * get_reactant(key).molecular_mass_kg_mol / get_reactant("O2(L)").molecular_mass_kg_mol}
            gas = LocalEquilibriumProvider().solve(EquilibriumProblem.hp(moles, pressure_pa=4.0e6))
            with self.subTest(key=key):
                self.assertAlmostEqual(gas.temperature_k / burnt(key, ratio).chamber.temperature_k, 1.0, delta=1.0e-6)

    def test_htpb_states_its_enthalpy_as_printed_and_the_range_of_the_literature(self) -> None:
        htpb = get_reactant("htpb")
        self.assertEqual(htpb.enthalpy_j_mol, 342.0e3)
        self.assertAlmostEqual(htpb.enthalpy_j_mol / htpb.molecular_mass_kg_mol, 114.0e3, delta=500.0)
        self.assertEqual([round(value / htpb.molecular_mass_kg_mol) for value in htpb.published_enthalpies_j_mol], [-593000, 821000])
        self.assertIsNone(get_reactant("Paraffin").published_enthalpies_j_mol)
        with self.assertRaises(DomainError):
            dataclasses.replace(htpb, published_enthalpies_j_mol=(0.0, 1.0))


class ReplacedEnthalpy(unittest.TestCase):
    def test_the_bundled_value_changes_nothing_and_a_higher_one_burns_hotter(self) -> None:
        htpb = get_reactant("HTPB")
        plain, same, high = (burnt("HTPB", 1.6, **options) for options in (
            {}, {"reactant_enthalpies_j_mol": {"htpb": htpb.enthalpy_j_mol}},
            {"reactant_enthalpies_j_mol": {"HTPB": htpb.published_enthalpies_j_mol[1]}}))
        self.assertAlmostEqual(same.characteristic_velocity_m_s / plain.characteristic_velocity_m_s, 1.0, delta=1.0e-12)
        self.assertGreater(high.chamber.temperature_k, plain.chamber.temperature_k + 50.0)
        # The chamber holds the enthalpy of what was burnt, so the shift returns in it.
        shift = (htpb.published_enthalpies_j_mol[1] - htpb.enthalpy_j_mol) / htpb.molecular_mass_kg_mol / 2.6
        self.assertAlmostEqual((high.chamber.enthalpy_j_kg - plain.chamber.enthalpy_j_kg) / shift, 1.0, delta=1.0e-6)

    def test_an_enthalpy_for_something_else_is_refused(self) -> None:
        with self.assertRaises(InputError):
            burnt("HTPB", 1.6, reactant_enthalpies_j_mol={"Paraffin": 0.0})


@unittest.skipUnless(cea_library_info().available, "needs the package cea")
class Adapter(unittest.TestCase):
    def test_cea_is_given_the_reactant_it_does_not_hold(self) -> None:
        for fuel, ratio in (("Paraffin", 1.0), ("HTPB", 2.4)):
            theirs = solve_cea_rocket(fuel=fuel, oxidizer="O2(L)", oxidizer_fuel_ratio=ratio, chamber_pressure_pa=4.0e6, area_ratios=(20.0,))
            ours = burnt(fuel, ratio)
            with self.subTest(fuel=fuel):
                self.assertAlmostEqual(ours.chamber.temperature_k / theirs.chamber.temperature_k, 1.0, delta=1.0e-5)
                self.assertAlmostEqual(ours.exits[0].vacuum_specific_impulse_s / theirs.exits[0].vacuum_specific_impulse_s, 1.0, delta=1.0e-5)


if __name__ == "__main__":
    unittest.main()
