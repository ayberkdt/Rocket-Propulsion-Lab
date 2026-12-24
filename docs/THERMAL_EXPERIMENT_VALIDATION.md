# Heated-water tube experimental validation

This suite replays 59 steady, single-phase water runs from the experiments of
Tim Laube, Benjamin Dietrich, Luca Marocco and Thomas Wetzel at Karlsruhe
Institute of Technology. It covers two nominal inlet temperatures (17 and 25 °C)
and three nominal heat fluxes (46, 65 and 92 kW/m²) in a nickel tube with a
17.1 mm inner diameter and circumferentially uniform heating. [Published dataset](https://doi.org/10.35097/1421)

## Matched observations

| Published observation | Prediction and reference location |
| --- | --- |
| Outlet bulk temperature | The model evaluates the mixed bulk fluid after the 1.510 m heated section. The reference is the published measured outlet bulk temperature. |
| PM9 inner-wall temperature | The model evaluates the inner wall at 1.120 m from the start of heating (65.5 tube diameters). PM9 has 12 thermocouples at 30° intervals. The authors reduce junction measurements to inner-wall temperatures. |
| Heated-section pressure drop | The model integrates from 0 to 1.510 m. Both physical pressure taps are outside the heated span. The authors correct the measured drop to that span in their published reference. |

The full report compares all 12 PM9 angular positions in every run. The model
predicts an azimuthally uniform temperature. The absolute angular references
are reconstructed from the published PM9 local bulk temperature, mean inner-wall
temperature and normalized distribution using the definition in the dataset's
accompanying article. The pressure correction is documented in chapter 3.4 of
the thesis. [Dataset and accompanying article](https://doi.org/10.35097/1421) · [Thesis](https://publikationen.bibliothek.kit.edu/1000171445/153051136)

## Calculation and interpretation

The nominal replay uses measured inlet bulk temperature, measured mass flow and
the nominal heat-flux setting. A steady enthalpy balance determines the bulk
temperature. The baseline uses the library's Gnielinski correlation for the fluid-to-wall
temperature rise. The pressure gradient uses the library's smooth-pipe
Filonenko friction factor, local bulk properties and a separate momentum term
for the density change across the heated section. Independent NIST liquid-water
properties are interpolated at 0.1 MPa on a 1 K grid. The calculation has no fitted
parameters. [NIST fluid properties](https://webbook.nist.gov/chemistry/fluid/)

Outlet and pressure comparisons carry the published expanded Type B uncertainty
for each run (coverage factor 2, approximately 95%). The pressure comparison
bands already belong to the corrected reference. The source supplies expanded
angular uncertainty for normalized wall temperature. The absolute wall
temperature comparisons therefore report residuals in K with no published
absolute uncertainty. The JSON contains a separate sensitivity estimate based
on perturbing the measured inlet temperature and flow within their reported
bands. It assumes independent input perturbations and excludes the nominal
heat flux, whose uncertainty is unpublished. The count inside a measurement
band is descriptive and does not represent combined model and measurement
uncertainty.

The nominal replay overpredicts outlet temperature, PM9 mean wall temperature
and pressure drop in all 59 runs. The mean absolute errors are 0.328 K, 1.610 K
and 111.3 Pa, respectively. Pressure error averages 9.52% in absolute relative
terms. Only 2 of 59 predictions for each of outlet temperature and pressure
fall inside the corresponding measurement band. Refining pressure integration
from 48 to 96 cells changes the result by at most 0.0005 Pa, far below the
observed bias in this comparison.

### Wall-temperature viscosity correction

The baseline evaluates viscosity at the bulk fluid temperature. The corrected
replay iterates the wall temperature from the prescribed heat flux and the
viscosity-adjusted Nusselt number. It then applies the matching viscosity
correction to friction at each pressure integration cell. The same inlet
temperature, mass flow and nominal heat flux drive both predictions, and the
correction uses the predicted wall temperature. The correction is taken from
the literature with no fitted coefficient. [Lienhard and Lienhard, Eqs. (7.44) and (7.46)](https://ahtt.mit.edu/)

With nominal heat flux, PM9 mean-wall MAE falls from 1.610 to 0.809 K and pressure
mean absolute relative error falls from 9.52% to 3.74%. Pressure predictions inside
the published measurement band increase from 2 to 26 of 59. The corrected
pressure drop changes by at most 0.0004 Pa when the integration cells are doubled.

The calorimetric heat flux inferred from the measured outlet temperature is
1.5% to 5.8% below nominal across these runs. Substituting it alone reduces the
PM9 mean-wall MAE to 0.748 K, while the pressure error stays near 9.6%. With both
changes, PM9 mean-wall MAE is 0.356 K and pressure error is 3.76%. This conditional
comparison omits outlet temperature as a target because it contributed to the
heat input. The corrected nominal outlet calculation has the same prescribed
enthalpy balance as the baseline.

These results apply to the single-phase coolant-side correlations and the
one-dimensional pressure model under these laboratory water-flow conditions.
Conjugate wall conduction, nonuniform heating, hot-gas boundary conditions,
boiling and rocket cooling channels lie outside this experiment's scope.

## Reproduce the comparison

From the repository root with the package installed in editable mode, run

```sh
python -m unittest discover -s tests -p test_thermal_experiment.py
python -m validation.kit_water.prescribed_heat --json verification/thermal_experiment/evidence.json --markdown verification/thermal_experiment/summary.md
```

The tests check all 59 runs and 708 angular references, numerical convergence,
observable and uncertainty mappings, an independently calculated constant-property
case, wall energy-balance closure with the viscosity correction, and the nominal
calculations' independence from the target observations.
Experimental discrepancies are retained in the report. [Summary](../verification/thermal_experiment/summary.md) · [Run-level evidence](../verification/thermal_experiment/evidence.json)

## Data provenance

The local experimental fixture reproduces values from rows 5–63 of the
`water_hom. heat flux` sheet published by Laube, Dietrich, Marocco and Wetzel under
CC BY-NC 4.0. Columns B–F provide nominal conditions and measured inputs and
outlet temperature. Column J holds corrected pressure drop. Columns L–N hold
the calorimetric heat flux and reduced PM9 temperatures. Columns Q–AB carry the
normalized angular observations. Columns AC–AE, AI and AM–AX carry the reported
expanded uncertainties used here. Heat flux was converted from kW/m² to W/m².
The source workbook and NIST export digests are stored with the derived data.
[Original dataset](https://doi.org/10.35097/1421) · [Data licence](https://creativecommons.org/licenses/by-nc/4.0/)

## References

- [Laube, KIT apparatus and experimental reduction](https://publikationen.bibliothek.kit.edu/1000171445/153051136)
- [Laube, Dietrich, Marocco and Wetzel, published measurement archive](https://doi.org/10.35097/1421)
- [Lienhard and Lienhard, A Heat Transfer Textbook](https://ahtt.mit.edu/)
