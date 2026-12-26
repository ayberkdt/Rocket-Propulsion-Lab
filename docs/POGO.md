# Pogo

The structure of a launch vehicle vibrates along its axis. It shakes the liquid in the tanks and lines, the pumps pass the pressure on to the
engine, and the thrust shakes the structure. If the thrust answers in phase with the velocity and faster than the structure damps, the
oscillation grows. `rocket_propulsion.acoustics.pogo` computes the modes of this loop for one moment of the flight.

```python
from rocket_propulsion.acoustics.pogo import (FeedSystem, PogoSystem, StructuralMode, gas_accumulator,
                                              neutral_damping_factor, pogo_modes)

mode = StructuralMode(angular_frequency_rad_s=80.0, modal_mass_kg=4e4, damping_ratio=0.01,
                      pump_shapes=(1.0, 0.9), liquid_shapes=(0.8, -0.3))  # oxygen, fuel; the gimbal point moves by one
oxygen = FeedSystem("oxygen", density_kg_m3=1140.0, line_area_m2=0.12, line_length_m=6.0, sound_speed_m_s=650.0,
                    liquid_level_m=3.0, pump_gain=2.0, resistance_pa_s_m3=2e6, inertance_kg_m4=2e4,
                    cavitation_compliance_m3_pa=2e-9, chamber_resistance_pa_s_m3=2e6)
fuel = FeedSystem("fuel", density_kg_m3=810.0, line_area_m2=0.08, line_length_m=2.0, sound_speed_m_s=900.0,
                  liquid_level_m=4.0, pump_gain=1.3, resistance_pa_s_m3=6e6, inertance_kg_m4=9e4,
                  cavitation_compliance_m3_pa=1e-9, chamber_resistance_pa_s_m3=1.5e6)
vehicle = PogoSystem((mode,), (oxygen, fuel), thrust_per_pressure_m2=0.45, chamber_time_constant_s=0.002)

for litres in (0, 2, 5):  # gas at the oxygen pump, 4 bar
    system = vehicle.with_feed(0, accumulators=(gas_accumulator(1e-3 * litres, 4e5),) if litres else ())
    worst = max(pogo_modes(system), key=lambda item: item.growth_rate_1_s)
    print(f"{litres} l: {worst.frequency_hz:.1f} Hz, {worst.growth_rate_1_s:+.2f} 1/s, "
          f"neutral with {neutral_damping_factor(system):.2f} times the damping")
```

```
0 l: 12.7 Hz, +0.29 1/s, neutral with 1.38 times the damping
2 l: 12.6 Hz, -0.02 1/s, neutral with 0.98 times the damping
5 l: 12.6 Hz, -0.77 1/s, neutral with 0.04 times the damping
```

The numbers of this vehicle are invented. The form **Combustion → Chamber acoustics → Pogo** and the route `/api/v1/acoustics/pogo` start with them.

## What is solved

The equations are those of NASA TN D-5394 [NASA-TN-D-5394], without its last simplifications.

| Part | Model |
|---|---|
| Structure | any number of longitudinal modes with their masses, damping and shapes at pumps and tanks |
| Tank | the liquid moves as one mass; what flows out acts back on the structure |
| Suction line | a tube with the sound speed of the liquid in its elastic wall, or one mass if none is given |
| Pump inlet | compliance of the bubbles, and a mass flow gain factor [BRENNEN-2013-PUMPS] |
| Accumulators | any number of branches with compliance, inertance and resistance |
| Pump, discharge line, injector | gain, resistance, inertance |
| Chamber | both propellants raise one pressure, with a lag of first order |

The report estimates the growth to first order in the coupling and for one propellant at a time. Here frequency and growth rate are the roots of the whole
system. All roots in a window are found and counted by the argument principle, so no mode is missed. `structural_share` tells a mode of
the vehicle from a mode of a line.

## Two ways to ask for the margin

`critical_damping` is the rule of the report: the damping that one feed loop asks for, to first order. `neutral_damping_factor` changes the
damping of the structure until a root lies on the axis. In the worked example of the report the two agree within 1 % as long as the coupling is weak. At 95 s
the lines ring close to the structure. The rule then asks for a damping of 2.1 %, the roots for 3.0 %. **The simple rule is not
on the safe side there.**

## Accumulators

A gas volume or a bellows at the pump inlet detunes the line. `feed_feedback` gives the design numbers of the report: effective impedance of the inlet,
detuning angle, feedback, and its largest and smallest value over the detuning. `circle_of_feedback` draws the circle on which it moves.
An accumulator of the wrong size can move the system *to* the worst point, so the whole flight has to be looked at, not one time.

`gas_accumulator` turns a gas volume with a duct into compliance and inertance. `duct_area_for_flow` gives the smallest duct whose jet loss stays below
a quarter of the impedance.

## Verification

| Test | Result |
|---|---|
| Worked example of NASA TN D-5394, five moments of the flight, two propellants | the columns without contradictions within 2 % or the last digit |
| 15 random vehicles (up to three modes, two feed systems, four accumulators) against eigenvalues of the same system in time, lines cut into cells | every root within 1e-4, none missing, none too many |
| Line between tank and blocked pump | quarter waves to 1e-9 |
| Line, bubbles and accumulators | `1/sqrt(L C)` to 1e-6 |
| Pump that passes no flow, with a mass flow gain factor `M` | growth `M/(2 L C)` to 1e-7 |
| No thrust, pumps that add nothing | no mode grows; without losses none grows or decays |

Five printed numbers of the report contradict its own inputs, among them the susceptance of the oxygen inlet at 100 s (45 printed, 145.5 from the inputs).
They are listed in [`pogo_lewis_1969.json`](../tests/reference_data/pogo_lewis_1969.json).

## Limits

- **Not compared with a flight or a test stand.** The worked example is a calculation for a vehicle that does not exist.
- The compliance and the mass flow gain of the cavitating pump decide the result, and no formula here gives them. They come from tests of the pump.
- Linear: whether an oscillation grows, not how far.
- The search looks between half and twice the frequency of the structure. Feed systems and engine can move a mode out of that window; the answer then says `no_mode_in_window` and gives no margin.
  A line may hold up to 30 half waves at the upper end, far more than real ones.
- One line per propellant. Feed lines with branches, several engines on one line and sloshing need more.
- The damping of the structure, its modes and masses are inputs, and they change during the flight.

## References

- **NASA-TN-D-5394**: W. Lewis, *Simplified Analytical Model for Use in Design of Pump-Inlet Accumulators for the Prevention of Liquid-Rocket Longitudinal Oscillation (Pogo)*. <https://ntrs.nasa.gov/citations/19690023941>
- **BRENNEN-2013-PUMPS**: C. E. Brennen, *A Review of the Dynamics of Cavitating Pumps*. <https://authors.library.caltech.edu/records/pay03-6qt22>
