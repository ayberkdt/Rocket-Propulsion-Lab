"""Routes of the boundary layer, the cooled wall under it, the channel design, the coaxial flame, Pogo and the STEP export."""

from __future__ import annotations

import csv
import io
import math
import unittest
from functools import cache
from itertools import pairwise

from rocket_propulsion.api.layer_routes import layer_gas_of
from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.heat_transfer.nozzle_layer import (
    nozzle_edge,
    solve_nozzle_layer,
    thickness_behind_cylinder,
)
from tests.test_route_examples import EXAMPLES


@cache
def answer(route: str, **fields):
    return dispatch_calculation(f"/api/v1/{route}", fields)


class NozzleLayer(unittest.TestCase):
    def test_the_load_is_the_flux_along_the_wall(self):
        data = answer("nozzle-layer")
        rows = data["stations"]
        for flux, load in (("heat_flux_w_m2", "heat_load_w"), ("bartz_heat_flux_w_m2", "bartz_heat_load_w")):
            total = math.fsum(math.pi * (a["radius_m"] * a[flux] + b["radius_m"] * b[flux]) * (b["distance_m"] - a["distance_m"])
                              for a, b in pairwise(rows))
            self.assertAlmostEqual(total / data[load], 1.0, delta=5e-3)
        self.assertEqual(data["peak_heat_flux_w_m2"], max(row["heat_flux_w_m2"] for row in rows))
        self.assertAlmostEqual(data["loss"]["loss_s"], data["loss"]["ideal_vacuum_specific_impulse_s"] - data["loss"]["vacuum_specific_impulse_s"], delta=1e-9)
        self.assertLess(data["energy_error"], 5e-3)
        low, high = data["measured_heat_load_w"]
        self.assertAlmostEqual(low / data["heat_load_w"], 0.7, delta=1e-12)
        self.assertAlmostEqual(high / data["heat_load_w"], 1.35, delta=1e-12)

    def test_the_area_that_the_layer_leaves(self):
        """Exit over throat without the displacement thicknesses, from the table of the answer; and the first cell lies inside the viscous sublayer."""
        data = answer("nozzle-layer")
        throat, leaving = min(data["stations"], key=lambda row: row["radius_m"]), data["stations"][-1]
        free = [row["radius_m"] ** 2 - 2.0 * row["radius_m"] * row["displacement_thickness_m"] for row in (leaving, throat)]
        self.assertAlmostEqual(data["loss"]["effective_area_ratio"], free[0] / free[1], delta=1e-9)
        cells = [row["first_cell"] for row in data["stations"][1:]]
        self.assertGreater(min(cells), 0.0)
        self.assertLess(max(cells), 1.0)

    def test_the_table_of_the_gas_covers_the_nozzle(self):
        """It reaches from the chamber to 2.5 times below the exit pressure of the one-dimensional flow, found here by halving."""
        gamma, wanted, low, high = 1.2, 40.0, 1.0, 20.0
        for _ in range(80):
            mach = 0.5 * (low + high)
            area = ((2.0 + 0.2 * mach**2) / 2.2) ** (2.2 / 0.4) / mach
            low, high = (mach, high) if area < wanted else (low, mach)
        gas = layer_gas_of("LOX_LH2", 6.0, 7.0e6, area_ratio=wanted, gamma=gamma)
        self.assertAlmostEqual(gas.pressures_pa[0] * 2.5 / (7.0e6 * (1.0 + 0.1 * mach**2) ** (-gamma / 0.2)), 1.0, delta=1e-9)
        self.assertAlmostEqual(gas.pressures_pa[-1] / 7.0e6, 1.0, delta=1e-12)

    def test_only_the_closure_that_was_compared_carries_a_range(self):
        for fields in ({"closure": "two_layer"}, {"wall": "adiabatic"}):
            with self.subTest(fields=fields):
                self.assertIsNone(answer("nozzle-layer", **fields)["measured_heat_load_w"])
        bare = answer("nozzle-layer", wall="adiabatic")
        self.assertEqual(bare["heat_load_w"], 0.0)
        self.assertIsNone(bare["bartz_heat_load_w"])
        self.assertLess(bare["loss"]["loss_s"], answer("nozzle-layer")["loss"]["loss_s"])
        self.assertIn("closure_at_a_cold_wall", {item["code"] for item in answer("nozzle-layer", closure="two_layer")["warnings"]})

    def test_a_longer_chamber_takes_more_heat_and_leaves_a_thicker_layer(self):
        short, long = (answer("nozzle-layer", chamber_length_m=length) for length in (0.0, 0.3))
        self.assertGreater(long["heat_load_w"], short["heat_load_w"])
        self.assertLess(long["peak_x_m"], 0.05)
        exits = [data["stations"][-1]["momentum_thickness_m"] for data in (short, long)]
        self.assertGreater(exits[1], exits[0])
        stub = answer("nozzle-layer", chamber_length_m=0.002)  # shorter than the first step along the wall
        self.assertGreater(stub["heat_load_w"], short["heat_load_w"])
        self.assertLess(stub["heat_load_w"], 1.02 * short["heat_load_w"])

    def test_refusals(self):
        for fields in ({"contour": "rao"}, {"wall": "cold"}, {"closure": "none"}, {"chemistry": "slow"}):
            with self.subTest(fields=fields), self.assertRaises(InputError):
                answer("nozzle-layer", **fields)
        for fields in ({"chamber_length_m": -0.1}, {"chamber_length_m": 1.0e3}, {"area_ratio": 1.0}):
            with self.subTest(fields=fields), self.assertRaises(DomainError):
                answer("nozzle-layer", **fields)


class LayerBehindCylinder(unittest.TestCase):
    def test_a_layer_begun_with_the_thickness_is_that_of_the_whole_chamber(self):
        contour = generate_nozzle_contour(contour="conical", throat_area_m2=0.01, area_ratio=8.0, gamma=1.2, chamber_radius_ratio=2.0, station_count=81)
        x, radius = [item.x_m for item in contour.stations], [item.radius_m for item in contour.stations]
        gas = layer_gas_of("LOX_LH2", 5.5, 4.0e6, area_ratio=8.0, gamma=1.2)
        front = [x[0] - 0.2 * (1.0 - k / 40) for k in range(40)]
        whole = solve_nozzle_layer(gas, nozzle_edge(gas, 4.0e6, [*front, *x], [radius[0]] * 40 + radius), 800.0)
        begun = thickness_behind_cylinder(gas, 4.0e6, length_m=0.2, radius_m=radius[0], throat_radius_m=min(radius), wall_temperature_k=800.0)
        part = solve_nozzle_layer(gas, nozzle_edge(gas, 4.0e6, x, radius), 800.0, inlet_momentum_thickness_m=begun)
        for place in (-0.05, -0.02, 0.0, 0.1, 0.3):
            with self.subTest(place=place):
                self.assertAlmostEqual(part.along(place, "heat_flux_w_m2") / whole.along(place, "heat_flux_w_m2"), 1.0, delta=0.02)

    def test_a_cylinder_given_by_its_two_ends(self):
        """A cubic through points at very different distances runs away from the wall; the radius even became negative."""
        contour = generate_nozzle_contour(contour="conical", throat_area_m2=0.01, area_ratio=8.0, gamma=1.2, chamber_radius_ratio=2.0, station_count=81)
        x, radius = [item.x_m for item in contour.stations], [item.radius_m for item in contour.stations]
        gas = layer_gas_of("LOX_LH2", 5.5, 4.0e6, area_ratio=8.0, gamma=1.2)
        edge = nozzle_edge(gas, 4.0e6, [x[0] - 0.5, *x], [radius[0], *radius])
        for place, value in zip(edge.x_m, edge.radius_m, strict=True):
            if place < x[0]:
                self.assertAlmostEqual(value / radius[0], 1.0, delta=0.02)
        with self.assertRaises(DomainError):
            thickness_behind_cylinder(gas, 4.0e6, length_m=0.2, radius_m=0.05, throat_radius_m=0.05, wall_temperature_k=800.0)


class CooledWall(unittest.TestCase):
    def test_the_factor_is_on_the_heat_flux(self):
        plain, more = answer("regen-chamber"), answer("regen-chamber", heat_flux_factor=1.2)
        self.assertGreater(more["maximum_hot_wall_temperature_k"], plain["maximum_hot_wall_temperature_k"] + 50.0)
        self.assertIsNone(plain["layer"])
        self.assertNotIn("table", plain)
        slopes = {item["input"]: item for item in answer("regen-chamber", derivatives="true")["derivatives"]}
        step = [answer("regen-chamber", heat_flux_factor=factor)["maximum_hot_wall_temperature_k"] for factor in (0.999, 1.001)]
        self.assertAlmostEqual(slopes["heat_flux_factor"]["maximum_hot_wall_temperature_k_per_unit"] / ((step[1] - step[0]) / 0.002), 1.0, delta=1e-3)

    def test_the_layer_gives_the_heat_flux_and_the_table_carries_it(self):
        data = answer("regen-chamber", gas_side="boundary_layer", include_table="true")
        rows = list(csv.DictReader(io.StringIO(data["table"])))
        self.assertEqual(len(rows), len(data["stations"]))
        self.assertEqual([float(row["heat_flux_w_m2"]) for row in rows], [item["heat_flux_w_m2"] for item in sorted(data["stations"], key=lambda i: i["x_m"])])
        self.assertEqual(len(data["layer"]["heat_flux_over_bartz"]), len(rows))
        self.assertGreater(data["layer"]["loss_s"], 1.0)
        self.assertIn("boundary_layer_gas_side", {item["code"] for item in data["warnings"]})
        # The grid error is that of a march under the same layer, so it stays small.
        self.assertLess(data["numerical_error"]["total_heat_load_w"], 0.05 * data["total_heat_load_w"])

    def test_refusals(self):
        for fields in ({"gas_side": "wind"}, {"gas_side": "boundary_layer", "derivatives": "true"}, {"gas_side": "boundary_layer", "closure": "none"}):
            with self.subTest(fields=fields), self.assertRaises(InputError):
                answer("regen-chamber", **fields)


class ChannelDesign(unittest.TestCase):
    def test_the_robust_design_holds_and_the_nominal_one_does_not(self):
        data = answer("cooling-channels", **EXAMPLES["/api/v1/cooling-channels"])
        self.assertAlmostEqual(data["robust"]["wall_temperature_at_upper_end_k"], 900.0, delta=1.0)
        self.assertAlmostEqual(data["nominal"]["wall_temperature_k"], 900.0, delta=1.0)
        self.assertGreater(data["nominal"]["wall_temperature_at_upper_end_k"], 950.0)
        self.assertAlmostEqual(data["price_pa"], data["robust"]["pressure_drop_pa"] - data["nominal"]["pressure_drop_pa"], delta=2e3)
        self.assertEqual(data["highest_heat_flux_factor"], 1.2)
        self.assertEqual({(item["limit"], item["heat_flux"]) for item in data["limits_that_decide"]}, {("wall temperature", "high"), ("aspect ratio", "nominal")})
        self.assertTrue(data["search"]["converged"])
        widths = {item["width_m"] for item in data["robust"]["channels"]}
        self.assertEqual(len(widths), 1)
        for name in ("robust", "nominal"):  # the coolant enters at the exit of the nozzle with 120 bar and leaves at the injector
            for drop, rows in (("pressure_drop_pa", "stations"), ("pressure_drop_at_upper_end_pa", "stations_at_upper_end")):
                self.assertAlmostEqual(data[name][drop], 1.2e7 - data[name][rows][0]["coolant_pressure_pa"], delta=1e-3)
        # One per cent more room for the wall is nine kelvin.
        self.assertAlmostEqual(sum(item["price_pa_per_percent"] for item in data["limits_that_decide"] if item["limit"] == "wall temperature")
                               / (9.0 * data["price_of_a_kelvin_pa"]), 1.0, delta=1e-9)
        self.assertEqual(len(data["robust"]["stations"]), 41)

    def test_refusals(self):
        example = EXAMPLES["/api/v1/cooling-channels"]
        for fields in ({"wall_model": "2d"}, {"gas_side": "wind"}, {"channel_shape": "round"}):
            with self.subTest(fields=fields), self.assertRaises(InputError):
                answer("cooling-channels", **{**example, **fields})
        for field, value in (("highest_heat_flux_factor", 0.9), ("minimum_channel_width_m", 0.003), ("minimum_channel_height_m", 0.02), ("smallest_land_m", -1.0),
                             ("smallest_land_m", 0.004), ("largest_aspect_ratio", 0.1), ("wall_temperature_limit_k", 55.0)):
            with self.subTest(field=field), self.assertRaises(DomainError) as caught:
                answer("cooling-channels", **{**example, field: value})
            self.assertEqual(caught.exception.field, field)
        for field, fields in (("highest_heat_flux_factor", {"highest_heat_flux_factor": 3.0}), ("channel_width_m", {"channel_width_m": 7e-4, "channel_height_m": 1.2e-3})):
            with self.subTest(field=field, start=True), self.assertRaises(DomainError) as caught:
                answer("cooling-channels", **fields)
            self.assertEqual((caught.exception.code, caught.exception.field), ("start_refused", field))


class Flame(unittest.TestCase):
    def test_the_curve_passes_through_the_element(self):
        data = answer("injection/coaxial-flame")
        gap = 0.5 * (0.0045 - 0.004)
        point = min(data["gap_curve"], key=lambda item: abs(item["gap_m"] - gap))
        self.assertAlmostEqual(point["gap_m"], gap, delta=1e-12)
        self.assertAlmostEqual(point["length_m"], data["flame"]["length_m"], delta=1e-12)
        lengths = [item["length_m"] for item in data["gap_curve"] if item["length_m"] is not None]
        self.assertEqual(lengths, sorted(lengths))
        self.assertEqual(data["burned"][-1]["longest"], 1.0)
        self.assertEqual(data["burned"][0]["nominal"], 0.0)
        self.assertAlmostEqual(42 * (data["element"]["oxidizer_mass_flow_kg_s"] + data["element"]["fuel_mass_flow_kg_s"]), 5.56, delta=1e-12)

    def test_the_numbers_of_the_element(self):
        """Velocities from mass, density and diameter; momentum, excess and length from them and the constant of the laboratory flames."""
        data = answer("injection/coaxial-flame")
        element, flame = data["element"], data["flame"]
        oxidizer = element["oxidizer_mass_flow_kg_s"] / (element["oxidizer_density_kg_m3"] * 0.25 * math.pi * 0.0036**2)
        fuel = element["fuel_mass_flow_kg_s"] / (element["fuel_density_kg_m3"] * 0.25 * math.pi * (0.0045**2 - 0.004**2))
        push = [flame["effective_density_kg_m3"] * fuel**2, element["fuel_density_kg_m3"] * fuel**2]
        effective, plain = (value / (element["oxidizer_density_kg_m3"] * oxidizer**2) for value in push)
        for found, expected in ((element["oxidizer_velocity_m_s"], oxidizer), (element["fuel_velocity_m_s"], fuel), (element["velocity_ratio"], fuel / oxidizer),
                                (flame["momentum_flux_ratio"], plain), (flame["effective_momentum_flux_ratio"], effective),
                                (flame["length_m"], 5.4 * 0.0036 / (flame["stoichiometric_volume_fraction"] * math.sqrt(effective)))):
            self.assertAlmostEqual(found / expected, 1.0, delta=1e-12)
        self.assertAlmostEqual(flame["inner_excess"], 4.0 / (15.9994 / 2.01588), delta=1e-5)  # one mole of oxygen burns two of hydrogen

    def test_a_wide_gap_has_no_flame(self):
        data = answer("injection/coaxial-flame", annulus_outer_diameter_m=0.012)
        self.assertIsNone(data["gap_curve"][-1]["length_m"])

    def test_refusals(self):
        with self.assertRaises(InputError):
            answer("injection/coaxial-flame", propellant_pair="LOX_RP1")
        self.assertGreater(answer("injection/coaxial-flame", propellant_pair="LOX_CH4")["flame"]["length_m"], 0.0)
        for field, value, code in (("oxidizer_fuel_ratio", 8.5, "open_flame"), ("post_outer_diameter_m", 0.003, None), ("annulus_outer_diameter_m", 0.0039, None),
                                   ("annulus_outer_diameter_m", 0.02, "slow_annulus"), ("oxidizer_temperature_k", 20.0, None), ("fuel_temperature_k", 5.0, None)):
            with self.subTest(field=field, value=value), self.assertRaises(DomainError) as caught:
                answer("injection/coaxial-flame", **{field: value})
            self.assertEqual(caught.exception.field, field)
            self.assertIn(caught.exception.code, (code, "physical_domain"))


class Pogo(unittest.TestCase):
    def test_the_needed_damping_holds_the_oscillation(self):
        """The vehicle of the guide: 1.38 times its damping would be neutral."""
        data = answer("acoustics/pogo")
        self.assertGreater(data["worst"]["growth_rate_1_s"], 0.0)
        self.assertAlmostEqual(data["margin"]["needed_damping_over_given"], 1.38, delta=0.01)
        held = answer("acoustics/pogo", structural_damping_ratio=data["margin"]["needed_damping_ratio"])
        self.assertAlmostEqual(held["worst"]["growth_rate_1_s"], 0.0, delta=1e-4)
        self.assertAlmostEqual(data["margin"]["damping_margin_db"], -20.0 * math.log10(data["margin"]["needed_damping_over_given"]), delta=1e-9)
        first = answer("acoustics/pogo", structural_damping_ratio=data["margin"]["first_order_damping_ratio"])
        self.assertLess(abs(first["worst"]["growth_rate_1_s"]), 0.1 * data["worst"]["growth_rate_1_s"])

    def test_the_curves_meet_the_vehicle(self):
        data = answer("acoustics/pogo", oxidizer_accumulator_volume_m3=0.002)
        row = min(data["accumulator_curves"]["oxidizer"], key=lambda item: abs(item["volume_m3"] - 0.002))
        self.assertAlmostEqual(row["growth_rate_1_s"], data["worst"]["growth_rate_1_s"], delta=1e-9)
        bare = data["accumulator_curves"]["oxidizer"][0]
        self.assertEqual(bare["volume_m3"], 0.0)
        self.assertAlmostEqual(bare["growth_rate_1_s"], answer("acoustics/pogo")["worst"]["growth_rate_1_s"], delta=1e-9)
        curve = data["frequency_curve"]
        self.assertEqual((len(curve), curve[0]["structural_frequency_hz"], curve[-1]["structural_frequency_hz"]), (41, 6.35, 25.4))
        beside = sorted(curve, key=lambda item: abs(item["structural_frequency_hz"] - 12.7))[:2]
        rates = [item["growth_rate_1_s"] for item in beside]
        self.assertTrue(min(rates) - 0.05 < data["worst"]["growth_rate_1_s"] < max(rates) + 0.05, (rates, data["worst"]))

    def test_an_error_names_the_field_of_the_request(self):
        for field, value in (("fuel_line_length_m", -1.0), ("oxidizer_line_sound_speed_m_s", -5.0), ("structural_damping_ratio", 0.0),
                             ("oxidizer_accumulator_volume_m3", -0.01), ("fuel_accumulator_pressure_pa", -1.0), ("accumulator_heat_capacity_ratio", 0.0)):
            with self.subTest(field=field), self.assertRaises(DomainError) as caught:
                answer("acoustics/pogo", **{"fuel_accumulator_volume_m3": 0.01, field: value})
            self.assertEqual(caught.exception.field, field)

    def test_a_window_without_modes_is_no_stability(self):
        data = answer("acoustics/pogo", fuel_line_area_m2=1e5)
        self.assertEqual((data["modes"], data["worst"], data["margin"]["needed_damping_ratio"]), ([], None, None))
        self.assertIn("no_mode_in_window", {item["code"] for item in data["warnings"]})

    def test_a_line_without_sound_speed_moves_as_one_mass(self):
        data = answer("acoustics/pogo", oxidizer_line_sound_speed_m_s=0)
        self.assertIn("line_as_one_mass", {item["code"] for item in data["warnings"]})


class Step(unittest.TestCase):
    def test_body_and_wall(self):
        base = {"throat_area_m2": 0.01, "area_ratio": 8.0, "gamma": 1.2, "include_exports": "true"}
        body, wall = answer("nozzle-contour", **base), answer("nozzle-contour", **base, step_wall_thickness_m=0.003)
        for data in (body, wall):
            self.assertTrue(data["exports"]["step"].startswith("ISO-10303-21;"))
        self.assertNotEqual(body["exports"]["step"], wall["exports"]["step"])
        self.assertEqual(body["exports"]["stl"], wall["exports"]["stl"])
        for thickness, code in ((-1.0, "physical_domain"), (1.0, "wall_folds")):
            with self.assertRaises(DomainError) as refused:
                answer("nozzle-contour", **base, step_wall_thickness_m=thickness)
            self.assertEqual((refused.exception.code, refused.exception.field), (code, "step_wall_thickness_m"))


if __name__ == "__main__":
    unittest.main()
