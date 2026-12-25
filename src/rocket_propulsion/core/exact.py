"""Exact rational intermediates, enclosed logarithms and checked binary64 outputs.

Every supplied float is converted to the rational number it represents exactly
[1]_, so intermediate sums and products carry no rounding error. Exactness is
relative to the supplied binary input values, not to measured physics. Groups of
terms are summed before the single output conversion so that small terms can
combine or cancel. A nonzero value that would overflow or round to zero on export
is reported as a domain failure instead of being returned silently.

Expressions with a logarithm or an irrational power are enclosed between two
decimal numbers [2]_ whose precision grows until both ends round to the same
binary64 number.

These helpers serve all packages. They were first written for finite burns.

References
----------
.. [1] PYTHON-3.12-FRACTION. Python 3.12, ``fractions``: float inputs retain
       their exact binary value as a rational.
       https://docs.python.org/3.12/library/fractions.html
.. [2] PYTHON-3.12-DECIMAL. Python 3.12, ``decimal``: precision contexts and
       exact float conversion. https://docs.python.org/3.12/library/decimal.html
.. [3] PYTHON-3.12-MATH. Python 3.12, ``math``: ``isqrt`` and ``ldexp``
       primitives for binary64 statistical exports.
"""

from __future__ import annotations

from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, Context, Decimal
from fractions import Fraction
from functools import lru_cache
from math import isfinite, isqrt, ldexp
from sys import float_info

from .errors import ConvergenceError, DomainError
from .validation import real

#: Decimal digits that are tried one after the other.
PRECISIONS = (48, 96, 192, 384, 768, 1536, 3072)
_OVERFLOW_BOUNDARY = Fraction(float_info.max) + 2**970
_ZERO_BOUNDARY = Fraction(1, 2**1075)


def exact_fraction(value, label: str = "Propulsion arithmetic input") -> Fraction:
    """Return ``value`` as an exact rational.

    Parameters
    ----------
    value : Fraction or real
        An existing exact intermediate is returned unchanged; any other value is
        validated as a finite real scalar and converted exactly [1]_.
    label : str, optional
        Field name used in validation errors.

    Returns
    -------
    Fraction
        The exact rational value.

    Raises
    ------
    DomainError
        If a non-``Fraction`` value is not a finite real scalar.

    References
    ----------
    .. [1] PYTHON-3.12-FRACTION. Python 3.12, ``fractions``: float inputs retain
           their exact binary value as a rational.
           https://docs.python.org/3.12/library/fractions.html
    """
    return value if isinstance(value, Fraction) else Fraction(real(value, label))


def finite_rational(value: Fraction, label: str) -> float:
    """Round an exact rational once to a finite binary64 float.

    Parameters
    ----------
    value : Fraction
        Exact value to export.
    label : str
        Output name used in error messages and the error ``field``.

    Returns
    -------
    float
        ``float(value)``.

    Raises
    ------
    DomainError
        If the value overflows the finite binary64 range, or if a nonzero value
        rounds to zero (underflow erases it).
    """
    try:
        result = float(value)
    except OverflowError as error:
        raise DomainError(f"{label} is outside the finite output range.", field=label) from error
    if not isfinite(result) or (value != 0 and result == 0.0):
        raise DomainError(f"{label} is outside the nonzero finite output range.", field=label)
    return result


def finite_ratio(numerator: int, denominator: int, label: str) -> float:
    """Export ``numerator / denominator`` without building a reduced ``Fraction``.

    Parameters
    ----------
    numerator : int
        Integer numerator.
    denominator : int
        Positive integer denominator.
    label : str
        Output name used in error messages and the error ``field``.

    Returns
    -------
    float
        Python true division of the two integers.

    Raises
    ------
    DomainError
        If the denominator is not positive, the quotient overflows the finite
        binary64 range, or a nonzero quotient rounds to zero.
    """
    if denominator <= 0:
        raise DomainError(f"{label} requires a positive denominator.", field=label)
    try:
        result = numerator / denominator
    except OverflowError as error:
        raise DomainError(f"{label} is outside the finite output range.", field=label) from error
    if not isfinite(result) or (numerator != 0 and result == 0.0):
        raise DomainError(f"{label} is outside the nonzero finite output range.", field=label)
    return result


def sqrt_output(value, label):
    """Return ``sqrt(value)`` correctly rounded to binary64, including subnormals.

    The exact rational is scaled to the binary64 grid of its square root, the
    integer square root brackets the result, and an exact squared comparison
    with the midpoint applies round-half-to-even [1]_. The variance itself is
    never rounded or exported.

    Parameters
    ----------
    value : Fraction
        Nonnegative exact value, typically a variance.
    label : str
        Output name used in error messages and the error ``field``.

    Returns
    -------
    float
        Correctly rounded square root; ``0.0`` for a zero input.

    Raises
    ------
    DomainError
        If ``value`` is negative or the result is outside the nonzero finite
        binary64 range.

    References
    ----------
    .. [1] PYTHON-3.12-MATH. Python 3.12, ``math``: ``isqrt`` and ``ldexp``
           primitives for binary64 statistical exports.
    """
    if value < 0:
        raise DomainError(f"{label} requires nonnegative variance.", field=label)
    if value == 0:
        return 0.0
    numerator, denominator = value.numerator, value.denominator
    exponent = numerator.bit_length() - denominator.bit_length()
    if (
        numerator < denominator << exponent
        if exponent >= 0
        else numerator << -exponent < denominator
    ):
        exponent -= 1
    grid = max(exponent // 2 - 52, -1074)
    if grid >= 0:
        denominator <<= 2 * grid
    else:
        numerator <<= -2 * grid
    root = isqrt(numerator // denominator)
    midpoint = 4 * numerator - (2 * root + 1) ** 2 * denominator
    if midpoint > 0 or midpoint == 0 and root % 2:
        root += 1
    try:
        result = ldexp(float(root), grid)
    except OverflowError as error:
        raise DomainError(f"{label} is outside the finite output range.", field=label) from error
    if not isfinite(result) or result == 0.0:
        raise DomainError(f"{label} is outside the nonzero finite output range.", field=label)
    return result


def integer_root(value, degree):
    """Return the exact integer ``degree``-th root of ``value``, or None.

    Parameters
    ----------
    value : int
        Positive integer.
    degree : int
        Positive root degree.

    Returns
    -------
    int or None
        ``r`` with ``r**degree == value``, or None if no integer root exists or the
        degree exceeds the bit length of ``value``.
    """
    if value == 1 or degree == 1:
        return value
    if degree > value.bit_length():
        return None
    low, high = 1, 1 << ((value.bit_length()+degree-1)//degree)
    while low <= high:
        middle = (low+high)//2
        power = middle**degree
        if power == value:return middle
        if power < value:low = middle+1
        else:high = middle-1
    return None


class Intervals:
    """Decimal interval arithmetic with outward (floor/ceiling) rounding.

    Intervals are ``(low, high)`` pairs of ``Decimal``. Lower endpoints are
    computed in a ``ROUND_FLOOR`` context and upper endpoints in a
    ``ROUND_CEILING`` context of the requested precision [1]_, so every result
    encloses the exact value.

    References
    ----------
    .. [1] PYTHON-3.12-DECIMAL. Python 3.12, ``decimal``: precision contexts and
           exact float conversion.
           https://docs.python.org/3.12/library/decimal.html
    """

    def __init__(self, precision):
        kwargs = {"prec": precision, "Emin": -999999999, "Emax": 999999999}
        self.down = Context(rounding=ROUND_FLOOR, **kwargs)
        self.up = Context(rounding=ROUND_CEILING, **kwargs)
        self.near = Context(rounding=ROUND_HALF_EVEN, **kwargs)

    def rational(self, value):
        """Return a decimal interval enclosing the exact rational ``value``."""
        value = exact_fraction(value)
        n, d = Decimal(value.numerator), Decimal(value.denominator)
        return self.down.divide(n,d), self.up.divide(n,d)

    def add(self, a, b):
        """Return an enclosure of ``a + b``."""
        return self.down.add(a[0],b[0]), self.up.add(a[1],b[1])

    def sub(self, a, b):
        """Return an enclosure of ``a - b``."""
        return self.down.subtract(a[0],b[1]), self.up.subtract(a[1],b[0])

    def mul(self, a, b):
        """Return an enclosure of ``a * b`` for intervals of any sign."""
        if a[0] >= 0 and b[0] >= 0:
            return self.down.multiply(a[0],b[0]), self.up.multiply(a[1],b[1])
        return (min(self.down.multiply(x,y) for x in a for y in b),
                max(self.up.multiply(x,y) for x in a for y in b))

    def div(self, a, b):
        """Return an enclosure of ``a / b`` for a strictly positive divisor.

        Raises
        ------
        ConvergenceError
            If the divisor interval is not strictly positive at this precision.
        """
        if b[0] <= 0:
            raise ConvergenceError("Positive interval denominator is unresolved.", field="Marginal enclosure")
        return self.mul(a, (self.down.divide(Decimal(1),b[1]), self.up.divide(Decimal(1),b[0])))


@lru_cache(maxsize=2048)
def log_interval(value, precision):
    """Return a decimal interval enclosing ``ln(value)`` for a positive rational."""
    if value == 1:
        return Decimal(0), Decimal(0)
    math = Intervals(precision)
    lo, hi = math.rational(value)
    return math.near.next_minus(math.near.ln(lo)), math.near.next_plus(math.near.ln(hi))


def positive_enclosed_output(evaluate, label):
    """Round an enclosed positive expression to binary64 once both bounds agree.

    Parameters
    ----------
    evaluate : callable
        ``evaluate(precision) -> (lower, upper)`` returning finite ``Decimal`` bounds
        of the exact value at the given working precision.
    label : str
        Output label used in errors.

    Returns
    -------
    float
        The unique positive finite binary64 value both bounds round to.

    Raises
    ------
    ConvergenceError
        If an enclosure is invalid or the bounds do not agree within the precision
        budget.
    DomainError
        If the enclosed value lies outside the nonzero finite binary64 range.

    References
    ----------
    .. [1] PYTHON-3.12-DECIMAL. Python 3.12 documentation, decimal module: precision
           contexts and exact conversion of binary floats.
    .. [2] PYTHON-3.12-FRACTION. Python 3.12 documentation, fractions module: a float
           converts to the rational equal to its exact binary value.
    """
    for precision in PRECISIONS:
        lower, upper = evaluate(precision)
        if not lower.is_finite() or not upper.is_finite() or lower > upper or upper <= 0:
            raise ConvergenceError('Invalid positive expression enclosure.', field=label)
        lower, upper = max(Fraction(0), Fraction(lower)), Fraction(upper)
        if lower >= _OVERFLOW_BOUNDARY or upper <= _ZERO_BOUNDARY:
            raise DomainError(f'{label} is outside the nonzero finite output range.', field=label)
        try:
            left, right = float(lower), float(upper)
        except OverflowError:
            continue
        if left == right and left > 0 and isfinite(left):
            return left
    raise ConvergenceError('Performance expression rounding is unresolved within the precision budget.',
                           field=label)
