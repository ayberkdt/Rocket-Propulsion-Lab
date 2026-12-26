# Mixtures of real fluids

Liquefied natural gas is methane with ethane, propane and nitrogen. A propellant under pressure dissolves its pressurant. Both are mixtures, and a mixture has no single boiling point: it begins to boil at one pressure and ends at
another, and its first vapor has another composition than the liquid.

```python
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid
from rocket_propulsion.thermodynamics.real_fluids.mixtures import FluidMixture

gas = FluidMixture({"methane": 0.92, "ethane": 0.05, "propane": 0.02, "nitrogen": 0.01})
blend, methane = gas.state_tp(115.0, 6.0e6), reference_fluid("methane").state_tp(115.0, 6.0e6)
print(f"density {blend.density_kg_m3:.1f} kg/m3, methane alone {methane.density_kg_m3:.1f}; sound {blend.speed_of_sound_m_s:.0f} and {methane.speed_of_sound_m_s:.0f} m/s")
bubble, dew = gas.bubble_point(150.0), gas.dew_point(150.0)
print(f"at 150 K it boils from {bubble.pressure_pa / 1e5:.1f} to {dew.pressure_pa / 1e5:.2f} bar; the first vapor holds {bubble.vapor['nitrogen']:.1%} nitrogen")
```

```
density 450.2 kg/m3, methane alone 423.0; sound 1397 and 1361 m/s
at 150 K it boils from 10.4 to 0.13 bar; the first vapor holds 7.4% nitrogen
```

The form **Thermodynamics → Real fluids → Blend** and the route `/api/v1/fluid-mixture` take five mole fractions and draw the pressures between which liquid and vapor exist side by side.

## Model

The residual Helmholtz energy of the mixture is the mean of those of the components at the same reduced density and temperature, plus a departure function for the pairs that were measured best. The reducing density and temperature
depend on the composition through four constants for each pair. This is the model of GERG-2008 ([KUNZ-WAGNER-2012](REFERENCES.md)) with the reference equations of the pure fluids in place of its shorter ones, as REFPROP and CoolProp use it.

| Pair | Constants |
|---|---|
| methane with nitrogen, ethane or propane; nitrogen with ethane | fitted, with a departure function of their own |
| ethane with propane | fitted, with the departure function for alkanes |
| nitrogen with propane; nitrogen with oxygen | fitted reducing functions |
| oxygen with methane, ethane or propane | estimates without data: use them for traces only |

- `state_tp` gives the state of one phase. Before it answers it asks whether a trace of another phase would lower the Gibbs energy; if so it refuses with the code `two_phase`.
- `bubble_point` and `dew_point` find the ends of boiling at a temperature. `flash` splits a state between them.

## Checked against

- CoolProp: states, fugacities, bubble and dew points. The pressures differ by 1.13 millionths, the ratio of the two gas constants.
- Every derivative against differences of the Helmholtz energy, also by the amount of each component.
- Balance of every component in a split, and equal fugacities on both sides.

## Against measurements

101 liquid densities of 21 blends from the National Bureau of Standards, [declared](../validation/lng_density/declaration.json) before the calculation: the 47 states with at least 60 % methane lie within 0.27 %, inside the declared
0.5 %. Taken for pure methane, the same blends come out 3 to 23 % too light. The [report](../validation/lng_density/REPORT.md) shows every blend. The model had been fitted to data of this kind, so this is a test of the program and its
constants.

## What is not in the model

- Viscosity and conductivity of mixtures. A cooling calculation with natural gas still uses methane.
- The critical point of a mixture. Close to it a phase boundary may not be found, and a two-phase state can pass as one phase.
- Solids. Propane and ethane freeze out of a cold blend at concentrations that nobody checks here.
- Butanes, carbon dioxide and hydrogen.

## References

- **KUNZ-WAGNER-2012**: O. Kunz and W. Wagner, *The GERG-2008 Wide-Range Equation of State for Natural Gases and Other Mixtures*. <https://doi.org/10.1021/je300655b>
- **BUECKER-WAGNER-2006**: D. Bücker and W. Wagner, reference equation of ethane. <https://doi.org/10.1063/1.1859286>
- **LEMMON-2009-PROPANE**: E. W. Lemmon and others, reference equation of propane. <https://doi.org/10.1021/je900217v>
- **GERNERT-2013**: J. Gernert, constants for nitrogen with oxygen (bibliographic).
