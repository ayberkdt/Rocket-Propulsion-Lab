"""Dense linear algebra of the core against rational arithmetic and against NumPy."""

from __future__ import annotations

import random
import unittest
from fractions import Fraction
from math import fsum, inf, sqrt

from rocket_propulsion.core import linalg
from rocket_propulsion.core.errors import ConvergenceError, DomainError


def exact_solution(matrix, rhs):
    """Gauss-Jordan elimination without rounding."""
    size = len(rhs)
    rows = [[Fraction(value) for value in row] + [Fraction(b)] for row, b in zip(matrix, rhs, strict=True)]
    for column in range(size):
        pivot = next(k for k in range(column, size) if rows[k][column])
        rows[column], rows[pivot] = rows[pivot], rows[column]
        head = [value / rows[column][column] for value in rows[column]]
        rows[column] = head
        for k in range(size):
            if k != column and rows[k][column]:
                factor = rows[k][column]
                rows[k] = [a - factor * b for a, b in zip(rows[k], head, strict=True)]
    return [row[size] for row in rows]


def exact_condition(matrix):
    size = len(matrix)
    columns = [exact_solution(matrix, [float(k == n) for k in range(size)]) for n in range(size)]
    norm = max(sum(abs(Fraction(row[k])) for row in matrix) for k in range(size))
    return float(norm * max(sum(map(abs, column)) for column in columns))


def random_matrix(rng, size, spread=0.0):
    return [[rng.gauss(0.0, 1.0) * 10.0 ** rng.uniform(-spread, spread) for _ in range(size)] for _ in range(size)]


def hilbert(size):
    return [[1.0 / (i + j + 1) for j in range(size)] for i in range(size)]


class Elimination(unittest.TestCase):
    def test_random_systems(self):
        rng = random.Random(1)
        for size in (1, 2, 3, 5, 8, 13):
            for scaled in (False, True):
                matrix = random_matrix(rng, size)
                rhs = [rng.gauss(0.0, 1.0) for _ in range(size)]
                expected = exact_solution(matrix, rhs)
                condition = exact_condition(matrix)
                for found, value in zip(linalg.solve(matrix, rhs, scaled=scaled), expected, strict=True):
                    self.assertAlmostEqual(found, float(value), delta=1e-15 * size * condition * max(map(abs, map(float, expected))))

    def test_the_bits_are_those_of_an_elimination_with_the_right_hand_side(self):
        """The solvers that this module replaced worked on the matrix with the right-hand side as a further column."""
        rng = random.Random(2)
        for _ in range(60):
            size = rng.randint(1, 9)
            matrix, rhs = random_matrix(rng, size, 1.0), [rng.gauss(0.0, 1.0) for _ in range(size)]
            rows = [row[:] + [b] for row, b in zip(matrix, rhs, strict=True)]
            for column in range(size):
                pivot = max(range(column, size), key=lambda k, column=column: abs(rows[k][column]))
                rows[column], rows[pivot] = rows[pivot], rows[column]
                for row in range(column + 1, size):
                    factor = rows[row][column] / rows[column][column]
                    if factor:
                        for k in range(column, size + 1):
                            rows[row][k] -= factor * rows[column][k]
            x = [0.0] * size
            for row in range(size - 1, -1, -1):
                x[row] = (rows[row][size] - fsum(rows[row][k] * x[k] for k in range(row + 1, size))) / rows[row][row]
            self.assertEqual(linalg.solve(matrix, rhs), x)

    def test_one_factorisation_serves_both_sides_and_the_determinant(self):
        rng = random.Random(3)
        for size in (1, 2, 4, 7):
            matrix = random_matrix(rng, size)
            factors = linalg.factor(matrix)
            transposed = [list(column) for column in zip(*matrix, strict=True)]
            rhs = [rng.gauss(0.0, 1.0) for _ in range(size)]
            for found, value in zip(factors.solve_transposed(rhs), exact_solution(transposed, rhs), strict=True):
                self.assertAlmostEqual(found, float(value), delta=1e-10 * max(1.0, abs(float(value))))
            # Product of the solutions for unit vectors: det(A) det(A^-1) = 1.
            inverse = [linalg.solve(matrix, [float(k == n) for k in range(size)]) for n in range(size)]
            self.assertAlmostEqual(factors.determinant() * linalg.factor(inverse).determinant(), 1.0, places=9)

    def test_signs_of_determinants(self):
        self.assertEqual(linalg.factor([[0.0, 1.0], [1.0, 0.0]]).determinant(), -1.0)
        self.assertEqual(linalg.factor([[0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.0, 0.0]]).determinant(), 1.0)

    def test_singular_and_infinite_matrices_have_no_factors(self):
        self.assertIsNone(linalg.factor([[1.0, 2.0], [2.0, 4.0]]))
        self.assertIsNone(linalg.factor([[0.0]]))
        self.assertIsNone(linalg.factor([[1.0, inf], [0.0, 1.0]]))
        with self.assertRaises(ConvergenceError) as caught:
            linalg.solve([[1.0, 2.0], [2.0, 4.0]], [1.0, 1.0])
        self.assertEqual(caught.exception.code, "singular_matrix")

    def test_scaled_pivots_see_rows_with_different_units(self):
        matrix = [[1.0, 1e18], [1.0, 1.0]]
        self.assertAlmostEqual(linalg.solve(matrix, [1e18, 2.0], scaled=True)[0], 1.0, places=12)

    def test_shapes(self):
        for matrix in ([], [[1.0, 2.0]], [[1.0], [2.0]]):
            with self.assertRaises(DomainError):
                linalg.factor(matrix)
        with self.assertRaises(DomainError):
            linalg.factor([[1.0]]).solve([1.0, 2.0])


class Conditioning(unittest.TestCase):
    def test_the_estimate_is_a_lower_bound_within_a_factor_of_three(self):
        rng = random.Random(4)
        ratios = []
        for _ in range(150):
            matrix = random_matrix(rng, rng.randint(2, 9), rng.choice((0.0, 1.0, 2.0)))
            ratios.append(linalg.factor(matrix, singular=0.0).condition() / exact_condition(matrix))
        self.assertLess(max(ratios), 1.0 + 1e-6)
        self.assertGreater(min(ratios), 1.0 / 3.0)
        self.assertGreater(sorted(ratios)[len(ratios) // 10], 0.8)  # nine of ten are nearly exact

    def test_hilbert_matrices(self):
        """Known condition numbers in the 1-norm: 748 for size 3, 943656 for size 5."""
        for size, expected in ((3, 748.0), (5, 943656.0)):
            self.assertAlmostEqual(linalg.factor(hilbert(size)).condition() / expected, 1.0, delta=1e-6)

    def test_units_do_not_count_in_the_scaled_number(self):
        matrix = [[2.0, 1.0], [1.0, 3.0]]
        moved = [[2e9, 1e-3], [1e6, 3e-6]]
        self.assertGreater(linalg.factor(moved, singular=0.0).condition(), 1e6)
        self.assertLess(linalg.scaled_condition(moved), 10.0)
        self.assertAlmostEqual(linalg.scaled_condition(matrix) / linalg.scaled_condition(moved), 1.0, delta=0.6)
        self.assertEqual(linalg.scaled_condition([[1.0, 2.0], [2.0, 4.0]]), inf)

    def test_refinement_gives_the_exact_solution(self):
        """Hilbert matrix of size 9, condition number 1e12: plain elimination loses 11 digits, refinement none."""
        matrix, rhs = hilbert(9), [1.0] * 9
        factors, expected = linalg.factor(matrix, singular=0.0), exact_solution(hilbert(9), [1.0] * 9)
        plain, refined = factors.solve(rhs), linalg.solve_accurately(matrix, factors, rhs, steps=8)
        error = [max(abs(float(Fraction(x) / value - 1)) for x, value in zip(found, expected, strict=True))
                 for found in (plain, refined)]
        self.assertGreater(error[0], 1e-9)
        self.assertLess(error[1], 1e-15)


class SymmetricAndBanded(unittest.TestCase):
    def test_cholesky(self):
        rng = random.Random(5)
        for size in (1, 3, 6):
            half = random_matrix(rng, size)
            matrix = [[fsum(a * b for a, b in zip(x, y, strict=True)) for y in half] for x in half]
            lower = linalg.cholesky(matrix)
            for i in range(size):
                for j in range(size):
                    self.assertAlmostEqual(fsum(a * b for a, b in zip(lower[i], lower[j], strict=True)), matrix[i][j], places=10)

    def test_definite_and_semidefinite(self):
        singular = [[1.0, 1.0], [1.0, 1.0]]
        self.assertIsNone(linalg.cholesky(singular))
        self.assertEqual(linalg.cholesky(singular, slack=1e-12), ((1.0, 0.0), (1.0, 0.0)))
        for slack in (None, 1e-12):
            self.assertIsNone(linalg.cholesky([[1.0, 2.0], [2.0, 1.0]], slack=slack))
        self.assertIsNone(linalg.cholesky([[0.0, 1.0], [1.0, 0.0]], slack=1e-12))
        self.assertIsNone(linalg.cholesky([[1.0, 0.0], [0.0, 1e-13]], smallest=1e-12))

    def test_tridiagonal(self):
        rng = random.Random(6)
        for size in (1, 2, 9):
            lower, upper = ([rng.uniform(-1.0, 1.0) for _ in range(size)] for _ in range(2))
            diagonal, rhs = [rng.uniform(2.5, 4.0) for _ in range(size)], [rng.gauss(0.0, 1.0) for _ in range(size)]
            matrix = [[diagonal[i] if i == j else lower[i] if j == i - 1 else upper[i] if j == i + 1 else 0.0
                       for j in range(size)] for i in range(size)]
            for found, value in zip(linalg.solve_tridiagonal(lower, diagonal, upper, rhs), exact_solution(matrix, rhs), strict=True):
                self.assertAlmostEqual(found, float(value), places=13)


    def test_profile(self):
        """Random sparse matrices ``L L^T`` whose rows begin at different places."""
        rng = random.Random(8)
        for _ in range(60):
            size = rng.randint(1, 14)
            first = [rng.randint(max(0, row - rng.randint(0, 6)), row) for row in range(size)]
            lower = [[rng.choice((0.0, rng.uniform(-1.0, 1.0))) if first[i] <= j < i else rng.uniform(0.7, 2.0) if i == j else 0.0 for j in range(size)]
                     for i in range(size)]
            matrix = [[fsum(a * b for a, b in zip(lower[i], lower[j], strict=True)) for j in range(size)] for i in range(size)]
            rhs = [rng.gauss(0.0, 1.0) for _ in range(size)]
            starts = [min(next(j for j in range(size) if matrix[i][j] or i == j), i) for i in range(size)]
            found = linalg.solve_profile([row[start:i + 1] for i, (row, start) in enumerate(zip(matrix, starts, strict=True))], rhs)
            exact = [float(value) for value in exact_solution(matrix, rhs)]
            for value, other in zip(found, exact, strict=True):
                self.assertAlmostEqual(value, other, delta=1e-15 * exact_condition(matrix) * max(map(abs, exact)))

    def test_profile_of_an_indefinite_matrix(self):
        self.assertIsNone(linalg.solve_profile([[1.0], [2.0, 1.0]], [1.0, 1.0]))
        self.assertIsNone(linalg.solve_profile([[0.0]], [1.0]))
        self.assertIsNone(linalg.solve_profile([[float("nan")]], [1.0]))
        self.assertEqual(linalg.solve_profile([[4.0], [2.0]], [2.0, 3.0]), [0.5, 1.5])


class SingularValues(unittest.TestCase):
    def test_against_numpy(self):
        numpy = __import__("numpy")
        rng = random.Random(7)
        for rows, columns in ((1, 1), (3, 3), (8, 3), (12, 6)):
            matrix = [[rng.gauss(0.0, 1.0) for _ in range(columns)] for _ in range(rows)]
            found = linalg.singular_values(matrix)
            expected = numpy.linalg.svd(numpy.array(matrix), compute_uv=False)
            for value, other in zip(found.values, expected, strict=True):
                self.assertAlmostEqual(value, float(other), places=12)

    def test_directions(self):
        """``|A v| = sigma`` for every unit vector ``v``."""
        rng = random.Random(8)
        matrix = [[rng.gauss(0.0, 1.0) for _ in range(4)] for _ in range(7)]
        found = linalg.singular_values(matrix)
        for value, direction in zip(found.values, found.directions, strict=True):
            self.assertAlmostEqual(sqrt(fsum(x * x for x in direction)), 1.0, places=13)
            image = [fsum(a * x for a, x in zip(row, direction, strict=True)) for row in matrix]
            self.assertAlmostEqual(sqrt(fsum(x * x for x in image)), value, places=12)

    def test_small_values_are_accurate(self):
        """Columns that differ by 1e-9: the small value is known to 1e-7 of itself, a squared matrix would lose it."""
        tiny = 1e-9
        found = linalg.singular_values([[1.0, 1.0], [0.0, tiny], [1.0, 1.0]])
        gram_det = 2.0 * tiny * tiny
        self.assertAlmostEqual(found.values[1] / sqrt(gram_det / found.values[0] ** 2), 1.0, delta=1e-6)

    def test_a_dependent_column_has_a_zero_value(self):
        found = linalg.singular_values([[1.0, 2.0], [2.0, 4.0], [3.0, 6.0]])
        self.assertLess(found.values[1], 1e-14)
        self.assertGreater(found.condition, 1e14)

    def test_shapes(self):
        with self.assertRaises(DomainError):
            linalg.singular_values([[1.0, 2.0]])


class Differences(unittest.TestCase):
    def test_jacobian_of_a_quadratic(self):
        found = linalg.jacobian(lambda x: (x[0] ** 2 * x[1], x[0] + 3.0 * x[1]), (2.0, 5.0), (1e-3, 1e-3))
        for row, expected in zip(found, ((20.0, 4.0), (1.0, 3.0)), strict=True):
            for value, other in zip(row, expected, strict=True):
                self.assertAlmostEqual(value, other, places=9)


if __name__ == "__main__":
    unittest.main()
