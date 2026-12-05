"""Chemical-equilibrium provider contract and an experimental local solver.

The local provider minimizes ideal-gas Gibbs energy with elemental constraints.
It is intentionally limited to the bundled gas species and 200--6000 K.  The
provider boundary also permits the external NASA CEA adapter to be selected
without coupling the rest of the application to an external executable.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from math import fsum, isfinite, sqrt
from typing import Protocol, runtime_checkable

from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.numerics import solve_bracketed_newton

from .gibbs import GasEquilibrium, IdealGasEquilibrium
from .nasa_polynomials import UNIVERSAL_GAS_CONSTANT_J_MOL_K
from .species import CondensedReactant, Species, get_reactant, get_species, species_catalog

MAXIMUM_IDEAL_GAS_PRESSURE_PA = 1.0e9

@dataclass(frozen=True, slots=True)
class ReactantAmount:
    """A positive molar amount of one bundled species."""

    species: str
    moles: float


@dataclass(frozen=True, slots=True)
class EquilibriumProblem:
    """A versioned ideal-gas equilibrium problem."""

    problem_type: str
    reactants: tuple[ReactantAmount, ...]
    pressure_pa: float | None = None
    temperature_k: float | None = None
    reactant_temperature_k: float | None = None
    target_enthalpy_j: float | None = None
    target_internal_energy_j: float | None = None
    volume_m3: float | None = None
    candidate_species: tuple[str, ...] | None = None
    schema_version: str = "1.0"
    target_entropy_j_k: float | None = None

    @classmethod
    def tp(
        cls,
        reactants: Mapping[str, float],
        *,
        temperature_k: float,
        pressure_pa: float,
        candidate_species: tuple[str, ...] | None = None,
    ) -> EquilibriumProblem:
        """Build an assigned-temperature-and-pressure problem."""

        return cls(
            problem_type="TP",
            reactants=_reactants(reactants),
            temperature_k=temperature_k,
            pressure_pa=pressure_pa,
            candidate_species=candidate_species,
        )

    @classmethod
    def hp(
        cls,
        reactants: Mapping[str, float],
        *,
        pressure_pa: float,
        reactant_temperature_k: float = 298.15,
        target_enthalpy_j: float | None = None,
        candidate_species: tuple[str, ...] | None = None,
    ) -> EquilibriumProblem:
        """Build an assigned-enthalpy-and-pressure combustion problem."""

        return cls(
            problem_type="HP",
            reactants=_reactants(reactants),
            pressure_pa=pressure_pa,
            reactant_temperature_k=reactant_temperature_k,
            target_enthalpy_j=target_enthalpy_j,
            candidate_species=candidate_species,
        )

    @classmethod
    def tv(
        cls,
        reactants: Mapping[str, float],
        *,
        temperature_k: float,
        volume_m3: float,
        candidate_species: tuple[str, ...] | None = None,
    ) -> EquilibriumProblem:
        """Build an assigned-temperature-and-volume problem."""

        return cls(
            problem_type="TV",
            reactants=_reactants(reactants),
            temperature_k=temperature_k,
            volume_m3=volume_m3,
            candidate_species=candidate_species,
        )

    @classmethod
    def uv(
        cls,
        reactants: Mapping[str, float],
        *,
        volume_m3: float,
        reactant_temperature_k: float = 298.15,
        target_internal_energy_j: float | None = None,
        candidate_species: tuple[str, ...] | None = None,
    ) -> EquilibriumProblem:
        """Build an assigned-internal-energy-and-volume problem."""

        return cls(
            problem_type="UV",
            reactants=_reactants(reactants),
            reactant_temperature_k=reactant_temperature_k,
            target_internal_energy_j=target_internal_energy_j,
            volume_m3=volume_m3,
            candidate_species=candidate_species,
        )

    @classmethod
    def sp(
        cls,
        reactants: Mapping[str, float],
        *,
        pressure_pa: float,
        target_entropy_j_k: float,
        candidate_species: tuple[str, ...] | None = None,
    ) -> EquilibriumProblem:
        """Build an assigned-entropy-and-pressure problem."""

        return cls(
            problem_type="SP",
            reactants=_reactants(reactants),
            pressure_pa=pressure_pa,
            target_entropy_j_k=target_entropy_j_k,
            candidate_species=candidate_species,
        )

    @classmethod
    def sv(
        cls,
        reactants: Mapping[str, float],
        *,
        volume_m3: float,
        target_entropy_j_k: float,
        candidate_species: tuple[str, ...] | None = None,
    ) -> EquilibriumProblem:
        """Build an assigned-entropy-and-volume problem."""

        return cls(
            problem_type="SV",
            reactants=_reactants(reactants),
            volume_m3=volume_m3,
            target_entropy_j_k=target_entropy_j_k,
            candidate_species=candidate_species,
        )


@dataclass(frozen=True, slots=True)
class EquilibriumSpeciesAmount:
    """Equilibrium amount and fractions for one retained species."""

    species: str
    moles: float
    mole_fraction: float
    mass_fraction: float


@dataclass(frozen=True, slots=True)
class EquilibriumResiduals:
    """Normalized conservation and state-closure residuals."""

    maximum_element_relative: float
    mole_fraction_sum: float
    energy_relative: float | None = None
    volume_relative: float | None = None
    entropy_relative: float | None = None
    mass_relative: float | None = None


@dataclass(frozen=True, slots=True)
class EquilibriumOptimality:
    """Evidence for equilibrium on the feasible stoichiometric face."""

    log_balance_residual: float
    chemical_stationarity_rt: float
    structurally_excluded_species: tuple[str, ...]
    below_float_resolution_species: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class EquilibriumThermalResponse:
    """Thermodynamic responses with composition free to re-equilibrate."""

    cp_equilibrium_j_kg_k: float
    cv_equilibrium_j_kg_k: float
    thermal_expansion_1_k: float
    isothermal_compressibility_1_pa: float
    isentropic_compressibility_1_pa: float
    isentropic_exponent: float
    speed_of_sound_m_s: float
    joule_thomson_k_pa: float

    @classmethod
    def from_log_volume_derivatives(
        cls,
        *,
        cp: float,
        cv: float,
        temperature: float,
        pressure: float,
        specific_volume: float,
        temperature_derivative: float,
        pressure_derivative: float,
    ) -> EquilibriumThermalResponse:
        """Convert logged volume derivatives and heat capacities to SI responses."""

        b = -pressure_derivative
        if b <= 0.0 or cp <= 0.0 or cv <= 0.0:
            raise ConvergenceError(
                "Equilibrium compressibility and capacities must be positive.",
                code="equilibrium_response_stability",
            )
        heat_capacity_difference = (
            (pressure * specific_volume / temperature) * temperature_derivative**2 / b
        )
        if abs(cp - cv - heat_capacity_difference) > 5.0e-9 * max(cp, cv):
            raise ConvergenceError(
                "Equilibrium response fails the heat-capacity identity.",
                code="equilibrium_response_stability",
            )
        k_t = b / pressure
        k_s = k_t * (cv / cp)
        exponent = cp / cv / b
        values = (
            temperature_derivative / temperature,
            k_t,
            k_s,
            exponent,
            sqrt(exponent * pressure * specific_volume),
            specific_volume * (temperature_derivative - 1.0) / cp,
        )
        if not all(isfinite(value) for value in values):
            raise DomainError("Equilibrium response exceeds the SI float range.")
        return cls(cp, cv, *values)


@dataclass(frozen=True, slots=True)
class EquilibriumConvergence:
    """Iteration evidence retained with every successful solution."""

    converged: bool
    composition_iterations: int
    temperature_iterations: int
    pressure_iterations: int
    maximum_residual: float


@dataclass(frozen=True, slots=True)
class EquilibriumResult:
    """Provider-neutral, versioned equilibrium result."""

    schema_version: str
    provider: str
    provider_version: str
    problem_type: str
    temperature_k: float
    pressure_pa: float
    total_moles: float
    total_mass_kg: float
    molecular_mass_kg_mol: float
    gas_constant_j_kg_k: float
    cp_j_kg_k: float
    cv_j_kg_k: float
    gamma: float
    enthalpy_j: float
    internal_energy_j: float
    entropy_j_k: float
    species: tuple[EquilibriumSpeciesAmount, ...]
    element_moles: tuple[tuple[str, float], ...]
    residuals: EquilibriumResiduals
    convergence: EquilibriumConvergence
    assumptions: tuple[str, ...]
    warnings: tuple[WarningMessage, ...]
    source: str
    source_url: str
    volume_m3: float | None = None
    gibbs_energy_j: float | None = None
    helmholtz_energy_j: float | None = None
    optimality: EquilibriumOptimality | None = None
    thermal_response: EquilibriumThermalResponse | None = None


@runtime_checkable
class EquilibriumProvider(Protocol):
    """Common interface implemented by local and external equilibrium engines."""

    name: str
    version: str

    def solve(self, problem: EquilibriumProblem) -> EquilibriumResult:
        """Solve a validated equilibrium problem."""


def _reactants(values: Mapping[str, float]) -> tuple[ReactantAmount, ...]:
    if not values:
        raise InputError("At least one reactant is required.", field="reactants")
    result: list[ReactantAmount] = []
    for key, raw_value in values.items():
        try:
            value = float(raw_value)
        except (TypeError, ValueError) as error:
            raise InputError(
                f"Reactant amount for {key} must be numeric.", field="reactants"
            ) from error
        if not isfinite(value) or value <= 0.0:
            raise DomainError(
                f"Reactant amount for {key} must be finite and positive.",
                field="reactants",
            )
        get_reactant(str(key))
        result.append(ReactantAmount(str(key).upper(), value))
    return tuple(sorted(result, key=lambda item: item.species))


def _required_positive(value: float | None, field: str) -> float:
    if value is None:
        raise InputError(f"Equilibrium requires {field}.", field=field)
    if not isfinite(value) or value <= 0.0:
        raise DomainError(f"{field} must be finite and positive.", field=field)
    return value


class LocalEquilibriumProvider:
    """Certified ideal-gas equilibrium over the bundled species catalog."""

    name = "local-gibbs"
    version = "0.2-experimental"
    residual_tolerance = 5.0e-10

    def solve(self, problem: EquilibriumProblem) -> EquilibriumResult:
        kind = problem.problem_type.strip().upper()
        if problem.schema_version != "1.0":
            raise InputError(
                "Unsupported equilibrium problem schema.",
                code="unsupported_schema",
                field="schema_version",
            )
        if kind not in {"TP", "TV", "HP", "UV", "SP", "SV"}:
            raise InputError(
                "Equilibrium problem type must be TP, TV, HP, UV, SP, or SV.", field="problem_type"
            )
        at_pressure = kind in {"TP", "HP", "SP"}
        pressure = _required_positive(problem.pressure_pa, "pressure_pa") if at_pressure else None
        volume = None if at_pressure else _required_positive(problem.volume_m3, "volume_m3")
        inventory, initial_mass = self._reactant_inventory(problem)
        temperature = (
            _required_positive(problem.temperature_k, "temperature_k")
            if kind in {"TP", "TV"} else None
        )
        if temperature is not None and temperature > 6000.0:
            raise DomainError(
                "Equilibrium temperature exceeds the validated model range.",
                code="equilibrium_temperature_domain", field="temperature_k",
            )
        candidates = self._candidates(problem, inventory)
        if temperature is not None and problem.candidate_species is None:
            candidates = tuple(
                species for species in candidates
                if species.minimum_temperature_k <= temperature <= species.maximum_temperature_k
            )
            if not candidates:
                raise DomainError(
                    "No candidate has data at the assigned temperature.",
                    code="equilibrium_temperature_domain", field="temperature_k",
                )
        system = IdealGasEquilibrium(inventory, candidates)
        energy_target = entropy_target = None
        temperature_iterations = 0
        if temperature is not None:
            solution = system.solve(temperature, pressure=pressure, volume=volume)
        else:
            entropy_mode = kind in {"SP", "SV"}
            target = self._target(problem, kind)
            if entropy_mode:
                entropy_target = target
            else:
                energy_target = target
            scale = max(
                abs(target),
                UNIVERSAL_GAS_CONSTANT_J_MOL_K
                * float(system.scale)
                * (1.0 if entropy_mode else 300.0),
            )
            solutions = {}

            def evaluate(temperature: float) -> tuple[float, float]:
                state = system.solve(temperature, pressure=pressure, volume=volume)
                capacity, _ = state.temperature_response(at_pressure=at_pressure)
                solutions[temperature] = state
                if entropy_mode:
                    residual = (state.entropy() - target) / scale
                    slope = capacity / temperature / scale
                else:
                    residual = (state.energy(internal=not at_pressure) - target) / scale
                    slope = capacity / scale
                # A forward/inverse state at a model endpoint can differ by a few
                # floating-point ulps after conversion between pressure and volume.
                if (
                    temperature in (system.minimum_temperature, system.maximum_temperature)
                    and abs(residual) <= 5.0e-13
                ):
                    return 0.0, slope
                return residual, slope

            try:
                root = solve_bracketed_newton(
                    evaluate,
                    system.minimum_temperature,
                    system.maximum_temperature,
                    residual_tolerance=5.0e-11,
                )
            except DomainError as error:
                if error.code != "target_not_bracketed":
                    raise
                raise DomainError(
                    "Equilibrium state target is outside the model temperature range.",
                    code="equilibrium_state_not_bracketed",
                    details=error.details,
                ) from error
            temperature_iterations = root.iterations
            solution = solutions[root.value]

        if solution.pressure > MAXIMUM_IDEAL_GAS_PRESSURE_PA:
            raise DomainError(
                "Equilibrium pressure exceeds the ideal gas model limit.",
                code="pressure_outside_ideal_gas_range", field="pressure_pa",
            )
        return self._result(
            kind,
            solution,
            inventory,
            initial_mass,
            temperature_iterations=temperature_iterations,
            volume_target=volume,
            energy_target=energy_target,
            entropy_target=entropy_target,
        )

    @staticmethod
    def _reactant_inventory(problem: EquilibriumProblem) -> tuple[dict[str, Fraction], float]:
        if not problem.reactants:
            raise InputError("At least one reactant is required.", field="reactants")
        inventory: dict[str, Fraction] = {}
        masses = []
        for reactant in problem.reactants:
            amount = _required_positive(reactant.moles, "reactants")
            species = get_reactant(reactant.species)
            masses.append(amount * species.molecular_mass_kg_mol)
            for element, coefficient in species.formula:
                inventory[element] = inventory.get(element, Fraction(0)) + (
                    Fraction(amount) * Fraction(coefficient)
                )
        if any(value > Fraction(1.7976931348623157e308) for value in inventory.values()):
            raise DomainError(
                "The elemental inventory exceeds the SI float range.", field="reactants"
            )
        return dict(sorted(inventory.items())), _required_positive(fsum(masses), "reactant_mass")

    @staticmethod
    def _candidates(
        problem: EquilibriumProblem, inventory: Mapping[str, Fraction]
    ) -> tuple[Species, ...]:
        requested = (
            tuple(get_species(key) for key in problem.candidate_species)
            if problem.candidate_species is not None
            else tuple(species_catalog().values())
        )
        eligible = {
            item.key: item for item in requested if all(e in inventory for e, _ in item.formula)
        }
        if not eligible:
            raise DomainError(
                "No product candidates match the inventory.", code="no_equilibrium_species"
            )
        represented = {element for item in eligible.values() for element, _ in item.formula}
        if missing := sorted(inventory.keys() - represented):
            raise DomainError(
                "Candidate species do not represent every reactant element.",
                code="incomplete_element_basis",
                details={"missing_elements": missing},
            )
        return tuple(eligible.values())

    @staticmethod
    def _target(problem: EquilibriumProblem, kind: str) -> float:
        field = {
            "HP": "target_enthalpy_j",
            "UV": "target_internal_energy_j",
            "SP": "target_entropy_j_k",
            "SV": "target_entropy_j_k",
        }[kind]
        assigned = getattr(problem, field)
        if assigned is None:
            if kind in {"SP", "SV"}:
                raise InputError("SP and SV require an explicit total entropy.", field=field)
            # Condensed reactants carry their own storage-state enthalpy; only
            # gas reactants need the reactant temperature.
            records = [(item, get_reactant(item.species)) for item in problem.reactants]
            temperature = 0.0
            if not all(isinstance(species, CondensedReactant) for _, species in records):
                temperature = _required_positive(
                    problem.reactant_temperature_k, "reactant_temperature_k"
                )
            offset = UNIVERSAL_GAS_CONSTANT_J_MOL_K * temperature if kind == "UV" else 0.0
            terms = []
            for item, species in records:
                if isinstance(species, CondensedReactant):
                    value = species.enthalpy_j_mol
                else:
                    value = species.properties(temperature).enthalpy_molar_j_mol - offset
                terms.append(item.moles * value)
            assigned = fsum(terms)
        if not isfinite(assigned):
            raise DomainError(f"{field} must be finite.", field=field)
        return assigned

    def _result(
        self,
        kind: str,
        state: GasEquilibrium,
        inventory: dict[str, Fraction],
        initial_mass: float,
        *,
        temperature_iterations: int,
        volume_target: float | None,
        energy_target: float | None,
        entropy_target: float | None,
    ) -> EquilibriumResult:
        t, p = state.temperature, state.pressure
        items = tuple(zip(state.species, state.properties, state.amounts, strict=True))
        total = fsum(state.amounts)
        mass = _required_positive(
            fsum(n * species.molecular_mass_kg_mol for species, _, n in items), "product_mass"
        )
        universal_r = UNIVERSAL_GAS_CONSTANT_J_MOL_K
        r = universal_r * (total / mass)
        rt = universal_r * t
        volume = (total / p) * rt
        if not isfinite(volume) or volume <= 0.0:
            raise DomainError("Equilibrium volume exceeds the SI float range.", field="volume_m3")
        h = state.energy(internal=False)
        u = state.energy(internal=True)
        s = state.entropy()
        cp = fsum(n * props.cp_molar_j_mol_k for _, props, n in items) / mass
        cv = cp - r
        cp_eq, species_d_t = state.temperature_response(at_pressure=True)
        cv_eq, _ = state.temperature_response(at_pressure=False)
        cp_eq /= mass
        cv_eq /= mass
        if cp_eq < cp * (1.0 - 5.0e-9) or cv_eq < cv * (1.0 - 5.0e-9):
            raise ConvergenceError(
                "Equilibrium heat capacity fell below its frozen limit.",
                code="equilibrium_response_stability",
            )
        response = EquilibriumThermalResponse.from_log_volume_derivatives(
            cp=cp_eq,
            cv=cv_eq,
            temperature=t,
            pressure=p,
            specific_volume=volume / mass,
            temperature_derivative=1.0 + (fsum(species_d_t) / total) * t,
            pressure_derivative=fsum(state.log_pressure_amount_response()) / total - 1.0,
        )
        rows = tuple(
            EquilibriumSpeciesAmount(
                item.key, n, n / total, (n * item.molecular_mass_kg_mol) / mass
            )
            for item, _, n in sorted(items, key=lambda row: -row[2])
            if n > 0 and n / total > 0
        )
        element_residual = max(
            abs(
                fsum(n * dict(item.formula).get(element, 0.0) for item, _, n in items)
                / float(target)
                - 1.0
            )
            for element, target in inventory.items()
        )
        mass_residual = abs(mass / initial_mass - 1.0)
        energy_relative = (
            None
            if energy_target is None
            else (
                abs((u if kind == "UV" else h) - energy_target)
                / max(abs(energy_target), 300.0 * universal_r * float(max(inventory.values())))
            )
        )
        entropy_relative = (
            None
            if entropy_target is None
            else (
                abs(s - entropy_target)
                / max(abs(entropy_target), universal_r * float(max(inventory.values())))
            )
        )
        residuals = EquilibriumResiduals(
            element_residual,
            abs(fsum(row.mole_fraction for row in rows) - 1.0),
            energy_relative,
            None if volume_target is None else abs(volume / volume_target - 1.0),
            entropy_relative,
            mass_residual,
        )
        checks = (
            state.balance_residual,
            state.stationarity_residual_rt,
            element_residual,
            mass_residual,
            residuals.mole_fraction_sum,
            energy_relative or 0.0,
            entropy_relative or 0.0,
            residuals.volume_relative or 0.0,
        )
        if any(not isfinite(check) or check > self.residual_tolerance for check in checks):
            raise ConvergenceError(
                "Equilibrium result failed its conservation or stationarity audit.",
                code="equilibrium_closure_failure",
                details={
                    "element": element_residual,
                    "mass": mass_residual,
                    "energy": energy_relative,
                    "entropy": entropy_relative,
                    "volume": residuals.volume_relative,
                },
            )
        if not all(isfinite(value) for value in (h, u, s, h - t * s, u - t * s, cp_eq, cv_eq)):
            raise DomainError("Equilibrium properties exceed the SI float range.")
        return EquilibriumResult(
            schema_version="1.0",
            provider=self.name,
            provider_version=self.version,
            problem_type=kind,
            temperature_k=t,
            pressure_pa=p,
            total_moles=total,
            total_mass_kg=mass,
            molecular_mass_kg_mol=mass / total,
            gas_constant_j_kg_k=r,
            cp_j_kg_k=cp,
            cv_j_kg_k=cv,
            gamma=cp / cv,
            enthalpy_j=h,
            internal_energy_j=u,
            entropy_j_k=s,
            species=rows,
            element_moles=tuple((element, float(target)) for element, target in inventory.items()),
            residuals=residuals,
            convergence=EquilibriumConvergence(
                True, state.iterations, temperature_iterations, 0, max(checks)
            ),
            assumptions=(
                "ideal-gas mixture",
                "bundled gas-phase NASA Glenn species",
                "cp, cv and gamma describe frozen composition",
            ),
            warnings=(
                WarningMessage(
                    code="experimental_equilibrium_provider",
                    message="The local equilibrium provider is qualified for the bundled ideal-gas species.",
                ),
            ),
            source="Gordon and McBride, NASA RP-1311; NASA/TP-2002-211556",
            source_url="https://ntrs.nasa.gov/citations/19950013764",
            volume_m3=volume,
            gibbs_energy_j=h - t * s,
            helmholtz_energy_j=u - t * s,
            optimality=EquilibriumOptimality(
                state.balance_residual,
                state.stationarity_residual_rt,
                state.excluded_species,
                tuple(item.key for item, _, amount in items if amount / total == 0.0),
            ),
            thermal_response=response,
        )
