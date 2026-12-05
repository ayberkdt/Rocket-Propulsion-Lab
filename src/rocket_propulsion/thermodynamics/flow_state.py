"""Connections between static, stagnation and process thermodynamic states.

All relations assume a calorically perfect gas (constant ``cp``, ``cv`` and
``gamma``).

References
----------
.. [1] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
       Compressible Flow", NACA Report 1135, 1953,
       https://ntrs.nasa.gov/citations/19930091059
.. [2] NASA-ENGINESIM-THEORY. NASA Glenn Research Center, ideal gas turbine
       temperature/pressure and shaft-work relations,
       https://www.grc.nasa.gov/www/k-12/airplane/EngineTheory.pdf
"""

from __future__ import annotations

from dataclasses import dataclass
from math import exp, expm1, isfinite, log1p, sqrt
from typing import TYPE_CHECKING

from rocket_propulsion.core.constants import AIR_SPECIFIC_GAS_CONSTANT_J_KG_K
from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.numerics import positive_log_ratio

from .frozen_gas import calculate_frozen_gas_process, complete_frozen_gas_state

if TYPE_CHECKING:
    from rocket_propulsion.thermochemistry import Mixture


@dataclass(frozen=True, slots=True)
class StagnationState:
    """Static and stagnation properties of adiabatic perfect-gas flow.

    Attributes
    ----------
    mach : float
        Local Mach number.
    static_pressure_pa, stagnation_pressure_pa : float
        Static and isentropic stagnation pressure, Pa.
    static_temperature_k, stagnation_temperature_k : float
        Static and stagnation temperature, K.
    static_density_kg_m3, stagnation_density_kg_m3 : float
        Static and isentropic stagnation density, kg/m^3.
    speed_of_sound_m_s : float
        Static speed of sound, m/s.
    velocity_m_s : float
        Flow speed ``M a``, m/s.
    dynamic_pressure_pa : float
        Conventional dynamic pressure ``rho V^2 / 2``, Pa.
    static_enthalpy_j_kg, stagnation_enthalpy_j_kg : float
        ``cp T`` and ``cp T0`` referenced to 0 K, J/kg.

    References
    ----------
    .. [1] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
           Compressible Flow", NACA Report 1135, 1953,
           https://ntrs.nasa.gov/citations/19930091059
    """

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
    """Ideal and efficiency-corrected compression or expansion state.

    Attributes
    ----------
    process : {"compression", "expansion"}
        Direction implied by the pressure ratio.
    inlet_pressure_pa, outlet_pressure_pa : float
        End pressures, Pa.
    inlet_temperature_k : float
        Inlet temperature, K.
    ideal_outlet_temperature_k : float
        Isentropic outlet temperature, K.
    actual_outlet_temperature_k : float
        Outlet temperature after applying the efficiency, K.
    efficiency : float
        Isentropic efficiency in (0, 1].
    specific_work_j_kg : float
        ``cp (T2 - T1)``; positive for compression (work input), negative for
        expansion, J/kg.
    entropy_change_j_kg_k : float
        Specific entropy change between inlet and actual outlet, J/(kg K).

    References
    ----------
    .. [1] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
           Compressible Flow", NACA Report 1135, 1953,
           https://ntrs.nasa.gov/citations/19930091059
    .. [2] NASA-ENGINESIM-THEORY. NASA Glenn Research Center, ideal gas turbine
           temperature/pressure and shaft-work relations,
           https://www.grc.nasa.gov/www/k-12/airplane/EngineTheory.pdf
    """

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
    """Raise :class:`DomainError` unless ``value`` is finite and positive."""
    if not isfinite(value) or value <= 0.0:
        raise DomainError(f"{label} must be finite and greater than zero.")


def calculate_stagnation_state(
    *,
    mach: float,
    static_pressure_pa: float,
    static_temperature_k: float,
    gamma: float = 1.4,
    gas_constant_j_kg_k: float = AIR_SPECIFIC_GAS_CONSTANT_J_KG_K,
    mixture: Mixture | None = None,
) -> StagnationState:
    """Connect a static perfect-gas flow state to its stagnation state.

    Parameters
    ----------
    mach : float
        Local Mach number; must be finite and positive.
    static_pressure_pa : float
        Absolute static pressure, Pa.
    static_temperature_k : float
        Absolute static temperature, K.
    gamma : float, optional
        Ratio of specific heats; must exceed one.
    gas_constant_j_kg_k : float, optional
        Specific gas constant, J/(kg K). Defaults to the registered dry-air
        value ``AIR_SPECIFIC_GAS_CONSTANT_J_KG_K``.

    Returns
    -------
    StagnationState
        Static and stagnation properties.

    Raises
    ------
    DomainError
        If any input is non-finite or non-positive, or ``gamma <= 1``.

    Notes
    -----
    With ``f = 1 + (gamma - 1) M^2 / 2`` the adiabatic, reversible
    relations [1]_ are ``T0 = T f``, ``p0 = p f^(gamma/(gamma-1))`` and
    ``rho0 = rho f^(1/(gamma-1))``, consistent with ``h0 = h + V^2/2``. The
    dynamic pressure is the conventional ``rho V^2 / 2``; at finite Mach
    number it is not equal to ``p0 - p``.

    References
    ----------
    .. [1] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
           Compressible Flow", NACA Report 1135, 1953,
           https://ntrs.nasa.gov/citations/19930091059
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
    gas_constant_j_kg_k: float = AIR_SPECIFIC_GAS_CONSTANT_J_KG_K,
    mixture: Mixture | None = None,
) -> IsentropicProcessResult:
    """Calculate ideal and efficiency-corrected compression or expansion.

    Parameters
    ----------
    inlet_pressure_pa, outlet_pressure_pa : float
        Absolute end pressures, Pa; they must differ. A higher outlet
        pressure means compression.
    inlet_temperature_k : float
        Absolute inlet temperature, K.
    efficiency : float, optional
        Isentropic efficiency in (0, 1].
    gamma : float, optional
        Ratio of specific heats; must exceed one.
    gas_constant_j_kg_k : float, optional
        Specific gas constant, J/(kg K). Defaults to the registered dry-air
        value ``AIR_SPECIFIC_GAS_CONSTANT_J_KG_K``.

    Returns
    -------
    IsentropicProcessResult
        Ideal and actual outlet temperatures, specific work and entropy
        change.

    Raises
    ------
    DomainError
        If an input is non-finite or non-positive, ``gamma <= 1``, the
        efficiency is outside (0, 1], or the pressures are equal.

    Notes
    -----
    The isentropic outlet temperature is ``T2s = T1 (p2/p1)^((gamma-1)/gamma)``
    [1]_. Compressor efficiency is ``(T2s - T1)/(T2 - T1)`` and
    turbine/nozzle efficiency is ``(T1 - T2)/(T1 - T2s)`` [2]_. Specific work
    ``cp (T2 - T1)`` is positive for compression and negative for expansion
    (work-input sign convention). The entropy change is
    ``cp ln(T2/T1) - R ln(p2/p1)``. The component is adiabatic and steady;
    heat loss and kinetic-energy changes are not modelled.

    References
    ----------
    .. [1] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
           Compressible Flow", NACA Report 1135, 1953,
           https://ntrs.nasa.gov/citations/19930091059
    .. [2] NASA-ENGINESIM-THEORY. NASA Glenn Research Center, ideal gas turbine
           temperature/pressure and shaft-work relations,
           https://www.grc.nasa.gov/www/k-12/airplane/EngineTheory.pdf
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
