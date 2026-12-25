"""Burning-rate response from a measured or simulated flame transfer function.

A flame computed with CFD, or measured in a driven combustor, comes as a table:
gain and phase of the heat release over the pressure at a number of real
frequencies. The chamber solver needs more, a function that is analytic in the
complex frequency ``s = alpha + i omega``, because it counts modes that grow and
decay.

Model. A flame remembers the past for a finite time. Its answer to a short
pressure pulse is therefore a sequence of pulses at the lags ``0, d, 2 d, ... T``
and its response is::

    R(s) = sum_k a_k exp(-s k d)

This function has no poles, so the count of the modes stays exact. A sensitive
time lag ``n (1 - exp(-s tau))`` is the special case of two weights. The real
weights ``a_k`` minimize::

    mean |R(i omega_r) - R_r|^2 + lambda sum_k (a_k exp(D k d))^2

The second term is the mean square of the response to a pressure that decays at
the rate ``D``. A decaying pressure was larger in the past and multiplies the
weight at the lag ``t`` by ``exp(D t)``, so that a long memory must be earned by
the data. ``lambda`` and ``D`` are taken from the table itself, by generalized
cross-validation [1]_: the misfit over the squared share of the data that is not
used up by the fit is smallest. Two guards apply. A misfit below 0.1 % of the
largest gain counts as 0.1 %, and the parameters count 1.2 times.

Uncertainty. The scatter of the rows, ``sigma^2`` = misfit over the number of
data that the fit leaves free, and the penalty give a standard error of ``R`` at
every ``s`` [2]_. It grows with the decay rate. ``minimum_growth_rate_s`` is where
its mean over the table reaches the accepted error; modes that decay faster are
beyond the reach of the table. This was tried on tables of known flames with
0 to 8 % noise: the true error stayed below twice the standard error, at real
frequencies and at that limit, in 98 of 100 of the 1070 tables with 14 rows and
more, but only in 81 of 100 of the noisy ones with 4 to 13 rows, which can be
fitted nearly exactly, noise included. The other exceptions are flames with a
weak second answer after 1 to 3 ms that hides in the noise.

The step ``d`` is a third of the shortest period of the table. The memory ``T`` is at
most half the inverse of the largest frequency gap: a longer lag turns the
phase by more than half a turn from one point to the next, and the table cannot
tell it from a shorter one.

Outside the frequency range of the table the function is an extrapolation;
:meth:`TransferFunctionResponse.covers` tells the two apart.

References
----------
.. [1] GOLUB-HEATH-WAHBA-1979. G. H. Golub, M. Heath and G. Wahba, "Generalized
       Cross-Validation as a Method for Choosing a Good Ridge Parameter",
       Technometrics 21(2), 215-223, 1979,
       https://doi.org/10.1080/00401706.1979.10489751
.. [2] WAHBA-1983-INTERVALS. G. Wahba, "Bayesian Confidence Intervals", Statistics
       860, Lecture 13 (after J. Royal Statistical Society B 45, 133-150, 1983),
       https://pages.stat.wisc.edu/~wahba/stat860public/lect/lect13/lect13.pdf
"""

from __future__ import annotations

import cmath
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import accumulate, pairwise
from math import ceil, cos, exp, fsum, pi, radians, sin, sqrt
from operator import mul
from typing import NamedTuple

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.validation import numeric_range_guard, real_tuple

from ._checks import nonnegative, positive

__all__ = ["TransferFunctionResponse", "fit_transfer_function"]

_MAXIMUM_LAGS = 160
#: Penalties ``lambda`` tried, and decay rates ``D`` over the highest frequency.
_PENALTIES = (1e-1, 1e-2, 1e-3, 1e-4, 1e-5, 1e-6, 1e-8)
_DECAY_RATES = tuple(0.2 * pi / 2 ** k for k in range(5))
#: No table is better than this, over its largest gain.
_BEST_TABLE = 1e-3
#: Weight of the number of parameters in the cross-validation.
_PARAMETER_WEIGHT = 1.2


@dataclass(frozen=True, slots=True)
class TransferFunctionResponse:
    """Response fitted to a table; call it with ``s``.

    Attributes
    ----------
    lag_step_s : float
        ``d``.
    weights : tuple of float
        ``a_0 ... a_K``.
    minimum_frequency_hz, maximum_frequency_hz : float
        Range of the table.
    rms_error, maximum_error : float
        Distance of the fit from the table, over the largest gain in it.
    minimum_growth_rate_s : float
        Growth rate, below 0, down to which the standard error stays within the
        accepted error.
    smoothing : float
        The penalty ``lambda`` that was used.
    error_rows : tuple of tuple of float
        Lower triangular matrix ``sigma L^-1`` of :meth:`standard_error`.
    """

    lag_step_s: float
    weights: tuple[float, ...]
    minimum_frequency_hz: float
    maximum_frequency_hz: float
    rms_error: float
    maximum_error: float
    minimum_growth_rate_s: float
    smoothing: float
    error_rows: tuple[tuple[float, ...], ...] = field(repr=False)

    @property
    def memory_s(self) -> float:
        """Longest lag."""
        return self.lag_step_s * (len(self.weights) - 1)

    def covers(self, frequency_hz: float) -> bool:
        """True when the table reaches this frequency."""
        return self.minimum_frequency_hz <= frequency_hz <= self.maximum_frequency_hz

    def __call__(self, s: complex) -> complex:
        # Horner's rule in exp(-s d).
        step, value = cmath.exp(-s * self.lag_step_s), 0j
        for weight in reversed(self.weights):
            value = value * step + weight
        return value

    def standard_error(self, s: complex) -> float:
        """Standard error of the response at ``s``: root mean square of the modulus of its error."""
        return _standard_error(self.error_rows, self.lag_step_s, s)


class _Fit(NamedTuple):
    """One choice of ``lambda`` and ``D``."""

    score: float
    penalty: float
    weights: list[float]
    #: Columns of ``L^-1`` from the diagonal down.
    columns: list[list[float]]
    variance: float


@numeric_range_guard("frequencies_hz")
def fit_transfer_function(frequencies_hz: Sequence[float], gains: Sequence[float], phases_deg: Sequence[float], *,
                          memory_s: float | None = None, smoothing: float | None = None,
                          accepted_error: float = 0.1) -> TransferFunctionResponse:
    """Analytic response from gain and phase at real frequencies.

    Parameters
    ----------
    frequencies_hz : sequence of float
        Rising, 4 to 400 values above 0.
    gains : sequence of float
        ``|(w'/w)/(p'/p)|``, relative heat release over relative pressure.
    phases_deg : sequence of float
        Phase of the heat release against the pressure; negative when it comes
        later. A pure lag ``tau`` has the phase ``-360 f tau``.
    memory_s : float, optional
        Longest lag; by default as long as the table can resolve, and at most
        three periods of its lowest frequency.
    smoothing : float, optional
        Penalty ``lambda``, 1e-10 to 1. By default the table decides.
    accepted_error : float, optional
        Error of the response that is accepted, over the largest gain: for the
        root-mean-square misfit, and for the standard error that sets
        ``minimum_growth_rate_s``.

    Returns
    -------
    TransferFunctionResponse

    Raises
    ------
    ConvergenceError
        If the misfit or the standard error at real frequencies exceeds
        ``accepted_error``: the memory is too short, the points contradict each
        other, or they are too few.
    """
    frequencies = real_tuple(frequencies_hz, "frequencies_hz")
    sizes, phases = real_tuple(gains, "gains"), real_tuple(phases_deg, "phases_deg")
    if not 4 <= len(frequencies) <= 400 or not len(frequencies) == len(sizes) == len(phases):
        raise DomainError("The table needs 4 to 400 rows of frequency, gain and phase.", field="frequencies_hz")
    if frequencies[0] <= 0.0 or any(b <= a for a, b in pairwise(frequencies)):
        raise DomainError("The frequencies must rise and be above 0.", field="frequencies_hz")
    if min(sizes) < 0.0 or max(sizes) == 0.0:
        raise DomainError("The gains must not be negative, and not all zero.", field="gains")
    if smoothing is not None and not 1e-10 <= positive(smoothing, "smoothing") <= 1.0:
        raise DomainError("smoothing must be from 1e-10 to 1.", field="smoothing")
    accepted = nonnegative(accepted_error, "accepted_error")
    step = 1.0 / (3.0 * frequencies[-1])
    gap = max(b - a for a, b in pairwise(frequencies))
    if memory_s is None:
        memory = min(0.5 / gap, 3.0 / frequencies[0])
    else:
        memory = positive(memory_s, "memory_s")
        if memory > 0.5 / gap * (1.0 + 1e-9):
            raise DomainError("The frequency gaps of the table cannot resolve so long a memory.", field="memory_s",
                              details={"longest_memory_s": 0.5 / gap})
    count = min(max(ceil(memory / step), 1), _MAXIMUM_LAGS) + 1
    largest = max(sizes)
    values = [cmath.rect(size / largest, radians(phase)) for size, phase in zip(sizes, phases)]
    fit = _cross_validated(frequencies, values, step, count, _PENALTIES if smoothing is None else (smoothing,))
    scatter = largest * sqrt(fit.variance)
    rows = tuple(tuple(scatter * fit.columns[k][i - k] for k in range(i + 1)) for i in range(len(fit.columns)))
    weights = tuple(largest * weight for weight in fit.weights)
    lowest, highest = frequencies[0], frequencies[-1]
    errors = [abs(_sum_of_lags(weights, 2j * pi * frequency * step) - largest * value) / largest
              for frequency, value in zip(frequencies, values)]
    mean = sqrt(fsum(error * error for error in errors) / len(errors))
    stations = [lowest + (highest - lowest) * (k + 0.5) / 12.0 for k in range(12)]

    def standard_error(decay: float) -> float:
        return sqrt(fsum(_standard_error(rows, step, complex(-decay, 2.0 * pi * frequency)) ** 2
                         for frequency in stations) / len(stations)) / largest

    known = standard_error(0.0)
    if max(mean, known) > accepted:
        raise ConvergenceError("The transfer function does not follow the table.", code="transfer_function_misfit",
                               field="gains", details={"rms_error": mean, "maximum_error": max(errors),
                                                       "standard_error": known, "memory_s": step * (count - 1)})
    low, high = 0.0, _DECAY_RATES[0] * highest
    if standard_error(high) <= accepted:
        low = high
    for _ in range(12 if low == 0.0 else 0):
        middle = 0.5 * (low + high)
        low, high = (middle, high) if standard_error(middle) <= accepted else (low, middle)
    return TransferFunctionResponse(step, weights, lowest, highest, mean, max(errors), -low, fit.penalty, rows)


def _sum_of_lags(weights: Sequence[float], angle: complex) -> complex:
    step, value = cmath.exp(-angle), 0j
    for weight in reversed(weights):
        value = value * step + weight
    return value


def _standard_error(rows: Sequence[Sequence[float]], step: float, s: complex) -> float:
    lags = [cmath.exp(-s * step * k) for k in range(len(rows))]
    real, imaginary = [value.real for value in lags], [value.imag for value in lags]
    return sqrt(fsum(fsum(map(mul, row, real)) ** 2 + fsum(map(mul, row, imaginary)) ** 2 for row in rows))


def _cross_validated(frequencies: Sequence[float], values: Sequence[complex], step: float, count: int,
                     penalties: Sequence[float]) -> _Fit:
    """The fit with the smallest cross-validation score [1]_ over the penalties and decay rates.

    ``values`` are over the largest gain. The normal matrix has equal diagonals, because
    ``cos a cos b + sin a sin b = cos(a - b)``.
    """
    # Each point stands for the frequency interval around it.
    last = len(frequencies) - 1
    widths = [0.5 * (frequencies[min(k + 1, last)] - frequencies[max(k - 1, 0)]) for k in range(last + 1)]
    total = fsum(widths)
    angles = [2.0 * pi * frequency * step for frequency in frequencies]
    diagonals = [fsum(width * cos(k * angle) for width, angle in zip(widths, angles)) / total for k in range(count)]
    right = [fsum(width * (value.real * cos(k * angle) - value.imag * sin(k * angle))
                  for width, value, angle in zip(widths, values, angles)) / total for k in range(count)]
    square = fsum(width * abs(value) ** 2 for width, value in zip(widths, values)) / total
    best: _Fit | None = None
    for rate in _DECAY_RATES:
        growth = exp(2.0 * rate * frequencies[-1] * step)
        for penalty in penalties:
            # Weights whose penalty is so large are zero.
            terms = [term for term in accumulate([growth] * (count - 1), mul, initial=penalty) if term < 1e8]
            fit = _penalized(diagonals, right[:len(terms)], square, 2 * len(frequencies), terms)
            if fit is not None and (best is None or fit.score < best.score):
                best = fit
    if best is None:
        raise ConvergenceError("The table has too few rows for this penalty; raise the smoothing.",
                               code="transfer_function_singular", field="smoothing")
    return best


def _penalized(diagonals: Sequence[float], right: Sequence[float], square: float, equations: int,
               terms: Sequence[float]) -> _Fit | None:
    """Least squares with one penalty per weight; None when the fit uses up the data."""
    size = len(terms)
    factor: list[list[float]] = []
    columns: list[list[float]] = []
    for i in range(size):
        row: list[float] = []
        for j in range(i):
            row.append((diagonals[i - j] - fsum(map(mul, row, factor[j]))) / factor[j][j])
        pivot = diagonals[0] + terms[i] - fsum(map(mul, row, row))
        if pivot <= 0.0:
            return None
        pivot = sqrt(pivot)
        for j, column in enumerate(columns):
            column.append(-fsum(map(mul, row[j:], column)) / pivot)
        columns.append([1.0 / pivot])
        factor.append([*row, pivot])
    reduced = [fsum(columns[j][i - j] * right[j] for j in range(i + 1)) for i in range(size)]
    weights = [fsum(map(mul, columns[j], reduced[j:])) for j in range(size)]
    parameters = size - fsum(term * fsum(map(mul, column, column)) for term, column in zip(terms, columns))
    free = 1.0 - _PARAMETER_WEIGHT * parameters / equations
    if free < 0.05:
        return None
    misfit = square - fsum(map(mul, weights, right)) - fsum(term * weight ** 2 for term, weight in zip(terms, weights))
    misfit = max(misfit, 0.0) + _BEST_TABLE ** 2
    return _Fit(misfit / free ** 2, terms[0], weights, columns, misfit / (equations - parameters))
