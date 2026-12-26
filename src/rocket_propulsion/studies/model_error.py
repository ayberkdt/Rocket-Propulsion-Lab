"""Error of a model in an experiment that nobody has made yet, from the experiments that were compared with it.

Every compared value gives a factor, measured over computed. Values of one experiment share their error: one chamber, one fluid or one test stand is off as a
whole. Hundreds of readings from three rigs are therefore three pieces of evidence about a fourth rig, not hundreds. The logarithm of the factor is described as::

    y = m + f(x) + b_i + g_i(x) + e

``m`` is the bias that all experiments share and ``f`` how it changes over a place ``x`` of the domain, such as the area ratio along a nozzle. ``b_i`` and ``g_i`` are the
level and the shape of the error that belong to experiment ``i`` alone, ``e`` is the scatter of its readings. ``f`` and ``g_i`` are smooth random curves [1]_ between a few
knots. All variances are unknown. They are not estimated once and then taken for true: the prediction is the mean over all their values, weighted by how well these describe the
data [2]_. With few experiments that makes the interval wide, as it must be.

The variance between experiments has the prior density that follows from its Fisher information, ``p(t) ~ t sqrt(sum 1/(s_i^2 + t^2)^2)`` with ``s_i`` the standard
error of experiment ``i``. It needs no number from the user. In invented campaigns the intervals then hold the stated share of new experiments (``tests/test_model_error.py``).

Limits: at least three experiments; the experiments must be exchangeable, which means that nobody could say beforehand which of them has the larger error; no
statement outside the places that were compared. A prediction for another kind of propellant, size or flow regime than those compared rests on nothing here.

References
----------
.. [1] RASMUSSEN-WILLIAMS-2006. C. E. Rasmussen and C. K. I. Williams, "Gaussian Processes for Machine Learning", 2006, Sections 2.2 and 4.2,
       https://gaussianprocess.org/gpml/
.. [2] NASA-20150006032. NASA, "Calibration of Predictor Models Using Multiple Validation Experiments",
       https://ntrs.nasa.gov/citations/20150006032
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from math import exp, fsum, log, sqrt

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.linalg import cholesky
from rocket_propulsion.core.predictive import (
    ModelWeights,
    StudentMixture,
    interval_score,
    matern_five_halves,
    stacking_weights,
)
from rocket_propulsion.core.validation import real

__all__ = ["ComparedValue", "FactorPrediction", "ModelError", "UnseenExperiment", "fit_model_error", "leave_one_experiment_out", "weigh_descriptions"]

#: Lengths over which the curves change, as fractions of the range of the places. Each counts the same beforehand.
_LENGTHS = (0.25, 0.5, 1.0)
#: Ratio of neighbouring values in the grid of the unknown standard deviations.
_STEP = 1.8


@dataclass(frozen=True, slots=True)
class ComparedValue:
    """One measured value and the value that the model gave for it.

    Attributes
    ----------
    experiment : str
        What shares its error: test stand, chamber, fluid.
    computed, measured : float
        Positive, in the same unit.
    place : float or None
        Where in the domain the value belongs, for example the logarithm of an area ratio.
    """

    experiment: str
    computed: float
    measured: float
    place: float | None = None


@dataclass(frozen=True, slots=True)
class FactorPrediction:
    """What the computed value must be multiplied by in a new experiment.

    Attributes
    ----------
    median, lower, upper : float
        Factor that is exceeded with probability one half, and the interval with the asked coverage.
    coverage : float
    logarithm : StudentMixture
        Distribution of the logarithm of the factor.
    """

    median: float
    lower: float
    upper: float
    coverage: float
    logarithm: StudentMixture


@dataclass(frozen=True, slots=True)
class _Block:
    """Sums of one experiment: ``H'H``, ``H'y``, ``y'y`` and the number of readings."""

    name: str
    normal: list[list[float]]
    right: list[float]
    square: float
    count: int


@dataclass(frozen=True, slots=True)
class _Candidate:
    """One choice of the unknown ratios with what follows from it."""

    weight: float
    level: float
    own_curve: float
    length: int
    centre: list[float]
    #: Lower Cholesky factor of the matrix of the common level and curve.
    factor: tuple[tuple[float, ...], ...]
    variance: float


def _forward(lower: Sequence[Sequence[float]], rhs: Sequence[float]) -> list[float]:
    found: list[float] = []
    for i, row in enumerate(lower):
        found.append((rhs[i] - fsum(row[k] * found[k] for k in range(i))) / row[i])
    return found


def _backward(lower: Sequence[Sequence[float]], rhs: Sequence[float]) -> list[float]:
    size = len(rhs)
    found = [0.0] * size
    for i in range(size - 1, -1, -1):
        found[i] = (rhs[i] - fsum(lower[k][i] * found[k] for k in range(i + 1, size))) / lower[i][i]
    return found


def _factor(matrix: Sequence[Sequence[float]]) -> tuple[tuple[float, ...], ...]:
    lower = cholesky(matrix)
    if lower is None:
        raise ConvergenceError("The variances of this error cannot be separated by the given values.", code="singular_model_error")
    return lower


def _log_determinant(lower: Sequence[Sequence[float]]) -> float:
    return 2.0 * fsum(log(row[i]) for i, row in enumerate(lower))


def _inverse(matrix: list[list[float]]) -> list[list[float]]:
    lower, size = _factor(matrix), len(matrix)
    columns = [_backward(lower, _forward(lower, [float(i == j) for i in range(size)])) for j in range(size)]
    return [[0.5 * (columns[j][i] + columns[i][j]) for j in range(size)] for i in range(size)]


def _spaced(low: float, high: float) -> list[float]:
    count = max(int(log(high / low) / log(_STEP)) + 2, 3)
    return [low * (high / low) ** (k / (count - 1)) for k in range(count)]


def _log_prior(ratio: float, errors: Sequence[float]) -> float:
    """Logarithm of the density over the logarithm of a ratio of standard deviations, from its Fisher information.

    A group whose mean has the variance ``s_i^2`` beside the variance ``t^2`` between groups gives the information ``2 t^2/(s_i^2 + t^2)^2`` about ``t``.
    """
    return 2.0 * log(ratio) + 0.5 * log(fsum(1.0 / (error + ratio * ratio) ** 2 for error in errors))


@dataclass(frozen=True)
class ModelError:
    """Factor between measured and computed values in a new experiment.

    Attributes
    ----------
    experiments : tuple of str
    count : int
        Number of compared values.
    places : tuple of float or None
        Smallest and largest place of the compared values; None when the error counts as the same everywhere.
    """

    experiments: tuple[str, ...]
    count: int
    places: tuple[float, float] | None
    _knots: tuple[float, ...]
    _candidates: tuple[_Candidate, ...]
    _correlations: tuple[list[list[float]], ...]

    def _row(self, place: float | None) -> list[float]:
        if self.places is None:
            if place is not None:
                raise DomainError("This error was fitted without places.", field="place")
            return [1.0]
        if place is None:
            raise DomainError("Name the place: this error changes over the domain.", field="place")
        low, high = self.places
        at = real(place, "place")
        margin = 1e-9 * (high - low)
        if not low - margin <= at <= high + margin:
            raise DomainError("No experiment was compared there.", code="outside_compared_places", field="place", details={"lowest": low, "highest": high})
        return _hats(at, low, high, len(self._knots))

    def factor(self, place: float | None = None, *, coverage: float = 0.95, reading: bool = True) -> FactorPrediction:
        """Factor between measured and computed value in an experiment that has not been compared.

        Parameters
        ----------
        place : float, optional
            Place in the domain; needed if the error was fitted over places.
        coverage : float, default 0.95
            Probability that the interval holds the factor.
        reading : bool, default True
            Predict one reading with its scatter. False leaves the scatter of the readings out.

        Raises
        ------
        DomainError
            ``outside_compared_places`` for a place where nothing was compared.
        """
        share = real(coverage, "coverage")
        if not 0.0 < share < 1.0:
            raise DomainError("coverage must lie between 0 and 1.", field="coverage")
        row = self._row(place)
        weights, centres, scales = [], [], []
        for item in self._candidates:
            half = _forward(item.factor, row)
            spread = fsum(value * value for value in half) + item.level ** 2 + (1.0 if reading else 0.0)
            if len(row) > 1:
                matrix = self._correlations[item.length]
                spread += item.own_curve ** 2 * fsum(row[1 + i] * fsum(matrix[i][j] * row[1 + j] for j in range(len(matrix))) for i in range(len(matrix)))
            weights.append(item.weight)
            centres.append(fsum(a * b for a, b in zip(row, item.centre, strict=True)))
            scales.append(sqrt(item.variance * spread))
        mixture = StudentMixture(tuple(weights), tuple(centres), tuple(scales), float(self.count - 1))
        low, high = mixture.interval(share)
        return FactorPrediction(exp(mixture.median), exp(low), exp(high), share, mixture)

    @cached_property
    def deviations(self) -> dict[str, float]:
        """Standard deviations of the logarithm, as roots of the mean variances: ``between_experiments``, ``curve_of_an_experiment`` and ``readings``."""
        def mean(of: Sequence[float]) -> float:
            return sqrt(fsum(item.weight * item.variance * value for item, value in zip(self._candidates, of, strict=True)))

        return {"between_experiments": mean([item.level ** 2 for item in self._candidates]),
                "curve_of_an_experiment": mean([item.own_curve ** 2 for item in self._candidates]), "readings": mean([1.0] * len(self._candidates))}


def _hats(place: float, low: float, high: float, knots: int) -> list[float]:
    """One, then the shares of the two knots between which the place lies."""
    at = min(max((place - low) / (high - low), 0.0), 1.0) * (knots - 1)
    left = min(int(at), knots - 2)
    row = [1.0] + [0.0] * knots
    row[1 + left], row[2 + left] = 1.0 - (at - left), at - left
    return row


def _blocks(values: Sequence[ComparedValue], places: tuple[float, float] | None, knots: int) -> list[_Block]:
    found = []
    for name in dict.fromkeys(item.experiment for item in values):
        members = [item for item in values if item.experiment == name]
        rows = [[1.0] if places is None else _hats(real(item.place, "place"), *places, knots) for item in members]
        logs = [log(item.measured / item.computed) for item in members]
        size = len(rows[0])
        found.append(_Block(name, [[fsum(row[i] * row[j] for row in rows) for j in range(size)] for i in range(size)],
                            [fsum(row[i] * y for row, y in zip(rows, logs, strict=True)) for i in range(size)], fsum(y * y for y in logs), len(members)))
    return found


def _checked(values: Sequence[ComparedValue], fewest: int = 3) -> list[ComparedValue]:
    items = list(values)
    if not all(isinstance(item, ComparedValue) for item in items):
        raise DomainError("values must be ComparedValue entries.", field="values")
    if any(not (0.0 < real(item.computed, "computed") and 0.0 < real(item.measured, "measured")) for item in items):
        raise DomainError("Computed and measured values must be positive.", field="values")
    if len({item.experiment for item in items}) < fewest:
        raise DomainError(f"At least {fewest} experiments are needed to say anything about another one.", code="too_few_experiments", field="values")
    if len({item.place is None for item in items}) != 1:
        raise DomainError("Either every value has a place or none.", field="values")
    return items


def fit_model_error(values: Sequence[ComparedValue], *, varying: bool = False, knots: int = 6) -> ModelError:
    """Describe the error of a model from compared values of several experiments [1]_ [2]_.

    Parameters
    ----------
    values : sequence of ComparedValue
        At least three experiments, and more values than experiments.
    varying : bool, default False
        Let the error change over the places. Without it the places are not used.
    knots : int, default 6
        Knots of the curves over the range of the places, 3 to 12.

    Returns
    -------
    ModelError

    Raises
    ------
    DomainError
        ``too_few_experiments`` with fewer than three, or for values that cannot be used.
    """
    items = _checked(values)
    count = len(items)
    if count <= len({item.experiment for item in items}):
        raise DomainError("The scatter of the readings needs an experiment with more than one of them.", code="too_few_values", field="values")
    places: tuple[float, float] | None = None
    if varying:
        if not 3 <= knots <= 12:
            raise DomainError("Use 3 to 12 knots.", field="knots")
        where = [real(item.place, "place") for item in items]
        places = min(where), max(where)
        if places[1] <= places[0]:
            raise DomainError("All values belong to the same place.", field="values")
    size = knots if varying else 0
    blocks = _blocks(items, places, size)
    means = [block.right[0] / block.count for block in blocks]
    middle = fsum(means) / len(means)
    within = fsum(block.square - block.right[0] ** 2 / block.count for block in blocks) / (count - len(blocks))
    if within <= 1e-24:
        raise DomainError("The readings of each experiment are equal; their scatter cannot be described.", code="too_few_values", field="values")
    between = fsum((value - middle) ** 2 for value in means) / (len(means) - 1)
    errors = [1.0 / block.count for block in blocks]
    # Beyond the ends of these grids lies less than a thousandth of the probability: the density falls like the square of the ratio below and like its
    # inverse power, the number of experiments, above.
    grid = _spaced(0.1 * sqrt(min(errors)), 30.0 * max(sqrt(between / within), sqrt(max(errors))))
    correlations: tuple[list[list[float]], ...] = ()
    curves: list[float] = [0.0]
    if varying:
        correlations = tuple([[matern_five_halves((i - j) / (size - 1) / length) + (1e-9 if i == j else 0.0) for j in range(size)] for i in range(size)]
                             for length in _LENGTHS)
        curves = _spaced(0.1 * sqrt(min(errors)), 30.0 * max(1.0, sqrt(size * max(errors))))
    found: list[tuple[float, _Candidate]] = []
    for place_of_length, correlation in enumerate(correlations or ([],)):
        inverse = _inverse(correlation) if varying else []
        log_correlation = _log_determinant(_factor(correlation)) if varying else 0.0
        for level in grid:
            for own in curves:
                found += _with_common_curves(blocks, count, level, own, inverse, log_correlation, place_of_length, curves, errors, size)
    top = max(value for value, _ in found)
    kept = [(exp(value - top), item) for value, item in found if value > top - 12.0]
    total = fsum(weight for weight, _ in kept)
    candidates = tuple(_Candidate(weight / total, item.level, item.own_curve, item.length, item.centre, item.factor, item.variance) for weight, item in kept)
    return ModelError(tuple(block.name for block in blocks), count, places, tuple(k / (size - 1) for k in range(size)) if varying else (), candidates, correlations)


def _with_common_curves(blocks: Sequence[_Block], count: int, level: float, own: float, inverse: list[list[float]], log_correlation: float, length: int,
                        curves: Sequence[float], errors: Sequence[float], size: int) -> list[tuple[float, _Candidate]]:
    """Eliminate what belongs to single experiments, then solve for the common level and curve with every variance of the latter.

    Returns the logarithm of the marginal likelihood times the prior, with the solution. The scatter of the readings is integrated in closed form.
    """
    whole = 1 + size
    schur = [[0.0] * whole for _ in range(whole)]
    right, square, determinant = [0.0] * whole, 0.0, 0.0
    precision = [[0.0] * whole for _ in range(whole)]
    precision[0][0] = 1.0 / level ** 2
    for i in range(size):
        for j in range(size):
            precision[1 + i][1 + j] = inverse[i][j] / own ** 2
    log_prior_of_one = 2.0 * log(level) + (2.0 * size * log(own) + log_correlation if size else 0.0)
    for block in blocks:
        lower = _factor([[a + b for a, b in zip(row, other, strict=True)] for row, other in zip(block.normal, precision, strict=True)])
        determinant += _log_determinant(lower) + log_prior_of_one
        halves = [_forward(lower, [block.normal[i][j] for i in range(whole)]) for j in range(whole)]
        half = _forward(lower, block.right)
        for i in range(whole):
            right[i] += block.right[i] - fsum(a * b for a, b in zip(halves[i], half, strict=True))
            for j in range(i + 1):
                schur[i][j] += block.normal[i][j] - fsum(a * b for a, b in zip(halves[i], halves[j], strict=True))
        square += block.square - fsum(a * a for a in half)
    prior = _log_prior(level, errors)
    if size:
        prior += _log_prior(own, [size * error for error in errors])
    found = []
    for common in (curves if size else (1.0,)):
        matrix = [[schur[max(i, j)][min(i, j)] + (inverse[i - 1][j - 1] / common ** 2 if i and j else 0.0) for j in range(whole)] for i in range(whole)]
        lower = _factor(matrix)
        half = _forward(lower, right)
        rest = square - fsum(a * a for a in half)
        if rest <= 0.0:
            continue
        value = prior - 0.5 * (determinant + _log_determinant(lower)) - 0.5 * (count - 1) * log(rest)
        if size:
            value += _log_prior(common, [size / count] * size) - 0.5 * (2.0 * size * log(common) + log_correlation)
        found.append((value, _Candidate(0.0, level, own if size else 0.0, length, _backward(lower, half), lower, rest / (count - 1))))
    return found


@dataclass(frozen=True, slots=True)
class UnseenExperiment:
    """How well the error of one experiment was predicted from the others.

    Attributes
    ----------
    experiment : str
    count : int
        Its values.
    inside : int
        Values inside the interval.
    score, score_alone : float
        Mean continuous ranked probability score of the predicted logarithm, and the same for the model without any statement about its error. The latter is the mean
        size of the logarithm of the factor. Smaller is better.
    interval_score : float
        Mean width of the interval of the logarithm plus the penalty for values outside, which only the true interval makes smallest.
    width : float
        Mean ratio of the upper to the lower end of the interval.
    outside_places : int
        Values that could not be predicted because no other experiment reached their place.
    log_densities : tuple of float
    """

    experiment: str
    count: int
    inside: int
    score: float
    score_alone: float
    interval_score: float
    width: float
    outside_places: int
    log_densities: tuple[float, ...]


def leave_one_experiment_out(values: Sequence[ComparedValue], *, varying: bool = False, knots: int = 6, coverage: float = 0.95) -> tuple[UnseenExperiment, ...]:
    """Predict every experiment from the others, which is the only honest test of a statement about the next one.

    Parameters
    ----------
    values, varying, knots
        As for :func:`fit_model_error`; at least four experiments.
    coverage : float, default 0.95
    """
    items = _checked(values, 4)
    found = []
    for name in dict.fromkeys(item.experiment for item in items):
        model = fit_model_error([item for item in items if item.experiment != name], varying=varying, knots=knots)
        logs, inside, scores, penalties, widths, alone, missed = [], 0, [], [], [], [], 0
        for item in items:
            if item.experiment != name:
                continue
            seen = log(item.measured / item.computed)
            try:
                predicted = model.factor(item.place if varying else None, coverage=coverage)
            except DomainError as error:
                if error.code != "outside_compared_places":
                    raise
                missed += 1
                continue
            logs.append(predicted.logarithm.log_density(seen))
            inside += predicted.lower <= exp(seen) <= predicted.upper
            scores.append(predicted.logarithm.crps(seen))
            alone.append(abs(seen))
            penalties.append(interval_score(log(predicted.lower), log(predicted.upper), seen, coverage))
            widths.append(predicted.upper / predicted.lower)
        if not scores:
            raise DomainError("No value of one experiment lies where the others were compared.", code="outside_compared_places", field="values")
        found.append(UnseenExperiment(name, len(scores), inside, fsum(scores) / len(scores), fsum(alone) / len(alone), fsum(penalties) / len(penalties),
                                      fsum(widths) / len(widths), missed, tuple(logs)))
    return tuple(found)


def weigh_descriptions(*tests: Sequence[UnseenExperiment]) -> ModelWeights:
    """Weights of several descriptions of the error, from how each predicted the experiments it had not seen.

    Every experiment counts once, whatever the number of its values, because it is one piece of evidence.

    Parameters
    ----------
    *tests : results of :func:`leave_one_experiment_out` for the same values
    """
    if len(tests) < 2 or any([item.experiment for item in test] != [item.experiment for item in tests[0]] or [item.count for item in test] != [item.count for item in tests[0]]
                             for test in tests):
        raise DomainError("Compare at least two descriptions of the same values.", field="tests")
    return stacking_weights([[fsum(test[k].log_densities) / test[k].count for test in tests] for k in range(len(tests[0]))])
