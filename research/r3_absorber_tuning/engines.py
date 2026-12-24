"""Random oxygen/methane chambers with a ring of quarter-wave tubes, under three assumptions about the gas.

``locked``
    Cold methane and burned gas move together. This is the model of the library.
``free``
    The gas flows around the cold streams without friction. The density across the streams is that of a dilute array of
    cylinders (:mod:`research.r2_common_motion.slip`). The truth lies between both.
``uniform``
    Burned gas everywhere, the assumption behind the usual rule to tune the tubes to the first tangential mode.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace
from functools import cached_property

from rocket_propulsion.acoustics.absorbers import AbsorberRing, CavityGas, QuarterWaveTube
from rocket_propulsion.acoustics.chamber_modes import AcousticChamber, chamber_modes, neutral_curve
from rocket_propulsion.acoustics.gas_profile import UnburnedGas, stratified_flame, tabulated_flame
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent
from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.design.thrust_chamber import size_thrust_chamber
from rocket_propulsion.injection.injected_state import injected_state
from rocket_propulsion.thermochemistry import (
    get_propellant_pair,
    reactants_for_mass_ratio,
    solve_rocket_performance,
)
from rocket_propulsion.thermochemistry.equilibrium import (
    EquilibriumProblem,
    LocalEquilibriumProvider,
)

ASSUMPTIONS = ("locked", "free", "uniform")
PLANES = 16
#: Points of a neutral curve and half its width over the frequency of the mode.
POINTS, SPAN = 31, 0.06


@dataclass(frozen=True, slots=True)
class Drawn:
    """What is drawn for one engine."""

    mixture_ratio: float
    fuel_temperature_k: float
    chamber_pressure_pa: float
    vacuum_thrust_n: float
    contraction_ratio: float
    characteristic_length_m: float
    flame_over_radius: float


def draw(source: random.Random) -> Drawn:
    def even_in_the_logarithm(low: float, high: float) -> float:
        return math.exp(source.uniform(math.log(low), math.log(high)))

    return Drawn(source.uniform(3.0, 3.7), source.uniform(210.0, 350.0), even_in_the_logarithm(3e6, 1.5e7),
                 even_in_the_logarithm(1e4, 1e6), source.uniform(2.0, 4.5), source.uniform(0.7, 1.3), source.uniform(0.8, 2.2))


class Engine:
    """Chamber of one drawn engine for any flame length, assumption about the gas, and tuning of the tubes."""

    def __init__(self, drawn: Drawn) -> None:
        self.drawn = drawn
        pressure = drawn.chamber_pressure_pa
        reactants = reactants_for_mass_ratio(get_propellant_pair("LOX_CH4"), drawn.mixture_ratio)
        ideal = solve_rocket_performance(reactants=reactants, chamber_pressure_pa=pressure, area_ratios=(20.0,))
        sized = size_thrust_chamber(
            chamber_pressure_pa=pressure, oxidizer_fuel_ratio=drawn.mixture_ratio, vacuum_thrust_n=drawn.vacuum_thrust_n,
            characteristic_velocity_m_s=ideal.characteristic_velocity_m_s, vacuum_specific_impulse_s=ideal.exits[0].vacuum_specific_impulse_s,
            characteristic_velocity_efficiency=0.98, thrust_coefficient_efficiency=0.97, contraction_ratio=drawn.contraction_ratio,
            characteristic_length_m=drawn.characteristic_length_m, convergent_half_angle_deg=30.0)
        self.radius, self.length = sized.geometry.chamber_radius_m, sized.geometry.cylinder_length_m
        self.fuel = injected_state("methane", temperature_k=drawn.fuel_temperature_k, pressure_pa=pressure)
        gas = LocalEquilibriumProvider().solve(EquilibriumProblem.hp(reactants, pressure_pa=pressure))
        self.gamma, self.speed = gas.gamma, math.sqrt(gas.gamma * gas.gas_constant_j_kg_k * gas.temperature_k)
        self.density = self.gamma * pressure / self.speed ** 2
        self.nozzle = conical_convergent(throat_radius_m=sized.geometry.throat_radius_m, contraction_ratio=drawn.contraction_ratio,
                                         half_angle_deg=30.0, throat_curvature_ratio=1.0, entrance_curvature_ratio=0.8)
        self.slot, self.bore = 0.142 * self.radius, 0.0473 * self.radius
        self.flame = drawn.flame_over_radius * self.radius

    @property
    def usable(self) -> bool:
        """The longest flame ends inside the cylinder, and the methane is not a liquid."""
        return 1.35 * self.flame <= 0.95 * self.length and self.fuel.phase != "liquid"

    @cached_property
    def cavity(self) -> CavityGas:
        speed = 0.7 * self.speed
        return CavityGas(self.gamma * self.drawn.chamber_pressure_pa / speed ** 2, speed, self.gamma, 8e-5, 0.7)

    def chamber(self, assumption: str, stretch: float) -> AcousticChamber:
        """Bare chamber with a flame that is ``stretch`` times as long as the nominal one."""
        end, share = stretch * self.flame, 1.0 / (1.0 + self.drawn.mixture_ratio)

        def place(burned: float) -> float:
            return self.slot + (end - self.slot) * burned

        if assumption == "free":
            flame = tabulated_flame(planes=PLANES, **self._free(place, share))
        else:
            flame = stratified_flame(burned_density_kg_m3=self.density, burned_sound_speed_m_s=self.speed, position_of=place,
                                     unburned=[UnburnedGas(share, self.fuel.density_kg_m3, self.fuel.sound_speed_m_s)], planes=PLANES)
        layers = () if assumption == "uniform" else flame.layers
        return AcousticChamber(self.radius, self.length, self.speed, self.density, self.gamma, self.nozzle, flame.combustion, layers=layers)

    def _free(self, place: object, share: float) -> dict[str, list[float]]:
        """Section means with the density that a wave across free streams feels."""
        assert callable(place)
        columns: dict[str, list[float]] = {name: [] for name in (
            "positions_m", "burned_fractions", "densities_kg_m3", "sound_speeds_m_s", "velocities_m_s")}
        cold, fast = self.fuel.density_kg_m3, self.fuel.sound_speed_m_s
        for k in range(-1, 41):
            burned = 0.0 if k < 0 else max(k / 40.0, 1e-6)
            hot_volume, cold_volume = burned / self.density, (1.0 - burned) * share / cold
            volume = hot_volume + cold_volume
            part = cold_volume / volume
            stiffness = (hot_volume / (self.density * self.speed ** 2) + cold_volume / (cold * fast ** 2)) / volume
            total, difference = cold + self.density, cold - self.density
            density = self.density * (total + part * difference) / (total - part * difference)
            columns["positions_m"].append(0.0 if k < 0 else place(max(burned - 1e-6, 0.0)))
            columns["burned_fractions"].append(burned)
            columns["densities_kg_m3"].append(density)
            columns["sound_speeds_m_s"].append(1.0 / math.sqrt(density * stiffness))
            columns["velocities_m_s"].append(volume * self.density)
        return columns

    def with_tubes(self, chamber: AcousticChamber, frequency_hz: float) -> AcousticChamber:
        """36 tubes at the injector face that resonate at ``frequency_hz``."""
        correction = 0.4 * self.bore
        tube = QuarterWaveTube(diameter_m=self.bore, length_m=0.25 * self.cavity.sound_speed_m_s / frequency_hz - correction,
                               end_correction_m=correction, loss_coefficient=1.5, gas=self.cavity)
        return replace(chamber, absorbers=(AbsorberRing(tube, 36, 0.5 * self.slot, self.slot),),
                       absorber_pressure_amplitude_pa=0.01 * self.drawn.chamber_pressure_pa)


def engines(count: int, seed: int) -> list[Drawn]:
    """Drawn engines that can be built: a cylinder remains, the longest flame ends in it, and the methane is no liquid."""
    source, found = random.Random(seed), list[Drawn]()
    while len(found) < count:
        drawn = draw(source)
        try:
            usable = Engine(drawn).usable
        except DomainError:
            continue
        if usable:
            found.append(drawn)
    return found


def first_tangential(chamber: AcousticChamber) -> float:
    """Frequency of 1T in the bare chamber."""
    return chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=1.15 * chamber.rigid_frequency_hz(1, 1, 0))[0].frequency_hz


def needed_index(chamber: AcousticChamber, near_hz: float) -> float:
    """Smallest interaction index that sustains any first tangential mode near a frequency, at the worst time lag."""
    values = [neutral_curve(chamber, mode, points=POINTS, relative_span=SPAN).minimum_interaction_index
              for mode in chamber_modes(chamber, tangential_order=1, minimum_frequency_hz=0.55 * near_hz, maximum_frequency_hz=1.35 * near_hz)]
    return min(value for value in values if value is not None)
