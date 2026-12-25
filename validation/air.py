"""Air as a mixture of nitrogen and oxygen, with the properties of the library."""

from __future__ import annotations

from collections.abc import Mapping
from math import fsum, sqrt

from rocket_propulsion.acoustics.absorbers import CavityGas
from rocket_propulsion.core.constants import MOLAR_GAS_CONSTANT_J_MOL_K
from rocket_propulsion.thermochemistry.species import get_species
from rocket_propulsion.thermochemistry.transport import mixture_transport_properties


def air(temperature_k: float, pressure_pa: float, fractions: Mapping[str, float]) -> CavityGas:
    """Density, sound speed and transport properties of a mixture that behaves as a perfect gas."""
    molar = fsum(share * get_species(name).molecular_mass_kg_mol for name, share in fractions.items()) / fsum(
        fractions.values())
    gas_constant = MOLAR_GAS_CONSTANT_J_MOL_K / molar
    found = mixture_transport_properties(dict(fractions), temperature_k, reacting=False)
    gamma = found.frozen_cp_j_kg_k / (found.frozen_cp_j_kg_k - gas_constant)
    return CavityGas(pressure_pa / (gas_constant * temperature_k), sqrt(gamma * gas_constant * temperature_k), gamma,
                     found.viscosity_pa_s, found.frozen_prandtl)


def temperature_for(sound_speed_m_s: float, pressure_pa: float, fractions: Mapping[str, float]) -> float:
    """Temperature at which :func:`air` has a given sound speed."""
    temperature = 293.0
    for _ in range(20):
        temperature *= (sound_speed_m_s / air(temperature, pressure_pa, fractions).sound_speed_m_s) ** 2
    return temperature
