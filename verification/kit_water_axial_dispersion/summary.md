# KIT axial water heat dispersion

Each interior water face exchanges specific enthalpy through a symmetric conductance proportional to the fixed water mass per metre and thermal diffusivity. The exchange is part of the implicit bulk energy solve. The inlet and outlet have zero dispersive flux.

The closed one metre diffusion test starts from a cosine field, uses 0.02 m²/s diffusivity and compares finite-volume averages at 0.5 s with the analytic insulated-end solution.

| Cells | Time step | Maximum temperature error | Maximum energy residual |
| ---: | ---: | ---: | ---: |
| 24 | 0.05 s | 0.00282 K | 1.09e-10 J |
| 48 | 0.0125 s | 0.00071 K | 4.14e-10 J |
| 96 | 0.003125 s | 0.00018 K | 1.46e-09 J |

The KIT 5 K inlet step at 0.12 kg/s compares zero dispersion, a constant 0.00290 m²/s and the Taylor tracer scale updated from the bulk state. The residence time is 4.27 s. The dimensionless residence is 8.4, compared with the reported development order of 184. The Taylor run is a short-rig sensitivity case.

The base grid uses 24 nominal axial cells, four radial cells and a 0.125 s maximum step. The fine grid uses 64 axial cells, eight radial cells and a 0.0625 s maximum step. Rise times use the 10–90% thresholds of each resolution's zero-dispersion outlet trace.

| Resolution | Zero-diffusion rise | Constant-diffusivity rise | Taylor rise |
| --- | ---: | ---: | ---: |
| base | 4.910 s | 5.086 s | 5.085 s |
| fine | 4.879 s | 5.066 s | 5.064 s |

The independent Liège comparison uses 64 cells, a maximum 2 s step and all 2,471 measured outlet temperatures. The same implicit thermal kernel applies Taylor dispersion in the shared water solve. The added diffusivity uses the original Taylor coefficient with no fit.

| Experiment | Advected-face RMSE, zero | Advected-face RMSE, Taylor |
| --- | ---: | ---: |
| A | 0.458 K | 0.450 K |
| B | 0.529 K | 0.527 K |
| C | 0.441 K | 0.445 K |
| D | 0.110 K | 0.110 K |

The KIT model defaults to zero added axial diffusivity. The constant-coefficient setting accepts independent thermal dispersion measurements. The Taylor scale characterizes the sensitivity of transient fronts to an asymptotic tracer closure.

[Taylor's tracer study](https://doi.org/10.1098/rspa.1954.0130) · [Measured development time](https://doi.org/10.1017/S0022112077001682) · [Liège water tests](https://orbi.uliege.be/handle/2268/222961) · [Recorded metrics](evidence.json)
