# KIT water transient verification

The numerical test starts from an unheated uniform tube, turns on upper-half heating at 2 s, then switches heating direction and changes inlet flow and temperature at 16 s. The temperature deltas compare predictions at identical timestamps.

| Refinement | Maximum outlet delta | Maximum PM9 junction delta |
| --- | ---: | ---: |
| time 0p5 vs 0p25 | 0.1097 K | 0.5885 K |
| time 0p25 vs 0p125 | 0.0616 K | 0.3385 K |
| time 0p125 vs 0p0625 | 0.0326 K | 0.1837 K |
| mesh 16x2 vs 32x4 | 0.0742 K | 0.1177 K |
| mesh 32x4 vs 64x8 | 0.0393 K | 0.0591 K |

The largest energy discrepancy over all transient integration steps was 3.14e-07 J.

A separate comparison starts six published low/high-flow cases cold and holds their steady operating boundary for 78 s. References from the workbook describe equilibrated conditions.

| Layout | Flow edge | Outlet delta to steady solver | Outlet error to KIT | PM9 mean error to KIT |
| --- | --- | ---: | ---: | ---: |
| all | min | -0.0000 K | +1.019 K | -0.122 K |
| all | max | -0.0015 K | +0.106 K | +0.349 K |
| top | min | -0.0000 K | +1.278 K | +3.355 K |
| top | max | -0.0015 K | +0.017 K | +0.360 K |
| bottom | min | -0.0000 K | +1.154 K | +0.473 K |
| bottom | max | -0.0015 K | +0.035 K | +0.077 K |

## Directional buoyancy

The strongest observed top-to-bottom PM9 normalized peak ratio identifies the archived pair (top row 60, bottom row 54). The observed ratio is 1.215. The independent steady solver gives 1.082 with directional mixing.

| Transient run | Ratio at 80 s | First sampled supercritical time at PM9 | Maximum energy residual |
| --- | ---: | ---: | ---: |
| calibrated | 1.001 | — | 9.92e-08 J |
| directional | 1.083 | 2 s | 9.92e-08 J |
| directional refined | 1.082 | 1.5 s | 4e-07 J |

Each case starts at its measured inlet temperature. The source data constrain the final steady comparison. The heat-up time and the calculated onset require synchronized apparatus histories.

## Prescribed mass flow ramp

In this synthetic case flow rises from 0.12 to 0.22 kg/s in 2 s, falls back over the next 2 s and then holds. Two straight pressure adapters each have a 22 mm bore and a 120 mm span. These geometry values define the verification case.

| Advection scheme | Time | Flow | Raw quasi-steady pressure | Inertial contribution | Raw total |
| --- | ---: | ---: | ---: | ---: | ---: |
| implicit upwind | 1 s | 0.170 kg/s | 1083.4 Pa | +517.7 Pa | 1601.1 Pa |
| implicit upwind | 3 s | 0.170 kg/s | 1063.6 Pa | -517.7 Pa | 545.8 Pa |
| implicit upwind | 5 s | 0.120 kg/s | 574.0 Pa | +0.0 Pa | 574.0 Pa |
| limited remap | 1 s | 0.170 kg/s | 1083.3 Pa | +517.7 Pa | 1601.0 Pa |
| limited remap | 3 s | 0.170 kg/s | 1063.1 Pa | -517.7 Pa | 545.4 Pa |
| limited remap | 5 s | 0.120 kg/s | 573.8 Pa | +0.0 Pa | 573.8 Pa |

## Unequal sector power with a supplied mixing ratio

The synthetic case assigns 1080, 1000 and 920 W to the upper three sectors with a fixed mixing coefficient of 0.38. It compares the nickel-side transient at 240 s with the coupled steady solver under the same inputs. The steady PM9 temperatures at 30° and 150° differ by 1.238 K.

| Axial cells | Outlet delta | Maximum PM9 temperature delta | Maximum energy residual |
| ---: | ---: | ---: | ---: |
| 24 | -0.000307 K | 0.1002 K | 1.18e-07 J |
| 48 | -0.000307 K | 0.0515 K | 2.25e-07 J |

[Evidence](evidence.json) · [KIT steady archive](https://doi.org/10.35097/1421)
