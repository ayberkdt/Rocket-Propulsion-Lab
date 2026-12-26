"""STEP files: a second reader for their text, bodies with a volume on paper, and what OpenCASCADE found in them.

:class:`Reader` knows only the format. It follows the numbers from the shell to the points and lets SciPy evaluate the splines.
"""

from __future__ import annotations

import contextlib
import itertools
import json
import math
import re
import unittest
from collections import Counter

import numpy as np
import pytest
from scipy.interpolate import BSpline
from scipy.spatial import cKDTree

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.geometry import (
    export_nozzle_step,
    generate_nozzle_contour,
    solid_of_revolution,
    step_export,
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


def outlines(reader: Reader, step: float | None = None) -> list[np.ndarray]:
    """Dense points ``(x, r)`` in millimetres along every wall, the inner one first: the edges on the side of positive y, joined at their vertices.

    Every edge gets 50001 points, or as many as it needs for this distance between two of them.
    """
    parts = {}
    for number in reader.of_kind("EDGE_CURVE"):
        first, last, curve = reader.links(number)
        a, b = reader.point(first), reader.point(last)
        if reader.records[curve][0] == "CIRCLE" or a[1] < 0.0:
            continue
        count = 50001 if step is None else 100 + int(np.linalg.norm(b - a) / step)
        if reader.records[curve][0] == "LINE":
            points = np.linspace(a, b, count)
        else:
            spline = reader.spline(curve)
            points = spline(np.linspace(spline.t[0], spline.t[-1], count))
        parts[first] = last, points[:, :2]
    found = []
    for vertex in set(parts) - {last for last, _ in parts.values()}:
        chain = []
        while vertex in parts:
            vertex, points = parts[vertex]
            chain.append(points)
        found.append(np.vstack(chain))
    return sorted(found, key=lambda item: item[0, 1])


def nozzle(**options):
    return generate_nozzle_contour(contour="conical", throat_area_m2=0.01, area_ratio=8.0, gamma=1.2, chamber_radius_ratio=2.0, **options)


class Topology(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.nozzle_contour#step_closed_shell", scope={"case": {"set": ["bodies and walls of nozzles"]}}, oracle={"kind": "hand_derivation", "revision": "every edge belongs to two faces"})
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
                np.testing.assert_allclose(way, (b - a) / np.linalg.norm(b - a), atol=1e-9)
        self.assertEqual(set(seen), {"B_SPLINE_CURVE_WITH_KNOTS", "CIRCLE", "LINE"})

    def test_vertices_lie_on_their_surfaces(self):
        """Planes, cylinders and cones from their own numbers: place, axis, radius and half angle."""
        seen = Counter()
        for name, make in check.CASES.items():
            reader = Reader(make().text)
            for face in reader.of_kind("ADVANCED_FACE"):
                *bounds, surface = reader.links(face)
                kind, rest = reader.records[surface]
                seen[kind] += 1
                if kind == "SURFACE_OF_REVOLUTION":
                    continue
                origin, axis = (reader.point(number) for number in reader.links(reader.links(surface)[0])[:2])
                self.assertAlmostEqual(np.linalg.norm(axis), 1.0, delta=1e-12)
                numbers = [float(item) for item in rest.split(",")[2:]]
                for _, first, _ in (item for bound in bounds for item in reader.loop(bound)):
                    along = (reader.point(first) - origin) @ axis
                    away = np.linalg.norm(reader.point(first) - origin - along * axis)
                    with self.subTest(name, kind=kind):
                        if kind == "PLANE":
                            self.assertAlmostEqual(along, 0.0, delta=1e-9)
                        else:
                            slope = math.tan(numbers[1]) if kind == "CONICAL_SURFACE" else 0.0
                            self.assertGreaterEqual(slope, 0.0)
                            self.assertAlmostEqual(away, numbers[0] + along * slope, delta=1e-9 * away)
        self.assertEqual(set(seen), {"PLANE", "CYLINDRICAL_SURFACE", "CONICAL_SURFACE", "SURFACE_OF_REVOLUTION"})

    def test_numbers(self):
        """Every number has a point, as the format asks, and none is a negative zero. Small and large ones keep all their digits."""
        text = solid_of_revolution([0.0, 1.0e-19, 1.0e13], [1.0e-8, 1.0e-8, 1.0e13]).text
        values = re.findall(r"(?<=[(,])[-+0-9.E]+(?=[,)])", "".join(line for line in text.splitlines() if "CARTESIAN_POINT" in line or "DIRECTION" in line))
        self.assertGreater(len(values), 20)
        for value in values:
            self.assertIn(".", value)
            self.assertNotRegex(value, r"^-0?\.0*$")
        self.assertIn("1.E-16", values)
        self.assertIn("1.E+16", values)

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
        (outline,) = outlines(reader)
        x, y = outline.T
        self.assertAlmostEqual(solid.volume_m3 / (1e-9 * math.pi * np.trapezoid(y * y, x)), 1.0, delta=1e-8)

    def test_a_finer_contour_lies_on_the_smooth_wall(self):
        """Points that the export has not seen: a contour with four times the stations stays within 2 micrometres of it. Straight lines between the
        stations are off by 0.04 mm."""
        coarse, fine = nozzle(station_count=101), nozzle(station_count=401)
        solid = export_nozzle_step(coarse)
        x, y = outlines(Reader(solid.text))[0].T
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
        # A cone between two cylinders, given by its ends alone: the wall turns down at one and back at the other.
        self.assertEqual(solid_of_revolution([0.0, 1.0, 1.5, 2.5], [1.0, 1.0, 0.5, 0.5]).corners_x_m, (1.0, 1.5))

    def test_a_cone_with_stations_on_it_stays_a_cone(self):
        """Far from the origin and with uneven stations. Both parts of a double cone are recognised as well."""
        x = [2.0, 2.1, 2.4, 2.7, 3.0]
        for r, cones in (([0.2 + 0.5 * (value - 2.0) for value in x], 1), ([0.2 + 0.5 * max(value - 2.4, 0.4 - (value - 2.0)) for value in x], 2)):
            solid = solid_of_revolution(x, r)
            reader = Reader(solid.text)
            self.assertEqual((len(reader.of_kind("CONICAL_SURFACE")), len(reader.of_kind("B_SPLINE_CURVE_WITH_KNOTS"))), (cones, 0))
            paper = sum(math.pi / 3.0 * (d - c) * (a * a + a * b + b * b) for (c, a), (d, b) in itertools.pairwise(zip(x, r, strict=True)))
            self.assertAlmostEqual(solid.volume_m3 / paper, 1.0, delta=1e-12)
            self.assertAlmostEqual(solid.largest_bulge_m, 0.0, delta=1e-15)

    def test_largest_bulge_of_an_arc(self):
        """Stations every hundredth of a radian on a circle: the arc leaves its chords by ``R (1 - cos 0.005)``. Around it the wall has the larger radius."""
        turns = np.linspace(-0.5, 0.5, 101)
        x, r = (2.0 + np.sin(turns)).tolist(), (0.2 + np.cos(turns)).tolist()
        for thickness, radius in ((None, 1.0), (0.3, 1.3)):
            solid = solid_of_revolution(x, r, wall_thickness_m=thickness)
            self.assertAlmostEqual(solid.largest_bulge_m / (radius * (1.0 - math.cos(0.005))), 1.0, delta=1e-4)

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

    def test_a_wall_is_everywhere_as_thick_as_asked(self):
        """From every point of the outside the nearest point of the inside is one thickness away, at the edge of the throat too. Only where the outside
        goes on to a flat face is the end of the contour nearest."""
        for contour, thickness in itertools.product(("conical", "preliminary"), (1.0, 3.0, 10.0)):
            with self.subTest(contour, thickness=thickness):
                body = generate_nozzle_contour(contour=contour, throat_area_m2=0.01, area_ratio=8.0, gamma=1.2, chamber_radius_ratio=2.0, station_count=101)
                inside, outside = outlines(Reader(export_nozzle_step(body, wall_thickness_m=1e-3 * thickness).text))
                away, nearest = cKDTree(inside).query(outside[::10])
                between = (nearest > 0) & (nearest < len(inside) - 1)
                self.assertGreater(np.mean(between), 0.9)
                np.testing.assert_allclose(away[between], thickness, rtol=5e-4)

    def test_the_parallel_curve(self):
        """A wall that grows along an arc: its outside from the inside and the direction of the inside by differences, the derivatives by differences, the
        straight lines beyond both ends, and the way back from the place to the parameter."""
        turns = np.linspace(-0.4, 0.7, 12)
        (piece,) = step_export._pieces((2.0 + np.sin(turns)).tolist(), (0.2 + np.cos(turns)).tolist(), [])
        length, small = piece.knots[-1], 1e-5
        curve = step_export._Parallel(piece, piece.knots, [0.1 + 0.2 * t for t in piece.knots])

        def inside(t: float) -> np.ndarray:
            span = min(max(int(np.searchsorted(piece.knots, t, side="right")) - 1, 0), len(piece.x) - 1)
            return np.array(piece.at(span, t - piece.knots[span])[:2])

        for t in np.linspace(0.01, 0.99, 40) * length:
            along = (inside(t + small) - inside(t - small)) / np.linalg.norm(inside(t + small) - inside(t - small))
            np.testing.assert_allclose(curve.at(t)[:2], inside(t) + (0.1 + 0.2 * t) * np.array([-along[1], along[0]]), atol=1e-9)
        for t in np.linspace(-0.41, 1.41, 50) * length:
            x, _, *rates = curve.at(t)
            np.testing.assert_allclose((np.array(curve.at(t + small)[:2]) - curve.at(t - small)[:2]) / (2.0 * small), rates, atol=1e-7)
            self.assertAlmostEqual(curve.reach(x), t, delta=1e-12)

    def test_a_wall_around_an_arc(self):
        """Its outside is an arc around the same centre. Where the arc runs past a flat face it is cut there; where it ends before the face its tangent goes on."""
        turns = np.linspace(-0.5, 0.5, 101)
        x, centre = 2.0 + np.sin(turns), 1.5
        for side in (1.0, -1.0):
            solid = solid_of_revolution(x.tolist(), (centre + side * np.cos(turns)).tolist(), wall_thickness_m=0.3)
            outside = 1e-3 * outlines(Reader(solid.text))[1]
            np.testing.assert_allclose(outside[[0, -1], 0], x[[0, -1]], atol=1e-15)
            around = np.abs(outside[:, 0] - 2.0) < 0.7 * math.sin(0.5) if side < 0.0 else np.full(len(outside), True)
            np.testing.assert_allclose(np.hypot(outside[around, 0] - 2.0, outside[around, 1] - centre), 1.0 + side * 0.3, atol=1e-5)
        np.testing.assert_allclose(outside[[0, -1], 1], centre - math.cos(0.5) + 0.3 / math.cos(0.5), atol=2e-5)
        for thickness in (0.99, 1.01):  # the radius of the arc is 1
            folds = pytest.raises(DomainError, match="fold") if thickness > 1.0 else contextlib.nullcontext()
            with folds:
                solid_of_revolution(x.tolist(), (centre - np.cos(turns)).tolist(), wall_thickness_m=thickness)

    def test_walls_of_cones_on_paper(self):
        """Two cones that meet in an edge; one cone with a wall that grows along it; a wall thicker than the cone is long, whose stations all move past a
        face."""
        def cone(length, a, b):
            return math.pi / 3.0 * length * (a * a + a * b + b * b)

        up = 0.02 * math.sqrt(1.25)  # 0.02 at right angles to a wall that rises by a half
        double = 2.0 * (cone(0.4, 0.4 + up, 0.2 + up) - cone(0.4, 0.4, 0.2))
        # At 45 degrees 0.01 and 0.03 at right angles move the ends of the wall by these amounts; the line through them ends at the flat faces.
        near, far = 0.01 * math.sqrt(0.5), 0.03 * math.sqrt(0.5)
        rise = (1.0 + far - near) / (1.0 - far + near)
        growing = cone(1.0, 0.2 + near + rise * near, 1.2 + far + rise * far) - cone(1.0, 0.2, 1.2)
        thick = cone(0.01, 0.05 + 0.02 * math.sqrt(2.0), 0.06 + 0.02 * math.sqrt(2.0)) - cone(0.01, 0.05, 0.06)
        for x, r, thickness, volume in (([0.0, 0.4, 0.8], [0.4, 0.2, 0.4], 0.02, double), ([0.0, 1.0], [0.2, 1.2], [0.01, 0.03], growing),
                                        ([0.0, 0.005, 0.01], [0.05, 0.055, 0.06], 0.02, thick), ([0.0, 0.01], [0.06, 0.05], 0.02, thick)):
            self.assertAlmostEqual(solid_of_revolution(x, r, wall_thickness_m=thickness).volume_m3 / volume, 1.0, delta=1e-12)

    def test_a_flange(self):
        """A tube whose wall grows from 0.1 to 0.2 between two stations: the outside follows ``3 s^2 - 2 s^3`` between them and is a cylinder on both sides."""
        solid = solid_of_revolution([0.0, 0.2, 0.4, 0.5, 0.7, 1.0], [0.3] * 6, wall_thickness_m=[0.1, 0.1, 0.1, 0.2, 0.2, 0.2])
        x, y = 1e-3 * outlines(Reader(solid.text))[1].T
        share = np.clip((x - 0.4) / 0.1, 0.0, 1.0)
        np.testing.assert_allclose(y, 0.4 + 0.1 * share**2 * (3.0 - 2.0 * share), atol=3e-4)
        volume = math.pi * (0.4 * 0.16 + 0.1 * (0.16 + 0.04 + 0.01 * 13.0 / 35.0) + 0.5 * 0.25 - 0.09)
        self.assertAlmostEqual(solid.volume_m3 / volume, 1.0, delta=1e-4)


class Kernel(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.nozzle_contour#step_solid", scope={"case": {"set": ["ten bodies, stored"]}}, kind="independent_numerical_test",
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


    def test_random_walls(self):
        """The bodies whose reading is stored, made again. The library refuses the same ones, and the kernel found a valid solid in all others."""
        stored = json.loads(check.OUTPUT.read_text("utf-8"))["random_walls"]
        found = Counter(body.code if isinstance(body, DomainError) else "one valid solid" for body in check.random_walls(stored["count"], stored["seed"]))
        self.assertEqual(dict(found), stored["ends"])
        self.assertEqual(set(found), {"one valid solid", "wall_folds", "wall_not_smooth"})
        self.assertGreater(found["one valid solid"], 0.85 * stored["count"])
        self.assertLess(stored["volume_difference"]["largest"], 1e-4)

    def test_thin_walls_between_coarse_stations(self):
        """From the text of the file: a wall of one thickness is nowhere thinner by more than a thousandth. Where the thickness changes along the wall the
        shortest way through it is inclined and shorter than the way at right angles to the inside, but the outside never comes near the inside."""
        for body, thickness in check.random_walls_asked(150, 7):
            if isinstance(body, DomainError):
                continue
            least = 1e3 * min(thickness)
            inside, outside = outlines(Reader(body.text), step=0.02 * least)
            nearest, _ = cKDTree(inside).query(outside[::5])
            self.assertGreater(nearest.min(), least * (0.999 if max(thickness) == min(thickness) else 0.2))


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

    def test_walls_that_cannot_be_smooth(self):
        """Through a narrow place between five stations the spline dips below the axis; a wall that grows from station to station by more than their distance
        leans back; and no number holds the volume of a body of 1e160 metres."""
        x = [0.0, 0.1, 0.2, 0.3, 0.4]
        for size, r, thickness, code, field in ((1.0, [0.5, 0.05, 0.02, 0.05, 0.5], None, "wall_not_smooth", "radius_m"),
                                                (1.0, [0.5] * 5, [0.01, 0.02, 0.5, 2.0, 2.01], "wall_not_smooth", "wall_thickness_m"),
                                                (1e160, [0.5] * 5, None, "numeric_range", "x_m"), (1e-160, [0.5] * 5, None, "numeric_range", "x_m")):
            with self.assertRaises(DomainError) as refused:
                solid_of_revolution([size * value for value in x], [size * value for value in r], wall_thickness_m=thickness)
            self.assertEqual((refused.exception.code, refused.exception.field), (code, field))

    def test_the_name_and_the_contour(self):
        with self.assertRaises(InputError):
            export_nozzle_step([1.0, 2.0])  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
