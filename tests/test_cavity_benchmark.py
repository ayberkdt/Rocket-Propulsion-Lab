"""Published centerlines, discrete identities, and isolated CAD/API contracts."""

import importlib.util
import json
import re
import unittest
from base64 import b64decode
from io import BytesIO
from itertools import pairwise, permutations, product
from math import atan2, degrees
from struct import unpack
from unittest.mock import patch
from xml.etree import ElementTree
from zlib import decompress

from rocket_propulsion.api.routes import calculation_metadata, dispatch_calculation
from rocket_propulsion.core.errors import ConvergenceError, FeatureUnavailableError, InputError
from rocket_propulsion.flow_benchmarks.cavity_exchange import (
    CavityOutline,
    cavity_dxf,
    cavity_step,
    cavity_vti,
    read_cavity_dxf,
)
from rocket_propulsion.flow_benchmarks.cavity_step_import import read_cavity_step

ROUTE = "/api/v1/verification/cavity"
HAS_NUMPY = importlib.util.find_spec("numpy") is not None
HAS_SCIPY = importlib.util.find_spec("scipy") is not None
HAS_OCP = importlib.util.find_spec("OCP") is not None
ROTATED_SQUARE_MM = [(1250, -750), (1350, -675), (1275, -575), (1175, -650)]
ROTATED_SQUARE_SEGMENTS_MM = list(
    zip(ROTATED_SQUARE_MM, ROTATED_SQUARE_MM[1:] + ROTATED_SQUARE_MM[:1])
)


def _square_drawing(vertices, units=4):
    header = f"0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n{units}\n0\nENDSEC\n"
    entity = "0\nSECTION\n2\nENTITIES\n0\nLWPOLYLINE\n90\n4\n70\n1\n"
    return (
        header
        + entity
        + "".join(f"10\n{x}\n20\n{y}\n" for x, y in vertices)
        + "0\nENDSEC\n0\nEOF\n"
    )


def _line_drawing(segments, units=4):
    header = f"0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n{units}\n0\nENDSEC\n"
    lines = "".join(
        f"0\nLINE\n100\nAcDbLine\n10\n{x0}\n20\n{y0}\n30\n0\n11\n{x1}\n21\n{y1}\n31\n0\n"
        for (x0, y0), (x1, y1) in segments
    )
    return header + "0\nSECTION\n2\nENTITIES\n" + lines + "0\nENDSEC\n0\nEOF\n"


def _legacy_square_drawing(vertices, units=None):
    version = "AC1009" if units is None else "AC1015"
    unit_field = "" if units is None else f"9\n$INSUNITS\n70\n{units}\n"
    return (
        f"0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\n{version}\n{unit_field}0\nENDSEC\n"
        "0\nSECTION\n2\nENTITIES\n0\nPOLYLINE\n66\n1\n70\n1\n10\n0\n20\n0\n30\n0\n"
        + "".join(f"0\nVERTEX\n10\n{x}\n20\n{y}\n30\n0\n70\n0\n" for x, y in vertices)
        + "0\nSEQEND\n0\nENDSEC\n0\nEOF\n"
    )


def _occt_boundary(vertices, *, z=0):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon
    from OCP.gp import gp_Pnt

    polygon = BRepBuilderAPI_MakePolygon()
    for x, y in vertices:
        polygon.Add(gp_Pnt(x, y, z))
    polygon.Close()
    return polygon.Wire()


def _occt_step_surface(shape):
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_ShellBasedSurfaceModel, STEPControl_Writer

    writer = STEPControl_Writer()
    stream = BytesIO()
    if (
        writer.Transfer(shape, STEPControl_ShellBasedSurfaceModel) != IFSelect_RetDone
        or writer.WriteStream(stream) != IFSelect_RetDone
    ):
        raise RuntimeError("Open CASCADE could not generate the STEP test surface.")
    return stream.getvalue().decode("ascii")


class CavityCadTests(unittest.TestCase):
    def test_step_import_requires_one_source_and_optional_reader(self):
        source = cavity_step(CavityOutline())
        for fields, expected in (
            ({"side_m": 1}, "step"),
            ({"dxf": "drawing"}, "step"),
            ({"dxf_units": "mm"}, "dxf_units"),
            ({"dxf_layer": "outline"}, "dxf_layer"),
        ):
            with self.subTest(fields=fields):
                with self.assertRaises(InputError) as raised:
                    dispatch_calculation(ROUTE, {"step": source, **fields})
                self.assertEqual(raised.exception.field, expected)

        original_import = __import__

        def import_without_ocp(name, *args, **kwargs):
            if name == "OCP.BRepAdaptor":
                raise ModuleNotFoundError(name)
            return original_import(name, *args, **kwargs)

        with (
            patch("builtins.__import__", side_effect=import_without_ocp),
            self.assertRaises(FeatureUnavailableError) as raised,
        ):
            read_cavity_step(source)
        self.assertEqual(raised.exception.field, "step")

    @unittest.skipUnless(HAS_OCP, "optional cavity-cad extra is not installed")
    def test_step_round_trip_preserves_origin_rotation_and_declared_scale(self):
        expected = read_cavity_dxf(_square_drawing(ROTATED_SQUARE_MM))
        source = cavity_step(expected)
        for scale, unit in ((1, ".MILLI."), (10, ".CENTI."), (100, ".DECI.")):
            with self.subTest(unit=unit):
                outline = read_cavity_step(source.replace(".MILLI.,.METRE.", f"{unit},.METRE."))
                self.assertAlmostEqual(outline.side_m, expected.side_m * scale)
                self.assertAlmostEqual(outline.rotation_deg, expected.rotation_deg)
                for corner, target in zip(outline.corners_m, expected.corners_m, strict=True):
                    for value, original in zip(corner, target, strict=True):
                        self.assertAlmostEqual(value, original * scale)

    @unittest.skipUnless(HAS_OCP, "optional cavity-cad extra is not installed")
    def test_step_surface_round_trip_is_one_valid_face_with_the_correct_area(self):
        from OCP.BRepCheck import BRepCheck_Analyzer
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        from OCP.IFSelect import IFSelect_RetDone
        from OCP.STEPControl import STEPControl_Reader
        from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
        from OCP.TopExp import TopExp_Explorer

        for expected in (
            CavityOutline(side_m=0.001),
            read_cavity_dxf(_square_drawing(ROTATED_SQUARE_MM)),
            CavityOutline(-55, 420, 100, -45),
        ):
            with self.subTest(outline=expected):
                source = cavity_step(expected, surface=True)
                reader = STEPControl_Reader()
                status = reader.ReadStream("surface.step", BytesIO(source.encode("ascii")))
                self.assertEqual(status, IFSelect_RetDone)
                self.assertEqual(reader.TransferRoots(), 1)
                shape = reader.OneShape()
                self.assertTrue(BRepCheck_Analyzer(shape).IsValid())
                for kind, total in ((TopAbs_FACE, 1), (TopAbs_EDGE, 4)):
                    explorer = TopExp_Explorer(shape, kind)
                    for _ in range(total):
                        self.assertTrue(explorer.More())
                        explorer.Next()
                    self.assertFalse(explorer.More())

                properties = GProp_GProps()
                BRepGProp.SurfaceProperties_s(shape, properties)
                area_mm2 = (expected.side_m * 1000) ** 2
                self.assertAlmostEqual(properties.Mass() / area_mm2, 1.0, delta=1e-12)
                recovered = read_cavity_step(source)
                for corner, target in zip(recovered.corners_m, expected.corners_m, strict=True):
                    for actual, original in zip(corner, target, strict=True):
                        self.assertAlmostEqual(actual, original, delta=1e-12)

    @unittest.skipUnless(HAS_OCP, "optional cavity-cad extra is not installed")
    def test_step_rejects_invalid_or_non_square_geometry(self):
        source = cavity_step(CavityOutline(side_m=0.125))
        rectangle = re.sub(
            r"(CARTESIAN_POINT\('',\()([^,]+)",
            lambda match: f"{match[1]}{float(match[2]) * 2:.16E}",
            source,
        )
        missing_edge = re.sub(r"(CONNECTED_EDGE_SET\('',\([^)]*),#\d+", r"\1", source)
        variants = {
            "rectangle": rectangle,
            "open perimeter": missing_edge,
            "missing length unit": re.sub(
                r"GLOBAL_UNIT_ASSIGNED_CONTEXT\(\([^)]*\)\) ", "", source
            ),
            "unknown entity": source.replace("\nDATA;\n", "\nDATA;\n#100=UNSUPPORTED_ENTITY();\n"),
            "unresolved reference": re.sub(
                r"(SHAPE_DEFINITION_REPRESENTATION\(#\d+,)#\d+", r"\g<1>#100", source
            ),
            "oversized": source + " " * 65_536,
        }
        for name, text in variants.items():
            with self.subTest(name=name):
                with self.assertRaises(InputError) as raised:
                    read_cavity_step(text)
                self.assertEqual(raised.exception.field, "step")

    @unittest.skipUnless(HAS_OCP, "optional cavity-cad extra is not installed")
    def test_step_rejects_extra_boundaries_and_faces_and_elevated_geometry(self):
        from OCP.BRep import BRep_Builder
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
        from OCP.TopoDS import TopoDS_Shell

        square = [(0, 0), (125, 0), (125, 125), (0, 125)]
        outer = _occt_boundary(square)
        holed = BRepBuilderAPI_MakeFace(outer, True)
        holed.Add(_occt_boundary([(25, 25), (25, 75), (75, 75), (75, 25)]))
        elevated = BRepBuilderAPI_MakeFace(_occt_boundary(square, z=10), True).Face()
        shell = TopoDS_Shell()
        builder = BRep_Builder()
        builder.MakeShell(shell)
        builder.Add(shell, BRepBuilderAPI_MakeFace(outer, True).Face())
        builder.Add(shell, elevated)
        for name, shape in (
            ("hole", holed.Face()),
            ("elevated face", elevated),
            ("two faces", shell),
        ):
            with self.subTest(geometry=name):
                source = _occt_step_surface(shape)
                with self.assertRaises(InputError) as raised:
                    read_cavity_step(source)
                self.assertEqual(raised.exception.field, "step")

    def test_explicit_layer_selects_one_model_space_outline(self):
        expected = read_cavity_dxf(_square_drawing(ROTATED_SQUARE_MM))
        extra_entities = (
            "0\nLINE\n8\nConstruction\n10\n0\n20\n0\n11\n1\n21\n0\n"
            "0\nLINE\n8\nCavity\n67\n1\n10\n0\n20\n0\n11\n1\n21\n0\n"
            "0\nINSERT\n8\nAnnotations\n66\n1\n"
            "0\nATTRIB\n8\nCavity\n0\nSEQEND\n8\nCavity\n"
        )
        for entity, source in (
            ("LWPOLYLINE", _square_drawing(ROTATED_SQUARE_MM)),
            ("POLYLINE", _legacy_square_drawing(ROTATED_SQUARE_MM, units=4)),
            ("LINE", _line_drawing(ROTATED_SQUARE_SEGMENTS_MM)),
        ):
            with self.subTest(entity=entity):
                drawing = source.replace(f"0\n{entity}\n", f"0\n{entity}\n8\nCavity\n")
                drawing = drawing.replace(
                    "0\nENDSEC\n0\nEOF\n", extra_entities + "0\nENDSEC\n0\nEOF\n"
                )
                self.assertEqual(read_cavity_dxf(drawing, layer=" cavity "), expected)
                with self.assertRaises(InputError):
                    read_cavity_dxf(drawing)
                with self.assertRaises(InputError) as missing:
                    read_cavity_dxf(drawing, layer="Missing")
                self.assertEqual(missing.exception.field, "dxf_layer")

    def test_layer_does_not_skip_extra_geometry_on_the_selected_layer(self):
        source = _square_drawing(ROTATED_SQUARE_MM)
        drawing = source.replace("0\nENDSEC\n0\nEOF\n", "0\nCIRCLE\n8\n0\n0\nENDSEC\n0\nEOF\n")
        with self.assertRaises(InputError):
            read_cavity_dxf(drawing, layer="0")
        for payload in ({"dxf_layer": "Cavity"}, {"dxf": source, "dxf_layer": 0}):
            with self.assertRaises(InputError) as error:
                dispatch_calculation(ROUTE, payload)
            self.assertEqual(error.exception.field, "dxf_layer")

    def test_dxf_round_trip_preserves_meters_and_translation(self):
        outline = CavityOutline(1.25, -0.75, 0.125)
        self.assertEqual(read_cavity_dxf(cavity_dxf(outline)), outline)
        meters = cavity_dxf(CavityOutline(1250.0, -750.0, 100.0))
        millimeters = meters.replace("$INSUNITS\n70\n6\n", "$INSUNITS\n70\n4\n")
        metric = read_cavity_dxf(millimeters)
        self.assertEqual(metric.x_min_m, 1.25)
        self.assertEqual(metric.y_min_m, -0.75)
        self.assertAlmostEqual(metric.side_m, 0.1)

    def test_rotated_square_preserves_frame_independently_of_vertex_order(self):
        for direction in (ROTATED_SQUARE_MM, ROTATED_SQUARE_MM[::-1]):
            for shift in range(4):
                vertices = direction[shift:] + direction[:shift]
                outline = read_cavity_dxf(_square_drawing(vertices))
                self.assertAlmostEqual(outline.rotation_deg, degrees(atan2(3, 4)), places=10)
                self.assertAlmostEqual(outline.side_m, 0.125)
                for actual, expected in zip(outline.corners_m, ROTATED_SQUARE_MM):
                    for component, coordinate_mm in zip(actual, expected):
                        self.assertAlmostEqual(component, coordinate_mm / 1000, places=12)
                exported = read_cavity_dxf(cavity_dxf(outline))
                self.assertAlmostEqual(exported.rotation_deg, outline.rotation_deg, places=10)
                self.assertAlmostEqual(exported.grid_origin_m[0], 1.25)
                self.assertAlmostEqual(exported.grid_origin_m[1], -0.75)

    def test_diagonal_tie_and_export_at_the_size_limits(self):
        diagonal = [(0, 0), (1, 1), (0, 2), (-1, 1)]
        for vertices in (diagonal, diagonal[::-1]):
            self.assertEqual(read_cavity_dxf(_square_drawing(vertices, units=6)).rotation_deg, -45)
        for side in (0.001, 100.0):
            outline = CavityOutline(1.25, -0.75, side, 20)
            restored = read_cavity_dxf(cavity_dxf(outline))
            self.assertAlmostEqual(restored.side_m, side, places=10)
            self.assertAlmostEqual(restored.rotation_deg, outline.rotation_deg, places=9)

    def test_four_line_import_preserves_frame_for_shuffled_and_reversed_segments(self):
        expected = read_cavity_dxf(_square_drawing(ROTATED_SQUARE_MM))
        for order in permutations(ROTATED_SQUARE_SEGMENTS_MM):
            for reverse_edges in product((False, True), repeat=4):
                segments = [
                    (end, start) if reverse else (start, end)
                    for (start, end), reverse in zip(order, reverse_edges)
                ]
                with self.subTest(segments=segments):
                    actual = read_cavity_dxf(_line_drawing(segments))
                    self.assertAlmostEqual(actual.side_m, expected.side_m, places=12)
                    self.assertAlmostEqual(actual.rotation_deg, expected.rotation_deg, places=10)
                    for corner, reference in zip(actual.corners_m, expected.corners_m):
                        self.assertAlmostEqual(corner[0], reference[0], places=12)
                        self.assertAlmostEqual(corner[1], reference[1], places=12)

    def test_four_line_import_checks_connections_and_model_plane(self):
        segments = ROTATED_SQUARE_SEGMENTS_MM
        (x, y), tail = segments[-1]
        baseline = _line_drawing(segments)
        shifted = _line_drawing([*segments[:-1], ((x + 1e-8, y), tail)])
        self.assertAlmostEqual(read_cavity_dxf(shifted).side_m, 0.125, places=10)
        broken = _line_drawing([*segments[:-1], ((x + 0.001, y), tail)])
        variants = (
            broken,
            _line_drawing(segments[:3]),
            _line_drawing([*segments, segments[0]]),
            _line_drawing([*segments[:3], segments[0]]),
            _line_drawing([((0, 0), (1, 0))] * 4),
            baseline.replace("31\n0\n", "31\n1\n", 1),
            baseline.replace("31\n0\n", "31\n0\n67\n1\n", 1),
            baseline.replace("31\n0\n", "31\n0\n410\nLayout1\n", 1),
            baseline.replace("31\n0\n", "31\n0\n39\n1\n", 1),
            baseline.replace("31\n0\n", "31\n0\n230\n-1\n", 1),
            baseline.replace("21\n-675\n", "21\nNaN\n", 1),
            baseline.replace("21\n-675\n", "", 1),
            baseline.replace("21\n-675\n", "21\n-675\n21\n-675\n", 1),
        )
        for variant in variants:
            with self.subTest(variant=variant[:240]):
                with self.assertRaises(InputError) as captured:
                    read_cavity_dxf(variant)
                self.assertEqual(captured.exception.field, "dxf")

    def test_legacy_square_keeps_rotation_and_uses_explicit_units(self):
        drawing = _legacy_square_drawing(ROTATED_SQUARE_MM)
        with self.assertRaises(InputError) as error:
            read_cavity_dxf(drawing)
        self.assertEqual(error.exception.field, "dxf_units")

        outline = read_cavity_dxf(drawing, units="mm")
        self.assertEqual(outline, read_cavity_dxf(_square_drawing(ROTATED_SQUARE_MM)))
        self.assertEqual(
            outline, read_cavity_dxf(_legacy_square_drawing(ROTATED_SQUARE_MM, units=4))
        )
        square = [(0, 0), (1, 0), (1, 1), (0, 1)]
        for unit, size in (("in", 0.0254), ("ft", 0.3048), ("mm", 0.001), ("cm", 0.01), ("m", 1.0)):
            with self.subTest(unit=unit):
                self.assertAlmostEqual(
                    read_cavity_dxf(_legacy_square_drawing(square, units=0), units=unit).side_m,
                    size,
                    delta=1e-15 * size,
                )
        self.assertEqual(
            read_cavity_dxf(_line_drawing(ROTATED_SQUARE_SEGMENTS_MM, units=0), units="mm"),
            outline,
        )

    def test_legacy_polyline_rejects_open_curved_or_nonplanar_geometry(self):
        drawing = _legacy_square_drawing(ROTATED_SQUARE_MM)
        malformed = (
            drawing.replace("66\n1\n70\n1", "66\n1\n70\n0"),
            drawing.replace("66\n1\n70\n1", "66\n1\n70\n9"),
            drawing.replace("66\n1\n70\n1", "66\n1\n70\n3"),
            drawing.replace("30\n0\n70\n0", "30\n8\n70\n0", 1),
            drawing.replace("30\n0\n70\n0", "30\n0\n42\n0.5\n70\n0", 1),
            drawing.replace("30\n0\n70\n0", "30\n0\n67\n1\n70\n0", 1),
            drawing.replace("0\nSEQEND\n", ""),
            _legacy_square_drawing([*ROTATED_SQUARE_MM, ROTATED_SQUARE_MM[0]]),
        )
        for variant in malformed:
            with self.subTest(variant=variant[:200]), self.assertRaises(InputError):
                read_cavity_dxf(variant, units="mm")

    def test_explicit_dxf_units_cannot_replace_a_conflicting_declaration(self):
        drawing = cavity_dxf(CavityOutline(side_m=0.125))
        self.assertEqual(read_cavity_dxf(drawing, units="m").side_m, 0.125)
        with self.assertRaises(InputError) as error:
            read_cavity_dxf(drawing, units="mm")
        self.assertEqual(error.exception.field, "dxf_units")
        for declaration in ("70\nabc", "70\n7", "70\n6\n9\n$INSUNITS\n70\n0", "40\n6"):
            malformed = drawing.replace("$INSUNITS\n70\n6", f"$INSUNITS\n{declaration}")
            with self.subTest(declaration=declaration), self.assertRaises(InputError):
                read_cavity_dxf(malformed, units="m")

    def test_cad_refuses_ambiguous_or_incompatible_geometry(self):
        drawing = cavity_dxf(CavityOutline())
        variants = (
            drawing.replace("$INSUNITS\n70\n6\n", "$INSUNITS\n70\n0\n"),
            drawing.replace("90\n4\n70\n1\n", "90\n4\n70\n0\n"),
            drawing.replace("10\n1\n20\n0", "10\n2\n20\n0"),
            drawing.replace("10\n1\n20\n1", "10\n1\n20\n1\n42\n0.25"),
            drawing.replace("10\n1\n20\n0\n10\n1\n20\n1", "10\n1\n20\n1\n10\n1\n20\n0"),
            drawing.replace("0\nENDSEC\n0\nEOF", "0\nLINE\n0\nENDSEC\n0\nEOF"),
            drawing.replace("10\n1\n20\n1", "10\nNaN\n20\n1"),
            drawing.removesuffix("0\nEOF\n"),
            drawing + ("x" * 65_536),
            _square_drawing([(0, 0), (100, 0), (160, 80), (60, 80)]),  # Rhombus
            _square_drawing([ROTATED_SQUARE_MM[i] for i in (0, 2, 1, 3)]),  # Bow tie
            _square_drawing([(0, 0), (100, 75), (85, 95), (-15, 20)]),  # Tilted rectangle
        )
        for variant in variants:
            with self.subTest(variant=variant[:240]), self.assertRaises(InputError):
                read_cavity_dxf(variant)

    def test_api_rejects_ambiguous_geometry_and_nonnumeric_controls(self):
        with self.assertRaises(InputError):
            dispatch_calculation(ROUTE, {"dxf": cavity_dxf(CavityOutline()), "side_m": 1})
        with self.assertRaises(InputError):
            dispatch_calculation(ROUTE, {"nodes": 33.5})
        with self.assertRaises(InputError):
            dispatch_calculation(ROUTE, {"reynolds": True})
        with self.assertRaises(InputError):
            dispatch_calculation(ROUTE, {"inlet": 1})
        with self.assertRaises(InputError) as raised:
            dispatch_calculation(ROUTE, {"method": "automatic"})
        self.assertEqual(raised.exception.field, "method")
        with self.assertRaises(InputError) as raised:
            dispatch_calculation(ROUTE, {"wall_closure": "automatic"})
        self.assertEqual(raised.exception.field, "wall_closure")
        with self.assertRaises(InputError) as raised:
            dispatch_calculation(ROUTE, {"dxf_units": "mm"})
        self.assertEqual(raised.exception.field, "dxf_units")

    @unittest.skipUnless(HAS_NUMPY, "optional NumPy is not installed")
    def test_257_nodes_requires_steady_newton(self):
        with self.assertRaisesRegex(InputError, "requires Steady Newton") as raised:
            dispatch_calculation(ROUTE, {"nodes": 257, "method": "pseudo-time"})
        self.assertEqual(raised.exception.field, "nodes")


@unittest.skipUnless(HAS_NUMPY, "optional cavity-cfd extra is not installed")
class CavityVerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from rocket_propulsion.flow_benchmarks.cavity import CavityCase, solve_cavity

        cls.coarse = solve_cavity(CavityCase(nodes=33))
        cls.fine = solve_cavity(CavityCase(nodes=65))

    @unittest.skipUnless(HAS_OCP, "optional cavity-cad extra is not installed")
    def test_step_face_route_exports_matching_cad_geometry_and_field_grid(self):
        import numpy as np
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace

        expected = read_cavity_dxf(_square_drawing(ROTATED_SQUARE_MM))
        face = BRepBuilderAPI_MakeFace(_occt_boundary(ROTATED_SQUARE_MM), True).Face()
        result = dispatch_calculation(
            ROUTE,
            {
                "nodes": 33,
                "step": _occt_step_surface(face),
                "include_step": True,
                "include_vts": True,
            },
        )
        self.assertEqual(result["case"]["nodes"], 33)
        self.assertLessEqual(
            result["diagnostics"]["vorticity_residual_inf"], result["case"]["tolerance"]
        )
        self.assertAlmostEqual(result["outline_m"]["side_m"], expected.side_m)
        self.assertAlmostEqual(result["outline_m"]["rotation_deg"], expected.rotation_deg)
        returned = read_cavity_step(result["step"])
        np.testing.assert_allclose(returned.corners_m, expected.corners_m, atol=1e-12, rtol=0)

        grid = ElementTree.fromstring(result["vts"]).find("./StructuredGrid/Piece")
        points = np.fromstring(grid.findtext("Points/DataArray"), sep=" ").reshape(33, 33, 3)
        corners = points[[0, 0, -1, -1], [0, -1, -1, 0]]
        np.testing.assert_allclose(corners[:, :2], expected.corners_m, atol=1e-12, rtol=0)
        np.testing.assert_array_equal(corners[:, 2], 0)
        data = grid.findtext("PointData/DataArray[@Name='velocity_over_lid_speed']")
        velocity = np.fromstring(data, sep=" ").reshape(33, 33, 3)
        np.testing.assert_allclose(
            velocity[-1, 16], (*expected.direction_xy, 0), atol=1e-12, rtol=0
        )

    def test_vortices_refine_a_quadratic_peak_and_keep_an_unresolved_fit_on_grid(self):
        from dataclasses import replace

        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_vortices import _locate_peak, cavity_vortices

        coordinates = np.linspace(0, 1, self.coarse.case.nodes)
        x, y = np.meshgrid(coordinates, coordinates)
        dx, dy = x - 0.528, y - 0.576
        field = -2.0 + 0.7 * dx**2 + 0.3 * dx * dy + 1.1 * dy**2
        centers = cavity_vortices(replace(self.coarse, streamfunction=field))
        primary = centers["primary"]
        self.assertEqual(primary.location_method, "quadratic")
        np.testing.assert_allclose(primary.position_over_side, (0.528, 0.576), atol=1e-14, rtol=0)
        self.assertAlmostEqual(primary.streamfunction_over_side_lid_speed, -2.0, places=14)
        self.assertIsNone(centers["lower_left"])
        self.assertIsNone(centers["lower_right"])
        self.assertIsNone(primary.comparison)

        # The strict discrete peak remains usable when its local quadratic is a saddle.
        patch = np.array([[0.9, 0.9, 0.0], [0.9, 1.0, 0.9], [0.0, 0.9, 0.9]])
        self.assertEqual(_locate_peak(patch, 1, 1), ((0.5, 0.5), 1.0, "grid-node"))

    def test_discrete_poisson_wall_and_divergence_constraints(self):
        import numpy as np

        result = self.fine
        self.assertLess(result.diagnostics.vorticity_residual_inf, result.case.tolerance)
        self.assertLess(result.diagnostics.poisson_residual_inf, 2e-11)
        self.assertLess(result.diagnostics.interior_divergence_inf, 2e-13)
        np.testing.assert_array_equal(result.u[-1, 1:-1], 1)
        np.testing.assert_array_equal(result.u[0, :], 0)
        np.testing.assert_array_equal(result.u[:, [0, -1]], 0)
        np.testing.assert_array_equal(result.v[[0, -1], :], 0)
        np.testing.assert_array_equal(result.v[:, [0, -1]], 0)
        self.assertFalse(result.u.flags.writeable)

    def test_numpy_poisson_fallback_without_scipy_converges(self):
        from rocket_propulsion.flow_benchmarks.cavity import CavityCase, solve_cavity

        case = CavityCase(nodes=33, tolerance=1e-3)
        with patch(
            "rocket_propulsion.flow_benchmarks.cavity.import_module",
            side_effect=ModuleNotFoundError(name="scipy"),
        ) as backend:
            result = solve_cavity(case)
        backend.assert_called_once_with("scipy.fft")
        self.assertLessEqual(result.diagnostics.vorticity_residual_inf, case.tolerance)
        self.assertLess(result.diagnostics.poisson_residual_inf, 2e-11)

    def test_pseudo_time_matches_the_three_stage_update_at_both_step_limits(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity import (
            CavityCase,
            _CavityOperator,
            _iterate,
            _numpy_poisson,
        )

        coordinates = np.linspace(0.0, 1.0, 33)[1:-1]
        initial = np.outer(np.sin(np.pi * coordinates), np.sin(2 * np.pi * coordinates))
        initial.setflags(write=False)
        for reynolds in (25, 1000):
            with self.subTest(reynolds=reynolds):
                case = CavityCase(reynolds=reynolds, nodes=33, max_steps=3, wall_closure="jensen")
                operator = _CavityOperator(case)
                expected = [initial]
                viscous_limit = 0.20 * reynolds * operator.h**2
                for _ in range(case.max_steps):
                    interior = expected[-1]
                    residual, u, v = operator.rhs(interior)
                    speed = max(1.0, float(np.max(np.abs(u) + np.abs(v))))
                    dt = min(viscous_limit, 0.55 * operator.h / speed)
                    first = interior + dt * residual
                    second = 0.75 * interior + 0.25 * (first + dt * operator.rhs(first)[0])
                    updated = (interior + 2.0 * (second + dt * operator.rhs(second)[0])) / 3.0
                    expected.extend((first, second, updated))

                actual = []

                def record_poisson(vorticity, multiplier, history=actual):
                    history.append(vorticity.copy())
                    return _numpy_poisson(vorticity, multiplier)

                with self.assertRaises(ConvergenceError):
                    _iterate(case, initial, poisson_solver=record_poisson)
                self.assertEqual(len(actual), len(expected))
                for stage, reference in zip(actual, expected, strict=True):
                    np.testing.assert_allclose(stage, reference, rtol=1e-13, atol=1e-13)

    @unittest.skipUnless(HAS_SCIPY, "optional SciPy is not installed")
    def test_poisson_backends_recover_a_discrete_sine_field(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity import (
            GRID_NODES,
            CavityCase,
            _CavityOperator,
            _numpy_poisson,
            _poisson_solver,
        )

        optimized = _poisson_solver()
        self.assertIsNot(optimized, _numpy_poisson)
        for nodes in GRID_NODES:
            with self.subTest(nodes=nodes):
                op = _CavityOperator(CavityCase(nodes=nodes))
                coordinate = np.linspace(0.0, 1.0, nodes)[1:-1]
                mode1 = np.sin(np.pi * coordinate)
                mode2 = np.sin(2 * np.pi * coordinate)
                mode3 = np.sin(3 * np.pi * coordinate)
                exact = np.zeros((nodes, nodes))
                exact[1:-1, 1:-1] = np.outer(mode1, mode2) + 0.2 * np.outer(mode3, mode1)
                interior = -op.laplacian(exact)
                interior.setflags(write=False)
                expected = exact[1:-1, 1:-1]
                for solve in (_numpy_poisson, optimized):
                    actual = solve(interior, op.poisson_multiplier)
                    np.testing.assert_allclose(actual, expected, rtol=0, atol=8e-13)

    def test_wall_vorticity_order_away_from_corners(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity import CavityCase, _CavityOperator

        # Along each inward normal use psi(s) = a*s + 0.75*s² + s³ + s⁴.
        # The moving lid has a = -1. The exact wall vorticity is -1.5.
        for nodes in (33, 65, 129):
            h = 1 / (nodes - 1)
            s = np.array([h, 2 * h])
            fixed = 0.75 * s**2 + s**3 + s**4
            mid = nodes // 2
            for closure in ("thom", "jensen"):
                with self.subTest(nodes=nodes, closure=closure):
                    operator = _CavityOperator(CavityCase(nodes=nodes, wall_closure=closure))
                    operator.psi[mid, 1:3] = fixed
                    operator.psi[mid, -2:-4:-1] = fixed
                    operator.psi[1:3, mid] = fixed
                    operator.psi[-2:-4:-1, mid] = fixed - s
                    operator.vorticity_residual(np.zeros((nodes - 2, nodes - 2)))
                    walls = (
                        operator.omega[mid, 0],
                        operator.omega[mid, -1],
                        operator.omega[0, mid],
                        operator.omega[-1, mid],
                    )
                    error = -2 * h - 2 * h**2 if closure == "thom" else 4 * h**2
                    np.testing.assert_allclose(walls, -1.5 + error, rtol=0, atol=1e-10)

    def test_two_resolution_results_agree_with_published_centerline_samples(self):
        from rocket_propulsion.flow_benchmarks.cavity_reference import ghia_re100_comparison

        coarse = ghia_re100_comparison(self.coarse)
        fine = ghia_re100_comparison(self.fine)
        for component in ("u_at_mid_x", "v_at_mid_y"):
            with self.subTest(component=component):
                self.assertLess(coarse[component]["maximum_absolute_error"], 0.03)
                self.assertLess(fine[component]["maximum_absolute_error"], 0.012)
                self.assertLess(fine[component]["rms_error"], 0.008)
                self.assertLess(fine[component]["rms_error"], coarse[component]["rms_error"])

    def test_under_budget_solve_refuses_to_return_an_unconverged_field(self):
        with self.assertRaises(ConvergenceError) as raised:
            dispatch_calculation(ROUTE, {"nodes": 33, "max_steps": 1, "include_vti": True})
        self.assertEqual(raised.exception.details["steps"], 1)
        self.assertGreater(
            raised.exception.details["residual"], raised.exception.details["tolerance"]
        )

    @unittest.skipUnless(HAS_SCIPY, "optional SciPy is not installed")
    def test_steady_and_pseudo_time_agree_on_the_discrete_field(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_steady import solve_cavity_steady

        steady = solve_cavity_steady(self.fine.case)
        self.assertEqual(steady.diagnostics.method, "steady-newton")
        self.assertIsNone(steady.diagnostics.pseudo_time)
        self.assertLessEqual(steady.diagnostics.vorticity_residual_inf, steady.case.tolerance)
        self.assertGreater(steady.diagnostics.initialization_steps, 0)
        np.testing.assert_allclose(steady.u, self.fine.u, rtol=0, atol=8e-6)
        np.testing.assert_allclose(steady.v, self.fine.v, rtol=0, atol=8e-6)

    def test_steady_requires_scipy_without_falling_back_to_pseudo_time(self):
        with (
            patch(
                "rocket_propulsion.flow_benchmarks.cavity_steady.import_module",
                side_effect=ModuleNotFoundError(name="scipy"),
            ),
            self.assertRaises(FeatureUnavailableError) as raised,
        ):
            dispatch_calculation(ROUTE, {"nodes": 33, "method": "steady-newton"})
        self.assertIn("SciPy", raised.exception.message)

    def test_vtk_grid_orientation_points_units_and_corner_mask(self):
        result = self.coarse
        n = result.case.nodes
        outline = CavityOutline(0.25, -0.5, 0.125)
        original = ElementTree.fromstring(cavity_vti(result, outline))
        self.assertEqual(original.attrib["type"], "ImageData")
        image = original.find("ImageData")
        self.assertEqual(image.attrib["Origin"], "0.25 -0.5 0")
        self.assertEqual(image.attrib["WholeExtent"], "0 32 0 32 0 0")
        self.assertEqual(float(image.attrib["Spacing"].split()[0]), outline.side_m / (n - 1))
        metadata = {item.attrib["Name"]: item for item in image.find("FieldData")}
        self.assertEqual(metadata["reynolds"].text, "100")
        self.assertEqual(metadata["nodes_per_side"].attrib["type"], "Int32")
        self.assertEqual(int(metadata["nodes_per_side"].text), n)
        self.assertEqual(float(metadata["side_m"].text), outline.side_m)
        self.assertEqual(
            float(metadata["vorticity_residual_inf"].text),
            result.diagnostics.vorticity_residual_inf,
        )
        self.assertEqual(float(metadata["pseudo_time"].text), result.diagnostics.pseudo_time)
        self.assertEqual(bytes(map(int, metadata["solver_method"].text.split())), b"pseudo-time\0")
        self.assertEqual(
            [float(value) for value in metadata["moving_lid_m"].text.split()],
            [0.25, -0.375, 0.0, 0.375, -0.375, 0.0],
        )
        self.assertNotIn("relative_pressure_reference", metadata)
        data = {item.attrib["Name"]: item for item in image.findall("Piece/PointData/DataArray")}
        vectors = [float(v) for v in data["velocity_over_lid_speed"].text.split()]
        self.assertEqual(len(vectors), n * n * 3)
        last_row_mid = 3 * ((n - 1) * n + n // 2)
        self.assertEqual(vectors[last_row_mid : last_row_mid + 3], [1, 0, 0])
        mask = data["vorticity_defined"].text.split()
        self.assertEqual(len(mask), n * n)
        self.assertEqual(
            [i for i, value in enumerate(mask) if value == "0"], [0, n - 1, n * (n - 1), n * n - 1]
        )

    def test_vtk_rotates_coordinates_and_velocity_into_drawing_axes(self):
        result = self.coarse
        outline = read_cavity_dxf(_square_drawing(ROTATED_SQUARE_MM))
        image = ElementTree.fromstring(cavity_vti(result, outline)).find("ImageData")
        origin = [float(value) for value in image.attrib["Origin"].split()]
        direction = [float(value) for value in image.attrib["Direction"].split()]
        for actual, expected in zip(origin, (1.25, -0.75, 0)):
            self.assertAlmostEqual(actual, expected)
        for actual, expected in zip(direction, (0.8, -0.6, 0, 0.6, 0.8, 0, 0, 0, 1)):
            self.assertAlmostEqual(actual, expected)
        table = image.find('.//DataArray[@Name="velocity_over_lid_speed"]')
        velocity = [float(value) for value in table.text.split()]
        n = result.case.nodes
        middle_of_lid = 3 * ((n - 1) * n + n // 2)
        for actual, expected in zip(velocity[middle_of_lid : middle_of_lid + 3], (0.8, 0.6, 0)):
            self.assertAlmostEqual(actual, expected)

    @unittest.skipUnless(HAS_SCIPY, "optional SciPy is not installed")
    def test_gmsh_export_matches_the_rotated_field_and_names_each_boundary(self):
        import numpy as np

        data = dispatch_calculation(
            ROUTE,
            {
                "nodes": 33,
                "dxf": _square_drawing(ROTATED_SQUARE_MM),
                "include_msh": True,
                "include_vts": True,
                "include_pressure": True,
            },
        )
        msh = data["msh"]
        self.assertTrue(msh.startswith("$MeshFormat\n4.1 0 8\n$EndMeshFormat\n"))

        def sections(name):
            return re.findall(
                rf"^\${name}\n(.*?)^\$End{name}\n", msh, flags=re.MULTILINE | re.DOTALL
            )

        self.assertEqual(sections("Comments"), ["coordinate_unit m\n"])
        self.assertEqual(
            sections("PhysicalNames")[0].splitlines(),
            ["5", '1 1 "bottom"', '1 2 "right"', '1 3 "moving_lid"', '1 4 "left"', '2 5 "cavity"'],
        )
        node_lines = iter(sections("Nodes")[0].splitlines())
        self.assertEqual(next(node_lines), "9 1089 1 1089")
        nodes = {}
        entities = []
        for _ in range(9):
            dimension, entity, parametric, count = map(int, next(node_lines).split())
            self.assertEqual(parametric, 0)
            entities.append((dimension, entity, count))
            tags = [int(next(node_lines)) for _ in range(count)]
            for tag in tags:
                nodes[tag] = tuple(map(float, next(node_lines).split()))
        self.assertEqual(
            entities,
            [(0, tag, 1) for tag in range(1, 5)]
            + [(1, tag, 31) for tag in range(1, 5)]
            + [(2, 1, 961)],
        )
        self.assertEqual(sorted(nodes), list(range(1, 1090)))
        vts = ElementTree.fromstring(data["vts"])
        expected_points = np.fromstring(vts.findtext(".//Points/DataArray"), sep=" ").reshape(-1, 3)
        np.testing.assert_array_equal([nodes[tag] for tag in sorted(nodes)], expected_points)

        element_lines = iter(sections("Elements")[0].splitlines())
        self.assertEqual(next(element_lines), "5 1152 1 1152")
        for tag, (start, end, stride) in enumerate(
            ((1, 33, 1), (33, 1089, 33), (1089, 1057, -1), (1057, 1, -33)), start=1
        ):
            self.assertEqual(next(element_lines), f"1 {tag} 1 32")
            segments = [tuple(map(int, next(element_lines).split()))[1:] for _ in range(32)]
            self.assertEqual(
                segments, [(first, first + stride) for first in range(start, end, stride)]
            )
        self.assertEqual(next(element_lines), "2 1 3 1024")
        quads = [tuple(map(int, line.split()))[1:] for line in element_lines]
        self.assertEqual(len(quads), 1024)
        self.assertEqual(quads[0], (1, 2, 35, 34))
        self.assertEqual(quads[-1], (1055, 1056, 1089, 1088))

        names = set()
        for section in sections("NodeData"):
            header, *samples = section.splitlines()
            self.assertEqual(header, "1")
            name = samples[0].strip('"')
            names.add(name)
            self.assertEqual(samples[1:5], ["1", "0", "3", "0"])
            components = int(samples[5])
            self.assertEqual(samples[6], "1089")
            rows = np.loadtxt(samples[7:])
            np.testing.assert_array_equal(np.sort(rows[:, 0]), np.arange(1, 1090))
            expected = np.fromstring(
                vts.findtext(f".//PointData/DataArray[@Name='{name}']"), sep=" "
            ).reshape(-1, components)
            np.testing.assert_array_equal(rows[np.argsort(rows[:, 0]), 1:], expected)
        self.assertEqual(
            names, {field.get("Name") for field in vts.findall(".//PointData/DataArray")}
        )

    def test_vortex_vtp_places_centers_on_the_rotated_vts_grid(self):
        import numpy as np

        data = dispatch_calculation(
            ROUTE,
            {
                "nodes": 33,
                "method": "steady-newton",
                "dxf": _square_drawing(ROTATED_SQUARE_MM),
                "include_vtp": True,
                "include_vts": True,
            },
        )
        piece = ElementTree.fromstring(data["vtp"]).find("PolyData/Piece")
        field_points = ElementTree.fromstring(data["vts"]).find(
            "StructuredGrid/Piece/Points/DataArray"
        )
        lattice = np.fromstring(field_points.text, sep=" ").reshape(33, 33, 3)
        coordinates = np.fromstring(piece.find("Points/DataArray").text, sep=" ").reshape(-1, 3)
        self.assertEqual(piece.attrib["NumberOfPoints"], piece.attrib["NumberOfVerts"])
        self.assertEqual(len(coordinates), int(piece.attrib["NumberOfPoints"]))
        self.assertEqual(
            len(coordinates), sum(vortex is not None for vortex in data["vortices"].values())
        )
        self.assertGreater(len(coordinates), 0)
        arrays = {array.attrib["Name"]: array for array in piece.find("PointData")}
        names = (
            bytes(map(int, arrays["vortex_name"].text.split())).decode().rstrip("\0").split("\0")
        )
        positions = np.fromstring(arrays["local_position_over_side"].text, sep=" ").reshape(-1, 2)
        for index, name in enumerate(names):
            x, y = data["vortices"][name]["position_over_side"]
            np.testing.assert_array_equal(positions[index], (x, y))
            expected = (
                lattice[0, 0]
                + x * (lattice[0, -1] - lattice[0, 0])
                + y * (lattice[-1, 0] - lattice[0, 0])
            )
            np.testing.assert_allclose(coordinates[index], expected, rtol=0, atol=2e-15)
        for name, expected in (
            ("connectivity", range(len(coordinates))),
            ("offsets", range(1, len(coordinates) + 1)),
        ):
            array = piece.find(f"Verts/DataArray[@Name='{name}']")
            self.assertEqual(list(map(int, array.text.split())), list(expected))
        self.assertNotIn("spectral_position_error_over_side", arrays)

    def test_wall_boundary_vtp_aligns_all_four_walls_with_the_rotated_field(self):
        import numpy as np

        request = {
            "nodes": 33,
            "dxf": _square_drawing(ROTATED_SQUARE_MM),
            "include_boundary_vtp": True,
            "include_vts": True,
        }
        with patch(
            "rocket_propulsion.flow_benchmarks.cavity.solve_cavity", return_value=self.coarse
        ):
            data = dispatch_calculation(ROUTE, request)
            compressed = dispatch_calculation(ROUTE, {**request, "compress_boundary_vtp": True})
        n = data["case"]["nodes"]
        count = 4 * (n - 1)
        boundary = ElementTree.fromstring(data["boundary_vtp"])
        grid = boundary.find("PolyData")
        piece = grid.find("Piece")
        self.assertEqual(piece.attrib["NumberOfPoints"], str(count))
        self.assertEqual(piece.attrib["NumberOfLines"], str(count))

        def array(path, dtype=float):
            return np.fromstring(piece.findtext(path), sep=" ", dtype=dtype)

        field_ids = array("PointData/DataArray[@Name='field_point_id']", np.int32)
        field = ElementTree.fromstring(data["vts"]).findtext(
            "StructuredGrid/Piece/Points/DataArray"
        )
        field_points = np.fromstring(field, sep=" ").reshape(-1, 3)
        np.testing.assert_array_equal(
            array("Points/DataArray").reshape(-1, 3), field_points[field_ids]
        )
        self.assertEqual(len(set(field_ids)), count)
        line_ids = array("Lines/DataArray[@Name='connectivity']", int).reshape(-1, 2)
        np.testing.assert_array_equal(line_ids[:, 0], line_ids[np.arange(count) - 1, 1])
        np.testing.assert_array_equal(
            array("Lines/DataArray[@Name='offsets']", int), 2 * np.arange(1, count + 1)
        )
        rows, columns = np.divmod(field_ids[line_ids], n)
        np.testing.assert_array_equal(np.abs(np.diff(rows)) + np.abs(np.diff(columns)), 1)

        ids = array("CellData/DataArray[@Name='boundary_id']", int)
        for wall_id, index, edge_value in (
            (1, rows, 0),
            (2, columns, n - 1),
            (3, rows, n - 1),
            (4, columns, 0),
        ):
            self.assertEqual(np.count_nonzero(ids == wall_id), n - 1)
            np.testing.assert_array_equal(index[ids == wall_id], edge_value)
        velocity = array("CellData/DataArray[@Name='wall_velocity_over_lid_speed']").reshape(-1, 3)
        np.testing.assert_array_equal(velocity[ids != 3], 0.0)
        np.testing.assert_allclose(
            velocity[ids == 3], np.tile((0.8, 0.6, 0), (n - 1, 1)), atol=1e-15
        )
        names = grid.findtext("FieldData/Array[@Name='boundary_name_by_id']")
        self.assertEqual(bytes(map(int, names.split())), b"bottom\0right\0moving_lid\0left\0")

        binary = ElementTree.fromstring(compressed["boundary_vtp"])
        self.assertEqual(binary.attrib["compressor"], "vtkZLibDataCompressor")
        payload = binary.find(".//PointData/DataArray[@Name='field_point_id']")
        self.assertEqual(payload.attrib["type"], "Int32")
        (blocks, _, raw_size, compressed_size) = unpack("<4I", b64decode(payload.text[:24]))
        raw = b64decode(payload.text[24:])
        self.assertEqual((blocks, raw_size, compressed_size), (1, field_ids.nbytes, len(raw)))
        self.assertEqual(decompress(raw), field_ids.astype("<i4").tobytes())

    def test_compressed_vti_preserves_all_field_values_and_coordinates(self):
        import numpy as np

        outline = read_cavity_dxf(_square_drawing(ROTATED_SQUARE_MM))
        ascii_vti = cavity_vti(self.fine, outline)
        binary_vti = cavity_vti(self.fine, outline, compressed=True)
        ascii_root = ElementTree.fromstring(ascii_vti)
        binary_root = ElementTree.fromstring(binary_vti)
        self.assertEqual(binary_root.attrib["compressor"], "vtkZLibDataCompressor")
        self.assertEqual(binary_root.attrib["header_type"], "UInt32")
        self.assertEqual(ascii_root.find("ImageData").attrib, binary_root.find("ImageData").attrib)
        self.assertEqual(
            ElementTree.tostring(ascii_root.find("ImageData/FieldData")),
            ElementTree.tostring(binary_root.find("ImageData/FieldData")),
        )
        self.assertLess(len(binary_vti), len(ascii_vti))

        arrays = zip(
            ascii_root.findall("ImageData/Piece/PointData/DataArray"),
            binary_root.findall("ImageData/Piece/PointData/DataArray"),
            strict=True,
        )
        for plain, packed in arrays:
            with self.subTest(name=plain.attrib["Name"]):
                self.assertEqual(packed.attrib["format"], "binary")
                self.assertEqual(packed.attrib["Name"], plain.attrib["Name"])
                self.assertEqual(packed.attrib["type"], plain.attrib["type"])
                self.assertEqual(packed.get("NumberOfComponents"), plain.get("NumberOfComponents"))
                encoded = packed.text
                count, block_size, last_size = unpack("<3I", b64decode(encoded[:16]))
                header_end = ((4 * (3 + count) + 2) // 3) * 4
                lengths = unpack(f"<{3 + count}I", b64decode(encoded[:header_end]))[3:]
                payload = b64decode(encoded[header_end:])
                blocks = []
                offset = 0
                for size in lengths:
                    blocks.append(decompress(payload[offset : offset + size]))
                    offset += size
                self.assertEqual(offset, len(payload))
                self.assertEqual([len(block) for block in blocks[:-1]], [block_size] * (count - 1))
                self.assertEqual(len(blocks[-1]), last_size or block_size)
                dtype = "u1" if plain.attrib["type"] == "UInt8" else "<f8"
                expected = np.asarray(plain.text.split(), dtype=dtype)
                self.assertEqual(b"".join(blocks), expected.tobytes())

    def test_real_api_includes_only_requested_fields_and_matches_imported_outline(self):
        outline = CavityOutline(1.25, -0.5, 0.125)
        corners = [(1250, -500), (1375, -500), (1375, -375), (1250, -375)]
        result = dispatch_calculation(
            ROUTE,
            {
                "nodes": 33,
                "dxf": _legacy_square_drawing(corners),
                "dxf_units": "mm",
                "include_step": True,
                "include_step_face": True,
                "include_field": True,
                "include_vti": True,
                "compress_vti": True,
            },
        )
        self.assertEqual(len(result["velocity_over_lid_speed"]["u"]), 33)
        self.assertEqual(read_cavity_dxf(result["dxf"]), outline)
        step = result["step"]
        self.assertTrue(step.isascii())
        self.assertIn("SI_UNIT(.MILLI.,.METRE.)", step)
        self.assertEqual(step.count("=EDGE_CURVE("), 4)
        self.assertIn("EDGE_BASED_WIREFRAME_SHAPE_REPRESENTATION", step)
        step_points = re.findall(r"CARTESIAN_POINT\('',\(([^,]+),([^,]+),0\.\)\)", step)
        self.assertEqual({(float(x), float(y)) for x, y in step_points}, {*corners, (0, 0)})
        surface = result["step_face"]
        self.assertIn("MANIFOLD_SURFACE_SHAPE_REPRESENTATION", surface)
        self.assertEqual(surface.count("=ADVANCED_FACE("), 1)
        self.assertEqual(
            re.findall(r"CARTESIAN_POINT\('',\(([^,]+),([^,]+),0\.\)\)", surface), step_points
        )
        self.assertIn("ImageData", result["vti"])
        self.assertIn('compressor="vtkZLibDataCompressor"', result["vti"])
        self.assertNotIn("vts", result)
        self.assertNotIn("extrapolated_vts", result)
        self.assertNotIn("boundary_vtp", result)
        self.assertEqual(result["outline_m"]["grid_origin_m"], (1.25, -0.5))
        self.assertEqual(result["outline_m"]["moving_lid_m"], ((1.25, -0.375), (1.375, -0.375)))
        json.dumps(result, allow_nan=False)
        self.assertIn("GHIA-GHIA-SHIN-1982", calculation_metadata(ROUTE)["references"])
        detailed = result["ghia_centerline_comparison"]
        for component, errors in result["ghia_re100_comparison"].items():
            self.assertEqual(set(errors), {"rms_error", "maximum_absolute_error"})
            self.assertEqual(errors, {key: detailed[component][key] for key in errors})
        with patch(
            "rocket_propulsion.flow_benchmarks.cavity.solve_cavity", return_value=self.coarse
        ):
            compact = dispatch_calculation(ROUTE, {"nodes": 33})
        self.assertNotIn("velocity_over_lid_speed", compact)
        self.assertNotIn("step", compact)
        self.assertNotIn("step_face", compact)
        self.assertNotIn("vti", compact)
        self.assertNotIn("vts", compact)
        self.assertNotIn("msh", compact)
        self.assertNotIn("grid_study", compact)
        self.assertNotIn("pressure", compact)
        self.assertEqual(compact["diagnostics"]["method"], "pseudo-time")


@unittest.skipUnless(HAS_NUMPY and HAS_SCIPY, "optional steady solver is not installed")
class SteadyCavityTests(unittest.TestCase):
    def test_fine_grid_transfer_reproduces_a_cubic_streamfunction(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_steady import _interpolate_streamfunction

        def streamfunction(x, y):
            return x * (1 - x) * y * (1 - y) * (x + 2 * y)

        for coarse, fine in ((33, 129), (65, 257)):
            with self.subTest(nodes=fine):
                source = np.linspace(0, 1, coarse)
                target = np.linspace(0, 1, fine)[1:-1]
                field = streamfunction(source[None, :], source[:, None])
                expected = streamfunction(target[None, :], target[:, None])
                np.testing.assert_allclose(
                    _interpolate_streamfunction(field, fine), expected, rtol=0, atol=5e-16
                )

    def test_re400_api_reports_published_samples_and_grid_agreement(self):
        from math import sqrt

        def calculate(nodes, reynolds=400, include_grid_study=False):
            return dispatch_calculation(
                ROUTE,
                {
                    "nodes": nodes,
                    "reynolds": reynolds,
                    "method": "steady-newton",
                    "tolerance": 1e-8,
                    "include_grid_study": include_grid_study,
                },
            )

        coarse, fine = calculate(65), calculate(129, include_grid_study=True)
        self.assertIsNone(fine["ghia_re100_comparison"])
        self.assertIsNone(calculate(33, 250)["ghia_centerline_comparison"])
        study = fine["grid_study"]
        self.assertEqual([level["nodes"] for level in study["levels"]], [33, 65, 129])
        for component, last_position, last_reference in (
            ("u_at_mid_x", 0.8516, 0.29093),
            ("v_at_mid_y", 0.8594, -0.44993),
        ):
            with self.subTest(component=component):
                comparison = fine["ghia_centerline_comparison"][component]
                samples = comparison["samples"]
                self.assertEqual(len(samples), 5)
                self.assertEqual(samples[-1]["coordinate_over_side"], last_position)
                self.assertEqual(samples[-1]["reference_over_lid_speed"], last_reference)
                differences = [
                    point["computed_over_lid_speed"] - point["reference_over_lid_speed"]
                    for point in samples
                ]
                self.assertAlmostEqual(
                    comparison["rms_error"], sqrt(sum(d * d for d in differences) / 5)
                )
                self.assertEqual(comparison["maximum_absolute_error"], max(map(abs, differences)))
                self.assertLess(comparison["rms_error"], 0.004)
                self.assertLess(
                    comparison["rms_error"],
                    coarse["ghia_centerline_comparison"][component]["rms_error"],
                )
                grid_errors = study["ghia_centerline_errors"][component]
                for metric in ("rms_error", "maximum_absolute_error"):
                    self.assertEqual(len(grid_errors[metric]), 3)
                    self.assertAlmostEqual(
                        grid_errors[metric][1],
                        coarse["ghia_centerline_comparison"][component][metric],
                        delta=1e-10,
                    )
                    self.assertEqual(grid_errors[metric][2], comparison[metric])
                    self.assertGreater(grid_errors[metric][0], grid_errors[metric][1])

    def test_re1000_fine_grid_converges_and_matches_reference(self):
        import numpy as np

        result = dispatch_calculation(
            ROUTE,
            {
                "reynolds": 1000,
                "nodes": 257,
                "method": "steady-newton",
                "tolerance": 1e-8,
                "include_grid_study": True,
                "include_pressure": True,
                "include_vtp": True,
            },
        )
        self.assertEqual(result["case"]["reynolds"], 1000)
        diagnostics = result["diagnostics"]
        self.assertLessEqual(diagnostics["vorticity_residual_inf"], 1e-8)
        self.assertLess(0, diagnostics["initialization_steps"])
        self.assertLess(diagnostics["initialization_steps"], diagnostics["steps"])
        self.assertLessEqual(diagnostics["steps"], result["case"]["max_steps"])
        self.assertIsNone(result["ghia_re100_comparison"])
        study = result["grid_study"]
        self.assertEqual([level["nodes"] for level in study["levels"]], [65, 129, 257])
        for component, position, target, limit in (
            ("u_at_mid_x", 0.8516, 0.33304, 0.002),
            ("v_at_mid_y", 0.9063, -0.51550, 0.005),
        ):
            with self.subTest(component=component):
                comparison = result["ghia_centerline_comparison"][component]
                self.assertEqual(len(comparison["samples"]), 5)
                self.assertEqual(comparison["samples"][-1]["coordinate_over_side"], position)
                self.assertEqual(comparison["samples"][-1]["reference_over_lid_speed"], target)
                errors = study["ghia_centerline_errors"][component]["rms_error"]
                self.assertEqual(errors[-1], comparison["rms_error"])
                self.assertGreater(errors[0], errors[1])
                self.assertGreater(errors[1], errors[2])
                self.assertLess(errors[-1], limit)
        pressure = result["pressure"]
        self.assertEqual(pressure["reference"], "interior_mean_zero")
        spectral = pressure["spectral_comparison"]
        self.assertEqual(spectral["reference"], "cavity_center_zero")
        self.assertEqual(spectral["source_doi"], "10.1016/S0045-7930(98)00002-4")
        for component, table, first_coordinate, first_reference in (
            ("p_at_mid_x", 9, 7 / 128, 0.109689),
            ("p_at_mid_y", 10, 8 / 128, 0.088445),
        ):
            with self.subTest(pressure_centerline=component):
                profile = spectral["centerlines"][component]
                self.assertEqual(profile["source_table"], table)
                self.assertEqual(len(profile["samples"]), 15)
                self.assertEqual(profile["samples"][0]["coordinate_over_side"], first_coordinate)
                self.assertEqual(
                    profile["samples"][0]["reference_over_density_lid_speed_squared"],
                    first_reference,
                )
                self.assertEqual(
                    profile["samples"][7]["computed_over_density_lid_speed_squared"], 0.0
                )
                errors = study["spectral_pressure_errors"][component]["rms_error"]
                self.assertEqual(study["spectral_pressure_errors"][component]["sample_count"], 15)
                self.assertGreater(errors[0], errors[1])
                self.assertGreater(errors[1], errors[2])
                self.assertEqual(errors[2], profile["rms_error"])
                self.assertLess(errors[2], 1e-3)
                self.assertLess(profile["maximum_absolute_error"], 1.8e-3)
        near_lid = spectral["near_lid"]
        self.assertEqual(near_lid["sample_count"], 4)
        self.assertLess(near_lid["rms_error"], 4.6e-4)
        self.assertLess(near_lid["maximum_absolute_error"], 5.5e-4)
        signed_sample = spectral["centerlines"]["p_at_mid_x"]["samples"][8]
        self.assertEqual(signed_sample["coordinate_over_side"], 79 / 128)
        self.assertEqual(signed_sample["reference_over_density_lid_speed_squared"], -0.000827)
        closest = spectral["centerlines"]["p_at_mid_x"]["samples"][-1]
        self.assertEqual(closest["coordinate_over_side"], 125 / 128)
        self.assertAlmostEqual(
            closest["computed_over_density_lid_speed_squared"], 0.052009, delta=3.2e-4
        )
        extrapolation = study["pressure_extrapolation"]
        self.assertEqual(
            (
                extrapolation["coarse_nodes"],
                extrapolation["medium_nodes"],
                extrapolation["fine_nodes"],
                extrapolation["assumed_order"],
                extrapolation["correction_order"],
            ),
            (65, 129, 257, 2, 4),
        )
        self.assertEqual(extrapolation["reference"], "cavity_center_zero")
        self.assertEqual(extrapolation["additional_level"]["nodes"], 33)
        self.assertLessEqual(extrapolation["additional_level"]["vorticity_residual_inf"], 1e-7)
        self.assertEqual(extrapolation["higher_correction_order"], 5)
        self.assertEqual(extrapolation["tangential_correction_orders"], (4, 5))
        extrapolated = np.asarray(extrapolation["interior"])
        self.assertEqual(extrapolated.shape, (127, 127))
        self.assertEqual(extrapolated[63, 63], 0.0)
        profiles = extrapolation["spectral_comparison"]["centerlines"]
        self.assertLess(profiles["p_at_mid_x"]["rms_error"], 1.0118e-5)
        self.assertLess(profiles["p_at_mid_y"]["rms_error"], 9.94e-6)
        self.assertLess(extrapolation["spectral_comparison"]["near_lid"]["rms_error"], 4.33e-6)
        self.assert_table_16_pressures(extrapolated, lower_limit=9.8e-6, middle_limit=6.4e-6)
        self.assertEqual(set(result["vortices"]), {"primary", "lower_left", "lower_right"})
        for name, table, position, streamfunction, limit in (
            ("primary", 6, (0.5308, 0.5652), -0.1189366, 9e-4),
            ("lower_left", 13, (0.0833, 0.0781), 0.0002334528, 1e-5),
            ("lower_right", 12, (0.8640, 0.1118), 0.001729717, 2e-5),
        ):
            with self.subTest(vortex=name):
                vortex = result["vortices"][name]
                self.assertEqual(vortex["location_method"], "quadratic")
                self.assertEqual(
                    vortex["comparison"]["source_doi"], "10.1016/S0045-7930(98)00002-4"
                )
                self.assertEqual(vortex["comparison"]["source_table"], table)
                self.assertEqual(vortex["comparison"]["position_over_side"], position)
                self.assertEqual(
                    vortex["comparison"]["streamfunction_over_side_lid_speed"], streamfunction
                )
                self.assertLess(vortex["comparison"]["position_error_over_side"], 5e-4)
                self.assertLess(vortex["comparison"]["streamfunction_absolute_error"], limit)
        polydata = ElementTree.fromstring(result["vtp"]).find("PolyData")
        self.assertEqual(polydata.find("Piece").attrib["NumberOfVerts"], "3")
        self.assertEqual(polydata.find(".//DataArray[@Name='vortex_id']").text, "1 2 3")
        self.assertEqual(
            polydata.find(".//DataArray[@Name='spectral_reference_table']").text, "6 13 12"
        )
        exported_errors = polydata.find(".//DataArray[@Name='spectral_position_error_over_side']")
        self.assertEqual(
            list(map(float, exported_errors.text.split())),
            [
                vortex["comparison"]["position_error_over_side"]
                for vortex in result["vortices"].values()
            ],
        )

    def assert_table_16_pressures(self, pressure, *, lower_limit, middle_limit):
        import numpy as np

        # Botella & Peyret, Table 16, N = 160. Reflect x for the right-moving lid.
        axis = np.arange(1, len(pressure) + 1) / (len(pressure) + 1)
        for x, y, target, limit in (
            (0.9, 0.1, 0.1067353, lower_limit),
            (0.2, 0.5, 0.055743, middle_limit),
        ):
            with self.subTest(x=x, y=y):
                along_x = [np.interp(x, axis, row) for row in pressure]
                self.assertAlmostEqual(np.interp(y, axis, along_x), target, delta=limit)

    def test_jensen_four_grid_pressure_beats_the_horizontal_and_near_lid_baselines(self):
        result = dispatch_calculation(
            ROUTE,
            {
                "reynolds": 1000,
                "nodes": 257,
                "method": "steady-newton",
                "wall_closure": "jensen",
                "tolerance": 1e-8,
                "include_pressure": True,
                "include_grid_study": True,
                "include_extrapolated_vts": True,
            },
        )
        study = result["grid_study"]
        self.assertEqual(study["wall_closure"], "jensen")
        estimate = study["pressure_extrapolation"]
        self.assertEqual(estimate["tangential_correction_orders"], (3, 4))
        self.assert_table_16_pressures(estimate["interior"], lower_limit=4.4e-6, middle_limit=1e-6)
        comparison = estimate["spectral_comparison"]
        horizontal = comparison["centerlines"]["p_at_mid_y"]
        self.assertEqual(len(horizontal["samples"]), 15)
        self.assertLess(comparison["centerlines"]["p_at_mid_x"]["rms_error"], 1.20e-5)
        self.assertLess(horizontal["rms_error"], 1.52e-5)
        self.assertLess(horizontal["maximum_absolute_error"], 2.86e-5)
        self.assertEqual(comparison["near_lid"]["sample_count"], 4)
        self.assertLess(comparison["near_lid"]["rms_error"], 1.04e-5)
        metadata = ElementTree.fromstring(result["extrapolated_vts"]).find(
            "StructuredGrid/FieldData"
        )
        self.assertEqual(metadata.findtext("DataArray[@Name='source_coarsest_nodes']"), "33")
        self.assertEqual(metadata.findtext("DataArray[@Name='higher_correction_order']"), "5")
        quadrature = metadata.findtext("Array[@Name='pressure_interior_quadrature']")
        self.assertEqual(bytes(map(int, quadrature.split())), b"quintic\0")
        normal = metadata.findtext("Array[@Name='pressure_normal_quadrature']")
        self.assertEqual(bytes(map(int, normal.split())), b"quintic\0")
        tangential = metadata.findtext("Array[@Name='pressure_tangential_quadrature']")
        self.assertEqual(bytes(map(int, tangential.split())), b"septic\0")
        reconciliation = metadata.findtext("Array[@Name='pressure_interior_reconciliation']")
        self.assertEqual(
            bytes(map(int, reconciliation.split())), b"constrained_edge_least_squares\0"
        )
        self.assertEqual(metadata.findtext("DataArray[@Name='tangential_correction_order']"), "3")
        self.assertEqual(
            metadata.findtext("DataArray[@Name='tangential_higher_correction_order']"), "4"
        )
        residual = float(
            metadata.findtext("DataArray[@Name='source_coarsest_vorticity_residual_inf']")
        )
        self.assertEqual(residual, estimate["additional_level"]["vorticity_residual_inf"])

    def test_reynolds_continuation_counts_against_the_iteration_budget(self):
        with self.assertRaises(ConvergenceError) as raised:
            dispatch_calculation(
                ROUTE, {"reynolds": 1000, "nodes": 257, "max_steps": 16, "method": "steady-newton"}
            )
        self.assertEqual(raised.exception.details["steps"], 16)

    def test_257_grid_study_reuses_the_fine_field_at_low_reynolds(self):
        from scipy.sparse import linalg

        from rocket_propulsion.flow_benchmarks.cavity_steady import solve_cavity_steady

        with (
            patch(
                "rocket_propulsion.flow_benchmarks.cavity_grid_study.solve_cavity_steady",
                wraps=solve_cavity_steady,
            ) as solve_level,
            patch.object(linalg, "splu", wraps=linalg.splu) as factorize,
        ):
            data = dispatch_calculation(
                ROUTE,
                {
                    "reynolds": 25,
                    "nodes": 257,
                    "method": "steady-newton",
                    "tolerance": 1e-7,
                    "include_grid_study": True,
                },
            )
        self.assertEqual(len(data["centerlines"]["coordinate_over_side"]), 257)
        self.assertGreater(data["diagnostics"]["initialization_steps"], 0)
        fine_updates = data["diagnostics"]["steps"] - data["diagnostics"]["initialization_steps"]
        fine_factorizations = sum(
            call.args[0].shape[0] == 255**2 for call in factorize.call_args_list
        )
        self.assertGreater(fine_factorizations, 0)
        self.assertLess(fine_factorizations, fine_updates)
        self.assertEqual([call.args[0].nodes for call in solve_level.call_args_list], [65, 129])
        self.assertNotIn("coarse_start", solve_level.call_args_list[0].kwargs)
        start = solve_level.call_args_list[1].kwargs["coarse_start"]
        self.assertEqual((start.case.nodes, start.case.reynolds), (65, 25))
        study = data["grid_study"]
        self.assertNotIn("ghia_centerline_errors", study)
        self.assertEqual(study["residual_tolerance"], 1e-7)
        self.assertEqual([level["nodes"] for level in study["levels"]], [65, 129, 257])
        self.assertEqual(
            [level["spacing_over_side"] for level in study["levels"]], [1 / 64, 1 / 128, 1 / 256]
        )
        for level in study["levels"]:
            self.assertLessEqual(level["vorticity_residual_inf"], 1e-7)
        self.assertEqual(study["center_estimates"]["u_over_lid_speed"]["trend"], "monotone")

    def test_pressure_reconstruction_recovers_solid_body_rotation(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity import CavityCase
        from rocket_propulsion.flow_benchmarks.cavity_pressure import (
            _fit_pressure,
            _pressure_edge_increments,
        )

        for nodes in (33, 65, 129):
            with self.subTest(nodes=nodes):
                coordinate = np.linspace(0, 1, nodes) - 0.5
                x, y = np.meshgrid(coordinate, coordinate)
                case = CavityCase(nodes=nodes)
                dx, dy = _pressure_edge_increments(case, -0.5 * y, 0.5 * x, np.ones_like(x))
                expected = 0.125 * (x[1:-1, 1:-1] ** 2 + y[1:-1, 1:-1] ** 2)
                expected -= np.mean(expected)
                result = _fit_pressure(dx, dy, 1 / (nodes - 1))
                np.testing.assert_allclose(result.interior, expected, rtol=0, atol=1e-14)
                self.assertLess(result.gradient_fit_rms, 1e-14)
                self.assertFalse(result.interior.flags.writeable)

    def test_tangential_quadrature_integrates_cubic_gradients_on_every_edge(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_pressure import _cubic_edge_integrals

        h = 1 / 32
        x = np.arange(1, 32) * h
        gradient = 5 * x**3 - 3 * x**2 + 2 * x + 7
        primitive = 1.25 * x**4 - x**3 + x**2 + 7 * x
        result = _cubic_edge_integrals(np.stack((gradient, -gradient)), h)
        expected = np.diff(primitive)
        np.testing.assert_allclose(result, np.stack((expected, -expected)), rtol=0, atol=3e-15)

    def test_quintic_quadrature_integrates_polynomial_on_every_edge(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_pressure import _quintic_edge_integrals

        h = 1 / 32
        x = np.arange(1, 32) * h
        gradient = 6 * x**5 - 5 * x**4 + 4 * x**3 - 3 * x**2 + 2 * x + 7
        primitive = x**6 - x**5 + x**4 - x**3 + x**2 + 7 * x
        result = _quintic_edge_integrals(np.stack((gradient, -gradient)), h)
        expected = np.diff(primitive)
        np.testing.assert_allclose(result, np.stack((expected, -expected)), rtol=0, atol=3e-15)

    def test_eight_point_quadrature_integrates_seventh_degree_on_every_edge(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_pressure import _septic_edge_integrals

        h = 1 / 32
        x = np.arange(1, 32) * h
        gradient = 8 * x**7 - 7 * x**6 + 6 * x**5 - 5 * x**4 + 2 * x + 7
        primitive = x**8 - x**7 + x**6 - x**5 + x**2 + 7 * x
        result = _septic_edge_integrals(np.stack((gradient, -gradient)), h)
        expected = np.diff(primitive)
        np.testing.assert_allclose(result, np.stack((expected, -expected)), rtol=0, atol=4e-15)

    def test_jensen_refines_tangential_vorticity_derivative_only_on_supported_columns(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity import CavityCase
        from rocket_propulsion.flow_benchmarks.cavity_pressure import _pressure_edge_increments

        nodes = 33
        axis = np.linspace(0, 1, nodes)
        x, y = np.meshgrid(axis, axis)
        u, v = np.zeros_like(x), np.zeros_like(y)
        omega = x**4
        case = CavityCase(nodes=nodes, wall_closure="jensen")
        dx, dy = _pressure_edge_increments(case, u, v, omega, quadrature="quintic")
        _, compact_dy = _pressure_edge_increments(case, u, v, omega)
        exact = 4 * axis[2:-2] ** 3 / ((nodes - 1) * case.reynolds)
        np.testing.assert_array_equal(dx, 0)
        np.testing.assert_allclose(
            dy[:, 1:-1], np.broadcast_to(exact, dy[:, 1:-1].shape), rtol=0, atol=1e-16
        )
        np.testing.assert_allclose(dy[:, [0, -1]], compact_dy[:, [0, -1]], rtol=1e-14)

    def test_rotational_pressure_refines_on_parabolic_shear(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity import CavityCase
        from rocket_propulsion.flow_benchmarks.cavity_pressure import (
            _fit_pressure,
            _pressure_edge_increments,
        )

        errors = []
        for nodes in (33, 65, 129):
            h = 1 / (nodes - 1)
            x, y = np.meshgrid(np.linspace(0, 1, nodes), np.linspace(0, 1, nodes))
            case = CavityCase(nodes=nodes)
            dx, dy = _pressure_edge_increments(case, y**2, np.zeros_like(y), -2 * y)
            pressure = _fit_pressure(dx, dy, h)
            expected = 2 * (x[1:-1, 1:-1] - 0.5) / case.reynolds
            np.testing.assert_allclose(
                np.diff(pressure.interior, axis=1), 2 * h / case.reynolds, rtol=0, atol=1e-14
            )
            errors.append(np.max(np.abs(pressure.interior - expected)))
        for coarse, fine in pairwise(errors):
            self.assertGreater(coarse / fine, 3.7)

    def test_pressure_fit_matches_an_independent_least_squares_solve(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_pressure import _fit_pressure

        y, x = np.mgrid[0:3, 0:3]
        dx, dy = -y[:, :-1].astype(float), x[:-1, :].astype(float)
        recovered = _fit_pressure(dx, dy, 1)
        matrix, targets = [], []
        for row in range(3):
            for col in range(3):
                start = row * 3 + col
                if col < 2:
                    edge = np.zeros(9)
                    edge[start + 1], edge[start] = 1, -1
                    matrix.append(edge)
                    targets.append(-row)
                if row < 2:
                    edge = np.zeros(9)
                    edge[start + 3], edge[start] = 1, -1
                    matrix.append(edge)
                    targets.append(col)
        expected = np.linalg.lstsq(matrix, targets, rcond=None)[0].reshape(3, 3)
        np.testing.assert_allclose(recovered.interior, expected, rtol=0, atol=1e-14)
        self.assertGreater(recovered.gradient_fit_rms, 0)
        previous = recovered.interior.copy()
        doubled = _fit_pressure(2 * dx, 2 * dy, 1)
        np.testing.assert_allclose(doubled.interior, 2 * expected, rtol=0, atol=2e-14)
        np.testing.assert_array_equal(recovered.interior, previous)

    def test_pressure_api_and_vtk_agree_on_interior_values_and_wall_mask(self):
        import numpy as np

        data = dispatch_calculation(
            ROUTE,
            {
                "nodes": 33,
                "method": "steady-newton",
                "tolerance": 1e-8,
                "dxf": _square_drawing(ROTATED_SQUARE_MM),
                "include_pressure": True,
                "include_vti": True,
                "include_vts": True,
            },
        )
        pressure = data["pressure"]
        self.assertEqual(pressure["reference"], "interior_mean_zero")
        self.assertIsNone(pressure["spectral_comparison"])
        interior = np.asarray(pressure["interior"])
        self.assertEqual(interior.shape, (31, 31))
        self.assertAlmostEqual(float(interior.mean()), 0, places=14)
        self.assertAlmostEqual(interior[23, 15] - interior[7, 15], -0.0776533700, places=8)
        root = ElementTree.fromstring(data["vti"])
        arrays = {item.attrib["Name"]: item for item in root.findall(".//DataArray")}
        values = np.fromstring(
            arrays["relative_pressure_over_density_lid_speed_squared"].text, sep=" "
        ).reshape(33, 33)
        mask = np.fromstring(arrays["pressure_defined"].text, sep=" ", dtype=np.uint8).reshape(
            33, 33
        )
        np.testing.assert_array_equal(values[1:-1, 1:-1], interior)
        self.assertEqual(int(mask.sum()), 31 * 31)
        np.testing.assert_array_equal(mask[1:-1, 1:-1], 1)
        np.testing.assert_array_equal(values[mask == 0], 0)
        structured = ElementTree.fromstring(data["vts"])
        self.assertEqual(structured.attrib["type"], "StructuredGrid")
        grid = structured.find("StructuredGrid")
        self.assertEqual(grid.attrib, {"WholeExtent": "0 32 0 32 0 0"})
        field_data = grid.find("FieldData")
        self.assertEqual(
            ElementTree.tostring(field_data), ElementTree.tostring(root.find("ImageData/FieldData"))
        )
        reference_label = field_data.find('Array[@Name="relative_pressure_reference"]')
        self.assertEqual(bytes(map(int, reference_label.text.split())), b"interior_mean_zero\0")
        fit = field_data.find('DataArray[@Name="pressure_gradient_fit_rms"]')
        self.assertEqual(float(fit.text), pressure["gradient_fit_rms"])
        self.assertIsNone(field_data.find('DataArray[@Name="pseudo_time"]'))
        point_table = grid.find("Piece/Points/DataArray")
        self.assertEqual(point_table.attrib["NumberOfComponents"], "3")
        points = np.fromstring(point_table.text, sep=" ").reshape(33, 33, 3)
        np.testing.assert_allclose(
            points[[0, 0, -1, -1], [0, -1, -1, 0], :2],
            np.asarray(ROTATED_SQUARE_MM) / 1000,
            atol=2e-15,
            rtol=0,
        )
        np.testing.assert_array_equal(points[..., 2], 0)
        image_data = root.find("ImageData/Piece/PointData")
        structured_data = grid.find("Piece/PointData")
        self.assertEqual(ElementTree.tostring(structured_data), ElementTree.tostring(image_data))
        json.dumps(data, allow_nan=False)

    def test_three_grid_estimate_for_quadratic_and_unresolved_trends(self):
        from rocket_propulsion.flow_benchmarks.cavity_grid_study import _estimate

        quadratic = _estimate((2.0, 1.25, 1.0625))
        self.assertEqual(quadratic.trend, "monotone")
        self.assertEqual(quadratic.observed_order, 2.0)
        self.assertEqual(quadratic.extrapolated_value, 1.0)
        self.assertEqual(quadratic.fine_grid_gci_absolute, 1.25 * 0.0625)
        self.assertAlmostEqual(quadratic.fine_grid_gci_percent, 100 * 1.25 * 0.0625 / 1.0625)

        for samples, trend in (
            ((1.0, 1.0, 1.0), "unresolved"),
            ((1.0, 0.8, 0.9), "oscillatory"),
            ((0.0, 0.5, 1.5), "non-decreasing"),
        ):
            with self.subTest(trend=trend):
                estimate = _estimate(samples)
                self.assertEqual(estimate.trend, trend)
                self.assertIsNone(estimate.observed_order)
                self.assertIsNone(estimate.extrapolated_value)
                self.assertIsNone(estimate.fine_grid_gci_absolute)
                self.assertIsNone(estimate.fine_grid_gci_percent)

        zero = _estimate((-5.0, -1.0, 0.0))
        self.assertAlmostEqual(zero.fine_grid_gci_absolute, 1.25 / 3)
        self.assertIsNone(zero.fine_grid_gci_percent)

    def test_grid_study_route_reuses_converged_field_at_the_matching_level(self):
        from rocket_propulsion.flow_benchmarks.cavity_steady import solve_cavity_steady

        with patch(
            "rocket_propulsion.flow_benchmarks.cavity_grid_study.solve_cavity_steady",
            wraps=solve_cavity_steady,
        ) as solve_level:
            data = dispatch_calculation(
                ROUTE,
                {
                    "reynolds": 100,
                    "nodes": 33,
                    "method": "steady-newton",
                    "tolerance": 1e-8,
                    "include_grid_study": True,
                },
            )
        self.assertEqual(len(data["centerlines"]["coordinate_over_side"]), 33)
        self.assertEqual([call.args[0].nodes for call in solve_level.call_args_list], [65, 129])
        study = data["grid_study"]
        self.assertNotIn("pressure_difference", study)
        self.assertEqual(study["wall_closure"], "thom")
        self.assertEqual(study["refinement_ratio"], 2)
        self.assertEqual([level["nodes"] for level in study["levels"]], [33, 65, 129])
        self.assertEqual(
            [level["spacing_over_side"] for level in study["levels"]], [1 / 32, 1 / 64, 1 / 128]
        )
        for level in study["levels"]:
            self.assertLessEqual(level["vorticity_residual_inf"], 1e-8)
        self.assertAlmostEqual(
            study["center_estimates"]["u_over_lid_speed"]["fine_grid_gci_percent"],
            0.27575335,
            places=7,
        )
        self.assertAlmostEqual(
            study["center_estimates"]["v_over_lid_speed"]["fine_grid_gci_percent"],
            0.31405204,
            places=7,
        )
        for change in study["centerline_changes"]:
            self.assertGreater(change["u_at_mid_x_maximum_absolute_change"], 0.0)
            self.assertGreater(change["v_at_mid_y_maximum_absolute_change"], 0.0)
        json.dumps(data, allow_nan=False)

    def test_grid_pressure_difference_samples_aligned_interior_nodes(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity import GRID_NODES
        from rocket_propulsion.flow_benchmarks.cavity_grid_study import (
            _vertical_pressure_difference,
        )

        for nodes in GRID_NODES:
            with self.subTest(nodes=nodes):
                coordinate = np.linspace(0, 1, nodes)[1:-1]
                x, y = np.meshgrid(coordinate, coordinate)
                pressure = 2 * x + y
                self.assertEqual(_vertical_pressure_difference(pressure), 0.5)
                self.assertEqual(_vertical_pressure_difference(pressure + 17), 0.5)

    def test_richardson_pressure_cancels_quadratic_grid_error_on_shared_nodes(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_grid_study import _richardson_pressure

        def pressure(nodes, offset):
            h = 1 / (nodes - 1)
            axis = np.arange(1, nodes - 1) * h
            x, y = np.meshgrid(axis, axis)
            exact = 2 * x * x - 3 * y
            return exact, exact + h**2 * (3 * x + y * y) + offset

        exact, medium = pressure(9, 3.0)
        _, fine = pressure(17, -5.0)
        extrapolated = _richardson_pressure(medium, fine)
        np.testing.assert_allclose(extrapolated, exact - exact[3, 3], rtol=0, atol=2e-15)

    def test_three_grid_pressure_cancels_quartic_error_and_tapers_at_walls(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_grid_study import (
            _richardson_pressure,
            _three_grid_pressure,
        )

        def pressure(nodes, gauge):
            h = 1 / (nodes - 1)
            axis = np.arange(1, nodes - 1) * h
            x, y = np.meshgrid(axis, axis)
            exact = 2 * x * y - 3 * y
            return exact, exact + h**2 * (3 * x + y**2) + h**4 * (x**3 - 2 * y**3) + gauge

        _, coarse = pressure(9, 3.0)
        exact, medium = pressure(17, -5.0)
        _, fine = pressure(33, 11.0)
        center = (7, 7)
        expected = exact - exact[center]
        first = _richardson_pressure(medium, fine)
        second = _three_grid_pressure(coarse, medium, fine)
        self.assertEqual(second[center], 0.0)
        np.testing.assert_allclose(second[4:-4, 4:-4], expected[4:-4, 4:-4], rtol=0, atol=8e-15)
        # After undoing the center gauge shift, the two-grid map remains at the walls.
        correction = second - first
        np.testing.assert_allclose(correction[0, :], correction[0, 0], rtol=0, atol=2e-15)
        np.testing.assert_allclose(correction[:, -1], correction[0, 0], rtol=0, atol=2e-15)
        self.assertAlmostEqual(
            correction[3, 5] - correction[0, 0], 0.5 * (expected[3, 5] - first[3, 5]), places=14
        )

    def test_reconciled_pressure_keeps_centerlines_and_wall_band_fixed(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_grid_study import _reconcile_pressure_interior

        axis = np.arange(1, 128) / 128
        base = axis[:, None] - axis[None, :]
        correction = np.zeros_like(base)
        correction[12:60, 12:60] = 1e-3
        candidate = base + correction
        recovered = _reconcile_pressure_interior(base, candidate, coarsest_nodes=33)
        np.testing.assert_allclose(recovered, candidate, rtol=0, atol=2e-16)
        # These traces must stay at the base values even when the candidate differs.
        candidate[63, :] += 0.01
        candidate[:, :8] -= 0.02
        reconciled = _reconcile_pressure_interior(base, candidate, coarsest_nodes=33)
        np.testing.assert_array_equal(reconciled[63, :], base[63, :])
        np.testing.assert_array_equal(reconciled[:, 63], base[:, 63])
        for fixed in (slice(8), slice(-8, None)):
            np.testing.assert_array_equal(reconciled[fixed, :], base[fixed, :])
            np.testing.assert_array_equal(reconciled[:, fixed], base[:, fixed])

    def test_four_grid_pressure_cancels_fifth_order_error_away_from_lid_corners(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_grid_study import _four_grid_pressure

        def pressure(nodes, gauge):
            h = 1 / (nodes - 1)
            axis = np.arange(1, nodes - 1) * h
            x, y = np.meshgrid(axis, axis)
            exact = 2 * x * y - 3 * y
            return exact, exact + h**2 * x + h**4 * (x**3 - 2 * y**3) + h**5 * x * y + gauge

        _, smallest = pressure(9, 2.0)
        _, coarse = pressure(17, -3.0)
        exact, medium = pressure(33, -5.0)
        _, fine = pressure(65, 11.0)
        base = np.zeros_like(exact)
        refined = _four_grid_pressure(smallest, coarse, medium, fine, base)
        expected = exact - exact[15, 15]
        np.testing.assert_allclose(refined[4:18, 4:-4], expected[4:18, 4:-4], rtol=0, atol=1e-14)
        self.assertEqual(refined[15, 15], 0.0)
        self.assertAlmostEqual(refined[-1, 0], 0.0, places=14)
        self.assertAlmostEqual(refined[-1, -1], 0.0, places=14)

    def test_quintic_pressure_blends_only_beyond_two_coarse_cells(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_grid_study import _refine_pressure_interior

        compact = np.zeros((31, 31))
        quintic = np.ones_like(compact)
        quintic[15, 15] = 0
        refined = _refine_pressure_interior(compact, quintic, coarsest_nodes=9)
        self.assertEqual(refined[15, 15], 0)
        np.testing.assert_array_equal(refined[:8], 0)
        np.testing.assert_array_equal(refined[-8:], 0)
        np.testing.assert_array_equal(refined[:, :8], 0)
        np.testing.assert_array_equal(refined[:, -8:], 0)
        self.assertEqual(refined[9, 14], 0.5)
        self.assertEqual(refined[9, 9], 0.25)
        self.assertEqual(refined[11, 15], 1.0)

    def test_tangential_pressure_transfers_row_differences_with_existing_vertical_datum(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_grid_study import (
            _transfer_tangential_pressure,
        )

        row, col = np.mgrid[-3:4, -3:4]
        normal = row**2 + col
        tangential = 3 * row + col**3 + row * col**2
        mapped = _transfer_tangential_pressure(normal, tangential)
        np.testing.assert_array_equal(mapped[:, 3], normal[:, 3])
        np.testing.assert_array_equal(np.diff(mapped, axis=1), np.diff(tangential, axis=1))

    def test_velocity_projection_matches_dense_minimum_norm_and_preserves_walls(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity import _interior_divergence_numerator
        from rocket_propulsion.flow_benchmarks.cavity_grid_study import _project_interior_velocity

        n = 9
        u, v = np.random.default_rng(42).normal(size=(2, n, n))
        original = np.concatenate((u.ravel(), v.ravel()))
        operator = np.zeros(((n - 4) ** 2, 2 * n * n))
        for row in range(2, n - 2):
            for column in range(2, n - 2):
                center = row * n + column
                equation = operator[(row - 2) * (n - 4) + column - 2]
                equation[[center + 1, n * n + center + n]] = 1
                equation[[center - 1, n * n + center - n]] = -1
        correction, *_ = np.linalg.lstsq(operator, operator @ original, rcond=None)
        expected = (original - correction).reshape(2, n, n)

        _project_interior_velocity(u, v, _interior_divergence_numerator(u, v))

        actual = np.asarray((u, v))
        np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-14)
        np.testing.assert_allclose(_interior_divergence_numerator(u, v), 0, rtol=0, atol=3e-15)
        boundary = np.ones((n, n), dtype=bool)
        boundary[1:-1, 1:-1] = False
        np.testing.assert_array_equal(actual[:, boundary], original.reshape(2, n, n)[:, boundary])

    def test_richardson_velocity_cancels_quadratic_error_and_uses_exact_spectral_stations(self):
        from dataclasses import replace

        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity import CavityCase
        from rocket_propulsion.flow_benchmarks.cavity_grid_study import _richardson_velocity
        from rocket_propulsion.flow_benchmarks.cavity_steady import solve_cavity_steady

        field = solve_cavity_steady(CavityCase(nodes=33))

        def sampled(nodes):
            axis = np.linspace(0, 1, nodes)
            x, y = np.meshgrid(axis, axis)
            h2 = (nodes - 1) ** -2
            return replace(field, case=CavityCase(nodes=nodes, reynolds=1000), u=y + h2, v=x - h2)

        estimate = _richardson_velocity(sampled(129), sampled(257))
        exact = np.linspace(0, 1, 129)
        np.testing.assert_array_equal(np.array(estimate.u)[:, 64], exact)
        np.testing.assert_array_equal(np.array(estimate.v)[64, :], exact)
        self.assertEqual(estimate.interior_divergence_inf, 0)
        self.assertEqual(estimate.unprojected_interior_divergence_inf, 0)
        reports = estimate.spectral_comparison["centerlines"]
        for name, table, first_position, first_reference in (
            ("u_at_mid_x", 9, 7 / 128, -0.1812881),
            ("v_at_mid_y", 10, 8 / 128, 0.2807056),
        ):
            report = reports[name]
            self.assertEqual(report["source_table"], table)
            profile = report["extrapolated"]["samples"]
            self.assertEqual(len(profile), 15)
            self.assertEqual(profile[0]["coordinate_over_side"], first_position)
            self.assertEqual(profile[0]["reference_over_lid_speed"], first_reference)
            self.assertEqual(profile[0]["computed_over_lid_speed"], first_position)

    def test_spectral_pressure_uses_local_coordinates_and_cancels_the_gauge(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_pressure import CavityPressure
        from rocket_propulsion.flow_benchmarks.cavity_pressure_reference import (
            compare_spectral_pressure,
        )

        axis = np.arange(1, 32) / 32
        x, y = np.meshgrid(axis, axis)
        field = 2 * x - 3 * y
        for gauge in (0, 17):
            with self.subTest(gauge=gauge):
                pressure = CavityPressure(field + gauge, 0.0)
                self.assertIsNone(compare_spectral_pressure(pressure, reynolds=400))
                spectral = compare_spectral_pressure(pressure, reynolds=1000)
                self.assertEqual(len(spectral["centerlines"]["p_at_mid_x"]["samples"]), 14)
                self.assertEqual(len(spectral["centerlines"]["p_at_mid_y"]["samples"]), 15)
                for name, slope in (("p_at_mid_x", -3), ("p_at_mid_y", 2)):
                    for sample in spectral["centerlines"][name]["samples"]:
                        self.assertEqual(
                            sample["computed_over_density_lid_speed_squared"],
                            slope * (sample["coordinate_over_side"] - 0.5),
                        )
        fine_axis = np.arange(1, 64) / 64
        fine_x, fine_y = np.meshgrid(fine_axis, fine_axis)
        fine = CavityPressure(2 * fine_x - 3 * fine_y, 0.0)
        full = compare_spectral_pressure(fine, reynolds=1000)
        common = compare_spectral_pressure(fine, reynolds=1000, coarsest_nodes=33)
        self.assertEqual(full["near_lid"]["sample_count"], 4)
        self.assertEqual(common["near_lid"]["sample_count"], 3)
        self.assertEqual(
            full["centerlines"]["p_at_mid_x"]["samples"][:-1],
            common["centerlines"]["p_at_mid_x"]["samples"],
        )

    def test_pressure_grid_study_reuses_pressure_from_the_matching_field(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity_pressure import reconstruct_cavity_pressure

        with patch(
            "rocket_propulsion.flow_benchmarks.cavity_grid_study.reconstruct_cavity_pressure",
            wraps=reconstruct_cavity_pressure,
        ) as recover_level:
            data = dispatch_calculation(
                ROUTE,
                {
                    "reynolds": 100,
                    "nodes": 33,
                    "method": "steady-newton",
                    "tolerance": 1e-8,
                    "include_pressure": True,
                    "include_grid_study": True,
                    "include_extrapolated_vts": True,
                    "include_extrapolated_velocity_vts": True,
                    "dxf": _square_drawing(ROTATED_SQUARE_MM),
                },
            )
        self.assertEqual(
            [call.args[0].case.nodes for call in recover_level.call_args_list], [65, 129]
        )
        difference = data["grid_study"]["pressure_difference"]
        self.assertIsNone(data["grid_study"]["spectral_pressure_errors"])
        self.assertEqual(difference["from_point_over_side"], (0.5, 0.25))
        self.assertEqual(difference["to_point_over_side"], (0.5, 0.75))
        estimate = difference["estimate"]
        pressure = data["pressure"]["interior"]
        self.assertEqual(estimate["samples"][0], pressure[23][15] - pressure[7][15])
        for actual, expected in zip(
            estimate["samples"], (-0.077653370, -0.082809185, -0.084161093)
        ):
            self.assertAlmostEqual(actual, expected, places=7)
        self.assertEqual(estimate["trend"], "monotone")
        self.assertAlmostEqual(estimate["fine_grid_gci_percent"], 0.71361, places=4)

        root = ElementTree.fromstring(data["extrapolated_vts"])
        grid = root.find("StructuredGrid")
        piece = grid.find("Piece")
        self.assertEqual(grid.attrib["WholeExtent"], "1 63 1 63 0 0")
        self.assertEqual(piece.attrib["Extent"], grid.attrib["WholeExtent"])
        pressure_array = piece.find("PointData/DataArray")
        self.assertEqual(pressure_array.attrib["Name"], piece.find("PointData").attrib["Scalars"])
        self.assertEqual(len(piece.findall("PointData/DataArray")), 1)
        self.assertEqual(pressure_array.attrib["format"], "ascii")
        expected = data["grid_study"]["pressure_extrapolation"]["interior"]
        np.testing.assert_array_equal(
            np.fromstring(pressure_array.text, sep=" ").reshape(63, 63), expected
        )
        points = np.fromstring(piece.find("Points/DataArray").text, sep=" ").reshape(63, 63, 3)
        for row, column in ((0, 0), (31, 31), (62, 62)):
            x, y = (column + 1) / 64, (row + 1) / 64
            np.testing.assert_allclose(
                points[row, column], (1.25 + 0.1 * x - 0.075 * y, -0.75 + 0.075 * x + 0.1 * y, 0)
            )
        metadata = {array.attrib["Name"]: array for array in grid.find("FieldData")}
        self.assertEqual(metadata["source_coarse_nodes"].text, "33")
        self.assertEqual(metadata["source_medium_nodes"].text, "65")
        self.assertEqual(metadata["source_fine_nodes"].text, "129")
        self.assertEqual(metadata["assumed_order"].text, "2")
        self.assertEqual(metadata["correction_order"].text, "4")
        self.assertEqual(
            bytes(map(int, metadata["relative_pressure_reference"].text.split())),
            b"cavity_center_zero\0",
        )
        for level, name in zip(
            data["grid_study"]["levels"], ("coarse", "medium", "fine"), strict=True
        ):
            self.assertEqual(
                float(metadata[f"source_{name}_vorticity_residual_inf"].text),
                level["vorticity_residual_inf"],
            )

        velocity_grid = ElementTree.fromstring(data["extrapolated_velocity_vts"]).find(
            "StructuredGrid"
        )
        self.assertEqual(velocity_grid.attrib["WholeExtent"], "0 64 0 64 0 0")
        velocity_points = velocity_grid.findtext("Piece/Points/DataArray")
        np.testing.assert_array_equal(
            np.fromstring(velocity_points, sep=" ").reshape(65, 65, 3)[1:-1, 1:-1], points
        )
        vector = velocity_grid.find("Piece/PointData/DataArray")
        self.assertEqual(vector.attrib["Name"], "extrapolated_velocity_over_lid_speed")
        estimated = data["grid_study"]["velocity_extrapolation"]
        self.assertIsNone(estimated["spectral_comparison"])
        self.assertGreater(estimated["unprojected_interior_divergence_inf"], 0.1)
        self.assertLess(estimated["interior_divergence_inf"], 1e-12)
        for name in ("interior_divergence_inf", "unprojected_interior_divergence_inf"):
            value = float(velocity_grid.findtext(f"FieldData/DataArray[@Name='{name}']"))
            self.assertEqual(value, estimated[name])
        u, v = np.asarray(estimated["u"]), np.asarray(estimated["v"])
        components = np.fromstring(vector.text, sep=" ").reshape(65, 65, 3)
        np.testing.assert_allclose(components[..., 0], 0.8 * u - 0.6 * v, atol=1e-15)
        np.testing.assert_allclose(components[..., 1], 0.6 * u + 0.8 * v, atol=1e-15)
        np.testing.assert_array_equal(components[..., 2], 0)
        np.testing.assert_allclose(components[-1, 32], (0.8, 0.6, 0), atol=1e-15)

    def test_extrapolated_vts_requires_pressure_and_refinement_options(self):
        for options in ({}, {"include_pressure": True}, {"include_grid_study": True}):
            with self.subTest(options=options):
                with self.assertRaises(InputError) as raised:
                    dispatch_calculation(ROUTE, {"include_extrapolated_vts": True, **options})
                self.assertEqual(raised.exception.field, "include_extrapolated_vts")
        with self.assertRaises(InputError) as raised:
            dispatch_calculation(ROUTE, {"include_extrapolated_velocity_vts": True})
        self.assertEqual(raised.exception.field, "include_extrapolated_velocity_vts")

    def test_grid_study_retries_independently_if_refinement_start_stalls(self):
        from rocket_propulsion.flow_benchmarks.cavity import CavityCase
        from rocket_propulsion.flow_benchmarks.cavity_grid_study import cavity_grid_study
        from rocket_propulsion.flow_benchmarks.cavity_steady import solve_cavity_steady

        selected = solve_cavity_steady(CavityCase(nodes=33, tolerance=1e-8, max_steps=50))

        def solve(case, *, coarse_start=None):
            if case.nodes == 65 and coarse_start is not None:
                raise ConvergenceError("Test refinement start stalled.")
            return solve_cavity_steady(case, coarse_start=coarse_start)

        with patch(
            "rocket_propulsion.flow_benchmarks.cavity_grid_study.solve_cavity_steady",
            side_effect=solve,
        ) as solve_level:
            study = cavity_grid_study(selected)
        self.assertEqual([call.args[0].nodes for call in solve_level.call_args_list], [65, 65, 129])
        self.assertIs(solve_level.call_args_list[0].kwargs["coarse_start"], selected)
        self.assertNotIn("coarse_start", solve_level.call_args_list[1].kwargs)
        self.assertEqual(solve_level.call_args_list[2].kwargs["coarse_start"].case.nodes, 65)
        self.assertTrue(
            all(level.vorticity_residual_inf <= study.residual_tolerance for level in study.levels)
        )

    def test_jensen_grid_study_applies_the_selected_closure_at_every_level(self):
        from rocket_propulsion.flow_benchmarks.cavity_steady import solve_cavity_steady

        with patch(
            "rocket_propulsion.flow_benchmarks.cavity_grid_study.solve_cavity_steady",
            wraps=solve_cavity_steady,
        ) as solve_level:
            data = dispatch_calculation(
                ROUTE,
                {
                    "nodes": 33,
                    "method": "steady-newton",
                    "wall_closure": "jensen",
                    "tolerance": 1e-8,
                    "include_grid_study": True,
                },
            )
        self.assertEqual(data["case"]["wall_closure"], "jensen")
        study = data["grid_study"]
        self.assertEqual(study["wall_closure"], "jensen")
        self.assertEqual(
            [
                (call.args[0].nodes, call.args[0].wall_closure)
                for call in solve_level.call_args_list
            ],
            [(65, "jensen"), (129, "jensen")],
        )
        values = study["center_estimates"]["u_over_lid_speed"]["samples"]
        for actual, expected in zip(values, (-0.20252538, -0.20741648, -0.20869470)):
            self.assertAlmostEqual(actual, expected, places=7)

    def test_linearization_matches_local_residual_including_wall_terms(self):
        import numpy as np
        from scipy import sparse

        from rocket_propulsion.flow_benchmarks.cavity import CavityCase
        from rocket_propulsion.flow_benchmarks.cavity_steady import _SteadyCavity

        rng = np.random.default_rng(34)
        for closure in ("thom", "jensen"):
            with self.subTest(closure=closure):
                case = CavityCase(nodes=33, wall_closure=closure)
                system = _SteadyCavity(case, sparse)
                psi, direction = rng.normal(scale=0.02, size=(2, case.nodes - 2, case.nodes - 2))
                _, u, v = system.residual(psi)
                product = system.jacobian(u, v) @ direction.ravel()
                plus, _, _ = system.residual(psi + direction)
                minus, _, _ = system.residual(psi - direction)
                # The quadratic residual makes this centered derivative exact up to roundoff.
                np.testing.assert_allclose(
                    product, ((plus - minus) / 2).ravel(), rtol=2e-11, atol=1e-8
                )

    def test_matrix_free_linearization_matches_sparse_product_without_mutating_state(self):
        import numpy as np
        from scipy import sparse

        from rocket_propulsion.flow_benchmarks.cavity import CavityCase
        from rocket_propulsion.flow_benchmarks.cavity_steady import _SteadyCavity

        rng = np.random.default_rng(84)
        for nodes in (129, 257):
            for closure in ("thom", "jensen"):
                with self.subTest(nodes=nodes, closure=closure):
                    case = CavityCase(nodes=nodes, reynolds=1000, wall_closure=closure)
                    system = _SteadyCavity(case, sparse)
                    psi = rng.normal(scale=0.02, size=(nodes - 2, nodes - 2))
                    _, u, v = system.residual(psi)
                    omega = system.operator.omega.copy()
                    jacobian = system.jacobian(u, v)
                    matvec = system.jacobian_matvec(u, v)
                    for _ in range(2):
                        vector = rng.normal(size=psi.size)
                        expected = jacobian @ vector
                        actual = matvec(vector)
                        self.assertLessEqual(
                            np.max(np.abs(actual - expected)), 2e-15 * np.max(np.abs(expected))
                        )
                    np.testing.assert_array_equal(system.operator.omega, omega)
                    np.testing.assert_array_equal(system.operator.psi[1:-1, 1:-1], psi)

    def test_fine_grid_converges_at_both_reynolds_limits(self):
        from rocket_propulsion.flow_benchmarks.cavity import CavityCase
        from rocket_propulsion.flow_benchmarks.cavity_steady import solve_cavity_steady

        for reynolds in (25, 400):
            with self.subTest(reynolds=reynolds):
                case = CavityCase(reynolds=reynolds, nodes=129, tolerance=1e-8, max_steps=50)
                result = solve_cavity_steady(case)
                self.assertLessEqual(result.diagnostics.vorticity_residual_inf, case.tolerance)
                self.assertLess(result.diagnostics.poisson_residual_inf, 2e-11)
                self.assertLess(result.diagnostics.interior_divergence_inf, 2e-13)
                self.assertLess(result.diagnostics.steps, case.max_steps)

    def test_steady_budget_failure_reports_method_and_residual(self):
        with self.assertRaises(ConvergenceError) as raised:
            dispatch_calculation(ROUTE, {"nodes": 33, "max_steps": 1, "method": "steady-newton"})
        self.assertEqual(raised.exception.details["method"], "steady-newton")
        self.assertEqual(raised.exception.details["steps"], 1)
        self.assertGreater(
            raised.exception.details["residual"], raised.exception.details["tolerance"]
        )

    def test_converged_reused_correction_needs_no_fresh_factorization(self):
        import numpy as np
        from scipy import sparse
        from scipy.sparse import linalg

        from rocket_propulsion.flow_benchmarks import cavity_steady
        from rocket_propulsion.flow_benchmarks.cavity import CavityCase

        case = CavityCase(nodes=257, tolerance=1e-8)
        psi = np.zeros((1, 1))
        for candidate, expected in ((9e-9, 9e-9), (1.5e-8, 5e-9)):
            with (
                self.subTest(candidate=candidate),
                patch.object(linalg, "splu") as factorize,
                patch.object(cavity_steady, "_SteadyCavity") as build_system,
            ):
                system = build_system.return_value
                system.residual.side_effect = [
                    (np.full_like(psi, value), psi, psi) for value in (1e-4, 2e-8, candidate)
                ]
                system.corrected_residual.return_value = np.full_like(psi, 5e-9)
                factorize.return_value.solve.return_value = psi.ravel()

                result = cavity_steady._solve_grid(case, psi, sparse, linalg)

                self.assertIs(result, system.operator.result.return_value)
                system.operator.result.assert_called_once_with(
                    case, 2, 0, None, expected, method="steady-newton"
                )
                factorize.assert_called_once()

    def test_krylov_trial_assembles_a_jacobian_only_when_a_fresh_factor_is_needed(self):
        import numpy as np
        from scipy import sparse
        from scipy.sparse import linalg

        from rocket_propulsion.flow_benchmarks import cavity_steady
        from rocket_propulsion.flow_benchmarks.cavity import CavityCase

        case = CavityCase(nodes=129, tolerance=1e-5, max_steps=20)
        psi = np.zeros((1, 1))
        jacobian = sparse.eye(1, format="csc")
        for accepted in (True, False):
            with (
                self.subTest(accepted=accepted),
                patch.object(linalg, "splu") as factorize,
                patch.object(linalg, "gmres", return_value=(np.array([0.4]), 1)) as gmres,
                patch.object(cavity_steady, "_SteadyCavity") as build_system,
            ):
                system = build_system.return_value
                system.jacobian.return_value = jacobian
                values = (
                    (4.0, 0.2, 0.15, 0.2, 1e-6)
                    if accepted
                    else (4.0, 0.2, 0.15, 0.2, 0.3, 0.2, 1e-6)
                )
                system.residual.side_effect = [
                    (np.full_like(psi, value), psi, psi) for value in values
                ]
                factorize.return_value.solve.side_effect = np.copy

                result = cavity_steady._solve_grid(case, psi, sparse, linalg)

                self.assertIs(result, system.operator.result.return_value)
                gmres.assert_called_once()
                self.assertEqual(factorize.call_count, 1 if accepted else 2)
                system.jacobian_matvec.assert_called_once()
                self.assertEqual(system.jacobian.call_count, 1 if accepted else 2)
                system.operator.result.assert_called_once_with(
                    case, 2, 0, None, 1e-6, method="steady-newton"
                )

    def test_257_tight_tolerance_matches_residual_of_returned_fields(self):
        import numpy as np

        from rocket_propulsion.flow_benchmarks.cavity import CavityCase
        from rocket_propulsion.flow_benchmarks.cavity_steady import solve_cavity_steady

        case = CavityCase(nodes=257, tolerance=1e-8, max_steps=50)
        result = solve_cavity_steady(case)
        omega = result.vorticity
        inverse_h = case.nodes - 1
        laplacian = (
            np.diff(omega, n=2, axis=0)[:, 1:-1] + np.diff(omega, n=2, axis=1)[1:-1, :]
        ) * inverse_h**2
        omega_x = (omega[1:-1, 2:] - omega[1:-1, :-2]) * (0.5 * inverse_h)
        omega_y = (omega[2:, 1:-1] - omega[:-2, 1:-1]) * (0.5 * inverse_h)
        residual = laplacian / case.reynolds - (
            result.u[1:-1, 1:-1] * omega_x + result.v[1:-1, 1:-1] * omega_y
        )
        recomputed = float(np.max(np.abs(residual)))
        self.assertLessEqual(recomputed, case.tolerance)
        self.assertAlmostEqual(recomputed, result.diagnostics.vorticity_residual_inf, delta=1e-10)
        self.assertLess(result.diagnostics.poisson_residual_inf, 1e-10)
        self.assertLess(result.diagnostics.interior_divergence_inf, 1e-12)
        self.assertLessEqual(result.diagnostics.steps, case.max_steps)
