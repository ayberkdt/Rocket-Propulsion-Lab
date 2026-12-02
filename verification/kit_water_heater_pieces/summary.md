# KIT axial heater power allocation

The model represents each sector with two 755 mm aluminum bodies using Fig. E.7. The apparatus description specifies sector-level power control. The published workbook supplies nominal sector settings. The axial allocations below are controlled sensitivity trials with those model bodies.

Each trial holds the combined power at the value inferred from the recorded water outlet. The model applies it electrically with zero exterior loss and a uniform water-side film around the circumference. The heater bodies exchange heat through the nickel and water. The same prescribed contact resistance of 3.2258×10⁻⁵ m²·K/W applies in every trial.

| Workbook run | Upstream power share | Outlet error | PM4 inner mean | PM9 mean error |
| --- | ---: | ---: | ---: | ---: |
| top 60 | 40% | -0.006 K | 329.264 K | +6.040 K |
| top 60 | 50% | -0.006 K | 336.213 K | +0.717 K |
| top 60 | 60% | -0.006 K | 342.909 K | -4.567 K |
| bottom 28 | 40% | -0.002 K | 311.877 K | +2.280 K |
| bottom 28 | 50% | -0.002 K | 315.159 K | -0.324 K |
| bottom 28 | 60% | -0.002 K | 318.376 K | -2.927 K |

At 1800 s the maximum PM9 drift over the last 30 s is 0.0028 K. The largest final difference between electrical input and nickel contact power is 1.215 W. The largest energy residual is 6.10e-06 J. The equal two-piece allocation and six-sector input differ by at most 0.00e+00 K at the outlet across the saved traces.

The outlet constrains total delivered heat. PM9 is in the downstream half and is sensitive to where the heat enters. Axial power measurements are needed to identify the installed allocation.

[Heater drawing, Fig. E.7](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=250) · [KIT water workbook](https://doi.org/10.35097/1421) · [Trial metrics](evidence.json)
