# R-3 How should absorbers be tuned when the length of the flame is not known?

**The hypothesis is refuted, by two engines of a hundred.** It asked that tubes tuned 14 % above the first tangential mode raise the flame response needed for instability by at least 20 %, and by more than tubes
tuned to that mode, in 95 of 100 random engines under both assumptions about the cold streams. Both conditions are met in <!-- evidence:r3-met -->93 of 100 with locked and 97 of 100 with free streams<!-- /evidence -->.

**What holds without exception is the direction.** The higher tuning protects better in all 100 engines under both assumptions. The usual rule, tubes at the mode itself, comes out only for a chamber that is filled with
burned gas.

The [declaration](declaration.json) was committed before the calculation. This is a numerical study: no firing series with absorbers is public.

## What was calculated

One hundred engines with oxygen and methane, drawn at random, each with a ring of 36 quarter-wave tubes in a slot at the injector. The length of the flame is known to within -25 and +35 % only. The *factor* is the
smallest interaction index that sustains a first tangential mode, at the worst time lag and the worst of five flame lengths, over the same number without tubes.

<!-- evidence:r3-tuning -->
| Assumption | Tubes at 1T: factor, median (range) | Tubes 14 % above | Higher tuning is better | Both conditions met |
|---|---|---|---|---|
| streams and gas move together | 1.03 (0.94 … 1.16) | 1.46 (1.09 … 1.67) | 100 of 100 | 93 of 100 |
| gas flows around the streams | 1.16 (1.02 … 1.29) | 1.54 (1.09 … 1.84) | 100 of 100 | 97 of 100 |
| burned gas everywhere | 1.29 (1.06 … 1.66) | 1.12 (0.98 … 1.26) | 16 of 100 | – |
<!-- /evidence -->

Tubes at the mode itself gain 3 % in the median if streams and gas move together, and make some engines worse. The first twenty engines with eight tunings:

<!-- evidence:r3-best -->
| Tuning over 1T | 0.86 | 0.93 | 1.00 | 1.07 | 1.14 | 1.21 | 1.28 | 1.36 |
|---|---|---|---|---|---|---|---|---|
| streams and gas move together: median factor | 0.96 | 0.97 | 1.03 | 1.22 | 1.45 | 1.40 | 1.31 | 1.24 |
| best for so many engines |  |  |  |  | 11 | 6 | 3 |  |
| gas flows around the streams: median factor | 0.98 | 1.02 | 1.17 | 1.41 | 1.57 | 1.35 | 1.23 | 1.15 |
| best for so many engines |  |  |  | 4 | 15 | 1 |  |  |
| burned gas everywhere: median factor | 1.04 | 1.14 | 1.29 | 1.37 | 1.12 | 1.05 | 1.03 | 1.01 |
| best for so many engines |  |  | 5 | 13 | 2 |  |  |  |
<!-- /evidence -->

## It is the layered gas and not the unknown flame

This question came up with the result and is not in the declaration. If the length of the flame is known exactly:

<!-- evidence:r3-known -->
| Assumption | Tubes at 1T: factor, median (range) | Tubes 14 % above | Higher tuning is better |
|---|---|---|---|
| streams and gas move together | 1.16 (1.00 … 1.39) | 1.57 (1.26 … 2.14) | 100 of 100 |
| gas flows around the streams | 1.23 (1.03 … 1.46) | 1.58 (1.17 … 2.04) | 100 of 100 |
| burned gas everywhere | 1.34 (1.14 … 1.90) | 1.12 (0.96 … 1.25) | 6 of 100 |
<!-- /evidence -->

The higher tuning is still better in every engine with layered gas. So the reason is not that the frequency is uncertain; for all flame lengths it stays within 7 % of its nominal value. What differs from a chamber with
burned gas everywhere is the cold gas at the injector, where the tubes sit.

## Which engines gain less than 20 %

Also found afterwards, with limits that were chosen after looking at the engines that failed:

<!-- evidence:r3-groups -->
| Engines | Meet both conditions, streams locked | Streams free |
|---|---|---|
| methane below 250 K and chamber above 5.5 MPa | 14 of 20 | 17 of 20 |
| all others | 79 of 80 | 80 of 80 |
<!-- /evidence -->

Nine of the ten failures have methane that is dense as it enters.

## The rule and its range

For oxygen and gaseous methane, with quarter-wave tubes at the injector face: **tune them about 14 % above the first tangential mode that is calculated with the nominal flame.** If streams and gas move together, 21 % is
nearly as good and 7 % loses half of the gain. If the gas flows around the streams, 7 % loses a quarter of it and 21 % more than a third. Expect a gain below 20 % if the methane is colder than about 250 K at more than 5.5 MPa.

It is not shown for other propellants, for tubes away from the injector or for resonators with a neck, and not for a chamber whose frequency was measured instead of calculated.

## Checks

- With burned gas everywhere the usual rule has to come out, otherwise the study would have stopped. Tubes at the mode are better in 84 of 100 engines, and the best of eight tunings is 7 % above it.
- A second program solves the complete linearised Euler equations for the first five engines. At the limit of stability that the library gives, it has to find a mode that neither grows nor decays. The declaration allowed 5 % of the damping:

<!-- evidence:r3-second -->
| Chamber | Limits tried | Largest growth left, % of the damping | Largest difference of the frequency, % |
|---|---|---|---|
| no tubes | 15 | 3.54 | 0.579 |
| tubes at 1T | 15 | 2.71 | 0.427 |
| tubes 14 % above | 15 | 1.88 | 0.449 |
<!-- /evidence -->

## Limits

- Whether cold streams move with the gas or are passed by it is open ([R-2](../r2_common_motion/NOTE.md)). The two assumptions are the limits; the result holds for both.
- One shape of tubes, one loss coefficient and one amplitude (1 % of the chamber pressure). The flame answers the local pressure with an interaction index and a time lag.
- An earlier exploration with 31 calculations had shown the same direction. The hypothesis was written from it, so only its size and its share were open.
- Only first tangential modes are looked at. What the tubes do to other modes was not calculated.

Repeat with `PYTHONPATH=src python -m research.r3_absorber_tuning.study run` (about two hours on two cores), `… study afterwards` (ten minutes) and `python -m research.r3_absorber_tuning.second_solver`. `… study check` compares the stored
result with declaration and code. After a change of the library `… study confirm` calculates every tenth engine again; if the numbers are the same, `result.json` belongs to the new code and names the part that was repeated (`confirmed`).
