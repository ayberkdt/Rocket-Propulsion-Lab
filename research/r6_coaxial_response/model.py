"""Answer of a coaxial flame to pressure, from the entrainment that gives its length.

The steady model of :mod:`rocket_propulsion.injection.coaxial_flame` burns, per length of the flame, what the inner stream draws in:
``m' ~ rho_o (rho_e / rho_i)^(1/2) u_o``. A sound wave compresses the outer stream and the gas of the flame, so the local burning rate
rises with the pressure by

    ``eps = (kappa_o + kappa_e / 2) p'/p``,    ``kappa = p / (rho c^2)``.

The dense inner stream hardly answers. It is used up earlier when it burns faster. With the inner mass per length ``w``, which moves with the
velocity ``u_i`` of the inner stream, ``dw/dt + u_i dw/dx = -m'``; the tip moves where ``w`` vanishes. The whole flame then answers with

    ``q'/q = eps [1 - (1 - exp(-i theta)) / (i theta)]``,    ``theta = omega L / u_i``.

A slow change of pressure changes nothing, because the injected oxygen sets the heat. At the frequencies of a chamber ``theta`` is large, the
bracket is one, and the flame answers in phase. Nothing is fitted. What the injector does to the two flows is left out: its waves arrive
at the end of the flame hundreds of radians late, and their share cannot be predicted from the data of these tests.
"""

from __future__ import annotations

import cmath
from dataclasses import dataclass
from math import pi

from rocket_propulsion.injection.coaxial_flame import (
    CoaxialElement,
    CoaxialFlame,
    coaxial_flame,
    injected_stream,
)
from rocket_propulsion.injection.injected_state import InjectedState
from rocket_propulsion.thermochemistry.equilibrium import (
    EquilibriumProblem,
    LocalEquilibriumProvider,
)


@dataclass(frozen=True)
class Answer:
    """Local and whole answer of a flame, relative burning rate per relative pressure."""

    local: float
    whole: complex
    theta: float
    outer_compressibility: float
    flame_compressibility: float


def flame_compressibility(flame: CoaxialFlame, fuel: str, pressure_pa: float) -> float:
    """``p/(rho c^2)`` of the stoichiometric mixture at the temperature of the flame, its composition in equilibrium."""
    needed = {"H2": 0.5, "CH4": 2.0}[fuel]
    state = LocalEquilibriumProvider().solve(EquilibriumProblem.tp({fuel: 1.0, "O2": needed}, pressure_pa=pressure_pa,
                                                                  temperature_k=flame.flame_temperature_k))
    response = state.thermal_response
    if response is None:
        raise ValueError("The equilibrium gives no isentropic exponent.")
    return 1.0 / response.isentropic_exponent


def answer(flame: CoaxialFlame, outer: InjectedState, fuel: str, *, pressure_pa: float, frequency_hz: float) -> Answer:
    """Answer of one flame at one frequency."""
    first, second = 1.0 / outer.gamma, flame_compressibility(flame, fuel, pressure_pa)
    local = first + 0.5 * second
    theta = 2.0 * pi * frequency_hz * flame.length_m / flame.inner_velocity_m_s
    return Answer(local, local * (1.0 - (1.0 - cmath.exp(-1j * theta)) / (1j * theta)), theta, first, second)


def element_flame(element: CoaxialElement, oxygen: InjectedState, fuel: InjectedState, *, oxygen_flow_kg_s: float,
                  mixture_ratio: float) -> CoaxialFlame:
    """Steady flame of one element with liquid oxygen inside."""
    return coaxial_flame(element, injected_stream(oxygen), injected_stream(fuel), inner_mass_flow_kg_s=oxygen_flow_kg_s,
                         outer_mass_flow_kg_s=oxygen_flow_kg_s / mixture_ratio, pressure_pa=oxygen.pressure_pa)
