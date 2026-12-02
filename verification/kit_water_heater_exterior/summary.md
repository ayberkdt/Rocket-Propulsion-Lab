# KIT heater exterior heat loss

Upper-half workbook case 60 uses the same nominal electrical input, assuming the published setpoint is delivered to the aluminum, and the same inlet and flow across all trials. The 20 °C room, emissivities and jacket are controlled scenarios. The fixed film coefficient of 5 W/(m²·K) represents the order of magnitude for free convection around a horizontal body of the drawn size in still air. It stays fixed here to isolate the exterior changes.

The assumed jacket is 20 mm thick with a thermal conductivity of 0.04 W/(m·K). The archive provides no installed jacket properties, surface emissivity or synchronized exterior heat-loss records.

| Exterior | Final exterior loss | Outlet error | Excess outlet enthalpy rate | PM9 error | Probe to piece mean |
| --- | ---: | ---: | ---: | ---: | ---: |
| Adiabatic | 0.0 W | +1.272 K | +248.6 W | +3.341 K | 2.616 K |
| Bare, low emittance | 130.0 W | +0.608 K | +118.8 W | +1.902 K | 2.497 K |
| Bare, high emittance | 229.0 W | +0.102 K | +19.9 W | +0.792 K | 2.407 K |
| Insulated, high emittance | 44.5 W | +1.045 K | +204.1 W | +2.850 K | 2.576 K |
| Adiabatic, radial resistance | 0.0 W | +1.267 K | +247.5 W | +3.329 K | 2.570 K |
| Bare, high emittance, radial resistance | 246.8 W | +0.007 K | +1.4 W | +0.592 K | 2.349 K |

The quasi-steady radial calculation gives a maximum source-to-inner-aluminum-face temperature difference of 7.10 K for the adiabatic run and 6.79 K for the bare, high-emittance run. For that bare surface, aluminum radial resistance changes the outlet by -0.094 K at the same nominal power.

The model uses 4 axial cells per heater piece. The virtual thermocouples use the drawn B–B and E–E bore stations with an upstream datum for piece 1 and a downstream datum for piece 2 as an example installation. The archive provides no heater-bore readings for this run.

The largest PM9 drift in the final 30 s is 0.0037 K. The largest absolute energy residual is 7.55e-07 J.

[Heater drawing](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=250) · [Churchill and Chu](https://doi.org/10.1016/0017-9310(75)90222-7) · [KIT workbook](https://doi.org/10.35097/1421) · [Trial data](evidence.json)
