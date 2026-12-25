# Boundary layer along a cooled nozzle

Bartz's formula takes the heat flux of a nozzle from the local flow. The layer that carries the heat remembers more: how thick it entered,
how strongly the flow accelerates it, and how cold the wall was upstream. `rocket_propulsion.heat_transfer.nozzle_layer` solves
the layer itself, from its partial differential equations. It gives

- heat flux, film coefficient and shear along the wall,
- displacement, momentum and energy thickness,
- the loss of specific impulse and the change of the mass flow that follow from them.

```python
from rocket_propulsion.heat_transfer.layer_gas import equilibrium_layer_gas
from rocket_propulsion.heat_transfer.nozzle_layer import layer_loss, nozzle_edge, solve_nozzle_layer

gas = equilibrium_layer_gas({"H2": 1.0, "O2": 0.35}, chamber_pressure_pa=7e6, lowest_pressure_pa=2e4)
edge = nozzle_edge(gas, 7e6, x_m, radius_m)                      # flow outside the layer, from the shape of the wall
layer = solve_nozzle_layer(gas, edge, [(-0.2, 700.0), (0.0, 900.0), (0.3, 600.0)])
layer.along(0.0, "heat_flux_w_m2"), layer.heat_load_w, layer_loss(layer, edge).loss_s
```

## What is solved

Momentum, continuity and total enthalpy of a thin, axisymmetric, compressible layer with transverse curvature [NASA-TM-83207], [NASA-CR-2742-STAN5].
The module documents the equations in the form in which they are discretised. The outer flow is isentropic. It follows from the area ratio,
or from a wall pressure that was measured or computed; the second is better near a throat with a sharp radius, where the
flow at the wall runs ahead of the one-dimensional one.

**Gas.** Three tables of properties over enthalpy: constant properties, frozen composition, and chemical equilibrium with the heat of reaction in
the enthalpy and Lewis number one. Frozen and equilibrium gas bracket the chemistry in the layer.

**Wall.** A temperature, a function of the position, or pairs of position and temperature. Where the function returns `None` the wall takes no heat, for example
in front of the cooled part.

**Inlet.** The layer begins at the first station, as at an injector face, or with a given momentum thickness.

## Closures

| Name | Eddy viscosity | Turbulent Prandtl number | What it knows of the acceleration |
|---|---|---|---|
| `mixing_length` (default) | STAN5 [NASA-CR-2742-STAN5] | varies across the layer | the sublayer thickens, with a lag; a strong acceleration makes the layer laminar |
| `two_layer` | Harris and Blanchard [NASA-TM-83207] | 0.95 | nothing |
| `laminar` | none | – | – |

All constants are those of the reports. None was changed and none is an input, except the turbulent Prandtl number. The length scale of the first
closure jumps where its outer law begins if the layer is thin. The cell that contains this place takes a share of both laws; otherwise the discrete
equations have no solution there.

## Verification

| Test | Result |
|---|---|
| Similar laminar layers: plates, wedge and stagnation flow, cold and hot walls, Mach 0 to 3 | shear and heat flux within 1e-3 |
| Laminar cone in supersonic flow against a plate of a third of the length | within 2e-3 |
| Laminar wall without heat flux | recovery factor `Pr^(1/2)` within 0.5 % |
| Turbulent plate at low speed against the friction law of Karman and Schoenherr | `mixing_length` within 3.5 %; `two_layer` 6 to 10 % low, which a separate program confirms |
| Turbulent plate at Mach 2 to 4 against Van Driest II | `mixing_length` within 8 % |
| Turbulent wall without heat flux, air | recovery factor 0.91 and 0.94; measured 0.88 to 0.90 |
| Heat into the wall against the enthalpy missing at the exit | within 0.5 % |
| Thrust from the profiles at the exit against pressure and friction on the walls | within 3 % of the loss |

A second program solves the same layers in the coordinates of von Mises, where convection disappears, and lets SciPy choose the steps
([`verification/nozzle_layer`](../verification/nozzle_layer/REPORT.md)). It shares the physical model and nothing of the method.

With 80 cells and stations 0.06 radii apart the heat flux is 0.3 % high; one nozzle takes about a second.

## Against measurements

Both comparisons were declared before the calculation, and nothing was fitted.

<!-- evidence:layer-overall -->
| Tests | Model | Film coefficient at the plugs, %, median (range) | Median of the distance, % | Heat load, %, median (range) |
|---|---|---|---|---|
| turbulent | Bartz | +46 (-12 … +121) | 46 | +36 (+19 … +75) |
| turbulent | pipe flow | +15 (-36 … +79) | 18 | +9.8 (-4.2 … +29) |
| turbulent | **layer, mixing length** | +16 (-35 … +70) | 21 | +1.5 (-5.1 … +19) |
| turbulent | the same, pressure from the area | +18 (-35 … +99) | 21 | +6.0 (-1.2 … +24) |
| turbulent | layer, two layers | +11 (-33 … +71) | 16 | +6.2 (-9.8 … +30) |
| laminarising | Bartz | +100 (-25 … +418) | 100 | +99 (+70 … +129) |
| laminarising | pipe flow | +46 (-47 … +273) | 46 | +42 (+22 … +61) |
| laminarising | **layer, mixing length** | +24 (-52 … +248) | 32 | +20 (-30 … +54) |
| laminarising | the same, pressure from the area | +30 (-50 … +295) | 35 | +25 (-26 … +61) |
| laminarising | layer, two layers | +44 (-43 … +250) | 44 | +44 (+15 … +80) |
<!-- /evidence -->

- **Cooled nozzle with heated air, JPL, 44 tests:** the heat load is right within 2 % in the median of the turbulent tests, where Bartz's formula gives 36 % too much. At single plugs the layer is up to 19 % low in front
  of the throat and 19 to 43 % high behind it ([report](../validation/jpl_nozzle_layer/REPORT.md)).
- **Chamber with liquid oxygen and hydrogen, NASA:** right at the throat, a third too low at the injector, where jets still burn and mix ([report](../validation/nasa_heat_sink_layer/REPORT.md)).

## Limits

- The wall is smooth. There is no transition: the layer is turbulent from a momentum Reynolds number of 60 on.
- The injector is not represented: no wakes, no film cooling, no combustion inside the layer.
- The layer does not act on the outer flow. A warning appears when it fills more than 30 % of the radius.
- `layer_loss` contains neither the divergence of the flow nor its two-dimensionality.
- Above an acceleration parameter of 3e-6 a warning says that the layer may become laminar.
