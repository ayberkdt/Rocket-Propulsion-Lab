# Film coefficient of a heat-sink chamber, NASA TN D-6396

Comparison with firings of a chamber with liquid oxygen and gaseous hydrogen at about 2.09 MPa [NASA-TN-D-6396-SCHACHT-QUENTMEYER-1971]. Copper plugs in the wall
measured the film coefficient at six places around the cylinder and six around the throat of 127 mm. The rules stand in
[`declaration.json`](declaration.json), the numbers in [`result.json`](result.json).

## Outcome

- **Bartz's coefficient is too high at both stations and more so at the throat**: 1.07 to 1.30 times the mean of the plugs in the cylinder, 1.13 to 1.61 times at the throat.
- The excess has the same sign and size as in heated air, where the errors of the source are known ([report](../jpl_nozzle/REPORT.md)).
- The recovery temperature that belongs to the coefficient agrees with the one of the authors within 3.3 %.

<!-- evidence:heat-sink -->
| Place | Measured, kW/(m² K) | Computed | Computed over measured | Plugs against their mean, % |
|---|---|---|---|---|
| cylinder, reading 24 | 2.35 | 2.76 | 1.18 | -14 … +25 |
| cylinder, reading 27 | 2.54 | 2.72 | 1.07 | -13 … +17 |
| cylinder, reading 30 | 2.51 | 2.71 | 1.08 | -8.4 … +11 |
| cylinder, reading 34 | 2.29 | 2.77 | 1.21 | -11 … +18 |
| cylinder, reading 37 | 2.42 | 3.14 | 1.30 | -12 … +27 |
| throat, reading 24 | 7.15 | 9.94 | 1.39 | -10 … +18 |
| throat, reading 27 | 8.19 | 9.71 | 1.19 | -7.5 … +9.5 |
| throat, reading 30 | 8.52 | 9.63 | 1.13 | -12 … +19 |
| throat, reading 34 | 6.66 | 10.05 | 1.51 | -11 … +11 |
| throat, reading 37 | 7.01 | 11.31 | 1.61 | -8.3 … +9.8 |
<!-- /evidence -->

The report states no error of the thermocouples, pressures or flows. It gives the variation around the circumference, which the last column shows, and by the rules of
this folder the outcome is *not decidable*. The computed value lies above the plug with the highest coefficient in six of ten cases.

## References

[NASA-TN-D-6396-SCHACHT-QUENTMEYER-1971]: full entry in [REFERENCES.md](../../docs/REFERENCES.md), pages in the declaration.
