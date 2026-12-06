"""Published centerlines, discrete identities, and isolated CAD/API contracts."""

import importlib.util
import json
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from rocket_propulsion.api.routes import calculation_metadata, dispatch_calculation
from rocket_propulsion.core.errors import ConvergenceError, FeatureUnavailableError, InputError
from rocket_propulsion.flow_benchmarks.cavity_exchange import (
    CavityOutline,
    cavity_dxf,
    cavity_vti,
    read_cavity_dxf,
)

ROUTE = "/api/v1/verification/cavity"
HAS_NUMPY = importlib.util.find_spec("numpy") is not None
HAS_SCIPY = importlib.util.find_spec("scipy") is not None


class CavityCadTests(unittest.TestCase):
    def test_dxf_round_trip_preserves_meters_and_translation(self):
        outline = CavityOutline(1.25, -0.75, 0.125)
        self.assertEqual(read_cavity_dxf(cavity_dxf(outline)), outline)
        meters = cavity_dxf(CavityOutline(1250.0, -750.0, 100.0))
        millimeters = meters.replace("$INSUNITS\n70\n6\n", "$INSUNITS\n70\n4\n")
        metric = read_cavity_dxf(millimeters)
        self.assertEqual(metric.x_min_m, 1.25)
        self.assertEqual(metric.y_min_m, -0.75)
        self.assertAlmostEqual(metric.side_m, 0.1)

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


@unittest.skipUnless(HAS_NUMPY, "optional cavity-cfd extra is not installed")
class CavityVerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from rocket_propulsion.flow_benchmarks.cavity import CavityCase, solve_cavity

        cls.coarse = solve_cavity(CavityCase(nodes=33))
        cls.fine = solve_cavity(CavityCase(nodes=65))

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
        data = {item.attrib["Name"]: item for item in image.findall(".//DataArray")}
        vectors = [float(v) for v in data["velocity_over_lid_speed"].text.split()]
        self.assertEqual(len(vectors), n * n * 3)
        last_row_mid = 3 * ((n - 1) * n + n // 2)
        self.assertEqual(vectors[last_row_mid : last_row_mid + 3], [1, 0, 0])
        mask = data["vorticity_defined"].text.split()
        self.assertEqual(len(mask), n * n)
        self.assertEqual(
            [i for i, value in enumerate(mask) if value == "0"], [0, n - 1, n * (n - 1), n * n - 1]
        )

    def test_real_api_includes_only_requested_fields_and_matches_imported_outline(self):
        outline = CavityOutline(1.25, -0.5, 0.125)
        result = dispatch_calculation(
            ROUTE,
            {
                "nodes": 33,
                "dxf": cavity_dxf(outline),
                "include_field": True,
                "include_vti": True,
            },
        )
        self.assertEqual(len(result["velocity_over_lid_speed"]["u"]), 33)
        self.assertEqual(read_cavity_dxf(result["dxf"]), outline)
        self.assertIn("ImageData", result["vti"])
        json.dumps(result, allow_nan=False)
        self.assertIn("GHIA-GHIA-SHIN-1982", calculation_metadata(ROUTE)["references"])
        with patch(
            "rocket_propulsion.flow_benchmarks.cavity.solve_cavity", return_value=self.coarse
        ):
            compact = dispatch_calculation(ROUTE, {"nodes": 33})
        self.assertNotIn("velocity_over_lid_speed", compact)
        self.assertNotIn("vti", compact)
        self.assertEqual(compact["diagnostics"]["method"], "pseudo-time")


@unittest.skipUnless(HAS_NUMPY and HAS_SCIPY, "optional steady solver is not installed")
class SteadyCavityTests(unittest.TestCase):
    def test_linearization_matches_local_residual_including_wall_terms(self):
        import numpy as np
        from scipy import sparse

        from rocket_propulsion.flow_benchmarks.cavity import CavityCase
        from rocket_propulsion.flow_benchmarks.cavity_steady import _SteadyCavity

        case = CavityCase(nodes=33)
        system = _SteadyCavity(case, sparse)
        rng = np.random.default_rng(34)
        psi, direction = rng.normal(scale=0.02, size=(2, case.nodes - 2, case.nodes - 2))
        _, u, v = system.residual(psi)
        product = system.jacobian(u, v) @ direction.ravel()
        plus, _, _ = system.residual(psi + direction)
        minus, _, _ = system.residual(psi - direction)
        # The residual is quadratic, so this centered difference gives its
        # exact directional derivative up to floating-point roundoff.
        np.testing.assert_allclose(product, ((plus - minus) / 2).ravel(), rtol=2e-11, atol=1e-8)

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
