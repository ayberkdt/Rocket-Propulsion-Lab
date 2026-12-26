"""Mixtures of as few species as there are elements, where the iteration for an equilibrium begins.

An equilibrium is one of all mixtures that hold the elements of the reactants. The corners of that set are mixtures of as many species as
there are independent elements. Three questions are answered here:

* Which species can occur at all? Where the elements allow it only in the amount zero, a species has no logarithm of its amount and must
  leave the calculation. With a species of nothing else for every element all others can occur; otherwise every corner is looked at.
* In which corner does the iteration begin? In the one with the least free energy, without the energy of mixing. That is a linear program,
  and the simplex method [1]_ finds it in a few steps. Four elements and 36 species have 59 000 choices of four species, and to look at
  all of them takes half a second for every new mixture ratio.
* What is every species in terms of those of the corner? The balances of :mod:`.gibbs` are written in these coordinates.

Atoms are counted exactly: formulas and amounts are fractions, and the elimination uses whole numbers. The simplex method works with
rounded numbers and only proposes a corner. Whether it is one is decided exactly, and a proposal that fails leads to all corners.

References
----------
.. [1] SCHRIJVER-1986. A. Schrijver, *Theory of Linear and Integer Programming*, Wiley, 1986.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from fractions import Fraction
from functools import cached_property
from itertools import combinations
from math import fsum, lcm, log
from operator import mul

__all__ = ["Basis", "Formulas", "LinearStart", "Mixture", "Mixtures", "independent_elements", "integer_inverse"]


def independent_elements(rows: list[list[Fraction]], columns: int) -> tuple[int, ...]:
    """Exact pivot columns of a small stoichiometric matrix."""
    pivots: list[int] = []
    for column in range(columns):
        index = len(pivots)
        pivot = next((j for j in range(index, len(rows)) if rows[j][column]), None)
        if pivot is None:
            continue
        rows[index], rows[pivot] = rows[pivot], rows[index]
        divisor = rows[index][column]
        rows[index] = [value / divisor for value in rows[index]]
        row = rows[index]
        for j, target in enumerate(rows):
            if j != index and (factor := target[column]):
                rows[j] = [a - factor * b for a, b in zip(target, row, strict=True)]
        pivots.append(column)
        if len(pivots) == len(rows):
            break
    return tuple(pivots)


def integer_inverse(matrix: list[list[int]]) -> tuple[int, list[list[int]]] | None:
    """``(d, N)`` with ``matrix^-1 = N/d`` and ``d > 0``, or None for a singular matrix.

    Bareiss's elimination keeps every intermediate value an integer.
    """
    size = len(matrix)
    rows = [[*row, *(int(i == j) for j in range(size))] for i, row in enumerate(matrix)]
    previous = 1
    for column in range(size):
        pivot = next((k for k in range(column, size) if rows[k][column]), None)
        if pivot is None:
            return None
        rows[column], rows[pivot] = rows[pivot], rows[column]
        row = rows[column]
        lead = row[column]
        for k in range(size):
            if k != column:
                factor = rows[k][column]
                rows[k] = [(lead * a - factor * b) // previous for a, b in zip(rows[k], row, strict=True)]
        previous = lead
    if previous < 0:
        return -previous, [[-value for value in row[size:]] for row in rows]
    return previous, [row[size:] for row in rows]


class Basis:
    """Species with independent formulas, one for each independent element."""

    def __init__(self, indices: tuple[int, ...], denominator: int, numerators: tuple[tuple[int, ...], ...],
                 atoms: tuple[tuple[Fraction, ...], ...]) -> None:
        self.indices = indices
        #: The inverse of the matrix of the formulas is ``numerators / denominator``.
        self.denominator, self.numerators = denominator, numerators
        self._atoms = atoms

    @cached_property
    def coordinates(self) -> tuple[tuple[float, ...], ...]:
        """Every species as a sum of those of the basis. Only a basis that is used asks for this."""
        return tuple(tuple(float(sum(a * b for a, b in zip(row, column, strict=True)) / self.denominator) for row in self.numerators)
                     for column in self._atoms)


class Formulas:
    """Atoms of every element in every species, and what follows from them alone.

    Parameters
    ----------
    columns : tuple of tuple of Fraction
        For every species the atoms of all elements.
    """

    def __init__(self, columns: tuple[tuple[Fraction, ...], ...]) -> None:
        self.columns = columns
        #: Elements whose balances are independent of each other.
        self.independent = independent_elements([list(column) for column in columns], len(columns[0]))
        self._atoms = tuple(tuple(column[i] for i in self.independent) for column in columns)
        # A species in multiples of its smallest whole-numbered formula, so that the elimination uses whole numbers.
        self._scales = [lcm(*(value.denominator for value in column)) for column in self._atoms]
        self._whole = [[int(value * scale) for value in column] for column, scale in zip(self._atoms, self._scales, strict=True)]
        self._bases: dict[tuple[int, ...], Basis | None] = {}

    def basis(self, indices: tuple[int, ...]) -> Basis | None:
        """The basis of some species, or None if their formulas depend on each other."""
        if indices not in self._bases:
            inverse = integer_inverse([[self._whole[index][i] for index in indices] for i in range(len(indices))])
            self._bases[indices] = None if inverse is None else Basis(
                indices, inverse[0], tuple(tuple(self._scales[index] * value for value in row) for index, row in zip(indices, inverse[1], strict=True)),
                self._atoms)
        return self._bases[indices]

    @cached_property
    def bases(self) -> tuple[Basis, ...]:
        """All of them, in the order of their species."""
        found = map(self.basis, combinations(range(len(self.columns)), len(self.independent)))
        return tuple(basis for basis in found if basis is not None)

    @cached_property
    def pure(self) -> tuple[int, ...] | None:
        """For every element a species that has no other. None if an element has none.

        With one for each, every species can occur in a mixture that holds all elements: take a little of it, and what is left of the
        elements is made of the pure ones.
        """
        found = []
        for element in range(len(self.columns[0])):
            place = next((k for k, column in enumerate(self.columns) if column[element] > 0 and sum(map(bool, column)) == 1), None)
            if place is None:
                return None
            found.append(place)
        return tuple(found)


class Mixture:
    """Amounts of the species of a basis; some may be zero."""

    def __init__(self, basis: Basis, amounts: tuple[Fraction, ...]) -> None:
        self.basis = basis
        self.amounts = tuple(map(float, amounts))
        self.log_amounts = tuple(log(amount) if amount > 0 else None for amount in self.amounts)
        #: Species with an amount above zero.
        self.present = tuple(index for index, amount in zip(basis.indices, amounts, strict=True) if amount)
        occupied = [(index, amount, logarithm) for index, amount, logarithm in zip(basis.indices, self.amounts, self.log_amounts, strict=True)
                    if logarithm is not None]
        self._places, self._moles = [index for index, _, _ in occupied], [amount for _, amount, _ in occupied]
        # What the free energy has besides the potentials of the species.
        offset = log(fsum(self.amounts))
        self._at_pressure = fsum(amount * (logarithm - offset) for _, amount, logarithm in occupied)
        self._at_volume = fsum(amount * (logarithm - 1.0) for _, amount, logarithm in occupied)

    def energy(self, base: Sequence[float], at_pressure: bool) -> float:
        """Free energy over ``R T``. ``base`` holds the negative potentials of the species at the assigned pressure or volume."""
        return (self._at_pressure if at_pressure else self._at_volume) - fsum(map(mul, self._moles, [base[place] for place in self._places]))


class Mixtures:
    """Mixtures of some species that hold an inventory of the elements."""

    def __init__(self, formulas: Formulas, inventory: tuple[Fraction, ...]) -> None:
        self.formulas, self.inventory = formulas, inventory
        self._scale = lcm(*(inventory[i].denominator for i in formulas.independent))
        self._whole = [int(inventory[i] * self._scale) for i in formulas.independent]
        self._known: dict[tuple[int, ...], Mixture | None] = {}

    def of(self, basis: Basis) -> Mixture | None:
        """The mixture of the species of a basis, or None if it would need negative amounts."""
        if basis.indices not in self._known:
            self._known[basis.indices] = self._mixed(basis)
        return self._known[basis.indices]

    def _mixed(self, basis: Basis) -> Mixture | None:
        parts = []
        for row in basis.numerators:
            part = sum(map(mul, self._whole, row))
            if part < 0:
                return None
            parts.append(part)
        amounts = tuple(Fraction(part, basis.denominator * self._scale) for part in parts)
        columns, independent = self.formulas.columns, self.formulas.independent
        if any(sum(columns[index][element] * amount for index, amount in zip(basis.indices, amounts, strict=True)) != target
               for element, target in enumerate(self.inventory) if element not in independent):
            return None
        return Mixture(basis, amounts)

    @cached_property
    def corners(self) -> tuple[Mixture, ...]:
        """Every mixture of as few species as possible."""
        return tuple(mixture for basis in self.formulas.bases if (mixture := self.of(basis)) is not None)

    @cached_property
    def possible(self) -> tuple[int, ...]:
        """Species that occur in a mixture. None at all if the inventory cannot be made of the species."""
        if self.formulas.pure is not None:
            return tuple(range(len(self.formulas.columns)))
        return tuple(sorted({index for mixture in self.corners for index in mixture.present}))

    @cached_property
    def _tableau(self) -> list[list[float]] | None:
        """Balance of every element, solved for its pure species."""
        pure, columns = self.formulas.pure, self.formulas.columns
        if pure is None:
            return None
        return [[float(value) for value in (*(column[element] / columns[place][element] for column in columns), self.inventory[element] / columns[place][element])]
                for element, place in enumerate(pure)]

    def linear_start(self) -> LinearStart | None:
        """A simplex method that begins with the pure elements, if there are such species."""
        return None if self._tableau is None or self.formulas.pure is None else LinearStart(self._tableau, self.formulas.pure)

    def starts(self, base: Sequence[float], at_pressure: bool, linear: LinearStart | None) -> Iterator[Mixture]:
        """Mixtures to begin with, the most promising first. The first is nearly always enough."""
        first = None
        if linear is not None:
            places = linear.solve([-value if at_pressure else -value - 1.0 for value in base])
            basis = None if places is None else self.formulas.basis(places)
            if basis is not None and (first := self.of(basis)) is not None:
                yield first
        energies = [mixture.energy(base, at_pressure) for mixture in self.corners]
        if first is None:
            first = self.corners[energies.index(min(energies))]
            yield first
        for place in sorted(range(len(energies)), key=energies.__getitem__):
            if self.corners[place] is not first:
                yield self.corners[place]


class LinearStart:
    """The simplex method for the corner of least energy without the energy of mixing.

    Parameters
    ----------
    tableau : list of list of float
        One row for each balance: the species in terms of the basis, and at the end the amount.
    basis : tuple of int
        Species that the rows are solved for.
    """

    def __init__(self, tableau: list[list[float]], basis: tuple[int, ...]) -> None:
        self._rows, self._basis = list(tableau), list(basis)

    def solve(self, costs: Sequence[float]) -> tuple[int, ...] | None:
        """Species of the corner for an energy of every species. Each solution begins with the last one. None if the steps do not end."""
        reduced = [*costs, 0.0]
        for row, place in zip(self._rows, self._basis, strict=True):
            price = costs[place]
            reduced = [a - price * b for a, b in zip(reduced, row, strict=True)]
        limit = -1.0e-9 * max(map(abs, costs))
        for step in range(200):
            prices = reduced[:-1]
            lowest = min(prices)
            if lowest >= limit:
                return tuple(sorted(self._basis))
            # The steepest price at first. Later the first of all prices below zero, which cannot go round in a circle.
            entering = prices.index(lowest) if step < 40 else next(k for k, value in enumerate(prices) if value < limit)
            ratios = [(row[-1] / row[entering], place, k)
                      for k, (row, place) in enumerate(zip(self._rows, self._basis, strict=True)) if row[entering] > 1.0e-9]
            if not ratios:
                return None
            leaving = min(ratios)[2]
            pivot = self._rows[leaving][entering]
            head = [value / pivot for value in self._rows[leaving]]
            self._rows = [head if k == leaving else [a - row[entering] * b for a, b in zip(row, head, strict=True)]
                          for k, row in enumerate(self._rows)]
            price = reduced[entering]
            reduced = [a - price * b for a, b in zip(reduced, head, strict=True)]
            self._basis[leaving] = entering
        return None
