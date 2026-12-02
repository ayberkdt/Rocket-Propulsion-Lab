# KIT outlet observation and transport

The face observation samples the departing characteristic of the same piecewise-linear final-half-step remap used for advection. Across either half-step, the exiting mass intervals can also feed the post-mixer plug delay. Their mass-weighted parcel integrals equal the remap export.

The passive checks use the KIT bore and drawn axial mesh at 0.12 kg/s with constant density and an isolated scalar. The imposed 5 K step or 1 s ramp travels by the analytic fluid-inventory delay. A crossing difference is measured relative to the exact midpoint. The exact 10–90% widths are 0 s and 0.8 s.

| Input | Axial cells | Observation | RMSE | Midpoint error | 10–90% width |
| --- | ---: | --- | ---: | ---: | ---: |
| step | 24 | cell_average | 0.366 K | -0.041 s | 0.613 s |
| step | 24 | advected_face | 0.332 K | +0.022 s | 0.600 s |
| step | 64 | cell_average | 0.240 K | -0.017 s | 0.283 s |
| step | 64 | advected_face | 0.225 K | +0.014 s | 0.283 s |
| ramp | 24 | cell_average | 0.065 K | -0.039 s | 0.869 s |
| ramp | 24 | advected_face | 0.059 K | +0.024 s | 0.859 s |
| ramp | 64 | cell_average | 0.026 K | -0.016 s | 0.793 s |
| ramp | 64 | advected_face | 0.026 K | +0.016 s | 0.792 s |

The coupled inlet step includes the drawn nickel wall and its thermal exchange, with heaters off. All saved frame quantities outside outlet temperature agree exactly between observation modes.

| Change from 24 × 4 cells, 0.125 s | Last cell | Advected face |
| --- | ---: | ---: |
| Time step to 0.0625 s | 0.102 K | 0.143 K |
| Sixty-four by eight cells | 0.440 K | 0.608 K |
| Both refinements | 0.426 K | 0.516 K |

The passive tests quantify front spreading from the remap. The coupled comparison also includes wall heat exchange and split time integration. Choosing the face observable affects the sample and the mixer stream. The cell-average model remains the default.

## Measured outlets in the Liège steel pipe

The shared transport kernel compares all archived outlet samples across four independent water tests. Each observation uses the same 64-cell solution with a 2 s maximum step, no added dispersion or sensor filter, and the original measured inlet temperatures and flows. The one-sided face uses the previous verification script's spatial extrapolation. The advected face samples the outgoing remap parcel.

| Experiment | Measured points | Last-cell RMSE | One-sided face RMSE | Advected face RMSE |
| --- | ---: | ---: | ---: | ---: |
| A | 179 | 0.337 K | 0.501 K | 0.458 K |
| B | 116 | 0.587 K | 0.531 K | 0.529 K |
| C | 138 | 0.567 K | 0.485 K | 0.441 K |
| D | 2038 | 0.107 K | 0.114 K | 0.110 K |

[Finite-volume reconstruction and advection](https://www.clawpack.org/fvmhp_materials/) · [Liège experiment](https://doi.org/10.1016/j.enconman.2017.08.072) · [Run histories](evidence.json)
