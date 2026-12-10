"""Liquid-vapor equilibrium of ordinary water for laboratory thermodynamics."""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from math import fsum, isclose, isfinite
from types import ModuleType
from typing import Any, Literal

from rocket_propulsion.core.errors import (
    ConvergenceError,
    DomainError,
    FeatureUnavailableError,
    InputError,
)
from rocket_propulsion.core.numerics import bisect_monotonic

_CRITICAL_TEMPERATURE_K = 647.096
_CRITICAL_PRESSURE_PA = 22_064_000.0
_CRITICAL_DENSITY_KG_M3 = 322.0
_FLUID_MAXIMUM_TEMPERATURE_K = 1273.0
_FLUID_MAXIMUM_PRESSURE_PA = 1e9
_UV_ENERGY_TOLERANCE_J_KG = 1e-6
_PH_ENTHALPY_TOLERANCE_J_KG = 1e-6
_PS_ENTROPY_TOLERANCE_J_KG_K = 1e-8
_WaterPhase = Literal["liquid", "vapor", "gas", "supercritical", "critical"]
_PressureProperty = Literal["specific_enthalpy_j_kg", "specific_entropy_j_kg_k"]


@dataclass(frozen=True)
class WaterPhaseProperties:
    density_kg_m3: float
    specific_volume_m3_kg: float
    specific_enthalpy_j_kg: float
    specific_entropy_j_kg_k: float
    specific_internal_energy_j_kg: float
    specific_gibbs_energy_j_kg: float


@dataclass(frozen=True)
class WaterSaturation:
    temperature_k: float
    pressure_pa: float
    liquid: WaterPhaseProperties
    vapor: WaterPhaseProperties
    latent_heat_j_kg: float
    gibbs_difference_j_kg: float


@dataclass(frozen=True)
class WaterMixture:
    vapor_mass_fraction: float
    properties: WaterPhaseProperties


@dataclass(frozen=True)
class WaterEquilibrium:
    saturation: WaterSaturation
    mixture: WaterMixture | None


@dataclass(frozen=True)
class WaterSinglePhase:
    phase: _WaterPhase
    temperature_k: float
    pressure_pa: float
    properties: WaterPhaseProperties


def _finite(value: float, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputError(f"{field} must be finite.", field=field)
    try:
        numeric = float(value)
    except OverflowError as error:
        raise InputError(f"{field} must be finite.", field=field) from error
    if not isfinite(numeric):
        raise InputError(f"{field} must be finite.", field=field)
    return numeric


def _saturated_phase(
    state: Any, pair: Any, first: float, second: float
) -> tuple[float, float, WaterPhaseProperties]:
    state.update(pair, first, second)
    return _state_properties(state)


def _state_properties(state: Any) -> tuple[float, float, WaterPhaseProperties]:
    temperature, pressure = float(state.T()), float(state.p())
    density = float(state.rhomass())
    enthalpy = float(state.hmass())
    entropy = float(state.smass())
    internal_energy = float(state.umass())
    gibbs = float(state.gibbsmass())
    if density <= 0 or not all(
        isfinite(value)
        for value in (temperature, pressure, density, enthalpy, entropy, internal_energy, gibbs)
    ):
        raise ConvergenceError("IAPWS-95 returned an invalid water state.")
    return (
        temperature,
        pressure,
        WaterPhaseProperties(density, 1.0 / density, enthalpy, entropy, internal_energy, gibbs),
    )


def _coolprop_backend() -> ModuleType:
    try:
        return import_module("CoolProp.CoolProp")
    except ModuleNotFoundError as error:
        if error.name not in ("CoolProp", "CoolProp.CoolProp"):
            raise
        raise FeatureUnavailableError(
            "Water equilibrium needs the water-equilibrium package extra (CoolProp)."
        ) from error


def _saturation(
    coolprop: ModuleType,
    temperature_k: float | None,
    pressure_pa: float | None,
    *,
    state: Any = None,
) -> WaterSaturation:
    field = "temperature_k" if temperature_k is not None else "pressure_pa"
    try:
        if state is None:
            state = coolprop.AbstractState("HEOS", "Water")
        if temperature_k is not None:
            if not state.Ttriple() <= temperature_k < _CRITICAL_TEMPERATURE_K:
                raise DomainError(
                    "Temperature must lie between the water triple and critical points.",
                    field=field,
                )
            pair = coolprop.QT_INPUTS
            liquid_inputs, vapor_inputs = (0.0, temperature_k), (1.0, temperature_k)
        elif pressure_pa is not None:
            state.update(coolprop.QT_INPUTS, 0.0, state.Ttriple())
            if not state.p() <= pressure_pa < _CRITICAL_PRESSURE_PA:
                raise DomainError(
                    "Pressure must lie between the water triple and critical points.",
                    field=field,
                )
            pair = coolprop.PQ_INPUTS
            liquid_inputs, vapor_inputs = (pressure_pa, 0.0), (pressure_pa, 1.0)
        else:
            raise AssertionError("Water saturation requires one input.")

        temperature, pressure, liquid = _saturated_phase(state, pair, *liquid_inputs)
        temperature_v, pressure_v, vapor = _saturated_phase(state, pair, *vapor_inputs)
    except DomainError:
        raise
    except (ValueError, RuntimeError) as error:
        raise ConvergenceError(
            "IAPWS-95 could not resolve two distinct saturated water phases.", field=field
        ) from error

    latent = vapor.specific_enthalpy_j_kg - liquid.specific_enthalpy_j_kg
    gibbs_difference = vapor.specific_gibbs_energy_j_kg - liquid.specific_gibbs_energy_j_kg
    if (
        not isclose(temperature, temperature_v, rel_tol=1e-10)
        or not isclose(pressure, pressure_v, rel_tol=1e-10)
        or (temperature_k is not None and not isclose(temperature, temperature_k, rel_tol=1e-10))
        or (pressure_pa is not None and not isclose(pressure, pressure_pa, rel_tol=1e-10))
        or vapor.specific_volume_m3_kg <= liquid.specific_volume_m3_kg
        or vapor.specific_entropy_j_kg_k <= liquid.specific_entropy_j_kg_k
        or vapor.specific_internal_energy_j_kg <= liquid.specific_internal_energy_j_kg
        or latent <= 0.0
        or abs(gibbs_difference) > 5e-8 * max(1.0, abs(vapor.specific_enthalpy_j_kg))
    ):
        raise ConvergenceError(
            "The saturated water endpoints did not meet the liquid-vapor equilibrium checks.",
            field=field,
        )
    return WaterSaturation(temperature, pressure, liquid, vapor, latent, gibbs_difference)


def _mix(saturation: WaterSaturation, quality: float) -> WaterMixture:
    if quality == 0.0:
        return WaterMixture(quality, saturation.liquid)
    if quality == 1.0:
        return WaterMixture(quality, saturation.vapor)

    def average(name: str) -> float:
        return fsum(
            (
                (1.0 - quality) * getattr(saturation.liquid, name),
                quality * getattr(saturation.vapor, name),
            )
        )

    volume = average("specific_volume_m3_kg")
    return WaterMixture(
        quality,
        WaterPhaseProperties(
            1.0 / volume,
            volume,
            average("specific_enthalpy_j_kg"),
            average("specific_entropy_j_kg_k"),
            average("specific_internal_energy_j_kg"),
            average("specific_gibbs_energy_j_kg"),
        ),
    )


def _quality_from_property(
    saturation: WaterSaturation, value: float, *, field: str, label: str, units: str
) -> float:
    low: float = getattr(saturation.liquid, field)
    high: float = getattr(saturation.vapor, field)
    if not low <= value <= high:
        raise DomainError(
            f"{label} is outside the liquid-vapor coexistence interval.",
            field=field,
            details={f"saturated_liquid_{units}": low, f"saturated_vapor_{units}": high},
        )
    return (value - low) / (high - low)


def _temperature_from_volume_energy(
    coolprop: ModuleType, state: Any, density: float, energy: float, *, fluid_range: bool = False
) -> float:
    def energy_at(temperature: float) -> float:
        state.update(coolprop.DmassT_INPUTS, density, temperature)
        return float(state.umass())

    lower = float(state.Ttriple())
    upper = _CRITICAL_TEMPERATURE_K
    field = "specific_internal_energy_j_kg"
    try:
        low_energy = energy_at(lower)
        high_energy = energy_at(upper)
        if fluid_range and energy >= high_energy:
            # Preserve the saturation solve's bracket below the critical temperature.
            lower, low_energy = upper, high_energy
            upper = _FLUID_MAXIMUM_TEMPERATURE_K
            high_energy = energy_at(upper)
    except (ValueError, RuntimeError) as error:
        raise ConvergenceError(
            "IAPWS-95 could not bracket the given volume and internal energy.", field=field
        ) from error
    if not (isfinite(low_energy) and isfinite(high_energy) and low_energy < high_energy):
        raise ConvergenceError("IAPWS-95 returned an invalid energy bracket.", field=field)
    above_range = (
        energy - high_energy > _UV_ENERGY_TOLERANCE_J_KG if fluid_range else energy >= high_energy
    )
    if low_energy - energy > _UV_ENERGY_TOLERANCE_J_KG or above_range:
        limit = "273.16–1273 K fluid" if fluid_range else "triple-to-critical temperature"
        raise DomainError(
            f"The internal energy at this volume is outside the {limit} interval.",
            field=field,
        )
    if isclose(low_energy, energy, abs_tol=_UV_ENERGY_TOLERANCE_J_KG, rel_tol=0.0):
        return lower
    if upper == _FLUID_MAXIMUM_TEMPERATURE_K and isclose(
        high_energy, energy, abs_tol=_UV_ENERGY_TOLERANCE_J_KG, rel_tol=0.0
    ):
        return upper
    try:
        # Solve the energy residual to an absolute tolerance in J/kg.
        return bisect_monotonic(
            lambda temperature: energy_at(temperature) - energy,
            0.0,
            lower,
            upper,
            tolerance=_UV_ENERGY_TOLERANCE_J_KG,
            max_iterations=64,
        )
    except (ValueError, RuntimeError) as error:
        raise ConvergenceError(
            "IAPWS-95 could not resolve the temperature at the given volume and internal energy.",
            field=field,
        ) from error


def _volume_energy_inputs(volume: float) -> tuple[ModuleType, Any, float]:
    if volume <= 0.0 or not isfinite(1.0 / volume):
        raise DomainError(
            "Specific volume must give a positive finite water density.",
            field="specific_volume_m3_kg",
        )
    coolprop = _coolprop_backend()
    try:
        state = coolprop.AbstractState("HEOS", "Water")
    except (ValueError, RuntimeError) as error:
        raise ConvergenceError("IAPWS-95 could not initialize the water state.") from error
    return coolprop, state, 1.0 / volume


def _volume_energy_mixture(
    saturation: WaterSaturation, volume: float, energy: float
) -> WaterEquilibrium | None:
    lower = saturation.liquid.specific_volume_m3_kg
    upper = saturation.vapor.specific_volume_m3_kg
    bounded_volume = min(max(volume, lower), upper)
    if not isclose(volume, bounded_volume, rel_tol=1e-9):
        return None
    mixture = _mix(saturation, (bounded_volume - lower) / (upper - lower))
    if not isclose(
        mixture.properties.specific_internal_energy_j_kg,
        energy,
        rel_tol=2e-9,
        abs_tol=_UV_ENERGY_TOLERANCE_J_KG,
    ):
        raise ConvergenceError(
            "The recovered liquid-vapor mixture did not reproduce the specified internal energy.",
            field="specific_internal_energy_j_kg",
        )
    return WaterEquilibrium(saturation, mixture)


def _volume_energy_equilibrium(volume: float, energy: float) -> WaterEquilibrium:
    coolprop, state, density = _volume_energy_inputs(volume)
    temperature = _temperature_from_volume_energy(coolprop, state, density, energy)
    if temperature == _CRITICAL_TEMPERATURE_K:
        raise ConvergenceError(
            "The volume–energy state is too close to the critical point to resolve two phases.",
            field="specific_internal_energy_j_kg",
        )
    mixture = _volume_energy_mixture(
        _saturation(coolprop, temperature, None, state=state), volume, energy
    )
    if mixture is None:
        raise DomainError(
            "The specified volume and internal energy are outside liquid-vapor coexistence.",
            field="specific_volume_m3_kg",
        )
    return mixture


def _single_phase_fluid(
    coolprop: ModuleType, state: Any, *, field: str, critical: bool = False
) -> WaterSinglePhase:
    temperature, pressure, properties = _state_properties(state)
    if pressure <= 0.0 or (
        pressure > _FLUID_MAXIMUM_PRESSURE_PA
        and not isclose(pressure, _FLUID_MAXIMUM_PRESSURE_PA, rel_tol=2e-12)
    ):
        raise DomainError(
            "The recovered pressure is outside the IAPWS-95 fluid range.", field=field
        )
    # At and above 355 K all supported pressures are above the melting temperature.
    if temperature < 355.0 and pressure >= 611.657:
        melting_temperature = state.melting_line(coolprop.iT, coolprop.iP, pressure)
        if temperature < melting_temperature - 1e-8:
            raise DomainError(
                "The specified state is below the stable water melting boundary.", field=field
            )
    if critical:
        return WaterSinglePhase("critical", temperature, pressure, properties)
    phases: dict[Any, _WaterPhase] = {
        coolprop.iphase_liquid: "liquid",
        coolprop.iphase_supercritical_liquid: "liquid",
        coolprop.iphase_gas: "vapor",
        coolprop.iphase_supercritical_gas: "gas",
        coolprop.iphase_supercritical: "supercritical",
    }
    phase = phases.get(state.phase())
    if phase is None:
        raise ConvergenceError("IAPWS-95 did not resolve a stable fluid phase.", field=field)
    heat_capacity = state.cvmass()
    pressure_slope = state.first_partial_deriv(coolprop.iP, coolprop.iDmass, coolprop.iT)
    if not all(isfinite(value) and value > 0 for value in (heat_capacity, pressure_slope)):
        raise ConvergenceError(
            "The recovered single-phase state did not pass stability checks.", field=field
        )
    return WaterSinglePhase(phase, temperature, pressure, properties)


def _refine_pressure_state(
    coolprop: ModuleType,
    state: Any,
    pressure: float,
    target: float,
    *,
    property_key: Any,
    absolute_tolerance: float,
) -> bool:
    # Near the critical point an isobaric flash can miss its input property.
    # Re-evaluate and correct both EOS coordinates together.
    density_key, temperature_key = coolprop.iDmass, coolprop.iT
    state.update(coolprop.DmassT_INPUTS, state.rhomass(), state.T())
    for iteration in range(9):
        density = state.rhomass()
        recovered_pressure, recovered_property = state.p(), state.keyed_output(property_key)
        # Dense states at low pressure lose digits when the EOS terms cancel.
        pressure_tolerance = 2e-4 if density > _CRITICAL_DENSITY_KG_M3 else 1e-7
        if isclose(
            pressure, recovered_pressure, rel_tol=2e-12, abs_tol=pressure_tolerance
        ) and isclose(target, recovered_property, rel_tol=2e-9, abs_tol=absolute_tolerance):
            return True
        if iteration == 8 or state.phase() == coolprop.iphase_twophase:
            break
        p_density = state.first_partial_deriv(coolprop.iP, density_key, temperature_key)
        p_temperature = state.first_partial_deriv(coolprop.iP, temperature_key, density_key)
        property_density = state.first_partial_deriv(property_key, density_key, temperature_key)
        property_temperature = state.first_partial_deriv(property_key, temperature_key, density_key)
        determinant = p_density * property_temperature - p_temperature * property_density
        if not isfinite(determinant) or determinant == 0:
            break
        dp, delta = pressure - recovered_pressure, target - recovered_property
        density += (dp * property_temperature - delta * p_temperature) / determinant
        temperature = state.T() + (delta * p_density - dp * property_density) / determinant
        if not (isfinite(density) and isfinite(temperature) and density > 0 and temperature > 0):
            break
        state.update(coolprop.DmassT_INPUTS, density, temperature)
    return False


def _water_state_from_pressure_property(
    pressure_pa: float, value: float, *, field: _PressureProperty
) -> WaterEquilibrium | WaterSinglePhase:
    pressure = _finite(pressure_pa, "pressure_pa")
    target = _finite(value, field)
    if not 0 < pressure <= _FLUID_MAXIMUM_PRESSURE_PA:
        raise DomainError(
            "Water pressure must be positive and at most 1000 MPa.", field="pressure_pa"
        )

    coolprop = _coolprop_backend()
    if field == "specific_enthalpy_j_kg":
        label, property_key = "enthalpy", coolprop.iHmass
        pair, inputs = coolprop.HmassP_INPUTS, (target, pressure)
        tolerance = _PH_ENTHALPY_TOLERANCE_J_KG
    else:
        label, property_key = "entropy", coolprop.iSmass
        pair, inputs = coolprop.PSmass_INPUTS, (pressure, target)
        tolerance = _PS_ENTROPY_TOLERANCE_J_KG_K
    try:
        state = coolprop.AbstractState("HEOS", "Water")
        if isclose(pressure, _CRITICAL_PRESSURE_PA, rel_tol=2e-12):
            state.update(coolprop.DmassT_INPUTS, _CRITICAL_DENSITY_KG_M3, _CRITICAL_TEMPERATURE_K)
            if isclose(state.keyed_output(property_key), target, rel_tol=0, abs_tol=tolerance):
                return _single_phase_fluid(coolprop, state, field=field, critical=True)
        if pressure < _CRITICAL_PRESSURE_PA:
            state.update(coolprop.QT_INPUTS, 0.0, state.Ttriple())
            if state.p() <= pressure:
                try:
                    saturation = _saturation(coolprop, None, pressure, state=state)
                except ConvergenceError:
                    # The single-phase flash can still succeed near the critical boundary.
                    pass
                else:
                    low: float = getattr(saturation.liquid, field)
                    high: float = getattr(saturation.vapor, field)
                    bounded = min(max(target, low), high)
                    if isclose(bounded, target, rel_tol=2e-9, abs_tol=tolerance):
                        quality = (bounded - low) / (high - low)
                        return WaterEquilibrium(saturation, _mix(saturation, quality))

        state.update(pair, *inputs)
        if not _refine_pressure_state(
            coolprop,
            state,
            pressure,
            target,
            property_key=property_key,
            absolute_tolerance=tolerance,
        ):
            raise ConvergenceError(
                f"The recovered water state did not reproduce pressure and {label}.", field=field
            )
        if not state.Ttriple() - 1e-8 <= state.T() <= _FLUID_MAXIMUM_TEMPERATURE_K + 1e-8:
            raise DomainError(
                "The recovered temperature is outside the 273.16–1273 K fluid interval.",
                field=field,
            )
        return _single_phase_fluid(coolprop, state, field=field)
    except DomainError:
        raise
    except (ValueError, RuntimeError) as error:
        raise ConvergenceError(
            f"IAPWS-95 could not resolve the specified pressure and {label}.", field=field
        ) from error


def water_state_from_pressure_enthalpy(
    *, pressure_pa: float, specific_enthalpy_j_kg: float
) -> WaterEquilibrium | WaterSinglePhase:
    """Recover stable ordinary water from pressure and specific enthalpy in SI units."""
    return _water_state_from_pressure_property(
        pressure_pa, specific_enthalpy_j_kg, field="specific_enthalpy_j_kg"
    )


def water_state_from_pressure_entropy(
    *, pressure_pa: float, specific_entropy_j_kg_k: float
) -> WaterEquilibrium | WaterSinglePhase:
    """Recover stable ordinary water from pressure and specific entropy in SI units."""
    return _water_state_from_pressure_property(
        pressure_pa, specific_entropy_j_kg_k, field="specific_entropy_j_kg_k"
    )


def water_state_from_volume_energy(
    *, specific_volume_m3_kg: float, specific_internal_energy_j_kg: float
) -> WaterEquilibrium | WaterSinglePhase:
    """Recover the stable fluid state of ordinary water at fixed volume and internal energy."""
    volume = _finite(specific_volume_m3_kg, "specific_volume_m3_kg")
    energy = _finite(specific_internal_energy_j_kg, "specific_internal_energy_j_kg")
    coolprop, state, density = _volume_energy_inputs(volume)
    temperature = _temperature_from_volume_energy(
        coolprop, state, density, energy, fluid_range=True
    )
    energy_field = "specific_internal_energy_j_kg"
    try:
        critical = isclose(density, _CRITICAL_DENSITY_KG_M3, rel_tol=0, abs_tol=1e-9) and isclose(
            temperature, _CRITICAL_TEMPERATURE_K, rel_tol=0, abs_tol=1e-10
        )
        if critical:
            temperature = _CRITICAL_TEMPERATURE_K
        state.update(coolprop.DmassT_INPUTS, density, temperature)
        backend_phase = state.phase()
        if temperature < _CRITICAL_TEMPERATURE_K:
            try:
                saturation = _saturation(coolprop, temperature, None)
            except ConvergenceError:
                if backend_phase == coolprop.iphase_twophase:
                    raise
            else:
                mixture = _volume_energy_mixture(saturation, volume, energy)
                if mixture is not None:
                    return mixture
        result = _single_phase_fluid(coolprop, state, field=energy_field, critical=critical)
    except DomainError:
        raise
    except (ValueError, RuntimeError) as error:
        raise ConvergenceError(
            "IAPWS-95 could not evaluate the recovered fluid state.", field=energy_field
        ) from error
    if not isclose(
        result.properties.specific_internal_energy_j_kg,
        energy,
        rel_tol=2e-9,
        abs_tol=_UV_ENERGY_TOLERANCE_J_KG,
    ):
        raise ConvergenceError(
            "The recovered fluid state did not reproduce internal energy.", field=energy_field
        )
    return result


def water_equilibrium(
    *,
    temperature_k: float | None = None,
    pressure_pa: float | None = None,
    vapor_mass_fraction: float | None = None,
    specific_enthalpy_j_kg: float | None = None,
    specific_entropy_j_kg_k: float | None = None,
    specific_volume_m3_kg: float | None = None,
    specific_internal_energy_j_kg: float | None = None,
) -> WaterEquilibrium:
    """Find saturated water endpoints and, optionally, a two-phase state.

    Supply temperature or pressure with up to one mixture property, or specify
    both specific volume and internal energy to recover the saturation conditions.
    With only temperature or pressure, return the two endpoints. All values are in SI.
    """
    if temperature_k is None and pressure_pa is None:
        if (
            specific_volume_m3_kg is None
            or specific_internal_energy_j_kg is None
            or any(
                value is not None
                for value in (vapor_mass_fraction, specific_enthalpy_j_kg, specific_entropy_j_kg_k)
            )
        ):
            raise InputError(
                "Supply temperature or pressure, or both specific volume and internal energy."
            )
        return _volume_energy_equilibrium(
            _finite(specific_volume_m3_kg, "specific_volume_m3_kg"),
            _finite(specific_internal_energy_j_kg, "specific_internal_energy_j_kg"),
        )
    if temperature_k is not None and pressure_pa is not None:
        raise InputError("Supply exactly one of temperature_k or pressure_pa.")
    if temperature_k is not None:
        temperature_k = _finite(temperature_k, "temperature_k")
    if pressure_pa is not None:
        pressure_pa = _finite(pressure_pa, "pressure_pa")
    mixture_inputs = (
        vapor_mass_fraction,
        specific_enthalpy_j_kg,
        specific_entropy_j_kg_k,
        specific_volume_m3_kg,
        specific_internal_energy_j_kg,
    )
    if sum(value is not None for value in mixture_inputs) > 1:
        raise InputError("Supply at most one mixture property with temperature or pressure.")
    if vapor_mass_fraction is not None:
        vapor_mass_fraction = _finite(vapor_mass_fraction, "vapor_mass_fraction")
        if not 0.0 <= vapor_mass_fraction <= 1.0:
            raise DomainError(
                "Vapor mass fraction must be between zero and one.", field="vapor_mass_fraction"
            )
    if specific_enthalpy_j_kg is not None:
        specific_enthalpy_j_kg = _finite(specific_enthalpy_j_kg, "specific_enthalpy_j_kg")
    if specific_entropy_j_kg_k is not None:
        specific_entropy_j_kg_k = _finite(specific_entropy_j_kg_k, "specific_entropy_j_kg_k")
    if specific_volume_m3_kg is not None:
        specific_volume_m3_kg = _finite(specific_volume_m3_kg, "specific_volume_m3_kg")
    if specific_internal_energy_j_kg is not None:
        specific_internal_energy_j_kg = _finite(
            specific_internal_energy_j_kg, "specific_internal_energy_j_kg"
        )

    saturation = _saturation(_coolprop_backend(), temperature_k, pressure_pa)
    if specific_enthalpy_j_kg is not None:
        vapor_mass_fraction = _quality_from_property(
            saturation,
            specific_enthalpy_j_kg,
            field="specific_enthalpy_j_kg",
            label="Specific enthalpy",
            units="j_kg",
        )
    elif specific_entropy_j_kg_k is not None:
        vapor_mass_fraction = _quality_from_property(
            saturation,
            specific_entropy_j_kg_k,
            field="specific_entropy_j_kg_k",
            label="Specific entropy",
            units="j_kg_k",
        )
    elif specific_volume_m3_kg is not None:
        vapor_mass_fraction = _quality_from_property(
            saturation,
            specific_volume_m3_kg,
            field="specific_volume_m3_kg",
            label="Specific volume",
            units="m3_kg",
        )
    elif specific_internal_energy_j_kg is not None:
        vapor_mass_fraction = _quality_from_property(
            saturation,
            specific_internal_energy_j_kg,
            field="specific_internal_energy_j_kg",
            label="Specific internal energy",
            units="j_kg",
        )
    mixture = _mix(saturation, vapor_mass_fraction) if vapor_mass_fraction is not None else None
    return WaterEquilibrium(saturation, mixture)
