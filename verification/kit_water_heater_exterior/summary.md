# KIT heater exterior heat loss

Upper-half workbook case 60 uses the same nominal electrical input, assuming the published setpoint is delivered to the aluminum, and the same inlet and flow across all trials. The 20 °C room, emissivities and jacket are controlled scenarios. The fixed film coefficient of 5 W/(m²·K) represents the order of magnitude for free convection around a horizontal body of the drawn size in still air. It stays fixed here to isolate the exterior changes.

The assumed jacket is 20 mm thick with a thermal conductivity of 0.04 W/(m·K). The archive provides no installed jacket properties, surface emissivity or synchronized exterior heat-loss records.

| Exterior | Final exterior loss | Outlet error | Excess outlet enthalpy rate | PM9 error |
| --- | ---: | ---: | ---: | ---: |
| Adiabatic | 0.0 W | +1.272 K | +248.6 W | +3.379 K |
| Bare, low emittance | 130.0 W | +0.608 K | +118.8 W | +1.942 K |
| Bare, high emittance | 229.0 W | +0.102 K | +19.9 W | +0.833 K |
| Insulated, high emittance | 44.5 W | +1.045 K | +204.1 W | +2.889 K |

The largest PM9 drift in the final 30 s is 0.0022 K. The largest absolute energy residual is 7.85e-07 J.

[Heater drawing](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=250) · [Churchill and Chu](https://doi.org/10.1016/0017-9310(75)90222-7) · [KIT workbook](https://doi.org/10.35097/1421) · [Trial data](evidence.json)
