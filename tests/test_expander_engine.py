"""Balance of an expander engine: NASA's calculated state with the same parts, conservation, and what happens when a part does not suffice."""

from __future__ import annotations

import json
import math
import unittest
from dataclasses import replace
from pathlib import Path

import pytest

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.design.expander_engine import (
    ExpanderEngine,
    FlowLine,
    PumpMap,
    TurbineMap,
    balance_expander_engine,
)
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid
from validation.rl10_engine import comparison

DATA = json.loads((Path(__file__).resolve().parents[1] / "validation" / "rl10_engine" / "data" / "engine.json").read_text("utf-8"))
PUMP = PumpMap(0.05, 2e-4, ((0.02, 0.6), (0.2, 0.4)), ((0.02, 0.5), (0.2, 0.6)))


def flat_engine(**changes: object) -> ExpanderEngine:
    """An engine with maps that do not change, so that its balance can be written down."""
    pump = PumpMap(0.06, 1e-4, ((0.0, 0.5), (10.0, 0.5)), ((0.0, 0.6), (10.0, 0.6)))
    turbine = TurbineMap(0.07, ((0.0, 0.7), (1.0, 0.7)), ((1.0, ((0.0, 4e-4), (1.0, 4e-4))),))
    return replace(ExpanderEngine((pump,), (pump,), turbine, oxidizer_speed_ratio=0.3), **changes)


def balance(engine: ExpanderEngine, *, heat: float = 3e6, chamber: float = 3e6, drop: float = 5e5, fuel: float = 2.0):
    return balance_expander_engine(engine, chamber_pressure_pa=chamber, fuel_flow_kg_s=fuel, oxidizer_flow_kg_s=5.0 * fuel, fuel_tank=(21.0, 2e5), oxidizer_tank=(92.0, 3e5), jacket=lambda *_: (heat, drop))


class NasaTests(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.expander_engine_balance#rocets", kind="independent_numerical_test", scope={"case": {"set": ["the state of NASA TM-107318, Table 6.1.1"]}},
                           oracle={"kind": "independent_implementation", "revision": "ROCETS, NASA TM-107318, Table 6.1.1", "shared_dependencies": []})
    def test_the_state_that_nasa_calculated_from_the_same_maps(self) -> None:
        """ROCETS defines the head of a stage otherwise and reads the maps from tables of its own; a little over one per cent remains."""
        found = comparison.check_of_the_balance(DATA)
        allowed = {"shaft speed, rpm": 0.012, "fuel pump discharge, psia": 0.01, "oxygen pump discharge, psia": 0.02, "turbine inlet, psia": 0.01, "turbine exit, psia": 0.002, "turbine efficiency": 0.002}
        for name, (here, there) in found.items():
            with self.subTest(quantity=name):
                self.assertLess(abs(here / there - 1.0), allowed[name])

    def test_the_maps_give_the_heads_of_the_table(self) -> None:
        """Table 6.1.1: 16,858 and 17,901 ft at 637.8 and 641.0 gal/min, 1,212 ft at 199.9."""
        engine = comparison.engine_of(DATA, comparison.Errors())
        for stage, speed, flow, head, efficiency in ((engine.fuel_stages[0], 31494.0, 637.8, 16858.0, 0.5854), (engine.fuel_stages[1], 31494.0, 641.0, 17901.0, 0.5686), (engine.oxidizer_stages[0], 12598.0, 199.9, 1212.0, 0.6408)):
            work, share = stage.work(flow * comparison.GPM, speed * comparison.RPM)
            with self.subTest(head=head):
                self.assertLess(abs(work / 9.80665 / 0.3048 / head - 1.0), 0.012)
                self.assertLess(abs(share / efficiency - 1.0), 0.04)


class BalanceTests(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.expander_engine_balance#conservation", scope={"case": {"set": ["an engine with flat maps"]}},
                           oracle={"kind": "hand_derivation", "revision": "first law and balance of mass"})
    def test_energy_and_flow_are_conserved(self) -> None:
        engine = flat_engine(drag_torque_n_m=2.0, fuel_leakage=(0.01,), fuel_injector=FlowLine.from_point(4e5, 2.0, 4.0), turbine_to_injector=FlowLine.from_point(1e5, 2.0, 4.0), pump_to_jacket=FlowLine.from_point(2e5, 2.0, 70.0))
        found = balance(engine)
        at = found.stations
        left = 2.0 * 0.99
        self.assertAlmostEqual(at["jacket inlet"].mass_flow_kg_s, left, places=12)
        self.assertAlmostEqual(found.turbine_power_w / (found.fuel_pump_power_w + found.oxidizer_pump_power_w + found.drag_power_w), 1.0, places=8)
        self.assertAlmostEqual((at["fuel pump discharge"].enthalpy_j_kg - at["fuel pump inlet"].enthalpy_j_kg) * 2.0 / found.fuel_pump_power_w, 1.0, places=6)
        self.assertAlmostEqual((at["jacket outlet"].enthalpy_j_kg - at["jacket inlet"].enthalpy_j_kg) / 3e6, 1.0, places=6)
        self.assertAlmostEqual((at["turbine inlet"].enthalpy_j_kg - at["fuel plenum"].enthalpy_j_kg) * left / found.turbine_power_w, 1.0, places=6)
        self.assertAlmostEqual(found.bypass_flow_kg_s + found.turbine_flow_kg_s, left, places=9)
        self.assertAlmostEqual((at["fuel plenum"].pressure_pa - 3e6) / engine.fuel_injector.drop_pa(left, at["fuel plenum"].density_kg_m3), 1.0, places=6)

    def test_the_head_is_the_work_along_the_isentrope(self) -> None:
        found = balance(flat_engine())
        ideal = 0.5 * (found.shaft_speed_rad_s * 0.06) ** 2
        hydrogen, first = reference_fluid("parahydrogen"), found.stations["fuel pump inlet"]
        entropy = hydrogen.state_tp(first.temperature_k, first.pressure_pa).entropy_j_kg_k
        low, high = first.temperature_k, first.temperature_k + 10.0
        for _ in range(60):
            middle = 0.5 * (low + high)
            low, high = (middle, high) if hydrogen.state_tp(middle, found.stations["fuel pump discharge"].pressure_pa).entropy_j_kg_k < entropy else (low, middle)
        end = hydrogen.state_tp(low, found.stations["fuel pump discharge"].pressure_pa)
        self.assertAlmostEqual((end.enthalpy_j_kg - first.enthalpy_j_kg) / ideal, 1.0, places=6)

    def test_more_heat_leaves_more_to_the_bypass_and_little_heat_starves_the_turbine(self) -> None:
        shares = [balance(flat_engine(), heat=heat).bypass_flow_kg_s for heat in (2e6, 3e6, 4e6)]
        self.assertEqual(shares, sorted(shares))
        weak = balance(flat_engine(turbine=TurbineMap(0.07, ((0.0, 0.7), (1.0, 0.7)), ((1.0, ((0.0, 1e-3), (1.0, 1e-3))),))))
        self.assertLess(weak.bypass_flow_kg_s, 0.0)
        self.assertIn("turbine_starved", [item.code for item in weak.warnings])

    def test_what_a_part_cannot_do_is_refused(self) -> None:
        with self.assertRaises(ConvergenceError) as caught:
            balance(flat_engine(turbine=TurbineMap(0.07, ((0.0, 0.01), (1.0, 0.01)), ((1.0, ((0.0, 4e-4), (1.0, 4e-4))),))))
        self.assertEqual(caught.exception.code, "no_power_balance")
        with self.assertRaises(DomainError) as refused:
            PUMP.work(1.0, 100.0)
        self.assertEqual(refused.exception.code, "component_map_range")

    def test_bad_parts_are_refused(self) -> None:
        for make in (lambda: PumpMap(0.0, 1e-4, ((0.0, 1.0), (1.0, 1.0)), ((0.0, 0.5), (1.0, 0.5))), lambda: PumpMap(0.1, 1e-4, ((0.0, 1.0),), ((0.0, 0.5), (1.0, 0.5))), lambda: FlowLine(-1.0),
                     lambda: TurbineMap(0.1, ((0.0, 0.5), (1.0, 0.5)), ()), lambda: TurbineMap(0.1, ((0.0, 0.5), (1.0, 0.5)), ((1.0, ((0.0, 1e-4), (1.0, 1e-4))),), 0), lambda: flat_engine(fuel_leakage=(0.1, 0.1)),
                     lambda: flat_engine(drag_torque_n_m=-1.0), lambda: flat_engine(oxidizer_stages=()), lambda: balance(flat_engine(), chamber=math.nan), lambda: balance(flat_engine(), fuel=-1.0)):
            with self.assertRaises(DomainError):
                make()


if __name__ == "__main__":
    unittest.main()
