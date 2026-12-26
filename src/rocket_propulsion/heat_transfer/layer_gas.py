"""Gas of a boundary layer: properties over enthalpy, and the flow outside the layer.

A boundary layer in a cooled nozzle spans the temperatures from the wall to the chamber. The march in
:mod:`.nozzle_layer` asks for temperature, density, viscosity and Prandtl number at a given enthalpy and pressure
some hundred thousand times, so :class:`LayerGas` holds them on an even grid of enthalpy at a few pressures. Three
gases are provided:

* :func:`perfect_layer_gas`: constant heat capacity and Prandtl number, viscosity as a power of the temperature;
* :func:`frozen_layer_gas`: a mixture whose composition does not change, with NASA polynomials and CEA transport data;
* :func:`equilibrium_layer_gas`: chemical equilibrium at every temperature, with the heat of reaction in the enthalpy
  and the transport of reaction heat in the Prandtl number (Lewis number one).

Frozen and equilibrium gas are the two limits of the chemistry in the layer: no reaction, and reactions that are fast
against the flow. A layer in a rocket lies between them, and the difference is part of the uncertainty of the result.

:func:`expand` follows the isentrope of any of these gases, which gives the flow at the edge of the layer from the area
ratio or from a measured wall pressure.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from math import exp, fsum, isfinite, log, sqrt

from rocket_propulsion.core.constants import MOLAR_GAS_CONSTANT_J_MOL_K
from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.numerics import bracketed_zero
from rocket_propulsion.core.validation import real

__all__ = ["Expansion", "LayerGas", "PropertySlice", "equilibrium_layer_gas", "expand", "frozen_layer_gas",
           "perfect_layer_gas"]

#: Nodes of the table over enthalpy, and temperatures at which slow property functions are evaluated before they are
#: interpolated to it with cubics. ``tests/test_nozzle_layer.py`` shows that twice as many change nothing that matters.
ENTHALPY_NODES, TEMPERATURE_NODES = 400, 40
#: The table reaches this much above the chamber temperature, because the enthalpy can overshoot inside a layer.
HEADROOM = 1.04


@dataclass(frozen=True, slots=True)
class PropertySlice:
    """Properties at one pressure on the even enthalpy grid ``first + k * step``."""

    first: float
    step: float
    temperature_k: Sequence[float]
    flow_energy_j_kg: Sequence[float]  #: pressure over density
    viscosity_pa_s: Sequence[float]
    prandtl_number: Sequence[float]

    def place(self, enthalpy_j_kg: float) -> tuple[int, float]:
        """Interval of the grid and the position in it."""
        position = (enthalpy_j_kg - self.first) / self.step
        index = min(max(int(position), 0), len(self.temperature_k) - 2)
        return index, position - index

    def value(self, column: Sequence[float], enthalpy_j_kg: float) -> float:
        index, weight = self.place(enthalpy_j_kg)
        return column[index] + weight * (column[index + 1] - column[index])

    def enthalpy(self, temperature_k: float) -> float:
        """Enthalpy at a temperature, by the inverse of the table."""
        column = self.temperature_k
        if not column[0] <= temperature_k <= column[-1]:
            raise DomainError(f"The gas of the layer is tabulated from {column[0]:.4g} to {column[-1]:.4g} K.",
                              field="wall_temperature_k", code="outside_property_table")
        index = min(max(bisect_right(column, temperature_k) - 1, 0), len(column) - 2)
        return self.first + self.step * (index + (temperature_k - column[index]) / (column[index + 1] - column[index]))


@dataclass(frozen=True, slots=True)
class LayerGas:
    """Properties of a gas over enthalpy at one or more pressures.

    Attributes
    ----------
    name : str
        What the gas is, for the record of a result.
    chemistry : {"perfect", "frozen", "equilibrium"}
        How the composition behaves inside the layer.
    chamber_temperature_k, chamber_enthalpy_j_kg : float
        State of the gas at rest.
    pressures_pa : tuple of float
        Rising pressures of the tables; one entry if only the density depends on the pressure.
    tables : tuple of PropertySlice
        One table for each pressure, all on the same grid of enthalpy.
    """

    name: str
    chemistry: str
    chamber_temperature_k: float
    chamber_enthalpy_j_kg: float
    pressures_pa: tuple[float, ...]
    tables: tuple[PropertySlice, ...]

    def at(self, pressure_pa: float) -> PropertySlice:
        """Table at a pressure, linear in its logarithm between two tables."""
        pressures, tables = self.pressures_pa, self.tables
        if pressure_pa <= pressures[0]:
            return tables[0]
        if pressure_pa >= pressures[-1]:
            return tables[-1]
        upper = bisect_right(pressures, pressure_pa)
        low, high = tables[upper - 1], tables[upper]
        weight = log(pressure_pa / pressures[upper - 1]) / log(pressures[upper] / pressures[upper - 1])

        def mixed(a: Sequence[float], b: Sequence[float]) -> list[float]:
            return [x + weight * (y - x) for x, y in zip(a, b, strict=True)]

        return PropertySlice(low.first, low.step, mixed(low.temperature_k, high.temperature_k),
                             mixed(low.flow_energy_j_kg, high.flow_energy_j_kg),
                             mixed(low.viscosity_pa_s, high.viscosity_pa_s),
                             mixed(low.prandtl_number, high.prandtl_number))


def cubic_interpolation(x: Sequence[float], y: Sequence[float], places: Sequence[float]) -> list[float]:
    """Value of the cubic through the four nearest points, for rising ``places`` inside ``x``."""
    count, found, index = len(x), [], 0
    if count < 4:
        raise DomainError("A cubic needs four points.", field="x")
    for place in places:
        while index < count - 2 and x[index + 1] < place:
            index += 1
        first = min(max(index - 1, 0), count - 4)
        total = 0.0
        for i in range(first, first + 4):
            term = y[i]
            for k in range(first, first + 4):
                if k != i:
                    term *= (place - x[k]) / (x[i] - x[k])
            total += term
        found.append(total)
    return found


def _positive(value: float, name: str) -> float:
    number = real(value, name)
    if not isfinite(number) or number <= 0.0:
        raise DomainError(f"{name} must be finite and positive.", field=name)
    return number


def _temperatures(lowest: float, highest: float, count: int) -> list[float]:
    if not 0.0 < lowest < highest:
        raise DomainError("The lowest temperature of the layer must be below the chamber temperature.",
                          field="lowest_temperature_k")
    return [lowest + (highest - lowest) * k / (count - 1) for k in range(count)]


def perfect_layer_gas(*, specific_heat_j_kg_k: float, gas_constant_j_kg_k: float, chamber_temperature_k: float,
                      viscosity_pa_s: float, viscosity_exponent: float = 0.6, prandtl_number: float,
                      lowest_temperature_k: float = 150.0) -> LayerGas:
    """Gas with constant heat capacity and Prandtl number.

    Parameters
    ----------
    specific_heat_j_kg_k, gas_constant_j_kg_k, prandtl_number : float
        Constants of the gas.
    chamber_temperature_k, viscosity_pa_s : float
        Temperature at rest and the viscosity there.
    viscosity_exponent : float, default 0.6
        ``mu ~ T^exponent``; 0.6 is the value behind the correction factor of Bartz's correlation.
    lowest_temperature_k : float, default 150
        Lower end of the table.
    """
    heat, constant = _positive(specific_heat_j_kg_k, "specific_heat_j_kg_k"), _positive(gas_constant_j_kg_k, "gas_constant_j_kg_k")
    if constant >= heat:
        raise DomainError("The gas constant must be below the heat capacity.", field="gas_constant_j_kg_k")
    chamber = _positive(chamber_temperature_k, "chamber_temperature_k")
    viscosity, prandtl = _positive(viscosity_pa_s, "viscosity_pa_s"), _positive(prandtl_number, "prandtl_number")
    exponent = real(viscosity_exponent, "viscosity_exponent")
    temperatures = _temperatures(_positive(lowest_temperature_k, "lowest_temperature_k"), HEADROOM * chamber, ENTHALPY_NODES)
    table = PropertySlice(heat * temperatures[0], heat * (temperatures[1] - temperatures[0]), temperatures,
                          [constant * value for value in temperatures],
                          [viscosity * (value / chamber) ** exponent for value in temperatures],
                          [prandtl] * len(temperatures))
    return LayerGas("constant properties", "perfect", chamber, heat * chamber, (1.0e5,), (table,))


def _even_table(temperatures: Sequence[float], enthalpies: Sequence[float], columns: Sequence[Sequence[float]],
                grid: Sequence[float]) -> PropertySlice:
    """Columns ``p / rho``, viscosity and Prandtl number over temperature, put on an even grid of enthalpy."""
    step = grid[1] - grid[0]
    flow, viscosity, prandtl = (cubic_interpolation(enthalpies, column, grid) for column in columns)
    return PropertySlice(grid[0], step, cubic_interpolation(enthalpies, temperatures, grid), flow, viscosity, prandtl)


def _grid(first: float, last: float) -> list[float]:
    step = (last - first) / (ENTHALPY_NODES - 1)
    return [first + step * k for k in range(ENTHALPY_NODES)]


def frozen_layer_gas(mole_fractions: Mapping[str, float], *, chamber_temperature_k: float,
                     lowest_temperature_k: float = 380.0) -> LayerGas:
    """Mixture of constant composition [1]_.

    Parameters
    ----------
    mole_fractions : mapping of str to float
        Composition, for example that of the chamber.
    chamber_temperature_k : float
        Temperature at rest.
    lowest_temperature_k : float, default 380
        Lower end of the table. The viscosity of water vapour is fitted from 373 K on; below it is extrapolated.

    References
    ----------
    .. [1] NASA RP-1311, "Computer Program for Calculation of Complex Chemical Equilibrium Compositions and
           Applications, Part I: Analysis", chapter 5. https://ntrs.nasa.gov/citations/19950013764
    """
    from rocket_propulsion.thermochemistry.species import get_species
    from rocket_propulsion.thermochemistry.transport import mixture_transport_properties

    chamber = _positive(chamber_temperature_k, "chamber_temperature_k")
    nodes = _temperatures(_positive(lowest_temperature_k, "lowest_temperature_k"), HEADROOM * chamber, TEMPERATURE_NODES)
    states = [mixture_transport_properties(mole_fractions, value, reacting=False, allow_extrapolation=True)
              for value in nodes]
    shares = dict(states[0].mole_fractions)
    constant = MOLAR_GAS_CONSTANT_J_MOL_K / fsum(
        share * get_species(name).molecular_mass_kg_mol for name, share in shares.items())
    enthalpies = [_mixture_enthalpy(shares, value) for value in nodes]
    table = _even_table(nodes, enthalpies, ([constant * value for value in nodes], [state.viscosity_pa_s for state in states],
                                            [state.frozen_prandtl for state in states]), _grid(enthalpies[0], enthalpies[-1]))
    return LayerGas("composition of the chamber", "frozen", chamber, _mixture_enthalpy(shares, chamber), (1.0e5,), (table,))


def equilibrium_layer_gas(reactants: Mapping[str, float], *, chamber_pressure_pa: float, lowest_pressure_pa: float,
                          lowest_temperature_k: float = 380.0, freezing_temperature_k: float = 1500.0,
                          pressures: int = 12) -> LayerGas:
    """Gas in chemical equilibrium at the local temperature and pressure [1]_.

    Parameters
    ----------
    reactants : mapping of str to float
        Reactants in moles, as for the equilibrium solver.
    chamber_pressure_pa, lowest_pressure_pa : float
        Pressures between which the table is made.
    lowest_temperature_k : float, default 380
        Lower end of the table at every pressure.
    freezing_temperature_k : float, default 1500
        Below it the composition stays that of this temperature (library choice). Equilibrium at a cold wall would make
        methane out of fuel-rich combustion gas, for which the flow leaves no time, and the heat of this reaction would go
        into the wall. With methane and oxygen at a mixture ratio of 3.0 and 100 bar, equilibrium at 1000 K holds 5 % of
        methane, at 1500 K 0.01 %. There the choice between 1250 and 1800 K moves the heat flux by 2.5 %.
    pressures : int, default 12
        Pressures of the table, evenly spaced in their logarithm. With twelve the characteristic velocity and the state
        at an area ratio of ten agree with the equilibrium solver within 1e-4.

    References
    ----------
    .. [1] NASA RP-1311, "Computer Program for Calculation of Complex Chemical Equilibrium Compositions and
           Applications, Part I: Analysis", chapter 5: conductivity and heat capacity of a reacting mixture.
           https://ntrs.nasa.gov/citations/19950013764
    """
    from rocket_propulsion.thermochemistry.equilibrium import (
        EquilibriumProblem,
        LocalEquilibriumProvider,
    )
    from rocket_propulsion.thermochemistry.transport import mixture_transport_properties

    top, bottom = _positive(chamber_pressure_pa, "chamber_pressure_pa"), _positive(lowest_pressure_pa, "lowest_pressure_pa")
    if bottom >= top or pressures < 2:
        raise DomainError("The table needs two pressures, the lower one below the chamber pressure.", field="lowest_pressure_pa")
    solver, amounts = LocalEquilibriumProvider(), dict(reactants)
    chamber = solver.solve(EquilibriumProblem.hp(amounts, pressure_pa=top))
    coldest = _positive(lowest_temperature_k, "lowest_temperature_k")
    frozen = max(_positive(freezing_temperature_k, "freezing_temperature_k"), coldest)
    levels = [bottom * (top / bottom) ** (k / (pressures - 1)) for k in range(pressures)]
    cold = []
    for level in levels:
        quenched = solver.solve(EquilibriumProblem.tp(amounts, temperature_k=frozen, pressure_pa=level))
        # Traces weigh nothing here, and the data of some of them end at 300 K.
        shares = {item.species: item.mole_fraction for item in quenched.species if item.mole_fraction > 1.0e-5}
        whole = fsum(shares.values())
        cold.append((quenched.gas_constant_j_kg_k, {name: share / whole for name, share in shares.items()}))
    # The tables have one grid of enthalpy. The frozen composition depends a little on the pressure, so most of them begin below the coldest temperature.
    start = min(_mixture_enthalpy(shares, coldest) for _, shares in cold)
    common = _temperatures(coldest, HEADROOM * chamber.temperature_k, TEMPERATURE_NODES)[1:]
    raw = []
    for level, (gas_constant, shares) in zip(levels, cold, strict=True):
        nodes, rows = [_temperature_at(shares, start, coldest), *common], []
        for temperature in nodes:
            if temperature > frozen:
                state = solver.solve(EquilibriumProblem.tp(amounts, temperature_k=temperature, pressure_pa=level))
                composition = {item.species: item.mole_fraction for item in state.species}
                transport = mixture_transport_properties(composition, temperature, allow_extrapolation=True)
                rows.append((state.enthalpy_j / state.total_mass_kg, state.gas_constant_j_kg_k * temperature,
                             transport.viscosity_pa_s, transport.equilibrium_prandtl))
            else:
                transport = mixture_transport_properties(shares, temperature, reacting=False, allow_extrapolation=True)
                rows.append((_mixture_enthalpy(shares, temperature), gas_constant * temperature, transport.viscosity_pa_s, transport.frozen_prandtl))
        raw.append((nodes, rows))
    grid = _grid(start, min(rows[-1][0] for _, rows in raw))
    tables = tuple(_even_table(nodes, [row[0] for row in rows], [[row[k] for row in rows] for k in (1, 2, 3)], grid)
                   for nodes, rows in raw)
    return LayerGas("equilibrium of the reactants", "equilibrium", chamber.temperature_k,
                    chamber.enthalpy_j / chamber.total_mass_kg, tuple(levels), tables)


def _mixture_enthalpy(shares: Mapping[str, float], temperature_k: float) -> float:
    from rocket_propulsion.thermochemistry.species import get_species

    mass = fsum(share * get_species(name).molecular_mass_kg_mol for name, share in shares.items())
    return fsum(share * get_species(name).properties(temperature_k).enthalpy_molar_j_mol
                for name, share in shares.items()) / mass


def _temperature_at(shares: Mapping[str, float], enthalpy_j_kg: float, highest_k: float) -> float:
    """Temperature of a frozen gas at an enthalpy that it has at ``highest_k`` or below."""
    from rocket_propulsion.thermochemistry.species import get_species

    lowest = max(get_species(name).minimum_temperature_k for name in shares)
    excess = [_mixture_enthalpy(shares, value) - enthalpy_j_kg for value in (lowest, highest_k)]
    if excess[0] > 0.0:
        raise DomainError("At this freezing temperature the composition depends so strongly on the pressure that no table holds the cold gas at all pressures. "
                          "Choose a higher one.", field="freezing_temperature_k", code="freezing_too_cold")
    return bracketed_zero(lambda value: _mixture_enthalpy(shares, value) - enthalpy_j_kg, lowest, highest_k, *excess)


@dataclass(frozen=True, slots=True)
class Expansion:
    """Isentrope of a gas from rest, over the logarithm of the pressure ratio.

    Attributes
    ----------
    chamber_pressure_pa : float
        Pressure at rest.
    step : float
        Step of ``ln(p0 / p)``.
    enthalpy_j_kg, velocity_m_s, density_kg_m3 : tuple of float
        State at every step.
    throat : float
        ``ln(p0 / p)`` of the largest mass flux.
    throat_mass_flux_kg_m2_s : float
        Largest mass flux.
    """

    chamber_pressure_pa: float
    step: float
    enthalpy_j_kg: tuple[float, ...]
    velocity_m_s: tuple[float, ...]
    density_kg_m3: tuple[float, ...]
    throat: float
    throat_mass_flux_kg_m2_s: float

    def _cubic(self, column: Sequence[float], place: float) -> float:
        """Cubic through four neighbours at ``ln(p0 / p) = place``."""
        position = place / self.step
        first = min(max(int(position) - 1, 0), len(column) - 4)
        t = position - first
        a, b, c, d = column[first:first + 4]
        return (-a * (t - 1.0) * (t - 2.0) * (t - 3.0) + 3.0 * b * t * (t - 2.0) * (t - 3.0)
                - 3.0 * c * t * (t - 1.0) * (t - 3.0) + d * t * (t - 1.0) * (t - 2.0)) / 6.0

    def state(self, place: float) -> tuple[float, float, float, float]:
        """Pressure, enthalpy, velocity and density at ``ln(p0 / p) = place``."""
        enthalpy = self._cubic(self.enthalpy_j_kg, place)
        velocity = sqrt(max(2.0 * (self.enthalpy_j_kg[0] - enthalpy), 0.0))
        return self.chamber_pressure_pa * exp(-place), enthalpy, velocity, self._cubic(self.density_kg_m3, place)

    def mass_flux(self, place: float) -> float:
        _, _, velocity, density = self.state(place)
        return density * velocity

    def place_of_area_ratio(self, area_ratio: float, supersonic: bool) -> float:
        """``ln(p0 / p)`` where the area over that of the throat has a value."""
        if area_ratio <= 1.0:
            return self.throat
        flux = self.throat_mass_flux_kg_m2_s / area_ratio
        low, high = (self.throat, (len(self.density_kg_m3) - 1) * self.step) if supersonic else (0.0, self.throat)
        if supersonic and self.mass_flux(high) > flux:
            raise DomainError("The nozzle expands further than the table of the gas reaches.", field="contour",
                              code="outside_property_table")
        for _ in range(200):
            middle = 0.5 * (low + high)
            if (self.mass_flux(middle) > flux) == supersonic:
                low = middle
            else:
                high = middle
            if high - low <= 1.0e-15 * max(high, 1.0):
                break
        return 0.5 * (low + high)


def expand(gas: LayerGas, chamber_pressure_pa: float, *, lowest_pressure_ratio: float = 1.0e-4,
           step: float = 0.01) -> Expansion:
    """Expand a gas from rest at constant entropy: ``dh = dp / rho``.

    Parameters
    ----------
    gas : LayerGas
        Properties over enthalpy and pressure.
    chamber_pressure_pa : float
        Pressure at rest.
    lowest_pressure_ratio : float, default 1e-4
        End of the expansion. It ends earlier where the table of the gas ends.
    step : float, default 0.01
        Step of ``ln(p0 / p)`` of the fourth-order Runge-Kutta march.

    Returns
    -------
    Expansion
    """
    start = _positive(chamber_pressure_pa, "chamber_pressure_pa")
    end = log(1.0 / _positive(lowest_pressure_ratio, "lowest_pressure_ratio"))
    single = len(gas.tables) == 1
    table = gas.tables[0]

    def flow_energy(enthalpy: float, place: float) -> float:
        source = table if single else gas.at(start * exp(-place))
        return source.value(source.flow_energy_j_kg, enthalpy)

    enthalpies = [gas.chamber_enthalpy_j_kg]
    count = max(int(end / step), 8)
    for k in range(count):
        place, h = k * step, enthalpies[-1]
        one = flow_energy(h, place)
        two = flow_energy(h - 0.5 * step * one, place + 0.5 * step)
        three = flow_energy(h - 0.5 * step * two, place + 0.5 * step)
        four = flow_energy(h - step * three, place + step)
        following = h - step * (one + 2.0 * two + 2.0 * three + four) / 6.0
        if following < table.first:
            break
        enthalpies.append(following)
    if len(enthalpies) < 8:
        raise ConvergenceError("The table of the gas ends before it reaches the speed of sound.", code="outside_property_table")
    velocities = [sqrt(max(2.0 * (enthalpies[0] - h), 0.0)) for h in enthalpies]
    densities = [start * exp(-k * step) / flow_energy(h, k * step) for k, h in enumerate(enthalpies)]
    fluxes = [density * velocity for density, velocity in zip(densities, velocities, strict=True)]
    peak = max(range(len(fluxes)), key=fluxes.__getitem__)
    if peak in (0, len(fluxes) - 1):
        raise ConvergenceError("The gas does not reach the speed of sound inside its table.", code="outside_property_table")
    draft = Expansion(start, step, tuple(enthalpies), tuple(velocities), tuple(densities), peak * step, fluxes[peak])
    throat = _maximum(draft.mass_flux, (peak - 1) * step, (peak + 1) * step)
    return Expansion(start, step, draft.enthalpy_j_kg, draft.velocity_m_s, draft.density_kg_m3, throat,
                     draft.mass_flux(throat))


def _maximum(function: Callable[[float], float], low: float, high: float) -> float:
    """Place of the largest value of a function with one maximum, by golden sections."""
    ratio = 0.5 * (sqrt(5.0) - 1.0)
    a, b = high - ratio * (high - low), low + ratio * (high - low)
    fa, fb = function(a), function(b)
    for _ in range(80):
        if fa < fb:
            low, a, fa = a, b, fb
            b = low + ratio * (high - low)
            fb = function(b)
        else:
            high, b, fb = b, a, fa
            a = high - ratio * (high - low)
            fa = function(a)
        if high - low < 1.0e-9:
            break
    return 0.5 * (low + high)
