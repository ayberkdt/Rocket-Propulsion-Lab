"""Finite sampled-callback bisection with replayable acceptance evidence.

Continuity and monotonicity are caller preconditions, not proved by samples.
The residual rule is abs(f(x)-target) <= tol*max(1,abs(target)), evaluated on
exact normalized binary values. No root/physical qualification is conferred.
"""
from collections.abc import Callable, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from fractions import Fraction as F
from itertools import islice, pairwise
from math import copysign, fsum, isfinite, log, log1p, sqrt
from typing import TypeVar

from .errors import ConvergenceError, DomainError, InputError, RocketPropulsionError
from .validation import coerce_fields, integer, ordered_items, real, text

EVIDENCE_KIND = 'finite_binary_callback_bisection_trace_v1'


def _controls(target, lower, upper, tolerance, max_iterations):
    target=real(target,'target');lower=real(lower,'lower');upper=real(upper,'upper')
    tolerance=real(tolerance,'tolerance');max_iterations=integer(max_iterations,'max_iterations')
    if tolerance <= 0:
        raise InputError('Tolerance must be positive.',field='tolerance')
    if not 1 <= max_iterations <= 4096:
        raise InputError('Maximum iterations must be in 1..4096.',field='max_iterations')
    if lower > upper:
        raise InputError('Lower bound must not exceed upper bound.',code='invalid_bracket',
                         details={'lower':lower,'upper':upper})
    return target,lower,upper,tolerance,max_iterations


def _midpoint(lower, upper):
    return float((F(lower)+F(upper))/2)


def _residual(value, target):
    return abs(F(value)-F(target))


def _accepted(value, target, tolerance):
    return _residual(value,target) <= F(tolerance)*max(F(1),abs(F(target)))


def _pack(value, observed, iterations, lower, upper, low_value, high_value, target):
    residual=_residual(observed,target)
    return {'value':value,'value_function_value':observed,'iterations':iterations,
            'lower_bound':lower,'upper_bound':upper,
            'lower_function_value':low_value,'upper_function_value':high_value,
            'residual':float(residual),'residual_ratio':(str(residual.numerator),str(residual.denominator)),
            'scaled_residual':float(residual/max(F(1),abs(F(target)))),
            'termination':'exact_sample' if residual==0 else 'residual_tolerance'}


def _failure(code, iterations, lower, upper, low_value, high_value, target, tolerance, budget):
    value,observed=min(((lower,low_value),(upper,high_value)),key=lambda row:_residual(row[1],target))
    details=_pack(value,observed,iterations,lower,upper,low_value,high_value,target)
    details.update(target=target,tolerance=tolerance,max_iterations=budget,method='bisection',
                   root_enclosure_qualified=False,physical_model_qualified=False,
                   termination=code,acceptance_satisfied=False)
    raise ConvergenceError('Bisection cannot satisfy the requested residual criterion.',code=code,details=details)


def _run(evaluate, target, lower, upper, tolerance, budget):
    low_value=evaluate(lower)
    high_value=low_value if lower==upper else evaluate(upper)
    if not min(low_value,high_value) <= target <= max(low_value,high_value):
        raise DomainError('Target is outside the actual sampled bracket.',code='target_not_bracketed',
                          details={'target':target,'lower_bound':lower,'upper_bound':upper,
                                   'lower_function_value':low_value,'upper_function_value':high_value})
    increasing=high_value>=low_value
    value,observed=min(((lower,low_value),(upper,high_value)),key=lambda row:_residual(row[1],target))
    if _accepted(observed,target,tolerance):
        return _pack(value,observed,0,lower,upper,low_value,high_value,target)
    for iteration in range(1,budget+1):
        midpoint=_midpoint(lower,upper)
        if midpoint==lower or midpoint==upper:
            _failure('root_float_resolution',iteration-1,lower,upper,low_value,high_value,target,tolerance,budget)
        value=evaluate(midpoint)
        if not min(low_value,high_value) <= value <= max(low_value,high_value):
            raise DomainError('Callback observation violates sampled monotonic ordering.',
                              code='callback_not_monotonic',field='callback',
                              details={'x':midpoint,'value':value,'lower_function_value':low_value,
                                       'upper_function_value':high_value})
        if value != target:
            if (value < target)==increasing:
                lower,low_value=midpoint,value
            else:
                upper,high_value=midpoint,value
        if _accepted(value,target,tolerance):
            return _pack(midpoint,value,iteration,lower,upper,low_value,high_value,target)
    _failure('non_convergence',budget,lower,upper,low_value,high_value,target,tolerance,budget)


@dataclass(frozen=True,slots=True)
class RootEvaluation:
    """One finite normalized binary callback observation, without truth attestation."""
    x: float
    value: float

    def __post_init__(self):
        coerce_fields(self,'Root evaluation')


def _owned_trace(value, budget):
    if isinstance(value,(str,bytes,bytearray,memoryview,Mapping,AbstractSet)):
        raise DomainError('Root trace must be an ordered record iterable.',field='evaluations')
    try: rows=tuple(islice(iter(value),budget+3))
    except (TypeError,ValueError,KeyError,IndexError,OverflowError) as error:
        raise DomainError('Invalid root trace iterable.',field='evaluations') from error
    if not rows or len(rows)>budget+2 or any(not isinstance(row,RootEvaluation) for row in rows):
        raise DomainError('Root trace has invalid records or exceeds its budget.',field='evaluations')
    return tuple(RootEvaluation(row.x,row.value) for row in rows)


@dataclass(frozen=True,slots=True)
class RootResult:
    """Owned sampled observations and replay-checked residual acceptance.

    Bounds preserve sampled endpoint ordering. They are not certified
    enclosures of an unrounded mathematical or physical model's root.
    """
    value: float
    iterations: int
    residual: float
    lower_bound: float
    upper_bound: float
    tolerance: float
    target: float
    initial_lower_bound: float
    initial_upper_bound: float
    max_iterations: int
    value_function_value: float
    lower_function_value: float
    upper_function_value: float
    scaled_residual: float
    residual_ratio: tuple[str,str]
    termination: str
    evaluations: tuple[RootEvaluation,...]
    method: str = 'bisection'
    evidence_kind: str = EVIDENCE_KIND
    root_enclosure_qualified: bool = False
    physical_model_qualified: bool = False
    coordinate_error_bound: float | None = None

    def __post_init__(self):
        coerce_fields(self,'Root result')
        for name in ('root_enclosure_qualified','physical_model_qualified'):
            if type(getattr(self,name)) is not bool or getattr(self,name):
                raise DomainError('Sampled root evidence does not establish qualification.',field=name)
        if self.coordinate_error_bound is not None or self.method!='bisection' or self.evidence_kind!=EVIDENCE_KIND:
            raise DomainError('Unsupported root evidence or coordinate-bound claim.',field='evidence_kind')
        controls=_controls(self.target,self.initial_lower_bound,self.initial_upper_bound,self.tolerance,self.max_iterations)
        rows=_owned_trace(self.evaluations,self.max_iterations)
        ratio=tuple(text(x,'residual_ratio') for x in ordered_items(self.residual_ratio,'residual_ratio',size=2))
        index=0
        def evaluate(x):
            nonlocal index
            if index>=len(rows) or rows[index].x!=x:
                raise DomainError('Root trace does not follow the declared bisection.',field='evaluations')
            value=rows[index].value;index+=1
            return value
        expected=_run(evaluate,*controls)
        if index!=len(rows) or any(getattr(self,name)!=value for name,value in expected.items() if name!='residual_ratio') or ratio!=expected['residual_ratio']:
            raise DomainError('Root result contradicts its owned trace.',field='result')
        object.__setattr__(self,'evaluations',rows)
        object.__setattr__(self,'residual_ratio',ratio)


def solve_bisect_monotonic(function: Callable[[float],float], target: float, lower: float, upper: float,
                           *, tolerance: float=1e-12,max_iterations: int=200) -> RootResult:
    """Solve a caller-supplied continuous monotonic relation with finite samples.

    Preserve exact sampled bracketing and the existing residual rule. An
    adjacent-float bracket that fails that rule is a typed resolution failure,
    not permission to loosen tolerance. Callback application errors propagate.
    """
    controls=_controls(target,lower,upper,tolerance,max_iterations)
    if not callable(function):
        raise InputError('Root function must be callable.',field='function')
    rows=[]
    def evaluate(x):
        value=real(function(x),'callback_value')
        rows.append(RootEvaluation(x,value))
        return value
    values=_run(evaluate,*controls)
    target,lower,upper,tolerance,budget=controls
    return RootResult(**values,target=target,initial_lower_bound=lower,initial_upper_bound=upper,
                      tolerance=tolerance,max_iterations=budget,evaluations=tuple(rows))


def bisect_monotonic(function: Callable[[float],float],target: float,lower: float,upper: float,
                     *,tolerance: float=1e-12,max_iterations: int=200) -> float:
    """Return the sampled-callback solution accepted by solve_bisect_monotonic."""
    return solve_bisect_monotonic(function,target,lower,upper,tolerance=tolerance,max_iterations=max_iterations).value


def complex_sum(values: Iterable[complex]) -> complex:
    """Correctly rounded sum of complex numbers, the same in every Python version."""

    items = list(values)
    try:
        return complex(fsum(item.real for item in items), fsum(item.imag for item in items))
    except (ValueError, OverflowError):  # infinite terms of both signs, or a sum beyond the range
        return sum(items, 0j)


def differ_by_rounding_only(values: Sequence[float]) -> bool:
    """Whether calculated values are one number up to rounding, 1e-12 of its magnitude.

    A trend or a correlation in such values would be one of the rounding errors, and another machine would find another one.
    """
    low, high = min(values), max(values)
    return high - low <= 1.0e-12 * max(abs(low), abs(high))


def positive_log_ratio(numerator: float, denominator: float) -> float:
    """Log ratio for finite positive inputs without overflow or near-unity cancellation."""

    difference = numerator - denominator
    if abs(difference) <= 0.5 * denominator:
        return log1p(difference / denominator)
    return log(numerator) - log(denominator)

@dataclass(frozen=True, slots=True)
class NewtonRootResult:
    """Residual and final bracket of an accepted safeguarded Newton root."""

    value: float
    iterations: int
    residual: float
    lower_bound: float
    upper_bound: float
    tolerance: float
    method: str = "bracketed-newton"


def solve_bracketed_newton(
    evaluate: Callable[[float], tuple[float, float]],
    lower: float,
    upper: float,
    *,
    residual_tolerance: float = 2.0e-12,
    relative_position_tolerance: float = 2.0e-12,
    max_iterations: int = 100,
) -> NewtonRootResult:
    """Solve f(x)=0 with a fused value/derivative callback and a sign bracket."""

    if not isfinite(lower) or not isfinite(upper) or lower >= upper:
        raise InputError(
            "Newton bracket must have finite increasing bounds.", code="invalid_bracket"
        )
    if (
        not all(
            isfinite(tolerance) and tolerance > 0
            for tolerance in (residual_tolerance, relative_position_tolerance)
        )
        or max_iterations < 1
    ):
        raise InputError("Newton tolerances and iteration limit must be positive.")

    method = "bracketed-newton"
    low_value, _ = evaluate(lower)
    high_value, _ = evaluate(upper)
    if not isfinite(low_value) or not isfinite(high_value):
        raise DomainError("Newton bracket has non-finite residuals.", code="invalid_bracket")
    if low_value == 0.0 or high_value == 0.0:
        value = lower if low_value == 0.0 else upper
        return NewtonRootResult(value, 0, 0.0, lower, upper, residual_tolerance, method)
    if (low_value < 0.0) == (high_value < 0.0):
        raise DomainError(
            "The residual does not change sign in the Newton bracket.",
            code="target_not_bracketed",
            details={"lower_residual": low_value, "upper_residual": high_value},
        )

    point = lower + (upper - lower) / 2.0
    residual = float("inf")
    for iteration in range(1, max_iterations + 1):
        value, slope = evaluate(point)
        residual = abs(value)
        if not isfinite(value):
            break
        width = upper - lower
        position_tolerance = relative_position_tolerance * max(abs(point), 1.0)
        correction = value / slope if isfinite(slope) and slope != 0.0 else float("inf")
        if value == 0.0 or (
            residual <= residual_tolerance and min(width, abs(correction)) <= position_tolerance
        ):
            return NewtonRootResult(point, iteration, residual, lower, upper, residual_tolerance, method)
        if (value < 0.0) == (low_value < 0.0):
            lower = point
        else:
            upper = point

        candidate = point - correction
        if lower < candidate < upper and abs(correction) <= 0.75 * width:
            point = candidate
        else:
            point = lower + (upper - lower) / 2.0

    raise ConvergenceError(
        "Bracketed Newton iteration did not converge.",
        details={
            "method": method,
            "iterations": iteration,
            "residual": residual if isfinite(residual) else None,
            "lower_bound": lower,
            "upper_bound": upper,
            "tolerance": residual_tolerance,
        },
    )


def bracketed_zero(function: Callable[[float], float], low: float, high: float, f_low: float, f_high: float, *,
                   relative_tolerance: float = 1.0e-12, absolute_tolerance: float = 0.0, maximum_steps: int = 200) -> float:
    """Zero of a continuous function between two places where its sign differs.

    Inverse quadratic interpolation where the three last places promise a smooth function, bisection elsewhere [1]_. The zero stays between two
    evaluated places of different sign all the time. A smooth function takes about eight evaluations where bisection takes forty.

    Parameters
    ----------
    function : callable
    low, high : float
        Ends of the interval.
    f_low, f_high : float
        Values there; one of them may be zero.
    relative_tolerance, absolute_tolerance : float, default 1e-12, 0
        Half the width of the last interval: the first times the size of the zero, plus the second. A zero that may lie at ``x = 0`` needs the
        second.
    maximum_steps : int, default 200

    Raises
    ------
    DomainError
        If the values at the ends have the same sign or are not finite.
    ConvergenceError
        If the function is not finite at a place in between, or the steps run out.

    References
    ----------
    .. [1] CHANDRUPATLA-1997. T. R. Chandrupatla, Advances in Engineering Software 28, 145-149, 1997.
    """
    if not (isfinite(f_low) and isfinite(f_high)) or f_low * f_high > 0.0 and f_low != 0.0 != f_high:
        raise DomainError("A zero needs two finite values of different sign.", code="root_not_bracketed", details={"low": f_low, "high": f_high})
    a, b, c, fa, fb, fc, share = high, low, low, f_high, f_low, f_low, 0.5
    for _ in range(maximum_steps):
        best, value = (a, fa) if abs(fa) < abs(fb) else (b, fb)
        if value == 0.0:
            return best
        smallest = (relative_tolerance * abs(best) + absolute_tolerance) / abs(b - a) if a != b else 1.0
        if smallest > 0.5:
            return best
        # ``a`` is the newest place, ``b`` the one on the other side of the zero, ``c`` the one before them.
        x = a + min(1.0 - smallest, max(smallest, share)) * (b - a)
        fx = function(x)
        if not isfinite(fx):
            raise ConvergenceError("The function is not finite between the ends.", code="non_finite_function", details={"place": x})
        if (fx > 0.0) == (fa > 0.0):
            c, fc = a, fa
        else:
            c, b, fc, fb = b, a, fb, fa
        a, fa, share = x, fx, 0.5
        if fc not in (fa, fb):
            along, up = (a - b) / (c - b), (fa - fb) / (fc - fb)
            if up * up < along and (1.0 - up)**2 < 1.0 - along:
                share = fa / (fb - fa) * fc / (fb - fc) + (c - a) / (b - a) * fa / (fc - fa) * fb / (fc - fb)
    raise ConvergenceError("The interval of the zero did not close.", code="root_not_converged", details={"low": min(a, b), "high": max(a, b)})


def monotone_slopes(x: Sequence[float], y: Sequence[float]) -> list[float]:
    """Slopes at the points of a table for a cubic between neighbours that does not overshoot them.

    Between the points the harmonic mean of both sides after [1]_, zero where the table turns, and at both ends the slope of the last step.

    Parameters
    ----------
    x, y : sequence of float
        Two points or more with rising ``x``.

    References
    ----------
    .. [1] FRITSCH-CARLSON-1980. F. N. Fritsch and J. Butland, SIAM Journal on Scientific and Statistical Computing 5(2), 1984 (bibliographic citation).
    """
    h = [b - a for a, b in pairwise(x)]
    d = [(b - a) / step for (a, b), step in zip(pairwise(y), h, strict=True)]
    slopes = [d[0]]
    for k in range(1, len(d)):
        one, two = 2.0 * h[k] + h[k - 1], h[k] + 2.0 * h[k - 1]
        slopes.append((one + two) / (one / d[k - 1] + two / d[k]) if d[k - 1] * d[k] > 0.0 else 0.0)
    slopes.append(d[-1])
    return slopes


def minimize_bounded(function: Callable[[float], float], low: float, high: float,
                     tolerance: float) -> tuple[float, float]:
    """Place and value of the minimum of a function with one minimum on ``[low, high]`` (bounded Brent).

    Golden-section steps safeguard successive parabolic interpolation through
    the three best points [1]_; the search stops when the bracket around the
    best point is below ``2 (sqrt(eps) |x| + tolerance/3)``. Smooth minima
    converge superlinearly, in about a third of the evaluations of a pure
    golden-section search.

    References
    ----------
    .. [1] SCIPY-1.14.1-FMINBOUND. SciPy ``optimize.fminbound`` (bounded
           Brent method), the algorithm transcribed here.
    """
    root_eps = sqrt(2.2e-16)  # as in SciPy

    def objective(x: float) -> float:
        value = function(x)
        if not isfinite(value):
            # every comparison with NaN is False and would silently pick a point
            raise ConvergenceError("The function to be minimised is not finite.", code="non_finite_objective")
        return value

    golden_mean = 0.5 * (3.0 - sqrt(5.0))
    a, b = low, high
    xf = second = third = a + golden_mean * (b - a)
    fx = objective(xf)
    f_second = f_third = fx
    step = previous = 0.0
    middle = 0.5 * (a + b)
    tol1 = root_eps * abs(xf) + tolerance / 3.0
    tol2 = 2.0 * tol1
    for _ in range(500):
        if abs(xf - middle) <= tol2 - 0.5 * (b - a):
            return xf, fx
        golden = True
        if abs(previous) > tol1:
            golden = False
            r = (xf - second) * (fx - f_third)
            q = (xf - third) * (fx - f_second)
            numerator = (xf - third) * q - (xf - second) * r
            q = 2.0 * (q - r)
            if q > 0.0:
                numerator = -numerator
            q = abs(q)
            r, previous = previous, step
            if abs(numerator) < abs(0.5 * q * r) and q * (a - xf) < numerator < q * (b - xf):
                step = numerator / q
                trial = xf + step
                if trial - a < tol2 or b - trial < tol2:
                    step = copysign(tol1, middle - xf) if middle != xf else tol1
            else:
                golden = True
        if golden:
            previous = (a - xf) if xf >= middle else (b - xf)
            step = golden_mean * previous
        trial = xf + (copysign(1.0, step) if step != 0.0 else 1.0) * max(abs(step), tol1)
        f_trial = objective(trial)
        if f_trial <= fx:
            if trial >= xf:
                a = xf
            else:
                b = xf
            third, f_third = second, f_second
            second, f_second = xf, fx
            xf, fx = trial, f_trial
        else:
            if trial < xf:
                a = trial
            else:
                b = trial
            if f_trial <= f_second or second == xf:
                third, f_third = second, f_second
                second, f_second = trial, f_trial
            elif f_trial <= f_third or third in (xf, second):
                third, f_third = trial, f_trial
        middle = 0.5 * (a + b)
        tol1 = root_eps * abs(xf) + tolerance / 3.0
        tol2 = 2.0 * tol1
    raise ConvergenceError("The minimum was not located.", code="minimum_not_converged")


_Built = TypeVar("_Built")


def difference_rule(build: Callable[[float], _Built], value: float, relative_step: float,
                    ) -> tuple[tuple[float, _Built], ...]:
    """What ``build`` makes of values near ``value``, with the weights that give a derivative.

    The weighted sum of a quantity over the results is its derivative, with an error that falls with the
    square of the step. Where the value stands at an edge of its range, so that ``build`` refuses one
    side, both steps lie on the other side.

    Parameters
    ----------
    build : callable
        Raises a :class:`.RocketPropulsionError` for a value outside its range.
    value : float
        Not zero, because the step is a share of it.
    relative_step : float

    Returns
    -------
    tuple of (float, object)
    """
    width = relative_step * abs(value)
    refused: RocketPropulsionError | None = None
    sides: list[tuple[float, _Built]] = []
    for place in (value + width, value - width):
        try:
            sides.append((place, build(place)))
        except RocketPropulsionError as error:
            refused = error
    if len(sides) == 2:
        (above, first), (below, second) = sides
        return (1.0 / (above - below), first), (-1.0 / (above - below), second)
    if not sides:
        assert refused is not None
        raise refused
    near, middle = sides[0]
    far = value + 2.0 * (near - value)
    return (-1.5 / (near - value), build(value)), (2.0 / (near - value), middle), (-0.5 / (near - value), build(far))
