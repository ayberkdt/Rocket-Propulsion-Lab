"""Plain orifice: published relations, momentum balance, regime limits and the inverse."""

from __future__ import annotations

import math
import unittest

from rocket_propulsion.core.errors import DomainError, RocketPropulsionError
from rocket_propulsion.injection.orifice_regimes import (
    OrificeFlow,
    OrificeLiquid,
    PlainOrifice,
    orifice_diameters_for_mass_flow,
    plain_orifice_flow,
)

WATER = OrificeLiquid(998.0, 1.0e-3, 2340.0)
MIXED = {"upstream_pressure_pa": 1e5 + 2.05e5, "chamber_pressure_pa": 1e5, "length_over_diameter": 4.0}


def run(drop: float, chamber: float = 1e5, slenderness: float = 4.0, rounding: float = 0.0,
        liquid: OrificeLiquid = WATER, diameter: float = 1e-3) -> OrificeFlow:
    return plain_orifice_flow(PlainOrifice(diameter, slenderness * diameter, rounding * diameter), liquid,
                              upstream_pressure_pa=chamber + drop, chamber_pressure_pa=chamber)


class PublishedRelations(unittest.TestCase):
    def test_attached_coefficient(self) -> None:
        """Lichtarowicz fit as printed: ``1/Cd = 1/(0.827 - 0.0085 L/d) + 20 (1 + 2.25 L/d)/Re``."""
        for slenderness in (2.0, 5.0, 10.0):
            flow = run(1e5, 5e6, slenderness)
            expected = 1.0 / (1.0 / (0.827 - 0.0085 * slenderness)
                              + 20.0 * (1.0 + 2.25 * slenderness) / flow.reynolds_number)
            self.assertEqual(flow.regime, "attached")
            self.assertAlmostEqual(flow.discharge_coefficient, expected, places=13)
            self.assertAlmostEqual(flow.mass_flow_kg_s, expected * 0.25 * math.pi * 1e-6 * math.sqrt(2 * 998.0 * 1e5),
                                   places=12)
            self.assertAlmostEqual(flow.jet_diameter_m, 1e-3, places=15)

    def test_boundaries_of_the_regimes(self) -> None:
        """``K_i = 1.9 (1 - r/d)^2 - 1000/Re`` and ``K_f = 1 + 1/[(1 + L/4d)(1 + 2000/Re) e^(70 r/d)]``."""
        flow = run(2e5, 1e5, 4.0, 0.02)
        re = flow.reynolds_number
        self.assertAlmostEqual(flow.inception_number, 1.9 * 0.98 ** 2 - 1000.0 / re, places=13)
        self.assertAlmostEqual(flow.flip_number, 1.0 + 1.0 / (2.0 * (1.0 + 2000.0 / re) * math.exp(1.4)), places=13)
        self.assertAlmostEqual(flow.cavitation_number, (3e5 - 2340.0) / 2e5, places=13)

    def test_sequence_of_regimes_with_the_pressure_drop(self) -> None:
        regimes = [run(drop, 1e5, 6.0).regime for drop in (0.5e5, 1e5, 2e5, 4e5, 1e6)]
        self.assertEqual(regimes, ["attached", "attached", "cavitating", "flipped", "flipped"])
        # A well rounded inlet neither flips nor, up to a much larger drop, cavitates.
        self.assertNotEqual(run(1e6, 1e5, 6.0, 0.08).regime, "flipped")

    def test_flipped_jet(self) -> None:
        flow = run(1e6)
        self.assertEqual(flow.discharge_coefficient, 0.611)
        self.assertAlmostEqual(flow.jet_velocity_m_s, math.sqrt(2.0 * 1e6 / 998.0), places=11)
        self.assertAlmostEqual((flow.jet_diameter_m / 1e-3) ** 2, 0.611, places=12)
        self.assertIn("hydraulic_flip", [warning.code for warning in flow.warnings])


class Physics(unittest.TestCase):
    def test_cavitating_flow_ignores_the_chamber_pressure(self) -> None:
        """``Cc sqrt(K)`` is a flow limited by the vena contracta: supply pressure fixed, chamber varied."""
        supply = 3.0e5
        hole = PlainOrifice(1e-3, 6e-3)
        flows = [plain_orifice_flow(hole, WATER, upstream_pressure_pa=supply, chamber_pressure_pa=chamber)
                 for chamber in (0.95e5, 1.0e5, 1.05e5)]
        self.assertEqual({flow.regime for flow in flows}, {"cavitating"})
        for flow in flows:
            self.assertAlmostEqual(flow.mass_flow_kg_s / flows[0].mass_flow_kg_s, 1.0, places=12)
            self.assertEqual(flow.chamber_pressure_sensitivity, 0.0)

    def test_momentum_balance_of_the_cavitating_jet(self) -> None:
        """Vena contracta to exit: ``m (U - U_c) = (p_v - p_2) A``."""
        flow = run(2e5, 1e5, 6.0)
        self.assertEqual(flow.regime, "cavitating")
        area = 0.25 * math.pi * 1e-6
        throat = math.sqrt(2.0 * (3e5 - 2340.0) / 998.0)
        self.assertAlmostEqual(flow.mass_flow_kg_s / (998.0 * 0.611 * area * throat), 1.0, places=12)
        self.assertAlmostEqual(flow.mass_flow_kg_s * (flow.jet_velocity_m_s - throat) / ((2340.0 - 1e5) * area), 1.0,
                               places=9)
        # The published form of the same balance.
        cc, p1, p2, pv = 0.611, 3e5, 1e5, 2340.0
        printed = (2 * cc * p1 - p2 + (1 - 2 * cc) * pv) / (cc * math.sqrt(2.0 * 998.0 * (p1 - pv)))
        self.assertAlmostEqual(flow.jet_velocity_m_s / printed, 1.0, places=12)

    def test_flow_is_continuous_at_inception(self) -> None:
        """At fixed supply pressure the flow rises to the cavitation limit and stays there."""
        hole = PlainOrifice(1e-3, 6e-3)
        previous = 0.0
        largest = 0.0
        for k in range(400):
            chamber = 2.9e5 - k * 5e2
            flow = plain_orifice_flow(hole, WATER, upstream_pressure_pa=3e5, chamber_pressure_pa=chamber)
            if flow.regime == "flipped":
                break
            self.assertGreaterEqual(flow.mass_flow_kg_s, previous * (1.0 - 1e-12))
            if previous:
                largest = max(largest, flow.mass_flow_kg_s / previous - 1.0)
            previous = flow.mass_flow_kg_s
        self.assertLess(largest, 0.03)

    def test_sensitivity_is_the_derivative(self) -> None:
        for drop, chamber in ((1e5, 5e6), (1e3, 1e5), (1e6, 1e5), (5e6, 5e6)):
            hole = PlainOrifice(1e-3, 4e-3)
            supply, step = chamber + drop, 1e-5 * drop
            up, down = (plain_orifice_flow(hole, WATER, upstream_pressure_pa=supply, chamber_pressure_pa=chamber + d)
                        for d in (step, -step))
            here = plain_orifice_flow(hole, WATER, upstream_pressure_pa=supply, chamber_pressure_pa=chamber)
            numeric = -chamber * (up.mass_flow_kg_s - down.mass_flow_kg_s) / (2.0 * step) / here.mass_flow_kg_s
            with self.subTest(drop=drop, regime=here.regime):
                self.assertAlmostEqual(here.chamber_pressure_sensitivity / numeric, 1.0, places=6)


class Inverse(unittest.TestCase):
    def test_every_hole_passes_the_flow_in_its_own_regime(self) -> None:
        for flow, supply, chamber in ((0.03, 7e6, 5e6), (1e-3, 3e5, 1e5), (0.02, 3e6, 1e5), (1e-6, 3e5, 1e5)):
            holes = orifice_diameters_for_mass_flow(WATER, mass_flow_kg_s=flow, upstream_pressure_pa=supply,
                                                    chamber_pressure_pa=chamber, length_over_diameter=5.0)
            self.assertGreaterEqual(len(holes), 1)
            for hole, result in holes:
                with self.subTest(regime=result.regime):
                    self.assertAlmostEqual(result.mass_flow_kg_s / flow, 1.0, places=11)
                    self.assertEqual(plain_orifice_flow(hole, WATER, upstream_pressure_pa=supply,
                                                        chamber_pressure_pa=chamber), result)

    def test_no_solution_is_missed(self) -> None:
        """Sign changes of ``m(d) - m`` on a fine diameter grid, regime jumps excluded, count the holes."""
        for k in range(12):
            target = 1e-3 * 1.6 ** k
            holes = orifice_diameters_for_mass_flow(WATER, mass_flow_kg_s=target, **MIXED)
            crossings = 0
            previous = None
            for i in range(3000):
                diameter = 1e-4 * 1.0025 ** i
                flow = run(2.05e5, 1e5, 4.0, diameter=diameter)
                sign = flow.mass_flow_kg_s > target
                if previous is not None and sign and not previous:
                    crossings += 1
                previous = sign
            with self.subTest(target=target):
                self.assertEqual(len(holes), crossings)

    def test_one_flow_with_several_holes(self) -> None:
        counts = {len(orifice_diameters_for_mass_flow(WATER, mass_flow_kg_s=1e-3 * 1.05 ** k, **MIXED))
                  for k in range(200)}
        self.assertEqual(counts, {1, 2})


class Validation(unittest.TestCase):
    def test_refusals(self) -> None:
        hole = PlainOrifice(1e-3, 4e-3)
        volatile = OrificeLiquid(998.0, 1e-3, 2e5)
        for liquid, supply, chamber, code in ((volatile, 1.5e5, 1e5, "flashing_inlet"),
                                              (volatile, 3e5, 1e5, "flashing_outlet")):
            with self.assertRaises(DomainError) as caught:
                plain_orifice_flow(hole, liquid, upstream_pressure_pa=supply, chamber_pressure_pa=chamber)
            self.assertEqual(caught.exception.code, code)
        cases = (
            lambda: PlainOrifice(0.0, 1e-3), lambda: PlainOrifice(1e-3, 1e-3, 1.5e-4),
            lambda: OrificeLiquid(998.0, 0.0, 0.0), lambda: OrificeLiquid(998.0, 1e-3, -1.0),
            lambda: plain_orifice_flow(hole, WATER, upstream_pressure_pa=1e5, chamber_pressure_pa=1e5),
            lambda: plain_orifice_flow("x", WATER, upstream_pressure_pa=2e5, chamber_pressure_pa=1e5),
            lambda: plain_orifice_flow(PlainOrifice(1e-3, 0.1), WATER, upstream_pressure_pa=2e5,
                                       chamber_pressure_pa=1e5),
            lambda: orifice_diameters_for_mass_flow(WATER, mass_flow_kg_s=0.0, upstream_pressure_pa=2e5,
                                                   chamber_pressure_pa=1e5, length_over_diameter=4.0),
        )
        for index, call in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(RocketPropulsionError):
                call()

    def test_warnings_mark_the_fit_limits(self) -> None:
        self.assertIn("outside_discharge_fit", [w.code for w in run(1e5, 5e6, 14.0).warnings])
        self.assertIn("rounded_inlet", [w.code for w in run(1e5, 5e6, 4.0, 0.05).warnings])


if __name__ == "__main__":
    unittest.main()
