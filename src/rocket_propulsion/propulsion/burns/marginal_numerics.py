"""Correctly rounded quantiles of bounded marginal distributions.

A quantile is returned as the binary64 value whose rounding cell contains the
exact inverse CDF. Each candidate is accepted only after the sign of
``CDF(x) - p`` is certified: rational CDFs are compared exactly, and
transcendental CDFs (normal, log-uniform) are enclosed with directed-rounding
decimal intervals whose precision grows until the sign is resolved. A comparison
that stays unresolved within the precision budget raises ``ConvergenceError``.

The standard normal CDF uses ``Phi(z) = 1/2 + G(z) / (2 G(inf))`` with
``G(x) = integral_0^x exp(-t**2 / 2) dt``, evaluated from the positive series of
[1]_; ``G(inf)`` and the normal tails are bounded with the Mills-ratio bound of
[2]_. Triangular and log-uniform inverses follow [3]_ and [4]_; interval
endpoints use directed-rounding decimal contexts [5]_. Student's distribution has
an elementary CDF for an integer number of degrees of freedom, a finite sum of
positive terms [6]_, and the arctangent in it comes from Euler's series, whose
terms are positive too.

Distribution parameters and probabilities are declared numbers; the module does
not validate that a marginal describes measured physics.

References
----------
.. [1] NIST-DLMF-7.6. NIST DLMF, positive error-function power series,
       equation 7.6.2.
.. [2] NIST-DLMF-7.8. NIST DLMF, error-function and Mills ratio bounds.
.. [3] NIST-TRIPPF. NIST Dataplot, triangular percent point function.
.. [4] SCIPY-1.14.1-LOGUNIFORM. SciPy, log-uniform CDF and quantile formulas.
.. [5] PYTHON-3.12-DECIMAL. Python 3.12, ``decimal``: precision contexts and
       exact float conversion.
.. [6] ABRAMOWITZ-STEGUN-26.7. M. Abramowitz and I. A. Stegun (eds.), Handbook of
       Mathematical Functions, National Bureau of Standards AMS 55, 1964,
       equations 26.7.3 and 26.7.4.
"""

from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from math import atan, exp, inf, isfinite, isqrt, lgamma, log, nextafter, pi, sqrt
from statistics import NormalDist
from struct import pack, unpack

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.exact import (
    PRECISIONS,
    Intervals,
    exact_fraction,
    finite_rational,
    log_interval,
)

_SAMPLING_POLICY = "open_binary_strata_latent_gaussian_and_certified_bounded_quantiles_v1"
#: Most degrees of freedom of Student's distribution, whose CDF is a sum of half as many terms.
MAXIMUM_DEGREES = 1000
_SIGN = 1 << 63
_MASK = (1 << 64)-1


def _sign(value):
    """Return ``-1``, ``0`` or ``1`` according to the sign of ``value``."""
    return (value > 0)-(value < 0)


def _key(value):
    """Map a binary64 value to an unsigned integer key with the same ordering."""
    bits = unpack('>Q', pack('>d', value))[0]
    return (~bits & _MASK) if bits & _SIGN else bits | _SIGN


def _from_key(value):
    """Invert :func:`_key`, returning the binary64 value for an ordering key."""
    bits = value & ~_SIGN if value & _SIGN else ~value & _MASK
    return unpack('>d', pack('>Q', bits))[0]


def _checked_inverse_result(value, compare):
    """Return ``value`` unless it is non-finite or a zero that is not the exact root.

    Raises
    ------
    DomainError
        If ``value`` is not finite, or is ``0.0`` while the exact root is nonzero
        (the result underflowed).
    """
    if not isfinite(value) or value == 0.0 and compare(Fraction(0)) != 0:
        raise DomainError("Marginal value is outside the nonzero finite output range.", field="Marginal value")
    return value


def _inverse_grid(lower, upper, compare, hint=None):
    """Return the binary64 value nearest the root of a monotone sign oracle.

    ``compare(x)`` returns the sign of ``F(x) - target`` for a nondecreasing
    ``F`` evaluated at an exact rational ``x``. The result is the float in
    ``[lower, upper]`` whose rounding cell contains the root; a root exactly on
    a cell midpoint resolves to the float with an even significand.

    Parameters
    ----------
    lower, upper : float
        Search bounds on the binary64 grid.
    compare : callable
        Certified sign oracle taking a ``Fraction``.
    hint : float, optional
        Approximate root. Up to four neighbouring cells around the hint are
        certified first, then two wider ranges; no accuracy is assumed of the hint,
        and the search falls back to bisection over the ordered float keys of
        ``[lower, upper]``.

    Returns
    -------
    float
        Correctly rounded root.

    Raises
    ------
    DomainError
        If the rounded root is not finite or underflows to zero.
    """
    if hint is not None and isfinite(hint) and lower <= hint <= upper:
        # A useful hint can be off by a few ULPs. Certify adjacent cells before
        # falling back to the full grid; no accuracy bound on the hint is assumed.
        for _ in range(4):
            before, after = nextafter(hint, -inf), nextafter(hint, inf)
            left = -1 if not isfinite(before) else compare((exact_fraction(before)+exact_fraction(hint))/2)
            right = 1 if not isfinite(after) else compare((exact_fraction(hint)+exact_fraction(after))/2)
            if left <= 0 <= right:
                even = unpack('>Q', pack('>d', hint))[0] % 2 == 0
                chosen = before if left == 0 and not even else after if right == 0 and not even else hint
                return _checked_inverse_result(chosen, compare)
            hint = before if left > 0 else after
            if not isfinite(hint) or not lower <= hint <= upper:
                break
    a, b = _key(lower), _key(upper)
    if hint is not None and isfinite(hint) and lower <= hint <= upper:
        for reach in (32, 4096):
            near = max(a, _key(hint)-reach), min(b, _key(hint)+reach)
            if compare(exact_fraction(_from_key(near[0]))) < 0 < compare(exact_fraction(_from_key(near[1]))):
                a, b = near
                break
    while b-a > 1:
        middle = (a+b)//2
        point = _from_key(middle)
        decision = compare(exact_fraction(point))
        if decision == 0:
            return point
        if decision < 0:
            a = middle
        else:
            b = middle
    lo, hi = _from_key(a), _from_key(b)
    decision = compare((exact_fraction(lo)+exact_fraction(hi))/2)
    chosen = hi if decision < 0 else lo if decision > 0 else lo if unpack('>Q',pack('>d',lo))[0] % 2 == 0 else hi
    return _checked_inverse_result(chosen, compare)


def _certified_sign(evaluate):
    """Return the certified sign of an interval-valued expression.

    ``evaluate(precision)`` returns an enclosure of the expression. Precision is
    increased through ``PRECISIONS`` until the enclosure excludes zero or
    collapses to exactly zero.

    Raises
    ------
    ConvergenceError
        If the sign is still unresolved at the largest precision.
    """
    for precision in PRECISIONS:
        lower, upper = evaluate(precision)
        if lower > 0:return 1
        if upper < 0:return -1
        if lower == upper == 0:return 0
    raise ConvergenceError("Marginal comparison could not be certified within the precision budget.", field="Marginal enclosure")


def _gaussian_series_point(x, precision):
    """Enclose ``G(x) = integral_0^x exp(-t**2 / 2) dt`` with a positive series.

    ``G(x) = exp(-x**2 / 2) * sum(x**(2n+1) / (2n+1)!!)``, the series of [1]_
    rewritten for the unit-variance Gaussian. All terms are positive, so no large
    alternating terms cancel. Once the ratio of successive terms is below one,
    a decreasing geometric majorant bounds the entire omitted tail.

    Parameters
    ----------
    x : Decimal
        Nonnegative evaluation point.
    precision : int
        Target decimal precision of the enclosure.

    Returns
    -------
    tuple of Decimal
        Lower and upper bounds of ``G(x)``, clipped to ``[0, x]``.

    Raises
    ------
    ConvergenceError
        If the remainder bound is not certified within the term budget.

    References
    ----------
    .. [1] NIST-DLMF-7.6. NIST DLMF, positive error-function power series,
           equation 7.6.2.
    """
    if x == 0:return Decimal(0), Decimal(0)
    math = Intervals(precision+32)
    square = math.mul((x,x),(x,x))
    term = x,x
    total = term
    epsilon = Decimal((0,(1,),-precision-12))
    exponent = math.div(math.sub((Decimal(0),)*2,square),(Decimal(2),)*2)
    exponential = (math.near.next_minus(math.near.exp(exponent[0])),
                   math.near.next_plus(math.near.exp(exponent[1])))
    for index in range(12*(precision+32)+2000):
        ratio = (math.down.divide(square[0],Decimal(2*index+3)),
                 math.up.divide(square[1],Decimal(2*index+3)))
        following = math.mul(term,ratio)
        if ratio[1] < 1:
            remaining = math.up.divide(following[1],math.down.subtract(Decimal(1),ratio[1]))
            if remaining <= math.down.multiply(total[0],epsilon):
                upper = math.up.add(total[1],remaining)
                result = math.mul((total[0],upper),exponential)
                return max(Decimal(0),result[0]), min(x,result[1])
        total = math.add(total,following)
        term = following
    raise ConvergenceError("Gaussian integral series did not certify its remainder.", field="Marginal enclosure")


@lru_cache(maxsize=16)
def _gaussian_limit(precision):
    """Enclose ``G(inf) = sqrt(pi / 2)`` from ``G(R)`` and the Mills tail bound.

    For ``R = isqrt(6 (precision + 14)) + 1`` the tail
    ``integral_R^inf exp(-t**2 / 2) dt <= exp(-R**2 / 2) / R`` [1]_ is below
    ``10**(-precision - 12)``, which is added to the upper endpoint.

    References
    ----------
    .. [1] NIST-DLMF-7.8. NIST DLMF, error-function and Mills ratio bounds.
    """
    # Mills: tail(R) <= exp(-R^2/2)/R < 10^(-precision-12).
    radius = isqrt(6*(precision+14))+1
    low, high = _gaussian_series_point(Decimal(radius),precision)
    upper = Intervals(precision+40).up.add(high,Decimal((0,(1,),-precision-12)))
    return low,upper


@lru_cache(maxsize=2048)
def _gaussian_primitive(value, precision):
    """Enclose ``G(value)`` for a nonnegative rational, saturating at ``G(inf)``.

    ``G`` is increasing, so the series is evaluated at the outward decimal
    endpoints of ``value``. Beyond the Mills radius the enclosure of ``G(inf)``
    from :func:`_gaussian_limit` is returned.
    """
    if value == 0:return Decimal(0),Decimal(0)
    radius = isqrt(6*(precision+14))+1
    if value > radius:return _gaussian_limit(precision)
    # Evaluate the monotone primitive at two exact decimal bounding points.
    math = Intervals(precision+32)
    lo,hi = math.rational(value)
    low = _gaussian_series_point(lo,precision)[0]
    high = _gaussian_series_point(hi,precision)[1]
    return low,high


class _GaussianProbability:
    """Probability ``Phi(z)`` of a standard normal variate, held symbolically.

    Correlated Gaussian-copula draws are carried as their exact latent ``z`` so
    that a marginal quantile can be certified against ``Phi(z)`` without first
    rounding the probability. ``interval`` encloses
    ``Phi(z) = 1/2 + sign(z) G(|z|) / (2 G(inf))`` [1]_ [2]_.

    References
    ----------
    .. [1] NIST-DLMF-7.6. NIST DLMF, positive error-function power series,
           equation 7.6.2.
    .. [2] NIST-DLMF-7.8. NIST DLMF, error-function and Mills ratio bounds.
    """

    def __init__(self, value):
        self.z = exact_fraction(value)

    def interval(self, precision):
        """Return a decimal enclosure of ``Phi(z)`` clipped to ``[0, 1]``."""
        if self.z == 0:return Decimal('.5'),Decimal('.5')
        math = Intervals(precision)
        center = (Decimal('.5'),)*2
        primitive = _gaussian_primitive(abs(self.z),precision)
        denominator = math.mul((Decimal(2),)*2,_gaussian_limit(precision))
        ratio = math.div(primitive,denominator)
        result = math.add(center,ratio) if self.z > 0 else math.sub(center,ratio)
        return max(Decimal(0),result[0]), min(Decimal(1),result[1])


def _target_interval(target, precision):
    """Enclose a target probability given as a ``Fraction`` or Gaussian probability."""
    return target.interval(precision) if isinstance(target,_GaussianProbability) else Intervals(precision).rational(target)


def _compare_rational_probability(value, target):
    """Return the certified sign of ``value - target`` for a rational CDF value."""
    if isinstance(target,Fraction):return _sign(value-target)
    return _certified_sign(lambda precision:Intervals(precision).sub(
        Intervals(precision).rational(value),_target_interval(target,precision)))


def _normal_quantile(probability):
    """Return the standard normal quantile ``z`` with ``Phi(z) = p``, correctly rounded.

    By the Mills-ratio bound [1]_ both normal tails beyond ``|z| = 64`` carry
    less probability than the smallest positive binary64 number, so the search
    is confined to ``[-64, 64]``. ``statistics.NormalDist`` provides only the
    starting hint; acceptance is decided by certified enclosures of ``Phi``.

    Parameters
    ----------
    probability : real or Fraction
        Probability in the open interval ``(0, 1)``.

    Returns
    -------
    float
        Correctly rounded standard normal quantile.

    Raises
    ------
    DomainError
        If ``probability`` is not in ``(0, 1)``.
    ConvergenceError
        If a CDF comparison cannot be certified within the precision budget.

    References
    ----------
    .. [1] NIST-DLMF-7.8. NIST DLMF, error-function and Mills ratio bounds.
    """
    target = exact_fraction(probability)
    if not 0 < target < 1:
        raise DomainError("Normal sampling probability must be in (0, 1).",field="Sampling probability")
    def compare(point):
        return _certified_sign(lambda precision:Intervals(precision).sub(
            _GaussianProbability(point).interval(precision),Intervals(precision).rational(target)))
    hint = NormalDist().inv_cdf(float(target))
    return _inverse_grid(-64.,64.,compare,hint)


def _root_interval(value, math):
    """Enclose the square root of a nonnegative interval."""
    low, high = math.near.sqrt(value[0]), math.near.sqrt(value[1])
    return max(Decimal(0), math.near.next_minus(low)), math.near.next_plus(high)


def _arctangent_of_root(square, precision):
    """Enclose ``atan(sqrt(r))`` for a nonnegative rational ``r``.

    Euler's series ``atan(y) = y/(1+y**2) sum_n (2n)!!/(2n+1)!! u**n`` with
    ``u = y**2/(1+y**2)`` has positive terms. For ``y <= 1`` each is at most half of
    the one before, which bounds what is left out; ``atan(y) = pi/2 - atan(1/y)``
    serves larger arguments.
    """
    math = Intervals(precision+12)
    if square > 1:
        quarter = _arctangent_of_root(Fraction(1), precision)
        rest = _arctangent_of_root(1/square, precision)
        return math.sub(math.mul((Decimal(2),)*2, quarter), rest)
    ratio = math.rational(square/(1+square))
    term = math.div(_root_interval(math.rational(square), math), math.rational(1+square))
    total = term
    for index in range(1, 8*precision+200):
        term = math.mul(term, math.mul(ratio, math.rational(Fraction(2*index, 2*index+1))))
        total = math.add(total, term)
        if term[1] <= math.down.scaleb(max(total[0], Decimal(1)), -precision-8):
            # The omitted terms are below term * (1/2 + 1/4 + ...).
            return total[0], math.up.add(total[1], term[1])
    raise ConvergenceError("Arctangent series did not certify its remainder.", field="Marginal enclosure")


@lru_cache(maxsize=2048)
def _student_primitive(value, degrees, precision):
    """Enclose ``F(value) - 1/2`` of Student's distribution for a nonnegative rational.

    With ``theta = atan(t/sqrt(nu))`` the probability between ``-t`` and ``t`` is, for
    even ``nu``, ``sin(theta) sum_j (2j-1)!!/(2j)!! cos(theta)**(2j)`` and, for odd ``nu``,
    ``(2/pi) (theta + sin(theta) cos(theta) sum_j (2j)!!/(2j+1)!! cos(theta)**(2j))`` with
    ``(nu-1)//2`` terms in the second sum and ``nu/2`` in the first [1]_.

    References
    ----------
    .. [1] ABRAMOWITZ-STEGUN-26.7. Equations 26.7.3 and 26.7.4.
    """
    if value == 0:return Decimal(0),Decimal(0)
    math = Intervals(precision+12)
    square = value*value/degrees
    cosine = math.rational(1/(1+square))
    odd = degrees % 2 == 1
    term = (Decimal(1),)*2
    total = term if degrees > 1 else (Decimal(0),)*2
    for index in range(1, (degrees-1)//2 if odd else degrees//2):
        step = Fraction(2*index, 2*index+1) if odd else Fraction(2*index-1, 2*index)
        term = math.mul(term, math.mul(cosine, math.rational(step)))
        total = math.add(total, term)
    if not odd:
        extent = math.mul(_root_interval(math.rational(square/(1+square)), math), total)
        half = math.div(extent, (Decimal(2),)*2)
    else:
        product = math.div(math.mul(_root_interval(math.rational(square), math), total), math.rational(1+square))
        angle = math.add(_arctangent_of_root(square, precision), product)
        half = math.div(angle, math.mul((Decimal(4),)*2, _arctangent_of_root(Fraction(1), precision)))
    return max(Decimal(0), half[0]), min(Decimal('.5'), half[1])


def _student_extent(value, degrees):
    """The same in floating point, for search hints."""
    square = value*value/degrees
    cosine = 1.0/(1.0+square)
    odd = degrees % 2 == 1
    term, total = 1.0, 1.0 if degrees > 1 else 0.0
    for index in range(1, (degrees-1)//2 if odd else degrees//2):
        term *= cosine*(2*index/(2*index+1) if odd else (2*index-1)/(2*index))
        total += term
    if odd:
        return (atan(sqrt(square))+sqrt(square)*cosine*total)/pi
    return 0.5*sqrt(square*cosine)*total


def _student_hint(mass, degrees):
    """Approximate ``t`` with ``F(t) - 1/2 = mass`` for ``0 <= mass < 1/2``."""
    low, high = 0.0, 1.0
    while _student_extent(high, degrees) < mass and high < 1e300:
        low, high = high, 4.0*high
    constant = lgamma(0.5*(degrees+1))-lgamma(0.5*degrees)-0.5*log(degrees*pi)
    value = 0.5*(low+high)
    for _ in range(200):
        error = _student_extent(value, degrees)-mass
        low, high = (low, value) if error > 0.0 else (value, high)
        density = exp(constant-0.5*(degrees+1)*log(1.0+value*value/degrees))
        following = value-error/density if density > 0.0 else inf
        if not low < following < high:following = 0.5*(low+high)
        if abs(following-value) <= 4e-16*abs(following):return following
        value = following
    return value


def student_quantile(probability, degrees_of_freedom):
    """Return the quantile of Student's distribution, correctly rounded.

    Parameters
    ----------
    probability : real or Fraction
        Probability in the open interval ``(0, 1)``.
    degrees_of_freedom : int
        From 1 to 1000.

    Returns
    -------
    float

    Raises
    ------
    DomainError
        If an argument is outside its range or the quantile is not representable.
    """
    target = exact_fraction(probability)
    if not 0 < target < 1:
        raise DomainError("Student probability must be in (0, 1).", field="probability")
    if type(degrees_of_freedom) is not int or not 1 <= degrees_of_freedom <= MAXIMUM_DEGREES:
        raise DomainError(f"Degrees of freedom must be an integer from 1 to {MAXIMUM_DEGREES}.",
                          field="degrees_of_freedom")
    if target == Fraction(1, 2):return 0.0
    if target < Fraction(1, 2):return -student_quantile(1-target, degrees_of_freedom)
    mass = target-Fraction(1, 2)

    def compare(point):
        if point <= 0:return -1
        return _certified_sign(lambda precision:Intervals(precision).sub(
            _student_primitive(point, degrees_of_freedom, precision), Intervals(precision).rational(mass)))
    return _inverse_grid(0.0, 1.7e308, compare, _student_hint(float(mass), degrees_of_freedom))


def _hint_float(value, lower, upper):
    """Return ``float(value)`` clamped to ``[lower, upper]``, saturating on overflow."""
    try:hint=float(value)
    except OverflowError:hint=upper if value > 0 else lower
    return min(upper,max(lower,hint))


def _symmetric_compare(item, target, point, primitive):
    """Return the certified sign of ``F(point) - target`` for a truncated symmetric law.

    With centre ``m``, scale ``s``, bounds ``[a, b]``,
    ``alpha = (m - a) / s``, ``beta = (b - m) / s`` and ``z = (x - m) / s``,
    the truncated CDF is
    ``F(x) = (G(alpha) + sign(z) G(|z|)) / (G(alpha) + G(beta))``, where ``G``
    is the integral of the density from zero: ``primitive(z, precision)``, up to a
    constant factor.
    """
    lower,upper,mean,sigma=map(exact_fraction,(item.lower,item.upper,item.nominal,item.standard_deviation))
    if point <= lower:return -1
    if point >= upper:return 1
    alpha=(mean-lower)/sigma;beta=(upper-mean)/sigma;z=(point-mean)/sigma
    if (primitive is _gaussian_primitive and isinstance(target,_GaussianProbability) and z == target.z
            and alpha == beta):
        return _sign(z)
    def difference(precision):
        math=Intervals(precision)
        left=primitive(alpha,precision);right=primitive(beta,precision)
        extent=primitive(abs(z),precision)
        mass=math.add(left,extent) if z >= 0 else math.sub(left,extent)
        return math.sub(mass,math.mul(_target_interval(target,precision),math.add(left,right)))
    return _certified_sign(difference)


def _log_compare(lower, upper, point, target):
    """Return the certified sign of ``F(point) - target`` for a log-uniform law.

    ``F(x) = (ln x - ln a) / (ln b - ln a)`` [1]_. For a rational target
    ``p = num / den`` with ``den <= 64`` the comparison is exact:
    ``x**den`` versus ``a**(den - num) * b**num``.

    References
    ----------
    .. [1] SCIPY-1.14.1-LOGUNIFORM. SciPy, log-uniform CDF and quantile formulas.
    """
    if point <= lower:return -1
    if point >= upper:return 1
    if isinstance(target,Fraction) and target.denominator <= 64:
        a,b=target.numerator,target.denominator
        return _sign(point**b-lower**(b-a)*upper**a)
    def difference(precision):
        math=Intervals(precision)
        low=log_interval(lower,precision);high=log_interval(upper,precision)
        value=log_interval(point,precision)
        return math.sub(math.sub(value,low),math.mul(_target_interval(target,precision),math.sub(high,low)))
    return _certified_sign(difference)


def marginal_value(item, probability):
    """Return the correctly rounded quantile of a bounded marginal distribution.

    The returned binary64 value is the float whose rounding cell contains the
    exact inverse CDF at ``probability``. Supported marginals, with lower bound
    ``a``, upper bound ``b``, nominal value (mode or mean) ``c`` and, for the
    truncated normal, standard deviation ``s``:

    ``uniform``
        ``x = (1 - p) a + p b``.
    ``triangular``
        ``F(x) = (x - a)**2 / ((b - a)(c - a))`` for ``x <= c`` and
        ``1 - (b - x)**2 / ((b - a)(b - c))`` otherwise [1]_.
    ``log-uniform``
        ``F(x) = (ln x - ln a) / (ln b - ln a)`` [2]_.
    ``truncated-normal``
        Normal CDF with mean ``c`` and standard deviation ``s``, renormalized
        on ``[a, b]``; the normal integral uses [3]_ and [4]_.
    ``truncated-student-t``
        Student's CDF [5]_ of ``(x - c)/s``, renormalized on ``[a, b]``; ``s`` is the
        scale and not the standard deviation.

    Parameters
    ----------
    item : UncertainParameter
        Marginal definition supplying ``lower``, ``upper``, ``nominal``,
        ``distribution`` and, for the two bell-shaped laws, ``standard_deviation``;
        ``degrees_of_freedom`` for Student's.
    probability : real, Fraction or _GaussianProbability
        Target probability in ``[0, 1]``, or the latent standard normal value of
        a Gaussian-copula draw.

    Returns
    -------
    float
        Quantile in ``[item.lower, item.upper]``.

    Raises
    ------
    DomainError
        If the distribution is unsupported or the result is not representable.
    ConvergenceError
        If a transcendental CDF comparison cannot be certified.

    Notes
    -----
    ``statistics.NormalDist`` and decimal approximations supply only search
    hints; their rounded values are never used as the target.

    References
    ----------
    .. [1] NIST-TRIPPF. NIST Dataplot, triangular percent point function.
    .. [2] SCIPY-1.14.1-LOGUNIFORM. SciPy, log-uniform CDF and quantile formulas.
    .. [3] NIST-DLMF-7.6. NIST DLMF, positive error-function power series,
           equation 7.6.2.
    .. [4] NIST-DLMF-7.8. NIST DLMF, error-function and Mills ratio bounds.
    .. [5] ABRAMOWITZ-STEGUN-26.7. Equations 26.7.3 and 26.7.4.
    """
    lower,upper,mode=map(exact_fraction,(item.lower,item.upper,item.nominal))
    target=probability if isinstance(probability,_GaussianProbability) else exact_fraction(probability)
    if isinstance(target,_GaussianProbability) and target.z == 0:target=Fraction(1,2)
    kind=item.distribution.value
    if kind=='uniform' and isinstance(target,Fraction):
        return finite_rational((1-target)*lower+target*upper,'Marginal value')
    width=upper-lower
    approximate_p=NormalDist().cdf(float(target.z)) if isinstance(target,_GaussianProbability) else float(target)
    hint=_hint_float(lower+exact_fraction(approximate_p)*width,item.lower,item.upper)
    if kind=='uniform':
        compare=lambda point: -1 if point <= lower else 1 if point >= upper else _compare_rational_probability((point-lower)/width,target)
    elif kind=='triangular':
        if isinstance(target,Fraction):
            if target <= (mode-lower)/width:
                radicand=target*width*(mode-lower)
                compare=lambda point: -1 if point < lower else _sign((point-lower)**2-radicand)
            else:
                radicand=(1-target)*width*(upper-mode)
                compare=lambda point: 1 if point > upper else _sign(radicand-(upper-point)**2)
        else:
            def compare(point):
                if point <= lower:return -1
                if point >= upper:return 1
                cdf=(point-lower)**2/(width*(mode-lower)) if point <= mode else 1-(upper-point)**2/(width*(upper-mode))
                return _compare_rational_probability(cdf,target)
    elif kind=='log-uniform':
        math=Intervals(80)
        lo=log_interval(lower,80);hi=log_interval(upper,80)
        logvalue=math.add(lo,math.mul(math.rational(exact_fraction(approximate_p)),math.sub(hi,lo)))
        hint=_hint_float(math.near.exp(logvalue[0]),item.lower,item.upper)
        compare=lambda point:_log_compare(lower,upper,point,target)
    elif kind=='truncated-normal':
        if lower+upper == 2*mode and target == Fraction(1,2):return item.nominal
        compare=lambda point:_symmetric_compare(item,target,point,_gaussian_primitive)
        # NormalDist supplies a search hint only; its rounded CDF is not the target.
        if isinstance(target,_GaussianProbability):z=float(target.z)
        else:
            sigma=exact_fraction(item.standard_deviation)
            try:alpha=float((lower-mode)/sigma);beta=float((upper-mode)/sigma)
            except OverflowError:alpha=-inf;beta=inf
            normal=NormalDist();a=normal.cdf(alpha);b=normal.cdf(beta)
            u=a+float(target)*(b-a)
            z=normal.inv_cdf(u) if 0 < u < 1 else 0.
        hint=_hint_float(mode+exact_fraction(item.standard_deviation)*exact_fraction(z),item.lower,item.upper)
    elif kind=='truncated-student-t':
        if lower+upper == 2*mode and target == Fraction(1,2):return item.nominal
        degrees=item.degrees_of_freedom
        compare=lambda point:_symmetric_compare(item,target,point,lambda value,precision:_student_primitive(value,degrees,precision))
        sigma=exact_fraction(item.standard_deviation)
        left=_student_extent(_hint_float((mode-lower)/sigma,0.,1e150),degrees)
        right=_student_extent(_hint_float((upper-mode)/sigma,0.,1e150),degrees)
        mass=approximate_p*(left+right)-left
        z=_student_hint(min(abs(mass),0.5-1e-17),degrees)
        hint=_hint_float(mode+sigma*exact_fraction(z if mass >= 0 else -z),item.lower,item.upper)
    else:
        raise DomainError('Unsupported marginal distribution.')
    return _inverse_grid(item.lower,item.upper,compare,hint)
