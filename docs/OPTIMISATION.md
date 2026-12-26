# Designs that hold when the model is wrong

A design that is optimal for a model can fail in hardware, because an optimum stands at its limits and the model has an error. `rocket_propulsion.studies.optimisation`
looks for the best design whose limits hold in several scenarios, such as the two ends of the measured error of a formula. `rocket_propulsion.studies.cooling_design`
does this for the channels of a regeneratively cooled wall.

## A small problem

```python
from rocket_propulsion.studies import DesignVariable, Evaluation, optimise

def beam(values, load_case):
    """Area of a bar; the bending stress and the slenderness are limited."""
    load = {"expected": 1.0, "strong": 1.4, "weak": 0.7}[load_case]
    width, height = values["width"], values["height"]
    return Evaluation(objective=width * height,
                      limits={"stress": load / (width * height**2) - 1.0, "slender": height / (4.0 * width) - 1.0})

variables = [DesignVariable("width", 0.05, 3.0, start=1.0), DesignVariable("height", 0.05, 5.0, start=2.0)]
plain = optimise(beam, variables, scenarios=("expected",))
safe = optimise(beam, variables, scenarios=("expected", "strong", "weak"))
print(f"area {plain.objective:.4f}, stress under the strong load {beam(plain.values, 'strong').limits['stress']:+.2f}")
print(f"area {safe.objective:.4f}")
for item in safe.active:
    if item.price > 0.0:
        print(f"{item.name} ({item.scenario}): price {item.price:.3f}")
```

```
area 0.6300, stress under the strong load +0.40
area 0.7884
stress (strong): price 0.526
slender (expected): price 0.263
```

A limit is `computed / allowed - 1` and may not be positive. The model returns all limits of a design, with one entry for every station along a wall: the
largest value of a wall has a kink wherever another station takes over, and derivatives do not exist there.

`price` says what a limit costs. If the stress may be 1 % higher, the area falls by about 0.0053. `residual` says how well the conditions of an optimum hold, and
`converged` is true only if they do.

## What is solved

| Part | Method |
|---|---|
| Step | quadratic model of the objective, linear limits, trust region [FLETCHER-1987] |
| Second derivatives | BFGS updates with Powell's damping, so that they stay positive definite [POWELL-1978] |
| Limits that a step cannot obey | exact penalty with one variable for the largest violation. The penalty grows only if the step leaves a violation that the region would allow to remove |
| Curved limits | up to four corrections of a step for what the limits bend away from their tangents, without new derivatives |
| Quadratic problem | dual active set of Goldfarb and Idnani [GOLDFARB-IDNANI-1983] |
| Derivatives | those of the model, if it states them with `derivatives=`. Otherwise differences, to one side on the way and to both sides at the end |

The end of the search asks for three things: the limits hold, the gradient of the Lagrangian vanishes, and every limit with a price decides *here* and not only after the next
step.

**It finds local optima.** `starts=8` begins at eight places and `others` lists what they found. A warning `several_optima` appears if they differ.

## Checks

| Test | Result |
|---|---|
| Slopes of every limit of a channel design, at every station and at both ends of the band | those of differences between designs within 1e-5 |
| Quadratic problems, 300 random ones with up to 24 rows, many of them touching | conditions of Karush, Kuhn and Tucker within 1e-7 |
| Problems 43, 71, 76 and 100 of Hock and Schittkowski [HOCK-SCHITTKOWSKI-1981] | published values within 2e-6, same points as SciPy's SLSQP |
| Random curved problems with up to three scenarios | conditions of an optimum with derivatives on paper; in 3000 of them SciPy, started from the result, found one better place, in another valley |

## Cooling channels

```python
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.heat_transfer.regen_chamber import (BARTZ_MEASURED_OVER_COMPUTED, Coolant, CoolingChannels,
                                                           every_second_station, hot_gas_from_reactants)
from rocket_propulsion.studies import ChannelLimits, ChannelRanges, design_cooling_channels
from rocket_propulsion.thermodynamics.heat_transfer import snapshot_thermal_contour

gas = hot_gas_from_reactants(reactants={"H2": 1.0, "O2": 0.35}, chamber_pressure_pa=4e6, throat_radius_of_curvature_m=0.05)
contour = snapshot_thermal_contour(generate_nozzle_contour(contour="conical", throat_area_m2=0.01, area_ratio=8.0, gamma=gas.gamma,
                                                          chamber_radius_ratio=2.0, station_count=41))
chamber = {"contour": every_second_station(every_second_station(contour)), "gas": gas, "wall_material": "grcop-84",
           "channels": CoolingChannels(count=120, width_m=1.5e-3, height_m=4e-3, hot_wall_thickness_m=0.8e-3, roughness_m=1e-6),
           "coolant": Coolant(fluid="parahydrogen", inlet_temperature_k=60.0, inlet_pressure_pa=1.2e7, mass_flow_kg_s=4.0)}
found = design_cooling_channels(
    chamber, ChannelRanges(width_m=(0.6e-3, 2.5e-3), height_m=(1e-3, 12e-3), hot_wall_thickness_m=0.8e-3),
    ChannelLimits(wall_temperature_k=900.0), heat_flux_band=BARTZ_MEASURED_OVER_COMPUTED)  # 0.6 to 1.2

for name, loss, hottest in (("calculated flux only", found.nominal_optimum.objective, found.nominal_at_high),
                            ("whole band", found.optimum.objective, found.cooling["high"])):
    print(f"{name}: {loss:.1f} bar, wall at the upper end {hottest.maximum_hot_wall_temperature_k:.0f} K")
print(f"certainty costs {found.price_pa / 1e5:.1f} bar; one more kelvin saves {found.price_of_a_kelvin_pa / 1e5:.3f} bar")
```

```
calculated flux only: 2.5 bar, wall at the upper end 1008 K
whole band: 4.1 bar, wall at the upper end 900 K
certainty costs 1.6 bar; one more kelvin saves 0.022 bar
```

Eleven stations keep the example short. With all 41 the two designs lose 2.8 and 5.1 bar; the coarse contour misses the hottest place in front of the throat.

The slopes of all limits come from the equations of the march, which `station_derivatives` differentiates at every station ([REGENERATIVE_COOLING.md](REGENERATIVE_COOLING.md)). For the six dimensions
of the channels that takes about as long as one or two more marches, where differences would need six or twelve.

The channels have a width and a height at the inlet, the throat and the exit, linear between them. The heat flux of every station carries a factor between the ends of the band. Limits are the temperature
of the hot wall, the metal between the channels, their aspect ratio, the Mach number of the coolant and, if asked for, its state at the outlet.

**The band is an input, and it comes from measurements.** It belongs to the model of the heat flux: 0.6 to 1.2 times the calculated one for Bartz's formula, 0.7 to 1.35 for the solved boundary layer
([REGENERATIVE_COOLING.md](REGENERATIVE_COOLING.md#heat-flux-of-the-gas-formula-layer-and-their-error)). With `layer_gas` the design takes its heat flux from that layer, and every end of the band has a layer on its own wall.

`between` checks nine heat fluxes inside the band, because nothing but experience says that the ends decide.

The form **Nozzle → Regenerative cooling → Channel design** and the route `/api/v1/cooling-channels` ask for the highest heat flux only, since none of their limits becomes worse with a lower one.

![Form Channel design: the safe design loses 4.05 bar and its wall stays at the limit of 900 K at 1.2 times the calculated heat flux; the design for the calculated heat flux alone loses 2.31 bar and reaches 1007 K there. The chart shows both wall temperatures along the chamber](media/workbench-channel-design.png)

## Limits

- Stress, creep, fatigue and the making of the channels are not among the limits, except the smallest land and the aspect ratio.
- One heat-flux factor holds for the whole wall. A local hot spot, such as a streak of the injector, needs a wider band.
- The number of channels is given.
- The search needs a model without steps. A limit that jumps stops it, and `optimum_not_confirmed` says so.

## References

- **FLETCHER-1987**: R. Fletcher, *Practical Methods of Optimization*. (bibliographic citation)
- **POWELL-1978**: M. J. D. Powell, "A fast algorithm for nonlinearly constrained optimization calculations", *Numerical Analysis*. (bibliographic citation)
- **GOLDFARB-IDNANI-1983**: D. Goldfarb and A. Idnani, "A numerically stable dual method for solving strictly convex quadratic programs", *Mathematical Programming*. (bibliographic citation)
- **HOCK-SCHITTKOWSKI-1981**: W. Hock and K. Schittkowski, *Test Examples for Nonlinear Programming Codes*. (bibliographic citation)
