"""Fits of a few unknowns inside a comparison, and whether the data determine them.

Rule 3 of the protocol: a calibration reports the singular values of its scaled sensitivities. With a condition
number above :data:`LARGEST_CONDITION`, or with a parameter at the edge of its range, it ends as *not identified*,
and nothing is predicted from it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from math import fsum, sqrt

from rocket_propulsion.core.linalg import cholesky, jacobian, singular_values, solve

#: Largest condition number of the scaled sensitivities at which a fit still counts.
LARGEST_CONDITION = 100.0

#: Weighted differences between computed and measured values, for parameters that are of order one.
Residuals = Callable[[Sequence[float]], list[float]]


@dataclass(frozen=True, slots=True)
class Fit:
    """Outcome of a fit.

    Attributes
    ----------
    parameters : dict of str to float
        Fitted values in their units.
    misfit : float
        Root mean square of the residuals.
    singular_values : tuple of float
        Of the derivatives of the residuals with respect to the logarithms of the parameters.
    condition : float
        Largest over smallest singular value.
    one_unit : dict of str to float
        Relative standard error of each parameter if every residual had a standard error of one.
    problem : str or None
        Why the fit is not identified; None if it is.
    """

    parameters: Mapping[str, float]
    misfit: float
    singular_values: tuple[float, ...]
    condition: float
    one_unit: Mapping[str, float]
    problem: str | None

    def record(self) -> dict[str, object]:
        """The outcome as it is stored; the misfit of a fit that meets its data exactly is rounding and becomes zero."""
        return {"parameters": dict(self.parameters), "misfit": round(self.misfit, 6), "singular_values": list(self.singular_values),
                "condition": self.condition, "relative_error_for_unit_residuals": dict(self.one_unit),
                "identified": self.problem is None, **({"problem": self.problem} if self.problem else {})}


#: Derivatives of the residuals, one row per residual.
Slopes = Callable[[Sequence[float]], list[list[float]]]


def least_squares(residuals: Residuals, start: Sequence[float], *, slopes: Slopes | None = None, rounds: int = 25,
                  step: float = 1e-3, settled: float = 2e-5) -> list[float]:
    """Levenberg and Marquardt's method for a few unknowns of order one.

    Without ``slopes`` the derivatives are differences over ``step``.
    """
    x = list(start)
    r = residuals(x)
    cost, damping = fsum(v * v for v in r), 1e-3
    for _ in range(rounds):
        columns = []
        if slopes is not None:
            columns = [list(column) for column in zip(*slopes(x), strict=True)]
        else:
            for k in range(len(x)):
                moved = residuals([value + step * (k == j) for j, value in enumerate(x)])
                columns.append([(b - a) / step for a, b in zip(r, moved, strict=True)])
        for _ in range(12):
            matrix = [[fsum(a * b for a, b in zip(p, q, strict=True)) * (1.0 + damping * (i == j))
                       for j, q in enumerate(columns)] for i, p in enumerate(columns)]
            change = solve(matrix, [-fsum(a * b for a, b in zip(p, r, strict=True)) for p in columns])
            trial = [value + d for value, d in zip(x, change, strict=True)]
            values = residuals(trial)
            new = fsum(v * v for v in values)
            if new < cost:
                break
            damping *= 4.0
        else:
            return x
        done = max(abs(d) for d in change) < settled
        x, r, cost, damping = trial, values, new, damping / 5.0
        if done:
            break
    return x


def fit(residuals: Residuals, names: Mapping[str, float], start: Sequence[float],
        ranges: Mapping[str, tuple[float, float]], slopes: Slopes | None = None) -> Fit:
    """Fit the parameters and judge whether the data determine them.

    Parameters
    ----------
    residuals : callable
        Weighted differences for parameters over their scales.
    names : dict
        Scale of each parameter, in the order in which ``residuals`` takes them.
    start : sequence of float
        Start over the scales.
    ranges : dict
        Range of each parameter in its unit. Outside, or within 1 % of an end, it is not identified.
    slopes : callable, optional
        Derivatives of the residuals with respect to the parameters over their scales; differences without it.
    """
    x = least_squares(residuals, start, slopes=slopes)
    values = {name: scale * value for (name, scale), value in zip(names.items(), x, strict=True)}
    found = slopes(x) if slopes is not None else jacobian(residuals, x, [1e-3 * abs(value) for value in x])
    scaled = [[slope * value for slope, value in zip(row, x, strict=True)] for row in found]
    singular = singular_values(scaled)
    errors: dict[str, float] = {}
    if singular.values[-1] > 0.0:
        normal = [[fsum(row[i] * row[j] for row in scaled) for j in range(len(x))] for i in range(len(x))]
        cholesky(normal)  # raises for a matrix that is not positive definite
        for k, name in enumerate(names):
            unit = solve(normal, [float(k == j) for j in range(len(x))])
            errors[name] = sqrt(unit[k])
    problem = None
    for name, value in values.items():
        low, high = ranges[name]
        if not low + 0.01 * abs(low) < value < high - 0.01 * abs(high):
            problem = f"{name} is at the edge of its range"
    if problem is None and singular.condition > LARGEST_CONDITION:
        problem = f"condition number {singular.condition:.0f}"
    r = residuals(x)
    return Fit(values, sqrt(fsum(v * v for v in r) / len(r)), singular.values, singular.condition, errors, problem)
