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

## Still-air convection

The Churchill–Chu boundary uses the outside diameter and the mean skin
temperature at each axial ring. Nine independent electrical-heating runs
from Mahdi et al. use bare cylinders with diameters of 6.56–11.1 mm.
Against their reported film coefficients, mean absolute error is
1.54 W/(m²·K) for the correlation and 6.76 W/(m²·K) for a constant 5.
Reconstructing the coefficients from the listed electrical power and
radiative loss gives errors of 4.55 and 9.78 W/(m²·K), respectively.
The tabulated convective powers and coefficients disagree by up to 39%
when checked against the stated geometry and temperatures. The experiment
supports a temperature- and diameter-dependent film over these samples.
The numerical error estimates depend on the published reduction and the
samples are smaller than the KIT heater.
[Independent experiment, Appendix A](https://www.tj.kyushu-u.ac.jp/evergreen/contents/EG2023-10_2_content/pdf/p888-896.pdf#page=9)

The two workbook comparisons use the bare drawing, 0.8 emissivity, a
293.15 K room and the same nominal 3.731 kW across both convection models.
The final 60 s outlet drift is below 0.00016 K with a 6 s step over 2400 s.

| Workbook case | Film closure | Film range, W/(m²·K) | Net loss to room | Water outlet error | PM9 mean error |
| --- | --- | ---: | ---: | ---: | ---: |
| Uniform, row 9 | Fixed | 5.00 | 100.3 W | +0.111 K | −0.024 K |
| Uniform, row 9 | Still air | 4.63–4.92 | 98.4 W | +0.115 K | −0.016 K |
| Top, row 60 | Fixed | 5.00 | 247.1 W | +0.013 K | +0.839 K |
| Top, row 60 | Still air | 5.75–6.01 | 265.5 W | −0.081 K | +0.622 K |

In the top-heated case the still-air model reduces the PM9 error by
0.217 K and increases the absolute water outlet error by 0.068 K.
The workbook gives an expanded outlet-temperature uncertainty of 0.041 K
in both rows. The comparison holds the nominal electrical power and the
assumed exterior emittance fixed. Room airflow, installed emissivity,
and exterior temperatures remain unmeasured in the archive. The largest
discrete energy residual is below 0.0000016 J.
[KIT measurements](https://doi.org/10.35097/1421)

Reproduce the comparisons with `python scripts/kit_water_still_air_vv.py`
from the repository root with `src` and the repository root on `PYTHONPATH`.
[Comparison data](still-air.json)
