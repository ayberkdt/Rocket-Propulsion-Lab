"""Pressure-swirl (simplex) injector: flow, film, spray angle, sizing and dynamic response.

Liquid enters a vortex chamber through ``n`` tangential channels, rotates
around a gas core and leaves the nozzle as a hollow cone.

*Steady flow.* With angular momentum conserved, the Bernoulli equation at the
gas core and the largest flow the nozzle can pass (Abramovich's principle), an
inviscid injector depends on one number, ``A = R_in R_n/(n r_in^2)`` [1]_::

    A = sqrt(2) (1 - phi)/phi^(3/2),    mu = sqrt(phi^3/(2 - phi)),
    sin(alpha) = 2 mu A/(1 + sqrt(1 - phi))

``phi`` is the liquid fraction of the nozzle section, ``mu`` the discharge
coefficient and ``alpha`` the half-angle at the mean film radius after the
film pressure has relaxed. Wall friction lowers the angular momentum; it is
represented by ``1/A_eq = 1/A + (lambda/2)(R_in/R_n - 1)`` with the friction
factor ``lambda`` at the channel Reynolds number, and losses in the channels by
``xi rho u_in^2/2``. The source uses Blasius's law for ``lambda``; above its
range, which cryogenic liquids exceed, the smooth-pipe Colebrook law replaces it.

*Dynamic response.* :func:`swirl_injector_response` gives the relative flow
oscillation at the nozzle exit for a relative oscillation of the pressure
drop. It is derived here from the linearised long-wave equations of the film
(``docs/INJECTOR_ELEMENTS.md``): surface waves ``w +- c`` with ``c^2 = (R^2 -
r^2) Gamma^2/(2 r^4)``, a swirl wave carried at ``w``, channel inertia at the
head end and a nozzle that always passes its largest flow. It has the
mechanisms of the swirl-injector dynamics of Bazarov and Yang [2]_, whose
formulas were not available for comparison. The liquid of a real film does not
all move at the same velocity, which spreads the arrival of the swirl wave; a
stated relative spread ``sigma`` of its transit time ``tau`` multiplies it by
``exp((s sigma tau)^2/2)``, the transfer function of normally distributed
delays used for convected swirl waves in burners [3]_. The algebra is verified against
a numerical linearisation of the nonlinear film equations and of the
largest-flow condition; the model has not been validated with an experiment.

Limits: inviscid long waves on a film of uniform axial velocity; without a
spread the swirl wave reaches the nozzle as a sharp front and the response has
narrow peaks that a real injector will not show; the friction formula is a
correction, not a boundary layer solution; gas-core acoustics, waves on the
free sheet and film breakup are not represented.

References
----------
.. [1] SWIRL-THESIS-CORE-304993753. Thesis on swirl injector dynamics in the
       CORE repository (title page not read), Sects. 2.3-2.4: Abramovich's
       theory and its friction correction,
       https://core.ac.uk/download/304993753.pdf
.. [2] BAZAROV-YANG-1998. V. G. Bazarov and V. Yang, "Liquid-Propellant Rocket
       Engine Injector Dynamics", J. Propulsion and Power 14(5), 797-806,
       1998 (bibliographic citation).
.. [3] KOMAREK-POLIFKE-2010. T. Komarek and W. Polifke, "Impact of Swirl
       Fluctuations on the Flame Response of a Perfectly Premixed Swirl
       Burner", J. Engineering for Gas Turbines and Power 132(6), 061503,
       2010 (bibliographic citation).
"""

from __future__ import annotations

import cmath
from collections.abc import Callable
from dataclasses import dataclass
from math import asin, degrees, log1p, pi, radians, sin, sqrt

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.metadata import ModelMetadata, ValidityRange, WarningMessage
from rocket_propulsion.core.validation import numeric_range_guard
from rocket_propulsion.heat_transfer.convection import colebrook_friction_factor

from ._checks import counting, nonnegative, positive

__all__ = [
    "SWIRL_METADATA",
    "SwirlFlow",
    "SwirlInjector",
    "SwirlResponse",
    "design_swirl_injector",
    "ideal_filling_fraction",
    "swirl_injector_flow",
    "swirl_injector_response",
    "swirl_resonance_function",
]

SWIRL_METADATA = ModelMetadata(
    model="pressure-swirl injector: Abramovich flow and linear film dynamics", version="1.0",
    assumptions=(
        "Free vortex around a gas core at chamber pressure; uniform axial velocity in the film",
        "The nozzle passes the largest flow possible (critical film)",
        "Friction lowers the angular momentum through the smooth-pipe friction factor of the channels",
        "Dynamics: small long waves on the film, quasi-steady critical nozzle entrance",
    ),
    units={"length": "m", "pressure": "Pa", "mass_flow": "kg/s", "angle": "deg", "frequency": "Hz"},
    validity=(ValidityRange("inlet_reynolds_number", 4.0e3, 1.0e7, "1"),),
    references=("SWIRL-THESIS-CORE-304993753", "BAZAROV-YANG-1998", "KOMAREK-POLIFKE-2010"),
)


@dataclass(frozen=True, slots=True)
class SwirlInjector:
    """Geometry of a simplex injector.

    Attributes
    ----------
    nozzle_radius_m, nozzle_length_m : float
        ``R_n`` and ``L_n``.
    inlet_count : int
        Number ``n`` of tangential channels.
    inlet_radius_m, inlet_length_m : float
        Channel radius ``r_in`` and length.
    inlet_arm_m : float
        ``R_in``: distance of the channel axis from the injector axis.
    chamber_length_m : float
        Length of the vortex chamber from the channels to the nozzle.
    """

    nozzle_radius_m: float
    nozzle_length_m: float
    inlet_count: int
    inlet_radius_m: float
    inlet_length_m: float
    inlet_arm_m: float
    chamber_length_m: float

    def __post_init__(self) -> None:
        for name in ("nozzle_radius_m", "inlet_radius_m", "inlet_arm_m"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        for name in ("nozzle_length_m", "inlet_length_m", "chamber_length_m"):
            object.__setattr__(self, name, nonnegative(getattr(self, name), name))
        object.__setattr__(self, "inlet_count", counting(self.inlet_count, "inlet_count", 1, 64))
        if self.inlet_arm_m <= self.inlet_radius_m:
            raise DomainError("The channels must be tangential: the arm must exceed the channel radius.",
                              field="inlet_arm_m")
        if self.chamber_radius_m < self.nozzle_radius_m:
            raise DomainError("The vortex chamber is narrower than the nozzle.", field="inlet_arm_m")

    @property
    def chamber_radius_m(self) -> float:
        """``R_in + r_in``: the channels touch the chamber wall."""
        return self.inlet_arm_m + self.inlet_radius_m

    @property
    def geometric_constant(self) -> float:
        """``A = R_in R_n/(n r_in^2)``."""
        return self.inlet_arm_m * self.nozzle_radius_m / (self.inlet_count * self.inlet_radius_m ** 2)


@dataclass(frozen=True, slots=True)
class SwirlFlow:
    """Steady flow of a swirl injector.

    Attributes
    ----------
    mass_flow_kg_s, discharge_coefficient : float
        ``mu`` is referred to the nozzle area and includes friction and channel
        loss.
    ideal_discharge_coefficient : float
        Inviscid value of the same geometry.
    effective_constant, filling_fraction : float
        ``A_eq`` after friction and ``phi``.
    film_thickness_m : float
        Film in the nozzle, ``R_n (1 - sqrt(1 - phi))``.
    spray_half_angle_deg : float
    nozzle_axial_velocity_m_s, inlet_velocity_m_s : float
    chamber_core_radius_m, chamber_axial_velocity_m_s : float
        Gas core and film velocity in the vortex chamber.
    inlet_reynolds_number, friction_factor : float
        ``Re_in`` with the equivalent channel diameter ``2 r_in sqrt(n)``, and
        ``lambda``.
    circulation_m2_s : float
        ``Gamma = u_theta r`` of the film.
    warnings : tuple of WarningMessage

    References
    ----------
    .. [1] SWIRL-THESIS-CORE-304993753. Sects. 2.3-2.4,
           https://core.ac.uk/download/304993753.pdf
    """

    mass_flow_kg_s: float
    discharge_coefficient: float
    ideal_discharge_coefficient: float
    effective_constant: float
    filling_fraction: float
    film_thickness_m: float
    spray_half_angle_deg: float
    nozzle_axial_velocity_m_s: float
    inlet_velocity_m_s: float
    chamber_core_radius_m: float
    chamber_axial_velocity_m_s: float
    inlet_reynolds_number: float
    friction_factor: float
    circulation_m2_s: float
    warnings: tuple[WarningMessage, ...]


def ideal_filling_fraction(constant: float) -> float:
    """``phi`` of ``A = sqrt(2) (1 - phi)/phi^(3/2)`` [1]_; 1 for ``A = 0``.

    References
    ----------
    .. [1] SWIRL-THESIS-CORE-304993753. Sect. 2.3,
           https://core.ac.uk/download/304993753.pdf
    """
    value = nonnegative(constant, "constant")
    lower, upper = 0.0, 1.0
    for _ in range(200):
        middle = 0.5 * (lower + upper)
        if middle in (lower, upper):
            break
        if sqrt(2.0) * (1.0 - middle) > value * middle ** 1.5:
            lower = middle
        else:
            upper = middle
    return upper


def _ideal_discharge(filling: float) -> float:
    return sqrt(filling ** 3 / (2.0 - filling))


def _sine_of_half_angle(filling: float) -> float:
    empty = 1.0 - filling
    return 2.0 * sqrt(2.0) * empty / (sqrt(2.0 - filling) * (1.0 + sqrt(empty)))


def _friction_factor(reynolds: float) -> float:
    """Blasius's law, and above ``Re`` of about 7e4 the Colebrook law of a smooth pipe, which is then larger."""
    blasius = 0.3164 / reynolds ** 0.25
    if reynolds <= 2.0e4:
        return blasius
    return max(blasius, colebrook_friction_factor(reynolds, 0.0).value)


@numeric_range_guard("pressure_drop_pa")
def swirl_injector_flow(injector: SwirlInjector, *, pressure_drop_pa: float, density_kg_m3: float,
                        viscosity_pa_s: float, inlet_loss_coefficient: float) -> SwirlFlow:
    """Flow, film and spray angle of a given injector [1]_.

    Parameters
    ----------
    injector : SwirlInjector
    pressure_drop_pa : float
        Manifold minus chamber pressure.
    density_kg_m3 : float
    viscosity_pa_s : float
        0 gives the inviscid injector.
    inlet_loss_coefficient : float
        ``xi`` of the tangential channels, referred to their velocity head.

    Returns
    -------
    SwirlFlow

    References
    ----------
    .. [1] SWIRL-THESIS-CORE-304993753. Sects. 2.3-2.4,
           https://core.ac.uk/download/304993753.pdf
    """
    if not isinstance(injector, SwirlInjector):
        raise DomainError("injector must be a SwirlInjector.", field="injector")
    drop = positive(pressure_drop_pa, "pressure_drop_pa")
    rho = positive(density_kg_m3, "density_kg_m3")
    mu = nonnegative(viscosity_pa_s, "viscosity_pa_s")
    loss = nonnegative(inlet_loss_coefficient, "inlet_loss_coefficient")
    geometric = injector.geometric_constant
    arm = injector.inlet_arm_m / injector.nozzle_radius_m
    throat = pi * injector.nozzle_radius_m ** 2
    channels = injector.inlet_count * pi * injector.inlet_radius_m ** 2
    ideal_speed = sqrt(2.0 * drop / rho)

    def solve(friction: float) -> tuple[float, float, float, float]:
        effective = geometric / (1.0 + 0.5 * friction * geometric * (arm - 1.0))
        filling = ideal_filling_fraction(effective)
        ideal = _ideal_discharge(filling)
        coefficient = ideal / sqrt(1.0 + loss * (ideal * geometric / arm) ** 2)
        return effective, filling, ideal, coefficient

    friction = 0.0
    reynolds = float("inf")
    for _ in range(200):
        coefficient = solve(friction)[3]
        if mu == 0.0:
            break
        inlet_speed = coefficient * throat * ideal_speed / channels
        reynolds = 2.0 * injector.inlet_radius_m * sqrt(injector.inlet_count) * inlet_speed * rho / mu
        following = _friction_factor(reynolds)
        if abs(following - friction) <= 1e-14 * following:
            break
        friction = following
    else:
        raise ConvergenceError("The friction iteration did not converge.", field="viscosity_pa_s")
    effective, filling, ideal, coefficient = solve(friction)
    volume_flow = coefficient * throat * ideal_speed
    inlet_speed = volume_flow / channels
    # The film feels the angular momentum left after friction.
    head_speed = volume_flow / (ideal * throat)
    circulation = ideal * effective * head_speed * injector.nozzle_radius_m
    core, axial = _chamber_film(circulation, head_speed, volume_flow, injector.chamber_radius_m)

    warnings = []
    if mu > 0.0 and not 4.0e3 <= reynolds <= 1.0e7:
        warnings.append(WarningMessage("outside_friction_range", "The friction correction is meant for turbulent "
                                       "channels, Reynolds numbers of 4e3 to 1e7.", "warning", "viscosity_pa_s"))
    return SwirlFlow(
        mass_flow_kg_s=rho * volume_flow, discharge_coefficient=coefficient,
        ideal_discharge_coefficient=_ideal_discharge(ideal_filling_fraction(geometric)),
        effective_constant=effective, filling_fraction=filling,
        film_thickness_m=injector.nozzle_radius_m * filling / (1.0 + sqrt(1.0 - filling)),
        spray_half_angle_deg=degrees(asin(min(_sine_of_half_angle(filling), 1.0))),
        nozzle_axial_velocity_m_s=volume_flow / (throat * filling), inlet_velocity_m_s=inlet_speed,
        chamber_core_radius_m=core, chamber_axial_velocity_m_s=axial, inlet_reynolds_number=reynolds,
        friction_factor=friction, circulation_m2_s=circulation, warnings=tuple(warnings))


def _chamber_film(circulation: float, head_speed: float, volume_flow: float, radius: float) -> tuple[float, float]:
    """Core radius and axial velocity of the slow (subcritical) film in the vortex chamber."""
    smallest = circulation / head_speed  # swirl takes the whole head
    if smallest >= radius:
        raise DomainError("The vortex chamber is narrower than its gas core.", field="inlet_arm_m")

    def excess(core: float) -> float:
        axial = volume_flow / (pi * (radius - core) * (radius + core))
        return axial * axial + (circulation / core) ** 2 - head_speed * head_speed

    def critical(core: float) -> bool:
        """True beyond the core radius at which the axial velocity reaches the wave speed."""
        axial = volume_flow / (pi * (radius - core) * (radius + core))
        return axial * axial >= (radius - core) * (radius + core) * circulation ** 2 / (2.0 * core ** 4)

    if smallest == 0.0:
        return 0.0, volume_flow / (pi * radius * radius)
    lower, upper = smallest, radius * (1.0 - 1e-12)
    for _ in range(200):
        middle = 0.5 * (lower + upper)
        if middle in (lower, upper):
            break
        if critical(middle):
            upper = middle
        else:
            lower = middle
    choking = lower
    if excess(choking) > 0.0:
        raise DomainError("The vortex chamber is too narrow for this flow; its film would choke before the nozzle.",
                          code="chamber_film_chokes", field="inlet_arm_m")
    lower, upper = smallest, choking
    for _ in range(200):
        middle = 0.5 * (lower + upper)
        if middle in (lower, upper):
            break
        if excess(middle) > 0.0:
            lower = middle
        else:
            upper = middle
    core = 0.5 * (lower + upper)
    return core, volume_flow / (pi * (radius - core) * (radius + core))


@numeric_range_guard("mass_flow_kg_s")
def design_swirl_injector(*, mass_flow_kg_s: float, pressure_drop_pa: float, density_kg_m3: float,
                          viscosity_pa_s: float, spray_half_angle_deg: float, inlet_count: int,
                          inlet_arm_ratio: float, inlet_loss_coefficient: float, inlet_length_ratio: float,
                          chamber_length_ratio: float, nozzle_length_ratio: float) -> tuple[SwirlInjector, SwirlFlow]:
    """Injector that passes a stated flow with a stated spray angle.

    The angle fixes ``phi`` and ``A_eq``; friction, channel loss and the size of
    the channels follow by iteration, and the result is returned with its own
    analysis by :func:`swirl_injector_flow`.

    Parameters
    ----------
    mass_flow_kg_s, pressure_drop_pa, density_kg_m3, viscosity_pa_s : float
    spray_half_angle_deg : float
        Between 0 and 90 degrees.
    inlet_count : int
    inlet_arm_ratio : float
        ``R_in/R_n``.
    inlet_loss_coefficient : float
    inlet_length_ratio : float
        Channel length over channel diameter.
    chamber_length_ratio : float
        Vortex chamber length over its diameter.
    nozzle_length_ratio : float
        Nozzle length over nozzle diameter.

    Returns
    -------
    tuple of SwirlInjector and SwirlFlow

    Raises
    ------
    DomainError
        ``spray_angle_unreachable`` when friction takes more angular momentum
        than the angle needs.
    """
    flow = positive(mass_flow_kg_s, "mass_flow_kg_s")
    drop = positive(pressure_drop_pa, "pressure_drop_pa")
    rho = positive(density_kg_m3, "density_kg_m3")
    mu = nonnegative(viscosity_pa_s, "viscosity_pa_s")
    angle = positive(spray_half_angle_deg, "spray_half_angle_deg")
    if angle >= 90.0:
        raise DomainError("spray_half_angle_deg must be below 90.", field="spray_half_angle_deg")
    count = counting(inlet_count, "inlet_count", 1, 64)
    arm = positive(inlet_arm_ratio, "inlet_arm_ratio")
    loss = nonnegative(inlet_loss_coefficient, "inlet_loss_coefficient")
    target = sin(radians(angle))
    lower, upper = 0.0, 1.0
    for _ in range(200):
        middle = 0.5 * (lower + upper)
        if middle in (lower, upper):
            break
        if _sine_of_half_angle(middle) > target:
            lower = middle
        else:
            upper = middle
    filling = 0.5 * (lower + upper)
    needed = sqrt(2.0) * (1.0 - filling) / filling ** 1.5
    ideal = _ideal_discharge(filling)
    speed = sqrt(2.0 * rho * drop)
    friction = 0.0
    for _ in range(300):
        inverse = 1.0 / needed - 0.5 * friction * (arm - 1.0)
        if inverse <= 0.0:
            raise DomainError("Friction leaves less swirl than this spray angle needs; lower the arm ratio.",
                              code="spray_angle_unreachable", field="spray_half_angle_deg")
        geometric = 1.0 / inverse
        coefficient = ideal / sqrt(1.0 + loss * (ideal * geometric / arm) ** 2)
        nozzle = sqrt(flow / (pi * coefficient * speed))
        channel = nozzle * sqrt(arm / (count * geometric))
        if mu == 0.0:
            break
        reynolds = 2.0 * flow / (pi * channel * sqrt(count) * mu)
        following = _friction_factor(reynolds)
        if abs(following - friction) <= 1e-14 * following:
            break
        friction = following
    else:
        raise ConvergenceError("The sizing iteration did not converge.", field="viscosity_pa_s")
    injector = SwirlInjector(
        nozzle_radius_m=nozzle, nozzle_length_m=2.0 * nozzle * nonnegative(nozzle_length_ratio, "nozzle_length_ratio"),
        inlet_count=count, inlet_radius_m=channel,
        inlet_length_m=2.0 * channel * nonnegative(inlet_length_ratio, "inlet_length_ratio"),
        inlet_arm_m=arm * nozzle,
        chamber_length_m=2.0 * (arm * nozzle + channel) * nonnegative(chamber_length_ratio, "chamber_length_ratio"))
    return injector, swirl_injector_flow(
        injector, pressure_drop_pa=drop, density_kg_m3=rho, viscosity_pa_s=mu, inlet_loss_coefficient=loss)


# ---------------------------------------------------------------------------
# Dynamic response
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SwirlResponse:
    """Response of the flow at the nozzle exit to the pressure drop at one ``s``.

    Attributes
    ----------
    response : complex
        ``(m'/m)/(dp'/dp)``; 1/2 for slow changes.
    inlet_response : complex
        The same for the flow through the channels.
    surface_wave_speed_m_s : float
        ``c`` on the film of the vortex chamber.
    """

    response: complex
    inlet_response: complex
    surface_wave_speed_m_s: float


def _swirl_weight(outer: float, core: float) -> float:
    """``1/r^2`` minus the area average of ``1/r'^2`` over the film."""
    thickness = (outer - core) * (outer + core)
    return 1.0 / (core * core) - log1p(thickness / (core * core)) / thickness


def _film_equations(injector: SwirlInjector, flow: SwirlFlow, s: complex, loss: float,
                    spread: float) -> list[list[complex]]:
    """Three equations for the relative wave amplitudes ``(a_+, a_-, v)``, one row each.

    ``a_+-`` are ``dS/S`` of the two surface waves at the head end and ``v`` is
    ``dGamma/Gamma``, equal to the relative channel velocity. Rows: flow rate at the head
    end, unsteady Bernoulli equation there, critical flow at the nozzle entrance. The entries
    are analytic in ``s``.
    """
    gamma, axial = flow.circulation_m2_s, flow.chamber_axial_velocity_m_s
    outer, core = injector.chamber_radius_m, flow.chamber_core_radius_m
    wave = _surface_wave_speed(outer, core, gamma)
    ratio = wave / axial
    # The swirl wave leaves the axial velocity alone and changes the film area.
    swirl_area = -gamma * gamma * _swirl_weight(outer, core) / (wave * wave)
    head_swirl = (gamma / core) ** 2
    speed = flow.inlet_velocity_m_s
    channel = s * injector.inlet_length_m * speed + loss * speed ** 2
    # w dw + c^2 dS/S of the surface waves, with dw = +-c dS/S.
    plus, minus = wave * (axial + wave), wave * (wave - axial)
    # Critical entrance: (dQ/Q) u_n^2 = w dw + c^2 dS/S + Gamma^2 (1/r_k^2 - 1/r_n^2) v.
    square = flow.nozzle_axial_velocity_m_s ** 2
    nozzle_core = injector.nozzle_radius_m * sqrt(1.0 - flow.filling_fraction)
    carried = _film_transfer(injector, flow, s, wave, spread)
    return [
        [1.0 + ratio + 0j, 1.0 - ratio + 0j, swirl_area - 1.0 + 0j],
        [plus + 0j, minus + 0j, head_swirl + wave * wave * swirl_area + channel],
        [(plus - (1.0 + ratio) * square) * carried[0], (minus - (1.0 - ratio) * square) * carried[1],
         (head_swirl + (wave * wave - square) * swirl_area - (gamma / nozzle_core) ** 2) * carried[2]]]


def _surface_wave_speed(outer: float, core: float, circulation: float) -> float:
    return circulation / (core * core) * sqrt(0.5 * (outer - core) * (outer + core))


def _film_transfer(injector: SwirlInjector, flow: SwirlFlow, s: complex, wave: float,
                   spread: float) -> tuple[complex, complex, complex]:
    """Factors of the three waves from the head end to the nozzle entrance."""
    length, axial = injector.chamber_length_m, flow.chamber_axial_velocity_m_s
    return (cmath.exp(-s * length / (axial + wave)), cmath.exp(s * length / (wave - axial)),
            _spread_delay(s * length / axial, spread))


def _spread_delay(phase: complex, spread: float) -> complex:
    """Mean of ``exp(-s T)`` over normally distributed delays, ``phase = s <T>``."""
    return cmath.exp(-phase + 0.5 * (spread * phase) ** 2)


def _determinant(m: list[list[complex]]) -> complex:
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def swirl_resonance_function(injector: SwirlInjector, flow: SwirlFlow, *, inlet_loss_coefficient: float,
                             transit_spread: float) -> Callable[[complex], complex]:
    """Analytic function whose zeros are the free oscillations of the film.

    They are the poles of :func:`swirl_injector_response`.

    Parameters
    ----------
    injector : SwirlInjector
    flow : SwirlFlow
    inlet_loss_coefficient, transit_spread : float
        As in :func:`swirl_injector_response`.

    Returns
    -------
    callable
        Of the complex frequency ``s``.
    """
    if not isinstance(injector, SwirlInjector) or not isinstance(flow, SwirlFlow):
        raise DomainError("A SwirlInjector and its SwirlFlow are needed.", field="injector")
    loss = nonnegative(inlet_loss_coefficient, "inlet_loss_coefficient")
    spread = nonnegative(transit_spread, "transit_spread")
    scale = flow.nozzle_axial_velocity_m_s ** 4
    return lambda s: _determinant(_film_equations(injector, flow, s, loss, spread)) / scale


@numeric_range_guard("s")
def swirl_injector_response(injector: SwirlInjector, flow: SwirlFlow, s: complex, *, density_kg_m3: float,
                            inlet_loss_coefficient: float, transit_spread: float) -> SwirlResponse:
    """Linear response of a swirl injector to a chamber pressure oscillation.

    The supply pressure is constant and the gas core follows the chamber
    pressure without delay. The four unknowns, two surface waves, the swirl
    wave and the channel velocity, are found from the flow rate, the angular
    momentum and the unsteady Bernoulli equation at the head end and the
    critical flow into the nozzle. In the nozzle, where the film moves at its
    own wave speed, the surface part of the flow oscillation travels at twice
    the film velocity and the swirl part with it.

    Parameters
    ----------
    injector : SwirlInjector
    flow : SwirlFlow
        Steady state of the same injector.
    s : complex
        ``alpha + i omega`` in 1/s; 0 gives the quasi-steady value.
    density_kg_m3 : float
    inlet_loss_coefficient : float
        Same value as used for ``flow``.
    transit_spread : float
        ``sigma``: standard deviation of the transit time of the swirl wave over
        its mean. 0 is the uniform film; no measured value for injectors is
        known to the author of this module, so it has to be stated.

    Returns
    -------
    SwirlResponse
    """
    if not isinstance(injector, SwirlInjector) or not isinstance(flow, SwirlFlow):
        raise DomainError("A SwirlInjector and its SwirlFlow are needed.", field="injector")
    value = complex(s)
    if not cmath.isfinite(value):
        raise DomainError("s must be finite.", field="s")
    rho = positive(density_kg_m3, "density_kg_m3")
    loss = nonnegative(inlet_loss_coefficient, "inlet_loss_coefficient")
    spread = nonnegative(transit_spread, "transit_spread")
    gamma = flow.circulation_m2_s
    wave = _surface_wave_speed(injector.chamber_radius_m, flow.chamber_core_radius_m, gamma)
    # Forcing: the pressure drop oscillation over the density, relative to the drop itself.
    forcing = _film_head(injector, flow, rho) + 0.5 * loss * flow.inlet_velocity_m_s ** 2
    m = _film_equations(injector, flow, value, loss, spread)
    determinant = _determinant(m)
    if determinant == 0:
        raise DomainError("The film is at a resonance; its response is infinite.", code="resonance", field="s")
    # Cramer's rule for the right-hand side (0, forcing, 0).
    scale = forcing / determinant
    a_plus = scale * (m[0][2] * m[2][1] - m[0][1] * m[2][2])
    a_minus = scale * (m[0][0] * m[2][2] - m[0][2] * m[2][0])
    turning = scale * (m[0][1] * m[2][0] - m[0][0] * m[2][1])
    carried = _film_transfer(injector, flow, value, wave, spread)
    swirl_area = 1.0 + m[0][2]
    entering = m[0][0] * a_plus * carried[0] + m[0][1] * a_minus * carried[1] + swirl_area * turning * carried[2]
    # Nozzle film: critical, so the surface waves run at 2 u and 0.
    speed = flow.nozzle_axial_velocity_m_s
    nozzle_core = injector.nozzle_radius_m * sqrt(1.0 - flow.filling_fraction)
    swirl_part = -gamma * gamma * _swirl_weight(injector.nozzle_radius_m, nozzle_core) / (speed * speed) * (
        turning * carried[2])
    delay = value * injector.nozzle_length_m / speed
    leaving = (entering - swirl_part) * cmath.exp(-0.5 * delay) + swirl_part * _spread_delay(delay, spread)
    return SwirlResponse(leaving, turning, wave)


def _film_head(injector: SwirlInjector, flow: SwirlFlow, rho: float) -> float:
    """Head of the film, ``V^2/2``, behind the channel losses."""
    speed = flow.mass_flow_kg_s / rho / (pi * injector.nozzle_radius_m ** 2 * _ideal_discharge(flow.filling_fraction))
    return 0.5 * speed * speed
