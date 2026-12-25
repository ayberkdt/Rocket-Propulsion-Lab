"""Integrated gas-side heat load against the coolant enthalpy rise of NASA TN D-3532 firings.

The 500-lbf dump-cooled LOX/GH2 engine of TN D-3532 was cooled by liquid
hydrogen whose inlet and outlet temperature and pressure were measured
(Table II). The measured heat load is ``W_c [h(T_out, p_out) - h(T_in, p_in)]``
with the package's parahydrogen equation of state, the same bookkeeping as
the authors' Eq. (1) with enthalpy in place of ``c_p dT``.

The prediction integrates ``h_Bartz (T_aw - T_w)`` over the Fig. 3 wall
(1.881 in. chamber radius, 4.352 in. arcs, 15 deg exit cone). The gas state is
the CEA-equivalent equilibrium for GH2 (298.15 K) and LOX at the firing's
O/F and 114.7 psia, scaled to the authors' "calculated combustion chamber
total temperature" (Table I), i.e. ``T_c`` and ``c*`` with
``eta_c* = sqrt(T_table / T_ideal)``.

What it shows (a bracketing check, not an accuracy target): the wall
temperature, which the report gives only as Fig. 15 curves between about 900
and 1600 K, decides the answer. Uniform walls of 1100 K and 1500 K bracket the
measured heat load for firings 8-10, from about 1.36 to 0.92 times it; the
ideal (eta = 1) gas over-predicts by 1.5-1.9 times at 700-1000 K. The
convergence half-angle (not printed; 15-24.7 deg fit the drawing) changes the
result by under 1 %.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from validation.nasa_dump_cooled import comparison as case

DATA = json.loads((Path(__file__).parent / "reference_data" / "hotfire_tn_d3532.json").read_text(encoding="utf-8"))
SHAPE = DATA["geometry_in"]
CHAMBER, THROAT, EXIT = (0.5 * SHAPE[f"{name}_diameter"] * case.INCH for name in ("chamber", "throat", "exit"))
TO_THROAT, TO_EXIT = SHAPE["injector_to_throat"] * case.INCH, SHAPE["injector_to_exit"] * case.INCH


class TnD3532HeatLoad(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cases = {}
        for key, firing in DATA["firings"].items():
            corrected, eta = case.gas_state(DATA, firing, efficiency_corrected=True)
            ideal, _ = case.gas_state(DATA, firing, efficiency_corrected=False)
            cls.cases[key] = {"measured": case.measured_load(firing), "eta": eta, "corrected": corrected, "ideal": ideal}

    def test_contour_matches_the_drawing(self) -> None:
        for theta in (15.0, 24.5):
            r = case.wall_radius(DATA, theta)
            self.assertAlmostEqual(r(0.0), CHAMBER, places=12)
            self.assertAlmostEqual(r(TO_THROAT), THROAT, places=12)
            self.assertLess(abs(r(TO_EXIT) - EXIT), 2e-4)  # 2.94 in. of divergence against the printed 10.94 - 8

    def test_measured_heat_load_and_spin_state(self) -> None:
        for key, firing in self.cases.items():
            with self.subTest(firing=key):
                self.assertGreater(firing["measured"], 2.0e5)
                self.assertLess(firing["measured"], 2.7e5)
                normal = case.measured_load(DATA["firings"][key], "normal_hydrogen")
                self.assertLess(abs(normal / firing["measured"] - 0.87), 0.02)

    def test_efficiency_implied_by_table_i(self) -> None:
        for firing in self.cases.values():
            self.assertGreater(firing["eta"], 0.95)
            self.assertLess(firing["eta"], 0.98)

    def test_wall_temperature_band_brackets_the_measurement(self) -> None:
        for key, firing in self.cases.items():
            cool_wall = case.predicted_load(DATA, firing["corrected"], 20.0, 1100.0) / firing["measured"]
            hot_wall = case.predicted_load(DATA, firing["corrected"], 20.0, 1500.0) / firing["measured"]
            with self.subTest(firing=key):
                self.assertGreater(cool_wall, 1.0)
                self.assertLess(cool_wall, 1.40)
                self.assertLess(hot_wall, 1.0)
                self.assertGreater(hot_wall, 0.90)

    def test_ideal_gas_state_overpredicts(self) -> None:
        for firing in self.cases.values():
            ratio = case.predicted_load(DATA, firing["ideal"], 20.0, 1000.0) / firing["measured"]
            self.assertGreater(ratio, 1.45)

    def test_convergence_angle_is_immaterial(self) -> None:
        firing = self.cases["9"]
        a = case.predicted_load(DATA, firing["corrected"], 15.0, 1300.0)
        b = case.predicted_load(DATA, firing["corrected"], 24.5, 1300.0)
        self.assertLess(abs(a / b - 1.0), 0.01)


if __name__ == "__main__":
    unittest.main()
