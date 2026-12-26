# How wrong will a model be in the next experiment?

A comparison with measurements says how wrong a model was. A design asks how wrong it will be in an engine that nobody has fired. The two are different questions, and hundreds of
readings do not answer the second one: the readings of one test stand share its error. Three chambers with a thousand thermocouples are three pieces of evidence about a fourth chamber.

```python
from rocket_propulsion.studies.model_error import ComparedValue, fit_model_error

# Heat flux of an invented model in three invented chambers, two readings each.
values = [ComparedValue("chamber A", 10.0, 9.1), ComparedValue("chamber A", 20.0, 18.9), ComparedValue("chamber B", 12.0, 13.4),
          ComparedValue("chamber B", 25.0, 27.0), ComparedValue("chamber C", 8.0, 7.9), ComparedValue("chamber C", 15.0, 15.6)]
factor = fit_model_error(values).factor(coverage=0.9)
print(f"in a fourth chamber the measured value is {factor.median:.2f} times the computed one, with 90 % between {factor.lower:.2f} and {factor.upper:.2f}")
```

```
in a fourth chamber the measured value is 1.01 times the computed one, with 90 % between 0.75 and 1.35
```

The form **Mission & system → System analysis → Model error** and the route `/api/v1/model-error` take a table with one row for each compared value.

## Method

The logarithm of measured over computed is the sum of five parts: a level that all experiments share, a curve over a place in the domain that they share, a level and a curve of each
experiment, and the scatter of the readings. The curves are smooth random curves between a few knots. A prediction for a new experiment adds the uncertainty of what is shared to the
variance of what is not.

- **No standard deviation is estimated and then taken for true.** The prediction is a mean over all their values, weighted by how well each describes the data. With three or four experiments this
  makes the interval wide.
- **No number has to be invented.** The prior density of the standard deviation between experiments follows from its Fisher information.
- **Outside the places that were compared there is no answer.** The call is refused with `outside_compared_places`.
- `leave_one_experiment_out` predicts every experiment from the others and scores the prediction. `weigh_descriptions` turns such tests into weights of several descriptions; every experiment counts once.

Scores, weights and the kernel of the curves were carried over from the package [Uncertis](https://github.com/ayberkdt/Uncertis) of the same author
([record](../verification/borrowed_blocks.json)); the tests compare them with the original.

In invented campaigns with 3 to 8 experiments, 86 to 99 % of the new experiments lie in intervals for 90 %.

## Critical flow of a fifth liquid

The [choked flows](CRYOGENIC_CRITICAL_FLOW.md) of nitrogen, methane, hydrogen and oxygen show the same error over the closeness to saturation. So the error of a fluid can be predicted from the other three.
The score is the mean continuous ranked probability score of the logarithm; for a model without any statement about its error it is the mean size of the logarithm itself. Smaller is better.

<!-- evidence:unseen-critical-flow -->
| Left out | Values | Mean score of the model alone | Constant factor | Factor over the closeness to saturation | Inside the interval for 90 % |
|---|---|---|---|---|---|
| nitrogen | 87 | 0.0411 | 0.0322 | 0.0222 | 83 |
| methane | 35 | 0.0227 | 0.0193 | 0.0142 | 35 |
| hydrogen | 22 | 0.0230 | 0.0229 | 0.0202 | 21 |
| oxygen | 74 | 0.0562 | 0.0368 | 0.0240 | 73 |
| mean or sum | 218 | 0.0357 | 0.0278 | 0.0201 | 212 |
<!-- /evidence -->

A constant factor helps a little. A factor that changes with the closeness to saturation takes almost half of the error away, for a fluid that it has not seen. For a fifth fluid follows:

<!-- evidence:critical-flow-factor -->
| Saturation pressure over inlet pressure | Measured over computed, median (90 %) |
|---|---|
| 0.1 | 0.97 (0.90 … 1.05) |
| 0.3 | 0.98 (0.90 … 1.05) |
| 0.5 | 1.00 (0.93 … 1.08) |
| 0.6 | 1.03 (0.95 … 1.11) |
| 0.7 | 1.09 (1.01 … 1.18) |
| 0.8 | 1.16 (1.07 … 1.26) |
| 0.9 | 1.17 (1.08 … 1.26) |
<!-- /evidence -->

`critical_flow` returns this as `measured_range`. The statement holds for smooth venturis with a throat of 3 to 4 mm, because no other was measured. The choice to use this place as the coordinate was made after the
comparison had shown the trend, so the test on unseen fluids is weaker than a declared one.

## Heat flux in the next chamber

The [boundary layer](NOZZLE_BOUNDARY_LAYER.md) was compared with three nozzles: one with heated air and two chambers with oxygen and hydrogen. Measured over computed heat flux in a fourth one:

<!-- evidence:next-chamber-heat-flux -->
| Place | Default closure `two_layer_wall` | Closure `two_layer` |
|---|---|---|
| whole nozzle, one factor | 0.93 (0.50 … 1.71) | 1.07 (0.44 … 2.62) |
| area ratio 6 in front of the throat | 0.86 (0.51 … 1.44) | 1.08 (0.53 … 2.20) |
| area ratio 4.5 in front of the throat | 0.87 (0.52 … 1.43) | 1.08 (0.54 … 2.18) |
| area ratio 3 in front of the throat | 0.89 (0.54 … 1.47) | 1.08 (0.54 … 2.18) |
| area ratio 2 in front of the throat | 0.94 (0.56 … 1.55) | 1.10 (0.54 … 2.21) |
| area ratio 1.5 in front of the throat | 0.95 (0.57 … 1.55) | 1.08 (0.54 … 2.17) |
| area ratio 1.2 in front of the throat | 0.94 (0.56 … 1.54) | 1.07 (0.53 … 2.14) |
| throat | 0.93 (0.56 … 1.54) | 1.05 (0.52 … 2.12) |
| area ratio 1.2 behind the throat | 0.91 (0.55 … 1.48) | 1.04 (0.52 … 2.08) |
| area ratio 1.5 behind the throat | 0.88 (0.53 … 1.44) | 1.02 (0.51 … 2.05) |
| area ratio 2 behind the throat | 0.84 (0.51 … 1.39) | 1.00 (0.50 … 2.02) |
| area ratio 2.4 behind the throat | 0.83 (0.50 … 1.37) | 1.00 (0.50 … 2.01) |
<!-- /evidence -->

The intervals reach over more than a factor of three. This is what three experiments can say, whatever the number of their thermocouples. With three experiments none can be left out and predicted, so this
statement is not tested. Bartz's formula and other correlations were compared with fewer than three nozzles that share nothing else, and no statement is made.

A design that must survive the upper end needs a factor of 1.7 on the heat flux of the default closure. The factor of 1.35 that the [channel design](OPTIMISATION.md) proposes covers the three nozzles that were measured, not the
fourth with 95 %.

## Limits

- The experiments must be exchangeable: nobody could say beforehand which has the larger error. A chamber of another size, propellant or injector than all compared ones is not.
- All readings scatter alike in the description. The error is a factor; an error that adds, or a wrong sign, does not fit.
- The errors of the measurements are part of the factor. A bias that all test stands share, such as a wrong property table used by every author, stays invisible.

## References

- **NASA-20150006032**: NASA, *Calibration of Predictor Models Using Multiple Validation Experiments*. <https://ntrs.nasa.gov/citations/20150006032>
- **RASMUSSEN-WILLIAMS-2006**: C. E. Rasmussen and C. K. I. Williams, *Gaussian Processes for Machine Learning*. <https://gaussianprocess.org/gpml/>
- **GNEITING-RAFTERY-2007**: T. Gneiting and A. E. Raftery, *Strictly Proper Scoring Rules, Prediction, and Estimation*. <https://doi.org/10.1198/016214506000001437>
- **YAO-2018-STACKING**: Y. Yao and others, *Using Stacking to Average Bayesian Predictive Distributions*. <https://arxiv.org/abs/1704.02030>
- **DLMF-8.17**: incomplete beta functions. <https://dlmf.nist.gov/8.17>
