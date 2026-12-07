"""Liquid-vapor equilibrium of ordinary water for laboratory thermodynamics."""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from math import fsum, isclose, isfinite
from typing import Any

from rocket_propulsion.core.errors import (
    ConvergenceError,
    DomainError,
    FeatureUnavailableError,
    InputError,
)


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
        raise ConvergenceError("IAPWS-95 returned an invalid saturated water endpoint.")
    return (
        temperature,
        pressure,
        WaterPhaseProperties(density, 1.0 / density, enthalpy, entropy, internal_energy, gibbs),
    )


def _saturation(temperature_k: float | None, pressure_pa: float | None) -> WaterSaturation:
    try:
        coolprop = import_module("CoolProp.CoolProp")
    except ModuleNotFoundError as error:
        if error.name not in ("CoolProp", "CoolProp.CoolProp"):
            raise
        raise FeatureUnavailableError(
            "Water equilibrium needs the water-equilibrium package extra (CoolProp)."
        ) from error

    field = "temperature_k" if temperature_k is not None else "pressure_pa"
    try:
        state = coolprop.AbstractState("HEOS", "Water")
        if temperature_k is not None:
            if not state.Ttriple() <= temperature_k < 647.096:
                raise DomainError(
                    "Temperature must lie between the water triple and critical points.",
                    field=field,
                )
            pair = coolprop.QT_INPUTS
            liquid_inputs, vapor_inputs = (0.0, temperature_k), (1.0, temperature_k)
        elif pressure_pa is not None:
            state.update(coolprop.QT_INPUTS, 0.0, state.Ttriple())
            if not state.p() <= pressure_pa < 22_064_000.0:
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


def water_equilibrium(
    *,
    temperature_k: float | None = None,
    pressure_pa: float | None = None,
    vapor_mass_fraction: float | None = None,
    specific_enthalpy_j_kg: float | None = None,
    specific_entropy_j_kg_k: float | None = None,
    specific_volume_m3_kg: float | None = None,
) -> WaterEquilibrium:
    """Find saturated water endpoints and, optionally, a two-phase state.

    Supply exactly one of temperature and pressure. A vapor mass fraction,
    enthalpy, entropy or specific volume inside the saturation dome selects the mixture.
    With no mixture input, return the two endpoints. All dimensional values are in SI.
    """
    if (temperature_k is None) == (pressure_pa is None):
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
    )
    if sum(value is not None for value in mixture_inputs) > 1:
        raise InputError(
            "Supply at most one mixture input: vapor mass fraction, specific enthalpy, entropy or volume."
        )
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

    saturation = _saturation(temperature_k, pressure_pa)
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
    mixture = _mix(saturation, vapor_mass_fraction) if vapor_mass_fraction is not None else None
    return WaterEquilibrium(saturation, mixture)
