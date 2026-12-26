"""Every grid-based result states its numerical error, and the error holds against finer grids."""

from __future__ import annotations

import json
import math
import unittest

import pytest

from rocket_propulsion.api import acoustics_routes
from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.grid_error import three_grids, two_grids
from rocket_propulsion.heat_transfer import conduction, regen_chamber
from rocket_propulsion.heat_transfer.channel_wall import solve_channel_wall_section, wall_grid_error
from scripts import grid_error_calibration as calibration

STORED = json.loads(calibration.OUTPUT.read_text("utf-8"))
MODES = "/api/v1/acoustics/chamber-modes"
NEUTRAL = "/api/v1/acoustics/neutral-curve"


class Estimates(unittest.TestCase):
    def test_two_grids(self) -> None:
        self.assertEqual(two_grids(1.0, 3.0, factor=0.5), 1.0)
        self.assertEqual(two_grids(3.0, 3.0, factor=0.5, floor=0.1), 0.1 * 3.0)
        self.assertEqual(two_grids(3.0, -3.0, factor=0.0, floor=0.1, scale=20.0), 2.0)

    def test_three_grids_find_the_order(self) -> None:
        for order in (1.0, 1.5, 2.0):
            study = three_grids([5.0 + 0.3 * (1 / n) ** order for n in (10, 20, 40)], design_order=order)
            with self.subTest(order=order):
                self.assertEqual(study.behaviour, "converging")
                self.assertAlmostEqual(study.order, order, places=9)
                self.assertAlmostEqual(study.extrapolated, 5.0, places=12)
                self.assertAlmostEqual(study.error / abs(study.values[2] - 5.0), 1.25, places=9)

    def test_an_order_beside_the_design_order_widens_the_error(self) -> None:
        values = [5.0 + 0.3 / n for n in (10, 20, 40)]
        study = three_grids(values, design_order=2.0)
        self.assertAlmostEqual(study.order, 1.0, places=9)
        self.assertAlmostEqual(study.error / abs(values[2] - 5.0), 3.0, places=9)
        # A higher order than the scheme can have is not believed.
        fast = three_grids([5.0 + 0.3 / n ** 4 for n in (10, 20, 40)], design_order=2.0)
        self.assertAlmostEqual(fast.order, 4.0, places=9)
        self.assertGreater(fast.error, 3.0 * abs(fast.values[2] - 5.0))

    def test_values_that_do_not_converge(self) -> None:
        oscillating = three_grids((1.0, 2.0, 1.5), design_order=2.0)
        self.assertEqual((oscillating.behaviour, oscillating.order, oscillating.error), ("oscillating", None, 1.0))
        lost = three_grids((1.0, 2.0, 4.0), design_order=2.0)
        self.assertEqual((lost.behaviour, lost.extrapolated, lost.error), ("not_converged", None, 3.0))
        still = three_grids((1.0, 2.0, 2.0), design_order=2.0)
        self.assertEqual((still.behaviour, still.error), ("converging", 0.0))
        for arguments in (((1.0, 2.0), {"design_order": 2.0}), ((1.0, 2.0, math.nan), {"design_order": 2.0}),
                          ((1.0, 2.0, 3.0), {"design_order": 0.0}),
                          ((1.0, 2.0, 3.0), {"design_order": 2.0, "refinement": 1.0})):
            with self.subTest(arguments=arguments), self.assertRaises(DomainError):
                three_grids(arguments[0], **arguments[1])


class Calibration(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.regen_chamber#numerical_error", scope={"case": {"set": ["200 random chambers"]}},
                           oracle={"kind": "manufactured_universe", "revision": "the same chambers with 161 stations"})
    def test_all_six_kinds_hold_their_error_in_95_percent_of_200_cases(self) -> None:
        self.assertEqual(set(STORED), set(calibration.CHECKS))
        for name, found in STORED.items():
            self.assertEqual(found["cases"], 200)
            for quantity, summary in found["quantities"].items():
                with self.subTest(check=name, quantity=quantity):
                    self.assertGreaterEqual(summary["held_by_stated_error"], 0.95)

    def test_a_few_cases_again(self) -> None:
        for name in calibration.CHECKS:
            found = calibration.run(name, cases=1 if name in ("contour", "nozzle_kinetics") else 3, seed=7)
            for quantity, summary in found["quantities"].items():
                with self.subTest(check=name, quantity=quantity):
                    # Of a few cases one or two may miss; the errors must be those of the full run.
                    self.assertGreaterEqual(summary["held_by_stated_error"], 0.6)
                    self.assertLessEqual(summary["median_error"],
                                         max(1e-12, 4.0 * STORED[name]["quantities"][quantity]["error_95_percent"]))


class Routes(unittest.TestCase):
    """The same statement in the answers of the API, against a request for a finer grid where there is one."""

    def test_cooling(self) -> None:
        default = dispatch_calculation("/api/v1/regen-chamber", {})
        fine = dispatch_calculation("/api/v1/regen-chamber", {"station_count": 161})
        for name in ("maximum_hot_wall_temperature_k", "total_heat_load_w", "coolant_outlet_temperature_k",
                     "coolant_pressure_drop_pa"):
            with self.subTest(name=name):
                self.assertLess(abs(default[name] - fine[name]), default["numerical_error"][name])
                self.assertLess(fine["numerical_error"][name], default["numerical_error"][name] + 1e-9)
        self.assertEqual(default["numerical_error"]["stations"], 21)

    def test_cooling_with_the_two_dimensional_wall_adds_the_error_of_the_section(self) -> None:
        answer = dispatch_calculation("/api/v1/regen-chamber", {"wall_model": "2d"})
        errors = [station["wall_section_error_k"] for station in answer["stations"]]
        self.assertTrue(all(0.0 < error < 20.0 for error in errors))
        hottest = max(answer["stations"], key=lambda item: item["hot_wall_temperature_k"])
        self.assertGreater(answer["numerical_error"]["maximum_hot_wall_temperature_k"], hottest["wall_section_error_k"])
        fin = dispatch_calculation("/api/v1/regen-chamber", {})
        self.assertTrue(all(station["wall_section_error_k"] is None for station in fin["stations"]))

    def test_modes(self) -> None:
        for request in ({"gas_profile": "layered"}, {"combustion_distribution": "uniform"},
                        {"gas_profile": "layered", "combustion_planes": 4},
                        {"combustion_distribution": "vaporization", "combustion_planes": 1}):
            default = dispatch_calculation(MODES, request)
            fine = {mode["name"]: mode for mode in
                    dispatch_calculation(MODES, {**request, "combustion_planes": 80})["modes"]}
            for mode in default["modes"]:
                with self.subTest(request=request, mode=mode["name"]):
                    reference = fine[mode["name"]]
                    self.assertLessEqual(abs(mode["frequency_hz"] - reference["frequency_hz"]),
                                         mode["frequency_numerical_error_hz"])
                    self.assertLessEqual(abs(mode["growth_rate_s"] - reference["growth_rate_s"]),
                                         mode["growth_rate_numerical_error_s"])
            least = next(mode for mode in default["modes"] if mode["name"] == default["least_stable"]["name"])
            for key in ("frequency_numerical_error_hz", "growth_rate_numerical_error_s"):
                self.assertEqual(default["least_stable"][key], least[key])

    def test_a_flame_at_the_face_has_no_grid(self) -> None:
        answer = dispatch_calculation(MODES, {})
        self.assertTrue(all(mode["frequency_numerical_error_hz"] == 0.0 for mode in answer["modes"]))
        curve = dispatch_calculation(NEUTRAL, {})["curves"][0]
        self.assertEqual(curve["minimum_interaction_index_numerical_error"], 0.0)

    def test_neutral_curve(self) -> None:
        for planes in (4, 20):
            curve = dispatch_calculation(NEUTRAL, {"gas_profile": "layered", "combustion_planes": planes})["curves"][0]
            fine = dispatch_calculation(NEUTRAL, {"gas_profile": "layered", "combustion_planes": 80})["curves"][0]
            with self.subTest(planes=planes):
                self.assertLess(abs(curve["minimum_interaction_index"] - fine["minimum_interaction_index"]),
                                curve["minimum_interaction_index_numerical_error"])

    def test_two_and_three_planes_are_not_halved(self) -> None:
        for planes in (2, 3, 7):
            with self.subTest(planes=planes):
                request = {"combustion_distribution": "vaporization", "combustion_planes": planes}
                fine = {mode["name"]: mode for mode in
                        dispatch_calculation(MODES, {**request, "combustion_planes": 80})["modes"]}
                for mode in dispatch_calculation(MODES, request)["modes"]:
                    self.assertLessEqual(abs(mode["frequency_hz"] - fine[mode["name"]]["frequency_hz"]),
                                         mode["frequency_numerical_error_hz"])
                    self.assertLessEqual(abs(mode["growth_rate_s"] - fine[mode["name"]]["growth_rate_s"]),
                                         mode["growth_rate_numerical_error_s"])

    def test_the_finest_request_still_states_an_error(self) -> None:
        request = {"gas_profile": "layered", "combustion_planes": acoustics_routes.MAXIMUM_PLANES}
        for mode in dispatch_calculation(MODES, request)["modes"]:
            self.assertGreater(mode["frequency_numerical_error_hz"], 0.0)
        with self.assertRaises(DomainError):
            dispatch_calculation(MODES, {**request, "combustion_planes": acoustics_routes.MAXIMUM_PLANES + 1})

    def test_conduction_and_kinetics(self) -> None:
        answer = dispatch_calculation("/api/v1/heat-conduction", {})
        self.assertLess(answer["numerical_error"]["final_hot_surface_k"], 0.2)
        self.assertGreater(answer["numerical_error"]["largest_surface_k"], 1.0)
        losses = dispatch_calculation("/api/v1/combustion-losses", {})
        error = losses["kinetics"]["numerical_error"]["vacuum_specific_impulse_s"]
        self.assertTrue(0.0 < error < 1e-3)


class Refusals(unittest.TestCase):
    def test_grids_that_cannot_be_halved(self) -> None:
        section = {"pitch_m": 2e-3, "channel_width_m": 1e-3, "channel_height_m": 3e-3, "hot_wall_thickness_m": 1e-3,
                   "thermal_conductivity_w_m_k": 300.0, "gas_coefficient_w_m2_k": 1e4, "recovery_temperature_k": 3000.0,
                   "coolant_coefficient_w_m2_k": 5e4, "coolant_temperature_k": 200.0, "cells_wall": 5}
        with self.assertRaises(InputError):
            wall_grid_error(solve_channel_wall_section(**section), **section)
        wall = conduction.WallLayer(1e-3, 300.0, 3.5e6)
        surface = conduction.SurfaceHeatFlux(1e6)
        for options in ({"step_count": 11}, {"step_count": 10, "cells_per_layer": 7},
                        {"step_count": 10, "cells_per_layer": 4, "initial_temperature_k": [300.0] * 4}):
            arguments = {"initial_temperature_k": 300.0, "time_step_s": 1e-3, **options}
            result = conduction.solve_transient_wall([wall], conduction.WallGeometry("plane"), surface, **arguments)
            with self.subTest(options=options), self.assertRaises(InputError):
                conduction.transient_grid_error(result, [wall], conduction.WallGeometry("plane"), surface, **arguments)

    def test_a_solid_cylinder_has_no_inner_surface(self) -> None:
        wall, surface = conduction.WallLayer(1e-2, 50.0, 3.5e6), conduction.SurfaceHeatFlux(1e6)
        geometry = conduction.WallGeometry("cylinder", 0.0)
        options = {"initial_temperature_k": 300.0, "time_step_s": 1e-2, "step_count": 20}
        result = conduction.solve_transient_wall([wall], geometry, surface, **options)
        error = conduction.transient_grid_error(result, [wall], geometry, surface, **options)
        self.assertIsNone(error.final_inner_surface_k)
        self.assertGreater(error.final_outer_surface_k, 0.0)

    def test_thinned_contour_keeps_ends_and_throat(self) -> None:
        shape = regen_chamber.snapshot_thermal_contour(calibration.generate_nozzle_contour(
            contour="conical", throat_area_m2=0.01, area_ratio=8.0, gamma=1.2, station_count=45))
        thin = regen_chamber.every_second_station(shape)
        self.assertLessEqual(len(thin.stations), len(shape.stations) // 2 + 2)
        for pick in (min, max):
            self.assertEqual(pick(station.x_m for station in thin.stations),
                             pick(station.x_m for station in shape.stations))
        self.assertEqual(min(station.area_ratio for station in thin.stations),
                         min(station.area_ratio for station in shape.stations))


if __name__ == "__main__":
    unittest.main()
