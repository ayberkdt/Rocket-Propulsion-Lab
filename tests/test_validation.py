"""Declared comparisons: the outcome of a row, changed files, and the tables of every case."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from math import fsum
from pathlib import Path

from validation import protocol
from validation.protocol import ProtocolError, Row, judge


class Outcomes(unittest.TestCase):
    def row(self, computed: float, **options) -> Row:
        return Row("q", {}, 100.0, computed, **options)

    def test_consistent_only_with_the_smallest_error(self):
        self.assertEqual(judge(self.row(104.0, uncertainty=(5.0, 10.0)))["outcome"], "consistent")
        self.assertEqual(judge(self.row(108.0, uncertainty=(5.0, 10.0)))["outcome"], "not_decidable")

    def test_model_error_only_beyond_the_largest_error(self):
        found = judge(self.row(130.0, uncertainty=(5.0, 10.0)))
        self.assertEqual(found["outcome"], "model_error")
        self.assertAlmostEqual(found["model_error_at_least"], 0.2)
        self.assertAlmostEqual(judge(self.row(70.0, uncertainty=(5.0, 10.0)))["model_error_at_least"], 0.2)

    def test_without_a_stated_error_nothing_is_decided(self):
        found = judge(self.row(300.0))
        self.assertEqual(found["outcome"], "not_decidable")
        self.assertAlmostEqual(found["relative_difference"], 2.0)

    def test_the_band_and_not_the_default_is_the_prediction(self):
        self.assertEqual(judge(self.row(120.0, uncertainty=(1.0, 1.0), band=(95.0, 125.0)))["outcome"], "consistent")
        found = judge(self.row(120.0, uncertainty=(1.0, 1.0), band=(110.0, 125.0)))
        self.assertAlmostEqual(found["model_error_at_least"], 0.09)

    def test_the_numerical_error_widens_the_prediction(self):
        self.assertEqual(judge(self.row(104.0, uncertainty=(1.0, 1.0)))["outcome"], "model_error")
        self.assertEqual(judge(self.row(104.0, uncertainty=(1.0, 1.0), numerical_error=3.5))["outcome"], "consistent")

    def test_a_quantity_through_zero_has_its_own_scale(self):
        found = judge(Row("reactance", {}, 0.0, 0.3, scale=1.5))
        self.assertAlmostEqual(found["relative_difference"], 0.2)
        self.assertAlmostEqual(found["beyond_band"], 0.2)

    def test_a_fitted_value_has_no_outcome(self):
        self.assertEqual(judge(self.row(100.0, uncertainty=(1.0, 1.0), role="fitted"))["outcome"], "fitted")


class StoredCases(unittest.TestCase):
    def test_declarations_data_results_and_code_agree(self):
        self.assertTrue(protocol.cases())
        for case in protocol.cases():
            with self.subTest(case):
                self.assertEqual(protocol.problems(case), [])

    def test_the_sample_of_a_long_case_notices_a_changed_value(self):
        """Three tests of the JPL nozzle stand for all; turbulent and laminarising ones are among them."""
        where = protocol.FOLDER / "jpl_nozzle_layer"
        stored = json.loads((where / "result.json").read_text("utf-8"))
        self.assertEqual(protocol._sampled("jpl_nozzle_layer", where, stored), [])
        chosen = [row for row in stored["rows"] if row["condition"]["test"] in (245, 262, 268)]
        self.assertEqual({row["condition"]["group"] for row in chosen}, {"turbulent", "laminarising"})
        chosen[7]["computed"] *= 1.001
        self.assertEqual(len(protocol._sampled("jpl_nozzle_layer", where, stored)), 1)
        self.assertIsNone(protocol._sampled("jpl_nozzle", where, stored))

    def test_the_declaration_was_committed_before_the_result(self):
        known = [case for case in protocol.cases() if protocol.order_is_known(case)]
        if not known:
            self.skipTest("this copy of the repository has no history")
        for case in known:
            with self.subTest(case):
                self.assertIsNone(protocol.order(case))


class Tampering(unittest.TestCase):
    """Changes that would make a comparison look better than it is."""

    CASE = "jpl_nozzle"

    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.folder = Path(place.name) / self.CASE
        shutil.copytree(protocol.FOLDER / self.CASE, self.folder, ignore=shutil.ignore_patterns("__pycache__"))

    def edit(self, name, change):
        path = self.folder / name
        content = json.loads(path.read_text("utf-8"))
        change(content)
        path.write_text(json.dumps(content), encoding="utf-8")

    def test_an_untouched_copy_agrees(self):
        self.assertEqual(protocol.problems(self.CASE, self.folder), [])

    def test_a_declaration_changed_after_the_calculation(self):
        self.edit("declaration.json", lambda c: c["quantities"][0]["measurement_uncertainty"].update(smallest=0.3))
        self.assertEqual(protocol.problems(self.CASE, self.folder),
                         [f"{self.CASE}: the declaration changed after the calculation."])

    def test_a_measured_value_changed_after_the_calculation(self):
        self.edit("data/heat_transfer.json", lambda c: c["rows"][0].__setitem__(5, 9.0))
        self.assertIn("data/heat_transfer.json changed", protocol.problems(self.CASE, self.folder)[0])

    def test_an_outcome_changed_in_the_result(self):
        self.edit("result.json", lambda c: c["rows"][0].update(computed=c["rows"][0]["measured"]))
        self.assertTrue(any("rows give other values now" in text for text in protocol.problems(self.CASE, self.folder)))

    def test_a_declaration_that_git_does_not_know(self):
        with self.assertRaisesRegex(ProtocolError, "before the calculation"):
            protocol.run(self.CASE, folder=self.folder)

    def test_a_second_calculation_needs_a_reason_and_keeps_the_first_outcome(self):
        self.edit("declaration.json", lambda c: c["groups"].update(turbulent_throat_reynolds=2_000_000))
        with self.assertRaisesRegex(ProtocolError, "State the reason"):
            protocol.run(self.CASE, folder=self.folder, commit="0" * 40)
        before = json.loads((self.folder / "result.json").read_text("utf-8"))
        after = protocol.run(self.CASE, folder=self.folder, commit="0" * 40, reason="another limit")
        self.assertEqual(after["history"][-1]["reason"], "another limit")
        self.assertEqual(after["history"][-1]["summary"], before["summary"])
        self.assertEqual(protocol.problems(self.CASE, self.folder), [])

    def test_a_declaration_without_a_statement_on_the_error(self):
        self.edit("declaration.json", lambda c: c["quantities"][0].pop("measurement_uncertainty"))
        with self.assertRaisesRegex(ProtocolError, "measurement_uncertainty"):
            protocol.declaration(self.CASE, self.folder)


class JplTables(unittest.TestCase):
    """Check sums of the transcribed tables of JPL TR 32-415."""

    @staticmethod
    def table(name):
        return json.loads((protocol.FOLDER / "jpl_nozzle" / "data" / name).read_text("utf-8"))

    def column(self, rows, index):
        values = [row[index] for row in rows if row[index] is not None]
        return len(values), round(fsum(values), 4)

    def test_table_b1_and_the_headings(self):
        tests = self.table("tests.json")["tests"]
        self.assertEqual(len({row[0] for row in tests}), 44)
        self.assertEqual([self.column(tests, k) for k in range(1, 5)], EXPECTED["tests"])

    def test_table_b2(self):
        table = self.table("wall_pressure.json")
        values = [value for entry in table["tests"] for value in entry[3] if value is not None]
        self.assertEqual((len(table["tests"]), len(values), round(fsum(values), 4)), EXPECTED["wall_pressure"])
        self.assertTrue(all(len(entry[3]) == len(table["taps"]) == 32 for entry in table["tests"]))

    def test_table_b3(self):
        rows = self.table("heat_transfer.json")["rows"]
        self.assertEqual(len(rows), 44 * 22)
        self.assertEqual([self.column(rows, k) for k in range(2, 6)], EXPECTED["heat_transfer"])


#: Number of values and sum of each column.
EXPECTED = {
    "tests": [(44, 594.0), (44, 4895.7), (44, 64077.0), (44, 176.469)],
    "wall_pressure": (33, 942, 404.18),
    "heat_transfer": [(902, 151.6207), (903, 691603.0), (876, 1025472.0), (814, 2792.836)],
}


if __name__ == "__main__":
    unittest.main()


class ColdAbsorbers(unittest.TestCase):
    """The comparison code gives back what the library generated."""

    def test_the_distance_of_the_plates_is_recovered(self):
        from validation.cold_absorber.comparison import Rig

        text = protocol.declaration("cold_absorber")
        data = json.loads((protocol.FOLDER / "cold_absorber/data/measurements.json").read_text("utf-8"))
        rig = Rig(text, data, 343.2, 0.002)
        rig.spacing = 0.083
        frequency, _ = rig.mode("1T-", 0.7)
        other = Rig(text, data, 343.2, 0.002)
        other.fit_spacing(0.7, frequency)
        self.assertAlmostEqual(other.spacing, 0.083, delta=1e-8)
        self.assertAlmostEqual(other.mode("2T+", 0.5)[1], rig.mode("2T+", 0.5)[1], delta=1e-5)

    def test_the_depth_of_the_liner_is_recovered(self):
        from validation.air import air
        from validation.ct57.comparison import fitted_depth, surface

        gas = air(293.15, 101325.0, {"N2": 0.79, "O2": 0.21})
        liner = {"tube_diameter_m": 6e-4, "tube_depth_m": 0.0856, "open_area_fraction": 0.57}
        target = surface({**liner, "tube_depth_m": 0.0712}, gas, 1e-4, 1000.0).imag
        self.assertAlmostEqual(fitted_depth(liner, gas, 1e-4, 1000.0, target), 0.0712, delta=1e-12)

    def test_air_at_room_temperature(self):
        """Sound speed of dry air at 20 C: 343.2 m/s; the mixture without argon is 0.2 % faster."""
        from validation.air import air, temperature_for

        gas = air(293.15, 101325.0, {"N2": 0.7905, "O2": 0.2095})
        self.assertAlmostEqual(gas.sound_speed_m_s, 343.2, delta=0.8)
        self.assertAlmostEqual(temperature_for(gas.sound_speed_m_s, 101325.0, {"N2": 0.7905, "O2": 0.2095}), 293.15, places=6)
