"""Constrained optimisation that takes known model errors into account.

A design that is optimal for the model can fail in hardware when the model is wrong in the unfavourable direction. Here every
limit holds for a list of *scenarios*, such as the two ends of the measured error of a formula. The result says which scenario decides,
what one unit of each limit is worth, and how well the conditions of an optimum are met.

Method
------
Sequential quadratic programming with an exact penalty and a trust region [1]_. In every step the objective is a quadratic model
with a positive definite matrix from damped BFGS updates [2]_, the limits are linear, and what they are violated by costs ``rho t`` with one
variable ``t`` for all of them. The quadratic problem always has a solution. It is found with the dual active-set method of Goldfarb and
Idnani [3]_. A step is taken if objective plus penalty falls as the model said; otherwise the region shrinks.

The solution is a local one. ``starts`` begins at several points, and :attr:`Optimum.others` tells what they found.

References
----------
.. [1] FLETCHER-1987. R. Fletcher, "Practical Methods of Optimization", 2nd ed., Wiley, 1987, ch. 14 (bibliographic citation).
.. [2] POWELL-1978. M. J. D. Powell, "A fast algorithm for nonlinearly constrained optimization calculations", Lecture Notes in
       Mathematics 630, 144-157, 1978 (bibliographic citation).
.. [3] GOLDFARB-IDNANI-1983. D. Goldfarb and A. Idnani, "A numerically stable dual method for solving strictly convex quadratic
       programs", Mathematical Programming 27, 1-33, 1983 (bibliographic citation).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from math import fsum, inf, isfinite, prod, sqrt
from typing import Any

from rocket_propulsion.core.errors import (
    ConvergenceError,
    DomainError,
    InputError,
    RocketPropulsionError,
)
from rocket_propulsion.core.linalg import factor
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.validation import integer, real, text

from .sampling import ParameterRange, latin_hypercube_samples

__all__ = ["DesignVariable", "Evaluation", "LimitResult", "Optimum", "QuadraticSolution", "optimise", "quadratic_program"]


# Quadratic problem -----------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class QuadraticSolution:
    """Solution of :func:`quadratic_program`.

    Attributes
    ----------
    x : tuple of float
    multipliers : tuple of float
        One for every row, zero for those that are not active.
    """

    x: tuple[float, ...]
    multipliers: tuple[float, ...]


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return fsum(p * q for p, q in zip(a, b, strict=True))


def quadratic_program(matrix: Sequence[Sequence[float]], gradient: Sequence[float], rows: Sequence[Sequence[float]],
                      bounds: Sequence[float], *, tolerance: float = 1e-11) -> QuadraticSolution:
    """Minimum of ``x^T G x / 2 + g^T x`` with ``a_i^T x <= b_i`` for a positive definite ``G`` [1]_.

    The method starts at the free minimum and adds the most violated row until none is left, while the multipliers stay positive.

    Raises
    ------
    DomainError
        ``not_convex`` if the matrix is singular, ``infeasible`` if no point obeys all rows.

    References
    ----------
    .. [1] GOLDFARB-IDNANI-1983. Mathematical Programming 27, 1-33, 1983 (bibliographic citation).
    """
    size, count = len(gradient), len(rows)
    whole = factor(matrix, scaled=True)
    if whole is None:
        raise DomainError("The quadratic problem is not strictly convex.", code="not_convex", field="matrix")
    x = whole.solve([-value for value in gradient])
    # Written as n_i^T x >= c_i with unit normals.
    lengths = [sqrt(_dot(row, row)) for row in rows]
    normals = [[-value / length for value in row] if length > 0.0 else [0.0] * size
               for row, length in zip(rows, lengths, strict=True)]
    levels = [-value / length if length > 0.0 else 0.0 for value, length in zip(bounds, lengths, strict=True)]
    if any(length == 0.0 and value < 0.0 for length, value in zip(lengths, bounds, strict=True)):
        raise DomainError("A row without coefficients cannot be satisfied.", code="infeasible", field="rows")
    active: list[int] = []
    weights: list[float] = []
    touching: set[int] = set()
    images: dict[int, list[float]] = {}

    def image(k: int) -> list[float]:
        if k not in images:
            images[k] = whole.solve(normals[k])
        return images[k]

    for _ in range(20 * (size + count) + 100):
        slack = [_dot(normals[k], x) - levels[k] for k in range(count)]
        scale = tolerance * (1.0 + max(map(abs, x)))
        worst = min((k for k in range(count) if k not in active and k not in touching and lengths[k] > 0.0),
                    key=lambda k: slack[k], default=None)
        if worst is None or slack[worst] >= -scale:
            multipliers = [0.0] * count
            for k, weight in zip(active, weights, strict=True):
                multipliers[k] = weight / lengths[k]
            return QuadraticSolution(tuple(x), tuple(multipliers))
        weight_new = 0.0
        for _ in range(size + count + 2):
            towards = image(worst)
            if active:
                table = [[_dot(normals[i], image(j)) for j in active] for i in active]
                reduced = factor(table, singular=1e-16)
                if reduced is None:
                    raise ConvergenceError("The active rows of the quadratic problem depend on each other.", code="degenerate_rows")
                share = reduced.solve([_dot(normals[i], towards) for i in active])
                direction = [value - fsum(share[k] * image(j)[p] for k, j in enumerate(active)) for p, value in enumerate(towards)]
            else:
                share, direction = [], list(towards)
            # A row that the active ones already span to eleven digits must first push one of them out.
            slope = _dot(direction, normals[worst])
            leaving = min((k for k in range(len(active)) if share[k] > 0.0), key=lambda k: weights[k] / share[k], default=None)
            partial = weights[leaving] / share[leaving] if leaving is not None else inf
            full = (levels[worst] - _dot(normals[worst], x)) / slope if slope > 1e-11 * _dot(towards, normals[worst]) else inf
            step = min(partial, full)
            if step == inf:
                if slack[worst] > -1e3 * scale:
                    touching.add(worst)  # more rows meet in this corner than it has dimensions; the rest is rounding
                    break
                raise DomainError("No point obeys all rows.", code="infeasible", field="rows")
            if full < inf:
                x = [value + step * change for value, change in zip(x, direction, strict=True)]
            weights = [weight - step * part for weight, part in zip(weights, share, strict=True)]
            weight_new += step
            if step == full:
                active.append(worst)
                weights.append(weight_new)
                break
            assert leaving is not None
            del active[leaving], weights[leaving]
        else:
            break
    raise ConvergenceError("The quadratic problem did not finish.", code="quadratic_program_not_converged")


# Design problem --------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DesignVariable:
    """A quantity that the optimiser may change between two limits."""

    name: str
    lowest: float
    highest: float
    start: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", text(self.name, "name"))
        low, high = real(self.lowest, "lowest"), real(self.highest, "highest")
        if low >= high:
            raise DomainError(f"The lowest value of {self.name} must lie below the highest one.", field=self.name)
        start = 0.5 * (low + high) if self.start is None else real(self.start, "start")
        if not low <= start <= high:
            raise DomainError(f"The start of {self.name} lies outside its limits.", field=self.name)
        for name, value in (("lowest", low), ("highest", high), ("start", start)):
            object.__setattr__(self, name, value)


@dataclass(frozen=True, slots=True)
class Evaluation:
    """What a model says about one design in one scenario.

    Attributes
    ----------
    objective : float
        To be made small.
    limits : mapping of str to float
        ``computed / allowed - 1`` or another number of the size one that may not be positive. The names must not depend on the
        design. Every limit must be smooth: along a wall each station gets its own entry, because the largest value of all has a
        kink wherever another station takes over.
    """

    objective: float
    limits: Mapping[str, float]


@dataclass(frozen=True, slots=True)
class LimitResult:
    """One limit at the optimum.

    Attributes
    ----------
    name, scenario : str
    value : float
        Of the limit function; zero where it decides.
    price : float
        Fall of the objective per unit by which the limit is relaxed. Zero for a limit that does not decide.
    """

    name: str
    scenario: str
    value: float
    price: float


@dataclass(frozen=True, slots=True)
class Optimum:
    """Result of :func:`optimise`.

    Attributes
    ----------
    values : dict
        Of the design variables.
    objective : float
    objective_by_scenario : dict
    active : tuple of LimitResult
        Limits that decide, the most expensive first.
    at_bounds : tuple of str
        Variables that stand at their lowest or highest value.
    largest_violation : float
        Largest positive value of a limit; at most the tolerance if the design is feasible.
    residual : float
        What is missing from the conditions of an optimum: the largest component of the gradient of the Lagrangian, or the sum of
        price times distance of all limits, whichever is larger. For variables scaled to their range and relative to the size of the
        objective or of its slope at the start. It is zero at an optimum.
    converged : bool
    iterations, evaluations : int
        Steps, and calls of the model.
    others : tuple of (float, float)
        Objective and largest violation that the other starts ended with.
    warnings : tuple of WarningMessage
    """

    values: dict[str, float]
    objective: float
    objective_by_scenario: dict[str, float]
    active: tuple[LimitResult, ...]
    at_bounds: tuple[str, ...]
    largest_violation: float
    residual: float
    converged: bool
    iterations: int
    evaluations: int
    others: tuple[tuple[float, float], ...]
    warnings: tuple[WarningMessage, ...]


#: ``model(values, scenario)``.
Model = Callable[[Mapping[str, float], str], Evaluation]
#: ``derivatives(values, scenario)``: for every variable the change of the objective and of each limit per unit of the variable.
Derivatives = Callable[[Mapping[str, float], str], Mapping[str, Evaluation]]


#: Most corrections of a step whose limits curve away.
CORRECTIONS = 4


class _Problem:
    """The model in variables scaled to their range, with all scenarios in one vector of limits.

    With ``worst`` the last variable is the objective itself, and every scenario may not exceed it.
    """

    def __init__(self, model: Model, variables: Sequence[DesignVariable], scenarios: Sequence[str], objective: str, step: float,
                 derivatives: Derivatives | None) -> None:
        self.model, self.variables, self.scenarios, self.step, self.derivatives = model, variables, scenarios, step, derivatives
        self.worst = objective == "worst"
        self.evaluations = 0
        self.refusal: RocketPropulsionError | None = None  # the last one of the model
        self.names: list[tuple[str, str]] | None = None
        self.known: dict[tuple[float, ...], tuple[dict[str, float], list[float]] | None] = {}
        self.stated: dict[tuple[float, ...], tuple[list[dict[str, float]], list[list[float]]] | None] = {}

    def values(self, z: Sequence[float]) -> dict[str, float]:
        return {item.name: min(max(item.lowest + share * (item.highest - item.lowest), item.lowest), item.highest)
                for item, share in zip(self.variables, z, strict=True)}

    def at(self, z: Sequence[float]) -> tuple[dict[str, float], list[float]] | None:
        """Objectives by scenario and all limits; None where the model refuses the design."""
        key = tuple(z)
        if key not in self.known:
            self.known[key] = self._ask(self.values(z))
        return self.known[key]

    def _ask(self, values: Mapping[str, float]) -> tuple[dict[str, float], list[float]] | None:
        objectives, limits, names = {}, [], []
        for scenario in self.scenarios:
            self.evaluations += 1
            try:
                found = self.model(values, scenario)
            except RocketPropulsionError as error:
                self.refusal = error
                return None
            objectives[scenario] = real(found.objective, "objective")
            for name, value in found.limits.items():
                limits.append(real(value, name))
                names.append((name, scenario))
        if self.names is None:
            self.names = names
        elif names != self.names:
            raise InputError("The names of the limits depend on the design.", field="limits", code="limits_change")
        return objectives, limits

    def objective(self, objectives: Mapping[str, float]) -> float:
        return max(objectives.values()) if self.worst else objectives[self.scenarios[0]]

    def slopes(self, z: Sequence[float], here: tuple[dict[str, float], list[float]], both_sides: bool
               ) -> tuple[list[dict[str, float]], list[list[float]]]:
        """Derivatives of objectives and limits, one entry for every variable.

        Those of the model if it has them. Otherwise differences to one side, whose error grows with the step. With ``both_sides`` a
        design on each side is asked for; at the end of a range two on the inner side do the same.
        """
        stated = self._stated(z)
        if stated is not None:
            return stated
        first, second = [], []

        def beside(k: int, step: float) -> tuple[dict[str, float], list[float]] | None:
            return self.at([*z[:k], z[k] + step, *z[k + 1:]]) if 0.0 <= z[k] + step <= 1.0 else None

        for k in range(len(z)):
            h = self.step
            up, down = beside(k, h), beside(k, -h) if both_sides or z[k] + h > 1.0 else None
            if up is None and down is None:
                down = beside(k, -h)
            if up is None and down is None:
                raise ConvergenceError(f"The model refuses designs on both sides of a value of {self.variables[k].name}.",
                                       code="no_derivative", field=self.variables[k].name)
            points = [(0.0, here)] if up is None or down is None else []
            points += [(step, item) for step, item in ((h, up), (-h, down)) if item is not None]
            if both_sides and len(points) == 2 and points[0][0] == 0.0:
                far = beside(k, 2.0 * points[1][0])
                if far is not None:
                    points.append((2.0 * points[1][0], far))
            # Weights of the parabola through three points, or of the line through two, for the slope at zero.
            weights = [fsum(prod(-points[m][0] for m in range(len(points)) if m not in (i, j)) for j in range(len(points)) if j != i)
                       / prod(points[i][0] - points[j][0] for j in range(len(points)) if j != i) for i in range(len(points))]
            first.append({name: fsum(w * item[0][name] for w, (_, item) in zip(weights, points, strict=True)) for name in here[0]})
            second.append([fsum(w * item[1][i] for w, (_, item) in zip(weights, points, strict=True)) for i in range(len(here[1]))])
        return first, second


    def _stated(self, z: Sequence[float]) -> tuple[list[dict[str, float]], list[list[float]]] | None:
        """Derivatives that the model states, for the scaled variables; None where it has none."""
        key = tuple(z)
        if self.derivatives is None:
            return None
        if key not in self.stated:
            try:
                found = [self.derivatives(self.values(z), scenario) for scenario in self.scenarios]
            except RocketPropulsionError:
                self.stated[key] = None
            else:
                spans = [item.highest - item.lowest for item in self.variables]
                rows = [[by[item.name] for by in found] for item in self.variables]
                if any([(name, scenario) for scenario, change in zip(self.scenarios, row, strict=True) for name in change.limits] != self.names
                       for row in rows):
                    raise InputError("The derivatives are not those of the limits.", field="derivatives", code="limits_change")
                self.stated[key] = (
                    [{scenario: span * real(change.objective, "objective") for scenario, change in zip(self.scenarios, row, strict=True)}
                     for span, row in zip(spans, rows, strict=True)],
                    [[span * real(value, name) for change in row for name, value in change.limits.items()]
                     for span, row in zip(spans, rows, strict=True)])
        return self.stated[key]


def _bfgs(matrix: list[list[float]], step: Sequence[float], change: Sequence[float]) -> list[list[float]]:
    """Update of the second derivatives that stays positive definite (Powell's damping)."""
    image = [_dot(row, step) for row in matrix]
    bent, measured = _dot(step, image), _dot(step, change)
    if bent <= 0.0:
        return matrix
    share = 1.0 if measured >= 0.2 * bent else 0.8 * bent / (bent - measured)
    mixed = [share * a + (1.0 - share) * b for a, b in zip(change, image, strict=True)]
    product = _dot(step, mixed)
    size = len(step)
    return [[matrix[i][j] - image[i] * image[j] / bent + mixed[i] * mixed[j] / product for j in range(size)] for i in range(size)]


@dataclass(slots=True)
class _Run:
    z: list[float]
    found: tuple[dict[str, float], list[float]]
    prices: list[float]  #: of the limits, in units of the objective
    scale: float  #: size of the objective, or of its slope, at the start
    residual: float
    converged: bool
    iterations: int


def _descend(problem: _Problem, start: Sequence[float], tolerance: float, limit: int) -> _Run:
    """One local solution from one start."""
    size, worst = len(start), problem.worst
    first = problem.at(start)
    if first is None:
        raise DomainError("The model refuses the start design.", field="start", code="start_refused")
    z, here = list(start), first
    slopes, accurate = problem.slopes(z, here, False), False
    scale = max(abs(problem.objective(here[0])), *(abs(value) for item in slopes[0] for value in item.values())) or 1.0
    radius, penalty = 0.25, 1.0
    unit = [[1.0 if i == j else 0.0 for j in range(size)] for i in range(size)]
    matrix, fresh = unit, True  # second derivatives, and whether they are still those of the start
    multipliers, residual, converged, count = [0.0] * len(here[1]), inf, False, 0

    def merit(found: tuple[dict[str, float], list[float]]) -> float:
        return problem.objective(found[0]) / scale + penalty * max(0.0, *found[1], 0.0)

    names = list(here[0])
    extra = 2 if worst else 1  # violation t, and with "worst" the change of the largest objective
    total = size + extra

    def region(columns: int) -> tuple[list[list[float]], list[float]]:
        """Rows that keep every variable within the trust region and its range."""
        rows, bounds = [], []
        for k in range(size):
            for sign, far in ((1.0, 1.0 - z[k]), (-1.0, z[k])):
                rows.append([sign if j == k else 0.0 for j in range(columns)])
                bounds.append(max(min(radius, far), 0.0))
        return rows, bounds

    def least_violation(levels: Sequence[float]) -> float:
        """Smallest largest violation of the linear limits that a step within the region can reach."""
        quadratic = [[1e-3 if i == j else 0.0 for j in range(size + 1)] for i in range(size + 1)]
        rows, bounds = region(size + 1)
        rows += [[slopes[1][k][i] for k in range(size)] + [-1.0] for i in range(len(levels))] + [[0.0] * size + [-1.0]]
        return max(quadratic_program(quadratic, [0.0] * size + [1.0], rows, [*bounds, *(-value for value in levels), 0.0]).x[size], 0.0)

    def subproblem(objectives: Mapping[str, float], levels: Sequence[float]) -> QuadraticSolution:
        """Step of the variables, violation and rise of the largest objective, for linear functions with these values."""
        # Both extra variables vanish at the optimum, so their curvature does not move it. It keeps the problem well scaled.
        small = max(1e-3, 1e-6 * max(matrix[k][k] for k in range(size)))
        quadratic = [[*row, *([0.0] * extra)] for row in matrix]
        quadratic += [[small if i == j else 0.0 for j in range(total)] for i in range(size, total)]
        rows: list[list[float]] = []
        bounds: list[float] = []
        if worst:
            gradient = [0.0] * size + [penalty, 1.0]
            top = problem.objective(here[0])
            for name in names:
                rows.append([slopes[0][k][name] / scale for k in range(size)] + [0.0, -1.0])
                bounds.append((top - objectives[name]) / scale)
        else:
            gradient = [slopes[0][k][problem.scenarios[0]] / scale for k in range(size)] + [penalty]
        for i, value in enumerate(levels):
            rows.append([slopes[1][k][i] for k in range(size)] + [-1.0] + [0.0] * (extra - 1))
            bounds.append(-value)
        rows.append([0.0] * size + [-1.0] + [0.0] * (extra - 1))
        bounds.append(0.0)
        fence, far = region(total)
        return quadratic_program(quadratic, gradient, rows + fence, bounds + far)

    def ahead(step: Sequence[float], by: list[Any]) -> float:
        """Change of a linear function over a step from its derivatives by variable."""
        return fsum(share * value for share, value in zip(step, by, strict=True))

    def lagrangian(of: tuple[list[dict[str, float]], list[list[float]]], shares: Mapping[str, float], weights: Sequence[float]) -> list[float]:
        """Gradient of the Lagrangian; what is left of it at an optimum is balanced by the ends of the ranges."""
        return [fsum(weight * of[0][k][name] / scale for name, weight in shares.items())
                + fsum(weight * of[1][k][i] for i, weight in enumerate(weights) if weight) for k in range(size)]

    for count in range(1, limit + 1):
        objective_now, broken = problem.objective(here[0]), max(0.0, *here[1], 0.0)
        try:
            answer = subproblem(here[0], here[1])
        except RocketPropulsionError:
            if fresh:
                raise
            matrix, fresh = unit, True  # the updates have made the matrix too uneven for its own factors
            continue
        step, violation = list(answer.x[:size]), max(answer.x[size], 0.0)
        leading = len(names) if worst else 0
        lead, multipliers = answer.multipliers[:leading], list(answer.multipliers[leading:leading + len(here[1])])
        if violation > 0.1 * tolerance and penalty < 1e8:
            # The penalty is too small if the step leaves a violation that the region allows to remove, all of it or half.
            least = least_violation(here[1])
            if violation > (0.1 * tolerance if least <= 0.05 * tolerance else least + 0.5 * max(broken - least, 0.0) + 0.1 * tolerance):
                penalty *= 10.0
                continue
        shares = dict(zip(names, lead, strict=True)) if worst else {problem.scenarios[0]: 1.0}
        slope = lagrangian(slopes, shares, multipliers)
        stationarity = max((0.0 if (z[k] <= 1e-9 and value > 0.0) or (z[k] >= 1.0 - 1e-9 and value < 0.0) else abs(value)
                            for k, value in enumerate(slope)), default=0.0)
        # What has a multiplier must decide here and not only after the step.
        apart = fsum(weight * abs(value) for weight, value in zip(multipliers, here[1], strict=True)) \
            + fsum(weight * (objective_now - here[0][name]) / scale for name, weight in shares.items())
        residual = max(stationarity, apart if worst or broken <= tolerance else 0.0)
        moved = max(map(abs, step))
        settled = moved <= 0.1 * tolerance < radius and (broken <= tolerance or violation > 0.5 * broken)
        if settled or (broken <= tolerance and residual <= tolerance):
            if not accurate:
                # The end is judged and polished with derivatives from both sides.
                accurate, radius = True, max(radius, 0.01)
                slopes = problem.slopes(z, here, True)
                continue
            if residual > tolerance and not fresh:
                matrix, fresh = unit, True  # a matrix that is too large also makes the steps small
                continue
            converged = broken <= tolerance and residual <= 1e2 * tolerance
            break
        rise = answer.x[-1] if worst else ahead(step, [item[problem.scenarios[0]] / scale for item in slopes[0]])
        expected = merit(here) - (objective_now / scale + penalty * violation + rise)

        def moved_by(change: Sequence[float], origin: Sequence[float] = tuple(z)) -> list[float]:
            return [min(max(a + b, 0.0), 1.0) for a, b in zip(origin, change, strict=True)]

        trial = moved_by(step)
        there = problem.at(trial)
        gained = merit(here) - merit(there) if there is not None else -inf
        for _ in range(CORRECTIONS):
            if there is None or gained >= 0.05 * expected:
                break
            # The limits curve away from their tangents. The values at the trial point correct them, without new derivatives.
            bent = [value - ahead(step, [item[i] for item in slopes[1]]) for i, value in enumerate(there[1])]
            curved = {name: value - ahead(step, [item[name] for item in slopes[0]]) for name, value in there[0].items()}
            second = list(subproblem(curved, bent).x[:size])
            other = problem.at(moved_by(second))
            if other is None or merit(here) - merit(other) <= gained:
                break
            step, trial, there, gained = second, moved_by(second), other, merit(here) - merit(other)
        if there is None or gained < 0.05 * expected or not isfinite(gained):
            radius = 0.4 * min(radius, moved)
            if radius < 1e-3 * tolerance:
                if accurate and fresh:
                    converged = broken <= tolerance and residual <= 1e2 * tolerance
                    break
                accurate, radius, matrix, fresh = True, 0.01, unit, True
                slopes = problem.slopes(z, here, True)
            continue
        if gained > 0.7 * expected and moved > 0.8 * radius:
            radius = min(2.5 * radius, 1.0)
        before, z, here = slopes, trial, there
        slopes = problem.slopes(z, here, accurate)
        # Over a step shorter than that of the differences their error is larger than the change of the slopes.
        if max(map(abs, step)) > (0.01 if accurate else 1.0) * problem.step:
            matrix = _bfgs(matrix, step, [a - b for a, b in zip(lagrangian(slopes, shares, multipliers),
                                                                lagrangian(before, shares, multipliers), strict=True)])
            fresh = False
    return _Run(z, here, [scale * value for value in multipliers], scale, residual, converged, count)


def optimise(model: Model, variables: Sequence[DesignVariable], *, scenarios: Sequence[str] = ("nominal",), objective: str = "nominal",
             starts: int = 1, seed: int = 1, tolerance: float = 1e-6, difference: float = 1e-5, iterations: int = 100,
             derivatives: Derivatives | None = None) -> Optimum:
    """Design with the smallest objective that obeys all limits in all scenarios.

    Parameters
    ----------
    model : callable
        ``model(values, scenario)`` returns an :class:`Evaluation`. A design that it refuses with an error of this package counts as
        impossible.
    variables : sequence of DesignVariable
    scenarios : sequence of str, default ("nominal",)
        Names that the model understands. The first one is the nominal case.
    objective : {"nominal", "worst"}, default "nominal"
        Objective of the first scenario, or the largest one of all scenarios.
    starts : int, default 1
        The first start is that of the variables, the others are spread by a Latin hypercube with ``seed``.
    tolerance : float, default 1e-6
        For the violation and the residual, with variables scaled to their range.
    difference : float, default 1e-5
        Step of the derivatives over the range of a variable. It must be large against the noise of the model.
    iterations : int, default 100
        Steps of each start.
    derivatives : callable, optional
        ``derivatives(values, scenario)`` returns for every variable an :class:`Evaluation` with the change of the objective and of each
        limit per unit of the variable. Where it refuses a design, and without it, differences between designs are used.

    Returns
    -------
    Optimum

    Raises
    ------
    DomainError
        ``start_refused`` if the model refuses every start.
    """
    items, cases = tuple(variables), tuple(text(name, "scenarios") for name in scenarios)
    if not items or len({item.name for item in items}) != len(items):
        raise InputError("The problem needs variables with different names.", field="variables")
    if not cases or len(set(cases)) != len(cases):
        raise InputError("The scenarios need different names.", field="scenarios")
    if objective not in ("nominal", "worst"):
        raise InputError("The objective must be nominal or worst.", field="objective")
    limit, asked = real(tolerance, "tolerance"), real(difference, "difference")
    if not 0.0 < limit <= 1e-2 or not 0.0 < asked <= 1e-2:
        raise DomainError("tolerance and difference must lie between 0 and 0.01.", field="tolerance")
    count, rounds = integer(starts, "starts"), integer(iterations, "iterations")
    if count < 1 or rounds < 1:
        raise DomainError("starts and iterations must be positive.", field="starts")
    problem = _Problem(model, items, cases, objective, asked, derivatives)
    places = [[(item.start - item.lowest) / (item.highest - item.lowest) for item in items]]  # type: ignore[operator]
    if count > 1:
        ranges = tuple(ParameterRange(item.name, 0.0, 1.0) for item in items)
        places += [[sample[item.name] for item in items] for sample in latin_hypercube_samples(
            ranges, sample_count=max(count - 1, 2), seed=seed)[:count - 1]]
    runs, refused = [], 0
    for place in places:
        try:
            runs.append(_descend(problem, place, limit, rounds))
        except DomainError as error:
            if error.code != "start_refused":
                raise
            refused += 1
    if not runs:
        raise DomainError(f"The model refuses every start design. {problem.refusal}", field="start", code="start_refused") from problem.refusal

    def rank(run: _Run) -> tuple[float, float]:
        broken = max(0.0, *run.found[1], 0.0)
        return (0.0 if broken <= limit else broken), problem.objective(run.found[0])

    best = min(runs, key=rank)
    broken, value = max(0.0, *best.found[1], 0.0), problem.objective(best.found[0])
    active = [LimitResult(name, case, level, price) for (name, case), level, price
              in zip(problem.names or [], best.found[1], best.prices, strict=True) if price > 0.0 or level > -limit]
    notes = []
    if broken > limit:
        notes.append(WarningMessage("no_feasible_design", f"No design obeys all limits; the best one breaks one by {broken:.3g}.",
                                    severity="critical", field="limits"))
    elif not best.converged:
        notes.append(WarningMessage("optimum_not_confirmed", f"The search ended before the conditions of an optimum were met "
                                    f"(residual {best.residual:.2g}).", severity="warning", field="iterations"))
    # An objective is known to the tolerance times its scale; besides, a difference of a ten-thousandth is no other optimum.
    worse = sum(rank(run)[0] == 0.0 and rank(run)[1] - value > 1e-4 * abs(value) + limit * best.scale for run in runs)
    if worse:
        notes.append(WarningMessage("several_optima", f"{worse} of {len(runs)} starts ended in a worse local optimum.",
                                    severity="info", field="starts"))
    if refused:
        notes.append(WarningMessage("starts_refused", f"The model refused {refused} of {count} start designs.", severity="info",
                                    field="starts"))
    return Optimum(
        problem.values(best.z), value, dict(best.found[0]), tuple(sorted(active, key=lambda item: -item.price)),
        tuple(item.name for item, share in zip(items, best.z, strict=True) if share <= 1e-9 or share >= 1.0 - 1e-9), broken,
        best.residual, best.converged and broken <= limit, best.iterations, problem.evaluations,
        tuple((problem.objective(run.found[0]), max(0.0, *run.found[1], 0.0)) for run in runs if run is not best), tuple(notes))
