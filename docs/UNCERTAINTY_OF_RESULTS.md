# Uncertainty of the results

"The specific impulse is 368.6 s" is incomplete. How far the number may be off has several causes, and they mean different
things. Every record of the package therefore keeps five sources apart ([result records](RESULT_RECORDS.md)):

| Source | Question | Where it comes from |
|---|---|---|
| Numerical | How far is this from the exact solution of the equations? | A second, coarser solution ([numerical errors](NUMERICAL_ERRORS.md)) |
| Parameter | What if the inputs are other than assumed? | The user; the calibration for its own result |
| Measurement | How uncertain are the data that the result was fitted to or compared with? | The source of the data |
| Data | What if another published set of property data is used? | A second set of species data, below |
| Model | How far are the equations from reality for this quantity? | Comparisons with measurements ([validation report](VALIDATION_REPORT.md)) |

They are not added up. A sum would hide that the heat load of a cooling calculation is uncertain by tens of percent because of
the film coefficient and by about one percent because of its grid, and where a source is unknown a sum would count it as
zero. A missing total is therefore no gap in the program.

## The six results that matter most

What the package knows about each source, as it stands in the [descriptions of the models](MODEL_REGISTRY.md). "This run" means that
every answer carries its own number.

<!-- evidence:six-results -->
| Result | Numerical | Parameter | Measurement | Data | Model |
|---|---|---|---|---|---|
| Vacuum impulse of an ideal engine | ± 0.002 % | unknown | does not enter | -0.0034 to +0.045 % | unknown |
| Highest wall temperature of a cooled chamber | stated with every run | unknown | does not enter | +0.14 to +0.4 % | unknown |
| Heat load of a cooled chamber | stated with every run | unknown | does not enter | +0.13 to +0.23 % | -16 to +75 % |
| Frequency of a chamber mode | stated with every run | unknown | does not enter | +0.027 to +0.046 % | -4.4 to +29 % |
| Growth rate of a chamber mode | stated with every run | unknown | unknown | -9.7e-05 to +6e-05 of the angular frequency | unknown |
| Thrust scale of a new engine after hot-fire tests | ± 1e-10 % | stated with every run | unknown | does not enter | unknown |

Basis of the statements:

- Vacuum impulse of an ideal engine, numerical: largest difference to NASA CEA with the same data.
- Vacuum impulse of an ideal engine, data: change of the vacuum impulse with the species data that NASA published in 1993, 200 random cases.
- Vacuum impulse of an ideal engine, model: losses of a real chamber and nozzle are outside; see the loss budget.
- Highest wall temperature of a cooled chamber, numerical: change from a march over every second station.
- Highest wall temperature of a cooled chamber, data: change of the highest wall temperature with the species data that NASA published in 1993, 200 random cases.
- Highest wall temperature of a cooled chamber, model: no measured wall temperature of a cooled chamber is compared; the gas-side film coefficient alone is 46 % high in the median of 27 tests.
- Heat load of a cooled chamber, numerical: change from a march over every second station.
- Heat load of a cooled chamber, data: change of the heat load with the species data that NASA published in 1993, 200 random cases.
- Heat load of a cooled chamber, model: gas side only: heat load over the measured one minus one, 27 turbulent tests with heated air (0.19 to 0.75) and three firings with hydrogen, whose wall temperature is only known to lie between 900 and 1600 K (-0.16 to 0.56).
- Frequency of a chamber mode, numerical: least stable mode; change from half the planes of heat release.
- Frequency of a chamber mode, data: change of the frequency of the least stable mode with the species data that NASA published in 1993, 200 random cases.
- Frequency of a chamber mode, model: computed over measured frequency of the first tangential mode minus one, five firings of one combustor, flames of 0.3 to 0.7 chamber lengths.
- Growth rate of a chamber mode, numerical: least stable mode; change from half the planes of heat release.
- Growth rate of a chamber mode, measurement: with a flame table every mode carries the error from its scatter and from the common errors that the request states; otherwise no measurement enters.
- Growth rate of a chamber mode, data: change of the growth rate with the species data that NASA published in 1993, 200 random cases.
- Growth rate of a chamber mode, model: the measured decay rates contradict each other.
- Thrust scale of a new engine after hot-fire tests, numerical: root of the Mandel-Paule equation.
- Thrust scale of a new engine after hot-fire tests, parameter: spread between engines and burns, averaged over the variances that the measurements allow, and the uncertainty of the consensus.
- Thrust scale of a new engine after hot-fire tests, measurement: the stated errors of the measurements are in the fit; an error common to all of them is not.
- Thrust scale of a new engine after hot-fire tests, model: the discrepancy of the corrected model is not in it.
<!-- /evidence -->

## Another set of thermodynamic data

Gas properties come from the NASA Glenn coefficients of 2002 and the CEA library [1]. The package also holds the coefficients that
NASA published in 1993 for the same 36 species [2]. Both are fits to the same functions, from different generations of
spectroscopic data. Neither is the truth, but their difference shows what the choice of the data does to a result:

```python
from rocket_propulsion.thermochemistry.species import thermochemical_data

with thermochemical_data("nasa-tm-4513"):
    other = solve_rocket_performance(...)
```

Over HTTP every route with gas chemistry takes the field `thermodynamic_data` with the values `nasa-glenn` (default) and
`nasa-tm-4513`, and the record names the set. Liquid and solid species and the enthalpies of stored propellants stay the
same. `scripts/thermochemical_data_study.py` computes random engines with both sets:

<!-- evidence:thermochemical-data -->
| Result | Lowest change | Median | Highest | Cases |
|---|---|---|---|---|
| Chamber temperature | +0.055 % | +0.13 % | +0.18 % | 200 |
| Characteristic velocity | +0.011 % | +0.039 % | +0.061 % | 200 |
| Vacuum impulse | -0.0034 % | +0.023 % | +0.045 % | 200 |
| Frequency of the least stable mode | +0.027 % | +0.031 % | +0.046 % | 200 |
| Its growth rate over the angular frequency | -97 1e-6 | -0.11 1e-6 | +60 1e-6 | 200 |
| Heat load | +0.13 % | +0.21 % | +0.23 % | 200 |
| Highest wall temperature | +0.14 % | +0.2 % | +0.4 % | 200 |
<!-- /evidence -->

With identical data the package and NASA CEA agree within 2e-5 ([validation report](VALIDATION_REPORT.md)). That says that the
equations are solved well; the table says that a flame temperature is not known that well.

## Inputs that move together

Mixture ratio and the two flows, or pressure and the flow through the throat, cannot vary independently. Two tools handle such inputs:

* `CorrelationModel` of the ensemble layer draws them with a stated correlation ([propulsion uncertainty](PROPULSION_UNCERTAINTY.md)).
* `integrations.uncertis` hands any calculation to the toolbox [Uncertis](https://github.com/ayberkdt/Stats-Lab), which is optional.
  `dependent_sensitivity` then divides the variance of a result among dependent inputs with Shapley effects [3], where
  the usual indices would no longer add up. The connection is tested against the closed form for a linear model with three
  dependent normal inputs. Uncertis and this package have the same author, so agreement between them is weak evidence.

## References

1. NASA/TP-2002-211556 and the CEA library `thermo.inp`, <https://ntrs.nasa.gov/citations/20020085330>.
2. [NASA-TM-4513] B. J. McBride, S. Gordon and M. A. Reno, *Coefficients for Calculating Thermodynamic and Transport Properties
   of Individual Species*, 1993, <https://ntrs.nasa.gov/citations/19940013151>, taken from the copy in Cantera.
3. [OWEN-PRIEUR-2017] A. B. Owen and C. Prieur, SIAM/ASA J. Uncertainty Quantification 5(1), 986-1002, 2017,
   <https://doi.org/10.1137/16M1097717>.
