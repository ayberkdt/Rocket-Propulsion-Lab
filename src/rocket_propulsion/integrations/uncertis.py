"""Uncertainty studies of any calculation with the toolbox Uncertis (optional).

This package owns the models, their inputs and the reason why inputs move together. Uncertis owns the statistics:
distributions, copulas, sampling, sensitivity for dependent inputs. The connection is one function that hands a
calculation over as a model with named inputs and outputs::

    from functools import partial
    from rocket_propulsion.api.routes import dispatch_calculation

    model = as_model(partial(dispatch_calculation, "/api/v1/rocket-performance"), parameters,
                     outputs={"impulse": "exits/0/vacuum_specific_impulse_s"}, correlation=correlation)
    effects = dependent_sensitivity(model, "impulse")

Variance-based indices lose their meaning when inputs depend on each other: their sum is no longer one, and a share of the
variance belongs to several inputs. Shapley effects divide it so that the parts add up [1]_ [2]_.

Uncertis and this package have the same author, so agreement between them is weak evidence. The Shapley effects of Uncertis
are compared with a closed form for linear models with dependent inputs in ``tests/test_uncertis_integration.py``.

References
----------
.. [1] OWEN-PRIEUR-2017. A. B. Owen and C. Prieur, "On Shapley Value for Measuring Importance of Dependent Inputs",
       SIAM/ASA J. Uncertainty Quantification 5(1), 986-1002, 2017, https://doi.org/10.1137/16M1097717
.. [2] IOOSS-PRIEUR-2019. B. Iooss and C. Prieur, "Shapley effects for sensitivity analysis with correlated inputs",
       https://arxiv.org/abs/1707.01334
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from math import isfinite, log
from typing import Any

from rocket_propulsion.core.errors import DomainError, FeatureUnavailableError, InputError
from rocket_propulsion.propulsion.burns import (
    CorrelationModel,
    DistributionKind,
    UncertainParameter,
    UncertaintyClass,
)

__all__ = ["DependentSensitivity", "as_model", "dependent_sensitivity"]


def _part(name: str) -> Any:
    """One module of Uncertis, or an error that says how to get it."""
    try:
        return import_module(f"uncertis.{name}")
    except ImportError as error:
        raise FeatureUnavailableError(
            "This study needs the package Uncertis (https://github.com/ayberkdt/Stats-Lab). Everything else works without it.",
            code="uncertis_not_installed") from error


class _LogUniform:
    """Constant density of the logarithm between two positive bounds, as Uncertis asks for a marginal law."""

    def __init__(self, lower: float, upper: float) -> None:
        self.lower, self.upper, self.width = lower, upper, log(upper / lower)

    def pdf(self, x: float) -> float:
        return 1.0 / (x * self.width) if self.lower <= x <= self.upper else 0.0

    def cdf(self, x: float) -> float:
        return min(1.0, max(0.0, log(max(x, self.lower) / self.lower) / self.width))

    def quantile(self, probability: float) -> float:
        return float(self.lower * (self.upper / self.lower) ** probability)

    @property
    def mean(self) -> float:
        return (self.upper - self.lower) / self.width

    @property
    def variance(self) -> float:
        return 0.5 * (self.upper ** 2 - self.lower ** 2) / self.width - self.mean ** 2


def _law(parameter: UncertainParameter) -> Any:
    """Distribution of Uncertis for one parameter."""
    laws = _part("stats.distributions")
    kind, low, high = parameter.distribution, parameter.lower, parameter.upper
    if kind is DistributionKind.UNIFORM:
        return laws.Uniform(low, high)
    if kind is DistributionKind.TRIANGULAR:
        return laws.Triangular(low, parameter.nominal, high)
    if kind is DistributionKind.LOG_UNIFORM:
        return _LogUniform(low, high)
    if kind is DistributionKind.TRUNCATED_NORMAL:
        return laws.TruncatedNormal(parameter.nominal, parameter.standard_deviation, low, high)
    return laws.Truncated(laws.StudentT(float(parameter.degrees_of_freedom or 0), parameter.nominal,
                                        parameter.standard_deviation), low, high)


def _value(answer: Any, path: str) -> float:
    """Number at a path of names and positions, for example ``exits/0/vacuum_specific_impulse_s``."""
    for name in path.split("/"):
        try:
            answer = answer[int(name)] if isinstance(answer, (list, tuple)) else answer[name]
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise InputError(f"The answer holds no {path}.", field="outputs") from error
    if isinstance(answer, bool) or not isinstance(answer, (int, float)) or not isfinite(answer):
        raise DomainError(f"{path} is no finite number.", field="outputs")
    return float(answer)


def as_model(evaluate: Callable[[dict[str, Any]], Mapping[str, Any]], parameters: Sequence[UncertainParameter], *,
             outputs: Mapping[str, str], base: Mapping[str, Any] | None = None,
             correlation: CorrelationModel | None = None, on_failure: str = "raise") -> Any:
    """Hand a calculation over to Uncertis.

    Parameters
    ----------
    evaluate : callable
        Takes a request with named fields and returns the answer, such as a route of the API.
    parameters : sequence of UncertainParameter
        Uncertain fields of the request with their distributions.
    outputs : mapping of str to str
        Name of each output and its place in the answer, with ``/`` between the names.
    base : mapping, optional
        Fields that stay as they are.
    correlation : CorrelationModel, optional
        Correlation of the normal scores of the parameters. That the dependence is Gaussian is an assumption.
    on_failure : {"raise", "skip", "record"}
        What a refused calculation does to a study.

    Returns
    -------
    uncertis.uq.modeling.model.ProbabilisticModel

    Raises
    ------
    FeatureUnavailableError
        Without Uncertis.
    InputError
        If a parameter is also a fixed field, or the correlation names other parameters.
    """
    inputs, models, words = _part("uq.modeling.inputs"), _part("uq.modeling.model"), _part("uq")
    names = [parameter.name for parameter in parameters]
    fixed = dict(base or {})
    if set(names) & set(fixed):
        raise InputError("A field cannot be both uncertain and fixed.", field="base")
    if not outputs:
        raise InputError("Name at least one output.", field="outputs")
    matrix = None
    if correlation is not None:
        if sorted(correlation.parameter_names) != sorted(names):
            raise InputError("The correlation must name exactly the uncertain parameters.", field="correlation")
        order = [correlation.parameter_names.index(name) for name in names]
        matrix = tuple(tuple(correlation.matrix[i][j] for j in order) for i in order)
    joint = inputs.JointInput(tuple(inputs.RandomInput(
        parameter.name, _law(parameter), parameter.rationale,
        nature="aleatory" if parameter.uncertainty_class is UncertaintyClass.ALEATORY else "epistemic")
        for parameter in parameters), matrix)

    def run(values: Mapping[str, float]) -> dict[str, float]:
        answer = evaluate({**fixed, **values})
        return {name: _value(answer, path) for name, path in outputs.items()}

    return models.ProbabilisticModel(joint, run, tuple(words.QuantityOfInterest(name, path) for name, path in outputs.items()),
                                     on_failure=on_failure)


@dataclass(frozen=True, slots=True)
class DependentSensitivity:
    """Shares of the variance of one output, for inputs that may depend on each other.

    Attributes
    ----------
    names : tuple of str
        Inputs in the order of the model.
    effects, standard_errors : tuple of float
        Shapley effects, which add up to one, and their errors from the finite sample.
    variance : float
        Variance of the output.
    evaluations : int
        Calculations that were made.
    """

    names: tuple[str, ...]
    effects: tuple[float, ...]
    standard_errors: tuple[float, ...]
    variance: float
    evaluations: int


def dependent_sensitivity(model: Any, output: str, *, seed: int = 0, variance_samples: int = 1000,
                          outer_samples: int | None = None, permutations: int = 200) -> DependentSensitivity:
    """Shapley effects of a model from :func:`as_model` [1]_.

    Up to six inputs all subsets are used, beyond that random orders of the inputs.

    Parameters
    ----------
    model : ProbabilisticModel
    output : str
        One of the names given to :func:`as_model`.
    seed : int
        The study is repeatable.
    variance_samples, outer_samples, permutations : int
        Sizes of the sample. The cost is ``variance_samples + (2**d - 2) outer_samples 3`` calculations for ``d`` inputs.

    References
    ----------
    .. [1] OWEN-PRIEUR-2017. SIAM/ASA J. Uncertainty Quantification 5(1), 986-1002, 2017.
    """
    result = _part("uq.sensitivity.shapley").shapley_effects(
        model, output, seed=seed, variance_samples=variance_samples, outer_samples=outer_samples, permutations=permutations)
    return DependentSensitivity(tuple(result.input_names), tuple(result.effects), tuple(result.standard_errors),
                                result.variance, result.evaluations)
