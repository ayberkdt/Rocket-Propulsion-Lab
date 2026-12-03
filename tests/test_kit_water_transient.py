"""Energy conservation, temporal boundaries and steady limits for the KIT replay."""

from __future__ import annotations

import json
import unittest
from importlib.util import find_spec
from itertools import pairwise
from math import exp, log, log1p, pi, sqrt

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.errors import InputError
from rocket_propulsion.heat_transfer.kit_heater import KITElectricalHeater, kit_heater_geometry
from rocket_propulsion.heat_transfer.kit_water_rig import (
    kit_heater_fluxes,
    kit_water_geometry,
    solve_kit_water_rig,
)
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientStage,
    _axial_dispersion_links,
    _film,
    _grid,
    _mean_system,
    _separator_response,
    _translate_enthalpy,
    _wall_bands,
    solve_kit_water_transient,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar

ENDPOINT = "/api/v1/kit-water-transient"


@unittest.skipUnless(find_spec("scipy"), "KIT transient requires SciPy")
class KitWaterTransientTests(unittest.TestCase):
    def test_entrance_film_preserves_analytic_axial_integral_on_each_mesh(self) -> None:
        import numpy as np

        rig = kit_water_geometry()
        diameter = rig.inner_diameter_m
        length = rig.effective_heated_length_m
        isobar = wall_fluid_isobar("water", 150000.0)
        density = isobar.at_temperature(293.15).density_kg_m3
        for axial_cells in (12, 36, 144):
            with self.subTest(axial_cells=axial_cells):
                grid = _grid(
                    np, axial_cells, 4, density, diameter=diameter, thickness=rig.wall_thickness_m,
                    span=rig.nickel_length_m, heated_start=rig.heating_start_m, heated_length=length,
                    wall_volumetric_capacity=4e6,
                )
                temperatures = np.full(len(grid.dx), 293.15)
                coefficients, _, _ = _film(np, grid, isobar, temperatures, temperatures, 0.15)
                fully_developed = coefficients[0]
                factors = coefficients / fully_developed
                self.assertAlmostEqual(float(grid.dx[grid.heated] @ factors[grid.heated]),
                                       length * (1.0 + (diameter / length) ** (2.0 / 3.0)), places=12)
                np.testing.assert_allclose(factors[~grid.heated], 1.0, rtol=0.0, atol=1e-14)
                onset = np.flatnonzero(grid.heated)[0]
                self.assertLessEqual(grid.dx[onset], diameter + 1e-12)
                self.assertAlmostEqual(float(factors[onset]),
                                       1.0 + (diameter / grid.dx[onset]) ** (2.0 / 3.0), places=12)

    def test_film_flow_response_preserves_instantaneous_hydraulic_driver(self) -> None:
        stages = [
            {"time_s": t, "inlet_temperature_k": 291.0, "mass_flow_kg_s": flow, "heater_powers_w": [0.0] * 6}
            for t, flow in ((0.0, 0.12), (0.5, 0.22))
        ]
        controls = {"duration_s": 1.5, "sample_interval_s": 0.5, "time_step_s": 0.125,
                    "axial_cells": 8, "radial_cells": 2, "harmonics": 8, "stages": stages}
        tau = 0.65
        with self.assertRaises(InputError) as invalid:
            dispatch_calculation(ENDPOINT, {**controls, "film_flow_time_constant_s": -tau})
        self.assertEqual(invalid.exception.field, "film_flow_time_constant_s")
        for interpolation in ("hold", "linear"):
            with self.subTest(interpolation=interpolation):
                payload = {**controls, "mass_flow_interpolation": interpolation}
                baseline = dispatch_calculation(ENDPOINT, payload)
                response = dispatch_calculation(ENDPOINT, {**payload, "film_flow_time_constant_s": tau})
                stage_end = response["frames"][1]
                expected_end = 0.12 if interpolation == "hold" else 0.22 - 0.2 * tau * (1.0 - exp(-0.5 / tau))
                self.assertAlmostEqual(stage_end["film_equivalent_flow_kg_s"], expected_end, places=12)
                for reference, frame in zip(baseline["frames"], response["frames"], strict=True):
                    self.assertAlmostEqual(frame["nickel_span_pressure_drop_pa"],
                                           reference["nickel_span_pressure_drop_pa"], places=7)
                self.assertAlmostEqual(response["frames"][-1]["film_equivalent_flow_kg_s"],
                                       0.22 + (expected_end - 0.22) * exp(-1.0 / tau), places=12)

    def test_pressure_laws_and_tap_reduction_match_the_steady_isothermal_limit(self) -> None:
        adapter = {"tap_bore_diameter_m": 0.022, "straight_length_m": 0.12, "absolute_roughness_m": 4e-5}
        taps = {"upstream_adapter": adapter, "downstream_adapter": adapter}
        common = {"inlet_temperature_k": 293.15, "mass_flow_kg_s": 0.32, "pressure_taps": taps}
        pressure = {}
        for law, roughness in (("filonenko", 0.0), ("blasius", 0.0), ("colebrook", 0.0), ("colebrook", 1.5e-6)):
            with self.subTest(law=law, roughness=roughness):
                controls = {**common, "pressure_friction_model": law, "nickel_absolute_roughness_m": roughness}
                steady = dispatch_calculation("/api/v1/kit-water-rig", {**controls, "heater_flux_w_m2": 0.0})
                transient = dispatch_calculation(ENDPOINT, {
                    **controls, "duration_s": 0.5, "time_step_s": 0.25, "power_on_time_s": 0.0,
                    "heater_flux_w_m2": 0.0, "axial_cells": 8, "harmonics": 8,
                })
                point = transient["frames"][0]
                for field in ("heated_span_pressure_drop_pa", "nickel_span_pressure_drop_pa"):
                    self.assertAlmostEqual(point[field], steady[field], delta=0.10)
                reduction = point["pressure_reduction"]
                self.assertAlmostEqual(reduction["predicted_reduced_tap_differential_pa"],
                                       steady["pressure_reduction"]["predicted_reduced_tap_differential_pa"], delta=0.10)
                raw = point["pressure_taps"]["predicted_raw_differential_pa"]
                self.assertAlmostEqual(
                    raw - reduction["nickel_straight_subtraction_pa"] - reduction["stainless_straight_subtraction_pa"],
                    reduction["predicted_reduced_tap_differential_pa"], places=11,
                )
                pressure[(law, roughness)] = point["heated_span_pressure_drop_pa"]
        self.assertGreater(pressure[("colebrook", 1.5e-6)], pressure[("colebrook", 0.0)])
        with self.assertRaises(InputError) as invalid:
            dispatch_calculation(ENDPOINT, {**common, "nickel_absolute_roughness_m": 1.5e-6})
        self.assertEqual(invalid.exception.field, "nickel_absolute_roughness_m")

    def test_remap_translates_an_enthalpy_front_and_conserves_water_energy(self) -> None:
        import numpy as np

        inventories = np.ones(4)
        faces = np.arange(5, dtype=float)
        values = np.array([10.0, 20.0, 30.0, 40.0])
        shifted, exported = _translate_enthalpy(np, inventories, faces, values, 0.0, 1.0)
        np.testing.assert_allclose(shifted, [0.0, 10.0, 20.0, 30.0], atol=1e-12)
        self.assertAlmostEqual(exported, 40.0)
        front = np.array([0.0, 0.0, 10.0, 10.0])
        shifted, exported = _translate_enthalpy(np, inventories, faces, front, 0.0, 0.5)
        np.testing.assert_allclose(shifted, [0.0, 0.0, 5.0, 10.0], atol=1e-12)
        self.assertAlmostEqual(exported, 5.0)

    def test_outflow_parcels_integrate_to_the_same_remap_export(self) -> None:
        import numpy as np

        masses = np.array([1.0, 1.0, 1.0])
        faces = np.arange(4, dtype=float)
        values = np.array([300.0, 310.0, 320.0])
        for travel, expected_face in ((1.5, 310.0), (3.25, 290.0)):
            with self.subTest(travel=travel):
                outgoing = []
                shifted, exported = _translate_enthalpy(np, masses, faces, values, 290.0, travel, outgoing=outgoing)
                self.assertAlmostEqual(sum(parcel.mass_kg for parcel in outgoing), travel)
                self.assertEqual(outgoing[-1].end_enthalpy_j_kg, expected_face)
                integrated = sum(parcel.mass_kg * (
                    (parcel.start_enthalpy_j_kg + parcel.end_enthalpy_j_kg) / 2.0 - 290.0
                ) for parcel in outgoing)
                self.assertAlmostEqual(integrated, exported)
                self.assertAlmostEqual(float(masses @ shifted) + integrated, float(masses @ values))

    def test_superbee_remap_conserves_and_bounds_nonuniform_cell_inventories(self) -> None:
        import numpy as np

        mass = np.array([0.03, 0.11, 0.05, 0.20, 0.08, 0.025])
        faces = np.r_[0.0, np.cumsum(mass)]
        for values in (np.array([290., 290., 294., 299., 300., 300.]),
                       np.array([300., 294., 298., 294., 293., 290.])):
            for travel in (0.013, 0.082, 0.230, 0.625):
                with self.subTest(values=values.tolist(), travel=travel):
                    outgoing = []
                    shifted, export = _translate_enthalpy(
                        np, mass, faces, values, 290.0, travel, outgoing=outgoing, superbee=True,
                    )
                    self.assertGreaterEqual(float(min(shifted)), 290.0 - 1e-10)
                    self.assertLessEqual(float(max(shifted)), 300.0 + 1e-10)
                    self.assertAlmostEqual(float(mass @ (shifted - values)) + export, 0.0, places=12)
                    parcel_export = sum(parcel.mass_kg * (
                        (parcel.start_enthalpy_j_kg + parcel.end_enthalpy_j_kg) / 2.0 - 290.0
                    ) for parcel in outgoing)
                    self.assertAlmostEqual(parcel_export, export, places=12)

    def test_axial_water_dispersion_matches_the_closed_two_cell_implicit_balance(self) -> None:
        import numpy as np
        from scipy.linalg import solve_banded

        grid = _grid(np, 2, 2, 998.0, diameter=0.0171, thickness=0.00125, span=1.0, heated_start=0.0,
                     heated_length=1.0, wall_volumetric_capacity=8890.0 * 456.0, thermal_entry=False)
        dt, diffusivity = 0.5, 0.06
        links = _axial_dispersion_links(np, grid, diffusivity)
        zero_film = np.zeros(2)
        bands = _wall_bands(np, grid, np.full(2, 75.0), dt, zero_film)
        state = np.full(2 * grid.order, 290.0)
        state[grid.bulk_nodes] = 291.0, 310.0
        bulk = state[grid.bulk_nodes]
        cp, offsets = np.array([4030.0, 4210.0]), np.array([-70.0, 110.0])
        enthalpy = cp * bulk + offsets
        matrix, rhs = _mean_system(np, grid, state, enthalpy, bulk, enthalpy, cp, zero_film, bands, dt,
                                   0.0, 0.0, zero_film, 290.0, axial_dispersion_links=links)
        updated = solve_banded((grid.order, grid.order), matrix, rhs)[grid.bulk_nodes] * cp + offsets
        exact_difference = (enthalpy[1] - enthalpy[0]) / (1 + 2 * diffusivity * dt / 0.5**2)
        self.assertAlmostEqual(updated[1] - updated[0], exact_difference, delta=1e-8)
        self.assertAlmostEqual(float(grid.mass @ updated), float(grid.mass @ enthalpy), delta=1e-8)

    def test_remap_preserves_energy_with_heater_storage_on_the_nonuniform_kit_mesh(self) -> None:
        result = dispatch_calculation(ENDPOINT, {
            "duration_s": 8.0, "power_on_time_s": 1.0, "time_step_s": 0.2, "sample_interval_s": 1.0,
            "heater_input_mode": "electrical", "heater_contact_resistance_m2_k_w": 3.2258e-5,
            "advection_scheme": "limited_remap", "axial_cells": 14, "harmonics": 12,
        })
        self.assertEqual(result["advection_scheme"], "limited_remap")
        self.assertGreater(result["frames"][-1]["outlet_temperature_k"], result["frames"][0]["outlet_temperature_k"])
        self.assertLess(result["largest_absolute_energy_residual_j"], 1e-5)

    def test_isolated_electrical_body_matches_analytic_discrete_storage_and_loss(self) -> None:
        start = KITTransientStage(0, 291.0, 0.12, (65000.0, 0, 0, 0, 0, 0))
        run = solve_kit_water_transient(
            [start], duration_s=4, time_step_s=0.25, axial_cells=9, harmonics=8, ambient_temperature_k=291.0,
            electrical_heater=KITElectricalHeater(1e8, ambient_conductance_per_sector_w_k=5.0, capacity_per_sector_j_k=200),
        )
        final = run.frames[-1]
        heater = final.electrical_heaters
        assert heater is not None
        expected = 291 + final.heater_power_w / 5.0 * (1.0 - (1.0 + 5.0 * 0.25 / 200.0) ** -16)
        self.assertAlmostEqual(heater.sector_temperatures_k[0], expected, places=7)
        self.assertAlmostEqual(heater.axial_piece_temperatures_k[0][0], expected, places=7)
        self.assertAlmostEqual(heater.axial_piece_temperatures_k[1][0], expected, places=7)
        self.assertAlmostEqual(final.outlet_temperature_k, 291.0, places=7)
        self.assertLess(run.largest_absolute_energy_residual_j, 1e-6)

    def test_separator_conduction_matches_an_isolated_analytic_heater_ring(self) -> None:
        start = KITTransientStage(0, 291.0, 0.12, (65000.0, 0, 0, 65000.0, 0, 0))
        capacity, conductance, step = 200.0, 7.5, 0.25
        run = solve_kit_water_transient(
            (start,), duration_s=4, time_step_s=step, axial_cells=9, harmonics=8,
            electrical_heater=KITElectricalHeater(
                1e8, capacity_per_sector_j_k=capacity, separator_conductance_w_k=conductance,
            ),
        )
        final = run.frames[-1]
        heater = final.electrical_heaters
        assert heater is not None and heater.separator_heat_flow_by_interface_w is not None
        per_heated_sector = final.heater_power_w / 2.0
        expected = per_heated_sector / (3.0 * conductance) * (1.0 - (1.0 + 3.0 * conductance * step / capacity) ** -16)
        self.assertAlmostEqual(heater.sector_temperatures_k[0] - heater.sector_temperatures_k[1], expected, delta=1e-7)
        self.assertAlmostEqual(heater.sector_temperatures_k[1], heater.sector_temperatures_k[-1], delta=1e-8)
        edge_power = conductance * expected
        for actual, reference in zip(heater.separator_heat_flow_by_interface_w,
                                     (edge_power, 0.0, -edge_power, edge_power, 0.0, -edge_power), strict=True):
            self.assertAlmostEqual(actual, reference, delta=1e-6)
        self.assertAlmostEqual(heater.stored_heater_energy_j, final.heater_energy_j, delta=1e-6)
        self.assertLess(run.largest_absolute_energy_residual_j, 1e-6)

    def test_separator_storage_matches_plane_wall_diffusion_and_face_balance(self) -> None:
        import numpy as np

        conductance, capacity, dt = 7.66, 302.3, 0.1
        previous = np.zeros(8)
        for step in range(1, 301):
            history, response, face = _separator_response(np, previous, conductance, capacity / 8.0, dt)
            plate = history + response[:, 0]
            source = face * (1.0 - plate[0])
            receiver = face * plate[-1]
            stored = (capacity / 8.0) * float(np.sum(plate - previous))
            self.assertAlmostEqual(stored, dt * (source - receiver), delta=1e-10)
            if step in (50, 100, 300):
                time = step * dt
                modes = [(n, exp(-(pi * n)**2 * conductance * time / capacity)) for n in range(1, 12)]
                exact_receiver = 1.0 + 2.0 * sum((-1)**n * decay for n, decay in modes)
                exact_storage = 0.5 - (2.0 / pi**2) * sum((1.0 - (-1)**n) * decay / n**2 for n, decay in modes)
                self.assertAlmostEqual(receiver / conductance, exact_receiver, delta=0.025)
                self.assertAlmostEqual(float(np.mean(plate)), exact_storage, delta=0.015)
            previous = plate

    def test_independent_axial_piece_power_matches_the_insulated_body_energy(self) -> None:
        powers = ((100.0, 0.0, 0.0, 0.0, 0.0, 0.0), (0.0,) * 6)
        stage = KITTransientStage(0.0, 291.0, 0.12, heater_powers_by_piece_w=powers)
        run = solve_kit_water_transient([stage], duration_s=2.0, time_step_s=0.25, sample_interval_s=1.0,
                                        axial_cells=8, harmonics=8,
                                        electrical_heater=KITElectricalHeater(1e12, capacity_per_sector_j_k=400.0))
        last = run.frames[-1]
        assert last.electrical_heaters is not None
        heater = last.electrical_heaters
        self.assertEqual(heater.commanded_power_by_piece_w, powers)
        self.assertAlmostEqual(heater.axial_piece_temperatures_k[0][0], 292.0, places=9)
        self.assertAlmostEqual(heater.axial_piece_temperatures_k[1][0], 291.0, places=9)
        self.assertAlmostEqual(last.heater_energy_j, 200.0)
        self.assertAlmostEqual(heater.stored_heater_energy_j, 200.0, delta=1e-7)
        self.assertLess(run.largest_absolute_energy_residual_j, 1e-6)
        with self.assertRaisesRegex(InputError, "require the electrical heater"):
            solve_kit_water_transient([stage], duration_s=1.0)

    def test_axial_heater_link_recovers_two_body_energy_balance(self) -> None:
        powers = [[100.0, 0.0, 0.0, 0.0, 0.0, 0.0], [0.0] * 6]
        duration, step, piece_capacity, conductance = 2.0, 0.25, 200.0, 20.0
        payload = {
            "duration_s": duration, "time_step_s": step, "sample_interval_s": 1.0,
            "axial_cells": 8, "harmonics": 8, "heater_input_mode": "electrical",
            "heater_contact_resistance_m2_k_w": 1e12, "heater_capacity_per_sector_j_k": 2.0 * piece_capacity,
            "heater_axial_conductance_w_k": conductance,
            "stages": [{"time_s": 0.0, "inlet_temperature_k": 291.0, "mass_flow_kg_s": 0.12,
                        "heater_powers_by_piece_w": powers}],
        }
        response = dispatch_calculation(ENDPOINT, payload)
        last = response["frames"][-1]["electrical_heaters"]
        mean = 291.0 + 100.0 * duration / (2.0 * piece_capacity)
        decay = (1.0 + 2.0 * conductance * step / piece_capacity) ** (-duration / step)
        difference = 100.0 * (1.0 - decay) / (2.0 * conductance)
        self.assertAlmostEqual(last["axial_piece_temperatures_k"][0][0], mean + difference / 2.0, places=8)
        self.assertAlmostEqual(last["axial_piece_temperatures_k"][1][0], mean - difference / 2.0, places=8)
        self.assertAlmostEqual(last["axial_heat_flow_by_sector_w"][0], conductance * difference, places=8)
        self.assertAlmostEqual(last["stored_heater_energy_j"], 200.0, delta=1e-7)
        self.assertLess(response["largest_absolute_energy_residual_j"], 1e-6)
        with self.assertRaisesRegex(InputError, "axial conductance must be nonnegative"):
            dispatch_calculation(ENDPOINT, payload | {"heater_axial_conductance_w_k": -1.0})
        with self.assertRaisesRegex(InputError, "require the electrical input mode"):
            dispatch_calculation(ENDPOINT, payload | {"heater_input_mode": "nickel_heat"})

    def test_resolved_heater_matches_the_insulated_rod_diffusion_modes(self) -> None:
        import numpy as np

        cells_per_piece, duration, dt, conductivity = 4, 80.0, 10.0, 172.0
        result = dispatch_calculation(ENDPOINT, {
            "duration_s": duration, "time_step_s": dt, "sample_interval_s": duration, "axial_cells": 12, "harmonics": 8,
            "heater_input_mode": "electrical", "heater_contact_resistance_m2_k_w": 1e12,
            "heater_axial_cells_per_piece": cells_per_piece, "heater_axial_conductance_w_k": 1e10,
            "heater_aluminum_conductivity_w_m_k": conductivity,
            "initial_temperature_profiles": {"heater_by_piece_k": [[330.0] * 6, [300.0] * 6]},
            "stages": [{"time_s": 0.0, "inlet_temperature_k": 315.0, "mass_flow_kg_s": 0.12, "heater_powers_w": [0.0] * 6}],
        })
        centers = result["heater_axial_cell_centers_m"]
        dx = result["electrical_heater_geometry"]["piece_length_m"] / cells_per_piece
        self.assertEqual(len(centers), 2 * cells_per_piece)
        np.testing.assert_allclose(np.diff(centers), dx)
        area = result["electrical_heater_geometry"]["aluminum_body_cross_section_m2"]
        link = conductivity * area / dx
        capacity = result["heater_capacity_per_sector_j_k"] / (2 * cells_per_piece)
        cells = 2 * cells_per_piece
        modes = np.arange(1, cells)
        wave_numbers = pi * modes / cells
        basis = np.cos(wave_numbers[:, None] * (np.arange(cells) + 0.5))
        starting_profile = np.repeat((330.0, 300.0), cells_per_piece)
        amplitudes = (2.0 / cells) * (basis @ (starting_profile - 315.0))
        decay = (1.0 + dt * link / capacity * 4.0 * np.sin(wave_numbers / 2.0)**2) ** (-duration / dt)
        analytic = 315.0 + (amplitudes * decay) @ basis
        last = result["frames"][-1]["electrical_heaters"]
        actual = np.array(last["axial_cell_temperatures_k"])
        np.testing.assert_allclose(actual[:, 0], analytic, atol=2e-7, rtol=0.0)
        np.testing.assert_allclose(actual.mean(axis=0), 315.0, atol=2e-8, rtol=0.0)
        np.testing.assert_allclose(last["axial_piece_temperatures_k"], actual.reshape(2, cells_per_piece, 6).mean(axis=1))
        self.assertGreater(actual[0, 0] - actual[cells_per_piece - 1, 0], 2.0)
        self.assertLess(result["largest_absolute_energy_residual_j"], 1e-6)

    def test_warm_start_releases_initial_heat_without_electrical_power(self) -> None:
        length = 2.233
        profiles = {
            "water_axial": [[0.0, 291.0], [length, 306.0]],
            "nickel_axial": [[0.0, 309.0], [length, 325.0]],
            "heater_by_piece_k": [[335.0, 330.0, 325.0, 320.0, 315.0, 312.0], [327.0] * 6],
        }
        payload = {
            "duration_s": 4.0, "time_step_s": 0.25, "axial_cells": 8, "harmonics": 8,
            "heater_input_mode": "electrical", "heater_contact_resistance_m2_k_w": 3.2258e-5,
            "heater_axial_conductance_w_k": 0.2, "heater_separator_conductance_w_k": 7.0,
            "heater_separator_heat_capacity_j_k": 300.0, "initial_temperature_profiles": profiles,
            "stages": [{"time_s": 0.0, "inlet_temperature_k": 291.0, "mass_flow_kg_s": 0.12, "heater_powers_w": [0.0] * 6}],
        }
        for advection in ("implicit_upwind", "limited_remap", "superbee_remap"):
            with self.subTest(advection=advection):
                result = dispatch_calculation(ENDPOINT, payload | {"advection_scheme": advection})
                start, end = result["frames"][0], result["frames"][-1]
                heater = start["electrical_heaters"]
                x = result["geometry"]["wall_planes"][8]["from_nickel_inlet_m"]
                self.assertAlmostEqual(start["planes"][8]["bulk_temperature_k"], 291.0 + 15.0 * x / length)
                self.assertAlmostEqual(start["planes"][8]["junction_temperature_k"][0], 309.0 + 16.0 * x / length)
                self.assertEqual(heater["axial_piece_temperatures_k"], profiles["heater_by_piece_k"])
                self.assertAlmostEqual(heater["axial_heat_flow_by_sector_w"][0], 0.2 * (335.0 - 327.0))
                self.assertAlmostEqual(heater["separator_heat_flow_by_interface_w"][0], 3.5 * (335.0 - 330.0))
                for stored in (start["stored_fluid_energy_j"], start["stored_wall_energy_j"],
                               heater["stored_heater_energy_j"], heater["stored_separator_energy_j"]):
                    self.assertEqual(stored, 0.0)
                self.assertEqual(end["heater_energy_j"], 0.0)
                self.assertGreater(end["flow_enthalpy_gain_j"], 0.0)
                self.assertLess(end["electrical_heaters"]["stored_heater_energy_j"], 0.0)
                self.assertLess(result["largest_absolute_energy_residual_j"], 1e-5)
        invalid = (
            ({"water_axial": [[0.4, 305.0], [0.4, 303.0]]}, "increasing"),
            ({"nickel_axial": [[3.0, 320.0]]}, "inside the nickel tube"),
            ({"heater_by_piece_k": [[321.0] * 5, [320.0] * 6]}, "two rows of six"),
        )
        for settings, message in invalid:
            with self.subTest(settings=settings), self.assertRaisesRegex(InputError, message):
                dispatch_calculation(ENDPOINT, payload | {"initial_temperature_profiles": settings})

    def test_bare_heater_geometry_recovers_linear_convection(self) -> None:
        h = 12.0
        area_per_sector = pi * 0.090 * 1.510 / 6.0
        props = {
            "duration_s": 2.0, "time_step_s": 0.25, "axial_cells": 8, "harmonics": 8,
            "ambient_temperature_k": 285.0, "heater_input_mode": "electrical", "heater_axial_cells_per_piece": 2,
            "heater_contact_resistance_m2_k_w": 3.2258e-5, "heater_separator_conductance_w_k": 7.0,
            "stages": [{"time_s": 0.0, "inlet_temperature_k": 291.0, "mass_flow_kg_s": 0.12,
                        "heater_powers_w": [500.0, 0.0, 0.0, 0.0, 0.0, 0.0]}],
        }
        convection = dispatch_calculation(ENDPOINT, props | {"heater_exterior": {"heat_transfer_coefficient_w_m2_k": h}})
        lumped = dispatch_calculation(ENDPOINT, props | {"heater_ambient_conductance_per_sector_w_k": area_per_sector * h})
        for actual, expected in zip(convection["frames"], lumped["frames"], strict=True):
            self.assertAlmostEqual(actual["outlet_temperature_k"], expected["outlet_temperature_k"], places=9)
            self.assertAlmostEqual(actual["ambient_heat_loss_j"], expected["ambient_heat_loss_j"], places=8)
            heater = actual["electrical_heaters"]
            self.assertEqual(heater["exterior_surface_temperatures_k"], heater["axial_cell_temperatures_k"])
        self.assertLess(convection["largest_absolute_energy_residual_j"], 1e-6)
        with self.assertRaisesRegex(InputError, "lumped heater ambient conductance"):
            dispatch_calculation(ENDPOINT, props | {
                "heater_exterior": {"heat_transfer_coefficient_w_m2_k": h}, "heater_ambient_conductance_per_sector_w_k": 1.0,
            })

    def test_radial_aluminum_and_pad_resistances_conduct_in_series(self) -> None:
        import numpy as np

        pad_resistance = 3.2258e-5
        controls = {
            "duration_s": 2.0, "time_step_s": 0.25, "axial_cells": 8, "harmonics": 8,
            "heater_input_mode": "electrical",
            "initial_temperature_profiles": {"heater_by_piece_k": [[325.0, 286.0] + [291.0] * 4, [291.0] * 6]},
            "stages": [{"time_s": 0.0, "inlet_temperature_k": 291.0, "mass_flow_kg_s": 0.12, "heater_powers_w": [0.0] * 6}],
        }
        radial = dispatch_calculation(ENDPOINT, controls | {
            "heater_contact_resistance_m2_k_w": pad_resistance, "heater_radial_model": "quasi_steady",
        })
        resistance = radial["heater_radial_resistance"]
        self.assertAlmostEqual(resistance["source_radius_m"], 0.0426754050705067, places=14)
        self.assertAlmostEqual(resistance["to_bore_k_w"], 0.011181898473971802, places=14)
        self.assertAlmostEqual(resistance["to_outer_surface_k_w"], 0.0008012419121354943, places=14)
        area = radial["electrical_heater_geometry"]["nominal_contact_area_per_sector_m2"] / 2.0
        equivalent = dispatch_calculation(ENDPOINT, controls | {
            "heater_contact_resistance_m2_k_w": pad_resistance + 0.011181898473971802 * area,
        })
        for actual, expected in zip(radial["frames"], equivalent["frames"], strict=True):
            self.assertAlmostEqual(actual["outlet_temperature_k"], expected["outlet_temperature_k"], places=10)
            heater = actual["electrical_heaters"]
            heat = np.array(heater["contact_power_by_piece_w"])
            source = np.array(heater["axial_piece_temperatures_k"])
            bore = np.array(heater["aluminum_bore_temperatures_k"])
            np.testing.assert_allclose(heat, expected["electrical_heaters"]["contact_power_by_piece_w"], atol=1e-9)
            np.testing.assert_allclose(source - bore, 0.011181898473971802 * heat, atol=1e-10, rtol=0.0)
        self.assertGreater(bore[0, 1], source[0, 1])  # The initially cold sector receives heat from the tube.
        self.assertLess(radial["largest_absolute_energy_residual_j"], 1e-6)

    def test_two_radial_layers_match_the_insulated_heat_storage_solution(self) -> None:
        duration, dt, watts, capacity, initial = 2.0, 0.125, 1000.0, 200.0, 291.0
        result = dispatch_calculation(ENDPOINT, {
            "duration_s": duration, "time_step_s": dt, "sample_interval_s": 0.25, "axial_cells": 8, "harmonics": 8,
            "heater_input_mode": "electrical", "heater_contact_resistance_m2_k_w": 1e12,
            "heater_radial_model": "two_layer", "heater_capacity_per_sector_j_k": 2.0 * capacity,
            "stages": [{"time_s": 0.0, "inlet_temperature_k": initial, "mass_flow_kg_s": 0.12,
                        "heater_powers_by_piece_w": [[watts] + [0.0] * 5, [0.0] * 6]}],
        })
        geometry = result["heater_radial_storage"]
        self.assertAlmostEqual(geometry["interface_radius_m"], 0.03995)
        inner_fraction = pi / 3.0 * (0.03995**2 - 0.010**2) / (2.0 * 0.0008926470754411163)
        self.assertAlmostEqual(inner_fraction, geometry["inner_capacity_fraction"], places=14)
        inner_capacity = capacity * inner_fraction
        outer_capacity = capacity - inner_capacity
        conductance = geometry["between_layers_w_k"]
        self.assertAlmostEqual(geometry["inner_to_bore_k_w"] + 1.0 / conductance,
                               result["heater_radial_resistance"]["to_bore_k_w"], places=14)
        rate = conductance * (1.0 / inner_capacity + 1.0 / outer_capacity)
        for frame in result["frames"]:
            time = frame["time_s"]
            heater = frame["electrical_heaters"]
            inner, outer = heater["radial_layer_temperatures_k"]
            mean = initial + watts * time / capacity
            delta = watts / outer_capacity / rate * (1.0 - (1.0 + rate * dt) ** (-time / dt))
            self.assertAlmostEqual(inner[0][0], mean - delta * outer_capacity / capacity, places=8)
            self.assertAlmostEqual(outer[0][0], mean + delta * inner_capacity / capacity, places=8)
            self.assertAlmostEqual(heater["stored_heater_energy_j"], watts * time, delta=1e-7)
        self.assertLess(result["largest_absolute_energy_residual_j"], 1e-6)

    def test_insulated_heater_exterior_balances_signed_convection_and_radiation_each_step(self) -> None:
        from rocket_propulsion.core.constants import STEFAN_BOLTZMANN_W_M2_K4

        thickness, conductivity, emissivity, h = 0.020, 0.04, 0.75, 6.0
        air, radiant, step = 291.0, 300.0, 0.25
        exterior = {
            "heat_transfer_coefficient_w_m2_k": h, "emissivity": emissivity, "surroundings_temperature_k": radiant,
            "insulation_thickness_m": thickness, "insulation_conductivity_w_m_k": conductivity,
        }
        result = dispatch_calculation(ENDPOINT, {
            "duration_s": 1.0, "time_step_s": step, "sample_interval_s": step, "axial_cells": 8, "harmonics": 8,
            "ambient_temperature_k": air, "heater_input_mode": "electrical",
            "heater_contact_resistance_m2_k_w": 3.2258e-5, "heater_exterior": exterior,
            "heater_radial_model": "two_layer",
            "initial_temperature_profiles": {"heater_by_piece_k": [[327.0] * 6, [283.0] * 6]},
            "stages": [{"time_s": 0.0, "inlet_temperature_k": air, "mass_flow_kg_s": 0.12, "heater_powers_w": [0.0] * 6}],
        })
        angle, radius, length = pi / 3.0, 0.045, 0.755
        area = angle * length * (radius + thickness)
        jacket_resistance = log1p(thickness / radius) / (angle * length * conductivity)
        radial_resistance = 0.0008012419121354943
        conductance = 1.0 / (jacket_resistance + radial_resistance)
        energy = 0.0
        for index, frame in enumerate(result["frames"]):
            heater = frame["electrical_heaters"]
            rates = heater["exterior_heat_loss_by_axial_cell_w"]
            surfaces = heater["exterior_surface_temperatures_k"]
            for row, (bodies, jacket) in enumerate(zip(heater["axial_piece_temperatures_k"], surfaces, strict=True)):
                for sector, (body, surface) in enumerate(zip(bodies, jacket, strict=True)):
                    outward = area * (h * (surface - air) + emissivity * STEFAN_BOLTZMANN_W_M2_K4 * (surface**4 - radiant**4))
                    self.assertAlmostEqual(outward, conductance * (body - surface), places=9)
                    self.assertAlmostEqual(outward, rates[row][sector], places=9)
            self.assertGreater(min(rates[0]), 0.0)
            self.assertLess(max(rates[1]), 0.0)
            if index > 0:
                energy += step * sum(map(sum, rates))
            self.assertAlmostEqual(frame["ambient_heat_loss_j"], energy, places=9)
        self.assertLess(result["largest_absolute_energy_residual_j"], 1e-6)

    def test_heater_insulation_stores_heat_and_closes_each_shell_balance(self) -> None:
        from rocket_propulsion.core.constants import STEFAN_BOLTZMANN_W_M2_K4

        radius, thickness, length, angle = 0.045, 0.02, 0.755, pi / 3
        conductivity, capacity = 0.04, 56_725.0
        air, radiant, step = 291.0, 300.0, 0.25
        for cells, film, emissivity in ((1, 6.0, 0.0), (4, 6.0, 0.75), (4, 0.0, 0.75)):
            with self.subTest(cells=cells, film=film, emissivity=emissivity):
                exterior = {
                    "heat_transfer_coefficient_w_m2_k": film, "emissivity": emissivity,
                    "surroundings_temperature_k": radiant, "insulation_thickness_m": thickness,
                    "insulation_conductivity_w_m_k": conductivity,
                }
                controls = {
                    "duration_s": 2.0, "time_step_s": step, "sample_interval_s": step, "axial_cells": 8, "harmonics": 8,
                    "ambient_temperature_k": air, "heater_input_mode": "electrical",
                    "heater_contact_resistance_m2_k_w": 3.2258e-5, "heater_radial_model": "two_layer",
                    "initial_temperature_profiles": {"heater_by_piece_k": [[327.0] * 6, [283.0] * 6]},
                    "stages": [{"time_s": 0.0, "inlet_temperature_k": air, "mass_flow_kg_s": 0.12,
                                "heater_powers_w": [0.0] * 6}],
                }
                initial_steady = dispatch_calculation(ENDPOINT, controls | {"heater_exterior": exterior})["frames"][0]
                result = dispatch_calculation(ENDPOINT, controls | {"heater_exterior": exterior | {
                    "insulation_volumetric_heat_capacity_j_m3_k": capacity, "insulation_radial_cells": cells,
                }})
                self.assertLess(result["largest_absolute_energy_residual_j"], 1e-6)
                area = angle * length * (radius + thickness)
                edges = [radius + thickness * j / cells for j in range(cells + 1)]
                shell_capacity = [capacity * angle * length * (b**2 - a**2) / 2.0
                                  for a, b in pairwise(edges)]
                centers = [sqrt((a**2 + b**2) / 2.0) for a, b in pairwise(edges)]
                resistance = [log(b / a) / (angle * length * conductivity)
                              for a, b in pairwise([edges[0], *centers, edges[-1]])]
                resistance[0] += result["heater_radial_resistance"]["to_outer_surface_k_w"]
                previous = None
                cumulative_storage = cumulative_ambient = 0.0
                for frame in result["frames"]:
                    heater = frame["electrical_heaters"]
                    cells_k = heater["insulation_temperatures_k"]
                    for piece in range(2):
                        for sector in range(6):
                            body = heater["axial_piece_temperatures_k"][piece][sector]
                            skin = heater["exterior_surface_temperatures_k"][piece][sector]
                            nodes = [body, *(layer[piece][sector] for layer in cells_k), skin]
                            flows = [(a - b) / r for (a, b), r in zip(pairwise(nodes), resistance, strict=True)]
                            outward = area * (film * (skin - air) + emissivity * STEFAN_BOLTZMANN_W_M2_K4
                                              * (skin**4 - radiant**4))
                            self.assertAlmostEqual(heater["heat_into_insulation_by_axial_cell_w"][piece][sector],
                                                   flows[0], places=8)
                            self.assertAlmostEqual(heater["exterior_heat_loss_by_axial_cell_w"][piece][sector],
                                                   outward, places=9)
                            self.assertAlmostEqual(flows[-1], outward, places=8)
                            if previous is None:
                                steady_loss = initial_steady["electrical_heaters"]["exterior_heat_loss_by_axial_cell_w"]
                                for flow in flows:
                                    self.assertAlmostEqual(flow, steady_loss[piece][sector], places=8)
                            else:
                                for j, c in enumerate(shell_capacity):
                                    change = c * (cells_k[j][piece][sector] - previous[j][piece][sector])
                                    self.assertAlmostEqual(change, step * (flows[j] - flows[j + 1]), places=8)
                                    cumulative_storage += change
                                cumulative_ambient += step * outward
                    self.assertAlmostEqual(heater["stored_insulation_energy_j"], cumulative_storage, places=8)
                    self.assertAlmostEqual(frame["ambient_heat_loss_j"], cumulative_ambient, places=8)
                    previous = cells_k
                self.assertGreater(abs(cumulative_storage), 0.01)

    def test_still_air_uses_mean_skin_temperature_and_conserves_heater_energy(self) -> None:
        from rocket_propulsion.core.constants import STEFAN_BOLTZMANN_W_M2_K4

        air, radiant, dt = 293.15, 298.15, 0.25
        for thickness, capacity in ((0.0, None), (0.020, None), (0.020, 56_725.0)):
            with self.subTest(thickness=thickness, capacity=capacity):
                exterior = {"convection_model": "still_air_horizontal_cylinder", "ambient_air_pressure_pa": 95_000.0,
                            "emissivity": 0.6, "surroundings_temperature_k": radiant}
                if thickness:
                    exterior.update(insulation_thickness_m=thickness, insulation_conductivity_w_m_k=0.04,
                                    insulation_volumetric_heat_capacity_j_m3_k=capacity)
                controls = {
                    "duration_s": 2.0, "time_step_s": dt, "sample_interval_s": dt, "axial_cells": 8, "harmonics": 8,
                    "ambient_temperature_k": air, "heater_input_mode": "electrical",
                    "heater_contact_resistance_m2_k_w": 3.2258e-5, "heater_radial_model": "two_layer",
                    "initial_temperature_profiles": {"heater_by_piece_k": [[328, 329, 330, 331, 332, 333],
                                                                          [280, 281, 282, 283, 284, 285]]},
                    "stages": [{"time_s": 0.0, "inlet_temperature_k": air, "mass_flow_kg_s": 0.12,
                                "heater_powers_w": [0.0] * 6}],
                    "heater_exterior": exterior,
                }
                result = dispatch_calculation(ENDPOINT, controls)
                self.assertLess(result["largest_absolute_energy_residual_j"], 1e-6)
                area = (pi / 3.0) * (0.045 + thickness) * 0.755
                cumulative = 0.0
                for j, frame in enumerate(result["frames"]):
                    heater = frame["electrical_heaters"]
                    coefficients = heater["exterior_convection_coefficients_w_m2_k"]
                    self.assertGreater(coefficients[0], coefficients[1])
                    self.assertGreater(coefficients[1], 0.0)
                    for h, skin, flows in zip(coefficients, heater["exterior_surface_temperatures_k"],
                                               heater["exterior_heat_loss_by_axial_cell_w"], strict=True):
                        for ts, q in zip(skin, flows, strict=True):
                            radiation = 0.6 * STEFAN_BOLTZMANN_W_M2_K4 * (ts**4 - radiant**4)
                            self.assertAlmostEqual(q, area * (h * (ts - air) + radiation), places=9)
                        if j:
                            cumulative += dt * sum(flows)
                    self.assertAlmostEqual(frame["ambient_heat_loss_j"], cumulative, places=8)
                p_atm = dispatch_calculation(ENDPOINT, controls | {"heater_exterior": exterior | {
                    "ambient_air_pressure_pa": 101_325.0,
                }})["frames"][0]["electrical_heaters"]
                self.assertGreater(p_atm["exterior_convection_coefficients_w_m2_k"][0],
                                   result["frames"][0]["electrical_heaters"]["exterior_convection_coefficients_w_m2_k"][0])

    def test_electrical_body_releases_heat_after_power_off_and_closes_total_balance(self) -> None:
        response = dispatch_calculation(ENDPOINT, {
            "duration_s": 18, "time_step_s": 0.25, "axial_cells": 9, "harmonics": 8,
            "ambient_temperature_k": 290.0, "heater_input_mode": "electrical",
            "heater_contact_resistance_m2_k_w": 3.2258e-5, "heater_ambient_conductance_per_sector_w_k": 0.4,
            "stages": [
                {"time_s": 0, "inlet_temperature_k": 291, "mass_flow_kg_s": 0.12, "heater_powers_w": [0, 800, 0, 0, 0, 0]},
                {"time_s": 10, "inlet_temperature_k": 291, "mass_flow_kg_s": 0.12, "heater_powers_w": [0] * 6},
            ],
        })
        json.dumps(response, allow_nan=False)
        final = response["frames"][-1]
        heater = final["electrical_heaters"]
        self.assertEqual(final["heater_power_w"], 0.0)
        self.assertAlmostEqual(final["heater_energy_j"], 8000)
        self.assertGreater(heater["net_contact_power_w"], 0.0)
        self.assertGreater(heater["heater_ambient_loss_j"], 0.0)
        self.assertGreater(heater["stored_heater_energy_j"], 0.0)
        self.assertAlmostEqual(heater["energy_into_nickel_j"] + heater["heater_ambient_loss_j"] + heater["stored_heater_energy_j"],
                               final["heater_energy_j"], delta=1e-5)
        self.assertLess(heater["contact_power_by_sector_w"][4], 0.0)
        self.assertGreater(heater["axial_piece_temperatures_k"][1][1], heater["axial_piece_temperatures_k"][0][1])
        self.assertLess(response["largest_absolute_energy_residual_j"], 1e-5)

    def test_small_capacity_for_electrical_path_recovers_direct_nickel_input(self) -> None:
        stages = [KITTransientStage(0, 291, 0.12, kit_heater_fluxes("top", 65000.0))]
        controls = {"duration_s": 3, "time_step_s": 0.25, "axial_cells": 9, "harmonics": 8}
        electrical = solve_kit_water_transient(stages, **controls, electrical_heater=KITElectricalHeater(
            3.2258e-5, capacity_per_sector_j_k=1e-6,
        ))
        direct = solve_kit_water_transient(stages, **controls, use_steady_angular_calibration=False)
        self.assertAlmostEqual(electrical.frames[-1].outlet_temperature_k, direct.frames[-1].outlet_temperature_k, delta=1e-5)
        self.assertAlmostEqual(electrical.frames[-1].planes[8].junction_temperature_k[3],
                               direct.frames[-1].planes[8].junction_temperature_k[3], delta=1e-5)

    def test_sector_contacts_redistribute_heat_and_preserve_the_electrical_balance(self) -> None:
        base = {
            "heater_input_mode": "electrical", "heater_layout": "top", "power_on_time_s": 0,
            "duration_s": 12, "time_step_s": 0.5, "sample_interval_s": 0.5,
            "axial_cells": 10, "radial_cells": 2, "harmonics": 8,
        }
        common = 3.2258e-5
        field = "heater_contact_resistances_by_sector_m2_k_w"
        shared = dispatch_calculation(ENDPOINT, base | {"heater_contact_resistance_m2_k_w": common})
        repeated = dispatch_calculation(ENDPOINT, base | {field: [common] * 6})
        self.assertEqual(shared, repeated)

        resistances = [1.29032e-5, common, 8.38708e-5, common, common, common]
        result = dispatch_calculation(ENDPOINT, base | {field: resistances})
        aligned = dispatch_calculation(ENDPOINT, base | {field: [resistances[2], common, resistances[0], *resistances[3:]]})
        final = result["frames"][-1]
        mirrored = aligned["frames"][-1]
        heater = final["electrical_heaters"]
        self.assertIsNone(result["heater_contact_conductance_per_sector_w_k"])
        area = result["electrical_heater_geometry"]["nominal_contact_area_per_sector_m2"]
        for conductance, resistance in zip(result["heater_contact_conductance_by_sector_w_k"], resistances, strict=True):
            self.assertAlmostEqual(conductance, area / resistance)
        self.assertGreater(heater["contact_power_by_sector_w"][0], heater["contact_power_by_sector_w"][2] + 5.0)
        self.assertLess(heater["sector_temperatures_k"][0], heater["sector_temperatures_k"][2])
        self.assertAlmostEqual(heater["contact_power_by_sector_w"][0],
                               mirrored["electrical_heaters"]["contact_power_by_sector_w"][2], delta=1e-6)
        self.assertAlmostEqual(final["planes"][8]["junction_temperature_k"][1],
                               mirrored["planes"][8]["junction_temperature_k"][5], delta=1e-7)
        self.assertAlmostEqual(heater["energy_into_nickel_j"] + heater["stored_heater_energy_j"],
                               final["heater_energy_j"], delta=1e-5)
        previous = result["frames"][-2]["electrical_heaters"]["sector_temperatures_k"]
        capacity = result["heater_capacity_per_sector_j_k"]
        power = final["heater_power_w"] / 3.0
        for old, new, contact, command in zip(previous, heater["sector_temperatures_k"], heater["contact_power_by_sector_w"],
                                               (power, power, power, 0, 0, 0), strict=True):
            self.assertAlmostEqual(capacity * (new - old) / 0.5 + contact, command, delta=1e-7)
        self.assertLess(result["largest_absolute_energy_residual_j"], 1e-5)

        coupled = dispatch_calculation(ENDPOINT, base | {field: resistances, "heater_separator_conductance_w_k": "7.66"})
        prior, latest = (frame["electrical_heaters"] for frame in coupled["frames"][-2:])
        transfers = latest["separator_heat_flow_by_interface_w"]
        self.assertEqual(coupled["heater_separator_conductance_w_k"], 7.66)
        self.assertGreater(transfers[2], 0.0)
        for i, command in enumerate((power, power, power, 0, 0, 0)):
            storage_rate = capacity * (latest["sector_temperatures_k"][i] - prior["sector_temperatures_k"][i]) / 0.5
            net_neighbor_exchange = transfers[i] - transfers[i - 1]
            self.assertAlmostEqual(storage_rate + latest["contact_power_by_sector_w"][i] + net_neighbor_exchange,
                                   command, delta=1e-7)

        storage = dispatch_calculation(ENDPOINT, base | {
            field: resistances, "heater_separator_conductance_w_k": "7.66", "heater_separator_heat_capacity_j_k": "302.3",
        })
        prior, latest = (frame["electrical_heaters"] for frame in storage["frames"][-2:])
        inputs, transfers = latest["separator_heat_input_by_interface_w"], latest["separator_heat_flow_by_interface_w"]
        stored_rate = (latest["stored_separator_energy_j"] - prior["stored_separator_energy_j"]) / 0.5
        self.assertEqual(storage["heater_separator_heat_capacity_j_k"], 302.3)
        self.assertGreater(stored_rate, 0.0)
        self.assertAlmostEqual(stored_rate, sum(inputs) - sum(transfers), delta=1e-7)
        for i, command in enumerate((power, power, power, 0, 0, 0)):
            heater_storage_rate = capacity * (latest["sector_temperatures_k"][i] - prior["sector_temperatures_k"][i]) / 0.5
            self.assertAlmostEqual(heater_storage_rate + latest["contact_power_by_sector_w"][i] + inputs[i] - transfers[i - 1],
                                   command, delta=1e-7)
        self.assertLess(storage["largest_absolute_energy_residual_j"], 1e-5)

    def test_sector_contact_requires_one_complete_positive_resistance_control(self) -> None:
        field = "heater_contact_resistances_by_sector_m2_k_w"
        valid = [3e-5] * 6
        for input_mode, settings in (
            ("electrical", {field: valid[:5]}),
            ("electrical", {field: [*valid[:-1], 0]}),
            ("electrical", {field: valid, "heater_contact_resistance_m2_k_w": 3e-5}),
            ("nickel_heat", {field: valid}),
            ("nickel_heat", {"heater_separator_conductance_w_k": 1.0}),
            ("electrical", {field: valid, "heater_separator_conductance_w_k": -1.0}),
            ("electrical", {field: valid, "heater_separator_heat_capacity_j_k": 10.0}),
            ("electrical", {field: valid, "heater_separator_conductance_w_k": 7.66, "heater_separator_heat_capacity_j_k": -1.0}),
        ):
            with self.subTest(settings=settings), self.assertRaises(InputError):
                dispatch_calculation(ENDPOINT, {"heater_input_mode": input_mode, **settings})

    def test_ambient_exchange_on_unheated_spans_converges_to_the_steady_energy_balance(self) -> None:
        stage = KITTransientStage(0.0, 300.0, 0.12, (0.0,) * 6)
        exterior = (30.0, 45.0)
        controls = {
            "ambient_temperature_k": 290.0,
            "unheated_ambient_heat_transfer_coefficients_w_m2_k": exterior,
        }
        run = solve_kit_water_transient([stage], duration_s=24.0, time_step_s=0.25, axial_cells=24, harmonics=8, **controls)
        steady = solve_kit_water_rig(inlet_temperature_k=300.0, inlet_pressure_pa=150000.0, mass_flow_kg_s=0.12,
                                     heater_fluxes_w_m2=stage.heater_fluxes_w_m2, **controls)
        self.assertEqual(run.unheated_ambient_heat_transfer_coefficients_w_m2_k, exterior)
        last = run.frames[-1]
        self.assertGreater(last.ambient_heat_loss_j, 0.0)
        self.assertLess(last.outlet_temperature_k, 299.99)
        self.assertAlmostEqual(last.outlet_temperature_k, steady.downstream_unheated.outlet.temperature_k, delta=0.005)
        self.assertLess(run.largest_absolute_energy_residual_j, 1e-5)

    def test_unheated_uniform_equilibrium_and_nickel_thermal_mass(self) -> None:
        stage = KITTransientStage(0, 291.0, 0.12, (0.0,) * 6)
        run = solve_kit_water_transient([stage], duration_s=1.0, time_step_s=0.2, sample_interval_s=0.3, axial_cells=8)
        geometry = run.geometry
        radius = geometry.inner_diameter_m / 2.0
        drawn_spans = ((0.0, 0.050, 0.020), (0.050, 0.640, 0.0213), (0.640, 2.153, 0.0196),
                       (2.153, 2.183, 0.0213), (2.183, 2.233, 0.020))
        self.assertEqual(geometry.drawn_outer_diameter_spans_m, drawn_spans)
        expected = 8890.0 * 456.0 * pi * sum((b - a) * ((d / 2)**2 - radius**2) for a, b, d in drawn_spans)
        self.assertAlmostEqual(run.nickel_heat_capacity_j_k, expected)
        uniform = solve_kit_water_transient([stage], duration_s=1.0, nickel_wall_profile="uniform", axial_cells=8)
        area = pi * ((radius + geometry.wall_thickness_m)**2 - radius**2)
        self.assertAlmostEqual(uniform.nickel_heat_capacity_j_k, 8890.0 * 456.0 * area * geometry.nickel_length_m)
        self.assertGreater(run.nickel_heat_capacity_j_k, uniform.nickel_heat_capacity_j_k)
        self.assertEqual(len(run.frames), 5)
        for frame in run.frames:
            self.assertAlmostEqual(frame.outlet_temperature_k, 291.0, places=9)
            self.assertAlmostEqual(frame.energy_residual_j, 0.0, delta=1e-6)
            self.assertEqual(sum(len(plane.junction_temperature_k) for plane in frame.planes), 70)
            for plane in frame.planes:
                for value in plane.inner_temperature_k + plane.junction_temperature_k:
                    self.assertAlmostEqual(value, 291.0, places=9)

    def test_outer_shoulder_axial_link_uses_both_annular_half_resistances(self) -> None:
        import numpy as np

        rig = kit_water_geometry()
        grid = _grid(
            np, 8, 2, 998.0, diameter=rig.inner_diameter_m, thickness=rig.wall_thickness_m,
            span=rig.nickel_length_m, heated_start=rig.heating_start_m, heated_length=rig.effective_heated_length_m,
            wall_volumetric_capacity=8890.0 * 456.0, outer_diameter_spans=rig.drawn_outer_diameter_spans_m,
        )
        conductivities = np.where(grid.x < 0.05, 73.0, 79.0)
        bands = _wall_bands(np, grid, conductivities, 0.1, np.zeros(len(grid.x)))
        matrix = bands.matrix(0)
        self.assertAlmostEqual(grid.dx[0], 0.05)
        midpoint_radius = rig.inner_diameter_m / 2 + rig.wall_thickness_m / 2
        ring_areas = tuple(pi * ((d / 2)**2 - midpoint_radius**2) for d in (0.020, 0.0213))
        link = 1.0 / sum(grid.dx[i] / (2.0 * conductivities[i] * area) for i, area in enumerate(ring_areas))
        self.assertAlmostEqual(-matrix[0, grid.wall_nodes[1, -1]], link)
        self.assertAlmostEqual(-matrix[2 * grid.order, grid.wall_nodes[0, -1]], link)

    def test_bench_step_has_delayed_outlet_and_recovers_steady_temperature(self) -> None:
        cold = KITTransientStage(0, 291.0, 0.12, (0.0,) * 6)
        hot = KITTransientStage(2.0, 291.0, 0.12, kit_heater_fluxes("top", 65000.0))
        run = solve_kit_water_transient([cold, hot], duration_s=40, axial_cells=20, sample_interval_s=2.0)
        steady = solve_kit_water_rig(inlet_temperature_k=291.0, inlet_pressure_pa=150000.0, mass_flow_kg_s=0.12,
                                     heater_fluxes_w_m2=hot.heater_fluxes_w_m2)
        switch, warming = run.frames[1:3]
        self.assertEqual(switch.time_s, 2.0)
        self.assertAlmostEqual(switch.outlet_temperature_k, 291.0, places=9)
        self.assertGreater(switch.heater_power_w, 0.0)
        self.assertEqual(switch.heater_energy_j, 0.0)
        self.assertGreater(warming.planes[8].junction_temperature_k[3], warming.outlet_temperature_k)
        final = run.frames[-1]
        self.assertAlmostEqual(final.outlet_temperature_k, steady.downstream_unheated.outlet.temperature_k, delta=0.015)
        self.assertAlmostEqual(final.heated_span_pressure_drop_pa, steady.heated_span_pressure_drop_pa, delta=1.5)
        self.assertLess(max(abs(a - b.temperature_k) for a, b in zip(final.planes[8].inner_temperature_k,
                                                                   steady.planes[8].inner_surface, strict=True)), 0.5)
        self.assertLess(run.largest_absolute_energy_residual_j, 1e-4)

    def test_explicit_stages_switch_orientation_and_conserve_energy_with_ambient_loss(self) -> None:
        top = [750, 750, 750, 0, 0, 0]
        bottom = [0, 0, 0, 750, 750, 750]
        response = dispatch_calculation(ENDPOINT, {
            "duration_s": 16, "time_step_s": 0.4, "sample_interval_s": 0.4, "axial_cells": 8,
            "ambient_temperature_k": 286.15, "ambient_heat_transfer_coefficient_w_m2_k": 25.0,
            "stages": [
                {"time_s": 0, "inlet_temperature_k": 291, "mass_flow_kg_s": 0.12, "heater_powers_w": top},
                {"time_s": 6.0, "inlet_temperature_k": 293, "mass_flow_kg_s": 0.16, "heater_powers_w": bottom},
            ],
        })
        json.dumps(response, allow_nan=False)
        at_switch = next(frame for frame in response["frames"] if frame["time_s"] == 6.0)
        final = response["frames"][-1]
        self.assertGreater(at_switch["planes"][8]["junction_temperature_k"][3], at_switch["planes"][8]["junction_temperature_k"][9])
        self.assertLess(final["planes"][8]["junction_temperature_k"][3], final["planes"][8]["junction_temperature_k"][9])
        self.assertGreater(final["ambient_heat_loss_j"], 0)
        self.assertAlmostEqual(final["heater_energy_j"], 2250.0 * 16, places=7)
        self.assertGreater(final["heated_span_pressure_drop_pa"], response["frames"][0]["heated_span_pressure_drop_pa"])
        self.assertLess(response["largest_absolute_energy_residual_j"], 1e-4)


    def test_supplied_mixing_remains_active_across_unequal_heating_and_switch_off(self) -> None:
        payload = {
            "duration_s": 10, "time_step_s": 0.5, "sample_interval_s": 1,
            "axial_cells": 8, "radial_cells": 2, "harmonics": 8,
            "stages": [
                {"time_s": 0, "inlet_temperature_k": 291, "mass_flow_kg_s": 0.12,
                 "heater_powers_w": [1080, 1000, 920, 0, 0, 0]},
                {"time_s": 8, "inlet_temperature_k": 291, "mass_flow_kg_s": 0.12,
                 "heater_powers_w": [0] * 6},
            ],
        }
        specified = {"angular_mixing_model": "specified_ratio", "angular_fluid_mixing_ratio": 0.38}
        for boundary in (
            {},
            {"heater_input_mode": "electrical", "heater_contact_resistance_m2_k_w": 3.2258e-5},
        ):
            with self.subTest(boundary=boundary):
                baseline = dispatch_calculation(ENDPOINT, payload | boundary)
                response = dispatch_calculation(ENDPOINT, payload | boundary | specified)
                self.assertEqual(response["angular_fluid_mixing_ratio"], 0.38)
                self.assertLess(response["largest_absolute_energy_residual_j"], 1e-4)
                at_switch, final = response["frames"][8], response["frames"][-1]
                self.assertAlmostEqual(final["heater_energy_j"], 24000.0)
                self.assertEqual(at_switch["heater_power_w"], 0.0)
                self.assertEqual(final["planes"][8]["angular_fluid_mixing_ratio"], 0.38)
                self.assertIsNone(final["planes"][8]["buoyancy_rayleigh_to_threshold_ratio"])
                self.assertLess(max(at_switch["planes"][8]["inner_temperature_k"]),
                                max(baseline["frames"][8]["planes"][8]["inner_temperature_k"]))
                if not boundary:
                    self.assertEqual(final["outlet_temperature_k"], baseline["frames"][-1]["outlet_temperature_k"])

    def test_local_bottom_buoyancy_changes_wall_modes_and_preserves_mean_energy(self) -> None:
        payload = {
            "heater_layout": "bottom", "heater_flux_w_m2": 92000, "power_on_time_s": 0,
            "mass_flow_kg_s": 0.04663517405631207, "inlet_temperature_k": 297.9216161986715,
            "duration_s": 10, "time_step_s": 0.25, "sample_interval_s": 0.5, "axial_cells": 16, "harmonics": 12,
        }
        for scheme in ("implicit_upwind", "limited_remap"):
            with self.subTest(scheme=scheme):
                options = {**payload, "advection_scheme": scheme}
                baseline = dispatch_calculation(ENDPOINT, options)
                directional = dispatch_calculation(ENDPOINT, {**options, "angular_mixing_model": "kit_buoyancy"})
                self.assertEqual(directional["angular_mixing_model"], "kit_buoyancy")
                pm9 = [frame["planes"][8] for frame in directional["frames"]]
                self.assertLess(pm9[1]["buoyancy_rayleigh_to_threshold_ratio"], 1.0)
                self.assertEqual(pm9[1]["angular_fluid_mixing_ratio"], 0.38)
                self.assertGreater(pm9[-1]["buoyancy_rayleigh_to_threshold_ratio"], 1.0)
                self.assertGreater(pm9[-1]["angular_fluid_mixing_ratio"], 0.38)
                self.assertLess(max(pm9[-1]["inner_temperature_k"]),
                                max(baseline["frames"][-1]["planes"][8]["inner_temperature_k"]) - 1.0)
                for name in ("outlet_temperature_k", "stored_wall_energy_j", "flow_enthalpy_gain_j"):
                    self.assertEqual([frame[name] for frame in baseline["frames"]],
                                     [frame[name] for frame in directional["frames"]])
                self.assertLess(directional["largest_absolute_energy_residual_j"], 1e-4)

    def test_directional_model_is_inactive_for_top_heating_and_high_flow(self) -> None:
        common = {"duration_s": 4, "power_on_time_s": 0, "time_step_s": 0.5, "axial_cells": 8, "harmonics": 8}
        for layout, flow in (("top", 0.065), ("bottom", 0.30)):
            options = {**common, "heater_layout": layout, "mass_flow_kg_s": flow}
            baseline = dispatch_calculation(ENDPOINT, options)
            directional = dispatch_calculation(ENDPOINT, {**options, "angular_mixing_model": "kit_buoyancy"})
            self.assertEqual(baseline["frames"], directional["frames"])

    def test_electrical_buoyancy_follows_contact_heat_after_switch_off(self) -> None:
        inlet, flow = 297.9216161986715, 0.04663517405631207
        stages = [KITTransientStage(0.0, inlet, flow, kit_heater_fluxes("bottom", 92000)),
                  KITTransientStage(280.0, inlet, flow, (0.0,) * 6)]
        controls = {"duration_s": 440.0, "time_step_s": 4.0, "sample_times_s": [0, 40, 270, 280, 300, 440],
                    "axial_cells": 8, "harmonics": 8, "radial_cells": 2,
                    "electrical_heater": KITElectricalHeater(3.2258e-5)}
        for scheme in ("implicit_upwind", "limited_remap"):
            with self.subTest(scheme=scheme):
                baseline = solve_kit_water_transient(stages, **controls, advection_scheme=scheme)
                directional = solve_kit_water_transient(stages, **controls, advection_scheme=scheme, angular_mixing_model="kit_buoyancy")
                frames = {frame.time_s: frame for frame in directional.frames}
                self.assertEqual(frames[40], baseline.frames[1])
                for stamp in (270, 280, 300):
                    self.assertGreater(frames[stamp].planes[8].buoyancy_rayleigh_to_threshold_ratio, 1.0)
                self.assertEqual(frames[280].heater_power_w, 0.0)
                self.assertEqual(frames[300].heater_power_w, 0.0)
                heaters = frames[300].electrical_heaters
                assert heaters is not None
                self.assertGreater(heaters.net_contact_power_w, 1000.0)
                self.assertIsNone(frames[440].planes[8].buoyancy_rayleigh_to_threshold_ratio)
                self.assertLess(max(frames[300].planes[8].inner_temperature_k),
                                max(baseline.frames[-2].planes[8].inner_temperature_k) - 2.0)
                self.assertLess(directional.largest_absolute_energy_residual_j, 1e-4)

    def test_linear_flow_separates_signed_inertia_from_pressure_loss(self) -> None:
        geometry = kit_water_geometry()
        heater_powers = [600.0] * 6
        stages = [{"time_s": stamp, "inlet_temperature_k": 291.0, "mass_flow_kg_s": flow, "heater_powers_w": heater_powers}
                  for stamp, flow in ((0.0, 0.12), (2.0, 0.22), (4.0, 0.12))]
        adapter = {"tap_bore_diameter_m": 0.022, "straight_length_m": 0.12}
        settings = {"duration_s": 4.0, "stages": stages, "pressure_taps": {"upstream_adapter": adapter, "downstream_adapter": adapter},
                    "axial_cells": 8, "harmonics": 8, "time_step_s": 0.25}
        area = pi * geometry.inner_diameter_m**2 / 4.0
        for scheme in ("implicit_upwind", "limited_remap"):
            with self.subTest(scheme=scheme):
                response = dispatch_calculation(ENDPOINT, {**settings, "mass_flow_interpolation": "linear", "advection_scheme": scheme})
                frames = {frame["time_s"]: frame for frame in response["frames"]}
                for stamp, flow, rate in ((1, 0.17, 0.05), (2, 0.22, -0.05), (3, 0.17, -0.05), (4, 0.12, 0.0)):
                    frame = frames[stamp]
                    pressure = frame["flow_inertia"]
                    self.assertAlmostEqual(pressure["mass_flow_kg_s"], flow)
                    self.assertAlmostEqual(pressure["mass_flow_derivative_kg_s2"], rate)
                    self.assertAlmostEqual(pressure["nickel_span_pa"], rate * geometry.nickel_length_m / area)
                    self.assertAlmostEqual(pressure["heated_span_pa"], rate * geometry.effective_heated_length_m / area)
                    self.assertAlmostEqual(pressure["raw_taps_pa"] - pressure["nickel_span_pa"], rate * 0.24 / (pi * 0.011**2))
                    self.assertGreater(frame["nickel_span_pressure_drop_pa"], 0.0)
                self.assertGreater(frames[4]["flow_enthalpy_gain_j"], 0.0)
                self.assertLess(response["largest_absolute_energy_residual_j"], 1e-4)


class KitTransientAdmissionTests(unittest.TestCase):
    def test_heater_geometry_and_electrical_configuration_validation(self) -> None:
        from rocket_propulsion.heat_transfer.kit_water_rig import kit_water_geometry

        rig = kit_water_geometry()
        heater = kit_heater_geometry(rig)
        self.assertEqual(heater.outer_diameter_m, 0.090)
        self.assertEqual(heater.piece_length_m * heater.pieces_per_sector, rig.effective_heated_length_m)
        gross_area = pi * (heater.outer_diameter_m**2 - heater.bore_diameter_m**2) / 24
        self.assertLess(heater.aluminum_body_cross_section_m2, gross_area)
        self.assertGreater(heater.estimated_heat_capacity_per_sector_j_k, 3000)
        with self.assertRaises(InputError):
            dispatch_calculation(ENDPOINT, {"heater_input_mode": "electrical"})
        with self.assertRaises(InputError):
            dispatch_calculation(ENDPOINT, {"heater_contact_resistance_m2_k_w": 1e-5})
        with self.assertRaises(InputError) as invalid:
            dispatch_calculation(ENDPOINT, {"heater_input_mode": "electrical", "heater_contact_resistance_m2_k_w": 1e-5,
                                            "angular_mixing_model": "unknown"})
        self.assertEqual(invalid.exception.field, "angular_mixing_model")

    def test_invalid_stages_and_controls(self) -> None:
        with self.assertRaises(InputError):
            dispatch_calculation(ENDPOINT, {"stages": [], "heater_layout": "all"})
        with self.assertRaises(InputError):
            dispatch_calculation(ENDPOINT, {"stages": [{"time_s": 0}]})
        with self.assertRaises(InputError):
            dispatch_calculation(ENDPOINT, {"duration_s": 1, "power_on_time_s": 2})
        with self.assertRaises(InputError):
            dispatch_calculation(ENDPOINT, {"power_on_time_s": True})


if __name__ == "__main__":
    unittest.main()
