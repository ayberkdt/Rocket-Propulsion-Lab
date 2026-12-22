"""Input checks shared by the injection modules."""

from __future__ import annotations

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


def at_most(value: object, field: str, maximum: float) -> float:
    """Return ``value`` in ``(0, maximum]``, or refuse it."""
    number = positive(value, field)
    if number > maximum:
        raise DomainError(f"{field} must be at most {maximum:g}.", field=field)
    return number


def counting(value: object, field: str, minimum: int, maximum: int) -> int:
    """Return an exact integer in ``[minimum, maximum]``, or refuse it."""
    number = integer(value, field)
    if not minimum <= number <= maximum:
        raise DomainError(f"{field} must be an integer from {minimum} to {maximum}.", field=field)
    return number
