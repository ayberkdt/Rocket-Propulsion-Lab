"""Closed homogeneous ideal-gas reactor histories using optional Cantera."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from importlib import import_module
from itertools import pairwise
from math import fsum, isfinite
from pathlib import Path

from rocket_propulsion.core.errors import (
    ConvergenceError,
    DomainError,
    FeatureUnavailableError,
    InputError,
)

_MECHANISM = "gri30.yaml"
_SOURCE = "https://cantera.org/3.2/python/zerodim.html"


@dataclass(frozen=True, slots=True)
class ReactorState:
    """One finite-rate reactor sample on a unit-mass basis."""

    time_s: float
    temperature_k: float
    pressure_pa: float
    specific_volume_m3_kg: float
    enthalpy_j_kg: float
    internal_energy_j_kg: float
    heat_transfer_j_kg: float
    mass_fractions: tuple[tuple[str, float], ...]


@dataclass(frozen=True, slots=True)
class ReactorResiduals:
    """Maximum residuals over all requested reactor samples."""

    mass_relative: float
    element_mass_fraction_absolute: float
    mass_fraction_sum_absolute: float
    negative_mass_fraction_absolute: float
    boundary_relative: float
    energy_relative: float | None
    temperature_relative: float | None


@dataclass(frozen=True, slots=True)
class FiniteRateReactorResult:
    """A versioned sample history with mechanism and integrator provenance."""

    schema_version: str
    constraint: str
    thermal_mode: str
    provider: str
    provider_version: str
    mechanism: str
    mechanism_sha256: str
    source_url: str
    relative_tolerance: float
    absolute_tolerance: float
    integrator_steps: int
    states: tuple[ReactorState, ...]
    residuals: ReactorResiduals


def _cantera():
    try:
        cantera = import_module("cantera")
    except ImportError as error:
        raise FeatureUnavailableError(
            "Finite-rate combustion requires Cantera 3.2. Install the kinetics extra."
        ) from error
    if cantera.__version__.split(".")[:2] != ["3", "2"]:
        raise FeatureUnavailableError("Finite-rate combustion requires Cantera 3.2.x.")
    return cantera


def finite_rate_available() -> bool:
    """Check that the supported backend and its packaged mechanism are available."""
    try:
        cantera = _cantera()
    except FeatureUnavailableError:
        return False
    return (Path(cantera.__file__).resolve().parent / "data" / _MECHANISM).is_file()


def solve_finite_rate_reactor(
    composition: Mapping[str, float],
    *,
    temperature_k: float,
    pressure_pa: float,
    sample_times_s: tuple[float, ...],
    basis: str = "mole",
    constraint: str = "constant_volume",
    thermal_mode: str = "adiabatic",
    relative_tolerance: float = 1.0e-9,
    absolute_tolerance: float = 1.0e-15,
) -> FiniteRateReactorResult:
    """Integrate a closed, well-mixed reactor with the packaged GRI 3.0 data.

    Volume or pressure remains fixed. The temperature either evolves
    adiabatically or is maintained at its initial set point. The history
    includes the initial state in addition to the requested positive times.
    """
    constraint = constraint.strip().lower()
    thermal_mode = thermal_mode.strip().lower()
    basis = basis.strip().lower()
    choices = (
        ("constraint", constraint, {"constant_volume", "constant_pressure"}),
        ("thermal_mode", thermal_mode, {"adiabatic", "isothermal"}),
        ("basis", basis, {"mole", "mass"}),
    )
    for field, choice, valid in choices:
        if choice not in valid:
            raise InputError(
                f"Unsupported reactor {field}.",
                field=field,
                details={"supported": sorted(valid)},
            )
    for field, value in (("temperature_k", temperature_k), ("pressure_pa", pressure_pa)):
        if not isfinite(value) or value <= 0.0:
            raise DomainError(f"{field} must be finite and positive.", field=field)
    for field, value, maximum in (
        ("relative_tolerance", relative_tolerance, 1.0e-5),
        ("absolute_tolerance", absolute_tolerance, 1.0e-8),
    ):
        if not isfinite(value) or not 0.0 < value <= maximum:
            raise DomainError(f"{field} must be in (0, {maximum:g}].", field=field)
    if (
        not 1 <= len(sample_times_s) <= 300
        or any(not isfinite(time) or time <= 0.0 for time in sample_times_s)
        or any(a >= b for a, b in pairwise(sample_times_s))
    ):
        raise InputError(
            "Supply one to 300 strictly increasing positive sample times.",
            field="sample_times_s",
        )
    if (
        not composition
        or any(not isfinite(value) or not 0.0 <= value <= 1.0 for value in composition.values())
        or abs(fsum(composition.values()) - 1.0) > 1.0e-9
    ):
        raise DomainError(
            "Reactor fractions must be finite, nonnegative and sum to one.", field="composition"
        )

    ct = _cantera()
    path = Path(ct.__file__).resolve().parent / "data" / _MECHANISM
    try:
        mechanism_digest = sha256(path.read_bytes()).hexdigest()
        gas = ct.Solution(str(path), transport_model=None)
    except (OSError, ct.CanteraError) as error:
        raise FeatureUnavailableError(
            "Cantera's packaged GRI 3.0 mechanism is unavailable."
        ) from error
    if not gas.min_temp <= temperature_k <= gas.max_temp:
        raise DomainError(
            "Initial temperature is outside the mechanism's shared thermodynamic range.",
            field="temperature_k",
            details={"minimum_k": gas.min_temp, "maximum_k": gas.max_temp},
        )
    fractions: dict[str, float] = {}
    for key, value in composition.items():
        try:
            name = gas.species_name(gas.species_index(key))
        except (ValueError, ct.CanteraError) as error:
            raise InputError(
                "Species is absent from the reactor mechanism.",
                field="composition",
                details={"species": key},
            ) from error
        fractions[name] = fractions.get(name, 0.0) + value
    try:
        if basis == "mole":
            gas.TPX = temperature_k, pressure_pa, fractions
        else:
            gas.TPY = temperature_k, pressure_pa, fractions
        at_pressure = constraint == "constant_pressure"
        adiabatic = thermal_mode == "adiabatic"
        reactor_type = ct.IdealGasConstPressureReactor if at_pressure else ct.IdealGasReactor
        reactor = reactor_type(gas, clone=True, energy="on" if adiabatic else "off")
        reactor.volume = 1.0 / gas.density
        network = ct.ReactorNet([reactor])
        network.rtol = relative_tolerance
        network.atol = absolute_tolerance
        network.max_steps = 20_000
    except (ct.CanteraError, OverflowError, ZeroDivisionError) as error:
        raise DomainError("Initial reactor state cannot be represented.") from error

    inlet_mass = reactor.mass
    inlet_boundary = pressure_pa if at_pressure else reactor.volume
    inlet_energy = gas.enthalpy_mass if at_pressure else gas.int_energy_mass
    element_names = tuple(gas.element_names)
    initial_elements = tuple(gas.elemental_mass_fraction(key) for key in element_names)
    names = tuple(gas.species_names)
    state_history = []
    maxima = [0.0] * 5
    maximum_negative_fraction = 0.0
    negative_fraction_limit = max(1.0e-12, 100.0 * absolute_tolerance)
    closure_limit = max(1.0e-8, 30.0 * relative_tolerance, 100.0 * absolute_tolerance)
    for time in (0.0, *sample_times_s):
        if time > 0.0:
            try:
                reached = network.advance(time)
            except ct.CanteraError as error:
                raise ConvergenceError(
                    "Cantera could not reach the requested reactor sample.",
                    code="reactor_integration_failure",
                    details={"time_s": time},
                ) from error
            if reached != time:
                raise ConvergenceError(
                    "Cantera did not advance to the exact requested sample.",
                    code="reactor_integration_failure",
                    details={"time_s": time},
                )
        state = reactor.phase
        if not gas.min_temp - 1.0e-8 <= state.T <= gas.max_temp + 1.0e-8:
            raise DomainError(
                "A reactor sample is outside the mechanism's shared thermodynamic range.",
                code="reactor_temperature_out_of_range",
                details={"time_s": time, "minimum_k": gas.min_temp, "maximum_k": gas.max_temp},
            )
        mass_fractions = tuple(map(float, state.Y))
        negative_fraction = max(0.0, -min(mass_fractions))
        elements = tuple(state.elemental_mass_fraction(key) for key in element_names)
        boundary = state.P if at_pressure else reactor.volume
        energy = state.enthalpy_mass if at_pressure else state.int_energy_mass
        heat = 0.0 if adiabatic else energy - inlet_energy
        energy_scale = max(abs(energy), abs(inlet_energy), state.cp_mass * state.T)
        residuals = (
            abs(reactor.mass / inlet_mass - 1.0),
            max(
                abs(actual - initial)
                for actual, initial in zip(elements, initial_elements, strict=True)
            ),
            abs(fsum(mass_fractions) - 1.0),
            abs(boundary / inlet_boundary - 1.0),
            abs(energy - inlet_energy) / energy_scale
            if adiabatic
            else abs(state.T / temperature_k - 1.0),
        )
        specific_volume = 1.0 / state.density
        if (
            not all(
                isfinite(value)
                for value in (
                    state.P,
                    state.enthalpy_mass,
                    state.int_energy_mass,
                    specific_volume,
                    heat,
                    *mass_fractions,
                )
            )
            or negative_fraction > negative_fraction_limit
            or any(not isfinite(value) or value > closure_limit for value in residuals)
        ):
            raise ConvergenceError(
                "Finite-rate reactor state failed its conservation audit.",
                code="reactor_closure_failure",
                details={"time_s": time},
            )
        maxima = [
            max(previous, current) for previous, current in zip(maxima, residuals, strict=True)
        ]
        maximum_negative_fraction = max(maximum_negative_fraction, negative_fraction)
        if negative_fraction:
            mass_fractions = tuple(max(0.0, fraction) for fraction in mass_fractions)
            total = fsum(mass_fractions)
            mass_fractions = tuple(fraction / total for fraction in mass_fractions)
        state_history.append(
            ReactorState(
                time_s=time,
                temperature_k=state.T,
                pressure_pa=state.P,
                specific_volume_m3_kg=specific_volume,
                enthalpy_j_kg=state.enthalpy_mass,
                internal_energy_j_kg=state.int_energy_mass,
                heat_transfer_j_kg=heat,
                mass_fractions=tuple(zip(names, mass_fractions, strict=True)),
            )
        )

    return FiniteRateReactorResult(
        schema_version="1.0",
        constraint=constraint,
        thermal_mode=thermal_mode,
        provider="Cantera",
        provider_version=ct.__version__,
        mechanism=_MECHANISM,
        mechanism_sha256=mechanism_digest,
        source_url=_SOURCE,
        relative_tolerance=relative_tolerance,
        absolute_tolerance=absolute_tolerance,
        integrator_steps=int(network.solver_stats["steps"]),
        states=tuple(state_history),
        residuals=ReactorResiduals(
            mass_relative=maxima[0],
            element_mass_fraction_absolute=maxima[1],
            mass_fraction_sum_absolute=maxima[2],
            negative_mass_fraction_absolute=maximum_negative_fraction,
            boundary_relative=maxima[3],
            energy_relative=maxima[4] if adiabatic else None,
            temperature_relative=maxima[4] if not adiabatic else None,
        ),
    )
