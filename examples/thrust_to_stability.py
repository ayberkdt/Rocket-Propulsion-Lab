"""From a thrust to an acoustic damper: how to tune wall tubes when the flame length is not known.

A LOX/CH4 engine of 100 kN in vacuum is sized from its ideal performance. The methane enters as a cold
gas, so the chamber is not full of hot gas near the injector, and its first tangential mode is much
slower than the hot gas suggests. How much slower depends on the length of the flame, which nobody
knows before the first firing.

The script tunes 36 quarter-wave tubes to several frequencies and asks for each how strongly the
combustion must answer the pressure before the mode grows. The tubes are drilled once, so the tuning is
judged by the worst of three flame lengths. The numbers are illustrative.
"""

import math
from dataclasses import replace

from rocket_propulsion.acoustics.absorbers import AbsorberRing, CavityGas, QuarterWaveTube
from rocket_propulsion.acoustics.chamber_modes import (
    AcousticChamber,
    ChamberMode,
    CombustionPlane,
    chamber_modes,
    neutral_curve,
)
from rocket_propulsion.acoustics.gas_profile import UnburnedGas, stratified_flame
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent
from rocket_propulsion.design import size_thrust_chamber
from rocket_propulsion.injection.injected_state import enthalpy_above_storage, injected_state
from rocket_propulsion.thermochemistry import (
    EquilibriumProblem,
    LocalEquilibriumProvider,
    get_propellant_pair,
    get_reactant,
    reactants_for_mass_ratio,
    solve_rocket_performance,
    warmed_reactant_enthalpy,
)

THRUST, PRESSURE, RATIO, AREA_RATIO = 1.0e5, 7.0e6, 3.4, 40.0
CONTRACTION, METHANE_TEMPERATURE = 3.0, 250.0

# Flows and chamber.
pair = get_propellant_pair("LOX_CH4")
reactants = reactants_for_mass_ratio(pair, RATIO)
ideal = solve_rocket_performance(reactants=reactants, chamber_pressure_pa=PRESSURE, area_ratios=(AREA_RATIO,))
engine = size_thrust_chamber(
    chamber_pressure_pa=PRESSURE, oxidizer_fuel_ratio=RATIO, vacuum_thrust_n=THRUST,
    characteristic_velocity_m_s=ideal.characteristic_velocity_m_s,
    vacuum_specific_impulse_s=ideal.exits[0].vacuum_specific_impulse_s,
    characteristic_velocity_efficiency=0.98, thrust_coefficient_efficiency=0.97, contraction_ratio=CONTRACTION,
    characteristic_length_m=1.0, convergent_half_angle_deg=30.0)
radius, length = engine.geometry.chamber_radius_m, engine.geometry.cylinder_length_m

# The methane as it enters, and the burned gas, which starts from the enthalpy of this methane.
methane = injected_state("methane", temperature_k=METHANE_TEMPERATURE, pressure_pa=PRESSURE)
share = engine.fuel_flow_kg_s / engine.mass_flow_kg_s
rise = enthalpy_above_storage(methane, storage_temperature_k=get_reactant(pair.fuel_reactant).temperature_k)
gas = LocalEquilibriumProvider().solve(EquilibriumProblem.hp(
    reactants, pressure_pa=PRESSURE, target_enthalpy_j=warmed_reactant_enthalpy(reactants, share * rise)))
sound = math.sqrt(gas.gamma * gas.gas_constant_j_kg_k * gas.temperature_k)
density = gas.gamma * PRESSURE / sound ** 2
nozzle = conical_convergent(throat_radius_m=engine.geometry.throat_radius_m, contraction_ratio=CONTRACTION,
                            half_angle_deg=30.0, throat_curvature_ratio=1.0, entrance_curvature_ratio=0.8)
uniform = AcousticChamber(radius, length, sound, density, gas.gamma, nozzle, (CombustionPlane(0.0, 1.0),))


# The same chamber with the methane that has not burned yet.
def layered(flame_length_m: float) -> AcousticChamber:
    """Chamber whose propellant burns evenly over the stated length, behind the absorber slot."""
    flame = stratified_flame(
        burned_density_kg_m3=density, burned_sound_speed_m_s=sound,
        position_of=lambda burned: SLOT + (flame_length_m - SLOT) * burned,
        unburned=[UnburnedGas(share, methane.density_kg_m3, methane.sound_speed_m_s)])
    return replace(uniform, combustion=flame.combustion, layers=flame.layers)


def first_tangential(chamber: AcousticChamber) -> ChamberMode:
    top = 1.15 * chamber.rigid_frequency_hz(1, 1, 0)
    return chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=top)[0]


# Quarter-wave tubes at the injector end of the wall, judged at 1 % pressure amplitude.
SLOT, TUBES, BORE = 0.012, 36, 0.004
cavity = CavityGas(gas.gamma * PRESSURE / (0.7 * sound) ** 2, 0.7 * sound, gas.gamma, 8.0e-5, 0.7)


def with_tubes(chamber: AcousticChamber, tuning_hz: float) -> AcousticChamber:
    correction = 0.4 * BORE
    tube = QuarterWaveTube(diameter_m=BORE, length_m=0.25 * cavity.sound_speed_m_s / tuning_hz - correction,
                           end_correction_m=correction, loss_coefficient=1.5, gas=cavity)
    return replace(chamber, absorbers=(AbsorberRing(tube, TUBES, 0.5 * SLOT, SLOT),),
                   absorber_pressure_amplitude_pa=0.01 * PRESSURE)


def needed_index(chamber: AcousticChamber, frequency_hz: float) -> float:
    """Smallest interaction index that sustains one of the modes near the stated frequency."""
    modes = chamber_modes(chamber, tangential_order=1, minimum_frequency_hz=0.55 * frequency_hz,
                          maximum_frequency_hz=1.35 * frequency_hz)
    found = [neutral_curve(chamber, mode, points=31, relative_span=0.06).minimum_interaction_index for mode in modes]
    return min(value for value in found if value is not None)


hot = first_tangential(uniform).frequency_hz
chambers = [layered(part * length) for part in (0.35, 0.5, 0.7)]
modes = [first_tangential(chamber).frequency_hz for chamber in chambers]
print(f"engine: {engine.mass_flow_kg_s:.1f} kg/s, throat {1e3 * engine.geometry.throat_radius_m:.1f} mm, "
      f"chamber {2e3 * radius:.0f} mm x {1e3 * length:.0f} mm")
print(f"methane at the injector: {methane.density_kg_m3:.0f} kg/m3, {methane.sound_speed_m_s:.0f} m/s; "
      f"burned gas {density:.1f} kg/m3, {sound:.0f} m/s")
print(f"1T with uniform hot gas: {hot:.0f} Hz")
print("flame length            " + "".join(f"{1e3 * part * length:7.0f} mm" for part in (0.35, 0.5, 0.7)))
print("1T                      " + "".join(f"{frequency:7.0f} Hz" for frequency in modes))
print("interaction index that sustains it                 worst")
for name, tuning in (("no tubes", None), ("tubes for 3400 Hz", 3400.0), ("tubes for 3900 Hz", 3900.0),
                     (f"tubes for {hot:.0f} Hz", hot)):
    values = [needed_index(chamber if tuning is None else with_tubes(chamber, tuning), frequency)
              for chamber, frequency in zip(chambers, modes)]
    print(f"{name:24s}" + "".join(f"{value:10.2f}" for value in values) + f"{min(values):10.2f}")
