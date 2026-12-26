# When an oscillation is no longer small

A linear analysis gives every mode one growth rate. It does not say how large the oscillation gets, and it calls a chamber stable that a pulse can still drive into a violent oscillation. Three things decide that: how the
combustion answers a strong wave, how much energy the steepening wave hands to its harmonics, and how well those are damped.

| Module | Content |
|---|---|
| `acoustics.spray_response` | response of an evaporating spray, linear for any complex frequency and at finite amplitude, from the equations of single drops |
| `acoustics.triggering` | all steady oscillations over the growth rate, their stability, the turning point, and the pulse that starts an oscillation |
| `acoustics.limit_cycle` | amplitude of an oscillation that grows by itself, from gas dynamics alone ([guide](ACOUSTIC_STABILITY.md#limit-cycles)) |

## From the drop to the pulse that starts an oscillation

Heptane evaporates 0.15 m behind the injector of a chamber of 0.5 m. The gas passes the drops at 80 m/s. A longitudinal wave changes this speed, and heat and mass transfer grow with its square root. Absorbers take
400 1/s from every mode.

```python
from math import cos, pi, sin
from rocket_propulsion.acoustics.chamber_modes import AcousticChamber, CombustionPlane, chamber_modes
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent
from rocket_propulsion.acoustics.spray_response import SprayResponse, spray_oscillation
from rocket_propulsion.acoustics.triggering import LongitudinalModes, oscillation_branch, pulse_threshold, tabulated_change

spray = SprayResponse.from_properties(
    half_life_s=1e-4, chamber_pressure_pa=2.07e6, wet_bulb_temperature_k=469.0, vapor_pressure_pa=0.917e6, vapor_pressure_exponent=8.1, liquid_heat_capacity_j_kg_k=2956.0,
    latent_heat_j_kg=218.2e3, vapor_heat_capacity_j_kg_k=4190.0, gas_temperature_k=2778.0, injection_temperature_k=361.0, gamma=1.2)
nozzle = conical_convergent(throat_radius_m=0.05, contraction_ratio=4.0, half_angle_deg=30.0, throat_curvature_ratio=1.0, entrance_curvature_ratio=0.5)
chamber = AcousticChamber(0.1, 0.5, 1200.0, 1.7, 1.2, nozzle, (CombustionPlane(0.15, 1.0),))


def answer(n, amplitude):
    """Response of the spray to mode n with this pressure amplitude at the injector."""
    pressure, velocity = cos(n * pi * 0.15 / 0.5), 1200.0 / 1.2 * sin(n * pi * 0.15 / 0.5)  # at the drops, for an amplitude of one
    return spray_oscillation(spray, frequency_hz=1050.0 * n, amplitude=amplitude * abs(pressure),
                             speed=lambda angle: abs(1.0 + velocity * amplitude / 80.0 * sin(angle))).response


def mode(n, response):
    return chamber_modes(chamber, tangential_order=0, minimum_frequency_hz=1050.0 * n - 400.0, maximum_frequency_hz=1050.0 * n + 400.0, response=lambda s: response)[0]


amplitudes = (0.001, 0.03, 0.06, 0.08, 0.10, 0.12, 0.14, 0.17, 0.20, 0.25)
answers = [answer(1, amplitude).real for amplitude in amplitudes]
growth = [mode(n, answer(n, 0.001).real).growth_rate_s - 400.0 for n in (1, 2, 3)]
per_response = 10.0 * (mode(1, answers[0] + 0.1).growth_rate_s - 400.0 - growth[0])
gains = [per_response * (value - answers[0]) for value in answers[1:]]
print("response", [round(value, 1) for value in answers])
print("growth rates of a small oscillation", [round(value) for value in growth], "1/s")
print("gain of the first mode", [round(gain) for gain in gains], "1/s")

system = LongitudinalModes(tuple(growth), 1050.0, 1.2, change=tabulated_change((0.0, *amplitudes[1:]), (0.0, *gains)))
branch = oscillation_branch(system, largest_amplitude=0.25)
for found in branch.at(growth[0]):
    print(f"oscillation of {100 * found.amplitudes[0]:.1f} % of the mean pressure, {'stable' if found.stable else 'unstable'}")
print(f"no oscillation below a growth rate of {min(point.growth_rate_s for point in branch.points):.0f} 1/s")
print(f"a pulse in the first mode above {100 * pulse_threshold(system, (1.0,), largest=0.25).amplitude:.1f} % starts it")
```

```
response [5.4, 5.5, 6.1, 6.8, 8.7, 6.9, 5.1, 3.4, 2.3, 1.4]
growth rates of a small oscillation [-118, -1299, -1059] 1/s
gain of the first mode [21, 95, 197, 439, 208, -30, -265, -401, -523] 1/s
oscillation of 6.8 % of the mean pressure, unstable
oscillation of 12.5 % of the mean pressure, stable
no oscillation below a growth rate of -422 1/s
a pulse in the first mode above 6.8 % starts it
```

A linear analysis calls this chamber stable: every mode decays. A pulse of 6.8 % of the mean pressure is enough all the same to start an oscillation of 12.5 %, because the drops drive hardest when the wave just stops the gas around
them. To rule that out the absorbers would have to take another 300 1/s. The numbers belong to the example, not to an engine: no measured pulse test has been compared with this chain.

## The response of a spray

`VaporizationResponse` replaces the spray by one drop of mean mass that is fed at a constant rate, as [NASA TN D-3749](REFERENCES.md) does. `SprayResponse` follows drops of every age: each is injected cold, warms up, evaporates and
disappears, and the sum over all of them answers the pressure. The equations of the drop are the same; the heat that the leaving vapor carries back from the surface is added, and the only new inputs are the injection temperature and the
transfer number.

```python
from math import pi
from rocket_propulsion.acoustics.spray_response import SprayResponse

heptane = {"vapor_pressure_ratio": 133 / 300, "heat_storage_ratio": 0.785, "vapor_pressure_exponent": 8.1}
cases = {"injected at 361 K": {"transfer_number": 44.0, "injection_temperature_ratio": 361 / 469}, "injected at the wet-bulb temperature": {"transfer_number": 44.0},
         "the same without blowing": {"transfer_number": 0.0}, "fixed drop temperature": {"transfer_number": 0.0, "heat_storage_ratio": 100.0}}
print("half-lives per period", [0.1, 0.2, 0.3, 0.4, 0.6, 1.0, 1.4, 2.0])
for name, case in cases.items():
    spray = SprayResponse(1e-3, **{**heptane, **case})
    print(name, [round(spray(2j * pi * 1e3 * share).real, 2) for share in (0.1, 0.2, 0.3, 0.4, 0.6, 1.0, 1.4, 2.0)])
```

```
half-lives per period [0.1, 0.2, 0.3, 0.4, 0.6, 1.0, 1.4, 2.0]
injected at 361 K [0.15, 0.43, 0.55, 0.48, 0.36, 0.11, -0.11, -0.33]
injected at the wet-bulb temperature [0.12, 0.3, 0.32, 0.25, 0.13, -0.14, -0.32, -0.5]
the same without blowing [0.02, -0.01, -0.13, -0.29, -0.49, -0.67, -0.74, -0.79]
fixed drop temperature [-0.28, -0.72, -0.85, -0.82, -0.86, -0.85, -0.86, -0.86]
```

NASA computed the same case with the acceleration of the drops and with properties that depend on the temperature ([NASA TN D-3424](REFERENCES.md)):

| | NASA TN D-3424 and TN D-3749 | here |
|---|---|---|
| largest response, drops that warm up | 0.74 near 0.4 half-lives per period | 0.55 at 0.3 |
| largest response, drops injected at their wet-bulb temperature | 0.42 | 0.32 |
| no driving above | 1.4 half-lives per period | 1.2 |
| colder drops | higher peak, same end of the driving | the same |
| pressure amplitude of 5 to 20 % | hardly any effect on the peak | less than 1 % |
| fixed drop temperature | damping at every frequency | the same |

So the reduced equations keep the shape and three quarters of the peak. Two points are worth knowing:

- **Blowing decides.** Without it the sum over drops injected at their wet-bulb temperature hardly drives at all. That the linear analysis of TN D-3749, one mean drop without blowing, gives the same peak of 0.42 as the full calculation of that
  report comes from two simplifications that cancel each other.
- **The pressure alone does not trigger.** The response to the pressure changes by less than 0.1 up to amplitudes of 40 %. What makes the response depend on the amplitude is the velocity of the wave.

Drops of many sizes smear the curve; `size_deviation` takes the geometric standard deviation of their mass distribution.

## Steady oscillations and pulses

`oscillation_branch` solves for oscillations that repeat, not for their growth, and follows them by the length of the curve instead of the growth rate. So it passes the turning point, where a method in time would jump, and finds the unstable
oscillation between the quiet flame and the loud one. `pulse_threshold` integrates in time and bisects. Both come to the same threshold when the pulse has the shape of the unstable oscillation; a pulse of another shape has a slightly different
one.

The curve follower and the eigenvalues that decide about the stability come from [Uncertis](https://github.com/ayberkdt/Uncertis), a package of the same author ([record](../verification/borrowed_blocks.json)).

The form **Combustion → Chamber acoustics → Triggering** and the route `/api/v1/acoustics/oscillation-branch` start with the example above. The chamber modes hand over growth rates and frequency; what the growth
rate gains at an amplitude stays an input.

## Against measured limit cycles

Purdue measured growth rate and final amplitude in seven tests of the combustor CVRC. The comparison was [declared](../validation/cvrc_limit_cycle/declaration.json) before the calculation: five of seven amplitudes within a factor of
1.5. **It is missed.** The [report](../validation/cvrc_limit_cycle/REPORT.md) shows every test.

- Gas dynamics alone: 1.8 to 10 times too large, no test inside, one without any end of the growth.
- With a burning rate that cannot become negative, `clipped_burning_rate`: 1.45 to 1.9 times too large in six tests, three of them inside; 6.3 times in the seventh, which grows slowly and stays small.

So the flame ends the growth, not the steepening wave, and it saturates before its burning rate falls to zero. How it does so is the open question: a limit cycle can be bounded from above here, not predicted.

## Checked against

- The sum over drops against closed forms: drops whose temperature follows at once, and drops that keep their temperature.
- The linear response against drops that are followed one by one at an amplitude of 1e-4, for random drops, gases and sizes: within 3e-4.
- Two modes with a response that saturates: branch, turning point and stability in closed form, to nine digits.
- The branch against the amplitude equations integrated in time, with and without detuned harmonics.
- The threshold from pulses against the unstable oscillation: 2e-5.

## What is not in the model

- Transverse modes. The amplitude equations hold for longitudinal modes whose frequencies are close to multiples of the first.
- A response that couples modes, for example the second harmonic of the evaporation, which `spray_oscillation` reports.
- Gas dynamics beyond the second order: above some 30 % of the mean pressure from peak to peak the amplitudes are rough.
- Drops that accelerate or break up in the wave, and a surface temperature that differs from the mean one. Liquid oxygen above its critical pressure has no drops in this sense.

## References

- **NASA-TN-D-3424-HEIDMANN-WIEBER-1966**: M. F. Heidmann and P. R. Wieber, *Analysis of n-Heptane Vaporization in Unstable Combustor with Traveling Transverse Oscillations*, NASA TN D-3424, 1966. <https://ntrs.nasa.gov/citations/19660015099>
- **NASA-TN-D-3749-HEIDMANN-WIEBER-1966**: M. F. Heidmann and P. R. Wieber, *Analysis of Frequency Response Characteristics of Propellant Vaporization*, NASA TN D-3749, 1966. <https://ntrs.nasa.gov/citations/19670003840>
- **CULICK-1976**: F. E. C. Culick, amplitude equations of longitudinal modes (bibliographic).
- **DOWLING-1997**: A. P. Dowling, *Nonlinear self-excited oscillations of a ducted flame*, Journal of Fluid Mechanics 346, 271-290, 1997. <https://doi.org/10.1017/S0022112097006484>
- **YU-2011-CVRC**: Y. C. Yu and others, *Integrated Method for Combustion Stability Prediction*, 2011, Table 1. <https://www.eucass-proceedings.eu/articles/eucass/pdf/2012/01/eucass2p297.pdf>
- **ALLGOWER-GEORG-2003**: E. L. Allgower and K. Georg, curves followed by their arc length (bibliographic).
