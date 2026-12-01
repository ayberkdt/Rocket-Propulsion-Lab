"""Instrumented reconstruction of the KIT Alloy 201 heated-water test section."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass, replace
from math import pi
from statistics import mean

from rocket_propulsion.core.constants import STANDARD_GRAVITY_M_S2
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.validation import integer, real
from rocket_propulsion.thermodynamics.real_fluids import (
    WallFluidIsobar,
    WallFluidProperties,
    wall_fluid_isobar,
)

from .annular_wall import AnnularWallPoint, LinearWallConductivity, SectorHeatedWall
from .convection import colebrook_friction_factor, laminar_darcy_friction_factor
from .wall_tube import TubeBulkState, TubeHeatFlux, TubeWallStation, WallTubeResult, solve_wall_tube

KIT_SOURCE = "https://publikationen.bibliothek.kit.edu/1000171445/153051136"
KIT_DATA = "https://doi.org/10.35097/1421"
_KIT_CONDUCTIVITY = LinearWallConductivity(94.651, -0.065, (283.15, 333.15))
KIT_CALIBRATED_ANGULAR_MIXING_RATIO = 0.38
KIT_BUOYANCY_GAIN = 8.0
_REGIME_REYNOLDS = (3100.0, 4000.0, 5000.0, 6000.0, 7000.0, 8000.0, 9000.0, 10000.0, 11000.0, 11700.0)
# Schmidt and Sparrow's water threshold digitized from the dashed line in KIT Fig. 4.17.
_REGIME_RAYLEIGH = (0.125e7, 0.450e7, 0.735e7, 1.025e7, 1.323e7, 1.625e7, 1.965e7, 2.310e7, 2.673e7, 2.987e7)
_BOTTOM_SCREEN_ANGLES_DEG = tuple(range(185, 360, 10))
_REFERENCE_NICKEL_ROUGHNESS_M = 1.5e-6
_REFERENCE_STAINLESS_ROUGHNESS_M = 40e-6


@dataclass(frozen=True, slots=True)
class KITWallPlane:
    number: int
    nickname: str
    from_nickel_inlet_m: float
    from_heating_start_m: float
    azimuths_deg: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class KITGeometry:
    nickel_length_m: float
    inner_diameter_m: float
    wall_thickness_m: float
    heating_start_m: float
    effective_heated_length_m: float
    mechanical_heater_seat_length_m: float
    nominal_thermocouple_depth_from_inner_m: float
    heater_azimuth_sectors_deg: tuple[tuple[int, int], ...]
    nominal_heater_gap_degrees: float
    heater_separator_thickness_m: float
    wall_planes: tuple[KITWallPlane, ...]
    drawing_source: str
    dataset_source: str

    @property
    def nickel_outlet_unheated_length_m(self) -> float:
        return self.nickel_length_m - self.heating_start_m - self.effective_heated_length_m


def kit_water_geometry() -> KITGeometry:
    """Return dimensions from Fig. 3.1, Appendix E.2 and dataset Fig. 4."""
    # Integer millimetres preserve the dimensional chain from the drawing.
    heating_start_mm = 640
    full_azimuth_planes = {4, 6, 8, 9, 10}
    axial_mm = (720, 800, 880, 960, 1120, 1280, 1440, 1600, 1760, 1920)
    planes = tuple(KITWallPlane(
        index, f"PM{index}", millimetres / 1000.0, (millimetres - heating_start_mm) / 1000.0,
        tuple(range(0, 360, 30)) if index in full_azimuth_planes else (90, 270),
    ) for index, millimetres in enumerate(axial_mm, start=1))
    return KITGeometry(
        nickel_length_m=2.233, inner_diameter_m=0.0171, wall_thickness_m=0.00125,
        heating_start_m=heating_start_mm / 1000.0, effective_heated_length_m=1.510,
        mechanical_heater_seat_length_m=1.513, nominal_thermocouple_depth_from_inner_m=0.0008,
        heater_azimuth_sectors_deg=tuple((angle, angle + 60) for angle in range(0, 360, 60)),
        nominal_heater_gap_degrees=12.0, heater_separator_thickness_m=0.002,
        wall_planes=planes, drawing_source=KIT_SOURCE, dataset_source=KIT_DATA,
    )


def kit_heater_fluxes(layout: str, heat_flux_w_m2: float) -> tuple[float, ...]:
    """Map a nominal active-sector heat flux to the six independently driven sectors."""
    power = real(heat_flux_w_m2, "heat_flux_w_m2")
    if power < 0.0:
        raise InputError("The KIT electric heaters accept nonnegative heat flux.", field="heat_flux_w_m2")
    if layout == "all":
        return (power,) * 6
    if layout == "top":
        return (power,) * 3 + (0.0,) * 3
    if layout == "bottom":
        return (0.0,) * 3 + (power,) * 3
    raise InputError("Select all, top or bottom heater sectors.", field="heater_layout")


def kit_heater_fluxes_from_power(heater_powers_w: Sequence[float]) -> tuple[float, ...]:
    """Convert the six electrical power channels into inner-reference fluxes."""
    geometry = kit_water_geometry()
    area = pi * geometry.inner_diameter_m * geometry.effective_heated_length_m / 6
    powers = tuple(real(value, "heater_powers_w") for value in heater_powers_w)
    if len(powers) != 6 or any(value < 0.0 for value in powers):
        raise InputError("Specify six nonnegative heater powers.", field="heater_powers_w")
    return tuple(value / area for value in powers)


def _kit_angular_calibration_conditions(inlet_temperature_k: float, mass_flow_kg_s: float, ambient_coefficient: float) -> bool:
    return ambient_coefficient == 0.0 and 290.0 <= inlet_temperature_k <= 298.3 and 0.046 <= mass_flow_kg_s <= 0.493


def _specified_angular_mixing_ratio(model: str, ratio: float | None) -> float | None:
    if model not in ("kit_calibrated", "kit_buoyancy", "uniform_film", "specified_ratio"):
        raise InputError(
            "Select kit_calibrated, kit_buoyancy, uniform_film or specified_ratio.",
            field="angular_mixing_model",
        )
    if model != "specified_ratio":
        if ratio is not None:
            raise InputError("A supplied mixing ratio requires specified_ratio.", field="angular_fluid_mixing_ratio")
        return None
    if ratio is None:
        raise InputError("Supply the angular fluid mixing ratio.", field="angular_fluid_mixing_ratio")
    value = real(ratio, "angular_fluid_mixing_ratio")
    if not 0.0 <= value <= 1.0:
        raise InputError("The angular mixing ratio must lie between zero and one.", field="angular_fluid_mixing_ratio")
    return value


def _kit_angular_mixing_ratio(fluxes: tuple[float, ...], inlet_temperature_k: float, mass_flow_kg_s: float,
                              ambient_heat_transfer_coefficient_w_m2_k: float) -> float:
    active_flux = max(fluxes)
    half_heating = any(fluxes == kit_heater_fluxes(layout, active_flux) for layout in ("top", "bottom"))
    if (half_heating and 46000.0 <= active_flux <= 92000.0
            and _kit_angular_calibration_conditions(inlet_temperature_k, mass_flow_kg_s, ambient_heat_transfer_coefficient_w_m2_k)):
        return KIT_CALIBRATED_ANGULAR_MIXING_RATIO
    return 0.0


def _kit_buoyancy_ratio(base_ratio: float, rayleigh_to_threshold: float, gain: float) -> float:
    overdrive = gain * max(0.0, rayleigh_to_threshold - 1.0)
    return base_ratio + (1.0 - base_ratio) * overdrive / (1.0 + overdrive)


def _kit_buoyancy_threshold(reynolds: float) -> float | None:
    if not _REGIME_REYNOLDS[0] <= reynolds <= _REGIME_REYNOLDS[-1]:
        return None
    index = min(bisect_right(_REGIME_REYNOLDS, reynolds) - 1, len(_REGIME_REYNOLDS) - 2)
    lower, upper = _REGIME_REYNOLDS[index:index + 2]
    low_threshold, high_threshold = _REGIME_RAYLEIGH[index:index + 2]
    return low_threshold + (high_threshold - low_threshold) * (reynolds - lower) / (upper - lower)


def _kit_flux_rayleigh(
    isobar: WallFluidIsobar, radius: float, temperature: float, props: WallFluidProperties, bottom_flux: float,
) -> float:
    min_temp, max_temp = isobar.info.temperature_bounds_k
    lower, upper = max(min_temp, temperature - 0.25), min(max_temp, temperature + 0.25)
    density_lower = isobar.at_temperature(lower).density_kg_m3
    density_upper = isobar.at_temperature(upper).density_kg_m3
    expansion = (density_lower - density_upper) / ((upper - lower) * props.density_kg_m3)
    diffusivity = props.conductivity_w_m_k / (props.density_kg_m3 * props.cp_j_kg_k)
    # Laube Eq. (4.2) uses the heated half's mean inner heat flux and the inner radius.
    return (STANDARD_GRAVITY_M_S2 * expansion * bottom_flux * radius**4
            / (props.conductivity_w_m_k * props.kinematic_viscosity_m2_s * diffusivity))


def _kit_buoyancy_screen(
    wall: SectorHeatedWall, radius: float, station: TubeWallStation, isobar: WallFluidIsobar, harmonics: int,
) -> float | None:
    threshold = _kit_buoyancy_threshold(station.reynolds)
    if threshold is None:
        return None
    bulk = station.bulk
    bottom_flux = mean(wall.inner_heat_fluxes_at(
        radius, bulk.temperature_k, station.heat_transfer_coefficient_w_m2_k,
        _BOTTOM_SCREEN_ANGLES_DEG, harmonics=harmonics,
    ))
    return _kit_flux_rayleigh(isobar, radius, bulk.temperature_k, bulk.properties, bottom_flux) / threshold


@dataclass(frozen=True, slots=True)
class KITPressureAdapter:
    """Effective straight span and local loss coefficient at an external pressure tap."""

    tap_bore_diameter_m: float
    straight_length_m: float
    absolute_roughness_m: float = 0.0
    local_loss_coefficient: float = 0.0

    def __post_init__(self) -> None:
        for name in ("tap_bore_diameter_m", "straight_length_m", "absolute_roughness_m", "local_loss_coefficient"):
            object.__setattr__(self, name, real(getattr(self, name), name))
        if self.tap_bore_diameter_m <= 0 or min(
            self.straight_length_m, self.absolute_roughness_m, self.local_loss_coefficient,
        ) < 0.0:
            raise InputError("Adapter bore must be positive and length, roughness and local loss nonnegative.")


@dataclass(frozen=True, slots=True)
class KITPressureTaps:
    upstream_adapter: KITPressureAdapter
    downstream_adapter: KITPressureAdapter


@dataclass(frozen=True, slots=True)
class AdapterPressureContribution:
    friction_and_local_loss_pa: float
    velocity_head_change_pa: float

    @property
    def static_pressure_difference_pa(self) -> float:
        return self.friction_and_local_loss_pa + self.velocity_head_change_pa


@dataclass(frozen=True, slots=True)
class KITPressureTapReading:
    upstream: AdapterPressureContribution
    downstream: AdapterPressureContribution
    predicted_raw_differential_pa: float


@dataclass(frozen=True, slots=True)
class KITPressureReduction:
    bulk_temperature_k: float
    nickel_straight_subtraction_pa: float
    nickel_only_reduced_differential_pa: float
    stainless_straight_subtraction_pa: float | None
    predicted_reduced_tap_differential_pa: float | None


def _straight_pipe_loss(properties: WallFluidProperties, diameter: float, length: float, roughness: float,
                        mass_flux: float) -> float:
    if length == 0.0:
        return 0.0
    reynolds = mass_flux * diameter / properties.viscosity_pa_s
    if reynolds <= 2300.0:
        factor = laminar_darcy_friction_factor(reynolds).value
    elif reynolds < 3000.0:
        fraction = (reynolds - 2300.0) / 700.0
        factor = (1.0 - fraction) * (64.0 / 2300.0) + fraction * colebrook_friction_factor(3000.0, roughness / diameter).value
    else:
        factor = colebrook_friction_factor(reynolds, roughness / diameter).value
    return factor * length / diameter * mass_flux**2 / (2.0 * properties.density_kg_m3)


def _adapter_pressure(adapter: KITPressureAdapter, anchor: TubeBulkState, mass_flow_kg_s: float,
                      *, entering_nickel: bool) -> AdapterPressureContribution:
    props = anchor.properties
    diameter = adapter.tap_bore_diameter_m
    mass_flux = 4.0 * mass_flow_kg_s / (pi * diameter**2)
    velocity = mass_flux / props.density_kg_m3
    if velocity / props.sound_speed_m_s > 0.2:
        raise DomainError("The pressure-adapter model requires tap Mach <= 0.2.", field="tap_bore_diameter_m")
    head = 0.5 * props.density_kg_m3 * velocity**2
    nickel_head = 0.5 * props.density_kg_m3 * anchor.velocity_m_s**2
    straight_loss = _straight_pipe_loss(props, diameter, adapter.straight_length_m, adapter.absolute_roughness_m, mass_flux)
    return AdapterPressureContribution(
        friction_and_local_loss_pa=straight_loss + adapter.local_loss_coefficient * head,
        velocity_head_change_pa=nickel_head - head if entering_nickel else head - nickel_head,
    )


def _pressure_reduction(geometry: KITGeometry, properties: WallFluidProperties, bulk_temperature: float,
                        nickel_drop: float, mass_flow: float,
                        taps: KITPressureTaps | None, tap_reading: KITPressureTapReading | None) -> KITPressureReduction:
    """Apply the documented uniform straight-length subtraction to virtual taps."""
    diameter = geometry.inner_diameter_m
    mass_flux = 4.0 * mass_flow / (pi * diameter**2)
    nickel_subtraction = _straight_pipe_loss(
        properties, diameter, geometry.nickel_length_m - geometry.effective_heated_length_m,
        _REFERENCE_NICKEL_ROUGHNESS_M, mass_flux,
    )
    stainless_subtraction = None
    reduced_taps = None
    if taps is not None and tap_reading is not None:
        stainless_subtraction = sum(
            _straight_pipe_loss(properties, adapter.tap_bore_diameter_m, adapter.straight_length_m,
                                _REFERENCE_STAINLESS_ROUGHNESS_M,
                                4.0 * mass_flow / (pi * adapter.tap_bore_diameter_m**2))
            for adapter in (taps.upstream_adapter, taps.downstream_adapter)
        )
        reduced_taps = tap_reading.predicted_raw_differential_pa - nickel_subtraction - stainless_subtraction
    return KITPressureReduction(bulk_temperature, nickel_subtraction, nickel_drop - nickel_subtraction,
                                stainless_subtraction, reduced_taps)


@dataclass(frozen=True, slots=True)
class KITPlaneReading:
    geometry: KITWallPlane
    fluid: TubeWallStation
    inner_surface: tuple[AnnularWallPoint, ...]
    embedded_thermocouples: tuple[AnnularWallPoint, ...]
    inner_wall_heat_flux_w_m2: tuple[float, ...]
    min_inner_temperature_k: float
    max_inner_temperature_k: float
    inner_wall_within_catalogue_temperature_range: bool
    wall_conductivity_w_m_k: float
    conductivity_temperature_in_measured_range: bool | None
    nominal_buoyancy_to_inertia_ratio: float
    angular_fluid_mixing_ratio: float
    buoyancy_rayleigh_to_threshold_ratio: float | None


@dataclass(frozen=True, slots=True)
class KITWaterRigResult:
    geometry: KITGeometry
    heater_fluxes_w_m2: tuple[float, ...]
    upstream_unheated: WallTubeResult
    heated_section: WallTubeResult
    downstream_unheated: WallTubeResult
    planes: tuple[KITPlaneReading, ...]
    heater_input_w: float
    heat_to_water_w: float
    ambient_heat_loss_w: float
    heater_wall_energy_residual_w: float
    heated_span_pressure_drop_pa: float
    nickel_span_pressure_drop_pa: float
    pressure_taps: KITPressureTapReading | None
    pressure_reduction: KITPressureReduction
    pressure_friction_model: str
    nickel_absolute_roughness_m: float
    angular_mixing_model: str
    angular_fluid_mixing_ratio: float


def solve_kit_water_rig(
    *,
    inlet_temperature_k: float,
    inlet_pressure_pa: float,
    mass_flow_kg_s: float,
    heater_fluxes_w_m2: Sequence[float],
    ambient_temperature_k: float = 293.15,
    ambient_heat_transfer_coefficient_w_m2_k: float = 0.0,
    wall_conductivity_w_m_k: float | None = None,
    pressure_taps: KITPressureTaps | None = None,
    angular_mixing_model: str = "kit_calibrated",
    angular_fluid_mixing_ratio: float | None = None,
    pressure_friction_model: str = "filonenko",
    nickel_absolute_roughness_m: float = 0.0,
    cells: int = 48,
    harmonics: int = 72,
) -> KITWaterRigResult:
    """Couple the drawn nickel section, six heaters and ten sensor planes.

    Pressure is calculated over both the published heated interval and the full
    nickel tube. An optional raw-tap prediction adds caller-specified adapters.
    Radial and angular wall conduction is solved within each observation
    section. The calibrated fluid boundary is restricted to the measured
    half-heated water regimes. A supplied ratio can be used with any measured
    sector heat flux distribution.
    """
    geometry = kit_water_geometry()
    fluxes = tuple(real(value, "heater_fluxes_w_m2") for value in heater_fluxes_w_m2)
    if len(fluxes) != len(geometry.heater_azimuth_sectors_deg) or any(value < 0.0 for value in fluxes):
        raise InputError("Specify six nonnegative heater fluxes.", field="heater_fluxes_w_m2")
    count = integer(cells, "cells")
    mode_count = integer(harmonics, "harmonics")
    if not 4 <= count <= 1000 or not 8 <= mode_count <= 256:
        raise InputError("Use 4 to 1000 axial cells and 8 to 256 Fourier harmonics.")
    specified = _specified_angular_mixing_ratio(angular_mixing_model, angular_fluid_mixing_ratio)
    mixing_ratio = 0.0 if specified is None else specified
    if specified is None and angular_mixing_model != "uniform_film" and wall_conductivity_w_m_k is None:
        mixing_ratio = _kit_angular_mixing_ratio(
            fluxes, real(inlet_temperature_k, "inlet_temperature_k"),
            real(mass_flow_kg_s, "mass_flow_kg_s"), ambient_heat_transfer_coefficient_w_m2_k,
        )
    wall = SectorHeatedWall(
        geometry.wall_thickness_m, 75.6 if wall_conductivity_w_m_k is None else wall_conductivity_w_m_k, fluxes,
        ambient_temperature_k, ambient_heat_transfer_coefficient_w_m2_k,
        conductivity_curve=_KIT_CONDUCTIVITY if wall_conductivity_w_m_k is None else None,
        sector_gap_degrees=geometry.nominal_heater_gap_degrees,
        angular_fluid_mixing_ratio=mixing_ratio,
    )
    diameter = geometry.inner_diameter_m
    before = solve_wall_tube(
        "water", inlet_temperature_k=inlet_temperature_k, inlet_pressure_pa=inlet_pressure_pa,
        mass_flow_kg_s=mass_flow_kg_s, inner_diameter_m=diameter, length_m=geometry.heating_start_m,
        boundary=TubeHeatFlux(0.0), cells=max(4, round(count * geometry.heating_start_m / geometry.effective_heated_length_m)),
        pressure_friction_model=pressure_friction_model, absolute_roughness_m=nickel_absolute_roughness_m,
    )
    heated = solve_wall_tube(
        "water", inlet_temperature_k=before.outlet.temperature_k, inlet_pressure_pa=before.outlet.pressure_pa,
        mass_flow_kg_s=mass_flow_kg_s, inner_diameter_m=diameter, length_m=geometry.effective_heated_length_m,
        boundary=wall, cells=count, sample_positions_m=tuple(plane.from_heating_start_m for plane in geometry.wall_planes),
        thermal_development=True,
        pressure_friction_model=pressure_friction_model, absolute_roughness_m=nickel_absolute_roughness_m,
    )
    after = solve_wall_tube(
        "water", inlet_temperature_k=heated.outlet.temperature_k, inlet_pressure_pa=heated.outlet.pressure_pa,
        mass_flow_kg_s=mass_flow_kg_s, inner_diameter_m=diameter, length_m=geometry.nickel_outlet_unheated_length_m,
        boundary=TubeHeatFlux(0.0), cells=4,
        pressure_friction_model=pressure_friction_model, absolute_roughness_m=nickel_absolute_roughness_m,
    )

    screen_buoyancy = (angular_mixing_model == "kit_buoyancy" and mixing_ratio > 0.0
                       and fluxes == kit_heater_fluxes("bottom", max(fluxes)))
    readings = []
    for plane, station in zip(geometry.wall_planes, heated.observations, strict=True):
        arguments = (diameter / 2.0, station.bulk.temperature_k, station.heat_transfer_coefficient_w_m2_k)
        isobar = wall_fluid_isobar("water", station.bulk.pressure_pa)
        screen = _kit_buoyancy_screen(wall, diameter / 2.0, station, isobar, mode_count) if screen_buoyancy else None
        local_wall = wall
        if screen is not None and screen > 1.0:
            local_wall = replace(wall, angular_fluid_mixing_ratio=_kit_buoyancy_ratio(mixing_ratio, screen, KIT_BUOYANCY_GAIN))
        inner_profile = local_wall.temperatures_at(*arguments, tuple(range(0, 360, 3)),
                                                   depth_from_inner_surface_m=0.0, harmonics=mode_count)
        # Extrema use a finer angular grid than the physical thermocouple grid.
        minimum = min(point.temperature_k for point in inner_profile)
        maximum = max(point.temperature_k for point in inner_profile)
        by_angle = {point.angle_deg: point for point in inner_profile}
        material = wall.mean_state(*arguments)
        lo, hi = isobar.info.temperature_bounds_k
        density = station.bulk.properties.density_kg_m3
        buoyancy = STANDARD_GRAVITY_M_S2 * diameter * abs(1.0 - station.wall_properties.density_kg_m3 / density)
        inner_points = tuple(by_angle[angle] for angle in plane.azimuths_deg)
        readings.append(KITPlaneReading(
            geometry=plane, fluid=station,
            inner_surface=inner_points,
            embedded_thermocouples=local_wall.temperatures_at(
                *arguments, plane.azimuths_deg,
                depth_from_inner_surface_m=geometry.nominal_thermocouple_depth_from_inner_m, harmonics=mode_count,
            ),
            inner_wall_heat_flux_w_m2=local_wall.inner_heat_fluxes_at(*arguments, plane.azimuths_deg, harmonics=mode_count),
            min_inner_temperature_k=minimum, max_inner_temperature_k=maximum,
            inner_wall_within_catalogue_temperature_range=lo <= minimum <= maximum <= hi,
            wall_conductivity_w_m_k=material.conductivity_w_m_k,
            conductivity_temperature_in_measured_range=(material.conductivity_inside_measured_range
                                                        if wall.conductivity_curve is not None else None),
            nominal_buoyancy_to_inertia_ratio=buoyancy / station.bulk.velocity_m_s**2,
            angular_fluid_mixing_ratio=local_wall.angular_fluid_mixing_ratio,
            buoyancy_rayleigh_to_threshold_ratio=screen,
        ))

    heater_power = wall.mean_applied_flux_w_m2 * pi * diameter * geometry.effective_heated_length_m
    assert heated.annular_ambient_heat_loss_w is not None  # The solver received an annular heater boundary.
    ambient_loss = heated.annular_ambient_heat_loss_w
    wall_energy_residual = heater_power - ambient_loss - heated.heat_input_w
    nickel_drop = before.inlet.pressure_pa - after.outlet.pressure_pa
    flow = real(mass_flow_kg_s, "mass_flow_kg_s")
    tap_reading = None
    if pressure_taps is not None:
        upstream = _adapter_pressure(pressure_taps.upstream_adapter, before.inlet, flow, entering_nickel=True)
        downstream = _adapter_pressure(pressure_taps.downstream_adapter, after.outlet, flow, entering_nickel=False)
        tap_reading = KITPressureTapReading(upstream, downstream, nickel_drop + upstream.static_pressure_difference_pa
                                          + downstream.static_pressure_difference_pa)
    reduction_temperature = (heated.inlet.temperature_k + heated.outlet.temperature_k) / 2.0
    reduction_pressure = (heated.inlet.pressure_pa + heated.outlet.pressure_pa) / 2.0
    reduction_properties = wall_fluid_isobar("water", reduction_pressure).at_temperature(reduction_temperature)
    return KITWaterRigResult(
        geometry=geometry, heater_fluxes_w_m2=fluxes, upstream_unheated=before, heated_section=heated,
        downstream_unheated=after, planes=tuple(readings), heater_input_w=heater_power,
        heat_to_water_w=heated.heat_input_w, ambient_heat_loss_w=ambient_loss,
        heater_wall_energy_residual_w=wall_energy_residual, heated_span_pressure_drop_pa=heated.pressure_drop_pa,
        nickel_span_pressure_drop_pa=nickel_drop, pressure_taps=tap_reading,
        pressure_reduction=_pressure_reduction(
            geometry, reduction_properties, reduction_temperature, nickel_drop, flow, pressure_taps, tap_reading,
        ),
        pressure_friction_model=pressure_friction_model, nickel_absolute_roughness_m=nickel_absolute_roughness_m,
        angular_mixing_model=angular_mixing_model, angular_fluid_mixing_ratio=mixing_ratio,
    )
