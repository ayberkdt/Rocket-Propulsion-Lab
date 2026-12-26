"""Small dense linear systems with a statement of how well they were conditioned.

Every solver of the package that eliminates a dense matrix goes through :func:`factor`. The factors solve for any
right-hand side, for the transposed matrix and for the determinant, and they give two answers that a solution alone
does not contain: :meth:`Factors.condition` estimates how much a relative change of the matrix can be magnified, and
:func:`solve_accurately` removes the rounding of the elimination with exact residuals.

The systems of this package have fewer than about forty unknowns and are written as lists of rows. Large sparse
systems have solvers of their own next to their equations.

References
----------
.. [1] HIGHAM-2002. N. J. Higham, *Accuracy and Stability of Numerical Algorithms*, 2nd ed., SIAM, 2002: elimination
       (ch. 9), iterative refinement (ch. 12), estimate of the 1-norm condition number (ch. 15).
.. [2] GOLUB-VAN-LOAN-2013. G. H. Golub and C. F. Van Loan, *Matrix Computations*, 4th ed., 2013: one-sided Jacobi
       method for singular values.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from math import copysign, fsum, hypot, inf, isfinite, prod, sqrt
from operator import mul, truediv

from .errors import ConvergenceError, DomainError

Matrix = Sequence[Sequence[float]]


def _square(matrix: Matrix) -> list[list[float]]:
    rows = [list(row) for row in matrix]
    if not rows or any(len(row) != len(rows) for row in rows):
        raise DomainError("The matrix must be square and not empty.", field="matrix")
    return rows


@dataclass(frozen=True, slots=True)
class Factors:
    """``P A = L U`` of a square matrix from :func:`factor`.

    Attributes
    ----------
    rows : tuple of list of float
        ``U`` on and above the diagonal, the multipliers of ``L`` below it.
    order : tuple of int
        Row of the original matrix that stands at each place.
    norm : float
        Largest column sum of ``abs(A)``.
    """

    rows: tuple[list[float], ...]
    order: tuple[int, ...]
    norm: float

    def solve(self, rhs: Sequence[float], *, summed: bool = False) -> list[float]:
        """Solution of ``A x = rhs``.

        The operations and their order are those of an elimination with the right-hand side as a further column, so
        the bits are the same. With ``summed`` the terms in front of each unknown are added with one rounding instead
        of one after the other, which the stiff integrator does.
        """
        rows, size = self.rows, len(self.rows)
        if len(rhs) != size:
            raise DomainError("The right-hand side does not fit the matrix.", field="rhs")
        x = [rhs[place] for place in self.order]
        if summed:
            for row in range(1, size):
                # ``map`` ends with the shorter list, the part of ``x`` in front of this row.
                x[row] -= fsum(map(mul, rows[row], x[:row]))
        else:
            for column in range(size):
                head = x[column]
                for row in range(column + 1, size):
                    multiplier = rows[row][column]
                    if multiplier != 0.0:
                        x[row] -= multiplier * head
        for row in range(size - 1, -1, -1):
            line = rows[row]
            x[row] = (x[row] - fsum(map(mul, line[row + 1:], x[row + 1:]))) / line[row]
        return x

    def solve_transposed(self, rhs: Sequence[float]) -> list[float]:
        """Solution of ``A^T x = rhs``."""
        rows, size = self.rows, len(self.rows)
        y = list(rhs)
        for column in range(size):
            y[column] = (y[column] - fsum(rows[k][column] * y[k] for k in range(column))) / rows[column][column]
        for column in range(size - 1, -1, -1):
            y[column] -= fsum(rows[k][column] * y[k] for k in range(column + 1, size))
        x = [0.0] * size
        for place, row in enumerate(self.order):
            x[row] = y[place]
        return x

    def determinant(self) -> float:
        """Determinant of the matrix."""
        sign, seen = 1.0, [False] * len(self.order)
        for start in range(len(self.order)):
            place, length = start, 0
            while not seen[place]:
                seen[place] = True
                place, length = self.order[place], length + 1
            if length and length % 2 == 0:
                sign = -sign
        return sign * prod(row[index] for index, row in enumerate(self.rows))

    def condition(self) -> float:
        """Estimate of the condition number ``|A| |A^-1|`` in the 1-norm.

        Hager's method in Higham's form ([1]_, ch. 15): the norm of the inverse is the maximum of a convex function
        over the unit ball, and the method climbs to a local maximum with a few solutions. The estimate is a lower
        bound, in practice within a factor of three. A relative error ``e`` of the entries can change the solution by
        about ``e`` times this number, and rounding alone by about ``1e-16`` times it.

        References
        ----------
        .. [1] HIGHAM-2002. Accuracy and Stability of Numerical Algorithms, 2nd ed., ch. 15.
        """
        size = len(self.rows)
        x, best, visited = [1.0 / size] * size, 0.0, set()
        for _ in range(6):
            y = self.solve(x)
            found = fsum(map(abs, y))
            if not isfinite(found):
                return inf
            if found <= best:
                break
            best = found
            gradient = self.solve_transposed([copysign(1.0, value) for value in y])
            place = max(range(size), key=lambda k: abs(gradient[k]))
            if place in visited:
                break
            visited.add(place)
            x = [0.0] * size
            x[place] = 1.0
        # A second start against functions that are flat around the first one.
        x = [(-1.0) ** k * (1.0 + k / max(size - 1, 1)) for k in range(size)]
        best = max(best, 2.0 * fsum(map(abs, self.solve(x))) / (3.0 * size))
        return self.norm * best


def factor(matrix: Matrix, *, singular: float = 1e-14, scaled: bool = False) -> Factors | None:
    """Eliminate a square matrix with row interchanges.

    Parameters
    ----------
    matrix : sequence of sequence of float
        Rows of the matrix.
    singular : float
        A pivot up to this share of the largest entry (of its row, if ``scaled``) counts as zero.
    scaled : bool
        Compare candidates for the pivot relative to the largest entry of their row. For systems whose rows have
        different units.

    Returns
    -------
    Factors or None
        None if the matrix is singular in this sense, or has an entry that is not finite. The caller knows what
        that means for its equations and says so.
    """
    rows = _square(matrix)
    size = len(rows)
    norm = max(fsum(map(abs, column)) for column in zip(*rows, strict=True))
    if not isfinite(norm):
        return None
    sizes = [max(map(abs, row)) for row in rows]
    if not scaled:
        sizes = [max(sizes)] * size
    if not all(sizes):
        return None
    order = list(range(size))
    for column in range(size):
        candidates = [abs(row[column]) for row in rows[column:]]
        if scaled:
            candidates = [value / limit for value, limit in zip(candidates, sizes[column:], strict=True)]
        pivot = column + candidates.index(max(candidates))
        if not abs(rows[pivot][column]) > singular * sizes[pivot]:
            return None
        rows[column], rows[pivot] = rows[pivot], rows[column]
        sizes[column], sizes[pivot] = sizes[pivot], sizes[column]
        order[column], order[pivot] = order[pivot], order[column]
        head = rows[column]
        diagonal, tail = head[column], head[column + 1:]
        for row in rows[column + 1:]:
            multiplier = row[column] / diagonal
            row[column] = multiplier
            if multiplier != 0.0:
                row[column + 1:] = [a - multiplier * b for a, b in zip(row[column + 1:], tail, strict=True)]
    return Factors(tuple(rows), tuple(order), norm)


def solve(matrix: Matrix, rhs: Sequence[float], *, singular: float = 1e-14, scaled: bool = False) -> list[float]:
    """Solution of ``A x = rhs``; see :func:`factor` for the options.

    Raises
    ------
    ConvergenceError
        ``singular_matrix`` if the elimination finds no pivot.
    """
    factors = factor(matrix, singular=singular, scaled=scaled)
    if factors is None:
        raise ConvergenceError("The linear system is singular to working precision.", code="singular_matrix")
    return factors.solve(rhs)


def solve_accurately(matrix: Matrix, factors: Factors, rhs: Sequence[float], *, steps: int = 3) -> list[float]:
    """Solution of ``A x = rhs`` with the rounding of the elimination removed.

    Each step computes the residual in rational arithmetic, without any rounding, and solves for the correction
    ([1]_, ch. 12). As long as the condition number stays below about 1e15 the result is the exact solution of the
    stored numbers to the last digits. What the entries themselves are worth is another question.

    References
    ----------
    .. [1] HIGHAM-2002. Accuracy and Stability of Numerical Algorithms, 2nd ed., ch. 12.
    """
    exact = [[Fraction(value) for value in row] for row in matrix]
    target = [Fraction(value) for value in rhs]
    x = factors.solve(rhs)
    for _ in range(steps):
        at = [Fraction(value) for value in x]
        residual = [float(b - sum((a * value for a, value in zip(row, at, strict=True) if a), Fraction(0)))
                    for row, b in zip(exact, target, strict=True)]
        if not any(residual):
            break
        x = [value + change for value, change in zip(x, factors.solve(residual), strict=True)]
    return x


def cholesky(matrix: Matrix, *, smallest: float = 0.0,
             slack: float | None = None) -> tuple[tuple[float, ...], ...] | None:
    """Lower triangle ``L`` with ``L L^T = A`` of a symmetric matrix.

    Parameters
    ----------
    matrix : sequence of sequence of float
        Symmetric matrix; the part above the diagonal is not read.
    smallest : float
        Every pivot must lie above this value.
    slack : float, optional
        Accept a semidefinite matrix instead: a pivot down to ``-slack`` counts as zero, and the rest of its column must
        then vanish within ``slack``. The factor of a singular matrix has zero columns.

    Returns
    -------
    tuple of tuple of float, or None
        None if the matrix is not positive (semi)definite in this sense.
    """
    rows = _square(matrix)
    size = len(rows)
    lower = [[0.0] * size for _ in range(size)]
    for row in range(size):
        for column in range(row + 1):
            rest = rows[row][column] - fsum(lower[row][k] * lower[column][k] for k in range(column))
            if row == column:
                if rest <= smallest if slack is None else rest < -slack:
                    return None
                lower[row][row] = sqrt(max(rest, 0.0))
            elif lower[column][column] > 0.0:
                lower[row][column] = rest / lower[column][column]
            elif slack is None or abs(rest) > slack:
                return None
    return tuple(tuple(row) for row in lower)


def solve_profile(rows: Sequence[Sequence[float]], rhs: Sequence[float]) -> list[float] | None:
    """Solution of ``A x = rhs`` for a sparse symmetric matrix that is positive definite.

    The factors ``L D L^T`` have entries only between the first entry of a row and its diagonal ([1]_, ch. 10), so only
    these are stored and only these are worked on. The order of the unknowns decides how many there are. For a grid it should
    run across the narrow side, and along a branch before the part that the branch is attached to.

    Parameters
    ----------
    rows : sequence of sequence of float
        For every row its entries from the first one that is not zero up to the diagonal.
    rhs : sequence of float

    Returns
    -------
    list of float, or None
        None if a pivot is not positive.

    References
    ----------
    .. [1] HIGHAM-2002. Accuracy and Stability of Numerical Algorithms, 2nd ed., ch. 10.
    """
    lower: list[list[float]] = []
    starts: list[int] = []
    pivots: list[float] = []
    values: list[float] = []
    for index, row in enumerate(rows):
        start = index + 1 - len(row)
        line = list(row[:-1])
        for place in range(1, len(line)):
            begin = starts[start + place]
            # ``map`` ends with the shorter list, the part of this row that is finished.
            if begin > start:
                line[place] -= fsum(map(mul, line[begin - start:place], lower[start + place]))
            else:
                line[place] -= fsum(map(mul, line[:place], lower[start + place][start - begin:]))
        scaled = list(map(truediv, line, pivots[start:]))
        pivot = row[-1] - fsum(map(mul, line, scaled))
        if not pivot > 0.0:
            return None
        starts.append(start)
        pivots.append(pivot)
        lower.append(scaled)
        values.append(rhs[index] - fsum(map(mul, scaled, values[start:])))
    values = list(map(truediv, values, pivots))
    for index in range(len(values) - 1, -1, -1):
        value, start = values[index], starts[index]
        values[start:index] = [a - value * b for a, b in zip(values[start:index], lower[index], strict=True)]
    return values


def solve_tridiagonal(lower: Sequence[float], diagonal: Sequence[float], upper: Sequence[float],
                      rhs: Sequence[float]) -> list[float]:
    """Solution of a tridiagonal system by elimination without interchanges.

    ``lower[i]`` stands left of ``diagonal[i]`` and ``upper[i]`` right of it; the first of ``lower`` and the last of
    ``upper`` are not used. Safe for matrices whose diagonal dominates.
    """
    size = len(diagonal)
    above, values = [0.0] * size, [0.0] * size
    above[0] = upper[0] / diagonal[0] if size > 1 else 0.0
    values[0] = rhs[0] / diagonal[0]
    for index in range(1, size):
        pivot = diagonal[index] - lower[index] * above[index - 1]
        above[index] = upper[index] / pivot if index < size - 1 else 0.0
        values[index] = (rhs[index] - lower[index] * values[index - 1]) / pivot
    for index in range(size - 2, -1, -1):
        values[index] -= above[index] * values[index + 1]
    return values


@dataclass(frozen=True, slots=True)
class SingularValues:
    """Singular values of a matrix with their directions in the space of its columns.

    Attributes
    ----------
    values : tuple of float
        In falling order.
    directions : tuple of tuple of float
        For each value the unit vector of the columns that it belongs to.
    """

    values: tuple[float, ...]
    directions: tuple[tuple[float, ...], ...]

    @property
    def condition(self) -> float:
        """Largest over smallest value; infinite for a rank that is not full."""
        return self.values[0] / self.values[-1] if self.values[-1] > 0.0 else inf


def singular_values(matrix: Matrix, *, sweeps: int = 60) -> SingularValues:
    """Singular values by one-sided Jacobi rotations ([1]_, sect. 8.6).

    Pairs of columns are rotated until all are orthogonal; their lengths are the singular values. The method finds small
    values to high relative accuracy, which is what a test of identifiability needs.

    Parameters
    ----------
    matrix : sequence of sequence of float
        At least as many rows as columns.
    sweeps : int
        Largest number of passes over all pairs.

    Raises
    ------
    ConvergenceError
        If the columns are not orthogonal after the last pass.

    References
    ----------
    .. [1] GOLUB-VAN-LOAN-2013. Matrix Computations, 4th ed., sect. 8.6.
    """
    rows = [list(map(float, row)) for row in matrix]
    if not rows or not rows[0] or len(rows) < len(rows[0]) or any(len(row) != len(rows[0]) for row in rows):
        raise DomainError("Singular values need at least as many rows as columns.", field="matrix")
    count = len(rows[0])
    columns = [[row[k] for row in rows] for k in range(count)]
    basis = [[float(k == n) for k in range(count)] for n in range(count)]
    for _ in range(sweeps):
        largest = 0.0
        for p in range(count - 1):
            for q in range(p + 1, count):
                a = fsum(value * value for value in columns[p])
                b = fsum(value * value for value in columns[q])
                c = fsum(x * y for x, y in zip(columns[p], columns[q], strict=True))
                if c == 0.0:
                    continue
                largest = max(largest, abs(c) / sqrt(a * b) if a * b > 0.0 else 0.0)
                zeta = (b - a) / (2.0 * c)
                tangent = copysign(1.0, zeta) / (abs(zeta) + hypot(1.0, zeta))
                cosine = 1.0 / hypot(1.0, tangent)
                sine = cosine * tangent
                for pair in (columns, basis):
                    first, second = pair[p], pair[q]
                    pair[p] = [cosine * x - sine * y for x, y in zip(first, second, strict=True)]
                    pair[q] = [sine * x + cosine * y for x, y in zip(first, second, strict=True)]
        if largest <= 1e-15 * count:
            break
    else:
        raise ConvergenceError("The Jacobi rotations did not make the columns orthogonal.", code="jacobi_not_converged")
    found = sorted(((sqrt(fsum(value * value for value in column)), tuple(direction))
                    for column, direction in zip(columns, basis, strict=True)), key=lambda item: -item[0])
    return SingularValues(tuple(value for value, _ in found), tuple(direction for _, direction in found))


def scaled_condition(matrix: Matrix) -> float:
    """Condition number after every row and then every column was divided by its largest entry.

    Rows and columns with different units make the plain number large without any harm. This one is what is left.
    """
    rows = _square(matrix)
    rows = [[value / (max(map(abs, row)) or 1.0) for value in row] for row in rows]
    sizes = [max(abs(row[k]) for row in rows) or 1.0 for k in range(len(rows))]
    factors = factor([[value / size for value, size in zip(row, sizes, strict=True)] for row in rows], singular=0.0)
    return inf if factors is None else factors.condition()


def jacobian(function: Callable[[list[float]], Sequence[float]], point: Sequence[float],
             steps: Sequence[float]) -> list[list[float]]:
    """Central differences ``d f_i / d x_k`` with a given step for each input."""
    columns = []
    for index, step in enumerate(steps):
        ends = []
        for sign in (1.0, -1.0):
            moved = list(point)
            moved[index] += sign * step
            ends.append(list(function(moved)))
        columns.append([(high - low) / (2.0 * step) for high, low in zip(*ends, strict=True)])
    return [list(row) for row in zip(*columns, strict=True)]
