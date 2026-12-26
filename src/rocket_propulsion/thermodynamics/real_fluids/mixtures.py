"""Mixtures of real fluids: natural gas as fuel, and a pressurant dissolved in a propellant.

Liquefied natural gas is methane with up to a tenth of ethane, propane and nitrogen. Treating it as methane misses its density by several per cent and gives it one boiling point where it
has a range. The mixture model is that of GERG-2008 [1]_ on the reference equations of the pure fluids. The residual Helmholtz energy is::

    ar(d, t, x) = sum x_i ar_i(d, t) + sum_{i<j} x_i x_j F_ij ar_ij(d, t),    d = rho/rho_r(x),    t = T_r(x)/T

with reducing density and temperature that depend on the composition through four constants for each pair, and a departure function for the pairs that were measured best. Methane, nitrogen,
ethane and propane have such constants. For oxygen with nitrogen they come from [2]_; for oxygen with a fuel they are estimates of [1]_ without data.

* :meth:`FluidMixture.state_tp` gives the state of one phase; it refuses a state that splits into two and says so.
* :meth:`FluidMixture.bubble_point` and :meth:`FluidMixture.dew_point` give the pressures at which boiling begins and ends, with the composition of the other phase.
* :meth:`FluidMixture.flash` splits a two-phase state.

Limits: no transport properties; no critical point of the mixture, so phase boundaries are found only where they are well below it; solid phases are not checked.
``validation/lng_density`` compares the liquid densities with measurements.

References
----------
.. [1] KUNZ-WAGNER-2012. O. Kunz and W. Wagner, "The GERG-2008 Wide-Range Equation of State for Natural Gases and Other Mixtures", J. Chem. Eng. Data 57, 3032-3091, 2012,
       https://doi.org/10.1021/je300655b
.. [2] GERNERT-2013. J. Gernert, "A New Helmholtz Energy Model for Humid Gases and CCS Mixtures", thesis, Bochum, 2013.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from math import exp, fsum, inf, isfinite, log, sqrt
from typing import Any, Literal

from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.core.validation import numeric_range_guard, real

from .helmholtz import (
    FluidModel,
    IdealHelmholtz,
    LiquidDensityAncillary,
    RealFluid,
    ResidualHelmholtz,
    ResidualTerm,
    VaporPressureAncillary,
)
from .reference_fluids import reference_fluid

__all__ = ["MIXTURE_COMPONENTS", "FluidMixture", "MixtureState", "PhaseEquilibrium", "mixture_component"]

#: Gas constant of the mixture model [1]_.
_GAS = 8.314472
#: Relative step at which an iteration for a phase boundary ends.
_SETTLED = 1e-11

MIXTURE_COMPONENTS = ("ethane", "methane", "nitrogen", "oxygen", "propane")


@cache
def _stored() -> dict[str, Any]:
    found: dict[str, Any] = json.loads(files(__package__).joinpath("data", "mixture_model.json").read_text("utf-8"))
    return found


@cache
def mixture_component(name: str) -> RealFluid:
    """Equation of state of one component: a reference fluid of the library, or ethane or propane, which only mixtures use.

    Raises
    ------
    InputError
        For a name that is not in :data:`MIXTURE_COMPONENTS`.
    """
    if name not in MIXTURE_COMPONENTS:
        raise InputError("The mixture model has no such component.", field="components", details={"supported": list(MIXTURE_COMPONENTS)})
    if name not in _stored()["fluids"]:
        return reference_fluid(name)
    fluid = _stored()["fluids"][name]
    critical, density = fluid["critical_temperature_k"], fluid["critical_density_mol_m3"]
    ideal = fluid["ideal"]
    terms = [ResidualTerm("exponential" if l else "power", n, t, d, l=float(l)) for n, t, d, l in fluid["terms"]]
    terms += [ResidualTerm("gaussian", n, t, d, eta=eta, beta=beta, gamma=gamma, epsilon=epsilon) for n, t, d, eta, beta, gamma, epsilon in fluid["gaussian_terms"]]
    return RealFluid(FluidModel(
        name=name, key=name, model_kind="reference", molar_mass_kg_mol=fluid["molar_mass_kg_mol"], gas_constant_j_mol_k=fluid["gas_constant_j_mol_k"], t_reduce_k=critical,
        rho_reduce_mol_m3=density, t_crit_k=critical, p_crit_pa=fluid["critical_pressure_pa"], t_min_k=fluid["temperature_range_k"][0], t_max_k=fluid["temperature_range_k"][1],
        p_max_pa=fluid["largest_pressure_pa"],
        ideal=IdealHelmholtz(a1=ideal["a1"], a2=ideal["a2"], log_tau=ideal["log_tau"], planck_einstein=tuple((n, t) for n, t in ideal["planck_einstein"])),
        residual=ResidualHelmholtz(tuple(terms)),
        ancillary=VaporPressureAncillary(critical, fluid["critical_pressure_pa"], tuple((n, k) for n, k in fluid["vapor_pressure"]), f"{fluid['from']}, fit of CoolProp"),
        liquid_ancillary=LiquidDensityAncillary(critical, density, tuple((n, k) for n, k in fluid["liquid_density"]), "linear", f"{fluid['from']}, fit of CoolProp"),
        references=(fluid["from"],), notes=("Coefficients as distributed with CoolProp 8.1.0.",)))


@dataclass(frozen=True, slots=True)
class _Pair:
    first: int
    second: int
    beta_t: float
    gamma_t: float
    beta_v: float
    gamma_v: float
    weight: float
    #: Terms ``(n, d, t, eta, epsilon, beta, gamma)`` of the departure function.
    terms: tuple[tuple[float, ...], ...]


def _departure(terms: Sequence[tuple[float, ...]], tau: float, delta: float) -> tuple[float, float, float, float, float, float]:
    """Departure function with its derivatives, in the order of the residual part of a pure fluid.

    Each term is ``n d^di t^ti exp(-eta (d - eps)^2 - beta (d - gamma))`` with both parts of the exponent in the density [1]_.
    """
    sums = [0.0] * 6
    for n, d, t, eta, epsilon, beta, gamma in terms:
        value = n * delta ** d * tau ** t * exp(-eta * (delta - epsilon) ** 2 - beta * (delta - gamma))
        by_d = d / delta - 2.0 * eta * (delta - epsilon) - beta
        by_dd = by_d * by_d - d / (delta * delta) - 2.0 * eta
        by_t = t / tau
        for k, factor in enumerate((1.0, by_d, by_dd, by_t, by_t * (by_t - 1.0 / tau), by_d * by_t)):
            sums[k] += value * factor
    return sums[0], sums[1], sums[2], sums[3], sums[4], sums[5]


@dataclass(frozen=True, slots=True)
class MixtureState:
    """State of one phase of a mixture.

    Attributes
    ----------
    phase : {"liquid", "vapor", "supercritical"}
        Label by the density against the reducing density where the mixture has no phase boundary at this temperature.
    temperature_k, pressure_pa, density_kg_m3, molar_mass_kg_mol, compressibility_factor : float
    enthalpy_j_kg, entropy_j_kg_k : float
        With the reference states of the components.
    cp_j_kg_k, cv_j_kg_k, speed_of_sound_m_s : float
    fugacity_coefficients : dict of str to float
    """

    phase: Literal["liquid", "vapor", "supercritical"]
    temperature_k: float
    pressure_pa: float
    density_kg_m3: float
    molar_mass_kg_mol: float
    compressibility_factor: float
    enthalpy_j_kg: float
    entropy_j_kg_k: float
    cp_j_kg_k: float
    cv_j_kg_k: float
    speed_of_sound_m_s: float
    fugacity_coefficients: dict[str, float]


@dataclass(frozen=True, slots=True)
class PhaseEquilibrium:
    """Liquid and vapor in equilibrium.

    Attributes
    ----------
    temperature_k, pressure_pa : float
    vapor_fraction : float
        Moles of vapor over all; 0 at the bubble point and 1 at the dew point.
    liquid, vapor : dict of str to float
        Mole fractions.
    liquid_density_kg_m3, vapor_density_kg_m3 : float
    """

    temperature_k: float
    pressure_pa: float
    vapor_fraction: float
    liquid: dict[str, float]
    vapor: dict[str, float]
    liquid_density_kg_m3: float
    vapor_density_kg_m3: float


class _Composition:
    """Reducing values and residual part for fixed mole fractions of the components of a mixture."""

    __slots__ = ("mixture", "rho", "rho_slopes", "t", "t_slopes", "x")

    def __init__(self, mixture: FluidMixture, x: Sequence[float]) -> None:
        self.mixture, self.x = mixture, tuple(x)
        models = mixture.models
        volume = fsum(xi * xi / m.rho_reduce_mol_m3 for xi, m in zip(self.x, models, strict=True))
        temperature = fsum(xi * xi * m.t_reduce_k for xi, m in zip(self.x, models, strict=True))
        slopes_v = [2.0 * xi / m.rho_reduce_mol_m3 for xi, m in zip(self.x, models, strict=True)]
        slopes_t = [2.0 * xi * m.t_reduce_k for xi, m in zip(self.x, models, strict=True)]
        for pair in mixture.pairs:
            i, j = pair.first, pair.second
            both_v = 0.25 * pair.beta_v * pair.gamma_v * (models[i].rho_reduce_mol_m3 ** (-1.0 / 3.0) + models[j].rho_reduce_mol_m3 ** (-1.0 / 3.0)) ** 3
            both_t = 2.0 * pair.beta_t * pair.gamma_t * sqrt(models[i].t_reduce_k * models[j].t_reduce_k)
            for constant, beta, slopes in ((both_v, pair.beta_v, slopes_v), (both_t, pair.beta_t, slopes_t)):
                value, by_i, by_j = _blend(self.x[i], self.x[j], beta)
                if slopes is slopes_v:
                    volume += constant * value
                else:
                    temperature += constant * value
                slopes[i] += constant * by_i
                slopes[j] += constant * by_j
        self.rho, self.t = 1.0 / volume, temperature
        mean_v, mean_t = (fsum(xi * slope for xi, slope in zip(self.x, slopes, strict=True)) for slopes in (slopes_v, slopes_t))
        #: ``n d(rho_r)/dn_i / rho_r`` and ``n d(T_r)/dn_i / T_r`` at constant amounts of the others.
        self.rho_slopes = [-self.rho * (slope - mean_v) for slope in slopes_v]
        self.t_slopes = [(slope - mean_t) / temperature for slope in slopes_t]

    def residual(self, tau: float, delta: float) -> tuple[float, float, float, float, float, float]:
        parts = [(xi, model.residual.derivatives(tau, delta)) for xi, model in zip(self.x, self.mixture.models, strict=True) if xi > 0.0]
        for pair in self.mixture.pairs:
            weight = self.x[pair.first] * self.x[pair.second] * pair.weight
            if weight > 0.0:
                parts.append((weight, _departure(pair.terms, tau, delta)))
        a, b, c, d, e, f = (fsum(weight * part[k] for weight, part in parts) for k in range(6))
        return a, b, c, d, e, f

    def pressure(self, temperature: float, density: float) -> tuple[float, float]:
        """Pressure and its slope over the molar density."""
        delta = density / self.rho
        rt = _GAS * temperature
        try:
            _, by_d, by_dd, *_ = self.residual(self.t / temperature, delta)
        except OverflowError:
            return inf, -inf
        return density * rt * (1.0 + delta * by_d), rt * (1.0 + 2.0 * delta * by_d + delta * delta * by_dd)

    def root(self, temperature: float, pressure: float, side: Literal["liquid", "vapor"]) -> float | None:
        """Molar density of one side by Newton's method from outside, or None where that side has no stable root."""
        density = pressure / (_GAS * temperature)
        if side == "liquid":
            # Down from a density above that of every liquid, as long as the pressure stays above the one that is asked for.
            density = 0.0
            for tenths in range(36, 9, -2):
                value, slope = self.pressure(temperature, 0.1 * tenths * self.rho)
                if not isfinite(value) or slope <= 0.0:
                    if density:
                        break
                    continue
                if value < pressure:
                    break
                density = 0.1 * tenths * self.rho
            if not density:
                return None
        for _ in range(100):
            value, slope = self.pressure(temperature, density)
            if slope <= 0.0 or not isfinite(slope):
                return None
            step = (pressure - value) / slope
            if side == "vapor" and density + step > 1.2 * self.rho and temperature < self.t or density + step > 4.0 * self.rho:
                return None
            density = max(density + step, 0.2 * density)
            if abs(step) <= 1e-13 * density:
                # Well below the critical region the isotherms of reference equations have further loops between vapor and liquid; a root there is no phase.
                between = density > 0.5 * self.rho if side == "vapor" else density < 1.2 * self.rho
                return None if between and temperature < 0.95 * self.t else density
        return None

    def escaping(self, temperature: float, density: float) -> list[float]:
        """Logarithm of the fugacity of each component over ``x_i R T``, for an amount density in mol/m^3 [1]_.

        Unlike the fugacity coefficient it does not contain the pressure, which is the small difference of large numbers in a cold liquid.
        """
        mixture, tau, delta = self.mixture, self.t / temperature, density / self.rho
        whole, by_d, _, by_t, *_ = self.residual(tau, delta)
        single = [model.residual.derivatives(tau, delta)[0] for model in mixture.models]
        for pair in mixture.pairs:
            if pair.weight:
                value = pair.weight * _departure(pair.terms, tau, delta)[0]
                single[pair.first] += self.x[pair.second] * value
                single[pair.second] += self.x[pair.first] * value
        mean = fsum(xi * value for xi, value in zip(self.x, single, strict=True))
        return [log(density) + whole + delta * by_d * (1.0 - self.rho_slopes[i]) + tau * by_t * self.t_slopes[i] + single[i] - mean for i in range(len(self.x))]


def _blend(a: float, b: float, beta: float) -> tuple[float, float, float]:
    """``a b (a + b)/(beta^2 a + b)`` with its slopes; zero when both are absent."""
    whole, below = a + b, beta * beta * a + b
    if below <= 0.0:
        return 0.0, 0.0, 0.0
    share = whole / below
    return a * b * share, b * share + a * b / below * (1.0 - beta * beta * share), a * share + a * b / below * (1.0 - share)


class FluidMixture:
    """Mixture of :data:`MIXTURE_COMPONENTS` with a fixed composition [1]_.

    Parameters
    ----------
    composition : mapping of str to float
        Mole fractions by component. They must add up to one within 1e-6 and are then scaled to exactly one.

    Raises
    ------
    InputError
        For an unknown component.
    DomainError
        For fractions that are negative or do not add up to one.
    """

    def __init__(self, composition: Mapping[str, float]) -> None:
        shares = {str(name): real(value, "composition") for name, value in composition.items()}
        shares = {name: value for name, value in shares.items() if value != 0.0}
        total = fsum(shares.values())
        if not shares or any(value < 0.0 for value in shares.values()) or abs(total - 1.0) > 1e-6:
            raise DomainError("Mole fractions must not be negative and must add up to one.", field="composition", details={"sum": total})
        self.names = tuple(sorted(shares))
        self.models = tuple(mixture_component(name).model for name in self.names)
        self.x = tuple(shares[name] / total for name in self.names)
        pairs = []
        for item in _stored()["pairs"]:
            if all(name in shares for name in item["pair"]):
                terms = _stored()["departures"][item["departure"]]["terms"] if item["departure"] else ()
                pairs.append(_Pair(self.names.index(item["pair"][0]), self.names.index(item["pair"][1]), item["beta_t"], item["gamma_t"], item["beta_v"], item["gamma_v"],
                                   item["weight"], tuple(tuple(term) for term in terms)))
        self.pairs = tuple(pairs)
        self.molar_mass_kg_mol = fsum(x * model.molar_mass_kg_mol for x, model in zip(self.x, self.models, strict=True))
        self._own = _Composition(self, self.x)

    # -- helpers ----------------------------------------------------------------------------------------------------------

    def _range(self, temperature_k: float, pressure_pa: float | None = None) -> tuple[float, float]:
        temperature = real(temperature_k, "temperature_k")
        low, high = max(model.t_min_k for model in self.models), min(model.t_max_k for model in self.models)
        # Dissolved components stay liquid below their own triple point: that of ethane and methane is close to 90 K.
        low = min(low, max((model.t_min_k for x, model in zip(self.x, self.models, strict=True) if x >= 0.5), default=low))
        if not low <= temperature <= high:
            raise DomainError(f"The mixture is described between {low:g} and {high:g} K.", field="temperature_k", details={"lowest_k": low, "highest_k": high})
        pressure = 0.0
        if pressure_pa is not None:
            pressure = real(pressure_pa, "pressure_pa")
            if not 0.0 < pressure <= min(model.p_max_pa for model in self.models):
                raise DomainError("The pressure lies outside the range of the equations.", field="pressure_pa")
        return temperature, pressure

    def _named(self, x: Sequence[float]) -> dict[str, float]:
        return dict(zip(self.names, x, strict=True))

    def _wilson(self, temperature: float, pressure: float) -> list[float]:
        """First guess of the ratios vapor over liquid from the vapor pressures of the components, followed beyond their critical points."""
        guess = []
        for model in self.models:
            t_c, p_c = model.t_crit_k, model.p_crit_pa
            # Slope of the logarithm of the vapor pressure from the ancillary equation at 0.7 of the critical temperature, as in the definition of the acentric factor.
            assert model.ancillary is not None
            seven = log(model.ancillary.pressure(0.7 * t_c) / p_c) / (1.0 - 1.0 / 0.7)
            guess.append(p_c / pressure * exp(seven * (1.0 - t_c / temperature)))
        return guess

    # -- states -----------------------------------------------------------------------------------------------------------

    @numeric_range_guard("pressure_pa")
    def state_tp(self, temperature_k: float, pressure_pa: float, *, phase: Literal["liquid", "vapor"] | None = None) -> MixtureState:
        """State of one phase at a temperature and a pressure [1]_.

        Parameters
        ----------
        temperature_k, pressure_pa : float
        phase : {"liquid", "vapor"}, optional
            Take this root of the density without asking whether the mixture splits, for example for a liquid at its bubble point.

        Raises
        ------
        DomainError
            ``two_phase`` if the mixture splits into liquid and vapor at this state; :meth:`flash` splits it.
        """
        temperature, pressure = self._range(temperature_k, pressure_pa)
        if phase not in (None, "liquid", "vapor"):
            raise InputError("phase must be liquid or vapor.", field="phase")
        own = self._own
        roots: dict[str, float | None] = {side: own.root(temperature, pressure, side) for side in (("liquid", "vapor") if phase is None else (phase,))}  # type: ignore[arg-type]
        found = {side: density for side, density in roots.items() if density is not None}
        if not found:
            raise DomainError("This phase does not exist at the given state.", code="no_such_phase", field="pressure_pa")
        if phase is not None:
            return self._state(temperature, found[phase], phase)
        side = min(found, key=lambda name: fsum(x * value for x, value in zip(self.x, own.escaping(temperature, found[name]), strict=True)))
        split = self._splits(temperature, pressure, found[side])
        if split:
            raise DomainError("The mixture splits into liquid and vapor at this state.", code="two_phase", field="pressure_pa")
        label: Literal["liquid", "vapor", "supercritical"] = "liquid" if found[side] > own.rho else "vapor"
        if temperature > own.t and pressure > max(model.p_crit_pa for x, model in zip(self.x, self.models, strict=True) if x >= 0.5 / len(self.x)):
            label = "supercritical"
        return self._state(temperature, found[side], label)

    def _state(self, temperature: float, density: float, label: Literal["liquid", "vapor", "supercritical"]) -> MixtureState:
        own = self._own
        tau, delta = own.t / temperature, density / own.rho
        a, a_d, a_dd, a_t, a_tt, a_dt = own.residual(tau, delta)
        ideal, slope, curve = 0.0, 0.0, 0.0
        for x, model in zip(self.x, self.models, strict=True):
            tau_i = model.t_reduce_k / temperature
            value, by_t, by_tt = model.ideal.evaluate(tau_i, density / model.rho_reduce_mol_m3)
            ideal += x * (value + log(x))
            slope += x * tau_i * by_t
            curve += x * tau_i * tau_i * by_tt
        z = 1.0 + delta * a_d
        cv = -(curve + tau * tau * a_tt)
        upper, lower = 1.0 + delta * a_d - delta * tau * a_dt, 1.0 + 2.0 * delta * a_d + delta * delta * a_dd
        cp = cv + upper * upper / lower
        per_mass = _GAS / self.molar_mass_kg_mol
        sound = cp / cv * lower * per_mass * temperature
        if cv <= 0.0 or lower <= 0.0 or sound <= 0.0:
            raise DomainError("The state is mechanically or thermally unstable.", code="unstable_state", field="pressure_pa")
        return MixtureState(label, temperature, density * _GAS * temperature * z, density * self.molar_mass_kg_mol, self.molar_mass_kg_mol, z,
                            per_mass * temperature * (slope + tau * a_t + z), per_mass * (slope + tau * a_t - ideal - a), per_mass * cp, per_mass * cv, sqrt(sound),
                            self._named([exp(value) / (density * z) for value in own.escaping(temperature, density)]))

    def _splits(self, temperature: float, pressure: float, density: float) -> bool:
        """Does a trace of another phase lower the Gibbs energy? Tangent plane from a vapor-like and a liquid-like start."""
        if len(self.x) == 1:
            return False
        feed = [log(x) + value for x, value in zip(self.x, self._own.escaping(temperature, density), strict=True)]
        guess = self._wilson(temperature, pressure)
        for side, start in (("vapor", [x * k for x, k in zip(self.x, guess, strict=True)]), ("liquid", [x / k for x, k in zip(self.x, guess, strict=True)])):
            amounts = start
            for _ in range(200):
                total = fsum(amounts)
                trial = _Composition(self, [value / total for value in amounts])
                root = trial.root(temperature, pressure, side)  # type: ignore[arg-type]
                if root is None:
                    break
                # Beyond e^200 there is no such phase any more, and the search only runs away.
                following = [exp(min(max(goal - value, -200.0), 200.0)) for goal, value in zip(feed, trial.escaping(temperature, root), strict=True)]
                moved = max(abs(log(new / old)) for new, old in zip(following, amounts, strict=True))
                amounts = following
                if moved < 1e-9:
                    break
            else:
                continue
            if root is None:
                continue
            away = max(abs(log(value / fsum(amounts) / x)) for value, x in zip(amounts, self.x, strict=True))
            if away > 1e-4 and fsum(amounts) > 1.0 + 1e-9:
                return True
        return False

    # -- phase boundaries ---------------------------------------------------------------------------------------------------

    def _boundary(self, temperature_k: float, kind: Literal["bubble", "dew"]) -> PhaseEquilibrium:
        temperature, _ = self._range(temperature_k)
        guess = self._wilson(temperature, 1.0)
        bubble = kind == "bubble"
        pressure = fsum(x * k for x, k in zip(self.x, guess, strict=True)) if bubble else 1.0 / fsum(x / k for x, k in zip(self.x, guess, strict=True))
        ratios = [k / pressure for k in guess]
        known: Literal["liquid", "vapor"] = "liquid" if bubble else "vapor"
        other: Literal["liquid", "vapor"] = "vapor" if bubble else "liquid"
        for _ in range(400):
            amounts = [x * k if bubble else x / k for x, k in zip(self.x, ratios, strict=True)]
            total = fsum(amounts)
            trial = _Composition(self, [value / total for value in amounts])
            mine, theirs = self._own.root(temperature, pressure, known), trial.root(temperature, pressure, other)
            if mine is None or theirs is None:
                # Too close to a spinodal for this pressure: a liquid needs more of it, a vapor less.
                pressure *= 1.1 if mine is None and bubble or theirs is None and not bubble else 0.9
                ratios = [k / pressure for k in guess]
                continue
            logs = self._own.escaping(temperature, mine), trial.escaping(temperature, theirs)
            ratios = [exp(a - b) if bubble else exp(b - a) for a, b in zip(*logs, strict=True)]
            total = fsum(x * k if bubble else x / k for x, k in zip(self.x, ratios, strict=True))
            step = total if bubble else 1.0 / total
            pressure *= min(max(step, 0.5), 2.0)
            if abs(log(step)) <= _SETTLED:
                break
        else:
            raise ConvergenceError(f"The {kind} point was not found; the temperature may lie too close to the critical region of the mixture.", field="temperature_k")
        amounts = [x * k if bubble else x / k for x, k in zip(self.x, ratios, strict=True)]
        total = fsum(amounts)
        second = [value / total for value in amounts]
        if max(abs(log(value / x)) for value, x in zip(second, self.x, strict=True)) < 1e-6 and len(self.x) > 1:
            raise ConvergenceError(f"The {kind} point collapsed to one phase; the temperature lies too close to the critical region.", field="temperature_k")
        trial = _Composition(self, second)
        mine, theirs = self._own.root(temperature, pressure, known), trial.root(temperature, pressure, other)
        assert mine is not None and theirs is not None
        mass = fsum(value * model.molar_mass_kg_mol for value, model in zip(second, self.models, strict=True))
        own, away = mine * self.molar_mass_kg_mol, theirs * mass
        if bubble:
            return PhaseEquilibrium(temperature, pressure, 0.0, self._named(self.x), self._named(second), own, away)
        return PhaseEquilibrium(temperature, pressure, 1.0, self._named(second), self._named(self.x), away, own)

    @numeric_range_guard("temperature_k")
    def bubble_point(self, temperature_k: float) -> PhaseEquilibrium:
        """Pressure at which the liquid begins to boil, with the composition of its first vapor [1]_."""
        return self._boundary(temperature_k, "bubble")

    @numeric_range_guard("temperature_k")
    def dew_point(self, temperature_k: float) -> PhaseEquilibrium:
        """Pressure at which the vapor begins to condense, with the composition of its first liquid [1]_."""
        return self._boundary(temperature_k, "dew")

    @numeric_range_guard("pressure_pa")
    def flash(self, temperature_k: float, pressure_pa: float) -> PhaseEquilibrium:
        """Amounts and compositions of liquid and vapor at a two-phase state [1]_.

        Raises
        ------
        DomainError
            ``one_phase`` if the mixture does not split.
        """
        temperature, pressure = self._range(temperature_k, pressure_pa)
        ratios = self._wilson(temperature, pressure)
        share = 0.5
        for _ in range(1000):
            share, liquid, vapor = self._rachford_rice(ratios)
            phases = _Composition(self, liquid), _Composition(self, vapor)
            roots = phases[0].root(temperature, pressure, "liquid"), phases[1].root(temperature, pressure, "vapor")
            if roots[0] is None or roots[1] is None:
                raise DomainError("The mixture does not split into liquid and vapor here.", code="one_phase", field="pressure_pa")
            logs = phases[0].escaping(temperature, roots[0]), phases[1].escaping(temperature, roots[1])
            following = [exp(a - b) for a, b in zip(*logs, strict=True)]
            moved = max(abs(log(new / old)) for new, old in zip(following, ratios, strict=True))
            ratios = following
            if moved <= _SETTLED:
                break
        else:
            raise ConvergenceError("The split into liquid and vapor did not converge.", field="pressure_pa")
        share, liquid, vapor = self._rachford_rice(ratios)
        if not 0.0 < share < 1.0 or max(abs(log(k)) for k in ratios) < 1e-6:
            raise DomainError("The mixture does not split into liquid and vapor here.", code="one_phase", field="pressure_pa")
        masses = [fsum(value * model.molar_mass_kg_mol for value, model in zip(phase, self.models, strict=True)) for phase in (liquid, vapor)]
        return PhaseEquilibrium(temperature, pressure, share, self._named(liquid), self._named(vapor), roots[0] * masses[0], roots[1] * masses[1])

    def _rachford_rice(self, ratios: Sequence[float]) -> tuple[float, list[float], list[float]]:
        """Vapor fraction and both compositions for given ratios, on the interval where all amounts stay positive."""
        spread = [k - 1.0 for k in ratios]
        if max(spread) <= 0.0 or min(spread) >= 0.0:
            raise DomainError("The mixture does not split into liquid and vapor here.", code="one_phase", field="pressure_pa")
        low, high = -1.0 / max(spread), -1.0 / min(spread)
        share = min(max(0.5, 0.9 * low), 0.9 * high) if high > 0.0 else 0.5 * (low + high)
        for _ in range(200):
            parts = [x * s / (1.0 + share * s) for x, s in zip(self.x, spread, strict=True)]
            value, slope = fsum(parts), -fsum(p * s / (1.0 + share * s) for p, s in zip(parts, spread, strict=True))
            low, high = (share, high) if value > 0.0 else (low, share)
            following = share - value / slope
            if not low < following < high:
                following = 0.5 * (low + high)
            if abs(following - share) <= 1e-15 * max(abs(share), 1.0):
                break
            share = following
        liquid = [x / (1.0 + share * s) for x, s in zip(self.x, spread, strict=True)]
        total = fsum(liquid)
        liquid = [value / total for value in liquid]
        vapor = [value * k for value, k in zip(liquid, ratios, strict=True)]
        whole = fsum(vapor)
        return share, liquid, [value / whole for value in vapor]
