"""Synchronize electrical and sensor recordings with the KIT transient model."""

from __future__ import annotations

import csv
import re
from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from io import StringIO
from itertools import pairwise
from math import fsum, pi, sqrt
from statistics import mean
from typing import Any

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.validation import real
from rocket_propulsion.thermodynamics.real_fluids import WallFluidIsobar, wall_fluid_isobar

from .kit_heater import (
    KIT_HEATER_THERMOCOUPLE_BORES,
    KITElectricalHeater,
    KITHeaterExterior,
    KITHeaterExteriorProbe,
    KITHeaterRadialResistance,
    KITHeaterRadialStorage,
    KITHeaterThermocouplePosition,
    _HeaterExteriorProbeProjection,
    kit_heater_geometry,
)
from .kit_outlet_mixer import KITOutletMixer, KITOutletMixerState
from .kit_pressure_sensor import (
    KITPressureImpulseLine,
    KITPressureImpulseLinePair,
    KITPressureImpulseLinePairProperties,
    KITPressureImpulseLineProperties,
    KITPressureSensorResponse,
)
from .kit_water_rig import (
    KITGeometry,
    KITNickelDimensions,
    KITPressureTaps,
    _pressure_reduction_subtraction,
    kit_heater_fluxes_from_power,
    kit_water_geometry,
)
from .kit_water_transient import (
    _MIXED_OUTLET_FIELD,
    KITFlowInertia,
    KITInitialTemperatureProfiles,
    KITTransientFrame,
    KITTransientStage,
    _LinearMassFlow,
    _pressure_observation_value,
    _PressureProbeRun,
    _TemperatureProbe,
    _TemperatureProbeRun,
    solve_kit_water_transient,
)

DRIVER_CHANNELS = ("water.inlet_temperature_k", "water.mass_flow_kg_s", *(f"heater.{i}.power_w" for i in range(1, 7)))
PIECE_POWER_CHANNELS = tuple(tuple(f"heater.{sector}.piece.{piece}.power_w" for sector in range(1, 7))
                             for piece in (1, 2))
_PIECE_DRIVERS = (*DRIVER_CHANNELS[:2], *(channel for row in PIECE_POWER_CHANNELS for channel in row))
_HEATER_EXTERIOR_DRIVERS = {
    "heater.exterior.air_temperature_k": "heater_air_temperature_k",
    "heater.exterior.radiating_temperature_k": "heater_radiating_temperature_k",
}
MIXED_OUTLET_CHANNEL = f"water.{_MIXED_OUTLET_FIELD}"
_NICKEL_OUTLET_CHANNEL = "water.outlet_temperature_k"
_RAW_PRESSURE = "pressure.raw_taps_pa"
_REDUCED_TAP_PRESSURE = "pressure.reduced_taps_pa"
_UPSTREAM_TAP_ABSOLUTE = "pressure.upstream_tap_absolute_pa"
_CSV_HEADER = ("time_s", "channel", "value", "expanded_uncertainty")


@dataclass(frozen=True, slots=True)
class KITTelemetrySample:
    time_s: float
    channel: str
    value: float
    expanded_uncertainty: float | None = None

    def __post_init__(self) -> None:
        for field in ("time_s", "value"):
            object.__setattr__(self, field, real(getattr(self, field), field))
        if not isinstance(self.channel, str) or not self.channel:
            raise InputError("Each telemetry sample requires a channel name.", field="channel")
        if self.expanded_uncertainty is not None:
            band = real(self.expanded_uncertainty, "expanded_uncertainty")
            if band <= 0:
                raise InputError("Measurement expanded uncertainty must be positive.", field="expanded_uncertainty")
            object.__setattr__(self, "expanded_uncertainty", band)


@dataclass(frozen=True, slots=True)
class KITMeasurementResidual:
    time_s: float
    recorded_time_s: float
    measured: float
    predicted: float
    residual: float
    expanded_uncertainty: float | None
    physical_prediction: float | None = None


@dataclass(frozen=True, slots=True)
class KITTemperatureSensorResponse:
    """Independently supplied effective response of the installed temperature sensor."""

    time_constant_s: float
    initial_temperature_k: float | None = None
    mount_conductance_fraction: float = 0.0
    mount_temperature_k: float | None = None

    def __post_init__(self) -> None:
        tau = real(self.time_constant_s, "temperature_sensor_response")
        initial = (None if self.initial_temperature_k is None
                   else real(self.initial_temperature_k, "temperature_sensor_response"))
        fraction = real(self.mount_conductance_fraction, "temperature_sensor_response")
        mount = (None if self.mount_temperature_k is None
                 else real(self.mount_temperature_k, "temperature_sensor_response"))
        if tau <= 0.0 or (initial is not None and initial <= 0.0):
            raise InputError("Use a positive sensor time constant and initial temperature.",
                             field="temperature_sensor_response")
        if not 0.0 <= fraction < 1.0 or (mount is not None and mount <= 0.0) or (fraction > 0.0 and mount is None):
            raise InputError("Use a mount conductance fraction in [0, 1) and supply a positive mount temperature for nonzero coupling.",
                             field="temperature_sensor_response")
        object.__setattr__(self, "time_constant_s", tau)
        object.__setattr__(self, "initial_temperature_k", initial)
        object.__setattr__(self, "mount_conductance_fraction", fraction)
        object.__setattr__(self, "mount_temperature_k", mount)


@dataclass(frozen=True, slots=True)
class KITChannelComparison:
    channel: str
    unit: str
    count: int
    bias: float
    mae: float
    rmse: float
    maximum_absolute_error: float
    uncertainty_count: int
    within_reported_uncertainty: int
    points: tuple[KITMeasurementResidual, ...]
    sensor_response: KITTemperatureSensorResponse | None = None
    physical_rmse: float | None = None
    pressure_sensor_response: KITPressureSensorResponse | None = None
    pressure_impulse_line: KITPressureImpulseLine | KITPressureImpulseLinePair | None = None
    pressure_impulse_line_properties: KITPressureImpulseLineProperties | KITPressureImpulseLinePairProperties | None = None


@dataclass(frozen=True, slots=True)
class KITReplaySettings:
    initial_temperature_k: float
    inlet_pressure_pa: float
    time_step_s: float
    axial_cells: int
    radial_cells: int
    harmonics: int
    advection_scheme: str
    heater_contact_resistance_m2_k_w: float | None
    effective_heater_capacity_per_sector_j_k: float
    heater_ambient_conductance_per_sector_w_k: float
    ambient_temperature_k: float
    ambient_heat_transfer_coefficient_w_m2_k: float
    pressure_taps: KITPressureTaps | None
    angular_mixing_model: str = "uniform_film"
    mass_flow_interpolation: str = "hold"
    pressure_observation_model: str = "quasi_steady"
    angular_fluid_mixing_ratio: float | None = None
    heater_contact_resistances_by_sector_m2_k_w: Sequence[float] | None = None
    heater_separator_conductance_w_k: float = 0.0
    heater_separator_heat_capacity_j_k: float = 0.0
    film_flow_time_constant_s: float = 0.0
    pressure_friction_model: str = "filonenko"
    nickel_absolute_roughness_m: float = 0.0
    nickel_wall_profile: str = "drawn"
    outlet_temperature_model: str = "cell_average"
    axial_dispersion_model: str = "constant"
    axial_thermal_diffusivity_m2_s: float = 0.0
    unheated_ambient_heat_transfer_coefficients_w_m2_k: tuple[float, float] = (0.0, 0.0)
    heater_command_layout: str = "sector_totals"
    heater_axial_conductance_w_k: float = 0.0
    initial_temperature_profiles: KITInitialTemperatureProfiles | None = None
    heater_axial_cells_per_piece: int | None = None
    heater_aluminum_conductivity_w_m_k: float | None = None
    heater_axial_cell_centers_m: tuple[float, ...] | None = None
    heater_exterior: KITHeaterExterior | None = None
    heater_thermocouple_datum_edges: Sequence[str] | None = None
    heater_thermocouples: tuple[KITHeaterThermocouplePosition, ...] = ()
    heater_radial_resistance: KITHeaterRadialResistance | None = None
    heater_radial_storage: KITHeaterRadialStorage | None = None
    heater_exterior_probes: dict[str, KITHeaterExteriorProbe] | None = None
    heater_exterior_driver_channels: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class KITReplayStartState:
    outlet_temperature_k: float
    stored_water_energy_j: float
    stored_nickel_energy_j: float
    stored_heater_energy_j: float
    stored_separator_energy_j: float = 0.0
    stored_insulation_energy_j: float = 0.0


@dataclass(frozen=True, slots=True)
class KITReplayOutletTransport:
    liquid_volume_m3: float
    water_inventory_kg: float
    initial_flow_residence_time_s: float
    temperature_at_comparison_start_k: float
    thermal_mixer: KITOutletMixer | None = None
    mixer_state_at_comparison_start: KITOutletMixerState | None = None
    final_mixer_state: KITOutletMixerState | None = None
    largest_mixer_energy_residual_j: float | None = None


@dataclass(frozen=True, slots=True)
class KITModeledEnergy:
    modeled_electrical_energy_j: float
    modeled_water_enthalpy_gain_j: float
    modeled_storage_change_j: float
    modeled_ambient_loss_j: float
    modeled_balance_residual_j: float


@dataclass(frozen=True, slots=True)
class KITEnergyRange:
    lower_j: float
    upper_j: float


@dataclass(frozen=True, slots=True)
class KITRecordedEnergyRanges:
    electrical_energy: KITEnergyRange | None
    water_enthalpy_gain: KITEnergyRange | None
    energy_remainder: KITEnergyRange | None
    missing_electrical_uncertainty_channels: tuple[str, ...]
    missing_water_uncertainty_channels: tuple[str, ...]
    temperature_band_outside_table_channels: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class KITRecordedCalorimetry:
    outlet_channel: str
    maximum_outlet_gap_s: float
    included_intervals: tuple[tuple[float, float], ...]
    integrated_duration_s: float
    skipped_gap_duration_s: float
    skipped_out_of_table_duration_s: float
    recorded_electrical_energy_j: float | None
    recorded_water_enthalpy_gain_j: float | None
    recorded_energy_remainder_j: float | None
    nickel_model: KITModeledEnergy | None
    measurement_ranges: KITRecordedEnergyRanges | None = None
    post_mixer_model: KITModeledEnergy | None = None


@dataclass(frozen=True, slots=True)
class KITReplayPowerCommand:
    time_s: float
    commanded_electrical_power_w: float
    commanded_power_by_piece_w: tuple[tuple[float, ...], ...] | None = None


@dataclass(frozen=True, slots=True)
class KITReplayPlaneDiagnostic:
    number: int
    rayleigh_to_threshold_ratio: float | None
    angular_mixing_ratio: float | None


@dataclass(frozen=True, slots=True)
class KITReplayDiagnosticFrame:
    time_s: float
    commanded_electrical_power_w: float
    modeled_nickel_contact_power_w: float
    modeled_contact_power_by_sector_w: tuple[float, ...]
    modeled_stored_heater_energy_j: float
    planes: tuple[KITReplayPlaneDiagnostic, ...]
    flow_inertia: KITFlowInertia | None = None
    modeled_separator_heat_flow_by_interface_w: tuple[float, ...] | None = None
    modeled_separator_heat_input_by_interface_w: tuple[float, ...] | None = None
    modeled_stored_separator_energy_j: float = 0.0
    applied_axial_diffusivity_m2_s: float = 0.0
    commanded_power_by_piece_w: tuple[tuple[float, ...], ...] = ()
    modeled_contact_power_by_piece_w: tuple[tuple[float, ...], ...] = ()
    modeled_axial_heat_flow_by_sector_w: tuple[float, ...] | None = None
    modeled_heater_axial_cell_temperatures_k: tuple[tuple[float, ...], ...] | None = None
    modeled_contact_power_by_axial_cell_w: tuple[tuple[float, ...], ...] | None = None
    modeled_heater_exterior_surface_temperatures_k: tuple[tuple[float, ...], ...] | None = None
    modeled_heater_exterior_heat_loss_by_axial_cell_w: tuple[tuple[float, ...], ...] | None = None
    modeled_heater_thermocouple_temperatures_k: tuple[tuple[float, ...], ...] | None = None
    modeled_aluminum_bore_temperatures_k: tuple[tuple[float, ...], ...] | None = None
    modeled_heater_radial_layer_temperatures_k: tuple[tuple[tuple[float, ...], ...], ...] | None = None
    outlet_mixer_state: KITOutletMixerState | None = None
    modeled_stored_insulation_energy_j: float = 0.0
    modeled_insulation_temperatures_k: tuple[tuple[tuple[float, ...], ...], ...] | None = None
    modeled_heat_into_insulation_by_axial_cell_w: tuple[tuple[float, ...], ...] | None = None
    modeled_exterior_convection_coefficients_w_m2_k: tuple[float, ...] | None = None
    heater_exterior_air_temperature_k: float | None = None
    heater_exterior_radiating_temperature_k: float | None = None


@dataclass(frozen=True, slots=True)
class KITReplayDiagnostics:
    geometry: KITGeometry
    power_commands: tuple[KITReplayPowerCommand, ...]
    frames: tuple[KITReplayDiagnosticFrame, ...]


@dataclass(frozen=True, slots=True)
class KITWaterReplay:
    source: str
    duration_s: float
    time_origin_s: float
    clock_offsets_s: dict[str, float]
    observation_count: int
    observations_outside_window: int
    driver_stage_count: int
    maximum_driver_age_s: dict[str, float]
    integration_steps: int
    largest_energy_residual_j: float
    settings: KITReplaySettings
    channels: tuple[KITChannelComparison, ...]
    prehistory_duration_s: float = 0.0
    comparison_start_state: KITReplayStartState | None = None
    outlet_transport: KITReplayOutletTransport | None = None
    recorded_calorimetry: tuple[KITRecordedCalorimetry, ...] = ()
    diagnostics: KITReplayDiagnostics | None = None


@dataclass(frozen=True, slots=True)
class _Observation:
    field: str
    unit: str
    row: int = 0
    column: int = 0
    reduce_pressure: bool = False
    exterior_projection: _HeaterExteriorProbeProjection | None = None

    def pressure_subtraction(self, frame: KITTransientFrame) -> float:
        if not self.reduce_pressure:
            return 0.0
        reduction = frame.pressure_reduction
        assert reduction is not None
        return _pressure_reduction_subtraction(reduction, include_stainless=self.field == "raw_taps")

    def read(self, frame: KITTransientFrame, *, use_flow_inertia: bool = False) -> float:
        if self.exterior_projection is not None:
            assert frame.electrical_heaters is not None
            surface = frame.electrical_heaters.exterior_surface_temperatures_k
            assert surface is not None
            return self.exterior_projection.read(surface)
        if self.field == "junction":
            return frame.planes[self.row].junction_temperature_k[self.column]
        if self.field == "heater_body":
            assert frame.electrical_heaters is not None  # Replay always includes the electrical model.
            return frame.electrical_heaters.axial_piece_temperatures_k[self.row][self.column]
        if self.field == "heater_thermocouple":
            assert frame.electrical_heaters is not None
            temperatures = frame.electrical_heaters.thermocouple_temperatures_k
            assert temperatures is not None
            return temperatures[self.row][self.column]
        if self.unit == "Pa":
            return _pressure_observation_value(
                self.field, frame.heated_span_pressure_drop_pa, frame.nickel_span_pressure_drop_pa,
                frame.pressure_taps, frame.flow_inertia if use_flow_inertia else None,
            ) - self.pressure_subtraction(frame)
        return float(getattr(frame, self.field))


def _observation_channels() -> dict[str, _Observation]:
    fields = {
        _NICKEL_OUTLET_CHANNEL: _Observation("outlet_temperature_k", "K"),
        MIXED_OUTLET_CHANNEL: _Observation(_MIXED_OUTLET_FIELD, "K"),
        "pressure.heated_span_pa": _Observation("heated_span_pressure_drop_pa", "Pa"),
        "pressure.nickel_span_pa": _Observation("nickel_span_pressure_drop_pa", "Pa"),
        _RAW_PRESSURE: _Observation("raw_taps", "Pa"),
        "pressure.reduced_nickel_span_pa": _Observation("nickel_span_pressure_drop_pa", "Pa", reduce_pressure=True),
        _REDUCED_TAP_PRESSURE: _Observation("raw_taps", "Pa", reduce_pressure=True),
    }
    for i, plane in enumerate(kit_water_geometry().wall_planes):
        for j, angle in enumerate(plane.azimuths_deg):
            fields[f"pm.{plane.number}.{angle}.junction_temperature_k"] = _Observation("junction", "K", i, j)
    for i in range(2):
        for j in range(6):
            prefix = f"heater.{j + 1}.piece.{i + 1}"
            fields[f"{prefix}.temperature_k"] = _Observation("heater_body", "K", i, j)
            for index, bore in enumerate(KIT_HEATER_THERMOCOUPLE_BORES):
                row = i * len(KIT_HEATER_THERMOCOUPLE_BORES) + index
                fields[f"{prefix}.bore.{bore}.temperature_k"] = _Observation("heater_thermocouple", "K", row, j)
    return fields


def read_kit_telemetry_csv(contents: str) -> tuple[KITTelemetrySample, ...]:
    """Read canonical long-form SI observations without inferring channel names or units."""
    if not isinstance(contents, str):
        raise InputError("Telemetry CSV must be text.", field="telemetry_csv")
    reader = csv.reader(StringIO(contents.removeprefix("\ufeff")), strict=True)
    try:
        header = tuple(next(reader, ()))
        if header not in (_CSV_HEADER, _CSV_HEADER[:-1]):
            raise InputError("Use time_s,channel,value and optional expanded_uncertainty as CSV headers.", field="telemetry_csv")
        result = []
        for row in reader:
            if not row:
                continue
            if len(row) != len(header):
                raise InputError(f"Unexpected number of CSV columns on line {reader.line_num}.", field="telemetry_csv")
            try:
                time, channel, value = float(row[0]), row[1].strip(), float(row[2])
                uncertainty = float(row[3]) if len(row) == 4 and row[3].strip() else None
            except ValueError as exc:
                raise InputError(f"Invalid CSV numeric value on line {reader.line_num}.", field="telemetry_csv") from exc
            try:
                result.append(KITTelemetrySample(time, channel, value, uncertainty))
            except (DomainError, InputError) as exc:
                raise InputError(f"Invalid CSV sample on line {reader.line_num}. {exc}", field="telemetry_csv") from exc
    except csv.Error as exc:
        raise InputError(f"Invalid telemetry CSV near line {reader.line_num}.", field="telemetry_csv") from exc
    return tuple(result)


def _held_driver(
    groups: dict[str, list[tuple[float, KITTelemetrySample]]], channel: str, start: float, duration: float,
    max_hold: float | None,
) -> tuple[float, dict[float, float], float]:
    timeline = groups.get(channel, [])
    prior = [(time, sample) for time, sample in timeline if time <= start]
    if not prior:
        raise InputError(f"{channel} needs a sample at or before the simulation start ({start:g} s).", field="samples")
    first_time, first_value = prior[-1]
    within = [(time, sample) for time, sample in timeline if start < time <= duration]
    timestamps = [first_time, *(time for time, _ in within), duration]
    age = max(b - a for a, b in pairwise(timestamps))
    if max_hold is not None and age > max_hold + 1e-12 * max(1.0, max_hold):
        raise InputError(f"{channel} exceeds the maximum hold time ({age:g} s).", field="maximum_input_hold_s")
    updates = {}
    last_value = first_value.value
    for time, sample in within:
        if sample.value != last_value:
            updates[time] = sample.value
            last_value = sample.value
    return first_value.value, updates, age


def _driver_stages(
    groups: dict[str, list[tuple[float, KITTelemetrySample]]], start: float, duration: float,
    solver_times: Mapping[float, float], max_hold: float | None, geometry: KITGeometry,
    driver_channels: tuple[str, ...], heater_exterior_channels: tuple[str, ...],
) -> tuple[tuple[KITTransientStage, ...], dict[str, float]]:
    active = {}
    updates: dict[float, dict[str, float]] = defaultdict(dict)
    ages = {}
    for channel in (*driver_channels, *heater_exterior_channels):
        active[channel], channel_updates, ages[channel] = _held_driver(groups, channel, start, duration, max_hold)
        for time, value in channel_updates.items():
            updates[time][channel] = value
    phases = []
    for time in sorted({start, *updates}):
        active.update(updates.get(time, {}))
        stage_inputs = (solver_times[time], active[DRIVER_CHANNELS[0]], active[DRIVER_CHANNELS[1]])
        exterior_inputs: dict[str, Any] = {
            _HEATER_EXTERIOR_DRIVERS[channel]: active[channel] for channel in heater_exterior_channels}
        if driver_channels == _PIECE_DRIVERS:
            powers = tuple(tuple(active[key] for key in row) for row in PIECE_POWER_CHANNELS)
            phases.append(KITTransientStage(*stage_inputs, heater_powers_by_piece_w=powers, **exterior_inputs))
        else:
            fluxes = kit_heater_fluxes_from_power([active[key] for key in DRIVER_CHANNELS[2:]], geometry=geometry)
            phases.append(KITTransientStage(*stage_inputs, fluxes, **exterior_inputs))
    return tuple(phases), ages


def _rmse(errors: list[float]) -> float:
    largest = max(map(abs, errors))
    return largest * sqrt(mean((error / largest)**2 for error in errors)) if largest else 0.0


def _enthalpy_range(
    sample: KITTelemetrySample, isobar: WallFluidIsobar, missing: set[str], outside: set[str],
) -> tuple[float, float] | None:
    uncertainty = sample.expanded_uncertainty
    if uncertainty is None:
        missing.add(sample.channel)
        return None
    lower, upper = sample.value - uncertainty, sample.value + uncertainty
    min_temp, max_temp = isobar.info.temperature_bounds_k
    if lower < min_temp or upper > max_temp:
        outside.add(sample.channel)
        return None
    return isobar.at_temperature(lower).enthalpy_j_kg, isobar.at_temperature(upper).enthalpy_j_kg


def _nonnegative_range(sample: KITTelemetrySample, missing: set[str]) -> tuple[float, float] | None:
    uncertainty = sample.expanded_uncertainty
    if uncertainty is None:
        missing.add(sample.channel)
        return None
    return max(0.0, sample.value - uncertainty), sample.value + uncertainty


def _linear_flow_range(
    time: float, ramp: _LinearMassFlow, samples: tuple[KITTelemetrySample, ...], missing: set[str],
) -> tuple[float, float] | None:
    index = bisect_right(ramp.times, time) - 1
    lower = _nonnegative_range(samples[index], missing)
    if index == len(samples) - 1:
        return lower
    upper = _nonnegative_range(samples[index + 1], missing)
    if lower is None or upper is None:
        return None
    alpha = (time - ramp.times[index]) / (ramp.times[index + 1] - ramp.times[index])
    return lower[0] + alpha * (upper[0] - lower[0]), lower[1] + alpha * (upper[1] - lower[1])


def _total_energy_range(terms: list[tuple[float, float]]) -> KITEnergyRange:
    return KITEnergyRange(fsum(lower for lower, _ in terms), fsum(upper for _, upper in terms))


def _recorded_calorimetry(
    channel: str, series: list[tuple[float, KITTelemetrySample]], max_gap: float,
    groups: Mapping[str, list[tuple[float, KITTelemetrySample]]],
    driver_times: list[float], solver_times: Mapping[float, float],
    frames: Mapping[float, KITTransientFrame], inlet_pressure_pa: float,
    mass_flow_ramp: _LinearMassFlow | None, flow_samples: tuple[KITTelemetrySample, ...],
    driver_channels: tuple[str, ...],
    mixer_states: Mapping[float, KITOutletMixerState] | None,
) -> KITRecordedCalorimetry:
    isobar = wall_fluid_isobar("water", inlet_pressure_pa)
    driver_records = [groups[name] for name in driver_channels]
    driver_record_times = [tuple(time for time, _ in records) for records in driver_records]
    intervals: list[tuple[float, float]] = []
    skipped = []
    outside_table = []
    min_temp, max_temp = isobar.info.temperature_bounds_k
    electrical_terms = []
    water_terms = []
    electrical_range_terms = []
    water_range_terms = []
    missing_electrical: set[str] = set()
    missing_water: set[str] = set()
    bands_outside_table: set[str] = set()
    nickel_frames = []
    # Two-point Gauss integration is exact for linearly varying flow times
    # linearly interpolated outlet enthalpy. Its weights are also positive.
    quadrature = ((0.5, 1.0),) if mass_flow_ramp is None else (
        (0.5 - 0.5 / sqrt(3.0), 0.5), (0.5 + 0.5 / sqrt(3.0), 0.5),
    )
    for (left, before), (right, after) in pairwise(series):
        gap = right - left
        if gap > max_gap + 1e-12 * max_gap:
            skipped.append(gap)
            continue
        if not (min_temp <= before.value <= max_temp and min_temp <= after.value <= max_temp):
            outside_table.append(gap)
            continue
        intervals.append((left, right))
        start, end = solver_times[left], solver_times[right]
        if channel == _NICKEL_OUTLET_CHANNEL or mixer_states:
            nickel_frames.append((frames[start], frames[end]))
        event_times = (left, *driver_times[bisect_right(driver_times, left):bisect_left(driver_times, right)], right)
        first_h = isobar.at_temperature(before.value).enthalpy_j_kg
        last_h = isobar.at_temperature(after.value).enthalpy_j_kg
        first_band = _enthalpy_range(before, isobar, missing_water, bands_outside_table)
        last_band = _enthalpy_range(after, isobar, missing_water, bands_outside_table)
        for a, b in pairwise(event_times):
            dt = b - a
            inlet, flow, *powers = (
                records[bisect_right(times, a) - 1][1] for records, times in zip(driver_records, driver_record_times, strict=True)
            )
            inlet_h = isobar.at_temperature(inlet.value).enthalpy_j_kg
            electrical_terms.append(dt * fsum(sample.value for sample in powers))

            power_bands = [_nonnegative_range(sample, missing_electrical) for sample in powers]
            if not missing_electrical:
                power_ranges = [band for band in power_bands if band is not None]
                electrical_range_terms.append((dt * fsum(lo for lo, _ in power_ranges),
                                               dt * fsum(hi for _, hi in power_ranges)))
            inlet_band = _enthalpy_range(inlet, isobar, missing_water, bands_outside_table)
            for location, weight in quadrature:
                time = a + location * dt
                fraction = ((a - left) + location * dt) / gap
                outlet_h = first_h + fraction * (last_h - first_h)
                flow_value = flow.value if mass_flow_ramp is None else mass_flow_ramp.at(time)[0]
                water_terms.append(dt * weight * flow_value * (outlet_h - inlet_h))
                flow_band = (_nonnegative_range(flow, missing_water) if mass_flow_ramp is None
                             else _linear_flow_range(time, mass_flow_ramp, flow_samples, missing_water))
                if first_band is not None and last_band is not None and inlet_band is not None and flow_band is not None:
                    lo = (1.0 - fraction) * first_band[0] + fraction * last_band[0] - inlet_band[1]
                    hi = (1.0 - fraction) * first_band[1] + fraction * last_band[1] - inlet_band[0]
                    products = (flow_band[0] * lo, flow_band[1] * lo, flow_band[0] * hi, flow_band[1] * hi)
                    water_range_terms.append((dt * weight * min(products), dt * weight * max(products)))
    electrical = fsum(electrical_terms) if intervals else None
    water = fsum(water_terms) if intervals else None
    model = None
    if nickel_frames:
        def stored(frame: KITTransientFrame) -> float:
            assert frame.electrical_heaters is not None
            heaters = frame.electrical_heaters
            return (frame.stored_fluid_energy_j + frame.stored_wall_energy_j + heaters.stored_heater_energy_j
                    + heaters.stored_separator_energy_j + heaters.stored_insulation_energy_j)

        model = KITModeledEnergy(
            fsum(b.heater_energy_j - a.heater_energy_j for a, b in nickel_frames),
            fsum(b.flow_enthalpy_gain_j - a.flow_enthalpy_gain_j for a, b in nickel_frames),
            fsum(stored(b) - stored(a) for a, b in nickel_frames),
            fsum(b.ambient_heat_loss_j - a.ambient_heat_loss_j for a, b in nickel_frames),
            fsum(b.energy_residual_j - a.energy_residual_j for a, b in nickel_frames),
        )
    post_mixer_model = None
    if model is not None and channel == MIXED_OUTLET_CHANNEL and mixer_states:
        pairs = [(mixer_states[a.time_s], mixer_states[b.time_s]) for a, b in nickel_frames]
        extra_water = fsum((b.outlet_excess_enthalpy_j - a.outlet_excess_enthalpy_j)
                           - (b.inlet_excess_enthalpy_j - a.inlet_excess_enthalpy_j) for a, b in pairs)
        extra_storage = fsum((b.stored_water_energy_j - a.stored_water_energy_j)
                             + (b.stored_metal_energy_j - a.stored_metal_energy_j) for a, b in pairs)
        extra_ambient = fsum(b.ambient_loss_j - a.ambient_loss_j for a, b in pairs)
        post_mixer_model = KITModeledEnergy(
            model.modeled_electrical_energy_j, model.modeled_water_enthalpy_gain_j + extra_water,
            model.modeled_storage_change_j + extra_storage, model.modeled_ambient_loss_j + extra_ambient,
            model.modeled_balance_residual_j + fsum(b.energy_residual_j - a.energy_residual_j for a, b in pairs),
        )
    measurement_ranges = None
    if intervals:
        electrical_range = None if missing_electrical else _total_energy_range(electrical_range_terms)
        water_range = None if missing_water or bands_outside_table else _total_energy_range(water_range_terms)
        remainder_range = None
        if electrical_range is not None and water_range is not None:
            remainder_range = KITEnergyRange(electrical_range.lower_j - water_range.upper_j,
                                            electrical_range.upper_j - water_range.lower_j)
        measurement_ranges = KITRecordedEnergyRanges(
            electrical_range, water_range, remainder_range, tuple(sorted(missing_electrical)),
            tuple(sorted(missing_water)), tuple(sorted(bands_outside_table)),
        )
    return KITRecordedCalorimetry(
        channel, max_gap, tuple(intervals), fsum(b - a for a, b in intervals), fsum(skipped), fsum(outside_table), electrical, water,
        None if electrical is None or water is None else electrical - water,
        model if channel == _NICKEL_OUTLET_CHANNEL else None, measurement_ranges, post_mixer_model,
    )


def _replay_diagnostics(
    geometry: KITGeometry, phases: tuple[KITTransientStage, ...], solver_times: Mapping[float, float],
    comparison_times: set[float], frames: Mapping[float, KITTransientFrame], duration: float,
    mixer_states: Mapping[float, KITOutletMixerState],
) -> KITReplayDiagnostics:
    aligned_times = {shifted: time for time, shifted in solver_times.items()}
    first_stage = bisect_right([phase.time_s for phase in phases], solver_times[0.0]) - 1
    sector_area = pi * geometry.inner_diameter_m * geometry.effective_heated_length_m / 6.0

    def command(time: float, stage: KITTransientStage) -> KITReplayPowerCommand:
        pieces = stage.heater_powers_by_piece_w
        power = sector_area * fsum(stage.heater_fluxes_w_m2) if pieces is None else fsum(power for row in pieces for power in row)
        return KITReplayPowerCommand(time, power, pieces)

    commands = [command(0.0, phases[first_stage])]
    for stage in phases[first_stage + 1:]:
        current = command(aligned_times[stage.time_s], stage)
        previous = commands[-1]
        if (current.commanded_electrical_power_w != previous.commanded_electrical_power_w
                or current.commanded_power_by_piece_w != previous.commanded_power_by_piece_w):
            commands.append(current)
    if commands[-1].time_s < duration:
        commands.append(replace(commands[-1], time_s=duration))

    snapshots = []
    for time in sorted(comparison_times | {0.0, duration}):
        frame = frames[solver_times[time]]
        heaters = frame.electrical_heaters
        assert heaters is not None
        snapshots.append(KITReplayDiagnosticFrame(
            time, frame.heater_power_w, heaters.net_contact_power_w, heaters.contact_power_by_sector_w,
            heaters.stored_heater_energy_j, tuple(
                KITReplayPlaneDiagnostic(plane.number, plane.buoyancy_rayleigh_to_threshold_ratio, plane.angular_fluid_mixing_ratio)
                for plane in frame.planes
            ), frame.flow_inertia, heaters.separator_heat_flow_by_interface_w,
            heaters.separator_heat_input_by_interface_w, heaters.stored_separator_energy_j,
            frame.applied_axial_diffusivity_m2_s,
            heaters.commanded_power_by_piece_w, heaters.contact_power_by_piece_w,
            heaters.axial_heat_flow_by_sector_w,
            heaters.axial_cell_temperatures_k, heaters.contact_power_by_axial_cell_w,
            heaters.exterior_surface_temperatures_k, heaters.exterior_heat_loss_by_axial_cell_w,
            heaters.thermocouple_temperatures_k,
            heaters.aluminum_bore_temperatures_k,
            heaters.radial_layer_temperatures_k,
            mixer_states.get(frame.time_s),
            heaters.stored_insulation_energy_j,
            heaters.insulation_temperatures_k,
            heaters.heat_into_insulation_by_axial_cell_w,
            heaters.exterior_convection_coefficients_w_m2_k,
            heaters.exterior_air_temperature_k,
            heaters.exterior_radiating_temperature_k,
        ))
    return KITReplayDiagnostics(geometry, tuple(commands), tuple(snapshots))


def replay_kit_water(
    samples: Sequence[KITTelemetrySample], *, duration_s: float, electrical_heater: KITElectricalHeater,
    source: str = "Unspecified", time_origin_s: float = 0.0, clock_offsets_s: Mapping[str, float] | None = None,
    maximum_input_hold_s: float | None = None, pressure_taps: KITPressureTaps | None = None,
    nickel_dimensions: KITNickelDimensions | None = None,
    nickel_wall_profile: str = "drawn",
    outlet_temperature_model: str = "cell_average",
    axial_dispersion_model: str = "constant",
    axial_thermal_diffusivity_m2_s: float = 0.0,
    unheated_ambient_heat_transfer_coefficients_w_m2_k: Sequence[float] = (0.0, 0.0),
    inlet_pressure_pa: float = 150000.0, initial_temperature_k: float | None = None, time_step_s: float = 0.125,
    initial_temperature_profiles: KITInitialTemperatureProfiles | None = None,
    axial_cells: int = 32, radial_cells: int = 4, harmonics: int = 18,
    ambient_temperature_k: float = 293.15, ambient_heat_transfer_coefficient_w_m2_k: float = 0.0,
    advection_scheme: str = "implicit_upwind",
    angular_mixing_model: str = "uniform_film",
    angular_fluid_mixing_ratio: float | None = None,
    mass_flow_interpolation: str = "hold",
    film_flow_time_constant_s: float = 0.0,
    pressure_friction_model: str = "filonenko",
    nickel_absolute_roughness_m: float = 0.0,
    pressure_observation_model: str = "quasi_steady",
    temperature_sensor_response: Mapping[str, KITTemperatureSensorResponse] | None = None,
    heater_exterior_probes: Mapping[str, KITHeaterExteriorProbe] | None = None,
    pressure_sensor_response: Mapping[str, KITPressureSensorResponse] | None = None,
    pressure_impulse_line: Mapping[str, KITPressureImpulseLine | KITPressureImpulseLinePair] | None = None,
    prehistory_duration_s: float = 0.0,
    outlet_hold_up_volume_m3: float | None = None,
    outlet_mixer: KITOutletMixer | None = None,
    maximum_calorimetry_gap_s: float | None = None,
    include_diagnostics: bool = False,
) -> KITWaterReplay:
    """Replay zero-order-held commands and compare observations at exact aligned timestamps."""
    duration = real(duration_s, "duration_s")
    origin = real(time_origin_s, "time_origin_s")
    prehistory = real(prehistory_duration_s, "prehistory_duration_s")
    if not isinstance(include_diagnostics, bool):
        raise InputError("include_diagnostics must be boolean.", field="include_diagnostics")
    if mass_flow_interpolation not in ("hold", "linear"):
        raise InputError("Use hold or linear for mass flow interpolation.", field="mass_flow_interpolation")
    if pressure_observation_model not in ("quasi_steady", "lumped_inertial"):
        raise InputError("Select quasi_steady or lumped_inertial.", field="pressure_observation_model")
    use_flow_inertia = pressure_observation_model == "lumped_inertial"
    if use_flow_inertia and mass_flow_interpolation != "linear":
        raise InputError("Lumped flow inertia requires linear mass flow interpolation.", field="pressure_observation_model")
    if duration <= 0:
        raise InputError("Replay duration must be positive.", field="duration_s")
    if prehistory < 0.0:
        raise InputError("Replay prehistory duration must be nonnegative.", field="prehistory_duration_s")
    simulation_duration = real(duration + prehistory, "prehistory_duration_s")
    start = -prehistory if prehistory else 0.0
    if not isinstance(source, str) or not source.strip():
        raise InputError("Replay needs a nonempty source label.", field="source")
    if not isinstance(electrical_heater, KITElectricalHeater):
        raise InputError("Electrical replay requires a heater contact configuration.", field="electrical_heater")
    max_hold = None if maximum_input_hold_s is None else real(maximum_input_hold_s, "maximum_input_hold_s")
    if max_hold is not None and max_hold <= 0:
        raise InputError("The maximum hold interval must be positive.", field="maximum_input_hold_s")
    calorimetry_gap = (None if maximum_calorimetry_gap_s is None
                       else real(maximum_calorimetry_gap_s, "maximum_calorimetry_gap_s"))
    if calorimetry_gap is not None and calorimetry_gap <= 0.0:
        raise InputError("The maximum calorimetry gap must be positive.", field="maximum_calorimetry_gap_s")
    observations = _observation_channels()
    geometry = kit_water_geometry(nickel_dimensions)
    if heater_exterior_probes is not None and not isinstance(heater_exterior_probes, Mapping):
        raise InputError("Supply exterior probe locations keyed by probe identifier.", field="heater_exterior_probes")
    exterior_probes = dict(heater_exterior_probes or {})
    if exterior_probes:
        if electrical_heater.exterior is None:
            raise InputError("Exterior probes require the geometry-based heater_exterior boundary.", field="heater_exterior_probes")
        drawn = kit_heater_geometry(geometry)
        for name, position in exterior_probes.items():
            if not isinstance(name, str) or re.fullmatch(r"[a-z][a-z0-9_]*", name) is None:
                raise InputError("Probe identifiers must start with a lowercase letter and use letters, digits or underscores.",
                                 field="heater_exterior_probes")
            if not isinstance(position, KITHeaterExteriorProbe):
                raise InputError("Use KITHeaterExteriorProbe for each exterior location.", field="heater_exterior_probes")
            projection = position._projection(drawn, electrical_heater.axial_cells_per_piece)
            observations[f"heater.exterior.{name}.temperature_k"] = _Observation(
                "heater_exterior", "K", exterior_projection=projection,
            )
    if pressure_impulse_line is not None and not isinstance(pressure_impulse_line, Mapping):
        raise InputError("Use an impulse-line mapping keyed by channel.", field="pressure_impulse_line")
    impulse_lines = dict(pressure_impulse_line or {})
    pair_channels = {channel for channel, line in impulse_lines.items() if isinstance(line, KITPressureImpulseLinePair)}
    if clock_offsets_s is not None and not isinstance(clock_offsets_s, Mapping):
        raise InputError("Use a clock offset mapping keyed by channel.", field="clock_offsets_s")
    offsets = {} if clock_offsets_s is None else {
        channel: real(value, "clock_offsets_s") for channel, value in clock_offsets_s.items()
    }
    groups: dict[str, list[tuple[float, KITTelemetrySample]]] = defaultdict(list)
    for sample in samples:
        if not isinstance(sample, KITTelemetrySample):
            raise InputError("Expected KIT telemetry samples.", field="samples")
        channel = sample.channel
        reference_driver = bool(pair_channels) and channel == _UPSTREAM_TAP_ABSOLUTE
        if (not reference_driver and channel not in observations and channel not in DRIVER_CHANNELS
                and channel not in _PIECE_DRIVERS and channel not in _HEATER_EXTERIOR_DRIVERS):
            raise InputError(f"Unknown KIT telemetry channel {channel!r}.", field="channel")
        if ((reference_driver or channel.endswith("temperature_k") or channel == DRIVER_CHANNELS[1]) and sample.value <= 0
                or channel.endswith("power_w") and sample.value < 0):
            raise InputError(f"Invalid physical value for {channel}.", field="value")
        local_time = real(sample.time_s - origin + offsets.get(channel, 0.0), "time_s")
        groups[channel].append((local_time, sample))
    if offsets.keys() - groups.keys():
        raise InputError("Every clock correction must name a channel present in the recording.", field="clock_offsets_s")
    heater_exterior_channels = tuple(channel for channel in _HEATER_EXTERIOR_DRIVERS if channel in groups)
    if heater_exterior_channels and electrical_heater.exterior is None:
        raise InputError("Recorded heater surroundings require the geometry-based heater_exterior boundary.", field="heater_exterior")
    for channel, series in groups.items():
        series.sort(key=lambda item: item[0])
        if any(a[0] == b[0] for a, b in pairwise(series)):
            raise InputError(f"Duplicate timestamp on {channel}.", field="time_s")
    targets = {channel: [(time, sample) for time, sample in series if 0 <= time <= duration]
               for channel, series in groups.items() if channel in observations}
    if electrical_heater.thermocouple_datum_edges is None and any(
        series and observations[channel].field == "heater_thermocouple" for channel, series in targets.items()
    ):
        raise InputError("Heater bore telemetry requires the drawing datum edge for each installed piece.",
                         field="heater_thermocouple_datum_edges")
    requested = {time for series in targets.values() for time, _ in series}
    if not requested:
        raise InputError("Include at least one measured output within the replay window.", field="samples")
    thermal_requested = {time for channel, series in targets.items() if channel not in pair_channels for time, _ in series}
    piece_telemetry = bool(groups.keys() & set(_PIECE_DRIVERS[2:]))
    if piece_telemetry and groups.keys() & set(DRIVER_CHANNELS[2:]):
        raise InputError("Use either six sector total powers or twelve axial piece powers in a recording.", field="samples")
    driver_channels = _PIECE_DRIVERS if piece_telemetry else DRIVER_CHANNELS
    driver_times = sorted({time for channel in driver_channels for time, _ in groups.get(channel, ())
                           if start < time <= duration})
    exterior_times = {time for channel in heater_exterior_channels for time, _ in groups[channel] if start < time <= duration}
    upstream_tap_trace: dict[float, float] = {}
    if pair_channels:
        first, updates, age = _held_driver(groups, _UPSTREAM_TAP_ABSOLUTE, start, duration, max_hold)
        upstream_tap_trace = {start: first, **updates}
    aligned_times = sorted({start, 0.0, duration, *requested, *driver_times, *exterior_times, *upstream_tap_trace})
    shifted_times = [time + prehistory for time in aligned_times]
    if any(next_time <= time for time, next_time in pairwise(shifted_times)):
        raise InputError("The prehistory length cannot represent distinct telemetry times at the solver clock precision.",
                         field="prehistory_duration_s")
    solver_times = dict(zip(aligned_times, shifted_times, strict=True))
    phases, ages = _driver_stages(groups, start, duration, solver_times, max_hold, geometry,
                                  driver_channels, heater_exterior_channels)
    if pair_channels:
        ages[_UPSTREAM_TAP_ABSOLUTE] = age
    aligned_ramp = solver_ramp = None
    flow_samples: tuple[KITTelemetrySample, ...] = ()
    if mass_flow_interpolation == "linear":
        flow_timeline = groups[DRIVER_CHANNELS[1]]
        first = bisect_right(flow_timeline, start, key=lambda entry: entry[0]) - 1
        last = bisect_right(flow_timeline, duration, key=lambda entry: entry[0])
        times, flow_samples = zip(*flow_timeline[first:last], strict=True)
        values = tuple(sample.value for sample in flow_samples)
        aligned_ramp = _LinearMassFlow(times, values)
        solver_ramp = _LinearMassFlow(tuple(solver_times.get(time, time + prehistory) for time in times), values)
    if pressure_taps is None and (targets.get(_RAW_PRESSURE) or targets.get(_REDUCED_TAP_PRESSURE)):
        raise InputError("Tap observations require both pressure adapter geometries.", field="pressure_taps")
    outlet_volume = (None if outlet_hold_up_volume_m3 is None
                     else real(outlet_hold_up_volume_m3, "outlet_hold_up_volume_m3"))
    if outlet_volume is not None and outlet_volume <= 0.0:
        raise InputError("The post-mixer outlet requires a positive installed water volume.", field="outlet_hold_up_volume_m3")
    if outlet_mixer is not None and not isinstance(outlet_mixer, KITOutletMixer):
        raise InputError("Supply a KITOutletMixer for the thermal outlet path.", field="outlet_mixer")
    if (targets.get(MIXED_OUTLET_CHANNEL) or outlet_mixer is not None) and outlet_volume is None:
        raise InputError("Specify the installed liquid volume to compare post-mixer temperatures.", field="outlet_hold_up_volume_m3")
    if temperature_sensor_response is not None and not isinstance(temperature_sensor_response, Mapping):
        raise InputError("Use a temperature sensor response mapping keyed by channel.", field="temperature_sensor_response")
    responses = dict(temperature_sensor_response or {})
    probes = {}
    for channel, configured in responses.items():
        if not targets.get(channel) or observations[channel].unit != "K":
            raise InputError(f"Sensor response requires a measured temperature channel in the replay window: {channel!r}.",
                             field="temperature_sensor_response")
        if not isinstance(configured, KITTemperatureSensorResponse):
            raise InputError("Use KITTemperatureSensorResponse for each selected channel.", field="temperature_sensor_response")
        observation = observations[channel]
        probes[channel] = _TemperatureProbe(observation.field, observation.row, observation.column,
                                           configured.time_constant_s, configured.initial_temperature_k,
                                           configured.mount_conductance_fraction, configured.mount_temperature_k,
                                           observation.exterior_projection)
    sensor_run = _TemperatureProbeRun(probes, outlet_volume, outlet_mixer) if probes or outlet_volume is not None else None
    if pressure_sensor_response is not None and not isinstance(pressure_sensor_response, Mapping):
        raise InputError("Use a pressure sensor response mapping keyed by channel.", field="pressure_sensor_response")
    pressure_responses = dict(pressure_sensor_response or {})
    pressure_probes: dict[str, tuple[str, KITPressureSensorResponse | KITPressureImpulseLine | KITPressureImpulseLinePair]] = {}
    for channel, configuration in pressure_responses.items():
        if not targets.get(channel) or observations[channel].unit != "Pa":
            raise InputError(f"Pressure response requires a measured pressure channel in the replay window: {channel!r}.",
                             field="pressure_sensor_response")
        if not isinstance(configuration, KITPressureSensorResponse):
            raise InputError("Use KITPressureSensorResponse for each selected channel.", field="pressure_sensor_response")
        pressure_probes[channel] = (observations[channel].field, configuration)
    for line_channel, line in impulse_lines.items():
        if not targets.get(line_channel) or observations[line_channel].field != "raw_taps":
            raise InputError("Impulse-line geometry requires an observed raw or reduced tap pressure in the replay window.",
                             field="pressure_impulse_line")
        if not isinstance(line, (KITPressureImpulseLine, KITPressureImpulseLinePair)) or line_channel in pressure_probes:
            raise InputError("Choose one pressure response model per channel, using a line or line pair for geometry.",
                             field="pressure_impulse_line")
        pressure_probes[line_channel] = ("raw_taps", line)
    pressure_run = _PressureProbeRun(
        pressure_probes, use_flow_inertia, {solver_times[time]: value for time, value in upstream_tap_trace.items()},
        {channel: {solver_times[time] for time, _ in targets[channel]} for channel in pair_channels},
        {channel for channel in pair_channels if observations[channel].reduce_pressure},
    ) if pressure_probes else None
    run = solve_kit_water_transient(
        phases, duration_s=simulation_duration, inlet_pressure_pa=inlet_pressure_pa, initial_temperature_k=initial_temperature_k,
        initial_temperature_profiles=initial_temperature_profiles,
        electrical_heater=electrical_heater, pressure_taps=pressure_taps, nickel_dimensions=nickel_dimensions,
        nickel_wall_profile=nickel_wall_profile,
        outlet_temperature_model=outlet_temperature_model,
        axial_dispersion_model=axial_dispersion_model, axial_thermal_diffusivity_m2_s=axial_thermal_diffusivity_m2_s,
        unheated_ambient_heat_transfer_coefficients_w_m2_k=unheated_ambient_heat_transfer_coefficients_w_m2_k,
        sample_times_s=[solver_times[time] for time in sorted(thermal_requested | {0.0})],
        time_step_s=time_step_s, axial_cells=axial_cells, radial_cells=radial_cells, harmonics=harmonics,
        advection_scheme=advection_scheme, angular_mixing_model=angular_mixing_model,
        angular_fluid_mixing_ratio=angular_fluid_mixing_ratio,
        mass_flow_interpolation=mass_flow_interpolation, _mass_flow_trace=solver_ramp,
        film_flow_time_constant_s=film_flow_time_constant_s,
        pressure_friction_model=pressure_friction_model, nickel_absolute_roughness_m=nickel_absolute_roughness_m,
        ambient_temperature_k=ambient_temperature_k, ambient_heat_transfer_coefficient_w_m2_k=ambient_heat_transfer_coefficient_w_m2_k,
        _sensor_run=sensor_run, _pressure_run=pressure_run,
    )
    frames = {frame.time_s: frame for frame in run.frames}
    comparisons = []
    for channel, series in sorted(targets.items()):
        if not series:
            continue
        definition = observations[channel]
        response = responses.get(channel)
        pressure_response = pressure_responses.get(channel)
        impulse_line = impulse_lines.get(channel)
        has_pressure_response = pressure_response is not None or impulse_line is not None
        points = []
        physical_errors = []
        for time, sample in series:
            solver_time = solver_times[time]
            if channel in pair_channels:
                assert pressure_run is not None
                reading = pressure_run.paired_output[channel][solver_time]
                physical = reading.physical_pa
                prediction = reading.indicated_pa
            else:
                if channel == MIXED_OUTLET_CHANNEL:
                    assert sensor_run is not None
                    physical = sensor_run.mixed_outlet_k[solver_time]
                else:
                    physical = definition.read(frames[solver_time], use_flow_inertia=use_flow_inertia)
                prediction = physical
                if sensor_run is not None and response is not None:
                    prediction = sensor_run.output[solver_time][channel]
                if pressure_run is not None and has_pressure_response:
                    prediction = pressure_run.output[solver_time][channel] - definition.pressure_subtraction(frames[solver_time])
            has_response = response is not None or has_pressure_response
            if has_response:
                physical_errors.append(physical - sample.value)
            points.append(KITMeasurementResidual(time, sample.time_s, sample.value, prediction,
                                                prediction - sample.value, sample.expanded_uncertainty,
                                                physical if has_response else None))
        errors = [point.residual for point in points]
        intervals = [point for point in points if point.expanded_uncertainty is not None]
        comparisons.append(KITChannelComparison(
            channel, definition.unit, len(points), mean(errors), mean(map(abs, errors)), _rmse(errors), max(map(abs, errors)),
            len(intervals), sum(abs(point.residual) <= (point.expanded_uncertainty or 0.0) for point in intervals), tuple(points),
            response, _rmse(physical_errors) if physical_errors else None, pressure_response,
            impulse_line, pressure_run.impulse_line_properties.get(channel) if pressure_run is not None else None,
        ))
    assert run.heater_capacity_per_sector_j_k is not None  # Replay always includes an electrical heater.
    settings = KITReplaySettings(
        phases[0].inlet_temperature_k if initial_temperature_k is None else initial_temperature_k,
        inlet_pressure_pa, time_step_s, axial_cells, radial_cells, harmonics, run.advection_scheme,
        electrical_heater.contact_resistance_m2_k_w, run.heater_capacity_per_sector_j_k,
        electrical_heater.ambient_conductance_per_sector_w_k, ambient_temperature_k,
        ambient_heat_transfer_coefficient_w_m2_k, pressure_taps, run.angular_mixing_model,
        run.mass_flow_interpolation, pressure_observation_model,
        run.angular_fluid_mixing_ratio,
        electrical_heater.contact_resistances_by_sector_m2_k_w,
        electrical_heater.separator_conductance_w_k,
        electrical_heater.separator_heat_capacity_j_k,
        run.film_flow_time_constant_s,
        run.pressure_friction_model,
        run.nickel_absolute_roughness_m,
        run.nickel_wall_profile,
        run.outlet_temperature_model,
        run.axial_dispersion_model,
        run.axial_thermal_diffusivity_m2_s,
        run.unheated_ambient_heat_transfer_coefficients_w_m2_k,
        "axial_pieces" if piece_telemetry else "sector_totals",
        run.heater_axial_conductance_w_k,
        run.initial_temperature_profiles,
        run.heater_axial_cells_per_piece, run.heater_aluminum_conductivity_w_m_k, run.heater_axial_cell_centers_m,
        run.heater_exterior,
        electrical_heater.thermocouple_datum_edges, run.heater_thermocouples,
        run.heater_radial_resistance,
        run.heater_radial_storage,
        exterior_probes or None,
        heater_exterior_channels,
    )
    start_frame = frames[prehistory]
    assert start_frame.electrical_heaters is not None
    start_state = KITReplayStartState(
        start_frame.outlet_temperature_k, start_frame.stored_fluid_energy_j, start_frame.stored_wall_energy_j,
        start_frame.electrical_heaters.stored_heater_energy_j,
        start_frame.electrical_heaters.stored_separator_energy_j,
        start_frame.electrical_heaters.stored_insulation_energy_j,
    )
    outlet_report = None
    mixer_states = {} if sensor_run is None else sensor_run.mixer_states
    if outlet_volume is not None and sensor_run is not None:
        inventory = sensor_run.outlet_hold_up_mass_kg
        assert inventory is not None
        outlet_report = KITReplayOutletTransport(
            outlet_volume, inventory, real(inventory / (
                phases[0].mass_flow_kg_s if solver_ramp is None else solver_ramp.at(0.0)[0]
            ), "outlet_hold_up_volume_m3"),
            sensor_run.mixed_outlet_k[prehistory],
            outlet_mixer, mixer_states.get(prehistory), mixer_states.get(solver_times[duration]),
            sensor_run.mixer_largest_energy_residual_j,
        )
    calorimetry = () if calorimetry_gap is None else tuple(
        _recorded_calorimetry(channel, targets[channel], calorimetry_gap, groups, driver_times, solver_times,
                              frames, inlet_pressure_pa, aligned_ramp, flow_samples, driver_channels, mixer_states)
        for channel in (_NICKEL_OUTLET_CHANNEL, MIXED_OUTLET_CHANNEL) if targets.get(channel)
    )
    diagnostics = (
        _replay_diagnostics(run.geometry, phases, solver_times, thermal_requested, frames, duration, mixer_states)
        if include_diagnostics else None
    )
    return KITWaterReplay(
        source.strip(), duration, origin, offsets, sum(len(series) for series in targets.values()),
        sum(len(groups[channel]) - len(series) for channel, series in targets.items()), len(phases), ages,
        run.integration_steps, run.largest_absolute_energy_residual_j, settings, tuple(comparisons),
        prehistory, start_state, outlet_report, calorimetry, diagnostics,
    )
