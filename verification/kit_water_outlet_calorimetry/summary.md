# KIT outlet calorimetry

The steady KIT solver infers a common multiplier for the nominal six-sector allocation. It holds the nominal angular calibration, solves the coupled thermal and pressure states, and matches the supplied nickel outlet temperature. Pressure and wall readings are excluded from the inference. The calibrated heat is effective power at the nickel boundary.

All 185 published water runs use their measured inlet state and flow. The archived outlet comes from the post-mixer station. The comparison assumes it equals the nickel outlet and uses 150 kPa inlet pressure, adiabatic ends, and no prescribed ambient loss. The archived PM9 inner-wall reduction shares the water calorimetry.

| Heater layout | Runs | PM9 mean MAE | Average PM9 shape RMSE | Heated pressure MAE |
| --- | ---: | ---: | ---: | ---: |
| all | 59 | 0.504 → 0.474 K | 0.756 → 0.741 K | 48.9 → 50.6 Pa |
| top | 68 | 0.414 → 0.258 K | 0.544 → 0.480 K | 38.0 → 38.2 Pa |
| bottom | 58 | 0.283 → 0.231 K | 0.778 → 0.794 K | 47.4 → 48.3 Pa |

The largest outlet fit residual is 1.84e-06 K. Each inversion uses at most 3 forward marches, including the passive baseline. The outlet residual is the inversion convergence metric.

The largest nominal PM9 error is in the all worksheet row 16. Its effective heater power is 5003.4 W at the recorded conditions, compared with a 5272.7 W nominal setting. Sweeping the eight corners of the published inlet temperature, outlet temperature and flow bands gives 4545.7–5463.9 W. Those corners allow simultaneous extremes of all three inputs. The interval reflects sensitivity to those measurements.

## Predicting a withheld inlet group

The median gain from the other nominal inlet groups is applied in one forward solve per withheld run. Only the withheld inlet temperature, flow and nominal heater settings drive those solves. The groups share the same installed apparatus.

| Withheld inlet group | Runs | Applied gain | Outlet MAE | PM9 mean MAE |
| --- | ---: | ---: | ---: | ---: |
| 17 °C | 83 | 0.9575 | 0.204 → 0.067 K | 0.458 → 0.415 K |
| 25 °C | 102 | 0.9703 | 0.249 → 0.097 K | 0.356 → 0.212 K |

[KIT sensor layout and water calorimetry, §3.1 and §3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136) · [Published water workbook](https://doi.org/10.35097/1421) · [Run-level metrics](evidence.json)
