"""Input checks shared by the acoustics modules."""

from __future__ import annotations

from cmath import isfinite

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.validation import integer, real


def positive(value: object, field: str) -> float:
    """Return ``value`` as a finite float above zero, or refuse it."""
    number = real(value, field)
    if number <= 0.0:
        raise DomainError(f"{field} must be above zero.", field=field)
    return number


def nonnegative(value: object, field: str) -> float:
    """Return ``value`` as a finite float at or above zero, or refuse it."""
    number = real(value, field)
    if number < 0.0:
        raise DomainError(f"{field} must be at or above zero.", field=field)
    return number + 0.0


def counting(value: object, field: str, minimum: int, maximum: int) -> int:
    """Return an exact integer in ``[minimum, maximum]``, or refuse it."""
    number = integer(value, field)
    if not minimum <= number <= maximum:
        raise DomainError(f"{field} must be an integer from {minimum} to {maximum}.", field=field)
    return number


def finite_complex(value: object, field: str) -> complex:
    """Return ``value`` as a finite complex number, or refuse it."""
    if isinstance(value, bool) or not isinstance(value, (int, float, complex)):
        raise DomainError(f"{field} must be a complex number.", field=field)
    number = complex(value)
    if not isfinite(number):
        raise DomainError(f"{field} must be finite.", field=field)
    return number


def laplace(value: object, field: str = "s") -> complex:
    """Return a finite, nonzero complex Laplace variable ``s = alpha + i omega`` in 1/s."""
    number = finite_complex(value, field)
    if number == 0:
        raise DomainError(f"{field} must not be zero.", field=field)
    return number
