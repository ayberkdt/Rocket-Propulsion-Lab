"""Propellant as it enters the chamber: phase, density, sound speed, viscosity.

The injector models and the chamber acoustics need the same few numbers for a
propellant at the injector. This module takes them from the equations of state
and transport correlations of :mod:`rocket_propulsion.thermodynamics.real_fluids`.

The equation for oxygen [1]_ ends at 300 K, below the gas of an oxidizer-rich
preburner. Hotter oxygen is taken as an ideal gas with NASA Glenn heat
capacities [2]_. Judged by the equation carried beyond its range, the density
is then right within 4 % at 7 MPa, 6 % at 15 MPa and 8 % at 25 MPa.

A fluid below its critical temperature and above its vapour pressure counts as
liquid. Everything else counts as gas, including the dense fluid just above the
critical temperature: it is compressible, and a pressure wave moves it.

A liquid fuel that boils early fills the space around the flames with cold
vapour. :func:`vapor_state` gives that gas: saturated vapour, or above the
critical pressure, where nothing boils, the fluid at 1.1 times its critical
temperature.

The enthalpy of a propellant at the injector exceeds that of the stored liquid
from which an equilibrium calculation starts. :func:`enthalpy_above_storage`
gives the difference, so that the burned gas and the gas that has not burned yet
can start from the same state.

References
----------
.. [1] STEWART-1991-O2. Stewart, Jacobsen and Wagner, J. Phys. Chem. Ref.
       Data 20, 917-1021 (1991), https://srd.nist.gov/jpcrdreprint/1.555897.pdf
.. [2] NASA/TP-2002-211556. NASA Glenn, "NASA Glenn Coefficients for Calculating
       Thermodynamic Properties of Individual Species".
       https://ntrs.nasa.gov/citations/20020085330
"""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from typing import Literal

from rocket_propulsion.core.errors import InputError, RocketPropulsionError
from rocket_propulsion.thermochemistry.mixtures import Mixture
from rocket_propulsion.thermodynamics.real_fluids import (
    REFERENCE_FLUID_KEYS,
    TRANSPORT_FLUID_KEYS,
    FluidState,
    RealFluid,
    reference_fluid,
    viscosity_rho_t,
)

from ._checks import positive
from .nitrous_oxide import nitrous_oxide

__all__ = ["INJECTED_FLUIDS", "PROPELLANT_FLUIDS", "InjectedState", "enthalpy_above_storage", "injected_state",
           "vapor_state"]

INJECTED_FLUIDS: tuple[str, ...] = (*REFERENCE_FLUID_KEYS, "nitrous_oxide")
"""Fluids with an equation of state."""

PROPELLANT_FLUIDS: dict[str, tuple[str | None, str | None]] = {
    "LOX_CH4": ("oxygen", "methane"), "LOX_LH2": ("oxygen", "parahydrogen"), "LOX_RP1": ("oxygen", None),
    "NTO_MMH": (None, None)}
"""Oxidizer and fuel of the propellant presets; None where no equation of state is available.

Liquid hydrogen is parahydrogen and stays so on its short way through an engine."""

#: Species of the ideal gas that continues a fluid above its equation of state.
_IDEAL = {"oxygen": "O2"}


@dataclass(frozen=True, slots=True)
class InjectedState:
    """A propellant at the injector.

    Attributes
    ----------
    fluid : str
    temperature_k, pressure_pa : float
    phase : {"liquid", "gas"}
    density_kg_m3, sound_speed_m_s : float
    gruneisen : float
        Grueneisen parameter ``beta c^2/c_p``, with the thermal expansion
        ``beta``; ``gamma - 1`` in an ideal gas. It gives the density change of an
        entropy wave.
    model : {"equation_of_state", "ideal_gas"}
    viscosity_pa_s : float or None
        None where no correlation covers the state.
    vapor_pressure_pa : float or None
        Of a liquid; None for a gas.
    enthalpy_j_kg : float or None
        On the scale of the equation of state; only differences have a meaning.
    """

    fluid: str
    temperature_k: float
    pressure_pa: float
    phase: Literal["liquid", "gas"]
    density_kg_m3: float
    sound_speed_m_s: float
    gruneisen: float
    model: Literal["equation_of_state", "ideal_gas"]
    viscosity_pa_s: float | None = None
    vapor_pressure_pa: float | None = None
    enthalpy_j_kg: float | None = None

    @property
    def gamma(self) -> float:
        """``rho c^2/p``, the isentropic exponent of pressure over density."""
        return self.density_kg_m3 * self.sound_speed_m_s ** 2 / self.pressure_pa


def _equation(fluid: object) -> RealFluid:
    if not isinstance(fluid, str) or fluid not in INJECTED_FLUIDS:
        raise InputError("Unknown fluid.", field="fluid", details={"supported": list(INJECTED_FLUIDS)})
    return nitrous_oxide() if fluid == "nitrous_oxide" else reference_fluid(fluid)


def _gruneisen(state: FluidState) -> float:
    """``beta c^2/c_p = (dp/dT)_rho/(rho c_v)``."""
    return state.dp_dt_rho_pa_k / (state.density_kg_m3 * state.cv_j_kg_k)


def _viscosity(fluid: str, density_kg_m3: float, temperature_k: float) -> float | None:
    if fluid not in TRANSPORT_FLUID_KEYS:
        return None
    try:
        return viscosity_rho_t(fluid, density_kg_m3, temperature_k)
    except RocketPropulsionError:
        return None  # outside the range of the correlation: unknown, not refused


def injected_state(fluid: str, *, temperature_k: float, pressure_pa: float) -> InjectedState:
    """State of a propellant at the injector.

    Parameters
    ----------
    fluid : str
        One of :data:`INJECTED_FLUIDS`.
    temperature_k, pressure_pa : float

    Returns
    -------
    InjectedState

    Raises
    ------
    InputError
        For an unknown fluid.
    DomainError
        If the state is outside the range of the equation of state and no ideal
        gas continues it.
    """
    equation = _equation(fluid)
    temperature, pressure = positive(temperature_k, "temperature_k"), positive(pressure_pa, "pressure_pa")
    if fluid in _IDEAL and temperature > equation.model.t_max_k:
        gas, limit = Mixture.from_fractions({_IDEAL[fluid]: 1.0}), equation.model.t_max_k
        species = gas.properties(temperature, pressure_pa=pressure)
        thermal = species.gas_constant_j_kg_k * temperature
        heating = species.enthalpy_j_kg - gas.properties(limit, pressure_pa=pressure).enthalpy_j_kg
        return InjectedState(fluid, temperature, pressure, "gas", pressure / thermal, sqrt(species.gamma * thermal),
                             species.gamma - 1.0, "ideal_gas",
                             enthalpy_j_kg=equation.state_tp(limit, pressure).enthalpy_j_kg + heating)
    state = equation.state_tp(temperature, pressure)
    liquid = state.phase == "liquid"
    return InjectedState(fluid, temperature, pressure, "liquid" if liquid else "gas", state.density_kg_m3,
                         state.speed_of_sound_m_s, _gruneisen(state), "equation_of_state",
                         _viscosity(fluid, state.density_kg_m3, temperature),
                         equation.saturation_t(temperature).pressure_pa if liquid else None, state.enthalpy_j_kg)


def vapor_state(fluid: str, *, pressure_pa: float) -> InjectedState:
    """Cold gas that a liquid propellant turns into before it burns.

    Parameters
    ----------
    fluid : str
        One of :data:`INJECTED_FLUIDS`.
    pressure_pa : float

    Returns
    -------
    InjectedState
        Saturated vapour, or at and above the critical pressure the fluid at 1.1
        times its critical temperature.

    Raises
    ------
    InputError
        For an unknown fluid.
    """
    equation, pressure = _equation(fluid), positive(pressure_pa, "pressure_pa")
    if pressure >= equation.model.p_crit_pa:
        return injected_state(fluid, temperature_k=1.1 * equation.model.t_crit_k, pressure_pa=pressure)
    state = equation.saturation_p(pressure).vapor
    return InjectedState(fluid, state.temperature_k, pressure, "gas", state.density_kg_m3, state.speed_of_sound_m_s,
                         _gruneisen(state), "equation_of_state",
                         _viscosity(fluid, state.density_kg_m3, state.temperature_k),
                         enthalpy_j_kg=state.enthalpy_j_kg)


def enthalpy_above_storage(state: InjectedState, *, storage_temperature_k: float) -> float:
    """Specific enthalpy of a propellant at the injector above its saturated liquid in the tank.

    Parameters
    ----------
    state : InjectedState
    storage_temperature_k : float
        Temperature of the saturated liquid, for the reactants of NASA CEA the
        normal boiling point (90.17 K for oxygen, 111.643 K for methane,
        20.27 K for hydrogen).

    Returns
    -------
    float
        J/kg. Heat of evaporation and warming included, the kinetic energy of
        the jet not. Oxygen above 300 K continues with the heat capacity of the
        ideal gas.

    Raises
    ------
    InputError
        If the state carries no enthalpy.
    DomainError
        If the storage temperature is outside the saturation curve.
    """
    if not isinstance(state, InjectedState) or state.enthalpy_j_kg is None:
        raise InputError("The state must come from injected_state or vapor_state.", field="state")
    stored = _equation(state.fluid).saturation_t(positive(storage_temperature_k, "storage_temperature_k")).liquid
    return state.enthalpy_j_kg - stored.enthalpy_j_kg
