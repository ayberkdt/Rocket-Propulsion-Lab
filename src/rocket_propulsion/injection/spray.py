"""Drop-size distributions and the combustion distribution they imply.

A spray is described by the cumulative volume (mass) fraction ``Q(D)`` of its
drops. Two families are provided:

* Rosin-Rammler, ``Q = 1 - exp(-(D/X)^q)`` [1]_;
* log-normal in volume, with the mass median ``D_m`` and the geometric standard
  deviation ``sigma_g``, the form used by Priem's vaporization calculations.

Moments follow in closed form from ``dN ~ dQ/D^3``::

    D_pq^(p-q) = int D^(p-3) dQ / int D^(q-3) dQ

so that a correlation for one mean diameter, usually the Sauter mean
``D_32``, can be used where another is needed, for example the mass-median
radius of :func:`rocket_propulsion.thermochemistry.vaporization.generalized_vaporization_length`.

:func:`vaporization_planes` turns the vaporization curve of that module into the
combustion planes of the acoustic model
(:class:`rocket_propulsion.acoustics.chamber_modes.CombustionPlane`), under the
assumption that the propellant burns where it vaporizes.

References
----------
.. [1] ROSIN-RAMMLER-1933. P. Rosin and E. Rammler, "The Laws Governing the
       Fineness of Powdered Coal", J. Institute of Fuel 7, 29-36, 1933
       (bibliographic citation).
.. [2] NASA-CR-168066-AEROJET-1983. Aerojet, NASA CR-168066, 1983,
       https://ntrs.nasa.gov/citations/19830023615
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from math import erf, exp, expm1, gamma, log, log1p, sqrt
from statistics import NormalDist

from rocket_propulsion.acoustics.chamber_modes import CombustionPlane
from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.validation import numeric_range_guard, real
from rocket_propulsion.thermochemistry.vaporization import PRIEM_HEIDMANN_CURVE, percent_vaporized

from ._checks import counting, nonnegative, positive

__all__ = [
    "LogNormalSpray",
    "RosinRammlerSpray",
    "VaporizationDistribution",
    "vaporization_planes",
    "vaporization_station",
]

_INCH_M = 0.0254


def _orders(p: object, q: object) -> tuple[float, float]:
    first, second = real(p, "p"), real(q, "q")
    if first == second:
        raise DomainError("p and q must differ.", field="q")
    return first, second


def _fraction(value: object) -> float:
    number = real(value, "volume_fraction")
    if not 0.0 < number < 1.0:
        raise DomainError("volume_fraction must lie between 0 and 1.", field="volume_fraction")
    return number


@dataclass(frozen=True, slots=True)
class RosinRammlerSpray:
    """``Q(D) = 1 - exp(-(D/X)^q)`` [1]_.

    Attributes
    ----------
    characteristic_diameter_m : float
        ``X``: 63.2 % of the volume is in smaller drops.
    spread : float
        ``q``; larger is more uniform.

    References
    ----------
    .. [1] ROSIN-RAMMLER-1933. J. Institute of Fuel 7, 1933 (bibliographic
           citation).
    """

    characteristic_diameter_m: float
    spread: float

    def __post_init__(self) -> None:
        for name in ("characteristic_diameter_m", "spread"):
            object.__setattr__(self, name, positive(getattr(self, name), name))

    @classmethod
    def from_sauter_mean(cls, sauter_mean_m: float, spread: float) -> RosinRammlerSpray:
        """Distribution with a stated ``D_32`` and spread."""
        shape = positive(spread, "spread")
        if shape <= 1.0:
            raise DomainError("D_32 is zero for a spread of 1 or less.", field="spread")
        return cls(positive(sauter_mean_m, "sauter_mean_m") * gamma(1.0 - 1.0 / shape), shape)

    def volume_fraction_below(self, diameter_m: float) -> float:
        """``Q(D)``."""
        return -expm1(-(positive(diameter_m, "diameter_m") / self.characteristic_diameter_m) ** self.spread)

    def diameter_at(self, volume_fraction: float) -> float:
        """``D`` with ``Q(D)`` equal to a stated fraction; 0.5 is the mass median."""
        return self.characteristic_diameter_m * (-log1p(-_fraction(volume_fraction))) ** (1.0 / self.spread)

    def _moment(self, order: float) -> float:
        """``int D^(order - 3) dQ`` over ``X^(order - 3)``."""
        argument = 1.0 + (order - 3.0) / self.spread
        if argument <= 0.0:
            raise DomainError("This mean diameter does not exist for the spread: the distribution has too many "
                              "small drops.", code="moment_diverges", field="spread")
        return gamma(argument)

    @numeric_range_guard("p")
    def mean_diameter(self, p: float, q: float) -> float:
        """``D_pq``, for example ``D_32``."""
        first, second = _orders(p, q)
        return self.characteristic_diameter_m * (self._moment(first) / self._moment(second)) ** (1.0 / (first - second))


@dataclass(frozen=True, slots=True)
class LogNormalSpray:
    """Volume distributed normally in ``ln D``.

    Attributes
    ----------
    mass_median_diameter_m : float
        ``D_m``.
    geometric_deviation : float
        ``sigma_g > 1``.
    """

    mass_median_diameter_m: float
    geometric_deviation: float

    def __post_init__(self) -> None:
        for name in ("mass_median_diameter_m", "geometric_deviation"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        if self.geometric_deviation <= 1.0:
            raise DomainError("geometric_deviation must exceed 1.", field="geometric_deviation")

    @classmethod
    def from_sauter_mean(cls, sauter_mean_m: float, geometric_deviation: float) -> LogNormalSpray:
        """Distribution with a stated ``D_32``: ``D_m = D_32 exp(ln^2(sigma_g)/2)``."""
        deviation = positive(geometric_deviation, "geometric_deviation")
        return cls(positive(sauter_mean_m, "sauter_mean_m") * exp(0.5 * log(deviation) ** 2), deviation)

    def volume_fraction_below(self, diameter_m: float) -> float:
        """``Q(D)``."""
        z = log(positive(diameter_m, "diameter_m") / self.mass_median_diameter_m) / log(self.geometric_deviation)
        return 0.5 * (1.0 + erf(z / sqrt(2.0)))

    def diameter_at(self, volume_fraction: float) -> float:
        """``D`` with ``Q(D)`` equal to a stated fraction."""
        return self.mass_median_diameter_m * self.geometric_deviation ** NormalDist().inv_cdf(_fraction(volume_fraction))

    @numeric_range_guard("p")
    def mean_diameter(self, p: float, q: float) -> float:
        """``D_pq = D_m exp[(p + q - 6) ln^2(sigma_g)/2]``."""
        first, second = _orders(p, q)
        return self.mass_median_diameter_m * exp(0.5 * (first + second - 6.0) * log(self.geometric_deviation) ** 2)


def _generalized_length_at(percent: float) -> float:
    """Inverse of :func:`percent_vaporized` within its table."""
    values = [value for _, value in PRIEM_HEIDMANN_CURVE]
    if percent < values[0]:
        raise DomainError("The vaporization curve starts at 0.083 %; use fewer planes.", field="planes",
                          code="outside_correlation_range")
    i = min(max(bisect_right(values, percent), 1), len(values) - 1)
    (x0, y0), (x1, y1) = PRIEM_HEIDMANN_CURVE[i - 1], PRIEM_HEIDMANN_CURVE[i]
    return _INCH_M * (x0 + (x1 - x0) * (percent - y0) / (y1 - y0))


@dataclass(frozen=True, slots=True)
class VaporizationDistribution:
    """Combustion planes that follow a vaporization curve.

    Attributes
    ----------
    planes : tuple of CombustionPlane
        Equal shares of the propellant vaporized within the chamber, each at
        the station where half of the share has vaporized.
    vaporized_fraction : float
        Share of the injected propellant vaporized at the end of the chamber.
    """

    planes: tuple[CombustionPlane, ...]
    vaporized_fraction: float


@numeric_range_guard("generalized_length_m")
def vaporization_station(vaporized: float, *, chamber_length_m: float, generalized_length_m: float) -> float:
    """Distance from the face where a share of all that vaporizes has vaporized [1]_.

    Parameters
    ----------
    vaporized : float
        Share, from 0 to 1, of what vaporizes in the chamber.
    chamber_length_m, generalized_length_m : float
        As for :func:`vaporization_planes`.

    Returns
    -------
    float
        0 for 0 and the chamber length for 1; rises in between.

    References
    ----------
    .. [1] NASA-CR-168066-AEROJET-1983. NASA CR-168066, 1983, Appendix C,
           https://ntrs.nasa.gov/citations/19830023615
    """
    length = positive(chamber_length_m, "chamber_length_m")
    reach = positive(generalized_length_m, "generalized_length_m")
    share = nonnegative(vaporized, "vaporized")
    if share > 1.0:
        raise DomainError("vaporized must be at most 1.", field="vaporized")
    if share == 0.0:
        return 0.0
    if share == 1.0:
        return length
    return length * _generalized_length_at(percent_vaporized(reach) * share) / reach


def vaporization_planes(*, chamber_length_m: float, generalized_length_m: float, planes: int) -> VaporizationDistribution:
    """Combustion planes from the Priem-Heidmann vaporization curve [1]_.

    The generalized length is proportional to the chamber length, so the
    vaporized fraction at a station ``z`` is the curve at ``L_gen z/L``.

    Parameters
    ----------
    chamber_length_m : float
        Cylindrical length ``L``.
    generalized_length_m : float
        ``L_gen`` of the propellant that vaporizes last, for that length, from
        :func:`rocket_propulsion.thermochemistry.vaporization.generalized_vaporization_length`.
    planes : int
        Number of planes, 1 to 200.

    Returns
    -------
    VaporizationDistribution
        The planes carry the whole flow; what has not vaporized is reported and
        not placed.

    References
    ----------
    .. [1] NASA-CR-168066-AEROJET-1983. NASA CR-168066, 1983, Appendix C,
           https://ntrs.nasa.gov/citations/19830023615
    """
    length = positive(chamber_length_m, "chamber_length_m")
    reach = positive(generalized_length_m, "generalized_length_m")
    count = counting(planes, "planes", 1, 200)
    total = percent_vaporized(reach)
    stations = [length * _generalized_length_at(total * (k + 0.5) / count) / reach for k in range(count)]
    return VaporizationDistribution(
        tuple(CombustionPlane(station, 1.0 / count) for station in stations), total / 100.0)
