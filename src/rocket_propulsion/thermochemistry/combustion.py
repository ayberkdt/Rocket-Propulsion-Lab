"""Gas-phase combustion balances with an interchangeable equilibrium solver."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import fsum, isfinite

from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError

from .equilibrium import (
    EquilibriumProblem,
    EquilibriumProvider,
    EquilibriumResult,
    LocalEquilibriumProvider,
)
from .mixtures import Mixture
from .nasa_polynomials import UNIVERSAL_GAS_CONSTANT_J_MOL_K
from .species import get_species


@dataclass(frozen=True, slots=True, kw_only=True)
class CombustionStream:
    """One ideal-gas inlet with an extensive mass and its own temperature."""

    mixture: Mixture
    mass_kg: float
    temperature_k: float

    @classmethod
    def from_moles(cls, amounts: Mapping[str, float], *, temperature_k: float) -> CombustionStream:
        """Create a stream from positive species amounts in moles."""
        if not amounts:
            raise InputError("At least one species amount is required.", field="moles")
        species_amounts: dict[str, list[float]] = {}
        masses = []
        for key, raw_amount in amounts.items():
            try:
                amount = float(raw_amount)
            except (TypeError, ValueError, OverflowError) as error:
                raise InputError("Species amount must be numeric.", field="moles") from error
            if not isfinite(amount) or amount <= 0.0:
                raise DomainError("Species amount must be finite and positive.", field="moles")
            species = get_species(key)
            species_amounts.setdefault(species.key, []).append(amount)
            masses.append(amount * species.molecular_mass_kg_mol)
        try:
            species_moles = {key: fsum(values) for key, values in species_amounts.items()}
            total = fsum(species_moles.values())
            mass = fsum(masses)
        except OverflowError as error:
            raise DomainError("Stream mole amounts exceed the floating-point range.") from error
        mixture = Mixture.from_fractions(
            {key: value / total for key, value in species_moles.items()}
        )
        return cls(mixture=mixture, mass_kg=mass, temperature_k=temperature_k)


@dataclass(frozen=True, slots=True)
class CombustionInlet:
    """Inlet inventory and energy on the same reference as the product solve."""

    mass_kg: float
    temperature_k: float
    species_moles: tuple[tuple[str, float], ...]
    enthalpy_j: float
    internal_energy_j: float


@dataclass(frozen=True, slots=True)
class CombustionResiduals:
    """Closure checks against the inlet inventory and the prescribed state."""

    mass_relative: float
    element_relative: float
    boundary_relative: float
    ideal_gas_relative: float
    energy_balance_j: float | None
    energy_relative: float | None
    outlet_temperature_relative: float | None


@dataclass(frozen=True, slots=True)
class CombustionResult:
    """Equilibrium product state with an auditable first-law balance."""

    schema_version: str
    product_set: str
    energy_basis: str
    heat_transfer_j: float
    heat_transfer_j_kg_inlet: float
    heat_is_prescribed: bool
    inlet_mass_kg: float
    inlet_moles: float
    inlet_enthalpy_j: float
    inlet_internal_energy_j: float
    inlets: tuple[CombustionInlet, ...]
    products: EquilibriumResult
    residuals: CombustionResiduals


def _inlet(stream: CombustionStream) -> CombustionInlet:
    if not isfinite(stream.mass_kg) or stream.mass_kg <= 0.0:
        raise DomainError("Inlet mass must be finite and positive.", field="mass_kg")
    if not isfinite(stream.temperature_k) or stream.temperature_k <= 0.0:
        raise DomainError("Inlet temperature must be finite and positive.", field="temperature_k")
    if not stream.mixture.components:
        raise InputError("Inlet composition must contain at least one species.", field="streams")

    # Enthalpy is pressure independent for an ideal gas, even for inlets
    # that are subsequently mixed at different temperatures.
    total_moles = stream.mass_kg / stream.mixture.molecular_mass_kg_mol
    species_moles = tuple(
        (component.species.key, total_moles * component.mole_fraction)
        for component in stream.mixture.components
    )
    if not all(isfinite(value) and value > 0.0 for _, value in species_moles):
        raise DomainError("Inlet mole amounts exceed the floating-point range.", field="streams")
    enthalpy = stream.mixture.properties(stream.temperature_k).enthalpy_j_kg * stream.mass_kg
    internal_energy = enthalpy - total_moles * (
        UNIVERSAL_GAS_CONSTANT_J_MOL_K * stream.temperature_k
    )
    if not isfinite(enthalpy) or not isfinite(internal_energy):
        raise DomainError("Inlet energy exceeds the floating-point range.", field="streams")
    return CombustionInlet(
        mass_kg=stream.mass_kg,
        temperature_k=stream.temperature_k,
        species_moles=tuple(sorted(species_moles)),
        enthalpy_j=enthalpy,
        internal_energy_j=internal_energy,
    )


def _species_inventory(amounts: Iterable[tuple[str, float]]) -> tuple[dict[str, float], float]:
    atoms: dict[str, list[float]] = {}
    masses = []
    for key, moles in amounts:
        if moles == 0.0:
            continue
        species = get_species(key)
        masses.append(moles * species.molecular_mass_kg_mol)
        for element, coefficient in species.formula:
            atoms.setdefault(element, []).append(moles * coefficient)
    return {element: fsum(values) for element, values in atoms.items()}, fsum(masses)


def _product_candidates(
    product_set: str | None, candidates: tuple[str, ...] | None
) -> tuple[str, tuple[str, ...]]:
    if candidates is not None:
        if product_set is not None or not candidates:
            raise InputError(
                "Assign a named product_set or a non-empty candidate_species list.",
                field="candidate_species",
            )
        return "custom", candidates
    if product_set is not None and not isinstance(product_set, str):
        raise InputError("Field product_set must be a string.", field="product_set")
    selection = "standard" if product_set is None else product_set.strip().lower()
    core = ("H2", "O2", "H2O", "OH", "H", "O", "N2", "CO", "CO2", "CH4")
    standard = (*core, "N", "NO")
    groups = {
        "core": core,
        "standard": standard,
        "extended": (*standard, "NO2", "N2O", "HO2", "H2O2"),
    }
    if selection in groups:
        return selection, groups[selection]
    raise InputError(
        "Product set must be core, standard or extended.",
        field="product_set",
    )


def solve_combustion(
    streams: tuple[CombustionStream, ...],
    *,
    pressure_pa: float | None = None,
    volume_m3: float | None = None,
    heat_transfer_j: float | None = None,
    outlet_temperature_k: float | None = None,
    product_set: str | None = None,
    candidate_species: tuple[str, ...] | None = None,
    provider: EquilibriumProvider | None = None,
) -> CombustionResult:
    """Solve an HP, UV, TP or TV balance for gas-phase combustion.

    Assign exactly one of outlet pressure and fixed total volume. Assign
    heat into the system to solve its final temperature, or assign final
    temperature to find the required signed heat. Omitting both heat and
    temperature makes the system adiabatic. The pressure case assumes no
    shaft work or kinetic/potential energy change. The volume case represents
    the final equilibrium of a closed rigid vessel with a prescribed inventory.
    """
    if (pressure_pa is None) == (volume_m3 is None):
        raise InputError("Assign exactly one of pressure_pa and volume_m3.", field="boundary")
    if heat_transfer_j is not None and outlet_temperature_k is not None:
        raise InputError("Assign heat or outlet temperature.", field="outlet_temperature_k")
    if not streams:
        raise InputError("At least one combustion inlet stream is required.", field="streams")
    selection, candidates = _product_candidates(product_set, candidate_species)

    at_pressure = pressure_pa is not None
    boundary = pressure_pa if at_pressure else volume_m3
    assert boundary is not None
    boundary_field = "pressure_pa" if at_pressure else "volume_m3"
    if not isfinite(boundary) or boundary <= 0.0:
        raise DomainError(f"{boundary_field} must be finite and positive.", field=boundary_field)
    if outlet_temperature_k is not None and (
        not isfinite(outlet_temperature_k) or outlet_temperature_k <= 0.0
    ):
        raise DomainError(
            "Outlet temperature must be finite and positive.", field="outlet_temperature_k"
        )
    heat = 0.0 if heat_transfer_j is None else heat_transfer_j
    if not isfinite(heat):
        raise DomainError("Heat transfer must be finite.", field="heat_transfer_j")

    inlets = tuple(_inlet(stream) for stream in streams)
    amounts: dict[str, list[float]] = {}
    for inlet in inlets:
        for species, moles in inlet.species_moles:
            amounts.setdefault(species, []).append(moles)
    try:
        reactants = {species: fsum(moles) for species, moles in sorted(amounts.items())}
        inlet_mass = fsum(item.mass_kg for item in inlets)
        inlet_moles = fsum(reactants.values())
        inlet_h = fsum(item.enthalpy_j for item in inlets)
        inlet_u = fsum(item.internal_energy_j for item in inlets)
        inlet_energy = inlet_h if at_pressure else inlet_u
        target_energy = fsum((inlet_energy, heat))
        initial_atoms, _ = _species_inventory(reactants.items())
    except OverflowError as error:
        raise DomainError("Combined inlet inventory or energy exceeds the SI range.") from error

    if outlet_temperature_k is None:
        if at_pressure:
            problem = EquilibriumProblem.hp(
                reactants,
                pressure_pa=boundary,
                target_enthalpy_j=target_energy,
                candidate_species=candidates,
            )
        else:
            problem = EquilibriumProblem.uv(
                reactants,
                volume_m3=boundary,
                target_internal_energy_j=target_energy,
                candidate_species=candidates,
            )
    elif at_pressure:
        problem = EquilibriumProblem.tp(
            reactants,
            pressure_pa=boundary,
            temperature_k=outlet_temperature_k,
            candidate_species=candidates,
        )
    else:
        problem = EquilibriumProblem.tv(
            reactants,
            volume_m3=boundary,
            temperature_k=outlet_temperature_k,
            candidate_species=candidates,
        )

    active_provider = LocalEquilibriumProvider() if provider is None else provider
    products = active_provider.solve(problem)
    outlet_energy = products.enthalpy_j if at_pressure else products.internal_energy_j
    outlet_boundary = products.pressure_pa if at_pressure else products.volume_m3
    if (
        not products.convergence.converged
        or outlet_boundary is None
        or products.volume_m3 is None
        or not all(
            isfinite(value)
            for value in (
                outlet_energy,
                outlet_boundary,
                products.total_mass_kg,
                products.temperature_k,
                products.total_moles,
                products.volume_m3,
                products.pressure_pa,
            )
        )
        or min(
            products.total_moles, products.temperature_k, products.pressure_pa, products.volume_m3
        )
        <= 0.0
        or any(not isfinite(item.moles) or item.moles < 0.0 for item in products.species)
    ):
        raise ConvergenceError(
            "Equilibrium provider did not return a finite converged product state.",
            code="combustion_closure_failure",
        )
    energy_balance = energy_relative = temperature_relative = None
    try:
        final_atoms, final_mass = _species_inventory(
            (item.species, item.moles) for item in products.species
        )
        mass_relative = max(
            abs(products.total_mass_kg / inlet_mass - 1.0), abs(final_mass / inlet_mass - 1.0)
        )
        boundary_relative = abs(outlet_boundary / boundary - 1.0)
        ideal_gas_relative = abs(
            (products.volume_m3 / products.total_moles)
            * (products.pressure_pa / products.temperature_k)
            / UNIVERSAL_GAS_CONSTANT_J_MOL_K
            - 1.0
        )
        element_relative = max(
            abs(final_atoms.get(element, 0.0) / moles - 1.0)
            for element, moles in initial_atoms.items()
        )
        if outlet_temperature_k is None:
            energy_balance = fsum((outlet_energy, -inlet_energy, -heat))
            energy_scale = max(
                abs(target_energy),
                abs(outlet_energy),
                inlet_moles * UNIVERSAL_GAS_CONSTANT_J_MOL_K * 300.0,
            )
            energy_relative = abs(energy_balance) / energy_scale
        else:
            heat = fsum((outlet_energy, -inlet_energy))
            temperature_relative = abs(products.temperature_k / outlet_temperature_k - 1.0)
    except OverflowError as error:
        raise DomainError("Combustion energy balance exceeds the SI range.") from error
    heat_per_mass = heat / inlet_mass
    checks = (
        mass_relative,
        boundary_relative,
        ideal_gas_relative,
        element_relative,
        energy_relative if energy_relative is not None else temperature_relative,
    )
    # The provider enforces its own algorithm tolerance. A separate balance
    # audit also covers the rounded reports of external providers.
    if (
        final_atoms.keys() - initial_atoms.keys()
        or not isfinite(heat_per_mass)
        or any(
            value is None or not isfinite(value) or not 0.0 <= value <= 1.0e-3 for value in checks
        )
    ):
        raise ConvergenceError(
            "Combustion product state failed the specified balance.",
            code="combustion_closure_failure",
            details={
                "provider": products.provider,
                "problem_type": problem.problem_type,
                "residuals": {
                    "mass_relative": mass_relative,
                    "element_relative": element_relative,
                    "boundary_relative": boundary_relative,
                    "ideal_gas_relative": ideal_gas_relative,
                    "energy_relative": energy_relative,
                    "outlet_temperature_relative": temperature_relative,
                },
            },
        )

    return CombustionResult(
        schema_version="1.0",
        product_set=selection,
        energy_basis="enthalpy" if at_pressure else "internal_energy",
        heat_transfer_j=heat,
        heat_transfer_j_kg_inlet=heat_per_mass,
        heat_is_prescribed=outlet_temperature_k is None,
        inlet_mass_kg=inlet_mass,
        inlet_moles=inlet_moles,
        inlet_enthalpy_j=inlet_h,
        inlet_internal_energy_j=inlet_u,
        inlets=inlets,
        products=products,
        residuals=CombustionResiduals(
            mass_relative=mass_relative,
            element_relative=element_relative,
            boundary_relative=boundary_relative,
            ideal_gas_relative=ideal_gas_relative,
            energy_balance_j=energy_balance,
            energy_relative=energy_relative,
            outlet_temperature_relative=temperature_relative,
        ),
    )
