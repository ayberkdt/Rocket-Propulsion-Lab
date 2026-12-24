# First longitudinal mode of the combustor CVRC

Comparison with the continuously variable resonance combustor of Purdue University [YU-2011-CVRC]: one element, methane and oxidizer-rich gas that
enters through a post of variable length. Eight tests at five lengths give a frequency and, where the oscillation grew, a growth rate. The rules
stand in [`declaration.json`](declaration.json), the numbers in [`result.json`](result.json).

Three numbers of the model are not known and are fitted: the interaction index of the heat release, its time lag and the temperature of the
burned gas. There are eleven ways to choose the fitted lengths among the four at which the mode grows. All eleven are run.

## Outcome

- **Ten of eleven choices determine the parameters, and they agree**: interaction index 2.1 to 2.3, lag 0.25 to 0.28 ms, gas at 2040 to 2220 K. The two
  shortest posts alone do not determine them.
- **The frequency is predicted within 5.2 %** at every length, and within 4 % except at the shortest one.
- **The growth rate is predicted at 139.7 and 165.1 mm**, inside or close to the spread of two tests.
- **No set of parameters fits both 95.3 and 101.6 mm.** A fit that knows 101.6 mm predicts 168 to 178 1/s at 95.3 mm, where 37 1/s were measured. A fit that does not predicts
  130 to 143 1/s at 101.6 mm, where two tests gave 179 and 318 1/s. The measured rate falls faster towards short posts than the model allows. This is an
  error of the model and not of the fit.
- **At 190.5 mm the model gives -11 to +37 1/s**, where no growth was seen. The sign is open.

No source states an error, so every outcome is *not decidable* by the rules of this folder. The spread of repeated tests is the only measure.

## Every choice

*Italic* values belong to a fitted length.

<!-- evidence:cvrc-fits -->
| Fitted lengths | Interaction index | Time lag, ms | Gas, K | Condition number | Misfit | Growth rate at 190.5 mm, 1/s | Growth rate at 165.1 mm, 1/s | Growth rate at 139.7 mm, 1/s | Growth rate at 101.6 mm, 1/s | Growth rate at 95.3 mm, 1/s |
|---|---|---|---|---|---|---|---|---|---|---|
| 95.3, 101.6 mm | 13.05 | 0.260 | 1283 | 140 | 1.3 | not identified | – | – | – | – |
| 95.3, 139.7 mm | 2.26 | 0.279 | 2045 | 9 | 1.3 | 29 | 148 | *248* | 140 | *41* |
| 95.3, 165.1 mm | 2.25 | 0.283 | 2039 | 7 | 1.1 | 28 | *146* | 246 | 138 | *41* |
| 101.6, 139.7 mm | 2.10 | 0.282 | 2219 | 6 | 0.1 | -11 | 127 | *257* | *249* | 178 |
| 101.6, 165.1 mm | 2.23 | 0.279 | 2161 | 6 | 0.1 | 20 | *157* | 283 | *248* | 169 |
| 139.7, 165.1 mm | 2.33 | 0.253 | 2077 | 11 | 0.1 | 35 | *158* | *257* | 130 | 18 |
| 95.3, 101.6, 139.7 mm | 2.27 | 0.278 | 2082 | 11 | 2.1 | 31 | 157 | *267* | *183* | *90* |
| 95.3, 101.6, 165.1 mm | 2.30 | 0.278 | 2069 | 9 | 2.0 | 37 | *163* | 272 | *184* | *91* |
| 95.3, 139.7, 165.1 mm | 2.25 | 0.276 | 2057 | 6 | 1.2 | 29 | *149* | *250* | 143 | *43* |
| 101.6, 139.7, 165.1 mm | 2.18 | 0.279 | 2182 | 5 | 0.4 | 8 | *145* | *272* | *245* | 168 |
| 95.3, 101.6, 139.7, 165.1 mm | 2.25 | 0.277 | 2092 | 7 | 1.8 | 28 | *154* | *265* | *184* | *91* |
<!-- /evidence -->

The misfit is the root mean square of the residuals; one unit is 15 Hz or 20 1/s. It is small for two lengths, because three parameters
meet four values, and rises to 2 as soon as both short posts are fitted.

## Predictions

<!-- evidence:cvrc-predictions -->
| Quantity | Measured | Predicted over all fits that did not use it | Fits |
|---|---|---|---|
| frequency of 1L, 190.5 mm | 1280 Hz | 1229 … 1270 Hz | 10 |
| frequency of 1L, 165.1 mm | 1260, 1290 Hz | 1252 … 1286 Hz | 3 |
| frequency of 1L, 139.7 mm | 1300, 1330 Hz | 1279 … 1305 Hz | 3 |
| frequency of 1L, 101.6 mm | 1370, 1410 Hz | 1362 … 1411 Hz | 4 |
| frequency of 1L, 95.3 mm | 1360 Hz | 1406 … 1431 Hz | 4 |
| growth rate of 1L, 165.1 mm | 148, 165 1/s | 127 … 157 1/s | 3 |
| growth rate of 1L, 139.7 mm | 247, 270 1/s | 246 … 283 1/s | 3 |
| growth rate of 1L, 101.6 mm | 179, 318 1/s | 130 … 143 1/s | 4 |
| growth rate of 1L, 95.3 mm | 37 1/s | 18 … 178 1/s | 4 |
<!-- /evidence -->

## Limits

- The place of the heat release, 70 mm evenly, is that of a published model. These fits do not vary it. Outside the declaration, 50 to 150 mm
  change the rate that the fit to 139.7 and 165.1 mm predicts at 101.6 mm from 130 to 119 to 181 1/s.
- The fits run with the derivatives of `acoustics.sensitivity`. An independent fitting program had given the same parameters before.
- A lag that is longer by one period of the mode, 0.94 to 0.99 ms, fits these tests about as well. The fits find the short one; the tests alone do not
  choose it ([study R-1](../../research/r1_transfer/REPORT.md), which also gives intervals instead of single fits).

## References

[YU-2011-CVRC], [GARBY-2013-CVRC], [XU-DURAISAMY-2018-CVRC], [FREZZOTTI-2015-CVRC]: full entries in
[REFERENCES.md](../../docs/REFERENCES.md), pages in the declaration.
