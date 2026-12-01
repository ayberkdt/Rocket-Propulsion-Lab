# KIT water axial Nusselt verification

The nickel water curves in the upper panel of Fig. 4.4 supply 24 measured points at eight axial planes and three nominal Reynolds numbers, with full circumferential heating at 46 kW/m². The authors excluded PM6 and PM8 after observing physically implausible temperatures attributed to thermocouple soldering. The common 17 °C series aligns with the 20,000 series across both figure panels.

Each curve uses the nearest archived Reynolds number at 17 °C and 46 kW/m² as an input proxy. The source figure gives nominal conditions and provides no workbook row identifiers. Measured outlet temperatures condition the net heat input. The Nusselt denominator uses the thesis's fully developed relation with local bulk and wall fluid properties from each model. The fully developed comparator uses the same axial water solver with entry development disabled and the same net heat input.

| Group | Fully developed MAE | Current KIT MAE | Current KIT bias | Current KIT inside plotted intervals |
| --- | ---: | ---: | ---: | ---: |
| all | 0.0565 | 0.0349 | -0.0030 | 13 |
| x_over_d_below_10 | 0.1545 | 0.0563 | -0.0563 | 1 |
| x_over_d_at_least_10 | 0.0238 | 0.0278 | +0.0147 | 12 |

These errors are in normalized Nusselt units. The comparisons test axial shape at the published planes. Raw junction values, continuous axial gradients, and transient profiles are unavailable from this figure. The two first valid planes are the only observations inside ten bore diameters. The measurements share the KIT rig and may overlap existing workbook runs at PM9.

Source: [KIT thesis, Fig. 4.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=89).
