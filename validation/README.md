# Comparisons with measurements

A comparison is worth more when nobody could choose its rules after seeing the result. Every case in this
folder therefore starts with a declaration, which is committed before the calculation.

## Rules

1. **Declare first.** `declaration.json` names the source and its pages, the quantities, the model, which values are
   fitted and which are predicted, the errors of the measurement, how the outcome is judged, and what was known before.
2. **Vary the split.** If the fitted points can be chosen in several ways, all choices are run and reported.
3. **Test identifiability.** A calibration reports the singular values of its scaled sensitivities. A parameter at its
   bound, or a condition number above 100, ends it as *not identified*.
4. **Predict with bands.** Inputs that nobody knows are varied over a stated range. The band is the prediction, not the default.
5. **Keep the error of the measurement.** If the source states none, the row says so. No value is invented.
   A quantity that passes through zero names the scale that its difference is related to.
6. **Name the outcome.** *Consistent*, *model error of at least x*, or *not decidable*. The last two are results.
7. **Never recycle.** A value that was used for a fit cannot support a prediction of the same quantity.

## Files of a case

| File | Content |
|---|---|
| `declaration.json` | The rules of this comparison. |
| `data/` | Measured values as printed in the source, in its units, with pages. |
| `comparison.py` | Turns both into rows of measured and computed values. |
| `result.json` | Rows, outcomes, checks of the data, digests of declaration and data, and the commit of the declaration. |
| `REPORT.md` | What the outcome means. The tables in it are generated. |

## Commands

```powershell
python -m validation list
python -m validation check                    # declarations, data, results and code agree
python -m validation run jpl_nozzle           # refuses a declaration that is not committed
python -m validation run jpl_nozzle --reason "second revision of the declaration"
```

`check` finds a declaration or a data file that changed after the calculation, and a computed value that the code no
longer gives. It also asks git whether the declaration was committed before the first result. A second calculation
with other values needs a reason; the outcome before it stays in the `history` of the result.

How a row is judged stands in [`protocol.py`](protocol.py): the measured value with its error and the computed value with
its band either meet or they do not. Where a source gives a smallest and a largest error, *consistent* holds for the
smallest and *model error* for the largest, and anything between is *not decidable*.
