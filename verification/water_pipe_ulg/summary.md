# ULg transient water-pipe verification

Four published runs on the 39 m insulated steel pipe exercise the same water transport and wall storage equations used by KIT. Inlet temperatures and flow come from the recorded rows. Steel conductivity is assumed to be 45 W/m·K and water property pressure 150 kPa. Initial water and steel share the same linear inlet-to-outlet profile. No coefficient or time offset was fitted to the outlet series.

| Experiment | Samples | Outlet RMSE, upwind | Outlet RMSE, limited remap | Half-rise timing error, upwind → remap |
| --- | ---: | ---: | ---: | ---: |
| A | 179 | 0.912 K | 0.337 K | +5.31 → +2.84 s |
| B | 116 | 0.479 K | 0.587 K | -1.49 → -3.53 s |
| C | 138 | 0.692 K | 0.567 K | +0.17 → -1.85 s |
| D | 2038 | 0.110 K | 0.107 K | +39.25 → +37.34 s |

The table uses 64 axial cells and a maximum step of 2 s.

| Nominal case | Measured outlet rise | Upwind rise | Limited remap rise |
| --- | ---: | ---: | ---: |
| A | 96.96 s | 120.14 s | 95.28 s |
| B | 48.84 s | 51.37 s | 44.10 s |
| C | 69.04 s | 84.49 s | 68.12 s |
| D | 4416.22 s | 4450.34 s | 4446.02 s |

Rise time is the elapsed time between first upward crossings of 10% and 90% of the measured outlet temperature excursion from its initial value. All curves use the same thresholds. The midpoint measures arrival while the 10%–90% interval measures the transition width.

| Refinement | Outlet RMSE, upwind | Outlet RMSE, limited remap |
| --- | ---: | ---: |
| A, 128 cells, 1 s | 0.605 K | 0.404 K |
| B, 128 cells, 1 s | 0.454 K | 0.553 K |

| B flow-meter sensitivity, limited remap | Outlet RMSE | Half-rise timing error | Outlet rise |
| --- | ---: | ---: | ---: |
| -3% | 0.365 K | -2.07 s | 44.58 s |
| +3% | 0.802 K | -4.96 s | 43.53 s |

The ±3% flow scenarios use the flow-meter accuracy in the experimental paper. The maximum discrete energy balance residual is 0.000252 J. The JSON report also includes error statistics after the first water residence time.

## Outlet sensor response sensitivity

The limited-remap outlet temperatures drive a first-order sensor response. The physical trace is interpolated linearly between the archived sample times for this diagnostic. The 2 s and 4 s constants are illustrative and are applied to all four tests without fitting. The transducer time constants were not reported for these records.

| Experiment | Physical outlet RMSE | 2 s sensor RMSE | 4 s sensor RMSE |
| --- | ---: | ---: | ---: |
| A | 0.337 K | 0.578 K | 0.827 K |
| B | 0.587 K | 0.289 K | 0.150 K |
| C | 0.567 K | 0.365 K | 0.364 K |
| D | 0.107 K | 0.111 K | 0.116 K |

## Outlet location and axial thermal dispersion

The experimental paper places the T-type thermocouple directly in the outlet water. The calculated outlet face uses the three downstream cell averages and a limited one-sided gradient. These comparisons use limited remapping and retain the same inputs and wall model.

| Experiment | Cells | Cell → face RMSE | Cell → face midpoint error | Face → dispersion RMSE |
| --- | ---: | ---: | ---: | ---: |
| A | 64 | 0.337 → 0.501 K | +2.84 → +4.17 s | 0.501 → 0.499 K |
| B | 64 | 0.587 → 0.531 K | -3.53 → -3.16 s | 0.531 → 0.527 K |
| C | 64 | 0.567 → 0.485 K | -1.85 → -1.21 s | 0.485 → 0.485 K |
| D | 64 | 0.107 → 0.114 K | +37.34 → +40.62 s | 0.114 → 0.115 K |
| A | 128 | 0.404 → 0.486 K | +3.32 → +4.01 s | 0.486 → 0.480 K |
| B | 128 | 0.553 → 0.525 K | -3.27 → -3.08 s | 0.525 → 0.521 K |

| B, outlet face with dispersion | Midpoint error | Outlet rise |
| --- | ---: | ---: |
| Nominal flow | -3.12 s | 44.27 s |
| Flow -3% | -1.65 s | 44.84 s |
| Flow +3% | -4.56 s | 43.65 s |
| Measured | — | 48.84 s |

Taylor's long-pipe tracer law is used as a trial thermal dispersion scale. It uses the smooth-pipe friction velocity and a single cross-sectionally averaged water state per step. There is no fitted dispersion multiplier. The axial exchange only redistributes water enthalpy inside the modeled pipe. The published thermocouple response time and exact distance from the nominal outlet are unavailable. [Taylor's tracer study](https://doi.org/10.1098/rspa.1954.0130)

## Pipe surface temperatures and boundary conditions

The archived pipe temperatures provide two additional channels for assessing the steel's transient response. The model projects the outer radial cell to the steel surface across its remaining conduction resistance. It uses a limited reconstruction at each axial end. The exact probe locations and contact time constants are unavailable. [ULg column definitions](https://simulationresearch.lbl.gov/modelica/releases/latest/help/Buildings_Fluid_FixedResistances_Validation_PlugFlowPipes_Data_BaseClasses.html#Buildings.Fluid.FixedResistances.Validation.PlugFlowPipes.Data.BaseClasses.PipeDataULg)

Experiment A has only inlet pipe readings because the published outlet pipe column is zero throughout. The base cases initialize the steel from water endpoint temperatures. The initialization sensitivity uses the first pipe temperature at each end in B, C and D to build a separate initial wall profile. All later pipe measurements serve as comparison data.

| Experiment | Inlet pipe RMSE after one residence | Outlet pipe RMSE after one residence |
| --- | ---: | ---: |
| A | 0.870 K | — |
| B | 0.991 K | 1.485 K |
| C | 1.307 K | 2.460 K |
| D | 0.128 K | 0.613 K |

The two external coefficients come from the published Modelica data record (5 W/(m²·K)) and the experiment paper (4 W/(m²·K)). The coefficient and initial steel profile are varied in separate runs without adjusting the measured inlet water history or flow.

| Experiment | Water outlet-face RMSE, baseline → 4 W/(m²·K) | Water outlet-face RMSE, measured initial steel | Midpoint error, baseline → 4 W/(m²·K) | Midpoint error, measured initial steel |
| --- | ---: | ---: | ---: | ---: |
| A | 0.501 → 0.499 K | — | +4.17 → +4.16 s | — |
| B | 0.531 → 0.531 K | 0.530 K | -3.16 → -3.16 s | -3.16 s |
| C | 0.485 → 0.483 K | 0.458 K | -1.21 → -1.22 s | -1.11 s |
| D | 0.114 → 0.106 K | 0.115 K | +40.62 → +38.57 s | +40.62 s |

## Pipe temperature sensor response on held-out experiments

For each pipe end, one experiment is held out. The other experiments select a time constant from 0 to 60 s in 0.5 s increments by minimizing equally weighted run MSEs. The lag-plus-mount variant also fits the passive fraction of sensor conductance to the assumed 18 °C environment. Both variants use the first reading to initialize the indication and score all later readings. The water and steel predictions are fixed across variants. The sensor mounting details are unavailable. [Contact temperature study](https://doi.org/10.1299/transjsme.18-00216)

| Pipe end | Held-out experiment | Physical RMSE | Lag-only RMSE | Lag-plus-mount RMSE | Fitted lag and mount fraction |
| --- | --- | ---: | ---: | ---: | ---: |
| Inlet | A | 1.399 K | 1.417 K | 0.965 K | 5 s, 2.8% |
| Inlet | B | 1.199 K | 0.895 K | 0.545 K | 3.5 s, 2.8% |
| Inlet | C | 1.610 K | 1.344 K | 0.949 K | 2.5 s, 3.2% |
| Inlet | D | 0.126 K | 0.125 K | 0.235 K | 3.5 s, 3.0% |
| Outlet | B | 1.418 K | 1.316 K | 0.329 K | 1.5 s, 6.0% |
| Outlet | C | 2.390 K | 2.386 K | 0.556 K | 1.5 s, 6.7% |
| Outlet | D | 0.602 K | 0.603 K | 0.179 K | 1.5 s, 6.3% |

These fitted coefficients describe an effective observation model for this comparison. The residual can include both physical wall model error and installation effects.

## High-flow geometry and flow-meter sensitivity

The original Liège study evaluates a ±10% wall-thickness manufacturing scenario. The modeled outer diameter remains 60.30 mm while the bore and steel cross-section change together. The thinner-wall scenario is also run with the water flow decreased by the meter's published 3% accuracy. These are forward sensitivity cases. [Original geometry study, §5](https://doi.org/10.1016/j.energy.2017.02.161)

| Axial cells | Wall thickness | Mass flow | Bore diameter | Initial residence | Water midpoint error | Water 10%–90% rise |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 64 | 90% | 100% | 53.262 mm | 38.24 s | -3.08 s | 42.12 s |
| 64 | 100% | 100% | 52.480 mm | 37.13 s | -3.16 s | 44.13 s |
| 64 | 110% | 100% | 51.698 mm | 36.03 s | -3.25 s | 46.16 s |
| 64 | 90% | 97% | 53.262 mm | 39.43 s | -1.61 s | 42.66 s |
| 128 | 90% | 100% | 53.262 mm | 38.24 s | -3.01 s | 41.42 s |
| 128 | 100% | 100% | 52.480 mm | 37.13 s | -3.08 s | 43.37 s |
| 128 | 110% | 100% | 51.698 mm | 36.03 s | -3.16 s | 45.38 s |
| 128 | 90% | 97% | 53.262 mm | 39.43 s | -1.53 s | 41.99 s |

## Water-to-steel heat transfer and steel thermal capacity

The paper uses 4.000 MJ/(m³·K) for steel. The Modelica data record gives 3.744 MJ/(m³·K). The tested film coefficients are 80%, 100% and 120% of the local Gnielinski-based value. These are sensitivity scenarios. One additional run applies the thermal-entry correction used in KIT to estimate its effect on the ULg pipe. Flow, measured inlet history, geometric inventory and external loss stay fixed. [Steel data](https://simulationresearch.lbl.gov/modelica/releases/latest/help/Buildings_Fluid_FixedResistances_Validation_PlugFlowPipes_Data_BaseClasses.html#Buildings.Fluid.FixedResistances.Validation.PlugFlowPipes.Data.BaseClasses.PipeDataULg) · [Tube heat transfer](https://doi.org/10.1016/j.ijheatmasstransfer.2013.04.015)

The outlet wall RMSE uses the sensor time constant and mount fraction from the preceding held-out validation. Those coefficients stay fixed through all thermal scenarios. The first pipe reading sets the sensor's initial indication and is excluded from the pipe RMSE.

| Experiment | Axial cells | Steel heat capacity (MJ/(m³·K)) | Film | Water midpoint error | Water 10%–90% rise | Water RMSE | Outlet pipe sensor RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B | 64 | 4.000 | 80% | -3.38 s | 45.99 s | 0.553 K | 0.291 K |
| B | 64 | 4.000 | 100% | -3.16 s | 44.13 s | 0.531 K | 0.329 K |
| B | 64 | 4.000 | 120% | -3.03 s | 42.71 s | 0.524 K | 0.377 K |
| B | 64 | 3.744 | 80% | -4.08 s | 44.54 s | 0.654 K | 0.320 K |
| B | 64 | 3.744 | 100% | -3.87 s | 42.72 s | 0.639 K | 0.394 K |
| B | 64 | 3.744 | 120% | -3.76 s | 41.54 s | 0.635 K | 0.456 K |
| B | 64 | 4.000 | thermal entry | -3.15 s | 44.05 s | 0.530 K | 0.331 K |
| B | 128 | 4.000 | 80% | -3.29 s | 45.33 s | 0.543 K | 0.301 K |
| B | 128 | 4.000 | 100% | -3.08 s | 43.37 s | 0.525 K | 0.355 K |
| B | 128 | 4.000 | 120% | -2.97 s | 41.87 s | 0.523 K | 0.410 K |
| B | 128 | 3.744 | 80% | -3.99 s | 43.87 s | 0.646 K | 0.346 K |
| B | 128 | 3.744 | 100% | -3.80 s | 42.06 s | 0.635 K | 0.429 K |
| B | 128 | 3.744 | 120% | -3.70 s | 40.81 s | 0.635 K | 0.496 K |
| B | 128 | 4.000 | thermal entry | -3.07 s | 43.28 s | 0.524 K | 0.357 K |
| C | 64 | 4.000 | 80% | -1.71 s | 71.26 s | 0.522 K | 0.524 K |
| C | 64 | 4.000 | 100% | -1.21 s | 68.11 s | 0.485 K | 0.556 K |
| C | 64 | 4.000 | 120% | -0.90 s | 66.04 s | 0.483 K | 0.606 K |
| C | 64 | 3.744 | 80% | -2.81 s | 68.40 s | 0.663 K | 0.543 K |
| C | 64 | 3.744 | 100% | -2.35 s | 65.78 s | 0.638 K | 0.624 K |
| C | 64 | 3.744 | 120% | -2.06 s | 63.67 s | 0.637 K | 0.698 K |
| C | 64 | 4.000 | thermal entry | -1.19 s | 67.99 s | 0.485 K | 0.559 K |
| C | 128 | 4.000 | 80% | -1.57 s | 70.05 s | 0.518 K | 0.529 K |
| C | 128 | 4.000 | 100% | -1.07 s | 67.07 s | 0.492 K | 0.582 K |
| C | 128 | 4.000 | 120% | -0.76 s | 64.82 s | 0.499 K | 0.645 K |
| C | 128 | 3.744 | 80% | -2.70 s | 67.47 s | 0.664 K | 0.574 K |
| C | 128 | 3.744 | 100% | -2.23 s | 64.63 s | 0.647 K | 0.670 K |
| C | 128 | 3.744 | 120% | -1.95 s | 62.31 s | 0.653 K | 0.751 K |
| C | 128 | 4.000 | thermal entry | -1.05 s | 66.93 s | 0.492 K | 0.585 K |

[Run-level measurements and predictions](evidence.json) · [Experiment, §3](https://eta-publications.lbl.gov/sites/default/files/wetter_-_dynamic_equation.pdf) · [Published data](https://simulationresearch.lbl.gov/modelica/releases/v12.1.0/help/Buildings_Fluid_FixedResistances_Validation_PlugFlowPipes_Data.html)
