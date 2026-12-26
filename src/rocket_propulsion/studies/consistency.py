"""Do the known errors of the parts explain what was measured on the whole?

Each part of a system has an error ``e`` that is known within bounds, from tests of the part alone. The whole is calculated with all errors at zero, and its slopes say how each result moves with each error::

    y_j(e) = y_j (1 + sum_i S_ji e_i),   low_i <= e_i <= high_i

:func:`reach` gives the range of every result over all errors within the bounds. :func:`explain` turns the question around: by which share do the bounds have to be used so that some set of errors gives all measured values within their
tolerances? A share up to one means that the known errors are enough. A larger one means that some bound is too narrow, or that the calculation lacks something. The rows of the proof name the bounds and the measurements that decide it.

This is the consistency measure of data collaboration [1]_, for a linear model, where it has an exact answer (:mod:`rocket_propulsion.core.linear_bounds`). The slopes hold for small errors only. So the errors that come out should go into the full
calculation once more, which shows how good the straight lines were. And a set of errors that explains the measurements need not be the true one.

References
----------
.. [1] FEELEY-2004-CONSISTENCY. R. Feeley, P. Seiler, A. Packard and M. Frenklach, "Consistency of a Reaction Dataset", J. Phys. Chem. A 108, 9573-9583, 2004.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from math import fsum

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.linear_bounds import LinearRow, largest
from rocket_propulsion.core.validation import real

__all__ = ["Explanation", "PartError", "WholeResult", "explain", "reach"]

#: Slopes and bounds are known to a few digits; six are kept, and the rest is exact.
_DIGITS = 6
_SHARE = " share"


@dataclass(frozen=True, slots=True)
class PartError:
    """Relative error of one part, between ``low`` and ``high``; zero must lie between them."""

    name: str
    low: float
    high: float

    def __post_init__(self) -> None:
        for field in ("low", "high"):
            object.__setattr__(self, field, real(getattr(self, field), field))
        if not self.low <= 0.0 <= self.high or self.low == self.high:
            raise DomainError("The bounds of an error enclose zero.", field="low")


@dataclass(frozen=True, slots=True)
class WholeResult:
    """One result of the whole system.

    Attributes
    ----------
    name : str
    computed : float
        With all errors at zero.
    slopes : mapping of str to float
        Relative change of the result over the error of each part.
    measured : float or None
    tolerance : float
        Relative error of the measured value, to be allowed in both directions.
    """

    name: str
    computed: float
    slopes: Mapping[str, float]
    measured: float | None = None
    tolerance: float = 0.0


@dataclass(frozen=True, slots=True)
class Explanation:
    """Answer of :func:`explain`.

    Attributes
    ----------
    share : float or None
        Share of the bounds that has to be used at least, for all parts alike; None if no errors of any size explain the measurements.
    errors : dict of str to float or None
        Errors of the parts that do it.
    decisive : tuple of (str, float)
        The bounds and measurements in the proof, with their weights: without any one of them the share would be smaller.
    """

    share: float | None
    errors: dict[str, float] | None
    decisive: tuple[tuple[str, float], ...]


def _exact(value: float) -> Fraction:
    return Fraction(f"{value:.{_DIGITS - 1}e}")


def _checked(parts: Sequence[PartError], results: Sequence[WholeResult]) -> None:
    known = {part.name for part in parts}
    if len(known) != len(parts) or not parts or not results:
        raise DomainError("Parts with names of their own and results are needed.", field="parts")
    for result in results:
        if real(result.computed, "computed") == 0.0:
            raise DomainError("A result of zero has no relative error.", field="computed")
        if not set(result.slopes) <= known:
            raise DomainError(f"{result.name} depends on a part without bounds.", field="slopes")


def reach(parts: Sequence[PartError], results: Sequence[WholeResult]) -> dict[str, tuple[float, float]]:
    """Smallest and largest value of every result over all errors within the bounds."""
    _checked(parts, results)
    found = {}
    for result in results:
        slopes = [(real(result.slopes.get(part.name, 0.0), "slopes"), part) for part in parts]
        ends = [result.computed * (1.0 + fsum(slope * (part.low if (slope > 0.0) == lower else part.high) for slope, part in slopes)) for lower in (True, False)]
        found[result.name] = (min(ends), max(ends))
    return found


def explain(parts: Sequence[PartError], results: Sequence[WholeResult]) -> Explanation:
    """Smallest share of the bounds with which some errors of the parts give all measured values [1]_.

    Parameters
    ----------
    parts : sequence of PartError
    results : sequence of WholeResult
        Those without a measured value are left out.

    References
    ----------
    .. [1] FEELEY-2004-CONSISTENCY.
    """
    _checked(parts, results)
    rows = [LinearRow({_SHARE: Fraction(-1)}, Fraction(0), "no share below zero")]
    for part in parts:
        rows += [LinearRow({part.name: Fraction(1), _SHARE: -_exact(part.high)}, Fraction(0), f"{part.name} at most {100.0 * part.high:+.4g} %"),
                 LinearRow({part.name: Fraction(-1), _SHARE: _exact(part.low)}, Fraction(0), f"{part.name} at least {100.0 * part.low:+.4g} %")]
    measured = [result for result in results if result.measured is not None]
    if not measured:
        raise DomainError("No result has a measured value.", field="results")
    for result in measured:
        ratio, allowed = real(result.measured, "measured") / result.computed, real(result.tolerance, "tolerance")
        if allowed < 0.0:
            raise DomainError("A tolerance cannot be negative.", field="tolerance")
        slopes = {name: _exact(value) for name, value in result.slopes.items() if value}
        ends = sorted((ratio * (1.0 - allowed) - 1.0, ratio * (1.0 + allowed) - 1.0))
        rows += [LinearRow(slopes, _exact(ends[1]), f"{result.name} not above the measured value"), LinearRow({name: -value for name, value in slopes.items()}, -_exact(ends[0]), f"{result.name} not below the measured value")]
    found = largest(rows, {_SHARE: Fraction(-1)})
    weights = sorted(((rows[index].source, float(times)) for index, times in found.multipliers.items() if times), key=lambda item: -item[1])
    if found.bound is None or found.at is None:
        return Explanation(None, None, tuple(weights))
    at = found.at
    return Explanation(-float(found.bound), {part.name: float(at.get(part.name, Fraction(0))) for part in parts}, tuple(weights))
