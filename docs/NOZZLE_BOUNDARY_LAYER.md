# Boundary layer along a cooled nozzle

Bartz's formula takes the heat flux of a nozzle from the local flow. The layer that carries the heat remembers more: how thick it entered,
how strongly the flow accelerates it, and how cold the wall was upstream. `rocket_propulsion.heat_transfer.nozzle_layer` solves
the layer itself, from its partial differential equations. It gives

- heat flux, film coefficient and shear along the wall,
- displacement, momentum and energy thickness,
- the loss of specific impulse and the change of the mass flow that follow from them.

```python
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.heat_transfer.layer_gas import equilibrium_layer_gas
from rocket_propulsion.heat_transfer.nozzle_layer import layer_loss, nozzle_edge, solve_nozzle_layer

gas = equilibrium_layer_gas({"H2": 1.0, "O2": 0.35}, chamber_pressure_pa=7e6, lowest_pressure_pa=2e4)
wall = generate_nozzle_contour(contour="conical", throat_area_m2=0.01, area_ratio=10.0, gamma=1.2, station_count=41).stations
edge = nozzle_edge(gas, 7e6, [item.x_m for item in wall], [item.radius_m for item in wall])  # flow outside the layer
layer = solve_nozzle_layer(gas, edge, [(-0.1, 700.0), (0.0, 900.0), (0.5, 600.0)])           # wall temperature over x

loss = layer_loss(layer, edge)
print(f"throat {layer.along(0.0, 'heat_flux_w_m2') / 1e6:.0f} MW/m2, whole wall {layer.heat_load_w / 1e6:.1f} MW")
print(f"loss {loss.loss_s:.1f} s, efficiency {loss.efficiency:.4f}")
```

```
throat 75 MW/m2, whole wall 9.0 MW
loss 6.8 s, efficiency 0.9843
```

## What is solved

Momentum, continuity and total enthalpy of a thin, axisymmetric, compressible layer with transverse curvature [NASA-TM-83207], [NASA-CR-2742-STAN5].
The module documents the equations in the form in which they are discretised. The outer flow is isentropic. It follows from the area ratio,
or from a wall pressure that was measured or computed; the second is better near a throat with a sharp radius, where the
flow at the wall runs ahead of the one-dimensional one.

**Gas.** Three tables of properties over enthalpy: constant properties, frozen composition, and chemical equilibrium with the heat of reaction in
the enthalpy and Lewis number one. Frozen and equilibrium gas bracket the chemistry in the layer. Below 1500 K the composition of the equilibrium gas stays as it is there, because
the flow leaves no time for the reactions that a cold wall would call for, such as making methane out of fuel-rich gas. With methane and oxygen at a mixture ratio of 3.0
and 100 bar the choice of this temperature between 1250 and 1800 K moves the heat flux at the throat by 2.5 %; with hydrogen and oxygen it does not matter.

**Wall.** A temperature, a function of the position, or pairs of position and temperature. Where the function returns `None` the wall takes no heat, for example
in front of the cooled part.

**Inlet.** The layer begins at the first station, as at an injector face, or with a given momentum thickness. `thickness_behind_cylinder` computes the one that a cylinder leaves, if the
contour begins behind it.

**Contour.** A few points are enough where the wall is straight. Between them the radius follows a smooth curve, or the straight line where unequal distances or an edge of the wall would
let the curve swing away from it by more than 2 % of the radius.

## Closures

| Name | Eddy viscosity | Depth of the sublayer in units of | Turbulent Prandtl number | What it knows of the acceleration |
|---|---|---|---|---|
| `two_layer_wall` (default) | Harris and Blanchard [NASA-TM-83207] | density and viscosity at the wall [NASA-TR-R-368-HARRIS-1971] | 0.95 | nothing |
| `two_layer` | the same | local density and viscosity | 0.95 | nothing |
| `mixing_length` | STAN5 [NASA-CR-2742-STAN5] | density at the wall, local viscosity | varies across the layer | the sublayer thickens, with a lag; a strong acceleration makes the layer laminar |
| `laminar` | none | – | – | – |

All constants are those of the reports. None was changed and none is an input, except the turbulent Prandtl number. The length scale of `mixing_length`
jumps where its outer law begins if the layer is thin. The cell that contains this place takes a share of both laws; otherwise the discrete
equations have no solution there.

### Which one

Next to a wall that is far colder than the gas, viscosity and density change by a factor of ten within the sublayer. The units in which its depth is measured then decide the heat flux.

<!-- evidence:layer-closures -->
| Measurement | Wall over gas temperature | Formula (Bartz, pipe flow in the last chamber) | `mixing_length` | `two_layer` | `two_layer_wall` |
|---|---|---|---|---|---|
| Nozzle with heated air, heat load | 0.39 … 0.82 | +36 (+19 … +75) | +1.5 (-5.1 … +19) | +8.0 (-11 … +35) | +5.6 (-12 … +44) |
| Heat-sink chamber, cylinder | 0.16 … 0.19 | +18 (+7.3 … +30) | -35 (-39 … -27) | -12 (-18 … -7.2) | +26 (+19 … +32) |
| Heat-sink chamber, throat | 0.29 … 0.34 | +39 (+13 … +61) | +2.0 (-13 … +9.3) | +8.8 (-9.5 … +18) | +18 (-2.6 … +32) |
| Plug-nozzle chamber, cylinder | 0.17 … 0.23 | +13 (+4.0 … +19) | -44 (-49 … -42) | -28 (-35 … -24) | -2.3 (-12 … +5.9) |
| Plug-nozzle chamber, convergent part and throat | 0.17 … 0.23 | +5.8 (-4.2 … +16) | -46 (-53 … -40) | -33 (-41 … -26) | -13 (-24 … -4.5) |
| Plug-nozzle chamber, behind the throat | 0.17 … 0.23 | +17 (-4.5 … +39) | -40 (-48 … -33) | -30 (-40 … -20) | -7.9 (-26 … +6.6) |
<!-- /evidence -->

Each cell gives the difference between computed and measured values in per cent, median and range.

- **Rocket chambers: `two_layer_wall`.** It lies between 24 % below and 38 % above the two chambers in front of and at the throat, and 26 % below to 50 % above behind it. The other two are too low, `mixing_length` by a third to a half.
  A cooled wall designed with them would be too hot.
- **Moderately cooled walls in strongly accelerated flow of small nozzles: `mixing_length`.** Its heat loads for heated air are the best of all, and it is the only one that knows of layers that become laminar.
- **This recommendation is not blind.** The two chambers were declared for the other closures. Both came out too low, and the default was changed afterwards. `two_layer_wall` also follows the theory of Van Driest on
  cold plates, which speaks for it, but a third chamber has not been compared.

For the design of a cooled wall take the true heat flux to be 0.7 to 1.35 times the calculated one ([OPTIMISATION.md](OPTIMISATION.md)).

## Verification

| Test | Result |
|---|---|
| Similar laminar layers: plates, wedge and stagnation flow, cold and hot walls, Mach 0 to 3 | shear and heat flux within 1e-3 |
| Laminar cone in supersonic flow against a plate of a third of the length | within 2e-3 |
| Laminar wall without heat flux | recovery factor `Pr^(1/2)` within 0.5 % |
| Turbulent plate at low speed against the friction law of Karman and Schoenherr | `mixing_length` within 3.5 %; `two_layer` 6 to 10 % low, which a separate program confirms |
| Turbulent plate at Mach 2 to 4 against Van Driest II | `mixing_length` within 8 % |
| Plate at low speed whose wall has 0.2 times the temperature of the gas, against Van Driest II | `two_layer_wall` within 12 %; `two_layer` 15 to 25 % low, `mixing_length` 27 to 38 % low |
| Turbulent wall without heat flux, air | recovery factor 0.91 and 0.94; measured 0.88 to 0.90 |
| Heat into the wall against the enthalpy missing at the exit | within 0.5 % |
| Thrust from the profiles at the exit against pressure and friction on the walls | within 3 % of the loss |

A second program solves the same layers in the coordinates of von Mises, where convection disappears, and lets SciPy choose the steps
([`verification/nozzle_layer`](../verification/nozzle_layer/REPORT.md)). It shares the physical model and nothing of the method.

With 80 cells and stations 0.06 radii apart the heat flux is 0.4 % high; one nozzle takes about two seconds.

## Against measurements

Three comparisons were declared before the calculation, and nothing was fitted. The declared closure was `mixing_length`, in the last chamber also `two_layer`. The others were added
after the results were known. Heated air in a cooled nozzle:

<!-- evidence:layer-overall -->
| Tests | Model | Film coefficient at the plugs, %, median (range) | Median of the distance, % | Heat load, %, median (range) |
|---|---|---|---|---|
| turbulent | Bartz | +46 (-12 … +121) | 46 | +36 (+19 … +75) |
| turbulent | pipe flow | +15 (-36 … +79) | 18 | +9.8 (-4.2 … +29) |
| turbulent | **layer, mixing length** | +16 (-35 … +70) | 21 | +1.5 (-5.1 … +19) |
| turbulent | the same, pressure from the area | +18 (-35 … +99) | 21 | +6.0 (-1.2 … +24) |
| turbulent | layer, two layers | +11 (-35 … +82) | 17 | +8.0 (-11 … +35) |
| turbulent | layer, two layers, units of the wall | +10 (-39 … +106) | 17 | +5.6 (-12 … +44) |
| laminarising | Bartz | +100 (-25 … +418) | 100 | +99 (+70 … +129) |
| laminarising | pipe flow | +46 (-47 … +273) | 46 | +42 (+22 … +61) |
| laminarising | **layer, mixing length** | +24 (-52 … +248) | 32 | +20 (-30 … +54) |
| laminarising | the same, pressure from the area | +30 (-50 … +295) | 35 | +25 (-26 … +61) |
| laminarising | layer, two layers | +47 (-39 … +260) | 47 | +50 (+16 … +90) |
| laminarising | layer, two layers, units of the wall | +52 (-29 … +281) | 52 | +57 (+18 … +110) |
<!-- /evidence -->

- **Cooled nozzle with heated air, JPL, 44 tests:** the declared criteria are met. The heat load of the declared closure is right within 2 % in the median of the turbulent tests, where Bartz's formula gives 36 % too much. At
  single plugs it is up to 19 % low in front of the throat and 19 to 43 % high behind it ([report](../validation/jpl_nozzle_layer/REPORT.md)).
- **Heat-sink chamber with liquid oxygen and hydrogen, NASA, 20 bar:** one of two criteria is met. The declared closure is right at the throat and a third too low in the cylinder ([report](../validation/nasa_heat_sink_layer/REPORT.md)).
- **Water-cooled chamber with liquid oxygen and hydrogen, NASA, 41 bar:** not met. `two_layer` is 31 % and `mixing_length` 43 % too low in the median ([report](../validation/nasa_plug_chamber/REPORT.md)).

## Where it is used

| Question | Where |
|---|---|
| Heat flux and loss of a wall with a known temperature | form **Nozzle → Regenerative cooling → Boundary layer**, `/api/v1/nozzle-layer`, `solve_nozzle_layer` |
| Wall and coolant under this layer | form **Nozzle → Regenerative cooling → Chamber and channels** with *Heat flux of the gas*, `solve_layer_cooling` ([REGENERATIVE_COOLING.md](REGENERATIVE_COOLING.md#heat-flux-of-the-gas-formula-layer-and-their-error)) |
| Channels that hold although the heat flux is uncertain | form **Nozzle → Regenerative cooling → Channel design**, `design_cooling_channels` ([OPTIMISATION.md](OPTIMISATION.md#cooling-channels)) |
| Delivered specific impulse | the loss goes on to the loss budget and the loss chain with **Carry on with** |

![Form Boundary layer: a chamber with oxygen and hydrogen at 70 bar beside its results. The layer costs 7.4 s of specific impulse; its heat load is 9.96 MW, with a range of 7.0 to 13.4 MW from the comparisons with measurements, against 10.4 MW of Bartz's formula. The chart shows both heat fluxes along the wall](media/workbench-boundary-layer.png)

## Limits

- The wall is smooth. There is no transition: the layer is turbulent from a momentum Reynolds number of 60 on.
- The injector is not represented: no wakes, no film cooling, no combustion inside the layer, no turbulence of the outer flow.
- A layer that begins at the first station with a thickness of zero takes a peak of heat there.
- The layer does not act on the outer flow. A warning appears when it fills more than 30 % of the radius.
- `layer_loss` contains neither the divergence of the flow nor its two-dimensionality.
- Above an acceleration parameter of 3e-6 a warning says that the layer may become laminar.

## References

- **NASA-CR-2742-STAN5**: M. E. Crawford and W. M. Kays, *STAN5 - A Program for Numerical Computation of Two-Dimensional Internal and External Boundary Layer Flows*. <https://ntrs.nasa.gov/citations/19770009347>
- **NASA-TM-83207**: J. E. Harris and D. K. Blanchard, *Computer Program for Solving Laminar, Transitional, or Turbulent Compressible Boundary-Layer Equations for Two-Dimensional and Axisymmetric Flow*. <https://ntrs.nasa.gov/citations/19830024829>
- **NASA-TR-R-368-HARRIS-1971**: J. E. Harris, *Numerical Solution of the Equations for Compressible Laminar, Transitional, and Turbulent Boundary Layers and Comparisons With Experimental Data*. <https://ntrs.nasa.gov/citations/19710022688>
- **BACK-MASSIER-GIER-1965**: L. H. Back, P. F. Massier and H. L. Gier, *Convective Heat Transfer in a Convergent-Divergent Nozzle*, JPL TR 32-415. <https://ntrs.nasa.gov/citations/19650010083>
- **NASA-TP-3380-QUENTMEYER-RONCACE-1993**: R. J. Quentmeyer and E. A. Roncace, *Hot-Gas-Side Heat Transfer Characteristics of Subscale, Plug-Nozzle Rocket Calorimeter Chamber*. <https://ntrs.nasa.gov/citations/19940008097>
