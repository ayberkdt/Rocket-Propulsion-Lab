# Measured water-pipe flow ramp

Figure 1 supplies 29 digitized outer-wall temperatures at 2.25 m from the start of the 3 m heated test section. The finite-volume calculation uses an insulated 48.34 mm bore with a 1.29 mm steel wall. Electric power of 1.33 kW/m is generated throughout the wall. Each calculation starts at its own converged steady state.

The printed mass-flow statement gives a common factor of 10³ with kg/s units. The implied velocities and steady temperature rise are inconsistent with this water test. The interpretation of 0.278 to 2.22 kg/s uses the printed mantissas directly. These flows are assumptions, with a ±10% diagnostic sensitivity and no identified calibration tolerance. The stainless grade is represented by a 304 property set at room temperature. The insulation is treated as adiabatic and the experimental thermocouple response is unavailable.

The digitized wall first cools by 1 K at 2.73 s. Thermal advection always uses the actual imposed flow. The diagnostic delay and relaxation apply to the Reynolds number entering the convection film only. Their scales are fixed before comparison at 0.25 and 1.0 times the initial core turbulence propagation scale of 3.42 s. The 0.25 fraction is a sensitivity choice. Neither scale is a measured thermal-film constant.

| Film closure | Time scale | Absolute RMSE | Cooling RMSE | Cooling RMSE to 5 s | Time to 1 K cooling |
| --- | ---: | ---: | ---: | ---: | ---: |
| instantaneous | 0.00 s | 1.612 K | 1.630 K | 2.335 K | 1.11 s |
| near wall relaxation | 0.86 s | 0.952 K | 0.971 K | 1.280 K | 1.66 s |
| near wall delay | 0.86 s | 0.835 K | 0.855 K | 1.043 K | 1.94 s |
| core relaxation | 3.42 s | 0.575 K | 0.569 K | 0.641 K | 2.37 s |

Cooling RMSE compares the drop from each trace's initial value.

| Flow scale | Instantaneous absolute RMSE | Near-wall relaxation absolute RMSE | Core relaxation absolute RMSE |
| ---: | ---: | ---: | ---: |
| 90% | 1.038 K | 0.523 K | 1.399 K |
| 100% | 1.612 K | 0.952 K | 0.575 K |
| 110% | 2.175 K | 1.601 K | 0.779 K |

Joint refinement to 80 nominal axial cells, 8 wall cells and 0.0625 s changes the nominal absolute RMSE by at most 0.039 K across the four closures.

The stainless test shows that film dynamics matter during a fast ramp. The larger time scale is sensitive to the inferred flow and can increase the absolute error. A KIT time constant requires its own synchronized thermal and flow measurements.

[Wall measurements](https://www.witpress.com/Secure/elibrary/papers/HT94/HT94043FU.pdf#page=4) · [Water turbulence measurements](https://doi.org/10.1017/S0022112099007016) · [Assumed steel properties](https://www.outokumpu.com/-/media/files/products/core/outokumpu-core-range-datasheet.pdf#page=10)
