"""When two results count as equal.

A stored number and the same number computed on another machine rarely agree in
every bit. Processors, mathematical libraries and Python versions round
differently, and from version 3.12 on the builtin ``sum`` adds floating-point
numbers in another way. Four classes say how much two results may differ:

``bitwise``
    The same bits. For exact arithmetic, digests of inputs and repeated runs on
    one platform and Python version.
``rounding``
    A relative difference up to ``ROUNDING_LIMIT``. For closed-form results
    across platforms and versions.
``tolerance``
    A relative difference up to ten times the tolerance of the solver, which has
    to be stated. For iterative and adaptive solvers.
``physical``
    A relative difference up to a stated fraction. For a deliberate
    approximation, which needs a new model revision.

Sums of floating-point numbers use :func:`math.fsum`, which is correctly rounded
and therefore the same everywhere. ``docs/NUMERICAL_POLICY.md`` has the rules.
"""

from __future__ import annotations

import struct
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import inf, isfinite, isnan
from typing import Literal

from .errors import InputError

__all__ = ["ROUNDING_LIMIT", "TOLERANCE_FACTOR", "Difference", "EqualityClass", "differences", "same"]

EqualityClass = Literal["bitwise", "rounding", "tolerance", "physical"]
ROUNDING_LIMIT = 1.0e-12
TOLERANCE_FACTOR = 10.0


@dataclass(frozen=True, slots=True)
class Difference:
    """One place where two results differ by more than their class allows.

    Attributes
    ----------
    path : str
        Keys and indices that lead to the value, joined by ``/``.
    first, second : object
        The two values, or a note about their type or length.
    relative : float
        Magnitude of the difference over the larger magnitude; infinite where
        it is no matter of size.
    """

    path: str
    first: object
    second: object
    relative: float


def differences(first: object, second: object, kind: EqualityClass, *, tolerance: float | None = None,
                floor: float = 0.0, columns: bool = False) -> tuple[Difference, ...]:
    """Every place where two results differ by more than their class allows.

    Parameters
    ----------
    first, second : object
        Numbers, text, None, or mappings and sequences of them, nested at will.
    kind : {"bitwise", "rounding", "tolerance", "physical"}
    tolerance : float, optional
        Relative tolerance of the solver for ``tolerance``, accepted fraction
        for ``physical``; not used by the other two.
    floor : float, default 0
        Magnitude below which the size of a number has no meaning, such as the
        residual of a solver. Differences are taken relative to at least this
        value.
    columns : bool, default False
        Take a difference relative to the largest number that has the same place
        in any item of a list, that is, in the column of a table. A value near
        zero is only as accurate as the others from the same formula.

    Returns
    -------
    tuple of Difference
        Empty when the results count as equal.

    Raises
    ------
    InputError
        For an unknown class, a missing tolerance or a negative floor.
    """
    if kind not in ("bitwise", "rounding", "tolerance", "physical"):
        raise InputError("kind must be bitwise, rounding, tolerance or physical.", field="kind")
    limit = {"bitwise": 0.0, "rounding": ROUNDING_LIMIT}.get(kind)
    if limit is None:
        if tolerance is None or not isfinite(tolerance) or tolerance <= 0.0:
            raise InputError(f"The class {kind} needs a positive tolerance.", field="tolerance")
        limit = TOLERANCE_FACTOR * tolerance if kind == "tolerance" else tolerance
    if not isfinite(floor) or floor < 0.0:
        raise InputError("floor must be finite and not negative.", field="floor")
    found: list[Difference] = []
    sizes: dict[str, float] = {}
    if columns:
        _measure(first, "", sizes)
        _measure(second, "", sizes)
    _compare(first, second, "", "", limit, floor, sizes, found)
    return tuple(found)


def same(first: object, second: object, kind: EqualityClass, *, tolerance: float | None = None,
         floor: float = 0.0, columns: bool = False) -> bool:
    """Whether two results count as equal; the parameters are those of :func:`differences`."""
    return not differences(first, second, kind, tolerance=tolerance, floor=floor, columns=columns)


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _measure(part: object, column: str, sizes: dict[str, float]) -> None:
    """Largest finite magnitude in every column, whose name has ``*`` for a place in a list."""
    if isinstance(part, Mapping):
        for key, value in part.items():
            _measure(value, f"{column}/{key}", sizes)
    elif _is_sequence(part):
        assert isinstance(part, Sequence)
        for value in part:
            _measure(value, f"{column}/*", sizes)
    elif _is_number(part) and isfinite(part):  # type: ignore[arg-type]
        sizes[column] = max(sizes.get(column, 0.0), abs(part))  # type: ignore[arg-type]


def _compare(first: object, second: object, path: str, column: str, limit: float, floor: float, sizes: Mapping[str, float],
             found: list[Difference]) -> None:
    if isinstance(first, Mapping) and isinstance(second, Mapping):
        for key in sorted(first.keys() | second.keys(), key=str):
            place = f"{path}/{key}"
            if key in first and key in second:
                _compare(first[key], second[key], place, f"{column}/{key}", limit, floor, sizes, found)
            else:
                found.append(Difference(place, "present" if key in first else "absent",
                                        "present" if key in second else "absent", inf))
    elif _is_sequence(first) and _is_sequence(second):
        assert isinstance(first, Sequence) and isinstance(second, Sequence)
        if len(first) != len(second):
            found.append(Difference(path, f"{len(first)} items", f"{len(second)} items", inf))
        for index, (one, two) in enumerate(zip(first, second)):
            _compare(one, two, f"{path}/{index}", f"{column}/*", limit, floor, sizes, found)
    elif _is_number(first) and _is_number(second):
        size = _relative(first, second, limit, max(floor, sizes.get(column, 0.0)))  # type: ignore[arg-type]
        if size > limit:
            found.append(Difference(path, first, second, size))
    elif type(first) is not type(second) or first != second:
        found.append(Difference(path, first, second, inf))


def _is_sequence(value: object) -> bool:
    return isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray))


def _relative(first: float, second: float, limit: float, floor: float) -> float:
    """Relative difference of two numbers; with a limit of zero any other bit pattern is infinite."""
    if limit == 0.0:
        if type(first) is type(second) and (
                first == second if isinstance(first, int) else struct.pack("<d", first) == struct.pack("<d", second)):
            return 0.0
        return inf
    if first == second or (isnan(first) and isnan(second)):
        return 0.0
    if not (isfinite(first) and isfinite(second)):
        return inf
    return abs(first - second) / max(abs(first), abs(second), floor)
