"""Bayesian calibration on a grid, with and without a term for the error of the model.

For one quantity let ``y`` be the mean of the ``n_i`` tests at length ``i``, ``W`` the sum of squares of the tests around
these means, and ``m(theta)`` the model. The statistical model is

    test = m(theta) + error(L) + scatter,      scatter ~ N(0, s^2),
    error ~ Gaussian process with covariance (ratio s)^2 c(d / l).

With the prior ``1/s`` the scatter integrates out in closed form. For ``M = ratio^2 C + diag(1/n_i)`` and
``Q = r' M^-1 r``, ``r = y - m``::

    p(data | theta, ratio, l)  ~  |M|^(-1/2) (W + Q)^(-nu/2)

with ``nu`` the number of tests, and a new test follows Student's law with ``nu`` degrees of freedom. A length at
which no growth was seen adds the probability of a rate at or below zero; the law of a new test given that is the
product of one Student density and one Student probability. No sampling of the measured values is needed.

With a scatter that is given instead of unknown, the powers become exponentials and Student's law the normal one.

``ratio = 0`` is the calibration without an error of the model. A constant in place of the model gives the two
rivals: independent errors for the mean of the other lengths, the covariance above for an interpolation.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.special import gammaln, ndtr, stdtr

Array = NDArray[np.float64]

#: Correlation length in metres: evenly spread in its logarithm between the smallest distance and the whole range.
LENGTH_RANGE_M = (0.0063, 0.0952)
#: Cells for the ratio of error and scatter, of equal probability under half of Cauchy's law, and for the correlation length.
CELLS = (12, 6)


@dataclass(frozen=True, slots=True)
class Tests:
    """Tests of one quantity by the length of the post; an empty entry says that no growth was seen."""

    values: Mapping[float, tuple[float, ...]]

    def without(self, length: float) -> Tests:
        return Tests({key: value for key, value in self.values.items() if key != length})

    @property
    def measured(self) -> list[float]:
        return [length for length, values in self.values.items() if values]

    @property
    def silent(self) -> list[float]:
        return [length for length, values in self.values.items() if not values]


@dataclass(frozen=True, slots=True)
class Law:
    """Error of the model: ratios to the scatter with correlation lengths. ``None`` as a length means independent errors."""

    nodes: tuple[tuple[float, float | None], ...]
    scatter: float | None = None  #: standard deviation of one test; None if the tests have to tell it

    @classmethod
    def none(cls, scatter: float | None = None) -> Law:
        return cls(((0.0, None),), scatter)

    @classmethod
    def independent(cls, width: float = 1.0, scatter: float | None = None) -> Law:
        return cls(tuple((ratio, None) for ratio in _ratios(width, CELLS[0])), scatter)

    @classmethod
    def smooth(cls, width: float = 1.0, scatter: float | None = None, cells: tuple[int, int] = CELLS) -> Law:
        low, high = (math.log(value) for value in LENGTH_RANGE_M)
        lengths = [math.exp(low + (k + 0.5) * (high - low) / cells[1]) for k in range(cells[1])]
        return cls(tuple((ratio, length) for ratio in _ratios(width, cells[0]) for length in lengths), scatter)

    def data(self, squares: Array, count: int) -> Array:
        """Logarithm of the density of the data for a sum of squares ``W + Q``, without the determinant."""
        if self.scatter is None:
            return np.asarray(-0.5 * count * np.log(squares))
        return np.asarray(-0.5 * squares / self.scatter ** 2)

    def variance(self, squares: Array, count: int) -> Array:
        """``s^2`` that belongs to the law of a new test."""
        return squares / count if self.scatter is None else np.full(squares.shape, self.scatter ** 2)

    def share_below(self, unit: Array, count: int) -> Array:
        return np.asarray(ndtr(unit) if self.scatter is not None else stdtr(count, unit))

    def density(self, unit: Array, count: int) -> Array:
        if self.scatter is not None:
            return np.asarray(np.exp(-0.5 * unit ** 2) / math.sqrt(2.0 * math.pi))
        factor = math.exp(gammaln(0.5 * (count + 1)) - gammaln(0.5 * count)) / math.sqrt(count * math.pi)
        return np.asarray(factor * (1.0 + unit ** 2 / count) ** (-0.5 * (count + 1)))

    def widened(self, unit: Array, count: int) -> Array:
        """Factor on the variance of a second new test once the first lies ``unit`` from its centre."""
        return np.asarray((count + unit ** 2) / (count + 1)) if self.scatter is None else np.ones(unit.shape)


def _ratios(width: float, cells: int) -> list[float]:
    return [width * math.tan(0.5 * math.pi * (k + 0.5) / cells) for k in range(cells)]


def correlation(one: Sequence[float], two: Sequence[float], length: float | None) -> Array:
    """Matern's covariance of order 3/2 with variance one, or no correlation at all."""
    distance = np.abs(np.subtract.outer(np.asarray(one, dtype=float), np.asarray(two, dtype=float)))
    if length is None:
        return np.asarray(distance == 0.0, dtype=float)
    scaled = math.sqrt(3.0) * distance / length
    return np.asarray((1.0 + scaled) * np.exp(-scaled))


@dataclass(frozen=True, slots=True)
class _Node:
    """One ratio and one correlation length: what does not depend on the parameters of the model."""

    weights: Array  #: of the residuals in the mean of each new test, one row per new test
    shape: Array  #: covariance of the new tests over s^2
    root: Array  #: inverse of the Cholesky factor of M
    log_size: float  #: -log |M| / 2


def _nodes(tests: Tests, targets: Sequence[float], law: Law) -> list[_Node]:
    known = tests.measured
    noise = np.diag([1.0 / len(tests.values[length]) for length in known])
    nodes = []
    for ratio, length in law.nodes:
        matrix = ratio ** 2 * correlation(known, known, length) + noise
        cross = ratio ** 2 * correlation(targets, known, length)
        weights = np.linalg.solve(matrix, cross.T).T
        shape = ratio ** 2 * correlation(targets, targets, length) + np.eye(len(targets)) - weights @ cross.T
        root = np.linalg.inv(np.linalg.cholesky(matrix))
        nodes.append(_Node(weights, shape, root, float(np.log(np.diag(root)).sum())))
    return nodes


def _spread(tests: Tests) -> tuple[Array, float, int]:
    """Means, sum of squares around them and number of tests."""
    means = np.array([math.fsum(values) / len(values) for values in (tests.values[length] for length in tests.measured)])
    inside = math.fsum((value - mean) ** 2 for length, mean in zip(tests.measured, means, strict=True)
                       for value in tests.values[length])
    return means, inside, sum(len(values) for values in tests.values.values())


def _rows(tests: Tests, model: Mapping[float, Array], law: Law) -> Iterator[Array]:
    """Logarithm of ``p(data | theta, node)`` for one node of the law after the other."""
    means, inside, count = _spread(tests)
    residuals = np.array([mean - model[length] for length, mean in zip(tests.measured, means, strict=True)])
    silent = tests.silent
    for node in _nodes(tests, silent, law):
        squares = inside + ((node.root @ residuals) ** 2).sum(axis=0)
        row = node.log_size + law.data(squares, count)
        for k, length in enumerate(silent):  # one length at most
            centre = model[length] + node.weights[k] @ residuals
            unit = -centre / np.sqrt(node.shape[k, k] * law.variance(squares, count))
            row = row + np.log(np.maximum(law.share_below(unit, count), 1e-300))
        yield np.where(np.isfinite(row), row, -np.inf)


def log_likelihood(tests: Tests, model: Mapping[float, Array], law: Law) -> Array:
    """Logarithm of ``p(data | theta)``, the mean over the nodes of the law, for every parameter set."""
    total: Array | None = None
    for row in _rows(tests, model, law):
        total = row if total is None else np.logaddexp(total, row)
    assert total is not None
    return np.asarray(total - math.log(len(law.nodes)))


@dataclass(frozen=True, slots=True)
class Prediction:
    """Law of one new test on a grid of values."""

    values: Array
    density: Array

    @property
    def probabilities(self) -> Array:
        steps = np.diff(self.values)
        total = np.concatenate(([0.0], np.cumsum(0.5 * steps * (self.density[1:] + self.density[:-1]))))
        return np.asarray(total / total[-1])

    def quantile(self, share: float) -> float:
        return float(np.interp(share, self.probabilities, self.values))

    def below(self, value: float) -> float:
        return float(np.interp(value, self.values, self.probabilities))

    def score(self, observed: float | None) -> float:
        """Continuous ranked probability score. ``None`` stands for a rate at or below zero and scores the part above."""
        share, edge = self.probabilities, 0.0 if observed is None else observed
        at_edge = float(np.interp(edge, self.values, share))
        left, right = self.values < edge, self.values > edge
        above = np.trapezoid((1.0 - np.append(at_edge, share[right])) ** 2, np.append(edge, self.values[right]))
        if observed is None:
            return float(above)
        return float(above + np.trapezoid(np.append(share[left], at_edge) ** 2, np.append(self.values[left], edge)))


def posterior(tests: Mapping[str, Tests], models: Mapping[str, Mapping[float, Array]], laws: Mapping[str, Law],
              prior: Array) -> Array:
    """Weights of the parameter sets for all quantities together; they add up to one."""
    total = np.log(np.maximum(prior, 1e-300))
    for name, item in tests.items():
        total = total + log_likelihood(item, models[name], laws[name])
    weights = np.exp(total - total.max())
    return np.asarray(weights / weights.sum())


def predict(tests: Tests, model: Mapping[float, Array], law: Law, weights: Array, target: float, values: Array,
            draws: int = 1500) -> Prediction:
    """Law of one new test at ``target``.

    Parameters
    ----------
    tests : Tests
        What was used, without the target.
    model : dict
        Computed values at every length, one per parameter set.
    law : Law
        Error of the model.
    weights : array
        Weights of the parameter sets, of all quantities together.
    target : float
        Length of the new test.
    values : array
        Grid on which the law is returned.
    draws : int
        Parameter sets that stand for the grid, chosen at even steps of the summed weights.
    """
    order = np.flatnonzero(weights > 0.0)
    steps = (np.arange(draws) + 0.5) / draws
    chosen = order[np.minimum(np.searchsorted(np.cumsum(weights[order]), steps * weights[order].sum()), order.size - 1)]
    unique, counts = np.unique(chosen, return_counts=True)
    local = {length: column[unique] for length, column in model.items()}
    rows = np.array(list(_rows(tests, local, law)))
    inner = np.exp(rows - rows.max(axis=0))
    inner = inner / inner.sum(axis=0) * counts / draws
    means, inside, count = _spread(tests)
    residuals = np.array([mean - local[length] for length, mean in zip(tests.measured, means, strict=True)])
    silent = tests.silent
    density = np.zeros(values.size)
    for node, share in zip(_nodes(tests, [target, *silent], law), inner, strict=True):
        keep = share > 1e-9
        if not keep.any():
            continue
        variance = law.variance(inside + ((node.root @ residuals[:, keep]) ** 2).sum(axis=0), count)
        centres = [local[length][keep] + node.weights[k] @ residuals[:, keep] for k, length in enumerate([target, *silent])]
        scale = np.sqrt(node.shape[0, 0] * variance)
        unit = (values[:, None] - centres[0]) / scale
        part = law.density(unit, count) / scale
        if silent:
            slope = node.shape[1, 0] / node.shape[0, 0]
            left = node.shape[1, 1] - node.shape[1, 0] * slope
            centre = centres[1] + slope * (values[:, None] - centres[0])
            wide = np.sqrt(left * variance * law.widened(unit, count))
            part = part * law.share_below(-centre / wide, count + 1) / np.maximum(
                law.share_below(-centres[1] / np.sqrt(node.shape[1, 1] * variance), count), 1e-300)
        density += part @ share[keep]
    return Prediction(values, density)


def constant(tests: Tests, law: Law, target: float, values: Array) -> Prediction:
    """Prediction of a rival that knows no model: an unknown constant with the given law of errors."""
    levels = np.linspace(-1500.0, 1500.0, 1501)
    model = {length: levels for length in (*tests.values, target)}
    weights = posterior({"rate": tests}, {"rate": model}, {"rate": law}, np.ones(levels.size))
    return predict(tests, model, law, weights, target, values)


def interval(values: Array, weights: Array, share: float = 0.95) -> tuple[float, float]:
    """Central interval of a parameter that stands on a grid, from the weights of the grid points."""
    levels, place = np.unique(values, return_inverse=True)
    each = np.bincount(place, weights=weights)
    total = np.cumsum(each) - 0.5 * each
    low, high = (float(np.interp(p * each.sum(), total, levels)) for p in (0.5 - 0.5 * share, 0.5 + 0.5 * share))
    return low, high


def record(prediction: Prediction, observed: Sequence[float]) -> dict[str, Any]:
    """What a prediction says about the tests at its length."""
    low, high = prediction.quantile(0.025), prediction.quantile(0.975)
    if observed:
        covered = all(low <= value <= high for value in observed)
        score = math.fsum(prediction.score(value) for value in observed) / len(observed)
    else:
        covered, score = low <= 0.0, prediction.score(None)
    return {"median": prediction.quantile(0.5), "low": low, "high": high, "covered": covered, "score": score,
            "probability_of_no_growth": prediction.below(0.0)}
