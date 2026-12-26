"""Derivatives of modes, of the smallest interaction index and of the cooling solution.

Each derivative is compared with differences of complete solutions whose error falls with the fourth
power of the step.
"""

from __future__ import annotations

import json
import random
import unittest
from collections.abc import Callable, Mapping
from dataclasses import replace
from math import pi, sqrt
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from rocket_propulsion.acoustics import chamber_modes as acoustics
from rocket_propulsion.acoustics import sensitivity
from rocket_propulsion.acoustics.absorbers import AbsorberRing, CavityGas, HelmholtzResonator
from rocket_propulsion.acoustics.chamber_modes import (
    AcousticChamber,
    ChamberMode,
    chamber_modes,
    follow_mode,
)
from rocket_propulsion.acoustics.combustion_response import SensitiveTimeLag
from rocket_propulsion.acoustics.gas_profile import UnburnedGas, stratified_flame
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent
from rocket_propulsion.acoustics.sensitivity import index_derivatives, mode_derivatives
from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.numerics import difference_rule
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.heat_transfer.cooling_sensitivity import (
    cooling_derivatives,
    station_derivatives,
)
from rocket_propulsion.heat_transfer.regen_chamber import (
    ChannelProfile,
    Coolant,
    CoolingChannels,
    HotGas,
    solve_regen_chamber,
)

RESULTS = ("maximum_hot_wall_temperature_k", "total_heat_load_w", "coolant_outlet_temperature_k",
           "coolant_pressure_drop_pa")
MODES = "/api/v1/acoustics/chamber-modes"


def fourth_order(function: Callable[[float], Any], value: float, share: float) -> Any:
    def slope(width: float) -> Any:
        return (function(value + width) - function(value - width)) / (2.0 * width)

    return (4.0 * slope(0.5 * share * value) - slope(share * value)) / 3.0


def random_inputs(rng: random.Random) -> dict[str, float]:
    """Twelve inputs of a chamber with a flame of finite length, cold gas at its face and a ring of resonators."""
    radius = rng.uniform(0.05, 0.2)
    first = 1.84 * 1250.0 / (2.0 * pi * radius)
    return {"radius_m": radius, "length_m": radius * rng.uniform(2.0, 4.0), "sound_speed_m_s": rng.uniform(1100.0, 1500.0),
            "density_kg_m3": rng.uniform(2.0, 9.0), "gamma": rng.uniform(1.12, 1.25), "contraction_ratio": rng.uniform(1.8, 5.0),
            "half_angle_deg": rng.uniform(20.0, 40.0), "flame_length_m": radius * rng.uniform(0.6, 1.5),
            "interaction_index": rng.uniform(0.2, 0.7), "time_lag_s": rng.uniform(0.2, 0.9) / first,
            "tuning_m2": 1.5e-3 * (radius / 0.1) ** 2 * rng.uniform(0.6, 1.6), "absorber_position_m": 0.02 * radius}


def build(values: Mapping[str, float], *, count: int = 20, amplitude: float = 0.0
          ) -> tuple[AcousticChamber, SensitiveTimeLag]:
    """A chamber; ``count`` of zero leaves the resonators out."""
    radius = values["radius_m"]
    flame = stratified_flame(
        burned_density_kg_m3=values["density_kg_m3"], burned_sound_speed_m_s=values["sound_speed_m_s"],
        unburned=(UnburnedGas(0.2, 8.0 * values["density_kg_m3"], 0.45 * values["sound_speed_m_s"]),),
        position_of=lambda burned: values["flame_length_m"] * (0.1 + 0.9 * burned), planes=6)
    throat, neck = radius / sqrt(values["contraction_ratio"]), 0.05 * radius
    # The resonator answers at c/(2 pi sqrt(tuning_m2)).
    volume = 0.25 * pi * neck ** 2 * values["tuning_m2"] / (1.6 * neck)
    ring = AbsorberRing(HelmholtzResonator(neck, neck, volume, 0.6 * neck, 1.5, CavityGas(6.0, 900.0, 1.25, 5.0e-5, 0.7)),
                        count, values["absorber_position_m"], 0.02 * radius) if count else None
    chamber = AcousticChamber(
        radius, values["length_m"], values["sound_speed_m_s"], values["density_kg_m3"], values["gamma"],
        conical_convergent(throat_radius_m=throat, contraction_ratio=values["contraction_ratio"],
                           half_angle_deg=values["half_angle_deg"], throat_curvature_ratio=1.0,
                           entrance_curvature_ratio=0.8),
        flame.combustion, () if ring is None else (ring,), amplitude if ring is not None else 0.0, layers=flame.layers)
    return chamber, SensitiveTimeLag(values["interaction_index"], values["time_lag_s"])


def first_mode(chamber: AcousticChamber, response: SensitiveTimeLag | None = None) -> ChamberMode:
    return chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=1.25 * chamber.rigid_frequency_hz(1, 1, 0),
                         response=response)[0]


class Modes(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#derivatives", scope={"case": {"set": ["random chambers"]}},
                           oracle={"kind": "hand_derivation", "revision": "central differences of complete solutions"})
    def test_twelve_inputs_of_random_chambers(self) -> None:
        rng = random.Random(41)
        for case in range(9):
            values = random_inputs(rng)
            options = ({"count": 0}, {}, {"amplitude": 2.0e4})[case % 3]
            chamber, response = build(values, **options)
            mode = first_mode(chamber, response)
            found = mode_derivatives(lambda changed, options=options: build(changed, **options), values, mode)
            self.assertEqual([item.input for item in found.derivatives], list(values))
            for item in found.derivatives:
                def moved(value: float, name: str = item.input, values: dict[str, float] = values,
                          options: dict[str, Any] = options, mode: ChamberMode = mode) -> complex:
                    changed = build({**values, name: value}, **options)
                    return follow_mode(changed[0], mode, response=changed[1])

                rate = complex(item.growth_rate, 2.0 * pi * item.frequency)
                if not options.get("count", 1) and item.input in ("tuning_m2", "absorber_position_m"):
                    self.assertEqual(rate, 0.0)
                    continue
                expected = fourth_order(moved, item.value, 1.0e-3)
                scale = max(abs(expected), 1.0e-3 * 2.0 * pi * mode.frequency_hz / abs(item.value))
                with self.subTest(case=case, input=item.input):
                    self.assertLess(abs(rate - expected), 1.0e-6 * scale)

    def test_exact_derivatives_of_a_closed_chamber(self) -> None:
        """``f = c/(2 L)`` for the first longitudinal mode and ``f = c 1.8412/(2 pi R)`` for the first tangential one."""
        values = {"length_m": 0.4, "sound_speed_m_s": 1200.0, "radius_m": 0.1}

        def closed(changed: Mapping[str, float]) -> tuple[AcousticChamber, None]:
            return AcousticChamber(changed["radius_m"], changed["length_m"], changed["sound_speed_m_s"], 5.0, 1.2, None, ()), None

        for order, exact in ((0, (-1.0, 1.0, 0.0)), (1, (0.0, 1.0, -1.0))):
            mode = chamber_modes(closed(values)[0], tangential_order=order, maximum_frequency_hz=3600.0)[0]
            found = mode_derivatives(closed, values, mode)
            for item, power in zip(found.derivatives, exact):
                with self.subTest(order=order, input=item.input):
                    self.assertAlmostEqual(item.frequency * item.value / mode.frequency_hz, power, places=6)
                    self.assertAlmostEqual(item.growth_rate * item.value / mode.frequency_hz, 0.0, places=8)
            self.assertEqual(found.warnings, ())

    def test_three_evaluations_per_input_and_no_search(self) -> None:
        values = random_inputs(random.Random(5))
        mode = first_mode(*build(values, count=0))
        calls = []
        real = acoustics._Family.dispersion

        def counted(self: Any, s: complex, drive: Any) -> complex:
            calls.append(s)
            return real(self, s, drive)

        names = ("radius_m", "length_m", "gamma", "time_lag_s")
        with patch.object(acoustics._Family, "dispersion", counted), \
                patch("rocket_propulsion.acoustics.sensitivity._nearest", return_value=None):
            mode_derivatives(lambda changed: build(changed, count=0), values, mode, names=names)
        # four for the slope in s, a few to polish the mode, and three per input
        self.assertLessEqual(len(calls), 4 + 4 + 3 * len(names))

    def test_a_mode_of_another_chamber_is_refused(self) -> None:
        values = random_inputs(random.Random(6))
        mode = first_mode(*build(values, count=0))
        with self.assertRaises(InputError) as caught:
            mode_derivatives(lambda changed: build({**changed, "radius_m": 1.01 * changed["radius_m"]}, count=0), values, mode)
        self.assertEqual(caught.exception.code, "mode_not_of_chamber")
        with self.assertRaises(InputError):
            mode_derivatives(lambda changed: build(changed, count=0), values, mode, names=("colour",))
        with self.assertRaises(DomainError):
            mode_derivatives(lambda changed: build(changed, count=0), {**values, "offset": 0.0}, mode)


class LinearRange(unittest.TestCase):
    def test_the_warning_quotes_the_study(self) -> None:
        """The numbers of the message are those of ``scripts/linear_range.py``."""
        stored = json.loads((Path(__file__).resolve().parents[1] / "verification" / "linear_range.json").read_text("utf-8"))
        chamber, response = build(random_inputs(random.Random(9)))
        text = next(item.message for item in sensitivity._limits(chamber, first_mode(chamber, response), None, ())
                    if item.code == "absorbers_present")
        tuned = stored["tubes tuned to the mode"]
        self.assertIn(f"and {100.0 * tuned['largest']:.0f} % at worst", text)
        self.assertAlmostEqual(tuned["size_90_percent"], 0.2, delta=0.02)
        self.assertLess(stored["without absorbers"]["largest"], tuned["largest"])


class NearPairs(unittest.TestCase):
    """Resonators tuned to the first tangential mode of a closed chamber split it into two modes.

    The fewer they are, the closer the two lie: the distance falls with the root of their number. The necks
    are far narrower than a real one, in a gas almost without viscosity, to bring the two together.
    """

    @staticmethod
    def build(values: Mapping[str, float]) -> tuple[AcousticChamber, None]:
        neck = 1.0e-5
        volume = 0.25 * pi * neck ** 2 * values["tuning_m2"] / (1.6 * neck)
        ring = AbsorberRing(HelmholtzResonator(neck, neck, volume, 0.6 * neck, 0.0, CavityGas(5.0, 1200.0, 1.2, 1.0e-12, 0.7)),
                            round(values["count"]), 0.01, 0.002)
        return AcousticChamber(values["radius_m"], 0.1, 1200.0, 5.0, 1.2, None, (), (ring,)), None

    def pair(self, count: int) -> tuple[dict[str, float], ChamberMode, float]:
        """The tuning at which the two modes come closest, one of them, and their distance over the frequency."""
        def two(tuning: float) -> tuple[float, ChamberMode]:
            chamber = self.build({"tuning_m2": tuning, "radius_m": 0.1, "count": count})[0]
            modes = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=5500.0, minimum_frequency_hz=2200.0)
            places = [complex(mode.growth_rate_s, 2.0 * pi * mode.frequency_hz) for mode in modes[:2]]
            return abs(places[0] - places[1]) / places[0].imag, modes[0]

        low, high = 2.2e-3, 3.4e-3
        for _ in range(12):  # the distance has one minimum over the tuning
            first, second = low + (high - low) / 3.0, high - (high - low) / 3.0
            low, high = (low, second) if two(first)[0] < two(second)[0] else (first, high)
        distance, mode = two(0.5 * (low + high))
        return {"tuning_m2": 0.5 * (low + high), "radius_m": 0.1, "count": count}, mode, distance

    def test_the_line_shortens_as_two_modes_approach(self) -> None:
        distances, missed = [], []
        for count in (64, 4):
            values, mode, distance = self.pair(count)
            distances.append(distance)
            found = mode_derivatives(self.build, values, mode, names=("tuning_m2", "radius_m"))
            with self.subTest(count=count):
                self.assertEqual("modes_close" in [item.code for item in found.warnings], distance < 0.01)
                if found.nearest_mode_distance is not None:
                    self.assertAlmostEqual(found.nearest_mode_distance / distance, 1.0, places=5)
            for item in found.derivatives:
                def moved(share: float, name: str = item.input, values: dict[str, float] = values,
                          mode: ChamberMode = mode) -> complex:
                    return follow_mode(self.build({**values, name: values[name] * (1.0 + share)})[0], mode)

                rate = 2.0 * pi * complex(item.growth_rate / (2.0 * pi), item.frequency) * item.value
                expected = fourth_order(lambda value, moved=moved: moved(value - 1.0), 1.0, 0.02 * distance)
                # share of the change that the straight line misses when the input grows by 1 %
                missed.append(abs(moved(0.01) - moved(0.0) - 0.01 * rate) / abs(0.01 * rate))
                with self.subTest(count=count, input=item.input):
                    self.assertLess(abs(rate - expected), 1.0e-5 * abs(expected))
        self.assertGreater(missed[2], 2.0 * missed[0])
        self.assertGreater(missed[3], 2.0 * missed[1])
        self.assertLess(distances[1], 0.01)
        self.assertAlmostEqual(distances[0] / distances[1], 4.0, delta=0.2)


class Indices(unittest.TestCase):
    def test_smallest_index_of_random_chambers(self) -> None:
        rng, checked = random.Random(17), 0
        for case in range(6):
            values = random_inputs(rng)
            count = 0 if case % 2 else 8

            def lowest(changed: Mapping[str, float], like: ChamberMode, centre: float, count: int = count) -> float:
                """Lowest point of the quartic through the needed index at five close frequencies."""
                chamber = build(changed, count=count)[0]
                mode = replace(like, frequency_hz=centre)
                points = acoustics.neutral_curve(chamber, mode, relative_span=8.0e-4, points=5).points
                a, b, c, d, e = (point.time_lag.interaction_index for point in points)
                one, two = (a - 8.0 * b + 8.0 * d - e) / 12.0, (-a + 16.0 * b - 30.0 * c + 16.0 * d - e) / 24.0
                three, four = (-a + 2.0 * b - 2.0 * d + e) / 12.0, (a - 4.0 * b + 6.0 * c - 4.0 * d + e) / 24.0
                place = 0.0
                for _ in range(20):
                    place -= (one + 2.0 * two * place + 3.0 * three * place ** 2 + 4.0 * four * place ** 3) / (
                        2.0 * two + 6.0 * three * place + 12.0 * four * place ** 2)
                return c + place * (one + place * (two + place * (three + place * four)))

            chamber = build(values, count=count)[0]
            reference = first_mode(chamber)
            curve = acoustics.neutral_curve(chamber, reference, relative_span=0.08, points=41)
            if not curve.minimum_inside_range:
                continue
            names = [name for name in values if name not in ("interaction_index", "time_lag_s")
                     and (count or name not in ("tuning_m2", "absorber_position_m"))]
            found = index_derivatives(lambda changed, count=count: build(changed, count=count), values, curve, names=names)
            self.assertEqual([item.input for item in found], names)
            for item in found:
                def changed_index(value: float, name: str = item.input, values: dict[str, float] = values,
                                  like: ChamberMode = reference, centre: float = curve.critical_frequency_hz) -> float:
                    return lowest({**values, name: value}, like, centre)

                expected = fourth_order(changed_index, item.value, 2.0e-4)
                with self.subTest(case=case, input=item.input):
                    self.assertLess(abs(item.interaction_index - expected) * item.value, 2.0e-6 * curve.minimum_interaction_index)
            checked += 1
        self.assertGreaterEqual(checked, 4)

    def test_a_curve_without_a_lowest_point_is_refused(self) -> None:
        values = random_inputs(random.Random(3))
        chamber = build(values, count=0)[0]
        curve = acoustics.neutral_curve(chamber, first_mode(chamber), relative_span=1.0e-4, points=5)
        if curve.minimum_inside_range:
            self.skipTest("the lowest point lies at the mode itself")
        with self.assertRaises(DomainError) as caught:
            index_derivatives(lambda changed: build(changed, count=0), values, curve)
        self.assertEqual(caught.exception.code, "no_lowest_point")


class Cooling(unittest.TestCase):
    @staticmethod
    def build(values: Mapping[str, float], fluid: str = "methane") -> dict[str, Any]:
        gas = HotGas(values["chamber_pressure_pa"], values["chamber_temperature_k"], 1830.0, 2700.0, 1.0e-4, 0.55, 1.16,
                     sqrt(values["throat_area_m2"] / pi), 0.4, 0.1)
        return {"contour": generate_nozzle_contour(contour="conical", throat_area_m2=values["throat_area_m2"],
                                                   area_ratio=values["area_ratio"], gamma=1.16, chamber_radius_ratio=2.0),
                "gas": gas, "wall_material": None, "wall_thermal_conductivity_w_m_k": values["conductivity_w_m_k"],
                "channels": CoolingChannels(count=80, width_m=values["channel_width_m"], height_m=values["channel_height_m"],
                                            hot_wall_thickness_m=values["hot_wall_thickness_m"],
                                            roughness_m=values["roughness_m"]),
                "coolant": Coolant(fluid=fluid, inlet_temperature_k=values["inlet_temperature_k"],
                                   inlet_pressure_pa=values["inlet_pressure_pa"], mass_flow_kg_s=values["mass_flow_kg_s"])}

    @pytest.mark.ykn_claim("rpl.regen_chamber#derivatives", scope={"case": {"set": ["cooled chamber with Bartz's heat flux"]}},
                           oracle={"kind": "hand_derivation", "revision": "central differences of complete solutions"})
    def test_twelve_inputs(self) -> None:
        first = {"chamber_pressure_pa": 6.0e6, "chamber_temperature_k": 3400.0, "throat_area_m2": 0.008, "area_ratio": 6.0,
                 "inlet_temperature_k": 130.0, "inlet_pressure_pa": 1.6e7, "mass_flow_kg_s": 7.0, "channel_width_m": 1.4e-3,
                 "channel_height_m": 4.0e-3, "hot_wall_thickness_m": 8.0e-4, "roughness_m": 2.0e-6, "conductivity_w_m_k": 320.0}
        second = {**first, "inlet_temperature_k": 70.0, "mass_flow_kg_s": 2.2, "chamber_pressure_pa": 5.0e6}
        few = ("chamber_pressure_pa", "inlet_temperature_k", "mass_flow_kg_s", "roughness_m")
        for fluid, values, names in (("methane", first, tuple(first)), ("parahydrogen", second, few)):
            def solved(changed: Mapping[str, float], fluid: str = fluid) -> Any:
                return solve_regen_chamber(**self.build(changed, fluid))

            base = solved(values)
            found = cooling_derivatives(lambda changed, fluid=fluid: self.build(changed, fluid), values, result=base,
                                        names=names)
            self.assertEqual([item.input for item in found], list(names))
            for item in found:
                changes = {share: [solved({**values, item.input: item.value * (1.0 + share)}) for share in (share, -share)]
                           for share in (4.0e-3, 2.0e-3)}
                for name in RESULTS:
                    coarse, fine = ((getattr(more, name) - getattr(less, name)) / (2.0 * share * item.value)
                                    for share, (more, less) in changes.items())
                    expected, scale = (4.0 * fine - coarse) / 3.0, abs(getattr(base, name) / item.value)
                    with self.subTest(fluid=fluid, input=item.input, result=name):
                        self.assertLess(abs(getattr(item, name) - expected), 1.5e-6 * scale)

    def test_every_station(self) -> None:
        """Wall, coolant and Mach number along channels whose width and count change, against central differences, in both directions of the flow."""
        values = {"inlet_temperature_k": 130.0, "mass_flow_kg_s": 7.0, "width_at_the_throat_m": 1.1e-3, "height_m": 4.5e-3, "wall_m": 8.0e-4}
        base = self.build({"chamber_pressure_pa": 6.0e6, "chamber_temperature_k": 3400.0, "throat_area_m2": 0.008, "area_ratio": 6.0,
                           "inlet_temperature_k": 130.0, "inlet_pressure_pa": 1.6e7, "mass_flow_kg_s": 7.0, "channel_width_m": 1.4e-3,
                           "channel_height_m": 4.0e-3, "hot_wall_thickness_m": 8.0e-4, "roughness_m": 2.0e-6, "conductivity_w_m_k": 320.0})
        ends = [item.x_m for item in base["contour"].stations][::len(base["contour"].stations) - 1]
        for counterflow in (True, False):
            def arguments(changed: Mapping[str, float], counterflow: bool = counterflow) -> dict[str, Any]:
                middle, height, wall = changed["width_at_the_throat_m"], changed["height_m"], changed["wall_m"]
                return {**base, "channels": ChannelProfile((ends[0], 0.0, 0.05, ends[1]), (2.0e-3, middle, middle, 2.0e-3), (height,) * 4, (wall,) * 4,
                                                           (90, 90, 120, 120), 2.0e-6, 5.0),
                        "coolant": Coolant(fluid="methane", inlet_temperature_k=changed["inlet_temperature_k"], inlet_pressure_pa=1.6e7,
                                           mass_flow_kg_s=changed["mass_flow_kg_s"], counterflow=counterflow)}

            here = solve_regen_chamber(**arguments(values))
            found = station_derivatives(arguments, values, result=here)
            totals = cooling_derivatives(arguments, values, result=here)
            hottest = max(range(len(here.stations)), key=lambda k: here.stations[k].hot_wall_temperature_k)
            self.assertEqual([item.input for item in found], list(values))
            for item, total in zip(found, totals, strict=True):
                self.assertEqual((item.hot_wall_temperature_k[hottest], item.coolant_outlet_temperature_k, item.coolant_pressure_drop_pa),
                                 (total.maximum_hot_wall_temperature_k, total.coolant_outlet_temperature_k, total.coolant_pressure_drop_pa))
                # One station lies 0.06 K from the critical temperature, where the conductivity has a peak that a longer step would cross.
                more, less = (solve_regen_chamber(**arguments({**values, item.input: item.value * (1.0 + share)})) for share in (1e-5, -1e-5))
                for name in ("hot_wall_temperature_k", "coolant_temperature_k", "coolant_pressure_pa", "coolant_mach"):
                    expected = [(getattr(a, name) - getattr(b, name)) / (2e-5 * item.value) for a, b in zip(more.stations, less.stations, strict=True)]
                    size = max(abs(getattr(station, name)) for station in here.stations) / item.value
                    with self.subTest(counterflow=counterflow, input=item.input, result=name):
                        self.assertLess(max(abs(a - b) for a, b in zip(getattr(item, name), expected, strict=True)), 1e-5 * size)

    def test_the_two_dimensional_wall_is_refused(self) -> None:
        values = {"chamber_pressure_pa": 6.0e6}
        with self.assertRaises(InputError) as caught:
            cooling_derivatives(lambda changed: {"wall_model": "2d"}, values)
        self.assertEqual(caught.exception.code, "derivative_not_available")


class Rule(unittest.TestCase):
    def test_both_sides_and_one_side(self) -> None:
        def limited(value: float) -> float:
            if value < 2.0:
                raise DomainError("too small", field="value")
            return value ** 3

        for value in (3.0, 2.0):
            slope = sum(weight * item for weight, item in difference_rule(limited, value, 1.0e-4))
            with self.subTest(value=value):
                self.assertAlmostEqual(slope, 3.0 * value ** 2, places=6)
        with self.assertRaises(DomainError):
            difference_rule(limited, 1.0, 1.0e-4)


class Routes(unittest.TestCase):
    def test_modes(self) -> None:
        plain = dispatch_calculation(MODES, {"gas_profile": "layered", "response_model": "time_lag"})
        self.assertIsNone(plain["derivatives"])
        request = {"gas_profile": "layered", "response_model": "time_lag", "derivatives": True}
        answer = dispatch_calculation(MODES, request)
        found = answer["derivatives"]
        self.assertEqual(found["mode"], answer["least_stable"]["name"])
        self.assertEqual([item["input"] for item in found["inputs"]], [
            "chamber_pressure_pa", "oxidizer_fuel_ratio", "chamber_radius_m", "chamber_length_m", "contraction_ratio",
            "convergent_half_angle_deg", "sound_speed_factor", "combustion_length_m", "interaction_index",
            "sensitive_time_lag_s"])
        by_name = {item["input"]: item for item in found["inputs"]}
        lag = by_name["sensitive_time_lag_s"]
        pinned = {item["input"]: item["value"] for item in found["inputs"]}
        width = 1.0e-3 * lag["value"]
        ends = [next(mode for mode in dispatch_calculation(MODES, {
            **request, **pinned, "derivatives": False, "sensitive_time_lag_s": lag["value"] + side * width})["modes"]
                     if mode["name"] == found["mode"]) for side in (1.0, -1.0)]
        self.assertAlmostEqual((ends[0]["growth_rate_s"] - ends[1]["growth_rate_s"]) / (2.0 * width)
                               / lag["growth_rate_s_per_unit"], 1.0, places=4)
        named = dispatch_calculation(MODES, {**request, "derivative_mode": answer["modes"][-1]["name"]})
        self.assertEqual(named["derivatives"]["mode"], answer["modes"][-1]["name"])
        with self.assertRaises(InputError):
            dispatch_calculation(MODES, {**request, "derivative_mode": "9T"})

    def test_a_jump_is_named_and_left_out(self) -> None:
        """At the default position the slot begins at the face, and a plane changes the side of the slot."""
        answer = dispatch_calculation(MODES, {"gas_profile": "layered", "absorber_type": "helmholtz", "derivatives": True})
        self.assertNotIn("absorber_position_m", [item["input"] for item in answer["derivatives"]["inputs"]])
        self.assertIn("absorber_tuning_frequency_hz", [item["input"] for item in answer["derivatives"]["inputs"]])
        self.assertEqual({item["code"] for item in answer["warnings"]} & {"no_derivative", "absorbers_present"},
                         {"no_derivative", "absorbers_present"})

    def test_neutral_curve_and_cooling(self) -> None:
        curve = dispatch_calculation("/api/v1/acoustics/neutral-curve", {"gas_profile": "layered", "derivatives": True})
        found = curve["curves"][0]["derivatives"]
        self.assertEqual(found[0]["input"], "chamber_pressure_pa")
        self.assertNotIn("interaction_index", [item["input"] for item in found])
        cooled = dispatch_calculation("/api/v1/regen-chamber", {"derivatives": True, "channel_helix_angle_deg": 10.0})
        by_name = {item["input"]: item for item in cooled["derivatives"]}
        self.assertEqual(len(by_name), 12)
        self.assertLess(by_name["coolant_mass_flow_kg_s"]["maximum_hot_wall_temperature_k_per_unit"], 0.0)
        self.assertGreater(by_name["heat_flux_factor"]["maximum_hot_wall_temperature_k_per_unit"], 0.0)
        with self.assertRaises(InputError) as caught:
            dispatch_calculation("/api/v1/regen-chamber", {"derivatives": True, "wall_model": "2d"})
        self.assertEqual(caught.exception.code, "derivative_not_available")


if __name__ == "__main__":
    unittest.main()
