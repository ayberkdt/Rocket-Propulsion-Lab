"""Gas posts: injector tubes that carry a propellant as hot or cold gas at high speed.

The oxidizer post of an oxygen-rich staged-combustion engine, or the gas core of
a gas-centred element, is a tube of length ``L`` full of gas moving at a Mach
number of 0.2 to 0.5. It differs from the liquid passage of
:mod:`.element_dynamics` in three ways:

* the mean flow carries the waves, so that the round trip takes
  ``2 L/(c (1 - M^2))`` and the ends reflect less;
* the jet has momentum. Where it spreads over the chamber section the
  pressure recovers by ``sigma (1 - sigma) rho u^2``, with ``sigma`` the share of
  the section taken by the posts, so the pressure at the post exit is not that
  of the chamber;
* the gas pushes the chamber gas aside before it burns.

Model. Plane waves ``p' = P_+ e^{-s x/(c + u)} + P_- e^{s x/(c - u)}`` in a frictionless
tube. The inlet at ``x = -L`` is a choked slot, through which mass flow and
stagnation temperature stay constant, or a plenum at constant stagnation
pressure and temperature behind a loss of ``K`` velocity heads. Either leaves an
entropy wave ``rho_e' c^2 = g (1 - M y) p'`` in the gas, which drifts to the exit with the
flow. ``g = beta c^2/c_p`` is the Grueneisen parameter: at constant stagnation enthalpy
``T s' = -(1 - M y) p'/rho``, and ``rho_e' = -(rho beta/c_p) T s'``. In an ideal gas it is
``gamma - 1``; in a cold dense gas it is not. With the admittance ``y`` of the inlet,
``-rho c u'/p'``, and ``gamma = rho c^2/p``::

    choked:  y = (1 + g) M/(1 + g M^2)                 plenum:  y = 1/(M (1 + K))
    E(s) = (1 - y)/(1 + y) exp(-2 s L/(c (1 - M^2)))
    W(s) = 2 g (1 - M y)/(1 + y) exp(-s L/(c - u) - s L/u)
    D(s) = (1 + E)(1 + k M^2) - 2 k M (1 - E) + k M^2 W,        k = sigma (1 - sigma)
    G(s) = -(p/m)(m_i'/p') = (m_i/m) ((1 - E) - M (1 + E) - M W)/(gamma M D)

``p'`` in ``G`` is the chamber pressure after the jets have spread; the zeros of
``D`` are the resonances of the post on an open chamber. A choked inlet makes
the post a quarter-wave resonator, a plenum a half-wave one. Behind a choked
inlet ``G`` vanishes for slow changes, as it must. The entropy wave changes the
mass flow but takes no volume, so the volume pushed into the chamber follows
from ``G`` without ``M W``.

Limits: linear plane waves, no friction or heat transfer in the post, an
entropy wave that is not dispersed on its way, jets that spread over a distance
much shorter than the wavelength in the chamber.

References
----------
.. [1] NASA-SP-194-1972. NASA SP-194, 1972, Sect. 5.4.1, pp. 241-243,
       https://ntrs.nasa.gov/citations/19720026079
.. [2] YU-2011-CVRC. Y. C. Yu et al., Progress in Propulsion Physics 2, 297-316,
       2011,
       https://www.eucass-proceedings.eu/articles/eucass/pdf/2012/01/eucass2p297.pdf
"""

from __future__ import annotations

import cmath
from dataclasses import dataclass
from math import log
from typing import Literal

from rocket_propulsion.acoustics.combustion_response import InjectionStream
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.metadata import ModelMetadata, ValidityRange

from ._checks import at_most, counting, nonnegative, positive

__all__ = ["GAS_POST_METADATA", "GasPost", "PostMode", "gas_post_modes", "gas_post_stream"]

GAS_POST_METADATA = ModelMetadata(
    model="acoustics of gas posts with mean flow", version="1.0",
    assumptions=(
        "Linear plane waves in a straight frictionless tube with a uniform subsonic flow",
        "Choked inlet slot, or a plenum at constant stagnation pressure",
        "Entropy waves from the inlet drift to the exit without dispersion",
        "The jets spread over the chamber section within a short distance and burn later",
    ),
    units={"length": "m", "area": "m^2", "frequency": "Hz", "admittance": "1"},
    validity=(ValidityRange("post_mach_number", 0.0, 0.7, "1"),),
    references=("NASA-SP-194-1972", "YU-2011-CVRC"),
)

PostInlet = Literal["choked", "plenum"]


@dataclass(frozen=True, slots=True)
class GasPost:
    """Equal gas posts in parallel.

    Attributes
    ----------
    count : int
        Number of posts.
    length_m, area_m2 : float
        Length from the inlet to the injector face, and section of one post.
    density_kg_m3, sound_speed_m_s, gamma : float
        Gas in the post, ``gamma`` being ``rho c^2/p``.
    mass_flow_kg_s : float
        Flow of all posts together.
    inlet : {"choked", "plenum"}
    inlet_loss_coefficient : float
        ``K`` of a plenum inlet, in velocity heads of the post; not used with a
        choked one.
    gruneisen : float or None
        ``g``; None for an ideal gas, ``gamma - 1``.
    """

    count: int
    length_m: float
    area_m2: float
    density_kg_m3: float
    sound_speed_m_s: float
    gamma: float
    mass_flow_kg_s: float
    inlet: PostInlet = "choked"
    inlet_loss_coefficient: float = 0.0
    gruneisen: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "count", counting(self.count, "count", 1, 100000))
        for name in ("length_m", "area_m2", "density_kg_m3", "sound_speed_m_s", "gamma", "mass_flow_kg_s"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        object.__setattr__(self, "inlet_loss_coefficient", nonnegative(
            self.inlet_loss_coefficient, "inlet_loss_coefficient"))
        if self.gruneisen is not None:
            object.__setattr__(self, "gruneisen", positive(self.gruneisen, "gruneisen"))
        elif self.gamma <= 1.0:
            raise DomainError("gamma of an ideal gas must exceed 1.", field="gamma")
        if self.inlet not in ("choked", "plenum"):
            raise InputError("inlet must be 'choked' or 'plenum'.", field="inlet")
        if self.mach_number > 0.7:
            raise DomainError("The post flows at a Mach number above 0.7, outside the model.", field="area_m2",
                              details={"mach_number": self.mach_number})

    @property
    def velocity_m_s(self) -> float:
        """Mean velocity in a post."""
        return self.mass_flow_kg_s / (self.count * self.density_kg_m3 * self.area_m2)

    @property
    def mach_number(self) -> float:
        """Mean Mach number in a post."""
        return self.velocity_m_s / self.sound_speed_m_s

    @property
    def entropy_factor(self) -> float:
        """``g``, of the stated gas or of an ideal one."""
        return self.gamma - 1.0 if self.gruneisen is None else self.gruneisen

    @property
    def inlet_admittance(self) -> float:
        """``-rho c u'/p'`` of the inlet."""
        mach, factor = self.mach_number, self.entropy_factor
        if self.inlet == "choked":
            return (1.0 + factor) * mach / (1.0 + factor * mach * mach)
        return 1.0 / (mach * (1.0 + self.inlet_loss_coefficient))

    @property
    def inlet_reflection(self) -> float:
        """Pressure reflection coefficient of the inlet, 1 for a closed end and -1 for an open one."""
        return (1.0 - self.inlet_admittance) / (1.0 + self.inlet_admittance)

    def round_trip(self, s: complex) -> complex:
        """``E(s)``: a wave that leaves the exit upstream, on its return."""
        return self.inlet_reflection * cmath.exp(
            -2.0 * s * self.length_m / (self.sound_speed_m_s * (1.0 - self.mach_number ** 2)))

    def entropy_wave(self, s: complex) -> complex:
        """``W(s)``: density carried by the flow to the exit, over that wave."""
        admittance = self.inlet_admittance
        return 2.0 * self.entropy_factor * (1.0 - self.mach_number * admittance) / (1.0 + admittance) * cmath.exp(
            -s * self.length_m * (1.0 / (self.sound_speed_m_s - self.velocity_m_s) + 1.0 / self.velocity_m_s))


@dataclass(frozen=True, slots=True)
class PostMode:
    """Free oscillation of the gas in a post whose exit is at constant pressure.

    Attributes
    ----------
    index : int
    frequency_hz, growth_rate_s : float
        The growth rate is negative.
    """

    index: int
    frequency_hz: float
    growth_rate_s: float


def gas_post_modes(post: GasPost, count: int) -> tuple[PostMode, ...]:
    """Lowest resonances of a post, from ``E(s) = -1``.

    Parameters
    ----------
    post : GasPost
    count : int
        1 to 20.

    Returns
    -------
    tuple of PostMode
        ``(2 k - 1) c (1 - M^2)/(4 L)`` where the inlet reflects like a closed end,
        ``k c (1 - M^2)/(2 L)`` where it reflects like an open one. Empty for an inlet
        that reflects nothing.
    """
    if not isinstance(post, GasPost):
        raise DomainError("post must be a GasPost.", field="post")
    number = counting(count, "count", 1, 20)
    reflection = post.inlet_reflection
    if abs(reflection) < 1e-9:
        return ()
    rate = post.sound_speed_m_s * (1.0 - post.mach_number ** 2) / (2.0 * post.length_m)
    return tuple(PostMode(k, rate * ((2 * k - 1) if reflection > 0.0 else 2 * k) / 2.0, rate * log(abs(reflection)))
                 for k in range(1, number + 1))


def gas_post_stream(post: GasPost, *, flow_share: float, chamber_area_m2: float, burned_density_kg_m3: float,
                    time_lag_s: float, interaction_index: float = 1.0,
                    axial_velocity_m_s: float | None = None) -> InjectionStream:
    """Injection stream of gas posts for the chamber modes.

    Parameters
    ----------
    post : GasPost
    flow_share : float
        Flow of the posts over the total propellant flow.
    chamber_area_m2 : float
        Section of the chamber, over which the jets spread.
    burned_density_kg_m3 : float
        Combustion gas at the nozzle entrance. With the density of the post it
        gives the volume that the gas takes before it burns.
    time_lag_s : float
        From the post exit to the flame.
    interaction_index : float, optional
        Relative change of the heat release per relative change of the post
        flow, see :class:`~rocket_propulsion.acoustics.combustion_response.InjectionStream`.
    axial_velocity_m_s : float, optional
        Velocity towards the combustion planes.

    Returns
    -------
    InjectionStream
    """
    if not isinstance(post, GasPost):
        raise DomainError("post must be a GasPost.", field="post")
    share = at_most(flow_share, "flow_share", 1.0)
    sigma = post.count * post.area_m2 / positive(chamber_area_m2, "chamber_area_m2")
    if sigma >= 1.0:
        raise DomainError("The posts are larger than the chamber.", field="chamber_area_m2",
                          details={"area_ratio": sigma})
    mach = post.mach_number
    recovery = sigma * (1.0 - sigma)
    gain = share / (post.gamma * mach)

    def pressure(s: complex) -> complex:
        """Chamber pressure over the amplitude of the wave that leaves the exit upstream."""
        wave = post.round_trip(s)
        return ((1.0 + wave) * (1.0 + recovery * mach * mach) - 2.0 * recovery * mach * (1.0 - wave)
                + recovery * mach * mach * post.entropy_wave(s))

    def volume(s: complex) -> complex:
        wave = post.round_trip(s)
        return gain * ((1.0 - wave) - mach * (1.0 + wave)) / pressure(s)

    def admittance(s: complex) -> complex:
        return volume(s) - gain * mach * post.entropy_wave(s) / pressure(s)

    return InjectionStream(admittance, time_lag_s, pressure, axial_velocity_m_s,
                           post.density_kg_m3 / positive(burned_density_kg_m3, "burned_density_kg_m3"),
                           interaction_index, volume)
