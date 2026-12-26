# Density of liquid blends of natural gas components

The National Bureau of Standards weighed a body in liquid blends of methane, ethane, propane and nitrogen at their boiling point: 101 states of 21 blends, with a stated error of 0.16 % [NBS-MONOGRAPH-172].
The [mixture model](../../docs/FLUID_MIXTURES.md) gets temperature and composition. The [declaration](declaration.json) was committed before any state was calculated.

## Outcome

**The declared limit holds.** All 47 states of blends with at least 60 % methane lie within 0.27 %; the limit asked for 0.5 %. The same blends taken for pure methane, as the library did until now, come out 3 to 23 % too light.

<!-- evidence:blend-densities -->
| Mole fractions | K | Density, % | Density as methane, % | Bubble pressure, % |
|---|---|---|---|---|
| 0.952 CH₄, 0.0475 N₂ | 105 to 140 | -0.12 (-0.14 … -0.03) | -3.0 (-3.2 … -2.6) | -0.1 (-2.1 … +2.4) |
| 0.697 CH₄, 0.303 N₂ | 100 to 120 | -0.09 (-0.12 … -0.06) | -16.2 (-17.0 … -15.2) | -0.3 (-0.6 … +0.3) |
| 0.508 CH₄, 0.492 N₂ | 95 to 130 | -0.06 (-0.16 … -0.02) | – | -1.0 (-1.5 … -0.6) |
| 0.941 C₂H₆, 0.0593 N₂ | 105 to 120 | -0.12 (-0.16 … -0.09) | – | +7.9 (+5.3 … +8.9) |
| 0.98 C₃H₈, 0.0201 N₂ | 110 to 115 | -0.10 (-0.11 … -0.09) | – | -1.5 (-8.9 … +5.9) |
| 0.962 C₃H₈, 0.0379 N₂ | 105 to 110 | -0.14 (-0.15 … -0.13) | – | +14.2 (+5.3 … +23.1) |
| 0.933 C₃H₈, 0.0674 N₂ | 100 to 105 | -0.27 (-0.35 … -0.20) | – | +30.2 (+20.6 … +39.7) |
| 0.645 C₂H₆, 0.355 CH₄ | 105 to 130 | +0.10 (+0.01 … +0.16) | – | -0.0 (-0.9 … +0.5) |
| 0.507 C₂H₆, 0.493 CH₄ | 105 to 140 | -0.04 (-0.06 … +0.01) | – | -0.2 (-2.7 … +0.5) |
| 0.68 CH₄, 0.32 C₂H₆ | 105 to 130 | -0.07 (-0.15 … -0.05) | -17.1 (-18.3 … -16.2) | -0.7 (-1.1 … -0.4) |
| 0.705 C₃H₈, 0.295 CH₄ | 105 to 110 | +0.09 (+0.07 … +0.11) | – | +3.5 (+3.4 … +3.5) |
| 0.504 C₃H₈, 0.496 CH₄ | 105 to 130 | +0.14 (+0.11 … +0.15) | – | +3.2 (+2.8 … +3.5) |
| 0.749 CH₄, 0.251 C₃H₈ | 105 to 130 | +0.08 (+0.06 … +0.11) | -21.4 (-22.7 … -20.3) | +0.2 (-0.5 … +0.7) |
| 0.858 CH₄, 0.142 C₃H₈ | 105 to 130 | -0.04 (-0.08 … +0.02) | -14.4 (-15.4 … -13.6) | -1.7 (-2.1 … -1.6) |
| 0.501 C₂H₆, 0.499 C₃H₈ | 105 to 125 | +0.07 (-0.04 … +0.12) | – | – |
| 0.344 C₃H₈, 0.342 CH₄, 0.314 C₂H₆ | 110 to 125 | +0.19 (+0.15 … +0.25) | – | -2.6 (-3.9 … -2.0) |
| 0.803 CH₄, 0.099 C₂H₆, 0.0981 C₃H₈ | 105 to 120 | -0.04 (-0.10 … -0.02) | -14.9 (-15.5 … -14.4) | -0.4 (-0.8 … +0.3) |
| 0.341 CH₄, 0.338 N₂, 0.321 C₂H₆ | 105 to 115 | -0.53 (-0.58 … -0.42) | – | -0.4 (-2.6 … +0.8) |
| 0.67 CH₄, 0.166 C₂H₆, 0.164 N₂ | 105 to 120 | -0.24 (-0.27 … -0.22) | -18.0 (-18.2 … -17.8) | +0.9 (+0.4 … +1.4) |
| 0.798 CH₄, 0.103 C₃H₈, 0.0995 N₂ | 105 to 120 | -0.15 (-0.19 … -0.11) | -15.7 (-16.0 … -15.5) | -1.4 (-4.8 … +2.5) |
| 0.853 CH₄, 0.0507 C₃H₈, 0.0484 N₂, 0.0483 C₂H₆ | 105 to 120 | -0.06 (-0.09 … -0.05) | -11.1 (-11.5 … -10.9) | +0.2 (-0.0 … +0.9) |
<!-- /evidence -->

- The largest differences belong to blends with much nitrogen and ethane together, up to 0.58 %, and lie outside the stated error. No fuel looks like that.
- The pressure at which a blend begins to boil agrees within 5 % for the fuels. For ethane or propane with a few per cent of nitrogen it is up to 40 % too high. There the pressure is that of the dissolved nitrogen alone, and
  the constants of these pairs were fitted to little data. The report calls its pressures approximate.

## What this shows and what not

GERG-2008 was fitted to measurements of this kind, very likely to these. So the comparison tests the constants and the program, not the power of the model to predict a new blend. It shows that the density of a natural gas
fuel can be trusted to a few tenths of a per cent between 95 and 140 K at low pressure. It says nothing about high pressure, sound speed or heat capacity.
