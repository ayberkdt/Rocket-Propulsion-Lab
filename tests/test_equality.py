"""Classes of equality, and that no float is added with the builtin ``sum``."""

from __future__ import annotations

import ast
import math
import unittest
from collections import Counter
from pathlib import Path

from rocket_propulsion.core.equality import ROUNDING_LIMIT, differences, same
from rocket_propulsion.core.errors import InputError
from rocket_propulsion.core.numerics import complex_sum, differ_by_rounding_only

LIBRARY = Path(__file__).resolve().parents[1] / "src" / "rocket_propulsion"

#: Builtin sums over integers, truth values or fractions that do not show it in their text. The certificates add
#: balls, which enclose the rounding of their own sum.
EXACT_SUMS = {
    "acoustics/certify.py": 13, "acoustics/certify_index.py": 4,
    "acoustics/contour_roots.py": 2, "api/transient_routes.py": 1, "core/linear_bounds.py": 4, "core/numerics.py": 1,
    "geometry/contour_flow.py": 1, "geometry/hall_throat.py": 4, "geometry/moc_field.py": 2,
    "heat_transfer/layer_cooling.py": 1, "studies/optimisation.py": 1,
    "examples/kit_water/pressure_sensor.py": 3, "examples/kit_water/replay.py": 3,
    "examples/kit_water/transient.py": 2, "propulsion/burns/uncertainty.py": 4,
    "thermochemistry/kinetics.py": 1, "thermochemistry/kinetics_mechanisms.py": 1, "thermochemistry/nasa_polynomials.py": 1,
    "thermochemistry/starting_mixtures.py": 4, "thermochemistry/mixture_numerics.py": 1, "thermodynamics/ideal_gas.py": 1,
    "thermodynamics/water_equilibrium.py": 1,
}


class EqualityClasses(unittest.TestCase):
    def test_bitwise(self) -> None:
        self.assertTrue(same({"a": [1.5, "x", None, True]}, {"a": [1.5, "x", None, True]}, "bitwise"))
        self.assertTrue(same(math.nan, math.nan, "bitwise"))
        for one, two in ((0.0, -0.0), (1, 1.0), (0.1 + 0.2, 0.3), (1.0, math.nan)):
            with self.subTest(one=one, two=two):
                self.assertFalse(same(one, two, "bitwise"))

    def test_rounding(self) -> None:
        self.assertTrue(same(0.1 + 0.2, 0.3, "rounding"))
        self.assertTrue(same(1, 1.0, "rounding"))
        self.assertTrue(same(1.0, 1.0 + 0.9 * ROUNDING_LIMIT, "rounding"))
        self.assertFalse(same(1.0, 1.0 + 1.1 * ROUNDING_LIMIT, "rounding"))
        self.assertFalse(same(1.0, math.inf, "rounding"))
        self.assertTrue(same(math.inf, math.inf, "rounding"))

    def test_solver_tolerance_and_physical_fraction(self) -> None:
        self.assertTrue(same(1.0, 1.0 + 9e-6, "tolerance", tolerance=1e-6))
        self.assertFalse(same(1.0, 1.0 + 11e-6, "tolerance", tolerance=1e-6))
        self.assertTrue(same(1.0, 1.009, "physical", tolerance=0.01))
        self.assertFalse(same(1.0, 1.011, "physical", tolerance=0.01))

    def test_a_floor_keeps_residuals_out(self) -> None:
        self.assertFalse(same(1e-17, 3e-17, "rounding"))
        self.assertTrue(same(1e-17, 3e-17, "rounding", floor=1.0))

    def test_a_place_in_a_table_is_judged_by_its_column(self) -> None:
        first = {"sweep": [{"lift": 0.0, "drag": 1e-9}, {"lift": -50.0, "drag": 2e-9}], "lift": 0.0}
        second = {"sweep": [{"lift": 1.4e-17, "drag": 1e-9}, {"lift": -50.0, "drag": 2e-9}], "lift": 1.4e-17}
        self.assertEqual([item.path for item in differences(first, second, "rounding")], ["/lift", "/sweep/0/lift"])
        self.assertEqual([item.path for item in differences(first, second, "rounding", columns=True)], ["/lift"])
        other = {"sweep": [{"lift": 0.0, "drag": 1e-9}, {"lift": -50.0, "drag": 2.1e-9}], "lift": 0.0}
        (found,) = differences(first, other, "rounding", columns=True)
        self.assertEqual(found.path, "/sweep/1/drag")
        self.assertAlmostEqual(found.relative, 0.1 / 2.1)
        self.assertTrue(same([1.0, math.inf, None, 1e-14], [1.0, math.inf, None, 0.0], "rounding", columns=True))

    def test_every_difference_is_named(self) -> None:
        first = {"a": {"b": [1.0, 2.0]}, "only": 1, "text": "x", "flag": True}
        second = {"a": {"b": [1.0, 2.5]}, "text": "y", "flag": 1}
        found = {item.path: item for item in differences(first, second, "rounding")}
        self.assertEqual(set(found), {"/a/b/1", "/only", "/text", "/flag"})
        self.assertAlmostEqual(found["/a/b/1"].relative, 0.2)
        self.assertEqual(found["/only"].second, "absent")
        self.assertEqual(differences([1.0], [1.0, 2.0], "rounding")[0].second, "2 items")

    def test_bad_arguments(self) -> None:
        for fields in ({"kind": "nearly"}, {"kind": "tolerance"}, {"kind": "physical", "tolerance": -1.0},
                       {"kind": "rounding", "floor": -1.0}):
            with self.subTest(fields=fields), self.assertRaises(InputError):
                same(1.0, 1.0, **fields)


class OneNumberUpToRounding(unittest.TestCase):
    def test_it_is_a_matter_of_the_magnitude(self) -> None:
        for values, expected in (([5.0] * 3, True), ([0.0, 0.0], True), ([1e6, 1e6 + 1e-7, 1e6 - 1e-7], True), ([1e6, 1e6 + 1e-5], False),
                                 ([-1e-20, 1e-20], False), ([-3.0, -3.0 - 1e-13], True), ([0.0, 1e-300], False)):
            with self.subTest(values=values):
                self.assertEqual(differ_by_rounding_only(values), expected)


class Sums(unittest.TestCase):
    def test_no_float_is_added_with_the_builtin(self) -> None:
        """Python 3.12 changed ``sum`` for floats and 3.14 for complex numbers; ``math.fsum`` is the same everywhere."""
        found: Counter[str] = Counter()
        for path in sorted(LIBRARY.rglob("*.py")):
            source = path.read_text("utf-8")
            for node in ast.walk(ast.parse(source)):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "sum":
                    text = ast.get_source_segment(source, node) or ""
                    if not any(mark in text for mark in ("Fraction(", "_fraction(", "Decimal(", "F(")):
                        found[path.relative_to(LIBRARY).as_posix()] += 1
        self.assertEqual(dict(found), EXACT_SUMS, "use math.fsum or complex_sum, or record an exact sum here")

    def test_complex_sum(self) -> None:
        self.assertEqual(complex_sum([1e16 + 1j, 1.0 - 1j, -1e16 + 1e-20j]), 1.0 + 1e-20j)
        self.assertEqual(complex_sum([]), 0j)
        self.assertTrue(math.isnan(complex_sum([complex(math.inf, 0.0), complex(-math.inf, 0.0)]).real))


if __name__ == "__main__":
    unittest.main()
