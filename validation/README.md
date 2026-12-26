# Comparisons with measurements

A comparison is worth more when nobody could choose its rules after seeing the result. Every case in this
folder therefore starts with a declaration, which is committed before the calculation.

## Rules

1. **Declare first.** `declaration.json` names the source and its pages, the quantities, the model, which values are
   fitted and which are predicted, the errors of the measurement, how the outcome is judged, and what was known before.
2. **Vary the split.** If the fitted points can be chosen in several ways, all choices are run and reported.
3. **Test identifiability.** A calibration reports the singular values of its scaled sensitivities. A parameter at its
   bound, or a condition number above 100, ends it as *not identified*, and nothing is predicted from it. [`fitting.py`](fitting.py) does this.
4. **Predict with bands.** Inputs that nobody knows are varied over a stated range. The band is the prediction, not the default.
5. **Keep the error of the measurement.** If the source states none, the row says so. No value is invented.
   A quantity that passes through zero names the scale that its difference is related to.
6. **Name the outcome.** *Consistent*, *model error of at least x*, or *not decidable*. The last two are results.
7. **Never recycle.** A value that was used for a fit cannot support a prediction of the same quantity.

## Cases

<!-- evidence:validation-cases -->
| Case | What was measured | Revision of the declaration | Errors stated by the source | Fits | Rows |
|---|---|---|---|---|---|
| [bkd](bkd/REPORT.md) | First tangential mode of the combustor BKD with hydrogen and with natural gas | 1 | none | yes | 44 not decidable, 7 fitted |
| [coaxial_flame](coaxial_flame/REPORT.md) | Length of the flame of a coaxial element with liquid oxygen and hydrogen or natural gas | 1 | none | no | 11 not decidable |
| [cold_absorber](cold_absorber/REPORT.md) | Frequencies and decay rates of a cylinder of cold air with a ring of 42 quarter-wave tubes | 1 | none | yes | 372 not decidable, 6 fitted |
| [cooled_cylinder_life](cooled_cylinder_life/REPORT.md) | Firings to failure of cooled chamber cylinders of copper, NARloy-Z and Amzirc | 1 | none | no | 51 not decidable |
| [cryogenic_choked_flow](cryogenic_choked_flow/REPORT.md) | Critical flow of subcooled and supercritical nitrogen, oxygen, methane and hydrogen through venturis | 2 | all | no | 275 consistent, 146 model error, 384 not decidable |
| [ct57](ct57/REPORT.md) | Impedance of a ceramic liner of narrow tubes without mean flow | 2 | none | yes | 70 not decidable, 2 fitted |
| [cvrc](cvrc/REPORT.md) | First longitudinal mode of the combustor CVRC with an oxidizer post of variable length | 1 | none | yes | 58 not decidable, 92 fitted |
| [cvrc_limit_cycle](cvrc_limit_cycle/REPORT.md) | Amplitude at which the first longitudinal mode of the combustor CVRC stops growing | 2 | none | yes | 20 not decidable |
| [jpl_nozzle](jpl_nozzle/REPORT.md) | Heat transfer and wall pressure in a cooled nozzle with heated air | 1 | some | no | 185 consistent, 1209 model error, 483 not decidable |
| [jpl_nozzle_layer](jpl_nozzle_layer/REPORT.md) | Heat transfer in a cooled nozzle with heated air, from the boundary layer | 2 | some | no | 688 consistent, 1790 model error, 1031 not decidable |
| [kit_water](kit_water/REPORT.md) | Pressure drop, outlet and wall temperature of an electrically heated water tube | 1 | some | no | 28 consistent, 90 model error, 59 not decidable |
| [lng_density](lng_density/REPORT.md) | Density of liquid blends of methane, ethane, propane and nitrogen at their boiling point | 1 | some | no | 85 consistent, 63 model error, 96 not decidable |
| [nasa_dump_cooled](nasa_dump_cooled/REPORT.md) | Heat load of a dump-cooled engine with oxygen and hydrogen | 2 | none | no | 3 not decidable |
| [nasa_heat_sink](nasa_heat_sink/REPORT.md) | Film coefficient at chamber and throat of a heat-sink chamber with oxygen and hydrogen | 1 | none | no | 20 not decidable |
| [nasa_heat_sink_layer](nasa_heat_sink_layer/REPORT.md) | Heat transfer along a heat-sink chamber with oxygen and hydrogen, from the boundary layer | 2 | none | no | 100 not decidable |
| [nasa_plug_chamber](nasa_plug_chamber/REPORT.md) | Heat flux along a water-cooled chamber with oxygen and hydrogen whose wall is very cold | 2 | none | no | 284 not decidable |
| [nasa_screech](nasa_screech/REPORT.md) | Hydrogen temperature at which an engine with 421 concentric elements begins to screech, for injectors and operating points that a model has not seen | 1 | none | yes | 724 not decidable, 64 fitted |
| [nasa_screech_elements](nasa_screech_elements/REPORT.md) | Hydrogen velocity at which injectors with other numbers of coaxial elements begin to screech, against rules from injectors with 421 elements | 2 | none | no | 104 not decidable |
| [nitrous_oxide](nitrous_oxide/REPORT.md) | Critical flow of saturated nitrous oxide through a hole of 1.5 mm | 2 | all | no | 1 consistent, 2 model error |
| [rl10_engine](rl10_engine/REPORT.md) | Ten measured quantities of a whole expander engine, RL10A-3-3A, at five operating points, calculated from its parts | 1 | none | no | 100 not decidable |
| [supersonic_hydrogen_flame](supersonic_hydrogen_flame/REPORT.md) | Mean temperature and composition of a supersonic flame of hydrogen in hot vitiated air, from the measured mean and fluctuation of the mixture | 2 | some | no | 31 consistent, 108 model error, 1097 not decidable |
<!-- /evidence -->

One line for each measured quantity, with the range of the prediction, stands in the [README](../README.md#comparisons-with-measurements).
Fourteen declarations were written before anything was calculated with the measured values, apart from what their field `known_before` admits. For `jpl_nozzle`, `cold_absorber`, `lng_density`,
`cooled_cylinder_life`, `nasa_screech` and `rl10_engine` that was the end of it. In seven the first result is kept and something was added after it, which the declaration and the report name:

- `jpl_nozzle_layer`, `nasa_heat_sink_layer` and `nasa_plug_chamber`: only the closures named in the first declaration count as predictions.
- `ct57`: other dimensions of the tubes, as a later paper prints them.
- `cryogenic_choked_flow`: wider ranges, because the source states an absolute error beside its per cent.
- `cvrc_limit_cycle`: a calculation in which the burning rate cannot become negative.
- `supersonic_hydrogen_flame`: a mixture that reacts only behind the last profile before the flame.

`nasa_screech_elements` was declared before the report with its firings had been opened, and its rule was in the repository by then. The rule failed. For `coaxial_flame` the lengths with natural gas were
[registered](coaxial_flame/registration.json) before the results of the source had been read, those with hydrogen were not. The other six
bring earlier comparisons into this form. Their numbers were known, so they are not blind; new are the bands, the other choices of fitted values
and the test of what a fit determines.

The values that were digitised for these cases stand in one form, in SI units, in the [open tables](../data/README.md).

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
