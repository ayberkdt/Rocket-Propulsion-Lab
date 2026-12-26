"""Averages in a gas whose mixture fluctuates, with a beta distribution of the mixture fraction.

The mixture fraction ``Z`` is the mass that came from the fuel stream over all mass. In a turbulent flow it fluctuates, and the mean of any quantity ``phi(Z)`` is not its value at the mean mixture::

    <phi> = integral over Z of phi(Z) P(Z),   P(Z) = Z^(a-1) (1-Z)^(b-1)/B(a, b),   a = Z_m g,   b = (1 - Z_m) g,   g = Z_m (1 - Z_m)/V - 1

``Z_m`` and ``V`` are mean and variance. The shape of ``P`` is presumed, not derived [1]_ [2]_: a beta distribution has no more freedom than these two numbers, stays between 0 and 1, turns into a single peak for small
variance and into two separate streams for the largest one, ``V = Z_m (1 - Z_m)``.

For a quantity that is known at some places and linear between them the integral is exact: over each interval it needs only the incomplete beta function, so the infinite ends of the distribution do no harm.

Mean, variance and averages are of one kind. If the first two are weighted with the density, so is the result.

References
----------
.. [1] PETERS-1984-FLAMELETS. N. Peters, "Laminar Diffusion Flamelet Models in Non-Premixed Turbulent Combustion", Progress in Energy and Combustion Science 10, 319-339, 1984.
.. [2] DLMF-8.17. NIST Digital Library of Mathematical Functions, Section 8.17, https://dlmf.nist.gov/8.17
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import fsum, isfinite, sqrt

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.predictive import regularized_incomplete_beta
from rocket_propulsion.core.validation import real

__all__ = ["MixtureDistribution"]

#: Relative variance below which the distribution is a single peak at the mean, and above which it is two streams.
_SMALLEST, _LARGEST = 1e-12, 1.0 - 1e-9


@dataclass(frozen=True, slots=True)
class MixtureDistribution:
    """Beta distribution of the mixture fraction [1]_.

    Attributes
    ----------
    mean : float
        From 0 to 1.
    variance : float
        From 0 to ``mean (1 - mean)``.

    References
    ----------
    .. [1] PETERS-1984-FLAMELETS.
    """

    mean: float
    variance: float

    def __post_init__(self) -> None:
        mean, variance = real(self.mean, "mean"), real(self.variance, "variance")
        if not 0.0 <= mean <= 1.0:
            raise DomainError("The mean mixture fraction must be from 0 to 1.", field="mean")
        largest = mean * (1.0 - mean)
        if not 0.0 <= variance <= largest * (1.0 + 1e-12):
            raise DomainError(f"The variance must be from 0 to mean (1 - mean), here {largest:.6g}.", field="variance")
        object.__setattr__(self, "mean", mean)
        object.__setattr__(self, "variance", min(variance, largest))

    @property
    def segregation(self) -> float:
        """Variance over the largest possible one: 0 for a uniform mixture, 1 for unmixed streams."""
        largest = self.mean * (1.0 - self.mean)
        return self.variance / largest if largest > 0.0 else 0.0

    @property
    def shapes(self) -> tuple[float, float] | None:
        """``a`` and ``b``; None for a uniform mixture and for unmixed streams."""
        share = self.segregation
        if not _SMALLEST < share < _LARGEST:
            return None
        whole = 1.0 / share - 1.0
        return self.mean * whole, (1.0 - self.mean) * whole

    def probability_below(self, mixture_fraction: float) -> float:
        """Share of the gas with less fuel than this [2]_.

        References
        ----------
        .. [2] DLMF-8.17, https://dlmf.nist.gov/8.17
        """
        place, shapes = real(mixture_fraction, "mixture_fraction"), self.shapes
        if place < 0.0:
            return 0.0
        if place >= 1.0:
            return 1.0
        if shapes is not None:
            return regularized_incomplete_beta(place, *shapes)
        return (1.0 if place >= self.mean else 0.0) if self.segregation <= _SMALLEST else 1.0 - self.mean

    def weights(self, mixture_fractions: Sequence[float]) -> tuple[float, ...]:
        """Weight of the value at each place in the average of a quantity that is linear between the places [1]_ [2]_.

        Parameters
        ----------
        mixture_fractions : sequence of float
            Rising, from 0 to 1 with both ends.

        Returns
        -------
        tuple of float
            They add up to one, and their sum over the places is the mean mixture fraction.

        References
        ----------
        .. [1] PETERS-1984-FLAMELETS.
        .. [2] DLMF-8.17, https://dlmf.nist.gov/8.17
        """
        places = [real(value, "mixture_fractions") for value in mixture_fractions]
        if len(places) < 2 or places[0] != 0.0 or places[-1] != 1.0 or any(right <= left for left, right in pairwise(places)):
            raise DomainError("The mixture fractions must rise from 0 to 1.", field="mixture_fractions")
        found = [0.0] * len(places)
        shapes = self.shapes
        if shapes is None:
            if self.segregation >= _LARGEST:
                found[0], found[-1] = 1.0 - self.mean, self.mean
                return tuple(found)
            k = next(k for k in range(1, len(places)) if self.mean <= places[k])
            share = (self.mean - places[k - 1]) / (places[k] - places[k - 1])
            found[k - 1], found[k] = 1.0 - share, share
            return tuple(found)
        a, b = shapes
        below, moment = 0.0, 0.0
        for k in range(1, len(places)):
            left, right = places[k - 1], places[k]
            next_below = regularized_incomplete_beta(right, a, b)
            next_moment = self.mean * regularized_incomplete_beta(right, a + 1.0, b)
            part, first = next_below - below, next_moment - moment
            found[k - 1] += (right * part - first) / (right - left)
            found[k] += (first - left * part) / (right - left)
            below, moment = next_below, next_moment
        return tuple(found)

    def average(self, mixture_fractions: Sequence[float], values: Sequence[float]) -> float:
        """Mean of a quantity known at some mixture fractions and linear between them [1]_.

        References
        ----------
        .. [1] PETERS-1984-FLAMELETS.
        """
        if len(values) != len(mixture_fractions) or not all(isfinite(value) for value in values):
            raise DomainError("One finite value is needed for every mixture fraction.", field="values")
        return fsum(weight * value for weight, value in zip(self.weights(mixture_fractions), values, strict=True))

    def mean_and_deviation(self, mixture_fractions: Sequence[float], values: Sequence[float]) -> tuple[float, float]:
        """Mean and standard deviation of a quantity that is a function of the mixture fraction alone, linear between the places.

        The deviation comes from the values at the places; between them the square of a line is taken as a line, which is too large by at most a quarter of the squared step from one place to the next.
        """
        weights = self.weights(mixture_fractions)
        if len(values) != len(weights) or not all(isfinite(value) for value in values):
            raise DomainError("One finite value is needed for every mixture fraction.", field="values")
        mean = fsum(weight * value for weight, value in zip(weights, values, strict=True))
        return mean, sqrt(max(fsum(weight * (value - mean) ** 2 for weight, value in zip(weights, values, strict=True)), 0.0))
