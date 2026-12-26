"""Infinite-area-combustor rocket performance with shifting or frozen chemistry.

The chamber is an assigned-enthalpy, assigned-pressure equilibrium state [1]_.
Expansion is isentropic. With shifting equilibrium the composition is
re-equilibrated at every station; with frozen chemistry it keeps the chamber
composition [1]_. The throat is the pressure of maximum mass flux ``rho u``
along the isentrope, which is the sonic condition of an isentropic expansion
[2]_. Each exit station is the supersonic pressure whose mass flux gives the
requested area ratio. Performance follows the usual definitions [2]_::

    c* = p_c / (rho_t u_t)
    I_vac = u_e + p_e (A_e / A_t) / (rho_t u_t)
    C_F,vac = (rho_t u_t u_e + p_e A_e / A_t) / p_c

This is the same problem NASA CEA solves in its ``rocket`` mode with an
infinite-area combustor [1]_, so the result can be compared point for point
with CEA through :mod:`rocket_propulsion.thermochemistry.cea_library`.

References
----------
.. [1] NASA RP-1311, "Computer Program for Calculation of Complex Chemical
       Equilibrium Compositions and Applications, Part I: Analysis".
       https://ntrs.nasa.gov/citations/19950013764
.. [2] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
       Elements", 9th ed., Wiley, 2017.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from math import fsum, isfinite
from typing import Literal

from rocket_propulsion.core.constants import STANDARD_GRAVITY_M_S2
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.metadata import WarningMessage

from .equilibrium import (
    MAXIMUM_IDEAL_GAS_PRESSURE_PA,
    EquilibriumProblem,
    EquilibriumProvider,
    EquilibriumResult,
    LocalEquilibriumProvider,
)
from .isentrope import Isentrope, equilibrium_state
from .mixtures import Mixture

Chemistry = Literal["equilibrium", "frozen"]


@dataclass(frozen=True, slots=True)
class RocketStation:
    """Thermodynamic state and flow at one nozzle station.

    Attributes
    ----------
    name : {"chamber", "throat", "exit"}
        Station kind.
    area_ratio : float or None
        Local area over throat area; ``None`` for the infinite-area chamber.
    pressure_pa, temperature_k : float
        Static pressure and temperature.
    density_kg_m3 : float
        Ideal-gas density ``p / (R T)``.
    molecular_mass_kg_mol : float
        Mixture molar mass.
    enthalpy_j_kg, entropy_j_kg_k : float
        Specific enthalpy and entropy of the mixture.
    velocity_m_s : float
        Flow velocity ``sqrt(2 (h_c - h))``.
    mole_fractions : tuple of (str, float)
        Species with mole fraction of at least 1e-5, largest first.
    """

    name: str
    area_ratio: float | None
    pressure_pa: float
    temperature_k: float
    density_kg_m3: float
    molecular_mass_kg_mol: float
    enthalpy_j_kg: float
    entropy_j_kg_k: float
    velocity_m_s: float
    mole_fractions: tuple[tuple[str, float], ...]


@dataclass(frozen=True, slots=True)
class RocketExit:
    """Vacuum performance at one supersonic area ratio.

    Attributes
    ----------
    area_ratio : float
        Exit-to-throat area ratio.
    station : RocketStation
        Exit state.
    effective_exhaust_velocity_m_s : float
        Exit velocity ``u_e`` (CEA ``Isp`` for matched expansion).
    vacuum_effective_exhaust_velocity_m_s : float
        ``u_e + p_e A_e / mdot``.
    vacuum_specific_impulse_s : float
        Vacuum effective exhaust velocity over standard gravity.
    vacuum_thrust_coefficient : float
        ``F_vac / (p_c A_t)``.
    """

    area_ratio: float
    station: RocketStation
    effective_exhaust_velocity_m_s: float
    vacuum_effective_exhaust_velocity_m_s: float
    vacuum_specific_impulse_s: float
    vacuum_thrust_coefficient: float


@dataclass(frozen=True, slots=True)
class RocketPerformance:
    """Chamber, throat and exit results of one rocket problem.

    Attributes
    ----------
    provider, provider_version : str
        Solver that produced the states.
    chemistry : {"equilibrium", "frozen"}
        Expansion chemistry.
    reactants : tuple of (str, float)
        Reactant keys and amounts in mol.
    chamber_pressure_pa : float
        Chamber pressure.
    chamber, throat : RocketStation
        Infinite-area chamber and sonic throat.
    exits : tuple of RocketExit
        Requested supersonic exits in input order.
    characteristic_velocity_m_s : float
        ``c* = p_c / (rho_t u_t)``.
    warnings : tuple of WarningMessage
        Model statements.
    """

    provider: str
    provider_version: str
    chemistry: str
    reactants: tuple[tuple[str, float], ...]
    chamber_pressure_pa: float
    chamber: RocketStation
    throat: RocketStation
    exits: tuple[RocketExit, ...]
    characteristic_velocity_m_s: float
    warnings: tuple[WarningMessage, ...]


@dataclass(frozen=True, slots=True)
class _State:
    pressure_pa: float
    temperature_k: float
    density_kg_m3: float
    molecular_mass_kg_mol: float
    enthalpy_j_kg: float
    entropy_j_kg_k: float
    mole_fractions: tuple[tuple[str, float], ...]
    cp_j_kg_k: float  #: at constant pressure, with the reactions that the chemistry allows
    volume_per_temperature: float  #: ``(d ln v / d ln T)_p``
    volume_per_pressure: float  #: ``(d ln v / d ln p)_T``


class _Expansion:
    """Isentropic states from one chamber, shifting or frozen."""

    def __init__(self, reactants: Mapping[str, float], provider: EquilibriumProvider,
                 chemistry: Chemistry, chamber_pressure_pa: float) -> None:
        self.reactants = dict(reactants)
        self.provider = provider
        self.chemistry = chemistry
        chamber = provider.solve(EquilibriumProblem.hp(self.reactants, pressure_pa=chamber_pressure_pa))
        fractions = {item.species: item.mole_fraction for item in chamber.species
                     if item.mole_fraction > 1.0e-10}
        total = fsum(fractions.values())
        self.frozen_mixture = Mixture.from_fractions({key: value / total for key, value in fractions.items()})
        self.chamber = self._shifting(chamber, _leading(fractions))
        if chemistry == "frozen":
            self.chamber = replace(self.chamber, cp_j_kg_k=chamber.cp_j_kg_k, volume_per_temperature=1.0, volume_per_pressure=-1.0)
        self.path = Isentrope(self.state, self.chamber)

    @staticmethod
    def _shifting(result: EquilibriumResult, fractions: tuple[tuple[str, float], ...]) -> _State:
        state = equilibrium_state(result)
        return _State(state.pressure_pa, state.temperature_k, state.density_kg_m3, result.molecular_mass_kg_mol, state.enthalpy_j_kg,
                      state.entropy_j_kg_k, fractions, state.cp_j_kg_k, state.volume_per_temperature, state.volume_per_pressure)

    def state(self, temperature_k: float, pressure_pa: float) -> _State:
        """Return the state at ``(T, p)`` with this expansion's chemistry."""
        if self.chemistry == "frozen":
            properties = self.frozen_mixture._binary64_state(temperature_k, pressure_pa)
            return _State(pressure_pa, temperature_k,
                          pressure_pa / (properties.gas_constant_j_kg_k * temperature_k),
                          properties.molecular_mass_kg_mol, properties.enthalpy_j_kg,
                          properties.entropy_j_kg_k, self.chamber.mole_fractions, properties.cp_j_kg_k, 1.0, -1.0)
        result = self.provider.solve(EquilibriumProblem.tp(self.reactants, temperature_k=temperature_k,
                                                           pressure_pa=pressure_pa))
        return self._shifting(result, _leading({item.species: item.mole_fraction for item in result.species}))

    def isentrope(self, pressure_pa: float) -> _State:
        """Return the state on the chamber isentrope at ``pressure_pa``."""
        return self.path.at_pressure(pressure_pa)

    def velocity(self, state: _State) -> float:
        return self.path.velocity(state)

    def mass_flux(self, pressure_pa: float) -> tuple[float, _State]:
        state = self.isentrope(pressure_pa)
        return self.path.flux(state), state


def _leading(fractions: Mapping[str, float]) -> tuple[tuple[str, float], ...]:
    """Return species with mole fraction >= 1e-5, largest first."""
    return tuple(sorted(((key, value) for key, value in fractions.items() if value >= 1.0e-5),
                        key=lambda item: -item[1]))


def _station(name: str, area_ratio: float | None, state: _State, velocity: float) -> RocketStation:
    return RocketStation(name, area_ratio, state.pressure_pa, state.temperature_k, state.density_kg_m3,
                         state.molecular_mass_kg_mol, state.enthalpy_j_kg, state.entropy_j_kg_k,
                         velocity, state.mole_fractions)


def solve_rocket_performance(
    *,
    reactants: Mapping[str, float],
    chamber_pressure_pa: float,
    area_ratios: Sequence[float] = (10.0, 25.0, 50.0),
    chemistry: Chemistry = "equilibrium",
    provider: EquilibriumProvider | None = None,
) -> RocketPerformance:
    """Solve an infinite-area-combustor rocket problem [1]_, [2]_.

    Parameters
    ----------
    reactants : mapping of str to float
        Reactant amounts in mol; condensed reactants such as ``"O2(L)"`` or
        ``"RP-1"`` enter with their assigned enthalpy.
    chamber_pressure_pa : float
        Chamber pressure in Pa.
    area_ratios : sequence of float, default (10, 25, 50)
        Supersonic exit-to-throat area ratios, each greater than one.
    chemistry : {"equilibrium", "frozen"}, default "equilibrium"
        Shifting equilibrium, or composition frozen at the chamber.
    provider : EquilibriumProvider, optional
        Equilibrium provider; the local provider by default.

    Returns
    -------
    RocketPerformance
        Chamber, throat and exit stations with ``c*``, vacuum Isp and
        vacuum thrust coefficient.

    Raises
    ------
    InputError
        If ``chemistry`` is unknown.
    DomainError
        If the pressure or an area ratio is out of range, or a station is not
        bracketed inside 200 K to the chamber temperature.
    ConvergenceError
        If a station root does not converge.

    Notes
    -----
    The gas moves at its speed of sound in the throat, between ``p_c/2.5``
    and ``p_c/1.2``; the exits solve ``(rho u)_t / (rho u)_e = A_e/A_t`` on
    the supersonic side. Every state lies on the chamber isentrope [1]_ and
    comes from :class:`.isentrope.Isentrope`. Definitions of ``c*``, vacuum
    Isp and ``C_F`` follow [2]_.

    References
    ----------
    .. [1] NASA RP-1311, "Computer Program for Calculation of Complex Chemical
           Equilibrium Compositions and Applications, Part I: Analysis".
           https://ntrs.nasa.gov/citations/19950013764
    .. [2] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
           Elements", 9th ed., Wiley, 2017.
    """

    if chemistry not in ("equilibrium", "frozen"):
        raise InputError("Rocket chemistry must be equilibrium or frozen.", field="chemistry")
    if not isfinite(chamber_pressure_pa) or chamber_pressure_pa <= 0.0:
        raise DomainError("Chamber pressure must be positive.", field="chamber_pressure_pa")
    if chamber_pressure_pa > MAXIMUM_IDEAL_GAS_PRESSURE_PA:
        raise DomainError(
            f"Chamber pressure {chamber_pressure_pa:.4g} Pa exceeds the {MAXIMUM_IDEAL_GAS_PRESSURE_PA:.0e} Pa "
            "limit of the ideal-gas mixture model.",
            code="pressure_outside_ideal_gas_range", field="chamber_pressure_pa")
    ratios = tuple(float(value) for value in area_ratios)
    if not ratios or any(not isfinite(value) or value <= 1.0 for value in ratios):
        raise DomainError("Rocket area ratios must all exceed one.", field="area_ratios")
    active = provider or LocalEquilibriumProvider()
    expansion = _Expansion(reactants, active, chemistry, chamber_pressure_pa)
    pc = chamber_pressure_pa

    throat_state = expansion.path.throat()
    throat_flux = expansion.path.flux(throat_state)
    throat_velocity = expansion.velocity(throat_state)

    exits: list[RocketExit] = []
    for ratio in ratios:
        state = expansion.path.at_flux(throat_flux / ratio, supersonic=True)
        velocity = expansion.velocity(state)
        vacuum = velocity + state.pressure_pa * ratio / throat_flux
        exits.append(RocketExit(
            area_ratio=ratio,
            station=_station("exit", ratio, state, velocity),
            effective_exhaust_velocity_m_s=velocity,
            vacuum_effective_exhaust_velocity_m_s=vacuum,
            vacuum_specific_impulse_s=vacuum / STANDARD_GRAVITY_M_S2,
            vacuum_thrust_coefficient=(throat_flux * velocity + state.pressure_pa * ratio) / pc,
        ))
    return RocketPerformance(
        provider=active.name,
        provider_version=active.version,
        chemistry=chemistry,
        reactants=tuple(sorted((key.upper(), float(value)) for key, value in reactants.items())),
        chamber_pressure_pa=pc,
        chamber=_station("chamber", None, expansion.chamber, 0.0),
        throat=_station("throat", 1.0, throat_state, throat_velocity),
        exits=tuple(exits),
        characteristic_velocity_m_s=pc / throat_flux,
        warnings=(WarningMessage(
            code="ideal_rocket_assumptions",
            message=("Infinite-area combustor, adiabatic one-dimensional isentropic flow; "
                     "no kinetics, friction, divergence or condensed-phase lag."),
        ),),
    )
