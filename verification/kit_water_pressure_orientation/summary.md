# KIT pressure contrast between heater orientations

The pairs share nominal Reynolds number, inlet temperature and heater flux. The steady model uses each run's reported flow and its own measured thermal endpoints. The contrast is the top-heated static pressure loss minus the bottom-heated loss. A pressure offset shared by the two runs cancels in the contrast. If both pressures lie in their reported bands, the sum of the pressure half-widths bounds the difference without an independence assumption.

| Pairs | Count | Contrast bias | Contrast MAE | Inside summed pressure band |
| --- | ---: | ---: | ---: | ---: |
| All | 58 | -2.7 Pa | 10.7 Pa | 55/58 |
| Both measured Re ≥ 30,000 | 17 | -16.7 Pa | 21.8 Pa | 15/17 |

For each nominal miss, the table reports a sensitivity to a shared flow scale and a separate sensitivity to temperature. A third solve changes the two flows by equal and opposite fractions, bounded by the smaller of their published relative flow bands. The temperature endpoints stay at their nominal values for both flow checks.

| Top / bottom workbook rows | Measured contrast | Nominal prediction | Summed pressure half-width | Shared flow sampled range | Temperature corner range | Opposite flow change, top run |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 30 / 24 | -13.2 Pa | +14.7 Pa | 25.7 Pa | +14.0 to +15.4 Pa | +12.0 to +17.4 Pa | -0.48% |
| 45 / 39 | +78.6 Pa | -18.8 Pa | 29.4 Pa | -19.6 to -18.0 Pa | -24.4 to -13.2 Pa | +0.67% |
| 72 / 62 | +56.1 Pa | +23.6 Pa | 29.7 Pa | +22.6 to +24.6 Pa | +17.6 to +29.5 Pa | +0.21% |

Opposite flow departures describe admissible sensitivities. Repeated flow and raw pressure readings are needed to measure repeatability and attribute a contrast residual to heater orientation.

[KIT workbook](https://doi.org/10.35097/1421) · [Run-level results](evidence.json)
