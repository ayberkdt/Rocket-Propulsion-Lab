# R-6 Does a coaxial flame answer pressure as its entrainment says?

**The hypothesis is refuted.** The whole flame does not answer in phase with the pressure, and the model does not know which operating points are stable. It does not enter the library.

The [declaration](declaration.json) and the [predictions](registration.json) were committed before the results of the main source had been opened. The author of this study knew the set-up of the
tests, their frequencies and which of them were stable.

## The idea

The length of a coaxial flame follows from the fuel that the oxygen draws in ([guide](../../docs/COAXIAL_FLAME.md)). The same picture gives an answer to a sound wave without a further number: pressure compresses the outer stream and
the gas of the flame, and more fuel is drawn in at once. For the flames of this study the gain is 0.98 to 1.18 and the phase is zero, at every frequency above a few hertz.

## One element, combustor BKN

The source gives the phase of the blue light of the whole flame over the pressure at the first longitudinal mode [MARTIN-2025-BKN-FTF]. Gains are printed only relative to their largest value, so that part of the declaration could not be tested.

<!-- evidence:r6-phases -->
| Load point | 1L, Hz | Gain, predicted | Phase, predicted, deg | Phase, measured, deg | Printed time lag, ms | Phase from it, deg |
|---|---|---|---|---|---|---|
| H2 2 | 2425 | 1.13 | 0 | not coherent | 0.025 ± 0.05 | -22 |
| CNG 1 | 1310 | 1.14 | 0 | -49 | 0.1 ± 0.1 | -47 |
| LNG 1 | 815 | 1.09 | 0 | -53 | 0.15 ± 0.05 | -44 |
| LNG 2 | 806 | 1.06 | 0 | -52 | 0.12 ± 0.05 | -35 |
| LNG 3 | 920 | 1.16 | 0 | -2 | 0.17 ± 0.1 | -56 |
| LNG 4 | 830 | 1.18 | 0 | not coherent | 0.2 ± 0.1 | -60 |
<!-- /evidence -->

The declaration wanted five of six phases within 45 degrees. Of the four that can be read one is. The time lags that the source prints for all six points put three of six within the limit. The light follows the pressure
by 0.1 to 0.2 ms with natural gas and by 0.03 ms with hydrogen. This lag is what the model leaves out: the fuel that is drawn in needs time to mix and burn.

In the first 60 mm behind the injector the light follows by 0 to 21 degrees at the unstable points. The picture is closest to the truth there.

## 42 elements, combustor BKD

The gain of the model over the gain that the first tangential mode needs before it grows should put the five load points in order [ARMBRUSTER-2020-BKD].

<!-- evidence:r6-order -->
| Load point | In the test | Gain of the flame | Gain that 1T needs | Ratio |
|---|---|---|---|---|
| LP4 | unstable | 0.986 | 0.786 | 1.255 |
| LP5 | semi-unstable | 0.983 | 0.775 | 1.269 |
| LP6 | stable | 0.993 | 0.781 | 1.271 |
| LP2 | semi-unstable | 1.006 | 0.791 | 1.272 |
| LP1 | stable | 1.006 | 0.766 | 1.313 |
<!-- /evidence -->

All five would be unstable, and the really unstable point comes out as the safest one. The model has nothing that tells these points apart.

## What follows

- An answer in phase is not a safe assumption for the stability of a coaxial flame, and neither is one without a lag. The chamber model keeps its interaction index and time lag as inputs.
- The printed lags are the first ones for the library that were measured on a single coaxial element at high pressure. They stand in the [data set](../../data/README.md).
- A next model would need the time of mixing. The product of lag and frequency in this source would test it, but its gains cannot.

## Repeat it

```powershell
$env:PYTHONPATH = "src"
python -m research.r6_coaxial_response.study run
python -m research.r6_coaxial_response.study check
```
