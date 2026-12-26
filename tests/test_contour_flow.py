"""Axisymmetric flow through nozzle contours: exact source flow, cones, bells and refusals."""

import dataclasses
import unittest
from itertools import pairwise
from math import atan, cos, pi, radians, sin, sqrt, tan

import pytest

from rocket_propulsion.api.routes import calculate_nozzle_contour_route
from rocket_propulsion.compressible.isentropic import mach_from_isentropic
from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.geometry import (
    compare_nozzle_contours,
    contour_wall_pressure,
    generate_moc_nozzle,
    generate_nozzle_contour,
    generate_rao_contour,
    optimize_bell_angles,
    solve_contour_flow,
)
from rocket_propulsion.geometry.contour_flow import _March


def cone(half_angle_deg, area_ratio=25.0, gamma=1.22, stations=121):
    return generate_nozzle_contour(throat_area_m2=0.01, area_ratio=area_ratio, gamma=gamma, contour="conical",
                                   half_angle_deg=half_angle_deg, station_count=stations)


class SourceFlow(unittest.TestCase):
    """A spherical source flow in a cone is an exact solution of the axisymmetric Euler equations."""

    def error(self, cells, half_angle_deg=15.0, gamma=1.22, start_mach=1.6):
        march = _March(cone(half_angle_deg, area_ratio=16.0, gamma=gamma, stations=401), gamma, cells)
        slope = tan(radians(half_angle_deg))
        apex = 1.0 / slope  # distance from the apex to the starting plane, over its radius
        reference = apex * apex + 1.0  # squared distance to the wall at the start
        start_area = ((2.0 / (gamma + 1.0)) * (1.0 + 0.5 * (gamma - 1.0) * start_mach ** 2)) ** (
            (gamma + 1.0) / (2.0 * (gamma - 1.0))) / start_mach

        def state(x, r):
            distance = (apex + x) ** 2 + r * r
            mach = mach_from_isentropic("area_ratio_supersonic", start_area * distance / reference, gamma)
            square = 1.0 / (1.0 + 0.5 * (gamma - 1.0) * mach * mach)
            density = square ** (1.0 / (gamma - 1.0))
            angle = atan(r / (apex + x))
            speed = mach * sqrt(square)
            return density, speed * cos(angle), speed * sin(angle), density * square / gamma, mach

        for k in range(cells):
            inner, outer = march.edges[k], march.edges[k + 1]
            totals = [0.0, 0.0, 0.0]
            for node, weight in ((0.21132486540518713, 0.5), (0.7886751345948129, 0.5)):
                r = inner + node * (outer - inner)
                density, u, v, pressure, _ = state(0.0, r)
                for index, value in enumerate((density * u, density * u * u + pressure, density * u * v)):
                    totals[index] += weight * value * r * (outer - inner)
            march.mass[k], march.axial[k], march.radial[k] = totals
        before = sum(march.mass)
        march.run()
        self.assertAlmostEqual(sum(march.mass) / before, 1.0, delta=1e-12)
        end, radius = march.wall.x[-1], march.wall.r[-1]
        return max(abs(point.mach / state(end, point.radius_ratio * radius)[4] - 1.0) for point in march.profile())

    @pytest.mark.ykn_claim("rpl.nozzle_contour#exact_flows", scope={"case": {"set": ["flow from a point source"]}}, oracle={"kind": "exact_solution", "revision": "flow from a point source"})
    def test_the_error_falls_faster_than_linearly(self):
        coarse, fine = self.error(16), self.error(32)
        self.assertLess(fine, 1.5e-3)
        self.assertGreater(coarse / fine, 2.2)

    def test_compressible_exponents_and_angles(self):
        for half_angle, gamma in ((8.0, 1.4), (25.0, 1.15)):
            with self.subTest(half_angle=half_angle, gamma=gamma):
                self.assertLess(self.error(32, half_angle, gamma), 3e-3)


class Cones(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.nozzle_contour#exact_flows", scope={"case": {"set": ["cones"]}}, oracle={"kind": "exact_solution", "revision": "conical flow"})
    def test_divergence_factor(self):
        for half_angle, tolerance in ((6.0, 1e-3), (10.0, 1e-3), (15.0, 1e-3), (20.0, 3e-3)):
            with self.subTest(half_angle=half_angle):
                flow = solve_contour_flow(cone(half_angle), 1.22)
                self.assertAlmostEqual(flow.divergence_efficiency, 0.5 * (1.0 + cos(radians(half_angle))),
                                       delta=tolerance)
                self.assertGreater(flow.minimum_total_pressure_ratio, 0.95)

    def test_one_dimensional_reference(self):
        flow = solve_contour_flow(cone(10.0), 1.22)
        self.assertAlmostEqual(flow.one_dimensional_exit_mach,
                               mach_from_isentropic("area_ratio_supersonic", 25.0, 1.22), delta=3e-3)


class Bells(unittest.TestCase):
    def setUp(self):
        self.k = {"throat_area_m2": 0.01, "area_ratio": 25.0, "gamma": 1.22}

    def test_a_short_bell_beats_the_cone_it_replaces(self):
        bell, straight = generate_rao_contour(length_fraction=0.8, **self.k), cone(15.0)
        records = compare_nozzle_contours([straight, bell], 1.22)
        self.assertLess(records[1].diverging_length_m, 0.81 * records[0].diverging_length_m)
        self.assertGreater(records[1].estimated_divergence_efficiency,
                           records[0].estimated_divergence_efficiency + 0.005)
        self.assertAlmostEqual(records[1].estimated_divergence_efficiency, 0.9919, delta=5e-4)

    def test_default_grids_against_a_finer_pair(self):
        for contour in (generate_rao_contour(**self.k), generate_moc_nozzle(**self.k).contour, cone(15.0)):
            with self.subTest(contour=contour.contour):
                self.assertAlmostEqual(solve_contour_flow(contour, 1.22).divergence_efficiency,
                                       solve_contour_flow(contour, 1.22, radial_cells=96).divergence_efficiency,
                                       delta=3e-4)

    def test_scale_does_not_matter(self):
        small = generate_rao_contour(throat_area_m2=1e-6, area_ratio=25.0, gamma=1.22)
        self.assertAlmostEqual(solve_contour_flow(small, 1.22).divergence_efficiency,
                               solve_contour_flow(generate_rao_contour(**self.k), 1.22).divergence_efficiency,
                               delta=1e-9)

    def test_the_planar_characteristic_contour_has_an_internal_shock(self):
        flow = solve_contour_flow(generate_moc_nozzle(**self.k).contour, 1.22)
        self.assertLess(flow.minimum_total_pressure_ratio, 0.6)
        self.assertLess(flow.exit_samples[0].mach, 0.95 * flow.one_dimensional_exit_mach)
        self.assertLess(flow.divergence_efficiency, 0.995)

    def test_only_a_cone_states_an_efficiency_without_the_flow(self):
        self.assertIsNone(generate_rao_contour(**self.k).estimated_divergence_efficiency)
        self.assertIsNone(generate_moc_nozzle(**self.k).contour.estimated_divergence_efficiency)
        self.assertIsNone(generate_nozzle_contour(contour="preliminary", **self.k).estimated_divergence_efficiency)
        self.assertAlmostEqual(cone(15.0).estimated_divergence_efficiency, 0.5 * (1.0 + cos(radians(15.0))),
                               delta=1e-15)


class ExitValues(unittest.TestCase):
    """Values at fixed radii have a limit; the innermost cell has none."""

    CASES = (
        ("rao", 25.0, 1.22, {}), ("rao", 5.0, 1.3, {"throat_angle_deg": 26.0, "exit_angle_deg": 10.0}),
        ("rao", 60.0, 1.2, {}), ("conical", 10.0, 1.4, {}), ("moc", 40.0, 1.25, {}),
    )

    @staticmethod
    def contour(kind, area_ratio, gamma, options):
        if kind == "moc":
            return generate_moc_nozzle(throat_area_m2=0.01, area_ratio=area_ratio, gamma=gamma).contour
        if kind == "conical":
            return cone(15.0, area_ratio, gamma)
        return generate_rao_contour(throat_area_m2=0.01, area_ratio=area_ratio, gamma=gamma, **options)

    def test_stated_errors_hold_the_value_of_a_finer_grid(self):
        for case in self.CASES:
            contour = self.contour(*case)
            default, fine = (solve_contour_flow(contour, case[2], radial_cells=n) for n in (32, 96))
            with self.subTest(case=case):
                self.assertLess(abs(default.mean_exit_mach - fine.mean_exit_mach), default.mean_exit_mach_error)
                self.assertLess(default.mean_exit_mach_error, 0.01 * default.mean_exit_mach)
                self.assertLess(abs(default.divergence_efficiency - fine.divergence_efficiency),
                                max(default.divergence_efficiency_error, 1e-4))
                self.assertEqual([sample.radius_ratio for sample in default.exit_samples], [0.1, 0.5, 0.9])
                for ours, theirs in zip(default.exit_samples, fine.exit_samples):
                    self.assertLess(abs(ours.mach - theirs.mach), ours.mach_error + theirs.mach_error)

    def test_the_innermost_cell_does_not_converge(self):
        """Finding D-01 of the 2026-12 audit: 4.08 with 32 cells and 3.45 with 128 for the same contour."""
        contour = self.contour(*self.CASES[0])
        coarse, fine = (solve_contour_flow(contour, 1.22, radial_cells=n) for n in (32, 128))
        self.assertGreater(coarse.exit_profile[0].mach - fine.exit_profile[0].mach, 0.5)
        self.assertLess(abs(coarse.mean_exit_mach - fine.mean_exit_mach), 0.005 * fine.mean_exit_mach)


class WallPressure(unittest.TestCase):
    """Pressure on the wall behind the throat."""

    def test_the_pressure_on_the_wall_carries_the_thrust(self):
        """Axial momentum at the exit is that of the start plus the integral of the wall pressure."""
        for case in ExitValues.CASES[:4]:
            contour, gamma = ExitValues.contour(*case), case[2]
            length = contour.diverging_length_m
            samples = contour_wall_pressure(contour, gamma, [length * (k / 400) ** 2 for k in range(401)])
            push = sum(0.5 * (a.pressure_total_ratio + b.pressure_total_ratio) * (b.area_ratio - a.area_ratio)
                       for a, b in pairwise(samples))
            start = 1.05  # Mach number of the starting plane
            stream = (1.0 + 0.5 * (gamma - 1.0) * start ** 2) ** (-gamma / (gamma - 1.0)) * (1.0 + gamma * start ** 2)
            flow = solve_contour_flow(contour, gamma)
            exit_mach = flow.one_dimensional_exit_mach
            ideal = (1.0 + 0.5 * (gamma - 1.0) * exit_mach ** 2) ** (-gamma / (gamma - 1.0)) * (
                1.0 + gamma * exit_mach ** 2) * contour.area_ratio
            fine_grid = flow.divergence_efficiency - flow.grid_difference
            with self.subTest(case=case):
                self.assertAlmostEqual((stream + push) / ideal, fine_grid, delta=4e-4)

    def test_stated_errors_hold_the_value_of_a_finer_grid(self):
        for case in ExitValues.CASES:
            contour = ExitValues.contour(*case)
            default, fine = (solve_contour_flow(contour, case[2], radial_cells=n) for n in (32, 96))
            self.assertEqual(len(default.wall_samples), 10)
            for ours, theirs in zip(default.wall_samples, fine.wall_samples):
                with self.subTest(case=case, x=ours.x_m):
                    self.assertEqual(ours.x_m, theirs.x_m)
                    self.assertLess(abs(ours.pressure_total_ratio - theirs.pressure_total_ratio),
                                    ours.pressure_total_ratio_error + theirs.pressure_total_ratio_error)

    def test_a_sharp_throat_expands_the_gas_at_the_wall_at_once(self):
        """Behind a corner the wall sees the Prandtl-Meyer turn, not the one-dimensional pressure."""
        contour, gamma = cone(15.0, 10.0, 1.4), 1.4
        first = contour_wall_pressure(contour, gamma, [1e-6 * contour.diverging_length_m])[0]
        self.assertLess(first.pressure_total_ratio, 0.55 * first.one_dimensional_ratio)

    def test_positions(self):
        contour = cone(15.0, 10.0, 1.4)
        length = contour.diverging_length_m
        both = contour_wall_pressure(contour, 1.4, [0.5 * length, 0.1 * length])
        flow = solve_contour_flow(contour, 1.4)
        for ours, theirs in zip(both, (flow.wall_samples[4], flow.wall_samples[0])):
            for name in ("area_ratio", "pressure_total_ratio", "pressure_total_ratio_error", "one_dimensional_ratio"):
                self.assertAlmostEqual(getattr(ours, name) / getattr(theirs, name), 1.0, delta=1e-12)
        for sample, position in zip(both, (0.5 * length, 0.1 * length)):
            self.assertAlmostEqual(sample.x_m, position, delta=1e-12 * length)
        # Where the area is 27/16 of the throat, one-dimensional air has Mach 2 and 1.8^-3.5 of its total pressure.
        throat = sqrt(0.01 / pi)
        sample = contour_wall_pressure(contour, 1.4, [(sqrt(27.0 / 16.0) - 1.0) * throat / tan(radians(15.0))])[0]
        self.assertAlmostEqual(sample.area_ratio, 27.0 / 16.0, places=12)
        self.assertAlmostEqual(sample.one_dimensional_ratio, 1.8 ** -3.5, places=12)
        for position in (-1e-3, 1.01 * length):
            with self.assertRaises(DomainError):
                contour_wall_pressure(contour, 1.4, [position])


class OptimumAngles(unittest.TestCase):
    def test_the_optimum_is_flat_and_better_than_fixed_angles(self):
        for area_ratio, gain in ((4.0, 3e-3), (50.0, 1e-3)):
            with self.subTest(area_ratio=area_ratio):
                k = {"throat_area_m2": 0.01, "area_ratio": area_ratio, "gamma": 1.2}
                best = optimize_bell_angles(**k)
                fixed = solve_contour_flow(generate_rao_contour(**k), 1.2).divergence_efficiency
                self.assertGreater(best.flow.divergence_efficiency, fixed + gain)
                for throat, end in ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)):
                    near = solve_contour_flow(generate_rao_contour(
                        throat_angle_deg=best.throat_angle_deg + throat, exit_angle_deg=best.exit_angle_deg + end,
                        **k), 1.2).divergence_efficiency
                    self.assertAlmostEqual(near, best.flow.divergence_efficiency, delta=5e-4)

    def test_a_larger_area_ratio_turns_more_at_the_throat_and_less_at_the_exit(self):
        small, large = (optimize_bell_angles(throat_area_m2=0.01, area_ratio=ratio, gamma=1.2)
                        for ratio in (4.0, 25.0))
        self.assertGreater(large.throat_angle_deg, small.throat_angle_deg + 5.0)
        self.assertLess(large.exit_angle_deg, small.exit_angle_deg - 2.0)

    def test_small_area_ratios_are_refused(self):
        with self.assertRaises(DomainError):
            optimize_bell_angles(throat_area_m2=0.01, area_ratio=1.2, gamma=1.2)


class RefinementIndicator(unittest.TestCase):
    def test_the_largest_count_is_not_compared_with_itself(self):
        design = generate_moc_nozzle(throat_area_m2=0.01, area_ratio=25.0, gamma=1.22, characteristic_count=80)
        self.assertGreater(design.refined_length_change_relative, 0.0)


class Refusals(unittest.TestCase):
    def test_arguments(self):
        contour = cone(15.0)
        for arguments in ({"gamma": 1.0}, {"gamma": 1.9}, {"gamma": 1.2, "radial_cells": 15},
                          {"gamma": 1.2, "radial_cells": 33}, {"gamma": 1.2, "radial_cells": 1000},
                          {"gamma": True}):
            with self.subTest(arguments=arguments), self.assertRaises(DomainError):
                solve_contour_flow(contour, **arguments)
        with self.assertRaises(DomainError):
            solve_contour_flow("cone", 1.2)
        with self.assertRaises(DomainError):
            solve_contour_flow(cone(15.0, area_ratio=1.02), 1.2)

    def test_a_strong_internal_shock_is_refused(self):
        contour = cone(15.0, area_ratio=4.0)
        middle = next(k for k, s in enumerate(contour.stations)
                      if s.x_m > 0.0 and s.radius_m > 1.5 * contour.throat_radius_m)
        stations = list(contour.stations)
        for k in range(middle, len(stations)):  # the wall turns inward by about 45 degrees
            stations[k] = dataclasses.replace(
                stations[k], radius_m=stations[middle].radius_m - 0.8 * (stations[k].x_m - stations[middle].x_m)
                if stations[k].x_m < stations[middle].x_m + 0.4 * contour.throat_radius_m
                else 1.2 * contour.throat_radius_m)
        broken = dataclasses.replace(contour, stations=tuple(stations))
        with self.assertRaises(ConvergenceError) as caught:
            solve_contour_flow(broken, 1.22)
        self.assertEqual(caught.exception.code, "contour_flow_subsonic")
        record = compare_nozzle_contours([broken], 1.22)[0]
        self.assertIsNone(record.estimated_divergence_efficiency)
        self.assertIn("subsonic", record.flow_note)


class Route(unittest.TestCase):
    def test_the_route_reports_the_flow_and_ranks_by_it(self):
        result = calculate_nozzle_contour_route({"contour": "rao", "throat_area_m2": 0.01, "area_ratio": 25,
                                                 "gamma": 1.22, "include_comparison": "true"})
        self.assertAlmostEqual(result["estimated_divergence_efficiency"],
                               result["exit_flow"]["divergence_efficiency"], delta=0.0)
        records = {record["contour"]: record for record in result["comparison"]}
        self.assertGreater(records["rao"]["estimated_divergence_efficiency"],
                           records["conical"]["estimated_divergence_efficiency"])
        self.assertLess(records["moc-axisymmetric-corrected"]["minimum_total_pressure_ratio"], 0.6)
        self.assertEqual(len(records["rao"]["exit_samples"]), 3)
        self.assertGreater(records["rao"]["mean_exit_mach_error"], 0.0)
        self.assertNotIn("exit_mach_axis", {**result["exit_flow"], **records["rao"]})

    def test_the_route_can_choose_the_angles(self):
        payload = {"contour": "rao", "throat_area_m2": 0.01, "area_ratio": 4, "gamma": 1.2}
        fixed = calculate_nozzle_contour_route(payload)
        best = calculate_nozzle_contour_route({**payload, "optimize_angles": "true"})
        self.assertEqual((fixed["throat_angle_deg"], fixed["exit_angle_deg"]), (30.0, 8.0))
        self.assertLess(best["throat_angle_deg"], 26.0)
        self.assertGreater(best["estimated_divergence_efficiency"], fixed["estimated_divergence_efficiency"] + 3e-3)

    def test_no_flow_without_a_diverging_section(self):
        result = calculate_nozzle_contour_route({"contour": "conical", "throat_area_m2": 0.01, "area_ratio": 1.0,
                                                 "gamma": 1.22})
        self.assertIsNone(result["exit_flow"])
        self.assertEqual(result["estimated_divergence_efficiency"], 1.0)


if __name__ == "__main__":
    unittest.main()
