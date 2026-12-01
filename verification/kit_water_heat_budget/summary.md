# KIT water heat boundary with grouped holdouts

The 185 runs provide measured fluid temperatures, flow and nominal heater settings. The target for fitting is the water enthalpy increase reconstructed from the measured inlet and outlet states. The inlet pressure is assumed to be 150 kPa and outlet pressure is taken from the nominal solve. The heat-rate fit weights residuals by inverse water heat-capacity rate, so its objective approximates outlet temperature error.

The gain model multiplies the nominal input by a common factor. The second model also lets heat pass through the solver's distributed exterior boundary with a nonnegative coefficient. A 1 W/(m²·K) probe at nominal power estimates its local sensitivity. Each held-out case is evaluated with a fresh nonlinear solve and uses no measured outlet, pressure or PM9 temperature as an input.

| Held-out factor | Outlet MAE (K) | PM9 mean-wall MAE (K) | Heated pressure MAE (Pa) |
| --- | --- | --- | --- |
| nominal inlet c | 0.229 → 0.075 → 0.047 | 0.402 → 0.385 → 0.330 | 44.4 → 46.1 → 45.6 |
| nominal flux w m2 | 0.229 → 0.063 → 0.046 | 0.402 → 0.397 → 0.350 | 44.4 → 46.1 → 45.5 |
| layout | 0.229 → 0.061 → 0.048 | 0.402 → 0.397 → 0.325 | 44.4 → 46.1 → 45.4 |

Triplets are nominal input, fitted gain, then fitted gain and exterior loss.

| Held-out heater layout | Runs | Outlet MAE (K) | PM9 mean-wall MAE (K) | Estimated loss coefficient (W/(m²·K)) |
| --- | ---: | --- | --- | ---: |
| all | 59 | 0.328 → 0.070 → 0.064 | 0.504 → 0.634 → 0.440 | 37.01 |
| bottom | 58 | 0.187 → 0.035 → 0.026 | 0.283 → 0.240 → 0.232 | 30.02 |
| top | 68 | 0.178 → 0.076 → 0.052 | 0.414 → 0.324 → 0.306 | 23.69 |

In the 17 uniform runs at reported Re ≥ 30,000, the heated pressure bias after splitting by nominal heat flux is 134.9 → 141.0 → 138.8 Pa.

| Assumed ambient temperature | All-data fitted gain | All-data fitted loss coefficient (W/(m²·K)) |
| ---: | ---: | ---: |
| 15 °C | 0.9753 | 23.86 |
| 20 °C | 0.9757 | 28.18 |
| 25 °C | 0.9746 | 31.72 |

The effective gain and exterior coefficient can absorb differences in the nominal electrical setting, insulation and boundary temperatures. Actual electrical input and ambient temperatures are unavailable for these runs. PM9 remains a useful comparison but its experimental reduction shares the calorimetry. All folds share the same apparatus.

[Published water dataset](https://doi.org/10.35097/1421) · [Thesis §3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136) · [Run-level evidence](evidence.json)
