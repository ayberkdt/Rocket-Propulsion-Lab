# R-1 How far does a calibrated low-order stability model carry?

**The hypothesis is refuted, and the test could hardly have supported it.** The model covers the measured growth rate at four of five lengths, with a term for
its own error and without. The same rule, applied to invented combustors whose model is wrong, sees that in 3 to 9 of 100. Eight tests at five lengths are too few to tell an error of the
model from the scatter of the tests.

Three things hold all the same:

- **The model predicts better than a rule without physics.** Its mean score is about half of that of a smooth curve through the other lengths.
- **The time lag is not determined.** A lag that is longer by one period of the mode fits as well as the short one.
- **The flame length of one combustor does not carry over to another**, whether it is kept as a share of the length, in millimetres or in chamber radii.

The [declaration](declaration.json) was committed before the calculation. The question, the rule and what was known before stand there.

## The question

The combustor CVRC of Purdue University was fired with five lengths of its oxidizer post. A low-order model with three unknown numbers is calibrated on four lengths and
predicts the growth rate at the fifth. The hypothesis was that the interval of the plain model is too narrow (at most three of five lengths covered), and that a term for the
error of the model repairs it (at least four).

## Every length left out once

Median and 95 % interval of a new test, in 1/s:

<!-- evidence:r1-left-out -->
| Left out | Measured | Model | Model and its error | Mean of the others | Smooth curve | Straight line |
|---|---|---|---|---|---|---|
| 190.5 mm | no growth seen | 55 (-123 … 231) | 48 (-174 … 259) | 186 (-110 … 476) | 186 (-145 … 497) | 55 |
| 165.1 mm | 148, 165 | 127 (-175 … 398) | 109 (-306 … 430) | 128 (-528 … 699) | 96 (-694 … 659) | 265 |
| 139.7 mm | 247, 270 | 230 (-51 … 497) | 234 (-128 … 595) | 103 (-467 … 598) | 135 (-466 … 739) | 193 |
| 101.6 mm | 179, 318 | 150 (6 … 309) **misses** | 129 (-9 … 262) **misses** | 94 (-438 … 558) | 66 (-212 … 343) | 68 |
| 95.3 mm | 37 | 174 (1 … 349) | 183 (3 … 361) | 159 (-377 … 621) | 221 (-107 … 520) | 247 |
<!-- /evidence -->

The plain model misses one test, 318 1/s at 101.6 mm, by 9 1/s. Finer grids keep the upper end between 308 and 309 1/s. The intervals are wide: at three of five lengths they do not even
fix the sign of the growth rate.

Continuous ranked probability score, lower is better:

<!-- evidence:r1-scores -->
| Left out | Model | Model and its error | Mean of the others | Smooth curve |
|---|---|---|---|---|
| 190.5 mm | 32 | 28 | 123 | 120 |
| 165.1 mm | 31 | 40 | 55 | 64 |
| 139.7 mm | 29 | 34 | 96 | 80 |
| 101.6 mm | 76 | 95 | 102 | 132 |
| 95.3 mm | 96 | 104 | 76 | 120 |
| **mean** | **53** | **60** | **90** | **103** |
<!-- /evidence -->

The model wins at four of five lengths. The term for its error makes it slightly worse. At 95.3 mm, where the measured rate drops, the mean of the other lengths is closer than any model.

## Fitted to all tests

This was added when the result was known. A model that is fitted to all eight tests says what a new test at each length would give, in 1/s:

<!-- evidence:r1-fit-to-all -->
| Length | Measured | New test, model | New test, model and its error |
|---|---|---|---|
| 190.5 mm | no growth seen | 30 (-173 … 225) | -1 (-270 … 199) |
| 165.1 mm | 148, 165 | 145 (-55 … 336) | 144 (-50 … 328) |
| 139.7 mm | 247, 270 | 240 (41 … 428) | 247 (54 … 431) |
| 101.6 mm | 179, 318 | 196 (-7 … 397) | 203 (8 … 392) |
| 95.3 mm | 37 | 136 (-67 … 342) | 124 (-74 … 327) |
<!-- /evidence -->

Every test lies inside its interval: what the model cannot follow, the calibration takes for scatter. The tension is between two neighbours. The fall of the rate from 101.6 to 95.3 mm,
<!-- evidence:r1-fall -->212 1/s between the means, comes out at least as large in 6 % of repeated campaigns, 9 % with the error of the model<!-- /evidence -->. That is unusual and no contradiction. So this check does not reject the model either, and it would take the scatter of repeated firings to do so.

## Why the answer hangs on the scatter

The source does not say how much two equal tests differ. Three pairs of tests differ by 17, 23 and 140 1/s, and the calibration has to infer the scatter from them. If it were known:

<!-- evidence:r1-scatter -->
| Scatter of a test, 1/s | Covered by the model | Covered with its error | Hypothesis | Score of the model | with its error | Smooth curve |
|---|---|---|---|---|---|---|
| 5 | 1 of 5 | 3 of 5 | fails | 59 | 67 | 122 |
| 10 | 2 of 5 | 3 of 5 | fails | 53 | 73 | 113 |
| 15 | 3 of 5 | 3 of 5 | fails | 51 | 74 | 113 |
| 20 | 3 of 5 | 3 of 5 | fails | 50 | 73 | 116 |
| 30 | 3 of 5 | 3 of 5 | fails | 50 | 67 | 118 |
| 40 | 3 of 5 | 3 of 5 | fails | 50 | 60 | 115 |
| 60 | 4 of 5 | 4 of 5 | fails | 48 | 54 | 109 |
| 80 | 5 of 5 | 5 of 5 | fails | 48 | 53 | 99 |
| 100 | 5 of 5 | 5 of 5 | fails | 48 | 53 | 93 |
| 150 | 5 of 5 | 5 of 5 | fails | 53 | 59 | 88 |
<!-- /evidence -->

With a small scatter the plain model covers one to three lengths, as the hypothesis says. But the term for the error does not repair it: four other lengths do not teach it how wrong the model is at the
fifth. With a large scatter both cover everything.

## What the rule can see

One hundred invented combustors for each case, built from the same model with the same tests:

<!-- evidence:r1-synthetic -->
| Invented combustors | Index held | Lag held | Temperature held | Rates covered by the model, % | with its error, % | Rule says 'supported' |
|---|---|---|---|---|---|---|
| large scatter | 92 of 100 | 92 of 100 | 94 of 100 | 91 | 87 | 2 of 100 |
| small scatter | 97 of 100 | 94 of 100 | 95 of 100 | 92 | 92 | 1 of 100 |
| large scatter, wrong model | 76 of 100 | 74 of 100 | 81 of 100 | 86 | 80 | 3 of 100 |
| small scatter, wrong model | 59 of 100 | 70 of 100 | 65 of 100 | 84 | 82 | 9 of 100 |
<!-- /evidence -->

- **The method is sound.** Without an error of the model each parameter lies in its 95 % interval in 92 to 97 of 100 combustors; the declaration asked for 88.
  The share of covered rates is a little below 95 % because both tests of a length have to lie inside.
- **The rule is blind.** With an error of 100 1/s in the model it says "supported" in 3 and 9 of 100 combustors, with none in 2 and 1.

So a refuted hypothesis says little here. A test that can see the effect needs the scatter of repeated firings, to about 20 1/s, and more lengths.

## What the tests determine

<!-- evidence:r1-parameters -->
| Left out | From | Interaction index | Time lag, ms | Gas, K |
|---|---|---|---|---|
| none | model | 1.88 … 6.16 | 0.266 … 0.995 | 1609 … 2279 |
|  | model and its error | 1.70 … 6.38 | 0.259 … 0.995 | 1587 … 2333 |
|  | profile likelihood | 1.86 … 4.01 | 0.268 … 0.995 | 1821 … 2262 |
| 190.5 mm | model | 2.05 … 6.60 | 0.268 … 0.995 | 1566 … 2199 |
|  | model and its error | 1.92 … 6.66 | 0.259 … 0.995 | 1548 … 2250 |
|  | profile likelihood | 1.95 … 6.90 | 0.267 … 0.995 | 1535 … 2237 |
| 165.1 mm | model | 1.65 … 6.23 | 0.267 … 0.995 | 1600 … 2400 |
|  | model and its error | 1.40 … 6.40 | 0.255 … 0.995 | 1580 … 2478 |
|  | profile likelihood | 1.63 … 4.01 | 0.266 … 0.995 | 1829 … 2397 |
| 139.7 mm | model | 1.74 … 6.30 | 0.266 … 0.995 | 1593 … 2324 |
|  | model and its error | 1.52 … 6.46 | 0.253 … 0.995 | 1571 … 2417 |
|  | profile likelihood | 1.80 … 4.10 | 0.266 … 0.995 | 1800 … 2297 |
| 101.6 mm | model | 1.93 … 6.03 | 0.242 … 0.995 | 1591 … 2231 |
|  | model and its error | 1.55 … 6.31 | 0.236 … 0.995 | 1553 … 2325 |
|  | profile likelihood | 2.10 … 2.30 | 0.241 … 0.280 | 2049 … 2141 |
| 95.3 mm | model | 1.95 … 6.44 | 0.263 … 0.994 | 1622 … 2299 |
|  | model and its error | 1.87 … 6.55 | 0.260 … 0.994 | 1613 … 2348 |
|  | profile likelihood | 2.04 … 2.32 | 0.267 … 0.293 | 2136 … 2270 |
<!-- /evidence -->

The interval of the lag reaches to the end of the allowed range, 1 ms. It consists of two separate ranges, which was looked at only after the result was known:

<!-- evidence:r1-lags -->
| From | Time lag, ms | Probability | Interaction index | Gas, K |
|---|---|---|---|---|
| model | 0.26 … 0.31 | 33 % | 1.8 … 2.4 | 2059 … 2319 |
| model | 0.94 … 0.99 | 67 % | 2.6 … 6.4 | 1592 … 2089 |
| model and its error | 0.25 … 0.32 | 34 % | 1.6 … 2.6 | 1998 … 2388 |
| model and its error | 0.92 … 0.99 | 66 % | 2.2 … 6.6 | 1570 … 2169 |
<!-- /evidence -->

The two lags differ by 0.7 ms, about one period of the mode at 1300 Hz. The best fits of [the validation](../../validation/cvrc/REPORT.md) all have the short one. The tests alone do not choose it.

## A third combustor

NASA fired a chamber of 5.66 in diameter with 40 swirl elements for liquid oxygen and liquid methane and found the first tangential mode near 4500 Hz [HULKA-JONES-LOXCH4]. The flame length that the BKD needs with
natural gas is carried over in three ways, for a range of the values that the source does not state:

<!-- evidence:r1-third -->
| Carried over | First tangential mode, Hz | 4500 Hz inside |
|---|---|---|
| flame of the BKD, as a share of the chamber length | 2953 … 3340 | no |
| flame of the BKD, in millimetres | 3421 … 3614 | no |
| flame of the BKD, in chamber radii | 2835 … 3069 | no |
| burned gas everywhere, no flame length | 5028 … 5346 |  |
<!-- /evidence -->

The measured frequency lies above all three and below uniform gas. This flame is shorter than each rule says, or its cold gas is less dense. A different injector, a swirl element instead of a shear element, is an obvious reason.

## Numerics

- Interpolated modes agree with the library within 0.005 Hz and 0.003 1/s at 40 sets of parameters.
- Half the points in each direction move an end of an interval by up to 3.3 % of its width. The declaration allowed 3 %. No decision depends on it.
- With a wider prior for the error of the model the decision and the order of the scores stay the same.

## Limits

- One combustor with one element. Its growth rates were read by the authors from pressure records; how, and how exactly, is not stated.
- The misses of the best fits at 95.3 and 101.6 mm were known before from the validation. The intervals were not.
- Five lengths allow no test of significance between the scores.
- The third combustor was added after the first version of the declaration and before any calculation. Its chamber pressure, mixture ratio and contraction ratio are not stated in the source.

Repeat with `PYTHONPATH=src python -m research.r1_transfer.study run` (about an hour on two cores), then `… study afterwards`. `… study check` compares the stored result with declaration, data and code. After a change of the library `… study confirm` calculates
the modes of all parameter sets and the ten declared predictions again (ten minutes); if the numbers are the same, `result.json` belongs to the new code and names the part that was repeated (`confirmed`).
`tests/test_research_transfer.py` checks the closed forms of the calibration against sums.
