# Heat load of a dump-cooled engine, NASA TN D-3532

Comparison with three firings of an engine with liquid oxygen and hydrogen at 100 psi [NASA-TN-D-3532-PAVLI-1966]. Liquid hydrogen cooled the wall and was measured at the
inlet and outlet of its passages, so the heat load follows from its enthalpy. The rules stand in [`declaration.json`](declaration.json),
the numbers in [`result.json`](result.json).

## Outcome

**The measured load lies inside the band, and the band is too wide to test the model.** The temperature of the wall is only known as a curve of the authors between
about 900 and 1600 K. Over this range the computed load falls from 1.5 to 0.85 times the measured one.

<!-- evidence:dump-cooled -->
| Firing | Measured, kW | Computed at 1250 K | Wall of 1600 to 900 K | Over the measured load |
|---|---|---|---|---|
| 8 | 252 | 287 | 212 … 371 | 0.84 … 1.47 |
| 9 | 238 | 288 | 215 … 372 | 0.90 … 1.56 |
| 10 | 254 | 288 | 214 … 372 | 0.85 … 1.47 |
<!-- /evidence -->

The passages wind around the engine with a varying width, which the cooling march cannot represent. That is why totals at a stated wall temperature are compared.
Hydrogen counts as parahydrogen; normal hydrogen would lower the measured load by 13 %. The repository holds no error of the source, and the outcome is
*not decidable*.

Revision 1 of the declaration quoted an earlier result for the wrong wall temperatures. Revision 2 corrects the sentence; the calculation did not change.

## References

[NASA-TN-D-3532-PAVLI-1966]: full entry in [REFERENCES.md](../../docs/REFERENCES.md), pages in the declaration.
