# Variable-property wall transport verification

## NIST off-grid checks

The comparison uses 86 states outside the tabulated grid.

| Fluid | Density max error | Enthalpy | Heat capacity | Viscosity | Conductivity | Sound speed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| water | 0.0007% | 0.0030% | 0.0018% | 0.0271% | 0.0036% | 0.0035% |
| nitrogen | 0.1429% | 0.0012% | 0.0131% | 0.0179% | 0.0420% | 0.0061% |
| argon | 0.2504% | 0.0042% | 0.0330% | 0.0192% | 0.0277% | 0.0049% |
| carbon dioxide | 0.4110% | 0.0137% | 0.2238% | 0.0156% | 0.0803% | 0.0222% |
| ethane | 0.8246% | 0.0451% | 0.5348% | 0.0873% | 0.2134% | 0.0822% |

## Published viscometer observations

| Fluid and source | Observations | Maximum relative error | Inside reported uncertainty |
| --- | ---: | ---: | ---: |
| carbon dioxide [schaefer-2015](https://doi.org/10.1016/j.jct.2015.04.015) | 43 | 0.275% | 35/43 |
| argon [wang-2010](https://doi.org/10.1021/je900279z) | 9 | 0.621% | 9/9 |
| water [hoffert-2025](https://doi.org/10.1186/s40517-025-00339-4) | 4 | 0.343% | Unpublished |

## KIT heated-water tube

The tube model uses measured flow and inlet temperature, nominal heat flux and the published geometry. The workbook does not supply absolute inlet pressure for each run. The replay uses 150 kPa and repeats the same conditions at 500 kPa to show sensitivity.

| Observation | Mean absolute error | Mean signed error | Inside measurement uncertainty |
| --- | ---: | ---: | ---: |
| Outlet bulk temperature | 0.328 K | 0.328 K | 2/59 |
| PM9 mean inner-wall temperature | 0.809 K | 0.791 K | Unpublished |
| Pressure drop | 46.875 Pa | 41.596 Pa | 26/59 |

Pressure mean absolute relative error is 3.74%.
The maximum pressure change from 48 to 96 cells is 0.00035199 Pa. Raising inlet pressure from 150 to 500 kPa changes the predicted pressure drop by at most 0.806 Pa and PM9 temperature by at most 0.00165 K.
The maximum absolute energy residual is 1.83e-10 W and the maximum axial momentum residual is 5.12e-07 Pa.

[Verification method](../../docs/WALL_TRANSPORT.md) · [Run-level evidence](evidence.json) · [KIT dataset](https://doi.org/10.35097/1421)
