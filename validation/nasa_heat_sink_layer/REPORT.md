# Heat transfer along a chamber with oxygen and hydrogen, from its boundary layer

A heat-sink chamber of NASA with liquid oxygen and gaseous hydrogen at 20 bar [NASA-TN-D-6396-SCHACHT-QUENTMEYER-1971]. The heat flux comes from a boundary layer that begins at the injector and marches to the exit.
Nothing is fitted. The [declaration](declaration.json) with its criteria was committed before the calculation.

## Outcome

**One of two criteria is met.**

- **Level: met.** The median over twelve stations is 5 % above the measurement; Bartz's formula is 54 % above it. At the throat the five readings come out between 13 % low and 9 % high.
- **Shape: not met.** The ratio of computed to measured heat transfer spreads by a factor of 1.97 along the wall, that of Bartz's formula by 1.82.

The layer is a third too low at the injector and a third too high just behind the throat. Bartz's formula is right at the injector and grows wrong from there on.

## Afterwards: the closure

The first version of this report blamed the jets that still burn and mix in the cylinder. **That was at least partly wrong.** The wall there has only 0.15 to 0.18 times the temperature of the gas, and the
closures of the layer differ most at such a wall. With the sublayer in local units (`two_layer`) the cylinder comes out 12 % low instead of 35 %, with that in units of the wall (`two_layer_wall`) 26 %
high. The distribution is better than that of Bartz's formula with both. These two were calculated after the outcome above was known and do not change it. The reason to look was a second chamber,
in which the closure of this declaration came out 43 % low ([report](../nasa_plug_chamber/REPORT.md)).

## Along the wall

<!-- evidence:heat-sink-layer -->
| Station | Measured constant | Bartz over measured | `mixing_length`, equilibrium | `mixing_length`, frozen | `two_layer` | `two_layer_wall` |
|---|---|---|---|---|---|---|
| 1 | 0.0267 | 1.02 | 0.67 | 0.63 | 0.86 | 1.20 |
| 2 | 0.0223 | 1.22 | 0.70 | 0.67 | 0.90 | 1.25 |
| 3 | 0.0191 | 1.42 | 0.79 | 0.76 | 1.03 | 1.38 |
| 4 | 0.0207 | 1.27 | 0.79 | 0.74 | 0.92 | 1.08 |
| 5 | 0.0198 | 1.30 | 0.84 | 0.78 | 0.94 | 1.05 |
| 6 | 0.0171 | 1.48 | 1.00 | 0.92 | 1.05 | 1.13 |
| 7 | 0.0159 | 1.60 | 1.12 | 1.02 | 1.14 | 1.21 |
| 9 | 0.0152 | 1.70 | 1.21 | 1.09 | 1.22 | 1.32 |
| 10 | 0.0145 | 1.83 | 1.31 | 1.18 | 1.33 | 1.46 |
| 11 | 0.0148 | 1.83 | 1.30 | 1.17 | 1.32 | 1.48 |
| 12 | 0.0163 | 1.83 | 1.17 | 1.05 | 1.25 | 1.50 |
| 13 | 0.0171 | 1.86 | 1.09 | 0.98 | 1.21 | 1.50 |
<!-- /evidence -->

The columns `mixing_length` belong to the declaration, the last two to the exploration. Stations 1 to 3 belong to the cylinder, 4 to 7 to the convergent part, 9 to 13 to the divergent one. The constant is that of the correlation in the report, `St Pr^0.7 Re^0.2`.

## Five readings

<!-- evidence:heat-sink-layer-readings -->
| Place | Reading | Measured, kW/(m² K) | `mixing_length`, equilibrium | `mixing_length`, frozen | `two_layer` | `two_layer_wall` |
|---|---|---|---|---|---|---|
| cylinder | 24 | 2.35 | 0.65 | 0.60 | 0.88 | 1.28 |
| cylinder | 27 | 2.54 | 0.62 | 0.56 | 0.82 | 1.19 |
| cylinder | 30 | 2.51 | 0.61 | 0.56 | 0.82 | 1.19 |
| cylinder | 34 | 2.29 | 0.67 | 0.61 | 0.91 | 1.32 |
| cylinder | 37 | 2.42 | 0.73 | 0.71 | 0.93 | 1.26 |
| throat | 24 | 7.15 | 1.02 | 0.88 | 1.09 | 1.21 |
| throat | 27 | 8.19 | 0.92 | 0.77 | 0.95 | 1.03 |
| throat | 30 | 8.52 | 0.87 | 0.73 | 0.91 | 0.97 |
| throat | 34 | 6.66 | 1.09 | 0.94 | 1.18 | 1.32 |
| throat | 37 | 7.01 | 1.09 | 1.02 | 1.10 | 1.18 |
<!-- /evidence -->

## Limits

- The gas is in equilibrium and completely burned at the injector. Frozen composition lowers the flux by 5 to 10 % along the wall and by 6 to 16 % at the throat in the five readings.
- The wall temperature between the plugs is interpolated.
- Two numbers of the source are misprints, the diameter of station 4 and a mixture ratio; they are named with the [data](data/axial.json).

## References

[NASA-TN-D-6396-SCHACHT-QUENTMEYER-1971], [NASA-CR-2742-STAN5], [NASA-TM-83207], [NASA-TR-R-368-HARRIS-1971]: full entries in [REFERENCES.md](../../docs/REFERENCES.md), pages in the declaration.
