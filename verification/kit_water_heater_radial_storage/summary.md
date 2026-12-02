# KIT radial heater storage during a short power pulse

The calculation applies eight seconds of nominal top-sector electrical power using the water flow and inlet temperature of KIT workbook case 60. All components start at the inlet temperature with adiabatic exteriors. This is a controlled pulse for comparing the models. The archive provides steady run summaries.

| Time | Quasi-steady contact power | Two-layer contact power | Two-layer inner-to-source temperature difference |
| ---: | ---: | ---: | ---: |
| 0.5 s | 42.8 W | 17.6 W | 1.047 K |
| 1 s | 65.7 W | 41.1 W | 1.592 K |
| 2 s | 89.8 W | 75.8 W | 2.025 K |
| 4 s | 118.4 W | 112.6 W | 2.178 K |
| 8 s | 166.2 W | 162.8 W | 2.200 K |
| 8.5 s | 129.2 W | 151.1 W | 1.154 K |
| 10 s | 99.3 W | 110.5 W | 0.180 K |
| 16 s | 90.2 W | 92.2 W | 0.018 K |
| 32 s | 85.6 W | 87.3 W | 0.015 K |

At matched observation times, halving the maximum step from 0.25 s to 0.125 s changes contact power by at most 1.6 W. Halving to 0.0625 s changes it by at most 0.8 W. The largest absolute energy residual is 1.64e-07 J.

[KIT heater drawing](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=250) · [EN AW-6082 material data](https://www.hydro.com/globalassets/08-about-hydro/hydro-worldwide/austria/nenzing/alloy-data-sheets/hydro-en-aw-6082.pdf#page=2) · [KIT water workbook](https://doi.org/10.35097/1421) · [Full trial data](evidence.json)
