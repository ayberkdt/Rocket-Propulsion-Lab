"""Response of the burning rate to chamber pressure oscillations.

A chamber mode is driven when the burning rate rises in phase with the
pressure. The response used throughout this package is the ratio of relative
perturbations::

    R(s) = (w'/w_mean) / (p'/p_mean)

with ``s = alpha + i omega``. Two mechanisms are provided:

* Crocco's sensitive time lag, ``R = n (1 - exp(-s tau))``: the burning
  processes speed up by ``n`` times the relative pressure change integrated
  over the lag ``tau`` (SP-194 Sect. 4.2 [1]_);
* injection coupling: the injected flow falls when the chamber pressure rises
  and burns one lag later, ``R = -sum_i G_i(s) exp(-s tau_i)``, where
  ``G_i = -(p_mean/m)(m_i'/p')`` is the injection admittance of SP-194 Sect.
  5.4, normalised by the total flow ``m``.

The two differ in the pressure they follow. The time lag answers the pressure
where the propellant burns. An injector feels only the pressure at its own
exit, so the ``p'`` of the second mechanism is that at the injector face,
wherever the flow burns later; :func:`split_response` keeps them apart for the
chamber solver. A stream may state the velocity at which its propellant moves
away from the face, which adds the travel time to the lag of every station.

``G_i`` can be a rigid orifice, a feed line
(:mod:`rocket_propulsion.thermochemistry.feed_coupled_instability`) or the
acoustics of one injector element
(:mod:`rocket_propulsion.injection.element_dynamics`). An element that resonates
puts poles into ``R(s)``. A count of chamber modes must know them, so a stream
carries the function whose zeros they are, its ``denominator``.

References
----------
.. [1] NASA-SP-194-1972. D. T. Harrje and F. H. Reardon (eds.), NASA SP-194,
       1972, Sects. 4.2.2 and 5.4, https://ntrs.nasa.gov/citations/19720026079
"""

from __future__ import annotations

import cmath
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import isfinite, pi

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.numerics import complex_sum
from rocket_propulsion.core.validation import records

from ._checks import counting, finite_complex, nonnegative, positive

__all__ = [
    "CombinedResponse",
    "CombustionResponse",
    "FixedFlameTemperature",
    "InjectionCoupledResponse",
    "InjectionStream",
    "SensitiveTimeLag",
    "TimeLagParameters",
    "split_response",
    "time_lag_parameters",
]

CombustionResponse = Callable[[complex], complex]
"""Any function ``R(s)``. A plain function answers the pressure where the propellant
burns. Where modes are counted it must be analytic, except for the poles
announced by a ``denominators`` attribute as in :class:`InjectionCoupledResponse`."""


@dataclass(frozen=True, slots=True)
class SensitiveTimeLag:
    """Crocco's pressure-sensitive time lag, ``R(s) = n (1 - exp(-s tau))`` [1]_.

    Attributes
    ----------
    interaction_index : float
        ``n >= 0``.
    time_lag_s : float
        Sensitive lag ``tau >= 0``.

    References
    ----------
    .. [1] NASA-SP-194-1972. NASA SP-194, 1972, Sect. 4.2.2 and Eq. (4.2.2-23),
           pp. 178-182, https://ntrs.nasa.gov/citations/19720026079
    """

    interaction_index: float
    time_lag_s: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "interaction_index",
                           nonnegative(self.interaction_index, "interaction_index"))
        object.__setattr__(self, "time_lag_s", nonnegative(self.time_lag_s, "time_lag_s"))

    def __call__(self, s: complex) -> complex:
        return self.interaction_index * (1.0 - cmath.exp(-s * self.time_lag_s))


@dataclass(frozen=True, slots=True)
class FixedFlameTemperature:
    """Correction for burned gas that enters at the flame temperature: ``R = -(gamma - 1)/gamma``.

    The classical theory gives new gas the temperature of the gas around it,
    which rises and falls with the pressure. Gas that burns at constant
    enthalpy always has the flame temperature. At high pressure it then takes
    less volume than the classical theory assigns to it, which acts like a small
    negative response and damps every mode. Combine it with the other parts of a
    response by :class:`CombinedResponse`. Leaving it out is the cautious choice.

    Attributes
    ----------
    gamma : float
        Isentropic exponent of the burned gas, above 1.
    """

    gamma: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "gamma", positive(self.gamma, "gamma"))
        if self.gamma <= 1.0:
            raise DomainError("gamma must exceed 1.", field="gamma")

    def __call__(self, s: complex) -> complex:
        return complex(-(self.gamma - 1.0) / self.gamma)


@dataclass(frozen=True, slots=True)
class InjectionStream:
    """One propellant whose injected flow follows the chamber pressure.

    Attributes
    ----------
    admittance : callable
        ``G_i(s)``, normalised by the total propellant flow (SP-194 sign:
        positive when the flow falls as the chamber pressure rises).
    time_lag_s : float
        Lag between injection and burning.
    denominator : callable, optional
        Analytic function of ``s`` that vanishes at the poles of the admittance.
        None states that it has none at frequencies above zero, as for a plain
        orifice.
    axial_velocity_m_s : float, optional
        Velocity of the propellant on its way to the stations where it burns;
        the lag at the distance ``z`` from the face is ``time_lag_s + z/velocity``.
        None means one lag for all stations.
    gas_density_ratio : float, optional
        Density of the propellant as it is injected over that of the burned gas.
        A gas pushes the chamber gas aside before it burns, so its flow
        oscillation also acts at the face, without a lag. None states that this
        volume is negligible, as for a liquid.
    interaction_index : float, optional
        Relative change of the burning rate per relative change of this flow.
        1, the default, burns what is injected. Other values describe a flame
        limited by the other propellant or by mixing.
    volume_admittance : callable, optional
        ``admittance`` for the volume of a gas rather than its mass, where the two
        differ because its temperature oscillates as well. Not used without
        ``gas_density_ratio``.
    """

    admittance: Callable[[complex], complex]
    time_lag_s: float
    denominator: Callable[[complex], complex] | None = None
    axial_velocity_m_s: float | None = None
    gas_density_ratio: float | None = None
    interaction_index: float = 1.0
    volume_admittance: Callable[[complex], complex] | None = None

    def __post_init__(self) -> None:
        if self.volume_admittance is not None and not callable(self.volume_admittance):
            raise DomainError("volume_admittance must be callable.", field="volume_admittance")
        if not callable(self.admittance):
            raise DomainError("admittance must be callable.", field="admittance")
        if self.denominator is not None and not callable(self.denominator):
            raise DomainError("denominator must be callable.", field="denominator")
        object.__setattr__(self, "time_lag_s", nonnegative(self.time_lag_s, "time_lag_s"))
        if self.axial_velocity_m_s is not None:
            object.__setattr__(self, "axial_velocity_m_s", positive(self.axial_velocity_m_s, "axial_velocity_m_s"))
        if self.gas_density_ratio is not None:
            object.__setattr__(self, "gas_density_ratio", positive(self.gas_density_ratio, "gas_density_ratio"))
        object.__setattr__(self, "interaction_index", nonnegative(self.interaction_index, "interaction_index"))

    def lag_at(self, position_m: float) -> float:
        """Time from injection to burning at ``position_m`` from the face."""
        travel = 0.0 if self.axial_velocity_m_s is None else position_m / self.axial_velocity_m_s
        return self.time_lag_s + travel


@dataclass(frozen=True, slots=True)
class InjectionCoupledResponse:
    """``R(s) = -sum_i G_i(s) exp(-s tau_i)``, driven by the pressure at the injector face [1]_.

    Calling it gives the response of propellant that burns at the face.

    Attributes
    ----------
    streams : tuple of InjectionStream
        Usually oxidizer and fuel.

    References
    ----------
    .. [1] NASA-SP-194-1972. NASA SP-194, 1972, Eqs. (5.2.3-2)-(5.2.3-3), pp.
           237-238, https://ntrs.nasa.gov/citations/19720026079
    """

    streams: tuple[InjectionStream, ...]

    def __post_init__(self) -> None:
        streams = records(self.streams, InjectionStream, "streams")
        if not streams:
            raise DomainError("At least one injection stream is needed.", field="streams")
        object.__setattr__(self, "streams", streams)

    @property
    def denominators(self) -> tuple[Callable[[complex], complex], ...]:
        """Functions whose zeros are the poles of ``R``."""
        return tuple(stream.denominator for stream in self.streams if stream.denominator is not None)

    def at_stations(self, s: complex, positions_m: Sequence[float]) -> tuple[complex, ...]:
        """Relative burning rate at each station over the relative pressure at the injector face."""
        admittances = [stream.interaction_index * stream.admittance(s) for stream in self.streams]
        return tuple(-complex_sum(value * cmath.exp(-s * stream.lag_at(position))
                                  for value, stream in zip(admittances, self.streams)) for position in positions_m)

    def direct_volume(self, s: complex) -> complex:
        """Volume flow of the injected gas over that of all burned gas, per relative pressure at the face."""
        return -complex_sum((stream.volume_admittance or stream.admittance)(s) / stream.gas_density_ratio
                            for stream in self.streams if stream.gas_density_ratio is not None)

    def __call__(self, s: complex) -> complex:
        return self.at_stations(s, (0.0,))[0]


@dataclass(frozen=True, slots=True)
class CombinedResponse:
    """Sum of independent response mechanisms.

    Attributes
    ----------
    parts : tuple of callable
        Each a function ``R_k(s)``.
    """

    parts: tuple[CombustionResponse, ...]

    def __post_init__(self) -> None:
        parts = tuple(self.parts)
        if not parts or not all(callable(part) for part in parts):
            raise DomainError("parts must be response functions.", field="parts")
        object.__setattr__(self, "parts", parts)

    @property
    def denominators(self) -> tuple[Callable[[complex], complex], ...]:
        """Denominators of all parts that have some."""
        return tuple(item for part in self.parts for item in getattr(part, "denominators", ()))

    def __call__(self, s: complex) -> complex:
        return complex_sum(part(s) for part in self.parts)


def split_response(response: CombustionResponse | None) -> tuple[
        tuple[CombustionResponse, ...], tuple[InjectionCoupledResponse, ...]]:
    """Parts of a response that follow the local pressure, and parts that follow that at the injector face.

    Parameters
    ----------
    response : callable or None

    Returns
    -------
    tuple of (tuple of callable, tuple of InjectionCoupledResponse)
        Their sum is the response. Both are empty for None.
    """
    if response is None:
        return (), ()
    if isinstance(response, InjectionCoupledResponse):
        return (), (response,)
    if isinstance(response, CombinedResponse):
        pairs = [split_response(part) for part in response.parts]
        return (tuple(item for local, _ in pairs for item in local),
                tuple(item for _, face in pairs for item in face))
    return (response,), ()


@dataclass(frozen=True, slots=True)
class TimeLagParameters:
    """The ``n`` and ``tau`` that reproduce one response value at one frequency.

    Attributes
    ----------
    interaction_index : float
    time_lag_s : float
    """

    interaction_index: float
    time_lag_s: float


def time_lag_parameters(response: complex, frequency_hz: float, *, cycle: int = 0) -> TimeLagParameters | None:
    """Invert ``R = n (1 - exp(-i omega tau))`` at a real frequency.

    With ``R = |R| exp(i psi)``: ``n = |R|^2/(2 Re R)`` and
    ``omega tau = pi - 2 psi + 2 pi cycle``.

    Parameters
    ----------
    response : complex
        ``R(i omega)``.
    frequency_hz : float
    cycle : int, optional
        Number of whole periods added to the lag.

    Returns
    -------
    TimeLagParameters or None
        None when ``Re R <= 0``: no positive ``n`` gives that response.
    """
    value = finite_complex(response, "response")
    omega = 2.0 * pi * positive(frequency_hz, "frequency_hz")
    turns = counting(cycle, "cycle", 0, 1000)
    if value.real <= 0.0:
        return None
    index = abs(value) ** 2 / (2.0 * value.real)
    if not isfinite(index):
        return None
    return TimeLagParameters(index, (pi - 2.0 * cmath.phase(value) + 2.0 * pi * turns) / omega)
