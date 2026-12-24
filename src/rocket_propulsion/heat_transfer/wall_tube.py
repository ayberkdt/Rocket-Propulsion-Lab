"""Smooth single-phase tube heat transfer with local bulk and wall properties."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from itertools import pairwise
from math import fsum, pi, sqrt
from typing import Literal

from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.core.validation import integer, real
from rocket_propulsion.thermodynamics.real_fluids import (
    WallFluidIsobar,
    WallFluidProperties,
    wall_fluid_isobar,
)

from .annular_wall import SectorHeatedWall
from .convection import (
    CorrelationResult,
    blasius_pipe_friction_factor,
    colebrook_friction_factor,
    filonenko_friction_factor,
    gnielinski_nusselt,
    property_ratio_friction_factor,
    property_ratio_nusselt_factor,
)


@dataclass(frozen=True, slots=True)
class TubeHeatFlux:
    heat_flux_into_fluid_w_m2: float


@dataclass(frozen=True, slots=True)
class TubeWallTemperature:
    wall_temperature_k: float


@dataclass(frozen=True, slots=True)
class TubeWallResistance:
    external_temperature_k: float
    resistance_k_m2_w: float


TubeBoundary = TubeHeatFlux | TubeWallTemperature | TubeWallResistance | SectorHeatedWall


@dataclass(frozen=True, slots=True)
class TubeBulkState:
    temperature_k: float
    pressure_pa: float
    velocity_m_s: float
    properties: WallFluidProperties


@dataclass(frozen=True, slots=True)
class TubeWallStation:
    x_m: float
    bulk: TubeBulkState
    wall_temperature_k: float
    wall_properties: WallFluidProperties
    heat_transfer_coefficient_w_m2_k: float
    heat_flux_into_fluid_w_m2: float
    wall_shear_pa: float
    friction_velocity_m_s: float
    viscous_length_m: float
    wall_normal_temperature_gradient_k_m: float
    friction_gradient_pa_m: float
    reynolds: float
    prandtl: float
    nusselt: float
    darcy_friction_factor: float


@dataclass(frozen=True, slots=True)
class WallTubeResult:
    fluid: str
    inlet: TubeBulkState
    outlet: TubeBulkState
    pressure_drop_pa: float
    friction_pressure_drop_pa: float
    acceleration_pressure_drop_pa: float
    heat_input_w: float
    energy_residual_w: float
    momentum_residual_pa: float
    annular_ambient_heat_loss_w: float | None
    stations: tuple[TubeWallStation, ...]
    observations: tuple[TubeWallStation, ...]


def _bulk_state(
    fluid: str,
    mass_flux: float,
    total_enthalpy: float,
    momentum_pressure: float,
    initial: TubeBulkState,
) -> tuple[TubeBulkState, WallFluidIsobar]:
    pressure, velocity = initial.pressure_pa, initial.velocity_m_s
    for _ in range(30):
        isobar = wall_fluid_isobar(fluid, pressure)
        temperature = isobar.temperature_at_enthalpy(total_enthalpy - velocity**2 / 2.0)
        properties = isobar.at_temperature(temperature)
        updated_velocity = mass_flux / properties.density_kg_m3
        if updated_velocity / properties.sound_speed_m_s > 0.2:
            raise DomainError("The tube model requires Mach <= 0.2.", field="mass_flow_kg_s")
        updated_pressure = momentum_pressure - mass_flux * updated_velocity
        if abs(updated_pressure - pressure) < 1e-6 and abs(updated_velocity - velocity) < 1e-9:
            return TubeBulkState(temperature, pressure, updated_velocity, properties), isobar
        pressure, velocity = updated_pressure, updated_velocity
    raise ConvergenceError("Pressure and enthalpy iteration did not converge.", field="cells")


def _film_station(
    x: float,
    bulk: TubeBulkState,
    isobar: WallFluidIsobar,
    boundary: TubeBoundary,
    diameter: float,
    mass_flux: float,
    thermal_entry_factor: float = 1.0,
    pressure_friction: Callable[[float], CorrelationResult] | None = None,
) -> TubeWallStation:
    props = bulk.properties
    reynolds = mass_flux * diameter / props.viscosity_pa_s
    if reynolds < 3000.0:
        raise DomainError("The turbulent tube model requires local Reynolds number >= 3000.", field="mass_flow_kg_s")
    friction = filonenko_friction_factor(reynolds).value
    nusselt = gnielinski_nusselt(reynolds, props.prandtl_number, darcy_friction_factor=friction).value
    conductivity_scale = props.conductivity_w_m_k / diameter
    bulk_h = nusselt * conductivity_scale * thermal_entry_factor
    fluid_class: Literal["liquid", "gas"] = "liquid" if isobar.info.phase == "liquid" else "gas"

    def film(wall_temperature: float) -> tuple[float, float, WallFluidProperties]:
        wall = isobar.at_temperature(wall_temperature)
        ratio = (props.viscosity_pa_s / wall.viscosity_pa_s if fluid_class == "liquid"
                 else bulk.temperature_k / wall_temperature)
        corrected = property_ratio_nusselt_factor(
            fluid_class, ratio, heating=wall_temperature >= bulk.temperature_k,
        ).value
        return bulk_h * corrected, ratio, wall

    if isinstance(boundary, TubeWallTemperature):
        wall_temperature = boundary.wall_temperature_k
    else:
        lo, hi = isobar.info.temperature_bounds_k
        wall_temperature = bulk.temperature_k
        for _ in range(30):
            coefficient, _, _ = film(min(hi, max(lo, wall_temperature)))
            if isinstance(boundary, TubeHeatFlux):
                updated = bulk.temperature_k + boundary.heat_flux_into_fluid_w_m2 / coefficient
            elif isinstance(boundary, SectorHeatedWall):
                updated = boundary.mean_state(diameter / 2.0, bulk.temperature_k, coefficient).inner_temperature_k
            else:
                updated = bulk.temperature_k + ((boundary.external_temperature_k - bulk.temperature_k)
                                               / (1 + coefficient * boundary.resistance_k_m2_w))
            if abs(updated - wall_temperature) < 1e-9:
                break
            wall_temperature = updated
        else:
            raise ConvergenceError("The tube wall-temperature iteration did not converge.", field="boundary")

    coefficient, ratio, wall = film(wall_temperature)
    heat_flux = (boundary.heat_flux_into_fluid_w_m2 if isinstance(boundary, TubeHeatFlux)
                 else coefficient * (wall_temperature - bulk.temperature_k))
    if pressure_friction is not None:
        friction = pressure_friction(reynolds).value
    friction *= property_ratio_friction_factor(fluid_class, ratio, heating=heat_flux >= 0.0).value
    shear = friction * mass_flux**2 / (8 * props.density_kg_m3)
    friction_velocity = sqrt(shear / wall.density_kg_m3)
    return TubeWallStation(
        x_m=x, bulk=bulk, wall_temperature_k=wall_temperature, wall_properties=wall,
        heat_transfer_coefficient_w_m2_k=coefficient, heat_flux_into_fluid_w_m2=heat_flux,
        wall_shear_pa=shear, friction_velocity_m_s=friction_velocity,
        viscous_length_m=wall.kinematic_viscosity_m2_s / friction_velocity,
        wall_normal_temperature_gradient_k_m=-heat_flux / wall.conductivity_w_m_k,
        friction_gradient_pa_m=4 * shear / diameter, reynolds=reynolds,
        prandtl=props.prandtl_number, nusselt=coefficient / conductivity_scale,
        darcy_friction_factor=friction,
    )


def mean_thermal_entry_factor(diameter: float, left: float, right: float) -> float:
    """Return the mean of the local entry factor ``1 + (d / x)^(2/3) / 3`` over a cell.

    Parameters
    ----------
    diameter : float
        Inner diameter [m].
    left, right : float
        Ends of the cell, measured from the start of the heating [m]. ``left`` may be zero, where the local
        factor is infinite and its mean is not.

    Returns
    -------
    float
        Factor on the Nusselt number of the developed flow.

    References
    ----------
    .. [1] KIT-LAUBE-THESIS, Eq. (2.10), after Gnielinski.
    """
    left_root, right_root = left ** (1.0 / 3.0), right ** (1.0 / 3.0)
    # Cancel the difference of cubes to avoid subtracting nearby cube roots.
    return 1.0 + diameter ** (2.0 / 3.0) / (left_root**2 + left_root * right_root + right_root**2)


def select_pressure_friction(model: str, absolute_roughness_m: float, diameter_m: float, *,
                             roughness_field: str = "absolute_roughness_m") -> Callable[[float], CorrelationResult] | None:
    """Return the friction law for the pressure drop of a tube by its name.

    Parameters
    ----------
    model : str
        ``filonenko`` or ``blasius`` for a smooth wall, ``colebrook`` for a rough one.
    absolute_roughness_m, diameter_m : float
        Roughness and inner diameter [m]. Only ``colebrook`` takes a roughness above zero.
    roughness_field : str, optional
        Name of the input that a refusal reports.

    Returns
    -------
    callable or None
        Darcy friction factor as a function of the Reynolds number, or ``None`` for the Filonenko law that the
        heat transfer uses anyway.

    Raises
    ------
    InputError
        For an unknown name, a negative roughness, or a roughness with a law for smooth walls.
    """
    if model not in ("filonenko", "blasius", "colebrook"):
        raise InputError("Choose filonenko, blasius or colebrook.", field="pressure_friction_model")
    roughness = real(absolute_roughness_m, roughness_field)
    if roughness < 0.0 or (roughness > 0.0 and model != "colebrook"):
        raise InputError("Use nonnegative roughness with the Colebrook pressure law.", field=roughness_field)
    if model == "blasius":
        return blasius_pipe_friction_factor
    if model == "colebrook":
        return partial(colebrook_friction_factor, relative_roughness=roughness / diameter_m)
    return None


def solve_wall_tube(
    fluid: str,
    *,
    inlet_temperature_k: float,
    inlet_pressure_pa: float,
    mass_flow_kg_s: float,
    inner_diameter_m: float,
    length_m: float,
    boundary: TubeBoundary,
    cells: int = 96,
    sample_positions_m: Sequence[float] = (),
    thermal_development: bool = False,
    pressure_friction_model: str = "filonenko",
    absolute_roughness_m: float = 0.0,
) -> WallTubeResult:
    """Integrate a smooth, straight, horizontal turbulent tube with variable properties.

    Conserves total specific enthalpy and axial momentum including density change.
    The heat-transfer closure is fully developed by default. The optional local
    thermal-entry factor follows Gnielinski as used in Laube's thesis, Eq. (2.10).
    The selected Darcy law changes the momentum closure. The thermal film uses
    the smooth-pipe Gnielinski closure for all choices.
    Wall resistance is referred to
    the inner area and can include wall conduction and an external film. See
    Lienhard and Lienhard, A Heat Transfer Textbook, Eqs. (7.41)–(7.47).
    """
    diameter = real(inner_diameter_m, "inner_diameter_m")
    length = real(length_m, "length_m")
    flow = real(mass_flow_kg_s, "mass_flow_kg_s")
    tin = real(inlet_temperature_k, "inlet_temperature_k")
    count = integer(cells, "cells")
    if min(diameter, length, flow) <= 0 or not 4 <= count <= 2000:
        raise InputError("Use positive tube dimensions and flow, and 4 to 2000 cells.")
    if not isinstance(thermal_development, bool):
        raise InputError("thermal_development must be boolean.", field="thermal_development")
    pressure_friction = select_pressure_friction(pressure_friction_model, absolute_roughness_m, diameter)
    samples = tuple(real(value, "sample_positions_m") for value in sample_positions_m)
    if len(samples) > 200 or not all(0.0 <= value <= length for value in samples):
        raise InputError("Use at most 200 sample positions on the tube.", field="sample_positions_m")
    if isinstance(boundary, TubeHeatFlux):
        boundary = TubeHeatFlux(real(boundary.heat_flux_into_fluid_w_m2, "heat_flux_into_fluid_w_m2"))
    elif isinstance(boundary, TubeWallTemperature):
        boundary = TubeWallTemperature(real(boundary.wall_temperature_k, "wall_temperature_k"))
    elif isinstance(boundary, TubeWallResistance):
        resistance = real(boundary.resistance_k_m2_w, "resistance_k_m2_w")
        external = real(boundary.external_temperature_k, "external_temperature_k")
        if resistance < 0 or external <= 0:
            raise InputError("The external temperature must be positive and wall resistance nonnegative.")
        boundary = TubeWallResistance(external, resistance)
    elif not isinstance(boundary, SectorHeatedWall):
        raise InputError("Choose one tube thermal boundary condition.", field="boundary")

    perimeter = pi * diameter
    if perimeter * diameter == 0.0:
        raise DomainError("The tube diameter is too small for a finite flow area.", field="inner_diameter_m")
    mass_flux = 4.0 * flow / (perimeter * diameter)
    isobar = wall_fluid_isobar(fluid, inlet_pressure_pa)
    props = isobar.at_temperature(tin)
    inlet = TubeBulkState(tin, isobar.pressure_pa, mass_flux / props.density_kg_m3, props)
    if inlet.velocity_m_s / props.sound_speed_m_s > 0.2:
        raise DomainError("The tube model requires Mach <= 0.2.", field="mass_flow_kg_s")
    inlet_total_enthalpy = props.enthalpy_j_kg + inlet.velocity_m_s**2 / 2.0
    inlet_momentum_pressure = inlet.pressure_pa + mass_flux * inlet.velocity_m_s
    total_enthalpy, momentum_pressure = inlet_total_enthalpy, inlet_momentum_pressure

    mesh = sorted({*(length * i / count for i in range(count)), length, *samples})
    sample_set = set(samples)
    observations = {}
    stations = []
    heat_steps = []
    friction_steps = []
    ambient_loss_steps = []
    state = inlet

    def entry_at(x: float) -> float:
        if not thermal_development:
            return 1.0
        if x == 0.0:
            # The first finite interval uses the integral average of the local x^(-2/3) factor.
            return mean_thermal_entry_factor(diameter, 0.0, mesh[1])
        return 1.0 + (diameter / x) ** (2.0 / 3.0) / 3.0

    for left, right in pairwise(mesh):
        dx = right - left
        start = _film_station(left, state, isobar, boundary, diameter, mass_flux, entry_at(left), pressure_friction)
        if left in sample_set:
            observations[left] = start
        mid, mid_isobar = _bulk_state(
            fluid, mass_flux, total_enthalpy + dx * perimeter * start.heat_flux_into_fluid_w_m2 / (2 * flow),
            momentum_pressure - dx * start.friction_gradient_pa_m / 2.0, state,
        )
        x = left + dx / 2.0
        station = _film_station(x, mid, mid_isobar, boundary, diameter, mass_flux, entry_at(x), pressure_friction)
        heat = dx * perimeter * station.heat_flux_into_fluid_w_m2
        friction = dx * station.friction_gradient_pa_m
        total_enthalpy += heat / flow
        momentum_pressure -= friction
        state, isobar = _bulk_state(fluid, mass_flux, total_enthalpy, momentum_pressure, mid)
        stations.append(station)
        heat_steps.append(heat)
        friction_steps.append(friction)
        if isinstance(boundary, SectorHeatedWall):
            wall = boundary.mean_state(diameter / 2.0, mid.temperature_k, station.heat_transfer_coefficient_w_m2_k)
            ambient_loss_steps.append(dx * wall.ambient_heat_loss_w_per_m)
    outlet_film = _film_station(length, state, isobar, boundary, diameter, mass_flux, entry_at(length), pressure_friction)
    if length in sample_set:
        observations[length] = outlet_film

    heat = fsum(heat_steps)
    friction_drop = fsum(friction_steps)
    acceleration = mass_flux * (state.velocity_m_s - inlet.velocity_m_s)
    pressure_drop = inlet.pressure_pa - state.pressure_pa
    outlet_total_enthalpy = state.properties.enthalpy_j_kg + state.velocity_m_s**2 / 2.0
    return WallTubeResult(
        fluid=isobar.info.fluid, inlet=inlet, outlet=state, pressure_drop_pa=pressure_drop,
        friction_pressure_drop_pa=friction_drop, acceleration_pressure_drop_pa=acceleration,
        heat_input_w=heat, energy_residual_w=flow * (outlet_total_enthalpy - inlet_total_enthalpy) - heat,
        momentum_residual_pa=pressure_drop - friction_drop - acceleration,
        annular_ambient_heat_loss_w=fsum(ambient_loss_steps) if isinstance(boundary, SectorHeatedWall) else None,
        stations=tuple(stations),
        observations=tuple(observations[x] for x in samples),
    )
