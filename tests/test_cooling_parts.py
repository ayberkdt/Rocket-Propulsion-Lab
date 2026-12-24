"""Parts of the cooling models that no other test looked at.

Random faults in the source (``scripts/physics_faults.py``) showed which ones: the Bartz equation in extended
arithmetic, the gas radiation of the cooling march, limits between regimes, and numbers that are only reported. Each
expected value is calculated here from the equation in the guide.
"""

from __future__ import annotations

import math
import random
import re
import unittest

from test_regen_chamber import CHANNELS, PRESSURE, _contour, _fuel_flow, _gas

from rocket_propulsion.compressible import calculate_isentropic
from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.heat_transfer import convection, radiation
from rocket_propulsion.heat_transfer.regen_chamber import (
    ChannelProfile,
    Coolant,
    HotGas,
    StatePath,
    _bartz_extended,
    _bartz_native,
    _temperature_from_enthalpy,
    solve_regen_chamber,
)
from rocket_propulsion.heat_transfer.transpiration import transpiration_coolant_flux
from rocket_propulsion.thermodynamics.real_fluids import (
    REFERENCE_FLUID_KEYS,
    reference_fluid,
    reference_fluid_model,
)


class ExtendedArithmetic(unittest.TestCase):
    def test_the_two_ways_through_the_bartz_equation_agree(self) -> None:
        """The slow way serves ratios beyond the range of floating-point numbers. Inside it both must agree."""
        chance = random.Random(3)
        for _ in range(60):
            gas = HotGas(chamber_pressure_pa=chance.uniform(1e5, 3e7), chamber_temperature_k=chance.uniform(1500.0, 4000.0),
                         characteristic_velocity_m_s=chance.uniform(1000.0, 2500.0), specific_heat_j_kg_k=chance.uniform(1500.0, 9000.0),
                         viscosity_pa_s=chance.uniform(5e-5, 2e-4), prandtl_number=chance.uniform(0.4, 0.9), gamma=chance.uniform(1.1, 1.4),
                         throat_radius_of_curvature_m=chance.uniform(0.01, 0.5))
            place = (chance.uniform(0.005, 0.5), chance.uniform(1.0, 50.0), chance.uniform(0.01, 5.0), chance.uniform(300.0, 1200.0))
            for ordinary, extended in zip(_bartz_native(gas, *place), _bartz_extended(gas, *place), strict=True):
                self.assertTrue(math.isclose(ordinary, extended, rel_tol=1e-13), (ordinary, extended))


class GasRadiation(unittest.TestCase):
    def test_every_station_radiates_with_its_own_gas(self) -> None:
        gas = _gas()
        found = solve_regen_chamber(contour=_contour(), gas=gas, channels=CHANNELS, wall_material="grcop-84", gas_radiation="wsgg",
                                    coolant=Coolant(fluid="methane", inlet_temperature_k=120.0, inlet_pressure_pa=1.5e7, mass_flow_kg_s=_fuel_flow()))
        warm = cold = 0
        for station, place in zip(sorted(found.stations, key=lambda item: item.x_m), sorted(_contour().stations, key=lambda item: item.x_m), strict=True):
            state = calculate_isentropic(place.mach, gas.gamma)
            temperature, wall = state.temperature_total_ratio * gas.chamber_temperature_k, station.hot_wall_temperature_k
            mixture = {"path_length_m": 2.0 * place.radius_m,  # four times volume over surface of a long cylinder
                       "total_pressure_pa": state.pressure_total_ratio * PRESSURE,
                       "h2o_mole_fraction": gas.h2o_mole_fraction, "co2_mole_fraction": gas.co2_mole_fraction, "allow_pressure_extrapolation": True}
            try:
                emitted = radiation.wsgg_mixture_emissivity(temperature_k=temperature, **mixture).value * temperature**4
                absorbed = radiation.wsgg_mixture_absorptivity(gas_temperature_k=temperature, wall_temperature_k=wall, **mixture).value * wall**4
            except DomainError:  # the fit ends at 2400 K, and needs a minimum of gas along the beam
                self.assertEqual(station.radiative_heat_flux_w_m2, 0.0)
                cold += 1
                continue
            warm += 1
            self.assertTrue(math.isclose(station.radiative_heat_flux_w_m2, 5.670374419e-8 * (emitted - absorbed), rel_tol=2e-3),
                            (station.radiative_heat_flux_w_m2, 5.670374419e-8 * (emitted - absorbed)))
        self.assertGreater(warm, 4)
        self.assertGreater(cold, 4)
        message = next(item.message for item in found.warnings if "WSGG" in item.message)
        self.assertRegex(message, r"; \d+ station evaluations")

    def test_changes_of_the_channel_count_are_counted(self) -> None:
        contour = _contour()
        x = sorted(station.x_m for station in contour.stations)
        profile = ChannelProfile(x_m=(x[0], x[10], x[20], x[-1]), width_m=(1.5e-3,) * 4, height_m=(5e-3,) * 4, hot_wall_thickness_m=(1e-3,) * 4,
                                 count=(100, 80, 100, 100), roughness_m=1e-6)
        found = solve_regen_chamber(contour=contour, gas=_gas(), channels=profile, wall_material="grcop-84",
                                    coolant=Coolant(fluid="methane", inlet_temperature_k=120.0, inlet_pressure_pa=1.5e7, mass_flow_kg_s=_fuel_flow()))
        self.assertTrue(any(re.match(r"2 channel-count change", item.message) for item in found.warnings), [item.message for item in found.warnings])


class SearchesForATemperature(unittest.TestCase):
    def test_temperature_of_an_enthalpy_from_any_first_guess(self) -> None:
        """Newton's method leaves the range of the equation of state from a poor guess; bisection takes over."""
        chance = random.Random(8)
        for fluid in ("methane", "parahydrogen", "oxygen"):
            path = StatePath(reference_fluid(fluid))
            low, high = path.model.t_min_k, path.model.t_max_k
            for _ in range(25):
                pressure = chance.uniform(1.2, 6.0) * path.model.p_crit_pa
                wanted = low * (0.98 * high / low) ** chance.random() * 1.001
                guess = low * (high / low) ** chance.random()
                enthalpy = path.state_tp(wanted, pressure).enthalpy_j_kg
                self.assertAlmostEqual(_temperature_from_enthalpy(path, enthalpy, pressure, guess) / wanted, 1.0, places=7, msg=f"{fluid} {pressure} {wanted} {guess}")

    def test_temperature_of_the_largest_heat_capacity(self) -> None:
        """The slope of the heat capacity changes its sign there, also just above the critical pressure."""
        for fluid in REFERENCE_FLUID_KEYS:
            critical = reference_fluid_model(fluid)
            for ratio in (1.005, 1.3, 3.0):
                pressure, step = ratio * critical.p_crit_pa, 5e-6 * critical.t_crit_k
                found = convection.pseudocritical_temperature(fluid, pressure)

                def slope(temperature: float, fluid: str = fluid, pressure: float = pressure, step: float = step) -> float:
                    calculator = reference_fluid(fluid)
                    return calculator.state_tp(temperature + step, pressure).cp_j_kg_k - calculator.state_tp(temperature - step, pressure).cp_j_kg_k

                with self.subTest(fluid=fluid, ratio=ratio):
                    self.assertGreater(slope(found - 4.0 * step), 0.0)
                    self.assertLess(slope(found + 4.0 * step), 0.0)


class Correlations(unittest.TestCase):
    def test_limits_between_the_regimes_of_roughness(self) -> None:
        for value, regime in ((4.999, "hydraulically_smooth"), (5.0, "transitionally_rough"), (70.0, "transitionally_rough"), (70.01, "fully_rough")):
            self.assertEqual(convection.roughness_regime(value), regime)

    def test_the_rough_pipe_starts_at_its_stated_roughness(self) -> None:
        convection.rough_pipe_nusselt(1e6, 1.0, 0.002)
        with self.assertRaises(DomainError):
            convection.rough_pipe_nusselt(1e6, 1.0, 0.001999)

    def test_power_laws_of_the_turbulent_plate(self) -> None:
        for reynolds, prandtl in ((3e5, 0.7), (4e6, 7.0)):
            liquid = convection.flat_plate_turbulent_power_law_nusselt(reynolds, max(prandtl, 1.0), "nonmetallic_liquid").value
            self.assertAlmostEqual(liquid / (0.032 * reynolds**0.8 * max(prandtl, 1.0) ** 0.43), 1.0, places=12)
        gas = convection.flat_plate_turbulent_power_law_nusselt(4e6, 0.7, "gas").value
        self.assertAlmostEqual(gas / (0.0296 * 4e6**0.8 * 0.7**0.6), 1.0, places=12)


class Transpiration(unittest.TestCase):
    def test_reported_heat_fluxes(self) -> None:
        found = transpiration_coolant_flux(unblown_heat_transfer_coefficient_w_m2_k=2e4, recovery_temperature_k=3300.0, wall_temperature_k=900.0,
                                           coolant_temperature_k=300.0, coolant_specific_heat_j_kg_k=1.4e4, wall_efficiency=0.8)
        flux = found.coolant_mass_flux_kg_m2_s
        self.assertAlmostEqual(found.unblown_heat_flux_w_m2, 2e4 * 2400.0, delta=1e-3)
        blown = 2e4 * (flux * 1.4e4 / 2e4) / math.expm1(flux * 1.4e4 / 2e4)  # film theory
        self.assertAlmostEqual(found.convective_heat_flux_w_m2 / (blown * 2400.0), 1.0, places=9)
        self.assertAlmostEqual(found.absorbed_heat_flux_w_m2 / (flux * 1.4e4 * 0.8 * 600.0), 1.0, places=9)
        self.assertAlmostEqual(found.absorbed_heat_flux_w_m2 / found.convective_heat_flux_w_m2, 1.0, places=9)


if __name__ == "__main__":
    unittest.main()
