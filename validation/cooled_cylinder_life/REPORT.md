# How long do cooled cylinders live?

NASA fired cylinders with cooled walls of copper, NARloy-Z and Amzirc at 41 bar with oxygen and hydrogen, 3.5 seconds per cycle, until coolant leaked into the chamber [NASA-TM-X-73665]. 17 of them carried
thermocouples. The [model](../../docs/WALL_LIFE.md) gets the measured temperatures and the metal tables of another report. Nothing is fitted. The [declaration](declaration.json) was committed before any cylinder was calculated.

## Outcome

**The declared limit is missed by far.** The limit asked for a life within a factor of three for 80 % of the cylinders. It holds for 7 of 16.
The cylinder that did not fail in 2044 cycles has a calculated life of 107.

<!-- evidence:cylinder-lives -->
| Cylinder | Metal | Hot side, K | Range of the difference, K | Cycles to failure | Rule (band) | Rule over measured | Necking | Fatigue, thinning stops |
|---|---|---|---|---|---|---|---|---|
| 19 | copper | 905 | 738 | 120 | 53 (46 … 56) | 0.44 | 53 | 55 |
| 22 | copper | 834 | 686 | 236 | 58 (51 … 66) | 0.25 | 58 | 65 |
| 23 | copper | 1045 | 893 | 150 | 38 (37 … 39) | 0.25 | 44 | 38 |
| 24 | copper | 978 | 815 | 168 | 45 (42 … 47) | 0.27 | 48 | 45 |
| 34 | copper | 823 | 729 | 210 | 56 (49 … 60) | 0.26 | 56 | 59 |
| 35 | copper | 746 | 544 | 220 | 74 (64 … 86) | 0.34 | 74 | 99 |
| 42 | copper | 1011 | 815 | 56 | 45 (42 … 46) | 0.80 | 47 | 45 |
| 43 | copper | 901 | 735 | 177 | 53 (46 … 57) | 0.30 | 53 | 56 |
| 48 | copper | 514 | 459 | over 2044 | 107 (93 … 120) | 0.05 | 107 | 158 |
| 27 | Amzirc | 668 | 565 | 944 | 1254 (1085 … 1416) | 1.33 | 50 | 1254 |
| 39 | Amzirc | 705 | 601 | 505 | 930 (820 … 1030) | 1.84 | 41 | 930 |
| 40 | Amzirc | 814 | 616 | 381 | 713 (628 … 804) | 1.87 | 35 | 713 |
| 44 | Amzirc | 1130 | 946 | 119 | 16 (15 … 16) | 0.13 | 16 | 122 |
| 45 | Amzirc | 762 | 655 | 340 | 624 (555 … 684) | 1.84 | 33 | 624 |
| 46 | Amzirc | 1023 | 832 | 106 | 19 (19 … 20) | 0.18 | 19 | 201 |
| 8 | NARloy-Z | 733 | 601 | 556 | 54 (50 … 57) | 0.10 | 54 | 336 |
| 9 | NARloy-Z | 890 | 732 | 688 | 39 (37 … 40) | 0.06 | 39 | 135 |
<!-- /evidence -->

The bands show what the unknown inputs can do: 10 to 20 %. They explain nothing of the difference. It is an error of the model.

## What is wrong

These points were found after the result.

- **The end of thinning.** For the two alloys that harden, the rule of the report decides between necking after some ten cycles and fatigue after several hundred. In all four cylinders in which it chose necking, that was wrong
  by a factor of 5 to 18. The fatigue life beside it lies within a factor of two of the measurement for all six Amzirc cylinders.
- **Copper.** In six of eight cylinders necking and fatigue both come two to four times too early. The strip thins by the same amount in every cycle in the model; real copper hardens while it bulges.
- **Cold walls.** Cylinder 48 stayed below 514 K and did not fail. The fatigue table was measured at 811 K, and copper at 500 K lives longer.
- **Scatter of the experiment.** Two copper cylinders with the same range of 815 K failed after 56 and 168 cycles. No model with these inputs can come closer to both than a factor of 1.7.

## What can be used

- **The order.** The rank correlation between calculated and measured life is 0.70. The model says which of two designs lives longer more often than not.
- **A lower bound, so far.** No cylinder lived shorter than half the life by the rule. This holds for these 17 cylinders and was read off after the result.
- The number itself is no prediction. `wall_life` attaches the warning `life_not_predictive` to every answer.
