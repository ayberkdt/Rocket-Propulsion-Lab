"""The open tables of measurements: they fit their originals, their units are right, and every number can be traced to a page."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import statistics
import unittest
from pathlib import Path

from scripts import measurement_data

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = json.loads((ROOT / "data" / "datapackage.json").read_text("utf-8"))
TABLES = {item["name"]: item for item in PACKAGE["resources"]}
#: End of a column name and the unit that it announces.
ENDS = {"_pa": "Pa", "_k": "K", "_m": "m", "_m2": "m^2", "_m_s": "m/s", "_kg_s": "kg/s", "_kg_m2_s": "kg/(m^2*s)", "_kg_m3": "kg/m^3", "_hz": "Hz", "_1_s": "1/s", "_s": "s", "_n": "N", "_m3_s": "m^3/s", "_rad_s": "rad/s", "_deg": "deg", "_w_m2": "W/m^2",
        "_w_m2_k": "W/(m^2*K)", "_m_k_s": "m*K/s"}


def rows(name: str) -> list[dict[str, str]]:
    """Rows of a table as anybody reads them."""
    with open(ROOT / "data" / TABLES[name]["path"], encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def number(text: str) -> float:
    return float(text) if text else math.nan


class Form(unittest.TestCase):
    def test_the_tables_fit_the_originals(self) -> None:
        for path, text in measurement_data.files().items():
            with self.subTest(path.name):
                self.assertEqual(path.read_text("utf-8"), text, "run: PYTHONPATH=src python -m scripts.measurement_data")
        self.assertEqual({path.name for path in (ROOT / "data").glob("*.csv")}, {item["path"] for item in TABLES.values()})

    def test_every_cell_has_the_type_of_its_column(self) -> None:
        for name, table in TABLES.items():
            text = (ROOT / "data" / table["path"]).read_bytes()
            self.assertEqual((len(text), f"sha256:{hashlib.sha256(text).hexdigest()}"), (table["bytes"], table["hash"]))
            found, fields = rows(name), {field["name"]: field for field in table["schema"]["fields"]}
            self.assertEqual(list(found[0]), list(fields))
            keys = [tuple(row[key] for key in table["schema"]["primaryKey"]) for row in found]
            self.assertEqual(len(set(keys)), len(keys), name)
            self.assertTrue(all(all(key) for key in keys), name)
            for column, field in fields.items():
                cells = [row[column] for row in found if row[column]]
                with self.subTest(table=name, column=column):
                    self.assertTrue(cells or column == "note")
                    if field["type"] == "number":
                        self.assertTrue(all(math.isfinite(float(cell)) for cell in cells))
                    elif field["type"] == "integer":
                        self.assertTrue(all(str(int(cell)) == cell for cell in cells))
                    elif field["type"] == "boolean":
                        self.assertLessEqual(set(cells), {"true", "false"})

    def test_a_name_ends_with_the_unit_of_its_column(self) -> None:
        for name, table in TABLES.items():
            for field in table["schema"]["fields"]:
                with self.subTest(table=name, column=field["name"]):
                    self.assertTrue(field["description"])
                    self.assertEqual("unit" in field, field["type"] == "number")
                    end = max((end for end in ENDS if field["name"].endswith(end)), key=len, default="")
                    self.assertEqual(field.get("unit", "1"), ENDS.get(end, "1"))


class Origin(unittest.TestCase):
    def test_every_table_names_its_source_with_the_page_and_its_error(self) -> None:
        known = {entry["key"] for section in json.loads((ROOT / "docs" / "references.json").read_text("utf-8"))["sections"] for entry in section["references"]}
        for name, table in TABLES.items():
            with self.subTest(name):
                for source in table["sources"]:
                    self.assertIn(source["key"], known)
                    self.assertRegex(source["path"], r"^https://")
                    self.assertRegex(source["title"], r"\d{4}")  # the year, and no remark on what was used
                    self.assertNotRegex(source["title"], r"Used|Accessed|[*<]")
                    self.assertTrue(source["locator"])
                self.assertTrue(all(item["statement"] for item in table["measurementError"]))
                self.assertEqual("readingError" in table, "figure" in table["how"])
                for path in (*table["originals"], *table["usedBy"]):
                    self.assertTrue((ROOT / path).exists(), path)

    def test_every_digitised_case_is_part_of_the_set(self) -> None:
        """A new file of measured values beside a comparison belongs into the tables; a file that a script calculates from them does not."""
        originals = {path for table in TABLES.values() for path in table["originals"]}
        stored = {path.relative_to(ROOT).as_posix() for folder in ("validation", "research") for path in ROOT.glob(f"{folder}/*/data/*.json")
                  if not str(json.loads(path.read_text("utf-8")).get("about", "")).startswith("Written by scripts/")}
        self.assertLessEqual(stored, originals)


class Units(unittest.TestCase):
    def test_conversions_by_hand(self) -> None:
        """First rows of the reports in their own units, converted here in another way."""
        first = next(row for row in rows("jpl-nozzle-tests") if row["test"] == "319")
        self.assertAlmostEqual(number(first["stagnation_pressure_pa"]) / 101325.0, 35.9 / 14.695949, delta=1e-5)
        self.assertAlmostEqual(number(first["stagnation_temperature_k"]), (1508.0 - 491.67) / 1.8 + 273.15, delta=1e-3)
        self.assertAlmostEqual(number(first["mass_flow_kg_s"]), 1.212 / 2.2046226, delta=1e-6)
        plug = next(row for row in rows("jpl-nozzle-heat-transfer") if (row["test"], row["plug"]) == ("319", "I24"))
        # One BTU/(s in^2) is 1.63535 MW/m^2.
        self.assertAlmostEqual(number(plug["heat_flux_w_m2"]), 0.0773 * 1.635346e6, delta=1.0)
        tube = rows("ethanol-burnout")[0]
        self.assertAlmostEqual(number(tube["bulk_temperature_k"]), (249.0 - 32.0) / 1.8 + 273.15, delta=1e-3)
        self.assertAlmostEqual(number(tube["velocity_times_subcooling_m_k_s"]), 825.0 / 1.8 / 3.2808399, delta=1e-3)
        engine = rows("nasa-dump-cooled-engine")[0]
        self.assertAlmostEqual(number(engine["inlet_gauge_pressure_pa"]), 114.4 * 101325.0 / 14.695949, delta=1.0)

    def test_heat_flux_film_coefficient_and_temperatures_fit_together(self) -> None:
        """``q = h (T_aw - T_w)`` over all plugs of the nozzle: four columns with four conversions in one relation."""
        stagnation = {row["test"]: number(row["stagnation_temperature_k"]) for row in rows("jpl-nozzle-tests")}
        apart = {}
        for row in rows("jpl-nozzle-heat-transfer"):
            stream, wall, film, heat = (number(row[key]) for key in ("free_stream_temperature_k", "wall_temperature_k", "heat_transfer_coefficient_w_m2_k", "heat_flux_w_m2"))
            adiabatic = stream + 0.88 * (stagnation[row["test"]] - stream)
            if math.isfinite(stream + wall + film + heat):
                apart[row["test"], row["plug"]] = abs(film * (adiabatic - wall) / heat - 1.0)
        self.assertGreater(len(apart), 800)
        self.assertLess(statistics.median(apart.values()), 0.01)
        # The misprint is among the remarks of the table.
        self.assertEqual([key for key, value in apart.items() if value > 0.035], [("305", "I18")])

    def test_the_set_holds_no_calculated_state(self) -> None:
        """What the authors calculated is called so."""
        for table in TABLES.values():
            for field in table["schema"]["fields"]:
                if re.search(r"adiabatic_wall|chamber_temperature", field["name"]):
                    self.assertRegex(field["description"], r"calculated by the authors|computed by the authors")


if __name__ == "__main__":
    unittest.main()
