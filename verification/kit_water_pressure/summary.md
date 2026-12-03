# KIT water pressure verification

The 17 isothermal points were recovered from the vector markers and error bars in KIT thesis Fig. 3.10. Reynolds number is inferred from the Blasius abscissa. Approximately one chart coordinate step is 0.00008 in abscissa and 0.00013 in experimental Darcy factor. The estimates retain that extraction uncertainty. The 185 heated pressure references come from the KIT workbook.

| Momentum law | Isothermal Darcy MAPE | Heated uniform MAPE | Top MAPE | Bottom MAPE | High-Re uniform bias |
| --- | ---: | ---: | ---: | ---: | ---: |
| filonenko | 2.60% | 3.78% | 3.98% | 3.52% | +134.9 Pa |
| blasius | 3.27% | 4.87% | 4.41% | 3.92% | +194.3 Pa |
| colebrook smooth | 3.35% | 3.66% | 3.56% | 3.29% | +120.6 Pa |
| colebrook 1p5 um | 3.43% | 4.10% | 3.86% | 3.59% | +163.2 Pa |

The isothermal checks favor the existing Filonenko law. All 17 Filonenko predictions lie within the plotted intervals. The heated data suggest a modest reduction in error with smooth Colebrook. This test keeps the hydraulic candidates free of coefficients fitted to the archived pressure residuals.

Applying the thesis uniform subtraction to the virtual nickel span accounts only for documented nickel length. Its mean effect for the existing model at high Reynolds number is -2.9 Pa. The physical heated pressure drop and the virtual reduced nickel result are both included in the evidence. A raw tap comparison also requires the actual stainless dimensions and measured pressure differential.

[Data](https://doi.org/10.35097/1421) · [Thesis Fig. 3.10 and §3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136) · [Run-level results](evidence.json)

## Pressure and PM9 after matching the measured outlet

The solver infers net heating of the water from measured inlet and outlet temperatures and measured mass flow. Variable thermodynamic properties and the modeled outlet absolute pressure are used in the total enthalpy balance. Pressure drop and PM9 temperature do not enter the solve. The maximum outlet matching error is 2.61e-08 K.

| Layout | Runs | Inferred water heating / nominal setting | Mean difference from PM9 flux extrapolation | Heated pressure bias, nominal → conditioned | Conditioned PM9 mean-wall MAE |
| --- | ---: | ---: | ---: | ---: | ---: |
| all | 59 | 96.51% | 1.29 W | +44.5 → +46.9 Pa | 0.474 K |
| top | 68 | 97.30% | 108.47 W | +35.0 → +35.7 Pa | 0.258 K |
| bottom | 58 | 95.75% | 245.83 W | +43.0 → +44.7 Pa | 0.231 K |
| uniform_high_re | 17 | 97.19% | 2.47 W | +134.9 → +138.8 Pa | 0.160 K |

At high uniform flow, the physical heated-span pressure matches its published band in 0/17 nominal-measurement cases. The 27 sampled combinations of inlet temperature, outlet temperature and flow hit the band in 8/17 cases for the heated span and 7/17 for the nickel-only reduction. Solving within the measurement bands verifies pressure-compatible inputs in 16/17 and 17/17 cases, respectively. Each hit has a recorded model run. The search allows each run's inputs to move independently and supplies no shared calibration or joint coverage probability.

At fixed flow, the largest sampled heated pressure shift from the two temperature bands is 3.91 Pa. The steady model already uses the wall-to-bulk viscosity dependence for water friction. On the nominal converged fields it changes mean high-flow friction by -111.6 Pa relative to the bulk-only law. The accounting holds the thermal fields and density fixed. [Petukhov, Eqs. (57)–(58)](https://doi.org/10.1016/S0065-2717(08)70153-9)

The inferred net power range contains the nominal setting in 17/17 cases.

The temperature match is imposed by the energy balance. PM9 reference temperatures were reduced using an experimental heat-balance estimate, so that check shares information with the imposed outlet temperature. The worksheet comparison multiplies the local circumferential mean PM9 heat flux by the whole heated area. Sampled bands describe sensitivity. The difference between inferred water heating and nominal heater setting also includes uncertainty in actual electrical power. [Thesis §3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136)
