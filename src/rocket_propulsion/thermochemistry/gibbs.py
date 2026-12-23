"""Log-domain element potentials for constrained ideal-gas equilibrium."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from itertools import combinations
from math import exp, fsum, isfinite, lcm, log

from rocket_propulsion.core.errors import ConvergenceError, DomainError

from .mixtures import REFERENCE_PRESSURE_PA
from .nasa_polynomials import UNIVERSAL_GAS_CONSTANT_J_MOL_K
from .species import Species, SpeciesProperties

R = UNIVERSAL_GAS_CONSTANT_J_MOL_K
_TOLERANCE = 5.0e-12
_LOG_REFERENCE_PRESSURE = log(REFERENCE_PRESSURE_PA)


def solve_dense(matrix: tuple[tuple[float, ...], ...], rhs: tuple[float, ...]) -> tuple[float, ...]:
    """Small dense system with scaled partial pivoting."""

    rows = [list(row) + [value] for row, value in zip(matrix, rhs, strict=True)]
    scales = [max(map(abs, row)) for row in matrix]
    if not all(scales):
        raise ConvergenceError(
            "Equilibrium Jacobian has a zero row.", code="equilibrium_singular_jacobian"
        )
    size = len(rhs)
    for index in range(size):
        pivot = max(range(index, size), key=lambda j: abs(rows[j][index]) / scales[j])
        if abs(rows[pivot][index]) <= 3.0e-15 * scales[pivot]:
            raise ConvergenceError(
                "Equilibrium Jacobian lost rank.", code="equilibrium_singular_jacobian"
            )
        rows[index], rows[pivot] = rows[pivot], rows[index]
        scales[index], scales[pivot] = scales[pivot], scales[index]
        for j in range(index + 1, size):
            factor = rows[j][index] / rows[index][index]
            for k in range(index + 1, size + 1):
                rows[j][k] -= factor * rows[index][k]
    solution = [0.0] * size
    for i in reversed(range(size)):
        solution[i] = (
            rows[i][-1] - fsum(rows[i][j] * solution[j] for j in range(i + 1, size))
        ) / rows[i][i]
    return tuple(solution)


def _rref(rows: list[list[Fraction]], columns: int) -> tuple[int, ...]:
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


def _integer_inverse(matrix: list[list[int]]) -> tuple[int, list[list[int]]] | None:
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


@dataclass(frozen=True, slots=True)
class _Basis:
    indices: tuple[int, ...]
    denominator: int
    numerators: tuple[tuple[int, ...], ...]  #: inverse of the basis, times the denominator
    active: tuple[tuple[Fraction, ...], ...]  #: independent elements in every species, shared by all bases


@lru_cache(maxsize=1024)
def _transformed(basis: _Basis) -> tuple[tuple[float, ...], ...]:
    """Every species in the coordinates of one basis.

    A solution starts from one of the feasible bases. Four elements and 36 species have
    59 000 bases, so this is computed for those that are used, not for all.
    """
    return tuple(
        tuple(
            float(sum(a * b for a, b in zip(row, column, strict=True)) / basis.denominator)
            for row in basis.numerators
        )
        for column in basis.active
    )


@lru_cache(maxsize=128)
def _basis_library(
    columns: tuple[tuple[Fraction, ...], ...],
) -> tuple[tuple[int, ...], tuple[_Basis, ...]]:
    independent = _rref([list(column) for column in columns], len(columns[0]))
    active = tuple(tuple(column[i] for i in independent) for column in columns)
    size = len(independent)
    # A species in multiples of its smallest whole-numbered formula, so that the elimination uses integers.
    scales = [lcm(*(value.denominator for value in column)) for column in active]
    whole = [[int(value * scale) for value in column] for column, scale in zip(active, scales, strict=True)]
    bases = []
    for indices in combinations(range(len(columns)), size):
        inverse = _integer_inverse([[whole[index][i] for index in indices] for i in range(size)])
        if inverse is None:
            continue
        denominator, numerators = inverse
        bases.append(
            _Basis(
                indices,
                denominator,
                tuple(
                    tuple(scales[index] * value for value in row)
                    for index, row in zip(indices, numerators, strict=True)
                ),
                active,
            )
        )
    return independent, tuple(bases)


@dataclass(frozen=True, slots=True)
class _Vertex:
    basis: _Basis
    amounts: tuple[float, ...]
    log_amounts: tuple[float | None, ...]


@lru_cache(maxsize=32)
def _feasible_vertices(
    columns: tuple[tuple[Fraction, ...], ...], inventory: tuple[Fraction, ...]
) -> tuple[tuple[_Vertex, ...], tuple[int, ...]]:
    independent, bases = _basis_library(columns)
    scale = lcm(*(inventory[i].denominator for i in independent))
    whole = tuple(int(inventory[i] * scale) for i in independent)
    support: set[int] = set()
    vertices = []
    for basis in bases:
        parts = [
            sum(value * coefficient for value, coefficient in zip(whole, row, strict=True))
            for row in basis.numerators
        ]
        if min(parts) < 0:
            continue
        amounts = tuple(Fraction(part, basis.denominator * scale) for part in parts)
        if any(
            sum(
                columns[i][element] * quantity
                for i, quantity in zip(basis.indices, amounts, strict=True)
            )
            != target
            for element, target in enumerate(inventory)
            if element not in independent
        ):
            continue
        support.update(i for i, amount in zip(basis.indices, amounts, strict=True) if amount)
        vertices.append(
            _Vertex(
                basis,
                tuple(float(amount) for amount in amounts),
                tuple(log(float(amount)) if float(amount) > 0 else None for amount in amounts),
            )
        )
    return tuple(vertices), tuple(sorted(support))


def _log_weights(values: tuple[float, ...]) -> tuple[float, tuple[float, ...]]:
    maximum = max(values)
    exponentials = tuple(exp(value - maximum) for value in values)
    total = fsum(exponentials)
    return maximum + log(total), tuple(value / total for value in exponentials)


class _MomentSystem:
    """Log-positive minus log-negative balance rows in a stoichiometric basis."""

    def __init__(self, vertex: _Vertex) -> None:
        self.columns = _transformed(vertex.basis)
        self.size = len(vertex.amounts)
        self.groups = []
        for i in range(self.size):
            positive = tuple(
                (j, log(column[i])) for j, column in enumerate(self.columns) if column[i] > 0
            )
            negative = tuple(
                (j, log(-column[i])) for j, column in enumerate(self.columns) if column[i] < 0
            )
            if (amount := vertex.log_amounts[i]) is not None:
                negative += ((-1, amount),)
            self.groups.append((positive, negative))

    def _rows(
        self, weights: tuple[float, ...]
    ) -> tuple[tuple[float, ...], tuple[tuple[float, ...], ...]]:
        residual = []
        coefficients = []
        for positive, negative in self.groups:
            p, pc = self._side(positive, weights)
            n, nc = self._side(negative, weights)
            residual.append(p - n)
            coefficients.append(tuple(a - b for a, b in zip(pc, nc, strict=True)))
        return tuple(residual), tuple(coefficients)

    @staticmethod
    def _side(
        terms: tuple[tuple[int, float], ...], weights: tuple[float, ...]
    ) -> tuple[float, list[float]]:
        total, normalized = _log_weights(
            tuple(term + weights[index] if index >= 0 else term for index, term in terms)
        )
        coefficients = [0.0] * len(weights)
        for (index, _), fraction in zip(terms, normalized, strict=True):
            if index >= 0:
                coefficients[index] = fraction
        return total, coefficients

    def evaluate(
        self, weights: tuple[float, ...], total_coordinate: float | None
    ) -> tuple[tuple[float, ...], tuple[tuple[float, ...], ...], tuple[tuple[float, ...], ...]]:
        residuals, coefficients = self._rows(weights)
        if total_coordinate is not None:
            log_total, fractions = _log_weights(weights)
            residuals += (log_total - total_coordinate,)
            coefficients += (fractions,)
        matrix = []
        for index, row in enumerate(coefficients):
            values = tuple(
                fsum(
                    coefficient * column[i]
                    for coefficient, column in zip(row, self.columns, strict=True)
                )
                for i in range(self.size)
            )
            if total_coordinate is not None:
                values += (fsum(row) if index < self.size else 0.0,)
            matrix.append(values)
        return residuals, tuple(matrix), coefficients

    def weights(
        self, base: tuple[float, ...], state: tuple[float, ...], at_pressure: bool
    ) -> tuple[float, ...]:
        offset = state[-1] if at_pressure else 0.0
        return tuple(
            fsum((value, offset, *(a * b for a, b in zip(column, state[: self.size], strict=True))))
            for value, column in zip(base, self.columns, strict=True)
        )


@dataclass(frozen=True, slots=True)
class GasEquilibrium:
    """A certified fixed-temperature composition with analytic derivatives."""

    temperature: float
    pressure: float
    species: tuple[Species, ...]
    properties: tuple[SpeciesProperties, ...]
    amounts: tuple[float, ...]
    iterations: int
    balance_residual: float
    stationarity_residual_rt: float
    excluded_species: tuple[str, ...]
    _weights: tuple[float, ...]
    _moment: _MomentSystem

    def _amount_response(
        self, forcing: tuple[float, ...], *, at_pressure: bool
    ) -> tuple[float, ...]:
        if len(self.species) == self._moment.size:
            return tuple(0.0 for _ in self.species)
        total_coordinate = _log_weights(self._weights)[0] if at_pressure else None
        _, matrix, coefficients = self._moment.evaluate(self._weights, total_coordinate)
        rhs = tuple(-fsum(a * b for a, b in zip(row, forcing, strict=True)) for row in coefficients)
        gradient = solve_dense(matrix, rhs)
        log_derivatives = self._moment.weights(forcing, gradient, at_pressure)
        return tuple(n * slope for n, slope in zip(self.amounts, log_derivatives, strict=True))

    def log_pressure_amount_response(self) -> tuple[float, ...]:
        """Return species mole derivatives against log pressure at fixed temperature."""

        return self._amount_response((-1.0,) * len(self.species), at_pressure=True)

    def temperature_response(self, *, at_pressure: bool) -> tuple[float, tuple[float, ...]]:
        """Return equilibrium dH/dT|p or dU/dT|V and the species mole derivatives."""

        forcing = tuple(
            properties.enthalpy_molar_j_mol / (R * self.temperature**2)
            - (0.0 if at_pressure else 1.0 / self.temperature)
            for properties in self.properties
        )
        derivatives = self._amount_response(forcing, at_pressure=at_pressure)
        extra = 0.0 if at_pressure else R * self.temperature
        capacity = fsum(
            n * (p.cp_molar_j_mol_k - (0.0 if at_pressure else R))
            + dn * (p.enthalpy_molar_j_mol - extra)
            for n, p, dn in zip(self.amounts, self.properties, derivatives, strict=True)
        )
        if not isfinite(capacity) or capacity <= 0 or not all(isfinite(x) for x in derivatives):
            raise ConvergenceError(
                "Equilibrium temperature response failed thermodynamic stability."
            )
        return capacity, derivatives

    def energy(self, *, internal: bool) -> float:
        offset = R * self.temperature if internal else 0.0
        return fsum(
            n * (props.enthalpy_molar_j_mol - offset)
            for n, props in zip(self.amounts, self.properties, strict=True)
        )

    def entropy(self) -> float:
        log_total = _log_weights(self._weights)[0]
        log_pressure_ratio = log(self.pressure) - _LOG_REFERENCE_PRESSURE
        return fsum(
            n * (props.entropy_molar_j_mol_k - R * (w - log_total + log_pressure_ratio))
            for n, props, w in zip(self.amounts, self.properties, self._weights, strict=True)
        )


class IdealGasEquilibrium:
    """Resolve the exact feasible face once and solve repeatedly on it."""

    def __init__(self, inventory: dict[str, Fraction], species: tuple[Species, ...]) -> None:
        self.scale = max(inventory.values())
        self.log_scale = log(float(self.scale))
        self.species = species
        self.elements = tuple(inventory)
        exact = tuple(value / self.scale for value in inventory.values())
        columns = self._columns(species)
        vertices, support = _feasible_vertices(columns, exact)
        if not vertices:
            raise DomainError(
                "The selected products cannot represent the reactant elemental inventory.",
                code="equilibrium_infeasible_elements",
                field="candidate_species",
            )
        self.excluded_species = tuple(
            item.key for i, item in enumerate(species) if i not in support
        )
        if self.excluded_species:
            self.species = tuple(species[i] for i in support)
            columns = self._columns(self.species)
            vertices, _ = _feasible_vertices(columns, exact)
        self.vertices = vertices
        self.minimum_temperature = max(item.minimum_temperature_k for item in self.species)
        self.maximum_temperature = min(6000.0, *(item.maximum_temperature_k for item in self.species))

    def _columns(self, species: tuple[Species, ...]) -> tuple[tuple[Fraction, ...], ...]:
        return tuple(
            tuple(Fraction(dict(item.formula).get(e, 0.0)) for e in self.elements)
            for item in species
        )

    def solve(
        self, temperature: float, *, pressure: float | None = None, volume: float | None = None
    ) -> GasEquilibrium:
        if (
            not isfinite(temperature)
            or not self.minimum_temperature <= temperature <= self.maximum_temperature
        ):
            raise DomainError(
                "Equilibrium temperature is outside the common species range.",
                code="equilibrium_temperature_domain",
                field="temperature_k",
            )
        at_pressure = pressure is not None
        if at_pressure:
            assert pressure is not None
            factor = _LOG_REFERENCE_PRESSURE - log(pressure)
        else:
            assert volume is not None
            factor = log(volume) + _LOG_REFERENCE_PRESSURE - log(R * temperature) - self.log_scale
        properties = tuple(item.properties(temperature) for item in self.species)
        base = tuple(
            factor - (p.enthalpy_molar_j_mol / temperature - p.entropy_molar_j_mol_k) / R
            for p in properties
        )

        def cost(vertex: _Vertex) -> float:
            total = fsum(vertex.amounts)
            offset = log(total) if at_pressure else 1.0
            return fsum(
                n * (ln - base[i] - offset)
                for i, n, ln in zip(
                    vertex.basis.indices, vertex.amounts, vertex.log_amounts, strict=True
                )
                if ln is not None
            )

        for vertex in sorted(self.vertices, key=cost):
            moment = _MomentSystem(vertex)
            solution = self._solve_basis(base, vertex, moment, at_pressure)
            if solution is not None:
                break
        else:
            raise ConvergenceError(
                "Element-potential iteration could not certify an equilibrium composition.",
                code="equilibrium_optimality_failure",
                details={"temperature_k": temperature},
            )
        weights, iterations, residual, coordinates = solution
        log_total = _log_weights(weights)[0]
        try:
            amounts = tuple(exp(self.log_scale + value) for value in weights)
            if pressure is None:
                assert volume is not None
                pressure = exp(self.log_scale + log_total + log(R * temperature) - log(volume))
        except OverflowError as error:
            raise DomainError("Equilibrium state exceeds the SI float range.") from error
        if pressure <= 0 or not isfinite(pressure) or not any(amounts):
            raise DomainError("Equilibrium state exceeds the SI float range.")
        log_pressure_ratio = log(pressure) - _LOG_REFERENCE_PRESSURE
        stationarity = max(
            abs(
                (props.enthalpy_molar_j_mol / temperature - props.entropy_molar_j_mol_k) / R
                + weight
                - log_total
                + log_pressure_ratio
                - fsum(a * b for a, b in zip(column, coordinates[: moment.size], strict=True))
            )
            for weight, props, column in zip(weights, properties, moment.columns, strict=True)
        )
        return GasEquilibrium(
            temperature,
            pressure,
            self.species,
            properties,
            amounts,
            iterations,
            residual,
            stationarity,
            self.excluded_species,
            weights,
            moment,
        )

    @staticmethod
    def _solve_basis(
        base: tuple[float, ...], vertex: _Vertex, moment: _MomentSystem, at_pressure: bool
    ) -> tuple[tuple[float, ...], int, float, tuple[float, ...]] | None:
        initial_total = log(fsum(vertex.amounts))
        occupied = [value for value in vertex.log_amounts if value is not None]
        for vacancy in (8.0, 24.0, 2.0, 55.0):
            offset = initial_total if at_pressure else 0.0
            state = tuple(
                (value if value is not None else min(occupied) - vacancy) - base[i] - offset
                for i, value in zip(vertex.basis.indices, vertex.log_amounts, strict=True)
            )
            if at_pressure:
                state += (offset,)
            for iteration in range(1, 101):
                weights = moment.weights(base, state, at_pressure)
                residuals, jacobian, _ = moment.evaluate(
                    weights, state[-1] if at_pressure else None
                )
                norm = max(map(abs, residuals))
                if norm <= _TOLERANCE:
                    return weights, iteration, norm, state
                try:
                    direction = solve_dense(jacobian, tuple(-value for value in residuals))
                except ConvergenceError:
                    break
                damping = 1.0
                while damping >= 2.0**-24:
                    trial = tuple(a + damping * b for a, b in zip(state, direction, strict=True))
                    if all(isfinite(value) for value in trial):
                        test = moment.weights(base, trial, at_pressure)
                        values, _, _ = moment.evaluate(test, trial[-1] if at_pressure else None)
                        if max(map(abs, values)) < norm:
                            state = trial
                            break
                    damping *= 0.5
                else:
                    break
        return None
