"""Length of the flame on a coaxial injector element.

A coaxial element sends a slow inner stream, usually the oxidizer, through a fast annular stream of the other propellant. The
flame lies between them and closes where the inner fluid is used up. [1]_ derive its length from entrainment: the inner
stream draws the outer one in with a velocity ``u' (rho_o/rho_i)^(1/2)``, and it has drawn in enough where the mixture on the
axis is stoichiometric. This gives

    ``L / d_i = C / (X M_e^(1/2))``,    ``M_e = rho_e u_o^2 / (rho_i u_i^2)``.

* ``X`` is the share of the inner fluid in the volume of the stoichiometric mixture, with the densities at injection. For two
  gases of one temperature it is the mole fraction of [1]_. Cold hydrogen and liquid oxygen differ by a factor of three from it.
* ``rho_e`` is the density of an outer stream that does not react and yet mixes to the same temperature and molar mass as the
  flame does (equivalence principle). It lies on the straight line from the pure inner fluid through the stoichiometric
  state: ``T_e = T_i + (T_s - T_i)/(1 - X_m)`` and ``W_e = W_i + (W_s - W_i)/(1 - X_m)`` with the mole fraction ``X_m``.
  [1]_ take the tangent of the temperature at the inner fluid instead. The line needs no derivative of the equilibrium and brings
  the three measured groups closer together (scatter 13 % against 24 %).
* ``C`` comes from 12 flames of oxygen or air inside hydrogen at 4.4 to 8.4 atm, whose length [1]_ measured by the fluorescence
  of OH. It is the only constant. It has not been adjusted to a rocket combustor. Five flames of the same source at 1 atm, with a
  tenth of the Reynolds number, are shorter by a factor of 1.3 to 2.1; the model does not know this dependence.

The entrainment per length does not change along the flame, so the inner fluid burns evenly between injector and tip. This is the
``uniform`` distribution of :mod:`rocket_propulsion.acoustics.chamber_modes`.

References
----------
.. [1] SCHUMAKER-2008-COAX. S. A. Schumaker and J. F. Driscoll, "Mixing Lengths of Reacting and Nonreacting Coaxial Injectors in a
       Laboratory Rocket Combustor", AIAA 2008-5022, 2008, Eqs. (3)-(9), Table 1, Fig. 6.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import fsum, pi, sqrt

from rocket_propulsion.core.constants import MOLAR_GAS_CONSTANT_J_MOL_K
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.validation import real
from rocket_propulsion.thermochemistry.combustion_efficiency import CEA_OXIDATION_STATES
from rocket_propulsion.thermochemistry.equilibrium import (
    EquilibriumProblem,
    LocalEquilibriumProvider,
)
from rocket_propulsion.thermochemistry.species import get_species
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

from ._checks import positive
from .injected_state import InjectedState

__all__ = ["LENGTH_CONSTANT", "LENGTH_CONSTANT_RANGE", "CoaxialElement", "CoaxialFlame", "CoaxialStream", "coaxial_flame",
           "gas_stream", "injected_stream"]

#: Mean and extremes of ``L X M_e^(1/2) / d_i`` over groups 3, 4 and 5 of [1]_; ``tests/test_coaxial_flame.py`` finds them again.
LENGTH_CONSTANT = 5.4
LENGTH_CONSTANT_RANGE = (4.6, 6.5)

#: What the 12 flames cover.
_MEASURED = {"velocity ratio": (2.1, 8.2), "density ratio": (0.062, 0.071), "pressure": (4.4 * 101325.0, 8.4 * 101325.0)}
#: Fluids of :data:`.injected_state.INJECTED_FLUIDS` that burn or let burn.
_SPECIES = {"oxygen": "O2", "parahydrogen": "H2", "normal_hydrogen": "H2", "methane": "CH4", "nitrous_oxide": "N2O"}


@dataclass(frozen=True, slots=True)
class CoaxialElement:
    """Outlet of a coaxial element.

    Attributes
    ----------
    inner_diameter_m : float
        Of the inner stream.
    annulus_inner_diameter_m, annulus_outer_diameter_m : float
        Of the gap; the wall of the post lies between the first two diameters.
    """

    inner_diameter_m: float
    annulus_inner_diameter_m: float
    annulus_outer_diameter_m: float

    def __post_init__(self) -> None:
        for name in ("inner_diameter_m", "annulus_inner_diameter_m", "annulus_outer_diameter_m"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        if not self.inner_diameter_m <= self.annulus_inner_diameter_m < self.annulus_outer_diameter_m:
            raise DomainError("The diameters must grow from the inner stream to the outside of the gap.",
                              field="annulus_inner_diameter_m")

    @property
    def inner_area_m2(self) -> float:
        return 0.25 * pi * self.inner_diameter_m**2

    @property
    def outer_area_m2(self) -> float:
        return 0.25 * pi * (self.annulus_outer_diameter_m - self.annulus_inner_diameter_m) * (
            self.annulus_outer_diameter_m + self.annulus_inner_diameter_m)


@dataclass(frozen=True, slots=True)
class CoaxialStream:
    """One stream where it leaves the element.

    Attributes
    ----------
    mole_fractions : tuple of (str, float)
        Species of :mod:`rocket_propulsion.thermochemistry.species`; they add up to one.
    temperature_k, density_kg_m3 : float
    enthalpy_j_mol : float
        With the heat of formation, on the scale of the NASA polynomials.
    """

    mole_fractions: tuple[tuple[str, float], ...]
    temperature_k: float
    density_kg_m3: float
    enthalpy_j_mol: float

    def __post_init__(self) -> None:
        for name in ("temperature_k", "density_kg_m3"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        object.__setattr__(self, "enthalpy_j_mol", real(self.enthalpy_j_mol, "enthalpy_j_mol"))
        shares = tuple((get_species(name).key, positive(value, "mole_fractions")) for name, value in self.mole_fractions)
        if not shares or abs(fsum(value for _, value in shares) - 1.0) > 1e-9:
            raise DomainError("The mole fractions must add up to one.", field="mole_fractions")
        object.__setattr__(self, "mole_fractions", shares)

    @property
    def molar_mass_kg_mol(self) -> float:
        return fsum(value * get_species(name).molecular_mass_kg_mol for name, value in self.mole_fractions)

    @property
    def valence_per_mole(self) -> float:
        """Oxidation states of a mole: positive for a fuel, negative for an oxidizer."""
        terms = []
        for name, value in self.mole_fractions:
            for element, count in get_species(name).formula:
                if element not in CEA_OXIDATION_STATES:
                    raise InputError(f"No valence for the element {element!r}.", field="mole_fractions", code="unknown_valence")
                terms.append(value * count * CEA_OXIDATION_STATES[element])
        return fsum(terms)


def gas_stream(mole_fractions: Mapping[str, float], *, temperature_k: float, pressure_pa: float) -> CoaxialStream:
    """Stream of an ideal gas.

    Parameters
    ----------
    mole_fractions : mapping of str to float
        Amounts of the species; they are scaled to one.
    temperature_k : float
        From 200 K on, where the polynomials of the species begin.
    pressure_pa : float
    """
    temperature, pressure = positive(temperature_k, "temperature_k"), positive(pressure_pa, "pressure_pa")
    if not isinstance(mole_fractions, Mapping) or not mole_fractions:
        raise InputError("The composition must name at least one species.", field="mole_fractions")
    amounts = {name: positive(value, "mole_fractions") for name, value in mole_fractions.items()}
    whole = fsum(amounts.values())
    shares = tuple((name, value / whole) for name, value in amounts.items())
    mass = fsum(value * get_species(name).molecular_mass_kg_mol for name, value in shares)
    enthalpy = fsum(value * get_species(name).properties(temperature).enthalpy_molar_j_mol for name, value in shares)
    return CoaxialStream(shares, temperature, pressure * mass / (MOLAR_GAS_CONSTANT_J_MOL_K * temperature), enthalpy)


def injected_stream(state: InjectedState) -> CoaxialStream:
    """Stream of a liquid or a dense gas from its equation of state.

    Parameters
    ----------
    state : InjectedState
        From :func:`rocket_propulsion.injection.injected_state.injected_state` or ``vapor_state``.

    Notes
    -----
    The enthalpy is the heat of formation at 298.15 K plus the difference that the equation of state gives between the injected
    fluid and its dilute gas at 298.15 K.
    """
    if not isinstance(state, InjectedState) or state.enthalpy_j_kg is None:
        raise InputError("The state must come from injected_state or vapor_state.", field="state")
    if state.fluid not in _SPECIES:
        raise InputError("The composition of this fluid is not known here.", field="state", details={"supported": sorted(_SPECIES)})
    species = get_species(_SPECIES[state.fluid])
    if state.model == "ideal_gas":
        enthalpy = species.properties(state.temperature_k).enthalpy_molar_j_mol
    else:
        dilute = reference_fluid(state.fluid).state_tp(298.15, 1.0e3).enthalpy_j_kg
        enthalpy = species.heat_of_formation_j_mol_298 + (state.enthalpy_j_kg - dilute) * species.molecular_mass_kg_mol
    return CoaxialStream(((species.key, 1.0),), state.temperature_k, state.density_kg_m3, enthalpy)


@dataclass(frozen=True, slots=True)
class CoaxialFlame:
    """Flame of one element.

    Attributes
    ----------
    length_m : float
        From the exit of the element to the tip.
    shortest_m, longest_m : float
        With the smallest and the largest constant that was measured in the laboratory.
    inner_velocity_m_s, outer_velocity_m_s : float
    stoichiometric_mole_fraction, stoichiometric_volume_fraction : float
        ``X_m`` and ``X`` of the inner fluid.
    momentum_flux_ratio : float
        ``rho_o u_o^2 / (rho_i u_i^2)`` with the densities at injection.
    effective_density_kg_m3 : float
        ``rho_e``.
    effective_momentum_flux_ratio : float
        ``M_e``.
    flame_temperature_k : float
        Of the stoichiometric mixture in equilibrium.
    inner_excess : float
        Inner fluid of the element over what the outer fluid can burn; below one the flame closes on the axis.
    warnings : tuple of WarningMessage
    """

    length_m: float
    shortest_m: float
    longest_m: float
    inner_velocity_m_s: float
    outer_velocity_m_s: float
    stoichiometric_mole_fraction: float
    stoichiometric_volume_fraction: float
    momentum_flux_ratio: float
    effective_density_kg_m3: float
    effective_momentum_flux_ratio: float
    flame_temperature_k: float
    inner_excess: float
    warnings: tuple[WarningMessage, ...]


def coaxial_flame(element: CoaxialElement, inner: CoaxialStream, outer: CoaxialStream, *, inner_mass_flow_kg_s: float,
                  outer_mass_flow_kg_s: float, pressure_pa: float) -> CoaxialFlame:
    """Length of the flame of one coaxial element [1]_.

    Parameters
    ----------
    element : CoaxialElement
    inner, outer : CoaxialStream
        One of them a fuel, the other an oxidizer.
    inner_mass_flow_kg_s, outer_mass_flow_kg_s : float
        Of this element.
    pressure_pa : float
        Of the chamber.

    Returns
    -------
    CoaxialFlame

    Raises
    ------
    DomainError
        If the two streams cannot burn, if the outer stream cannot consume the inner one, or if it is not the faster one:
        the flame does not close then as the model assumes.

    Notes
    -----
    Each element burns alone. Neighbours, the wall, a recess, swirl and drops that leave the inner stream are not part of the
    model.

    References
    ----------
    .. [1] SCHUMAKER-2008-COAX. Schumaker and Driscoll, AIAA 2008-5022, 2008, Eqs. (3)-(9).
    """
    if not isinstance(element, CoaxialElement):
        raise InputError("element must be a CoaxialElement.", field="element")
    for stream, field in ((inner, "inner"), (outer, "outer")):
        if not isinstance(stream, CoaxialStream):
            raise InputError(f"{field} must be a CoaxialStream.", field=field)
    pressure = positive(pressure_pa, "pressure_pa")
    flow_in = positive(inner_mass_flow_kg_s, "inner_mass_flow_kg_s")
    flow_out = positive(outer_mass_flow_kg_s, "outer_mass_flow_kg_s")
    here, there = inner.valence_per_mole, outer.valence_per_mole
    if here * there >= 0.0:
        raise DomainError("One stream must be a fuel and the other an oxidizer.", field="outer", code="nothing_to_burn")
    needed = -here / there  # moles of the outer fluid that burn one mole of the inner one
    mass_in, mass_out = inner.molar_mass_kg_mol, outer.molar_mass_kg_mol
    excess = (flow_in / mass_in) * needed / (flow_out / mass_out)
    if excess >= 1.0:
        raise DomainError("The outer stream cannot burn the whole inner one: the flame does not close on the axis.",
                          field="outer_mass_flow_kg_s", code="open_flame", details={"inner_excess": excess})
    slow = flow_in / (inner.density_kg_m3 * element.inner_area_m2)
    fast = flow_out / (outer.density_kg_m3 * element.outer_area_m2)
    if fast <= slow:
        raise DomainError("The outer stream must be the faster one.", field="outer_mass_flow_kg_s", code="slow_annulus",
                          details={"velocity_ratio": fast / slow})
    moles = 1.0 / (1.0 + needed)
    volume_in, volume_out = mass_in / inner.density_kg_m3, needed * mass_out / outer.density_kg_m3
    share = volume_in / (volume_in + volume_out)
    amounts: dict[str, float] = {}
    for stream, count in ((inner, 1.0), (outer, needed)):
        for name, value in stream.mole_fractions:
            amounts[name] = amounts.get(name, 0.0) + count * value
    burned = LocalEquilibriumProvider().solve(EquilibriumProblem.hp(
        amounts, pressure_pa=pressure, target_enthalpy_j=inner.enthalpy_j_mol + needed * outer.enthalpy_j_mol))
    temperature = inner.temperature_k + (burned.temperature_k - inner.temperature_k) / (1.0 - moles)
    mass = mass_in + (burned.molecular_mass_kg_mol - mass_in) / (1.0 - moles)
    density = pressure * mass / (MOLAR_GAS_CONSTANT_J_MOL_K * temperature)
    head = inner.density_kg_m3 * slow**2
    effective = density * fast**2 / head
    unit = element.inner_diameter_m / (share * sqrt(effective))
    ratios = {"velocity ratio": fast / slow, "density ratio": outer.density_kg_m3 / inner.density_kg_m3, "pressure": pressure}
    outside = [f"{name} {ratios[name]:.3g} (measured {low:.3g} to {high:.3g})" for name, (low, high) in _MEASURED.items()
               if not low <= ratios[name] <= high]
    notes = [WarningMessage(
        "flame_length_from_gases", "The constant comes from flames of oxygen or air inside hydrogen, all gases, at 4 to 8 atm. "
        "The range of the length is that of the constant, not the error of this element.", severity="info", field="length_m")]
    if outside:
        notes.append(WarningMessage("outside_measured_flames", "Outside the measured flames: " + "; ".join(outside) + ".",
                                    severity="warning", field="length_m"))
    return CoaxialFlame(
        LENGTH_CONSTANT * unit, LENGTH_CONSTANT_RANGE[0] * unit, LENGTH_CONSTANT_RANGE[1] * unit, slow, fast, moles, share,
        outer.density_kg_m3 * fast**2 / head, density, effective, burned.temperature_k, excess, tuple(notes))
