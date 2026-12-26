"""STEP files: a second reader for their text, bodies with a volume on paper, and what OpenCASCADE found in them.

:class:`Reader` knows only the format. It follows the numbers from the shell to the points and lets SciPy evaluate the splines.
"""

from __future__ import annotations

import json
import math
import re
import unittest
from collections import Counter

import numpy as np
import pytest
from scipy.interpolate import BSpline

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.geometry import (
    export_nozzle_step,
    generate_nozzle_contour,
    solid_of_revolution,
)
from verification.step_export import check


class Reader:
    """Records of a STEP file by their number."""

    def __init__(self, text: str) -> None:
        self.records: dict[int, tuple[str, str]] = {}
        for number, kind, rest in re.findall(r"^#(\d+)=([A-Z0-9_]*)\((.*)\);$", text, re.MULTILINE):
            self.records[int(number)] = (kind, rest)

    def of_kind(self, kind: str) -> list[int]:
        return [number for number, (name, _) in self.records.items() if name == kind]

    def links(self, number: int) -> list[int]:
        return [int(item) for item in re.findall(r"#(\d+)", self.records[number][1])]

    def point(self, number: int) -> np.ndarray:
        kind, rest = self.records[number]
        if kind == "VERTEX_POINT":
            return self.point(self.links(number)[0])
        return np.array([float(item) for item in re.search(r"\(([^()]*)\)$", rest).group(1).split(",")])

    def spline(self, number: int) -> BSpline:
        _, rest = self.records[number]
        points = np.array([self.point(item) for item in self.links(number)])
        groups = re.findall(r"\(([-0-9.,E+]+)\)", rest)
        counts, knots = ([float(item) for item in group.split(",")] for group in groups)
        return BSpline(np.repeat(knots, np.array(counts, dtype=int)), points, 3)

    def loop(self, bound: int) -> list[tuple[int, int, int]]:
        """Edge with its first and last vertex in the direction of the loop."""
        found = []
        for oriented in self.links(self.links(bound)[0]):
            edge = self.links(oriented)[0]
            first, last, _ = self.links(edge)
            found.append((edge, first, last) if self.records[oriented][1].endswith(".T.") else (edge, last, first))
        return found


def profile(reader: Reader) -> np.ndarray:
    """Dense points ``(x, r)`` of the wall, from the edges along it on the side of positive y."""
    parts = []
    for number in reader.of_kind("EDGE_CURVE"):
        first, last, curve = reader.links(number)
        a, b = reader.point(first), reader.point(last)
        if reader.records[curve][0] == "CIRCLE" or a[1] < 0.0:
            continue
        if reader.records[curve][0] == "LINE":
            parts.append(np.linspace(a, b, 50001)[:, :2])
        else:
            spline = reader.spline(curve)
            parts.append(spline(np.linspace(spline.t[0], spline.t[-1], 50001))[:, :2])
    return np.vstack(sorted(parts, key=lambda item: item[0, 0]))


def nozzle(**options):
    return generate_nozzle_contour(contour="conical", throat_area_m2=0.01, area_ratio=8.0, gamma=1.2, chamber_radius_ratio=2.0, **options)


class Topology(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.nozzle_contour#step_solid", oracle={"kind": "hand_derivation", "revision": "every edge belongs to two faces"})
    def test_every_file_is_one_closed_shell(self):
        """Loops close, every edge belongs to two faces in opposite directions, and Euler's formula holds."""
        for name, make in check.CASES.items():
            with self.subTest(name):
                solid = make()
                reader = Reader(solid.text)
                faces = reader.of_kind("ADVANCED_FACE")
                self.assertEqual(len(faces), solid.faces)
                self.assertEqual(sorted(reader.links(reader.of_kind("CLOSED_SHELL")[0])), faces)
                used, rings = Counter(), 0
                for face in faces:
                    for bound in reader.links(face)[:-1]:
                        loop = reader.loop(bound)
                        rings += 1
                        for (_, _, last), (_, first, _) in zip(loop, loop[1:] + loop[:1], strict=True):
                            self.assertEqual(last, first)
                        used.update((edge, first) for edge, first, _ in loop)
                self.assertEqual(set(used.values()), {1})
                edges, vertices = reader.of_kind("EDGE_CURVE"), reader.of_kind("VERTEX_POINT")
                self.assertEqual(len(used), 2 * len(edges))
                holes = rings - len(faces)
                genus = 1 if "wall" in name else 0
                self.assertEqual(len(vertices) - len(edges) + len(faces) - holes, 2 - 2 * genus)

    def test_curves_end_at_their_vertices(self):
        reader = Reader(check.CASES["wall of the chamber, thicker at the throat"]().text)
        seen = Counter()
        for edge in reader.of_kind("EDGE_CURVE"):
            first, last, curve = reader.links(edge)
            kind = reader.records[curve][0]
            seen[kind] += 1
            a, b = reader.point(first), reader.point(last)
            if kind == "B_SPLINE_CURVE_WITH_KNOTS":
                spline = reader.spline(curve)
                np.testing.assert_allclose(spline(spline.t[0]), a, atol=1e-9)
                np.testing.assert_allclose(spline(spline.t[-1]), b, atol=1e-9)
            elif kind == "CIRCLE":
                radius = float(reader.records[curve][1].rsplit(",", 1)[1])
                centre = reader.point(reader.links(reader.links(curve)[0])[0])
                self.assertAlmostEqual(np.linalg.norm(a - centre), radius, delta=1e-9)
                self.assertAlmostEqual(np.linalg.norm(b - centre), radius, delta=1e-9)
            else:
                start, vector = reader.links(curve)
                way = reader.point(reader.links(vector)[0])
                np.testing.assert_allclose(reader.point(start), a, atol=1e-9)
                np.testing.assert_allclose(np.cross(b - a, way), 0.0, atol=1e-9 * np.linalg.norm(b - a))
        self.assertEqual(set(seen), {"B_SPLINE_CURVE_WITH_KNOTS", "CIRCLE", "LINE"})

    def test_units_and_schema(self):
        text = check.CASES["cylinder"]().text
        self.assertTrue(text.startswith("ISO-10303-21;\nHEADER;"))
        self.assertTrue(text.endswith("END-ISO-10303-21;\n"))
        self.assertIn("SI_UNIT(.MILLI.,.METRE.)", text)
        self.assertIn("AUTOMOTIVE_DESIGN", text)
        self.assertTrue(text.isascii())


class Shape(unittest.TestCase):
    def test_volumes_on_paper(self):
        pi = math.pi
        for (x, r, thickness), volume in (
                (([0.0, 2.0], [0.3, 0.3], None), 0.18 * pi), (([0.0, 1.0], [0.5, 0.2], None), pi * (0.25 + 0.1 + 0.04) / 3.0),
                (([0.0, 2.0], [0.3, 0.3], 0.1), 2.0 * pi * (0.16 - 0.09)),
                (([0.0, 0.5, 1.0], [0.3, 0.3, 0.5], None), pi * (0.045 + 0.5 * (0.09 + 0.15 + 0.25) / 3.0))):
            solid = solid_of_revolution(x, r, wall_thickness_m=thickness)
            self.assertAlmostEqual(solid.volume_m3 / volume, 1.0, delta=1e-13)

    def test_a_sphere_from_its_stations(self):
        """Zone of a sphere: the spline through 81 points encloses the volume within 1e-6, and halving their distance cuts the error eightfold or more."""
        radius, end = 1.0, 0.8
        exact = 2.0 * math.pi * (radius**2 * end - end**3 / 3.0)
        errors = []
        for count in (41, 81):
            x = np.linspace(-end, end, count)
            errors.append(abs(solid_of_revolution(x.tolist(), np.sqrt(radius**2 - x**2).tolist()).volume_m3 / exact - 1.0))
        self.assertLess(errors[1], 1e-6)
        self.assertGreater(errors[0] / errors[1], 8.0)

    def test_the_spline_goes_through_every_station(self):
        """The knots of the spline are the stations. The volume between the points on paper and a sum over a fine profile agree."""
        contour = nozzle(station_count=101)
        solid = export_nozzle_step(contour)
        reader = Reader(solid.text)
        spline = next(reader.spline(number) for number in reader.of_kind("B_SPLINE_CURVE_WITH_KNOTS"))
        knots = spline.t[3:-3]
        stations = contour.stations[:len(knots)]
        points = spline(knots)
        np.testing.assert_allclose(points[:, 0], [1e3 * item.x_m for item in stations], atol=1e-9)
        np.testing.assert_allclose(np.abs(points[:, 1]), [1e3 * item.radius_m for item in stations], atol=1e-9)
        self.assertEqual(solid.corners_x_m, (contour.stations[len(knots) - 1].x_m,))  # the cone begins with a corner at the throat
        x, y = profile(reader).T
        self.assertAlmostEqual(solid.volume_m3 / (1e-9 * math.pi * np.trapezoid(y * y, x)), 1.0, delta=1e-8)

    def test_a_finer_contour_lies_on_the_smooth_wall(self):
        """Points that the export has not seen: a contour with four times the stations stays within 2 micrometres of it. Straight lines between the
        stations are off by 0.04 mm."""
        coarse, fine = nozzle(station_count=101), nozzle(station_count=401)
        solid = export_nozzle_step(coarse)
        x, y = profile(Reader(solid.text)).T
        wanted = [1e3 * item.radius_m for item in fine.stations]
        gap = np.abs(np.interp([1e3 * item.x_m for item in fine.stations], x, y) - wanted)
        self.assertLess(gap.max(), 0.002)
        straight = np.interp([item.x_m for item in fine.stations], [item.x_m for item in coarse.stations], [1e3 * item.radius_m for item in coarse.stations])
        self.assertGreater(np.abs(straight - wanted).max(), 0.03)
        self.assertAlmostEqual(1e3 * solid.largest_bulge_m, np.abs(straight - wanted).max(), delta=0.01)

    def test_corners(self):
        solid = check.CASES["chamber with corners"]()
        self.assertEqual([round(x, 3) for x in solid.corners_x_m], [-0.12, 0.0])
        self.assertEqual(solid_of_revolution([0.0, 0.5, 1.0], [0.3, 0.3, 0.31], corner_angle_deg=3.0).corners_x_m, ())
        self.assertEqual(solid_of_revolution([0.0, 0.5, 1.0], [0.3, 0.3, 0.31], corner_angle_deg=1.0).corners_x_m, (0.5,))

    def test_a_corner_turns_twice_as_much_as_its_neighbours(self):
        """Four straight steps whose direction turns by 0.1, more and 0.1 rad: 1.98 times as much is a bend of the wall, 2.02 times is a corner."""
        for share, expected in ((1.98, 0), (2.02, 1)):
            ways = np.cumsum([0.0, 0.1, 0.1 * share, 0.1])
            x, r = (np.concatenate([[start], start + np.cumsum(part)]) for start, part in ((0.0, np.cos(ways)), (1.0, np.sin(ways))))
            self.assertEqual(len(solid_of_revolution(x.tolist(), r.tolist(), corner_angle_deg=0.5).corners_x_m), expected, share)

    def test_the_size_of_a_body_does_not_matter(self):
        """A bend of a ten-thousandth of the length stays a bend in a body of a millimetre and in one of a kilometre."""
        for size in (1.0e-3, 1.0, 1.0e3):
            solid = solid_of_revolution([0.0, 0.5 * size, size], [0.3 * size, 0.3001 * size, 0.3 * size])
            self.assertAlmostEqual(solid.volume_m3 / solid_of_revolution([0.0, 0.5, 1.0], [0.3, 0.3001, 0.3]).volume_m3 / size**3, 1.0, delta=1e-9)
            self.assertTrue(Reader(solid.text).of_kind("B_SPLINE_CURVE_WITH_KNOTS"), size)

    def test_a_wall_has_its_thickness_at_right_angles(self):
        """On a cone of 45 degrees the radius grows by the root of two times the thickness."""
        reader = Reader(solid_of_revolution([0.0, 1.0], [0.2, 1.2], wall_thickness_m=0.01).text)
        radii = sorted({round(float(reader.records[number][1].rsplit(",", 1)[1]), 6) for number in reader.of_kind("CIRCLE")})
        self.assertAlmostEqual(radii[1] - radii[0], 10.0 * math.sqrt(2.0), delta=1e-6)


class Kernel(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.nozzle_contour#step_solid", kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "OpenCASCADE, stored in verification/step_export"})
    def test_opencascade_found_the_same_bodies(self):
        """Stored by ``verification/step_export/check.py``."""
        stored = json.loads(check.OUTPUT.read_text("utf-8"))["cases"]
        self.assertEqual([item["name"] for item in stored], list(check.CASES))
        for item in stored:
            with self.subTest(item["name"]):
                solid, kernel = check.CASES[item["name"]](), item["kernel"]
                self.assertTrue(kernel["valid"])
                self.assertEqual((kernel["solids"], kernel["faces"]), (1, solid.faces))
                self.assertAlmostEqual(solid.volume_m3 / kernel["volume_m3"], 1.0, delta=1e-6)
                self.assertLess(max(abs(value) for value in kernel["centre_m"][1:]), 1e-12)  # on the x axis


class Refusals(unittest.TestCase):
    def test_inputs(self):
        for wrong in (lambda: solid_of_revolution([0.0], [1.0]), lambda: solid_of_revolution([0.0, 0.0], [1.0, 1.0]),
                      lambda: solid_of_revolution([0.0, 1.0], [1.0, 0.0]), lambda: solid_of_revolution([0.0, 1.0], [1.0, 1.0], wall_thickness_m=0.0),
                      lambda: solid_of_revolution([0.0, 1.0], [1.0, 1.0], wall_thickness_m=[0.1]),
                      lambda: solid_of_revolution([0.0, 1.0], [1.0, 1.0], corner_angle_deg=0.0)):
            with self.assertRaises(DomainError):
                wrong()
        with self.assertRaises(InputError):
            solid_of_revolution([0.0, 1.0], [1.0, 1.0], name="a'b")
        with self.assertRaises(InputError):
            export_nozzle_step([1.0, 2.0])  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
