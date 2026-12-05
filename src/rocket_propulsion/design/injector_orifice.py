"""Injector orifice hydraulics for one propellant branch, with whole-hole rounding.

For an incompressible liquid through hydraulic orifices the injector flow
relations are [1]_ [2]_::

    Q    = Cd A sqrt(2 dp / rho)            (Eq. 8-1)
    mdot = Q rho = Cd A sqrt(2 rho dp)      (Eq. 8-2)
    v    = Q / A = Cd sqrt(2 dp / rho)      (Eq. 8-5)

``Cd`` is the discharge coefficient, ``rho`` the liquid density, ``A`` the
total geometric orifice area of the branch and ``dp`` the pressure drop
across the injector. Eq. 8-2 solved for the area that passes a required mass
flow is ``A = mdot / (Cd sqrt(2 rho dp))``.

The area is split into ``N`` equal round holes, ``A = N pi d^2 / 4``. When a
hole diameter is stated, the equivalent count is generally fractional. Built
with the next whole number of holes the area grows to ``A_whole``, and at the
same mass flow Eq. 8-2 gives a lower drop and Eq. 8-5 a lower velocity::

    dp_whole = dp (A / A_whole)^2,        v_whole = v (A / A_whole)

Both the exact and the whole-hole values are returned; neither replaces the
other. The whole-hole drop is the one a built injector has, and the value to
carry into a feed pressure closure
(:func:`rocket_propulsion.design.feed_network.close_feed_pressure`).

No input has a default. The discharge coefficient is not inferred from an
orifice type, and a value outside its domain is refused, never clamped. The
relations are hydraulic only: atomization, mixing, combustion efficiency and
stability are not computed or implied.

SI units: kg/s, kg/m^3, Pa, m, m^2, m^3/s, m/s.

References
----------
.. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
       Elements", 9th ed., Wiley, 2017, Sec. 8.1, Eqs. 8-1, 8-2 and 8-5. The
       equation numbers are those of the porting brief and of [2]_; the book
       was not available when this module was written.
.. [2] ROCKETFORGE-2026. C. Eray, RocketForge,
       ``rocketforge/engineering/injector/hydraulics.py``, MIT licence,
       commit 5e769dc. https://github.com/halici21/rocketforge
"""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, pi, sqrt

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.metadata import ModelMetadata, ValidityRange, WarningMessage
from rocket_propulsion.core.validation import integer

from ._checks import positive

WHOLE_COUNT_RELATIVE_TOLERANCE = 1.0e-9
"""A fractional hole count within this relative distance of a whole number is
that whole number: the difference is rounding in ``A / a_hole``, not a hole."""

INJECTOR_ORIFICE_METADATA = ModelMetadata(
    model="incompressible injector orifice hydraulics with whole-hole rounding",
    version="1.0",
    assumptions=(
        "Steady incompressible single-phase liquid through hydraulic orifices",
        "Discharge coefficient stated by the caller, not inferred from the orifice type",
        "Equal round holes; whole-hole rounding lowers the drop as (A / A_whole)^2 at fixed mass flow",
        "Hydraulics only: atomization, mixing, efficiency and stability are not computed",
    ),
    units={"mass_flow": "kg/s", "density": "kg/m^3", "pressure_drop": "Pa", "area": "m^2",
           "diameter": "m", "velocity": "m/s", "volumetric_flow": "m^3/s"},
    validity=(
        ValidityRange("mass_flow_kg_s", 0.0, None, "kg/s", inclusive_minimum=False),
        ValidityRange("density_kg_m3", 0.0, None, "kg/m^3", inclusive_minimum=False),
        ValidityRange("pressure_drop_pa", 0.0, None, "Pa", inclusive_minimum=False),
        ValidityRange("discharge_coefficient", 0.0, 1.0, "1", inclusive_minimum=False),
    ),
    references=("SUTTON-BIBLARZ-2017", "ROCKETFORGE-2026"),
)


@dataclass(frozen=True, slots=True)
class OrificeSizing:
    """Total injector orifice of one branch, sized for its mass flow [1]_.

    Attributes
    ----------
    mass_flow_kg_s, density_kg_m3, pressure_drop_pa, discharge_coefficient : float
        The inputs.
    flow_area_m2 : float
        Total geometric orifice area, Eq. 8-2 solved for ``A``.
    effective_area_m2 : float
        ``Cd A``.
    volumetric_flow_m3_s : float
        ``Q = mdot / rho``.
    injection_velocity_m_s : float
        ``v = Cd sqrt(2 dp / rho)``, Eq. 8-5.
    mass_flow_closure : float
        ``Cd A sqrt(2 rho dp) / mdot - 1``: Eq. 8-2 evaluated forward.
    velocity_closure : float
        ``rho v A / mdot - 1``: Eq. 8-5 with ``Q = v A``.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Sec. 8.1.
    """

    mass_flow_kg_s: float
    density_kg_m3: float
    pressure_drop_pa: float
    discharge_coefficient: float
    flow_area_m2: float
    effective_area_m2: float
    volumetric_flow_m3_s: float
    injection_velocity_m_s: float
    mass_flow_closure: float
    velocity_closure: float


@dataclass(frozen=True, slots=True)
class HoleSplit:
    """The total orifice area as equal round holes [1]_.

    Attributes
    ----------
    flow_area_m2 : float
        Required total area from :class:`OrificeSizing`.
    hole_count : float
        Exact count: whole when stated, fractional when it follows from a
        stated diameter.
    hole_diameter_m, hole_area_m2 : float
        One hole.
    whole_hole_count : int
        The count at or above ``hole_count`` that can be built.
    whole_hole_flow_area_m2 : float
        ``whole_hole_count * hole_area_m2``.
    whole_hole_pressure_drop_pa : float
        Drop at the same mass flow through the whole-hole area,
        ``dp (A / A_whole)^2``.
    whole_hole_injection_velocity_m_s : float
        Velocity at that drop, ``v (A / A_whole)``.
    hole_area_closure : float
        ``N a_hole / A - 1`` at the exact count.
    warnings : tuple of WarningMessage
        ``hole_larger_than_required_area`` when a stated diameter gives an
        equivalent count below one.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Sec. 8.1, Eq. 8-2.
    """

    flow_area_m2: float
    hole_count: float
    hole_diameter_m: float
    hole_area_m2: float
    whole_hole_count: int
    whole_hole_flow_area_m2: float
    whole_hole_pressure_drop_pa: float
    whole_hole_injection_velocity_m_s: float
    hole_area_closure: float
    warnings: tuple[WarningMessage, ...]


def size_injector_orifice(
    *,
    mass_flow_kg_s: float,
    density_kg_m3: float,
    pressure_drop_pa: float,
    discharge_coefficient: float,
) -> OrificeSizing:
    """Return the total orifice area and injection velocity of one branch [1]_.

    Parameters
    ----------
    mass_flow_kg_s : float
        Branch mass flow, above zero.
    density_kg_m3 : float
        Liquid density at the injector, above zero.
    pressure_drop_pa : float
        Injector pressure drop, above zero.
    discharge_coefficient : float
        ``Cd`` in (0, 1].

    Returns
    -------
    OrificeSizing

    Raises
    ------
    DomainError
        If an input is not finite or outside its domain.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Sec. 8.1, Eqs. 8-1,
           8-2 and 8-5.
    """

    mdot = positive(mass_flow_kg_s, "mass_flow_kg_s")
    rho = positive(density_kg_m3, "density_kg_m3")
    dp = positive(pressure_drop_pa, "pressure_drop_pa")
    cd = positive(discharge_coefficient, "discharge_coefficient")
    if cd > 1.0:
        raise DomainError("discharge_coefficient must be at most 1.", field="discharge_coefficient")
    area = mdot / (cd * sqrt(2.0 * rho * dp))
    velocity = cd * sqrt(2.0 * dp / rho)
    return OrificeSizing(
        mass_flow_kg_s=mdot, density_kg_m3=rho, pressure_drop_pa=dp, discharge_coefficient=cd,
        flow_area_m2=area, effective_area_m2=cd * area, volumetric_flow_m3_s=mdot / rho,
        injection_velocity_m_s=velocity,
        mass_flow_closure=cd * area * sqrt(2.0 * rho * dp) / mdot - 1.0,
        velocity_closure=rho * velocity * area / mdot - 1.0,
    )


def _whole_count(count: float) -> int:
    nearest = round(count)
    if nearest >= 1 and abs(count - nearest) <= WHOLE_COUNT_RELATIVE_TOLERANCE * count:
        return int(nearest)
    return max(1, ceil(count))


def _split(sizing: OrificeSizing, count: float, diameter: float,
           warnings: tuple[WarningMessage, ...]) -> HoleSplit:
    hole_area = pi * diameter * diameter / 4.0
    whole = _whole_count(count)
    whole_area = whole * hole_area
    ratio = sizing.flow_area_m2 / whole_area
    return HoleSplit(
        flow_area_m2=sizing.flow_area_m2, hole_count=count, hole_diameter_m=diameter,
        hole_area_m2=hole_area, whole_hole_count=whole, whole_hole_flow_area_m2=whole_area,
        whole_hole_pressure_drop_pa=sizing.pressure_drop_pa * ratio * ratio,
        whole_hole_injection_velocity_m_s=sizing.injection_velocity_m_s * ratio,
        hole_area_closure=count * hole_area / sizing.flow_area_m2 - 1.0,
        warnings=warnings,
    )


def _checked_sizing(sizing: object) -> OrificeSizing:
    if not isinstance(sizing, OrificeSizing):
        raise DomainError("sizing must be an OrificeSizing.", field="sizing")
    return sizing


def split_by_hole_count(sizing: OrificeSizing, hole_count: int) -> HoleSplit:
    """Split the total area into a stated whole number of equal holes [1]_.

    The equal-hole diameter is ``d = sqrt(4 A / (pi N))``; the count is exact,
    so the whole-hole values equal the sized ones.

    Parameters
    ----------
    sizing : OrificeSizing
        Result of :func:`size_injector_orifice`.
    hole_count : int
        Whole number of holes, at least one.

    Returns
    -------
    HoleSplit

    Raises
    ------
    DomainError
        If ``hole_count`` is not an integer of at least one.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Sec. 8.1, Eq. 8-2.
    """

    checked = _checked_sizing(sizing)
    count = integer(hole_count, "hole_count")
    if count < 1:
        raise DomainError("hole_count must be at least 1.", field="hole_count")
    diameter = sqrt(4.0 * checked.flow_area_m2 / (pi * count))
    return _split(checked, float(count), diameter, ())


def split_by_hole_diameter(sizing: OrificeSizing, hole_diameter_m: float) -> HoleSplit:
    """Split the total area into holes of a stated diameter [1]_.

    The equivalent count ``N = A / (pi d^2 / 4)`` is exact and generally
    fractional; the next whole count, its area and its pressure drop at the
    same mass flow are returned beside it.

    Parameters
    ----------
    sizing : OrificeSizing
        Result of :func:`size_injector_orifice`.
    hole_diameter_m : float
        Hole diameter, above zero.

    Returns
    -------
    HoleSplit
        With a ``hole_larger_than_required_area`` warning when one hole
        exceeds the required area.

    Raises
    ------
    DomainError
        If the diameter is not finite and above zero.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Sec. 8.1, Eq. 8-2.
    """

    checked = _checked_sizing(sizing)
    diameter = positive(hole_diameter_m, "hole_diameter_m")
    count = checked.flow_area_m2 / (pi * diameter * diameter / 4.0)
    warnings: tuple[WarningMessage, ...] = ()
    if count < 1.0:
        warnings = (WarningMessage(
            "hole_larger_than_required_area",
            f"One hole of this diameter has {1.0 / count:.4g} times the required area; the "
            "equivalent count is below one, and one whole hole lowers the pressure drop "
            "accordingly.", "warning", "hole_diameter_m"),)
    return _split(checked, count, diameter, warnings)
