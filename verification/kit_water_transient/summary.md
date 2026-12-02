# KIT water transient verification

The numerical test starts from an unheated isothermal tube, turns on upper-half heating at 2 s, then switches heating direction and changes inlet flow and temperature at 16 s. The temperature deltas compare predictions at identical timestamps.

| Refinement | Maximum outlet delta | Maximum PM9 junction delta |
| --- | ---: | ---: |
| time 0p5 vs 0p25 | 0.1108 K | 0.5884 K |
| time 0p25 vs 0p125 | 0.0622 K | 0.3385 K |
| time 0p125 vs 0p0625 | 0.0329 K | 0.1837 K |
| mesh 16x2 vs 32x4 | 0.0618 K | 0.1125 K |
| mesh 32x4 vs 64x8 | 0.0318 K | 0.0552 K |

The largest energy discrepancy over all transient integration steps was 3.09e-07 J.

A separate comparison starts six published low/high-flow cases cold and holds their steady operating boundary for 78 s. References from the workbook describe equilibrated conditions.

| Layout | Flow edge | Outlet delta to steady solver | Outlet error to KIT | PM9 mean error to KIT |
| --- | --- | ---: | ---: | ---: |
| all | min | -0.0000 K | +1.019 K | -0.120 K |
| all | max | -0.0015 K | +0.106 K | +0.349 K |
| top | min | -0.0001 K | +1.278 K | +3.357 K |
| top | max | -0.0015 K | +0.017 K | +0.360 K |
| bottom | min | -0.0001 K | +1.154 K | +0.475 K |
| bottom | max | -0.0015 K | +0.035 K | +0.077 K |

## Axial resolution at the heating entrance

For uniform water run 10, both models use the archived inlet temperature and flow and apply the reported calorimetric flux uniformly as the comparison boundary. The transient wall predictions at the first two sensor planes are averaged over the same sampled angles as the steady baseline. The axial cell count is nominal. The entry region is resolved in cells no wider than one bore diameter when the nominal mesh would be coarser. The finite volumes integrate the local Gnielinski multiplier across their full length.

| Nominal axial cells | PM1 inner wall | PM2 inner wall | PM1 delta to steady | PM2 delta to steady | Maximum energy residual |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 12 | 305.2623 K | 306.1087 K | +0.0103 K | +0.0279 K | 1.66e-08 J |
| 36 | 305.2623 K | 306.1085 K | +0.0103 K | +0.0277 K | 3.97e-08 J |
| 96 | 305.2623 K | 306.1071 K | +0.0103 K | +0.0263 K | 1.38e-08 J |
| 144 | 305.2627 K | 306.1065 K | +0.0107 K | +0.0257 K | 2.28e-08 J |

This is a model-to-model comparison. The published axial Nusselt reference retains the entrance discrepancy in the steady closure.

[Axial experiment comparison](../kit_water_axial_nusselt/summary.md)

## Directional buoyancy

The strongest observed top-to-bottom PM9 normalized peak ratio identifies the archived pair (top row 60, bottom row 54). The observed ratio is 1.215. The independent steady solver gives 1.082 with directional mixing.

| Transient run | Ratio at 80 s | First sampled supercritical time at PM9 | Maximum energy residual |
| --- | ---: | ---: | ---: |
| calibrated | 1.001 | — | 4.05e-08 J |
| directional | 1.083 | 2 s | 4.05e-08 J |
| directional refined | 1.082 | 1.5 s | 6.81e-08 J |

Each case starts at its measured inlet temperature. The source data constrain the final steady comparison. The heat-up time and the calculated onset require synchronized apparatus histories.

## Prescribed mass flow ramp

In this synthetic case flow rises from 0.12 to 0.22 kg/s in 2 s, falls back over the next 2 s and then holds. Two straight pressure adapters each have a 22 mm bore and a 120 mm span. These geometry values define the verification case.

| Advection scheme | Time | Flow | Raw quasi-steady pressure | Inertial contribution | Raw total |
| --- | ---: | ---: | ---: | ---: | ---: |
| implicit upwind | 1 s | 0.170 kg/s | 1083.4 Pa | +517.7 Pa | 1601.1 Pa |
| implicit upwind | 3 s | 0.170 kg/s | 1063.8 Pa | -517.7 Pa | 546.1 Pa |
| implicit upwind | 5 s | 0.120 kg/s | 574.2 Pa | +0.0 Pa | 574.2 Pa |
| limited remap | 1 s | 0.170 kg/s | 1083.3 Pa | +517.7 Pa | 1601.0 Pa |
| limited remap | 3 s | 0.170 kg/s | 1063.3 Pa | -517.7 Pa | 545.6 Pa |
| limited remap | 5 s | 0.120 kg/s | 574.0 Pa | +0.0 Pa | 574.0 Pa |

## Unequal sector power with a supplied mixing ratio

The synthetic case assigns 1080, 1000 and 920 W to the upper three sectors with a fixed mixing coefficient of 0.38. It compares the nickel-side transient at 240 s with the coupled steady solver under the same inputs. The steady PM9 temperatures at 30° and 150° differ by 1.238 K.

| Axial cells | Outlet delta | Maximum PM9 temperature delta | Maximum energy residual |
| ---: | ---: | ---: | ---: |
| 24 | -0.000307 K | 0.1007 K | 5.43e-07 J |
| 48 | -0.000307 K | 0.0520 K | 8.72e-07 J |

[Evidence](evidence.json) · [KIT steady archive](https://doi.org/10.35097/1421)
