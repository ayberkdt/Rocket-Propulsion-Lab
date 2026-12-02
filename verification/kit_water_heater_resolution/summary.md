# KIT axial aluminum heater mesh

Each trial applies the published nominal flux to the three top sectors of workbook row 60. The aluminum bodies begin at the inlet temperature. Power density, bulk flow, nickel mesh and contact resistance stay fixed across the heater meshes. External losses and direct transfer across the machined-piece joint are zero in this comparison.

Resolved cases use 172 W/(m·K) for the room-temperature T6 alloy reference and compute the axial conductive cross section from the grooved drawing.

| Cells per piece | Largest range of cell means | Largest difference at 25% and 75% | PM9 mean | PM9 error | Outlet error |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.000 K | 0.000 K | 344.694 K | +3.254 K | +1.272 K |
| 2 | 4.085 K | 4.085 K | 344.816 K | +3.377 K | +1.272 K |
| 4 | 6.675 K | 4.159 K | 344.728 K | +3.289 K | +1.272 K |
| 8 | 8.586 K | 3.872 K | 344.721 K | +3.281 K | +1.272 K |

From 4 to 8 cells the PM9 mean changes by -0.007 K. The largest absolute PM9 drift over the final 30 s is 0.0022 K. The largest absolute energy residual is 2.82e-06 J.

[KIT drawing, Fig. E.7](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=250) · [Hydro EN AW-6082 data](https://www.hydro.com/globalassets/08-about-hydro/hydro-worldwide/austria/nenzing/alloy-data-sheets/hydro-en-aw-6082.pdf#page=2) · [KIT workbook](https://doi.org/10.35097/1421) · [Trial results](evidence.json)
