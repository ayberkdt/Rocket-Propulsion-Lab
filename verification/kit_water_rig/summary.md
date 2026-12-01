# KIT drawn water rig verification

Nominal heater flux drives each selected heater sector. The inlet absolute pressure is assumed to be 150 kPa and the ambient loss coefficient is set to zero for the published replay. The workbook does not provide measured power or the raw tap-to-tap differential for each run.

| Layout | Runs | Outlet mean absolute error | PM9 mean-wall MAE | PM9 angular MAE (axisymmetric → rig model) | Pressure MAPE |
| --- | ---: | ---: | ---: | ---: | ---: |
| all | 59 | 0.328 K | 0.504 K | 0.690 → 0.856 K | 3.79% |
| top | 68 | 0.178 K | 0.414 K | 4.403 → 0.574 K | 3.98% |
| bottom | 58 | 0.187 K | 0.283 K | 4.175 → 0.716 K | 3.53% |

| Layout | Continuous contact, uniform film | Six seams, uniform film | Rig model | Virtual junctions reduced by Appendix B.4 | Mean absolute reduction shift |
| --- | ---: | ---: | ---: | ---: | ---: |
| all | 0.690 K | 0.856 K | 0.856 K | 0.620 K | 0.588 K |
| top | 1.294 K | 1.434 K | 0.574 K | 0.550 K | 0.190 K |
| bottom | 1.029 K | 1.187 K | 0.716 K | 0.733 K | 0.184 K |

The production half-heating mixing ratio is 0.38. The best grid ratio fitted to all 126 half-heated runs is 0.38. Each hold-out test below refits the ratio using only the other groups from the same apparatus.

| Held-out factor | Groups improved | Baseline MAE | Held-out MAE |
| --- | ---: | ---: | ---: |
| nominal inlet c | 2/2 | 1.321 K | 0.643 K |
| design reynolds | 13/13 | 1.321 K | 0.656 K |
| heater flux w m2 | 3/3 | 1.321 K | 0.645 K |
| layout | 2/2 | 1.321 K | 0.663 K |

For 17 uniform runs with published Reynolds number at least 30,000, the heated pressure bias is 135.0 Pa. The unheated nickel sections contribute 1815.0 Pa on average in the same runs.

Using the published mass-flow uncertainty as an input perturbation produces an average pressure half-range of 161.0 Pa. The reference falls in that input-perturbation interval for 15/17 high-flow runs. This is a sensitivity check on one input. Applying the worksheet PM9 heat flux along the heated span changes their pressure bias to 138.8 Pa.

At the heated crown, the median absolute difference in measured normalized temperature for 58 nominally paired top/bottom cases is 0.039. The median reduced local-to-mean film ratio is 1.09 for upper heating and 1.12 for lower heating. The fluid-side model uses the mean film plus calibrated angular diffusion for half heating.

Using the maximum of the twelve sampled normalized temperatures on each side, the top-to-bottom ratio exceeds the thesis screening threshold of 1.03 in 6/58 measured pairs and 0/58 modeled pairs. The strongest pair has mean Reynolds number 4,688 and ratios 1.215 measured and 1.0005 modeled. The angular diffusion closure has no directional buoyancy term. The thesis also reports a systematic thermocouple offset at high flow. [Thesis §4.2.1, Fig. 4.15](https://publikationen.bibliothek.kit.edu/1000171445/153051136)

In six low/high-flow cases, doubling axial cells and angular harmonics changed PM9 angular temperature by at most 4.052e-07 K and heated pressure drop by at most 0.1279 Pa.

The virtual observation applies Appendix B.4 to the simulated embedded junction readings, with a fifth-order Fourier expansion and the published reconstruction boundary. It uses the same nominal total power as the forward solve. Raw junction readings remain unavailable.

[Rig geometry and methods](../../docs/KIT_WATER_RIG.md) · [Run-level evidence](evidence.json) · [KIT data](https://doi.org/10.35097/1421)

## Directional buoyancy sensitivity

The selectable closure uses the published regime boundary and a fitted gain of 8. Across the 19 pairs below mean Re 10,000, the ratio MAE changes from 0.0332 to 0.0191. It changes from 0.0464 to 0.0418 across all pairs. The largest measured ratio is 1.215. The baseline predicts 1.0005 and the candidate predicts 1.082. The candidate detects 4/6 measured threshold exceedances and adds 0 false exceedances.

Doubling axial cells and angular harmonics in the most supercritical PM9 case changes the sampled PM9 temperatures by at most 3.257e-07 K.

Each fold refits the directional gain on the remaining low-flow pairs. The pre-existing 0.38 coefficient remains fixed in both predictions and was calibrated with this apparatus.

| Held-out factor | Baseline ratio MAE | Held-out ratio MAE |
| --- | ---: | ---: |
| design reynolds | 0.0332 | 0.0225 |
| nominal inlet c | 0.0332 | 0.0200 |
| heater flux w m2 | 0.0332 | 0.0196 |

## Published input ranges and joint output agreement

Nine combinations vary measured mass flow and inlet temperature by −1, 0 or +1 times their published expanded uncertainty, with the nominal heat input fixed. A local affine intersection can propose a shared input pair when no grid point meets both bands. A joint match is counted only when the nonlinear solver confirms the same pair against both published output bands.

| Layout | Runs | Outlet in band, nominal → range overlaps | Pressure in band, nominal → range overlaps | Both ranges overlap separately | Confirmed joint matches |
| --- | ---: | ---: | ---: | ---: | ---: |
| all | 59 | 1 → 57 | 25 → 59 | 57 | 4 |
| top | 68 | 26 → 68 | 39 → 68 | 68 | 38 |
| bottom | 58 | 2 → 58 | 29 → 57 | 57 | 13 |
| Uniform, Re ≥ 30,000 | 17 | 1 → 17 | 0 → 17 | 17 | 0 |
| Total | 185 | 29 → 183 | 93 → 184 | 182 | 55 |

The sampled ranges and confirmed matches are deterministic sensitivity results. Input and output covariances for these records are unavailable, so these counts have no joint coverage probability. A failed search leaves open agreement between tested points. [JCGM 100:2008, §5.2](https://doi.org/10.59161/JCGM100-2008E)

| Layout | Nominal PM9 mean-wall MAE | Mean distance to tested PM9 range | Worksheet PM9 flux applied along tube MAE |
| --- | ---: | ---: | ---: |
| all | 0.504 K | 0.022 K | 0.474 K |
| top | 0.414 K | 0.031 K | 0.415 K |
| bottom | 0.283 K | 0.007 K | 0.815 K |

The workbook gives no expanded band for the absolute PM9 mean-wall temperature. The final column extends the worksheet's local circumferential mean PM9 heat flux over the heating length. The pressure report separately infers total water heating directly from measured inlet and outlet states. [Outlet-conditioned pressure and PM9](../kit_water_pressure/summary.md#pressure-and-pm9-after-matching-the-measured-outlet)
