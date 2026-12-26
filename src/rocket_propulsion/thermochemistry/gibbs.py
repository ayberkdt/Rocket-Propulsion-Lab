"""Log-domain element potentials for constrained ideal-gas equilibrium."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from functools import lru_cache
from math import exp, fsum, isfinite, log
from operator import mul

from rocket_propulsion.core import linalg
from rocket_propulsion.core.errors import ConvergenceError, DomainError

from .mixtures import REFERENCE_PRESSURE_PA
from .moment_program import WORTHWHILE, Balance, Weigh, program
from .nasa_polynomials import UNIVERSAL_GAS_CONSTANT_J_MOL_K
from .species import Species, SpeciesProperties
from .starting_mixtures import Basis, Formulas, Mixture, Mixtures

R = UNIVERSAL_GAS_CONSTANT_J_MOL_K
_TOLERANCE = 5.0e-12
_LOG_REFERENCE_PRESSURE = log(REFERENCE_PRESSURE_PA)


def _eliminate(matrix: tuple[tuple[float, ...], ...]) -> linalg.Factors:
    """Small dense system with scaled partial pivoting."""
    factors = linalg.factor(matrix, singular=3.0e-15, scaled=True)
    if factors is None:
        raise ConvergenceError("Equilibrium Jacobian lost rank.", code="equilibrium_singular_jacobian")
    return factors


def solve_dense(matrix: tuple[tuple[float, ...], ...], rhs: tuple[float, ...]) -> tuple[float, ...]:
    """Solution of one such system."""
    return tuple(_eliminate(matrix).solve(rhs))


@lru_cache(maxsize=256)
def _formulas(formulas: tuple[tuple[tuple[str, float], ...], ...], elements: tuple[str, ...]) -> Formulas:
    """Atoms of every element in every species."""
    return Formulas(tuple(tuple(Fraction(dict(formula).get(element, 0.0)) for element in elements) for formula in formulas))


@lru_cache(maxsize=64)
def _mixtures(formulas: Formulas, inventory: tuple[Fraction, ...]) -> Mixtures:
    return Mixtures(formulas, inventory)


def _log_weights(values: Sequence[float]) -> tuple[float, tuple[float, ...]]:
    maximum = max(values)
    exponentials = tuple(exp(value - maximum) for value in values)
    total = fsum(exponentials)
    return maximum + log(total), tuple(value / total for value in exponentials)


class _Usage:
    """How often the balances of one basis were evaluated, and their written-out form once that is worth it."""

    __slots__ = ("count", "program")

    def __init__(self) -> None:
        self.count = 0
        self.program: tuple[Balance, Weigh] | None = None


@lru_cache(maxsize=1024)
def _usage(basis: Basis, occupied: tuple[bool, ...], at_pressure: bool) -> _Usage:
    return _Usage()


@lru_cache(maxsize=256)
def _balances(mixture: Mixture) -> _MomentSystem:
    return _MomentSystem(mixture)


class _MomentSystem:
    """Log-positive minus log-negative balance rows in a stoichiometric basis."""

    def __init__(self, vertex: Mixture) -> None:
        self.basis, self.columns = vertex.basis, vertex.basis.coordinates
        self.size = len(vertex.amounts)
        self.log_amounts = vertex.log_amounts
        self.occupied = tuple(value is not None for value in vertex.log_amounts)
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
        self, weights: Sequence[float]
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
        terms: tuple[tuple[int, float], ...], weights: Sequence[float]
    ) -> tuple[float, list[float]]:
        total, normalized = _log_weights(
            tuple(term + weights[index] if index >= 0 else term for index, term in terms)
        )
        coefficients = [0.0] * len(weights)
        for (index, _), fraction in zip(terms, normalized, strict=True):
            if index >= 0:
                coefficients[index] = fraction
        return total, coefficients

    def functions(self, at_pressure: bool, uses: int = 0) -> tuple[Balance, Weigh]:
        """:meth:`evaluate` and :meth:`weights`, or their written-out form for a basis that is used often."""
        usage = _usage(self.basis, self.occupied, at_pressure)
        usage.count += uses
        if usage.program is None:
            if usage.count < WORTHWHILE:
                return (lambda weights, _, total: self.evaluate(weights, total)), (lambda base, state: self.weights(base, state, at_pressure))
            usage.program = program(self.columns, self.occupied, at_pressure)
        return usage.program

    def evaluate(
        self, weights: Sequence[float], total_coordinate: float | None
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
        self, base: Sequence[float], state: Sequence[float], at_pressure: bool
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
    _factors: dict[bool, tuple[linalg.Factors, tuple[tuple[float, ...], ...], Weigh]] = field(default_factory=dict, compare=False, repr=False)

    def _eliminated(self, at_pressure: bool) -> tuple[linalg.Factors, tuple[tuple[float, ...], ...], Weigh]:
        """The balances at the solution, eliminated once for all their responses."""
        if at_pressure not in self._factors:
            balance, weigh = self._moment.functions(at_pressure, uses=1)
            _, matrix, coefficients = balance(self._weights, self._moment.log_amounts, _log_weights(self._weights)[0] if at_pressure else None)
            self._factors[at_pressure] = _eliminate(matrix), coefficients, weigh
        return self._factors[at_pressure]

    def _amount_response(
        self, forcing: tuple[float, ...], *, at_pressure: bool
    ) -> tuple[float, ...]:
        if len(self.species) == self._moment.size:
            return tuple(0.0 for _ in self.species)
        factors, coefficients, weigh = self._eliminated(at_pressure)
        gradient = factors.solve([-fsum(map(mul, row, forcing)) for row in coefficients])
        log_derivatives = weigh(forcing, gradient)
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
        self.mixtures = _mixtures(self._formulas(species), exact)
        possible = self.mixtures.possible
        if not possible:
            raise DomainError(
                "The selected products cannot represent the reactant elemental inventory.",
                code="equilibrium_infeasible_elements",
                field="candidate_species",
            )
        self.excluded_species = tuple(
            item.key for i, item in enumerate(species) if i not in possible
        )
        if self.excluded_species:
            self.species = tuple(species[i] for i in possible)
            self.mixtures = _mixtures(self._formulas(self.species), exact)
        self._linear = self.mixtures.linear_start()
        self.minimum_temperature = max(item.minimum_temperature_k for item in self.species)
        self.maximum_temperature = min(6000.0, *(item.maximum_temperature_k for item in self.species))

    def _formulas(self, species: tuple[Species, ...]) -> Formulas:
        return _formulas(tuple(item.formula for item in species), self.elements)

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

        for vertex in self.mixtures.starts(base, at_pressure, self._linear):
            moment = _balances(vertex)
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
        base: tuple[float, ...], vertex: Mixture, moment: _MomentSystem, at_pressure: bool
    ) -> tuple[tuple[float, ...], int, float, tuple[float, ...]] | None:
        balance, weigh = moment.functions(at_pressure)
        amounts = vertex.log_amounts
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
            weights = weigh(base, state)
            residuals, jacobian, _ = balance(weights, amounts, state[-1] if at_pressure else None)
            for iteration in range(1, 101):
                norm = max(map(abs, residuals))
                if norm <= _TOLERANCE:
                    moment.functions(at_pressure, uses=iteration)
                    return weights, iteration, norm, state
                try:
                    direction = solve_dense(jacobian, tuple(-value for value in residuals))
                except ConvergenceError:
                    break
                damping = 1.0
                while damping >= 2.0**-24:
                    trial = tuple(a + damping * b for a, b in zip(state, direction, strict=True))
                    if all(map(isfinite, trial)):
                        test = weigh(base, trial)
                        found = balance(test, amounts, trial[-1] if at_pressure else None)
                        if max(map(abs, found[0])) < norm:
                            state, weights, (residuals, jacobian, _) = trial, test, found
                            break
                    damping *= 0.5
                else:
                    break
        return None
