"""Shared input checks and stated-term records of the steady design chain.

Every design relation takes its inputs without defaults. A value outside the
domain of the relation is refused with :class:`DomainError` naming the field;
nothing is clamped. Ledger terms carry an explicit status so that a term that
is not known stays unknown instead of becoming zero.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import fsum
from typing import Literal

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.validation import real, text

TermStatus = Literal["resolved", "not_applicable", "unresolved"]
"""Admissible :attr:`StatedTerm.status` values."""

TERM_STATUSES: tuple[TermStatus, ...] = ("resolved", "not_applicable", "unresolved")


def positive(value: object, field: str) -> float:
    """Return ``value`` as a finite float above zero, or refuse it.

    Parameters
    ----------
    value : object
        Candidate real number.
    field : str
        Field name carried by the error.

    Returns
    -------
    float
        The normalized value.

    Raises
    ------
    DomainError
        If the value is not a finite real number above zero.
    """

    number = real(value, field)
    if number <= 0.0:
        raise DomainError(f"{field} must be above zero.", field=field)
    return number


def nonnegative(value: object, field: str) -> float:
    """Return ``value`` as a finite float at or above zero, or refuse it.

    Parameters
    ----------
    value : object
        Candidate real number.
    field : str
        Field name carried by the error.

    Returns
    -------
    float
        The normalized value; ``-0.0`` is returned as ``0.0``.

    Raises
    ------
    DomainError
        If the value is not a finite real number at or above zero.
    """

    number = real(value, field)
    if number < 0.0:
        raise DomainError(f"{field} must be at or above zero.", field=field)
    return number + 0.0


@dataclass(frozen=True, slots=True)
class StatedTerm:
    """One ledger line whose value is stated, declared absent or unknown.

    Attributes
    ----------
    key : str
        Stable identifier of the term within its ledger.
    status : {"resolved", "not_applicable", "unresolved"}
        ``resolved`` carries a value; ``not_applicable`` is a declaration that
        the term does not exist for this design and adds zero;
        ``unresolved`` means the term exists but is not known. An unresolved
        term is never replaced by zero.
    value : float or None
        Finite value at or above zero, present exactly when ``resolved``. Its
        unit is that of the ledger it enters (kg in a propellant budget, Pa in
        a pressure closure).
    reason : str
        Why a term is absent or unknown; required unless ``resolved``.

    Raises
    ------
    InputError
        If the status is unknown, a value is present without ``resolved`` or
        missing with it, or a non-resolved term gives no reason.
    DomainError
        If a resolved value is not finite or below zero.
    """

    key: str
    status: TermStatus
    value: float | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "key", text(self.key, "key").strip())
        if self.status not in TERM_STATUSES:
            raise InputError(
                f"Term {self.key!r}: status must be one of {', '.join(TERM_STATUSES)}.",
                field="status")
        if (self.value is not None) != (self.status == "resolved"):
            raise InputError(
                f"Term {self.key!r}: a value is given exactly when the term is resolved.",
                field="value")
        if self.value is not None:
            object.__setattr__(self, "value", nonnegative(self.value, f"{self.key}.value"))
        if not isinstance(self.reason, str):
            raise InputError(f"Term {self.key!r}: the reason must be text.", field="reason")
        if self.status != "resolved" and not self.reason.strip():
            raise InputError(
                f"Term {self.key!r}: an absent or unknown term must say why.", field="reason")

    @property
    def contribution(self) -> float:
        """Value this term adds to a sum of known terms: its value, else zero."""
        return self.value if self.value is not None else 0.0


def unique_keys(terms: tuple[StatedTerm, ...], field: str) -> None:
    """Refuse a ledger in which two terms share a key.

    Parameters
    ----------
    terms : tuple of StatedTerm
        Ledger lines.
    field : str
        Field name carried by the error.

    Raises
    ------
    InputError
        If a key repeats.
    """

    seen: set[str] = set()
    for term in terms:
        if term.key in seen:
            raise InputError(f"Duplicate ledger term {term.key!r}.", code="duplicate_term",
                             field=field)
        seen.add(term.key)


def known_sum(terms: tuple[StatedTerm, ...]) -> float:
    """Return the correctly rounded sum of the resolved terms' values."""
    return fsum(term.contribution for term in terms)


def as_terms(value: object, field: str) -> tuple[StatedTerm, ...]:
    """Return a tuple of :class:`StatedTerm` records, refusing anything else.

    Parameters
    ----------
    value : object
        A list or tuple of :class:`StatedTerm`.
    field : str
        Field name carried by the error.

    Returns
    -------
    tuple of StatedTerm

    Raises
    ------
    InputError
        If ``value`` is not a list or tuple of :class:`StatedTerm`.
    """

    if not isinstance(value, (list, tuple)) or not all(isinstance(t, StatedTerm) for t in value):
        raise InputError(f"{field} must be a list of stated terms.", field=field)
    return tuple(value)
