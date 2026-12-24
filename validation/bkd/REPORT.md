# First tangential mode of the combustor BKD

Comparison with firings of the combustor BKD of the German Aerospace Center: 42 coaxial elements in a chamber of 80 mm diameter, liquid
oxygen with hydrogen [ARMBRUSTER-2021-BKD, URBANO-2016-BKD] and with natural gas [MARTIN-2021-BKD-LNG]. The model computes the gas along the
chamber from the progress of combustion and solves for the acoustic modes. The rules stand in [`declaration.json`](declaration.json), the
numbers in [`result.json`](result.json).

## Outcome

- **Without any fit the frequency is right within the range of the unknown flame length, but that range is wide.** With hydrogen all three measured
  values lie inside the band, which reaches from 4 % below to 8 % above them. With natural gas they lie at its lower edge; the band reaches 29 % above.
- **One fitted firing predicts the others within about 3 %** with hydrogen and within 0.5 % with natural gas. The fitted flames are 0.52 to 0.65 and 0.71 to 0.72
  chamber lengths long.
- **The higher tangential modes lie too close together.** The ratios 2T/1T, 3T/2T and 4T/3T come out 2 to 6 % low for every flame length and every fit.
  This is an error of the model that no choice of its unknowns removes.
- **Two parameters explain the ratio, and then the flame is five times shorter.** With a sound speed 12 % below equilibrium and a flame of 0.14 chamber lengths the ratios
  fit within 1.5 %. An error of 1 % in the fitted values changes that length by 27 %. The data cannot tell which picture is right.
- **The damping is not tested.** Two analyses of firings near LP1 agree with the computed decay within the band, a third of LP1 itself is smaller by a factor of ten.
  The source leaves this open.

No source states an error, so every outcome is *not decidable* by the rules of this folder.

## Nothing fitted

<!-- evidence:bkd-unfitted -->
| Quantity | Measured | Flame of 0.3 to 0.7 chamber lengths | Difference, % | Measured value |
|---|---|---|---|---|
| frequency of 1T, LP1 | 10800 | 10323 … 11572 | -4.4 … +7.1 | inside |
| frequency of 1T, LP4 | 10260 | 10156 … 11042 | -1.0 … +7.6 | inside |
| frequency of 1T, 77.6 bar | 10400 | 10300 … 11279 | -1.0 … +8.4 | inside |
| frequency of 1T, C | 4700 | 4736 … 6078 | +0.8 … +29 | 0.2 % outside |
| frequency of 1T, A | 5000 | 5015 … 6458 | +0.3 … +29 | 0.1 % outside |
| frequency ratio, 2T/1T | 1.618 | 1.526 … 1.558 | -5.7 … -3.7 | 3.6 % outside |
| frequency ratio, 3T/2T | 1.362 | 1.304 … 1.311 | -4.3 … -3.7 | 3.6 % outside |
| frequency ratio, 4T/3T | 1.249 | 1.216 … 1.218 | -2.6 … -2.4 | 2.3 % outside |
| growth rate of 1T, near LP1, lorentzian | -2124 | -2557 … -1333 | -20 … +37 | inside |
| growth rate of 1T, near LP1, fokker-planck | -2287 | -2557 … -1333 | -12 … +42 | inside |
| growth rate of 1T, LP1, fokker-planck | -200 | -2557 … -1333 | -1178 … -567 | 563 % outside |
<!-- /evidence -->

The band is the prediction. The default of the workbench, a flame of half the chamber length, is one value inside it.

## Fits

Each fit uses one firing, or one firing and the ratio 2T/1T, and predicts the rest.

<!-- evidence:bkd-fits -->
| Fit | Flame over chamber length | Its error for 1 % in the fitted values, % | Factor on the sound speed | Condition number | 1T of the other firings, % | Ratios that were not fitted, % |
|---|---|---|---|---|---|---|
| flame from LP1 | 0.52 | ± 6.9 | 1.000 | 1 | +2.4 … +2.8 | -5.3 … -2.6 |
| flame from LP4 | 0.64 | ± 8.4 | 1.000 | 1 | -3.1 … +0.1 | -5.6 … -2.5 |
| flame from 77.6 bar | 0.65 | ± 7.8 | 1.000 | 1 | -3.3 … -0.1 | -5.6 … -2.5 |
| flame from test C | 0.72 | ± 3.5 | 1.000 | 1 | -0.5 | – |
| flame from test A | 0.71 | ± 3.3 | 1.000 | 1 | +0.5 | – |
| flame and sound speed from LP1 | 0.14 | ± 27 | 0.878 | 26 | -1.6 … -0.3 | -1.5 … -1.0 |
<!-- /evidence -->

A frequency depends little on the length of the flame, so a small error of the frequency is a large one of the length. An error of 1.5 % in
the frequency gives the length a standard error of about 12 %, and the lengths of 0.52 and 0.64 differ by two of them.

## Limits

- The values had been compared before, in another form. Only the fits to LP4, to 77.6 bar and to test A are new.
- The ratios are means over 92 load points and are compared with one of them.
- Natural gas is computed as methane.

## References

[ARMBRUSTER-2021-BKD], [WAXENEGGER-WILFING-2020-BKD], [URBANO-2016-BKD], [GROENING-2013-BKD], [CHEMNITZ-2017-BKD],
[MARTIN-2021-BKD-LNG]: full entries in [REFERENCES.md](../../docs/REFERENCES.md), pages in the declaration.
