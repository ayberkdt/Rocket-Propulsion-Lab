"""Table of a cooled wall: complete, and enough to calculate the wall again without the library."""

from __future__ import annotations

import csv
import io
import math
import unittest
from functools import cache

import numpy as np

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.heat_transfer.cooling_export import COLUMNS, cooled_wall_table
from rocket_propulsion.heat_transfer.regen_chamber import (
    ChannelProfile,
    Coolant,
    CoolingChannels,
    hot_gas_from_reactants,
    solve_regen_chamber,
)

CONDUCTIVITY = 320.0


@cache
def case(tapered: bool):
    gas = hot_gas_from_reactants(reactants={"H2": 1.0, "O2": 0.35}, chamber_pressure_pa=4.0e6, throat_radius_of_curvature_m=0.05)
    contour = generate_nozzle_contour(contour="conical", throat_area_m2=0.01, area_ratio=8.0, gamma=gas.gamma, chamber_radius_ratio=2.0, station_count=41)
    ends = (contour.stations[0].x_m, 0.0, contour.stations[-1].x_m)
    channels = ChannelProfile(ends, (2.0e-3, 1.0e-3, 2.5e-3), (6.0e-3, 5.0e-3, 6.0e-3), (0.8e-3,) * 3, 120, 1.0e-6, 10.0) if tapered else \
        CoolingChannels(count=120, width_m=1.5e-3, height_m=4.0e-3, hot_wall_thickness_m=0.8e-3)
    result = solve_regen_chamber(contour=contour, gas=gas, channels=channels, wall_material=None, wall_thermal_conductivity_w_m_k=CONDUCTIVITY,
                                 coolant=Coolant(fluid="parahydrogen", inlet_temperature_k=60.0, inlet_pressure_pa=1.2e7, mass_flow_kg_s=4.0))
    return channels, result


class Table(unittest.TestCase):
    def rows(self, tapered: bool) -> list[dict[str, float]]:
        channels, result = case(tapered)
        return [{name: float(value) for name, value in row.items()} for row in csv.DictReader(io.StringIO(cooled_wall_table(result, channels)))]

    def test_every_station_with_every_digit(self):
        for tapered in (False, True):
            rows, stations = self.rows(tapered), sorted(case(tapered)[1].stations, key=lambda item: item.x_m)
            self.assertEqual(len(rows), 41)
            self.assertEqual(list(rows[0]), list(COLUMNS))
            for row, item in zip(rows, stations, strict=True):
                self.assertEqual((row["x_m"], row["heat_flux_w_m2"], row["coolant_pressure_pa"]), (item.x_m, item.heat_flux_w_m2, item.coolant_pressure_pa))
            self.assertIn("\n0.0,", cooled_wall_table(*reversed(case(tapered))), "the throat, without a minus sign")

    def test_heat_balance_from_the_table_alone(self):
        """Gas film, wall and a channel with its fins, solved from the columns: the wall temperatures of the result come out."""
        for tapered, turned in ((False, 1.0), (True, math.cos(math.radians(10.0)))):
            for row in self.rows(tapered):
                pitch = (row["channel_width_m"] + row["land_width_m"]) / turned
                around = 2.0 * math.pi * (row["radius_m"] + row["hot_wall_thickness_m"])
                self.assertAlmostEqual(pitch * row["channel_count"] / around, 1.0, delta=1e-12)
                flux = row["gas_film_coefficient_w_m2_k"] * (row["adiabatic_wall_temperature_k"] - row["hot_wall_temperature_k"]) + row["radiative_heat_flux_w_m2"]
                self.assertAlmostEqual(flux / row["heat_flux_w_m2"], 1.0, delta=1e-6)
                fall = row["heat_flux_w_m2"] * row["hot_wall_thickness_m"] / CONDUCTIVITY
                self.assertAlmostEqual(row["hot_wall_temperature_k"] - row["cold_wall_temperature_k"], fall, delta=0.02 * fall)
                m = math.sqrt(2.0 * row["coolant_film_coefficient_w_m2_k"] / (CONDUCTIVITY * row["land_width_m"])) * row["channel_height_m"]
                wetted = row["channel_width_m"] + 2.0 * math.tanh(m) / m * row["channel_height_m"]
                taken = row["coolant_film_coefficient_w_m2_k"] * wetted * (row["cold_wall_temperature_k"] - row["coolant_temperature_k"])
                self.assertAlmostEqual(taken / (row["heat_flux_w_m2"] * (row["channel_width_m"] + row["land_width_m"])), 1.0, delta=0.03)

    def test_heat_load_from_the_table(self):
        rows, result = self.rows(False), case(False)[1]
        x, r, q = (np.array([row[name] for row in rows]) for name in ("x_m", "radius_m", "heat_flux_w_m2"))
        load = np.trapezoid(2.0 * math.pi * r * q * np.hypot(1.0, np.gradient(r, x)), x)
        self.assertAlmostEqual(load / result.total_heat_load_w, 1.0, delta=0.03)

    def test_refusals(self):
        channels, result = case(False)
        with self.assertRaises(DomainError):
            cooled_wall_table(result, CoolingChannels(count=120, width_m=1.6e-3, height_m=4.0e-3, hot_wall_thickness_m=0.8e-3))
        with self.assertRaises(InputError):
            cooled_wall_table(channels, result)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
