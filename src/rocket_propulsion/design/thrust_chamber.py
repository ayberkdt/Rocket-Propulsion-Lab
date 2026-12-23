"""Propellant flow, throat and chamber of an engine with a stated thrust.

This is the first step of a thrust-chamber design. It turns a thrust and an ideal
performance into the numbers that the injector and the chamber share, so that
none of them has to be entered twice. With the ideal characteristic velocity
``c*`` and vacuum specific impulse ``I`` of the propellant at the chosen pressure,
mixture ratio ``r`` and nozzle, and the efficiencies of combustion and nozzle
[1]_::

    I_d = eta_c eta_n I,          mdot = F / (g0 I_d)
    A_t = mdot eta_c c* / p_c
    mdot_ox = mdot r/(1 + r),     mdot_f = mdot/(1 + r)

The chamber follows from the throat, ``L*``, the contraction ratio and the
convergent half-angle as in :mod:`.chamber_geometry`.

``eta_c`` compares ``c*`` with its ideal value and ``eta_n`` the thrust coefficient
with that of the ideal nozzle. ``p_c`` is the stagnation pressure at the nozzle
entrance. Film cooling, turbine exhaust and other flows that bypass the chamber
are not part of ``mdot``. No input has a default.

References
----------
.. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
       Elements", 9th ed., Wiley, 2017.
"""

from __future__ import annotations

from dataclasses import dataclass

from rocket_propulsion.core.constants import STANDARD_GRAVITY_M_S2
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.metadata import ModelMetadata, ValidityRange, WarningMessage
from rocket_propulsion.core.validation import numeric_range_guard

from ._checks import positive
from .chamber_geometry import ChamberGeometry, size_cylindrical_conical_chamber

__all__ = ["THRUST_CHAMBER_METADATA", "ThrustChamber", "size_thrust_chamber"]

THRUST_CHAMBER_METADATA = ModelMetadata(
    model="thrust chamber from thrust, mixture and ideal performance",
    version="1.0",
    assumptions=(
        "Steady flow; all propellant enters the chamber and leaves through the throat",
        "Combustion and nozzle efficiencies are stated and multiply the ideal values",
        "Chamber pressure is the stagnation pressure at the nozzle entrance",
        "L* fixes a volume only; combustion completeness and stability are not implied",
    ),
    units={"thrust": "N", "mass_flow": "kg/s", "pressure": "Pa", "velocity": "m/s", "length": "m", "area": "m^2"},
    validity=(
        ValidityRange("characteristic_velocity_efficiency", 0.0, 1.0, "1", inclusive_minimum=False),
        ValidityRange("thrust_coefficient_efficiency", 0.0, 1.0, "1", inclusive_minimum=False),
        ValidityRange("contraction_ratio", 1.0, None, "1", inclusive_minimum=False),
    ),
    references=("SUTTON-BIBLARZ-2017", "ROCKETFORGE-2026"),
)


@dataclass(frozen=True, slots=True)
class ThrustChamber:
    """Flows, throat and chamber of one engine [1]_.

    Attributes
    ----------
    vacuum_thrust_n, vacuum_specific_impulse_s, characteristic_velocity_m_s : float
        Delivered values, with both efficiencies.
    mass_flow_kg_s, oxidizer_flow_kg_s, fuel_flow_kg_s : float
    geometry : ChamberGeometry
        Throat, cylinder and convergent.
    warnings : tuple of WarningMessage

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
           Elements", 9th ed., Wiley, 2017.
    """

    vacuum_thrust_n: float
    vacuum_specific_impulse_s: float
    characteristic_velocity_m_s: float
    mass_flow_kg_s: float
    oxidizer_flow_kg_s: float
    fuel_flow_kg_s: float
    geometry: ChamberGeometry
    warnings: tuple[WarningMessage, ...]


def _efficiency(value: object, field: str) -> float:
    number = positive(value, field)
    if number > 1.0:
        raise DomainError(f"{field} must be at most 1.", field=field)
    return number


@numeric_range_guard("chamber_pressure_pa")
def size_thrust_chamber(
    *,
    chamber_pressure_pa: float,
    oxidizer_fuel_ratio: float,
    characteristic_velocity_m_s: float,
    vacuum_specific_impulse_s: float,
    characteristic_velocity_efficiency: float,
    thrust_coefficient_efficiency: float,
    contraction_ratio: float,
    characteristic_length_m: float,
    convergent_half_angle_deg: float,
    vacuum_thrust_n: float | None = None,
    mass_flow_kg_s: float | None = None,
) -> ThrustChamber:
    """Size the flows and the chamber for a vacuum thrust or a mass flow [1]_.

    Parameters
    ----------
    chamber_pressure_pa, oxidizer_fuel_ratio : float
    characteristic_velocity_m_s, vacuum_specific_impulse_s : float
        Ideal values at this pressure, mixture ratio and nozzle area ratio, for
        example from ``thermochemistry.solve_rocket_performance``.
    characteristic_velocity_efficiency, thrust_coefficient_efficiency : float
        Above 0 and at most 1.
    contraction_ratio, characteristic_length_m, convergent_half_angle_deg : float
        As for :func:`.size_cylindrical_conical_chamber`.
    vacuum_thrust_n, mass_flow_kg_s : float
        Exactly one of them.

    Returns
    -------
    ThrustChamber

    Raises
    ------
    InputError
        If not exactly one of thrust and mass flow is stated (code
        ``sizing_mode``).
    DomainError
        If a value is outside its domain, or the convergent does not fit into
        the volume of ``L*``.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
           Elements", 9th ed., Wiley, 2017.
    """
    pressure = positive(chamber_pressure_pa, "chamber_pressure_pa")
    ratio = positive(oxidizer_fuel_ratio, "oxidizer_fuel_ratio")
    combustion = _efficiency(characteristic_velocity_efficiency, "characteristic_velocity_efficiency")
    nozzle = _efficiency(thrust_coefficient_efficiency, "thrust_coefficient_efficiency")
    velocity = combustion * positive(characteristic_velocity_m_s, "characteristic_velocity_m_s")
    impulse = combustion * nozzle * positive(vacuum_specific_impulse_s, "vacuum_specific_impulse_s")
    if (vacuum_thrust_n is None) == (mass_flow_kg_s is None):
        raise InputError("State exactly one of vacuum_thrust_n and mass_flow_kg_s.", code="sizing_mode",
                         field="vacuum_thrust_n")
    flow = (positive(mass_flow_kg_s, "mass_flow_kg_s") if vacuum_thrust_n is None
            else positive(vacuum_thrust_n, "vacuum_thrust_n") / (STANDARD_GRAVITY_M_S2 * impulse))
    geometry = size_cylindrical_conical_chamber(
        throat_area_m2=flow * velocity / pressure, characteristic_length_m=characteristic_length_m,
        contraction_ratio=contraction_ratio, convergent_half_angle_deg=convergent_half_angle_deg)
    return ThrustChamber(
        vacuum_thrust_n=flow * STANDARD_GRAVITY_M_S2 * impulse, vacuum_specific_impulse_s=impulse,
        characteristic_velocity_m_s=velocity, mass_flow_kg_s=flow, oxidizer_flow_kg_s=flow * ratio / (1.0 + ratio),
        fuel_flow_kg_s=flow / (1.0 + ratio), geometry=geometry, warnings=geometry.warnings)
