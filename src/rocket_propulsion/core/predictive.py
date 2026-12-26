"""Distributions of predictions, and the scores that judge them.

A model error is judged here by predicting what was not used: the prediction is a distribution, and its score is small only if the distribution is
narrow and right. :func:`student_cdf`, :func:`regularized_incomplete_beta`, :func:`matern_five_halves`, :func:`interval_score` and :func:`stacking_weights` were
carried over from Uncertis, a package of the same author, and adapted to this library. Their origin, the changes and the check against the original stand in
``verification/borrowed_blocks.json``.

    Uncertis: BSD 3-Clause, Copyright (c) 2026, Probability and Statistics Library contributors. The full notice is in ``notices/UNCERTIS.txt``.

References
----------
.. [1] GNEITING-RAFTERY-2007. T. Gneiting and A. E. Raftery, "Strictly Proper Scoring Rules, Prediction, and Estimation",
       J. Amer. Statist. Assoc. 102, 359-378, 2007.
.. [2] YAO-2018-STACKING. Y. Yao, A. Vehtari, D. Simpson and A. Gelman, "Using Stacking to Average Bayesian Predictive Distributions",
       Bayesian Analysis 13, 917-1007, 2018, Section 2.1, https://arxiv.org/abs/1704.02030
.. [3] RASMUSSEN-WILLIAMS-2006. C. E. Rasmussen and C. K. I. Williams, "Gaussian Processes for Machine Learning", 2006, Eq. (4.17),
       https://gaussianprocess.org/gpml/chapters/RW4.pdf
.. [4] DLMF-8.17. NIST Digital Library of Mathematical Functions, Section 8.17, https://dlmf.nist.gov/8.17
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from itertools import pairwise
from math import exp, fsum, inf, isfinite, isnan, lgamma, log, pi, sinh, sqrt

from .errors import ConvergenceError, DomainError
from .numerics import bracketed_zero
from .validation import real

__all__ = ["ModelWeights", "StudentMixture", "interval_score", "matern_five_halves", "regularized_incomplete_beta", "stacking_weights", "student_cdf"]

#: Terms after which the continued fraction of the incomplete beta function gives up. It needs about the root of the larger shape; two hundred suffice up to a thousand degrees of freedom.
_TERMS = 20000


def _positive(value: float, label: str) -> float:
    number = real(value, label)
    if number <= 0.0:
        raise DomainError(f"{label} must be positive.", field=label)
    return number


def _beta_fraction(x: float, a: float, b: float) -> float:
    """Continued fraction of the regularized incomplete beta function, DLMF 8.17.22, by the modified method of Lentz."""
    tiny = 1e-300
    c, d = 1.0, 1.0 - (a + b) * x / (a + 1.0)
    d = 1.0 / (d if abs(d) > tiny else tiny)
    value = d
    for m in range(1, _TERMS):
        for term in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)), -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1.0 + term * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + term / c
            c = c if abs(c) > tiny else tiny
            change = c * d
            value *= change
        if abs(change - 1.0) <= 1e-16:
            return value
    raise ConvergenceError("The continued fraction of the incomplete beta function did not converge.")


def _beta(x: float, complement: float, a: float, b: float) -> float:
    """``I_x(a, b)`` with ``1 - x`` given, so that neither end loses digits."""
    if x <= 0.0:
        return 0.0
    if complement <= 0.0:
        return 1.0
    front = exp(a * log(x) + b * log(complement) + lgamma(a + b) - lgamma(a) - lgamma(b))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _beta_fraction(x, a, b) / a
    return 1.0 - front * _beta_fraction(complement, b, a) / b


def regularized_incomplete_beta(x: float, a: float, b: float) -> float:
    """``I_x(a, b)``, the probability that a beta variable with shapes ``a`` and ``b`` is at most ``x`` [4]_.

    Parameters
    ----------
    x : float
        From 0 to 1.
    a, b : float
        Positive shapes; up to about 1e8.

    References
    ----------
    .. [4] DLMF-8.17. NIST Digital Library of Mathematical Functions, Eqs. (8.17.2) and (8.17.22), https://dlmf.nist.gov/8.17
    """
    place = real(x, "x")
    if not 0.0 <= place <= 1.0:
        raise DomainError("x must be from 0 to 1.", field="x")
    return _beta(place, 1.0 - place, _positive(a, "a"), _positive(b, "b"))


def student_cdf(value: float, degrees_of_freedom: float) -> float:
    """Probability that a standard Student variable is at most ``value`` [4]_.

    Parameters
    ----------
    value : float
    degrees_of_freedom : float
        Positive, not necessarily whole.

    Returns
    -------
    float
        ``1 - I_x(nu/2, 1/2)/2`` with ``x = nu/(nu + t^2)`` for positive values, the rest by symmetry.

    References
    ----------
    .. [4] DLMF-8.17. NIST Digital Library of Mathematical Functions, Eqs. (8.17.4) and (8.17.22), https://dlmf.nist.gov/8.17
    """
    t, nu = real(value, "value"), _positive(degrees_of_freedom, "degrees_of_freedom")
    whole = nu + t * t
    if not isfinite(whole):
        return 0.0 if t < 0.0 else 1.0
    tail = 0.5 * _beta(nu / whole, t * t / whole, 0.5 * nu, 0.5)
    return tail if t < 0.0 else 1.0 - tail


def matern_five_halves(distance: float) -> float:
    """Correlation of a twice differentiable random curve at two places [3]_.

    Parameters
    ----------
    distance : float
        Distance of the places over the length on which the curve changes.

    References
    ----------
    .. [3] RASMUSSEN-WILLIAMS-2006, Eq. (4.17), https://gaussianprocess.org/gpml/chapters/RW4.pdf
    """
    r = sqrt(5.0) * abs(real(distance, "distance"))
    return (1.0 + r + r * r / 3.0) * exp(-r)


def interval_score(lower: float, upper: float, observation: float, coverage: float) -> float:
    """Width of a central prediction interval plus a penalty for a miss; smaller is better [1]_.

    Parameters
    ----------
    lower, upper, observation : float
    coverage : float
        Probability that the interval claims, between 0 and 1.

    Returns
    -------
    float
        ``(u - l) + 2/(1 - c)`` times the distance by which the observation lies outside.

    References
    ----------
    .. [1] GNEITING-RAFTERY-2007, Eq. (43).
    """
    low, high, seen = real(lower, "lower"), real(upper, "upper"), real(observation, "observation")
    if high < low or not 0.0 < real(coverage, "coverage") < 1.0:
        raise DomainError("An interval needs its ends in order and a coverage between 0 and 1.", field="coverage")
    return high - low + 2.0 / (1.0 - coverage) * max(low - seen, seen - high, 0.0)


@dataclass(frozen=True, slots=True)
class ModelWeights:
    """Weights of several predictions.

    Attributes
    ----------
    weights : tuple of float
        One for each model; they add up to one.
    log_score : float
        Mean logarithm of the density that the weighted mixture gives to what was observed.
    gap : float
        Bound on the improvement that other weights could still bring.
    """

    weights: tuple[float, ...]
    log_score: float
    gap: float


def stacking_weights(log_densities: Sequence[Sequence[float]], *, tolerance: float = 1e-9, iterations: int = 20_000) -> ModelWeights:
    """Weights with which a mixture of predictions describes unseen observations best [2]_.

    The mean logarithm of the density of the mixture is concave in the weights. The multiplicative update for the shares of a mixture raises it in every
    step, and concavity bounds what is still missing.

    Parameters
    ----------
    log_densities : sequence of rows
        Row ``i``, column ``k``: logarithm of the density that model ``k`` gave to observation ``i`` without having used it.
    tolerance : float, default 1e-9
    iterations : int, default 20000

    References
    ----------
    .. [2] YAO-2018-STACKING, Section 2.1, https://arxiv.org/abs/1704.02030
    """
    rows = [tuple(float(value) for value in row) for row in log_densities]
    if not rows or len(rows[0]) < 2 or any(len(row) != len(rows[0]) or any(isnan(value) or value == inf for value in row) for row in rows):
        raise DomainError("Weights need a table of logarithms of densities with at least two models.", field="log_densities")
    if any(max(row) == -inf for row in rows):
        raise DomainError("An observation has no density under any model.", field="log_densities")
    scaled = [[exp(value - max(row)) for value in row] for row in rows]
    count = len(rows[0])
    weights, gap = [1.0 / count] * count, inf
    for _ in range(iterations):
        mixtures = [fsum(w * p for w, p in zip(weights, row, strict=True)) for row in scaled]
        slopes = [fsum(row[k] / mixture for row, mixture in zip(scaled, mixtures, strict=True)) / len(rows) for k in range(count)]
        gap = max(slopes) - 1.0
        if gap <= tolerance:
            break
        weights = [w * slope for w, slope in zip(weights, slopes, strict=True)]
        total = fsum(weights)
        weights = [w / total for w in weights]
    score = fsum(max(row) + log(fsum(w * p for w, p in zip(weights, line, strict=True))) for row, line in zip(rows, scaled, strict=True)) / len(rows)
    return ModelWeights(tuple(weights), score, max(gap, 0.0))


@dataclass(frozen=True)
class StudentMixture:
    """Weighted mixture of shifted and scaled Student distributions with the same degrees of freedom.

    Parameters
    ----------
    weights, centres, scales : tuple of float
        Positive weights that add up to one, and positive scales.
    degrees_of_freedom : float
    """

    weights: tuple[float, ...]
    centres: tuple[float, ...]
    scales: tuple[float, ...]
    degrees_of_freedom: float

    def cdf(self, value: float) -> float:
        """Probability of a value at most ``value``."""
        return fsum(w * student_cdf((value - c) / s, self.degrees_of_freedom) for w, c, s in self._parts)

    def log_density(self, value: float) -> float:
        """Logarithm of the density."""
        nu = self.degrees_of_freedom
        front = lgamma(0.5 * (nu + 1.0)) - lgamma(0.5 * nu) - 0.5 * log(nu * pi)
        logs = [log(w) - log(s) - 0.5 * (nu + 1.0) * log(1.0 + ((value - c) / s) ** 2 / nu) for w, c, s in self._parts]
        top = max(logs)
        return front + top + log(fsum(exp(item - top) for item in logs))

    @cached_property
    def _parts(self) -> tuple[tuple[float, float, float], ...]:
        """At most twenty components: those of similar scale are joined with the weight, mean and mean square of their group.

        This moves a probability by less than one part in a thousand.
        """
        order = sorted(zip(self.weights, self.centres, self.scales, strict=True), key=lambda part: part[2])
        if len(order) <= 20:
            return tuple(order)
        low, high = log(order[0][2]), log(order[-1][2])
        groups: list[list[tuple[float, float, float]]] = [[] for _ in range(20)]
        for part in order:
            groups[min(int(20.0 * (log(part[2]) - low) / (high - low)), 19) if high > low else 0].append(part)
        joined = []
        for group in groups:
            weight = fsum(w for w, _, _ in group)
            if weight > 0.0:
                centre = fsum(w * c for w, c, _ in group) / weight
                joined.append((weight, centre, sqrt(fsum(w * (s * s + (c - centre) ** 2) for w, c, s in group) / weight)))
        return tuple(joined)

    @cached_property
    def median(self) -> float:
        """Value that is exceeded with probability one half."""
        return self.quantile(0.5)

    @cached_property
    def _frame(self) -> tuple[float, float]:
        centre = fsum(w * c for w, c, _ in self._parts)
        return centre, max(s for _, _, s in self._parts) + max(abs(c - centre) for _, c, _ in self._parts)

    def quantile(self, probability: float) -> float:
        """Value that is not exceeded with the given probability."""
        level = real(probability, "probability")
        if not 0.0 < level < 1.0:
            raise DomainError("A quantile needs a probability between 0 and 1.", field="probability")
        centre, reach = self._frame
        low, high = centre - reach, centre + reach
        while self.cdf(low) > level:
            low -= 2.0 * (centre - low)
        while self.cdf(high) < level:
            high += 2.0 * (high - centre)
        return bracketed_zero(lambda value: self.cdf(value) - level, low, high, self.cdf(low) - level, self.cdf(high) - level,
                              relative_tolerance=1e-10, absolute_tolerance=1e-10 * reach)

    def interval(self, coverage: float) -> tuple[float, float]:
        """Central interval that holds a new value with the given probability."""
        return self.quantile(0.5 * (1.0 - coverage)), self.quantile(0.5 * (1.0 + coverage))

    @cached_property
    def _table(self) -> tuple[tuple[float, float], ...]:
        """Distribution function at 97 places that lie close together in the middle."""
        centre, _ = self._frame
        narrow = min(s for _, _, s in self._parts)
        ends = [abs(self.quantile(level) - centre) for level in (1e-4, 1.0 - 1e-4)]
        stretch = max(log(max(ends) / narrow), 1.0)
        places = [centre + max(ends) * sinh(stretch * k / 48.0) / sinh(stretch) for k in range(-48, 49)]
        return tuple((place, self.cdf(place)) for place in places)

    def crps(self, observation: float) -> float:
        """Continuous ranked probability score ``integral of (F(z) - [z >= y])^2 dz``, in the unit of the observation; smaller is better [1]_.

        Between the places of a table the distribution function counts as straight, which is right to about one part in a thousand.
        """
        seen = real(observation, "observation")
        table = sorted({*self._table, (seen, self.cdf(seen))})
        parts = []
        for (left, a), (right, b) in pairwise(table):
            first, second = (a - 1.0, b - 1.0) if left >= seen else (a, b)
            parts.append((right - left) * (first * first + first * second + second * second) / 3.0)
        # Beyond the table the score grows with the distance to an observation that lies outside.
        return fsum(parts)
