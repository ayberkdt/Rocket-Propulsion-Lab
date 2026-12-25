# Heat transfer and wall pressure in a cooled nozzle with heated air

Comparison with the nozzle tests of the Jet Propulsion Laboratory [BACK-MASSIER-GIER-1965]: 44 tests with air
at 570 to 1110 K and 2.1 to 17.5 bar, a throat of 45.8 mm, 21 heat-flux plugs and 32 pressure taps. The rules were
committed before the calculation ([`declaration.json`](declaration.json)); the numbers are in [`result.json`](result.json).

## Outcome

- **The film coefficient of the cooling model is too high.** Bartz's formula exceeds the measured coefficient by 46 % in the
  median of the 27 turbulent tests. It is 20 to 40 % high in front of the throat and 60 to 90 % just behind it.
- **The heat load is 36 % too high** in the median of these tests, with a range of 19 to 75 %.
- **At low Reynolds numbers it is about twice the measurement.** The boundary layer loses its turbulence in the
  accelerated flow, and no formula for a turbulent layer knows that.
- **The marched flow gives the wall pressure behind the throat within 4 %** at 1500 °R, and within 7 % at all three
  temperatures. One-dimensional flow is up to 36 % off there.

The error of Bartz's formula has a direction: a wall that is designed with it is cooled more than it has to be. It is
not a margin, because it depends on place, Reynolds number and the boundary layer at the inlet.

## What was compared

The film coefficient was calculated at every plug from the printed stagnation state and the measured wall temperature,
so that neither the coolant side nor the wall enters. The gas is air with the property data of the library. Nothing was fitted.

The source gives largest errors: about 8 % in the throat region at the higher pressures and temperatures, and up to 21 % at
low pressure near the inlet. It adds that the results are probably much better. A value counts as *consistent* within 8 % and as
*model error* beyond 21 %; in the region that the 8 % are stated for, 8 % is the limit of both. For the wall pressure the
source states no error, so the outcome is *not decidable* by rule. The spread between the tests stands beside the values.

Tests with a throat Reynolds number below 8e5 or a pressure below 74 psia are reported separately. The source calls the
heat transfer above 75 psia typical of a turbulent boundary layer (p. 10) and the reduction below about 8e5 not predictable by
a turbulent analysis (p. 17).

## Heat transfer

![Computed over measured film coefficient along the nozzle](heat_transfer.png)

The 27 turbulent tests, by plug:

<!-- evidence:jpl-by-plug -->
| Plug | z/L | A/A* | Tests | Bartz, % | Pipe flow, % | Outcome for Bartz |
|---|---|---|---|---|---|---|
| I24 | 0.133 | 6.39 | 27 | +18 (-12 … +30) | -11 (-36 … -4.7) | 6 consistent, 10 model error, 11 not decidable |
| D25 | 0.204 | 5.05 | 24 | +31 (-3.0 … +61) | -2.3 (-22 … +15) | 3 consistent, 17 model error, 4 not decidable |
| D34 | 0.276 | 3.86 | 26 | +41 (+4.8 … +110) | +3.7 (-20 … +49) | 6 consistent, 15 model error, 5 not decidable |
| I23 | 0.336 | 2.98 | 26 | +18 (+2.2 … +102) | -7.9 (-19 … +43) | 4 consistent, 11 model error, 11 not decidable |
| D26 | 0.385 | 2.37 | 27 | +32 (-0.1 … +83) | +0.3 (-22 … +32) | 1 consistent, 16 model error, 10 not decidable |
| D35 | 0.429 | 1.88 | 27 | +20 (+0.1 … +94) | -8.0 (-21 … +40) | 7 consistent, 13 model error, 7 not decidable |
| I22 | 0.469 | 1.48 | 26 | +22 (+11 … +53) | -2.7 (-11 … +14) | 14 model error, 12 not decidable |
| D28 | 0.512 | 1.23 | 26 | +25 (+8.7 … +65) | +0.5 (-12 … +23) | 17 model error, 9 not decidable |
| I20 | 0.573 | 1.02 | 26 | +33 (+19 … +76) | +7.7 (-3.2 … +30) | 25 model error, 1 not decidable |
| D29 | 0.603 | 1.00 | 27 | +74 (+49 … +108) | +37 (+17 … +66) | 27 model error |
| F42 | 0.634 | 1.02 | 27 | +67 (+41 … +97) | +38 (+15 … +53) | 27 model error |
| I19 | 0.664 | 1.08 | 27 | +67 (+46 … +91) | +37 (+20 … +45) | 27 model error |
| D30 | 0.693 | 1.19 | 27 | +90 (+59 … +121) | +58 (+23 … +79) | 27 model error |
| F43 | 0.717 | 1.28 | 27 | +59 (+42 … +92) | +38 (+14 … +46) | 27 model error |
| I18 | 0.750 | 1.41 | 27 | +48 (+37 … +68) | +21 (+11 … +42) | 27 model error |
| D31 | 0.782 | 1.55 | 27 | +63 (+43 … +78) | +36 (+19 … +47) | 27 model error |
| F45 | 0.825 | 1.74 | 27 | +46 (+30 … +71) | +22 (+8.8 … +43) | 27 model error |
| I17 | 0.864 | 1.94 | 27 | +35 (+19 … +65) | +12 (+2.6 … +26) | 23 model error, 4 not decidable |
| C16 | 0.864 | 1.94 | 27 | +18 (-3.1 … +47) | -0.6 (-11 … +13) | 3 consistent, 9 model error, 15 not decidable |
| D33 | 0.905 | 2.14 | 26 | +60 (+25 … +73) | +30 (+16 … +50) | 26 model error |
| F46 | 0.938 | 2.41 | 23 | +34 (+25 … +80) | +11 (+4.8 … +37) | 23 model error |
<!-- /evidence -->

Plugs from 0.512 to 0.693 of the length, all 44 tests:

<!-- evidence:jpl-by-reynolds -->
| Throat Reynolds number | Tests | Points | Bartz, % | Pipe flow, % |
|---|---|---|---|---|
| below 8.0e5 | 16 | 88 | +161 (+79 … +418) | +91 (+33 … +273) |
| 8.0e5 to 1.5e6 | 9 | 54 | +75 (+16 … +107) | +31 (-9.9 … +66) |
| 1.5e6 to 3.0e6 | 12 | 70 | +65 (+8.7 … +119) | +33 (-12 … +76) |
| 3.0e6 to 1.0e7 | 7 | 42 | +64 (+12 … +121) | +38 (-7.5 … +79) |
<!-- /evidence -->

Integrated over the wall between the first and the last plug:

<!-- evidence:jpl-heat-load -->
| Tests | Formula | Number | Heat load against measured, % | Outcome |
|---|---|---|---|---|
| turbulent | Bartz | 27 | +36 (+19 … +75) | 26 model error, 1 not decidable |
| turbulent | pipe flow | 27 | +9.8 (-4.2 … +29) | 6 consistent, 2 model error, 19 not decidable |
| laminarising | Bartz | 17 | +99 (+70 … +129) | 17 model error |
| laminarising | pipe flow | 17 | +42 (+22 … +61) | 17 model error |
<!-- /evidence -->

The error does not fade with the Reynolds number. From 8e5 to 5e6 it stays near 65 to 75 % around the throat.

Neighbouring plugs differ by more than the error of the measurement: plug D30 reads lower than both its neighbours in 30 of 40
tests, and plug I20 higher in 32 of 41. The source found these differences around the circumference as well and could not explain them (p. 10). The heat load averages over
them, and the heat measured in the cooling water agreed with the plugs within 5 % (p. 5). It is therefore the more reliable
measure.

The simplest rival does better. The pipe-flow formula with local diameter and one-dimensional mass flux is 10 % high in the
heat load, and close to the measurement in front of the throat. It is not a better model: it knows neither the thin boundary layer at the inlet
nor the acceleration, and it is also too high behind the throat.

Part of the error behind the throat comes from the flow. The gas at the wall has expanded further than one-dimensional flow says, and
its mass flux is up to 15 % lower (p. 6). Bartz's formula uses the one-dimensional value.

## Wall pressure

![Wall pressure along the nozzle](wall_pressure.png)

<!-- evidence:jpl-wall-pressure-summary -->
| Stagnation temperature | Model | Taps behind the throat | Difference, % | Root mean square, % |
|---|---|---|---|---|
| 1030 R | marched flow | 16 | -1.7 (-7.0 … +4.4) | 3.1 |
| 1030 R | one-dimensional | 16 | +5.6 (-11 … +36) | 15 |
| 1500 R | marched flow | 20 | -0.3 (-3.8 … +3.2) | 1.9 |
| 1500 R | one-dimensional | 20 | -0.2 (-6.0 … +36) | 13 |
| 2000 R | marched flow | 19 | -1.5 (-4.5 … +2.9) | 2.3 |
| 2000 R | one-dimensional | 19 | +0.1 (-7.2 … +33) | 13 |
<!-- /evidence -->

Every tap at a stagnation temperature of 1500 °R:

<!-- evidence:jpl-wall-pressure -->
| Tap | z/L | Tests | Measured p/p₀ | Spread of the tests | One-dimensional | Marched flow | Throat expansion |
|---|---|---|---|---|---|---|---|
| 1 | 0.107 | 16 | 0.9960 | 0.0006 | 0.9953 (-0.1 %) | – | – |
| 2 | 0.222 | 17 | 0.9910 | 0.0002 | 0.9895 (-0.2 %) | – | – |
| 3 | 0.340 | 17 | 0.9770 | 0.0006 | 0.9727 (-0.4 %) | – | – |
| 4 | 0.340 | 20 | 0.9770 | 0.0010 | 0.9724 (-0.5 %) | – | – |
| 5 | 0.395 | 20 | 0.9580 | 0.0013 | 0.9526 (-0.6 %) | – | – |
| 6 | 0.455 | 20 | 0.9080 | 0.0016 | 0.9039 (-0.5 %) | – | – |
| 7 | 0.460 | 20 | 0.9000 | 0.0018 | 0.8937 (-0.7 %) | – | – |
| 8 | 0.506 | 20 | 0.7880 | 0.0012 | 0.8105 (+2.8 %) | – | – |
| 9 | 0.529 | 20 | 0.7300 | 0.0019 | 0.7579 (+3.8 %) | – | 0.6982 (-4.4 %) |
| 10 | 0.554 | 20 | 0.6470 | 0.0043 | 0.6851 (+5.9 %) | – | 0.6296 (-2.7 %) |
| 11 | 0.587 | 19 | 0.5080 | 0.0027 | 0.5955 (+17 %) | – | 0.5245 (+3.3 %) |
| 12 | 0.602 | 20 | 0.4545 | 0.0048 | 0.5601 (+23 %) | – | 0.4723 (+3.9 %) |
| 13 | 0.642 | 18 | 0.3425 | 0.0103 | 0.4265 (+25 %) | 0.3294 (-3.8 %) | 0.3142 (-8.3 %) |
| 14 | 0.691 | 19 | 0.2070 | 0.0029 | 0.2819 (+36 %) | 0.2025 (-2.2 %) | – |
| 15 | 0.706 | 19 | 0.1990 | 0.0024 | 0.2530 (+27 %) | 0.1934 (-2.8 %) | – |
| 16 | 0.722 | 18 | 0.1885 | 0.0074 | 0.2255 (+20 %) | 0.1840 (-2.4 %) | – |
| 17 | 0.741 | 19 | 0.1760 | 0.0023 | 0.2005 (+14 %) | 0.1730 (-1.7 %) | – |
| 18 | 0.753 | 19 | 0.1670 | 0.0026 | 0.1863 (+12 %) | 0.1662 (-0.5 %) | – |
| 19 | 0.771 | 17 | 0.1580 | 0.0027 | 0.1670 (+5.7 %) | 0.1560 (-1.2 %) | – |
| 20 | 0.789 | 18 | 0.1450 | 0.0035 | 0.1520 (+4.8 %) | 0.1460 (+0.7 %) | – |
| 21 | 0.802 | 15 | 0.1370 | 0.0042 | 0.1418 (+3.5 %) | 0.1390 (+1.5 %) | – |
| 22 | 0.819 | 15 | 0.1280 | 0.0022 | 0.1309 (+2.3 %) | 0.1302 (+1.8 %) | – |
| 23 | 0.838 | 14 | 0.1240 | 0.0026 | 0.1184 (-4.5 %) | 0.1211 (-2.4 %) | – |
| 24 | 0.852 | 13 | 0.1160 | 0.0029 | 0.1128 (-2.8 %) | 0.1147 (-1.1 %) | – |
| 25 | 0.869 | 12 | 0.1070 | 0.0028 | 0.1036 (-3.2 %) | 0.1074 (+0.4 %) | – |
| 26 | 0.887 | 9 | 0.1000 | 0.0017 | 0.0960 (-4.0 %) | 0.1003 (+0.3 %) | – |
| 27 | 0.900 | 9 | 0.0960 | 0.0030 | 0.0911 (-5.1 %) | 0.0954 (-0.6 %) | – |
| 28 | 0.921 | 9 | 0.0870 | 0.0019 | 0.0844 (-2.9 %) | 0.0881 (+1.3 %) | – |
| 29 | 0.932 | 9 | 0.0830 | 0.0020 | 0.0800 (-3.6 %) | 0.0846 (+1.9 %) | – |
| 30 | 0.949 | 4 | 0.0795 | 0.0013 | 0.0747 (-6.0 %) | 0.0794 (-0.2 %) | – |
| 31 | 0.965 | 6 | 0.0725 | 0.0015 | 0.0702 (-3.2 %) | 0.0748 (+3.2 %) | – |
| 32 | 0.985 | 5 | 0.0680 | 0.0008 | 0.0657 (-3.4 %) | 0.0696 (+2.3 %) | – |
<!-- /evidence -->

The flat starting plane of the march in the throat does less harm than expected: the first tap behind the throat, a quarter of a
throat radius away, is 4 to 5 % low. The largest difference, 7 % at 1030 °R, stands at tap 27, where three tests scatter by as much.

## What was known before

The authors compared four of the tests with the same simplified formula and found it up to 80 % high in the throat region. The
direction and the size of the error were therefore no surprise. New are the numbers for all 44 tests, for every plug, with this library
and its property data. The wall pressure of the marched flow had not been compared with a measurement before.

## Limits

- Air at up to 1110 K. There is no combustion, no hydrogen and no radiation, and the walls are far colder than the gas.
- The tables were read twice, by programs and by eye, and their inner relations hold
  ([checks](result.json)). The owner of the repository has not confirmed them against the scan yet.
- The Prandtl number of the library's air is 0.75 at 830 K. The recovery factor that fits the printed values, about 0.88, belongs to
  0.68. With that value Bartz's formula would be 6 % higher still.
- One area ratio does not fit the drawing: plug F46 is printed with 2.41, and its position gives 2.31.
- The heat flux of test 305 at plug I18 is a misprint; the value follows from the coefficient.

## What changed in the library

The cooling model and the profile of prescribed wall temperature state this error with every result. The formula was not changed: a
factor fitted to these tests would be right for heated air in this nozzle and for nothing else.

## References

- [BACK-MASSIER-GIER-1965] L. H. Back, P. F. Massier and H. L. Gier, *Convective Heat Transfer in a Convergent-Divergent
  Nozzle*, JPL Technical Report 32-415, Revision 1, 1965. <https://ntrs.nasa.gov/citations/19650010083>
