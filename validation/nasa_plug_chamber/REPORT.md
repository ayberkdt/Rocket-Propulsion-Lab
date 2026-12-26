# Heat flux along a chamber whose wall is very cold

A water-cooled chamber of NASA with liquid oxygen and gaseous hydrogen at 41 bar [NASA-TP-3380-QUENTMEYER-RONCACE-1993]. The cooled wall is a straight tube. A body inside it makes the throat.
The heat flux was measured at 22 stations, the wall temperature at eleven: 0.15 to 0.24 times that of the gas. The [declaration](declaration.json) with its criteria was committed before
any heat flux of this chamber had been calculated.

The question was which closure of the [boundary layer](../../docs/NOZZLE_BOUNDARY_LAYER.md) holds at such a wall. They differ in the units in which they measure the thickness of the sublayer.

## Outcome

**Neither of the two declared closures can be recommended.**

- **Closure: `two_layer` is closer than `mixing_length`**, by 12 and 14 points for the two places where the layer may begin. Three points were asked for.
- **Level: not met.** `two_layer` lies 31 % below the measurement in the median. The limit was 20 %. `mixing_length`, then the default of the library, lies 43 % below it.

The correlation for a tube with the hydraulic diameter is 11 % high. Its constant was known from the report, so this says little.

<!-- evidence:plug-chamber-judged -->
| Model | The layer begins at | Values | Computed against measured, %, median (range) | Median of the distance, % |
|---|---|---|---|---|
| `two_layer` | injector face | 32 | -31 (-41 … -20) | 31 |
| `two_layer` | jump of the heat flux | 32 | -28 (-39 … -8.3) | 28 |
| `mixing_length` | injector face | 32 | -43 (-53 … -33) | 43 |
| `mixing_length` | jump of the heat flux | 32 | -41 (-49 … -31) | 41 |
| `two_layer_wall` | injector face | 32 | -9.0 (-26 … +6.6) | 9.0 |
| `two_layer_wall` | jump of the heat flux | 32 | -1.5 (-23 … +34) | 8.3 |
| pipe flow | – | 32 | +11 (-4.5 … +39) | 11 |
<!-- /evidence -->

Judged are stations 7 to 22 of both faceplates, from the place on where the report says that they agree.

## What this means for the library

A cooled wall designed with the old default would have been far too hot. The default was changed.

[NASA-TR-R-368-HARRIS-1971] names an alternative on the page that defines the sublayer of `two_layer`: density and viscosity of the wall instead of the local ones. It was added as `two_layer_wall`
**after the numbers above were known**. It follows the theory of Van Driest on cold plates and comes out 9 % low here in the median, 20 % low at the throat. In the heat-sink chamber of
[NASA TN D-6396](../nasa_heat_sink_layer/REPORT.md) it is 26 % high in the cylinder and 18 % high at the throat. That is an exploration. A third chamber, declared before, would have to confirm it.

## Along the tube

<!-- evidence:plug-chamber -->
| Station | x, cm | Place | Measured, MW/m² | Pipe flow over measured | `mixing_length` over measured | `two_layer` over measured | `two_layer`, from the jump on over measured | `two_layer_wall` over measured |
|---|---|---|---|---|---|---|---|---|
| 1 | -9.81 | burning | 4.2 | 8.41 | 8.11 | 9.96 | – | 15.47 |
| 2 | -8.86 | burning | 6.1 | 5.84 | 3.19 | 4.59 | – | 7.24 |
| 3 | -8.23 | burning | 9.3 | 3.76 | 1.90 | 2.74 | – | 4.21 |
| 4 | -7.59 | burning | 7.5 | 4.58 | 2.28 | 3.20 | – | 4.70 |
| 5 | -6.92 | burning | 23.5 | 1.44 | 0.72 | 0.97 | 1.79 | 1.38 |
| 6 | -6.26 | burning | 25.2 | 1.33 | 0.66 | 0.87 | 1.14 | 1.22 |
| 7 | -5.63 | chamber | 28.4 | 1.17 | 0.58 | 0.75 | 0.91 | 1.04 |
| 8 | -4.96 | chamber | 29.1 | 1.13 | 0.56 | 0.72 | 0.83 | 0.98 |
| 9 | -4.37 | chamber | 29.5 | 1.11 | 0.55 | 0.69 | 0.78 | 0.95 |
| 10 | -3.71 | chamber | 30.3 | 1.08 | 0.52 | 0.67 | 0.73 | 0.91 |
| 11 | -3.08 | convergent | 32.6 | 1.02 | 0.49 | 0.63 | 0.68 | 0.85 |
| 12 | -2.39 | convergent | 34.8 | 1.03 | 0.51 | 0.65 | 0.70 | 0.87 |
| 13 | -1.77 | convergent | 38.9 | 1.05 | 0.53 | 0.68 | 0.72 | 0.90 |
| 14 | -1.09 | convergent | 44.6 | 1.09 | 0.56 | 0.71 | 0.74 | 0.92 |
| 15 | -0.52 | convergent | 48.7 | 1.11 | 0.58 | 0.71 | 0.73 | 0.90 |
| 16 | 0.16 | throat | 53.0 | 1.02 | 0.55 | 0.64 | 0.66 | 0.80 |
| 17 | 0.81 | divergent | 48.5 | 1.00 | 0.54 | 0.62 | 0.64 | 0.78 |
| 18 | 1.44 | divergent | 39.0 | 1.14 | 0.60 | 0.69 | 0.71 | 0.90 |
| 19 | 2.08 | divergent | 34.6 | 1.17 | 0.60 | 0.70 | 0.71 | 0.91 |
| 20 | 2.67 | divergent | 32.2 | 1.16 | 0.59 | 0.69 | 0.70 | 0.90 |
| 21 | 3.33 | divergent | 27.2 | 1.27 | 0.63 | 0.75 | 0.76 | 0.99 |
| 22 | 3.92 | divergent | 24.7 | 1.31 | 0.64 | 0.76 | 0.78 | 1.00 |
<!-- /evidence -->

In front of station 5 nothing burns yet. The computed gas is hot from the injector on, so the ratios there mean nothing.

## Limits

- The two figures were read once from the page image. The largest heat flux of both faceplates and the wall temperature at the throat agree with the printed numbers within 1 %.
- The annulus is 13 mm wide in the chamber and 6 mm at the throat. The layer of the centre body and the turbulence of 70 jets of oxygen are not part of the model. Both raise the heat flux.
- Where the layer begins is not known. The jump of the heat flux as its beginning raises the result by 4 points in the median.
- The temperature of the gas is that of complete combustion times the square of the efficiency of the characteristic velocity, as in the report.

## References

[NASA-TP-3380-QUENTMEYER-RONCACE-1993], [NASA-TM-83207], [NASA-TR-R-368-HARRIS-1971], [NASA-CR-2742-STAN5]: full entries in [REFERENCES.md](../../docs/REFERENCES.md), pages in the declaration.
