# Heat transfer in a cooled nozzle, from its boundary layer

The 44 tests with heated air of JPL [BACK-MASSIER-GIER-1965] once more. This time the heat flux comes from a differential boundary layer that marches through the
cooled tube and the nozzle, with the measured wall pressure as its outer flow. Nothing is fitted. The [declaration](declaration.json) with its criteria was committed before any
of these tests had been calculated with the layer.

## Outcome

**All three criteria are met, the first one narrowly.** In the turbulent tests

- the median distance from the measured film coefficients is 21 %, below half of that of Bartz's formula (46 %);
- the heat load is right within 2 % in the median and within 19 % in every test. Bartz's formula gives 36 % too much.

The declaration recommends the layer for the gas side of the cooling model in this case. **A later comparison took that back for rocket chambers**: with a wall far colder than here the same closure
came out 43 % low ([report](../nasa_plug_chamber/REPORT.md)). The walls of these tests have 0.31 to 0.82 times the stagnation temperature, those of a rocket chamber 0.15 to 0.35 times.

**The distribution is still wrong behind the throat.** In the median of the tests the layer is 1 to 19 % low at the plugs in front of the throat and 19 to 43 % high at those behind it, except one. The two errors cancel in the
heat load. A design that depends on the local flux of the supersonic part must know this.

In the tests in which the acceleration makes the layer laminar, Bartz's formula gives twice the measured heat load, the layer 20 % too much.

## All tests

<!-- evidence:layer-overall -->
| Tests | Model | Film coefficient at the plugs, %, median (range) | Median of the distance, % | Heat load, %, median (range) |
|---|---|---|---|---|
| turbulent | Bartz | +46 (-12 … +121) | 46 | +36 (+19 … +75) |
| turbulent | pipe flow | +15 (-36 … +79) | 18 | +9.8 (-4.2 … +29) |
| turbulent | **layer, mixing length** | +16 (-35 … +70) | 21 | +1.5 (-5.1 … +19) |
| turbulent | the same, pressure from the area | +18 (-35 … +99) | 21 | +6.0 (-1.2 … +24) |
| turbulent | layer, two layers | +11 (-35 … +82) | 17 | +8.0 (-11 … +35) |
| turbulent | layer, two layers, units of the wall | +10 (-39 … +106) | 17 | +5.6 (-12 … +44) |
| laminarising | Bartz | +100 (-25 … +418) | 100 | +99 (+70 … +129) |
| laminarising | pipe flow | +46 (-47 … +273) | 46 | +42 (+22 … +61) |
| laminarising | **layer, mixing length** | +24 (-52 … +248) | 32 | +20 (-30 … +54) |
| laminarising | the same, pressure from the area | +30 (-50 … +295) | 35 | +25 (-26 … +61) |
| laminarising | layer, two layers | +47 (-39 … +260) | 47 | +50 (+16 … +90) |
| laminarising | layer, two layers, units of the wall | +52 (-29 … +281) | 52 | +57 (+18 … +110) |
<!-- /evidence -->

The formula for a pipe with properties at the reference enthalpy comes about as close as the layer in the turbulent tests. It knows nothing of the acceleration and is off by 42 % in the others.
The closure with two layers has the smaller distance at the plugs and the larger one in the heat load; it was not declared as the main result. Its rows were calculated again after a mistake in its
sublayer had been found: the friction velocity had the density at the wall, the source takes the local one. That moved its median heat load from +6 to +8 %. The closure in units of the wall was added
in revision 2, after all other results were known.

## Along the wall, turbulent tests

<!-- evidence:layer-by-plug -->
| Plug | z/L | A/A* | Bartz, % | Layer, % |
|---|---|---|---|---|
| I24 | 0.133 | 6.39 | +18 (-12 … +30) | -19 (-35 … -6.2) |
| D25 | 0.204 | 5.05 | +31 (-3.0 … +61) | -13 (-27 … +3.7) |
| D34 | 0.276 | 3.86 | +41 (+4.8 … +110) | -1.6 (-31 … +18) |
| I23 | 0.336 | 2.98 | +18 (+2.2 … +102) | -10 (-33 … +30) |
| D26 | 0.385 | 2.37 | +32 (-0.1 … +83) | -8.3 (-19 … +32) |
| D35 | 0.429 | 1.88 | +20 (+0.1 … +94) | -8.2 (-33 … +26) |
| I22 | 0.469 | 1.48 | +22 (+11 … +53) | -19 (-27 … +14) |
| D28 | 0.512 | 1.23 | +25 (+8.7 … +65) | -2.7 (-24 … +38) |
| I20 | 0.573 | 1.02 | +33 (+19 … +76) | -0.7 (-16 … +30) |
| D29 | 0.603 | 1.00 | +74 (+49 … +108) | +35 (+14 … +64) |
| F42 | 0.634 | 1.02 | +67 (+41 … +97) | +28 (+1.2 … +52) |
| I19 | 0.664 | 1.08 | +67 (+46 … +91) | +19 (+2.0 … +37) |
| D30 | 0.693 | 1.19 | +90 (+59 … +121) | +43 (+17 … +70) |
| F43 | 0.717 | 1.28 | +59 (+42 … +92) | +27 (+10 … +42) |
| I18 | 0.750 | 1.41 | +48 (+37 … +68) | +23 (+5.1 … +35) |
| D31 | 0.782 | 1.55 | +63 (+43 … +78) | +34 (+21 … +46) |
| F45 | 0.825 | 1.74 | +46 (+30 … +71) | +27 (+9.8 … +42) |
| I17 | 0.864 | 1.94 | +35 (+19 … +65) | +19 (+9.4 … +33) |
| C16 | 0.864 | 1.94 | +18 (-3.1 … +47) | +0.2 (-8.4 … +18) |
| D33 | 0.905 | 2.14 | +60 (+25 … +73) | +41 (+22 … +58) |
| F46 | 0.938 | 2.41 | +34 (+25 … +80) | +29 (+19 … +53) |
<!-- /evidence -->

## In front of the nozzle

The report also gives profiles that were measured in the cooled tube, 32 mm in front of the nozzle. The computation starts with the measured momentum thickness there.

<!-- evidence:layer-thicknesses -->
| Quantity | Closure | Tests | Computed against measured, %, median (range) |
|---|---|---|---|
| displacement thickness | mixing_length | 35 | +12 (-23 … +45) |
| energy thickness | mixing_length | 30 | -5.6 (-38 … +126) |
| half friction coefficient | mixing_length | 4 | +25 (+22 … +28) |
| half friction coefficient | two_layer | 4 | +23 (+22 … +26) |
| half friction coefficient | two_layer_wall | 4 | +44 (+36 … +48) |
<!-- /evidence -->

## Limits

- Air of 560 to 1150 K, not combustion gas, and pressures up to 18 bar.
- Where the traverse was not made, the momentum thickness comes from neighbouring tests.
- The other data of these tests had been compared with two formulas before; the layer had not.

## References

[BACK-MASSIER-GIER-1965], [NASA-CR-2742-STAN5], [NASA-TM-83207]: full entries in [REFERENCES.md](../../docs/REFERENCES.md), pages in the declaration.
