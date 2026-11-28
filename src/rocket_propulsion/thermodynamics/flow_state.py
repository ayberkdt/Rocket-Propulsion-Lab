"""Connections between static, total, and process thermodynamic states."""

from __future__ import annotations

from dataclasses import dataclass
from math import exp, expm1, isfinite, log1p, sqrt
from typing import TYPE_CHECKING

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.numerics import positive_log_ratio

from .frozen_gas import calculate_frozen_gas_process, complete_frozen_gas_state

if TYPE_CHECKING:
    from rocket_propulsion.thermochemistry import Mixture


@dataclass(frozen=True, slots=True)
class StagnationState:
    """Static and stagnation properties for adiabatic perfect-gas flow."""

    mach: float
    static_pressure_pa: float
    static_temperature_k: float
    static_density_kg_m3: float
    stagnation_pressure_pa: float
    stagnation_temperature_k: float
    stagnation_density_kg_m3: float
    speed_of_sound_m_s: float
    velocity_m_s: float
    dynamic_pressure_pa: float
    static_enthalpy_j_kg: float
    stagnation_enthalpy_j_kg: float


@dataclass(frozen=True, slots=True)
class IsentropicProcessResult:
    """Ideal and efficiency-corrected compression or expansion state."""

    process: str
    inlet_pressure_pa: float
    outlet_pressure_pa: float
    inlet_temperature_k: float
    ideal_outlet_temperature_k: float
    actual_outlet_temperature_k: float
    efficiency: float
    specific_work_j_kg: float
    entropy_change_j_kg_k: float


def _positive(value: float, label: str) -> None:
    if not isfinite(value) or value <= 0.0:
        raise DomainError(f"{label} must be finite and greater than zero.")


def calculate_stagnation_state(
    *,
    mach: float,
    static_pressure_pa: float,
    static_temperature_k: float,
    gamma: float = 1.4,
    gas_constant_j_kg_k: float = 287.05,
    mixture: Mixture | None = None,
) -> StagnationState:
    """Connect a static perfect-gas flow state to its stagnation state.

    Uses adiabatic, reversible relations and ``h0 = h + V²/2``. The dynamic
    pressure is the conventional ``rho V²/2`` and is not equal to stagnation
    pressure minus static pressure at finite Mach number.
    """

    if not isfinite(mach) or mach < 0.0:
        raise DomainError("Mach number must be finite and non-negative.", field="mach")
    for value, label in (
        (static_pressure_pa, "Static pressure"),
        (static_temperature_k, "Static temperature"),
        (gas_constant_j_kg_k, "Specific gas constant"),
    ):
        _positive(value, label)
    if not isfinite(gamma) or gamma <= 1.0:
        raise DomainError("Gamma must be finite and greater than one.")

    if mixture is not None:
        static = complete_frozen_gas_state(
            mixture,
            temperature_k=static_temperature_k,
            pressure_pa=static_pressure_pa,
        )
        velocity = mach * static.speed_of_sound_m_s
        total = (
            static
            if mach == 0.0
            else complete_frozen_gas_state(
                mixture,
                input_pair="HS",
                enthalpy_j_kg=static.enthalpy_j_kg + 0.5 * velocity * velocity,
                entropy_j_kg_k=static.entropy_j_kg_k,
            )
        )
        return StagnationState(
            mach,
            static_pressure_pa,
            static_temperature_k,
            static.density_kg_m3,
            total.pressure_pa,
            total.temperature_k,
            total.density_kg_m3,
            static.speed_of_sound_m_s,
            velocity,
            0.5 * static.density_kg_m3 * velocity * velocity,
            static.enthalpy_j_kg,
            total.enthalpy_j_kg,
        )

    increment = 0.5 * (gamma - 1.0) * mach * mach
    log_factor = log1p(increment)
    static_density = static_pressure_pa / (gas_constant_j_kg_k * static_temperature_k)
    stagnation_temperature = static_temperature_k * (1.0 + increment)
    try:
        stagnation_pressure = static_pressure_pa * exp(log_factor * gamma / (gamma - 1.0))
        stagnation_density = static_density * exp(log_factor / (gamma - 1.0))
    except OverflowError as error:
        raise DomainError("The stagnation state exceeds the SI float range.") from error
    speed_of_sound = sqrt(gamma * gas_constant_j_kg_k * static_temperature_k)
    velocity = mach * speed_of_sound
    if not all(
        isfinite(value)
        for value in (velocity, stagnation_temperature, stagnation_pressure, stagnation_density)
    ):
        raise DomainError("The stagnation state exceeds the SI float range.")
    cp = gamma * gas_constant_j_kg_k / (gamma - 1.0)
    return StagnationState(
        mach=mach,
        static_pressure_pa=static_pressure_pa,
        static_temperature_k=static_temperature_k,
        static_density_kg_m3=static_density,
        stagnation_pressure_pa=stagnation_pressure,
        stagnation_temperature_k=stagnation_temperature,
        stagnation_density_kg_m3=stagnation_density,
        speed_of_sound_m_s=speed_of_sound,
        velocity_m_s=velocity,
        dynamic_pressure_pa=0.5 * static_density * velocity * velocity,
        static_enthalpy_j_kg=cp * static_temperature_k,
        stagnation_enthalpy_j_kg=cp * stagnation_temperature,
    )


def calculate_isentropic_process(
    *,
    inlet_pressure_pa: float,
    outlet_pressure_pa: float,
    inlet_temperature_k: float,
    efficiency: float = 1.0,
    gamma: float = 1.4,
    gas_constant_j_kg_k: float = 287.05,
    mixture: Mixture | None = None,
) -> IsentropicProcessResult:
    """Calculate ideal and efficiency-corrected compression or expansion.

    Compressor efficiency is ``(T2s-T1)/(T2-T1)``. Turbine/nozzle efficiency is
    ``(T1-T2)/(T1-T2s)``. Specific work is positive for compression and negative
    for expansion under the work-input sign convention.
    """

    for value, label in (
        (inlet_pressure_pa, "Inlet pressure"),
        (outlet_pressure_pa, "Outlet pressure"),
        (inlet_temperature_k, "Inlet temperature"),
        (gas_constant_j_kg_k, "Specific gas constant"),
    ):
        _positive(value, label)
    if not isfinite(gamma) or gamma <= 1.0:
        raise DomainError("Gamma must be finite and greater than one.")
    if not isfinite(efficiency) or not 0.0 < efficiency <= 1.0:
        raise DomainError("Efficiency must be in the interval (0, 1].")
    if outlet_pressure_pa == inlet_pressure_pa:
        raise DomainError("Inlet and outlet pressures must differ.")

    if mixture is not None:
        state = calculate_frozen_gas_process(
            mixture,
            inlet_temperature_k=inlet_temperature_k,
            inlet_pressure_pa=inlet_pressure_pa,
            outlet_pressure_pa=outlet_pressure_pa,
            efficiency=efficiency,
        )
        return IsentropicProcessResult(
            state.process,
            inlet_pressure_pa,
            outlet_pressure_pa,
            inlet_temperature_k,
            state.isentropic_outlet.temperature_k,
            state.outlet.temperature_k,
            efficiency,
            state.specific_work_input_j_kg,
            state.entropy_generation_j_kg_k,
        )

    log_ratio = positive_log_ratio(outlet_pressure_pa, inlet_pressure_pa)
    log_ideal_temperature_ratio = log_ratio * (gamma - 1.0) / gamma
    try:
        ideal_change = expm1(log_ideal_temperature_ratio)
        ideal_temperature = inlet_temperature_k * exp(log_ideal_temperature_ratio)
    except OverflowError as error:
        raise DomainError("The isentropic outlet exceeds the SI float range.") from error
    compression = log_ratio > 0.0
    actual_change = ideal_change / efficiency if compression else ideal_change * efficiency
    if efficiency == 1.0:
        actual_temperature = ideal_temperature
        actual_log_temperature_ratio = log_ideal_temperature_ratio
    elif actual_change > -0.5:
        actual_temperature = inlet_temperature_k * (1.0 + actual_change)
        actual_log_temperature_ratio = log1p(actual_change)
    else:
        actual_temperature = (
            inlet_temperature_k * (1.0 - efficiency) + efficiency * ideal_temperature
        )
        actual_log_temperature_ratio = positive_log_ratio(actual_temperature, inlet_temperature_k)
    if not all(isfinite(value) and value > 0 for value in (ideal_temperature, actual_temperature)):
        raise DomainError("The isentropic outlet exceeds the SI float range.")
    cp = gamma * gas_constant_j_kg_k / (gamma - 1.0)
    return IsentropicProcessResult(
        process="compression" if compression else "expansion",
        inlet_pressure_pa=inlet_pressure_pa,
        outlet_pressure_pa=outlet_pressure_pa,
        inlet_temperature_k=inlet_temperature_k,
        ideal_outlet_temperature_k=ideal_temperature,
        actual_outlet_temperature_k=actual_temperature,
        efficiency=efficiency,
        specific_work_j_kg=cp * inlet_temperature_k * actual_change,
        entropy_change_j_kg_k=cp * actual_log_temperature_ratio - gas_constant_j_kg_k * log_ratio,
    )
