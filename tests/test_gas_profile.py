"""Gas along a burning chamber: balances, limits, and two chambers of the literature."""

from __future__ import annotations

import json
import math
import unittest
from itertools import pairwise
from pathlib import Path

import numpy as np

from rocket_propulsion.acoustics.chamber_modes import (
    AcousticChamber,
    CombustionPlane,
    chamber_modes,
    neutral_curve,
)
from rocket_propulsion.acoustics.gas_profile import UnburnedGas, stratified_flame, tabulated_flame
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent
from rocket_propulsion.api.acoustics_routes import _chamber_state
from rocket_propulsion.core.errors import RocketPropulsionError
from rocket_propulsion.injection.injected_state import enthalpy_above_storage, injected_state
from rocket_propulsion.thermochemistry import get_propellant_pair, get_reactant
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

DATA = json.loads((Path(__file__).parent / "reference_data" / "injector_chamber_acoustics.json").read_text("utf-8"))
HOT = {"burned_density_kg_m3": 3.4, "burned_sound_speed_m_s": 1650.0}
HYDROGEN = UnburnedGas(0.16, 18.0, 920.0)


class Balances(unittest.TestCase):
    def test_mass_volume_and_compressibility(self) -> None:
        flame = stratified_flame(**HOT, unburned=[HYDROGEN], position_of=lambda b: 0.1 * b, planes=12)
        for station in flame.stations:
            b = station.burned_fraction
            mass, volume = b + 0.16 * (1.0 - b), b / 3.4 + 0.16 * (1.0 - b) / 18.0
            soft = b / 3.4 / (3.4 * 1650.0 ** 2) + 0.16 * (1.0 - b) / 18.0 / (18.0 * 920.0 ** 2)
            self.assertAlmostEqual(station.density_kg_m3, mass / volume, delta=1e-9)
            self.assertAlmostEqual(station.velocity_ratio, volume * 3.4, delta=1e-12)
            self.assertAlmostEqual(1.0 / (station.density_kg_m3 * station.sound_speed_m_s ** 2), soft / volume,
                                   delta=1e-15)
            self.assertAlmostEqual(station.position_m, 0.1 * b, delta=1e-12)

    def test_ends(self) -> None:
        flame = stratified_flame(**HOT, unburned=[HYDROGEN], position_of=lambda b: 0.1 * b, planes=12)
        first, last = flame.stations[0], flame.stations[-1]
        self.assertAlmostEqual(first.density_kg_m3, 18.0, delta=1e-9)
        self.assertAlmostEqual(first.sound_speed_m_s, 920.0, delta=1e-9)
        self.assertAlmostEqual(first.velocity_ratio, 0.16 * 3.4 / 18.0, delta=1e-12)
        self.assertEqual((last.density_kg_m3, last.sound_speed_m_s, last.velocity_ratio), (3.4, 1650.0, 1.0))
        self.assertEqual(len(flame.layers), len(flame.combustion) + 1)
        self.assertAlmostEqual(sum(plane.fraction for plane in flame.combustion), 1.0, delta=1e-12)

    def test_the_planes_resolve_the_cold_zone(self) -> None:
        flame = stratified_flame(**HOT, unburned=[HYDROGEN], position_of=lambda b: 0.1 * b, planes=12)
        volumes = [1.0 / station.density_kg_m3 for station in flame.stations]
        span = volumes[-1] - volumes[0]
        self.assertLess(max(b - a for a, b in pairwise(volumes)), 2.01 * span / 12)
        self.assertLess(max(plane.fraction for plane in flame.combustion), 2.01 / 12)

    def test_liquids_leave_uniform_gas(self) -> None:
        flame = stratified_flame(**HOT, unburned=[], position_of=lambda b: 0.1 * b, planes=10)
        for layer in flame.layers:
            self.assertEqual((layer.density_ratio, layer.sound_speed_ratio), (1.0, 1.0))
        self.assertEqual(flame.layers[0].velocity_ratio, 0.0)

    def test_two_gases_fill_the_face(self) -> None:
        flame = stratified_flame(**HOT, unburned=[UnburnedGas(0.9, 6.0, 700.0), UnburnedGas(0.1, 9.0, 450.0)],
                                 position_of=lambda b: 0.1 * b, planes=10)
        self.assertAlmostEqual(flame.stations[0].density_kg_m3, 1.0 / (0.9 / 6.0 + 0.1 / 9.0), delta=1e-9)

    def test_bad_inputs(self) -> None:
        for changes in ({"unburned": [UnburnedGas(0.7, 1.0, 1.0), UnburnedGas(0.7, 1.0, 1.0)]},
                        {"position_of": lambda b: 0.1 * (1.0 - b)}, {"position_of": 0.1}, {"planes": 3},
                        {"planes": 500}, {"unburned": ["hydrogen"]}, {"burned_density_kg_m3": 0.0}):
            fields = {**HOT, "unburned": [HYDROGEN], "position_of": lambda b: 0.1 * b, **changes}
            with self.subTest(changes=list(changes)), self.assertRaises(RocketPropulsionError):
                stratified_flame(**fields)
        for bad in ((0.0, 1.0, 1.0), (1.2, 1.0, 1.0), (0.5, -1.0, 1.0), (0.5, 1.0, True)):
            with self.subTest(bad=bad), self.assertRaises(RocketPropulsionError):
                UnburnedGas(*bad)


class Table(unittest.TestCase):
    """A profile from outside, such as a flow simulation."""

    def fields(self, **changes: object) -> dict:
        flame = stratified_flame(**HOT, unburned=[HYDROGEN], position_of=lambda b: 0.1 * b ** 0.7, planes=60)
        columns = [[getattr(station, name) for station in flame.stations] for name in (
            "position_m", "burned_fraction", "density_kg_m3", "sound_speed_m_s", "velocity_ratio")]
        return {**dict(zip(("positions_m", "burned_fractions", "densities_kg_m3", "sound_speeds_m_s", "velocities_m_s"),
                           columns)), **changes}

    def test_a_fine_table_of_the_model_returns_the_model(self) -> None:
        model = stratified_flame(**HOT, unburned=[HYDROGEN], position_of=lambda b: 0.1 * b ** 0.7, planes=16)
        table = tabulated_flame(**self.fields(), planes=16)
        for a, b in zip(model.stations, table.stations, strict=True):
            self.assertAlmostEqual(a.burned_fraction, b.burned_fraction, delta=2e-3)
            self.assertAlmostEqual(a.position_m, b.position_m, delta=2e-4)
            self.assertAlmostEqual(a.density_kg_m3 / b.density_kg_m3, 1.0, delta=0.01)
            self.assertAlmostEqual(a.sound_speed_m_s / b.sound_speed_m_s, 1.0, delta=0.01)
        self.assertEqual(table.layers[-1], model.layers[-1])

    def test_a_hot_zone_at_the_face_is_kept(self) -> None:
        """Hot gas that recirculates to the injector makes the density profile rise and fall."""
        flame = tabulated_flame(positions_m=[0.0, 0.02, 0.05, 0.12], burned_fractions=[0.0, 0.1, 0.5, 1.0],
                                densities_kg_m3=[5.0, 12.0, 8.0, 4.0], sound_speeds_m_s=[1100.0, 800.0, 1000.0, 1300.0],
                                velocities_m_s=[0.0, 20.0, 90.0, 250.0], planes=30)
        densities = [station.density_kg_m3 for station in flame.stations]
        self.assertGreater(max(densities), 11.0)
        self.assertEqual((densities[0], densities[-1]), (5.0, 4.0))
        self.assertAlmostEqual(sum(plane.fraction for plane in flame.combustion), 1.0, delta=1e-12)
        self.assertEqual((flame.layers[0].velocity_ratio, flame.layers[-1].velocity_ratio), (0.0, 1.0))

    def test_values_between_the_rows(self) -> None:
        """Without a change of density the steps are even in the burned share, and each plane stands in the middle of its step."""
        places, burned = [0.0, 0.02, 0.05, 0.12], [0.0, 0.25, 0.75, 1.0]
        speeds, velocities = [1100.0, 800.0, 1000.0, 1300.0], [0.0, 60.0, 190.0, 250.0]
        flame = tabulated_flame(positions_m=places, burned_fractions=burned, densities_kg_m3=[5.0] * 4, sound_speeds_m_s=speeds,
                                velocities_m_s=velocities, planes=8)
        self.assertEqual([round(plane.fraction, 12) for plane in flame.combustion], [0.125] * 8)
        for k, plane in enumerate(flame.combustion):
            self.assertAlmostEqual(plane.position_m, float(np.interp((k + 0.5) / 8, burned, places)), places=12)
        for k, station in enumerate(flame.stations):
            self.assertAlmostEqual(station.sound_speed_m_s, float(np.interp(k / 8, burned, speeds)), places=6)
            self.assertAlmostEqual(station.velocity_ratio, float(np.interp(k / 8, burned, velocities)) / 250.0, places=9)

    def test_number_of_planes(self) -> None:
        self.assertEqual(len(tabulated_flame(**self.fields(), planes=200).combustion), 200)
        self.assertEqual(len(stratified_flame(**HOT, unburned=[HYDROGEN], position_of=lambda b: 0.1 * b, planes=200).combustion), 200)
        for planes in (3, 201):
            with self.assertRaises(RocketPropulsionError):
                tabulated_flame(**self.fields(), planes=planes)
            with self.assertRaises(RocketPropulsionError):
                stratified_flame(**HOT, unburned=[HYDROGEN], position_of=lambda b: 0.1 * b, planes=planes)

    def test_bad_tables(self) -> None:
        for changes in ({"positions_m": [0.0, 0.1]}, {"positions_m": [0.01 * k for k in range(1, 62)]},
                        {"burned_fractions": [k / 61 for k in range(61)]}, {"densities_kg_m3": [0.0] * 61},
                        {"velocities_m_s": [1.0 - k / 100 for k in range(61)]}, {"sound_speeds_m_s": ["fast"] * 61},
                        {"velocities_m_s": [0.5 + k / 120 for k in range(61)]}):  # more gas than the whole flow
            with self.subTest(changes=list(changes)), self.assertRaises(RocketPropulsionError):
                tabulated_flame(**self.fields(**changes))


def chamber(case: dict, pair: str, fluid: str, flame_m: float | None, planes: int = 24) -> AcousticChamber:
    pressure, ratio, radius = case["chamber_pressure_pa"], case["mixture_ratio"], 0.5 * case["chamber_diameter_m"]
    injected = injected_state(fluid, temperature_k=case["fuel_temperature_k"], pressure_pa=pressure)
    stored = get_reactant(get_propellant_pair(pair).fuel_reactant).temperature_k
    rise = enthalpy_above_storage(injected, storage_temperature_k=stored) / (1.0 + ratio)
    state = _chamber_state(pair, pressure, ratio, rise)
    speed, gamma = state["sound_speed_m_s"], state["gamma"]
    density, contraction = gamma * pressure / speed ** 2, case["contraction_ratio"]
    nozzle = conical_convergent(throat_radius_m=radius / math.sqrt(contraction), contraction_ratio=contraction,
                                half_angle_deg=30.0, throat_curvature_ratio=1.0, entrance_curvature_ratio=0.8)
    common = (radius, case["chamber_length_m"], speed, density, gamma, nozzle)
    if flame_m is None:
        return AcousticChamber(*common, tuple(CombustionPlane(0.005 * (k + 0.5), 0.125) for k in range(8)))
    fuel = reference_fluid(fluid).state_tp(case["fuel_temperature_k"], pressure)
    flame = stratified_flame(
        burned_density_kg_m3=density, burned_sound_speed_m_s=speed, position_of=lambda b: flame_m * b, planes=planes,
        unburned=[UnburnedGas(1.0 / (1.0 + ratio), fuel.density_kg_m3, fuel.speed_of_sound_m_s)])
    return AcousticChamber(*common, flame.combustion, layers=flame.layers)


def lowest(case: AcousticChamber, order: int, top: float):
    return chamber_modes(case, tangential_order=order, maximum_frequency_hz=top)[0]


class HydrogenChamber(unittest.TestCase):
    """The BKD chamber of DLR; tests/test_firing_comparison.py compares it with the firings."""

    case = DATA["bkd_2021"]

    def test_the_uniform_model_overstates_the_margin_of_the_transverse_mode(self) -> None:
        margins = []
        for flame in (None, 0.12):
            case = chamber(self.case, "LOX_LH2", "normal_hydrogen", flame, planes=16)
            margins.append(neutral_curve(case, lowest(case, 1, 13500.0), points=21).minimum_interaction_index)
        self.assertLess(margins[1], 0.89 * margins[0])

    def test_planes_converge(self) -> None:
        values = [lowest(chamber(self.case, "LOX_LH2", "normal_hydrogen", 0.12, planes), 1, 12100.0).frequency_hz
                  for planes in (12, 24, 96)]
        self.assertLess(abs(values[1] - values[2]), 6e-4 * values[2])
        self.assertLess(abs(values[1] - values[2]), 0.4 * abs(values[0] - values[2]))


class MethaneChamber(unittest.TestCase):
    """Large-eddy simulation of a seven-element LOX/methane chamber: 1T at 8 kHz, 1L near 4 kHz."""

    case = DATA["methane_les_2023"]

    def test_the_cold_zone_explains_most_of_the_difference(self) -> None:
        simulated = self.case["simulated_1T_hz"]
        uniform = lowest(chamber(self.case, "LOX_CH4", "methane", None), 1, 14000.0).frequency_hz
        self.assertGreater(uniform, 1.5 * simulated)
        for flame in (0.10, 0.135):
            with self.subTest(flame=flame):
                case = chamber(self.case, "LOX_CH4", "methane", flame)
                self.assertAlmostEqual(lowest(case, 1, 11000.0).frequency_hz, simulated, delta=0.14 * simulated)
                self.assertAlmostEqual(lowest(case, 0, 5000.0).frequency_hz, self.case["simulated_1L_hz"],
                                       delta=0.09 * self.case["simulated_1L_hz"])


if __name__ == "__main__":
    unittest.main()
