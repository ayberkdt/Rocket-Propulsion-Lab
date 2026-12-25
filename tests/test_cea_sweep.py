"""The sweep over the mixture ratio with NASA CEA (``provider = "cea-library"``)."""

from __future__ import annotations

import unittest
from unittest import mock

from rocket_propulsion.api.answers import answer
from rocket_propulsion.core.errors import FeatureUnavailableError, InputError
from rocket_propulsion.thermochemistry import (
    cea_library,
    generate_oxidizer_fuel_sweep,
    solve_cea_rocket,
)

SWEEP = {"propellant_pair": "LOX_CH4", "chamber_pressure_pa": 7e6, "area_ratio": 20.0, "minimum_ratio": 2.5, "maximum_ratio": 4.5, "point_count": 5}


class Refusals(unittest.TestCase):
    def test_the_package_is_named_when_it_is_missing(self) -> None:
        missing = cea_library.CeaLibraryInfo(False, None, None, "pip install")
        with mock.patch.object(cea_library, "cea_library_info", return_value=missing), self.assertRaises(FeatureUnavailableError):
            answer("/api/v1/of-sweep", {**SWEEP, "provider": "cea-library"})

    def test_an_unknown_solver_is_refused(self) -> None:
        with self.assertRaises(InputError) as caught:
            answer("/api/v1/of-sweep", {**SWEEP, "provider": "cea"})
        self.assertEqual((caught.exception.code, caught.exception.field), ("provider_not_supported_for_route", "provider"))


@unittest.skipUnless(cea_library.cea_library_info().available, "The cea package is not installed")
class Sweep(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.found = answer("/api/v1/of-sweep", {**SWEEP, "provider": "cea-library"})["data"]

    def test_every_point_is_the_single_solution_of_cea(self) -> None:
        self.assertEqual((self.found["provider"], len(self.found["points"])), ("nasa-cea", 5))
        for point in self.found["points"]:
            shifting, frozen = (solve_cea_rocket(fuel="CH4(L)", oxidizer="O2(L)", oxidizer_fuel_ratio=point["oxidizer_fuel_ratio"],
                                                 chamber_pressure_pa=7e6, area_ratios=(20.0,), chemistry=kind) for kind in ("equilibrium", "frozen"))
            self.assertEqual(point["adiabatic_flame_temperature_k"], shifting.chamber.temperature_k)
            self.assertEqual(point["characteristic_velocity_m_s"], frozen.characteristic_velocity_m_s)
            for name, found in (("equilibrium", shifting), ("frozen", frozen)):
                self.assertEqual(point[f"{name}_vacuum_specific_impulse_s"], found.exits[0].vacuum_specific_impulse_s)
                self.assertEqual(point[f"{name}_thrust_coefficient"], found.exits[0].vacuum_thrust_coefficient)

    def test_the_chamber_is_that_of_the_local_solver_and_the_nozzle_close_to_it(self) -> None:
        local = generate_oxidizer_fuel_sweep(**SWEEP).points
        for ours, cea in zip(local, self.found["points"], strict=True):
            self.assertAlmostEqual(cea["adiabatic_flame_temperature_k"], ours.adiabatic_flame_temperature_k, delta=0.01)
            for name in ("gamma", "molecular_mass_kg_mol"):
                self.assertAlmostEqual(cea[name] / getattr(ours, name), 1.0, delta=1e-5)
            for name in ("frozen_vacuum_specific_impulse_s", "equilibrium_vacuum_specific_impulse_s"):
                self.assertAlmostEqual(cea[name] / getattr(ours, name), 1.0, delta=0.015)


if __name__ == "__main__":
    unittest.main()
