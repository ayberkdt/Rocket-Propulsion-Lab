"""Finite-volume thermal transients of the instrumented KIT nickel water tube."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from importlib import import_module
from itertools import pairwise
from math import ceil, expm1, fsum, isfinite, log, pi, sqrt
from typing import Any

from rocket_propulsion.core.errors import (
    ConvergenceError,
    DomainError,
    FeatureUnavailableError,
    InputError,
)
from rocket_propulsion.core.validation import integer, real
from rocket_propulsion.heat_transfer.annular_wall import SectorHeatedWall
from rocket_propulsion.heat_transfer.convection import (
    LIQUID_FRICTION_RATIO_BOUNDS,
    CorrelationResult,
    filonenko_friction_factor,
    gnielinski_nusselt,
    property_ratio_friction_factor,
    property_ratio_nusselt_factor,
)
from rocket_propulsion.heat_transfer.wall_tube import (
    TubeBulkState,
    mean_thermal_entry_factor,
    select_pressure_friction,
)
from rocket_propulsion.thermodynamics.real_fluids import (
    WallFluidIsobar,
    WallFluidProperties,
    wall_fluid_isobar,
)

from .heater import (
    KIT_HEATER_THERMOCOUPLE_BORES,
    KITElectricalHeater,
    KITHeaterExterior,
    KITHeaterGeometry,
    KITHeaterRadialResistance,
    KITHeaterRadialStorage,
    KITHeaterThermocouplePosition,
    _heater_exterior_boundary,
    _heater_insulation,
    _heater_radial_resistance,
    _heater_radial_storage,
    _HeaterExteriorBoundary,
    _HeaterExteriorProbeProjection,
    _HeaterInsulation,
    kit_heater_geometry,
)
from .outlet_mixer import KITOutletMixer, KITOutletMixerState, _ThermalOutletMixer
from .pressure_sensor import (
    KITPressureImpulseLine,
    KITPressureImpulseLinePair,
    KITPressureImpulseLinePairProperties,
    KITPressureImpulseLineProperties,
    KITPressureSensorResponse,
    _FilteredPressure,
    _ImpulseLinePairPressure,
    _ImpulseLinePressure,
)
from .rig import (
    _BOTTOM_SCREEN_ANGLES_DEG,
    _KIT_CONDUCTIVITY,
    _NICKEL_VOLUMETRIC_HEAT_CAPACITY,
    KIT_BUOYANCY_GAIN,
    KITGeometry,
    KITNickelDimensions,
    KITPressureReduction,
    KITPressureTapReading,
    KITPressureTaps,
    _adapter_pressure,
    _kit_angular_calibration_conditions,
    _kit_angular_mixing_ratio,
    _kit_buoyancy_ratio,
    _kit_buoyancy_threshold,
    _kit_flux_rayleigh,
    _pressure_reduction,
    _pressure_reduction_subtraction,
    _specified_angular_mixing_ratio,
    _unheated_ambient_coefficients,
    kit_heater_fluxes,
    kit_water_geometry,
)

_SEPARATOR_CELLS = 8
_MIXED_OUTLET_FIELD = "mixed_outlet_temperature_k"


def _temperature_profile(values: Sequence[Sequence[float]], field_name: str) -> tuple[tuple[float, float], ...]:
    if (not isinstance(values, Sequence) or isinstance(values, (str, bytes))
            or any(not isinstance(knot, Sequence) or isinstance(knot, (str, bytes)) or len(knot) != 2 for knot in values)):
        raise InputError("Supply pairs of axial position in metres and temperature in kelvin.", field=field_name)
    knots = tuple((real(knot[0], field_name), real(knot[1], field_name)) for knot in values)
    if any(x < 0.0 or temperature <= 0.0 for x, temperature in knots) or any(b[0] <= a[0] for a, b in pairwise(knots)):
        raise InputError("Use increasing nonnegative positions and positive temperatures.", field=field_name)
    return knots


@dataclass(frozen=True, slots=True)
class KITInitialTemperatureProfiles:
    """Approximate the initial bulk water, nickel and aluminum temperatures from measurements."""

    water_axial: Sequence[Sequence[float]] = ()
    nickel_axial: Sequence[Sequence[float]] = ()
    heater_by_piece_k: Sequence[Sequence[float]] | None = None

    def __post_init__(self) -> None:
        for name in ("water_axial", "nickel_axial"):
            object.__setattr__(self, name, _temperature_profile(getattr(self, name), f"initial_temperature_profiles.{name}"))
        pieces = self.heater_by_piece_k
        if pieces is None:
            return
        name = "initial_temperature_profiles.heater_by_piece_k"
        if (not isinstance(pieces, Sequence) or len(pieces) != 2
                or any(not isinstance(row, Sequence) or isinstance(row, (str, bytes)) or len(row) != 6 for row in pieces)):
            raise InputError("Supply two rows of six heater temperatures in kelvin, upstream then downstream.", field=name)
        normalized = tuple(tuple(real(t, name) for t in row) for row in pieces)
        if any(t <= 0.0 for row in normalized for t in row):
            raise InputError("Heater temperatures must be positive.", field=name)
        object.__setattr__(self, "heater_by_piece_k", normalized)


@dataclass(frozen=True, slots=True)
class KITTransientStage:
    time_s: float
    inlet_temperature_k: float
    mass_flow_kg_s: float
    heater_fluxes_w_m2: tuple[float, ...] = (0.0,) * 6
    heater_powers_by_piece_w: tuple[tuple[float, ...], ...] | None = None
    heater_air_temperature_k: float | None = None
    heater_radiating_temperature_k: float | None = None

    def __post_init__(self) -> None:
        for name in ("time_s", "inlet_temperature_k", "mass_flow_kg_s"):
            object.__setattr__(self, name, real(getattr(self, name), name))
        for name in ("heater_air_temperature_k", "heater_radiating_temperature_k"):
            value = getattr(self, name)
            if value is not None:
                temperature = real(value, name)
                if temperature <= 0.0:
                    raise InputError("Heater exterior temperatures must be positive in kelvin.", field=name)
                object.__setattr__(self, name, temperature)
        fluxes = tuple(real(value, "heater_fluxes_w_m2") for value in self.heater_fluxes_w_m2)
        if (self.time_s < 0.0 or self.inlet_temperature_k <= 0.0 or self.mass_flow_kg_s <= 0.0
                or len(fluxes) != 6 or min(fluxes) < 0.0):
            raise InputError("Each KIT stage requires a nonnegative time and six nonnegative heat inputs, with positive temperature and flow.",
                             field="stages")
        object.__setattr__(self, "heater_fluxes_w_m2", fluxes)
        if self.heater_powers_by_piece_w is not None:
            field = "heater_powers_by_piece_w"
            supplied = self.heater_powers_by_piece_w
            if (any(fluxes) or not isinstance(supplied, Sequence) or len(supplied) != 2
                    or any(not isinstance(row, Sequence) or isinstance(row, (str, bytes)) or len(row) != 6
                           for row in supplied)):
                raise InputError("Supply two rows of six piece powers, upstream then downstream.", field=field)
            powers = tuple(tuple(real(value, field) for value in row) for row in supplied)
            if any(power < 0.0 for row in powers for power in row):
                raise InputError("Heater piece powers must be nonnegative.", field=field)
            object.__setattr__(self, "heater_powers_by_piece_w", powers)


@dataclass(frozen=True, slots=True)
class KITTransientPlane:
    number: int
    bulk_temperature_k: float
    inner_temperature_k: tuple[float, ...]
    junction_temperature_k: tuple[float, ...]
    buoyancy_rayleigh_to_threshold_ratio: float | None = None
    angular_fluid_mixing_ratio: float | None = None


@dataclass(frozen=True, slots=True)
class KITTransientHeaters:
    sector_temperatures_k: tuple[float, ...]
    axial_piece_temperatures_k: tuple[tuple[float, ...], ...]
    contact_power_by_sector_w: tuple[float, ...]
    net_contact_power_w: float
    energy_into_nickel_j: float
    stored_heater_energy_j: float
    heater_ambient_loss_j: float
    separator_heat_flow_by_interface_w: tuple[float, ...] | None = None
    separator_heat_input_by_interface_w: tuple[float, ...] | None = None
    stored_separator_energy_j: float = 0.0
    commanded_power_by_piece_w: tuple[tuple[float, ...], ...] = ()
    contact_power_by_piece_w: tuple[tuple[float, ...], ...] = ()
    axial_heat_flow_by_sector_w: tuple[float, ...] | None = None
    axial_cell_temperatures_k: tuple[tuple[float, ...], ...] | None = None
    contact_power_by_axial_cell_w: tuple[tuple[float, ...], ...] | None = None
    exterior_surface_temperatures_k: tuple[tuple[float, ...], ...] | None = None
    exterior_heat_loss_by_axial_cell_w: tuple[tuple[float, ...], ...] | None = None
    thermocouple_temperatures_k: tuple[tuple[float, ...], ...] | None = None
    aluminum_bore_temperatures_k: tuple[tuple[float, ...], ...] | None = None
    radial_layer_temperatures_k: tuple[tuple[tuple[float, ...], ...], ...] | None = None
    stored_insulation_energy_j: float = 0.0
    insulation_temperatures_k: tuple[tuple[tuple[float, ...], ...], ...] | None = None
    heat_into_insulation_by_axial_cell_w: tuple[tuple[float, ...], ...] | None = None
    exterior_convection_coefficients_w_m2_k: tuple[float, ...] | None = None
    exterior_air_temperature_k: float | None = None
    exterior_radiating_temperature_k: float | None = None


@dataclass(frozen=True, slots=True)
class KITFlowInertia:
    mass_flow_kg_s: float
    mass_flow_derivative_kg_s2: float
    heated_span_pa: float
    nickel_span_pa: float
    raw_taps_pa: float | None


@dataclass(frozen=True, slots=True)
class KITTransientFrame:
    time_s: float
    heater_power_w: float
    outlet_temperature_k: float
    heated_span_pressure_drop_pa: float
    nickel_span_pressure_drop_pa: float
    heater_energy_j: float
    flow_enthalpy_gain_j: float
    ambient_heat_loss_j: float
    stored_fluid_energy_j: float
    stored_wall_energy_j: float
    energy_residual_j: float
    planes: tuple[KITTransientPlane, ...]
    electrical_heaters: KITTransientHeaters | None = None
    pressure_taps: KITPressureTapReading | None = None
    flow_inertia: KITFlowInertia | None = None
    film_equivalent_flow_kg_s: float | None = None
    pressure_reduction: KITPressureReduction | None = None
    applied_axial_diffusivity_m2_s: float = 0.0


@dataclass(frozen=True, slots=True)
class KITTransientRun:
    geometry: KITGeometry
    frames: tuple[KITTransientFrame, ...]
    integration_steps: int
    largest_absolute_energy_residual_j: float
    initial_fluid_residence_time_s: float
    nickel_heat_capacity_j_k: float
    electrical_heater_geometry: KITHeaterGeometry | None
    heater_capacity_per_sector_j_k: float | None
    heater_contact_conductance_per_sector_w_k: float | None
    advection_scheme: str
    angular_mixing_model: str = "kit_calibrated"
    mass_flow_interpolation: str = "hold"
    angular_fluid_mixing_ratio: float | None = None
    heater_contact_conductance_by_sector_w_k: tuple[float, ...] | None = None
    heater_separator_conductance_w_k: float | None = None
    heater_separator_heat_capacity_j_k: float | None = None
    film_flow_time_constant_s: float = 0.0
    pressure_friction_model: str = "filonenko"
    nickel_absolute_roughness_m: float = 0.0
    nickel_wall_profile: str = "drawn"
    outlet_temperature_model: str = "cell_average"
    axial_dispersion_model: str = "constant"
    axial_thermal_diffusivity_m2_s: float = 0.0
    unheated_ambient_heat_transfer_coefficients_w_m2_k: tuple[float, float] = (0.0, 0.0)
    heater_axial_conductance_w_k: float = 0.0
    initial_temperature_profiles: KITInitialTemperatureProfiles | None = None
    heater_axial_cells_per_piece: int | None = None
    heater_aluminum_conductivity_w_m_k: float | None = None
    heater_axial_cell_centers_m: tuple[float, ...] | None = None
    heater_exterior: KITHeaterExterior | None = None
    heater_thermocouples: tuple[KITHeaterThermocouplePosition, ...] = ()
    heater_radial_resistance: KITHeaterRadialResistance | None = None
    heater_radial_storage: KITHeaterRadialStorage | None = None


@dataclass(frozen=True, slots=True)
class _LinearMassFlow:
    times: tuple[float, ...]
    values: tuple[float, ...]

    def at(self, time: float) -> tuple[float, float]:
        i = bisect_right(self.times, time) - 1
        if i == len(self.times) - 1:
            return self.values[i], 0.0
        width = self.times[i + 1] - self.times[i]
        change = self.values[i + 1] - self.values[i]
        return self.values[i] + (time - self.times[i]) / width * change, change / width


@dataclass(slots=True)
class _Grid:
    diameter: float
    film_entry_factors: Any
    x: Any
    dx: Any
    heated: Any
    radial_centers: Any
    radial_volumes: Any
    angular_conduction: Any
    radial_conduction: Any
    ri_conduction: Any
    ro_conduction: Any
    inner_area: Any
    outer_area: Any
    bulk_nodes: Any
    wall_nodes: Any
    capacity: Any
    mass: Any
    mass_faces: Any
    order: int
    axial_wall_areas: Any = None


def _grid(np: Any, axial_cells: int, radial_cells: int, density: float, *, diameter: float, thickness: float,
          span: float, heated_start: float, heated_length: float, wall_volumetric_capacity: float,
          thermal_entry: bool = True,
          outer_diameter_spans: Sequence[tuple[float, float, float]] = ()) -> _Grid:
    ri = diameter / 2.0
    ro = ri + thickness
    heated_end = heated_start + heated_length
    nominal_width = span / axial_cells
    spans = [(0.0, heated_start, nominal_width), (heated_start, heated_end, nominal_width),
             (heated_end, span, nominal_width)]
    if thermal_entry and nominal_width > diameter:
        # Resolve the entrance and the upstream wall conducting heat away from it.
        entrance_end = min(heated_start + 10.0 * diameter, heated_end)
        upstream_start = max(heated_start - 2.0 * diameter, 0.0)
        spans = [(0.0, upstream_start, nominal_width), (upstream_start, heated_start, diameter),
                 (heated_start, entrance_end, diameter), (entrance_end, heated_end, nominal_width),
                 (heated_end, span, nominal_width)]
    if outer_diameter_spans:
        spans = [(max(left, start), min(right, end), width)
                 for left, right, width in spans for start, end, _ in outer_diameter_spans
                 if max(left, start) < min(right, end)]
    faces = np.concatenate([
        np.linspace(left, right, max(1, ceil((right - left) / width)), endpoint=False)
        for left, right, width in spans if left < right
    ] + [[span]])
    dx = np.diff(faces)
    x = (faces[:-1] + faces[1:]) / 2.0
    heated = (x >= heated_start) & (x < heated_end)
    film_entry_factors = np.ones_like(x)
    if thermal_entry:
        film_entry_factors[heated] = [
            mean_thermal_entry_factor(diameter, float(left), float(right))
            for left, right in zip(faces[:-1][heated] - heated_start, faces[1:][heated] - heated_start, strict=True)
        ]
    r = np.linspace(ri, ro, radial_cells + 1)
    centers = (r[:-1] + r[1:]) / 2.0
    ring_area = pi * np.diff(r**2)
    bulk = np.arange(len(dx)) * (radial_cells + 1)
    wall = bulk[:, None] + np.arange(1, radial_cells + 1)[None, :]
    mass = density * pi * ri**2 * dx
    grid = _Grid(
        diameter=diameter, film_entry_factors=film_entry_factors,
        x=x, dx=dx, heated=heated, radial_centers=centers,
        radial_volumes=ring_area, angular_conduction=2.0 * pi * dx[:, None] * np.log(r[1:] / r[:-1])[None, :],
        radial_conduction=2.0 * pi * dx[:, None] / np.log(centers[1:] / centers[:-1])[None, :],
        ri_conduction=2.0 * pi * dx / log(float(centers[0]) / ri),
        ro_conduction=2.0 * pi * dx / log(ro / float(centers[-1])),
        inner_area=2.0 * pi * ri * dx, outer_area=2.0 * pi * ro * dx,
        bulk_nodes=bulk, wall_nodes=wall, capacity=wall_volumetric_capacity * dx[:, None] * ring_area,
        mass=mass, mass_faces=np.r_[0.0, np.cumsum(mass)], order=radial_cells + 1,
    )
    if outer_diameter_spans:
        outer_radius = np.array([outer / 2.0 for _, _, outer in outer_diameter_spans])
        span_ends = [end for _, end, _ in outer_diameter_spans]
        local_outer = outer_radius[np.searchsorted(span_ends, x)]
        # Aligned inner shells share their full axial face. Only the last shell
        # changes thickness across a diameter shoulder.
        common = np.linspace(ri, min(ro, float(np.min(outer_radius))), radial_cells + 1)[:-1]
        faces_r = np.column_stack((np.broadcast_to(common, (len(dx), radial_cells)), local_outer))
        centers_r = (faces_r[:, :-1] + faces_r[:, 1:]) / 2.0
        areas = pi * np.diff(faces_r**2, axis=1)
        nominal_faces = np.r_[common, ro]
        grid.radial_centers = (nominal_faces[:-1] + nominal_faces[1:]) / 2.0
        grid.axial_wall_areas = areas
        grid.capacity = wall_volumetric_capacity * dx[:, None] * areas
        grid.angular_conduction = 2.0 * pi * dx[:, None] * np.log(faces_r[:, 1:] / faces_r[:, :-1])
        grid.radial_conduction = 2.0 * pi * dx[:, None] / np.log(centers_r[:, 1:] / centers_r[:, :-1])
        grid.ri_conduction = 2.0 * pi * dx / np.log(centers_r[:, 0] / ri)
        grid.ro_conduction = 2.0 * pi * dx / np.log(local_outer / centers_r[:, -1])
        grid.outer_area = 2.0 * pi * local_outer * dx
    return grid


@dataclass(frozen=True, slots=True)
class _OutletParcel:
    mass_kg: float
    start_enthalpy_j_kg: float
    end_enthalpy_j_kg: float


def _translate_enthalpy(np: Any, mass: Any, faces: Any, values: Any, inlet: float,
                        moved_mass: float, *, outgoing: list[_OutletParcel] | None = None,
                        superbee: bool = False) -> tuple[Any, float]:
    """Conservatively shift a limited cell reconstruction in water-mass coordinates."""
    relative = values - inlet
    differences = np.diff(relative)
    centers = (faces[1:] + faces[:-1]) / 2.0
    slopes = np.zeros_like(relative)
    spacing = np.diff(centers)
    left = differences[:-1] / spacing[:-1]
    right = differences[1:] / spacing[1:]
    if superbee:
        left_magnitude, right_magnitude = np.abs(left), np.abs(right)
        slope = np.sign(left) * np.maximum(
            np.minimum(2.0 * left_magnitude, right_magnitude),
            np.minimum(left_magnitude, 2.0 * right_magnitude),
        )
    else:
        slope = (relative[2:] - relative[:-2]) / (centers[2:] - centers[:-2])
    bound = 2.0 * np.minimum(np.abs(differences[:-1]), np.abs(differences[1:])) / mass[1:-1]
    slopes[1:-1] = np.where(left * right > 0.0, np.sign(slope) * np.minimum(np.abs(slope), bound), 0.0)
    prefix = np.r_[0.0, np.cumsum(relative * mass)]
    shifted = faces - moved_mass
    cells = np.clip(np.searchsorted(faces, shifted, side="right") - 1, 0, len(mass) - 1)
    distance = shifted - faces[cells]
    area = prefix[cells] + distance * (relative[cells] + 0.5 * slopes[cells] * (distance - mass[cells]))
    area[shifted <= 0.0] = 0.0
    if outgoing is not None and moved_mass > 0.0:
        # Parcels leave from the right face in order of decreasing departure coordinate.
        for i in range(len(mass) - 1, int(cells[-1]) - 1, -1):
            downstream = float(faces[i + 1])
            upstream = max(float(shifted[-1]), float(faces[i]))
            if upstream < downstream:
                outgoing.append(_OutletParcel(
                    downstream - upstream,
                    float(values[i] + slopes[i] * (downstream - centers[i])),
                    float(values[i] + slopes[i] * (upstream - centers[i])),
                ))
        if shifted[-1] < 0.0:
            outgoing.append(_OutletParcel(-float(shifted[-1]), inlet, inlet))
    return inlet + np.diff(area) / mass, float(prefix[-1] - area[-1])


def _advect_water(np: Any, grid: _Grid, isobar: WallFluidIsobar, state: Any, inlet_h: float,
                   moved_mass: float, enthalpies: Any | None = None, *,
                   outgoing: list[_OutletParcel] | None = None, superbee: bool = False) -> tuple[Any, float]:
    if enthalpies is None:
        enthalpies = np.array([isobar.enthalpy_at_temperature(float(t)) for t in state[grid.bulk_nodes]])
    shifted, transported = _translate_enthalpy(
        np, grid.mass, grid.mass_faces, enthalpies, inlet_h, moved_mass, outgoing=outgoing, superbee=superbee,
    )
    state[grid.bulk_nodes] = [isobar.temperature_at_enthalpy(float(value)) for value in shifted]
    return shifted, transported


def _water_reynolds(fluid: WallFluidProperties, mass_flux: float, diameter: float) -> float:
    reynolds = mass_flux * diameter / fluid.viscosity_pa_s
    if reynolds < 3000.0 or mass_flux / (fluid.density_kg_m3 * fluid.sound_speed_m_s) > 0.2:
        raise DomainError("KIT transient water flow requires local Re >= 3000 and Mach <= 0.2.", field="stages")
    return reynolds


def _film(np: Any, grid: _Grid, isobar: WallFluidIsobar,
          bulk_temperatures: Any, inner_temperatures: Any, mass_flow: float, *,
          film_mass_flow_kg_s: float | None = None) -> tuple[Any, Any, Any]:
    diameter = grid.diameter
    mass_flux = mass_flow / (pi * diameter**2 / 4.0)
    film_scale = 1.0 if film_mass_flow_kg_s is None else film_mass_flow_kg_s / mass_flow
    props = [isobar.at_temperature(float(t)) for t in bulk_temperatures]
    wall_viscosities = [isobar.viscosity_at_temperature(float(t)) for t in inner_temperatures]
    film = []
    min_ratio, max_ratio = LIQUID_FRICTION_RATIO_BOUNDS
    for fluid, wall_viscosity in zip(props, wall_viscosities, strict=True):
        reynolds = _water_reynolds(fluid, mass_flux, diameter)
        f = filonenko_friction_factor(reynolds).value
        film_reynolds = film_scale * reynolds
        film_friction = f if film_scale == 1.0 else filonenko_friction_factor(film_reynolds).value
        nu = gnielinski_nusselt(film_reynolds, fluid.prandtl_number, darcy_friction_factor=film_friction).value
        ratio = fluid.viscosity_pa_s / wall_viscosity
        heating = ratio >= 1.0
        film.append(fluid.conductivity_w_m_k * nu / diameter * property_ratio_nusselt_factor("liquid", ratio, heating=heating).value)
        # Preserve the coupled solver's pressure-correlation domain check.
        if not min_ratio <= ratio <= max_ratio:
            property_ratio_friction_factor("liquid", ratio, heating=heating)
    coefficients = np.asarray(film) * grid.film_entry_factors
    return coefficients, np.asarray([p.cp_j_kg_k for p in props]), np.asarray([p.enthalpy_j_kg for p in props])


@dataclass(slots=True)
class _WallBands:
    matrix: Callable[[int], Any]
    inner_conductance: Any
    outer_conductance: Any
    source_fraction: Any


def _wall_bands(np: Any, grid: _Grid, conductivity: Any, dt: float, outside: Any) -> _WallBands:
    """Share the axial and radial bands across modes within one property iterate."""
    band = grid.order
    count = len(grid.dx) * band
    template = np.zeros((2 * band + 1, count))
    nodes = grid.wall_nodes
    capacity_rate = grid.capacity / dt
    radial_links = conductivity[:, None] * grid.radial_conduction
    axial_half_resistance = grid.dx / (2.0 * conductivity)
    if grid.axial_wall_areas is None:
        axial_links = grid.radial_volumes[None, :] / (axial_half_resistance[:-1, None] + axial_half_resistance[1:, None])
    else:
        half_resistance = axial_half_resistance[:, None] / grid.axial_wall_areas
        axial_links = 1.0 / (half_resistance[:-1] + half_resistance[1:])
    template[band - 1, nodes[:, 1:]] = -radial_links
    template[band + 1, nodes[:, :-1]] = -radial_links
    template[0, nodes[1:]] = -axial_links
    template[2 * band, nodes[:-1]] = -axial_links
    radial_in = conductivity * grid.ri_conduction
    radial_out = conductivity * grid.ro_conduction
    source_fraction = radial_out / (radial_out + outside)
    exterior_link = outside * source_fraction

    def matrix(mode: int) -> Any:
        assembled = template.copy()
        assembled[band, nodes] = capacity_rate + mode**2 * conductivity[:, None] * grid.angular_conduction
        # The successive indexed additions retain the original balance and summation order.
        assembled[band, nodes[:, :-1]] += radial_links
        assembled[band, nodes[:, 1:]] += radial_links
        assembled[band, nodes[:-1]] += axial_links
        assembled[band, nodes[1:]] += axial_links
        assembled[band, nodes[:, -1]] += exterior_link
        return assembled

    return _WallBands(matrix, radial_in, radial_out, source_fraction)


def _conductivity(np: Any, wall_mean: Any) -> Any:
    low, high = _KIT_CONDUCTIVITY.measured_temperature_bounds_k
    return _KIT_CONDUCTIVITY.intercept_w_m_k + _KIT_CONDUCTIVITY.slope_w_m_k2 * np.clip(wall_mean, low, high)

def _taylor_diffusivity(fluid: WallFluidProperties, flow: float, diameter: float) -> float:
    """Evaluate the long-pipe tracer scale with smooth-pipe wall shear."""
    area = pi * (diameter / 2.0)**2
    velocity = flow / (fluid.density_kg_m3 * area)
    reynolds = velocity * diameter / fluid.kinematic_viscosity_m2_s
    darcy = filonenko_friction_factor(reynolds).value
    return 10.1 * (diameter / 2.0) * velocity * sqrt(darcy / 8.0)


def _axial_dispersion_links(np: Any, grid: _Grid, diffusivity_m2_s: float) -> Any:
    if diffusivity_m2_s == 0.0:
        return None
    line_mass = grid.mass[0] / grid.dx[0]
    with np.errstate(over="ignore"):
        links = line_mass * diffusivity_m2_s / np.diff(grid.x)
    if not np.all(np.isfinite(links)):
        raise DomainError("Axial water dispersion links must be representable.", field="axial_thermal_diffusivity_m2_s")
    return links


def _mean_system(np: Any, grid: _Grid, previous: Any, previous_h: Any, bulk_guess: Any, enthalpy: Any, cp: Any,
                 h: Any, bands: _WallBands, dt: float, flow: float, inlet_h: float, outside: Any,
                 ambient_temperature: float, *, axial_dispersion_links: Any = None) -> tuple[Any, Any]:
    band, bulk, wall = grid.order, grid.bulk_nodes, grid.wall_nodes
    matrix = bands.matrix(0)
    radial = bands.inner_conductance
    film = h * grid.inner_area
    coupling = radial * film / (radial + film)
    matrix[band, bulk] = (grid.mass / dt + flow) * cp + coupling
    matrix[band, wall[:, 0]] += coupling
    matrix[band - 1, wall[:, 0]] = -coupling
    matrix[band + 1, bulk] = -coupling
    matrix[2 * band, bulk[:-1]] = -flow * cp[:-1]
    offset = enthalpy - cp * bulk_guess
    rhs = np.empty_like(previous)
    rhs[bulk] = grid.mass / dt * (previous_h - offset) + flow * (np.r_[inlet_h, offset[:-1]] - offset)
    if axial_dispersion_links is not None:
        # The enthalpy flux through each interior face enters both cells with opposite signs.
        left, right = bulk[:-1], bulk[1:]
        left_rate = axial_dispersion_links * cp[:-1]
        right_rate = axial_dispersion_links * cp[1:]
        matrix[band, left] += left_rate
        matrix[band, right] += right_rate
        matrix[0, right] -= right_rate
        matrix[2 * band, left] -= left_rate
        offset_flux = axial_dispersion_links * np.diff(offset)
        rhs[left] += offset_flux
        rhs[right] -= offset_flux
    rhs[wall] = grid.capacity / dt * previous[wall]
    rhs[wall[:, -1]] += bands.source_fraction * outside * ambient_temperature
    return matrix, rhs


def _mode_system(np: Any, grid: _Grid, previous: Any, bands: _WallBands, h: Any, dt: float,
                 mix: Any, mode: int) -> tuple[Any, Any]:
    matrix = bands.matrix(mode)
    radial = bands.inner_conductance
    film = h * grid.inner_area * (1.0 + mix * mode**2 * grid.heated)
    matrix[grid.order, grid.wall_nodes[:, 0]] += radial * film / (radial + film)
    matrix[grid.order, grid.bulk_nodes] = 1.0
    rhs = np.zeros_like(previous)
    rhs[grid.wall_nodes] = grid.capacity / dt * previous[grid.wall_nodes]
    return matrix, rhs


def _step_mean(np: Any, solve_banded: Any, grid: _Grid, isobar: WallFluidIsobar,
               previous: Any, stage: KITTransientStage, dt: float, heating: Any, outside: Any,
               ambient_temperature: float, *, conductivity_override: float | None = None,
               implicit_advection: bool = True,
               film_coefficient_multiplier: float = 1.0, film_mass_flow_kg_s: float | None = None,
               volumetric_wall_heating_w: Any = None, axial_dispersion_links: Any = None) -> tuple[Any, Any, Any, float, float, Any]:
    band, bulk, wall = grid.order, grid.bulk_nodes, grid.wall_nodes
    flow = stage.mass_flow_kg_s
    transported_flow = flow if implicit_advection else 0.0
    inlet_h = isobar.enthalpy_at_temperature(stage.inlet_temperature_k)
    previous_h = np.array([isobar.enthalpy_at_temperature(float(t)) for t in previous[bulk]])
    guess = previous.copy()
    surface = guess[wall[:, 0]].copy()
    for _ in range(24):
        h, cp, enthalpy = _film(np, grid, isobar, guess[bulk], surface, flow,
                               film_mass_flow_kg_s=film_mass_flow_kg_s)
        if film_coefficient_multiplier != 1.0:
            h *= film_coefficient_multiplier
        conductivity = (_conductivity(np, np.mean(guess[wall], axis=1)) if conductivity_override is None
                        else np.full(len(grid.dx), conductivity_override))
        bands = _wall_bands(np, grid, conductivity, dt, outside)
        radial, source_fraction = bands.inner_conductance, bands.source_fraction
        matrix, rhs = _mean_system(
            np, grid, previous, previous_h, guess[bulk], enthalpy, cp, h, bands, dt, transported_flow, inlet_h, outside, ambient_temperature,
            axial_dispersion_links=axial_dispersion_links,
        )
        film = h * grid.inner_area
        rhs[wall[:, -1]] += source_fraction * heating
        if volumetric_wall_heating_w is not None:
            rhs[wall] += volumetric_wall_heating_w
        updated = solve_banded((band, band), matrix, rhs, check_finite=True)
        updated_surface = (radial * updated[wall[:, 0]] + film * updated[bulk]) / (radial + film)
        largest_change = max(float(np.max(np.abs(updated - guess))), float(np.max(np.abs(updated_surface - surface))))
        guess, surface = updated, updated_surface
        if largest_change < 1e-7:
            break
    else:
        raise ConvergenceError("The implicit KIT temperature step did not converge.", field="time_step_s")
    ambient_loss_w = float(np.sum(outside * source_fraction * (guess[wall[:, -1]] - ambient_temperature)
                                 + (1.0 - source_fraction) * heating))
    final_enthalpy = np.array([isobar.enthalpy_at_temperature(float(t)) for t in guess[bulk]])
    outlet_gain_w = transported_flow * (float(final_enthalpy[-1]) - inlet_h)
    return guess, h, conductivity, outlet_gain_w, ambient_loss_w, final_enthalpy


def _step_modes(np: Any, solve_banded: Any, grid: _Grid, previous: Any, h: Any, conductivity: Any, dt: float,
                outside: Any, mix: Any, modes: tuple[tuple[float, float], ...]) -> Any:
    band, wall = grid.order, grid.wall_nodes
    updated = np.zeros_like(previous)
    bands = None
    for i, (a, b) in enumerate(modes):
        if abs(complex(a, b)) < 1e-8 and not np.any(previous[i]):
            continue
        if bands is None:
            bands = _wall_bands(np, grid, conductivity, dt, outside)
        order = i + 1
        matrix, rhs = _mode_system(np, grid, previous[i], bands, h, dt, mix, order)
        rhs[wall[:, -1]] += complex(a, -b) * grid.heated * grid.inner_area * bands.source_fraction
        updated[i] = solve_banded((band, band), matrix, rhs, check_finite=True)
    return updated


def _directional_mixing(
    np: Any, grid: _Grid, isobar: WallFluidIsobar, stage: KITTransientStage, temperature: Any,
    reference_modes: Any, h: Any, conductivity: Any, base_mixing: float, bottom_weights: Any, *,
    eligible_cells: Any = None,
) -> tuple[Any, Any]:
    bulk = temperature[grid.bulk_nodes]
    wall = temperature[grid.wall_nodes[:, 0]]
    radial = conductivity * grid.ri_conduction
    orders = np.arange(1, len(reference_modes) + 1)
    mean_flux = h * (wall - bulk) * radial / (radial + h * grid.inner_area)
    modal_h = h[None, :] * (1.0 + base_mixing * orders[:, None]**2)
    modal_flux = modal_h * reference_modes[:, grid.wall_nodes[:, 0]] * radial[None, :] / (
        radial[None, :] + modal_h * grid.inner_area[None, :]
    )
    bottom_flux = mean_flux + np.real(bottom_weights @ modal_flux)
    mix = np.full(len(grid.dx), base_mixing)
    screen = np.full(len(grid.dx), np.nan)
    radius = grid.diameter / 2.0
    reynolds_scale = stage.mass_flow_kg_s * grid.diameter / (pi * radius**2)
    for i in np.flatnonzero(grid.heated if eligible_cells is None else eligible_cells):
        local_temperature = float(bulk[i])
        props = isobar.at_temperature(local_temperature)
        threshold = _kit_buoyancy_threshold(reynolds_scale / props.viscosity_pa_s)
        if threshold is not None:
            ratio = _kit_flux_rayleigh(isobar, radius, local_temperature, props, float(bottom_flux[i])) / threshold
            screen[i] = ratio
            mix[i] = _kit_buoyancy_ratio(base_mixing, ratio, KIT_BUOYANCY_GAIN)
    return mix, screen


@dataclass(slots=True)
class _HeaterCoupling:
    heat_capacity: float
    ambient_conductance: float
    contact_conductances: tuple[float, ...]
    separator_conductance: float
    separator_cell_capacity: float
    axial_joint_conductance: float
    axial_link_matrix: Any
    axial_cell_centers_m: tuple[float, ...]
    flux_per_sector_power: Any
    contact_projection: Any
    inner_reference_areas: Any
    contact_axial_weights: Any
    exterior: _HeaterExteriorBoundary | None
    insulation: _HeaterInsulation | None
    radial_resistance: KITHeaterRadialResistance | None
    radial_storage: KITHeaterRadialStorage | None
    capacity_fractions: tuple[float, ...]
    separator_fractions: tuple[float, ...]

    def update_exterior_temperatures(self, air: float, radiant: float) -> bool:
        exterior = self.exterior
        assert exterior is not None
        boundary = exterior.boundary
        if (air, radiant) == (boundary.fluid_temperature_k, boundary.radiating_temperature_k):
            return False
        self.exterior = exterior.with_temperatures(air, radiant)
        if self.insulation is not None:
            self.insulation = replace(self.insulation, exterior=self.insulation.exterior.with_temperatures(air, radiant))
        return True


def _electrical_bottom_flux_mask(np: Any, grid: _Grid, assembly: _HeaterCoupling, contact_powers: Any) -> Any:
    """Screen the calibrated half-wall flux envelope using signed contact power."""
    per_piece = 2.0 * (contact_powers[:, 3:].sum(axis=1) - np.maximum(0.0, contact_powers[:, :3].sum(axis=1)))
    contact_areas = assembly.inner_reference_areas
    source_density = per_piece / contact_areas.sum(axis=1)
    local_flux = (source_density @ contact_areas) / grid.inner_area
    return grid.heated & (local_flux >= 46000.0) & (local_flux <= 92000.0)


def _heater_thermocouple_projection(
    np: Any, rig: KITGeometry, drawn: KITHeaterGeometry, cells_per_piece: int, datum_edges: Sequence[str],
    radii: Sequence[Sequence[float]] | None,
) -> tuple[tuple[KITHeaterThermocouplePosition, ...], Any]:
    length = drawn.piece_length_m
    dx = length / cells_per_piece
    positions: list[KITHeaterThermocouplePosition] = []
    rows = 2 * len(KIT_HEATER_THERMOCOUPLE_BORES)
    projection = np.zeros((rows, 2 * cells_per_piece))
    for piece, edge in enumerate(datum_edges):
        for bore_index, (bore, offset) in enumerate(zip(
            KIT_HEATER_THERMOCOUPLE_BORES, drawn.thermocouple_offsets_from_datum_m, strict=True,
        )):
            distance = offset if edge == "upstream" else length - offset
            x = rig.heating_start_m + piece * length + distance
            index = min(max(distance / dx - 0.5, 0.0), cells_per_piece - 1)
            lower = int(index)
            upper = min(lower + 1, cells_per_piece - 1)
            weight = index - lower
            start = piece * cells_per_piece
            projection[len(positions), start + lower] = 1.0 - weight
            projection[len(positions), start + upper] += weight
            radius = None if radii is None else radii[piece][bore_index]
            positions.append(KITHeaterThermocouplePosition(piece + 1, bore, x, radius))
    return tuple(positions), projection


def _heater_thermocouple_source_weights(
    drawn: KITHeaterGeometry, thermal: KITHeaterRadialStorage, radial: KITHeaterRadialResistance,
    positions: tuple[KITHeaterThermocouplePosition, ...],
) -> tuple[float, ...]:
    bore = drawn.bore_diameter_m / 2.0
    outer = drawn.outer_diameter_m / 2.0
    inner_center = thermal.inner_center_radius_m
    groove_root = thermal.interface_radius_m
    source = radial.source_radius_m
    bulk_log_to_resistance = thermal.inner_to_bore_k_w / log(inner_center / bore)
    bulk_resistance = bulk_log_to_resistance * log(groove_root / inner_center)
    total_resistance = 1.0 / thermal.between_layers_w_k
    groove_resistance = total_resistance - bulk_resistance
    weights = []
    for position in positions:
        radius = position.radius_from_axis_m
        assert radius is not None
        if not bore <= radius <= outer:
            raise InputError("Heater thermocouple radii must be inside the drawn aluminum annulus.",
                             field="heater_thermocouple_radii_m")
        radius = min(max(inner_center, radius), source)
        if radius <= groove_root:
            resistance = bulk_log_to_resistance * log(radius / inner_center)
        else:
            resistance = bulk_resistance + groove_resistance * log(radius / groove_root) / log(source / groove_root)
        weights.append(min(1.0, resistance / total_resistance))
    return tuple(weights)


def _heater_coupling(np: Any, grid: _Grid, geometry: KITGeometry, drawn: KITHeaterGeometry,
                     configuration: KITElectricalHeater, harmonics: int, ambient_temperature_k: float) -> _HeaterCoupling:
    cells_per_piece = configuration.axial_cells_per_piece
    cell_count = drawn.pieces_per_sector * cells_per_piece
    cell_length = geometry.effective_heated_length_m / cell_count
    reference_area = pi * geometry.inner_diameter_m * cell_length
    modes = np.empty((harmonics + 1, 6), dtype=complex)
    modes[0] = 1.0 / reference_area
    for sector in range(6):
        fluxes = tuple(6.0 / reference_area if i == sector else 0.0 for i in range(6))
        loaded = SectorHeatedWall(geometry.wall_thickness_m, 75.6, fluxes,
                                  sector_gap_degrees=geometry.nominal_heater_gap_degrees)
        modes[1:, sector] = [complex(a, -b) for a, b in loaded.applied_flux_modes(harmonics)]
    order = np.arange(1, harmonics + 1)
    centers = (np.arange(6) + 0.5) * pi / 3.0
    half_contact = np.radians((drawn.sector_span_degrees - geometry.nominal_heater_gap_degrees) / 2.0)
    projection = np.exp(1j * centers[:, None] * order) * np.sinc(half_contact * order / pi)
    cell_faces = geometry.heating_start_m + np.arange(cell_count + 1) * cell_length
    cell_centers = tuple(((cell_faces[:-1] + cell_faces[1:]) / 2.0).tolist())
    left = np.maximum(grid.x[:, None] - grid.dx[:, None] / 2.0, cell_faces[None, :-1])
    right = np.minimum(grid.x[:, None] + grid.dx[:, None] / 2.0, cell_faces[None, 1:])
    overlap = np.maximum(0.0, right - left).T
    contacts = tuple(drawn.nominal_contact_area_per_sector_m2 / (resistance * cell_count)
                     for resistance in configuration.sector_contact_resistances_m2_k_w)
    if any(value <= 0.0 or not (isfinite(value * cell_count) and isfinite(1.0 / value)) for value in contacts):
        raise DomainError("Heater contact conductances must be representable.", field="electrical_heater")
    separator = configuration.separator_conductance_w_k / cell_count
    separator_cell_capacity = configuration.separator_heat_capacity_j_k / (cell_count * _SEPARATOR_CELLS)
    if configuration.separator_heat_capacity_j_k > 0.0 and min(separator, separator_cell_capacity) <= 0.0:
        raise DomainError("Separator thermal rates must be representable.", field="separator_heat_capacity_j_k")
    joint = configuration.axial_conductance_w_k
    axial_matrix = None
    if cells_per_piece > 1 or joint > 0.0:
        conductance = joint
        if cells_per_piece > 1:
            conductance = configuration.aluminum_conductivity_w_m_k * drawn.aluminum_body_cross_section_m2 / cell_length
            if not isfinite(conductance) or conductance <= 0.0:
                raise DomainError("Aluminum conductance must be representable.", field="aluminum_conductivity_w_m_k")
            smaller, larger = sorted((joint, conductance))
            joint = smaller / (1.0 + smaller / larger)
        links = np.full(cell_count - 1, conductance)
        links[cells_per_piece - 1] = joint
        with np.errstate(over="ignore"):
            diagonal = np.r_[links, 0.0] + np.r_[0.0, links]
        axial_matrix = np.diag(diagonal) - np.diag(links, 1) - np.diag(links, -1)
    radial_resistance = None
    if configuration.radial_model != "lumped":
        radial_resistance = _heater_radial_resistance(drawn, cells_per_piece, configuration.aluminum_conductivity_w_m_k)
    radial_storage = None
    capacity_fractions: tuple[float, ...] = (1.0,)
    separator_fractions: tuple[float, ...] = (1.0,)
    if configuration.radial_model == "two_layer":
        assert radial_resistance is not None
        radial_storage = _heater_radial_storage(drawn, cells_per_piece, radial_resistance)
        inner = radial_storage.inner_capacity_fraction
        inner_side = radial_storage.inner_side_area_fraction
        capacity_fractions = (inner, 1.0 - inner)
        separator_fractions = (inner_side, 1.0 - inner_side)
    exterior = insulation = None
    if configuration.exterior is not None:
        aluminum_resistance = 0.0 if radial_resistance is None else radial_resistance.to_outer_surface_k_w
        exterior = _heater_exterior_boundary(configuration.exterior, drawn, cells_per_piece, ambient_temperature_k,
                                             import_module("scipy.optimize").brentq, aluminum_resistance)
        if configuration.exterior.insulation_volumetric_heat_capacity_j_m3_k is not None:
            insulation = _heater_insulation(np, configuration.exterior, drawn, cells_per_piece, exterior, aluminum_resistance)
    return _HeaterCoupling(
        (configuration.capacity_per_sector_j_k or drawn.estimated_heat_capacity_per_sector_j_k) / cell_count,
        configuration.ambient_conductance_per_sector_w_k / cell_count,
        contacts,
        separator, separator_cell_capacity, joint, axial_matrix, cell_centers,
        modes, projection, pi * geometry.inner_diameter_m * overlap, overlap / cell_length, exterior, insulation, radial_resistance,
        radial_storage, capacity_fractions, separator_fractions,
    )


def _separator_response(
    np: Any, previous: Any, conductance: float, cell_capacity: float, dt: float,
) -> tuple[Any, Any, float]:
    """Eliminate the plate cells for prescribed left and right face temperatures."""
    count = _SEPARATOR_CELLS
    internal = count * conductance
    face = 2.0 * internal
    storage = cell_capacity / dt
    main = storage + 2.0 * internal
    end = storage + 3.0 * internal
    if min(face, storage) <= 0.0 or not isfinite(end):
        raise DomainError("Separator thermal rates must be representable.", field="separator_heat_capacity_j_k")
    diagonal = np.full(count, main)
    diagonal[[0, -1]] = end
    neighbors = np.full(count - 1, -internal)
    matrix = np.diag(diagonal) + np.diag(neighbors, 1) + np.diag(neighbors, -1)
    identity = np.eye(count)
    rhs = np.column_stack((face * identity[:, [0, -1]], storage * identity))
    coefficients = np.linalg.solve(matrix, rhs)
    return previous @ coefficients[:, 2:].T, coefficients[:, :2], face


def _heater_linear_response(
    np: Any, assembly: _HeaterCoupling, previous: Any, previous_separators: Any,
    power: Any, dt: float, ambient_temperature: float,
) -> tuple[Any, Any, list[tuple[Any, Any]]]:
    layers, axial_cells, sectors = previous.shape
    degrees = axial_cells * sectors
    axial_identity = np.eye(axial_cells)
    ring_identity = np.eye(sectors)
    neighbor_adjacency = np.roll(ring_identity, 1, axis=0) + np.roll(ring_identity, -1, axis=0)
    storage_rates = (assembly.heat_capacity / dt) * np.asarray(assembly.capacity_fractions)
    rates = storage_rates.copy()
    rates[-1] += assembly.ambient_conductance
    with np.errstate(divide="ignore", over="ignore"):
        usable_rates = np.all(np.isfinite(rates)) and np.all(np.isfinite(1.0 / rates))
    if np.any(rates <= 0.0) or not usable_rates:
        raise DomainError("Heater storage rates must be representable for the selected time step.", field="time_step_s")
    rhs = storage_rates[:, None, None] * previous
    rhs[-1] += power + assembly.ambient_conductance * ambient_temperature
    histories: list[tuple[Any, Any]] = []
    rings = []
    for layer, side_fraction in enumerate(assembly.separator_fractions):
        conductance = assembly.separator_conductance * side_fraction
        own = neighbor = conductance
        if previous_separators is not None:
            history, faces, face_rate = _separator_response(
                np, previous_separators[layer], conductance, assembly.separator_cell_capacity * side_fraction, dt,
            )
            own = face_rate * (1.0 - faces[0, 0])
            neighbor = face_rate * faces[0, 1]
            rhs[layer] += face_rate * (history[..., 0] + np.roll(history[..., -1], 1, axis=1))
            histories.append((history, faces))
        diagonal = rates[layer] + 2.0 * own
        if not isfinite(diagonal):
            raise DomainError("Heater separator conductance must be representable.", field="separator_conductance_w_k")
        rings.append(diagonal * ring_identity - neighbor * neighbor_adjacency)

    if layers == 1 and assembly.axial_link_matrix is None:
        if assembly.separator_conductance == 0.0:
            compliance = np.eye(degrees) / rates[0]
            free = rhs / rates[0]
        else:
            try:
                ring_compliance = np.linalg.solve(rings[0], ring_identity)
            except np.linalg.LinAlgError as exc:
                raise DomainError("Heater separator conductance must be representable.", field="separator_conductance_w_k") from exc
            compliance = np.kron(axial_identity, ring_compliance)
            free = rhs @ ring_compliance.T
    else:
        blocks = []
        with np.errstate(over="ignore", invalid="ignore"):
            for ring, fraction in zip(rings, assembly.capacity_fractions, strict=True):
                block = np.kron(axial_identity, ring)
                if assembly.axial_link_matrix is not None:
                    block += np.kron(assembly.axial_link_matrix * fraction, ring_identity)
                blocks.append(block)
            if assembly.radial_storage is None:
                matrix = blocks[0]
            else:
                link = assembly.radial_storage.between_layers_w_k * np.eye(degrees)
                matrix = np.block([[blocks[0] + link, -link], [-link, blocks[1] + link]])
        if not np.all(np.isfinite(matrix)):
            raise DomainError("Heater thermal rates must be representable.", field="electrical_heater")
        try:
            compliance = np.linalg.solve(matrix, np.eye(layers * degrees))
        except np.linalg.LinAlgError as exc:
            raise DomainError("Heater thermal rates must be representable.", field="electrical_heater") from exc
        free = (compliance @ rhs.ravel()).reshape(previous.shape)
    return free, compliance.reshape(layers, degrees, layers, degrees), histories


def _solve_heater_exterior(
    np: Any, evaluate: Callable[[Any], tuple[Any, Any, Any]], heater_response: Any, contact_matrix: Any,
    free_heater: Any, wall_offset: Any, initial_outer: Any,
) -> tuple[Any, Any, Any, Any]:
    # Eliminate the linear contact equations. The reduced response maps an
    # additional exterior heat loss to a negative change in heater temperature.
    response = np.linalg.solve(contact_matrix, np.column_stack((
        (free_heater[0] - wall_offset).ravel(), heater_response[0, :, -1, :],
    )))
    base_contact = response[:, 0]
    loss_to_contact = response[:, 1:]
    contact_to_outer = heater_response[-1, :, 0, :]
    base_heater = free_heater[-1].ravel() - contact_to_outer @ base_contact
    loss_to_heater = heater_response[-1, :, -1, :] - contact_to_outer @ loss_to_contact
    identity = np.eye(len(base_heater))
    temperature = initial_outer.ravel()
    for _ in range(20):
        outward, slope, surface = evaluate(temperature)
        residual = temperature - base_heater + loss_to_heater @ outward
        if np.max(np.abs(residual)) < 2e-12:
            return (temperature.reshape(initial_outer.shape),
                    (base_contact - loss_to_contact @ outward).reshape(initial_outer.shape), outward, surface)
        correction = np.linalg.solve(identity + loss_to_heater * slope, residual)
        candidate = temperature - correction
        if np.any(candidate <= 0.0):
            fraction = min(1.0, 0.5 / float(np.max(correction / temperature)))
            candidate = temperature - fraction * correction
        temperature = candidate
    raise ConvergenceError("The heater exterior boundary did not converge.", field="heater_exterior")


def _step_electrical(np: Any, solve_banded: Any, grid: _Grid, geometry: KITGeometry, isobar: WallFluidIsobar,
                     previous: Any, previous_modes: Any, previous_heaters: Any, stage: KITTransientStage, dt: float,
                     outside: Any, ambient_temperature: float, mix: Any, assembly: _HeaterCoupling,
                     electrical_powers: Any, *, previous_separators: Any = None,
                     previous_insulation: Any = None,
                     implicit_advection: bool = True,
                     film_mass_flow_kg_s: float | None = None,
                     axial_dispersion_links: Any = None,
) -> tuple[Any, Any, Any, Any, Any, Any, float, float, float, Any, Any, Any, Any]:
    band, bulk, wall = grid.order, grid.bulk_nodes, grid.wall_nodes
    outer_nodes = wall[:, -1]
    area = assembly.inner_reference_areas
    heated_weights = assembly.contact_axial_weights
    cell_count = len(area)
    flow = stage.mass_flow_kg_s
    transported_flow = flow if implicit_advection else 0.0
    inlet_h = isobar.enthalpy_at_temperature(stage.inlet_temperature_k)
    previous_h = np.array([isobar.enthalpy_at_temperature(float(t)) for t in previous[bulk]])
    free_heater, heater_response, separator_histories = _heater_linear_response(
        np, assembly, previous_heaters, previous_separators, electrical_powers, dt, ambient_temperature,
    )
    aluminum_resistance = 0.0
    if assembly.radial_storage is not None:
        aluminum_resistance = assembly.radial_storage.inner_to_bore_k_w
    elif assembly.radial_resistance is not None:
        aluminum_resistance = assembly.radial_resistance.to_bore_k_w
    contact_resistances = [1.0 / value + aluminum_resistance for value in assembly.contact_conductances]
    contact_compliance = np.diag(contact_resistances * cell_count) + heater_response[0, :, 0, :]
    if not np.all(np.isfinite(contact_compliance)):
        raise DomainError("Effective heater contact resistance must be representable.", field="electrical_heater")
    outer_heater = previous_heaters[-1]
    exterior_loss = None
    exterior_surface = None
    jacket_step = None if assembly.insulation is None else assembly.insulation.step(np, previous_insulation, dt)

    def exterior_response(heater: Any) -> tuple[Any, Any, Any]:
        if jacket_step is not None:
            return jacket_step.evaluate(np, heater)
        assert assembly.exterior is not None
        return assembly.exterior.evaluate_cells(np, heater)

    guess = previous.copy()
    surface = guess[wall[:, 0]].copy()
    count = len(previous_modes)
    responses = np.empty((count + 1, len(previous), cell_count + 1), dtype=complex)
    offsets = np.empty((count + 1, cell_count), dtype=complex)
    slopes = np.empty((count + 1, cell_count, cell_count))
    unit_loads = np.zeros((len(previous), cell_count))

    def response(matrix: Any, rhs: Any, source_fraction: Any, outer_compliance: Any, mode: int) -> None:
        solved = solve_banded((band, band), matrix, np.column_stack((rhs, unit_loads)), check_finite=True)
        responses[mode] = solved
        offsets[mode] = heated_weights @ (source_fraction * solved[outer_nodes, 0])
        slopes[mode] = np.real(heated_weights @ (source_fraction[:, None] * solved[outer_nodes, 1:]
                                                 + outer_compliance))

    for _ in range(24):
        h, cp, enthalpy = _film(np, grid, isobar, guess[bulk], surface, flow,
                               film_mass_flow_kg_s=film_mass_flow_kg_s)
        conductivity = _conductivity(np, np.mean(guess[wall], axis=1))
        bands = _wall_bands(np, grid, conductivity, dt, outside)
        radial, fraction, radial_out = bands.inner_conductance, bands.source_fraction, bands.outer_conductance
        unit_loads[outer_nodes] = (fraction * area).T
        outer_compliance = (area / (radial_out + outside)).T
        matrix, rhs = _mean_system(
            np, grid, previous, previous_h, guess[bulk], enthalpy, cp, h, bands, dt, transported_flow, inlet_h, outside, ambient_temperature,
            axial_dispersion_links=axial_dispersion_links,
        )
        response(matrix, rhs, fraction, outer_compliance, 0)
        offsets[0] += heated_weights @ (outside * ambient_temperature / (radial_out + outside))
        for mode in range(1, count + 1):
            matrix, rhs = _mode_system(np, grid, previous_modes[mode - 1], bands, h, dt, mix, mode)
            response(matrix, rhs, fraction, outer_compliance, mode)

        # Eliminate the wall and storage equations to solve all contact powers together.
        projector = assembly.contact_projection
        flux_basis = assembly.flux_per_sector_power
        wall_contact_offset = offsets[0, :, None].real + np.real(offsets[1:].T @ projector.T)
        mean_sensitivity = slopes[0, :, None, :, None] * np.broadcast_to(flux_basis[0].real, (6, 6))[None, :, None, :]
        angular_sensitivity = np.einsum("sm,mab,mt->asbt", projector, slopes[1:], flux_basis[1:]).real
        degrees = cell_count * 6
        resistance_matrix = contact_compliance + (mean_sensitivity + angular_sensitivity).reshape(degrees, degrees)
        if assembly.exterior is None:
            contact_power = np.linalg.solve(
                resistance_matrix, (free_heater[0] - wall_contact_offset).ravel(),
            ).reshape(cell_count, 6)
        else:
            outer_heater, contact_power, exterior_loss, exterior_surface = _solve_heater_exterior(
                np, exterior_response, heater_response, resistance_matrix,
                free_heater, wall_contact_offset, outer_heater,
            )
        fluxes = flux_basis @ contact_power.T
        updated = responses[:, :, 0] + np.einsum("mxa,ma->mx", responses[:, :, 1:], fluxes)
        temperature = updated[0].real
        film = h * grid.inner_area
        inner_surface = (radial * temperature[wall[:, 0]] + film * temperature[bulk]) / (radial + film)
        residual = max(float(np.max(np.abs(temperature - guess))), float(np.max(np.abs(inner_surface - surface))))
        guess, surface = temperature, inner_surface
        if residual < 1e-7:
            break
    else:
        raise ConvergenceError("The coupled aluminum heater and nickel time step did not converge.", field="time_step_s")
    cooling = heater_response[:, :, 0, :] @ contact_power.ravel()
    if exterior_loss is not None:
        cooling += heater_response[:, :, -1, :] @ exterior_loss
    heater_temperatures = free_heater - cooling.reshape(free_heater.shape)
    insulation = None
    if exterior_loss is None:
        heater_loss_w = assembly.ambient_conductance * float(np.sum(heater_temperatures[-1] - ambient_temperature))
    else:
        heater_temperatures[-1] = outer_heater
        if jacket_step is None:
            heater_loss_w = float(np.sum(exterior_loss))
        else:
            assert assembly.exterior is not None
            insulation = jacket_step.temperatures(outer_heater.ravel(), exterior_surface)
            heater_loss_w = float(np.sum(assembly.exterior.heat_loss_at_surface(np, exterior_surface)))
    separators = None
    if separator_histories:
        left = heater_temperatures[..., None]
        right = np.roll(left, -1, axis=2)
        separators = np.stack([
            history + left[layer] * faces[:, 0] + right[layer] * faces[:, 1]
            for layer, (history, faces) in enumerate(separator_histories)
        ])
    wall_loss_w = float(np.sum(outside * fraction * (temperature[outer_nodes] - ambient_temperature)
                              + (1.0 - fraction) * (fluxes[0].real @ area)))
    final_enthalpy = np.array([isobar.enthalpy_at_temperature(float(t)) for t in temperature[bulk]])
    flow_gain = transported_flow * (float(final_enthalpy[-1]) - inlet_h)
    return (temperature, updated[1:], h, conductivity, heater_temperatures, contact_power,
            flow_gain, wall_loss_w, heater_loss_w, final_enthalpy, separators, insulation,
            None if exterior_surface is None else exterior_surface.reshape(cell_count, 6))


def _junction_depth_weights(np: Any, grid: _Grid, geometry: KITGeometry) -> tuple[int, int, float]:
    radius = geometry.inner_diameter_m / 2.0 + geometry.nominal_thermocouple_depth_from_inner_m
    upper = min(max(1, int(np.searchsorted(grid.radial_centers, radius))), len(grid.radial_centers) - 1)
    lower = upper - 1
    base = log(grid.radial_centers[lower])
    return lower, upper, (log(radius) - base) / (log(grid.radial_centers[upper]) - base)


@dataclass(frozen=True, slots=True)
class _TemperatureProbe:
    field: str
    row: int
    column: int
    time_constant_s: float
    initial_temperature_k: float | None
    mount_conductance_fraction: float
    mount_temperature_k: float | None
    exterior_projection: _HeaterExteriorProbeProjection | None = None

    def equilibrium_temperature(self, signal: float) -> float:
        if self.mount_temperature_k is None:
            return signal
        return signal + self.mount_conductance_fraction * (self.mount_temperature_k - signal)


@dataclass(slots=True)
class _TemperatureProbeRun:
    probes: dict[str, _TemperatureProbe]
    outlet_hold_up_volume_m3: float | None = None
    outlet_mixer: KITOutletMixer | None = None
    output: dict[float, dict[str, float]] = field(default_factory=dict, init=False)
    mixed_outlet_k: dict[float, float] = field(default_factory=dict, init=False)
    outlet_hold_up_mass_kg: float | None = field(default=None, init=False)
    mixer_states: dict[float, KITOutletMixerState] = field(default_factory=dict, init=False)
    mixer_largest_energy_residual_j: float | None = field(default=None, init=False)


@dataclass(slots=True)
class _PressureProbeRun:
    probes: dict[str, tuple[str, KITPressureSensorResponse | KITPressureImpulseLine | KITPressureImpulseLinePair]]
    use_flow_inertia: bool
    upstream_tap_trace: dict[float, float]
    paired_times: dict[str, set[float]]
    reduced_pairs: set[str]
    output: dict[float, dict[str, float]] = field(default_factory=dict, init=False)
    paired_output: dict[str, dict[float, _PairedPressureSample]] = field(default_factory=dict, init=False)
    impulse_line_properties: dict[str, KITPressureImpulseLineProperties | KITPressureImpulseLinePairProperties] = field(
        default_factory=dict, init=False,
    )

    def record_pair(self, channel: str, time: float, physical_dp: float, indicated_dp: float, straight_loss: float) -> None:
        if time in self.paired_times[channel]:
            correction = straight_loss if channel in self.reduced_pairs else 0.0
            self.paired_output.setdefault(channel, {})[time] = _PairedPressureSample(physical_dp - correction, indicated_dp - correction)


@dataclass(frozen=True, slots=True)
class _PairedPressureSample:
    physical_pa: float
    indicated_pa: float


@dataclass(frozen=True, slots=True)
class _TapPressureSubstep:
    time_s: float
    start_fraction: float
    end_fraction: float
    duration_s: float
    upstream_pa: float


def _tap_pressure_substeps(
    cuts: Sequence[float], input_times: Sequence[float], samples: dict[float, float], begin: float, end: float, dt: float,
) -> Iterator[_TapPressureSubstep]:
    """Split at both input changes and observation times inside the thermal step."""
    first = bisect_right(cuts, begin)
    last = bisect_left(cuts, end, lo=first)
    pressure = samples[input_times[bisect_right(input_times, begin) - 1]]
    if first == last:
        yield _TapPressureSubstep(begin, 0.0, 1.0, dt, pressure)
        return
    left = begin
    start_fraction = 0.0
    for right in cuts[first:last]:
        end_fraction = (right - begin) / (end - begin)
        yield _TapPressureSubstep(left, start_fraction, end_fraction, right - left, pressure)
        left, start_fraction, pressure = right, end_fraction, samples.get(right, pressure)
    yield _TapPressureSubstep(left, start_fraction, 1.0, end - left, pressure)


@dataclass(slots=True)
class _OutletTransport:
    hold_up_mass_kg: float
    initial_enthalpy_j_kg: float
    cumulative_mass_kg: list[float] = field(default_factory=lambda: [0.0], init=False)
    inlet_enthalpy_j_kg: list[float] = field(default_factory=list, init=False)
    parcel_start_enthalpy_j_kg: list[float] = field(default_factory=list, init=False)

    def __post_init__(self) -> None:
        self.inlet_enthalpy_j_kg.append(self.initial_enthalpy_j_kg)

    def advance(self, moved_mass_kg: float, inlet_enthalpy_j_kg: float) -> float:
        self._append(moved_mass_kg, self.inlet_enthalpy_j_kg[-1], inlet_enthalpy_j_kg)
        return self._sample()

    def advance_parcels(self, outgoing: list[_OutletParcel]) -> float:
        for parcel in outgoing:
            self._append(parcel.mass_kg, parcel.start_enthalpy_j_kg, parcel.end_enthalpy_j_kg)
        return self._sample()

    def _append(self, mass: float, start_enthalpy: float, end_enthalpy: float) -> None:
        moved = self.cumulative_mass_kg[-1] + mass
        if moved > self.cumulative_mass_kg[-1]:
            self.cumulative_mass_kg.append(moved)
            self.inlet_enthalpy_j_kg.append(end_enthalpy)
            self.parcel_start_enthalpy_j_kg.append(start_enthalpy)
        else:
            self.inlet_enthalpy_j_kg[-1] = end_enthalpy

    def _sample(self) -> float:
        moved = self.cumulative_mass_kg[-1]
        target = moved - self.hold_up_mass_kg
        if target <= 0.0:
            return self.initial_enthalpy_j_kg
        upper = bisect_right(self.cumulative_mass_kg, target)
        if upper == len(self.cumulative_mass_kg):
            return self.inlet_enthalpy_j_kg[-1]
        lower = upper - 1
        start, end = self.cumulative_mass_kg[lower], self.cumulative_mass_kg[upper]
        low, high = self.parcel_start_enthalpy_j_kg[lower], self.inlet_enthalpy_j_kg[upper]
        return low + (high - low) * (target - start) / (end - start)


def _temperature_reader(np: Any, grid: _Grid, geometry: KITGeometry, harmonics: int,
                        probe: _TemperatureProbe, heater_cells_per_piece: int,
                        heater_probe_projection: Any, heater_probe_source_weights: tuple[float, ...] | None,
) -> Callable[[Any, Any, Any], float]:
    if probe.field == "heater_body":
        start = probe.row * heater_cells_per_piece
        end = start + heater_cells_per_piece
        return lambda temperatures, modes, heaters: float(heaters[-1, start:end, probe.column].mean())
    if probe.field == "heater_thermocouple":
        assert heater_probe_projection is not None
        weights = heater_probe_projection[probe.row]
        if heater_probe_source_weights is None:
            return lambda temperatures, modes, heaters: float(weights @ heaters[-1, :, probe.column])
        source_weight = heater_probe_source_weights[probe.row]

        def measured_radius(temperatures: Any, modes: Any, heaters: Any) -> float:
            inner, source = heaters[:, :, probe.column] @ weights
            return float(inner + source_weight * (source - inner))

        return measured_radius
    plane = geometry.wall_planes[probe.row]
    x = plane.from_nickel_inlet_m
    i = int(np.searchsorted(grid.x, x))
    fraction = (x - grid.x[i - 1]) / (grid.x[i] - grid.x[i - 1])
    lower, upper, weight = _junction_depth_weights(np, grid, geometry)
    nodes = grid.wall_nodes[i - 1:i + 1, [lower, upper]].ravel()
    weights = np.array([(1 - fraction) * (1 - weight), (1 - fraction) * weight,
                        fraction * (1 - weight), fraction * weight])
    basis = np.exp(1j * np.arange(1, harmonics + 1) * np.radians(plane.azimuths_deg[probe.column]))

    def junction(temperatures: Any, modes: Any, heaters: Any) -> float:
        return float(weights @ temperatures[nodes] + np.real(basis @ (modes[:, nodes] @ weights)))

    return junction


def _first_order_response_step(reading: float, initial_signal: float, final_signal: float,
                               time_step_s: float, time_constant_s: float) -> float:
    ratio = time_step_s / time_constant_s
    response_weight = -expm1(-ratio)
    # Exact response to a linear driver over this integration step.
    ramp_weight = (ratio * (0.5 + ratio * (-1.0 / 6.0 + ratio / 24.0)) if ratio < 1e-3
                   else 1.0 - response_weight / ratio)
    return reading + response_weight * (initial_signal - reading) + ramp_weight * (final_signal - initial_signal)


@dataclass(slots=True)
class _FilteredTemperature:
    probe: _TemperatureProbe
    read: Callable[[Any, Any, Any], float] | None
    last_signal: float
    value: float

    def advance(self, dt: float, signal: float) -> None:
        equilibrium = self.probe.equilibrium_temperature(signal)
        self.value = _first_order_response_step(self.value, self.last_signal, equilibrium, dt, self.probe.time_constant_s)
        self.last_signal = equilibrium


def _hydraulic_prediction(
    np: Any, grid: _Grid, geometry: KITGeometry, isobar: WallFluidIsobar, stage: KITTransientStage,
    bulk: Any, surface: Any, taps: KITPressureTaps | None, flow_derivative: float | None,
    pressure_friction: Callable[[float], CorrelationResult] | None, *,
    include_reduction: bool = False,
) -> tuple[Any, float, float, KITPressureTapReading | None, KITFlowInertia | None, KITPressureReduction | None]:
    heated_indices = np.flatnonzero(grid.heated)
    diameter = grid.diameter
    area = pi * diameter**2 / 4.0
    mass_flux = stage.mass_flow_kg_s / area
    friction_law = filonenko_friction_factor if pressure_friction is None else pressure_friction
    properties = [isobar.at_temperature(float(t)) for t in bulk]
    walls = [isobar.viscosity_at_temperature(float(t)) for t in surface]
    friction_gradients = []
    for fluid, viscosity in zip(properties, walls, strict=True):
        reynolds = _water_reynolds(fluid, mass_flux, diameter)
        ratio = fluid.viscosity_pa_s / viscosity
        correction = property_ratio_friction_factor("liquid", ratio, heating=ratio >= 1.0).value
        factor = friction_law(reynolds).value
        friction_gradients.append(factor * correction * mass_flux**2 / (2.0 * fluid.density_kg_m3 * diameter))
    gradient = np.asarray(friction_gradients)
    enthalpies = np.asarray([fluid.enthalpy_j_kg for fluid in properties])

    def acceleration(before: float, after: float) -> float:
        rho_before = isobar.at_temperature(before).density_kg_m3
        rho_after = isobar.at_temperature(after).density_kg_m3
        return mass_flux**2 * (1.0 / rho_after - 1.0 / rho_before)

    heated_inlet = float(bulk[heated_indices[0] - 1])
    heated_outlet = float(bulk[heated_indices[-1]])
    heated_dp = float(grid.dx[grid.heated] @ gradient[grid.heated]) + acceleration(heated_inlet, heated_outlet)
    nickel_dp = float(grid.dx @ gradient) + acceleration(stage.inlet_temperature_k, float(bulk[-1]))
    tap_reading = None
    if taps is not None:
        inlet = isobar.at_temperature(stage.inlet_temperature_k)
        outlet_temperature = float(bulk[-1])
        outlet = isobar.at_temperature(outlet_temperature)
        before = TubeBulkState(stage.inlet_temperature_k, isobar.pressure_pa, mass_flux / inlet.density_kg_m3, inlet)
        after = TubeBulkState(outlet_temperature, isobar.pressure_pa - nickel_dp, mass_flux / outlet.density_kg_m3, outlet)
        upstream = _adapter_pressure(taps.upstream_adapter, before, stage.mass_flow_kg_s, entering_nickel=True)
        downstream = _adapter_pressure(taps.downstream_adapter, after, stage.mass_flow_kg_s, entering_nickel=False)
        tap_reading = KITPressureTapReading(upstream, downstream, nickel_dp + upstream.static_pressure_difference_pa
                                           + downstream.static_pressure_difference_pa)
    inertia = None
    if flow_derivative is not None:
        heated = geometry.effective_heated_length_m / area * flow_derivative
        nickel = geometry.nickel_length_m / area * flow_derivative
        raw = None if taps is None else nickel + flow_derivative * fsum(
            4.0 * adapter.straight_length_m / (pi * adapter.tap_bore_diameter_m**2)
            for adapter in (taps.upstream_adapter, taps.downstream_adapter)
        )
        inertia = KITFlowInertia(stage.mass_flow_kg_s, flow_derivative, heated, nickel, raw)
    reduction = None
    if include_reduction:
        reference_temperature = (heated_inlet + heated_outlet) / 2.0
        reduction = _pressure_reduction(
            geometry, isobar.at_temperature(reference_temperature), reference_temperature, nickel_dp,
            stage.mass_flow_kg_s, taps, tap_reading,
        )
    return enthalpies, heated_dp, nickel_dp, tap_reading, inertia, reduction


def _pressure_observation_value(
    field: str, heated: float, nickel: float, taps: KITPressureTapReading | None, inertia: KITFlowInertia | None,
) -> float:
    if field == "heated_span_pressure_drop_pa":
        return heated + (0.0 if inertia is None else inertia.heated_span_pa)
    if field == "nickel_span_pressure_drop_pa":
        return nickel + (0.0 if inertia is None else inertia.nickel_span_pa)
    assert field == "raw_taps" and taps is not None
    return taps.predicted_raw_differential_pa + (0.0 if inertia is None else (inertia.raw_taps_pa or 0.0))


def _frame(np: Any, grid: _Grid, geometry: KITGeometry, isobar: WallFluidIsobar, stage: KITTransientStage,
           temperature: Any, modes: Any, h: Any, conductivity: Any, mixing: Any, initial_wall: Any,
           initial_h: Any, elapsed: float, power: float, heater_j: float, flow_j: float, ambient_j: float,
           electrical: KITTransientHeaters | None, taps: KITPressureTaps | None, screen: Any = None,
           flow_derivative: float | None = None, *, report_scalar_mixing: bool = False,
           film_equivalent_flow_kg_s: float | None = None,
           outlet_temperature_k: float,
           applied_axial_diffusivity_m2_s: float = 0.0,
           pressure_friction: Callable[[float], CorrelationResult] | None = None) -> KITTransientFrame:
    bulk = temperature[grid.bulk_nodes]
    wall = temperature[grid.wall_nodes]
    radial = conductivity * grid.ri_conduction
    film = grid.inner_area * h
    surface = (radial * wall[:, 0] + film * bulk) / (radial + film)
    orders = np.arange(1, len(modes) + 1)
    modal_film = film[None, :] * (1.0 + mixing * orders[:, None]**2 * grid.heated[None, :])
    modal_surface = modes[:, grid.wall_nodes[:, 0]] * radial[None, :] / (radial[None, :] + modal_film)
    lower, upper, weight = _junction_depth_weights(np, grid, geometry)
    junction = (1.0 - weight) * wall[:, lower] + weight * wall[:, upper]
    modal_wall = modes[:, grid.wall_nodes]
    modal_junction = (1.0 - weight) * modal_wall[:, :, lower] + weight * modal_wall[:, :, upper]
    mean_readings = np.stack((surface, junction), axis=1)
    angular_readings = np.stack((modal_surface, modal_junction), axis=2)
    planes = []
    for plane in geometry.wall_planes:
        x = plane.from_nickel_inlet_m
        i = int(np.searchsorted(grid.x, x))
        fraction = (x - grid.x[i - 1]) / (grid.x[i] - grid.x[i - 1])
        basis = np.exp(1j * orders[:, None] * np.radians(plane.azimuths_deg)[None, :])

        averages = (1.0 - fraction) * mean_readings[i - 1] + fraction * mean_readings[i]
        amplitudes = (1.0 - fraction) * angular_readings[:, i - 1] + fraction * angular_readings[:, i]
        inner, embedded = (averages[:, None] + np.real(amplitudes.T @ basis)).tolist()
        ratio = None
        mix_at_plane = float(mixing) if report_scalar_mixing else None
        if screen is not None:
            interpolated = float(np.interp(x, grid.x, screen))
            if np.isfinite(interpolated):
                ratio = interpolated
                mix_at_plane = float(np.interp(x, grid.x, mixing))
        planes.append(KITTransientPlane(plane.number, float(np.interp(x, grid.x, bulk)),
                                        tuple(inner), tuple(embedded), ratio, mix_at_plane))

    enthalpies, heated_dp, nickel_dp, tap_reading, inertia, reduction = _hydraulic_prediction(
        np, grid, geometry, isobar, stage, bulk, surface, taps, flow_derivative, pressure_friction,
        include_reduction=True,
    )
    stored_fluid = float(grid.mass @ (enthalpies - initial_h))
    stored_wall = float(np.sum(grid.capacity * (wall - initial_wall)))
    stored_heater = (electrical.stored_heater_energy_j + electrical.stored_separator_energy_j
                     + electrical.stored_insulation_energy_j) if electrical is not None else 0.0
    return KITTransientFrame(
        elapsed, power, outlet_temperature_k, heated_dp, nickel_dp, heater_j, flow_j, ambient_j, stored_fluid, stored_wall,
        heater_j - flow_j - ambient_j - stored_fluid - stored_wall - stored_heater, tuple(planes), electrical,
        tap_reading, inertia, film_equivalent_flow_kg_s, reduction, applied_axial_diffusivity_m2_s,
    )


def solve_kit_water_transient(
    stages: Sequence[KITTransientStage], *, duration_s: float, inlet_pressure_pa: float = 150000.0,
    initial_temperature_k: float | None = None, initial_temperature_profiles: KITInitialTemperatureProfiles | None = None,
    time_step_s: float = 0.125, sample_interval_s: float = 1.0,
    axial_cells: int = 32, radial_cells: int = 4, harmonics: int = 18,
    ambient_temperature_k: float = 293.15, ambient_heat_transfer_coefficient_w_m2_k: float = 0.0,
    electrical_heater: KITElectricalHeater | None = None,
    use_steady_angular_calibration: bool = True,
    angular_mixing_model: str | None = None,
    angular_fluid_mixing_ratio: float | None = None,
    sample_times_s: Sequence[float] | None = None,
    pressure_taps: KITPressureTaps | None = None,
    nickel_dimensions: KITNickelDimensions | None = None,
    nickel_wall_profile: str = "drawn",
    outlet_temperature_model: str = "cell_average",
    axial_dispersion_model: str = "constant",
    axial_thermal_diffusivity_m2_s: float = 0.0,
    unheated_ambient_heat_transfer_coefficients_w_m2_k: Sequence[float] = (0.0, 0.0),
    advection_scheme: str = "implicit_upwind",
    mass_flow_interpolation: str = "hold",
    film_flow_time_constant_s: float = 0.0,
    pressure_friction_model: str = "filonenko",
    nickel_absolute_roughness_m: float = 0.0,
    _sensor_run: _TemperatureProbeRun | None = None,
    _mass_flow_trace: _LinearMassFlow | None = None,
    _pressure_run: _PressureProbeRun | None = None,
) -> KITTransientRun:
    """Advance net heater inputs and water boundary conditions by backward Euler.

    The flow is unsteady and advective at fixed cell mass. Pressure loss is a
    quasi-steady diagnostic at each timestamp. The wall has axial, radial and
    circumferential conduction and thermal storage. With an electrical heater
    configuration, the same boundary command drives the six aluminum bodies.
    Otherwise the command defines the power delivered to the nickel exterior.
    """
    duration = real(duration_s, "duration_s")
    maximum_step = real(time_step_s, "time_step_s")
    cadence = real(sample_interval_s, "sample_interval_s")
    ambient = real(ambient_temperature_k, "ambient_temperature_k")
    ambient_h = real(ambient_heat_transfer_coefficient_w_m2_k, "ambient_heat_transfer_coefficient_w_m2_k")
    unheated_coefficients = _unheated_ambient_coefficients(unheated_ambient_heat_transfer_coefficients_w_m2_k)
    film_time = real(film_flow_time_constant_s, "film_flow_time_constant_s")
    diffusivity = real(axial_thermal_diffusivity_m2_s, "axial_thermal_diffusivity_m2_s")
    if axial_dispersion_model not in ("constant", "taylor"):
        raise InputError("Select constant or taylor for axial water dispersion.", field="axial_dispersion_model")
    taylor_dispersion = axial_dispersion_model == "taylor"
    if diffusivity < 0.0 or (taylor_dispersion and diffusivity != 0.0):
        raise InputError("Supply a nonnegative constant diffusivity or select the Taylor model.",
                         field="axial_thermal_diffusivity_m2_s")
    if film_time < 0.0:
        raise InputError("Use a nonnegative film flow response time.", field="film_flow_time_constant_s")
    nx, nr, n = (integer(value, name) for value, name in (
        (axial_cells, "axial_cells"), (radial_cells, "radial_cells"), (harmonics, "harmonics"),
    ))
    phases = tuple(stages)
    if (not phases or not all(isinstance(stage, KITTransientStage) for stage in phases)
            or phases[0].time_s != 0.0 or phases[-1].time_s > duration
            or any(b.time_s <= a.time_s for a, b in pairwise(phases))):
        raise InputError("Use strictly increasing KIT stages starting at zero and ending within the duration.", field="stages")
    if (min(duration, maximum_step, cadence, ambient) <= 0.0 or ambient_h < 0.0
            or not (8 <= nx <= 144 and 2 <= nr <= 12 and 8 <= n <= 72)):
        raise InputError("Use positive times, 8–144 axial cells, 2–12 radial cells and 8–72 angular harmonics.")
    if duration / maximum_step > 3600 or (sample_times_s is None and duration / cadence + len(phases) > 480):
        raise InputError("Use at most 3600 time steps and 480 output samples.", field="time_step_s")
    if electrical_heater is not None and not isinstance(electrical_heater, KITElectricalHeater):
        raise InputError("Use KITElectricalHeater for the electrical boundary.", field="electrical_heater")
    if electrical_heater is None and any(stage.heater_powers_by_piece_w is not None for stage in phases):
        raise InputError("Heater piece powers require the electrical heater input mode.", field="heater_powers_by_piece_w")
    timed_exterior = any(
        stage.heater_air_temperature_k is not None or stage.heater_radiating_temperature_k is not None for stage in phases
    )
    if timed_exterior and (electrical_heater is None or electrical_heater.exterior is None):
        raise InputError("Timed heater surroundings require the geometry-based heater_exterior boundary.", field="heater_exterior")
    if not isinstance(use_steady_angular_calibration, bool):
        raise InputError("use_steady_angular_calibration must be boolean.", field="use_steady_angular_calibration")
    mixing_model = angular_mixing_model if angular_mixing_model is not None else (
        "kit_calibrated" if use_steady_angular_calibration else "uniform_film"
    )
    specified_mixing = _specified_angular_mixing_ratio(mixing_model, angular_fluid_mixing_ratio)
    if electrical_heater is not None and mixing_model == "kit_calibrated":
        mixing_model = "uniform_film"
    if pressure_taps is not None and not isinstance(pressure_taps, KITPressureTaps):
        raise InputError("Use KITPressureTaps for both external adapters.", field="pressure_taps")
    if nickel_wall_profile not in ("drawn", "uniform"):
        raise InputError("Select the drawn or uniform nickel wall profile.", field="nickel_wall_profile")
    if advection_scheme not in ("implicit_upwind", "limited_remap", "superbee_remap"):
        raise InputError("Choose implicit_upwind, limited_remap or superbee_remap.", field="advection_scheme")
    implicit_advection = advection_scheme == "implicit_upwind"
    superbee = advection_scheme == "superbee_remap"
    if outlet_temperature_model not in ("cell_average", "advected_face"):
        raise InputError("Select cell_average or advected_face for outlet temperature.", field="outlet_temperature_model")
    advected_outlet = outlet_temperature_model == "advected_face"
    if implicit_advection and advected_outlet:
        raise InputError("The advected outlet face requires limited_remap or superbee_remap.", field="outlet_temperature_model")
    if mass_flow_interpolation not in ("hold", "linear"):
        raise InputError("Use hold or linear for mass flow interpolation.", field="mass_flow_interpolation")
    ramp = None
    if mass_flow_interpolation == "linear":
        ramp = _mass_flow_trace or _LinearMassFlow(
            tuple(stage.time_s for stage in phases), tuple(stage.mass_flow_kg_s for stage in phases),
        )
    initial_flow = phases[0].mass_flow_kg_s if ramp is None else ramp.at(0.0)[0]
    film_flow_state = initial_flow if film_time > 0.0 else None
    try:
        np = import_module("numpy")
        linalg = import_module("scipy.linalg")
        solve_banded = linalg.solve_banded
    except ImportError as exc:
        raise FeatureUnavailableError("The KIT transient requires the wall-layers extra.") from exc

    geometry = kit_water_geometry(nickel_dimensions)
    outer_diameters = geometry.drawn_outer_diameter_spans_m if nickel_wall_profile == "drawn" else ()
    if any(outer <= geometry.inner_diameter_m for _, _, outer in outer_diameters):
        raise InputError("The nickel bore must fit inside every drawn wall section.", field="nickel_dimensions")
    pressure_friction = select_pressure_friction(
        pressure_friction_model, nickel_absolute_roughness_m, geometry.inner_diameter_m,
        roughness_field="nickel_absolute_roughness_m",
    )
    heater_geometry = None if electrical_heater is None else kit_heater_geometry(geometry)
    isobar = wall_fluid_isobar("water", inlet_pressure_pa)
    initial = phases[0].inlet_temperature_k if initial_temperature_k is None else real(initial_temperature_k, "initial_temperature_k")
    initial_properties = isobar.at_temperature(initial)
    if initial_temperature_profiles is not None and not isinstance(initial_temperature_profiles, KITInitialTemperatureProfiles):
        raise InputError("Supply KITInitialTemperatureProfiles.", field="initial_temperature_profiles")
    profiles = initial_temperature_profiles or KITInitialTemperatureProfiles()
    for name in ("water_axial", "nickel_axial"):
        knots = getattr(profiles, name)
        if knots and knots[-1][0] > geometry.nickel_length_m:
            raise InputError("Profile positions must be inside the nickel tube.", field=f"initial_temperature_profiles.{name}")
    if profiles.heater_by_piece_k is not None and electrical_heater is None:
        raise InputError("Initial heater body temperatures require the electrical heater model.",
                         field="initial_temperature_profiles.heater_by_piece_k")
    for stage in phases:
        isobar.at_temperature(stage.inlet_temperature_k)
    grid = _grid(np, nx, nr, initial_properties.density_kg_m3,
                 diameter=geometry.inner_diameter_m, thickness=geometry.wall_thickness_m, span=geometry.nickel_length_m,
                 heated_start=geometry.heating_start_m, heated_length=geometry.effective_heated_length_m,
                 wall_volumetric_capacity=_NICKEL_VOLUMETRIC_HEAT_CAPACITY, outer_diameter_spans=outer_diameters)
    constant_links = _axial_dispersion_links(np, grid, diffusivity)
    applied_diffusivity = (_taylor_diffusivity(initial_properties, initial_flow, grid.diameter)
                           if taylor_dispersion else diffusivity)

    def taylor_for_step(state: Any, flow: float) -> float:
        bulk_mean = float(grid.mass @ state[grid.bulk_nodes] / grid.mass_faces[-1])
        return _taylor_diffusivity(isobar.at_temperature(bulk_mean), flow, grid.diameter)

    assembly = None
    if electrical_heater is not None and heater_geometry is not None:
        assembly = _heater_coupling(np, grid, geometry, heater_geometry, electrical_heater, n, ambient)

    def update_heater_environment(stage: KITTransientStage) -> bool:
        assert assembly is not None and electrical_heater is not None and electrical_heater.exterior is not None
        air = stage.heater_air_temperature_k or ambient
        radiant = stage.heater_radiating_temperature_k or electrical_heater.exterior.surroundings_temperature_k or air
        return assembly.update_exterior_temperatures(air, radiant)

    if timed_exterior:
        update_heater_environment(phases[0])
    temperature = np.full(len(grid.dx) * grid.order, initial)
    modes = np.zeros((n, len(temperature)), dtype=complex)
    initial_h: Any = initial_properties.enthalpy_j_kg
    initial_wall: Any = initial
    if profiles.water_axial:
        x_water, t_water = zip(*profiles.water_axial, strict=True)
        for value in t_water:
            isobar.enthalpy_at_temperature(value)
        water = np.interp(grid.x, x_water, t_water)
        temperature[grid.bulk_nodes] = water
        initial_h = np.array([isobar.enthalpy_at_temperature(float(value)) for value in water])
        if taylor_dispersion:
            applied_diffusivity = taylor_for_step(temperature, initial_flow)
    if profiles.nickel_axial:
        x_wall, t_wall = zip(*profiles.nickel_axial, strict=True)
        initial_wall = np.interp(grid.x, x_wall, t_wall)[:, None]
        temperature[grid.wall_nodes] = initial_wall
    piece_count = heater_geometry.pieces_per_sector if heater_geometry is not None else 0
    cells_per_piece = electrical_heater.axial_cells_per_piece if electrical_heater is not None else 1
    heater_thermocouples: tuple[KITHeaterThermocouplePosition, ...] = ()
    heater_probe_projection = None
    heater_probe_source_weights: tuple[float, ...] | None = None
    if electrical_heater is not None and heater_geometry is not None and electrical_heater.thermocouple_datum_edges is not None:
        heater_thermocouples, heater_probe_projection = _heater_thermocouple_projection(
            np, geometry, heater_geometry, cells_per_piece, electrical_heater.thermocouple_datum_edges,
            electrical_heater.thermocouple_radii_m,
        )
        if electrical_heater.thermocouple_radii_m is not None:
            assert assembly is not None and assembly.radial_storage is not None and assembly.radial_resistance is not None
            heater_probe_source_weights = _heater_thermocouple_source_weights(
                heater_geometry, assembly.radial_storage, assembly.radial_resistance, heater_thermocouples,
            )
    heater_cell_count = piece_count * cells_per_piece
    initial_heater = (initial if profiles.heater_by_piece_k is None
                      else np.repeat(profiles.heater_by_piece_k, cells_per_piece, axis=0))
    layer_count = len(assembly.capacity_fractions) if assembly is not None else 1
    heater_temperatures = np.full((layer_count, heater_cell_count, 6), initial_heater, dtype=float)
    heater_weights = np.asarray(assembly.capacity_fractions if assembly is not None else (1.0,))[:, None, None]
    separator_weights = np.asarray(assembly.separator_fractions if assembly is not None else (1.0,))[:, None, None]
    separator_temperatures = None
    initial_separator: Any = initial
    if assembly is not None and assembly.separator_cell_capacity > 0.0:
        if profiles.heater_by_piece_k is not None:
            fraction = (np.arange(_SEPARATOR_CELLS) + 0.5) / _SEPARATOR_CELLS
            left = heater_temperatures[..., None]
            right = np.roll(heater_temperatures, -1, axis=2)[..., None]
            initial_separator = (1.0 - fraction) * left + fraction * right
        separator_temperatures = np.full((layer_count, heater_cell_count, 6, _SEPARATOR_CELLS), initial_separator, dtype=float)
    initial_insulation = insulation_temperatures = None
    surface_temperatures = None
    if assembly is not None and assembly.exterior is not None:
        initial_loss, _, initial_surface = assembly.exterior.evaluate_cells(np, heater_temperatures[-1].ravel())
        surface_temperatures = initial_surface.reshape(heater_cell_count, 6)
        if assembly.insulation is not None:
            initial_insulation = assembly.insulation.initial_temperatures(np, initial_loss, initial_surface)
            insulation_temperatures = initial_insulation
    outlet_temperature = mixed_outlet = float(temperature[grid.bulk_nodes[-1]])
    outlet_transport = None
    outlet_mixer = None
    if _sensor_run is not None and _sensor_run.outlet_hold_up_volume_m3 is not None:
        mass = real(initial_properties.density_kg_m3 * _sensor_run.outlet_hold_up_volume_m3, "outlet_hold_up_volume_m3")
        _sensor_run.outlet_hold_up_mass_kg = mass
        if _sensor_run.outlet_mixer is None:
            outlet_transport = _OutletTransport(mass, isobar.enthalpy_at_temperature(outlet_temperature))
        else:
            outlet_mixer = _ThermalOutletMixer(
                _sensor_run.outlet_mixer, mass, isobar, ambient, outlet_temperature, import_module("scipy.optimize").brentq,
            )
            mixed_outlet = isobar.temperature_at_enthalpy(outlet_mixer.initial_enthalpy)
            _sensor_run.mixer_largest_energy_residual_j = 0.0
    temperature_probes = {}
    if _sensor_run is not None:
        for name, configured in _sensor_run.probes.items():
            read = None
            signal = initial
            if configured.exterior_projection is not None:
                assert surface_temperatures is not None
                signal = configured.exterior_projection.read(surface_temperatures)
            elif configured.field == _MIXED_OUTLET_FIELD:
                signal = mixed_outlet
            elif configured.field == "outlet_temperature_k":
                signal = outlet_temperature
            else:
                read = _temperature_reader(np, grid, geometry, n, configured, cells_per_piece,
                                           heater_probe_projection, heater_probe_source_weights)
                if initial_temperature_profiles is not None:
                    signal = read(temperature, modes, heater_temperatures)
            equilibrium = configured.equilibrium_temperature(signal)
            temperature_probes[name] = _FilteredTemperature(
                configured, read,
                equilibrium, equilibrium if configured.initial_temperature_k is None else configured.initial_temperature_k,
            )
    contact_powers = np.zeros((heater_cell_count, 6))
    piece_powers = np.zeros((piece_count, 6))
    cell_powers = np.zeros_like(contact_powers)
    applied_power = 0.0
    power_area = geometry.sector_reference_area_m2
    outside = ambient_h * grid.outer_area * grid.heated
    if any(unheated_coefficients):
        end_coefficients = np.where(grid.x < geometry.heating_start_m, *unheated_coefficients)
        outside += end_coefficients * grid.outer_area * ~grid.heated
    stage_times = {stage.time_s: stage for stage in phases}
    tolerance = 1e-10 * min(cadence, maximum_step)
    if sample_times_s is None:
        regular_times = {i * cadence for i in range(1, ceil(duration / cadence))
                         if i * cadence < duration - tolerance and all(abs(i * cadence - change) > tolerance for change in stage_times)}
        output_times = {0.0, duration, *regular_times, *stage_times}
    else:
        requested = tuple(real(time, "sample_times_s") for time in sample_times_s)
        if any(time < 0.0 or time > duration for time in requested) or any(b <= a for a, b in pairwise(requested)):
            raise InputError("Use strictly increasing sample times within the run.", field="sample_times_s")
        output_times = {0.0, duration, *requested}
    flow_events = set() if ramp is None else {time for time in ramp.times if 0.0 < time < duration}
    upstream_tap_trace = {} if _pressure_run is None else _pressure_run.upstream_tap_trace
    upstream_tap_times = tuple(sorted(upstream_tap_trace))
    paired_times = set() if _pressure_run is None else {t for times in _pressure_run.paired_times.values() for t in times}
    pressure_cuts = tuple(sorted(upstream_tap_trace.keys() | paired_times))
    events = sorted(output_times | stage_times.keys() | flow_events)
    step_counts = [max(1, ceil((end - start) / maximum_step - 1e-12)) for start, end in pairwise(events)]
    if sum(step_counts) > 3600 or len(output_times) > 480:
        raise InputError("Stage and output alignment exceeds 3600 time steps or 480 output samples.", field="time_step_s")
    h = np.zeros(len(grid.dx))
    conductivity = _conductivity(np, temperature[grid.wall_nodes[:, 0]])
    heater_j = flow_j = ambient_j = 0.0
    contact_energy = heater_ambient_energy = 0.0
    frames = []
    stage = phases[0]
    source = SectorHeatedWall(geometry.wall_thickness_m, 75.6, stage.heater_fluxes_w_m2,
                              sector_gap_degrees=geometry.nominal_heater_gap_degrees)
    base_mixing = 0.0
    mix: Any = 0.0
    screen = None
    reference_modes = None
    electrical_reference = None
    directional = False
    bottom_layout = False
    bottom_weights = None
    if mixing_model == "kit_buoyancy":
        orders = np.arange(1, n + 1)
        bottom_weights = np.exp(1j * orders[:, None] * np.radians(_BOTTOM_SCREEN_ANGLES_DEG)).mean(axis=1)
    heating = np.zeros(len(grid.dx))
    maximum_residual = 0.0
    pressure_filters: dict[str, _FilteredPressure | _ImpulseLinePressure | _ImpulseLinePairPressure] = {}

    def pressure_inputs(state: KITTransientStage, rate: float | None) -> tuple[dict[str, float], float]:
        assert _pressure_run is not None
        bulk = temperature[grid.bulk_nodes]
        wall = temperature[grid.wall_nodes[:, 0]]
        coefficient = h
        if not implicit_advection or ramp is not None or film_flow_state is not None:
            coefficient, _, _ = _film(np, grid, isobar, bulk, wall, state.mass_flow_kg_s,
                                      film_mass_flow_kg_s=film_flow_state)
        radial = conductivity * grid.ri_conduction
        film = grid.inner_area * coefficient
        surface = (radial * wall + film * bulk) / (radial + film)
        _, heated, nickel, tap_reading, inertia, reduction = _hydraulic_prediction(
            np, grid, geometry, isobar, state, bulk, surface, pressure_taps,
            rate if _pressure_run.use_flow_inertia else None, pressure_friction,
            include_reduction=bool(_pressure_run.reduced_pairs),
        )
        raw = {name: _pressure_observation_value(span, heated, nickel, tap_reading, inertia)
               for name, (span, _) in _pressure_run.probes.items()}
        correction = 0.0 if reduction is None else _pressure_reduction_subtraction(reduction, include_stainless=True)
        return raw, correction

    def mixing_controls(state: KITTransientStage) -> tuple[float, bool]:
        if specified_mixing is not None:
            return specified_mixing, False
        if assembly is None:
            base = (_kit_angular_mixing_ratio(state.heater_fluxes_w_m2, state.inlet_temperature_k, state.mass_flow_kg_s, ambient_h)
                    if mixing_model != "uniform_film" else 0.0)
            return base, bottom_weights is not None and bottom_layout and base > 0.0
        return 0.0, bottom_weights is not None and bottom_layout and _kit_angular_calibration_conditions(
            state.inlet_temperature_k, state.mass_flow_kg_s, ambient_h,
        )

    for i, time in enumerate(events):
        sampled_flow, flow_derivative = ramp.at(time) if ramp is not None else (None, None)
        if time in stage_times:
            previous_stage = stage
            was_directional = directional
            stage = stage_times[time]
            if timed_exterior and update_heater_environment(stage):
                assert assembly is not None and assembly.exterior is not None
                # At a boundary change the zero-capacity skin can jump, while
                # insulation, metal and indicated sensor temperatures are continuous.
                if assembly.insulation is None:
                    _, _, skin = assembly.exterior.evaluate_cells(np, heater_temperatures[-1].ravel())
                else:
                    assert insulation_temperatures is not None
                    _, _, skin = assembly.insulation.exterior.evaluate_cells(np, insulation_temperatures[-1])
                surface_temperatures = skin.reshape(heater_cell_count, 6)
                for probe in temperature_probes.values():
                    projection = probe.probe.exterior_projection
                    if projection is not None:
                        probe.last_signal = probe.probe.equilibrium_temperature(projection.read(surface_temperatures))
            stage_fluxes = stage.heater_fluxes_w_m2
            if stage.heater_powers_by_piece_w is None:
                sector_powers = power_area * np.asarray(stage_fluxes)
                applied_power = float(np.sum(sector_powers))
                if assembly is not None:
                    piece_powers = np.broadcast_to(sector_powers / piece_count, (piece_count, 6))
            else:
                piece_powers = np.asarray(stage.heater_powers_by_piece_w)
                applied_power = float(np.sum(piece_powers))
                stage_fluxes = tuple((piece_powers.sum(axis=0) / power_area).tolist())
            if assembly is not None:
                cell_powers = (piece_powers if cells_per_piece == 1
                               else np.repeat(piece_powers / cells_per_piece, cells_per_piece, axis=0))
            source = SectorHeatedWall(geometry.wall_thickness_m, 75.6, stage_fluxes,
                                      sector_gap_degrees=geometry.nominal_heater_gap_degrees)
            active_flux = max(stage_fluxes)
            if active_flux > 0.0:
                bottom_layout = stage_fluxes == kit_heater_fluxes("bottom", active_flux)
            conditions = stage if sampled_flow is None else replace(stage, mass_flow_kg_s=sampled_flow)
            base_mixing, directional = mixing_controls(conditions)
            preserve_electrical_screen = (
                assembly is not None and directional and was_directional
                and stage.mass_flow_kg_s == previous_stage.mass_flow_kg_s
                and stage.inlet_temperature_k == previous_stage.inlet_temperature_k
            )
            if not preserve_electrical_screen:
                mix = base_mixing
                screen = None
            if not directional:
                reference_modes = None
                electrical_reference = None
            heating = source.mean_applied_flux_w_m2 * grid.inner_area * grid.heated
            h, _, _ = _film(np, grid, isobar, temperature[grid.bulk_nodes], temperature[grid.wall_nodes[:, 0]],
                               conditions.mass_flow_kg_s, film_mass_flow_kg_s=film_flow_state)
        sampled_stage = stage if sampled_flow is None else replace(stage, mass_flow_kg_s=sampled_flow)
        if time in output_times:
            if not implicit_advection or ramp is not None or film_flow_state is not None:
                h, _, _ = _film(np, grid, isobar, temperature[grid.bulk_nodes], temperature[grid.wall_nodes[:, 0]],
                                   sampled_stage.mass_flow_kg_s, film_mass_flow_kg_s=film_flow_state)
            electrical = None
            if assembly is not None:
                separator_flows = None
                separator_inputs = None
                axial_flows = None
                stored_separator = 0.0
                if separator_temperatures is not None:
                    face = 2.0 * _SEPARATOR_CELLS * assembly.separator_conductance
                    inlet_delta = heater_temperatures - separator_temperatures[..., 0]
                    separator_inputs = tuple((face * np.sum(separator_weights * inlet_delta, axis=(0, 1))).tolist())
                    next_heater = np.roll(heater_temperatures, -1, axis=2)
                    outlet_delta = separator_temperatures[..., -1] - next_heater
                    separator_flows = tuple((face * np.sum(separator_weights * outlet_delta, axis=(0, 1))).tolist())
                    stored_separator = assembly.separator_cell_capacity * float(np.sum(
                        separator_weights[..., None] * (separator_temperatures - initial_separator),
                    ))
                elif assembly.separator_conductance > 0.0:
                    delta = heater_temperatures - np.roll(heater_temperatures, -1, axis=2)
                    separator_flows = tuple((assembly.separator_conductance * np.sum(separator_weights * delta, axis=(0, 1))).tolist())
                if assembly.axial_joint_conductance > 0.0:
                    delta = heater_temperatures[:, cells_per_piece - 1] - heater_temperatures[:, cells_per_piece]
                    axial_flows = tuple((assembly.axial_joint_conductance * np.sum(heater_weights[:, 0, :] * delta, axis=0)).tolist())
                source_temperatures = heater_temperatures[-1]
                piece_temperatures = source_temperatures.reshape(piece_count, cells_per_piece, 6).mean(axis=1)
                piece_contact = contact_powers.reshape(piece_count, cells_per_piece, 6).sum(axis=1)
                exterior_surface = exterior_loss = None
                exterior_film = None
                exterior_air = exterior_radiant = None
                insulation_layers = heat_into_insulation = None
                stored_insulation = 0.0
                if assembly.exterior is not None:
                    external = assembly.exterior
                    exterior_air = external.boundary.fluid_temperature_k
                    exterior_radiant = external.boundary.radiating_temperature_k
                    if assembly.insulation is not None:
                        assert insulation_temperatures is not None
                        inward = assembly.insulation.links[0] * (source_temperatures.ravel() - insulation_temperatures[0])
                        heat_into_insulation = tuple(tuple(row) for row in inward.reshape(heater_cell_count, 6).tolist())
                        insulation_layers = tuple(
                            tuple(tuple(row) for row in layer)
                            for layer in insulation_temperatures.reshape(-1, heater_cell_count, 6).tolist()
                        )
                        stored_insulation = float(assembly.insulation.capacities @ np.sum(
                            insulation_temperatures - initial_insulation, axis=1,
                        ))
                    assert surface_temperatures is not None
                    loss = external.heat_loss_at_surface(np, surface_temperatures)
                    exterior_film = tuple(external.film_coefficients(np, surface_temperatures).tolist())
                    exterior_loss = tuple(tuple(row) for row in loss.reshape(heater_cell_count, 6).tolist())
                    exterior_surface = tuple(tuple(row) for row in surface_temperatures.tolist())
                thermocouple_t = None
                if heater_probe_projection is not None:
                    probe_temperatures = heater_probe_projection @ source_temperatures
                    if heater_probe_source_weights is not None:
                        inner = heater_probe_projection @ heater_temperatures[0]
                        probe_temperatures = inner + np.asarray(heater_probe_source_weights)[:, None] * (probe_temperatures - inner)
                    thermocouple_t = tuple(tuple(row) for row in probe_temperatures.tolist())
                bore_temperatures = None
                if assembly.radial_resistance is not None:
                    inner_resistance = (assembly.radial_resistance.to_bore_k_w if assembly.radial_storage is None
                                        else assembly.radial_storage.inner_to_bore_k_w)
                    bore_temperatures = tuple(tuple(row) for row in (
                        heater_temperatures[0] - inner_resistance * contact_powers
                    ).tolist())
                layer_temperatures = None
                if assembly.radial_storage is not None:
                    layer_temperatures = tuple(tuple(tuple(row) for row in layer) for layer in heater_temperatures.tolist())
                stored_heater = assembly.heat_capacity * float(np.sum(heater_weights * (heater_temperatures - initial_heater)))
                electrical = KITTransientHeaters(
                    tuple(source_temperatures.mean(axis=0).tolist()), tuple(tuple(row) for row in piece_temperatures.tolist()),
                    tuple(contact_powers.sum(axis=0).tolist()), float(np.sum(contact_powers)),
                    contact_energy, stored_heater, heater_ambient_energy,
                    separator_flows, separator_inputs, stored_separator,
                    tuple(tuple(row) for row in piece_powers.tolist()),
                    tuple(tuple(row) for row in piece_contact.tolist()),
                    axial_flows,
                    tuple(tuple(row) for row in source_temperatures.tolist()) if cells_per_piece > 1 else None,
                    tuple(tuple(row) for row in contact_powers.tolist()) if cells_per_piece > 1 else None,
                    exterior_surface, exterior_loss,
                    thermocouple_t,
                    bore_temperatures,
                    layer_temperatures,
                    stored_insulation, insulation_layers, heat_into_insulation, exterior_film,
                    exterior_air, exterior_radiant,
                )
            frame = _frame(np, grid, geometry, isobar, sampled_stage, temperature, modes, h, conductivity, mix, initial_wall,
                           initial_h, time, applied_power, heater_j, flow_j, ambient_j, electrical,
                           pressure_taps, screen, flow_derivative, report_scalar_mixing=specified_mixing is not None,
                           film_equivalent_flow_kg_s=film_flow_state, pressure_friction=pressure_friction,
                           outlet_temperature_k=outlet_temperature, applied_axial_diffusivity_m2_s=applied_diffusivity)
            frames.append(frame)
            if _sensor_run is not None:
                _sensor_run.output[time] = {name: probe.value for name, probe in temperature_probes.items()}
                if outlet_transport is not None or outlet_mixer is not None:
                    _sensor_run.mixed_outlet_k[time] = mixed_outlet
                if outlet_mixer is not None:
                    _sensor_run.mixer_states[time] = outlet_mixer.sample()
            maximum_residual = max(maximum_residual, abs(frame.energy_residual_j))
        prev_pressure: dict[str, float] = {}
        prev_straight_loss = 0.0
        if _pressure_run is not None:
            if i < len(step_counts) or not pressure_filters or time in paired_times:
                prev_pressure, prev_straight_loss = pressure_inputs(sampled_stage, flow_derivative)
            if not pressure_filters:
                for name, (_, config) in _pressure_run.probes.items():
                    if isinstance(config, KITPressureImpulseLine):
                        liquid_temperature = config.liquid_temperature_k or ambient
                        instrument = _ImpulseLinePressure(config, isobar.at_temperature(liquid_temperature), liquid_temperature,
                                                          inlet_pressure_pa, prev_pressure[name], np, linalg.expm,
                                                          fluid_at_temperature=isobar.at_temperature)
                        pressure_filters[name] = instrument
                        _pressure_run.impulse_line_properties[name] = instrument.properties
                    elif isinstance(config, KITPressureImpulseLinePair):
                        initial_dp = prev_pressure[name]
                        upstream_tap = upstream_tap_trace[0.0]
                        downstream_tap = upstream_tap - initial_dp
                        if min(upstream_tap, downstream_tap) <= 0.0:
                            raise DomainError("Impulse-line tap pressures must stay positive in absolute units.", field="pressure_impulse_line")
                        legs = []
                        for leg, pressure in ((config.upstream, upstream_tap), (config.downstream, downstream_tap)):
                            liquid_temperature = leg.liquid_temperature_k or ambient
                            legs.append(_ImpulseLinePressure(leg, isobar.at_temperature(liquid_temperature), liquid_temperature,
                                                             pressure, 0.0, np, linalg.expm,
                                                             fluid_at_temperature=isobar.at_temperature))
                        pair = _ImpulseLinePairPressure(legs[0], legs[1], config.diaphragm_compliance_m3_pa,
                                                        upstream_tap, initial_dp, np, linalg.expm,
                                                        terminal_gas_model=config.terminal_gas_model)
                        pressure_filters[name] = pair
                        _pressure_run.impulse_line_properties[name] = pair.properties
                    else:
                        pressure_filters[name] = _FilteredPressure(config, prev_pressure[name], np, linalg.expm)
            if time in output_times:
                _pressure_run.output[time] = {name: probe.value for name, probe in pressure_filters.items()
                                              if name not in _pressure_run.paired_times}
        if i == len(step_counts):
            if _pressure_run is not None and time in paired_times:
                for name in _pressure_run.paired_times:
                    _pressure_run.record_pair(name, time, prev_pressure[name], pressure_filters[name].value, prev_straight_loss)
            break
        steps = step_counts[i]
        dt = (events[i + 1] - time) / steps
        flux_modes = source.applied_flux_modes(n)
        inlet_enthalpy = isobar.enthalpy_at_temperature(stage.inlet_temperature_k)
        half_advected_mass = stage.mass_flow_kg_s * dt / 2.0
        first_mass = second_mass = half_advected_mass
        step_stage = stage
        for j in range(steps):
            left = time + j * dt
            if ramp is not None:
                center_flow = ramp.at(left + dt / 2.0)[0]
                step_stage = replace(stage, mass_flow_kg_s=center_flow)
                new_base, new_directional = mixing_controls(step_stage)
                if (new_base, new_directional) != (base_mixing, directional):
                    base_mixing, directional = new_base, new_directional
                    mix, screen = base_mixing, None
                    reference_modes = electrical_reference = None
                if not implicit_advection:
                    first_mass = ramp.at(left + dt / 4.0)[0] * dt / 2.0
                    second_mass = ramp.at(left + 3.0 * dt / 4.0)[0] * dt / 2.0
            step_film_flow = None
            if film_flow_state is not None:
                center = step_stage.mass_flow_kg_s
                first = center if ramp is None else ramp.at(left)[0]
                last = center if ramp is None else ramp.at(left + dt)[0]
                step_film_flow = _first_order_response_step(film_flow_state, first, center, dt / 2.0, film_time)
                film_flow_state = _first_order_response_step(film_flow_state, first, last, dt, film_time)
            remap_energy = 0.0
            outgoing: list[_OutletParcel] | None = [] if advected_outlet else None
            if not implicit_advection:
                _, remap_energy = _advect_water(
                    np, grid, isobar, temperature, inlet_enthalpy, first_mass,
                    outgoing=outgoing if outlet_transport is not None else None, superbee=superbee,
                )
            dispersion_links = constant_links
            if taylor_dispersion:
                applied_diffusivity = taylor_for_step(temperature, step_stage.mass_flow_kg_s)
                dispersion_links = _axial_dispersion_links(np, grid, applied_diffusivity)
            stored_heater = 0.0
            stored_separator = 0.0
            stored_insulation = 0.0
            if assembly is None:
                temperature, h, conductivity, flowing, ambient_loss, enthalpies = _step_mean(
                    np, solve_banded, grid, isobar, temperature, step_stage, dt, heating, outside, ambient,
                    implicit_advection=implicit_advection, film_mass_flow_kg_s=step_film_flow,
                    axial_dispersion_links=dispersion_links,
                )
                if directional:
                    # Carry an independent baseline while the bottom is heated. The
                    # additional mixing never feeds back into its own onset criterion.
                    prior_reference = modes if reference_modes is None else reference_modes
                    reference_modes = _step_modes(
                        np, solve_banded, grid, prior_reference, h, conductivity, dt, outside, base_mixing, flux_modes,
                    )
                    mix, screen = _directional_mixing(
                        np, grid, isobar, step_stage, temperature, reference_modes, h, conductivity, base_mixing, bottom_weights,
                    )
                    if prior_reference is modes and not np.any(mix > base_mixing):
                        modes = reference_modes
                    else:
                        modes = _step_modes(np, solve_banded, grid, modes, h, conductivity, dt, outside, mix, flux_modes)
                else:
                    modes = _step_modes(np, solve_banded, grid, modes, h, conductivity, dt, outside, mix, flux_modes)
            else:
                electrical_step = None
                if directional:
                    ref_water, ref_modes, ref_heaters, ref_separators, ref_insulation = electrical_reference or (
                        temperature, modes, heater_temperatures, separator_temperatures, insulation_temperatures,
                    )
                    shared_reference = ref_water is temperature
                    if not implicit_advection and not shared_reference:
                        _advect_water(np, grid, isobar, ref_water, inlet_enthalpy, first_mass, superbee=superbee)
                    reference_links = dispersion_links
                    if taylor_dispersion and not shared_reference:
                        reference_diffusivity = taylor_for_step(ref_water, step_stage.mass_flow_kg_s)
                        reference_links = _axial_dispersion_links(np, grid, reference_diffusivity)
                    candidate = _step_electrical(
                        np, solve_banded, grid, geometry, isobar, ref_water, ref_modes, ref_heaters, step_stage,
                        dt, outside, ambient, 0.0, assembly, cell_powers, previous_separators=ref_separators,
                        previous_insulation=ref_insulation,
                        implicit_advection=implicit_advection, film_mass_flow_kg_s=step_film_flow,
                        axial_dispersion_links=reference_links,
                    )
                    (ref_water, ref_modes, ref_h, ref_conductivity, ref_heaters, ref_contact, *_,
                     ref_enthalpies, ref_separators, ref_insulation, _ref_exterior_surface) = candidate
                    mask = _electrical_bottom_flux_mask(np, grid, assembly, ref_contact)
                    mix, screen = _directional_mixing(
                        np, grid, isobar, step_stage, ref_water, ref_modes, ref_h, ref_conductivity, 0.0, bottom_weights,
                        eligible_cells=mask,
                    )
                    if shared_reference and not np.any(mix > 0.0):
                        electrical_step = candidate
                    elif not implicit_advection:
                        _advect_water(
                            np, grid, isobar, ref_water, inlet_enthalpy, second_mass, ref_enthalpies, superbee=superbee,
                        )
                    electrical_reference = (ref_water, ref_modes, ref_heaters, ref_separators, ref_insulation)
                if electrical_step is None:
                    electrical_step = _step_electrical(
                        np, solve_banded, grid, geometry, isobar, temperature, modes, heater_temperatures, step_stage,
                        dt, outside, ambient, mix, assembly, cell_powers, previous_separators=separator_temperatures,
                        previous_insulation=insulation_temperatures,
                        implicit_advection=implicit_advection, film_mass_flow_kg_s=step_film_flow,
                        axial_dispersion_links=dispersion_links,
                    )
                (temperature, modes, h, conductivity, heater_temperatures, contact_powers,
                 flowing, ambient_loss, heater_loss, enthalpies, separator_temperatures, insulation_temperatures,
                 surface_temperatures) = electrical_step
                stored_heater = assembly.heat_capacity * float(np.sum(heater_weights * (heater_temperatures - initial_heater)))
                if separator_temperatures is not None:
                    stored_separator = assembly.separator_cell_capacity * float(np.sum(
                        separator_weights[..., None] * (separator_temperatures - initial_separator),
                    ))
                if assembly.insulation is not None:
                    stored_insulation = float(assembly.insulation.capacities @ np.sum(
                        insulation_temperatures - initial_insulation, axis=1,
                    ))
                contact_energy += dt * float(np.sum(contact_powers))
                heater_ambient_energy += dt * heater_loss
                ambient_loss += heater_loss
            if not implicit_advection:
                enthalpies, remapped_out = _advect_water(
                    np, grid, isobar, temperature, inlet_enthalpy, second_mass, enthalpies,
                    outgoing=outgoing, superbee=superbee,
                )
                remap_energy += remapped_out
            outlet_temperature = (isobar.temperature_at_enthalpy(outgoing[-1].end_enthalpy_j_kg) if outgoing
                                  else float(temperature[grid.bulk_nodes[-1]]))
            if outlet_transport is not None:
                mixed_enthalpy = (outlet_transport.advance_parcels(outgoing) if outgoing
                                  else outlet_transport.advance(step_stage.mass_flow_kg_s * dt, float(enthalpies[-1])))
                mixed_outlet = isobar.temperature_at_enthalpy(mixed_enthalpy)
            elif outlet_mixer is not None:
                assert _sensor_run is not None
                moved_mass = step_stage.mass_flow_kg_s * dt if implicit_advection else first_mass + second_mass
                # Transfer the same integrated enthalpy leaving the nickel energy balance.
                mixed_inlet_h = inlet_enthalpy + (dt * flowing + remap_energy) / moved_mass
                mixed_outlet = isobar.temperature_at_enthalpy(outlet_mixer.advance(dt, moved_mass, mixed_inlet_h))
                _sensor_run.mixer_largest_energy_residual_j = outlet_mixer.largest_residual_j
            for probe in temperature_probes.values():
                if probe.probe.exterior_projection is not None:
                    assert surface_temperatures is not None
                    signal = probe.probe.exterior_projection.read(surface_temperatures)
                elif probe.read is not None:
                    signal = probe.read(temperature, modes, heater_temperatures)
                else:
                    signal = mixed_outlet if probe.probe.field == _MIXED_OUTLET_FIELD else outlet_temperature
                probe.advance(dt, signal)
            if _pressure_run is not None:
                end_stage = stage if ramp is None else replace(stage, mass_flow_kg_s=ramp.at(time + (j + 1) * dt)[0])
                # The pressure derivative belongs to this interval. At an
                # event the next interval starts with its right-hand input.
                end_pressure, end_straight_loss = pressure_inputs(end_stage, flow_derivative)
                probe_steps: tuple[_TapPressureSubstep, ...] = ()
                if upstream_tap_times:
                    right = events[i + 1] if j + 1 == steps else time + (j + 1) * dt
                    probe_steps = tuple(_tap_pressure_substeps(pressure_cuts, upstream_tap_times, upstream_tap_trace, left, right, dt))
                for name, pressure_filter in pressure_filters.items():
                    initial_dp, final_dp = prev_pressure[name], end_pressure[name]
                    if isinstance(pressure_filter, _ImpulseLinePairPressure):
                        # Tap timestamps refine only the instrument. The modeled
                        # differential still interpolates across the thermal step.
                        for step in probe_steps:
                            fraction = step.start_fraction
                            substep_dp = (1.0 - fraction) * initial_dp + fraction * final_dp
                            if step.time_s in paired_times:
                                straight_loss = (1.0 - fraction) * prev_straight_loss + fraction * end_straight_loss
                                _pressure_run.record_pair(name, step.time_s, substep_dp, pressure_filter.value, straight_loss)
                            end_dp = (1.0 - step.end_fraction) * initial_dp + step.end_fraction * final_dp
                            pressure_filter.advance(substep_dp, end_dp, step.duration_s, step.upstream_pa)
                    else:
                        pressure_filter.advance(initial_dp, final_dp, dt)
                prev_pressure = end_pressure
                prev_straight_loss = end_straight_loss
            heater_j += dt * applied_power
            flow_j += dt * flowing + remap_energy
            ambient_j += dt * ambient_loss
            stored_fluid = float(grid.mass @ (enthalpies - initial_h))
            stored_wall = float(np.sum(grid.capacity * (temperature[grid.wall_nodes] - initial_wall)))
            residual = heater_j - flow_j - ambient_j - stored_fluid - stored_wall - stored_heater - stored_separator - stored_insulation
            maximum_residual = max(maximum_residual, abs(residual))
    initial_fluid_mass = initial_properties.density_kg_m3 * pi * (grid.diameter / 2.0)**2 * geometry.nickel_length_m
    conductances = None if assembly is None else tuple(value * heater_cell_count for value in assembly.contact_conductances)
    shared_conductance = None if conductances is None or len(set(conductances)) != 1 else conductances[0]
    return KITTransientRun(geometry, tuple(frames), sum(step_counts), maximum_residual,
                           initial_fluid_mass / initial_flow, float(np.sum(grid.capacity)),
                           heater_geometry, assembly.heat_capacity * heater_cell_count if assembly is not None else None,
                           shared_conductance, advection_scheme, mixing_model, mass_flow_interpolation, specified_mixing,
                           conductances, electrical_heater.separator_conductance_w_k if electrical_heater is not None else None,
                           electrical_heater.separator_heat_capacity_j_k if electrical_heater is not None else None,
                           film_time, pressure_friction_model, nickel_absolute_roughness_m, nickel_wall_profile,
                           outlet_temperature_model, axial_dispersion_model, diffusivity, unheated_coefficients,
                           electrical_heater.axial_conductance_w_k if electrical_heater is not None else 0.0,
                           initial_temperature_profiles,
                           cells_per_piece if electrical_heater is not None else None,
                           electrical_heater.aluminum_conductivity_w_m_k if electrical_heater is not None and cells_per_piece > 1 else None,
                           assembly.axial_cell_centers_m if assembly is not None and cells_per_piece > 1 else None,
                           electrical_heater.exterior if electrical_heater is not None else None, heater_thermocouples,
                           assembly.radial_resistance if assembly is not None else None,
                           assembly.radial_storage if assembly is not None else None)
