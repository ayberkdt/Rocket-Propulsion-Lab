"""Discharge of a plain injector orifice in the attached, cavitating and flipped regimes.

``mdot = Cd A sqrt(2 rho dp)`` needs a ``Cd`` that is not a property of the
hole alone. At the inlet corner the flow separates; the pressure in the vena
contracta falls below the chamber pressure and, when it reaches the vapor
pressure, the liquid cavitates and the flow no longer depends on the chamber
pressure. If the cavity reaches the exit, chamber gas enters, the jet
detaches from the wall (hydraulic flip) and stays at ``Cd = 0.611``. A flipped
or cavitating element delivers another flow, another velocity and another
jet than the attached one it was sized for, and it answers a chamber pressure
oscillation differently.

Equations, as given in the plain-orifice atomizer model of the ANSYS Fluent
theory guide [1]_ after Nurick [2]_ and Lichtarowicz et al. [3]_, with
``Re_h = (d rho/mu) sqrt(2 dp/rho)`` and ``K = (p_1 - p_v)/(p_1 - p_2)``::

    attached:    1/Cd = 1/(0.827 - 0.0085 L/d) + 20 (1 + 2.25 L/d)/Re_h
    cavitating:  Cd = Cc sqrt(K),   Cc = (1/0.611^2 - 11.4 r/d)^(-1/2)
    flipped:     Cd = 0.611
    inception:   K_i = 1.9 (1 - r/d)^2 - 1000/Re_h
    flip:        K_f = 1 + 1/[(1 + L/(4 d)) (1 + 2000/Re_h) exp(70 r/d)]

The orifice is flipped for ``K < K_f`` (sharp inlets, ``r/d <= 0.05``),
cavitating for ``K_f <= K < K_i`` and attached above. At inception the two
discharge coefficients of the source do not meet; the smaller is used here,
so that the flow is continuous. The velocity of a cavitating jet follows from
the momentum balance between the vena contracta and the exit.

Limits: steady flow without cross velocity in the manifold; the attached
coefficient is the fit for sharp-edged holes with ``2 <= L/d <= 10``; flip
depends on the flow history and on vibration, so ``K_f`` marks where it is
expected, not where it must happen.

References
----------
.. [1] FLUENT-PLAIN-ORIFICE. ANSYS Fluent theory guide, "The Plain-Orifice
       Atomizer Model",
       https://ansyshelp.ansys.com/public/Views/Secured/corp/v242/en/flu_th/flu_th_atomizer_plain_orifice.html
.. [2] NURICK-1976. W. H. Nurick, "Orifice Cavitation and Its Effect on Spray
       Mixing", J. Fluids Engineering 98, 681-687, 1976 (bibliographic
       citation).
.. [3] LICHTAROWICZ-1965. A. Lichtarowicz, R. K. Duggins and E. Markland,
       "Discharge Coefficients for Incompressible Non-Cavitating Flow through
       Long Orifices", J. Mechanical Engineering Science 7(2), 210-219, 1965
       (bibliographic citation).
"""

from __future__ import annotations

from dataclasses import dataclass
from math import exp, pi, sqrt
from typing import Literal

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.metadata import ModelMetadata, ValidityRange, WarningMessage
from rocket_propulsion.core.validation import numeric_range_guard

from ._checks import nonnegative, positive

__all__ = [
    "PLAIN_ORIFICE_METADATA",
    "OrificeFlow",
    "OrificeLiquid",
    "OrificeRegime",
    "PlainOrifice",
    "orifice_diameters_for_mass_flow",
    "plain_orifice_flow",
]

SHARP_CONTRACTION_COEFFICIENT = 0.611
"""``pi/(pi + 2)``: free-streamline contraction of a sharp-edged slot or hole."""

#: Above this rounding the source excludes hydraulic flip.
_LARGEST_FLIPPING_RADIUS = 0.05

OrificeRegime = Literal["attached", "cavitating", "flipped"]

PLAIN_ORIFICE_METADATA = ModelMetadata(
    model="plain orifice with cavitation and hydraulic flip", version="1.0",
    assumptions=(
        "Steady flow of one liquid, no cross-flow in the manifold",
        "Attached discharge coefficient of a sharp-edged hole",
        "Regime decided by the cavitation number alone; flow history is not represented",
    ),
    units={"pressure": "Pa", "mass_flow": "kg/s", "velocity": "m/s", "length": "m"},
    validity=(ValidityRange("length_over_diameter", 2.0, 10.0, "1"),
              ValidityRange("inlet_radius_over_diameter", 0.0, 0.147, "1")),
    references=("FLUENT-PLAIN-ORIFICE", "NURICK-1976", "LICHTAROWICZ-1965"),
)


@dataclass(frozen=True, slots=True)
class PlainOrifice:
    """Straight round hole.

    Attributes
    ----------
    diameter_m, length_m : float
    inlet_radius_m : float
        Rounding radius of the inlet edge; 0 is a sharp edge. The contraction
        formula needs ``r/d`` below 0.147.
    """

    diameter_m: float
    length_m: float
    inlet_radius_m: float = 0.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "diameter_m", positive(self.diameter_m, "diameter_m"))
        object.__setattr__(self, "length_m", positive(self.length_m, "length_m"))
        object.__setattr__(self, "inlet_radius_m", nonnegative(self.inlet_radius_m, "inlet_radius_m"))
        if self._inverse_contraction_squared < 1.0:
            raise DomainError("The contraction formula gives a coefficient above 1; r/d must stay below 0.147.",
                              field="inlet_radius_m")

    @property
    def _inverse_contraction_squared(self) -> float:
        return 1.0 / SHARP_CONTRACTION_COEFFICIENT ** 2 - 11.4 * self.inlet_radius_m / self.diameter_m

    @property
    def area_m2(self) -> float:
        """``pi d^2/4``."""
        return 0.25 * pi * self.diameter_m ** 2

    @property
    def contraction_coefficient(self) -> float:
        """``Cc``: area of the vena contracta over the hole area."""
        return 1.0 / sqrt(self._inverse_contraction_squared)


@dataclass(frozen=True, slots=True)
class OrificeLiquid:
    """Liquid upstream of the hole.

    Attributes
    ----------
    density_kg_m3, viscosity_pa_s : float
    vapor_pressure_pa : float
        At the liquid temperature; 0 excludes cavitation.
    """

    density_kg_m3: float
    viscosity_pa_s: float
    vapor_pressure_pa: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "density_kg_m3", positive(self.density_kg_m3, "density_kg_m3"))
        object.__setattr__(self, "viscosity_pa_s", positive(self.viscosity_pa_s, "viscosity_pa_s"))
        object.__setattr__(self, "vapor_pressure_pa", nonnegative(self.vapor_pressure_pa, "vapor_pressure_pa"))


@dataclass(frozen=True, slots=True)
class OrificeFlow:
    """Flow through one hole.

    Attributes
    ----------
    regime : {"attached", "cavitating", "flipped"}
    discharge_coefficient : float
        ``mdot/(A sqrt(2 rho dp))`` of the regime.
    mass_flow_kg_s : float
    jet_velocity_m_s : float
        Mean velocity of the liquid at the exit.
    jet_diameter_m : float
        Diameter of a liquid column that carries the flow at that velocity;
        smaller than the hole when the jet is detached or carries vapor.
    reynolds_number : float
        ``Re_h``, built with the ideal velocity ``sqrt(2 dp/rho)``.
    cavitation_number : float
        ``K``.
    inception_number, flip_number : float
        ``K_i`` and ``K_f``. ``flip_number`` is 1, below any ``K``, when the
        rounding excludes flip.
    chamber_pressure_sensitivity : float
        ``-(p_2/mdot) d mdot/d p_2`` at constant supply pressure; 0 for a
        cavitating hole, whose flow does not feel the chamber.
    warnings : tuple of WarningMessage

    References
    ----------
    .. [1] FLUENT-PLAIN-ORIFICE. ANSYS Fluent theory guide,
           https://ansyshelp.ansys.com/public/Views/Secured/corp/v242/en/flu_th/flu_th_atomizer_plain_orifice.html
    """

    regime: OrificeRegime
    discharge_coefficient: float
    mass_flow_kg_s: float
    jet_velocity_m_s: float
    jet_diameter_m: float
    reynolds_number: float
    cavitation_number: float
    inception_number: float
    flip_number: float
    chamber_pressure_sensitivity: float
    warnings: tuple[WarningMessage, ...]


def _viscous_term(orifice: PlainOrifice, reynolds: float) -> float:
    return 20.0 * (1.0 + 2.25 * orifice.length_m / orifice.diameter_m) / reynolds


def _coefficient_of(regime: OrificeRegime, orifice: PlainOrifice, reynolds: float, number: float) -> float:
    """``Cd`` that a hole would have in one regime."""
    if regime == "flipped":
        return SHARP_CONTRACTION_COEFFICIENT
    if regime == "cavitating":
        return orifice.contraction_coefficient * sqrt(number)
    ultimate = 0.827 - 0.0085 * orifice.length_m / orifice.diameter_m
    if ultimate <= 0.0:
        raise DomainError("The hole is too long for the discharge fit; treat it as a pipe.", field="length_m")
    return 1.0 / (1.0 / ultimate + _viscous_term(orifice, reynolds))


@numeric_range_guard("upstream_pressure_pa")
def plain_orifice_flow(orifice: PlainOrifice, liquid: OrificeLiquid, *, upstream_pressure_pa: float,
                       chamber_pressure_pa: float) -> OrificeFlow:
    """Regime, flow and jet of one plain orifice [1]_.

    Parameters
    ----------
    orifice : PlainOrifice
    liquid : OrificeLiquid
    upstream_pressure_pa, chamber_pressure_pa : float
        ``p_1`` in the manifold and ``p_2`` at the exit, ``p_1 > p_2``.

    Returns
    -------
    OrificeFlow

    Raises
    ------
    DomainError
        ``flashing_inlet`` when the manifold is at or below the vapor pressure,
        ``flashing_outlet`` when the chamber is below it: the liquid then
        boils, see :mod:`rocket_propulsion.injection.flashing`.

    References
    ----------
    .. [1] FLUENT-PLAIN-ORIFICE. ANSYS Fluent theory guide,
           https://ansyshelp.ansys.com/public/Views/Secured/corp/v242/en/flu_th/flu_th_atomizer_plain_orifice.html
    """
    if not isinstance(orifice, PlainOrifice):
        raise DomainError("orifice must be a PlainOrifice.", field="orifice")
    if not isinstance(liquid, OrificeLiquid):
        raise DomainError("liquid must be an OrificeLiquid.", field="liquid")
    p1 = positive(upstream_pressure_pa, "upstream_pressure_pa")
    p2 = nonnegative(chamber_pressure_pa, "chamber_pressure_pa")
    if p1 <= p2:
        raise DomainError("The manifold pressure must exceed the chamber pressure.", field="upstream_pressure_pa")
    pv, rho = liquid.vapor_pressure_pa, liquid.density_kg_m3
    if p1 <= pv:
        raise DomainError("The liquid is at or below its vapor pressure in the manifold.",
                          code="flashing_inlet", field="upstream_pressure_pa")
    if p2 < pv:
        raise DomainError("The chamber pressure is below the vapor pressure; the liquid flashes in the hole.",
                          code="flashing_outlet", field="chamber_pressure_pa")
    drop = p1 - p2
    ideal = sqrt(2.0 * drop / rho)
    slenderness = orifice.length_m / orifice.diameter_m
    rounding = orifice.inlet_radius_m / orifice.diameter_m
    reynolds = orifice.diameter_m * rho * ideal / liquid.viscosity_pa_s
    number = (p1 - pv) / drop
    inception = 1.9 * (1.0 - rounding) ** 2 - 1000.0 / reynolds
    flip = 1.0
    if rounding <= _LARGEST_FLIPPING_RADIUS:
        flip += 1.0 / ((1.0 + 0.25 * slenderness) * (1.0 + 2000.0 / reynolds) * exp(70.0 * rounding))
    attached = _coefficient_of("attached", orifice, reynolds, number)
    cavitating = _coefficient_of("cavitating", orifice, reynolds, number)
    contraction = orifice.contraction_coefficient

    warnings = []
    if not 2.0 <= slenderness <= 10.0:
        warnings.append(WarningMessage("outside_discharge_fit", "The attached discharge coefficient is a fit for "
                                       "2 <= L/d <= 10.", "warning", "length_m"))
    if rounding > 0.0:
        warnings.append(WarningMessage("rounded_inlet", "The attached discharge coefficient is that of a sharp "
                                       "inlet; a rounded one passes more.", "warning", "inlet_radius_m"))
    area = orifice.area_m2
    regime: OrificeRegime
    if number < flip:
        coefficient, regime = SHARP_CONTRACTION_COEFFICIENT, "flipped"
        velocity, sensitivity = ideal, 0.5 * p2 / drop
        warnings.append(WarningMessage("hydraulic_flip", "The jet is expected to detach from the wall: less flow, "
                                       "a smooth jet and poor atomization.", "warning"))
    elif number < inception and cavitating < attached:
        coefficient, regime = cavitating, "cavitating"
        throat = sqrt(2.0 * (p1 - pv) / rho)
        velocity = throat - (p2 - pv) / (rho * contraction * throat)
        sensitivity = 0.0
    else:
        coefficient, regime = attached, "attached"
        velocity = coefficient * ideal
        sensitivity = 0.5 * p2 / drop * (1.0 + _viscous_term(orifice, reynolds) * attached)
    mass_flow = coefficient * area * rho * ideal
    return OrificeFlow(
        regime=regime, discharge_coefficient=coefficient, mass_flow_kg_s=mass_flow, jet_velocity_m_s=velocity,
        jet_diameter_m=sqrt(4.0 * mass_flow / (pi * rho * velocity)), reynolds_number=reynolds,
        cavitation_number=number, inception_number=inception, flip_number=flip,
        chamber_pressure_sensitivity=sensitivity, warnings=tuple(warnings))


@numeric_range_guard("mass_flow_kg_s")
def orifice_diameters_for_mass_flow(
        liquid: OrificeLiquid, *, mass_flow_kg_s: float, upstream_pressure_pa: float, chamber_pressure_pa: float,
        length_over_diameter: float,
        inlet_radius_over_diameter: float = 0.0) -> tuple[tuple[PlainOrifice, OrificeFlow], ...]:
    """Holes that pass a stated flow, each in the regime in which it then runs.

    A larger hole has a larger Reynolds number and can cavitate or flip where a
    smaller one does not, and it then passes less than just before. One flow
    can therefore belong to several diameters; all consistent ones are
    returned.

    Parameters
    ----------
    liquid : OrificeLiquid
    mass_flow_kg_s : float
        Flow of one hole.
    upstream_pressure_pa, chamber_pressure_pa : float
    length_over_diameter : float
    inlet_radius_over_diameter : float, optional

    Returns
    -------
    tuple of (PlainOrifice, OrificeFlow)
        Ordered by diameter; never empty.
    """
    target = positive(mass_flow_kg_s, "mass_flow_kg_s")
    ratio = positive(length_over_diameter, "length_over_diameter")
    rounding = nonnegative(inlet_radius_over_diameter, "inlet_radius_over_diameter")

    def build(diameter: float) -> tuple[PlainOrifice, OrificeFlow]:
        hole = PlainOrifice(diameter, ratio * diameter, rounding * diameter)
        return hole, plain_orifice_flow(hole, liquid, upstream_pressure_pa=upstream_pressure_pa,
                                        chamber_pressure_pa=chamber_pressure_pa)

    # Each regime fixes Cd as a function of the diameter; Cd <= 1 gives the first guess.
    _, first = build(1.0)
    flux = first.mass_flow_kg_s / (first.discharge_coefficient * 0.25 * pi)  # rho sqrt(2 dp/rho)
    smallest = sqrt(4.0 * target / (pi * flux))
    found: list[tuple[PlainOrifice, OrificeFlow]] = []
    regimes: tuple[OrificeRegime, ...] = ("attached", "cavitating", "flipped")
    for regime in regimes:
        diameter = smallest
        for _ in range(200):
            coefficient = _coefficient_of(regime, PlainOrifice(diameter, ratio * diameter, rounding * diameter),
                                          first.reynolds_number * diameter, first.cavitation_number)
            following = smallest / sqrt(coefficient)
            if abs(following - diameter) <= 4e-16 * diameter:
                break
            diameter = following
        candidate = build(diameter)
        if candidate[1].regime == regime:
            found.append(candidate)
    if not found:
        raise ConvergenceError("No consistent regime was found for this flow.", field="mass_flow_kg_s")
    return tuple(sorted(found, key=lambda item: item[0].diameter_m))
