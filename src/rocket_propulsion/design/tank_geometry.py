"""Propellant tank volume and internal geometry: sphere, or cylinder with domes.

Volumes
-------
With the liquid mass ``m`` at storage density ``rho``::

    V_liquid = m / rho
    V_tank   = V_liquid / (1 - u)         ullage stated as a fraction u of the tank
             = V_liquid + V_ullage        ullage stated as a volume
    fill     = V_liquid / V_tank

Shapes (internal surfaces, no wall)
-----------------------------------
``R`` is the radius of the sphere or of the cylinder::

    sphere             V = 4/3 pi R^3           A = 4 pi R^2
    cylinder + domes   V = pi R^2 L + 2 V_dome  A = 2 pi R L + 2 A_dome

A dome is half a spheroid of equatorial radius ``R`` and polar height
``h = k R`` with ``0 < k <= 1``; ``k = 1`` is the hemisphere and ``k < 1``
half an oblate spheroid of eccentricity ``e = sqrt(1 - k^2)``::

    V_dome = 2/3 pi R^2 h
    A_dome = pi R^2 + pi h^2 artanh(e) / e      (-> 2 pi R^2 as k -> 1)

These are the volume and surface of a solid of revolution; the unit tests
check both against numerical quadrature of ``pi r^2`` and of
``2 pi r sqrt(1 + r'^2)``.

Two ways to fix a cylinder
--------------------------
* Diameter fixed: ``L = (V - 2 V_dome) / (pi R^2)``. If the domes alone hold
  more than ``V`` no barrel exists and the request is refused; ``L = 0`` is
  accepted exactly.
* Total length fixed, ``L_t = L + 2 h``: ``V(R) = pi R^2 L_t - 2/3 pi k R^3``
  rises monotonically on ``0 < R <= L_t / (2k)`` to its largest value
  ``pi L_t^3 / (6 k^2)``, two domes and no barrel. A larger ``V`` is refused.
  With ``x = R / (L_t / (2k))`` the relation is ``V / V_max = 1.5 x^2 -
  0.5 x^3``, solved by the bracketed Newton method of
  :mod:`rocket_propulsion.core.numerics`.

Nothing is chosen: neither the shape, nor a diameter, nor an optimum. An
optional envelope (largest diameter or length) that the result exceeds is
refused, never stretched.

SI units: kg, kg/m^3, m, m^2, m^3.

References
----------
.. [1] ROCKETFORGE-2026. C. Eray, RocketForge,
       ``rocketforge/engineering/propulsion_system/tank_geometry.py``, MIT
       licence, commit 5e769dc. https://github.com/halici21/rocketforge
"""

from __future__ import annotations

from dataclasses import dataclass
from math import atanh, pi, sqrt

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.metadata import ModelMetadata, ValidityRange
from rocket_propulsion.core.numerics import solve_bracketed_newton
from rocket_propulsion.core.validation import real

from ._checks import nonnegative, positive

TANK_GEOMETRY_METADATA = ModelMetadata(
    model="propellant tank volume and internal geometry (sphere, cylinder with spheroidal domes)",
    version="1.0",
    assumptions=(
        "Internal surfaces only; no wall thickness, structure or pressure sizing",
        "Domes are half spheroids of height k R with 0 < k <= 1 (k = 1 hemisphere)",
        "Ullage stated once, as a fraction of the tank or as a volume",
        "No shape, diameter or optimum is chosen; envelopes are checked, never stretched",
    ),
    units={"mass": "kg", "density": "kg/m^3", "volume": "m^3", "length": "m",
           "diameter": "m", "area": "m^2"},
    validity=(
        ValidityRange("ullage_fraction", 0.0, 1.0, "1", inclusive_maximum=False),
        ValidityRange("dome_height_ratio", 0.0, 1.0, "1", inclusive_minimum=False),
    ),
    references=("ROCKETFORGE-2026",),
)


@dataclass(frozen=True, slots=True)
class TankVolumes:
    """Liquid, ullage and tank volume of one tank [1]_.

    Attributes
    ----------
    liquid_mass_kg, density_kg_m3 : float
        The inputs.
    liquid_volume_m3, ullage_volume_m3, tank_volume_m3 : float
        Volumes.
    ullage_fraction, fill_fraction : float
        ``V_ullage / V_tank`` and ``V_liquid / V_tank``.
    mass_closure : float
        ``rho V_liquid / m - 1``.
    ullage_closure : float
        ``(V_liquid + V_ullage) / V_tank - 1``.

    References
    ----------
    .. [1] ROCKETFORGE-2026. C. Eray, RocketForge, MIT licence, commit
           5e769dc. https://github.com/halici21/rocketforge
    """

    liquid_mass_kg: float
    density_kg_m3: float
    liquid_volume_m3: float
    ullage_volume_m3: float
    tank_volume_m3: float
    ullage_fraction: float
    fill_fraction: float
    mass_closure: float
    ullage_closure: float


@dataclass(frozen=True, slots=True)
class TankGeometry:
    """Internal geometry of one tank [1]_.

    Attributes
    ----------
    shape : {"sphere", "cylinder"}
        Tank shape.
    mode : {"volume", "diameter", "length"}
        What fixed the geometry besides the volume.
    volume_m3 : float
        Requested internal volume.
    radius_m, diameter_m : float
        Sphere or cylinder radius and diameter.
    dome_height_ratio, dome_height_m, dome_volume_m3 : float or None
        ``k``, ``h = k R`` and the volume of each dome; ``None`` for a sphere.
    barrel_length_m : float or None
        Cylinder length between the domes; ``None`` for a sphere.
    total_length_m : float
        Axial length; the diameter for a sphere.
    surface_area_m2 : float
        Internal wetted area of the whole tank.
    geometric_volume_m3 : float
        Volume recomputed from the dimensions.
    volume_closure : float
        ``geometric / requested - 1``.
    iterations : int or None
        Newton iterations in length-fixed mode; ``None`` otherwise.

    References
    ----------
    .. [1] ROCKETFORGE-2026. C. Eray, RocketForge, MIT licence, commit
           5e769dc. https://github.com/halici21/rocketforge
    """

    shape: str
    mode: str
    volume_m3: float
    radius_m: float
    diameter_m: float
    dome_height_ratio: float | None
    dome_height_m: float | None
    dome_volume_m3: float | None
    barrel_length_m: float | None
    total_length_m: float
    surface_area_m2: float
    geometric_volume_m3: float
    volume_closure: float
    iterations: int | None


def tank_volumes(
    *,
    liquid_mass_kg: float,
    density_kg_m3: float,
    ullage_fraction: float | None = None,
    ullage_volume_m3: float | None = None,
) -> TankVolumes:
    """Return liquid, ullage and tank volume; state the ullage exactly once [1]_.

    Parameters
    ----------
    liquid_mass_kg : float
        Loaded liquid mass, above zero.
    density_kg_m3 : float
        Storage density, above zero.
    ullage_fraction : float, optional
        Ullage as a fraction of the tank volume, in [0, 1).
    ullage_volume_m3 : float, optional
        Ullage as a volume, at or above zero.

    Returns
    -------
    TankVolumes

    Raises
    ------
    InputError
        If neither or both ullage statements are given (code
        ``ullage_statement``).
    DomainError
        If a value is outside its domain.

    References
    ----------
    .. [1] ROCKETFORGE-2026. C. Eray, RocketForge, MIT licence, commit
           5e769dc. https://github.com/halici21/rocketforge
    """

    mass = positive(liquid_mass_kg, "liquid_mass_kg")
    rho = positive(density_kg_m3, "density_kg_m3")
    if (ullage_fraction is None) == (ullage_volume_m3 is None):
        raise InputError("State the ullage exactly once: a fraction or a volume.",
                         code="ullage_statement", field="ullage_fraction")
    liquid = mass / rho
    if ullage_fraction is not None:
        fraction = nonnegative(ullage_fraction, "ullage_fraction")
        if fraction >= 1.0:
            raise DomainError("ullage_fraction must be below 1.", field="ullage_fraction")
        tank = liquid / (1.0 - fraction)
        ullage = tank - liquid
    else:
        ullage = nonnegative(ullage_volume_m3, "ullage_volume_m3")
        tank = liquid + ullage
        fraction = ullage / tank
    return TankVolumes(
        liquid_mass_kg=mass, density_kg_m3=rho, liquid_volume_m3=liquid,
        ullage_volume_m3=ullage, tank_volume_m3=tank, ullage_fraction=fraction,
        fill_fraction=liquid / tank, mass_closure=rho * liquid / mass - 1.0,
        ullage_closure=(liquid + ullage) / tank - 1.0,
    )


def dome_volume(radius_m: float, height_ratio: float) -> float:
    """Return ``2/3 pi R^2 (k R)``, the volume of half a spheroid.

    References
    ----------
    .. [1] ROCKETFORGE-2026. C. Eray, RocketForge, MIT licence, commit
           5e769dc. https://github.com/halici21/rocketforge
    """

    return 2.0 / 3.0 * pi * radius_m * radius_m * (height_ratio * radius_m)


def _artanh_over_e(e: float) -> float:
    """Return ``artanh(e) / e`` with its series near ``e = 0``."""
    if e < 1.0e-4:
        e2 = e * e
        return 1.0 + e2 / 3.0 + e2 * e2 / 5.0
    return atanh(e) / e


def dome_area(radius_m: float, height_ratio: float) -> float:
    """Return the internal surface of half a spheroid, ``pi R^2 + pi h^2 artanh(e)/e``.

    Parameters
    ----------
    radius_m : float
        Equatorial radius.
    height_ratio : float
        ``k = h / R`` in (0, 1].

    Returns
    -------
    float
        Area, m^2.

    Raises
    ------
    DomainError
        If ``height_ratio`` is outside (0, 1].

    References
    ----------
    .. [1] ROCKETFORGE-2026. C. Eray, RocketForge, MIT licence, commit
           5e769dc. https://github.com/halici21/rocketforge
    """

    k = _dome_ratio(height_ratio)
    h = k * radius_m
    e = sqrt(max(0.0, 1.0 - k * k))
    return pi * radius_m * radius_m + pi * h * h * _artanh_over_e(e)


def _dome_ratio(value: object) -> float:
    k = positive(value, "dome_height_ratio")
    if k > 1.0:
        raise DomainError("dome_height_ratio must be at most 1 (1 is a hemisphere).",
                          field="dome_height_ratio")
    return k


def _envelope(value: float | None, field: str) -> float | None:
    return None if value is None else positive(value, field)


def _check_envelope(geometry: TankGeometry, max_diameter: float | None,
                    max_length: float | None) -> TankGeometry:
    if max_diameter is not None and geometry.diameter_m > max_diameter:
        raise DomainError(
            f"The tank needs a {geometry.diameter_m:.6g} m diameter; the envelope allows "
            f"{max_diameter:.6g} m.", code="envelope_exceeded", field="envelope_diameter_m")
    if max_length is not None and geometry.total_length_m > max_length:
        raise DomainError(
            f"The tank needs a {geometry.total_length_m:.6g} m length; the envelope allows "
            f"{max_length:.6g} m.", code="envelope_exceeded", field="envelope_length_m")
    return geometry


def size_spherical_tank(
    *,
    volume_m3: float,
    envelope_diameter_m: float | None = None,
) -> TankGeometry:
    """Return the sphere of a stated internal volume [1]_.

    Parameters
    ----------
    volume_m3 : float
        Internal volume, above zero.
    envelope_diameter_m : float, optional
        Largest admissible diameter; checked, never applied.

    Returns
    -------
    TankGeometry

    Raises
    ------
    DomainError
        If an input is outside its domain or the envelope is exceeded
        (code ``envelope_exceeded``).

    References
    ----------
    .. [1] ROCKETFORGE-2026. C. Eray, RocketForge, MIT licence, commit
           5e769dc. https://github.com/halici21/rocketforge
    """

    volume = positive(volume_m3, "volume_m3")
    envelope = _envelope(envelope_diameter_m, "envelope_diameter_m")
    radius = (3.0 * volume / (4.0 * pi)) ** (1.0 / 3.0)
    geometric = 4.0 / 3.0 * pi * radius ** 3
    geometry = TankGeometry(
        shape="sphere", mode="volume", volume_m3=volume, radius_m=radius,
        diameter_m=2.0 * radius, dome_height_ratio=None, dome_height_m=None,
        dome_volume_m3=None, barrel_length_m=None, total_length_m=2.0 * radius,
        surface_area_m2=4.0 * pi * radius * radius, geometric_volume_m3=geometric,
        volume_closure=geometric / volume - 1.0, iterations=None)
    return _check_envelope(geometry, envelope, None)


def _capsule(mode: str, volume: float, radius: float, k: float, barrel: float,
             iterations: int | None) -> TankGeometry:
    each = dome_volume(radius, k)
    geometric = pi * radius * radius * barrel + 2.0 * each
    return TankGeometry(
        shape="cylinder", mode=mode, volume_m3=volume, radius_m=radius,
        diameter_m=2.0 * radius, dome_height_ratio=k, dome_height_m=k * radius,
        dome_volume_m3=each, barrel_length_m=barrel, total_length_m=barrel + 2.0 * k * radius,
        surface_area_m2=2.0 * pi * radius * barrel + 2.0 * dome_area(radius, k),
        geometric_volume_m3=geometric, volume_closure=geometric / volume - 1.0,
        iterations=iterations)


def size_cylindrical_tank(
    *,
    volume_m3: float,
    dome_height_ratio: float,
    diameter_m: float | None = None,
    total_length_m: float | None = None,
    envelope_diameter_m: float | None = None,
    envelope_length_m: float | None = None,
) -> TankGeometry:
    """Return a cylinder with two equal domes holding a stated volume [1]_.

    State exactly one of ``diameter_m`` (the barrel length is solved) and
    ``total_length_m`` (the diameter is solved).

    Parameters
    ----------
    volume_m3 : float
        Internal volume, above zero.
    dome_height_ratio : float
        ``k = h / R`` in (0, 1]; 1 for hemispherical domes.
    diameter_m : float, optional
        Stated cylinder diameter.
    total_length_m : float, optional
        Stated axial length including both domes.
    envelope_diameter_m, envelope_length_m : float, optional
        Largest admissible dimensions; checked, never applied.

    Returns
    -------
    TankGeometry

    Raises
    ------
    InputError
        If neither or both of the diameter and the length are stated
        (code ``sizing_mode``).
    DomainError
        If an input is outside its domain; if the domes alone exceed the
        volume (code ``diameter_too_large``); if the length cannot hold the
        volume (code ``length_too_short``); or if an envelope is exceeded
        (code ``envelope_exceeded``).

    References
    ----------
    .. [1] ROCKETFORGE-2026. C. Eray, RocketForge, MIT licence, commit
           5e769dc. https://github.com/halici21/rocketforge
    """

    volume = positive(volume_m3, "volume_m3")
    k = _dome_ratio(real(dome_height_ratio, "dome_height_ratio"))
    max_diameter = _envelope(envelope_diameter_m, "envelope_diameter_m")
    max_length = _envelope(envelope_length_m, "envelope_length_m")
    if (diameter_m is None) == (total_length_m is None):
        raise InputError("State exactly one of diameter_m and total_length_m.",
                         code="sizing_mode", field="diameter_m")
    if diameter_m is not None:
        diameter = positive(diameter_m, "diameter_m")
        radius = diameter / 2.0
        domes = 2.0 * dome_volume(radius, k)
        if domes > volume:
            raise DomainError(
                f"At {diameter:.6g} m the two domes alone hold {domes:.6g} m^3, more than the "
                f"{volume:.6g} m^3 required, so no barrel length exists.",
                code="diameter_too_large", field="diameter_m",
                details={"dome_volume_m3": domes, "volume_m3": volume})
        barrel = (volume - domes) / (pi * radius * radius)
        geometry = _capsule("diameter", volume, radius, k, barrel, None)
    else:
        length = positive(total_length_m, "total_length_m")
        r_max = length / (2.0 * k)
        v_max = pi * length ** 3 / (6.0 * k * k)
        if volume > v_max:
            raise DomainError(
                f"A {length:.6g} m tank with these domes holds at most {v_max:.6g} m^3 (two "
                f"domes, no barrel), less than the {volume:.6g} m^3 required.",
                code="length_too_short", field="total_length_m",
                details={"maximum_volume_m3": v_max, "volume_m3": volume})
        target = volume / v_max

        def residual(x: float) -> tuple[float, float]:
            return 1.5 * x * x - 0.5 * x ** 3 - target, 3.0 * x * (1.0 - 0.5 * x)

        root = solve_bracketed_newton(residual, 0.0, 1.0)
        radius = root.value * r_max
        barrel = max(0.0, length - 2.0 * k * radius)
        geometry = _capsule("length", volume, radius, k, barrel, root.iterations)
    return _check_envelope(geometry, max_diameter, max_length)
