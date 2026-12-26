# When an engine with 421 coaxial elements begins to screech

NASA fired an engine of 89 kN with liquid oxygen and hydrogen and cooled the hydrogen until the first tangential mode began to oscillate. The hydrogen temperature at that moment is the measured quantity. There are 13 injectors with other bores of
the oxygen tube and the hydrogen annulus [NASA-TN-D-3373-WANHAINEN-1966], and one of them at other pressures and contraction ratios [NASA-TN-D-4733-WANHAINEN-1968]: 152 firings, 118 of them with a transition. The question is not how well a
model can be fitted, but how well it foretells injectors that it has not seen. The [declaration](declaration.json) was committed before the calculation.

## Outcome

**No model is general.** The declared limit asks for 80 % of the unseen transitions within 20 %, separately for the injectors and for the operating points, with constants from one injector. No model meets it for both.

<!-- evidence:screech-models -->
| Model | Constants from one injector: other injectors | The same injector at other pressures and contraction ratios | Constants from all injectors but the one asked for | Firings without a transition on the right side |
|---|---|---|---|---|
| velocity ratio | 56 of 63 | 15 of 39 | 70 of 79 | 22 of 34 |
| correlation | 43 of 63 | 36 of 39 | 62 of 79 | 17 of 34 |
| feed coupling | 20 of 63 | 26 of 39 | 14 of 79 | 27 of 34 |
| chamber | 4 of 63 | 15 of 39 | 25 of 79 | 29 of 34 |
<!-- /evidence -->

- `velocity ratio`: the hydrogen is 6.5 times as fast as the oxygen. NASA's first rule holds for the injectors and fails for the operating points.
- `correlation`: a constant `u_H D_O^1.25/(O/F)^(1/2)`. NASA's second rule holds for the operating points and fails for the injectors. Its exponents were fitted to these firings by its authors, so it had an advantage.
- `feed coupling`: the sum of responses of Feiler and Heidmann [NASA-TN-D-4040-FEILER-HEIDMANN-1967] with one fitted time lag.
- `chamber`: the first tangential mode of this library with the nozzle, the same coupling of the hydrogen and drops of oxygen, with two fitted constants, the time lag of the hydrogen and the half-life of the drops.

The two models with physics in them are worse than the two empirical rules.

<!-- evidence:screech-injectors -->
| Injector: oxygen bore / hydrogen bore, or contraction ratio | Transitions | Hydrogen temperature, K | velocity ratio | correlation | feed coupling | chamber |
|---|---|---|---|---|---|---|
| 0.052 / 0.134 in | 2 | 36 to 36 | 1.01 | 1.01 | 0.78 | 0.78 |
| 0.052 / 0.141 in | 10 | 36 to 40 | 1.01 | 1.01 | 0.91 | 0.75 |
| 0.052 / 0.172 in | 16 | 49 to 86 | 1.00 | 1.00 | 0.97 | 0.98 |
| 0.0635 / 0.172 in | 6 | 48 to 64 | 0.95 | 1.07 | 1.18 | 1.21 |
| 0.0635 / 0.204 in | 5 | 78 to 107 | 1.05 | 1.14 | 1.20 | 1.76 |
| 0.081 / 0.141 in | 1 | 37 to 37 | 0.99 | 1.05 | 0.97 | 0.89 |
| 0.081 / 0.172 in | 10 | 40 to 58 | 0.93 | 1.15 | 1.52 | 1.72 |
| 0.081 / 0.204 in | 8 | 50 to 73 | 1.01 | 1.38 | 1.67 | 2.56 |
| 0.081 / 0.172 in, tapered | 7 | 40 to 56 | 0.95 | 1.15 | 1.53 | 1.76 |
| 0.110 / 0.172 in, tapered | 5 | 37 to 40 | 0.95 | 1.08 | 1.68 | 1.79 |
| 0.110 / 0.172 in, counterbored | 4 | 35 to 48 | 0.88 | 1.10 | 1.56 | 1.92 |
| 0.052 / 0.172 in, recessed | 5 | 41 to 54 | 1.79 | 1.85 | 1.83 | 2.00 |
| contraction ratio 1.5 | 10 | 56 to 82 | 1.06 | 0.97 | 0.90 | 0.80 |
| contraction ratio 1.9 | 10 | 62 to 88 | 0.66 | 0.95 | 1.05 | 1.05 |
| contraction ratio 3.0 | 13 | 72 to 145 | 0.74 | 1.03 | 1.43 | 2.04 |
| contraction ratio 4.5 | 6 | 97 to 197 | 0.58 | 1.18 | 1.32 | 2.67 |
<!-- /evidence -->

The columns on the right give computed over measured temperature, median over the transitions.

## What this shows and what not

- Where the chamber model fails is systematic: larger oxygen tubes were far more stable than it says, by a factor of 1.7 to 2.6 in the temperature. Its drops grow with the bore to the power 3/2, which weakens their driving, but the hydrogen still
  drives. In the engine something about the hydrogen must weaken with the bore too, such as the time until it burns. The reports have no measurement of it.
- The recessed injector is missed by all four, by a factor of 1.8 to 2.0. None of them knows where the propellants meet.
- With constants from all injectors but one, the feed coupling gets worse and the chamber model better, and both stay below a third. More fitting does not repair them.
- That the fitted lag of the chamber model is 140 microseconds, near half a period of 3400 Hz, says only that the driving needs such a lag. It is not a measured burning time.
- After this result the firings were searched for a simpler rule. The search and its blind test are a [case of their own](../nasa_screech_elements/REPORT.md).

## Numbers

Typed from the page images. The oxygen velocity printed in each row gives the same density of oxygen, 1206 kg/m³, in all of them, which checks flows and bores. One flow is a misprint and one mixture ratio does not fit its flows; both are named in the
[data](data/tests.json). The firings with warmed oxygen are left out because their authors found that injector changed.
