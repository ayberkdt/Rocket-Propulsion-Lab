"""Geometry and contact parameters for the KIT aluminum heater sectors."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from math import exp, isfinite, log, log1p, pi, radians
from typing import Any

from rocket_propulsion.core.constants import (
    AIR_SPECIFIC_GAS_CONSTANT_J_KG_K,
    STANDARD_GRAVITY_M_S2,
    STEFAN_BOLTZMANN_W_M2_K4,
    USSA1976_SEA_LEVEL_PRESSURE_PA,
)
from rocket_propulsion.core.errors import InputError
from rocket_propulsion.core.validation import integer, real
from rocket_propulsion.heat_transfer.conduction import SurfaceConvection
from rocket_propulsion.thermochemistry.transport import sutherland_viscosity

from .rig import KITGeometry

KIT_ALUMINUM_SOURCE = "https://www.hydro.com/globalassets/08-about-hydro/hydro-worldwide/austria/nenzing/alloy-data-sheets/hydro-en-aw-6082.pdf"
KIT_CONTACT_SOURCE = "https://www.hala-tec.com/wp-content/uploads/E_HALA_TEL-Z-SI.pdf"
KIT_ALUMINUM_CONDUCTIVITY_W_M_K = 172.0  # Hydro EN AW-6082 T6, room-temperature reference.
KIT_MAX_HEATER_CELLS_PER_PIECE = 8
KIT_HEATER_THERMOCOUPLE_BORES = ("b", "e")


@dataclass(frozen=True, slots=True)
class KITHeaterGeometry:
    piece_length_m: float
    pieces_per_sector: int
    bore_diameter_m: float
    outer_diameter_m: float
    sector_span_degrees: float
    longitudinal_slots: int
    slot_width_m: float
    slot_depth_m: float
    aluminum_body_cross_section_m2: float
    estimated_aluminum_mass_per_sector_kg: float
    estimated_heat_capacity_per_sector_j_k: float
    nominal_contact_area_per_sector_m2: float
    thermocouple_offsets_from_datum_m: tuple[float, float] = (0.320, 0.640)


@dataclass(frozen=True, slots=True)
class KITHeaterThermocouplePosition:
    piece: int
    bore: str
    from_nickel_inlet_m: float
    radius_from_axis_m: float | None = None


@dataclass(frozen=True, slots=True)
class KITHeaterExteriorProbe:
    """A sensor on the exposed aluminum or outer insulation of one heater piece."""

    piece: int
    sector: int
    from_piece_upstream_face_m: float

    def __post_init__(self) -> None:
        prefix = "heater_exterior_probes"
        piece = integer(self.piece, f"{prefix}.piece")
        sector = integer(self.sector, f"{prefix}.sector")
        offset = real(self.from_piece_upstream_face_m, f"{prefix}.from_piece_upstream_face_m")
        if not 1 <= piece <= 2 or not 1 <= sector <= 6 or offset < 0.0:
            raise InputError("Use piece 1–2, sector 1–6 and a nonnegative axial offset.", field=prefix)
        object.__setattr__(self, "piece", piece)
        object.__setattr__(self, "sector", sector)
        object.__setattr__(self, "from_piece_upstream_face_m", offset)

    def _projection(self, drawn: KITHeaterGeometry, cells_per_piece: int) -> _HeaterExteriorProbeProjection:
        if self.from_piece_upstream_face_m > drawn.piece_length_m:
            raise InputError("An exterior probe must lie on its selected heater piece.", field="heater_exterior_probes")
        index = min(cells_per_piece - 1.0, max(0.0, self.from_piece_upstream_face_m / drawn.piece_length_m * cells_per_piece - 0.5))
        lower = int(index)
        start = (self.piece - 1) * cells_per_piece
        return _HeaterExteriorProbeProjection(
            start + lower, start + min(lower + 1, cells_per_piece - 1), self.sector - 1, index - lower,
        )


@dataclass(frozen=True, slots=True)
class _HeaterExteriorProbeProjection:
    lower_cell: int
    upper_cell: int
    sector: int
    fraction: float

    def read(self, surface: Sequence[Sequence[float]]) -> float:
        lower = surface[self.lower_cell][self.sector]
        upper = surface[self.upper_cell][self.sector]
        return float(lower + self.fraction * (upper - lower))


@dataclass(frozen=True, slots=True)
class KITHeaterRadialResistance:
    """Aluminum resistance of one axial cell and one circumferential sector."""

    source_radius_m: float
    to_bore_k_w: float
    to_outer_surface_k_w: float
    conductivity_w_m_k: float


@dataclass(frozen=True, slots=True)
class KITHeaterRadialStorage:
    """Two radial aluminum control volumes divided at the groove roots."""

    interface_radius_m: float
    inner_center_radius_m: float
    inner_capacity_fraction: float
    inner_side_area_fraction: float
    inner_to_bore_k_w: float
    between_layers_w_k: float


def kit_heater_geometry(rig: KITGeometry) -> KITHeaterGeometry:
    """Estimate grooved aluminum volume from the machined profile in Fig. E.7."""
    length, pieces = 0.755, 2
    bore, outside, span = 0.020, 0.090, 60.0
    nickel_outer_radius = rig.inner_diameter_m / 2.0 + rig.wall_thickness_m
    if nickel_outer_radius > bore / 2.0 + 1e-15:
        raise InputError("The measured nickel outer diameter exceeds the drawn heater bore.",
                         field="outer_diameter_m")
    slots, width, depth = 6, 0.004175, 0.00505
    gross = radians(span) * (outside**2 - bore**2) / 8.0
    slot_area = width * (depth - width / 2.0) + pi * width**2 / 8.0
    cross_section = gross - slots * slot_area
    mass = 2710.0 * cross_section * length * pieces
    contact = nickel_outer_radius * radians(span - rig.nominal_heater_gap_degrees) * rig.effective_heated_length_m
    return KITHeaterGeometry(length, pieces, bore, outside, span, slots, width, depth, cross_section, mass,
                             mass * 897.0, contact)


def _heater_radial_resistance(
    drawn: KITHeaterGeometry, cells_per_piece: int, conductivity_w_m_k: float,
) -> KITHeaterRadialResistance:
    inner = drawn.bore_diameter_m / 2.0
    outer = drawn.outer_diameter_m / 2.0
    angle = radians(drawn.sector_span_degrees)
    slot_radius = drawn.slot_width_m / 2.0
    straight_depth = drawn.slot_depth_m - slot_radius
    rectangle = drawn.slot_width_m * straight_depth
    semicircle = pi * slot_radius**2 / 2.0
    center_depth = (rectangle * straight_depth / 2.0
                    + semicircle * (straight_depth + 4.0 * slot_radius / (3.0 * pi))) / (rectangle + semicircle)
    root_radius = outer - drawn.slot_depth_m
    source = outer - center_depth
    grooved_band_area = angle * (outer**2 - root_radius**2) / 2.0
    metal_fraction = 1.0 - drawn.longitudinal_slots * (rectangle + semicircle) / grooved_band_area
    length = drawn.piece_length_m / cells_per_piece
    scale = angle * length * conductivity_w_m_k
    if not isfinite(scale) or scale <= 0.0:
        raise InputError("Radial aluminum conductance must be representable.", field="heater_aluminum_conductivity_w_m_k")
    bore = (log(root_radius / inner) + log(source / root_radius) / metal_fraction) / scale
    exterior = log(outer / source) / (metal_fraction * scale)
    if any(not isfinite(value) or value <= 0.0 for value in (bore, exterior)):
        raise InputError("Radial aluminum resistance must be representable.", field="heater_aluminum_conductivity_w_m_k")
    return KITHeaterRadialResistance(source, bore, exterior, conductivity_w_m_k)


def _heater_radial_storage(
    drawn: KITHeaterGeometry, cells_per_piece: int, resistance: KITHeaterRadialResistance,
) -> KITHeaterRadialStorage:
    bore, outside = drawn.bore_diameter_m / 2.0, drawn.outer_diameter_m / 2.0
    root = outside - drawn.slot_depth_m
    # Volume-average the logarithmic steady temperature in the solid inner annulus.
    inner_center = exp((root**2 * log(root) - bore**2 * log(bore)) / (root**2 - bore**2) - 0.5)
    angle = radians(drawn.sector_span_degrees)
    scale = angle * drawn.piece_length_m / cells_per_piece * resistance.conductivity_w_m_k
    bore_resistance = log(inner_center / bore) / scale
    conductance = 1.0 / (resistance.to_bore_k_w - bore_resistance)
    if not isfinite(conductance) or conductance <= 0.0:
        raise InputError("Heater layer conductance must be representable.", field="heater_aluminum_conductivity_w_m_k")
    return KITHeaterRadialStorage(
        root, inner_center, angle * (root**2 - bore**2) / (2.0 * drawn.aluminum_body_cross_section_m2),
        (root - bore) / (outside - bore), bore_resistance, conductance,
    )


@dataclass(frozen=True, slots=True)
class KITHeaterExterior:
    """Geometry-based convection, radiation and optional radial insulation."""

    heat_transfer_coefficient_w_m2_k: float = 0.0
    emissivity: float = 0.0
    surroundings_temperature_k: float | None = None
    insulation_thickness_m: float = 0.0
    insulation_conductivity_w_m_k: float | None = None
    insulation_volumetric_heat_capacity_j_m3_k: float | None = None
    insulation_radial_cells: int = 4
    convection_model: str = "fixed"
    ambient_air_pressure_pa: float | None = None

    def __post_init__(self) -> None:
        h = real(self.heat_transfer_coefficient_w_m2_k, "heater_exterior.heat_transfer_coefficient_w_m2_k")
        emissivity = real(self.emissivity, "heater_exterior.emissivity")
        surroundings = self.surroundings_temperature_k
        if surroundings is not None:
            surroundings = real(surroundings, "heater_exterior.surroundings_temperature_k")
        thickness = real(self.insulation_thickness_m, "heater_exterior.insulation_thickness_m")
        conductivity = self.insulation_conductivity_w_m_k
        if conductivity is not None:
            conductivity = real(conductivity, "heater_exterior.insulation_conductivity_w_m_k")
        model = self.convection_model
        if model not in ("fixed", "still_air_horizontal_cylinder"):
            raise InputError("Select fixed or still_air_horizontal_cylinder.", field="heater_exterior.convection_model")
        if h < 0.0 or not 0.0 <= emissivity <= 1.0 or (model == "fixed" and h == emissivity == 0.0):
            raise InputError("Supply nonnegative convection and emissivity in [0, 1], with at least one active.",
                             field="heater_exterior")
        if model != "fixed" and h > 0.0:
            raise InputError("Select a fixed film coefficient or the still-air model.", field="heater_exterior.convection_model")
        pressure = self.ambient_air_pressure_pa
        if pressure is not None:
            pressure = real(pressure, "heater_exterior.ambient_air_pressure_pa")
            if pressure <= 0.0 or model == "fixed":
                raise InputError("Supply positive dry-air pressure with the still-air model.",
                                 field="heater_exterior.ambient_air_pressure_pa")
        if surroundings is not None and surroundings <= 0.0:
            raise InputError("Radiating surroundings temperature must be positive.", field="heater_exterior.surroundings_temperature_k")
        if thickness < 0.0 or ((thickness > 0.0) != (conductivity is not None)) or (conductivity is not None and conductivity <= 0.0):
            raise InputError("Supply positive insulation thickness and conductivity together, or omit both.",
                             field="heater_exterior")
        capacity_field = "heater_exterior.insulation_volumetric_heat_capacity_j_m3_k"
        capacity = self.insulation_volumetric_heat_capacity_j_m3_k
        if capacity is not None:
            capacity = real(capacity, capacity_field)
            if thickness <= 0.0 or capacity <= 0.0:
                raise InputError("Supply a positive volumetric heat capacity for installed insulation.", field=capacity_field)
        cells_field = "heater_exterior.insulation_radial_cells"
        cells = integer(self.insulation_radial_cells, cells_field)
        if not 1 <= cells <= 32:
            raise InputError("Use 1–32 insulation radial cells.", field=cells_field)
        object.__setattr__(self, "heat_transfer_coefficient_w_m2_k", h)
        object.__setattr__(self, "emissivity", emissivity)
        object.__setattr__(self, "surroundings_temperature_k", surroundings)
        object.__setattr__(self, "insulation_thickness_m", thickness)
        object.__setattr__(self, "insulation_conductivity_w_m_k", conductivity)
        object.__setattr__(self, "insulation_volumetric_heat_capacity_j_m3_k", capacity)
        object.__setattr__(self, "insulation_radial_cells", cells)
        object.__setattr__(self, "ambient_air_pressure_pa", pressure)


@dataclass(frozen=True, slots=True)
class _StillAirCylinder:
    diameter_m: float
    air_temperature_k: float
    air_pressure_pa: float

    def coefficient(self, mean_surface_k: float) -> float:
        """Circumference-averaged Churchill–Chu film coefficient, Eq. (10)."""
        film = 0.5 * (mean_surface_k + self.air_temperature_k)
        density = self.air_pressure_pa / (AIR_SPECIFIC_GAS_CONSTANT_J_KG_K * film)
        viscosity = sutherland_viscosity(film)
        # U.S. Standard Atmosphere 1976, Eq. (53) with its published erratum.
        conductivity = 2.64638e-3 * film**1.5 / (film + 245.4 * 10.0**(-12.0 / film))
        cp = 3.5 * AIR_SPECIFIC_GAS_CONSTANT_J_KG_K
        prandtl = cp * viscosity / conductivity
        kinematic = viscosity / density
        rayleigh = (
            (STANDARD_GRAVITY_M_S2 * abs(mean_surface_k - self.air_temperature_k) / film)
            * self.diameter_m**3 * prandtl / kinematic**2
        )
        factor = 1.0 + (0.559 / prandtl)**(9.0 / 16.0)
        nusselt = (0.60 + 0.387 * rayleigh**(1.0 / 6.0) / factor**(8.0 / 27.0))**2
        return nusselt * conductivity / self.diameter_m


@dataclass(frozen=True, slots=True)
class _HeaterExteriorBoundary:
    surface_area_m2: float
    solid_conductance_w_k: float | None
    boundary: SurfaceConvection
    root: Callable[..., float]
    still_air: _StillAirCylinder | None = None

    def with_temperatures(self, air_k: float, radiant_k: float) -> _HeaterExteriorBoundary:
        boundary = replace(self.boundary, fluid_temperature_k=air_k, surroundings_temperature_k=radiant_k)
        still_air = None if self.still_air is None else replace(self.still_air, air_temperature_k=air_k)
        return replace(self, boundary=boundary, still_air=still_air)

    def evaluate(self, heater_temperature_k: float) -> tuple[float, float, float]:
        """Return the outward watts, derivative with body temperature and outside surface temperature."""
        surface = heater_temperature_k
        boundary = self.boundary
        area = self.surface_area_m2
        solid = self.solid_conductance_w_k
        if solid is not None:
            air = boundary.fluid_temperature_k
            radiant = boundary.radiating_temperature_k
            if boundary.emissivity == 0.0:
                convection = area * boundary.heat_transfer_coefficient_w_m2_k
                surface += (air - surface) * (convection / (solid + convection))
            else:
                def balance(temperature: float) -> float:
                    return solid * (heater_temperature_k - temperature) + area * boundary.flux_into_wall(temperature)

                low, high = min(surface, air, radiant), max(surface, air, radiant)
                surface = self.root(balance, low, high, xtol=1e-12) if low < high else low
        loss = -area * boundary.flux_into_wall(surface)
        slope = -area * boundary.flux_derivative(surface)
        if solid is not None:
            slope /= 1.0 + slope / solid
        return loss, slope, surface

    def evaluate_cells(self, np: Any, heater: Any) -> tuple[Any, Any, Any]:
        if self.still_air is None:
            loss, slope, surface = np.asarray([self.evaluate(float(t)) for t in heater]).T
            return loss, slope, surface

        # The correlation gives the mean of a horizontal cylinder. Use one
        # coefficient per axial ring and resolve each sector's energy balance.
        air = self.boundary.fluid_temperature_k
        radiant = self.boundary.radiating_temperature_k
        still_air = self.still_air

        def at_mean(ring: Any, mean: float) -> Any:
            coefficient = still_air.coefficient(mean)
            boundary = replace(self.boundary, heat_transfer_coefficient_w_m2_k=coefficient)
            closure = replace(self, boundary=boundary)
            return np.asarray([closure.evaluate(float(t)) for t in ring])

        rings = []
        for ring in heater.reshape(-1, 6):
            if self.solid_conductance_w_k is None:
                mean = float(ring.mean())
            else:
                def balance(mean: float, ring: Any = ring) -> float:
                    return mean - float(at_mean(ring, mean)[:, 2].mean())

                low, high = min(float(ring.min()), air, radiant), max(float(ring.max()), air, radiant)
                mean = self.root(balance, low, high, xtol=1e-12) if low < high else low
            rings.append(at_mean(ring, mean))
        loss, slope, surface = np.concatenate(rings, axis=0).T
        # The solid solve uses the fixed-film slopes for its quasi-Newton
        # updates. The residual always recomputes the film at the new skin.
        return loss, slope, surface

    def film_coefficients(self, np: Any, surface: Any) -> Any:
        if self.still_air is None:
            return np.full(surface.size // 6, self.boundary.heat_transfer_coefficient_w_m2_k)
        return np.asarray([self.still_air.coefficient(float(t)) for t in surface.reshape(-1, 6).mean(axis=1)])

    def heat_loss_at_surface(self, np: Any, surface: Any) -> Any:
        flat = surface.ravel()
        if self.still_air is None:
            return -self.surface_area_m2 * np.asarray([self.boundary.flux_into_wall(float(t)) for t in flat])
        skin = surface.reshape(-1, 6)
        film = self.film_coefficients(np, flat)
        air = self.boundary.fluid_temperature_k
        radiant = self.boundary.radiating_temperature_k
        flux = film[:, None] * (skin - air) + self.boundary.emissivity * STEFAN_BOLTZMANN_W_M2_K4 * (skin**4 - radiant**4)
        return self.surface_area_m2 * flux.ravel()


def _cylindrical_insulation_grid(
    np: Any, radius: float, thickness: float, angle_length: float, conductivity: float,
    volumetric_capacity: float, cells: int,
) -> tuple[Any, Any]:
    """Return shell heat capacities and the conductances between boundary and center radii."""
    faces = np.linspace(radius, radius + thickness, cells + 1)
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        areas = np.diff(faces) * (faces[1:] + faces[:-1])
        centers = np.sqrt(faces[:-1] ** 2 + 0.5 * areas)
        nodes = np.r_[faces[0], centers, faces[-1]]
        links = (angle_length * conductivity) / np.log1p(np.diff(nodes) / nodes[:-1])
        capacities = (0.5 * angle_length * volumetric_capacity) * areas
    if not (np.all(np.isfinite(links) & (links > 0.0)) and np.all(np.isfinite(capacities) & (capacities > 0.0))):
        raise InputError("Insulation thermal rates must be representable.", field="heater_exterior")
    return capacities, links


@dataclass(frozen=True, slots=True)
class _HeaterInsulation:
    capacities: Any
    links: Any
    exterior: _HeaterExteriorBoundary

    def initial_temperatures(self, np: Any, loss: Any, surface: Any) -> Any:
        resistance_from_centers = np.cumsum(1.0 / self.links[:0:-1])[::-1]
        return surface + resistance_from_centers[:, None] * loss

    def step(self, np: Any, previous: Any, dt: float) -> _HeaterInsulationStep:
        with np.errstate(over="ignore"):
            rates = self.capacities / dt
            neighbors = self.links[1:-1]
            diagonal = self.links[:-1] + self.links[1:] + rates
            history = rates[:, None] * previous
        if not np.all(np.isfinite(diagonal)) or not np.all(np.isfinite(history)):
            raise InputError("Insulation thermal rates must be representable for the time step.", field="time_step_s")
        matrix = np.diag(diagonal) - np.diag(neighbors, 1) - np.diag(neighbors, -1)
        boundary_loads = np.zeros((len(rates), 2))
        boundary_loads[0, 0] = self.links[0]
        boundary_loads[-1, 1] = self.links[-1]
        response = np.linalg.solve(matrix, np.column_stack((boundary_loads, history)))
        heater_gain, surface_gain, history_gain = response[:, :1], response[:, 1:2], response[:, 2:]
        # The eliminated jacket presents a linear conductive link to its nonlinear outside surface.
        transmission = 1.0 - float(surface_gain[-1, 0])
        exterior = replace(self.exterior, solid_conductance_w_k=self.links[-1] * transmission)
        return _HeaterInsulationStep(heater_gain, surface_gain, history_gain, transmission, exterior, self.links[0])


@dataclass(frozen=True, slots=True)
class _HeaterInsulationStep:
    heater_gain: Any
    surface_gain: Any
    history: Any
    transmission: float
    exterior: _HeaterExteriorBoundary
    heater_link: float

    def evaluate(self, np: Any, heater: Any) -> tuple[Any, Any, Any]:
        effective_gain = float(self.heater_gain[-1, 0]) / self.transmission
        equivalent = effective_gain * heater + self.history[-1] / self.transmission
        _, outer_slope, surface = self.exterior.evaluate_cells(np, equivalent)
        surface_derivative = effective_gain * (1.0 - outer_slope / self.exterior.solid_conductance_w_k)
        gradient = 1.0 - float(self.heater_gain[0, 0]) - float(self.surface_gain[0, 0]) * surface_derivative
        inward = self.heater_link * (heater - self.temperatures(heater, surface)[0])
        return inward, self.heater_link * gradient, surface

    def temperatures(self, heater: Any, surface: Any) -> Any:
        return self.history + self.heater_gain * heater + self.surface_gain * surface


def _heater_insulation(
    np: Any, exterior: KITHeaterExterior, drawn: KITHeaterGeometry, cells_per_piece: int,
    steady: _HeaterExteriorBoundary, aluminum_resistance_k_w: float,
) -> _HeaterInsulation:
    assert exterior.insulation_conductivity_w_m_k is not None
    assert exterior.insulation_volumetric_heat_capacity_j_m3_k is not None
    capacities, links = _cylindrical_insulation_grid(
        np, drawn.outer_diameter_m / 2.0, exterior.insulation_thickness_m,
        radians(drawn.sector_span_degrees) * drawn.piece_length_m / cells_per_piece,
        exterior.insulation_conductivity_w_m_k, exterior.insulation_volumetric_heat_capacity_j_m3_k,
        exterior.insulation_radial_cells,
    )
    if aluminum_resistance_k_w > 0.0:
        links[0] = 1.0 / (1.0 / links[0] + aluminum_resistance_k_w)
    outside = replace(steady, solid_conductance_w_k=links[-1])
    return _HeaterInsulation(capacities, links, outside)


def _heater_exterior_boundary(
    exterior: KITHeaterExterior, drawn: KITHeaterGeometry, cells_per_piece: int,
    ambient_temperature_k: float, root: Callable[..., float],
    aluminum_resistance_k_w: float = 0.0,
) -> _HeaterExteriorBoundary:
    radius = drawn.outer_diameter_m / 2.0
    angle = radians(drawn.sector_span_degrees)
    length = drawn.piece_length_m / cells_per_piece
    thickness = exterior.insulation_thickness_m
    area = angle * (radius + thickness) * length
    conductivity = exterior.insulation_conductivity_w_m_k
    conductance = None
    if conductivity is not None:
        radial_span = log1p(thickness / radius)
        if radial_span > 0.0:
            conductance = angle * length * conductivity / radial_span
        if conductance is None or not isfinite(conductance) or conductance <= 0.0:
            raise InputError("Insulation conductance must be representable.", field="heater_exterior")
    if aluminum_resistance_k_w > 0.0:
        resistance = aluminum_resistance_k_w if conductance is None else aluminum_resistance_k_w + 1.0 / conductance
        conductance = 1.0 / resistance
        if not isfinite(conductance) or conductance <= 0.0:
            raise InputError("The exterior radial conductance must be representable.", field="heater_exterior")
    if not isfinite(area) or not isfinite(area * exterior.heat_transfer_coefficient_w_m2_k):
        raise InputError("Exterior heat exchange area and conductance must be representable.", field="heater_exterior")
    still_air = None
    fixed_coefficient = exterior.heat_transfer_coefficient_w_m2_k
    if exterior.convection_model == "still_air_horizontal_cylinder":
        still_air = _StillAirCylinder(2.0 * (radius + thickness), ambient_temperature_k,
                                     exterior.ambient_air_pressure_pa or USSA1976_SEA_LEVEL_PRESSURE_PA)
        fixed_coefficient = still_air.coefficient(ambient_temperature_k)
    return _HeaterExteriorBoundary(
        area, conductance,
        SurfaceConvection(fixed_coefficient, ambient_temperature_k, exterior.emissivity, exterior.surroundings_temperature_k),
        root, still_air,
    )


@dataclass(frozen=True, slots=True)
class KITElectricalHeater:
    """Contact, exterior loss and thermal links for the drawn heaters."""

    contact_resistance_m2_k_w: float | None = None
    ambient_conductance_per_sector_w_k: float = 0.0
    capacity_per_sector_j_k: float | None = None
    contact_resistances_by_sector_m2_k_w: Sequence[float] | None = None
    separator_conductance_w_k: float = 0.0
    separator_heat_capacity_j_k: float = 0.0
    axial_conductance_w_k: float = 0.0
    axial_cells_per_piece: int = 1
    aluminum_conductivity_w_m_k: float = KIT_ALUMINUM_CONDUCTIVITY_W_M_K
    exterior: KITHeaterExterior | None = None
    thermocouple_datum_edges: Sequence[str] | None = None
    radial_model: str = "lumped"
    thermocouple_radii_m: Sequence[Sequence[float]] | None = None

    def __post_init__(self) -> None:
        resistance = self.contact_resistance_m2_k_w
        by_sector = self.contact_resistances_by_sector_m2_k_w
        if (resistance is None) == (by_sector is None):
            raise InputError("Specify one shared heater contact resistance or six sector contact resistances.",
                             field="electrical_heater")
        if resistance is not None:
            resistance = real(resistance, "contact_resistance_m2_k_w")
            if resistance <= 0.0:
                raise InputError("Heater contact resistance must be positive.", field="contact_resistance_m2_k_w")
        if by_sector is not None:
            field = "contact_resistances_by_sector_m2_k_w"
            if not isinstance(by_sector, Sequence) or isinstance(by_sector, (str, bytes)) or len(by_sector) != 6:
                raise InputError("Supply six area-specific contact resistances, ordered by sector angle.", field=field)
            by_sector = tuple(real(value, field) for value in by_sector)
            if any(value <= 0.0 for value in by_sector):
                raise InputError("Heater contact resistances must be positive.", field=field)
        ambient = real(self.ambient_conductance_per_sector_w_k, "ambient_conductance_per_sector_w_k")
        separator = real(self.separator_conductance_w_k, "separator_conductance_w_k")
        separator_capacity = real(self.separator_heat_capacity_j_k, "separator_heat_capacity_j_k")
        axial = real(self.axial_conductance_w_k, "axial_conductance_w_k")
        axial_cells = integer(self.axial_cells_per_piece, "axial_cells_per_piece")
        aluminum_k = real(self.aluminum_conductivity_w_m_k, "aluminum_conductivity_w_m_k")
        capacity = self.capacity_per_sector_j_k
        if capacity is not None:
            capacity = real(capacity, "capacity_per_sector_j_k")
        if ambient < 0.0 or (capacity is not None and capacity <= 0.0):
            raise InputError("Heater capacity must be positive and ambient conductance nonnegative.",
                             field="electrical_heater")
        if separator < 0.0:
            raise InputError("Heater separator conductance must be nonnegative.", field="separator_conductance_w_k")
        if separator_capacity < 0.0 or (separator_capacity > 0.0 and separator == 0.0):
            raise InputError("Use nonnegative separator capacity and positive conductance when storing heat.",
                             field="separator_heat_capacity_j_k")
        if axial < 0.0:
            raise InputError("Heater axial conductance must be nonnegative.", field="axial_conductance_w_k")
        if not 1 <= axial_cells <= KIT_MAX_HEATER_CELLS_PER_PIECE:
            raise InputError(f"Use 1 to {KIT_MAX_HEATER_CELLS_PER_PIECE} axial cells per heater piece.", field="axial_cells_per_piece")
        if aluminum_k <= 0.0:
            raise InputError("Aluminum thermal conductivity must be positive.", field="aluminum_conductivity_w_m_k")
        if self.radial_model not in ("lumped", "quasi_steady", "two_layer"):
            raise InputError("Select lumped, quasi_steady or two_layer heater radial conduction.", field="heater_radial_model")
        if self.exterior is not None and (not isinstance(self.exterior, KITHeaterExterior) or ambient != 0.0):
            raise InputError("Choose a KITHeaterExterior or a lumped heater ambient conductance.", field="heater_exterior")
        datum = self.thermocouple_datum_edges
        if datum is not None:
            if not isinstance(datum, Sequence) or len(datum) != 2 or any(end not in ("upstream", "downstream") for end in datum):
                raise InputError("Supply the upstream or downstream drawing datum for each of the two heater pieces.",
                                 field="heater_thermocouple_datum_edges")
            object.__setattr__(self, "thermocouple_datum_edges", tuple(datum))
        radii = self.thermocouple_radii_m
        if radii is not None:
            name = "heater_thermocouple_radii_m"
            if datum is None or self.radial_model != "two_layer":
                raise InputError("Heater thermocouple radii require both drawing datum edges and the two-layer heater.", field=name)
            if (not isinstance(radii, Sequence) or len(radii) != 2
                    or any(not isinstance(row, Sequence) or isinstance(row, (str, bytes)) or len(row) != 2 for row in radii)):
                raise InputError("Supply two rows of heater thermocouple radii, in piece order and B–B then E–E.", field=name)
            normalized = tuple(tuple(real(value, name) for value in row) for row in radii)
            if any(value <= 0.0 for row in normalized for value in row):
                raise InputError("Heater thermocouple radii must be positive.", field=name)
            object.__setattr__(self, "thermocouple_radii_m", normalized)
        object.__setattr__(self, "contact_resistance_m2_k_w", resistance)
        object.__setattr__(self, "contact_resistances_by_sector_m2_k_w", by_sector)
        object.__setattr__(self, "ambient_conductance_per_sector_w_k", ambient)
        object.__setattr__(self, "capacity_per_sector_j_k", capacity)
        object.__setattr__(self, "separator_conductance_w_k", separator)
        object.__setattr__(self, "separator_heat_capacity_j_k", separator_capacity)
        object.__setattr__(self, "axial_conductance_w_k", axial)
        object.__setattr__(self, "axial_cells_per_piece", axial_cells)
        object.__setattr__(self, "aluminum_conductivity_w_m_k", aluminum_k)

    @property
    def sector_contact_resistances_m2_k_w(self) -> tuple[float, ...]:
        if self.contact_resistance_m2_k_w is not None:
            return (self.contact_resistance_m2_k_w,) * 6
        assert self.contact_resistances_by_sector_m2_k_w is not None
        return tuple(self.contact_resistances_by_sector_m2_k_w)
