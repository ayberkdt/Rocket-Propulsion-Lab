"""Fixed points ``x = G(x)`` with the mixing of Anderson.

Two parts of a calculation that depend on each other are often solved in turn: a boundary layer for a wall, the wall for its heat flux, and
again. Each round takes the error down by about the same factor. Anderson's method [1]_ looks at the residuals ``G(x) - x`` of the last
rounds, finds the combination in which they cancel best, and continues from the same combination of the answers. For a linear ``G`` it is
equivalent to a Krylov method, GMRES [2]_. It needs nothing but the guesses and the answers, so any iteration can use it:

    mixing = Mixing()
    for _ in range(rounds):
        answer = calculate(guess)
        if settled(guess, answer):
            break
        guess = mixing.next(guess, answer)

The answer is a fixed point whichever way it was found, and the test for that stays where it was.

References
----------
.. [1] ANDERSON-1965. D. G. Anderson, "Iterative Procedures for Nonlinear Integral Equations", Journal of the ACM 12, 547-560, 1965.
       https://doi.org/10.1145/321296.321305
.. [2] WALKER-NI-2011. H. F. Walker and P. Ni, "Anderson Acceleration for Fixed-Point Iterations", SIAM Journal on Numerical Analysis 49,
       1715-1735, 2011. https://doi.org/10.1137/10078356X
"""

from __future__ import annotations

from collections.abc import Sequence
from math import fsum
from operator import mul, sub

from .errors import DomainError

__all__ = ["Mixing"]

#: A change of the residual that lies within this share of its size in the span of later ones adds nothing but rounding.
_INDEPENDENT = 1.0e-7


class Mixing:
    """Next guess of a fixed point from the last guesses and their answers.

    Parameters
    ----------
    depth : int, default 3
        Number of earlier rounds that are combined.
    largest_share : float, optional
        Plain step where a share in the combination would exceed this. For iterations that begin far from the fixed point.
    """

    def __init__(self, depth: int = 3, *, largest_share: float | None = None) -> None:
        if depth < 1:
            raise DomainError("At least one earlier round must be combined.", field="depth")
        self.depth, self.largest_share = depth, largest_share
        self._last: tuple[list[float], list[float]] | None = None
        #: Changes of the answers and of the residuals from round to round, the newest first.
        self._changes: list[tuple[list[float], list[float]]] = []

    def next(self, guess: Sequence[float], answer: Sequence[float]) -> list[float]:
        """The guess for the next round.

        Parameters
        ----------
        guess : sequence of float
            What this round began with.
        answer : sequence of float
            ``G(guess)``. The sizes of the unknowns decide how much each counts, so they should be of one kind.
        """
        reached = list(answer)
        residual = list(map(sub, reached, guess))
        if self._last is not None:
            self._changes.insert(0, (list(map(sub, reached, self._last[0])), list(map(sub, residual, self._last[1]))))
            del self._changes[self.depth:]
        self._last = reached, residual
        # Orthogonal directions out of the changes of the residual, the newest first, each with the answers that belong to it.
        directions: list[tuple[list[float], list[float], float]] = []
        for moved, change in self._changes:
            size = fsum(map(mul, change, change))
            for other_moved, other, square in directions:
                share = fsum(map(mul, change, other)) / square
                change = [a - share * b for a, b in zip(change, other, strict=True)]
                moved = [a - share * b for a, b in zip(moved, other_moved, strict=True)]
            square = fsum(map(mul, change, change))
            if square > _INDEPENDENT**2 * size:
                directions.append((moved, change, square))
        mixed = reached
        for moved, change, square in directions:
            share = fsum(map(mul, residual, change)) / square
            if self.largest_share is not None and abs(share) > self.largest_share:
                return reached
            mixed = [a - share * b for a, b in zip(mixed, moved, strict=True)]
        return mixed
