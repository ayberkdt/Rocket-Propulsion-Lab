"""Bessel functions of integer order for heat conduction and acoustics.

The modified functions come from their power series and asymptotic expansions, ``J_n`` from the integral of
Bessel with the trapezoidal rule, which converges faster than any power of the step for a periodic function.

References
----------
.. [1] DLMF-10-BESSEL. NIST DLMF ch. 10, https://dlmf.nist.gov/10
.. [2] DLMF-5-GAMMA. NIST DLMF Eqs. 5.2.3 and 5.4.14, https://dlmf.nist.gov/5.4
.. [3] DLMF-3.5-TRAPEZOID. NIST DLMF Sec. 3.5(i), Eqs. 3.5.4-3.5.5, https://dlmf.nist.gov/3.5#i
"""

from __future__ import annotations

import math

from .errors import DomainError
from .validation import real

# Euler's constant, DLMF Eq. 5.2.3: 0.57721 56649 01532 86060...
_EULER_GAMMA = 0.5772156649015329


def _asymptotic_coefficients(order: int, count: int) -> list[float]:
    """Return a_k(order) for k < count from DLMF Eq. 10.17.1 (product form)."""
    values = [1.0]
    four_nu2 = 4.0 * order * order
    for k in range(1, count):
        values.append(values[-1] * (four_nu2 - (2 * k - 1) ** 2) / (8.0 * k))
    return values


def _i_series(order: int, x: float) -> float:
    """Unscaled I_order(x) from the power series, DLMF Eq. 10.25.2."""
    quarter = 0.25 * x * x
    term = (0.5 * x) ** order / math.factorial(order)
    total = term
    k = 0
    while True:
        k += 1
        term *= quarter / (k * (k + order))
        total += term
        if term <= 1.0e-17 * total:
            return total


def scaled_i(order: int, x: float) -> float:
    """``exp(-x) I_order(x)`` for x >= 0 (series, or DLMF 10.40.1 for x > 50)."""
    if x <= 50.0:
        return _i_series(order, x) * math.exp(-x)
    coefficients = _asymptotic_coefficients(order, 60)
    total = 0.0
    previous = math.inf
    for k, a_k in enumerate(coefficients):
        term = (-1) ** k * a_k / x**k
        if abs(term) >= previous:
            break
        total += term
        previous = abs(term)
        if abs(term) <= 1.0e-17 * abs(total):
            break
    return total / math.sqrt(2.0 * math.pi * x)


def _k_series(order: int, x: float) -> float:
    """Unscaled K_0 or K_1 from DLMF Eqs. 10.31.1-10.31.2 (used for x <= 2).

    ``psi(k + 1) = H_k - gamma`` with ``H_k`` the harmonic number, DLMF 5.4.14.
    """
    quarter = 0.25 * x * x
    log_half = math.log(0.5 * x)
    if order == 0:
        total = -(log_half + _EULER_GAMMA) * _i_series(0, x)
        term = 1.0
        harmonic = 0.0
        k = 0
        while True:
            k += 1
            term *= quarter / (k * k)
            harmonic += 1.0 / k
            total += harmonic * term
            if term * harmonic <= 1.0e-17 * abs(total):
                return total
    # n = 1: 1/x + ln(x/2) I_1(x) - (x/4) sum (psi(k+1) + psi(k+2)) (x^2/4)^k / (k! (k+1)!)
    series = 0.0
    term = 1.0
    harmonic = 0.0  # H_k
    k = 0
    while True:
        psi_sum = (harmonic - _EULER_GAMMA) + (harmonic + 1.0 / (k + 1) - _EULER_GAMMA)
        series += psi_sum * term
        k += 1
        harmonic += 1.0 / k
        term *= quarter / (k * (k + 1))
        if abs(term) * (abs(harmonic) + 3.0) <= 1.0e-17 * max(abs(series), 1e-300):
            break
    return 1.0 / x + log_half * _i_series(1, x) - 0.25 * x * series


def _scaled_k_integral(order: int, x: float) -> float:
    """``exp(x) K_order(x)`` from DLMF Eq. 10.32.9 by the trapezoidal rule (DLMF 3.5.5).

    The integrand ``exp(-x (cosh t - 1)) cosh(order t)`` is entire and even, so
    the trapezoidal sum over the real line converges exponentially in 1/h; the
    discretization error behaves like ``exp(x - pi^2/h)`` (strip half-width
    pi/2), negligible for the step used with x <= 50.
    """
    step = 0.05
    total = 0.5  # half weight at t = 0 where the integrand is 1
    t = 0.0
    while True:
        t += step
        exponent = -2.0 * x * math.sinh(0.5 * t) ** 2 + order * t
        if exponent < -745.0:
            break
        total += math.exp(-2.0 * x * math.sinh(0.5 * t) ** 2) * math.cosh(order * t)
    return step * total


def scaled_k(order: int, x: float) -> float:
    """``exp(x) K_order(x)`` for x > 0."""
    if x <= 2.0:
        return _k_series(order, x) * math.exp(x)
    if x <= 50.0:
        return _scaled_k_integral(order, x)
    coefficients = _asymptotic_coefficients(order, 80)
    total = 0.0
    previous = math.inf
    for k, a_k in enumerate(coefficients):
        term = a_k / x**k
        if abs(term) >= previous:
            break
        total += term
        previous = abs(term)
        if abs(term) <= 1.0e-17 * abs(total):
            break
    return math.sqrt(math.pi / (2.0 * x)) * total


def _bessel_argument(x: object, label: str, *, positive: bool) -> float:
    value = real(x, label)
    if positive and value <= 0.0:
        raise DomainError(f"{label} must be positive for K functions.", field=label)
    if not positive and value < 0.0:
        raise DomainError(f"{label} must not be negative.", field=label)
    return value


def bessel_i0e(x: float) -> float:
    """Exponentially scaled modified Bessel function ``exp(-x) I_0(x)``, x >= 0.

    Parameters
    ----------
    x : float
        Non-negative real argument.

    Returns
    -------
    float
        ``exp(-x) I_0(x)``.

    Raises
    ------
    DomainError
        If ``x`` is negative or not finite.

    Notes
    -----
    Power series DLMF 10.25.2 for x <= 50 (all terms positive, no
    cancellation) and the Hankel expansion DLMF 10.40.1, truncated at its
    smallest term, beyond [1]_.

    References
    ----------
    .. [1] DLMF-10-BESSEL. NIST DLMF Eqs. 10.25.2 and 10.40.1,
           https://dlmf.nist.gov/10.25
    """
    return scaled_i(0, _bessel_argument(x, "x", positive=False))


def bessel_i1e(x: float) -> float:
    """Exponentially scaled modified Bessel function ``exp(-x) I_1(x)``, x >= 0.

    Parameters
    ----------
    x : float
        Non-negative real argument.

    Returns
    -------
    float
        ``exp(-x) I_1(x)``.

    Raises
    ------
    DomainError
        If ``x`` is negative or not finite.

    Notes
    -----
    Same method as :func:`bessel_i0e` [1]_.

    References
    ----------
    .. [1] DLMF-10-BESSEL. NIST DLMF Eqs. 10.25.2 and 10.40.1,
           https://dlmf.nist.gov/10.25
    """
    return scaled_i(1, _bessel_argument(x, "x", positive=False))


def bessel_k0e(x: float) -> float:
    """Exponentially scaled modified Bessel function ``exp(x) K_0(x)``, x > 0.

    Parameters
    ----------
    x : float
        Positive real argument.

    Returns
    -------
    float
        ``exp(x) K_0(x)``.

    Raises
    ------
    DomainError
        If ``x`` is not positive and finite.

    Notes
    -----
    Series DLMF 10.31.2 for x <= 2, the integral DLMF 10.32.9 evaluated by
    the trapezoidal rule (exponentially convergent, DLMF 3.5.5) for
    2 < x <= 50, and DLMF 10.40.2 truncated at its smallest term for x > 50,
    where DLMF bounds the remainder by the first omitted term [1]_ [2]_.

    References
    ----------
    .. [1] DLMF-10-BESSEL. NIST DLMF Eqs. 10.31.2, 10.32.9 and 10.40.2,
           https://dlmf.nist.gov/10.31
    .. [2] DLMF-3.5-TRAPEZOID. NIST DLMF Sec. 3.5(i), Eq. 3.5.5,
           https://dlmf.nist.gov/3.5
    """
    return scaled_k(0, _bessel_argument(x, "x", positive=True))


def bessel_k1e(x: float) -> float:
    """Exponentially scaled modified Bessel function ``exp(x) K_1(x)``, x > 0.

    Parameters
    ----------
    x : float
        Positive real argument.

    Returns
    -------
    float
        ``exp(x) K_1(x)``.

    Raises
    ------
    DomainError
        If ``x`` is not positive and finite.

    Notes
    -----
    Series DLMF 10.31.1 (n = 1, with ``psi(k+1) = H_k - gamma`` from DLMF
    5.4.14) for x <= 2; otherwise as :func:`bessel_k0e` [1]_ [2]_.

    References
    ----------
    .. [1] DLMF-10-BESSEL. NIST DLMF Eqs. 10.31.1, 10.32.9 and 10.40.2,
           https://dlmf.nist.gov/10.31
    .. [2] DLMF-5-GAMMA. NIST DLMF Eqs. 5.2.3 and 5.4.14,
           https://dlmf.nist.gov/5.4
    """
    return scaled_k(1, _bessel_argument(x, "x", positive=True))


def _unscale(scaled: float, exponent: float, name: str) -> float:
    if exponent > 709.0:
        raise DomainError(f"{name} overflows binary64 at this argument; use the scaled form.",
                          field="x")
    return scaled * math.exp(exponent)


def bessel_i0(x: float) -> float:
    """Modified Bessel function of the first kind and order zero, ``I_0(x)``, x >= 0.

    Parameters
    ----------
    x : float
        Non-negative real argument (at most about 709 before overflow).

    Returns
    -------
    float
        ``I_0(x)``.

    Raises
    ------
    DomainError
        If ``x`` is negative or the value overflows binary64.

    References
    ----------
    .. [1] DLMF-10-BESSEL. NIST DLMF Eq. 10.25.2, https://dlmf.nist.gov/10.25
    """
    value = _bessel_argument(x, "x", positive=False)
    return _unscale(scaled_i(0, value), value, "I_0")


def bessel_i1(x: float) -> float:
    """Modified Bessel function of the first kind and order one, ``I_1(x)``, x >= 0.

    Parameters
    ----------
    x : float
        Non-negative real argument (at most about 709 before overflow).

    Returns
    -------
    float
        ``I_1(x)``.

    Raises
    ------
    DomainError
        If ``x`` is negative or the value overflows binary64.

    References
    ----------
    .. [1] DLMF-10-BESSEL. NIST DLMF Eq. 10.25.2, https://dlmf.nist.gov/10.25
    """
    value = _bessel_argument(x, "x", positive=False)
    return _unscale(scaled_i(1, value), value, "I_1")


def bessel_k0(x: float) -> float:
    """Modified Bessel function of the second kind and order zero, ``K_0(x)``, x > 0.

    Parameters
    ----------
    x : float
        Positive real argument.

    Returns
    -------
    float
        ``K_0(x)`` (underflows to 0 for very large x).

    Raises
    ------
    DomainError
        If ``x`` is not positive and finite.

    References
    ----------
    .. [1] DLMF-10-BESSEL. NIST DLMF Eqs. 10.31.2, 10.32.9 and 10.40.2,
           https://dlmf.nist.gov/10.31
    """
    value = _bessel_argument(x, "x", positive=True)
    return scaled_k(0, value) * math.exp(-value)


def bessel_k1(x: float) -> float:
    """Modified Bessel function of the second kind and order one, ``K_1(x)``, x > 0.

    Parameters
    ----------
    x : float
        Positive real argument.

    Returns
    -------
    float
        ``K_1(x)`` (underflows to 0 for very large x).

    Raises
    ------
    DomainError
        If ``x`` is not positive and finite.

    References
    ----------
    .. [1] DLMF-10-BESSEL. NIST DLMF Eqs. 10.31.1, 10.32.9 and 10.40.2,
           https://dlmf.nist.gov/10.31
    """
    value = _bessel_argument(x, "x", positive=True)
    return scaled_k(1, value) * math.exp(-value)


def bessel_j(order: int, x: float) -> float:
    """J_order(x) from Bessel's integral DLMF 10.9.2, trapezoidal rule over one period.

    ``J_n(x) = (1/2 pi) int_0^{2 pi} cos(x sin t - n t) dt``; the M-point
    trapezoidal sum of this periodic entire integrand differs from J_n by
    aliased terms J_{n +- pM}(x), which are below 1e-15 once M - n exceeds x by
    a margin of order x^(1/3) (here at least 12 x^(1/3) + 4).
    """
    magnitude = abs(x)
    points = int(magnitude + 12.0 * magnitude ** (1.0 / 3.0) + 32.0) + max(0, order - 28)
    total = 0.0
    for j in range(points):
        angle = 2.0 * math.pi * j / points
        total += math.cos(x * math.sin(angle) - order * angle)
    return total / points


def bessel_jn(order: int, x: float) -> float:
    """Bessel function of the first kind and integer order, ``J_n(x)``.

    Parameters
    ----------
    order : int
        Integer order ``0 <= n <= 10000``.
    x : float
        Real argument with ``|x| <= 1e4``.

    Returns
    -------
    float
        ``J_n(x)`` from Bessel's integral DLMF 10.9.2 by the trapezoidal
        rule; absolute error as for :func:`bessel_j0`. A value far below this
        error, as at ``x`` well below ``n``, has no correct digit.

    References
    ----------
    .. [1] DLMF-10-BESSEL. NIST DLMF Eq. 10.9.2, https://dlmf.nist.gov/10.9
    .. [2] DLMF-3.5-TRAPEZOID. NIST DLMF Sec. 3.5(i), Eq. 3.5.5,
           https://dlmf.nist.gov/3.5
    """
    if isinstance(order, bool) or not isinstance(order, int) or order < 0:
        raise DomainError("order must be a nonnegative integer.", field="order")
    if order > 10000:
        raise DomainError("Orders above 10000 are outside the supported range of J_n.", field="order")
    value = real(x, "x")
    if abs(value) > 1.0e4:
        raise DomainError("|x| above 1e4 is outside the supported range of J_n.", field="x")
    return bessel_j(order, value)


def bessel_j0(x: float) -> float:
    """Bessel function of the first kind and order zero, ``J_0(x)``.

    Parameters
    ----------
    x : float
        Real argument, |x| up to 1e4.

    Returns
    -------
    float
        ``J_0(x)``; absolute error of order 1e-15 up to |x| = 100 and below
        1e-13 at 1e4.

    Raises
    ------
    DomainError
        If ``x`` is not finite or |x| > 1e4.

    Notes
    -----
    Bessel's integral DLMF 10.9.2 evaluated with the trapezoidal rule over a
    full period, which converges exponentially for periodic analytic
    integrands (DLMF 3.5.4) [1]_ [2]_.

    References
    ----------
    .. [1] DLMF-10-BESSEL. NIST DLMF Eq. 10.9.2, https://dlmf.nist.gov/10.9
    .. [2] DLMF-3.5-TRAPEZOID. NIST DLMF Sec. 3.5(i), Eq. 3.5.4,
           https://dlmf.nist.gov/3.5
    """
    value = real(x, "x")
    if abs(value) > 1.0e4:
        raise DomainError("|x| above 1e4 is outside the supported range of J_0.", field="x")
    return bessel_j(0, value)


def bessel_j1(x: float) -> float:
    """Bessel function of the first kind and order one, ``J_1(x)``.

    Parameters
    ----------
    x : float
        Real argument, |x| up to 1e4.

    Returns
    -------
    float
        ``J_1(x)``; absolute error as for :func:`bessel_j0`.

    Raises
    ------
    DomainError
        If ``x`` is not finite or |x| > 1e4.

    Notes
    -----
    As :func:`bessel_j0`, with n = 1 in DLMF 10.9.2 [1]_ [2]_.

    References
    ----------
    .. [1] DLMF-10-BESSEL. NIST DLMF Eq. 10.9.2, https://dlmf.nist.gov/10.9
    .. [2] DLMF-3.5-TRAPEZOID. NIST DLMF Sec. 3.5(i), Eq. 3.5.4,
           https://dlmf.nist.gov/3.5
    """
    value = real(x, "x")
    if abs(value) > 1.0e4:
        raise DomainError("|x| above 1e4 is outside the supported range of J_1.", field="x")
    return bessel_j(1, value)
