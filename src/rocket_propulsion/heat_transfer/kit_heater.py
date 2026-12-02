"""Geometry and contact parameters for the KIT aluminum heater sectors."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import pi, radians

from rocket_propulsion.core.errors import InputError
from rocket_propulsion.core.validation import integer, real

from .kit_water_rig import KITGeometry

KIT_ALUMINUM_SOURCE = "https://www.hydro.com/globalassets/08-about-hydro/hydro-worldwide/austria/nenzing/alloy-data-sheets/hydro-en-aw-6082.pdf"
KIT_CONTACT_SOURCE = "https://www.hala-tec.com/wp-content/uploads/E_HALA_TEL-Z-SI.pdf"
KIT_ALUMINUM_CONDUCTIVITY_W_M_K = 172.0  # Hydro EN AW-6082 T6, room-temperature reference.
KIT_MAX_HEATER_CELLS_PER_PIECE = 8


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
