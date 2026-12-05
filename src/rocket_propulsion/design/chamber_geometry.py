"""Cylindrical combustion chamber with a conical convergent, from L*, eps_c and theta.

The chamber is a flat injector face, a cylinder and a straight conical
frustum down to the throat, corner radii neglected [1]_. The chamber volume
runs from the injector face to the throat and includes the convergent, and
the characteristic length is ``L* = Vc / At`` (Eq. 8-9) [1]_. With the throat
area ``At``, ``L*``, the contraction ratio ``eps_c = Ac / At`` and the
convergent half-angle ``theta`` all stated::

    Vc     = L* At
    Ac     = eps_c At,          Rc = sqrt(Ac / pi),   Rt = sqrt(At / pi)
    L_conv = (Rc - Rt) / tan(theta)
    V_conv = (L_conv / 3) (Ac + sqrt(Ac At) + At)
           = (pi / 3) L_conv (Rc^2 + Rc Rt + Rt^2)
    V_cyl  = Vc - V_conv,       L_cyl = V_cyl / Ac
    L_inj  = L_cyl + L_conv     injector face to throat, axially

Why the frustum volume carries the factor 1/3
---------------------------------------------
A straight cone of half-angle ``theta`` has the radius ``r(z) = Rt + z
tan(theta)`` and the volume ``V = integral_0^L pi r(z)^2 dz``. Integrating
the quadratic gives ``(pi/3) L (Rc^2 + Rc Rt + Rt^2)``, which in areas is
``(L/3)(Ac + sqrt(Ac At) + At)``. The limit ``At -> Ac`` checks it: the
frustum becomes a cylinder of volume ``Ac L``, and the bracket tends to
``3 Ac``, so the factor 1/3 is required. RocketForge [2]_ reports that
Sutton's Eq. 8-8 is printed as ``Vc = A1 L1 + A1 Lc (1 + sqrt(At/A1) +
At/A1)``, without the 1/3, and restores it; the printed form would give
``3 A1 Lc`` in the cylinder limit. The printing could not be checked here
because the book was not available, so this module rests on the integral
above, which the unit tests verify by numerical quadrature, and not on the
printed equation.

No input has a default, and a value outside its domain is refused, never
clamped. A convergent that alone needs more volume than ``L* At`` is refused
with the smallest ``L*`` that this contraction ratio and angle admit. ``L*``
fixes a volume only; it does not establish combustion completeness or
stability.

SI units: m, m^2, m^3; the half-angle is in degrees.

References
----------
.. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
       Elements", 9th ed., Wiley, 2017, Sec. 8.2, Eqs. 8-8 and 8-9. The
       section and equation numbers are those of the porting brief and of
       [2]_; the book was not available when this module was written.
.. [2] ROCKETFORGE-2026. C. Eray, RocketForge,
       ``rocketforge/engineering/chamber_geometry/relations.py``, MIT
       licence, commit 5e769dc. https://github.com/halici21/rocketforge
"""

from __future__ import annotations

from dataclasses import dataclass
from math import pi, radians, sqrt, tan

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.metadata import ModelMetadata, ValidityRange, WarningMessage

from ._checks import positive

CYLINDER_VOLUME_RELATIVE_TOLERANCE = 1.0e-12
"""A cylinder volume this fraction of ``Vc`` below zero is rounding at the
exact boundary, reported as a zero-length cylinder with a note."""

CHAMBER_GEOMETRY_METADATA = ModelMetadata(
    model="cylindrical chamber with conical convergent from L*, contraction ratio and half-angle",
    version="1.0",
    assumptions=(
        "Flat injector face, cylinder and straight conical frustum; corner radii neglected",
        "Chamber volume from injector face to throat includes the convergent; L* = Vc / At",
        "Frustum volume (L/3)(Ac + sqrt(Ac At) + At) from the integral of pi r(z)^2",
        "L* fixes a volume only; combustion completeness and stability are not implied",
    ),
    units={"area": "m^2", "length": "m", "radius": "m", "volume": "m^3", "angle": "deg"},
    validity=(
        ValidityRange("throat_area_m2", 0.0, None, "m^2", inclusive_minimum=False),
        ValidityRange("characteristic_length_m", 0.0, None, "m", inclusive_minimum=False),
        ValidityRange("contraction_ratio", 1.0, None, "1", inclusive_minimum=False),
        ValidityRange("convergent_half_angle_deg", 0.0, 90.0, "deg",
                      inclusive_minimum=False, inclusive_maximum=False),
    ),
    references=("SUTTON-BIBLARZ-2017", "ROCKETFORGE-2026"),
)


@dataclass(frozen=True, slots=True)
class ChamberGeometry:
    """Cylindrical chamber with a conical convergent to the throat [1]_.

    Attributes
    ----------
    throat_area_m2, throat_radius_m : float
        Throat.
    characteristic_length_m, contraction_ratio, convergent_half_angle_deg : float
        The inputs ``L*``, ``eps_c`` and ``theta``.
    chamber_volume_m3 : float
        ``Vc = L* At``.
    chamber_area_m2, chamber_radius_m : float
        Cylinder cross-section.
    convergent_length_m, convergent_volume_m3 : float
        Frustum.
    cylinder_length_m, cylinder_volume_m3 : float
        Cylinder; zero at the exact boundary.
    injector_to_throat_length_m : float
        ``L_cyl + L_conv``.
    characteristic_length_closure : float
        ``((Ac L_cyl + V_conv) / At) / L* - 1``.
    contraction_closure : float
        ``pi Rc^2 / (eps_c At) - 1``.
    warnings : tuple of WarningMessage
        ``cylinder_zero_at_boundary`` when rounding sets the cylinder to zero.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Sec. 8.2.
    """

    throat_area_m2: float
    throat_radius_m: float
    characteristic_length_m: float
    contraction_ratio: float
    convergent_half_angle_deg: float
    chamber_volume_m3: float
    chamber_area_m2: float
    chamber_radius_m: float
    convergent_length_m: float
    convergent_volume_m3: float
    cylinder_length_m: float
    cylinder_volume_m3: float
    injector_to_throat_length_m: float
    characteristic_length_closure: float
    contraction_closure: float
    warnings: tuple[WarningMessage, ...]


def conical_frustum_volume(length_m: float, radius_a_m: float, radius_b_m: float) -> float:
    """Return ``(pi/3) h (a^2 + a b + b^2)``, the volume of a right conical frustum.

    Parameters
    ----------
    length_m : float
        Axial length ``h``, at or above zero.
    radius_a_m, radius_b_m : float
        End radii, at or above zero.

    Returns
    -------
    float
        Volume, m^3; the integral of ``pi r(z)^2`` for a linear ``r(z)``.

    References
    ----------
    .. [1] ROCKETFORGE-2026. C. Eray, RocketForge, MIT licence, commit
           5e769dc. https://github.com/halici21/rocketforge
    """

    return pi / 3.0 * length_m * (radius_a_m * radius_a_m + radius_a_m * radius_b_m
                                  + radius_b_m * radius_b_m)


def size_cylindrical_conical_chamber(
    *,
    throat_area_m2: float,
    characteristic_length_m: float,
    contraction_ratio: float,
    convergent_half_angle_deg: float,
) -> ChamberGeometry:
    """Return the chamber that holds ``L* At`` from injector face to throat [1]_.

    Parameters
    ----------
    throat_area_m2 : float
        ``At``, above zero.
    characteristic_length_m : float
        ``L*``, above zero.
    contraction_ratio : float
        ``Ac / At``, above one.
    convergent_half_angle_deg : float
        Cone half-angle from the axis, in (0, 90) degrees.

    Returns
    -------
    ChamberGeometry

    Raises
    ------
    DomainError
        If an input is outside its domain, or (code
        ``convergent_exceeds_chamber_volume``) the convergent alone needs more
        than ``L* At``; ``details`` then gives the smallest admissible ``L*``.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Sec. 8.2, Eq. 8-9.
    """

    at = positive(throat_area_m2, "throat_area_m2")
    l_star = positive(characteristic_length_m, "characteristic_length_m")
    eps_c = positive(contraction_ratio, "contraction_ratio")
    if eps_c <= 1.0:
        raise DomainError("contraction_ratio must be above 1 for a convergent to exist.",
                          field="contraction_ratio")
    theta_deg = positive(convergent_half_angle_deg, "convergent_half_angle_deg")
    if theta_deg >= 90.0:
        raise DomainError("convergent_half_angle_deg must be below 90.",
                          field="convergent_half_angle_deg")

    throat_radius = sqrt(at / pi)
    chamber_volume = l_star * at
    chamber_area = eps_c * at
    chamber_radius = sqrt(chamber_area / pi)
    convergent_length = (chamber_radius - throat_radius) / tan(radians(theta_deg))
    convergent_volume = conical_frustum_volume(convergent_length, chamber_radius, throat_radius)
    cylinder_volume = chamber_volume - convergent_volume
    warnings: tuple[WarningMessage, ...] = ()
    if cylinder_volume < 0.0:
        if cylinder_volume < -CYLINDER_VOLUME_RELATIVE_TOLERANCE * chamber_volume:
            minimum = convergent_volume / at
            raise DomainError(
                f"The convergent alone needs {convergent_volume:.6g} m^3 but L* At allows "
                f"{chamber_volume:.6g} m^3; at this contraction ratio and half-angle the "
                f"smallest L* that leaves a cylinder is {minimum:.6g} m.",
                code="convergent_exceeds_chamber_volume", field="characteristic_length_m",
                details={"convergent_volume_m3": convergent_volume,
                         "chamber_volume_m3": chamber_volume,
                         "minimum_characteristic_length_m": minimum})
        warnings = (WarningMessage(
            "cylinder_zero_at_boundary",
            "The convergent takes the whole chamber volume to within rounding; the cylinder "
            "has zero length.", "info", "characteristic_length_m"),)
        cylinder_volume = 0.0
    cylinder_length = cylinder_volume / chamber_area
    rebuilt = chamber_area * cylinder_length + convergent_volume
    return ChamberGeometry(
        throat_area_m2=at, throat_radius_m=throat_radius, characteristic_length_m=l_star,
        contraction_ratio=eps_c, convergent_half_angle_deg=theta_deg,
        chamber_volume_m3=chamber_volume, chamber_area_m2=chamber_area,
        chamber_radius_m=chamber_radius, convergent_length_m=convergent_length,
        convergent_volume_m3=convergent_volume, cylinder_length_m=cylinder_length,
        cylinder_volume_m3=cylinder_volume,
        injector_to_throat_length_m=cylinder_length + convergent_length,
        characteristic_length_closure=rebuilt / at / l_star - 1.0,
        contraction_closure=pi * chamber_radius * chamber_radius / (eps_c * at) - 1.0,
        warnings=warnings,
    )
