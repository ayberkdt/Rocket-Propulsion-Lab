"""Acoustics of injector passages and their admittance to the chamber.

The liquid column of a coaxial post, or the gas in a fuel annulus, is a small
resonator behind the injector face. When one of its frequencies meets a
chamber mode the injected flow, and one time lag later the heat release,
oscillates strongly: the injection-coupled instability documented for the
DLR BKD chamber [1]_.

A passage is a straight line between a metering orifice at its inlet, fed
from a manifold at constant pressure, and an optional restriction at its
exit. Its injection admittance ``G = -(p_c/m)(m_i'/p')`` is assembled from the
SP-194 relations for orifices and lines [2]_ and combined with a time lag into
an :class:`rocket_propulsion.acoustics.combustion_response.InjectionStream`,
which also carries the resonances of the element.

What the inlet does to the column depends on one number, the ratio of the
orifice resistance to the characteristic impedance of the line::

    r = (2 dp/m_i)/(c/A) = 2 dp/(rho u c)

With ``r < 1`` the inlet reflects like an open end and the column resonates at
``n c/(2 L)``; with ``r > 1`` it reflects like a closed end and the resonances
lie at ``(2 n - 1) c/(4 L)``. Either way the free oscillation decays at ``(c/L)
artanh(min(r, 1/r))``: at ``r = 1`` nothing is reflected and the passage has no
resonance. :func:`matched_pressure_drop` returns that drop.

Limits: linear plane waves at low Mach number, no wall friction, rigid
walls, a manifold large enough to hold its pressure, and equal response of
all elements to the pressure at their own exit.

References
----------
.. [1] ARMBRUSTER-2021-BKD. W. Armbruster, J. S. Hardi and M. Oschwald, in
       "Future Space-Transport-System Components under High Thermal and
       Mechanical Loads", Springer, 2021, pp. 249-263,
       https://core.ac.uk/download/355872142.pdf
.. [2] NASA-SP-194-1972. NASA SP-194, 1972, Sect. 5.4.1, pp. 241-243,
       https://ntrs.nasa.gov/citations/19720026079
"""

from __future__ import annotations

import cmath
from collections.abc import Callable
from dataclasses import dataclass
from math import atanh, pi

from rocket_propulsion.acoustics.combustion_response import InjectionStream
from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.metadata import ModelMetadata
from rocket_propulsion.core.validation import numeric_range_guard

from ._checks import at_most, counting, nonnegative, positive
from .swirl import SwirlFlow, SwirlInjector, swirl_injector_response, swirl_resonance_function

__all__ = [
    "ELEMENT_DYNAMICS_METADATA",
    "InjectorPassage",
    "PassageMode",
    "matched_pressure_drop",
    "orifice_stream",
    "passage_modes",
    "swirl_stream",
]

ELEMENT_DYNAMICS_METADATA = ModelMetadata(
    model="acoustics of injector passages", version="1.0",
    assumptions=(
        "Linear plane waves at low Mach number in a straight frictionless passage with rigid walls",
        "Constant manifold pressure behind the metering orifice",
        "Every element responds to the chamber pressure at its own exit",
    ),
    units={"length": "m", "area": "m^2", "pressure": "Pa", "frequency": "Hz", "admittance": "1"},
    references=("NASA-SP-194-1972", "ARMBRUSTER-2021-BKD"),
)


@dataclass(frozen=True, slots=True)
class InjectorPassage:
    """Equal passages of one propellant, in parallel.

    Attributes
    ----------
    count : int
        Number of elements.
    length_m, area_m2 : float
        Length and section of one passage.
    end_correction_m : float
        Length added at the chamber end for the fluid that oscillates outside
        it; 0 leaves it out.
    density_kg_m3, sound_speed_m_s : float
        Fluid in the passage.
    mass_flow_kg_s : float
        Flow of all elements together.
    inlet_pressure_drop_pa : float
        Drop of the metering orifice; 0 is an open connection to the manifold.
    inlet_inertia_length_m, inlet_area_m2 : float
        Length and section of the metering orifice, for its inertia. The
        section is ignored when the length is 0.
    exit_pressure_drop_pa : float
        Drop of a restriction at the chamber end, 0 for none.
    """

    count: int
    length_m: float
    area_m2: float
    end_correction_m: float
    density_kg_m3: float
    sound_speed_m_s: float
    mass_flow_kg_s: float
    inlet_pressure_drop_pa: float
    inlet_inertia_length_m: float = 0.0
    inlet_area_m2: float = 0.0
    exit_pressure_drop_pa: float = 0.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "count", counting(self.count, "count", 1, 100000))
        for name in ("length_m", "area_m2", "density_kg_m3", "sound_speed_m_s", "mass_flow_kg_s"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        for name in ("end_correction_m", "inlet_pressure_drop_pa", "inlet_inertia_length_m", "inlet_area_m2",
                     "exit_pressure_drop_pa"):
            object.__setattr__(self, name, nonnegative(getattr(self, name), name))
        if self.inlet_inertia_length_m > 0.0 and (self.inlet_area_m2 == 0.0 or self.inlet_pressure_drop_pa == 0.0):
            raise DomainError("The inertia of the metering orifice needs its area and its drop.",
                              field="inlet_area_m2")

    @property
    def velocity_m_s(self) -> float:
        """Mean velocity in a passage."""
        return self.mass_flow_kg_s / (self.count * self.density_kg_m3 * self.area_m2)

    @property
    def inlet_impedance_ratio(self) -> float:
        """``r = 2 dp/(rho u c)`` of the metering orifice."""
        return 2.0 * self.inlet_pressure_drop_pa / (self.density_kg_m3 * self.velocity_m_s * self.sound_speed_m_s)

    @property
    def transit_time_s(self) -> float:
        """Acoustic transit time, end correction included."""
        return (self.length_m + self.end_correction_m) / self.sound_speed_m_s

    @numeric_range_guard("s")
    def admittance(self, s: complex, *, total_mass_flow_kg_s: float, chamber_pressure_pa: float) -> complex:
        """Injection admittance ``G(s) = -(p_c/m)(m_i'/p')`` [1]_.

        Parameters
        ----------
        s : complex
            ``alpha + i omega`` in 1/s.
        total_mass_flow_kg_s, chamber_pressure_pa : float
            ``m`` of both propellants and ``p_c``.

        Returns
        -------
        complex
            Positive real when the flow falls as the chamber pressure rises.

        References
        ----------
        .. [1] NASA-SP-194-1972. NASA SP-194, 1972, Eqs. (5.4.1-2), (5.4.1-9),
               https://ntrs.nasa.gov/citations/19720026079
        """
        value = complex(s)
        if not cmath.isfinite(value) or value == 0:
            raise DomainError("s must be finite and nonzero.", field="s")
        numerator, denominator = self._quotient(value)
        if denominator == 0:
            raise DomainError("The passage is at a resonance; its admittance is infinite.", code="resonance", field="s")
        return numerator / denominator * positive(chamber_pressure_pa, "chamber_pressure_pa") / positive(
            total_mass_flow_kg_s, "total_mass_flow_kg_s")

    def _quotient(self, s: complex) -> tuple[complex, complex]:
        """``-m_i'/p'`` as a quotient of two functions without poles.

        SP-194 Eqs. (5.4.1-2) and (5.4.1-9) with ``tanh`` written as ``sinh/cosh``
        and both sides multiplied out; ``Z_l = c/A`` and ``Z_o = 2 dp/m_i``.
        """
        flow = self.mass_flow_kg_s
        line = self.sound_speed_m_s / (self.count * self.area_m2)
        inlet = 2.0 * self.inlet_pressure_drop_pa / flow + 0j
        if self.inlet_inertia_length_m > 0.0:
            inlet += s * self.inlet_inertia_length_m / (self.count * self.inlet_area_m2)
        argument = s * self.transit_time_s
        cosh, sinh = cmath.cosh(argument), cmath.sinh(argument)
        numerator = cosh + inlet * sinh / line
        denominator = inlet * cosh + line * sinh
        return numerator, denominator + 2.0 * self.exit_pressure_drop_pa / flow * numerator

    def stream(self, *, total_mass_flow_kg_s: float, chamber_pressure_pa: float, time_lag_s: float,
               axial_velocity_m_s: float | None = None) -> InjectionStream:
        """Admittance, resonances and time lag as one injection stream.

        Parameters
        ----------
        total_mass_flow_kg_s, chamber_pressure_pa : float
            As in :meth:`admittance`.
        time_lag_s : float
            From injection to burning.
        axial_velocity_m_s : float, optional
            Velocity towards the combustion planes, see
            :class:`~rocket_propulsion.acoustics.combustion_response.InjectionStream`.

        Returns
        -------
        InjectionStream
        """
        total = positive(total_mass_flow_kg_s, "total_mass_flow_kg_s")
        pressure = positive(chamber_pressure_pa, "chamber_pressure_pa")
        return InjectionStream(
            lambda s: self.admittance(s, total_mass_flow_kg_s=total, chamber_pressure_pa=pressure), time_lag_s,
            lambda s: self._quotient(s)[1], axial_velocity_m_s)


@dataclass(frozen=True, slots=True)
class PassageMode:
    """Free oscillation of a passage that opens into a chamber at constant pressure.

    Attributes
    ----------
    frequency_hz, growth_rate_s : float
        ``growth_rate_s`` is negative or zero.
    inlet : {"open", "closed"}
        Which end the metering orifice resembles.
    """

    frequency_hz: float
    growth_rate_s: float
    inlet: str


def matched_pressure_drop(passage: InjectorPassage) -> float:
    """Metering drop ``rho u c/2`` at which the inlet reflects nothing.

    Parameters
    ----------
    passage : InjectorPassage

    Returns
    -------
    float
    """
    if not isinstance(passage, InjectorPassage):
        raise DomainError("passage must be an InjectorPassage.", field="passage")
    return 0.5 * passage.density_kg_m3 * passage.velocity_m_s * passage.sound_speed_m_s


@numeric_range_guard("passage")
def passage_modes(passage: InjectorPassage, count: int) -> tuple[PassageMode, ...]:
    """First resonances of a passage, with their decay rates.

    They are the poles of :meth:`InjectorPassage.admittance`. For a short
    metering orifice and no exit restriction they are known in closed form
    (module description), which is also the starting point of Newton's method
    for the other cases.

    Parameters
    ----------
    passage : InjectorPassage
    count : int
        Number of modes, 1 to 50.

    Returns
    -------
    tuple of PassageMode

    Raises
    ------
    DomainError
        ``no_resonance`` when the inlet is matched and nothing is reflected.
    """
    if not isinstance(passage, InjectorPassage):
        raise DomainError("passage must be an InjectorPassage.", field="passage")
    number = counting(count, "count", 1, 50)
    ratio, transit = passage.inlet_impedance_ratio, passage.transit_time_s
    reflected = min(ratio, 1.0 / ratio) if ratio > 0.0 else 0.0
    if reflected > 1.0 - 1e-9:
        raise DomainError("The metering orifice is matched to the passage; it has no resonance.",
                          code="no_resonance", field="passage")
    inlet = "open" if ratio < 1.0 else "closed"
    closed_form = passage.inlet_inertia_length_m == 0.0 and passage.exit_pressure_drop_pa == 0.0
    modes = []
    for n in range(1, number + 1):
        turns = n if inlet == "open" else n - 0.5
        s = complex(-atanh(reflected), pi * turns) / transit
        if not closed_form:
            s = _root(lambda value: passage._quotient(value)[1], s)
        modes.append(PassageMode(s.imag / (2.0 * pi), s.real + 0.0, inlet))
    return tuple(modes)


def _root(function: Callable[[complex], complex], start: complex) -> complex:
    s = start
    for _ in range(100):
        h = 1e-6 * abs(s)
        slope = (function(s + h) - function(s - h)) / (2.0 * h)
        if slope == 0:
            break
        step = function(s) / slope
        if abs(step) > 0.1 * abs(s):
            step *= 0.1 * abs(s) / abs(step)
        s -= step
        if abs(step) < 1e-12 * abs(s):
            return s
    raise ConvergenceError("A passage resonance did not converge.", field="passage")


def _share(value: object) -> float:
    return at_most(value, "flow_share", 1.0)


def orifice_stream(*, chamber_pressure_sensitivity: float, flow_share: float, time_lag_s: float,
                   inertia_time_s: float = 0.0, axial_velocity_m_s: float | None = None) -> InjectionStream:
    """Injection stream of plain orifices without passage acoustics.

    Parameters
    ----------
    chamber_pressure_sensitivity : float
        ``-(p_c/m_i) d m_i/d p_c`` at constant supply pressure, from
        :class:`rocket_propulsion.injection.orifice_regimes.OrificeFlow` or
        :class:`rocket_propulsion.injection.flashing.FlashingFlow`; 0 for a
        cavitating or choked orifice.
    flow_share : float
        ``m_i/m``.
    time_lag_s : float
        From injection to burning.
    inertia_time_s : float, optional
        ``t_o`` of SP-194 Eq. (5.4.1-9), ``l/u`` for attached flow.
    axial_velocity_m_s : float, optional
        Velocity towards the combustion planes, see
        :class:`~rocket_propulsion.acoustics.combustion_response.InjectionStream`.

    Returns
    -------
    InjectionStream
    """
    gain = nonnegative(chamber_pressure_sensitivity, "chamber_pressure_sensitivity") * _share(flow_share)
    lag = nonnegative(inertia_time_s, "inertia_time_s")
    return InjectionStream(lambda s: gain / (1.0 + s * lag), time_lag_s, None, axial_velocity_m_s)


def swirl_stream(injector: SwirlInjector, flow: SwirlFlow, *, pressure_drop_pa: float, chamber_pressure_pa: float,
                 flow_share: float, density_kg_m3: float, inlet_loss_coefficient: float, transit_spread: float,
                 time_lag_s: float, axial_velocity_m_s: float | None = None) -> InjectionStream:
    """Injection stream of swirl injectors, ``G = (m_i/m)(p_c/dp) Pi(s)``.

    ``Pi`` is :func:`rocket_propulsion.injection.swirl.swirl_injector_response`.

    Parameters
    ----------
    injector : SwirlInjector
    flow : SwirlFlow
        One element.
    pressure_drop_pa, chamber_pressure_pa : float
    flow_share : float
        Flow of all swirl elements over the total propellant flow.
    density_kg_m3, inlet_loss_coefficient : float
        As used for ``flow``.
    transit_spread : float
        Relative spread of the transit time of the swirl wave.
    time_lag_s : float
        From the nozzle exit to burning.
    axial_velocity_m_s : float, optional
        Velocity towards the combustion planes, see
        :class:`~rocket_propulsion.acoustics.combustion_response.InjectionStream`.

    Returns
    -------
    InjectionStream
    """
    gain = _share(flow_share) * positive(chamber_pressure_pa, "chamber_pressure_pa") / positive(
        pressure_drop_pa, "pressure_drop_pa")
    fluid = {"density_kg_m3": density_kg_m3, "inlet_loss_coefficient": inlet_loss_coefficient,
             "transit_spread": transit_spread}
    swirl_injector_response(injector, flow, 0j, **fluid)
    return InjectionStream(
        lambda s: gain * swirl_injector_response(injector, flow, s, **fluid).response, time_lag_s,
        swirl_resonance_function(injector, flow, inlet_loss_coefficient=inlet_loss_coefficient,
                                 transit_spread=transit_spread), axial_velocity_m_s)
