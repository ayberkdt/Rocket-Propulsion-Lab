"""From an injector element to a stability verdict: which LOX post length excites the chamber?

A LOX/CH4 chamber (7 MPa, 200 mm bore, 300 mm long, contraction ratio 3) gets its oxygen through 90
posts of 4 mm. Each post is a small resonator behind the injector face. The script sizes the metering
hole at its inlet, looks for the post lengths that resonate with the chamber, and shows what wall
absorbers take back.

The delay from injection to burning is not known at this stage, so every design is judged by the
least favourable delay of a stated range. The numbers are illustrative.
"""

import math
from dataclasses import replace

from rocket_propulsion.acoustics.absorbers import AbsorberRing, CavityGas, QuarterWaveTube
from rocket_propulsion.acoustics.chamber_modes import (
    AcousticChamber,
    ChamberMode,
    CombustionPlane,
    chamber_modes,
)
from rocket_propulsion.acoustics.combustion_response import InjectionCoupledResponse
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent
from rocket_propulsion.injection.element_dynamics import (
    InjectorPassage,
    matched_pressure_drop,
    passage_modes,
)
from rocket_propulsion.injection.orifice_regimes import (
    OrificeLiquid,
    orifice_diameters_for_mass_flow,
)
from rocket_propulsion.thermochemistry import (
    EquilibriumProblem,
    LocalEquilibriumProvider,
    get_propellant_pair,
    reactants_for_mass_ratio,
)
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

PRESSURE, RADIUS, LENGTH, CONTRACTION = 7.0e6, 0.10, 0.30, 3.0
POSTS, BORE, INLET_DROP = 90, 0.004, 0.7e6
DELAYS = (0.5e-4, 1.0e-4, 1.5e-4, 2.0e-4)

# Chamber gas from equilibrium; the choked nozzle fixes the mass flow.
pair = get_propellant_pair("LOX_CH4")
ratio = pair.reference_oxidizer_fuel_ratio
gas = LocalEquilibriumProvider().solve(
    EquilibriumProblem.hp(reactants_for_mass_ratio(pair, ratio), pressure_pa=PRESSURE))
sound = math.sqrt(gas.gamma * gas.gas_constant_j_kg_k * gas.temperature_k)
density = gas.gamma * PRESSURE / sound ** 2
nozzle = conical_convergent(throat_radius_m=RADIUS / math.sqrt(CONTRACTION), contraction_ratio=CONTRACTION,
                            half_angle_deg=30.0, throat_curvature_ratio=1.0, entrance_curvature_ratio=0.8)
bare = AcousticChamber(RADIUS, LENGTH, sound, density, gas.gamma, nozzle, (CombustionPlane(0.0, 1.0),))
mass_flow = density * bare.mean_mach_number * sound * math.pi * RADIUS ** 2
oxygen_flow = mass_flow * ratio / (1.0 + ratio)

# One element: the hole at the head of the post, and the liquid column behind it.
oxygen = reference_fluid("oxygen").state_tp(100.0, PRESSURE + INLET_DROP)
hole, inlet = orifice_diameters_for_mass_flow(
    OrificeLiquid(oxygen.density_kg_m3, 1.5e-4, 2.5e5), mass_flow_kg_s=oxygen_flow / POSTS,
    upstream_pressure_pa=PRESSURE + INLET_DROP, chamber_pressure_pa=PRESSURE, length_over_diameter=2.0)[0]
post = InjectorPassage(
    count=POSTS, length_m=0.07, area_m2=0.25 * math.pi * BORE ** 2, end_correction_m=0.0,
    density_kg_m3=oxygen.density_kg_m3, sound_speed_m_s=oxygen.speed_of_sound_m_s, mass_flow_kg_s=oxygen_flow,
    inlet_pressure_drop_pa=INLET_DROP)

# Absorbers: quarter-wave tubes at the injector end, tuned to 1T, judged at 1 % pressure amplitude.
tuned = bare.rigid_frequency_hz(1, 1, 0)
cavity = CavityGas(gas.gamma * PRESSURE / (0.7 * sound) ** 2, 0.7 * sound, gas.gamma, 8.0e-5, 0.7)
tube = QuarterWaveTube(diameter_m=0.008, length_m=0.25 * cavity.sound_speed_m_s / tuned - 0.003,
                       end_correction_m=0.003, loss_coefficient=1.5, gas=cavity)
damped = replace(bare, absorbers=(AbsorberRing(tube, 40, 0.006, 0.012),), absorber_pressure_amplitude_pa=0.01 * PRESSURE)


def least_stable(chamber: AcousticChamber, passage: InjectorPassage) -> ChamberMode:
    """Fastest-growing longitudinal or first tangential mode over the stated delays."""
    found = []
    for delay in DELAYS:
        response = InjectionCoupledResponse((passage.stream(
            total_mass_flow_kg_s=mass_flow, chamber_pressure_pa=PRESSURE, time_lag_s=delay),))
        for order in (0, 1):
            found.extend(chamber_modes(chamber, tangential_order=order, maximum_frequency_hz=1.3 * tuned,
                                       response=response))
    return max(found, key=lambda mode: mode.growth_rate_s)


print(f"chamber: c = {sound:.0f} m/s, M = {bare.mean_mach_number:.3f}, {mass_flow:.1f} kg/s, rigid 1T {tuned:.0f} Hz")
print(f"inlet hole: {1e3 * hole.diameter_m:.2f} mm, {inlet.regime}, Cd = {inlet.discharge_coefficient:.2f}")
print(f"post: {post.velocity_m_s:.1f} m/s, r = {post.inlet_impedance_ratio:.3f}; "
      f"a non-resonant inlet would need {matched_pressure_drop(post) / 1e6:.1f} MPa")
print("post length  resonance   worst mode without absorbers   with absorbers")
for length in (0.070, 0.090, 0.118, 0.140):
    element = replace(post, length_m=length)
    resonance = passage_modes(element, 1)[0]
    plain, quiet = least_stable(bare, element), least_stable(damped, element)
    print(f"{1e3 * length:8.0f} mm {resonance.frequency_hz:7.0f} Hz   "
          f"{plain.frequency_hz:6.0f} Hz {plain.growth_rate_s:+7.0f} 1/s"
          f"           {quiet.frequency_hz:6.0f} Hz {quiet.growth_rate_s:+7.0f} 1/s")
