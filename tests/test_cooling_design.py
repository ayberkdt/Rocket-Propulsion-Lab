"""Channels that hold for a band of the heat flux: limits, prices and what is left out."""

from __future__ import annotations

import math
import unittest
from dataclasses import replace
from functools import cache

import pytest

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.heat_transfer.layer_cooling import solve_layer_cooling
from rocket_propulsion.heat_transfer.layer_gas import equilibrium_layer_gas
from rocket_propulsion.heat_transfer.regen_chamber import (
    Coolant,
    CoolingChannels,
    every_second_station,
    hot_gas_from_reactants,
    solve_regen_chamber,
)
from rocket_propulsion.studies.cooling_design import (
    ChannelLimits,
    ChannelRanges,
    design_cooling_channels,
)
from rocket_propulsion.thermodynamics.heat_transfer import snapshot_thermal_contour

REACTANTS, PRESSURE = {"H2": 1.0, "O2": 0.35}, 4.0e6
RANGES = ChannelRanges(width_m=(0.6e-3, 2.5e-3), height_m=(1.0e-3, 12.0e-3), hot_wall_thickness_m=0.8e-3)
LIMITS = ChannelLimits(wall_temperature_k=900.0)
BAND = (0.7, 1.35)


@cache
def arguments() -> dict:
    """Chamber with hydrogen at 40 bar, 11 stations; more of them would only take longer."""
    gas = hot_gas_from_reactants(reactants=REACTANTS, chamber_pressure_pa=PRESSURE, throat_radius_of_curvature_m=0.05)
    fine = generate_nozzle_contour(contour="conical", throat_area_m2=0.01, area_ratio=8.0, gamma=gas.gamma, chamber_radius_ratio=2.0, station_count=41)
    return {"contour": every_second_station(every_second_station(snapshot_thermal_contour(fine))), "gas": gas, "wall_material": "grcop-84",
            "channels": CoolingChannels(count=120, width_m=1.5e-3, height_m=4.0e-3, hot_wall_thickness_m=0.8e-3, roughness_m=1.0e-6),
            "coolant": Coolant(fluid="parahydrogen", inlet_temperature_k=60.0, inlet_pressure_pa=1.2e7, mass_flow_kg_s=4.0)}


@cache
def design():
    return design_cooling_channels(arguments(), RANGES, LIMITS, heat_flux_band=BAND)


class Band(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.robust_cooling_channels#optimum", oracle={"kind": "hand_derivation", "revision": "definition of the limits"})
    def test_the_wall_holds_at_both_ends_and_between(self):
        """The upper end decides, and it stands at the limit."""
        found = design()
        self.assertTrue(found.optimum.converged and found.nominal_optimum.converged)
        walls = {name: item.maximum_hot_wall_temperature_k for name, item in found.cooling.items()}
        self.assertAlmostEqual(walls["high"], 900.0, delta=0.2)
        self.assertLess(walls["low"], walls["nominal"])
        self.assertLess(walls["nominal"], 800.0)
        self.assertLess(found.between, 1e-4)
        self.assertEqual({item.scenario for item in found.optimum.active if item.name.startswith("wall ") and item.price > 0.0}, {"high"})

    def test_the_design_for_the_calculated_flux_fails(self):
        found = design()
        assert found.nominal_at_high is not None
        self.assertGreater(found.nominal_at_high.maximum_hot_wall_temperature_k, 1000.0)
        self.assertGreater(found.price_pa, 0.0)
        self.assertAlmostEqual(found.price_pa, found.cooling["nominal"].coolant_pressure_drop_pa - 1e5 * found.nominal_optimum.objective, delta=1.0)

    def test_the_result_is_that_of_the_cooling_model(self):
        """The channels of the result, given to the cooling model by hand, show the same wall."""
        found = design()
        again = solve_regen_chamber(**{**arguments(), "channels": found.channels}, film_factors=1.35)
        self.assertAlmostEqual(again.maximum_hot_wall_temperature_k, found.cooling["high"].maximum_hot_wall_temperature_k, delta=1e-6)
        self.assertAlmostEqual(again.coolant_pressure_drop_pa, found.cooling["high"].coolant_pressure_drop_pa, delta=1e-3)

    @pytest.mark.ykn_claim("rpl.robust_cooling_channels#optimum", oracle={"kind": "hand_derivation", "revision": "every neighbouring design"})
    def test_no_neighbour_is_better(self):
        """Every small change of the six dimensions costs pressure or breaks a limit."""
        found, tried = design(), 0
        best = found.cooling["nominal"].coolant_pressure_drop_pa
        for name, (low, high) in (("width_m", RANGES.width_m), ("height_m", RANGES.height_m)):
            for place in range(3):
                for share in (0.98, 1.02):
                    column = list(getattr(found.channels, name))
                    column[place] = min(max(column[place] * share, low), high)
                    if column[place] == getattr(found.channels, name)[place]:
                        continue
                    channels = replace(found.channels, **{name: tuple(column)})
                    walls = solve_regen_chamber(**{**arguments(), "channels": channels}, film_factors=1.35)
                    loss = solve_regen_chamber(**{**arguments(), "channels": channels}, film_factors=1.0).coolant_pressure_drop_pa
                    slender = max(h / w for h, w in zip(channels.height_m, channels.width_m, strict=True))
                    tried += 1
                    self.assertTrue(loss > best - 1.0 or walls.maximum_hot_wall_temperature_k > 900.05 or slender > 8.0 * (1.0 + 1e-4), (name, place, share))
        self.assertGreater(tried, 7)

    @pytest.mark.ykn_claim("rpl.robust_cooling_channels#optimum", oracle={"kind": "hand_derivation", "revision": "second design with a hotter wall"})
    def test_price_of_a_kelvin(self):
        """The multiplier against a second design whose wall may be ten kelvin hotter."""
        warmer = design_cooling_channels(arguments(), RANGES, replace(LIMITS, wall_temperature_k=910.0), heat_flux_band=BAND)
        saved = (design().cooling["nominal"].coolant_pressure_drop_pa - warmer.cooling["nominal"].coolant_pressure_drop_pa) / 10.0
        self.assertAlmostEqual(design().price_of_a_kelvin_pa / saved, 1.0, delta=0.12)


class Limits(unittest.TestCase):
    def test_one_cross_section_costs_more(self):
        flat = design_cooling_channels(arguments(), replace(RANGES, tapered=False), LIMITS, heat_flux_band=BAND)
        self.assertEqual(len(set(flat.channels.width_m)), 1)
        self.assertGreater(flat.cooling["nominal"].coolant_pressure_drop_pa, design().cooling["nominal"].coolant_pressure_drop_pa)

    def test_a_search_with_few_stations_obeys_the_whole_contour(self):
        """Uncorrected, a search with every other station would leave the wall of all stations up to 20 K too hot or too cold."""
        contour = every_second_station(self._fine())
        few, one = {**arguments(), "contour": contour}, replace(RANGES, tapered=False)
        found, all_ = (design_cooling_channels(few, one, LIMITS, heat_flux_band=(1.0, 1.2), coarse_search=coarse) for coarse in (True, False))
        self.assertEqual(len(found.cooling["high"].stations), len(contour.stations))
        self.assertAlmostEqual(found.cooling["high"].maximum_hot_wall_temperature_k, 900.0, delta=1.0)
        self.assertAlmostEqual(found.optimum.objective / all_.optimum.objective, 1.0, delta=5e-3)
        self.assertAlmostEqual(found.channels.width_m[0] / all_.channels.width_m[0], 1.0, delta=5e-3)
        self.assertAlmostEqual(1e-5 * found.cooling["nominal"].coolant_pressure_drop_pa, found.optimum.objective, delta=1e-2)

    @staticmethod
    def _fine():
        return snapshot_thermal_contour(generate_nozzle_contour(contour="conical", throat_area_m2=0.01, area_ratio=8.0, gamma=arguments()["gas"].gamma,
                                                                chamber_radius_ratio=2.0, station_count=41))

    def test_a_thinner_wall_is_chosen_and_helps(self):
        thin = design_cooling_channels(arguments(), replace(RANGES, hot_wall_thickness_m=(0.5e-3, 1.5e-3)), LIMITS, heat_flux_band=BAND)
        self.assertAlmostEqual(thin.channels.hot_wall_thickness_m[0], 0.5e-3, delta=1e-9)
        self.assertLess(thin.cooling["nominal"].coolant_pressure_drop_pa, design().cooling["nominal"].coolant_pressure_drop_pa)

    def test_a_wall_that_cannot_hold(self):
        found = design_cooling_channels(arguments(), RANGES, ChannelLimits(wall_temperature_k=560.0), heat_flux_band=BAND, iterations=25)
        self.assertIn("no_feasible_design", [note.code for note in found.warnings])
        self.assertGreater(found.between, 0.0)

    def test_pressure_and_temperature_at_the_outlet(self):
        """With wide channels allowed the loss falls until the coolant limits decide."""
        free = design().cooling["nominal"].coolant_outlet_pressure_pa
        found = design_cooling_channels(arguments(), RANGES, replace(LIMITS, coolant_outlet_pressure_pa=0.99 * free, coolant_outlet_temperature_k=400.0),
                                        heat_flux_band=BAND)
        self.assertGreaterEqual(min(item.coolant_outlet_pressure_pa for item in found.cooling.values()), 0.99 * free * (1.0 - 1e-3))

    def test_default_limit_of_the_material(self):
        found = design_cooling_channels(arguments(), RANGES, ChannelLimits(), heat_flux_band=(1.0, 1.0))
        self.assertEqual(found.allowed_wall_temperature_k, 973.0)
        self.assertEqual(found.price_pa, 0.0)
        self.assertEqual(found.channels, found.nominal_channels)

    def test_inputs(self):
        for error, wrong in ((DomainError, {"heat_flux_band": (1.1, 1.3)}), (DomainError, {"heat_flux_band": (0.0, 1.3)}),
                             (DomainError, {"ranges": replace(RANGES, width_m=(2e-3, 1e-3))}), (InputError, {"ranges": replace(RANGES, width_m=1e-3)}),
                             (InputError, {"arguments": {**arguments(), "channels": 3}}), (DomainError, {"maximum_rounds": 1}),
                             (InputError, {"arguments": {**arguments(), "wall_material": None, "wall_thermal_conductivity_w_m_k": 300.0}, "limits": ChannelLimits()}),
                             (DomainError, {"limits": replace(LIMITS, coolant_mach=0.0)})):
            given = {"arguments": arguments(), "ranges": RANGES, "limits": LIMITS, "heat_flux_band": BAND, **wrong}
            with self.assertRaises(error, msg=str(wrong)):
                design_cooling_channels(given.pop("arguments"), given.pop("ranges"), given.pop("limits"), **given)


class WithALayer(unittest.TestCase):
    def test_every_scenario_has_a_layer_on_its_own_wall(self):
        """A layer solved anew on the channels of the result gives the same wall."""
        gas = equilibrium_layer_gas(REACTANTS, chamber_pressure_pa=PRESSURE, lowest_pressure_pa=PRESSURE / 1000.0)
        options = {"inlet_momentum_thickness_m": 1.0e-4}
        found = design_cooling_channels(arguments(), RANGES, LIMITS, heat_flux_band=(0.8, 1.2), layer_gas=gas, layer_options=options)
        self.assertLessEqual(found.layer_change, 5e-3)
        self.assertLessEqual(found.layer_rounds, 5)
        again = solve_layer_cooling(gas, {**arguments(), "channels": found.channels}, heat_flux_factor=1.2, **options)
        self.assertAlmostEqual(again.cooling.maximum_hot_wall_temperature_k, 900.0, delta=3.0)
        ratio = [high / low for high, low in zip(found.film_factors["high"], found.film_factors["low"], strict=True)]
        self.assertGreater(max(ratio), 1.51)  # 1.5 is the band alone; the layer on the hotter wall adds to it
        self.assertTrue(all(math.isfinite(value) for value in ratio))
        with self.assertRaises(InputError):
            design_cooling_channels({**arguments(), "film_factors": 0.8}, RANGES, LIMITS, heat_flux_band=(0.8, 1.2), layer_gas=gas)


if __name__ == "__main__":
    unittest.main()
