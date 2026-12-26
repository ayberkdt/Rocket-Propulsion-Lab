"""The largest value of a sum under linear inequalities, exact and with its proof.

:func:`largest` answers in rational numbers. With the answer come the multipliers that prove it: the rows, each taken so many times, add up to ``goal <= bound``. If no values satisfy all rows, the multipliers add them up to a false
statement, and so name the rows that cannot be true together [1]_. Both are checked by substitution before they are returned, so the simplex method that finds them need not be trusted: a wrong step ends in an error, never in a wrong answer.

The method works on the dual problem ``min b.y`` with ``A'y = c, y >= 0``, and Bland's rule makes it end.

Carried over from YKN, a package of the same author, and adapted. Origin, changes and the check against the original stand in ``verification/borrowed_blocks.json``.

    YKN: BSD 3-Clause, Copyright (c) 2026, ayberkdt. The full notice is in ``notices/YKN.txt``.

References
----------
.. [1] SCHRIJVER-1986. A. Schrijver, "Theory of Linear and Integer Programming", Wiley, 1986, Sections 7.3 and 11 (Farkas' lemma, simplex method).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from .errors import DomainError

__all__ = ["Largest", "LinearRow", "largest"]

_ZERO = Fraction(0)


@dataclass(frozen=True, slots=True)
class LinearRow:
    """``sum(terms[name] * name) <= bound``.

    Attributes
    ----------
    terms : mapping of str to Fraction
    bound : Fraction
    source : str
        What the row says, for the reader of a proof.
    """

    terms: Mapping[str, Fraction]
    bound: Fraction
    source: str = ""


@dataclass(frozen=True, slots=True)
class Largest:
    """Answer of :func:`largest`.

    Attributes
    ----------
    bound : Fraction or None
        Largest value of the goal; None if no values satisfy all rows.
    at : dict of str to Fraction or None
        Values that reach it.
    multipliers : dict of int to Fraction
        How often each row is taken in the proof. Without an answer, the rows add up to ``0 <= negative``.
    """

    bound: Fraction | None
    at: dict[str, Fraction] | None
    multipliers: dict[int, Fraction]


def _pivot(table: list[list[Fraction]], basis: list[int], line: int, column: int) -> None:
    head = table[line]
    scale = head[column]
    head[:] = [value / scale for value in head]
    for k, other in enumerate(table):
        factor = other[column]
        if k != line and factor:
            other[:] = [value - factor * h if h else value for value, h in zip(other, head, strict=True)]
    basis[line] = column


def _minimize(table: list[list[Fraction]], basis: list[int], cost: Sequence[Fraction], columns: int) -> int | None:
    """Pivot to a minimum over the first ``columns``; the column of a ray of descent, or None."""
    while True:
        used, prices = set(basis), [cost[b] for b in basis]
        entering = next((j for j in range(columns) if j not in used and cost[j] < sum((p * row[j] for p, row in zip(prices, table, strict=True) if p and row[j]), _ZERO)), None)
        if entering is None:
            return None
        ratios = [(row[-1] / row[entering], basis[k], k) for k, row in enumerate(table) if row[entering] > 0]
        if not ratios:
            return entering
        _pivot(table, basis, min(ratios)[2], entering)


def _added(rows: Sequence[LinearRow], times: Mapping[int, Fraction]) -> tuple[dict[str, Fraction], Fraction]:
    terms: dict[str, Fraction] = {}
    bound = _ZERO
    for index, factor in times.items():
        if factor < 0:
            raise ArithmeticError("A multiplier is negative.")
        bound += factor * rows[index].bound
        for name, value in rows[index].terms.items():
            terms[name] = terms.get(name, _ZERO) + factor * value
    return {name: value for name, value in terms.items() if value}, bound


def largest(rows: Sequence[LinearRow], goal: Mapping[str, Fraction]) -> Largest:
    """Largest value of ``sum(goal[name] * name)`` over the values that satisfy all rows [1]_.

    Raises
    ------
    DomainError
        With the code ``unbounded`` if the rows do not bound the goal.

    References
    ----------
    .. [1] SCHRIJVER-1986, Sections 7.3 and 11.
    """
    names = sorted({name for row in rows for name in row.terms} | set(goal))
    m, n = len(rows), len(names)
    signs = [-1 if goal.get(name, _ZERO) < 0 else 1 for name in names]
    table = [[sign * row.terms.get(name, _ZERO) for row in rows] + [Fraction(int(k == i)) for k in range(n)] + [sign * goal.get(name, _ZERO)]
             for i, (name, sign) in enumerate(zip(names, signs, strict=True))]
    basis = [m + i for i in range(n)]
    _minimize(table, basis, [_ZERO] * m + [Fraction(1)] * n, m)
    if any(b >= m and row[-1] for b, row in zip(basis, table, strict=True)):
        raise DomainError("The rows do not bound the goal.", code="unbounded", field="rows")
    for line, chosen in enumerate(basis):  # an equation that is left over is a combination of others
        if chosen >= m and (j := next((j for j in range(m) if table[line][j]), None)) is not None:
            _pivot(table, basis, line, j)
    cost = [row.bound for row in rows] + [_ZERO] * n
    down = _minimize(table, basis, cost, m)
    if down is not None:
        times = {b: -row[down] for b, row in zip(basis, table, strict=True) if b < m and row[down]} | {down: Fraction(1)}
        terms, bound = _added(rows, times)
        if terms or bound >= 0:
            raise ArithmeticError("The rows found do not contradict each other.")
        return Largest(None, None, times)
    times = {b: row[-1] for b, row in zip(basis, table, strict=True) if b < m and row[-1]}
    at = {name: signs[i] * sum((cost[b] * row[m + i] for b, row in zip(basis, table, strict=True)), _ZERO) for i, name in enumerate(names)}
    terms, bound = _added(rows, times)
    reached = sum((value * at[name] for name, value in goal.items()), _ZERO)
    if terms != {name: value for name, value in goal.items() if value} or reached != bound or any(sum((value * at[name] for name, value in row.terms.items()), _ZERO) > row.bound for row in rows):
        raise ArithmeticError("The proof of the largest value does not hold.")
    return Largest(bound, at, times)
