"""Verify KIT replay timing, instrument mapping and pressure measurement contracts."""

from __future__ import annotations

import unittest
from csv import DictWriter
from dataclasses import asdict, replace
from importlib.util import find_spec
from io import StringIO
from itertools import pairwise
from math import cos, exp, log, log10, pi, sin, sqrt

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.constants import STANDARD_GRAVITY_M_S2
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.examples.kit_water.heater import KITElectricalHeater
from rocket_propulsion.examples.kit_water.outlet_mixer import KITOutletMixer, _ThermalOutletMixer
from rocket_propulsion.examples.kit_water.pressure_sensor import (
    KITPressureImpulseLine,
    KITPressureLineSection,
    KITPressureSensorResponse,
    KITPressureWallCreepTerm,
    _FilteredPressure,
    _ImpulseLinePairPressure,
    _ImpulseLinePressure,
)
from rocket_propulsion.examples.kit_water.replay import (
    DRIVER_CHANNELS,
    MIXED_OUTLET_CHANNEL,
    PIECE_POWER_CHANNELS,
    KITTelemetrySample,
    KITTemperatureSensorResponse,
    read_kit_telemetry_csv,
    replay_kit_water,
)
from rocket_propulsion.examples.kit_water.rig import (
    KITPressureAdapter,
    KITPressureTaps,
    kit_heater_fluxes_from_power,
    kit_water_geometry,
)
from rocket_propulsion.examples.kit_water.transient import (
    KITTransientStage,
    _first_order_response_step,
    _OutletParcel,
    _OutletTransport,
    solve_kit_water_transient,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar

_ENDPOINT = "/api/v1/kit-water-replay"
_ASSEMBLY = KITElectricalHeater(3.2258e-5)
_OUTLET = "water.outlet_temperature_k"
_RAW = "pressure.raw_taps_pa"


def _inputs(time: float = 0.0) -> list[KITTelemetrySample]:
    return [KITTelemetrySample(time, channel, value) for channel, value in
            zip(DRIVER_CHANNELS, (291.0, 0.12, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0), strict=True)]


class ReplayAdmissionTests(unittest.TestCase):
    def test_calorimetry_requires_a_positive_explicit_gap(self) -> None:
        with self.assertRaises(InputError) as raised:
            replay_kit_water(
                _inputs() + [KITTelemetrySample(0.5, _OUTLET, 291.0)], duration_s=1.0,
                electrical_heater=_ASSEMBLY, maximum_calorimetry_gap_s=0.0,
            )
        self.assertEqual(raised.exception.field, "maximum_calorimetry_gap_s")

    def test_the_grid_has_limits(self) -> None:
        controls = {"duration_s": 1.0, "heater_contact_resistance_m2_k_w": 3.2258e-5, "samples": [asdict(row) for row in _inputs()]}
        for field, below, above in (("axial_cells", 7, 145), ("radial_cells", 1, 13), ("harmonics", 7, 73)):
            for value in (below, above):
                with self.subTest(field=field, value=value), self.assertRaises(InputError) as raised:
                    dispatch_calculation(_ENDPOINT, controls | {field: value})
                self.assertEqual(raised.exception.field, field)

    def test_exterior_probe_requires_valid_physical_location_and_boundary(self) -> None:
        channel = "heater.exterior.skin.temperature_k"
        location = {"piece": 1, "sector": 2, "from_piece_upstream_face_m": 0.52}
        controls = {"duration_s": 1.0, "heater_contact_resistance_m2_k_w": 3.2258e-5,
                    "samples": [asdict(row) for row in _inputs() + [KITTelemetrySample(0.5, channel, 291.0)]]}
        exterior = {"heater_exterior": {"heat_transfer_coefficient_w_m2_k": 5.0}}
        for configuration, message in (
            ({}, "Unknown KIT telemetry channel"),
            ({"heater_exterior_probes": {"skin": location}}, "heater_exterior boundary"),
            (exterior | {"heater_exterior_probes": {"skin": location | {"sector": 7}}}, "sector 1–6"),
            (exterior | {"heater_exterior_probes": {"skin": location | {"from_piece_upstream_face_m": 0.78}}},
             "lie on its selected heater piece"),
            (exterior | {"heater_exterior_probes": {"skin.2": location}}, "Probe identifiers"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(InputError, message):
                dispatch_calculation(_ENDPOINT, controls | configuration)

    def test_recorded_heater_surroundings_require_boundary_and_initial_samples(self) -> None:
        air = "heater.exterior.air_temperature_k"
        rows = _inputs() + [KITTelemetrySample(0.5, _OUTLET, 291.0), KITTelemetrySample(0.25, air, 292.0)]
        controls = {"duration_s": 1, "heater_contact_resistance_m2_k_w": 3.2258e-5,
                    "samples": [asdict(row) for row in rows]}
        with self.assertRaisesRegex(InputError, "geometry-based heater_exterior"):
            dispatch_calculation(_ENDPOINT, controls)
        exterior = {"heater_exterior": {"heat_transfer_coefficient_w_m2_k": 5.0}}
        with self.assertRaisesRegex(InputError, "needs a sample at or before the simulation start"):
            dispatch_calculation(_ENDPOINT, controls | exterior)
        rows.append(KITTelemetrySample(0.0, air, 292.0))
        rows.extend(KITTelemetrySample(t, channel, first.value) for first, channel in zip(_inputs(), DRIVER_CHANNELS, strict=True)
                    for t in (0.25, 0.5, 0.75, 1.0))
        with self.assertRaisesRegex(InputError, "air_temperature_k exceeds the maximum hold time"):
            dispatch_calculation(_ENDPOINT, controls | exterior | {
                "samples": [asdict(row) for row in rows], "maximum_input_hold_s": 0.50,
            })

    @unittest.skipUnless(find_spec("scipy"), "requires the wall-layers extra")
    def test_heater_surroundings_are_held_independently_at_aligned_times(self) -> None:
        from rocket_propulsion.core.constants import STEFAN_BOLTZMANN_W_M2_K4

        initial, dt, tau, prehistory = 293.15, 0.25, 0.5, 0.5
        air_channel = "heater.exterior.air_temperature_k"
        radiant_channel = "heater.exterior.radiating_temperature_k"
        skin_channel = "heater.exterior.skin.temperature_k"
        location = {"piece": 2, "sector": 1, "from_piece_upstream_face_m": 0.38}
        controls = {
            "duration_s": 2.0, "time_step_s": dt, "axial_cells": 8, "radial_cells": 2, "harmonics": 8,
            "heater_contact_resistance_m2_k_w": 3.2258e-5, "ambient_temperature_k": initial,
            "heater_exterior": {"convection_model": "still_air_horizontal_cylinder", "emissivity": 0.75,
                                "insulation_thickness_m": 0.02, "insulation_conductivity_w_m_k": 0.04,
                                "insulation_volumetric_heat_capacity_j_m3_k": 56_725.0},
        }
        environments = [(0.0, initial, initial), (1.5, initial, 278.15), (2.25, 305.15, 278.15),
                        (2.5, 305.15, 299.15)]
        stages = [{"time_s": t, "inlet_temperature_k": initial, "mass_flow_kg_s": 0.12, "heater_powers_w": [0.0] * 6,
                   "heater_air_temperature_k": air, "heater_radiating_temperature_k": radiant}
                  for t, air, radiant in environments]
        direct = dispatch_calculation("/api/v1/kit-water-transient", controls | {
            "duration_s": 2.5, "sample_interval_s": dt, "heater_input_mode": "electrical", "stages": stages,
        })
        rows = [replace(row, value=initial) if row.channel == DRIVER_CHANNELS[0] else row for row in _inputs(-prehistory)]
        rows.extend((KITTelemetrySample(-prehistory, air_channel, initial), KITTelemetrySample(1.75, air_channel, 305.15),
                     KITTelemetrySample(-prehistory - 0.125, radiant_channel, initial),
                     KITTelemetrySample(0.875, radiant_channel, 278.15),
                     KITTelemetrySample(1.875, radiant_channel, 299.15)))
        rows.extend(KITTelemetrySample(j * dt, skin_channel, initial) for j in range(9))
        result = dispatch_calculation(_ENDPOINT, controls | {
            "samples": [asdict(row) for row in rows], "prehistory_duration_s": prehistory,
            "clock_offsets_s": {radiant_channel: 0.125}, "heater_exterior_probes": {"skin": location},
            "temperature_sensor_response": {skin_channel: {"time_constant_s": tau}}, "include_diagnostics": True,
        })
        self.assertEqual(result["settings"]["heater_exterior_driver_channels"], [air_channel, radiant_channel])
        self.assertEqual(result["driver_stage_count"], 4)
        self.assertIn(air_channel, result["maximum_driver_age_s"])
        self.assertIn(radiant_channel, result["maximum_driver_age_s"])
        self.assertLess(result["largest_energy_residual_j"], 1e-6)
        self.assertLess(direct["largest_absolute_energy_residual_j"], 1e-6)
        (comparison,) = result["channels"]
        diagnostics = result["diagnostics"]["frames"]
        frames = direct["frames"][2:]
        area = (pi / 3.0) * 0.065 * 0.755
        for point, replay, frame in zip(comparison["points"], diagnostics, frames, strict=True):
            heater = frame["electrical_heaters"]
            applied_air, applied_radiant = next((air, rad) for t, air, rad in reversed(environments) if t <= frame["time_s"])
            self.assertEqual(replay["heater_exterior_air_temperature_k"], applied_air)
            self.assertEqual(replay["heater_exterior_radiating_temperature_k"], applied_radiant)
            skin = heater["exterior_surface_temperatures_k"][1][0]
            hc = heater["exterior_convection_coefficients_w_m2_k"][1]
            self.assertAlmostEqual(point["physical_prediction"], skin, places=10)
            self.assertAlmostEqual(
                heater["exterior_heat_loss_by_axial_cell_w"][1][0],
                area * (hc * (skin - applied_air) + 0.75 * STEFAN_BOLTZMANN_W_M2_K4 * (skin**4 - applied_radiant**4)),
                places=9,
            )
        points = {point["time_s"]: point for point in comparison["points"]}
        event, following = points[1.0], points[1.25]
        self.assertLess(event["physical_prediction"], initial - 0.1)
        self.assertAlmostEqual(event["predicted"], initial, places=10)
        self.assertAlmostEqual(frames[4]["ambient_heat_loss_j"], 0.0, places=7)
        self.assertGreater(frames[5]["ambient_heat_loss_j"], 0.0)
        self.assertAlmostEqual(
            following["predicted"],
            _first_order_response_step(initial, event["physical_prediction"], following["physical_prediction"], dt, tau),
            places=10,
        )

    @unittest.skipUnless(find_spec("scipy"), "requires the wall-layers extra")
    def test_exterior_probe_projects_skin_at_a_fixed_location_and_filters_prehistory(self) -> None:
        dt, prehistory, duration = 0.25, 0.50, 1.5
        tau, mount_fraction, mount = 0.5, 0.15, 293.15
        name = "heater.exterior.skin.temperature_k"
        upstream = "heater.exterior.upstream.temperature_k"
        downstream = "heater.exterior.downstream.temperature_k"
        probes = {
            "skin": {"piece": 1, "sector": 2, "from_piece_upstream_face_m": 0.755 / 3.0},
            "upstream": {"piece": 1, "sector": 2, "from_piece_upstream_face_m": 0.755},
            "downstream": {"piece": 2, "sector": 2, "from_piece_upstream_face_m": 0.0},
        }
        powers = [0.0, 300.0, 0.0, 0.0, 0.0, 0.0]
        controls = {
            "duration_s": duration, "time_step_s": dt, "axial_cells": 8, "radial_cells": 2, "harmonics": 8,
            "heater_contact_resistance_m2_k_w": 3.2258e-5, "heater_axial_conductance_w_k": 4.0,
            "heater_axial_cells_per_piece": 3, "heater_radial_model": "two_layer",
            "heater_exterior": {"convection_model": "still_air_horizontal_cylinder", "emissivity": 0.8,
                                "insulation_thickness_m": 0.02, "insulation_conductivity_w_m_k": 0.04,
                                "insulation_volumetric_heat_capacity_j_m3_k": 56_725.0},
            "initial_temperature_profiles": {"heater_by_piece_k": [[318.0, 330.0, 318.0, 318.0, 318.0, 318.0],
                                                                  [288.0, 280.0, 288.0, 288.0, 288.0, 288.0]]},
        }
        reference = dispatch_calculation("/api/v1/kit-water-transient", controls | {
            "duration_s": duration + prehistory, "sample_interval_s": dt, "heater_input_mode": "electrical",
            "stages": [{"time_s": 0.0, "inlet_temperature_k": 291.0, "mass_flow_kg_s": 0.12, "heater_powers_w": powers}],
        })
        expected = {}
        samples = _inputs(-prehistory)[:2] + [
            KITTelemetrySample(-prehistory, channel, watts) for channel, watts in zip(DRIVER_CHANNELS[2:], powers, strict=True)
        ]
        decay = exp(-dt / tau)
        signal = previous = 0.0
        for frame in reference["frames"]:
            heater = frame["electrical_heaters"]
            surface = heater["exterior_surface_temperatures_k"]
            physical = (surface[0][1] + surface[1][1]) / 2.0
            equilibrium = (1 - mount_fraction) * physical + mount_fraction * mount
            if frame["time_s"] == 0:
                signal = equilibrium
            else:
                signal = (decay * signal + (1 - decay) * previous
                          + (1 - (1 - decay) * tau / dt) * (equilibrium - previous))
            previous = equilibrium
            time = frame["time_s"] - prehistory
            if time >= 0:
                expected[time] = physical, signal, surface[2][1], surface[3][1]
                samples.extend((KITTelemetrySample(time - 0.125, name, signal, 0.001),
                                KITTelemetrySample(time, upstream, surface[2][1]),
                                KITTelemetrySample(time, downstream, surface[3][1])))

        replay = dispatch_calculation(_ENDPOINT, controls | {
            "samples": [asdict(sample) for sample in samples],
            "heater_exterior_probes": probes,
            "prehistory_duration_s": prehistory, "clock_offsets_s": {name: 0.125},
            "temperature_sensor_response": {name: {"time_constant_s": tau, "mount_conductance_fraction": mount_fraction,
                                                    "mount_temperature_k": mount}},
            "include_diagnostics": True,
        })
        self.assertEqual(replay["settings"]["heater_exterior_probes"], probes)
        reported = {channel["channel"]: channel for channel in replay["channels"]}
        for key, channel in reported.items():
            self.assertAlmostEqual(channel["rmse"], 0.0, places=10)
            for point in channel["points"]:
                physical, signal, left_face, right_face = expected[point["time_s"]]
                if key == name:
                    self.assertAlmostEqual(point["physical_prediction"], physical, places=11)
                    self.assertAlmostEqual(point["predicted"], signal, places=11)
                else:
                    self.assertAlmostEqual(point["predicted"], left_face if key == upstream else right_face, places=11)
        self.assertEqual(reported[name]["within_reported_uncertainty"], len(expected))
        self.assertGreater(reported[name]["physical_rmse"], 0.1)
        self.assertGreater(expected[0.0][2] - expected[0.0][3], 5.0)
        self.assertLess(replay["largest_energy_residual_j"], 1e-6)

    @unittest.skipUnless(find_spec("scipy"), "requires the wall-layers extra")
    def test_measured_nickel_bore_does_not_rescale_recorded_power(self) -> None:
        powers = [200.0, 100.0, 0.0, 0.0, 0.0, 0.0]
        samples = _inputs()[:2] + [KITTelemetrySample(0.0, name, power)
                                  for name, power in zip(DRIVER_CHANNELS[2:], powers, strict=True)]
        samples.append(KITTelemetrySample(0.5, _OUTLET, 291.0))
        controls = {
            "duration_s": 0.5, "time_step_s": 0.25, "axial_cells": 8, "radial_cells": 2, "harmonics": 8,
            "heater_contact_resistance_m2_k_w": 3.2258e-5,
            "nickel_dimensions": {"inner_diameter_m": 0.0173},
            "unheated_ambient_heat_transfer_coefficients_w_m2_k": [30.0, 15.0],
        }
        replay = dispatch_calculation(_ENDPOINT, controls | {
            "samples": [asdict(row) for row in samples], "include_diagnostics": True,
        })
        transient = dispatch_calculation("/api/v1/kit-water-transient", controls | {
            "heater_input_mode": "electrical",
            "stages": [{"time_s": 0.0, "inlet_temperature_k": 291.0, "mass_flow_kg_s": 0.12,
                        "heater_powers_w": powers}],
        })
        self.assertEqual(replay["diagnostics"]["geometry"], transient["geometry"])
        self.assertEqual(replay["settings"]["nickel_wall_profile"], transient["nickel_wall_profile"])
        self.assertEqual(replay["settings"]["unheated_ambient_heat_transfer_coefficients_w_m2_k"], [30.0, 15.0])
        self.assertEqual(transient["nickel_wall_profile"], "drawn")
        self.assertAlmostEqual(transient["geometry"]["inner_diameter_m"], 0.0173)
        self.assertAlmostEqual(replay["diagnostics"]["frames"][-1]["commanded_electrical_power_w"], sum(powers))
        last = transient["frames"][-1]
        self.assertAlmostEqual(last["heater_energy_j"], 150.0)
        self.assertAlmostEqual(last["energy_residual_j"], 0.0, delta=1e-6)
        self.assertEqual(replay["channels"][0]["points"][-1]["predicted"], last["outlet_temperature_k"])
        with self.assertRaisesRegex(InputError, "exceeds the drawn heater bore"):
            dispatch_calculation(_ENDPOINT, controls | {
                "samples": [asdict(row) for row in samples],
                "nickel_dimensions": {"inner_diameter_m": 0.0173, "outer_diameter_m": 0.0201},
            })

    def test_mixer_delay_tracks_displaced_mass_and_interpolates_enthalpy(self) -> None:
        mixer = _OutletTransport(1.0, 100.0)
        self.assertEqual(mixer.advance(0.25, 110.0), 100.0)
        self.assertEqual(mixer.advance(0.75, 140.0), 100.0)
        self.assertEqual(mixer.advance(0.50, 160.0), 120.0)
        self.assertEqual(mixer.advance(1.00, 200.0), 160.0)

    def test_outlet_transport_preserves_discontinuous_parcels_by_mass(self) -> None:
        mixer = _OutletTransport(0.5, 100.0)
        self.assertEqual(mixer.advance_parcels([_OutletParcel(1.0, 150.0, 200.0)]), 175.0)
        self.assertEqual(mixer.advance_parcels([_OutletParcel(0.5, 300.0, 350.0)]), 300.0)
        self.assertEqual(mixer.advance_parcels([_OutletParcel(0.25, 350.0, 375.0)]), 325.0)

    @unittest.skipUnless(find_spec("scipy"), "requires the wall-layers extra")
    def test_advected_outlet_replay_feeds_nickel_and_delayed_mixer_observations(self) -> None:
        times = [i * 0.25 for i in range(29)]
        rows = _inputs() + [KITTelemetrySample(0.5, DRIVER_CHANNELS[0], 296.0)]
        rows.extend(KITTelemetrySample(time, channel, 291.0)
                    for time in times for channel in (_OUTLET, MIXED_OUTLET_CHANNEL))
        controls = {"duration_s": 7.0, "time_step_s": 0.25, "axial_cells": 12, "radial_cells": 2, "harmonics": 8,
                    "advection_scheme": "superbee_remap", "outlet_temperature_model": "advected_face",
                    "axial_dispersion_model": "taylor",
                    "heater_contact_resistance_m2_k_w": 3.2258e-5}
        replay = dispatch_calculation(_ENDPOINT, controls | {
            "samples": [asdict(row) for row in rows], "outlet_hold_up_volume_m3": 0.00025,
            "include_diagnostics": True,
            "temperature_sensor_response": {_OUTLET: {"time_constant_s": 0.5}},
        })
        transient = dispatch_calculation("/api/v1/kit-water-transient", controls | {
            "heater_input_mode": "electrical", "sample_interval_s": 0.25,
            "stages": [{"time_s": time, "inlet_temperature_k": temperature,
                        "mass_flow_kg_s": 0.12, "heater_powers_w": [0.0] * 6}
                       for time, temperature in ((0.0, 291.0), (0.5, 296.0))],
        })
        channels = {channel["channel"]: channel["points"] for channel in replay["channels"]}
        nickel = [point["physical_prediction"] for point in channels[_OUTLET]]
        mixed = [point["predicted"] for point in channels[MIXED_OUTLET_CHANNEL]]
        self.assertEqual(replay["settings"]["outlet_temperature_model"], "advected_face")
        self.assertEqual(replay["settings"]["advection_scheme"], "superbee_remap")
        self.assertEqual(replay["settings"]["axial_dispersion_model"], "taylor")
        self.assertGreater(transient["frames"][-1]["applied_axial_diffusivity_m2_s"], 0.0)
        self.assertEqual(replay["diagnostics"]["frames"][-1]["applied_axial_diffusivity_m2_s"],
                         transient["frames"][-1]["applied_axial_diffusivity_m2_s"])
        self.assertEqual(nickel, [frame["outlet_temperature_k"] for frame in transient["frames"]])
        self.assertGreater(max(a - b for a, b in zip(nickel, mixed, strict=True)), 0.2)
        self.assertLess(channels[_OUTLET][-1]["predicted"], nickel[-1])
        self.assertLess(replay["largest_energy_residual_j"], 1e-5)
        with self.assertRaisesRegex(InputError, "requires limited_remap"):
            dispatch_calculation(_ENDPOINT, controls | {
                "samples": [asdict(row) for row in rows if row.channel != MIXED_OUTLET_CHANNEL],
                "advection_scheme": "implicit_upwind",
            })

    @unittest.skipUnless(find_spec("scipy"), "requires the wall-layers extra")
    def test_piece_telemetry_preserves_equal_total_redistribution_and_calorimetry(self) -> None:
        power = [300.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        off = [0.0] * 6
        initial = [power, off]
        shifted = [off, power]
        rows = _inputs()[:2]
        for time, powers in ((0.0, initial), (1.0, shifted)):
            rows.extend(KITTelemetrySample(time, channel, watts, 0.25)
                        for channels, values in zip(PIECE_POWER_CHANNELS, powers, strict=True)
                        for channel, watts in zip(channels, values, strict=True))
        rows.extend(KITTelemetrySample(time, _OUTLET, 291.0) for time in (0.0, 1.0, 2.0))
        controls = {"duration_s": 2.0, "time_step_s": 0.25, "axial_cells": 8, "harmonics": 8,
                    "heater_contact_resistance_m2_k_w": 3.2258e-5, "heater_axial_conductance_w_k": 4.0,
                    "heater_separator_conductance_w_k": 7.0, "heater_separator_heat_capacity_j_k": 300.0,
                    "heater_axial_cells_per_piece": 3, "heater_aluminum_conductivity_w_m_k": 160.0,
                    "heater_exterior": {"convection_model": "still_air_horizontal_cylinder", "emissivity": 0.2,
                                        "insulation_thickness_m": 0.02, "insulation_conductivity_w_m_k": 0.04,
                                        "insulation_volumetric_heat_capacity_j_m3_k": 56_725.0},
                    "heater_radial_model": "two_layer"}
        replay = dispatch_calculation(_ENDPOINT, controls | {
            "samples": [asdict(row) for row in rows], "include_diagnostics": True,
            "maximum_calorimetry_gap_s": 1.01,
        })
        direct = dispatch_calculation("/api/v1/kit-water-transient", controls | {
            "heater_input_mode": "electrical",
            "stages": [{"time_s": time, "inlet_temperature_k": 291.0, "mass_flow_kg_s": 0.12,
                        "heater_powers_by_piece_w": powers} for time, powers in ((0.0, initial), (1.0, shifted))],
        })
        self.assertEqual(replay["settings"]["heater_command_layout"], "axial_pieces")
        self.assertEqual(replay["settings"]["heater_axial_conductance_w_k"], 4.0)
        self.assertEqual(replay["settings"]["heater_axial_cells_per_piece"], 3)
        self.assertEqual(replay["settings"]["heater_aluminum_conductivity_w_m_k"], 160.0)
        self.assertEqual(replay["settings"]["heater_axial_cell_centers_m"], direct["heater_axial_cell_centers_m"])
        self.assertEqual(replay["settings"]["heater_exterior"]["emissivity"], 0.2)
        self.assertEqual(replay["settings"]["heater_radial_resistance"], direct["heater_radial_resistance"])
        self.assertEqual(replay["settings"]["heater_radial_storage"], direct["heater_radial_storage"])
        commands = replay["diagnostics"]["power_commands"]
        self.assertEqual([item["time_s"] for item in commands], [0.0, 1.0, 2.0])
        self.assertEqual([item["commanded_electrical_power_w"] for item in commands], [300.0] * 3)
        self.assertEqual([item["commanded_power_by_piece_w"] for item in commands], [initial, shifted, shifted])
        energy = replay["recorded_calorimetry"][0]
        self.assertEqual(energy["recorded_electrical_energy_j"], 600.0)
        self.assertEqual(energy["measurement_ranges"]["electrical_energy"], {"lower_j": 599.5, "upper_j": 606.0})
        self.assertAlmostEqual(direct["frames"][-1]["heater_energy_j"], 600.0)
        self.assertEqual(replay["diagnostics"]["frames"][-1]["modeled_contact_power_by_piece_w"],
                         direct["frames"][-1]["electrical_heaters"]["contact_power_by_piece_w"])
        axial_flow = replay["diagnostics"]["frames"][-1]["modeled_axial_heat_flow_by_sector_w"]
        self.assertEqual(axial_flow, direct["frames"][-1]["electrical_heaters"]["axial_heat_flow_by_sector_w"])
        self.assertNotEqual(axial_flow[0], 0.0)
        self.assertEqual(replay["diagnostics"]["frames"][-1]["modeled_heater_axial_cell_temperatures_k"],
                         direct["frames"][-1]["electrical_heaters"]["axial_cell_temperatures_k"])
        self.assertEqual(replay["diagnostics"]["frames"][-1]["modeled_heater_exterior_heat_loss_by_axial_cell_w"],
                         direct["frames"][-1]["electrical_heaters"]["exterior_heat_loss_by_axial_cell_w"])
        self.assertEqual(replay["diagnostics"]["frames"][-1]["modeled_aluminum_bore_temperatures_k"],
                         direct["frames"][-1]["electrical_heaters"]["aluminum_bore_temperatures_k"])
        self.assertEqual(replay["diagnostics"]["frames"][-1]["modeled_heater_radial_layer_temperatures_k"],
                         direct["frames"][-1]["electrical_heaters"]["radial_layer_temperatures_k"])
        final_frame = direct["frames"][-1]
        final_heater = final_frame["electrical_heaters"]
        for key in ("stored_insulation_energy_j", "insulation_temperatures_k", "heat_into_insulation_by_axial_cell_w",
                    "exterior_convection_coefficients_w_m2_k"):
            self.assertEqual(replay["diagnostics"]["frames"][-1][f"modeled_{key}"], final_heater[key])
        self.assertGreater(final_heater["stored_insulation_energy_j"], 0.0)
        expected_storage = sum(final_frame[key] for key in ("stored_fluid_energy_j", "stored_wall_energy_j")) + sum(
            final_heater[key] for key in ("stored_heater_energy_j", "stored_separator_energy_j", "stored_insulation_energy_j")
        )
        self.assertAlmostEqual(energy["nickel_model"]["modeled_storage_change_j"], expected_storage, places=7)
        self.assertLess(replay["largest_energy_residual_j"], 1e-6)
        for bad_rows, message in ((rows + [_inputs()[2]], "either six sector total"),
                                  ([row for row in rows if row.channel != PIECE_POWER_CHANNELS[1][5]], "needs a sample")):
            with self.subTest(message=message), self.assertRaisesRegex(InputError, message):
                dispatch_calculation(_ENDPOINT, controls | {"samples": [asdict(row) for row in bad_rows]})

    def test_mixer_observation_requires_positive_installed_water_volume(self) -> None:
        rows = _inputs() + [KITTelemetrySample(0.5, MIXED_OUTLET_CHANNEL, 291.0)]
        for volume in (None, 0.0, -1.0):
            with self.subTest(volume=volume), self.assertRaises(InputError) as raised:
                replay_kit_water(rows, duration_s=1.0, electrical_heater=_ASSEMBLY, outlet_hold_up_volume_m3=volume)
            self.assertEqual(raised.exception.field, "outlet_hold_up_volume_m3")

    def test_thermal_mixer_matches_the_implicit_two_capacity_balance(self) -> None:
        import numpy as np
        from scipy.optimize import brentq

        isobar = wall_fluid_isobar("water", 150000.0)
        inlet, initial, ambient = 291.4, 291.0, 290.9
        water_mass, metal_capacity, water_rate, air_rate = 0.06, 35.0, 18.0, 5.0
        dt, flow = 0.25, 0.12
        config = KITOutletMixer(metal_capacity, water_rate, air_rate, axial_cells=1)
        model = _ThermalOutletMixer(config, water_mass, isobar, ambient, initial, brentq)
        h_in = isobar.enthalpy_at_temperature(inlet)
        h_initial = isobar.enthalpy_at_temperature(initial)
        cp = (h_in - h_initial) / (inlet - initial)
        water_capacity = water_mass * cp
        matrix = np.array([[water_capacity / dt + flow * cp + water_rate, -water_rate],
                           [-water_rate, metal_capacity / dt + water_rate + air_rate]])
        expected = np.zeros(2)
        for _ in range(12):
            expected = np.linalg.solve(matrix, [
                water_capacity / dt * expected[0] + flow * cp * (inlet - initial),
                metal_capacity / dt * expected[1] + air_rate * (ambient - initial),
            ])
            actual_h = model.advance(dt, flow * dt, h_in)
            self.assertAlmostEqual(actual_h, h_initial + cp * expected[0], places=8)
            self.assertAlmostEqual(model.sample().metal_temperature_k[0], initial + expected[1], places=11)
        self.assertLess(model.largest_residual_j, 1e-8)

    def test_thermal_mixer_replay_closes_calorimetry_at_the_measured_boundary(self) -> None:
        channel = MIXED_OUTLET_CHANNEL
        times = (0.0, 0.5, 1.0, 4.0, 4.5)
        inputs = _inputs() + [KITTelemetrySample(4.5, DRIVER_CHANNELS[1], 0.145)]
        samples = inputs + [KITTelemetrySample(time, observation, temperature) for time in times
                            for observation, temperature in ((channel, 298.0), (_OUTLET, 303.0))]
        payload = {
            "duration_s": 4.5, "time_step_s": 0.25, "axial_cells": 8, "harmonics": 8,
            "heater_contact_resistance_m2_k_w": 3.2258e-5, "mass_flow_interpolation": "linear",
            "ambient_temperature_k": 285.0, "initial_temperature_profiles": {"water_axial": [[0.0, 303.0]]},
            "samples": [asdict(sample) for sample in samples], "maximum_calorimetry_gap_s": 0.6,
            "outlet_mixer": {"metal_heat_capacity_j_k": 180.0, "water_to_metal_conductance_w_k": 25.0,
                             "metal_to_ambient_conductance_w_k": 4.0, "axial_cells": 3,
                             "initial_water_temperature_k": 298.0, "initial_metal_temperature_k": 294.0},
            "temperature_sensor_response": {channel: {"time_constant_s": 0.4}}, "include_diagnostics": True,
        }
        with self.assertRaisesRegex(InputError, "Specify the installed liquid volume"):
            dispatch_calculation(_ENDPOINT, payload)
        for advection in ("implicit_upwind", "limited_remap", "superbee_remap"):
            with self.subTest(advection=advection):
                report = dispatch_calculation(_ENDPOINT, payload | {
                    "advection_scheme": advection, "outlet_hold_up_volume_m3": 0.00016,
                    "outlet_temperature_model": "cell_average" if advection == "implicit_upwind" else "advected_face",
                })
                outlet = report["outlet_transport"]
                self.assertEqual(outlet["mixer_state_at_comparison_start"]["water_temperature_k"], [298.0] * 3)
                self.assertEqual(outlet["mixer_state_at_comparison_start"]["metal_temperature_k"], [294.0] * 3)
                indication = next(item for item in report["channels"] if item["channel"] == channel)
                self.assertAlmostEqual(indication["points"][0]["predicted"], 298.0, places=10)
                self.assertLess(outlet["largest_mixer_energy_residual_j"], 1e-7)
                self.assertGreater(outlet["final_mixer_state"]["ambient_loss_j"], 0.0)
                ledgers = {item["outlet_channel"]: item for item in report["recorded_calorimetry"]}
                ledger = ledgers[channel]
                self.assertEqual(ledger["included_intervals"], [[0.0, 0.5], [0.5, 1.0], [4.0, 4.5]])
                full = ledger["post_mixer_model"]
                balance = (full["modeled_electrical_energy_j"] - full["modeled_water_enthalpy_gain_j"]
                           - full["modeled_storage_change_j"] - full["modeled_ambient_loss_j"])
                self.assertAlmostEqual(balance, full["modeled_balance_residual_j"], places=8)
                self.assertLess(abs(balance), 1e-6)
                self.assertIsNone(ledger["nickel_model"])
                self.assertNotEqual(full["modeled_water_enthalpy_gain_j"],
                                    ledgers[_OUTLET]["nickel_model"]["modeled_water_enthalpy_gain_j"])
                self.assertEqual(report["diagnostics"]["frames"][-1]["outlet_mixer_state"], outlet["final_mixer_state"])

    def test_prehistory_requires_earliest_drivers_checks_hold_age_and_preserves_precision(self) -> None:
        observation = KITTelemetrySample(0.5, _OUTLET, 291.0)
        cases = (
            (_inputs() + [observation], {"prehistory_duration_s": -1.0}, "prehistory_duration_s"),
            (_inputs() + [observation], {"prehistory_duration_s": 4.0}, "samples"),
            (_inputs(-4.0) + _inputs() + [observation],
             {"prehistory_duration_s": 4.0, "maximum_input_hold_s": 2.0}, "maximum_input_hold_s"),
            (_inputs(-1e16) + [observation], {"prehistory_duration_s": 1e16}, "prehistory_duration_s"),
        )
        for rows, settings, field in cases:
            with self.subTest(settings=settings), self.assertRaises(InputError) as raised:
                replay_kit_water(rows, duration_s=1.0, electrical_heater=_ASSEMBLY, **settings)
            self.assertEqual(raised.exception.field, field)

    def test_sensor_response_matches_constant_and_ramp_solutions(self) -> None:
        duration, tau = 3.25, 2.0
        decay = exp(-duration / tau)
        self.assertAlmostEqual(_first_order_response_step(290.0, 300.0, 300.0, duration, tau), 300.0 - 10.0 * decay)
        ramp = 2.0
        expected = 290.0 + ramp * (duration - tau * (1.0 - decay))
        self.assertAlmostEqual(_first_order_response_step(290.0, 290.0, 290.0 + ramp * duration, duration, tau), expected)
        self.assertEqual(_first_order_response_step(290.0, 290.0, 300.0, 1.0, 1e308), 290.0)

    def test_pressure_sensor_tracks_analytic_ramp_across_damping_regimes(self) -> None:
        import numpy as np
        from scipy.linalg import expm

        frequency, slope = 2.5, -61.0
        for damping in (0.3, 1.0, 2.0):
            with self.subTest(damping=damping):
                lag_offset = 2 * damping * slope / (2 * pi * frequency)
                response = KITPressureSensorResponse(frequency, damping, -18.0 - lag_offset, slope)
                probe = _FilteredPressure(response, -18.0, np, expm)
                time = 0.0
                for dt in (0.00000001, 0.25, 1.0, 0.073):
                    probe.advance(-18.0 + slope * time, -18.0 + slope * (time + dt), dt)
                    time += dt
                    self.assertAlmostEqual(probe.value, -18.0 + slope * time - lag_offset, places=10)

    def test_matched_impulse_line_reproduces_the_continuous_loaded_line(self) -> None:
        import cmath

        import numpy as np
        from scipy.linalg import expm

        reference, temperature = 150000.0, 293.15
        water = wall_fluid_isobar("water", reference).at_temperature(temperature)
        length, diameter, thickness, modulus = 0.3, 0.001, 0.001, 5e6
        terminal_gas, diaphragm = 2e-8, 4e-15
        area = pi * diameter**2 / 4.0
        wave = sqrt(1.0 / (1.0 / water.sound_speed_m_s**2 + water.density_kg_m3 * diameter / (modulus * thickness)))
        inertance = water.density_kg_m3 * length / area
        resistance = 128.0 * water.viscosity_pa_s * length / (pi * diameter**4)
        line_compliance = area * length / (water.density_kg_m3 * wave**2)
        terminal = terminal_gas / reference + 2.0 * diaphragm
        errors = []
        for cells in (8, 16, 32):
            line = _ImpulseLinePressure(KITPressureImpulseLine(
                length, diameter, wall_thickness_m=thickness, wall_youngs_modulus_pa=modulus,
                trapped_gas_volume_m3=terminal_gas, diaphragm_compliance_m3_pa=diaphragm, axial_cells=cells,
            ), water, temperature, reference, 100.0, np, expm)
            self.assertAlmostEqual(line.properties.effective_wave_speed_m_s, wave, places=10)
            self.assertAlmostEqual(abs(line.transfer(0.0)), 1.0, places=10)
            self.assertAlmostEqual(line.properties.added_terminal_compliance_m3_pa, terminal, places=18)
            deviations = []
            for frequency in (2.0, 5.0, 12.0, 18.0):
                s = 2j * pi * frequency
                series_impedance = resistance + s * inertance
                gamma_length = cmath.sqrt(series_impedance * s * line_compliance)
                gain = 1.0 / (cmath.cosh(gamma_length) + s * terminal * series_impedance * cmath.sinh(gamma_length) / gamma_length)
                deviations.append(abs(line.transfer(frequency) - gain))
            errors.append(max(deviations))
        self.assertLess(errors[2], errors[1] * 0.27)
        self.assertLess(errors[1], errors[0] * 0.27)

    def test_viscous_impulse_line_converges_to_the_harmonic_pipe_solution(self) -> None:
        import numpy as np
        from scipy.linalg import expm
        from scipy.special import ive

        reference, temperature = 150000.0, 293.15
        water = wall_fluid_isobar("water", reference).at_temperature(temperature)
        length, diameter, wave, cells = 0.150, 0.001, 47.0, 8
        radius = diameter / 2.0
        terminal_gas = 1e-8
        inertance = water.density_kg_m3 * length / (pi * radius**2)
        compliance = length**2 / (inertance * wave**2)
        diffusion_rate = water.viscosity_pa_s / (water.density_kg_m3 * radius**2)
        frequencies = (15.0, 45.0, 100.0, 180.0)
        analytical = []
        for frequency in frequencies:
            s = 2j * pi * frequency
            argument = np.sqrt(s / diffusion_rate)
            impedance = inertance * s * ive(0, argument) / ive(2, argument) / cells
            admittance = s * (compliance / (2 * cells) + terminal_gas / reference)
            gain = 1.0 + 0j
            for _ in range(cells):
                segment_gain = 1.0 / (1.0 + impedance * admittance)
                gain *= segment_gain
                admittance = s * compliance / cells + admittance * segment_gain
            analytical.append(gain)

        errors = []
        for modes in (0, 2, 4, 8, 16):
            line = _ImpulseLinePressure(KITPressureImpulseLine(
                length, diameter, effective_wave_speed_m_s=wave, axial_cells=cells,
                trapped_gas_volume_m3=terminal_gas, viscous_radial_modes=modes,
            ), water, temperature, reference, 100.0, np, expm)
            self.assertAlmostEqual(abs(line.transfer(0.0)), 1.0, places=12)
            line.advance(100.0, 100.0, 1.0)
            self.assertEqual(line.value, 100.0)
            errors.append(max(abs(line.transfer(frequency) - expected)
                              for frequency, expected in zip(frequencies, analytical, strict=True)))
        for coarser, finer in pairwise(errors):
            self.assertLess(finer, 0.5 * coarser)
        self.assertLess(errors[-1], 1e-4)

        frequency = frequencies[1]
        samples_per_cycle = 360
        step = 1.0 / (samples_per_cycle * frequency)
        phases = 2.0 * pi * np.arange(40 * samples_per_cycle + 1) / samples_per_cycle
        forcing = 100.0 + 3.0 * np.sin(phases)
        observed = []
        for initial, final in pairwise(forcing):
            line.advance(initial, final, step)
            observed.append(line.value)
        gain = 2j * np.mean((np.array(observed[-samples_per_cycle:]) - 100.0)
                            * np.exp(-1j * phases[-samples_per_cycle:])) / 3.0
        # Linear input interpolation attenuates the fundamental by sinc squared.
        expected_gain = analytical[1] * np.sinc(1.0 / samples_per_cycle)**2
        self.assertLess(abs(gain - expected_gain), 1e-5)

    def test_impulse_line_sections_match_cascaded_continuous_tubes(self) -> None:
        import numpy as np
        from scipy.linalg import expm
        from scipy.special import ive

        reference, temperature = 150000.0, 293.15
        water = wall_fluid_isobar("water", reference).at_temperature(temperature)
        geometry = ((0.035, 0.0008, 1000.0), (0.2, 0.0018, 80.0), (0.055, 0.0012, 240.0))
        frequencies = (5.0, 15.0, 30.0, 50.0, 65.0)
        gas_volume = 3e-8
        scale = 1e11
        analytical = []
        for frequency in frequencies:
            s = 2j * pi * frequency
            matrix = np.eye(2, dtype=complex)
            for length, diameter, speed in geometry:
                area = pi * diameter**2 / 4.0
                inertia = water.density_kg_m3 * length / area
                compliance = length**2 / (inertia * speed**2)
                diffusion = 4.0 * water.viscosity_pa_s / (water.density_kg_m3 * diameter**2)
                root = np.sqrt(s / diffusion)
                series = s * inertia * ive(0, root) / ive(2, root)
                matrix = matrix @ expm(np.array([[0j, series / scale], [s * compliance * scale, 0j]]))
            analytical.append(1.0 / (matrix[0, 0] + matrix[0, 1] * s * gas_volume / reference * scale))

        errors = []
        for refinement in (1, 2, 4):
            upstream, main, downstream = [KITPressureLineSection(
                length, diameter, axial_cells=cells * refinement, effective_wave_speed_m_s=speed,
            ) for (length, diameter, speed), cells in zip(geometry, (2, 6, 2), strict=True)]
            config = KITPressureImpulseLine(
                main.length_m, main.inner_diameter_m, effective_wave_speed_m_s=main.effective_wave_speed_m_s,
                axial_cells=main.axial_cells, upstream_sections=(upstream,), downstream_sections=(downstream,),
                trapped_gas_volume_m3=gas_volume, viscous_radial_modes=16,
            )
            line = _ImpulseLinePressure(config, water, temperature, reference, 100.0, np, expm)
            self.assertAlmostEqual(line.properties.transit_time_s, sum(length / speed for length, _, speed in geometry))
            self.assertAlmostEqual(abs(line.transfer(0.0)), 1.0, places=12)
            errors.append(max(abs(line.transfer(frequency) - expected)
                              for frequency, expected in zip(frequencies, analytical, strict=True)))
        for coarser, finer in pairwise(errors):
            self.assertLess(finer, 0.3 * coarser)
        self.assertLess(errors[-1], 0.01)

    def test_impulse_line_wall_creep_adds_frequency_dependent_storage(self) -> None:
        import numpy as np
        from scipy.linalg import expm

        reference, temperature = 150000.0, 293.15
        water = wall_fluid_isobar("water", reference).at_temperature(temperature)
        length, diameter, initial = 0.15, 0.001, -30.0
        instant_wall = 2e-12
        terms = (KITPressureWallCreepTerm(4e-12, 0.003), KITPressureWallCreepTerm(2e-12, 0.05))
        line = _ImpulseLinePressure(KITPressureImpulseLine(
            length, diameter, axial_cells=1, instantaneous_wall_area_compliance_m2_pa=instant_wall, wall_creep_terms=terms,
        ), water, temperature, reference, initial, np, expm)
        area = pi * diameter**2 / 4.0
        inertia = water.density_kg_m3 * length / area
        resistance = 128.0 * water.viscosity_pa_s * length / (pi * diameter**4)
        instant = length * (area / (water.density_kg_m3 * water.sound_speed_m_s**2) + instant_wall)
        self.assertAlmostEqual(line.properties.line_compliance_m3_pa / instant, 1.0, places=12)
        self.assertAlmostEqual(line.properties.retarded_wall_compliance_m3_pa / (6e-12 * length), 1.0, places=12)
        for frequency in (0.0, 0.1, 5.0, 40.0, 100.0):
            s = 2j * pi * frequency
            dynamic_storage = instant + length * sum(t.area_compliance_m2_pa / (1.0 + s * t.retardation_time_s) for t in terms)
            expected = 1.0 / (1.0 + (resistance + s * inertia) * s * dynamic_storage / 2.0)
            self.assertAlmostEqual(abs(line.transfer(frequency) - expected), 0.0, places=12)
        line.advance(initial, initial, 0.1)
        self.assertEqual(line.value, initial)
        line.advance(50.0, 50.0, 0.0001)
        self.assertLess(abs(line.value - initial), 1.0)
        line.advance(50.0, 50.0, 1.0)
        self.assertAlmostEqual(line.value, 50.0, places=6)

    def test_paired_impulse_line_matches_terminal_volume_balance(self) -> None:
        import numpy as np
        from scipy.linalg import expm

        reference, temperature = 150000.0, 293.15
        water = wall_fluid_isobar("water", reference).at_temperature(temperature)
        diaphragm = 3e-14
        high = KITPressureImpulseLine(0.1, 0.001, axial_cells=1, effective_wave_speed_m_s=50.0)
        low = KITPressureImpulseLine(0.2, 0.0015, axial_cells=1, effective_wave_speed_m_s=70.0)
        high_leg = _ImpulseLinePressure(high, water, temperature, reference, 0.0, np, expm)
        low_leg = _ImpulseLinePressure(low, water, temperature, reference, 0.0, np, expm)
        unequal = _ImpulseLinePairPressure(high_leg, low_leg, diaphragm, reference, 0.0, np, expm)
        equal = _ImpulseLinePairPressure(high_leg, high_leg, diaphragm, reference, 0.0, np, expm)
        matched = _ImpulseLinePressure(replace(high, diaphragm_compliance_m3_pa=diaphragm),
                                       water, temperature, reference, 0.0, np, expm)
        for frequency in (0.0, 10.0, 50.0, 100.0):
            s = 2j * pi * frequency
            matrix = np.eye(2, dtype=complex)
            for i, config in enumerate((high, low)):
                area = pi * config.inner_diameter_m**2 / 4.0
                assert config.effective_wave_speed_m_s is not None
                storage = area * config.length_m / (2.0 * water.density_kg_m3 * config.effective_wave_speed_m_s**2)
                inertia = water.density_kg_m3 * config.length_m / area
                resistance = 8.0 * pi * water.viscosity_pa_s * config.length_m / area**2
                series = s * (resistance + s * inertia)
                matrix[i, i] += series * (storage + diaphragm)
                matrix[i, 1 - i] -= series * diaphragm
            expected = np.linalg.solve(matrix.T, np.array([1.0, -1.0]))
            self.assertLess(float(np.max(np.abs(unequal.transfer(frequency) - expected))), 1e-12)
            first, second = equal.transfer(frequency)
            self.assertAlmostEqual(abs(first + second), 0.0, places=12)
            self.assertAlmostEqual(abs((first - second) / 2.0 - matched.transfer(frequency)), 0.0, places=12)
        unequal.advance(0.0, 0.0, 0.003, reference + 500.0)
        self.assertGreater(unequal.value, 100.0)
        unequal.advance(0.0, 0.0, 3.0, reference + 500.0)
        self.assertAlmostEqual(unequal.value, 0.0, places=6)

    def test_polytropic_terminal_gas_matches_conserved_liquid_volume(self) -> None:
        import numpy as np
        from scipy.integrate import solve_ivp
        from scipy.linalg import expm
        from scipy.optimize import brentq

        reference, temperature = 150000.0, 293.15
        water = wall_fluid_isobar("water", reference).at_temperature(temperature)
        geometry = KITPressureImpulseLine(0.15, 0.001, axial_cells=1, effective_wave_speed_m_s=45.0)
        gas_volume, exponent, diaphragm = 5e-9, 1.2, 1e-14
        gas_leg = replace(geometry, trapped_gas_volume_m3=gas_volume, gas_compression_exponent=exponent)
        high = _ImpulseLinePressure(gas_leg, water, temperature, reference, 0.0, np, expm)
        low = _ImpulseLinePressure(geometry, water, temperature, reference, 0.0, np, expm)
        nonlinear = _ImpulseLinePairPressure(high, low, diaphragm, reference, 0.0, np, expm, terminal_gas_model="polytropic")

        area = pi * geometry.inner_diameter_m**2 / 4.0
        inertance = water.density_kg_m3 * geometry.length_m / area
        resistance = 8.0 * pi * water.viscosity_pa_s * geometry.length_m / area**2
        liquid_storage = area * geometry.length_m / (2.0 * water.density_kg_m3 * 45.0**2)
        tap_pressure, span, duration = 190000.0, 2500.0, 0.025

        def terminal_pressures(high_volume: float, low_volume: float) -> tuple[float, float]:
            def low_offset(high_offset: float) -> float:
                return (low_volume + diaphragm * high_offset) / (liquid_storage + diaphragm)

            def volume_residual(high_offset: float) -> float:
                gas_displacement = gas_volume * (1.0 - (reference / (reference + high_offset))**(1.0 / exponent))
                return (liquid_storage * high_offset + gas_displacement + diaphragm * (high_offset - low_offset(high_offset))
                        - high_volume)

            high_offset = brentq(volume_residual, -0.95 * reference, 3.0 * reference)
            return reference + high_offset, reference + low_offset(high_offset)

        def volume_rates(time: float, state: np.ndarray) -> tuple[float, float, float, float]:
            high_q, low_q, high_volume, low_volume = state
            high_p, low_p = terminal_pressures(high_volume, low_volume)
            return ((tap_pressure - high_p - resistance * high_q) / inertance,
                    (tap_pressure - span * time / duration - low_p - resistance * low_q) / inertance, high_q, low_q)

        times = np.linspace(0.0, duration, 21)
        solution = solve_ivp(volume_rates, (0.0, duration), np.zeros(4), t_eval=times, method="DOP853", rtol=1e-11, atol=1e-19)
        self.assertTrue(solution.success)
        for i, (begin, end) in enumerate(pairwise(times), start=1):
            nonlinear.advance(span * begin / duration, span * end / duration, end - begin, tap_pressure)
            high_p, low_p = terminal_pressures(*solution.y[2:, i])
            self.assertAlmostEqual(nonlinear.value, high_p - low_p, delta=2e-4)

        linear = _ImpulseLinePairPressure(high, low, diaphragm, reference, 0.0, np, expm)
        small_signal = _ImpulseLinePairPressure(high, low, diaphragm, reference, 0.0, np, expm, terminal_gas_model="polytropic")
        for _ in range(20):
            linear.advance(0.0, 0.0, 0.001, reference + 5.0)
            small_signal.advance(0.0, 0.0, 0.001, reference + 5.0)
            self.assertAlmostEqual(small_signal.value, linear.value, delta=1e-3)
        equal_gas = _ImpulseLinePairPressure(high, high, diaphragm, reference, 0.0, np, expm, terminal_gas_model="polytropic")
        equal_gas.advance(0.0, 0.0, duration, tap_pressure)
        self.assertAlmostEqual(equal_gas.value, 0.0, places=7)

    def test_paired_impulse_line_replays_a_measured_common_pressure_step(self) -> None:
        times = (0.0, 0.02, 0.023, 0.05, 0.12)
        channel = "pressure.upstream_tap_absolute_pa"
        observations = [KITTelemetrySample(t, _RAW, 1.0) for t in times]
        reference = [KITTelemetrySample(0.0, channel, 150000.0), KITTelemetrySample(0.02, channel, 150500.0)]
        adapter = {"tap_bore_diameter_m": 0.022, "straight_length_m": 0.12}
        high = {"length_m": 0.05, "inner_diameter_m": 0.001, "effective_wave_speed_m_s": 40.0, "axial_cells": 4}
        low = {**high, "length_m": 0.25}
        controls = {"duration_s": 0.12, "heater_contact_resistance_m2_k_w": 3.2258e-5, "time_step_s": 0.005,
                    "axial_cells": 8, "radial_cells": 2, "harmonics": 8,
                    "pressure_taps": {"upstream_adapter": adapter, "downstream_adapter": adapter},
                    "pressure_impulse_line": {_RAW: {"upstream": high, "downstream": low, "diaphragm_compliance_m3_pa": 1e-14}}}
        result = dispatch_calculation(_ENDPOINT, {**controls, "samples": [asdict(row) for row in _inputs() + observations + reference]})
        report = result["channels"][0]
        self.assertEqual(report["pressure_impulse_line_properties"]["upstream"]["transit_time_s"], 0.05 / 40.0)
        points = report["points"]
        self.assertAlmostEqual(points[1]["predicted"], points[0]["predicted"], places=6)
        self.assertGreater(abs(points[2]["predicted"] - points[2]["physical_prediction"]), 100.0)
        with self.assertRaisesRegex(InputError, "upstream_tap_absolute_pa needs a sample"):
            dispatch_calculation(_ENDPOINT, {**controls, "samples": [asdict(row) for row in _inputs() + observations]})

        gas_pair = {"upstream": {**high, "trapped_gas_volume_m3": 7e-9}, "downstream": low, "terminal_gas_model": "polytropic"}
        recorded = [asdict(row) for row in _inputs() + observations + reference]
        gas_replay = dispatch_calculation(_ENDPOINT, {**controls, "pressure_impulse_line": {_RAW: gas_pair}, "samples": recorded})
        linear_gas = dispatch_calculation(_ENDPOINT, {
            **controls, "pressure_impulse_line": {_RAW: {**gas_pair, "terminal_gas_model": "linearized"}}, "samples": recorded,
        })
        nonlinear_report = gas_replay["channels"][0]
        self.assertEqual(nonlinear_report["pressure_impulse_line"]["terminal_gas_model"], "polytropic")
        difference = max(abs(a["predicted"] - b["predicted"])
                         for a, b in zip(nonlinear_report["points"], linear_gas["channels"][0]["points"], strict=True))
        self.assertGreater(difference, 0.01)

    def test_routed_water_column_head_includes_section_temperature_and_gas_reference(self) -> None:
        import numpy as np
        from scipy.linalg import expm

        reference, cold_temperature, warm_temperature = 150000.0, 293.15, 323.15
        isobar = wall_fluid_isobar("water", reference)
        cold, warm = isobar.at_temperature(cold_temperature), isobar.at_temperature(warm_temperature)
        gas, liquid = 8e-9, 2e-7
        returning = KITPressureLineSection(0.4, 0.001, elevation_change_m=-0.25, liquid_temperature_k=warm_temperature)
        config = KITPressureImpulseLine(0.35, 0.001, elevation_change_m=0.25, downstream_sections=(returning,),
                                         trapped_gas_volume_m3=gas, terminal_liquid_volume_m3=liquid)
        high = _ImpulseLinePressure(config, cold, cold_temperature, reference, 0.0, np, expm,
                                    fluid_at_temperature=isobar.at_temperature)
        low = _ImpulseLinePressure(KITPressureImpulseLine(0.75, 0.001), cold, cold_temperature, reference, 0.0, np, expm)
        expected_head = STANDARD_GRAVITY_M_S2 * 0.25 * (warm.density_kg_m3 - cold.density_kg_m3)
        area = pi * 0.001**2 / 4.0
        self.assertAlmostEqual(high.properties.hydrostatic_pressure_change_pa, expected_head, places=10)
        self.assertAlmostEqual(high.properties.initial_terminal_absolute_pressure_pa, reference + expected_head, places=10)
        self.assertAlmostEqual(high.properties.line_inertance_pa_s2_m3 * area,
                               0.35 * cold.density_kg_m3 + 0.4 * warm.density_kg_m3, places=10)
        compression = gas / (reference + expected_head) + liquid / (warm.density_kg_m3 * warm.sound_speed_m_s**2)
        self.assertAlmostEqual(high.properties.added_terminal_compliance_m3_pa / compression, 1.0, places=12)
        pair = _ImpulseLinePairPressure(high, low, 3e-14, reference, 0.0, np, expm)
        self.assertAlmostEqual(pair.value, expected_head, places=10)
        pair.advance(0.0, 0.0, 0.02, reference)
        self.assertAlmostEqual(pair.value, expected_head, places=10)
        with self.assertRaisesRegex(DomainError, "hydrostatic pressures must stay positive"):
            pair.advance(0.0, 0.0, 0.02, 2000.0)
        with self.assertRaisesRegex(InputError, "elevation change must not exceed"):
            KITPressureLineSection(0.1, 0.001, elevation_change_m=0.2)

    def test_paired_replay_applies_head_to_raw_and_reduced_indication_only(self) -> None:
        reference, temperature, warm_temperature = 150000.0, 293.15, 323.15
        adapter = {"tap_bore_diameter_m": 0.022, "straight_length_m": 0.12}
        high = {"length_m": 0.15, "inner_diameter_m": 0.001, "elevation_change_m": 0.07,
                "downstream_sections": [{"length_m": 0.20, "inner_diameter_m": 0.001, "elevation_change_m": -0.15,
                                         "liquid_temperature_k": warm_temperature}]}
        low = {"length_m": 0.35, "inner_diameter_m": 0.001, "elevation_change_m": -0.10}
        reduced = "pressure.reduced_taps_pa"
        samples = _inputs() + [KITTelemetrySample(0.0, "pressure.upstream_tap_absolute_pa", reference)]
        samples.extend(KITTelemetrySample(t, channel, 0.0) for channel in (_RAW, reduced) for t in (0.0, 0.006, 0.02))
        result = dispatch_calculation(_ENDPOINT, {
            "duration_s": 0.02, "time_step_s": 0.01, "heater_contact_resistance_m2_k_w": 3.2258e-5,
            "axial_cells": 8, "radial_cells": 2, "harmonics": 8, "inlet_pressure_pa": reference,
            "ambient_temperature_k": temperature, "pressure_taps": {"upstream_adapter": adapter, "downstream_adapter": adapter},
            "samples": [asdict(row) for row in samples],
            "pressure_impulse_line": {channel: {"upstream": high, "downstream": low} for channel in (_RAW, reduced)},
        })
        isobar = wall_fluid_isobar("water", reference)
        cold_density = isobar.at_temperature(temperature).density_kg_m3
        hot_density = isobar.at_temperature(warm_temperature).density_kg_m3
        expected_head = STANDARD_GRAVITY_M_S2 * (0.15 * hot_density - 0.17 * cold_density)
        self.assertEqual(result["integration_steps"], 2)
        for channel in result["channels"]:
            self.assertAlmostEqual(channel["pressure_impulse_line_properties"]["hydrostatic_differential_pa"], expected_head, places=9)
            for point in channel["points"]:
                self.assertAlmostEqual(point["predicted"] - point["physical_prediction"], expected_head, places=9)

    def test_dense_tap_input_and_outputs_preserve_probe_timing_without_refining_thermal_steps(self) -> None:
        import numpy as np
        from scipy.linalg import expm

        reference, temperature = 150000.0, 293.15
        reduced = "pressure.reduced_taps_pa"
        flow_change_time = 0.02
        process_inputs = _inputs() + [KITTelemetrySample(flow_change_time, DRIVER_CHANNELS[1], 0.18)]
        pressure_input = {i / 100000: reference + 130.0 * sin(2.0 * pi * 37.0 * i / 100000)
                          + 30.0 * sin(2.0 * pi * 1173.0 * i / 100000) for i in range(4001)}
        trace = [KITTelemetrySample(t, "pressure.upstream_tap_absolute_pa", pressure) for t, pressure in pressure_input.items()]
        times = sorted(pressure_input.keys() | {0.006437})
        reduced_times = sorted(set(times[::7]) | {flow_change_time, times[-1]})
        observations = [KITTelemetrySample(t, _RAW, 0.0) for t in times]
        observations.extend(KITTelemetrySample(t, reduced, 0.0) for t in reduced_times)
        high_inputs = {"length_m": 0.05, "inner_diameter_m": 0.001, "effective_wave_speed_m_s": 40.0, "axial_cells": 4}
        low_inputs = {**high_inputs, "length_m": 0.25}
        diaphragm = 1e-14
        adapter = {"tap_bore_diameter_m": 0.022, "straight_length_m": 0.12}
        controls = {
            "duration_s": times[-1], "time_step_s": 0.004, "axial_cells": 8, "radial_cells": 2, "harmonics": 8,
            "heater_contact_resistance_m2_k_w": 3.2258e-5, "inlet_pressure_pa": reference,
            "ambient_temperature_k": temperature, "pressure_taps": {"upstream_adapter": adapter, "downstream_adapter": adapter},
        }
        result = dispatch_calculation(_ENDPOINT, {
            **controls, "include_diagnostics": True,
            "samples": [asdict(row) for row in process_inputs + observations + trace],
            "pressure_impulse_line": {channel: {"upstream": high_inputs, "downstream": low_inputs,
                                                "diaphragm_compliance_m3_pa": diaphragm} for channel in (_RAW, reduced)},
        })
        self.assertEqual(result["integration_steps"], 10)
        self.assertEqual([frame["time_s"] for frame in result["diagnostics"]["frames"]], [0.0, 0.04])
        points = {channel["channel"]: {point["time_s"]: point for point in channel["points"]} for channel in result["channels"]}
        self.assertEqual(list(points[_RAW]), times)
        self.assertEqual(list(points[reduced]), reduced_times)

        reference_observations = [KITTelemetrySample(t, channel, 0.0) for channel in (_RAW, reduced) for t in (0.0, flow_change_time)]
        unfiltered = dispatch_calculation(_ENDPOINT, {
            **controls, "samples": [asdict(row) for row in process_inputs + reference_observations],
        })
        physical = {row["channel"]: [point["predicted"] for point in row["points"]] for row in unfiltered["channels"]}
        first_dp, next_dp = physical[_RAW]
        self.assertGreater(next_dp, first_dp)

        water = wall_fluid_isobar("water", reference).at_temperature(temperature)
        high = KITPressureImpulseLine(**high_inputs)
        low = KITPressureImpulseLine(**low_inputs)
        high_leg = _ImpulseLinePressure(high, water, temperature, reference, 0.0, np, expm)
        low_leg = _ImpulseLinePressure(low, water, temperature, reference - first_dp, 0.0, np, expm)
        pair = _ImpulseLinePairPressure(high_leg, low_leg, diaphragm, reference, first_dp, np, expm)
        expected = {0.0: pair.value}
        held = reference
        for first, last in pairwise(times):
            held = pressure_input.get(first, held)
            tap_dp = first_dp if first < flow_change_time else next_dp
            pair.advance(tap_dp, tap_dp, last - first, held)
            expected[last] = pair.value
        for channel, samples in points.items():
            for time, point in samples.items():
                phase = int(time >= flow_change_time)
                correction = physical[_RAW][phase] - physical[channel][phase]
                self.assertAlmostEqual(point["physical_prediction"], physical[channel][phase], places=10)
                self.assertAlmostEqual(point["predicted"], expected[time] - correction, places=8)

    def test_impulse_line_keeps_raw_indication_continuous_and_reduces_at_the_current_state(self) -> None:
        reduced = "pressure.reduced_taps_pa"
        times = (0.0, 0.5, 0.525, 0.75, 1.0)
        inputs = _inputs() + [KITTelemetrySample(0.5, DRIVER_CHANNELS[1], 0.21)]
        observations = [KITTelemetrySample(time, channel, 0.0) for time in times for channel in (_RAW, reduced)]
        adapter = {"tap_bore_diameter_m": 0.022, "straight_length_m": 0.12}
        options = {"length_m": 0.4, "inner_diameter_m": 0.002, "trapped_gas_volume_m3": 2.5e-7,
                   "effective_wave_speed_m_s": 35.0, "axial_cells": 6, "viscous_radial_modes": 8,
                   "wall_creep_terms": [{"area_compliance_m2_pa": 2.5e-13, "retardation_time_s": 0.01}],
                   "upstream_sections": [{"length_m": 0.013, "inner_diameter_m": 0.0007, "effective_wave_speed_m_s": 350.0,
                                          "wall_creep_terms": [{"area_compliance_m2_pa": 1e-14, "retardation_time_s": 0.015}]}]}
        result = dispatch_calculation(_ENDPOINT, {
            "duration_s": 1.0, "heater_contact_resistance_m2_k_w": 3.2258e-5, "time_step_s": 0.025,
            "axial_cells": 8, "radial_cells": 2, "harmonics": 8, "samples": [asdict(row) for row in inputs + observations],
            "pressure_impulse_line": {channel: options for channel in (_RAW, reduced)},
            "pressure_taps": {"upstream_adapter": adapter, "downstream_adapter": adapter},
        })
        channels = {item["channel"]: item for item in result["channels"]}
        raw, corrected = channels[_RAW]["points"], channels[reduced]["points"]
        line = channels[_RAW]["pressure_impulse_line_properties"]
        self.assertEqual(channels[_RAW]["pressure_impulse_line"]["viscous_radial_modes"], 8)
        self.assertEqual(channels[_RAW]["pressure_impulse_line"]["upstream_sections"][0]["length_m"], 0.013)
        self.assertAlmostEqual(line["retarded_wall_compliance_m3_pa"] / 1.0013e-13, 1.0)
        self.assertAlmostEqual(line["transit_time_s"], 0.4 / 35.0 + 0.013 / 350.0)
        self.assertAlmostEqual(raw[0]["predicted"], raw[1]["predicted"], places=9)
        self.assertGreater(raw[1]["physical_prediction"], raw[1]["predicted"])
        self.assertGreater(raw[2]["predicted"], raw[1]["predicted"])
        for a, b in zip(raw, corrected, strict=True):
            self.assertAlmostEqual(a["predicted"] - b["predicted"], a["physical_prediction"] - b["physical_prediction"], places=9)

    def test_pressure_sensor_step_is_continuous_at_a_held_flow_change(self) -> None:
        origin, offset = 100.0, 0.125
        channel = "pressure.nickel_span_pa"
        times = (0.0, 0.5, 0.625, 0.875, 1.5)
        inputs = _inputs(origin - 2.0) + [KITTelemetrySample(origin + 0.5, DRIVER_CHANNELS[1], 0.2)]
        observations = [KITTelemetrySample(origin + time - offset, channel, 0.0) for time in times]
        options = {"duration_s": 1.5, "time_origin_s": origin, "prehistory_duration_s": 2.0,
                   "clock_offsets_s": {channel: offset}, "heater_contact_resistance_m2_k_w": 3.2258e-5,
                   "time_step_s": 0.25, "axial_cells": 8, "harmonics": 8}
        baseline = dispatch_calculation(_ENDPOINT, {**options, "samples": [asdict(row) for row in inputs + observations]})
        starting, changed = [point["predicted"] for point in baseline["channels"][0]["points"][:2]]
        self.assertGreater(changed, starting)
        frequency, damping = 1.25, 0.25
        angular = 2 * pi * frequency
        damped = angular * sqrt(1 - damping**2)
        expected = []
        for time in times:
            elapsed = max(0.0, time - 0.5)
            shape = 1 - exp(-damping * angular * elapsed) * (
                cos(damped * elapsed) + damping * angular / damped * sin(damped * elapsed)
            )
            expected.append(starting + (changed - starting) * shape)
        measured = [replace(row, value=value) for row, value in zip(observations, expected, strict=True)]
        filtered = dispatch_calculation(_ENDPOINT, {
            **options, "samples": [asdict(row) for row in inputs + measured],
            "pressure_sensor_response": {channel: {"natural_frequency_hz": frequency, "damping_ratio": damping}},
        })
        (comparison,) = filtered["channels"]
        self.assertLess(comparison["rmse"], 1e-8)
        self.assertGreater(comparison["physical_rmse"], 100.0)
        self.assertAlmostEqual(comparison["points"][1]["predicted"], starting)
        self.assertAlmostEqual(comparison["points"][1]["physical_prediction"], changed)
        self.assertEqual(filtered["integration_steps"], baseline["integration_steps"])
        self.assertEqual(filtered["largest_energy_residual_j"], baseline["largest_energy_residual_j"])

    def test_replay_film_flow_relaxation_updates_electrical_wall_temperature(self) -> None:
        channel = "pm.9.90.junction_temperature_k"
        prehistory = 12.0
        inputs = [replace(row, value=600.0) if row.channel in DRIVER_CHANNELS[2:] else row for row in _inputs(-prehistory)]
        inputs.append(KITTelemetrySample(0.0, DRIVER_CHANNELS[1], 0.22))
        observations = [KITTelemetrySample(t, channel, 291.0) for t in (0.0, 0.5, 1.0, 2.0)]
        controls = {"duration_s": 2.0, "prehistory_duration_s": prehistory, "heater_contact_resistance_m2_k_w": 3.2258e-5,
                    "time_step_s": 0.25, "axial_cells": 8, "radial_cells": 2, "harmonics": 8,
                    "samples": [asdict(row) for row in inputs + observations]}
        baseline = dispatch_calculation(_ENDPOINT, controls)
        lagged = dispatch_calculation(_ENDPOINT, {**controls, "film_flow_time_constant_s": 0.8})
        self.assertEqual(lagged["settings"]["film_flow_time_constant_s"], 0.8)
        original, delayed = [report["channels"][0]["points"] for report in (baseline, lagged)]
        self.assertAlmostEqual(original[0]["predicted"], delayed[0]["predicted"], places=8)
        self.assertGreater(delayed[2]["predicted"], original[2]["predicted"] + 0.01)
        self.assertLess(lagged["largest_energy_residual_j"], 1e-5)

    def test_reduced_tap_channel_subtracts_current_losses_after_raw_sensor_response(self) -> None:
        reduced = "pressure.reduced_taps_pa"
        inputs = _inputs() + [KITTelemetrySample(0.5, DRIVER_CHANNELS[1], 0.22)]
        observations = [KITTelemetrySample(t, channel, 0.0) for t in (0.0, 0.5, 1.0) for channel in (_RAW, reduced)]
        values = {"duration_s": 1.0, "heater_contact_resistance_m2_k_w": 3.2258e-5,
                  "time_step_s": 0.25, "axial_cells": 8, "harmonics": 8,
                  "pressure_friction_model": "colebrook", "nickel_absolute_roughness_m": 1.5e-6,
                  "samples": [asdict(sample) for sample in inputs + observations]}
        response = {channel: {"natural_frequency_hz": 1.25, "damping_ratio": 0.4} for channel in (_RAW, reduced)}
        with self.assertRaises(InputError) as invalid:
            dispatch_calculation(_ENDPOINT, values)
        self.assertEqual(invalid.exception.field, "pressure_taps")
        adapter = {"tap_bore_diameter_m": 0.022, "straight_length_m": 0.12}
        result = dispatch_calculation(_ENDPOINT, {
            **values, "pressure_sensor_response": response,
            "pressure_taps": {"upstream_adapter": adapter, "downstream_adapter": adapter},
        })
        self.assertEqual(result["settings"]["pressure_friction_model"], "colebrook")
        self.assertEqual(result["settings"]["nickel_absolute_roughness_m"], 1.5e-6)
        channels = {item["channel"]: item["points"] for item in result["channels"]}
        raw, corrected = channels[_RAW], channels[reduced]
        self.assertAlmostEqual(raw[0]["predicted"], raw[1]["predicted"], places=8)
        losses = [r["predicted"] - c["predicted"] for r, c in zip(raw, corrected, strict=True)]
        self.assertGreater(losses[1], losses[0])
        for pressure, reduction, loss in zip(raw, corrected, losses, strict=True):
            self.assertAlmostEqual(pressure["physical_prediction"] - reduction["physical_prediction"], loss, places=9)

    def test_pressure_transport_delay_preserves_the_step_between_solver_nodes(self) -> None:
        channel, step_time, delay, frequency = "pressure.nickel_span_pa", 0.25, 0.17, 1.25
        times = (0.0, step_time, 0.40, 0.42, 0.50, 1.0)
        inputs = _inputs() + [KITTelemetrySample(step_time, DRIVER_CHANNELS[1], 0.2)]
        observations = [KITTelemetrySample(time, channel, 0.0) for time in times]
        controls = {"duration_s": 1.0, "heater_contact_resistance_m2_k_w": 3.2258e-5,
                    "time_step_s": 0.3, "axial_cells": 8, "harmonics": 8}
        payload = {**controls, "samples": [asdict(sample) for sample in inputs + observations]}
        (unfiltered,) = dispatch_calculation(_ENDPOINT, payload)["channels"]
        options = {"natural_frequency_hz": frequency, "damping_ratio": 1.0, "transport_delay_s": delay}
        (filtered,) = dispatch_calculation(_ENDPOINT, {**payload, "pressure_sensor_response": {channel: options}})["channels"]
        p0, p1 = [point["predicted"] for point in unfiltered["points"][:2]]
        for point in filtered["points"]:
            phase = 2 * pi * frequency * max(0.0, point["time_s"] - step_time - delay)
            expected = p0 + (p1 - p0) * (1 - (1 + phase) * exp(-phase))
            self.assertAlmostEqual(point["predicted"], expected, places=8)
        self.assertEqual(filtered["pressure_sensor_response"]["transport_delay_s"], delay)

    def test_published_pressure_traces_reveal_both_improvements_and_phase_limits(self) -> None:
        from scripts.kit_pressure_sensor_vv import verify

        report = verify()
        short, long = report["configurations"]
        self.assertEqual([short["tube_length_mm"], long["tube_length_mm"]], [150, 300])
        for case in (short, long):
            self.assertLess(case["step_rmse"]["with_delay"], 0.75 * case["step_rmse"]["second_order"])
        self.assertGreater(short["phase_holdout_rmse_deg"]["with_delay"], short["phase_holdout_rmse_deg"]["second_order"])
        self.assertLess(long["phase_holdout_rmse_deg"]["with_delay"], long["phase_holdout_rmse_deg"]["second_order"])

    def test_sensor_config_requires_active_temperature_channel_and_valid_constants(self) -> None:
        base = {
            "duration_s": 1.0, "heater_contact_resistance_m2_k_w": 3.2258e-5,
            "samples": [asdict(row) for row in _inputs() + [
                KITTelemetrySample(0.5, _OUTLET, 291.0), KITTelemetrySample(0.5, "pressure.nickel_span_pa", 800.0),
            ]],
        }
        cases = (
            [],
            {_OUTLET: {"time_constant_s": 0}},
            {_OUTLET: {"time_constant_s": 1, "initial_temperature_k": -1}},
            {_OUTLET: {"time_constant_s": 1, "mount_conductance_fraction": 0.2}},
            {_OUTLET: {"time_constant_s": 1, "mount_conductance_fraction": 1, "mount_temperature_k": 285}},
            {_OUTLET: {"time_constant_s": 1, "mount_conductance_fraction": -0.1, "mount_temperature_k": 285}},
            {_OUTLET: {"time_constant_s": 1, "mount_conductance_fraction": 0.2, "mount_temperature_k": 0}},
            {_OUTLET: {"delay_s": 1}},
            {"pressure.nickel_span_pa": {"time_constant_s": 1}},
            {"pm.9.90.junction_temperature_k": {"time_constant_s": 1}},
        )
        for config in cases:
            with self.subTest(config=config), self.assertRaises(InputError) as raised:
                dispatch_calculation(_ENDPOINT, {**base, "temperature_sensor_response": config})
            self.assertEqual(raised.exception.field, "temperature_sensor_response")
        pressure = {"natural_frequency_hz": 1.0, "damping_ratio": 0.7}
        for config in ({_OUTLET: pressure}, {"pressure.nickel_span_pa": {**pressure, "damping_ratio": 0.0}},
                       {"pressure.nickel_span_pa": {**pressure, "transport_delay_s": -0.1}},
                       {"pressure.nickel_span_pa": {"damping_ratio": 0.7}}, []):
            with self.subTest(pressure_config=config), self.assertRaises(InputError) as raised:
                dispatch_calculation(_ENDPOINT, {**base, "pressure_sensor_response": config})
            self.assertEqual(raised.exception.field, "pressure_sensor_response")

    def test_csv_reads_bom_optional_declared_uncertainty_and_numeric_values(self) -> None:
        result = read_kit_telemetry_csv("\ufefftime_s,channel,value,expanded_uncertainty\r\n1.25,pm.9.90.junction_temperature_k,291.5,0.2\r\n")
        self.assertEqual(result, (KITTelemetrySample(1.25, "pm.9.90.junction_temperature_k", 291.5, 0.2),))
        with self.assertRaises(InputError):
            read_kit_telemetry_csv("time_s,channel,value\n1,water.outlet_temperature_k,NaN\n")
        with self.assertRaises(InputError):
            read_kit_telemetry_csv("seconds,channel,value\n")

    def test_replay_rejects_missing_driver_stale_sample_duplicate_and_unknown_instrument(self) -> None:
        observation = KITTelemetrySample(0, _OUTLET, 291.0)
        cases = [
            (_inputs()[1:] + [observation], {}, "samples"),
            (_inputs() + [observation], {"maximum_input_hold_s": 0.5}, "maximum_input_hold_s"),
            (_inputs() + [observation, observation], {}, "time_s"),
            (_inputs() + [KITTelemetrySample(0, "pm.1.150.junction_temperature_k", 291.0)], {}, "channel"),
            (_inputs() + [observation], {"clock_offsets_s": {"unknown": 0.5}}, "clock_offsets_s"),
            (_inputs() + [KITTelemetrySample(0, _RAW, 50.0)], {}, "pressure_taps"),
        ]
        for rows, options, expected in cases:
            with self.subTest(field=expected), self.assertRaises(InputError) as raised:
                replay_kit_water(rows, duration_s=1, electrical_heater=_ASSEMBLY, **options)
            self.assertEqual(raised.exception.field, expected)


@unittest.skipUnless(find_spec("scipy"), "KIT replay requires SciPy")
class ReplayMeasurementTests(unittest.TestCase):
    def test_calorimetry_integrates_disjoint_aligned_intervals_and_held_drivers(self) -> None:
        origin = 100.0
        times_and_temperatures = ((0.5, 292.0), (2.5, 294.0), (6.0, 291.0), (7.0, 291.0), (7.5, 390.0), (8.0, 291.0))
        rows = _inputs(origin) + [
            KITTelemetrySample(origin + 0.5, DRIVER_CHANNELS[2], 800.0),
            KITTelemetrySample(origin + 1.5, DRIVER_CHANNELS[1], 0.20),
            KITTelemetrySample(origin + 2.0, DRIVER_CHANNELS[0], 292.0),
            KITTelemetrySample(origin + 2.5, DRIVER_CHANNELS[2], 0.0),
            *(KITTelemetrySample(origin + time - 0.125, _OUTLET, temperature)
              for time, temperature in times_and_temperatures),
        ]
        result = dispatch_calculation(_ENDPOINT, {
            "duration_s": 8.0, "time_origin_s": origin, "clock_offsets_s": {_OUTLET: 0.125},
            "heater_contact_resistance_m2_k_w": 3.2258e-5, "maximum_calorimetry_gap_s": 2.0,
            "samples": [asdict(row) for row in rows], "axial_cells": 8, "harmonics": 8,
        })
        report, = result["recorded_calorimetry"]
        self.assertEqual(report["included_intervals"], [[0.5, 2.5], [6.0, 7.0]])
        self.assertEqual(report["integrated_duration_s"], 3.0)
        self.assertEqual(report["skipped_gap_duration_s"], 3.5)
        self.assertEqual(report["skipped_out_of_table_duration_s"], 1.0)
        self.assertAlmostEqual(report["recorded_electrical_energy_j"], 1600.0)
        water = wall_fluid_isobar("water", 150000.0)
        h291, h292, h294 = [water.at_temperature(t).enthalpy_j_kg for t in (291.0, 292.0, 294.0)]
        rise = h294 - h292
        expected = (0.12 * (h292 + 0.25 * rise - h291)
                    + 0.10 * (h292 + 0.625 * rise - h291)
                    + 0.10 * (0.875 * rise)
                    + 0.20 * (h291 - h292))
        self.assertAlmostEqual(report["recorded_water_enthalpy_gain_j"], expected)
        self.assertAlmostEqual(report["recorded_energy_remainder_j"], 1600.0 - expected)
        ranges = report["measurement_ranges"]
        self.assertIsNone(ranges["electrical_energy"])
        self.assertIsNone(ranges["water_enthalpy_gain"])
        self.assertIsNone(ranges["energy_remainder"])
        self.assertEqual(ranges["missing_electrical_uncertainty_channels"], list(DRIVER_CHANNELS[2:]))
        self.assertEqual(ranges["missing_water_uncertainty_channels"], sorted((*DRIVER_CHANNELS[:2], _OUTLET)))
        model = report["nickel_model"]
        self.assertAlmostEqual(model["modeled_electrical_energy_j"], 1600.0)
        self.assertAlmostEqual(
            model["modeled_electrical_energy_j"] - model["modeled_water_enthalpy_gain_j"]
            - model["modeled_storage_change_j"] - model["modeled_ambient_loss_j"],
            model["modeled_balance_residual_j"], places=7,
        )

    def test_calorimetry_uses_held_uncertainties_even_when_driver_values_stay_equal(self) -> None:
        inlet, flow, heater = DRIVER_CHANNELS[:3]
        rows = [
            KITTelemetrySample(0.0, inlet, 291.0, 0.1),
            KITTelemetrySample(0.0, flow, 0.12, 0.01),
            KITTelemetrySample(0.5, flow, 0.12, 0.02),
            KITTelemetrySample(0.0, heater, 10.0, 2.0),
            KITTelemetrySample(0.5, heater, 10.0, 1.0),
            KITTelemetrySample(2.0, heater, 10.0),
            *(KITTelemetrySample(0.0, channel, 0.0, 0.5) for channel in DRIVER_CHANNELS[3:]),
            KITTelemetrySample(0.0, _OUTLET, 290.5, 0.1),
            KITTelemetrySample(1.0, _OUTLET, 290.5, 0.1),
            KITTelemetrySample(2.0, _OUTLET, 292.2, 0.2),
        ]
        report = replay_kit_water(rows, duration_s=2.0, maximum_calorimetry_gap_s=1.0,
                                  electrical_heater=_ASSEMBLY, axial_cells=8, harmonics=8)
        self.assertEqual(report.driver_stage_count, 1)
        (energy,) = report.recorded_calorimetry
        self.assertEqual(energy.recorded_electrical_energy_j, 20.0)
        ranges = energy.measurement_ranges
        assert ranges is not None and ranges.electrical_energy is not None
        assert ranges.water_enthalpy_gain is not None and ranges.energy_remainder is not None
        self.assertAlmostEqual(ranges.electrical_energy.lower_j, 17.5)
        self.assertAlmostEqual(ranges.electrical_energy.upper_j, 27.5)
        self.assertEqual(ranges.missing_electrical_uncertainty_channels, ())
        water = wall_fluid_isobar("water", 150000.0)

        def h(temperature: float) -> float:
            return water.at_temperature(temperature).enthalpy_j_kg

        expected_lower = (0.135 * (h(290.4) - h(291.1))
                          + 0.10 * ((h(290.4) + h(292.0)) / 2 - h(291.1)))
        expected_upper = (0.105 * (h(290.6) - h(290.9))
                          + 0.14 * ((h(290.6) + h(292.4)) / 2 - h(290.9)))
        self.assertAlmostEqual(ranges.water_enthalpy_gain.lower_j, expected_lower)
        self.assertAlmostEqual(ranges.water_enthalpy_gain.upper_j, expected_upper)
        self.assertAlmostEqual(ranges.energy_remainder.lower_j, 17.5 - expected_upper)
        self.assertAlmostEqual(ranges.energy_remainder.upper_j, 27.5 - expected_lower)

    def test_calorimetry_reports_missing_and_out_of_table_bands_without_losing_nominal_energy(self) -> None:
        rows = [replace(row, expanded_uncertainty=0.01) for row in _inputs()] + [
            KITTelemetrySample(0.0, _OUTLET, 291.0, 100.0),
            KITTelemetrySample(1.0, _OUTLET, 292.0, 0.1),
        ]
        controls = {"duration_s": 1.0, "maximum_calorimetry_gap_s": 1.0,
                    "electrical_heater": _ASSEMBLY, "axial_cells": 8, "harmonics": 8}
        (energy,) = replay_kit_water(rows, **controls).recorded_calorimetry
        ranges = energy.measurement_ranges
        assert ranges is not None
        self.assertEqual(energy.integrated_duration_s, 1.0)
        self.assertEqual(energy.skipped_out_of_table_duration_s, 0.0)
        self.assertIsNotNone(energy.recorded_water_enthalpy_gain_j)
        self.assertIsNotNone(ranges.electrical_energy)
        self.assertIsNone(ranges.water_enthalpy_gain)
        self.assertIsNone(ranges.energy_remainder)
        self.assertEqual(ranges.temperature_band_outside_table_channels, (_OUTLET,))
        rows[-2] = replace(rows[-2], expanded_uncertainty=0.1)
        rows[2] = replace(rows[2], expanded_uncertainty=None)
        (energy,) = replay_kit_water(rows, **controls).recorded_calorimetry
        ranges = energy.measurement_ranges
        assert ranges is not None
        self.assertIsNone(ranges.electrical_energy)
        self.assertIsNotNone(ranges.water_enthalpy_gain)
        self.assertIsNone(ranges.energy_remainder)
        self.assertEqual(ranges.missing_electrical_uncertainty_channels, (DRIVER_CHANNELS[2],))

    def test_post_mixer_temperature_is_distinct_and_keeps_the_nickel_energy_budget(self) -> None:
        rows = _inputs() + [KITTelemetrySample(0.25, DRIVER_CHANNELS[0], 297.0),
                           KITTelemetrySample(3.125, DRIVER_CHANNELS[1], 0.18)]
        for time in (0.0, 3.125, 5.0, 8.0):
            rows.extend(KITTelemetrySample(time, channel, 291.0) for channel in (_OUTLET, MIXED_OUTLET_CHANNEL))
        controls = {"duration_s": 8.0, "axial_cells": 8, "harmonics": 8, "electrical_heater": _ASSEMBLY}
        reference = replay_kit_water([row for row in rows if row.channel != MIXED_OUTLET_CHANNEL], **controls)
        report = replay_kit_water(rows, **controls, outlet_hold_up_volume_m3=2.5e-4,
                                  temperature_sensor_response={MIXED_OUTLET_CHANNEL: KITTemperatureSensorResponse(1.5)})
        self.assertEqual(report.integration_steps, reference.integration_steps)
        self.assertEqual(report.largest_energy_residual_j, reference.largest_energy_residual_j)
        transport = report.outlet_transport
        assert transport is not None
        self.assertAlmostEqual(transport.initial_flow_residence_time_s, transport.water_inventory_kg / 0.12)
        self.assertEqual(transport.temperature_at_comparison_start_k, 291.0)
        by_channel = {channel.channel: channel for channel in report.channels}
        self.assertEqual(by_channel[_OUTLET], reference.channels[0])
        regular = by_channel[_OUTLET].points[-1].predicted
        final = by_channel[MIXED_OUTLET_CHANNEL].points[-1]
        self.assertGreater(regular, final.physical_prediction)
        self.assertGreater(final.physical_prediction, final.predicted)

    def test_prehistory_carries_the_full_thermal_state_into_the_comparison(self) -> None:
        origin, prehistory, duration = 100.0, 8.0, 4.0
        wall = "pm.9.90.junction_temperature_k"
        heater = "heater.2.piece.2.temperature_k"
        pressure = "pressure.nickel_span_pa"
        power = (600.0, 750.0, 700.0, 0.0, 0.0, 0.0)
        cold = (0.0,) * 6
        stages = (
            KITTransientStage(0.0, 291.0, 0.12, cold),
            KITTransientStage(0.25, 291.0, 0.12, kit_heater_fluxes_from_power(power)),
            KITTransientStage(6.0, 291.0, 0.12, cold),
            KITTransientStage(8.0, 292.0, 0.18, cold),
        )
        options = {"axial_cells": 8, "harmonics": 8, "time_step_s": 0.125}
        reference = solve_kit_water_transient(
            stages, duration_s=12.0, electrical_heater=_ASSEMBLY, sample_times_s=(8.0, 9.25, 12.0), **options,
        )
        shifted_power = DRIVER_CHANNELS[3]
        offsets = {shifted_power: 0.25, wall: -0.125}
        rows = _inputs(origin - prehistory) + _inputs(origin - 0.5)
        rows = [KITTelemetrySample(row.time_s - offsets.get(row.channel, 0.0), row.channel, row.value) for row in rows]
        rows += [KITTelemetrySample(origin - 7.75 - offsets.get(channel, 0.0), channel, watts)
                 for channel, watts in zip(DRIVER_CHANNELS[2:], power, strict=True)]
        rows += [KITTelemetrySample(origin - 2.0 - offsets.get(channel, 0.0), channel, 0.0) for channel in DRIVER_CHANNELS[2:]]
        rows += [KITTelemetrySample(origin, DRIVER_CHANNELS[0], 292.0), KITTelemetrySample(origin, DRIVER_CHANNELS[1], 0.18),
                 KITTelemetrySample(origin - 1.0, _OUTLET, 290.0)]
        for frame in reference.frames[1:]:
            assert frame.electrical_heaters is not None
            observations = {
                _OUTLET: frame.outlet_temperature_k, wall: frame.planes[8].junction_temperature_k[3],
                heater: frame.electrical_heaters.axial_piece_temperatures_k[1][1], pressure: frame.nickel_span_pressure_drop_pa,
            }
            time = origin + frame.time_s - prehistory
            rows += [KITTelemetrySample(time - offsets.get(channel, 0.0), channel, value) for channel, value in observations.items()]
        result = replay_kit_water(
            rows[::-1], duration_s=duration, prehistory_duration_s=prehistory, time_origin_s=origin,
            clock_offsets_s=offsets, electrical_heater=_ASSEMBLY, **options,
        )
        self.assertEqual(result.prehistory_duration_s, 8.0)
        self.assertEqual(result.observations_outside_window, 1)
        self.assertEqual(result.driver_stage_count, 4)
        self.assertEqual(result.integration_steps, reference.integration_steps)
        self.assertEqual(result.largest_energy_residual_j, reference.largest_absolute_energy_residual_j)
        state = result.comparison_start_state
        assert state is not None
        self.assertGreater(state.outlet_temperature_k, 291.0)
        self.assertGreater(state.stored_water_energy_j, 0.0)
        self.assertGreater(state.stored_nickel_energy_j, 0.0)
        self.assertGreater(state.stored_heater_energy_j, 1000.0)
        for channel in result.channels:
            self.assertAlmostEqual(channel.rmse, 0.0, places=10)
            self.assertEqual([point.time_s for point in channel.points], [0.0, 1.25, 4.0])

    def test_sensor_state_also_advances_during_the_recorded_prehistory(self) -> None:
        rows = _inputs(-4.0) + [KITTelemetrySample(1.25, _OUTLET, 291.0 + 5.0 * exp(-5.25 / 2.0))]
        response = dispatch_calculation(_ENDPOINT, {
            "duration_s": 1.5, "prehistory_duration_s": 4.0, "heater_contact_resistance_m2_k_w": 3.2258e-5,
            "samples": [asdict(row) for row in rows],
            "temperature_sensor_response": {_OUTLET: {"time_constant_s": 2.0, "initial_temperature_k": 296.0}},
            "axial_cells": 8, "harmonics": 8,
        })
        channel, = response["channels"]
        self.assertAlmostEqual(channel["rmse"], 0.0, places=10)
        self.assertAlmostEqual(response["comparison_start_state"]["outlet_temperature_k"], 291.0, places=10)
        self.assertEqual(response["observation_count"], 1)

    def test_initialized_sensor_response_is_independent_of_clock_alignment(self) -> None:
        origin = 1000.0
        rows = _inputs(origin) + [
            KITTelemetrySample(origin + time - 0.125, _OUTLET, 291.0 + 5.0 * exp(-time / 2.0), 0.01)
            for time in (0, 0.625, 2.0, 3.25)
        ]
        config = {
            "duration_s": 3.25, "time_origin_s": origin, "heater_contact_resistance_m2_k_w": 3.2258e-5,
            "clock_offsets_s": {_OUTLET: 0.125}, "samples": [asdict(row) for row in rows],
            "temperature_sensor_response": {_OUTLET: {"time_constant_s": 2.0, "initial_temperature_k": 296.0}},
            "axial_cells": 8, "harmonics": 8,
        }
        result = dispatch_calculation(_ENDPOINT, config)
        channel, = result["channels"]
        self.assertEqual([point["time_s"] for point in channel["points"]], [0, 0.625, 2, 3.25])
        self.assertAlmostEqual(channel["rmse"], 0.0, places=10)
        self.assertGreater(channel["physical_rmse"], 2.0)
        self.assertEqual(channel["sensor_response"]["time_constant_s"], 2.0)
        self.assertAlmostEqual(channel["points"][-1]["physical_prediction"], 291.0, places=10)

    def test_warm_start_initializes_the_filtered_indication_from_the_physical_state(self) -> None:
        heater = "heater.1.piece.1.temperature_k"
        expected = {_OUTLET: 307.0, MIXED_OUTLET_CHANNEL: 307.0, heater: 322.0, "heater.1.piece.2.temperature_k": 315.0}
        samples = _inputs() + [KITTelemetrySample(0.0, field, reading) for field, reading in expected.items()]
        profiles = {"water_axial": [[0.0, 307.0]], "heater_by_piece_k": [[322.0] * 6, [315.0] * 6]}
        result = dispatch_calculation(_ENDPOINT, {
            "duration_s": 0.5, "heater_contact_resistance_m2_k_w": 3.2258e-5,
            "outlet_hold_up_volume_m3": 0.0002, "time_step_s": 0.125, "axial_cells": 8, "harmonics": 8,
            "heater_axial_cells_per_piece": 3,
            "initial_temperature_profiles": profiles, "samples": [asdict(row) for row in samples],
            "temperature_sensor_response": {name: {"time_constant_s": 2.0} for name in expected},
        })
        self.assertEqual(result["comparison_start_state"]["outlet_temperature_k"], 307.0)
        self.assertEqual(result["settings"]["initial_temperature_profiles"]["water_axial"], profiles["water_axial"])
        for channel in result["channels"]:
            with self.subTest(channel=channel["channel"]):
                self.assertEqual(channel["points"][0]["predicted"], expected[channel["channel"]])
                self.assertEqual(channel["points"][0]["physical_prediction"], expected[channel["channel"]])

    def test_heater_bore_replay_uses_the_drawn_positions_and_installed_datum(self) -> None:
        import numpy as np

        inlet, flow, step, duration, tau = 291.0, 0.12, 0.25, 3.0, 0.7
        powers = [700.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        shared = {
            "duration_s": duration, "time_step_s": step, "axial_cells": 12, "harmonics": 8,
            "heater_contact_resistance_m2_k_w": 3.2258e-5, "heater_axial_cells_per_piece": 4,
            "initial_temperature_profiles": {"heater_by_piece_k": [[327.0] * 6, [295.0] * 6]},
        }
        datum = ["upstream", "downstream"]
        transient_payload = shared | {
            "heater_input_mode": "electrical", "sample_interval_s": step,
            "stages": [{"time_s": 0.0, "inlet_temperature_k": inlet, "mass_flow_kg_s": flow, "heater_powers_w": powers}],
        }
        transient_endpoint = "/api/v1/kit-water-transient"
        control = dispatch_calculation(transient_endpoint, transient_payload)
        direct = dispatch_calculation(transient_endpoint, transient_payload | {"heater_thermocouple_datum_edges": datum})
        positions = direct["heater_thermocouples"]
        self.assertEqual([(point["piece"], point["bore"]) for point in positions], [(1, "b"), (1, "e"), (2, "b"), (2, "e")])
        np.testing.assert_allclose([point["from_nickel_inlet_m"] for point in positions], [0.960, 1.280, 1.830, 1.510])
        centers = direct["heater_axial_cell_centers_m"]
        samples = _inputs()[:2] + [KITTelemetrySample(0.0, field, power)
                                   for field, power in zip(DRIVER_CHANNELS[2:], powers, strict=True)]
        bore_b, bore_e = "heater.1.piece.1.bore.b.temperature_k", "heater.1.piece.2.bore.e.temperature_k"
        indicated = last_b = None
        decay = exp(-step / tau)
        for frame, control_frame in zip(direct["frames"], control["frames"], strict=True):
            heater = frame["electrical_heaters"]
            temperatures = np.array(heater["axial_cell_temperatures_k"])
            self.assertEqual(frame["outlet_temperature_k"], control_frame["outlet_temperature_k"])
            self.assertEqual(heater["axial_cell_temperatures_k"], control_frame["electrical_heaters"]["axial_cell_temperatures_k"])
            at_b = float(np.interp(0.960, centers[:4], temperatures[:4, 0]))
            at_e = float(np.interp(1.510, centers[4:], temperatures[4:, 0]))
            self.assertAlmostEqual(heater["thermocouple_temperatures_k"][0][0], at_b, places=11)
            self.assertAlmostEqual(heater["thermocouple_temperatures_k"][3][0], at_e, places=11)
            if indicated is None or last_b is None:
                indicated = at_b
            else:
                indicated = decay * indicated + (1.0 - decay) * last_b + (1.0 - (1.0 - decay) * tau / step) * (at_b - last_b)
            last_b = at_b
            samples.extend((KITTelemetrySample(frame["time_s"], bore_b, indicated), KITTelemetrySample(frame["time_s"], bore_e, at_e)))
        payload = shared | {"samples": [asdict(sample) for sample in samples],
                            "temperature_sensor_response": {bore_b: {"time_constant_s": tau}}, "include_diagnostics": True}
        with self.assertRaisesRegex(InputError, "requires the drawing datum"):
            dispatch_calculation(_ENDPOINT, payload)
        replay = dispatch_calculation(_ENDPOINT, payload | {"heater_thermocouple_datum_edges": datum})
        self.assertEqual(replay["settings"]["heater_thermocouple_datum_edges"], datum)
        self.assertEqual(replay["settings"]["heater_thermocouples"], positions)
        for channel in replay["channels"]:
            self.assertAlmostEqual(channel["rmse"], 0.0, places=10)
        self.assertEqual(replay["diagnostics"]["frames"][-1]["modeled_heater_thermocouple_temperatures_k"],
                         direct["frames"][-1]["electrical_heaters"]["thermocouple_temperatures_k"])

    def test_heater_bore_uses_the_measured_radius_in_the_two_layer_temperature_field(self) -> None:
        dt, duration, tau = 0.25, 2.0, 0.5
        powers = [700.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        radii = [[0.010, 0.035], [0.0415, 0.045]]
        settings = {
            "duration_s": duration, "time_step_s": dt, "axial_cells": 8, "harmonics": 8,
            "heater_contact_resistance_m2_k_w": 3.2258e-5, "heater_radial_model": "two_layer",
            "heater_thermocouple_datum_edges": ["upstream", "downstream"], "heater_thermocouple_radii_m": radii,
        }
        transient_payload = settings | {
            "heater_input_mode": "electrical", "sample_interval_s": dt,
            "stages": [{"time_s": 0.0, "inlet_temperature_k": 291.0, "mass_flow_kg_s": 0.12, "heater_powers_w": powers}],
        }
        endpoint = "/api/v1/kit-water-transient"
        result = dispatch_calculation(endpoint, transient_payload)
        with self.assertRaisesRegex(InputError, "inside the drawn aluminum annulus"):
            dispatch_calculation(endpoint, transient_payload | {"heater_thermocouple_radii_m": [[0.009, 0.03], radii[-1]]})
        storage = result["heater_radial_storage"]
        center = storage["inner_center_radius_m"]
        weight = storage["between_layers_w_k"] * log(0.035 / center) / (pi / 3.0 * 0.755 * 172.0)
        self.assertEqual([position["radius_from_axis_m"] for position in result["heater_thermocouples"]],
                         [radius for piece in radii for radius in piece])
        name = "heater.1.piece.1.bore.e.temperature_k"
        samples = _inputs()[:2] + [KITTelemetrySample(0.0, channel, power)
                                   for channel, power in zip(DRIVER_CHANNELS[2:], powers, strict=True)]
        indicated = previous_signal = 291.0
        decay = exp(-dt / tau)
        for frame in result["frames"]:
            heaters = frame["electrical_heaters"]
            inner, outer = heaters["radial_layer_temperatures_k"]
            self.assertAlmostEqual(heaters["thermocouple_temperatures_k"][0][0], inner[0][0], places=11)
            sensor = inner[0][0] + weight * (outer[0][0] - inner[0][0])
            self.assertAlmostEqual(heaters["thermocouple_temperatures_k"][1][0], sensor, places=11)
            self.assertAlmostEqual(heaters["thermocouple_temperatures_k"][3][0], outer[1][0], places=11)
            if frame["time_s"] > 0.0:
                indicated = decay * indicated + (1.0 - decay) * previous_signal + (1.0 - (1.0 - decay) * tau / dt) * (
                    sensor - previous_signal
                )
            previous_signal = sensor
            samples.append(KITTelemetrySample(frame["time_s"], name, indicated))
        self.assertGreater(outer[0][0] - inner[0][0], 1.0)
        replay = dispatch_calculation(_ENDPOINT, settings | {
            "samples": [asdict(sample) for sample in samples], "temperature_sensor_response": {name: {"time_constant_s": tau}},
        })
        self.assertAlmostEqual(replay["channels"][0]["rmse"], 0.0, places=10)
        self.assertAlmostEqual(replay["channels"][0]["points"][-1]["physical_prediction"], previous_signal, places=10)

    def test_sensor_mount_shifts_the_indication_without_changing_the_physical_energy_ledger(self) -> None:
        equilibrium = 289.8
        tau = 1.5
        initial = 295.0
        rows = _inputs() + [KITTelemetrySample(time, _OUTLET, equilibrium + (initial - equilibrium) * exp(-time / tau))
                           for time in (0.0, 0.75, 2.0)]
        options = {"duration_s": 2.0, "electrical_heater": _ASSEMBLY, "axial_cells": 8, "harmonics": 8,
                   "maximum_calorimetry_gap_s": 2.0}
        reference = replay_kit_water(rows, **options)
        corrected = replay_kit_water(rows, **options, temperature_sensor_response={
            _OUTLET: KITTemperatureSensorResponse(tau, initial, mount_conductance_fraction=0.2, mount_temperature_k=285.0),
        })
        equilibrated = replay_kit_water(rows, **options, temperature_sensor_response={
            _OUTLET: KITTemperatureSensorResponse(tau, mount_conductance_fraction=0.2, mount_temperature_k=285.0),
        })
        (corrected_channel,) = corrected.channels
        self.assertAlmostEqual(corrected_channel.rmse, 0.0, places=10)
        self.assertEqual(corrected_channel.physical_rmse, reference.channels[0].rmse)
        self.assertEqual(corrected.recorded_calorimetry, reference.recorded_calorimetry)
        self.assertEqual(corrected.largest_energy_residual_j, reference.largest_energy_residual_j)
        for point in equilibrated.channels[0].points:
            self.assertAlmostEqual(point.predicted, equilibrium, places=10)

    def test_telemetry_can_select_electrical_buoyancy_for_a_lower_heater_pulse(self) -> None:
        inlet, flow = 297.9216161986715, 0.04663517405631207
        geometry = kit_water_geometry()
        power = 92000.0 * pi * geometry.inner_diameter_m * geometry.effective_heated_length_m / 6.0
        wall = "pm.9.270.junction_temperature_k"
        rows = [KITTelemetrySample(0.0, channel, value)
                for channel, value in zip(DRIVER_CHANNELS, (inlet, flow, 0, 0, 0, power, power, power), strict=True)]
        rows += [KITTelemetrySample(280.0, channel, 0) for channel in DRIVER_CHANNELS[-3:]]
        rows += [KITTelemetrySample(time, wall, inlet) for time in (40.0, 270.0, 300.0)]
        options = {"samples": [asdict(sample) for sample in rows], "duration_s": 300.0,
                   "heater_contact_resistance_m2_k_w": 3.2258e-5,
                   "time_step_s": 4.0, "axial_cells": 8, "radial_cells": 2, "harmonics": 8}
        baseline = dispatch_calculation(_ENDPOINT, options)
        directional = dispatch_calculation(_ENDPOINT, {**options, "angular_mixing_model": "kit_buoyancy", "include_diagnostics": True})
        self.assertEqual(directional["settings"]["angular_mixing_model"], "kit_buoyancy")
        points = directional["channels"][0]["points"]
        baseline_points = baseline["channels"][0]["points"]
        self.assertEqual(points[0]["predicted"], baseline_points[0]["predicted"])
        self.assertLess(points[1]["predicted"], baseline_points[1]["predicted"] - 2.0)
        self.assertLess(points[2]["predicted"], baseline_points[2]["predicted"] - 2.0)
        self.assertLess(directional["largest_energy_residual_j"], 1e-4)
        diagnostic = directional["diagnostics"]
        self.assertEqual([point["time_s"] for point in diagnostic["power_commands"]], [0.0, 280.0, 300.0])
        self.assertEqual([frame["time_s"] for frame in diagnostic["frames"]], [0.0, 40.0, 270.0, 300.0])
        self.assertEqual(diagnostic["frames"][-1]["commanded_electrical_power_w"], 0.0)
        self.assertGreater(diagnostic["frames"][-1]["modeled_nickel_contact_power_w"], 1900.0)
        self.assertGreater(diagnostic["frames"][-1]["planes"][8]["rayleigh_to_threshold_ratio"], 1.0)
        self.assertEqual([plane["number"] for plane in diagnostic["frames"][-1]["planes"]],
                         [plane["number"] for plane in diagnostic["geometry"]["wall_planes"]])

    def test_telemetry_retains_sector_contact_calibration_and_csv_parity(self) -> None:
        samples = [
            asdict(KITTelemetrySample(0, name, value))
            for name, value in zip(DRIVER_CHANNELS, (291, 0.2, 850, 850, 850, 0, 0, 0), strict=True)
        ]
        names = ("heater.1.piece.1.temperature_k", "heater.3.piece.1.temperature_k")
        samples.extend(asdict(KITTelemetrySample(12, name, 292)) for name in names)
        samples.extend(asdict(KITTelemetrySample(time, _OUTLET, 291.0)) for time in (0, 12))
        resistance = [1.29032e-5, 3.2258e-5, 8.38708e-5, 3.2258e-5, 3.2258e-5, 3.2258e-5]
        options = {
            "duration_s": 12, "axial_cells": 10, "radial_cells": 2, "harmonics": 8,
            "time_step_s": 0.5, "include_diagnostics": True,
            "heater_contact_resistances_by_sector_m2_k_w": resistance,
            "heater_separator_conductance_w_k": 7.5,
            "heater_separator_heat_capacity_j_k": 302.3,
            "maximum_calorimetry_gap_s": 12,
        }
        report = dispatch_calculation(_ENDPOINT, options | {"samples": samples})
        self.assertEqual(report["settings"]["heater_contact_resistances_by_sector_m2_k_w"], resistance)
        self.assertIsNone(report["settings"]["heater_contact_resistance_m2_k_w"])
        self.assertEqual(report["settings"]["heater_separator_conductance_w_k"], 7.5)
        self.assertEqual(report["settings"]["heater_separator_heat_capacity_j_k"], 302.3)
        temperatures = {channel["channel"]: channel["points"][0]["predicted"] for channel in report["channels"]}
        self.assertLess(temperatures[names[0]], temperatures[names[1]])
        contact = report["diagnostics"]["frames"][-1]["modeled_contact_power_by_sector_w"]
        self.assertGreater(contact[0], contact[2])
        final = report["diagnostics"]["frames"][-1]
        transfers = final["modeled_separator_heat_flow_by_interface_w"]
        self.assertEqual(len(transfers), 6)
        self.assertGreater(sum(final["modeled_separator_heat_input_by_interface_w"]) - sum(transfers), 0.0)
        self.assertGreater(final["modeled_stored_separator_energy_j"], 0.0)
        self.assertAlmostEqual(report["recorded_calorimetry"][0]["nickel_model"]["modeled_balance_residual_j"], 0.0, delta=1e-5)
        self.assertLess(report["largest_energy_residual_j"], 1e-5)

        buffer = StringIO()
        writer = DictWriter(buffer, fieldnames=list(samples[0]))
        writer.writeheader()
        writer.writerows(samples)
        self.assertEqual(report, dispatch_calculation(_ENDPOINT, options | {"telemetry_csv": buffer.getvalue()}))

    def test_telemetry_applies_the_supplied_ratio_with_unequal_electrical_commands(self) -> None:
        channels = (*DRIVER_CHANNELS, "pm.9.90.junction_temperature_k")
        values = (291, 0.12, 1080, 1000, 920, 0, 0, 0, 291)
        samples = [asdict(KITTelemetrySample(0.0, name, value))
                   for name, value in zip(channels[:-1], values[:-1], strict=True)]
        samples.append(asdict(KITTelemetrySample(10.0, channels[-1], values[-1])))
        options = {
            "samples": samples, "duration_s": 10, "axial_cells": 8, "radial_cells": 2, "harmonics": 8,
            "time_step_s": 0.5, "heater_contact_resistance_m2_k_w": 3.2258e-5, "include_diagnostics": True,
        }
        baseline = dispatch_calculation(_ENDPOINT, options)
        mixed = dispatch_calculation(_ENDPOINT, {
            **options, "angular_mixing_model": "specified_ratio", "angular_fluid_mixing_ratio": 0.38,
        })
        self.assertEqual(mixed["settings"]["angular_fluid_mixing_ratio"], 0.38)
        frame = mixed["diagnostics"]["frames"][-1]
        self.assertEqual(frame["planes"][8]["angular_mixing_ratio"], 0.38)
        self.assertAlmostEqual(frame["commanded_electrical_power_w"], 3000.0)
        self.assertLess(mixed["channels"][0]["points"][0]["predicted"], baseline["channels"][0]["points"][0]["predicted"])
        self.assertLess(mixed["largest_energy_residual_j"], 1e-4)

    def test_diagnostics_preserve_solver_times_and_include_command_changes_between_observations(self) -> None:
        origin = 1000.0
        rows = _inputs(origin - 2.0) + [
            KITTelemetrySample(origin - 1.0, DRIVER_CHANNELS[2], 500.0),
            KITTelemetrySample(origin + 1.25, DRIVER_CHANNELS[2], 0.0),
            KITTelemetrySample(origin + 1.5, DRIVER_CHANNELS[1], 0.14),
            KITTelemetrySample(origin + 0.125, _OUTLET, 291.0),
            KITTelemetrySample(origin + 1.875, _OUTLET, 291.0),
        ]
        options = {"duration_s": 4.0, "prehistory_duration_s": 2.0, "time_origin_s": origin,
                   "clock_offsets_s": {_OUTLET: 0.125}, "samples": [asdict(row) for row in rows],
                   "heater_contact_resistance_m2_k_w": 3.2258e-5, "axial_cells": 8, "harmonics": 8}
        reference = dispatch_calculation(_ENDPOINT, options)
        enhanced = dispatch_calculation(_ENDPOINT, {**options, "include_diagnostics": True})
        self.assertIsNone(reference["diagnostics"])
        details = enhanced.pop("diagnostics")
        reference.pop("diagnostics")
        self.assertEqual(enhanced, reference)
        commands = details["power_commands"]
        self.assertEqual([point["time_s"] for point in commands], [0.0, 1.25, 4.0])
        self.assertAlmostEqual(commands[0]["commanded_electrical_power_w"], 500.0)
        self.assertEqual(commands[1]["commanded_electrical_power_w"], 0.0)
        self.assertEqual([frame["time_s"] for frame in details["frames"]], [0.0, 0.25, 2.0, 4.0])
        frame = details["frames"][2]
        self.assertEqual(frame["commanded_electrical_power_w"], 0.0)
        self.assertGreater(frame["modeled_nickel_contact_power_w"], 0.0)
        self.assertAlmostEqual(frame["modeled_nickel_contact_power_w"], sum(frame["modeled_contact_power_by_sector_w"]))
        self.assertTrue(all(plane["rayleigh_to_threshold_ratio"] is None for plane in frame["planes"]))
        with self.assertRaises(InputError) as invalid:
            dispatch_calculation(_ENDPOINT, {**options, "include_diagnostics": "true"})
        self.assertEqual(invalid.exception.field, "include_diagnostics")

    def test_replay_uses_flow_knots_only_and_can_compare_pressure_with_inertia(self) -> None:
        origin = 500.0
        pressure_channels = ("pressure.heated_span_pa", "pressure.nickel_span_pa", _RAW)
        rows = _inputs(origin)
        rows += [KITTelemetrySample(origin + t, DRIVER_CHANNELS[1], flow) for t, flow in ((2, 0.20), (3, 0.20), (5, 0.12), (7, 0.30))]
        rows += [KITTelemetrySample(origin + 1.25, DRIVER_CHANNELS[2], 600)]
        rows += [KITTelemetrySample(origin + time - 0.125, channel, 0.0)
                 for channel in pressure_channels for time in (1.5, 2.5, 4.0, 5.0)]
        adapter = {"tap_bore_diameter_m": 0.022, "straight_length_m": 0.06}
        options = {"duration_s": 5.0, "time_origin_s": origin, "samples": [asdict(row) for row in rows],
                   "heater_contact_resistance_m2_k_w": 3.2258e-5, "axial_cells": 8, "harmonics": 8,
                   "pressure_taps": {"upstream_adapter": adapter, "downstream_adapter": adapter},
                   "clock_offsets_s": dict.fromkeys(pressure_channels, 0.125), "include_diagnostics": True}
        with self.assertRaises(InputError) as invalid:
            dispatch_calculation(_ENDPOINT, {**options, "pressure_observation_model": "lumped_inertial"})
        self.assertEqual(invalid.exception.field, "pressure_observation_model")
        linear = {**options, "mass_flow_interpolation": "linear"}
        steady = dispatch_calculation(_ENDPOINT, linear)
        inertial = dispatch_calculation(_ENDPOINT, {**linear, "pressure_observation_model": "lumped_inertial"})
        self.assertEqual(steady["diagnostics"], inertial["diagnostics"])
        records = {frame["time_s"]: frame["flow_inertia"] for frame in inertial["diagnostics"]["frames"]}
        for time, flow, derivative in ((1.5, 0.18, 0.04), (2.5, 0.2, 0.0), (4.0, 0.16, -0.04), (5.0, 0.12, 0.0)):
            self.assertAlmostEqual(records[time]["mass_flow_kg_s"], flow)
            self.assertAlmostEqual(records[time]["mass_flow_derivative_kg_s2"], derivative)
        fields = dict(zip(pressure_channels, ("heated_span_pa", "nickel_span_pa", "raw_taps_pa"), strict=True))
        for original, corrected in zip(steady["channels"], inertial["channels"], strict=True):
            for before, after in zip(original["points"], corrected["points"], strict=True):
                delta = records[after["time_s"]][fields[corrected["channel"]]]
                self.assertAlmostEqual(after["predicted"] - before["predicted"], delta)

    def test_ramped_flow_calorimetry_integrates_the_product_of_two_linear_signals(self) -> None:
        rows = [replace(sample, value=0.1, expanded_uncertainty=0.003) if sample.channel == DRIVER_CHANNELS[1]
                else replace(sample, expanded_uncertainty=0.05) for sample in _inputs()]
        rows += [KITTelemetrySample(4, DRIVER_CHANNELS[1], 0.2, 0.003),
                 KITTelemetrySample(0, _OUTLET, 291.0, 0.05), KITTelemetrySample(4, _OUTLET, 295.0, 0.05)]
        report = replay_kit_water(rows, duration_s=4.0, electrical_heater=_ASSEMBLY, axial_cells=8, harmonics=8,
                                  maximum_calorimetry_gap_s=4.0, mass_flow_interpolation="linear")
        (record,) = report.recorded_calorimetry
        water = wall_fluid_isobar("water", 150000.0)
        rise = water.at_temperature(295.0).enthalpy_j_kg - water.at_temperature(291.0).enthalpy_j_kg
        expected = 4.0 * rise * (0.1 / 2.0 + 0.1 / 3.0)
        self.assertAlmostEqual(record.recorded_water_enthalpy_gain_j, expected)
        assert record.measurement_ranges is not None and record.measurement_ranges.water_enthalpy_gain is not None
        ranges = record.measurement_ranges.water_enthalpy_gain
        self.assertLess(ranges.lower_j, expected)
        self.assertGreater(ranges.upper_j, expected)

    def test_sparse_probes_use_intermediate_solver_steps_and_match_spatial_readouts(self) -> None:
        thermal_channels = (_OUTLET, "pm.9.90.junction_temperature_k", "heater.2.piece.2.temperature_k")
        rows = _inputs() + [KITTelemetrySample(1.0, channel, 950.0) for channel in DRIVER_CHANNELS[2:5]]
        rows += [KITTelemetrySample(time, channel, 291.0)
                 for time in (1.5, 9.0) for channel in thermal_channels]
        options = {"duration_s": 9.0, "electrical_heater": _ASSEMBLY, "axial_cells": 8, "harmonics": 8, "time_step_s": 0.125}
        for transport in ("implicit_upwind", "limited_remap"):
            instantaneous = replay_kit_water(
                rows, **options, advection_scheme=transport,
                temperature_sensor_response={channel: KITTemperatureSensorResponse(1e-8) for channel in thermal_channels},
            )
            for channel in instantaneous.channels:
                self.assertAlmostEqual(channel.points[-1].predicted, channel.points[-1].physical_prediction, places=6)
        lagged = replay_kit_water(
            rows, **options, temperature_sensor_response={channel: KITTemperatureSensorResponse(1.5) for channel in thermal_channels},
        )
        dense = rows + [KITTelemetrySample(time, channel, 291.0)
                        for time in (2.0, 3.125, 4.5, 7.0) for channel in thermal_channels]
        same_steps = replay_kit_water(
            dense, **options, temperature_sensor_response={channel: KITTemperatureSensorResponse(1.5) for channel in thermal_channels},
        )
        self.assertEqual(lagged.integration_steps, same_steps.integration_steps)
        self.assertAlmostEqual(lagged.largest_energy_residual_j, same_steps.largest_energy_residual_j, places=9)
        for sparse_channel, dense_channel in zip(lagged.channels, same_steps.channels, strict=True):
            last = sparse_channel.points[-1]
            self.assertGreater(last.physical_prediction, last.predicted)
            self.assertAlmostEqual(last.predicted, dense_channel.points[-1].predicted, places=10)

    def test_async_observations_are_compared_at_the_aligned_times(self) -> None:
        origin = 1000.0
        rows = _inputs(origin - 0.125) + [
            KITTelemetrySample(origin + 0.375, _OUTLET, 290.75, 0.30),
            KITTelemetrySample(origin + 1.125, _OUTLET, 291.75, 0.50),
            KITTelemetrySample(origin + 2.0, _OUTLET, 291.0),
            KITTelemetrySample(origin + 0.25, "pm.9.270.junction_temperature_k", 291.0),
            KITTelemetrySample(origin + 0.875, "heater.5.piece.2.temperature_k", 291.0),
        ]
        report = replay_kit_water(rows[::-1], duration_s=1.5, time_origin_s=origin, clock_offsets_s={_OUTLET: 0.125},
                                  electrical_heater=_ASSEMBLY, axial_cells=8, harmonics=8)
        comparisons = {comparison.channel: comparison for comparison in report.channels}
        water = comparisons[_OUTLET]
        self.assertEqual(report.observation_count, 4)
        self.assertEqual(report.observations_outside_window, 1)
        self.assertEqual(report.driver_stage_count, 1)
        self.assertEqual(report.maximum_driver_age_s[DRIVER_CHANNELS[0]], 1.625)
        self.assertEqual([point.time_s for point in water.points], [0.5, 1.25])
        self.assertEqual(water.points[0].recorded_time_s, origin + 0.375)
        self.assertAlmostEqual(water.bias, -0.25, places=8)
        self.assertAlmostEqual(water.mae, 0.50, places=8)
        self.assertAlmostEqual(water.rmse, (0.3125)**0.5, places=8)
        self.assertEqual(water.uncertainty_count, 2)
        self.assertEqual(water.within_reported_uncertainty, 1)
        self.assertLess(comparisons["pm.9.270.junction_temperature_k"].mae, 1e-8)
        self.assertLess(comparisons["heater.5.piece.2.temperature_k"].mae, 1e-8)

    def test_raw_tap_pressure_matches_analytic_isothermal_darcy_at_flow_change(self) -> None:
        geometry = kit_water_geometry()
        adapter = KITPressureAdapter(geometry.inner_diameter_m, 0.0)
        taps = KITPressureTaps(adapter, adapter)
        rows = _inputs() + [KITTelemetrySample(1.5, DRIVER_CHANNELS[1], 0.16)]
        properties = wall_fluid_isobar("water", 150000.0).at_temperature(291.0)
        diameter = geometry.inner_diameter_m
        for time, flow in ((0.5, 0.12), (1.5, 0.16)):
            flux = flow / (pi * diameter**2 / 4.0)
            re = flux * diameter / properties.viscosity_pa_s
            factor = (1.82 * log10(re) - 1.64)**-2
            expected = factor * geometry.nickel_length_m / diameter * flux**2 / (2.0 * properties.density_kg_m3)
            rows.append(KITTelemetrySample(time, _RAW, expected, 0.01))
        response = dispatch_calculation(_ENDPOINT, {
            "duration_s": 1.5, "heater_contact_resistance_m2_k_w": 3.2258e-5,
            "samples": [asdict(row) for row in rows], "pressure_taps": asdict(taps), "axial_cells": 8, "harmonics": 8,
        })
        raw = response["channels"][0]
        self.assertEqual(raw["within_reported_uncertainty"], 2)
        self.assertLess(raw["mae"], 1e-8)
        self.assertEqual(response["driver_stage_count"], 2)

    def test_output_timestamps_are_independent_of_input_events(self) -> None:
        stages = [KITTransientStage(time, 291.0, flow, (0.0,) * 6) for time, flow in
                  ((0.0, 0.12), (0.3, 0.15), (0.67, 0.14), (1.0, 0.12))]
        replay = solve_kit_water_transient(stages, duration_s=1.0, sample_times_s=(0.125, 0.5, 0.9), axial_cells=8, harmonics=8)
        self.assertEqual([frame.time_s for frame in replay.frames], [0.0, 0.125, 0.5, 0.9, 1.0])
        self.assertAlmostEqual(replay.frames[0].heated_span_pressure_drop_pa, replay.frames[-1].heated_span_pressure_drop_pa, places=9)


if __name__ == "__main__":
    unittest.main()
