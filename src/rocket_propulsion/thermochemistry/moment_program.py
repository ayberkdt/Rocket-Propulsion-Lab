"""The balances of an equilibrium written out as straight lines of Python.

:class:`.gibbs._MomentSystem` balances the moles in logarithms: for every coordinate of a stoichiometric basis, the logarithm of what the
species add minus the logarithm of what they take. Which species stand on which side, and with which number of atoms, is the same through
all steps of an iteration and for every mixture of the same species. Written out once, a balance and its derivatives take a fourth of the
time of the loops, for a price of a few milliseconds. A basis is therefore written out when it has been used :data:`WORTHWHILE` times.

The lines do what the loops do. Sums are rounded once (:func:`math.fsum`), so leaving out terms of zero changes no bit, and
``tests/test_moment_program.py`` compares both. Only numbers go into the text, by :func:`repr`, and no name of a species does.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import lru_cache
from math import exp, fsum, log
from typing import Any

__all__ = ["WORTHWHILE", "Balance", "Weigh", "program"]

#: Evaluations of a basis after which it is written out. Below that the loops are done sooner than the compiler.
WORTHWHILE = 40

#: Atoms of every species in the coordinates of a basis.
Columns = tuple[tuple[float, ...], ...]
#: From the logarithms of the amounts of all species, those of the basis and that of the total, if it is an unknown: the residuals, their
#: derivatives with respect to the coordinates, and those with respect to the logarithms of the amounts.
Balance = Callable[[Sequence[float], Sequence[float | None], float | None],
                   tuple[tuple[float, ...], tuple[tuple[float, ...], ...], tuple[tuple[float, ...], ...]]]
#: Logarithms of the amounts from the potentials of the species and the coordinates.
Weigh = Callable[[Sequence[float], Sequence[float]], tuple[float, ...]]


def _times(name: str, factor: float) -> str:
    return name if factor == 1.0 else f"-{name}" if factor == -1.0 else f"{name}*{factor!r}"


def _tuple(items: Sequence[str]) -> str:
    return f"({', '.join(items)},)" if items else "()"


def _side(lines: list[str], terms: Sequence[tuple[str, str]], total: str, sign: str = "") -> None:
    """Logarithm of a sum of exponentials, and the share of each. ``terms`` holds the exponent and the name of its share."""
    if len(terms) == 1:
        lines += [f"{total} = {terms[0][0]} + 0.0", f"{terms[0][1]} = {sign}1.0"]
        return
    names = [f"t{k}" for k in range(len(terms))]
    lines += [f"{name} = {text}" for name, (text, _) in zip(names, terms, strict=True)]
    lines.append(f"m = max({', '.join(names)})")
    lines += [f"{name} = exp({name} - m)" for name in names]
    lines.append(f"s = fsum({_tuple(names)})")
    lines += [f"{share} = {sign}{name}/s" for name, (_, share) in zip(names, terms, strict=True)]
    lines.append(f"{total} = m + log(s)")


@lru_cache(maxsize=256)
def program(columns: Columns, occupied: tuple[bool, ...], at_pressure: bool) -> tuple[Balance, Weigh]:
    """Write out the balances of one basis.

    Parameters
    ----------
    columns : tuple of tuple of float
        Coordinates of every species in the basis.
    occupied : tuple of bool
        Whether the mixture holds an amount of each species of the basis.
    at_pressure : bool
        Whether the total amount is an unknown.
    """
    species, size = range(len(columns)), range(len(occupied))
    lines = [f"{_tuple([f'w{j}' for j in species])} = w", f"{_tuple([f'n{i}' for i in size])} = n"]
    residuals, matrix, coefficients = [], [], []
    for i in size:
        for sign, name in ((1.0, "p"), (-1.0, "q")):
            terms = [(f"w{j}" if sign * columns[j][i] == 1.0 else f"{log(sign * columns[j][i])!r} + w{j}", f"c{i}_{j}")
                     for j in species if sign * columns[j][i] > 0.0]
            if sign < 0.0 and occupied[i]:
                terms.append((f"n{i}", "_"))
            _side(lines, terms, name, "0.0 - " if sign < 0.0 else "")
        residuals.append(f"r{i}")
        lines.append(f"r{i} = p - q")
        shares = {j: f"c{i}_{j}" for j in species if columns[j][i]}
        coefficients.append(_tuple([shares.get(j, "0.0") for j in species]))
        row = [_sum([_times(share, columns[j][k]) for j, share in shares.items() if columns[j][k]]) for k in size]
        matrix.append(_tuple([*row, _sum(list(shares.values()))] if at_pressure else row))
    if at_pressure:
        _side(lines, [(f"w{j}", f"g{j}") for j in species], "p")
        residuals.append("p - total")
        coefficients.append(_tuple([f"g{j}" for j in species]))
        matrix.append(_tuple([*(_sum([_times(f"g{j}", columns[j][k]) for j in species if columns[j][k]]) for k in size), "0.0"]))
    lines.append(f"return {_tuple(residuals)}, {_tuple(matrix)}, {_tuple(coefficients)}")
    text = "def balance(w, n, total):\n" + "".join(f"    {line}\n" for line in lines)
    unknowns = [f"x{i}" for i in size] + (["o"] if at_pressure else [])
    amounts = [f"fsum({_tuple([f'b{j}', *(['o'] if at_pressure else []), *(_times(f'x{i}', columns[j][i]) for i in size if columns[j][i])])})"
               for j in species]
    text += (f"def weigh(b, x):\n    {_tuple([f'b{j}' for j in species])} = b\n    {_tuple(unknowns)} = x\n    return {_tuple(amounts)}\n")
    names: dict[str, Any] = {"exp": exp, "fsum": fsum, "log": log, "max": max}
    exec(compile(text, "<balances>", "exec"), names)  # noqa: S102 - the text holds names of this function and numbers
    return names["balance"], names["weigh"]


def _sum(terms: Sequence[str]) -> str:
    return f"fsum({_tuple(terms)})" if terms else "0.0"
