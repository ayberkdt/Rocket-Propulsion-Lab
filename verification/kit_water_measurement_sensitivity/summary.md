# KIT sensitivity to electrical power, pad resistance and exterior heat exchange

Nominal upper-half row 60 and lower-half row 28 supply the inlet and water flow. The reference uses the published nominal power, a uniform pad resistance of 3.2258×10⁻⁵ m²·K/W, and trial air-side conditions of 5 W/(m²·K) and emissivity 0.5. The exterior column scales both air-side coefficients together. The calculation uses no parameter estimation from the measured temperatures.

The first set uses the water outlet, the mean inner nickel temperature at PM9 and its first azimuthal mode projected toward the hot crown. The expanded set adds four virtual B–B and E–E temperatures in one heated sector of each run. Those channels use the existing source-layer observation. Treating electrical power as independently metered removes that input from the matrix.

| Signals across both runs | Parameters | Singular values (K per log parameter) | Weakest mode, RMS per signal at Δlog 0.1 |
| --- | ---: | --- | ---: |
| Outlet and PM9 | 3 | 52, 0.679, 0.00587 | 0.00024 K |
| Outlet, PM9 and heater bores | 3 | 158, 2.3, 0.729 | 0.0195 K |
| Outlet and PM9 with metered power | 2 | 2.61, 0.0266 | 0.00109 K |
| Outlet, PM9 and heater bores with metered power | 2 | 9.33, 1.94 | 0.0518 K |

A 0.1 log change in pad resistance gives at most 0.0071 K in an outlet or PM9 signal and 0.298 K in a modeled heater probe. This is the local linear response at the trial conditions.

This comparison gives each signal equal weight and holds the physical model and the central input conditions fixed. Measurement covariance, installation properties and the true heater probe responses are needed to estimate real parameter uncertainty.

The largest steady-window drift over 30 s is 0.0002 K. The largest energy residual is 1.63e-06 J. The JSON includes both perturbation sizes, each input-to-signal derivative and the weakest parameter combinations.

[KIT heater drawing](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=250) · [Water workbook](https://doi.org/10.35097/1421) · [Trial data and matrices](evidence.json)
