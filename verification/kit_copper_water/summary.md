# KIT copper water-rig cross-check

The copper tube has a 16 mm bore, a 1.8 mm wall, and 0.75 mm junction depth. The publication reports water results at the third plane, 60 diameters after heating starts. Copper conductivity is evaluated with the measured relation in thesis Eq. (B.16).

The local film model uses the measured Reynolds and Prandtl numbers. Water property temperature is inferred from Prandtl number at an assumed 150 kPa. The active fluxes follow Tables 2 and 3 (46 and 64 kW/m²). The paper's main text lists 66 kW/m² for the second setting.

| Heating | Runs | Fully developed Nu MAPE | With entry Nu MAPE | Within reported Nu bands, with entry |
| --- | ---: | ---: | ---: | ---: |
| all | 8 | 1.93% | 1.82% | 7/8 |
| top | 8 | 5.39% | 3.58% | 7/8 |

The upper-half profiles have ten digitized interior points per run. The two sector models use the same mean film and nominal heater geometry. The nickel coefficient is used unchanged. The measured-Nu comparison uses the reported mean heat-transfer result as an effective film.

| Reported Re | Uniform film MAE | Nickel mixing MAE | Measured Nu, uniform → mixing MAE | Symmetric model lower bound |
| ---: | ---: | ---: | ---: | ---: |
| 10,161 | 0.038 | 0.017 | 0.043 → 0.019 | 0.013 |
| 20,146 | 0.054 | 0.027 | 0.057 → 0.025 | 0.019 |
| 30,697 | 0.062 | 0.042 | 0.063 → 0.041 | 0.023 |
| 36,829 | 0.064 | 0.050 | 0.063 → 0.051 | 0.024 |

The mean profile error decreases from 0.054 to 0.034. With continuous heater contact it is 0.034. The virtual junction reduction gives 0.032. The mean reflection bound is 0.020.

Profile MAE is in normalized wall temperature units. Reading the marker centers contributes an estimated 0.006–0.007 in those units. The published temperature profiles were reconstructed from embedded junctions. The evidence also compares continuous heater contact and virtual fourth-order reduction of simulated junction temperatures.

## Unequal heater sensitivity

The candidate transfers a common fraction of power from one outer active sector to the other, keeping total power and the nickel mixing coefficient fixed. Each fold estimates that fraction from the heated-side mirror differences in the other three runs. The held-out run and every unheated observation are excluded from fitting.

| Held-out Re | Outer-sector change | Heated MAE, equal → unequal | Unheated MAE, equal → unequal |
| ---: | ---: | ---: | ---: |
| 10,161 | ±8.1% | 0.018 → 0.010 | 0.016 → 0.012 |
| 20,146 | ±8.0% | 0.030 → 0.014 | 0.024 → 0.016 |
| 30,697 | ±7.8% | 0.042 → 0.024 | 0.041 → 0.033 |
| 36,829 | ±7.9% | 0.049 → 0.033 | 0.050 → 0.041 |

The reflection bound follows directly from the measured difference within each mirror pair. The heater sensitivity represents an effective net heat input imbalance. The experiment describes heater inequalities. Identifying their cause requires the sector power, wall contact or raw junction records. These data cover four conditions in the same copper apparatus.

[Tables 2–3 and Figs. 7–8](https://doi.org/10.1016/j.ijheatmasstransfer.2022.122734) · [Copper conductivity, Eq. (B.16)](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=210) · [Numerical evidence](evidence.json)
