"""Hydrogen flames between two gas streams, described over the mixture fraction: unmixed, burned to equilibrium, and with reactions that take time.

The mixture fraction ``Z`` is the mass that came from the fuel stream over all mass. When all species and heat diffuse alike and the pressure is constant, the elements and the enthalpy are straight lines over ``Z``. Three
states follow:

* **mixed** and not reacted: every species is a straight line too;
* **equilibrium**, which reactions reach when they are much faster than mixing;
* a **flamelet**, the thin flame of a turbulent flow. In it the species diffuse in ``Z`` as fast as they react [1]_::

    0 = chi(Z)/2 d2Y_k/dZ2 + W_k w_k/rho

``chi = 2 D |grad Z|^2`` is the scalar dissipation rate, the inverse of a mixing time. It is taken over ``Z`` as in a layer between two opposed streams [1]_, ``chi = chi_st exp(2 e(Z_st)^2 - 2 e(Z)^2)`` with
``e(Z) = erfc^-1(2 Z)``, or as the caller gives it.

Faster mixing cools the flame. At a largest dissipation it goes out: the burning states turn back there (:func:`extinction`).

The equations are solved with central differences on places that are moved to where the solution bends, by implicit time steps that grow until they are Newton's method; blocks of one place each are eliminated in order.

Limits: hydrogen, oxygen, nitrogen and water; equal diffusion of all species and heat, which hydrogen violates, so an attached laminar flame is not described; no radiation; gases of 300 K or more, because the
data of HO2 and H2O2 start there.

References
----------
.. [1] PETERS-1984-FLAMELETS. N. Peters, "Laminar Diffusion Flamelet Models in Non-Premixed Turbulent Combustion", Progress in Energy and Combustion Science 10, 319-339, 1984.
.. [2] GRI-MECH-3.0. G. P. Smith et al., "GRI-Mech 3.0", http://combustion.berkeley.edu/gri-mech/version30/text30.html
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import exp, fsum, isfinite, log, sqrt
from operator import mul
from statistics import NormalDist

from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.validation import numeric_range_guard, real

from .equilibrium import EquilibriumProblem, LocalEquilibriumProvider
from .kinetics import _compile
from .kinetics_mechanisms import gri30_h2o2_mechanism
from .nasa_polynomials import UNIVERSAL_GAS_CONSTANT_J_MOL_K as _R
from .presumed_pdf import MixtureDistribution
from .species import get_species

__all__ = ["Extinction", "GasStreams", "MixtureProfile", "equilibrium_profile", "extinction", "flamelet", "flamelet_history", "mixed_profile"]

#: Electrons that an atom gives when it burns; the mixture fraction is stoichiometric where they add up to nothing.
_VALENCE = {"H": 1.0, "O": -2.0, "N": 0.0}
_NORMAL = NormalDist()
#: The thermodynamic data of HO2 and H2O2 start here.
_COLDEST = 300.0


@dataclass(frozen=True, slots=True)
class GasStreams:
    """Two gas streams that mix at constant pressure.

    Attributes
    ----------
    fuel, oxidizer : mapping of str to float
        Mole fractions of H2, O2, H2O, N2 and radicals of hydrogen and oxygen; they are scaled to add up to one.
    fuel_temperature_k, oxidizer_temperature_k : float
        From 300 K.
    pressure_pa : float
    """

    fuel: Mapping[str, float]
    fuel_temperature_k: float
    oxidizer: Mapping[str, float]
    oxidizer_temperature_k: float
    pressure_pa: float

    def __post_init__(self) -> None:
        species = gri30_h2o2_mechanism(True).species
        for name in ("fuel", "oxidizer"):
            given = {str(key): real(value, name) for key, value in dict(getattr(self, name)).items()}
            if not given or any(key not in species for key in given):
                raise InputError(f"The {name} may consist of {', '.join(species)}.", code="unknown_species", field=name)
            total = fsum(given.values())
            if any(value < 0.0 for value in given.values()) or total <= 0.0:
                raise DomainError(f"The mole fractions of the {name} must not be negative and must add up to more than zero.", field=name)
            object.__setattr__(self, name, {key: value / total for key, value in given.items()})
        for name in ("fuel_temperature_k", "oxidizer_temperature_k"):
            value = real(getattr(self, name), name)
            if not _COLDEST <= value <= 6000.0:
                raise DomainError("The temperature of a stream must be from 300 to 6000 K.", code="property_temperature_out_of_range", field=name)
            object.__setattr__(self, name, value)
        pressure = real(self.pressure_pa, "pressure_pa")
        if not 1e3 <= pressure <= 1e8:
            raise DomainError("The pressure must be from 1 kPa to 100 MPa.", field="pressure_pa")
        object.__setattr__(self, "pressure_pa", pressure)
        if self._demand(1) <= 0.0 or self._demand(0) >= 0.0:
            raise DomainError("The fuel must need oxygen and the oxidizer must bring it.", code="nothing_burns", field="oxidizer")

    def __hash__(self) -> int:
        return hash((tuple(sorted(self.fuel.items())), self.fuel_temperature_k, tuple(sorted(self.oxidizer.items())), self.oxidizer_temperature_k, self.pressure_pa))

    def _moles(self, side: int) -> list[float]:
        """Moles of each species of the mechanism in a kilogram of a stream; ``side`` is the mixture fraction of the stream."""
        species = gri30_h2o2_mechanism(True).species
        fractions = self.fuel if side else self.oxidizer
        mass = fsum(value * get_species(key).molecular_mass_kg_mol for key, value in fractions.items())
        return [fractions.get(key, 0.0) / mass for key in species]

    def _demand(self, side: int) -> float:
        """Oxygen that a kilogram of the stream needs, in electrons per kilogram."""
        found = zip(gri30_h2o2_mechanism(True).species, self._moles(side), strict=True)
        return fsum(moles * _VALENCE[element] * atoms for key, moles in found for element, atoms in get_species(key).formula)

    @property
    def stoichiometric_mixture_fraction(self) -> float:
        """Mixture fraction at which fuel and oxygen just suffice for each other."""
        fuel, oxidizer = self._demand(1), self._demand(0)
        return -oxidizer / (fuel - oxidizer)

    def moles_per_kg(self, mixture_fraction: float) -> list[float]:
        """Moles of each species in a kilogram of the unreacted mixture."""
        return [(1.0 - mixture_fraction) * a + mixture_fraction * b for a, b in zip(self._moles(0), self._moles(1), strict=True)]

    def enthalpy_j_kg(self, mixture_fraction: float) -> float:
        """Enthalpy of the mixture, the same whether it has reacted or not."""
        ends = []
        for side, temperature in ((0, self.oxidizer_temperature_k), (1, self.fuel_temperature_k)):
            relative = _compile(gri30_h2o2_mechanism(True)).thermo(temperature)[1]
            ends.append(_R * temperature * fsum(a * b for a, b in zip(self._moles(side), relative, strict=True)))
        return (1.0 - mixture_fraction) * ends[0] + mixture_fraction * ends[1]


@dataclass(frozen=True, slots=True, eq=False)
class MixtureProfile:
    """State of the gas over the mixture fraction.

    Attributes
    ----------
    kind : str
        ``mixed``, ``equilibrium``, ``flamelet`` or ``history``.
    streams : GasStreams
    mixture_fractions : tuple of float
        From 0 to 1.
    temperatures_k : tuple of float
    species : tuple of str
    moles_per_kg : tuple of tuple of float
        One row for each mixture fraction.
    stoichiometric_dissipation_1_s : float or None
        Scalar dissipation rate at the stoichiometric mixture, for a flamelet.
    temperature_error_k : float or None
        Change of the largest temperature when every interval of a steady flamelet is halved.
    warnings : tuple of WarningMessage
    """

    kind: str
    streams: GasStreams
    mixture_fractions: tuple[float, ...]
    temperatures_k: tuple[float, ...]
    species: tuple[str, ...]
    moles_per_kg: tuple[tuple[float, ...], ...]
    stoichiometric_dissipation_1_s: float | None = None
    temperature_error_k: float | None = None
    warnings: tuple[WarningMessage, ...] = ()

    def mole_fractions(self, species: str) -> tuple[float, ...]:
        """Mole fraction of a species at every mixture fraction."""
        if species not in self.species:
            raise InputError(f"The species are {', '.join(self.species)}.", code="unknown_species", field="species")
        k = self.species.index(species)
        return tuple(row[k] / fsum(row) for row in self.moles_per_kg)

    @property
    def densities_kg_m3(self) -> tuple[float, ...]:
        """Density at every mixture fraction."""
        return tuple(self.streams.pressure_pa / (_R * temperature * fsum(row)) for temperature, row in zip(self.temperatures_k, self.moles_per_kg, strict=True))

    @property
    def highest_temperature_k(self) -> float:
        """Largest temperature of the profile."""
        return max(self.temperatures_k)

    def average(self, distribution: MixtureDistribution) -> dict[str, float]:
        """Mean temperature and mole fractions for a fluctuating mixture; the key of the temperature is ``temperature_k`` [1]_.

        Mean and variance of the distribution decide the kind of average: with time averages of a measurement the result is a time average, with density-weighted ones it is density-weighted.

        References
        ----------
        .. [1] PETERS-1984-FLAMELETS.
        """
        weights = distribution.weights(self.mixture_fractions)
        columns = {"temperature_k": self.temperatures_k, **{key: self.mole_fractions(key) for key in self.species}}
        return {key: fsum(weight * value for weight, value in zip(weights, values, strict=True)) for key, values in columns.items()}


# Places ------------------------------------------------------------------------------------------------------------------------------


def _places(stoichiometric: float, count: int) -> list[float]:
    """Mixture fractions from 0 to 1, close together around the stoichiometric one."""
    width = 0.6 * min(stoichiometric, 1.0 - stoichiometric)
    left, right = -_asinh(stoichiometric / width), _asinh((1.0 - stoichiometric) / width)
    found = [stoichiometric + width * _sinh(left + (right - left) * k / (count - 1)) for k in range(count)]
    found[0], found[-1] = 0.0, 1.0
    return found


def _asinh(x: float) -> float:
    return log(x + sqrt(x * x + 1.0))


def _sinh(x: float) -> float:
    return 0.5 * (exp(x) - exp(-x))


def _checked_places(places: Sequence[float] | None, streams: GasStreams) -> list[float]:
    if places is None:
        return _places(streams.stoichiometric_mixture_fraction, 81)
    found = [real(value, "mixture_fractions") for value in places]
    if len(found) < 5 or found[0] != 0.0 or found[-1] != 1.0 or any(right <= left for left, right in pairwise(found)):
        raise DomainError("At least five mixture fractions must rise from 0 to 1.", field="mixture_fractions")
    return found


# Unmixed and equilibrium -------------------------------------------------------------------------------------------------------------


Thermo = Callable[[float], tuple[list[float], list[float], list[float]]]


def _temperature(thermo: Thermo, moles: Sequence[float], enthalpy: float, guess: float) -> tuple[float, list[float], list[float], list[float], float]:
    """Temperature from the enthalpy, with ``cp/R``, ``h/(RT)``, ``s/R`` of the species and the heat capacity in J/(kg K)."""
    value = guess
    for _ in range(60):
        heat, relative, entropy = thermo(value)
        capacity = _R * fsum(map(mul, moles, heat))
        step = (enthalpy - _R * value * fsum(map(mul, moles, relative))) / capacity
        step = min(max(step, -0.3 * value), 0.3 * value)
        value = min(max(value + step, _COLDEST), 6000.0)
        if abs(step) < 1e-9 * value:
            heat, relative, entropy = thermo(value)
            return value, heat, relative, entropy, _R * fsum(map(mul, moles, heat))
    raise ConvergenceError("The temperature of the mixture was not found.", code="flamelet_temperature")


def mixed_profile(streams: GasStreams, mixture_fractions: Sequence[float] | None = None) -> MixtureProfile:
    """Mixture of the two streams without any reaction.

    Parameters
    ----------
    streams : GasStreams
    mixture_fractions : sequence of float, optional
        Rising, from 0 to 1. By default 81 places, close together around the stoichiometric mixture.
    """
    places = _checked_places(mixture_fractions, streams)
    rows, temperatures, value = [], [], streams.oxidizer_temperature_k
    thermo = _compile(gri30_h2o2_mechanism(True)).thermo
    for place in places:
        moles = streams.moles_per_kg(place)
        value = _temperature(thermo, moles, streams.enthalpy_j_kg(place), value)[0]
        rows.append(tuple(moles))
        temperatures.append(value)
    return MixtureProfile("mixed", streams, tuple(places), tuple(temperatures), gri30_h2o2_mechanism(True).species, tuple(rows))


def equilibrium_profile(streams: GasStreams, mixture_fractions: Sequence[float] | None = None) -> MixtureProfile:
    """Mixture whose reactions have come to equilibrium at constant enthalpy and pressure.

    Parameters
    ----------
    streams : GasStreams
    mixture_fractions : sequence of float, optional
        Rising, from 0 to 1. By default 81 places, close together around the stoichiometric mixture.
    """
    places, species = _checked_places(mixture_fractions, streams), gri30_h2o2_mechanism(True).species
    provider, rows, temperatures = LocalEquilibriumProvider(), [], []
    for place in places:
        moles = {key: value for key, value in zip(species, streams.moles_per_kg(place), strict=True) if value > 0.0}
        elements = {element for key in moles for element, _ in get_species(key).formula}
        allowed = tuple(key for key in species if {element for element, _ in get_species(key).formula} <= elements)
        found = provider.solve(EquilibriumProblem.hp(moles, pressure_pa=streams.pressure_pa, target_enthalpy_j=streams.enthalpy_j_kg(place), candidate_species=allowed))
        amounts = {item.species: item.moles for item in found.species}
        rows.append(tuple(amounts.get(key, 0.0) / found.total_mass_kg for key in species))
        temperatures.append(found.temperature_k)
    return MixtureProfile("equilibrium", streams, tuple(places), tuple(temperatures), species, tuple(rows))


# Flamelet ----------------------------------------------------------------------------------------------------------------------------


def _opposed_streams(stoichiometric: float) -> Callable[[float], float]:
    """Scalar dissipation over its stoichiometric value in a layer between two opposed streams [1]_: ``exp(-2 erfc^-1(2Z)^2)``, scaled."""
    reference = _NORMAL.inv_cdf(stoichiometric) ** 2

    def shape(place: float) -> float:
        return exp(reference - _NORMAL.inv_cdf(place) ** 2) if 0.0 < place < 1.0 else 0.0
    return shape


def _inverse(matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    """Inverse of a small matrix by elimination in place, with the largest pivot of each column."""
    rows, size, exchanged = [list(row) for row in matrix], len(matrix), []
    for column in range(size):
        pivot = max(range(column, size), key=lambda i: abs(rows[i][column]))
        if rows[pivot][column] == 0.0:
            raise ConvergenceError("The equations of the flamelet are singular.", code="flamelet_singular")
        rows[column], rows[pivot] = rows[pivot], rows[column]
        exchanged.append(pivot)
        head = rows[column]
        scale, head[column] = 1.0 / head[column], 1.0
        head = rows[column] = [value * scale for value in head]
        for i, row in enumerate(rows):
            factor = row[column]
            if i != column and factor != 0.0:
                row[column] = 0.0
                rows[i] = [value - factor * other for value, other in zip(row, head, strict=True)]
    for column in range(size - 1, -1, -1):
        pivot = exchanged[column]
        if pivot != column:
            for row in rows:
                row[column], row[pivot] = row[pivot], row[column]
    return rows


class _Flamelet:
    """Equations of a flamelet on given places."""

    def __init__(self, streams: GasStreams, places: Sequence[float], shape: Callable[[float], float]) -> None:
        self.streams, self.places = streams, list(places)
        self.compiled = _compile(gri30_h2o2_mechanism(True))
        self.size = self.compiled.size - 1  # nitrogen comes last and only mixes
        self.enthalpy = [streams.enthalpy_j_kg(place) for place in places]
        self.nitrogen = [streams.moles_per_kg(place)[-1] for place in places]
        self.guess = [1500.0] * len(places)
        self.stencil: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)]
        for left, middle, right in zip(places, places[1:], places[2:], strict=False):
            relative = real(shape(middle), "shape")
            if relative < 0.0:
                raise DomainError("The dissipation cannot be negative.", field="shape")
            below, above, factor = middle - left, right - middle, 0.5 * relative
            self.stencil.append((2.0 * factor / (below * (below + above)), -2.0 * factor / (below * above), 2.0 * factor / (above * (below + above))))

    def source(self, i: int, moles: Sequence[float], *, slopes: bool = True) -> tuple[list[float], list[list[float]]]:
        """Production of every reacting species in mol/(kg s) and, if asked for, its derivatives with the moles, at constant enthalpy and pressure."""
        whole, size, pressure = [*moles, self.nitrogen[i]], self.size, self.streams.pressure_pa
        temperature, _, relative, entropy, capacity = _temperature(self.compiled.thermo, whole, self.enthalpy[i], self.guess[i])
        self.guess[i] = temperature
        total = fsum(whole)

        def production(value: float, h: Sequence[float], s: Sequence[float]) -> tuple[float, list[float], list[float], list[float]]:
            density = pressure / (_R * value * total)
            concentrations = [density * max(mole, 0.0) for mole in whole]
            constants = self.compiled.equilibrium_constants(value, h, s)
            made = self.compiled.rates(value, concentrations, 1.0, constants)[3]
            return density, concentrations, constants, [rate / density for rate in made]

        density, concentrations, constants, made = production(temperature, relative, entropy)
        if not slopes:
            return made[:size], []
        warmer = temperature * (1.0 + 1e-6)
        _, h, s = self.compiled.thermo(warmer)
        over_temperature = [(b - a) / (warmer - temperature) for a, b in zip(made, production(warmer, h, s)[3], strict=True)]
        jacobian = self.compiled.rates_jacobian(temperature, concentrations, 1.0, constants)
        rows = []
        for k in range(size):
            row = jacobian[k]
            shift = (made[k] - fsum(map(mul, row, concentrations)) / density) / total
            warm = over_temperature[k] * _R * temperature / capacity
            rows.append([row[j] + shift - warm * relative[j] for j in range(size)])
        return made[:size], rows

    def rates(self, state: Sequence[Sequence[float]], dissipation: float) -> list[list[float]]:
        """Change of every species at the inner places in mol/(kg s), by mixing and reaction."""
        found = []
        for i in range(1, len(self.places) - 1):
            low, middle, high = (dissipation * value for value in self.stencil[i])
            here = state[i]
            made = self.source(i, here, slopes=False)[0]
            found.append([low * a + middle * b + high * c + d for a, b, c, d in zip(state[i - 1], here, state[i + 1], made, strict=True)])
        return found

    def factor(self, state: Sequence[Sequence[float]], dissipation: float, step: float) -> tuple[list[list[list[float]]], list[list[float]], list[list[float]]]:
        """Eliminated blocks of ``1/step - d(rate)/d(state)``, with the rates by reaction and by mixing at the inner places."""
        inverse_step, size = 0.0 if step == float("inf") else 1.0 / step, self.size
        inverses: list[list[list[float]]] = []
        reactions, mixings = [], []
        for i in range(1, len(self.places) - 1):
            low, middle, high = (dissipation * value for value in self.stencil[i])
            here = state[i]
            made, matrix = self.source(i, here)
            reactions.append(made)
            mixings.append([low * a + middle * b + high * c for a, b, c in zip(state[i - 1], here, state[i + 1], strict=True)])
            block = [[-value for value in row] for row in matrix]
            for k in range(size):
                block[k][k] += inverse_step - middle
            if i > 1:
                before = low * dissipation * self.stencil[i - 1][2]
                block = [[value - before * other for value, other in zip(row, prior, strict=True)] for row, prior in zip(block, inverses[-1], strict=True)]
            inverses.append(_inverse(block))
        return inverses, reactions, mixings

    def back(self, inverses: Sequence[Sequence[Sequence[float]]], right: Sequence[Sequence[float]], dissipation: float) -> list[list[float]]:
        """Solution of the eliminated equations for one right-hand side at the inner places."""
        known: list[list[float]] = []
        for i, (inverse, vector) in enumerate(zip(inverses, right, strict=True), 1):
            if i > 1:
                low = dissipation * self.stencil[i][0]
                vector = [value + low * other for value, other in zip(vector, known[-1], strict=True)]
            known.append([fsum(map(mul, row, vector)) for row in inverse])
        found = [known[-1]]
        for i in range(len(known) - 1, 0, -1):
            high = dissipation * self.stencil[i][2]
            nearer = found[-1]
            found.append([value + high * fsum(map(mul, row, nearer)) for value, row in zip(known[i - 1], inverses[i - 1], strict=True)])
        return found[::-1]

    def solve(self, state: list[list[float]], dissipation: float, step: float, *, control: tuple[int, float] | None = None) -> tuple[list[list[float]], float, float]:
        """One implicit step: the change of the state, its size, and the change of ``ln chi`` that holds the temperature of a place.

        ``step`` is the time step, infinite for Newton's method. ``control`` names a place and the temperature that it must get.
        """
        inverses, reactions, mixings = self.factor(state, dissipation, step)
        still = [0.0] * self.size
        change = [still, *self.back(inverses, [[a + b for a, b in zip(one, other, strict=True)] for one, other in zip(reactions, mixings, strict=True)], dissipation), still]
        shift = 0.0
        if control is not None:
            driven = [still, *self.back(inverses, mixings, dissipation), still]
            place, target = control
            temperature, _, relative, _, capacity = _temperature(self.compiled.thermo, [*state[place], self.nitrogen[place]], self.enthalpy[place], self.guess[place])
            slopes = [-_R * temperature * value / capacity for value in relative[:self.size]]
            plain, forced = (fsum(a * b for a, b in zip(slopes, one[place], strict=True)) for one in (change, driven))
            shift = (target - temperature - plain) / forced
            change = [[a + shift * b for a, b in zip(one, other, strict=True)] for one, other in zip(change, driven, strict=True)]
        return change, max(max(abs(a) for a in delta) / fsum(row) for delta, row in zip(change, state, strict=True)), shift

    def settle(self, state: list[list[float]], dissipation: float, first: float) -> list[list[float]]:
        """Steady state by implicit time steps that grow as long as nothing becomes negative."""
        step, state = first, [list(row) for row in state]
        for _ in range(400):
            try:
                change, size, _ = self.solve(state, dissipation, step)
            except (ConvergenceError, DomainError, OverflowError):
                step *= 0.1
                if step < 1e-14 / max(dissipation, 1e-30):
                    break
                continue
            smallest = min(min(a + b for a, b in zip(row, delta, strict=True)) for row, delta in zip(state, change, strict=True))
            if smallest < -1e-9 or size > 0.3:
                step = min(step, 1e6 / dissipation) * 0.25
                if step < 1e-14 / max(dissipation, 1e-30):
                    break
                continue
            state = [[max(a + b, 0.0) for a, b in zip(row, delta, strict=True)] for row, delta in zip(state, change, strict=True)]
            if step == float("inf") and size < 1e-10:
                return state
            step = float("inf") if step > 1e3 / dissipation and size < 1e-4 else step * (4.0 if size < 0.1 else 1.5)
        raise ConvergenceError("The flamelet did not settle.", code="flamelet_not_converged")

    def temperatures(self, state: Sequence[Sequence[float]]) -> list[float]:
        found = []
        for i, row in enumerate(state):
            found.append(_temperature(self.compiled.thermo, [*row, self.nitrogen[i]], self.enthalpy[i], self.guess[i])[0])
        return found


def _interpolated(places: Sequence[float], state: Sequence[Sequence[float]], wanted: Sequence[float]) -> list[list[float]]:
    found = []
    for place in wanted:
        k = min(max(bisect_right(places, place) - 1, 0), len(places) - 2)
        share = (place - places[k]) / (places[k + 1] - places[k])
        found.append([(1.0 - share) * a + share * b for a, b in zip(state[k], state[k + 1], strict=True)])
    return found


def _moved(places: Sequence[float], temperatures: Sequence[float], state: Sequence[Sequence[float]], count: int) -> list[float]:
    """Places with equal shares of the bend of temperature and species, never farther apart than eight times the even share of the start grid."""
    columns = [list(temperatures), *([row[k] for row in state] for k in range(len(state[0])))]
    bends = [0.0] * len(places)
    for column in columns:
        height = max(column) - min(column)
        if height <= 0.0:
            continue
        for i in range(1, len(places) - 1):
            below, above = places[i] - places[i - 1], places[i + 1] - places[i]
            second = 2.0 * ((column[i + 1] - column[i]) / above - (column[i] - column[i - 1]) / below) / (below + above)
            bends[i] += abs(second) / height
    bends[0], bends[-1] = bends[1], bends[-2]
    density = [sqrt(value) for value in bends]
    density = [(density[max(i - 1, 0)] + 2.0 * value + density[min(i + 1, len(density) - 1)]) / 4.0 for i, value in enumerate(density)]
    area = fsum(0.5 * (a + b) * (right - left) for (a, b), (left, right) in zip(pairwise(density), pairwise(places), strict=True))
    start = _places(places[max(range(len(places)), key=temperatures.__getitem__)] or 0.5, len(places))
    even = [1.0 / max(right - left, 1e-12) for left, right in pairwise(start)]
    weights = []
    for (a, b), (left, right) in zip(pairwise(density), pairwise(places), strict=True):
        k = min(max(bisect_right(start, 0.5 * (left + right)) - 1, 0), len(even) - 1)
        weights.append((0.5 * (a + b) / area + 0.35 * even[k] / (len(places) - 1)) * (right - left))
    whole, cumulative = fsum(weights), [0.0]
    for weight in weights:
        cumulative.append(cumulative[-1] + weight / whole)
    found = [0.0]
    for n in range(1, count - 1):
        k = min(bisect_right(cumulative, n / (count - 1)) - 1, len(weights) - 1)
        found.append(places[k] + (places[k + 1] - places[k]) * (n / (count - 1) - cumulative[k]) / (cumulative[k + 1] - cumulative[k]))
    return [*found, 1.0]


_WARNING = (WarningMessage("equal_diffusion", "All species and heat diffuse alike here. Hydrogen diffuses several times faster, which matters in laminar and weakly turbulent flames.", "warning"),
            WarningMessage("mechanism_beyond_its_targets", "The reaction rates are those of GRI-Mech 3.0, which was fitted to flames of natural gas, not to rocket chambers.", "warning"))


def _dissipation(value: object, field: str) -> float:
    number = real(value, field)
    if not 1e-6 <= number <= 1e12:
        raise DomainError("The scalar dissipation rate must be from 1e-6 to 1e12 1/s.", field=field)
    return number


@numeric_range_guard("stoichiometric_dissipation_1_s")
def flamelet(streams: GasStreams, stoichiometric_dissipation_1_s: float, *, count: int = 61, shape: Callable[[float], float] | None = None) -> MixtureProfile:
    """Burning steady flamelet at a scalar dissipation rate [1]_ [2]_.

    Parameters
    ----------
    streams : GasStreams
    stoichiometric_dissipation_1_s : float
        ``2 D |grad Z|^2`` where fuel and oxygen just suffice for each other.
    count : int, default 61
        Places in the mixture fraction, 21 to 401. The answer comes from twice as many intervals, and the change that this brought is stated with it.
    shape : callable, optional
        Dissipation at a mixture fraction over that at the stoichiometric one, by default that of a layer between two opposed streams.

    Raises
    ------
    ConvergenceError
        With the code ``flame_out`` if no burning state is found, as beyond extinction.

    References
    ----------
    .. [1] PETERS-1984-FLAMELETS.
    .. [2] GRI-MECH-3.0. http://combustion.berkeley.edu/gri-mech/version30/text30.html
    """
    dissipation = _dissipation(stoichiometric_dissipation_1_s, "stoichiometric_dissipation_1_s")
    if isinstance(count, bool) or not isinstance(count, int) or not 21 <= count <= 401:
        raise DomainError("count must be a whole number from 21 to 401.", field="count")
    middle = streams.stoichiometric_mixture_fraction
    form = _opposed_streams(middle) if shape is None else shape
    profile = equilibrium_profile(streams, _places(middle, count))
    places, state = list(profile.mixture_fractions), [list(row[:-1]) for row in profile.moles_per_kg]
    state[0], state[-1] = streams.moles_per_kg(0.0)[:-1], streams.moles_per_kg(1.0)[:-1]
    highest = 0.0
    try:
        for attempt in range(4):
            system = _Flamelet(streams, places, form)
            state = system.settle(state, dissipation, 1e-6 if attempt == 0 else 1e-3 / dissipation)
            temperatures = system.temperatures(state)
            if abs(max(temperatures) - highest) < 1e-3 * max(temperatures) and attempt > 0:
                break
            highest = max(temperatures)
            wanted = _moved(places, temperatures, state, count)
            state, places = _interpolated(places, state, wanted), wanted
            state[0], state[-1] = streams.moles_per_kg(0.0)[:-1], streams.moles_per_kg(1.0)[:-1]
        coarse = max(temperatures)
        finer = [value for left, right in pairwise(places) for value in (left, 0.5 * (left + right))] + [1.0]
        system = _Flamelet(streams, finer, form)
        state = system.settle(_interpolated(places, state, finer), dissipation, 1e-3 / dissipation)
    except ConvergenceError as problem:
        raise ConvergenceError("No burning flamelet was found; the dissipation may lie beyond extinction.", code="flame_out", details={"cause": problem.code}) from problem
    temperatures = system.temperatures(state)
    unburned = max(streams.fuel_temperature_k, streams.oxidizer_temperature_k)
    if max(temperatures) < unburned + 0.05 * (max(profile.temperatures_k) - unburned):
        raise ConvergenceError("The flamelet went out at this dissipation.", code="flame_out")
    rows = tuple((*row, nitrogen) for row, nitrogen in zip(state, system.nitrogen, strict=True))
    return MixtureProfile("flamelet", streams, tuple(finer), tuple(temperatures), gri30_h2o2_mechanism(True).species, rows, dissipation, abs(max(temperatures) - coarse), _WARNING)


#: Diagonal coefficient of the method below: the one of its two stable values that has the smaller error.
_SHARE = 1.0 - 1.0 / sqrt(2.0)


def _stepped(system: _Flamelet, state: list[list[float]], dissipation: float, step: float) -> tuple[list[list[float]], float]:
    """One time step of Rosenbrock's method with two stages, second order and stable for the fastest reactions.

    The second number is the largest relative difference from the first stage alone, which is of first order.
    """
    still, size, whole = [0.0] * system.size, system.size, _SHARE * step
    inverses, reactions, mixings = system.factor(state, dissipation, whole)

    def stage(right: list[list[float]]) -> list[list[float]]:
        return [still, *([value / whole for value in row] for row in system.back(inverses, right, dissipation)), still]

    first = stage([[a + b for a, b in zip(one, other, strict=True)] for one, other in zip(reactions, mixings, strict=True)])
    later = system.rates([[a + step * b for a, b in zip(row, slope, strict=True)] for row, slope in zip(state, first, strict=True)], dissipation)
    second = stage([[a - 2.0 * b for a, b in zip(row, slope, strict=True)] for row, slope in zip(later, first[1:-1], strict=True)])
    new = [[a + step * (1.5 * b + 0.5 * c) for a, b, c in zip(row, one, two, strict=True)] for row, one, two in zip(state, first, second, strict=True)]
    error = 0.0
    for row, fresh, one, two in zip(state, new, first, second, strict=True):
        floor = 1e-8 * fsum(row)
        error = max(error, max(0.5 * step * abs(one[k] + two[k]) / (max(abs(row[k]), abs(fresh[k])) + floor) for k in range(size)))
    return [[max(value, 0.0) for value in row] for row in new], error


@numeric_range_guard("times_s")
def flamelet_history(streams: GasStreams, stoichiometric_dissipation_1_s: float, times_s: Sequence[float], *, count: int = 61, shape: Callable[[float], float] | None = None,
                     tolerance: float = 0.01) -> tuple[MixtureProfile, ...]:
    """What the unreacted mixture of two streams has become after given times of mixing and reaction [1]_ [2]_.

    The rate of change stands on the left of the flamelet equations, ``dY_k/dt = chi/2 d2Y_k/dZ2 + W_k w_k/rho``, and the mixture of the unreacted streams is the start. Nothing lights it, so the gas has to ignite by itself: one stream must be hot or bring radicals along.
    Close to an injector less time has passed than the slow reactions need, and the gas is colder than any steady flame.

    Parameters
    ----------
    streams : GasStreams
    stoichiometric_dissipation_1_s : float
        Scalar dissipation rate at the stoichiometric mixture; zero for gas that no longer mixes.
    times_s : sequence of float
        Times since the start in rising order, at most 100 s.
    count : int, default 61
        Places in the mixture fraction, 21 to 401.
    shape : callable, optional
        Dissipation at a mixture fraction over that at the stoichiometric one, by default that of a layer between two opposed streams.
    tolerance : float, default 0.01
        Relative error of every species in one time step, 1e-4 to 0.1.

    Returns
    -------
    tuple of MixtureProfile
        One for every time.

    References
    ----------
    .. [1] PETERS-1984-FLAMELETS.
    .. [2] GRI-MECH-3.0. http://combustion.berkeley.edu/gri-mech/version30/text30.html
    """
    given = real(stoichiometric_dissipation_1_s, "stoichiometric_dissipation_1_s")
    dissipation = 0.0 if given == 0.0 else _dissipation(given, "stoichiometric_dissipation_1_s")
    times, small = [real(value, "times_s") for value in times_s], real(tolerance, "tolerance")
    if not times or not 0.0 < times[0] or times[-1] > 100.0 or any(b <= a for a, b in pairwise(times)):
        raise DomainError("The times must be positive, rising and at most 100 s.", field="times_s")
    if not 1e-4 <= small <= 0.1:
        raise DomainError("The tolerance must be from 1e-4 to 0.1.", field="tolerance")
    if isinstance(count, bool) or not isinstance(count, int) or not 21 <= count <= 401:
        raise DomainError("count must be a whole number from 21 to 401.", field="count")
    middle = streams.stoichiometric_mixture_fraction
    places = _places(middle, count)
    system = _Flamelet(streams, places, _opposed_streams(middle) if shape is None else shape)
    state = [streams.moles_per_kg(place)[:-1] for place in places]
    found: list[MixtureProfile] = []
    now, step = 0.0, min(1e-9, times[0])
    for _ in range(20000):
        left = times[len(found)] - now
        last = step >= left
        try:
            new, error = _stepped(system, state, dissipation, min(step, left))
        except ConvergenceError:
            step = 0.2 * min(step, left)
            continue
        share = error / small
        if share <= 1.0:
            now, state = times[len(found)] if last else now + step, new
            if last:
                rows = tuple((*row, nitrogen) for row, nitrogen in zip(state, system.nitrogen, strict=True))
                found.append(MixtureProfile("history", streams, tuple(places), tuple(system.temperatures(state)), gri30_h2o2_mechanism(True).species, rows, dissipation, None, _WARNING))
                if len(found) == len(times):
                    return tuple(found)
        step = (step if last and share <= 1.0 else min(step, left)) * min(max(0.8 / sqrt(max(share, 1e-10)), 0.2), 4.0)
    raise ConvergenceError("The flamelet needs too many time steps.", code="flamelet_not_converged")


@dataclass(frozen=True, slots=True, eq=False)
class Extinction:
    """Where burning flamelets end.

    Attributes
    ----------
    stoichiometric_dissipation_1_s : float
        Largest scalar dissipation rate of a steady burning state.
    temperature_k : float
        Largest temperature of that state.
    states : tuple of tuple of float
        Dissipation in 1/s and largest temperature in K along the burning states through the turning point.
    """

    stoichiometric_dissipation_1_s: float
    temperature_k: float
    states: tuple[tuple[float, float], ...]


@numeric_range_guard("streams")
def extinction(streams: GasStreams, *, count: int = 61, temperature_step_k: float = 25.0) -> Extinction:
    """Largest scalar dissipation rate at which a steady flamelet burns [1]_ [2]_.

    The temperature at the hottest place is lowered in steps and the dissipation follows from it. At extinction it is largest; the states beyond are unstable.

    Parameters
    ----------
    streams : GasStreams
    count : int, default 61
        Places in the mixture fraction.
    temperature_step_k : float, default 25
        Largest step of the temperature.

    Raises
    ------
    ConvergenceError
        With the code ``no_extinction`` if one stream is hot enough to ignite the other: then the temperature falls steadily with the dissipation, without a turning point.

    References
    ----------
    .. [1] PETERS-1984-FLAMELETS.
    .. [2] GRI-MECH-3.0. http://combustion.berkeley.edu/gri-mech/version30/text30.html
    """
    step = real(temperature_step_k, "temperature_step_k")
    if not 0.0 < step <= 100.0:
        raise DomainError("temperature_step_k must be positive and at most 100 K.", field="temperature_step_k")
    middle = streams.stoichiometric_mixture_fraction
    unburned = max(streams.fuel_temperature_k, streams.oxidizer_temperature_k)
    dissipation, burning = 1.0, None
    # A state that is near enough to extinction to begin with: the last of a rising row that still burns.
    for exponent in range(24):
        try:
            found = flamelet(streams, 10.0 ** (0.5 * exponent), count=count)
        except ConvergenceError:
            break
        burning, dissipation = found, 10.0 ** (0.5 * exponent)
        if burning.highest_temperature_k < unburned + 0.6 * (equilibrium_profile(streams, [0.0, 0.5 * middle, middle, 0.5 * (1.0 + middle), 1.0]).highest_temperature_k - unburned):
            break
    if burning is None:
        raise ConvergenceError("No burning flamelet was found.", code="flame_out")
    places = list(burning.mixture_fractions)[::2]
    state = [list(row[:-1]) for row in burning.moles_per_kg][::2]
    system = _Flamelet(streams, places, _opposed_streams(middle))
    state = system.settle(state, dissipation, 1e-3 / dissipation)
    temperatures = system.temperatures(state)
    control = max(range(len(places)), key=temperatures.__getitem__)
    states, target = [(dissipation, max(temperatures))], temperatures[control]
    beyond = 0
    while beyond < 3 and target - step > unburned:
        target -= step
        for _ in range(40):
            change, size, shift = system.solve(state, dissipation, float("inf"), control=(control, target))
            share = min(1.0, 0.2 / size if size > 0.0 else 1.0, 0.7 / abs(shift) if shift else 1.0)
            state = [[max(a + share * b, 0.0) for a, b in zip(row, delta, strict=True)] for row, delta in zip(state, change, strict=True)]
            dissipation *= exp(share * shift)
            if share == 1.0 and size < 1e-9:
                break
        else:
            raise ConvergenceError("The states near extinction did not converge.", code="flamelet_not_converged")
        states.append((dissipation, max(system.temperatures(state))))
        beyond = beyond + 1 if len(states) > 1 and states[-1][0] < max(value for value, _ in states) else 0
    top = max(range(len(states)), key=lambda k: states[k][0])
    if top == len(states) - 1:
        raise ConvergenceError("These streams burn at every dissipation rate: one of them is hot enough to ignite the other.", code="no_extinction")
    if top == 0:
        raise ConvergenceError("The turning point of the flamelets was not enclosed.", code="flamelet_not_converged")
    (x0, t0), (x1, t1), (x2, t2) = ((log(value), temperature) for value, temperature in states[top - 1:top + 2])
    # Vertex of the parabola through three states, over the temperature.
    slope, bend = (x1 - x0) / (t1 - t0), ((x2 - x1) / (t2 - t1) - (x1 - x0) / (t1 - t0)) / (t2 - t0)
    vertex = 0.5 * (t0 + t1) - 0.5 * slope / bend
    value = x0 + (vertex - t0) * (slope + bend * (vertex - t1))
    if not isfinite(value):
        raise ConvergenceError("The turning point of the flamelets was not enclosed.", code="flamelet_not_converged")
    return Extinction(exp(value), vertex, tuple(states))
