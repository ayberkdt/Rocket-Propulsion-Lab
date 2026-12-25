"""Distribution of one more value after a few groups, when the spreads between them are uncertain themselves.

Burn ``j`` of engine ``i`` gives ``x_ij = mu + b_i + w_ij + e_ij``: a consensus, the effect of the engine with variance
``B``, the deviation of the burn with variance ``W``, and a measurement error with the stated standard uncertainty
``u_ij``. A few engines determine ``B`` and ``W`` poorly, the more so the larger the measurement errors are. Yet at
the true variances the two sums of squares

    sum_ij (x_ij - m_i)**2/(W + u_ij**2)   and   sum_i (m_i - mu)**2/(B + v_i),   v_i = 1/sum_j 1/(W + u_ij**2),

with weighted means ``m_i`` and ``mu``, have chi-square distributions with ``N - k`` and ``k - 1`` degrees of freedom.
Read the other way round, every value of chi-square stands for one variance, zero if the sum is smaller even there [1]_.
So the data give a distribution for each variance, a confidence distribution [2]_ [3]_. A further value has the mean, over
these distributions, of normal distributions with the centre ``mu`` and the variance ``B + W + var(mu)``.

Without measurement errors and with one value from each group this is exactly Student's distribution with ``k - 1``
degrees of freedom. ``scripts/calibration_coverage.py`` counts how often the intervals hold a new engine.

References
----------
.. [1] VIECHTBAUER-2007. W. Viechtbauer, "Confidence intervals for the amount of heterogeneity in meta-analysis",
       Statistics in Medicine 26(1), 37-52, 2007, https://doi.org/10.1002/sim.2514
.. [2] NAGASHIMA-2019. K. Nagashima, H. Noma and T. A. Furukawa, "Prediction intervals for random-effects meta-analysis:
       a confidence distribution approach", Statistical Methods in Medical Research 28(6), 1689-1702, 2019,
       https://doi.org/10.1177/0962280218773520
.. [3] NOMA-SCHWARZER-2026. H. Noma and G. Schwarzer, "Frequentist prediction intervals for random-effects
       meta-analysis via confidence-distribution propagation", arXiv:2608.26527, https://arxiv.org/abs/2608.26527
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from math import erf, exp, fsum, lgamma, log, pi, sqrt
from typing import NamedTuple

from rocket_propulsion.core.errors import ConvergenceError

from .burn_metrics import gauss_legendre
from .marginal_numerics import MAXIMUM_DEGREES, _student_hint, student_quantile

#: Values of chi-square; the density of one or two degrees of freedom reaches far down.
_NODES, _NODES_FOR_FEW = 20, 48
#: Share of a normal distribution within one standard deviation.
_ONE_SIGMA = erf(sqrt(0.5))

Value = tuple[float, float]


class Part(NamedTuple):
    """One normal distribution of the mean."""

    weight: float
    centre: float
    variance: float


def _chi_square(degrees: int, limit: float) -> tuple[list[tuple[float, float]], float]:
    """Values of chi-square below ``limit`` with their probabilities, and the probability above it."""
    # Beyond these ends the density has fallen by a factor of about 1e7: like a normal one for many degrees of freedom,
    # like a power for few.
    high = min(log(1.0 + sqrt(2.0 / degrees) * 5.5 + 16.0 / degrees), log(limit / degrees))
    low = min(-(sqrt(64.0 / degrees) + 32.0 / degrees), high - 32.0 / degrees)
    nodes, weights = gauss_legendre(_NODES if degrees > 2 else _NODES_FOR_FEW)
    constant = 0.5 * degrees * log(2.0) + lgamma(0.5 * degrees)
    found = []
    for node, weight in zip(nodes, weights):
        q = degrees * exp(0.5 * (low + high) + 0.5 * (high - low) * node)
        found.append((q, 0.5 * (high - low) * weight * exp(0.5 * degrees * log(q) - 0.5 * q - constant)))
    return found, max(1.0 - fsum(share for _, share in found), 0.0)


def _squares(values: Sequence[Value], groups: Sequence[int], variance: float, floor: float) -> tuple[float, float]:
    """Weighted sum of squares about the weighted means of the groups for one variance, and its slope with the sign changed."""
    square = slope = 0.0
    start = 0
    for size in groups:
        part = [(1.0 / (variance + max(own, floor)), value) for value, own in values[start:start + size]]
        mean = fsum(weight * value for weight, value in part) / fsum(weight for weight, _ in part)
        for weight, value in part:
            term = weight * (value - mean) ** 2
            square += term
            slope += weight * term
        start += size
    return square, slope


def _variances(values: Sequence[Value], groups: Sequence[int], floor: float) -> list[tuple[float, float]]:
    """Every variance that the data allow, with its probability.

    The sum of squares is a convex falling function of the variance, so each value of chi-square below the sum for no
    variance stands for one variance. Newton's method on the reciprocal of the sum finds it from zero. The other values
    mean that there is no variance.
    """
    largest = _squares(values, groups, 0.0, floor)[0]
    if largest <= 0.0:
        return [(0.0, 1.0)]
    below, above = _chi_square(len(values) - len(groups), largest)
    found = [(0.0, above)] if above > 1.0e-9 else []
    for target, share in below:
        variance = 0.0
        for _ in range(200):
            square, slope = _squares(values, groups, variance, floor)
            step = (square - target) / slope * square / target
            variance += max(step, 0.0)
            if step <= 1.0e-10 * variance:
                break
        else:
            raise ConvergenceError("A variance between groups was not found.", code="variance_not_found")
        found.append((variance, share))
    total = fsum(share for _, share in found)
    return [(variance, share / total) for variance, share in found]


def _means(values: Sequence[Value], groups: Sequence[int], variance: float, floor: float) -> list[Value]:
    """Weighted mean of each group with its variance."""
    found = []
    start = 0
    for size in groups:
        weights = [1.0 / (variance + max(own, floor)) for _, own in values[start:start + size]]
        total = fsum(weights)
        found.append((fsum(weight * value for weight, (value, _) in zip(weights, values[start:start + size])) / total, 1.0 / total))
        start += size
    return found


@lru_cache(maxsize=64)
def further_group(groups: tuple[tuple[Value, ...], ...], known_consensus: bool = False) -> tuple[Part, ...]:
    """Distribution of a value from a new group.

    Parameters
    ----------
    groups : tuple of tuple of (float, float)
        For each group its values with the variances of their measurement. If every group has one value, the spread
        within groups counts as part of the spread between them.
    known_consensus : bool, optional
        Leave out the uncertainty of the consensus, for a caller who counts it separately.

    Returns
    -------
    tuple of Part
        Normal distributions with their weights.
    """
    values, sizes, floor = _table(groups)
    parts = []
    for inside, share in _variances(values, sizes, floor) if len(values) > len(groups) else [(0.0, 1.0)]:
        means = _means(values, sizes, inside, floor)
        for between, second in _variances(means, [len(means)], floor):
            centre, variance = _means(means, [len(means)], between, floor)[0]
            parts.append(Part(share * second, centre, max(between + inside, floor) + (0.0 if known_consensus else variance)))
    return tuple(parts)


def _table(groups: tuple[tuple[Value, ...], ...]) -> tuple[list[Value], list[int], float]:
    """All values, the sizes of the groups, and the smallest variance of a measurement that is distinguished from none."""
    values = [item for group in groups for item in group]
    return values, [len(group) for group in groups], (1.0e-12 * max(max(abs(value) for value, _ in values), 1.0)) ** 2


@lru_cache(maxsize=64)
def further_value(groups: tuple[tuple[Value, ...], ...], number: int) -> tuple[Part, ...]:
    """Distribution of another value from one of the groups; ``groups`` as in :func:`further_group`."""
    values, sizes, floor = _table(groups)
    parts = []
    for inside, share in _variances(values, sizes, floor):
        centre, variance = _means(groups[number], [len(groups[number])], inside, floor)[0]
        parts.append(Part(share, centre, inside + variance))
    return tuple(parts)


def half_width(parts: Sequence[Part], centre: float, coverage: float, further_variance: float = 0.0) -> float:
    """Distance from ``centre`` within which the distribution has the probability ``coverage``."""
    items = [(part.weight, part.centre - centre, sqrt(part.variance + further_variance)) for part in parts]
    low, high = 0.0, max(abs(shift) + 2.0 * sigma for _, shift, sigma in items)

    def inside(reach: float) -> tuple[float, float]:
        total = density = 0.0
        for weight, shift, sigma in items:
            above, below = (reach - shift) / sigma, (reach + shift) / sigma
            total += 0.5 * weight * (erf(above / sqrt(2.0)) + erf(below / sqrt(2.0)))
            density += weight * (exp(-0.5 * above * above) + exp(-0.5 * below * below)) / (sigma * sqrt(2.0 * pi))
        return total, density

    while inside(high)[0] < coverage:
        low, high = high, 4.0 * high
        if high > 1.0e6 * max(sigma for _, _, sigma in items):  # the weights add up to one only within rounding
            break
    reach = 0.5 * (low + high)
    for _ in range(200):
        total, density = inside(reach)
        if total < coverage:
            low = reach
        else:
            high = reach
        following = reach + (coverage - total) / density if density > 0.0 else high
        following = following if low < following < high else 0.5 * (low + high)
        if abs(following - reach) <= 1.0e-12 * following:
            return following
        reach = following
    raise ConvergenceError("The width of an interval was not found.", code="width_not_found")


def as_student(parts: Sequence[Part], centre: float, coverage: float, further_variance: float = 0.0, *,
               least: int = 1) -> tuple[float, int]:
    """Scale and degrees of freedom of Student's distribution with the same interval at ``coverage``.

    The degrees are the largest number, and at least ``least``, whose interval grows as much from one standard
    deviation (68 %) to ``coverage`` as that of the distribution.
    """
    wide = half_width(parts, centre, coverage, further_variance)
    ratio = (1.0 - 5.0e-4) * wide / half_width(parts, centre, _ONE_SIGMA, further_variance)
    low, high = least, MAXIMUM_DEGREES
    while low < high:
        middle = (low + high + 1) // 2
        if _student_hint(0.5 * coverage, middle) >= ratio * _student_hint(0.5 * _ONE_SIGMA, middle):
            low = middle
        else:
            high = middle - 1
    return wide / student_quantile(0.5 * (1.0 + coverage), low), low
