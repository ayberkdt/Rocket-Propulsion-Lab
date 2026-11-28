"""Conservative quasi-one-dimensional flow of a thermally perfect frozen gas."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from itertools import pairwise
from math import exp, fsum, isfinite, log, sqrt
from typing import TYPE_CHECKING, cast

from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.core.numerics import solve_bracketed_newton

if TYPE_CHECKING:
    from rocket_propulsion.thermochemistry import Mixture

NOZZLE_THERMO_REFERENCE_URL = "https://ntrs.nasa.gov/citations/19950005582"
_REGIME_TOLERANCE = 2.0e-11
_CLOSURE_TOLERANCE = 2.0e-9


@dataclass(frozen=True, slots=True)
class NozzleAreaStation:
    """Axial position and physical cross-sectional area."""

    x_m: float
    area_m2: float


@dataclass(frozen=True, slots=True)
class ThermalNozzleStation:
    """Static properties and fluxes at one axial station."""

    x_m: float
    area_m2: float
    region: str
    temperature_k: float
    pressure_pa: float
    density_kg_m3: float
    velocity_m_s: float
    speed_of_sound_m_s: float
    mach: float
    cp_j_kg_k: float
    gamma: float
    enthalpy_j_kg: float
    entropy_j_kg_k: float
    stagnation_pressure_pa: float
    mass_flow_kg_s: float


@dataclass(frozen=True, slots=True)
class ThermalNozzleThresholds:
    """Back-pressure boundaries for the inviscid model."""

    just_choked_back_pressure_pa: float | None
    shock_at_exit_back_pressure_pa: float | None
    design_exit_pressure_pa: float | None


@dataclass(frozen=True, slots=True)
class ThermalNozzleShock:
    """The two limiting stations and Rankine–Hugoniot evidence."""

    upstream: ThermalNozzleStation
    downstream: ThermalNozzleStation
    entropy_increase_j_kg_k: float
    stagnation_pressure_ratio: float
    mass_relative_residual: float
    momentum_relative_residual: float
    energy_scaled_residual: float


@dataclass(frozen=True, slots=True)
class ThermalNozzleResiduals:
    """Maximum profile- and boundary-closure residuals."""

    mass_relative: float
    energy_scaled: float
    isentropic_entropy_over_r: float
    back_pressure_relative: float | None


@dataclass(frozen=True, slots=True)
class ThermalNozzleResult:
    """Steady solution of a prescribed converging-diverging area profile."""

    regime: str
    mass_flow_kg_s: float
    stagnation_temperature_k: float
    stagnation_pressure_pa: float
    back_pressure_pa: float
    gas_constant_j_kg_k: float
    thresholds: ThermalNozzleThresholds
    stations: tuple[ThermalNozzleStation, ...]
    throat: ThermalNozzleStation
    exit: ThermalNozzleStation
    shock: ThermalNozzleShock | None
    residuals: ThermalNozzleResiduals
    thermodynamic_evaluations: int
    shock_position_iterations: int
    source_url: str = NOZZLE_THERMO_REFERENCE_URL


@dataclass(frozen=True, slots=True)
class _GasProperties:
    enthalpy: float
    entropy_ref: float
    cp: float
    gamma: float
    sound_sq: float
    sound_sq_derivative: float


class _FrozenGas:
    """Compile mole-weighted NASA9 coefficients once for the frozen mixture."""

    def __init__(self, mixture: Mixture) -> None:
        from rocket_propulsion.thermochemistry.mixtures import REFERENCE_PRESSURE_PA
        from rocket_propulsion.thermochemistry.nasa_polynomials import (
            UNIVERSAL_GAS_CONSTANT_J_MOL_K,
            NasaPolynomialInterval,
        )

        if not mixture.components:
            raise InputError("A frozen nozzle mixture must contain at least one species.")
        fractions = [component.mole_fraction for component in mixture.components]
        if (
            any(not isfinite(value) or value <= 0.0 for value in fractions)
            or abs(fsum(fractions) - 1.0) > 1.0e-9
        ):
            raise DomainError("Frozen nozzle mole fractions must be positive and sum to one.")
        self.mass = mixture.molecular_mass_kg_mol
        if not isfinite(self.mass) or self.mass <= 0.0:
            raise DomainError("Frozen nozzle molar mass must be finite and positive.")
        self.r = UNIVERSAL_GAS_CONSTANT_J_MOL_K / self.mass
        self.reference_pressure = REFERENCE_PRESSURE_PA
        self.mixing_entropy = -self.r * fsum(value * log(value) for value in fractions)
        self.minimum_temperature = mixture.minimum_temperature_k
        self.maximum_temperature = mixture.maximum_temperature_k
        if self.minimum_temperature >= self.maximum_temperature:
            raise DomainError("Frozen nozzle species have no common temperature interval.")
        self.breaks = sorted(
            {
                self.minimum_temperature,
                self.maximum_temperature,
                *(
                    interval.maximum_temperature_k
                    for component in mixture.components
                    for interval in component.species.intervals
                    if self.minimum_temperature
                    < interval.maximum_temperature_k
                    < self.maximum_temperature
                ),
            }
        )
        intervals: list[NasaPolynomialInterval] = []
        for lower, upper in pairwise(self.breaks):
            middle = lower + (upper - lower) / 2.0
            # The midpoint selects the source piece that owns this subinterval.
            terms = [
                (
                    component.mole_fraction,
                    component.species._interval(middle).coefficients,
                )
                for component in mixture.components
            ]
            coefficients = [fsum(fraction * fit[i] for fraction, fit in terms) for i in range(9)]
            interval = NasaPolynomialInterval(lower, upper, cast(tuple[float, float, float, float, float, float, float, float, float], tuple(coefficients)))
            if intervals:
                # Remove tiny integration-constant jumps from independently rounded fits.
                previous = intervals[-1]
                coefficients[7] += (
                    previous.enthalpy_molar_j_mol(lower) - interval.enthalpy_molar_j_mol(lower)
                ) / UNIVERSAL_GAS_CONSTANT_J_MOL_K
                coefficients[8] += (
                    previous.entropy_molar_j_mol_k(lower) - interval.entropy_molar_j_mol_k(lower)
                ) / UNIVERSAL_GAS_CONSTANT_J_MOL_K
                interval = NasaPolynomialInterval(lower, upper, cast(tuple[float, float, float, float, float, float, float, float, float], tuple(coefficients)))
            intervals.append(interval)
        self.intervals = intervals
        self.evaluations = 0

    def _interval_index(self, temperature: float) -> int:
        return min(bisect_right(self.breaks, temperature) - 1, len(self.intervals) - 1)

    def nearby_changes_over_r(self, start: float, delta: float) -> tuple[float, float]:
        end = start + delta
        # A near-reservoir root uses the temperature drop as its coordinate.
        # Preserve that drop before rounding either absolute temperature.
        splits = [point for point in reversed(self.breaks) if end < point < start]
        if not splits:
            fit = self.intervals[self._interval_index(end)]
            return fit.changes_over_r(start, delta)
        h = s = 0.0
        for upper, lower in pairwise((start, *splits, end)):
            fit = self.intervals[self._interval_index(lower)]
            upper_offset = 0.0 if upper == start else upper - start
            lower_offset = delta if lower == end else lower - start
            dh, ds = fit.changes_over_r(upper, lower_offset - upper_offset)
            h += dh
            s += ds
        return h, s

    def properties(self, temperature: float) -> _GasProperties:
        self.evaluations += 1
        if not self.minimum_temperature <= temperature <= self.maximum_temperature:
            raise DomainError(
                "Nozzle temperature is outside the common polynomial domain.",
                code="nozzle_temperature_domain",
                details={
                    "temperature_k": temperature,
                    "minimum_temperature_k": self.minimum_temperature,
                    "maximum_temperature_k": self.maximum_temperature,
                },
            )
        fit = self.intervals[self._interval_index(temperature)]
        cp = fit.cp_molar_j_mol_k(temperature) / self.mass
        cv = cp - self.r
        if not isfinite(cp) or cv <= 0:
            raise DomainError("The frozen gas has non-positive heat capacity at constant volume.")
        gamma = cp / cv
        dcp = fit.cp_derivative_molar_j_mol_k2(temperature) / self.mass
        dgamma = -(self.r / cv) * (dcp / cv)
        return _GasProperties(
            enthalpy=fit.enthalpy_molar_j_mol(temperature) / self.mass,
            entropy_ref=fit.entropy_molar_j_mol_k(temperature) / self.mass + self.mixing_entropy,
            cp=cp,
            gamma=gamma,
            sound_sq=gamma * self.r * temperature,
            sound_sq_derivative=self.r * (gamma + temperature * dgamma),
        )


@dataclass(frozen=True, slots=True)
class _FlowTemperature:
    temperature: float
    properties: _GasProperties
    velocity_sq: float
    log_pressure_ratio: float


@dataclass(frozen=True, slots=True)
class _ShockState:
    upstream: _FlowTemperature
    downstream: _FlowTemperature
    total_pressure_ratio: float


class _NozzleFlow:
    """Normalized conservation equations on one fixed stagnation enthalpy."""

    def __init__(self, gas: _FrozenGas, temperature: float, pressure: float) -> None:
        self.gas = gas
        self.temperature = temperature
        self.pressure = pressure
        self.reservoir = gas.properties(temperature)
        self.velocity_scale = sqrt(gas.r * temperature)
        self.flux_scale = pressure / self.velocity_scale
        self.entropy = self.reservoir.entropy_ref - gas.r * log(pressure / gas.reference_pressure)
        low = gas.minimum_temperature
        if low == temperature or self._sonic_residual(low)[0] < 0.0:
            self.sonic = None
            self.sonic_flux = None
        else:
            root = solve_bracketed_newton(self._sonic_residual, low, temperature)
            self.sonic = self.thermal_state(root.value)
            self.sonic_flux = sqrt(self.flux_sq(self.sonic)[0])

    def thermal_state(self, temperature: float, *, drop: float | None = None) -> _FlowTemperature:
        difference = temperature - self.temperature if drop is None else -drop
        if difference == 0.0:
            return _FlowTemperature(temperature, self.reservoir, 0.0, 0.0)
        properties = (
            self.reservoir if temperature == self.temperature else self.gas.properties(temperature)
        )
        enthalpy_drop = self.reservoir.enthalpy - properties.enthalpy
        entropy_delta = properties.entropy_ref - self.reservoir.entropy_ref
        if abs(difference) < 0.01 * self.temperature:
            enthalpy_change, entropy_change = self.gas.nearby_changes_over_r(
                self.temperature, difference
            )
            enthalpy_drop = -self.gas.r * enthalpy_change
            entropy_delta = self.gas.r * entropy_change
        return _FlowTemperature(
            temperature, properties, 2.0 * enthalpy_drop, entropy_delta / self.gas.r
        )

    def _sonic_residual(self, temperature: float) -> tuple[float, float]:
        state = self.thermal_state(temperature)
        props = state.properties
        scale = self.velocity_scale**2
        return (
            (state.velocity_sq - props.sound_sq) / scale,
            (-2.0 * props.cp - props.sound_sq_derivative) / scale,
        )

    def flux_sq(self, state: _FlowTemperature) -> tuple[float, float]:
        # J is mass flux divided by p0 / sqrt(R T0).
        density_factor = (
            exp(2.0 * state.log_pressure_ratio)
            * (self.temperature / state.temperature) ** 2
            / self.velocity_scale**2
        )
        value = density_factor * state.velocity_sq
        derivative = (
            2.0
            * density_factor
            * (
                state.velocity_sq * (state.properties.cp / self.gas.r - 1.0) / state.temperature
                - state.properties.cp
            )
        )
        return value, derivative

    def at_flux(self, flux: float, *, supersonic: bool) -> _FlowTemperature:
        if supersonic and self.sonic is None:
            raise DomainError(
                "The sonic state is below the frozen gas temperature domain.",
                code="nozzle_temperature_domain",
            )
        if self.sonic is not None and flux == self.sonic_flux:
            return self.sonic
        if flux == 0.0 and not supersonic:
            return self.thermal_state(self.temperature)
        lower_temperature = (
            self.sonic.temperature if self.sonic is not None else self.gas.minimum_temperature
        )
        thermal = self.thermal_state if supersonic else self.from_temperature_drop
        lower, upper = (
            (self.gas.minimum_temperature, lower_temperature)
            if supersonic
            else (0.0, self.temperature - lower_temperature)
        )
        scale = flux**2
        if not isfinite(scale) or scale <= 0.0 or upper <= lower:
            raise DomainError(
                "No acceptable temperature range for the requested nozzle mass flux.",
                code="nozzle_temperature_domain",
            )

        def evaluate(coordinate: float) -> tuple[float, float]:
            value, derivative = self.flux_sq(thermal(coordinate))
            slope = derivative if supersonic else -derivative
            return (value - scale) / scale, slope / scale

        try:
            root = solve_bracketed_newton(evaluate, lower, upper)
        except DomainError as error:
            if error.code != "target_not_bracketed":
                raise
            raise DomainError(
                "The requested nozzle branch exceeds the frozen gas temperature domain.",
                code="nozzle_temperature_domain",
                details={"minimum_temperature_k": self.gas.minimum_temperature},
            ) from error
        return thermal(root.value)

    def from_temperature_drop(self, drop: float) -> _FlowTemperature:
        temperature = max(self.gas.minimum_temperature, self.temperature - drop)
        return self.thermal_state(temperature, drop=drop)

    def at_exit_pressure(self, pressure_ratio: float) -> _FlowTemperature:
        target = log(pressure_ratio)
        minimum = self.sonic.temperature if self.sonic is not None else self.gas.minimum_temperature

        def evaluate(drop: float) -> tuple[float, float]:
            state = self.from_temperature_drop(drop)
            slope = -state.properties.cp / (self.gas.r * state.temperature)
            return (state.log_pressure_ratio - target) / abs(target), slope / abs(target)

        try:
            root = solve_bracketed_newton(evaluate, 0.0, self.temperature - minimum)
        except DomainError as error:
            if error.code not in {"target_not_bracketed", "invalid_bracket"}:
                raise
            raise DomainError(
                "Exit pressure exceeds the admissible subsonic temperature range.",
                code="nozzle_temperature_domain",
            ) from error
        return self.from_temperature_drop(root.value)

    def normal_shock(self, upstream: _FlowTemperature) -> _ShockState:
        assert self.sonic is not None
        if upstream == self.sonic:
            return _ShockState(upstream, upstream, 1.0)
        u1 = sqrt(upstream.velocity_sq)
        r = self.gas.r
        momentum_over_flux = u1 + r * upstream.temperature / u1

        def evaluate(temperature: float) -> tuple[float, float]:
            state = self.thermal_state(temperature)
            velocity = sqrt(state.velocity_sq)
            value = state.velocity_sq + r * temperature - momentum_over_flux * velocity
            slope = r - 2.0 * state.properties.cp
            if velocity > 0.0:
                slope += momentum_over_flux * state.properties.cp / velocity
            else:
                slope = float("inf")
            return value / self.velocity_scale**2, slope / self.velocity_scale**2

        downstream = self.thermal_state(
            solve_bracketed_newton(evaluate, self.sonic.temperature, self.temperature).value
        )
        u2 = sqrt(downstream.velocity_sq)
        log_static_gain = log(downstream.temperature / upstream.temperature * u1 / u2)
        log_total_ratio = (
            upstream.log_pressure_ratio + log_static_gain - downstream.log_pressure_ratio
        )
        if log_total_ratio > 2.0e-11:
            raise ConvergenceError("The computed normal shock fails the entropy inequality.")
        return _ShockState(upstream, downstream, exp(min(0.0, log_total_ratio)))

    def station(
        self,
        geometry: NozzleAreaStation,
        thermal: _FlowTemperature,
        total_ratio: float,
        region: str,
    ) -> ThermalNozzleStation:
        pressure = self.pressure * total_ratio * exp(thermal.log_pressure_ratio)
        density = pressure / (self.gas.r * thermal.temperature)
        velocity = sqrt(thermal.velocity_sq)
        sound = sqrt(thermal.properties.sound_sq)
        entropy = thermal.properties.entropy_ref - self.gas.r * log(
            pressure / self.gas.reference_pressure
        )
        return ThermalNozzleStation(
            x_m=geometry.x_m,
            area_m2=geometry.area_m2,
            region=region,
            temperature_k=thermal.temperature,
            pressure_pa=pressure,
            density_kg_m3=density,
            velocity_m_s=velocity,
            speed_of_sound_m_s=sound,
            mach=velocity / sound,
            cp_j_kg_k=thermal.properties.cp,
            gamma=thermal.properties.gamma,
            enthalpy_j_kg=thermal.properties.enthalpy,
            entropy_j_kg_k=entropy,
            stagnation_pressure_pa=self.pressure * total_ratio,
            mass_flow_kg_s=density * velocity * geometry.area_m2,
        )


def _throat_index(stations: tuple[NozzleAreaStation, ...]) -> int:
    if len(stations) < 3:
        raise InputError("A C-D area profile requires at least three stations.", field="stations")
    if any(
        not isfinite(item.x_m) or not isfinite(item.area_m2) or item.area_m2 <= 0.0
        for item in stations
    ) or any(b.x_m <= a.x_m for a, b in pairwise(stations)):
        raise InputError(
            "Station locations must increase and areas must be positive.", field="stations"
        )
    throat = min(range(len(stations)), key=lambda index: stations[index].area_m2)
    if throat in (0, len(stations) - 1) or any(
        (b.area_m2 >= a.area_m2 if index < throat else b.area_m2 <= a.area_m2)
        for index, (a, b) in enumerate(pairwise(stations))
    ):
        raise DomainError(
            "Area must strictly converge to one interior throat and then strictly diverge.",
            code="invalid_nozzle_area_profile",
            field="stations",
        )
    return throat


def _shock_geometry(divergent: tuple[NozzleAreaStation, ...], area: float) -> NozzleAreaStation:
    index = bisect_left(divergent, area, key=lambda item: item.area_m2)
    if index >= len(divergent):
        return divergent[-1]
    right = divergent[index]
    if index == 0 or right.area_m2 == area:
        return right
    left = divergent[index - 1]
    fraction = (area - left.area_m2) / (right.area_m2 - left.area_m2)
    return NozzleAreaStation(left.x_m + fraction * (right.x_m - left.x_m), area)


def _shock_profile(
    flow: _NozzleFlow,
    geometry: NozzleAreaStation,
    states: _ShockState,
) -> ThermalNozzleShock:
    first = flow.station(geometry, states.upstream, 1.0, "shock_upstream")
    second = flow.station(
        geometry, states.downstream, states.total_pressure_ratio, "shock_downstream"
    )
    momentum1 = first.pressure_pa + first.density_kg_m3 * first.velocity_m_s**2
    momentum2 = second.pressure_pa + second.density_kg_m3 * second.velocity_m_s**2
    return ThermalNozzleShock(
        upstream=first,
        downstream=second,
        entropy_increase_j_kg_k=-flow.gas.r * log(states.total_pressure_ratio),
        stagnation_pressure_ratio=states.total_pressure_ratio,
        mass_relative_residual=abs(second.mass_flow_kg_s / first.mass_flow_kg_s - 1.0),
        momentum_relative_residual=abs(momentum2 / momentum1 - 1.0),
        energy_scaled_residual=abs(
            (second.enthalpy_j_kg - first.enthalpy_j_kg)
            + 0.5 * (second.velocity_m_s**2 - first.velocity_m_s**2)
        )
        / flow.velocity_scale**2,
    )


@dataclass(frozen=True, slots=True)
class _ChokedExitStates:
    subsonic: _FlowTemperature
    supersonic: _FlowTemperature | None
    shock_limit: _ShockState
    shock_limit_exit: _FlowTemperature
    shock_limit_area: float

    @property
    def shock_limit_pressure_ratio(self) -> float:
        return self.shock_limit.total_pressure_ratio * exp(self.shock_limit_exit.log_pressure_ratio)


def _choked_exit_states(
    flow: _NozzleFlow, throat_area: float, exit_area: float
) -> _ChokedExitStates:
    assert flow.sonic_flux is not None
    exit_flux = flow.sonic_flux * throat_area / exit_area
    subsonic = flow.at_flux(exit_flux, supersonic=False)
    cold_state = flow.thermal_state(flow.gas.minimum_temperature)
    minimum_supersonic_flux = sqrt(flow.flux_sq(cold_state)[0])
    if exit_flux >= minimum_supersonic_flux:
        supersonic = flow.at_flux(exit_flux, supersonic=True)
        shock = flow.normal_shock(supersonic)
        return _ChokedExitStates(subsonic, supersonic, shock, shock.downstream, exit_area)

    shock = flow.normal_shock(cold_state)
    limit_area = throat_area * flow.sonic_flux / minimum_supersonic_flux
    shocked_exit = flow.at_flux(exit_flux / shock.total_pressure_ratio, supersonic=False)
    return _ChokedExitStates(subsonic, None, shock, shocked_exit, limit_area)


def _same_boundary(pressure_ratio: float, boundary_ratio: float) -> bool:
    return abs(pressure_ratio - boundary_ratio) <= (
        _REGIME_TOLERANCE * max(pressure_ratio, boundary_ratio)
    )


def solve_thermally_perfect_nozzle(
    *,
    mixture: Mixture,
    stations: tuple[NozzleAreaStation, ...],
    stagnation_temperature_k: float,
    stagnation_pressure_pa: float,
    back_pressure_pa: float,
) -> ThermalNozzleResult:
    """Solve a prescribed C-D duct with temperature-dependent frozen gas properties.

    Steady, adiabatic, inviscid quasi-1D flow uses two isentropic branches and at
    most one stationary normal shock. Positive mass flow is directed toward the
    exit. The shape between supplied stations only locates the shock in x.
    """

    geometry = tuple(stations)
    throat_index = _throat_index(geometry)
    if not isfinite(stagnation_pressure_pa) or stagnation_pressure_pa <= 0.0:
        raise DomainError(
            "Stagnation pressure must be finite and positive.", field="stagnation_pressure_pa"
        )
    if not isfinite(stagnation_temperature_k) or stagnation_temperature_k <= 0.0:
        raise DomainError(
            "Stagnation temperature must be finite and positive.", field="stagnation_temperature_k"
        )
    if not isfinite(back_pressure_pa) or not 0.0 <= back_pressure_pa <= stagnation_pressure_pa:
        raise DomainError(
            "Back pressure must be between zero and the positive stagnation pressure.",
            field="back_pressure_pa",
        )
    gas = _FrozenGas(mixture)
    flow = _NozzleFlow(gas, stagnation_temperature_k, stagnation_pressure_pa)
    throat_area = geometry[throat_index].area_m2
    exit_area = geometry[-1].area_m2
    if not isfinite(max(station.area_m2 for station in geometry) / throat_area):
        raise DomainError(
            "The nozzle area ratios exceed the representable range.", field="stations"
        )
    choked = _choked_exit_states(flow, throat_area, exit_area) if flow.sonic is not None else None
    sub_ratio = exp(choked.subsonic.log_pressure_ratio) if choked is not None else None
    sup_ratio = (
        exp(choked.supersonic.log_pressure_ratio)
        if choked is not None and choked.supersonic is not None
        else None
    )
    back_ratio = back_pressure_pa / stagnation_pressure_pa
    thresholds = ThermalNozzleThresholds(
        just_choked_back_pressure_pa=(
            stagnation_pressure_pa * sub_ratio if sub_ratio is not None else None
        ),
        shock_at_exit_back_pressure_pa=(
            stagnation_pressure_pa * choked.shock_limit_pressure_ratio
            if choked is not None and choked.supersonic is not None
            else None
        ),
        design_exit_pressure_pa=stagnation_pressure_pa * sup_ratio
        if sup_ratio is not None
        else None,
    )
    total_ratio = 1.0
    throat_flux = flow.sonic_flux
    shock = None
    shock_iterations = 0
    if back_ratio == 1.0:
        regime = "no_flow"
        throat_flux = 0.0
        exit_state = flow.thermal_state(flow.temperature)
    elif sub_ratio is None or (
        back_ratio > sub_ratio and not _same_boundary(back_ratio, sub_ratio)
    ):
        regime = "subsonic"
        if back_ratio <= 0.0:
            raise DomainError(
                "The requested outlet requires temperatures outside the frozen gas range.",
                code="nozzle_temperature_domain",
            )
        exit_state = flow.at_exit_pressure(back_ratio)
        throat_flux = sqrt(flow.flux_sq(exit_state)[0]) * exit_area / throat_area
    elif choked is not None and _same_boundary(back_ratio, sub_ratio):
        regime = "choked_subsonic"
        exit_state = choked.subsonic
    elif choked is not None and (
        back_ratio >= choked.shock_limit_pressure_ratio
        or _same_boundary(back_ratio, choked.shock_limit_pressure_ratio)
    ):
        if _same_boundary(back_ratio, choked.shock_limit_pressure_ratio):
            shock_area = choked.shock_limit_area
            shock_state, exit_state = choked.shock_limit, choked.shock_limit_exit
            regime = "shock_at_exit" if choked.supersonic is not None else "internal_normal_shock"
        else:
            regime = "internal_normal_shock"
            shock_area, shock_state, exit_state, shock_iterations = _place_shock(
                flow, throat_area, exit_area, choked, back_ratio
            )
        total_ratio = shock_state.total_pressure_ratio
        shock = _shock_profile(
            flow, _shock_geometry(geometry[throat_index:], shock_area), shock_state
        )
    else:
        if choked is None or choked.supersonic is None or sup_ratio is None:
            raise DomainError(
                "The requested outlet requires temperatures outside the frozen gas range.",
                code="nozzle_temperature_domain",
                details={"minimum_temperature_k": gas.minimum_temperature},
            )
        exit_state = choked.supersonic
        if _same_boundary(back_ratio, sup_ratio):
            regime = "matched"
        else:
            regime = "overexpanded" if back_ratio > sup_ratio else "underexpanded"

    profile: list[ThermalNozzleStation] = []
    inserted_shock = False
    assert throat_flux is not None
    for index, station in enumerate(geometry):
        if shock is not None and station.x_m >= shock.upstream.x_m:
            if not inserted_shock:
                profile.extend((shock.upstream, shock.downstream))
                inserted_shock = True
            if station.x_m == shock.upstream.x_m:
                continue
        downstream = shock is not None and station.x_m > shock.downstream.x_m
        local_ratio = total_ratio if downstream else 1.0
        supersonic = (
            index > throat_index
            and regime not in {"no_flow", "subsonic", "choked_subsonic"}
            and not downstream
        )
        if index == len(geometry) - 1:
            state = exit_state
        else:
            flux = throat_flux * (throat_area / station.area_m2) / local_ratio
            state = flow.at_flux(flux, supersonic=supersonic)
        region = "supersonic" if supersonic else "subsonic"
        if regime == "no_flow":
            region = "stagnant"
        if index == throat_index and throat_flux == flow.sonic_flux:
            region = "sonic"
        profile.append(flow.station(station, state, local_ratio, region))
    throat = next(station for station in profile if station.x_m == geometry[throat_index].x_m)
    exit_station = profile[-1]
    mass_flow = flow.flux_scale * throat_flux * throat_area
    back_residual = (
        abs(exit_station.pressure_pa / back_pressure_pa - 1.0)
        if regime
        in {
            "no_flow",
            "subsonic",
            "choked_subsonic",
            "internal_normal_shock",
            "shock_at_exit",
            "matched",
        }
        else None
    )
    residuals = ThermalNozzleResiduals(
        mass_relative=max(abs(station.mass_flow_kg_s / mass_flow - 1.0) for station in profile)
        if mass_flow > 0
        else 0.0,
        energy_scaled=max(
            abs((station.enthalpy_j_kg - flow.reservoir.enthalpy) + 0.5 * station.velocity_m_s**2)
            / flow.velocity_scale**2
            for station in profile
        ),
        isentropic_entropy_over_r=max(
            abs(
                (station.entropy_j_kg_k - flow.entropy) / gas.r
                + log(station.stagnation_pressure_pa / stagnation_pressure_pa)
            )
            for station in profile
        ),
        back_pressure_relative=back_residual,
    )
    checks = [residuals.mass_relative, residuals.energy_scaled, residuals.isentropic_entropy_over_r]
    if back_residual is not None:
        checks.append(back_residual)
    if shock is not None:
        checks.extend(
            (
                shock.mass_relative_residual,
                shock.momentum_relative_residual,
                shock.energy_scaled_residual,
            )
        )
    if any(not isfinite(value) or value > _CLOSURE_TOLERANCE for value in checks):
        raise ConvergenceError(
            "Nozzle solution does not close the conservation equations.",
            code="nozzle_closure_failure",
            details={
                "tolerance": _CLOSURE_TOLERANCE,
                "maximum_residual": max(checks)
                if all(isfinite(value) for value in checks)
                else None,
            },
        )
    return ThermalNozzleResult(
        regime=regime,
        mass_flow_kg_s=mass_flow,
        stagnation_temperature_k=stagnation_temperature_k,
        stagnation_pressure_pa=stagnation_pressure_pa,
        back_pressure_pa=back_pressure_pa,
        gas_constant_j_kg_k=gas.r,
        thresholds=thresholds,
        stations=tuple(profile),
        throat=throat,
        exit=exit_station,
        shock=shock,
        residuals=residuals,
        thermodynamic_evaluations=gas.evaluations,
        shock_position_iterations=shock_iterations,
    )


def _place_shock(
    flow: _NozzleFlow,
    throat_area: float,
    exit_area: float,
    choked: _ChokedExitStates,
    back_ratio: float,
) -> tuple[float, _ShockState, _FlowTemperature, int]:
    assert flow.sonic is not None and flow.sonic_flux is not None
    sonic_flux = flow.sonic_flux
    maximum = log(choked.shock_limit_area / throat_area)
    target = log(back_ratio)
    current: dict[float, tuple[_ShockState, _FlowTemperature]] = {
        0.0: (_ShockState(flow.sonic, flow.sonic, 1.0), choked.subsonic),
        maximum: (choked.shock_limit, choked.shock_limit_exit),
    }

    def evaluate(log_area: float) -> tuple[float, float]:
        if log_area not in current:
            upstream = flow.at_flux(sonic_flux * exp(-log_area), supersonic=True)
            shock = flow.normal_shock(upstream)
            exit_flux = sonic_flux * throat_area / exit_area / shock.total_pressure_ratio
            current[log_area] = (shock, flow.at_flux(exit_flux, supersonic=False))
        shock, outlet = current[log_area]
        value = log(shock.total_pressure_ratio) + outlet.log_pressure_ratio - target
        # Mass, momentum and energy give d(log p02)/d(log A_s) = u2*T1/(u1*T2) - 1.
        upstream, downstream = shock.upstream, shock.downstream
        total_slope = (
            sqrt(downstream.velocity_sq / upstream.velocity_sq)
            * upstream.temperature
            / downstream.temperature
            - 1.0
        )
        cp = outlet.properties.cp
        exit_log_flux_slope = cp * (1.0 / outlet.properties.sound_sq - 1.0 / outlet.velocity_sq)
        static_slope = total_slope * (
            1.0 - cp / (flow.gas.r * outlet.temperature * exit_log_flux_slope)
        )
        return value, static_slope

    root = solve_bracketed_newton(evaluate, 0.0, maximum)
    shock, outlet = current[root.value]
    return throat_area * exp(root.value), shock, outlet, root.iterations
