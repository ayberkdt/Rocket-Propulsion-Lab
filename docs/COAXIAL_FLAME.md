# Flame of a coaxial element

A coaxial element sends slow oxidizer through a fast annular stream of fuel. The flame between them ends where the oxidizer is used up. Its length
decides where the heat is released, and with it the acoustic modes of the chamber and the load of the wall near the injector.
`rocket_propulsion.injection.coaxial_flame` estimates it before a firing.

```python
from rocket_propulsion.injection.coaxial_flame import CoaxialElement, coaxial_flame, injected_stream
from rocket_propulsion.injection.injected_state import injected_state

oxygen = injected_stream(injected_state("oxygen", temperature_k=112.0, pressure_pa=7e6))
hydrogen = injected_stream(injected_state("parahydrogen", temperature_k=94.0, pressure_pa=7e6))
flame = coaxial_flame(CoaxialElement(3.6e-3, 4.0e-3, 4.5e-3), oxygen, hydrogen,
                      inner_mass_flow_kg_s=0.106, outer_mass_flow_kg_s=0.0264, pressure_pa=7e6)
flame.length_m, flame.shortest_m, flame.longest_m
```

## Model

The oxidizer draws the fuel in. It has drawn in enough where the mixture is stoichiometric [SCHUMAKER-2008-COAX]:

`L/d = C / (X M^(1/2))`

- `X` is the share of the oxidizer in the volume of the stoichiometric mixture, with the densities at injection.
- `M` is the ratio of the momentum fluxes. The density of the fuel stream is replaced by that of a stream that does not react and mixes to the same
  temperature and molar mass as the flame.
- `C = 5.4` is the only constant. It comes from twelve laboratory flames of oxygen or air in hydrogen, all gases, at 4 to 8 atm. The extremes are 4.6 and 6.5.

The entrainment does not change along the flame, so the oxidizer burns evenly between injector and tip. The chamber modes know this distribution as `uniform`.

## What measurements say

<!-- to be filled -->

## Limits

- One element: no neighbours, no wall, no recess, no swirl.
- The outer stream must be the faster one and must be able to burn the whole inner one. The model refuses other elements, among them that of the combustor CVRC.
- Flames of the same laboratory at 1 atm, with a tenth of the Reynolds number, are 1.3 to 2.1 times shorter than computed. The model has no Reynolds number.
- Drops that leave the oxidizer at pressures below the critical one are not part of the picture.
