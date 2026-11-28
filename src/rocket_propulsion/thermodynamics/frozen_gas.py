"""Thermodynamic states and adiabatic processes for frozen ideal-gas mixtures."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from math import exp, isfinite, log, sqrt, ulp
from typing import TYPE_CHECKING

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.numerics import solve_bracketed_newton

if TYPE_CHECKING:
    from rocket_propulsion.thermochemistry.mixtures import Mixture, MixtureProperties


@dataclass(frozen=True, slots=True)
class FrozenGasChemicalPotential:
    species: str
    mole_fraction: float
    chemical_potential_j_mol: float


@dataclass(frozen=True, slots=True)
class FrozenGasState:
    """SI state, potentials and caloric response for one fixed composition."""

    temperature_k: float
    pressure_pa: float
    density_kg_m3: float
    specific_volume_m3_kg: float
    molecular_mass_kg_mol: float
    gas_constant_j_kg_k: float
    enthalpy_j_kg: float
    internal_energy_j_kg: float
    entropy_j_kg_k: float
    gibbs_energy_j_kg: float
    helmholtz_energy_j_kg: float
    cp_j_kg_k: float
    cv_j_kg_k: float
    gamma: float
    speed_of_sound_m_s: float
    dcp_dt_j_kg_k2: float
    dp_drho_at_t_pa_m3_kg: float
    dp_dt_at_rho_pa_k: float
    ds_dp_at_t_j_kg_k_pa: float
    ds_dt_at_rho_j_kg_k2: float
    isothermal_compressibility_1_pa: float
    isentropic_compressibility_1_pa: float
    thermal_expansion_1_k: float
    fundamental_derivative: float
    chemical_potentials: tuple[FrozenGasChemicalPotential, ...]


@dataclass(frozen=True, slots=True)
class FrozenGasProcess:
    """Adiabatic pressure change with enthalpy-based isentropic efficiency."""

    process: str
    efficiency: float
    inlet: FrozenGasState
    isentropic_outlet: FrozenGasState
    outlet: FrozenGasState
    specific_work_input_j_kg: float
    entropy_generation_j_kg_k: float


def _positive(value: float, field: str) -> float:
    if not isfinite(value) or value <= 0:
        raise DomainError(f"{field} must be finite and positive.", field=field)
    return value


def _pressure_from_log(value: float) -> float:
    try:
        pressure = exp(value)
    except OverflowError as error:
        raise DomainError("The reconstructed pressure exceeds the SI float range.") from error
    return _positive(pressure, "pressure_pa")


def _temperature_root(
    mixture: Mixture,
    target: float,
    value_and_slope: Callable[[MixtureProperties], tuple[float, float]],
) -> float:
    def calculate(temperature: float) -> tuple[float, float]:
        return value_and_slope(mixture.properties(temperature))

    lo, hi = mixture.minimum_temperature_k, mixture.maximum_temperature_k
    first = calculate(lo)[0]
    last = calculate(hi)[0]
    endpoint_tolerance = 8.0 * max(ulp(first), ulp(last), ulp(target))
    if abs(target - first) <= endpoint_tolerance:
        return lo
    if abs(target - last) <= endpoint_tolerance:
        return hi
    if not first <= target <= last:
        raise DomainError(
            "The frozen gas target is outside the available temperature range.",
            code="frozen_state_not_bracketed",
            details={"target": target, "minimum": first, "maximum": last},
        )
    scale = max(abs(last - first), abs(target), 1.0e-300)

    def evaluate(temperature: float) -> tuple[float, float]:
        value, slope = calculate(temperature)
        return (value - target) / scale, slope / scale

    return solve_bracketed_newton(evaluate, lo, hi, residual_tolerance=5.0e-13).value


_KNOWN_FIELDS = {
    "TP": {"temperature_k", "pressure_pa"},
    "TD": {"temperature_k", "density_kg_m3"},
    "PH": {"pressure_pa", "enthalpy_j_kg"},
    "PS": {"pressure_pa", "entropy_j_kg_k"},
    "DU": {"density_kg_m3", "internal_energy_j_kg"},
    "DS": {"density_kg_m3", "entropy_j_kg_k"},
    "HS": {"enthalpy_j_kg", "entropy_j_kg_k"},
}


def complete_frozen_gas_state(
    mixture: Mixture,
    *,
    input_pair: str = "TP",
    temperature_k: float | None = None,
    pressure_pa: float | None = None,
    density_kg_m3: float | None = None,
    enthalpy_j_kg: float | None = None,
    internal_energy_j_kg: float | None = None,
    entropy_j_kg_k: float | None = None,
) -> FrozenGasState:
    """Complete an ideal gas from TP, TD, PH, PS, DU, DS or HS in SI."""

    from rocket_propulsion.thermochemistry.mixtures import REFERENCE_PRESSURE_PA
    from rocket_propulsion.thermochemistry.nasa_polynomials import UNIVERSAL_GAS_CONSTANT_J_MOL_K

    pair = input_pair.strip().upper()
    if pair not in _KNOWN_FIELDS:
        raise InputError(
            "Unknown frozen gas input pair.",
            field="input_pair",
            details={"pairs": list(_KNOWN_FIELDS)},
        )
    inputs = {
        "temperature_k": temperature_k,
        "pressure_pa": pressure_pa,
        "density_kg_m3": density_kg_m3,
        "enthalpy_j_kg": enthalpy_j_kg,
        "internal_energy_j_kg": internal_energy_j_kg,
        "entropy_j_kg_k": entropy_j_kg_k,
    }
    supplied = {name for name, value in inputs.items() if value is not None}
    if supplied != _KNOWN_FIELDS[pair]:
        raise InputError(
            "Supply exactly the two quantities selected by input_pair.",
            field="input_pair",
            details={"required": sorted(_KNOWN_FIELDS[pair]), "supplied": sorted(supplied)},
        )
    for name, value in inputs.items():
        if value is not None and not isfinite(value):
            raise DomainError(f"{name} must be finite.", field=name)
    for name in ("temperature_k", "pressure_pa", "density_kg_m3"):
        value = inputs[name]
        if value is not None:
            _positive(value, name)

    molecular_mass = _positive(mixture.molecular_mass_kg_mol, "molecular_mass_kg_mol")
    r = UNIVERSAL_GAS_CONSTANT_J_MOL_K / molecular_mass
    ref_log_pressure = log(REFERENCE_PRESSURE_PA)

    def enthalpy(state: MixtureProperties) -> tuple[float, float]:
        return state.enthalpy_j_kg, state.cp_j_kg_k

    if pair in {"PH", "HS"}:
        assert enthalpy_j_kg is not None
        temperature_k = _temperature_root(mixture, enthalpy_j_kg, enthalpy)
    elif pair == "DU":
        assert internal_energy_j_kg is not None
        temperature_k = _temperature_root(
            mixture,
            internal_energy_j_kg,
            lambda state: (state.enthalpy_j_kg - r * state.temperature_k, state.cv_j_kg_k),
        )
    elif pair in {"PS", "DS"}:
        assert entropy_j_kg_k is not None
        if pair == "PS":
            assert pressure_pa is not None
            entropy_reference = entropy_j_kg_k + r * (log(pressure_pa) - ref_log_pressure)
            temperature_k = _temperature_root(
                mixture,
                entropy_reference,
                lambda state: (state.entropy_j_kg_k, state.cp_j_kg_k / state.temperature_k),
            )
        else:
            assert density_kg_m3 is not None
            pressure_offset = log(density_kg_m3) + log(r) - ref_log_pressure
            temperature_k = _temperature_root(
                mixture,
                entropy_j_kg_k + r * pressure_offset,
                lambda state: (
                    state.entropy_j_kg_k - r * log(state.temperature_k),
                    state.cv_j_kg_k / state.temperature_k,
                ),
            )

    assert temperature_k is not None
    if pressure_pa is None:
        if density_kg_m3 is not None:
            pressure_pa = _positive(density_kg_m3 * (r * temperature_k), "pressure_pa")
        else:
            assert entropy_j_kg_k is not None
            reference = mixture.properties(temperature_k)
            pressure_pa = _pressure_from_log(
                ref_log_pressure + (reference.entropy_j_kg_k - entropy_j_kg_k) / r
            )
    properties = mixture.properties(temperature_k, pressure_pa=pressure_pa)
    rt = r * temperature_k
    density = _positive(pressure_pa / rt, "density_kg_m3")
    entropy = properties.entropy_j_kg_k
    h = properties.enthalpy_j_kg
    u = h - rt
    cp_derivative = mixture.cp_temperature_derivative(temperature_k)
    gamma = properties.gamma
    gamma_derivative = -(r / properties.cv_j_kg_k) * (cp_derivative / properties.cv_j_kg_k)
    log_pressure_ratio = log(pressure_pa) - ref_log_pressure
    potentials = []
    for component in mixture.components:
        pure = component.species.properties(temperature_k)
        standard = pure.enthalpy_molar_j_mol - temperature_k * pure.entropy_molar_j_mol_k
        potential = standard + UNIVERSAL_GAS_CONSTANT_J_MOL_K * temperature_k * (
            log(component.mole_fraction) + log_pressure_ratio
        )
        potentials.append(
            FrozenGasChemicalPotential(component.species.key, component.mole_fraction, potential)
        )
    specific_volume = 1.0 / density
    inverse_pressure = 1.0 / pressure_pa
    response = (r * inverse_pressure, inverse_pressure, inverse_pressure / gamma)
    if not all(isfinite(value) for value in (specific_volume, *response)):
        raise DomainError("The frozen gas state exceeds the SI float range.")
    return FrozenGasState(
        temperature_k=temperature_k,
        pressure_pa=pressure_pa,
        density_kg_m3=density,
        specific_volume_m3_kg=specific_volume,
        molecular_mass_kg_mol=properties.molecular_mass_kg_mol,
        gas_constant_j_kg_k=r,
        enthalpy_j_kg=h,
        internal_energy_j_kg=u,
        entropy_j_kg_k=entropy,
        gibbs_energy_j_kg=h - temperature_k * entropy,
        helmholtz_energy_j_kg=u - temperature_k * entropy,
        cp_j_kg_k=properties.cp_j_kg_k,
        cv_j_kg_k=properties.cv_j_kg_k,
        gamma=gamma,
        speed_of_sound_m_s=sqrt(gamma * rt),
        dcp_dt_j_kg_k2=cp_derivative,
        dp_drho_at_t_pa_m3_kg=rt,
        dp_dt_at_rho_pa_k=pressure_pa / temperature_k,
        ds_dp_at_t_j_kg_k_pa=-response[0],
        ds_dt_at_rho_j_kg_k2=properties.cv_j_kg_k / temperature_k,
        isothermal_compressibility_1_pa=response[1],
        isentropic_compressibility_1_pa=response[2],
        thermal_expansion_1_k=1.0 / temperature_k,
        fundamental_derivative=1.0
        + 0.5 * (gamma - 1.0) * (1.0 + temperature_k * gamma_derivative / gamma),
        chemical_potentials=tuple(potentials),
    )


def calculate_frozen_gas_process(
    mixture: Mixture,
    *,
    inlet_temperature_k: float,
    inlet_pressure_pa: float,
    outlet_pressure_pa: float,
    efficiency: float = 1.0,
) -> FrozenGasProcess:
    """Apply a pressure change at frozen composition using the first and second laws."""

    if not isfinite(efficiency) or not 0.0 < efficiency <= 1.0:
        raise DomainError("Efficiency must be in (0, 1].", field="efficiency")
    inlet = complete_frozen_gas_state(
        mixture, temperature_k=inlet_temperature_k, pressure_pa=inlet_pressure_pa
    )
    if outlet_pressure_pa == inlet_pressure_pa:
        return FrozenGasProcess("unchanged", efficiency, inlet, inlet, inlet, 0.0, 0.0)
    ideal = complete_frozen_gas_state(
        mixture,
        input_pair="PS",
        pressure_pa=outlet_pressure_pa,
        entropy_j_kg_k=inlet.entropy_j_kg_k,
    )
    increase = outlet_pressure_pa > inlet_pressure_pa
    ideal_delta = ideal.enthalpy_j_kg - inlet.enthalpy_j_kg
    actual_delta = ideal_delta / efficiency if increase else ideal_delta * efficiency
    outlet = (
        ideal
        if efficiency == 1.0
        else complete_frozen_gas_state(
            mixture,
            input_pair="PH",
            pressure_pa=outlet_pressure_pa,
            enthalpy_j_kg=inlet.enthalpy_j_kg + actual_delta,
        )
    )
    entropy_generation = outlet.entropy_j_kg_k - inlet.entropy_j_kg_k
    if entropy_generation < -5.0e-9:
        raise DomainError("Adiabatic process violates the entropy inequality.")
    process = (
        "compression"
        if increase
        else "expansion"
        if outlet_pressure_pa < inlet_pressure_pa
        else "unchanged"
    )
    return FrozenGasProcess(
        process,
        efficiency,
        inlet,
        ideal,
        outlet,
        outlet.enthalpy_j_kg - inlet.enthalpy_j_kg,
        max(0.0, entropy_generation),
    )
