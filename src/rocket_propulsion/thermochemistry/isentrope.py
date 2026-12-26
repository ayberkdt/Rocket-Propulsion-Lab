"""States of a gas on one isentrope, found with the derivatives of the gas.

A nozzle calculation asks for three kinds of states on the isentrope of its chamber: the one at a given pressure, the throat, and the one
with a given mass flux on either side of the throat. With the volume ``v``, ``R = p v / T`` and

    tau = (d ln v / d ln T)_p ,  kappa = -(d ln v / d ln p)_T

entropy, enthalpy and density change by [1]_

    ds = cp dlnT - R tau dlnp ,  dh = cp T dlnT + R T (1 - tau) dlnp ,  dln(rho) = kappa dlnp - tau dlnT .

An equilibrium solver knows these numbers for a reacting gas as well. Newton's method for ``ln T`` and ``ln p`` therefore settles the entropy
and the second condition at once. A state takes three to six solutions of the gas. A search for the pressure around a search for the
temperature takes sixty to a hundred.

Newton's method has no guarantee. Where it leaves its side of the throat, meets a gap in the data of the gas or does not settle, the search
with brackets answers instead. It needs no derivative, and the tests hold both ways against each other.

References
----------
.. [1] NASA-RP1311-P1-DERIVATIVES. S. Gordon and B. J. McBride, "Computer Program for Calculation of Complex Chemical Equilibrium
       Compositions and Applications, Part I: Analysis", NASA RP-1311, 1994, sections 2.5 and 2.6.
       https://ntrs.nasa.gov/citations/19950013764
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Callable
from math import exp, inf, isfinite, log, nan, sqrt
from typing import Generic, NamedTuple, Protocol, TypeVar

from rocket_propulsion.compressible.isentropic import mach_from_isentropic
from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.numerics import minimize_bounded

from .equilibrium import EquilibriumResult

#: A state has settled when the next corrections of ``ln T`` and ``ln p`` are below this.
SETTLED = 1.0e-11
#: Below this a correction that no longer shrinks is rounding.
ROUNDING = 1.0e-9
ROUNDS = 25
#: Lowest temperature of the search, in K: the data of most species begin there.
LOWEST_K = 200.0


class GasState(Protocol):
    """What the isentrope needs to know of a state. Quantities per kilogram."""

    @property
    def temperature_k(self) -> float: ...
    @property
    def pressure_pa(self) -> float: ...
    @property
    def density_kg_m3(self) -> float: ...
    @property
    def enthalpy_j_kg(self) -> float: ...
    @property
    def entropy_j_kg_k(self) -> float: ...
    @property
    def cp_j_kg_k(self) -> float:
        """Heat capacity at constant pressure, with the reactions that the model allows."""
        ...

    @property
    def volume_per_temperature(self) -> float:
        """``(d ln v / d ln T)_p``."""
        ...

    @property
    def volume_per_pressure(self) -> float:
        """``(d ln v / d ln p)_T``, negative."""
        ...


class EquilibriumState(NamedTuple):
    """An equilibrium per kilogram."""

    temperature_k: float
    pressure_pa: float
    density_kg_m3: float
    enthalpy_j_kg: float
    entropy_j_kg_k: float
    cp_j_kg_k: float
    volume_per_temperature: float
    volume_per_pressure: float
    result: EquilibriumResult


def equilibrium_state(result: EquilibriumResult) -> EquilibriumState:
    """What :class:`Isentrope` needs of an equilibrium. A provider without derivatives leaves NaN in their place."""
    response, mass = result.thermal_response, result.total_mass_kg
    derivatives = (nan, nan, nan) if response is None else (
        response.cp_equilibrium_j_kg_k, response.thermal_expansion_1_k * result.temperature_k,
        -response.isothermal_compressibility_1_pa * result.pressure_pa)
    return EquilibriumState(
        result.temperature_k, result.pressure_pa, result.pressure_pa / (result.gas_constant_j_kg_k * result.temperature_k),
        result.enthalpy_j / mass, result.entropy_j_k / mass, *derivatives, result)


State = TypeVar("State", bound=GasState)


def isentropic_exponent(state: GasState) -> float:
    """``(d ln p / d ln rho)_s = 1 / (kappa - tau^2 R / cp)`` [1]_.

    References
    ----------
    .. [1] NASA-RP1311-P1-DERIVATIVES. NASA RP-1311 Part I, equations (2.70) and (2.73).
           https://ntrs.nasa.gov/citations/19950013764
    """
    gas = state.pressure_pa / (state.density_kg_m3 * state.temperature_k)
    return 1.0 / (-state.volume_per_pressure - state.volume_per_temperature**2 * gas / state.cp_j_kg_k)


def _illinois(function: Callable[[float], float], low: float, high: float,
              f_low: float, f_high: float, tolerance: float) -> float:
    """Return a root of ``function`` bracketed by ``[low, high]`` (Illinois method)."""
    side = 0
    for _ in range(100):
        root = (low * f_high - high * f_low) / (f_high - f_low)
        value = function(root)
        if abs(value) <= tolerance or abs(high - low) <= tolerance * max(1.0, abs(root)):
            return root
        if value * f_high > 0.0:
            high, f_high = root, value
            if side == -1:
                f_low *= 0.5
            side = -1
        else:
            low, f_low = root, value
            if side == 1:
                f_high *= 0.5
            side = 1
    raise ConvergenceError("Rocket station root did not converge.", code="rocket_root_not_converged")


def _maximize_bounded(function: Callable[[float], float], low: float, high: float,
                      tolerance: float) -> float:
    """Place of the maximum of a ``function`` with one maximum on ``[low, high]``."""
    return minimize_bounded(lambda x: -function(x), low, high, tolerance)[0]


def _bracket(function: Callable[[float], float], guess: float, lower_limit: float,
             upper_limit: float, *, factor: float = 1.05) -> tuple[float, float, float, float]:
    """Grow a multiplicative bracket around ``guess`` until ``function`` changes sign."""
    low, high = max(lower_limit, guess / factor), min(upper_limit, guess * factor)
    f_low, f_high = function(low), function(high)
    for _ in range(60):
        if f_low * f_high <= 0.0:
            return low, high, f_low, f_high
        if abs(f_low) < abs(f_high) and low > lower_limit:
            low = max(lower_limit, low / 1.2)
            f_low = function(low)
        elif high < upper_limit:
            high = min(upper_limit, high * 1.2)
            f_high = function(high)
        else:
            break
    raise DomainError("Rocket station is not bracketed by the model range.",
                      code="rocket_station_not_bracketed")


#: Value of the second condition and its derivatives with respect to ``ln T`` and ``ln p``.
Condition = Callable[[State, float, float], tuple[float, float, float]]


class Isentrope(Generic[State]):
    """States with the entropy of an origin, a gas at rest.

    Parameters
    ----------
    state_at : callable
        State of the gas at a temperature in K and a pressure in Pa.
    origin : GasState
        Chamber.
    derivatives : bool, default True
        False lets every state come from the searches, as for a gas without derivatives (NaN in the origin). For checks.
    """

    def __init__(self, state_at: Callable[[float, float], State], origin: State, *, derivatives: bool = True) -> None:
        self.state_at, self.origin, self.derivatives = state_at, origin, derivatives and isfinite(origin.cp_j_kg_k)
        self.entropy, self.enthalpy = origin.entropy_j_kg_k, origin.enthalpy_j_kg
        self.log_pressure, self.log_temperature = log(origin.pressure_pa), log(origin.temperature_k)
        #: Settled states with ``ln p`` and ``ln T``, in the order of the pressure.
        self.known: list[tuple[float, float, State]] = [(self.log_pressure, self.log_temperature, origin)]
        #: States that Newton's method left to the search.
        self.searched = 0
        self._throat: State | None = None

    # What a state says ...................................................................................................................

    def velocity(self, state: GasState) -> float:
        """Speed of the gas that has expanded from rest."""
        drop = self.enthalpy - state.enthalpy_j_kg
        if drop <= 0.0:
            raise DomainError("Isentropic expansion produced no enthalpy drop.", code="invalid_rocket_expansion")
        return sqrt(2.0 * drop)

    def flux(self, state: GasState) -> float:
        """Mass flux ``rho u`` in kg/(s m^2)."""
        return state.density_kg_m3 * self.velocity(state)

    # The three kinds of states ............................................................................................................

    def at_pressure(self, pressure_pa: float) -> State:
        """State at a pressure."""
        y = log(pressure_pa)
        place = bisect_left(self.known, y, key=lambda item: item[0])
        if place < len(self.known) and self.known[place][0] == y:
            return self.known[place][2]
        if self.derivatives:
            x, last = min(self._start(y), self.log_temperature), inf
            try:
                for _ in range(ROUNDS):
                    state = self.state_at(exp(x), pressure_pa)
                    step = (self.entropy - state.entropy_j_kg_k) / state.cp_j_kg_k
                    if abs(step) <= SETTLED or 0.5 * last < abs(step) <= ROUNDING:
                        return self._kept(state)
                    last = abs(step)
                    x = min(x + max(-0.25, min(0.25, step)), self.log_temperature)
            except (ConvergenceError, DomainError):
                pass  # the search meets the same gap and names it
        self.searched += 1
        return self._kept(self._search_temperature(pressure_pa))

    def throat(self) -> State:
        """State of the largest mass flux, where the gas moves at its speed of sound."""
        if self._throat is None:
            found = None
            if self.derivatives:
                gamma = isentropic_exponent(self.origin)
                y = self.log_pressure + (gamma / (gamma - 1.0) * log(2.0 / (gamma + 1.0)) if gamma > 1.0 else -0.5)
                found = self._settle(y, self._sonic(), self.log_pressure - log(2.5), self.log_pressure - log(1.2))
            if found is None:
                self.searched += 1
                found = self._search_throat()
            self._throat = self._kept(found)
        return self._throat

    def at_flux(self, flux_kg_m2_s: float, *, supersonic: bool) -> State:
        """State with a mass flux below that of the throat, on one of its sides."""
        throat = self.throat()
        sonic = log(throat.pressure_pa)
        if self.derivatives and flux_kg_m2_s < self.flux(throat):
            low, high = (sonic - 40.0, sonic) if supersonic else (sonic, self.log_pressure)
            found = self._settle(self._guess(flux_kg_m2_s, throat, supersonic), self._carrying(flux_kg_m2_s), low, high)
            if found is not None:
                return self._kept(found)
        self.searched += 1
        return self._kept((self._search_exit if supersonic else self._search_entrance)(flux_kg_m2_s, throat))

    # Newton's method .......................................................................................................................

    def _kept(self, state: State) -> State:
        entry = (log(state.pressure_pa), log(state.temperature_k), state)
        place = bisect_left(self.known, entry[0], key=lambda item: item[0])
        if place == len(self.known) or self.known[place][0] != entry[0]:
            self.known.insert(place, entry)
        return state

    @staticmethod
    def _slope(state: GasState) -> float:
        """``d ln T / d ln p`` along the isentrope."""
        return state.pressure_pa / (state.density_kg_m3 * state.temperature_k) * state.volume_per_temperature / state.cp_j_kg_k

    def _start(self, y: float) -> float:
        """First guess of ``ln T``: a cubic through two known states and their slopes, or a line from the nearest."""
        place = bisect_left(self.known, y, key=lambda item: item[0])
        if place == 0 or place == len(self.known):
            y0, x0, state = self.known[max(place - 1, 0)]
            return x0 + self._slope(state) * (y - y0)
        (y0, x0, one), (y1, x1, two) = self.known[place - 1], self.known[place]
        h = y1 - y0
        t = (y - y0) / h
        a, b = self._slope(one) * h - (x1 - x0), -self._slope(two) * h + (x1 - x0)
        return (1.0 - t) * x0 + t * x1 + t * (1.0 - t) * ((1.0 - t) * a + t * b)

    def _settle(self, y: float, condition: Condition[State], low: float, high: float) -> State | None:
        """State with the entropy of the origin that meets a second condition between two values of ``ln p``. None if it does not settle."""
        y = min(max(y, low + 1.0e-6 * (high - low)), high - 1.0e-6 * (high - low))
        x, last = min(self._start(y), self.log_temperature), inf
        try:
            for _ in range(ROUNDS):
                state = self.state_at(exp(x), exp(y))
                square = 2.0 * (self.enthalpy - state.enthalpy_j_kg)
                if square <= 0.0:
                    return None
                drift, slope = (state.entropy_j_kg_k - self.entropy) / state.cp_j_kg_k, self._slope(state)
                value, by_temperature, by_pressure = condition(state, square, y)
                up = (by_temperature * drift - value) / (by_temperature * slope + by_pressure)
                right = slope * up - drift
                size = max(abs(up), abs(right))
                if size <= SETTLED or 0.5 * last < size <= ROUNDING:
                    return state
                last = size
                share = 1.0 / max(1.0, abs(up), 4.0 * abs(right))
                x = min(x + share * right, self.log_temperature)
                new = y + share * up
                y = new if low < new < high else 0.5 * (y + (low if new <= low else high))
        except (ConvergenceError, DomainError, ZeroDivisionError):
            pass
        return None

    def _carrying(self, flux: float) -> Condition[State]:
        """``ln(rho u)`` against that of a mass flux."""
        target = log(flux)

        def condition(state: State, square: float, _y: float) -> tuple[float, float, float]:
            work, tau = state.pressure_pa / state.density_kg_m3, state.volume_per_temperature
            return (log(state.density_kg_m3) + 0.5 * log(square) - target, -tau - state.cp_j_kg_k * state.temperature_k / square,
                    -state.volume_per_pressure - work * (1.0 - tau) / square)

        return condition

    def _sonic(self) -> Condition[State]:
        """``ln M^2``. The derivative of the isentropic exponent along the way comes from the last two states."""
        before = [self.log_pressure, log(isentropic_exponent(self.origin)), 0.0]

        def condition(state: State, square: float, y: float) -> tuple[float, float, float]:
            work, tau = state.pressure_pa / state.density_kg_m3, state.volume_per_temperature
            exponent = log(isentropic_exponent(state))
            if abs(y - before[0]) > 1.0e-7:
                before[:] = y, exponent, (exponent - before[1]) / (y - before[0])
            return (log(square / work) - exponent, -2.0 * state.cp_j_kg_k * state.temperature_k / square - tau,
                    -2.0 * work * (1.0 - tau) / square - 1.0 - state.volume_per_pressure - before[2])

        return condition

    def _guess(self, flux: float, throat: State, supersonic: bool) -> float:
        """``ln p`` of a mass flux by the relations for a constant exponent, from the known state that is nearest."""
        sonic = log(throat.pressure_pa)
        beside = [state for y, _, state in self.known if (y < sonic) == supersonic and y != sonic and y != self.log_pressure]
        near = min([throat, *beside], key=lambda state: abs(log(self.flux(state) / flux)))
        gamma = max(isentropic_exponent(near), 1.01)
        half, power = 0.5 * (gamma - 1.0), 0.5 * (gamma + 1.0) / (gamma - 1.0)

        def relative_area(square: float) -> float:
            return float(sqrt(1.0 / square) * ((1.0 + half * square) / (0.5 * (gamma + 1.0))) ** power)

        here = 1.0 if near is throat else self.velocity(near) ** 2 * near.density_kg_m3 / (gamma * near.pressure_pa)
        ratio = relative_area(here) * self.flux(near) / flux
        if ratio <= 1.0:
            return sonic + (-1.0e-3 if supersonic else 1.0e-3)
        there = mach_from_isentropic("area_ratio_supersonic" if supersonic else "area_ratio_subsonic", ratio, gamma) ** 2
        return float(log(near.pressure_pa) - gamma / (gamma - 1.0) * log((1.0 + half * there) / (1.0 + half * here)))

    # Searches with brackets ................................................................................................................

    def _search_temperature(self, pressure_pa: float) -> State:
        """State at a pressure from the entropy alone."""
        states: dict[float, State] = {}

        def residual(temperature: float) -> float:
            states[temperature] = self.state_at(temperature, pressure_pa)
            return (states[temperature].entropy_j_kg_k - self.entropy) / abs(self.entropy)

        y, top = log(pressure_pa), self.origin.temperature_k
        place = min(max(bisect_left(self.known, y, key=lambda item: item[0]), 1), len(self.known) - 1)
        if len(self.known) > 2:
            # Interpolated between solved states: the root is close, so start narrow.
            (y0, x0, _), (y1, x1, _) = self.known[place - 1], self.known[place]
            guess, factor = exp(x0 + (x1 - x0) * (y - y0) / (y1 - y0)), 1.003
        else:
            guess, factor = top * exp(0.15 * (y - self.log_pressure)), 1.05
        low, high, f_low, f_high = _bracket(residual, min(max(guess, LOWEST_K), top), LOWEST_K, top, factor=factor)
        root = _illinois(residual, low, high, f_low, f_high, SETTLED)
        return states.get(root) or self.state_at(root, pressure_pa)

    def _search_throat(self) -> State:
        """Largest mass flux between 1/2.5 and 1/1.2 of the pressure of the origin."""
        states: dict[float, State] = {}

        def flux(y: float) -> float:
            states[y] = self.at_pressure(exp(y))
            return self.flux(states[y])

        place = _maximize_bounded(flux, self.log_pressure - log(2.5), self.log_pressure - log(1.2), 1.0e-5)
        return states.get(place) or self.at_pressure(exp(place))

    def _search_exit(self, flux: float, throat: State) -> State:
        """Supersonic state of a mass flux."""
        states: dict[float, State] = {}

        def residual(y: float) -> float:
            states[y] = self.at_pressure(exp(y))
            return log(flux / self.flux(states[y]))

        sonic = log(throat.pressure_pa)
        guess = sonic - 1.2 * log(max(self.flux(throat) / flux, 1.0))
        low, high, f_low, f_high = _bracket(residual, guess, sonic - 40.0, sonic - 1.0e-3)
        root = _illinois(residual, low, high, f_low, f_high, 1.0e-12)
        return states.get(root) or self.at_pressure(exp(root))

    def _search_entrance(self, flux: float, throat: State) -> State:
        """Subsonic state of a mass flux."""
        states: dict[float, State] = {}

        def residual(y: float) -> float:
            states[y] = self.at_pressure(exp(y))
            return log(self.flux(states[y]) / flux)

        low, gap = log(throat.pressure_pa), 0.5 * (self.log_pressure - log(throat.pressure_pa))
        f_low = residual(low)
        for _ in range(12):
            high = self.log_pressure - gap
            f_high = residual(high)
            if f_high < 0.0:
                break
            low, f_low, gap = high, f_high, 0.1 * gap
        if f_low <= 0.0 or f_high > 0.0:
            raise DomainError("Rocket station is not bracketed by the model range.", code="rocket_station_not_bracketed")
        root = _illinois(residual, low, high, f_low, f_high, 1.0e-12)
        return states.get(root) or self.at_pressure(exp(root))
