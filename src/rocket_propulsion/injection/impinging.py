"""Impinging jets: sheet shape, breakup, drop size, resultant direction and momentum balance.

*Like doublet.* Two equal jets of diameter ``d`` meeting at the half-angle
``theta`` spread into a flat sheet. Mass and momentum conservation give the
thickness of Hasson and Peck [1]_::

    h r = (d^2/4) sin^3(theta)/(1 - cos(phi) cos(theta))^2

with ``phi`` measured in the sheet from the direction of the resultant. Waves
excited by the gas grow on the thinning sheet at ``beta = rho_g U^2/sqrt(2
rho_l sigma h)``; the sheet breaks where their amplitude has grown by
``exp(12)`` and sheds ligaments of half a wavelength, which break into drops.
On the centre line this gives, with ``We = rho_l U^2 d/sigma`` and ``f =
(1 - cos theta)^2/sin^3 theta``::

    x_b/d = 5.451 (rho_g/rho_l)^(-2/3) (We f)^(-1/3)
    d_L/d = 0.606 (rho_g/rho_l)^(-1/6) (We f)^(-1/3),   D = (3 pi/sqrt 2)^(1/3) d_L

This is the linear-stability model that Ryan et al. compared with measured
sheets [2]_: the trends agree, the measured drops do not follow the predicted
magnitude, and turbulent or high-speed jets atomise by impact waves instead.
Use the drop size to compare designs, not as a spray specification.

*Unlike doublet.* The resultant direction follows from the momentum of both
jets, and Rupe's criterion ``rho_1 U_1^2 d_1 = rho_2 U_2^2 d_2`` marks the
most uniform mixing [3]_.

References
----------
.. [1] HASSON-PECK-1964. D. Hasson and R. E. Peck, "Thickness Distribution in a
       Sheet Formed by Impinging Jets", AIChE Journal 10(5), 752-754, 1964
       (bibliographic citation).
.. [2] RYAN-1995. H. M. Ryan, W. E. Anderson, S. Pal and R. J. Santoro,
       "Atomization Characteristics of Impinging Liquid Jets", J. Propulsion
       and Power 11(1), 135-145, 1995 (abstract read).
.. [3] RUPE-1953. J. H. Rupe, "The Liquid-Phase Mixing of a Pair of Impinging
       Streams", JPL Progress Report 20-195, 1953 (bibliographic citation).
"""

from __future__ import annotations

from dataclasses import dataclass
from math import atan2, cos, degrees, hypot, pi, radians, sin, sqrt

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.metadata import ModelMetadata, ValidityRange, WarningMessage
from rocket_propulsion.core.validation import numeric_range_guard, real

from ._checks import at_most, positive

__all__ = [
    "IMPINGING_METADATA",
    "Jet",
    "LikeDoublet",
    "UnlikeDoublet",
    "like_doublet",
    "sheet_thickness",
    "unlike_doublet",
]

IMPINGING_METADATA = ModelMetadata(
    model="impinging jets: inviscid sheet, linear breakup, momentum balance", version="1.0",
    assumptions=(
        "Laminar jets of uniform velocity meeting on one point",
        "Inviscid sheet moving at the jet velocity; radial flow",
        "Breakup after growth of the most amplified long wave by exp(12)",
        "Aligned jets: no offset between their axes",
    ),
    units={"length": "m", "velocity": "m/s", "angle": "deg", "surface_tension": "N/m"},
    validity=(ValidityRange("half_angle_deg", 0.0, 90.0, "deg", inclusive_minimum=False),
              ValidityRange("weber_number", 350.0, 6600.0, "1")),
    references=("HASSON-PECK-1964", "RYAN-1995", "RUPE-1953"),
)

#: Logarithm of the wave growth at breakup used by the model of the source.
_GROWTH = 12.0


@dataclass(frozen=True, slots=True)
class LikeDoublet:
    """Sheet of two equal jets.

    Attributes
    ----------
    weber_number, reynolds_number : float
        With jet diameter and velocity and the liquid properties.
    breakup_length_m : float
        Distance from the impingement point on the centre line.
    sheet_thickness_at_breakup_m : float
    wavelength_m : float
        Of the most amplified wave, ``4 pi sigma/(rho_g U^2)``.
    ligament_diameter_m, drop_diameter_m : float
    warnings : tuple of WarningMessage
    """

    weber_number: float
    reynolds_number: float
    breakup_length_m: float
    sheet_thickness_at_breakup_m: float
    wavelength_m: float
    ligament_diameter_m: float
    drop_diameter_m: float
    warnings: tuple[WarningMessage, ...]


def _half_angle(value: object) -> float:
    return radians(at_most(value, "half_angle_deg", 90.0))


@numeric_range_guard("jet_diameter_m")
def sheet_thickness(*, jet_diameter_m: float, half_angle_deg: float, radius_m: float, azimuth_deg: float) -> float:
    """Thickness of the sheet of a like doublet at one point [1]_.

    Parameters
    ----------
    jet_diameter_m : float
    half_angle_deg : float
        Half of the angle between the jets, up to 90 degrees.
    radius_m : float
        Distance from the impingement point.
    azimuth_deg : float
        Angle in the sheet from the direction of the resultant; 180 points
        back towards the injector.

    Returns
    -------
    float

    References
    ----------
    .. [1] HASSON-PECK-1964. AIChE Journal 10(5), 752-754, 1964 (bibliographic
           citation).
    """
    diameter = positive(jet_diameter_m, "jet_diameter_m")
    theta = _half_angle(half_angle_deg)
    phi = radians(real(azimuth_deg, "azimuth_deg"))
    return (0.25 * diameter ** 2 * sin(theta) ** 3
            / (1.0 - cos(phi) * cos(theta)) ** 2 / positive(radius_m, "radius_m"))


@numeric_range_guard("jet_velocity_m_s")
def like_doublet(*, jet_diameter_m: float, jet_velocity_m_s: float, half_angle_deg: float,
                 liquid_density_kg_m3: float, liquid_viscosity_pa_s: float, surface_tension_n_m: float,
                 gas_density_kg_m3: float) -> LikeDoublet:
    """Breakup length and drop size of two equal impinging jets [1]_.

    Parameters
    ----------
    jet_diameter_m, jet_velocity_m_s : float
        Of the liquid jets, for example from
        :func:`rocket_propulsion.injection.orifice_regimes.plain_orifice_flow`.
    half_angle_deg : float
    liquid_density_kg_m3, liquid_viscosity_pa_s, surface_tension_n_m : float
    gas_density_kg_m3 : float
        Chamber gas around the sheet.

    Returns
    -------
    LikeDoublet

    References
    ----------
    .. [1] RYAN-1995. J. Propulsion and Power 11(1), 135-145, 1995 (abstract
           read).
    """
    diameter = positive(jet_diameter_m, "jet_diameter_m")
    velocity = positive(jet_velocity_m_s, "jet_velocity_m_s")
    theta = _half_angle(half_angle_deg)
    liquid = positive(liquid_density_kg_m3, "liquid_density_kg_m3")
    viscosity = positive(liquid_viscosity_pa_s, "liquid_viscosity_pa_s")
    sigma = positive(surface_tension_n_m, "surface_tension_n_m")
    gas = positive(gas_density_kg_m3, "gas_density_kg_m3")
    # h = strength/r on the centre line.
    strength = 0.25 * diameter ** 2 * sin(theta) ** 3 / (1.0 - cos(theta)) ** 2
    # Growth int beta dr/U = (2/3) x^(3/2) rho_g U/sqrt(2 rho_l sigma strength) = 12
    breakup = (1.5 * _GROWTH * sqrt(2.0 * liquid * sigma * strength) / (gas * velocity)) ** (2.0 / 3.0)
    thickness = strength / breakup
    wavelength = 4.0 * pi * sigma / (gas * velocity ** 2)
    ligament = sqrt(2.0 * thickness * wavelength / pi)
    weber = liquid * velocity ** 2 * diameter / sigma
    warnings = []
    if not 350.0 <= weber <= 6600.0:
        warnings.append(WarningMessage(
            "outside_measured_weber_range", "The model was compared with experiments at Weber numbers of 350 to "
            "6600; faster jets atomise by impact waves.", "warning", "jet_velocity_m_s"))
    if wavelength < 2.0 * pi * thickness:
        warnings.append(WarningMessage(
            "short_waves", "The most amplified wave is not long against the sheet thickness; the growth rate used "
            "is too large.", "warning", "gas_density_kg_m3"))
    return LikeDoublet(
        weber_number=weber, reynolds_number=liquid * velocity * diameter / viscosity, breakup_length_m=breakup,
        sheet_thickness_at_breakup_m=thickness, wavelength_m=wavelength, ligament_diameter_m=ligament,
        drop_diameter_m=(3.0 * pi / sqrt(2.0)) ** (1.0 / 3.0) * ligament, warnings=tuple(warnings))


@dataclass(frozen=True, slots=True)
class Jet:
    """One stream of an unlike doublet.

    Attributes
    ----------
    mass_flow_kg_s, density_kg_m3, diameter_m : float
    angle_deg : float
        Angle between the jet and the injector axis, 0 to below 90 degrees.
    """

    mass_flow_kg_s: float
    density_kg_m3: float
    diameter_m: float
    angle_deg: float

    def __post_init__(self) -> None:
        for name in ("mass_flow_kg_s", "density_kg_m3", "diameter_m"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        angle = real(self.angle_deg, "angle_deg")
        if not 0.0 <= angle < 90.0:
            raise DomainError("angle_deg must be from 0 to below 90.", field="angle_deg")
        object.__setattr__(self, "angle_deg", angle + 0.0)

    @property
    def velocity_m_s(self) -> float:
        """Mean velocity through the jet section."""
        return self.mass_flow_kg_s / (self.density_kg_m3 * 0.25 * pi * self.diameter_m ** 2)


@dataclass(frozen=True, slots=True)
class UnlikeDoublet:
    """Momentum balance of two different jets.

    Attributes
    ----------
    momentum_ratio : float
        ``m_1 U_1/(m_2 U_2)``.
    resultant_angle_deg : float
        Direction of the combined momentum from the axis, positive towards the
        side to which jet 1 flows.
    resultant_velocity_m_s : float
        Momentum over total mass flow.
    rupe_number : float
        ``rho_1 U_1^2 d_1/(rho_2 U_2^2 d_2)``; 1 is the condition for the most
        uniform mixing.
    balanced_diameter_1_m : float
        Diameter of jet 1 that gives ``rupe_number = 1`` with both flows and
        jet 2 unchanged.
    """

    momentum_ratio: float
    resultant_angle_deg: float
    resultant_velocity_m_s: float
    rupe_number: float
    balanced_diameter_1_m: float


@numeric_range_guard("jet_1")
def unlike_doublet(jet_1: Jet, jet_2: Jet) -> UnlikeDoublet:
    """Resultant direction and mixing criterion of an unlike doublet [1]_.

    Parameters
    ----------
    jet_1, jet_2 : Jet
        The jets lean towards each other; jet 1 flows to the positive side.

    Returns
    -------
    UnlikeDoublet

    References
    ----------
    .. [1] RUPE-1953. JPL Progress Report 20-195, 1953 (bibliographic
           citation).
    """
    if not isinstance(jet_1, Jet) or not isinstance(jet_2, Jet):
        raise DomainError("Two Jet records are needed.", field="jet_1")
    first, second = jet_1.mass_flow_kg_s * jet_1.velocity_m_s, jet_2.mass_flow_kg_s * jet_2.velocity_m_s
    a, b = radians(jet_1.angle_deg), radians(jet_2.angle_deg)
    across = first * sin(a) - second * sin(b)
    along = first * cos(a) + second * cos(b)
    rupe = (jet_1.density_kg_m3 * jet_1.velocity_m_s ** 2 * jet_1.diameter_m
            / (jet_2.density_kg_m3 * jet_2.velocity_m_s ** 2 * jet_2.diameter_m))
    return UnlikeDoublet(
        momentum_ratio=first / second, resultant_angle_deg=degrees(atan2(across, along)),
        resultant_velocity_m_s=hypot(across, along) / (jet_1.mass_flow_kg_s + jet_2.mass_flow_kg_s),
        # rho U^2 d ~ d^-3 at fixed flow
        rupe_number=rupe, balanced_diameter_1_m=jet_1.diameter_m * rupe ** (1.0 / 3.0))
