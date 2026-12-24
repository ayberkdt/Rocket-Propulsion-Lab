"""Numerical verification and observation checks for the KIT water replay."""

from __future__ import annotations

import unittest
from collections import Counter
from copy import deepcopy
from importlib.util import find_spec
from itertools import pairwise
from math import log10, pi, sqrt

from rocket_propulsion.heat_transfer.kit_water_transient import _first_order_response_step
from scripts.coetzee_water_pressure_vv import verify as verify_coetzee_water_pressure
from scripts.haine_water_pressure_vv import verify as verify_haine_water_pressure
from scripts.kit_water_pressure_orientation_vv import _paired_cases
from scripts.kit_water_pressure_vv import (
    _condition_on_outlet,
    _filonenko_wall_viscosity_delta,
    _pressure_band_witness,
    _rig,
)
from scripts.kit_water_rig_vv import _intersection_of_output_bands, _orientation_pairs
from scripts.water_pipe_ulg_vv import (
    ASSUMPTIONS,
    MODELICA_STEEL_CAPACITY_J_M3_K,
    PAPER_STEEL_CAPACITY_J_M3_K,
    PE_FOAM_VOLUMETRIC_CAPACITY_J_M3_K,
    _disperse_water,
    _front_width,
    _outlet_face_temperature,
    _RadialInsulation,
    _solve,
    _wall_sensor_holdouts,
    read_experiment,
)
from validation.kit_water.prescribed_heat import (
    Inputs,
    WaterProperties,
    evaluate_run,
    load_inputs,
    predict,
    run_experiment,
)


class TestThermalResidualDiagnostics(unittest.TestCase):
    @unittest.skipUnless(find_spec("numpy"), "The insulation balance requires NumPy")
    def test_radial_insulation_conserves_transient_and_steady_heat(self) -> None:
        import numpy as np

        layer = _RadialInsulation.build(np, 0.03, 0.043, 0.04, 5.0, PE_FOAM_VOLUMETRIC_CAPACITY_J_M3_K, 4)
        ambient = 295.0
        dt = 2.0
        steel_surface = np.array([330.0, 280.0])
        previous = np.full((4, 2), ambient)
        conductance, effective_ambient, (gain, free) = layer.boundary(np, previous, dt, ambient)
        temperature = free + gain[:, None] * steel_surface
        from_steel = conductance * (steel_surface - effective_ambient)
        to_air = layer.air_link * (temperature[-1] - ambient)
        storage = layer.capacity @ (temperature - previous) / dt
        np.testing.assert_allclose(from_steel - to_air, storage, rtol=1e-10, atol=1e-10)
        self.assertAlmostEqual(float(temperature[-1, 0]), ambient, delta=0.1)
        steady = layer.initial_temperatures(steel_surface, 0.0, ambient)
        conductance, effective_ambient, (gain, free) = layer.boundary(np, steady, dt, ambient)
        np.testing.assert_allclose(free + gain[:, None] * steel_surface, steady, atol=1e-10)
        np.testing.assert_allclose(conductance * (steel_surface - effective_ambient),
                                   (steel_surface - ambient) / layer.total_resistance, atol=1e-10)

    def test_pressure_orientation_pairs_require_one_run_per_nominal_condition(self) -> None:
        top = {"layout": "top", "row": 45, "design_reynolds": 40_000,
               "nominal_inlet_c": 25.0, "nominal_flux_w_m2": 46_000.0}
        bottom = {**top, "layout": "bottom", "row": 39}
        unmatched = {**top, "row": 44, "design_reynolds": 35_000}
        self.assertEqual(_paired_cases([unmatched, bottom, top]), [((40_000, 25.0, 46_000.0), top, bottom)])
        with self.assertRaisesRegex(ValueError, "Duplicate top observation"):
            _paired_cases([top, bottom, {**top, "row": 46}])

    def test_cooled_water_benchmark_covers_the_kit_high_flow_range(self) -> None:
        report = verify_coetzee_water_pressure()
        rows = report["observations"]
        self.assertEqual(Counter(row["figure"] for row in rows), {5: 20, 6: 22})
        for row in rows:
            self.assertLess(row["plotted_lower"], row["experimental_darcy_factor"])
            self.assertGreater(row["plotted_upper"], row["experimental_darcy_factor"])
        # Appendix B gives numerical values for the first point in the upper panel.
        self.assertAlmostEqual(rows[0]["reynolds"], 11_905.37, delta=30.0)
        self.assertAlmostEqual(rows[0]["experimental_darcy_factor"], 0.03090015, delta=1e-5)
        overlap = [row for row in rows if row["in_kit_high_range"]]
        self.assertEqual(Counter(row["figure"] for row in overlap), {5: 2, 6: 2})
        self.assertEqual(report["scores"]["kit_high_range"]["filonenko"]["within_plotted_band"], 4)
        self.assertEqual(report["scores"]["all"]["blasius"]["observations"], 18)

    def test_independent_heated_water_pressure_benchmark(self) -> None:
        report = verify_haine_water_pressure(cells=24)
        self.assertEqual(len(report["runs"]), 26)
        selected = [run for run in report["runs"] if "predictions" in run]
        self.assertEqual([run["run"] for run in selected], [2, 3, 4, 13, 14, 15, 17, 18, 19, 20, 22])
        self.assertAlmostEqual(selected[0]["pressure_drop_pa"], 277.4)
        for run in selected:
            with self.subTest(run=run["run"]):
                result = run["predictions"]["filonenko"]
                self.assertLess(abs(result["momentum_residual_pa"]), 1e-5)
                self.assertLess(abs(result["energy_residual_w"]), 0.01)
                self.assertLess(abs(result["outlet_error_k"]), 0.21)
        self.assertLess(selected[0]["predictions"]["filonenko"]["pressure_error_pa"], 0.0)
        self.assertGreater(selected[-1]["predictions"]["filonenko"]["pressure_error_pa"], 0.0)
        self.assertLess(selected[-1]["predictions"]["filonenko"]["outlet_pressure_pa"], 100_000.0)

    def test_pressure_band_witness_reruns_between_input_samples(self) -> None:
        def evaluate(inlet: float, flow: float, outlet: float) -> dict:
            return {
                "input_offsets_in_expanded_uncertainties": (inlet, flow, outlet),
                "pressure": 1000.0 + 100.0 * flow + 20.0 * flow * flow + inlet - outlet,
            }

        samples = [evaluate(-1.0, -1.0, 1.0), evaluate(0.0, 0.0, 0.0), evaluate(1.0, 1.0, -1.0)]
        witness = _pressure_band_witness(samples, "pressure", 960.0, 1.0, evaluate)
        self.assertIsNotNone(witness)
        assert witness is not None
        offsets = witness["input_offsets_in_expanded_uncertainties"]
        self.assertTrue(all(-1.0 <= offset <= 1.0 for offset in offsets))
        self.assertEqual(witness, evaluate(*offsets))
        self.assertLess(abs(witness["pressure"] - 960.0), 1.0)
        self.assertIsNone(_pressure_band_witness(samples, "pressure", 800.0, 1.0, evaluate))

    def test_wall_viscosity_pressure_accounting_vanishes_at_zero_heat(self) -> None:
        isothermal = _rig(293.15, 0.4, "all", 0.0, 12, "filonenko")
        heated = _rig(293.15, 0.4, "all", 90000.0, 12, "filonenko")
        self.assertAlmostEqual(_filonenko_wall_viscosity_delta(isothermal), 0.0, delta=1e-8)
        self.assertLess(_filonenko_wall_viscosity_delta(heated), 0.0)

    def test_outlet_conditioning_recovers_the_original_power_for_full_and_half_heating(self) -> None:
        for layout in ("all", "top", "bottom"):
            with self.subTest(layout=layout):
                forward = _rig(291.0, 0.32, layout, 65000.0, 12, "filonenko")
                outlet_temperature = forward.downstream_unheated.outlet.temperature_k
                inverse = _condition_on_outlet(291.0, 0.32, outlet_temperature, layout, 12)
                self.assertAlmostEqual(inverse.heat_to_water_w, forward.heat_to_water_w, delta=0.003)
                self.assertAlmostEqual(inverse.downstream_unheated.outlet.temperature_k, outlet_temperature, delta=2e-6)
                self.assertAlmostEqual(inverse.heated_span_pressure_drop_pa, forward.heated_span_pressure_drop_pa, delta=0.002)

    def test_joint_output_agreement_requires_one_shared_input_pair(self) -> None:
        # Both observations can agree in isolation, at opposite ends of the flow range.
        self.assertIsNone(_intersection_of_output_bands([(1.5, 1.0, 0.0), (-1.3, 1.0, 0.0)]))
        shared = _intersection_of_output_bands([(1.8, -1.0, 0.0), (1.3, 0.0, -1.0)])
        assert shared is not None
        flow, inlet = shared
        self.assertGreaterEqual(flow, 0.8)
        self.assertGreaterEqual(inlet, 0.3)
        self.assertLessEqual(flow, 1.0)
        self.assertLessEqual(inlet, 1.0)

    def test_outlet_face_reconstruction_preserves_linear_fields_on_nonuniform_cells(self) -> None:
        centers = (0.25, 1.0, 2.5)
        widths = (0.5, 1.0, 2.0)
        for gradient in (-4.0, 0.0, 3.0):
            with self.subTest(gradient=gradient):
                cell_temperatures = [300.0 + gradient * x for x in centers]
                self.assertAlmostEqual(_outlet_face_temperature(centers, widths, cell_temperatures), 300.0 + gradient * 3.5)
        self.assertEqual(_outlet_face_temperature(centers, widths, (298.0, 302.0, 300.0)), 300.0)

    @unittest.skipUnless(find_spec("scipy"), "Axial dispersion check requires SciPy")
    def test_internal_axial_dispersion_matches_two_cell_balance(self) -> None:
        import numpy as np
        from scipy.linalg import solve_banded

        starting = np.array([20.0, 200.0])
        masses = np.array([2.0, 3.0])
        increment = 1.5
        # Only the intercell face transfers heat. The implicit difference shrinks by this factor.
        expected_difference = 180.0 / (1.0 + increment * (1 / masses[0] + 1 / masses[1]))
        mixed = _disperse_water(np, solve_banded, starting, masses, np.array([0.75]), 5.0, 0.15, 1.5)
        self.assertAlmostEqual(mixed[1] - mixed[0], expected_difference)
        self.assertAlmostEqual(float(masses @ mixed), float(masses @ starting))

    def test_orientation_ratio_uses_sampled_peak_independently_of_crown(self) -> None:
        def run(layout: str, flow: int, crown: int, off_crown: float) -> dict:
            angles = [{"normalized_temperature": {"reference": 1.0, "prediction": 1.0}} for _ in range(12)]
            angles[crown]["normalized_temperature"] = {"reference": 2.0, "prediction": 2.0}
            angles[(crown + 1) % 12]["normalized_temperature"]["reference"] = off_crown
            return {
                "layout": layout, "design_reynolds": flow, "reference_reynolds": flow - 100,
                "nominal_inlet_c": 25, "heater_flux_w_m2": 92000, "angles": angles,
            }

        top = run("top", 5000, 3, 2.4)
        bottom = run("bottom", 5000, 9, 2.1)
        unmatched = run("top", 10000, 3, 2.4)
        pair, = _orientation_pairs([unmatched, bottom, top])
        self.assertEqual(pair["nominal_match"], (5000, 25, 92000))
        self.assertEqual(pair["normalized_hot_axis_top_minus_bottom"], 0.0)
        ratio = pair["max_sampled_normalized_temperature_top_over_bottom"]
        self.assertAlmostEqual(ratio["reference"], 2.4 / 2.1)
        self.assertEqual(ratio["prediction"], 1.0)

    def test_published_high_flow_front_uses_the_measured_thresholds(self) -> None:
        rows = read_experiment("B")
        times = [row[0] for row in rows]
        measured = [row[3] for row in rows]
        width = _front_width(times, measured, measured)
        self.assertIsNotNone(width)
        self.assertAlmostEqual(width, 48.8425, places=4)
        flat = [measured[0]] * len(measured)
        self.assertIsNone(_front_width(times, flat, measured))

    @unittest.skipUnless(find_spec("scipy"), "The transient benchmark requires SciPy")
    def test_ulg_wall_initialization_uses_the_two_pipe_channels_and_conserves_energy(self) -> None:
        missing = read_experiment("A")[:3]
        self.assertTrue(all(row.outlet_pipe_k is None for row in missing))
        with self.assertRaisesRegex(ValueError, "both initial pipe temperatures"):
            _solve(missing, 8, 2.0, True, initialize_from_pipe_readings=True)

        rows = read_experiment("B")[:4]
        self.assertAlmostEqual(rows[0].inlet_pipe_k, 273.15 + 17.8)
        self.assertAlmostEqual(rows[0].outlet_pipe_k, 273.15 + 18.6)
        baseline = _solve(rows, 8, 2.0, True)
        wall_start = _solve(rows, 8, 2.0, True, initialize_from_pipe_readings=True)
        self.assertEqual(wall_start.face_temperature_k[0], baseline.face_temperature_k[0])
        self.assertAlmostEqual(wall_start.inlet_pipe_surface_k[0], rows[0].inlet_pipe_k, places=3)
        self.assertAlmostEqual(wall_start.outlet_pipe_surface_k[0], rows[0].outlet_pipe_k, places=3)
        self.assertGreater(abs(wall_start.face_temperature_k[-1] - baseline.face_temperature_k[-1]), 0.001)
        self.assertLess(wall_start.maximum_energy_residual_j, 1e-3)

    def test_wall_sensor_fit_recovers_held_out_response_without_training_on_it(self) -> None:
        ambient, tau, fraction = 291.15, 1.5, 0.08
        times = [0.0, 0.625, 1.5, 3.0, 6.25, 9.0]
        cases = []
        for name, rise in (("A", 8.0), ("B", 14.0), ("C", 20.0)):
            surface = [ambient + rise * part for part in (0.0, 0.2, 0.6, 1.0, 0.6, 0.4)]
            equilibrium = [ambient + (value - ambient) * (1 - fraction) for value in surface]
            indicated = [ambient]
            for (a, first), (b, last) in pairwise(zip(times, equilibrium, strict=True)):
                indicated.append(_first_order_response_step(indicated[-1], first, last, b - a, tau))
            comparison = {
                "measured_pipe_inlet_k": indicated, "measured_pipe_outlet_k": indicated.copy(),
                "baseline": {f"pipe_{end}": {"predicted_pipe_temperature_k": surface} for end in ("inlet", "outlet")},
            }
            cases.append({"experiment": name, "time_s": times, "pipe_temperature_comparison": comparison})
        folds = _wall_sensor_holdouts(cases, ambient)
        self.assertEqual(len(folds), 6)
        for fold in folds:
            fit = fold["lag_and_mount"]
            self.assertEqual(fit["time_constant_s"], tau)
            self.assertAlmostEqual(fit["mount_conductance_fraction"], fraction)
            self.assertLess(fit["rmse_k"], 1e-6)
        cases[-1]["pipe_temperature_comparison"]["measured_pipe_inlet_k"][-1] += 5.0
        held_out = next(fold for fold in _wall_sensor_holdouts(cases, ambient) if fold["experiment"] == "C")
        self.assertEqual(held_out["training_experiments"], ["A", "B"])
        self.assertAlmostEqual(held_out["lag_and_mount"]["mount_conductance_fraction"], fraction)
        self.assertGreater(held_out["lag_and_mount"]["rmse_k"], 2.0)

    @unittest.skipUnless(find_spec("scipy"), "The transient benchmark requires SciPy")
    def test_ulg_film_and_steel_capacity_scenarios_transfer_heat_conservatively(self) -> None:
        rows = read_experiment("B")[:26]
        baseline = _solve(rows, 8, 2.0, True, steel_capacity_j_m3_k=PAPER_STEEL_CAPACITY_J_M3_K)
        low_capacity = _solve(rows, 8, 2.0, True, steel_capacity_j_m3_k=MODELICA_STEEL_CAPACITY_J_M3_K)
        weak_film = _solve(rows, 8, 2.0, True, film_multiplier=0.8)
        strong_film = _solve(rows, 8, 2.0, True, film_multiplier=1.2)
        developing = _solve(rows, 8, 2.0, True, thermal_entry=True)
        for trace in (low_capacity, weak_film, strong_film, developing):
            self.assertEqual(trace.initial_residence_s, baseline.initial_residence_s)
            self.assertLess(trace.maximum_energy_residual_j, 1e-3)
        self.assertGreater(low_capacity.inlet_pipe_surface_k[6], baseline.inlet_pipe_surface_k[6])
        self.assertGreater(strong_film.inlet_pipe_surface_k[6], baseline.inlet_pipe_surface_k[6])
        self.assertLess(weak_film.inlet_pipe_surface_k[6], baseline.inlet_pipe_surface_k[6])
        self.assertGreater(developing.inlet_pipe_surface_k[6], baseline.inlet_pipe_surface_k[6])

    @unittest.skipUnless(find_spec("scipy"), "The transient benchmark requires SciPy")
    def test_ulg_thickness_changes_water_inventory_at_fixed_outer_diameter(self) -> None:
        rows = read_experiment("B")[:12]
        bore, wall = ASSUMPTIONS["bore_diameter_m"], ASSUMPTIONS["wall_thickness_m"]
        nominal = _solve(rows, 8, 2.0, True)
        for factor in (0.9, 1.1):
            with self.subTest(factor=factor):
                perturbed = _solve(rows, 8, 2.0, True, wall_thickness_m=wall * factor)
                new_bore = bore + 2 * wall * (1 - factor)
                self.assertAlmostEqual(perturbed.initial_residence_s / nominal.initial_residence_s, (new_bore / bore)**2)
                self.assertLess(perturbed.maximum_energy_residual_j, 1e-3)


class TestThermalExperiment(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data, cls.properties, cls.geometry, cls.water, _ = load_inputs()
        cls.report = run_experiment()

    def test_published_coverage_and_geometry(self) -> None:
        self.assertEqual(self.data["source"]["doi"], "10.35097/1421")
        self.assertEqual(self.data["source"]["sheet"], "water_hom. heat flux")
        self.assertEqual(self.data["reported_uncertainty"]["coverage_factor"], 2)
        self.assertEqual([run["row"] for run in self.data["runs"]], list(range(5, 64)))
        self.assertEqual(Counter((run["nominal_inlet_c"], run["nominal_flux_w_m2"]) for run in self.data["runs"]), {
            (17, 46000): 11, (17, 65000): 11, (17, 92000): 9,
            (25, 46000): 9, (25, 65000): 11, (25, 92000): 8,
        })
        self.assertEqual(self.geometry.diameter_m, 0.0171)
        self.assertEqual(self.geometry.pm9_x_from_heat_start_m, 1.12)
        self.assertEqual(self.geometry.pressure_from_heat_start_m, 0.0)
        self.assertEqual(self.geometry.pressure_to_heat_start_m, 1.51)
        self.assertEqual(self.geometry.heated_length_m, 1.51)
        self.assertEqual(self.geometry.azimuth_angles_deg, tuple(range(0, 360, 30)))
        self.assertEqual(self.properties["pressure_pa"], 100000)
        self.assertEqual(list(self.water.temperatures), list(range(285, 361)))

    def test_analytical_constant_property_tube(self) -> None:
        cp, rho, viscosity, conductivity = 4200.0, 1000.0, 1e-3, 0.6
        water = WaterProperties([
            [285.0, 50000, rho, cp, viscosity, conductivity],
            [360.0, 50000 + cp * 75.0, rho, cp, viscosity, conductivity],
        ])
        flow, inlet, heat_flux = 0.2, 290.0, 46000.0
        diameter = self.geometry.diameter_m
        length = self.geometry.heated_length_m
        velocity = 4 * flow / (rho * pi * diameter**2)
        reynolds = rho * velocity * diameter / viscosity
        prandtl = cp * viscosity / conductivity
        friction = 1 / (1.82 * log10(reynolds) - 1.64)**2
        nusselt = (friction / 8 * (reynolds - 1000) * prandtl
                   / (1 + 12.7 * sqrt(friction / 8) * (prandtl**(2 / 3) - 1)))
        gradient = heat_flux * pi * diameter / (flow * cp)

        predicted = predict(self.geometry, water, Inputs(flow, inlet, heat_flux), cells=1)

        self.assertAlmostEqual(predicted.outlet_temperature_k, inlet + gradient * length, places=10)
        bulk_pm9 = inlet + gradient * self.geometry.pm9_x_from_heat_start_m
        self.assertAlmostEqual(predicted.bulk_pm9_k, bulk_pm9, places=10)
        self.assertAlmostEqual(predicted.inner_wall_pm9_k, bulk_pm9 + heat_flux * diameter / (nusselt * conductivity))
        self.assertEqual(predicted.acceleration_pressure_drop_pa, 0.0)
        self.assertAlmostEqual(predicted.pressure_drop_pa, friction * length / diameter * rho * velocity**2 / 2)
        self.assertEqual(predict(self.geometry, water, Inputs(flow, inlet, heat_flux),
                                 cells=1, correct_wall_viscosity=True), predicted)

    def test_energy_pressure_and_observations_in_every_run(self) -> None:
        for source, case in zip(self.data["runs"], self.report["runs"], strict=True):
            with self.subTest(row=source["row"]):
                calc = case["nominal_prediction"]
                h_in = self.water.at_temperature(source["inlet_temperature_k"])[1]
                h_out = self.water.at_temperature(calc["outlet_temperature_k"])[1]
                self.assertAlmostEqual((h_out - h_in) * source["mass_flow_kg_s"], calc["heat_input_w"], places=8)
                self.assertAlmostEqual(calc["pressure_drop_pa"],
                                       calc["friction_pressure_drop_pa"] + calc["acceleration_pressure_drop_pa"])
                self.assertGreater(calc["friction_pressure_drop_pa"], 0)
                self.assertGreater(calc["acceleration_pressure_drop_pa"], 0)
                # This is an integration tolerance. The smallest measured pressure band exceeds 11 Pa.
                self.assertLess(abs(case["pressure_drop_mesh_change_pa"]), 0.01)

                comparisons = case["nominal_comparisons"]
                for output, uncertainty_field in (
                    ("outlet_temperature_k", "outlet_temperature_expanded_uncertainty_k"),
                    ("pressure_drop_pa", "pressure_drop_expanded_uncertainty_pa"),
                ):
                    observed = comparisons[output]
                    uncertainty = source[uncertainty_field]
                    self.assertEqual(observed["reference"], source[output])
                    self.assertEqual(observed["published_expanded_uncertainty"], uncertainty)
                    self.assertAlmostEqual(observed["error_over_published_uncertainty"],
                                           (calc[output] - source[output]) / uncertainty)

                self.assertIsNone(case["input_expanded_uncertainties"]["nominal_heat_flux_w_m2"])
                self.assertTrue(all(value > 0 for value in case["two_input_sensitivity"].values()))
                self.assertEqual(comparisons["inner_wall_mean_pm9_k"]["reference"], source["inner_wall_mean_k"])
                self.assertIsNone(comparisons["inner_wall_mean_pm9_k"]["published_expanded_uncertainty"])
                points = comparisons["wall_azimuth_pm9"]
                self.assertEqual([point["azimuth_deg"] for point in points], list(range(0, 360, 30)))
                for point, theta, u_theta in zip(
                    points, source["wall_theta"], source["wall_theta_expanded_uncertainty"], strict=True,
                ):
                    self.assertEqual(point["x_from_heat_start_m"], 1.12)
                    local_bulk = source["reconstructed_bulk_pm9_k"]
                    expected_wall = local_bulk + theta * (source["inner_wall_mean_k"] - local_bulk)
                    self.assertAlmostEqual(point["inner_wall_temperature_k"]["reference"], expected_wall)
                    self.assertIsNone(point["inner_wall_temperature_k"]["published_expanded_uncertainty"])
                    self.assertEqual(point["inner_wall_temperature_k"]["predicted"], calc["inner_wall_pm9_k"])
                    self.assertEqual(point["normalized_wall_temperature"]["reference"], theta)
                    self.assertEqual(point["normalized_wall_temperature"]["published_expanded_uncertainty"], u_theta)

    def test_nominal_predictions_are_independent_of_target_measurements(self) -> None:
        changed = deepcopy(self.data["runs"][0])
        changed["outlet_temperature_k"] += 2
        changed["pressure_drop_pa"] *= 2
        changed["inner_wall_mean_k"] += 10
        changed["calorimetric_flux_w_m2"] *= 0.95

        replay = evaluate_run(changed, self.geometry, self.water)

        baseline = self.report["runs"][0]
        self.assertEqual(replay["nominal_prediction"], baseline["nominal_prediction"])
        self.assertEqual(replay["wall_viscosity_correction"]["nominal_prediction"],
                         baseline["wall_viscosity_correction"]["nominal_prediction"])
        self.assertNotEqual(replay["nominal_comparisons"], baseline["nominal_comparisons"])
        diagnostic = replay["calorimetric_comparison"]
        self.assertTrue(diagnostic["outlet_temperature_used_in_heat_inference"])
        self.assertNotEqual(diagnostic, baseline["calorimetric_comparison"])
        self.assertNotIn("outlet_temperature_k", diagnostic)

    def test_wall_correction_closes_heat_balance_and_converges(self) -> None:
        for run in self.report["runs"]:
            with self.subTest(row=run["source_workbook_row"]):
                baseline = run["nominal_prediction"]
                correction = run["wall_viscosity_correction"]
                result = correction["nominal_prediction"]
                for key in ("heat_input_w", "bulk_pm9_k", "outlet_temperature_k", "acceleration_pressure_drop_pa"):
                    self.assertEqual(result[key], baseline[key])

                bulk = result["bulk_pm9_k"]
                wall = result["inner_wall_pm9_k"]
                ratio = self.water.at_temperature(bulk)[4] / self.water.at_temperature(wall)[4]
                self.assertAlmostEqual((wall - bulk) * ratio**0.11, baseline["inner_wall_pm9_k"] - bulk, places=8)
                self.assertLess(result["friction_pressure_drop_pa"], baseline["friction_pressure_drop_pa"])
                self.assertLess(abs(correction["nominal_pressure_mesh_change_pa"]), 0.01)

                before = run["nominal_comparisons"]["pressure_drop_pa"]
                after = correction["nominal_comparisons"]["pressure_drop_pa"]
                self.assertEqual(after["reference"], before["reference"])
                self.assertEqual(after["published_expanded_uncertainty"], before["published_expanded_uncertainty"])
                self.assertNotIn("outlet_temperature_k", correction["calorimetric_comparison"])

        self.assertLess(self.report["wall_viscosity_correction"]["pressure_mean_absolute_relative_error_percent"],
                        self.report["pressure_mean_absolute_relative_error_percent"])

    def test_no_property_extrapolation(self) -> None:
        with self.assertRaisesRegex(ValueError, "outside"):
            self.water.at_temperature(284.9)
        with self.assertRaisesRegex(ValueError, "outside"):
            self.water.at_enthalpy(self.water.enthalpies[-1] + 1e-4)


if __name__ == "__main__":
    unittest.main()
