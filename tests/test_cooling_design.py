"""Channels that hold for a band of the heat flux: limits, prices and what is left out."""

from __future__ import annotations

import math
import unittest
from dataclasses import replace
from functools import cache
from unittest import mock

import numpy as np
import pytest

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.heat_transfer.layer_cooling import solve_layer_cooling
from rocket_propulsion.heat_transfer.layer_gas import equilibrium_layer_gas
from rocket_propulsion.heat_transfer.regen_chamber import (
    ChannelProfile,
    Coolant,
    CoolingChannels,
    every_second_station,
    hot_gas_from_reactants,
    solve_regen_chamber,
)
from rocket_propulsion.studies import cooling_design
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
    @pytest.mark.ykn_claim("rpl.robust_cooling_channels#optimum", scope={"case": {"set": ["band of the heat flux"]}}, oracle={"kind": "hand_derivation", "revision": "definition of the limits"})
    def test_the_wall_holds_at_both_ends_and_between(self):
        """The upper end decides, and it stands at the limit."""
        found = design()
        self.assertTrue(found.optimum.converged and found.nominal_optimum.converged)
        for optimum, scenarios in ((found.optimum, 3), (found.nominal_optimum, 1)):
            self.assertGreaterEqual(optimum.evaluations, 3 * scenarios)
            self.assertLess(optimum.evaluations, 60 * scenarios)
            self.assertGreater(optimum.iterations, 1)
        walls = {name: item.maximum_hot_wall_temperature_k for name, item in found.cooling.items()}
        self.assertAlmostEqual(walls["high"], 900.0, delta=0.2)
        self.assertLess(walls["low"], walls["nominal"])
        self.assertLess(walls["nominal"], 800.0)
        self.assertLess(found.between, 1e-4)
        self.assertEqual({item.scenario for item in found.optimum.active if item.name.startswith("wall ") and item.price > 0.0}, {"high"})

    def test_what_happens_inside_the_band(self):
        """``between`` is the largest value of a limit at nine heat fluxes between the ends. Here only the wall can decide."""
        found = design_cooling_channels(arguments(), RANGES, replace(LIMITS, largest_aspect_ratio=50.0), heat_flux_band=BAND)
        hottest = max(solve_regen_chamber(**{**arguments(), "channels": found.channels}, film_factors=0.7 + 0.065 * k).maximum_hot_wall_temperature_k
                      for k in range(1, 10))
        self.assertAlmostEqual(found.between, hottest / 900.0 - 1.0, delta=1e-9)
        self.assertLess(found.between, -0.005)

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

    def test_a_chamber_with_a_factor_of_its_own(self):
        """The band multiplies it: with 1.1 in the chamber and 1.2 at the upper end both designs meet 1.32 times the formula."""
        found = design_cooling_channels({**arguments(), "film_factors": 1.1}, RANGES, LIMITS, heat_flux_band=(1.0, 1.2))
        assert found.nominal_at_high is not None
        for channels, factor, result in ((found.nominal_channels, 1.32, found.nominal_at_high), (found.channels, 1.32, found.cooling["high"]),
                                         (found.channels, 1.1, found.cooling["nominal"])):
            again = solve_regen_chamber(**{**arguments(), "channels": channels}, film_factors=factor)
            self.assertAlmostEqual(result.maximum_hot_wall_temperature_k, again.maximum_hot_wall_temperature_k, delta=1e-6)

    @pytest.mark.ykn_claim("rpl.robust_cooling_channels#optimum", scope={"case": {"set": ["neighbouring designs"]}}, oracle={"kind": "hand_derivation", "revision": "every neighbouring design"})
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

    @pytest.mark.ykn_claim("rpl.robust_cooling_channels#optimum", scope={"case": {"set": ["a wall that may be ten kelvin hotter"]}}, oracle={"kind": "hand_derivation", "revision": "second design with a hotter wall"})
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

    def test_a_thinner_wall_is_chosen_and_helps(self):
        thin = design_cooling_channels(arguments(), replace(RANGES, hot_wall_thickness_m=(0.5e-3, 1.5e-3)), LIMITS, heat_flux_band=BAND)
        self.assertAlmostEqual(thin.channels.hot_wall_thickness_m[0], 0.5e-3, delta=1e-9)
        self.assertLess(thin.cooling["nominal"].coolant_pressure_drop_pa, design().cooling["nominal"].coolant_pressure_drop_pa)

    def test_every_limit_by_hand(self):
        """Helical channels that change along the wall, in a chamber with factors of its own on the heat flux: every limit from its definition, with the
        cross-sections between the three places from NumPy and the wall solved for the product of both factors."""
        own = [1.0 + 0.02 * k for k in range(len(arguments()["contour"].stations))]
        chamber = {**arguments(), "channels": replace(arguments()["channels"], helix_angle_deg=20.0), "film_factors": own}
        limits = replace(LIMITS, coolant_mach=0.25, coolant_outlet_pressure_pa=5.0e6, coolant_outlet_temperature_k=500.0)
        problem = cooling_design._Channels(chamber, RANGES, limits, {"nominal": 1.0, "high": 1.2})
        widths, heights = (1.6e-3, 1.4e-3, 2.0e-3), (5.0e-3, 4.0e-3, 3.0e-3)
        found = problem(dict(zip((item.name for item in problem.variables), widths + heights, strict=True)), "high")
        channels = ChannelProfile(problem.x, widths, heights, (0.8e-3,) * 3, 120, 1.0e-6, 20.0)
        walls = solve_regen_chamber(**{**chamber, "channels": channels, "film_factors": [1.2 * value for value in own]})
        self.assertAlmostEqual(found.objective, 1e-5 * walls.coolant_pressure_drop_pa, delta=1e-12 * found.objective)
        expected = {"coolant outlet temperature": walls.coolant_outlet_temperature_k / 500.0 - 1.0,
                    "coolant outlet pressure": 1.0 - walls.coolant_outlet_pressure_pa / 5.0e6}
        stations = chamber["contour"].stations
        throat = min(stations, key=lambda item: item.radius_m).x_m
        for item, wall in zip(stations, walls.stations, strict=True):
            width, height = (float(np.interp(item.x_m, (stations[0].x_m, throat, stations[-1].x_m), column)) for column in (widths, heights))
            land = 2.0 * math.pi * (item.radius_m + 0.8e-3) * math.cos(math.radians(20.0)) / 120 - width
            expected[f"wall {item.x_m:.6g}"] = wall.hot_wall_temperature_k / 900.0 - 1.0
            expected[f"coolant mach {item.x_m:.6g}"] = wall.coolant_mach / 0.25 - 1.0
            expected[f"land {item.x_m:.6g}"] = 1.0 - land / limits.smallest_land_m
            expected[f"aspect {item.x_m:.6g}"] = height / width / limits.largest_aspect_ratio - 1.0
        self.assertEqual(set(found.limits), set(expected))
        for name, value in expected.items():
            self.assertAlmostEqual(found.limits[name], value, delta=1e-12, msg=name)

    def test_changes_of_every_limit(self):
        """What the optimiser is told about the slopes, against differences between designs: all limits, all variables, both ends of the band."""
        limits = replace(LIMITS, coolant_outlet_pressure_pa=5.0e6, coolant_outlet_temperature_k=500.0)
        problem = cooling_design._Channels(arguments(), replace(RANGES, hot_wall_thickness_m=(0.5e-3, 1.5e-3)), limits, {"nominal": 1.0, "high": 1.35})
        design = {item.name: 1.2 * item.start for item in problem.variables}
        for scenario in problem.band:
            stated = problem.changes(design, scenario)
            self.assertEqual(list(stated), list(design))
            for name, value in design.items():
                more, less = (problem({**design, name: value * (1.0 + share)}, scenario) for share in (1e-4, -1e-4))
                self.assertEqual(list(stated[name].limits), list(more.limits))
                expected = {key: (more.limits[key] - less.limits[key]) / (2e-4 * value) for key in more.limits}
                for kind in ("wall", "coolant mach", "land", "aspect", "coolant outlet temperature", "coolant outlet pressure"):
                    keys = [key for key in expected if key.startswith(kind)]
                    self.assertTrue(keys)
                    size = max(1e-9 / value, *(abs(expected[key]) for key in keys))
                    for key in keys:
                        self.assertAlmostEqual(stated[name].limits[key] / size, expected[key] / size, delta=1e-5, msg=f"{scenario} {name} {key}")
                self.assertAlmostEqual(stated[name].objective * value, (more.objective - less.objective) / 2e-4, delta=1e-5 * more.objective)

    def test_limits_out_of_reach_are_named_at_once(self):
        """No search can lead to these: the answer is a refusal that names the limit."""
        for name, wrong in (("smallest_land_m", {"smallest_land_m": 4e-3}), ("largest_aspect_ratio", {"largest_aspect_ratio": 0.39}),
                            ("wall_temperature_k", {"wall_temperature_k": 60.0}), ("coolant_outlet_temperature_k", {"coolant_outlet_temperature_k": 60.0}),
                            ("coolant_outlet_pressure_pa", {"coolant_outlet_pressure_pa": 1.2e7})):
            with self.subTest(name), self.assertRaises(DomainError) as caught:
                design_cooling_channels(arguments(), RANGES, replace(LIMITS, **wrong), heat_flux_band=BAND)
            self.assertEqual((caught.exception.code, caught.exception.field), ("limit_out_of_reach", name))
        # 0.4 is the lowest channel over the widest one, and the narrowest channel leaves 2.39 mm at the throat.
        around = 2.0 * math.pi * (min(item.radius_m for item in arguments()["contour"].stations) + 0.8e-3) / 120
        for allowed in ({"largest_aspect_ratio": 0.4 * (1.0 + 1e-9)}, {"smallest_land_m": around - 0.6e-3 - 1e-9}):
            cooling_design._Channels(arguments(), RANGES, replace(LIMITS, **allowed), {"nominal": 1.0})
        with self.assertRaises(DomainError):
            cooling_design._Channels(arguments(), RANGES, replace(LIMITS, smallest_land_m=around - 0.6e-3 + 1e-9), {"nominal": 1.0})

    def test_a_start_that_cannot_be_solved(self):
        """The error says whether the start itself or an end of the band fails, and why."""
        narrow = {**arguments(), "channels": replace(arguments()["channels"], width_m=0.6e-3, height_m=1.0e-3)}
        with self.assertRaisesRegex(DomainError, "pressure drop") as caught:
            design_cooling_channels(narrow, RANGES, LIMITS, heat_flux_band=BAND)
        self.assertEqual((caught.exception.code, caught.exception.field), ("start_refused", "channels"))
        methane = {**arguments(), "coolant": Coolant(fluid="methane", inlet_temperature_k=120.0, inlet_pressure_pa=1.5e7, mass_flow_kg_s=6.0)}
        with self.assertRaisesRegex(DomainError, "At an end of the band.*viscosity") as caught:
            design_cooling_channels(methane, RANGES, LIMITS, heat_flux_band=(1.0, 3.0))
        self.assertEqual((caught.exception.code, caught.exception.field), ("start_refused", "heat_flux_band"))

    def test_a_contour_that_ends_at_the_throat(self):
        """Without a diverging part there is no third place: one width and one height."""
        contour = arguments()["contour"]
        throat = min(range(len(contour.stations)), key=lambda k: contour.stations[k].radius_m)
        short = {**arguments(), "contour": replace(contour, stations=contour.stations[:throat + 1])}
        found = design_cooling_channels(short, RANGES, LIMITS, heat_flux_band=(1.0, 1.0))
        self.assertEqual(len(found.channels.x_m), 2)
        self.assertEqual(len(set(found.channels.width_m)), 1)
        self.assertLess(found.cooling["nominal"].maximum_hot_wall_temperature_k, 900.2)

    def test_a_wall_that_cannot_hold(self):
        """If the calculated heat flux alone leaves no design, the band leaves none: the best one is shown with a warning, and there is no second search."""
        found = design_cooling_channels(arguments(), RANGES, ChannelLimits(wall_temperature_k=560.0), heat_flux_band=BAND, iterations=25)
        codes = [note.code for note in found.warnings]
        self.assertIn("no_feasible_design", codes)
        self.assertNotIn("ends_do_not_decide", codes)  # inside the band the limit is broken by less than at its upper end
        self.assertIs(found.optimum, found.nominal_optimum)
        self.assertGreater(found.cooling["high"].maximum_hot_wall_temperature_k, found.cooling["nominal"].maximum_hot_wall_temperature_k)
        self.assertGreater(found.between, 0.0)

    def test_no_design_and_no_solution_at_the_end_of_the_band(self):
        methane = {**arguments(), "coolant": Coolant(fluid="methane", inlet_temperature_k=120.0, inlet_pressure_pa=1.5e7, mass_flow_kg_s=6.0)}
        with self.assertRaisesRegex(DomainError, "No design was found.*viscosity") as caught:
            design_cooling_channels(methane, RANGES, replace(LIMITS, wall_temperature_k=500.0), heat_flux_band=(1.0, 3.0), iterations=25)
        self.assertEqual((caught.exception.code, caught.exception.field), ("no_feasible_design", "heat_flux_band"))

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
        options = {"inlet_momentum_thickness_m": 1.0e-4, "nodes": 50, "spacing": 0.12}  # a coarse grid; the statement holds on every grid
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

    def test_the_rounds_end_when_no_station_moves(self):
        """The largest change of the heat flux at any station in any scenario decides. In the second round one station still moves by 3 %."""
        problem = cooling_design._Channels(arguments(), RANGES, LIMITS, {"nominal": 1.0, "high": 1.2})
        optimum, count = design().optimum, len(problem.places)
        still, moved = [1.1] * count, [1.1] * (count - 1) + [1.1 * 1.03]
        rounds = iter([still, still, still, moved, still, moved])  # nominal and high of three rounds
        settled = []
        with mock.patch.object(cooling_design, "solve_layer_cooling", side_effect=lambda *_, **__: mock.Mock(film_factors=tuple(next(rounds)))), \
                mock.patch.object(cooling_design, "optimise", side_effect=lambda *_, **__: settled.append(1) or optimum):
            found = cooling_design._settle(problem, ("nominal", "high"), optimum.values, mock.Mock(), {}, {}, 5e-3, 8)
        self.assertEqual((found.rounds, len(settled), found.change), (3, 2, 0.0))
        self.assertEqual(found.factors, {"nominal": tuple(still), "high": tuple(moved)})
        self.assertEqual(found.optimum.iterations, 2 * optimum.iterations)


if __name__ == "__main__":
    unittest.main()
