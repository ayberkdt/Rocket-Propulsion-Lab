# Hot-fire uncertainty calibration

## Purpose

`rocket_propulsion.propulsion.burns.calibration` converts repeated hot-fire
measurements into a traceable deterministic correction and residual propulsion
uncertainty. It replaces an unsupported “±x percent” with separately reported:

- persistent engine-to-engine process variance;
- burn-to-burn variance within an engine;
- declared measurement standard uncertainty;
- uncertainty in the estimated consensus correction.

The first implementation calibrates positive dimensionless scales used by the
tabulated-artifact ensemble: thrust, system Isp, duration, and axial efficiency.
The paired extension calibrates two or more of those scales together and turns
same-run covariance evidence into an ensemble-ready Gaussian-copula model.

## Observation contract

Every `HotFireScaleMeasurement` declares engine and run identifiers, an
operating-condition identifier, measured/model scale, measurement standard
uncertainty in the same scale units, and source.

Engine/run identities must be unique. Measurements with different condition
identifiers are rejected rather than pooled. Pressure, mixture ratio, throttle,
thermal state, hardware configuration, or instrumentation changes require a
separate stratum or an explicit regression model.

The `standard_uncertainty` field is a standard uncertainty, not an arbitrary
tolerance or an expanded interval. NIST TN 1297 distinguishes the method used
to evaluate an uncertainty component (Type A or Type B) from whether an effect
is random or systematic; this implementation preserves that distinction.

## Random-effects model

For engine `i` and run `j`, the calibration assumes

```text
y_ij = mu + b_i + e_ij + m_ij
```

where `mu` is the population consensus correction, `b_i` is a zero-mean
persistent engine effect, `e_ij` is common-variance within-engine process
variation, and `m_ij` is independent measurement error with declared standard
uncertainty. The design may be unbalanced and measurement uncertainties may
differ by run. At least two engines and one repeated observation are required.

### Within-engine component

The pooled observed within-engine mean square is

```text
MS_within = sum_i sum_j (y_ij - mean_i)^2 / (N - k)
```

For unequal measurement variances `u_ij^2`, their expected contribution to the
within sum of squares is

```text
sum_i (1 - 1/n_i) sum_j u_ij^2
```

That contribution is reported and subtracted before the nonnegative physical
within-engine variance is formed. Measurement uncertainty is therefore not
silently relabelled as engine variability.

### Between-engine component

Each engine mean receives modeled variance

```text
t_i^2 = sigma_within^2 / n_i + sum_j u_ij^2 / n_i^2
```

The nonnegative between-engine variance `tau^2` is found by the Mandel-Paule
equation

```text
w_i = 1 / (tau^2 + t_i^2)
mu  = sum_i w_i mean_i / sum_i w_i
sum_i w_i (mean_i - mu)^2 = k - 1
```

The solve is bracketed and bisected with retained iterations, residual,
tolerance, numerical variance floor, and boundary status. NIST describes this
method as a computationally simpler approximation to maximum likelihood and
notes that uncertainty intervals may be too narrow with fewer than six groups.
The implementation carries that warning when fewer than six engines are used.

## A new engine

The variances come from a few engines and are uncertain themselves, the more so the larger the measurement errors
are. An interval for an engine that was not tested must contain that. At the true variances `W` between burns and `B` between
engines the two sums of squares about weighted means

```text
sum_ij (x_ij - m_i)^2 / (W + u_ij^2)          chi-square, N - k degrees of freedom
sum_i  (m_i - mu)^2 / (B + v_i)               chi-square, k - 1 degrees of freedom,   v_i = 1 / sum_j 1/(W + u_ij^2)
```

have distributions that are known. Read the other way round, every value of chi-square stands for one variance (Viechtbauer), so the
data give a distribution for each of the two. `predict()` averages the normal distributions of a new engine over
them. Nagashima, Noma and Furukawa do the same with random draws for one variance; here it is a sum over fixed points.
Without measurement errors the result is Student's distribution with `k - 1` degrees of freedom. The answer names the
Student's distribution that has the same interval.

Student's distribution with `k - 2` degrees of freedom for `B` (Higgins, Thompson and Spiegelhalter, section 5.4) and the
Welch-Satterthwaite formula of the GUM for the sum with `W` was tried first. It held 94 to 97 % of new engines when the
measurements were accurate, and only 90 to 92 % after ten or twenty engines that differ by less than the uncertainty of a measurement.

```python
calibration.predict().lower                 # 95 % of new engines lie above and below the two ends
calibration.predict(scope=CalibrationScope.SAME_ENGINE, engine_id="E3")   # another burn of one engine
```

`scripts/calibration_coverage.py` draws campaigns with a known truth, three burns for each engine, and counts how many new
engines the 95 % interval holds. The last column is what the package handed over until version 0.10, a normal distribution
with the estimated variances, cut at three standard deviations:

<!-- evidence:calibration-coverage -->
| Engines | Spread between engines / burns, uncertainty of a measurement | New engine inside | Width over known spread | Another burn of one engine inside | Until version 0.10 |
|---|---|---|---|---|---|
| 2 | 1.0 % / 0.4 %, 0.1 % | refused | - | 95.1 % | 71.7 % |
| 3 | 1.0 % / 0.4 %, 0.1 % | 96.1 % | 2.0 | 94.7 % | 78.8 % |
| 4 | 1.0 % / 0.4 %, 0.1 % | 95.4 % | 1.6 | 94.3 % | 84.0 % |
| 5 | 1.0 % / 0.4 %, 0.1 % | 94.9 % | 1.4 | 94.7 % | 86.1 % |
| 6 | 1.0 % / 0.4 %, 0.1 % | 95.9 % | 1.3 | 94.5 % | 88.7 % |
| 8 | 1.0 % / 0.4 %, 0.1 % | 94.9 % | 1.2 | 95.5 % | 89.6 % |
| 10 | 1.0 % / 0.4 %, 0.1 % | 94.8 % | 1.2 | 94.9 % | 90.0 % |
| 20 | 1.0 % / 0.4 %, 0.1 % | 94.6 % | 1.1 | 95.1 % | 92.0 % |
| 2 | 0.4 % / 1.0 %, 0.3 % | refused | - | 94.8 % | 85.6 % |
| 3 | 0.4 % / 1.0 %, 0.3 % | 98.7 % | 1.8 | 95.1 % | 90.1 % |
| 4 | 0.4 % / 1.0 %, 0.3 % | 98.1 % | 1.5 | 95.2 % | 91.1 % |
| 5 | 0.4 % / 1.0 %, 0.3 % | 97.6 % | 1.4 | 95.8 % | 91.9 % |
| 6 | 0.4 % / 1.0 %, 0.3 % | 97.9 % | 1.3 | 94.9 % | 93.6 % |
| 8 | 0.4 % / 1.0 %, 0.3 % | 97.0 % | 1.2 | 94.7 % | 93.3 % |
| 10 | 0.4 % / 1.0 %, 0.3 % | 96.6 % | 1.1 | 94.6 % | 93.8 % |
| 20 | 0.4 % / 1.0 %, 0.3 % | 96.6 % | 1.1 | 94.9 % | 95.2 % |
| 2 | 1.0 % / 0.2 %, 1.0 % | refused | - | 99.1 % | 61.2 % |
| 3 | 1.0 % / 0.2 %, 1.0 % | 97.9 % | 2.5 | 98.8 % | 70.8 % |
| 4 | 1.0 % / 0.2 %, 1.0 % | 97.2 % | 1.9 | 98.7 % | 76.2 % |
| 5 | 1.0 % / 0.2 %, 1.0 % | 97.5 % | 1.7 | 98.5 % | 81.5 % |
| 6 | 1.0 % / 0.2 %, 1.0 % | 96.4 % | 1.5 | 98.5 % | 82.4 % |
| 8 | 1.0 % / 0.2 %, 1.0 % | 95.9 % | 1.4 | 98.5 % | 86.8 % |
| 10 | 1.0 % / 0.2 %, 1.0 % | 95.6 % | 1.3 | 97.8 % | 87.9 % |
| 20 | 1.0 % / 0.2 %, 1.0 % | 95.7 % | 1.1 | 97.6 % | 92.1 % |
| 2 | 0.4 % / 0.1 %, 1.0 % | refused | - | 99.4 % | 57.3 % |
| 3 | 0.4 % / 0.1 %, 1.0 % | 99.8 % | 4.2 | 99.2 % | 64.4 % |
| 4 | 0.4 % / 0.1 %, 1.0 % | 99.5 % | 3.2 | 98.8 % | 69.9 % |
| 5 | 0.4 % / 0.1 %, 1.0 % | 99.5 % | 2.7 | 98.9 % | 72.7 % |
| 6 | 0.4 % / 0.1 %, 1.0 % | 99.0 % | 2.4 | 98.2 % | 72.1 % |
| 8 | 0.4 % / 0.1 %, 1.0 % | 98.9 % | 2.1 | 98.4 % | 75.9 % |
| 10 | 0.4 % / 0.1 %, 1.0 % | 98.8 % | 1.9 | 98.4 % | 78.6 % |
| 20 | 0.4 % / 0.1 %, 1.0 % | 97.7 % | 1.6 | 98.1 % | 84.0 % |
<!-- /evidence -->

- **Two engines give no interval.** They show one difference, and that does not tell how large such differences usually are.
  The function refuses and says so.
- **Three engines give a wide interval**, about twice as wide as with known variances and up to four times where the measurements are
  uncertain. That is what the data say.
- **Uncertain measurements make the interval wider than necessary.** Where they hide the difference between engines, the data allow
  everything from no difference to a large one, and the interval holds more than 95 %.
- The interval assumes a normal spread. It contains no error that is common to all measurements, no change of the
  operating condition and no error of the model that the scale corrects.

`tests/test_calibration_prediction.py` compares the variance between engines and the consensus with statsmodels, and the intervals with
Student's distribution, with chi-square quantiles of SciPy and with random draws.

## Using the result

`consensus_scale` is a deterministic correction to the base engine model. It
must be applied before residual sampling. Two residual populations are exposed:

- `CalibrationScope.POPULATION`: a future burn from a randomly selected engine,
  using between-engine plus within-engine process variance and the uncertainty of the consensus;
- `CalibrationScope.SAME_ENGINE`: another burn from an engine whose persistent
  effect is corrected, using the variance between burns and the uncertainty of the mean of the engine with the fewest burns.

`residual_uncertain_parameter()` returns a factor centered at one with the same Student's
distribution as `predict()`, compatible with `ScenarioConditionalUncertainty`. It is cut where 0.1 % of the
probability lies beyond on each side, or at `coverage_factor` scales if that is given. Its source
contains the complete calibration SHA-256.

```python
calibration = calibrate_hot_fire_scale(
    "thrust_scale",
    measurements,
    source="qualification campaign Q1",
    rationale="rated-condition thrust/model ratios",
)

corrected_thrust = model_thrust * calibration.consensus_scale
residual = calibration.residual_uncertain_parameter(
    scope=CalibrationScope.POPULATION,
)
```

Do not multiply the consensus correction into every residual draw twice. The
residual parameter is centered at one because the deterministic base has
already been corrected.

## Paired multivariate calibration

`HotFireVectorMeasurement` records an ordered vector of scales from one
engine/run and the complete standard measurement-uncertainty covariance matrix
in squared scale units. Every record in a fit must have the same parameter
order and operating-condition identifier. The matrix must be symmetric and
positive semidefinite. Off-diagonal measurement covariance is not assumed zero.

For parameters `p` and `q`, the pooled within-engine cross-covariance is

```text
S_within[p,q] = sum_i sum_j
    (y_ijp - mean_ip) (y_ijq - mean_iq) / (N - k)
```

and the expected contribution of declared same-run measurement covariance is

```text
M_within[p,q] = sum_i (1 - 1/n_i) sum_j C_ij[p,q] / (N - k)
```

The physical within-engine estimate is `S_within - M_within`. Between-engine
cross-covariance uses the sample covariance of paired engine means minus the
average covariance of an engine mean. Marginal diagonal variances remain the
nonnegative Mandel-Paule results from the scalar fits. Consequently the method
is explicitly identified as a hybrid marginal/random-effects plus paired
method-of-moments estimator, not a full multivariate REML fit.

Finite data and measurement subtraction can produce a raw correlation matrix
that is not positive definite. Pairwise coefficients are first limited to the
open physical interval; if necessary, all off-diagonal terms are then shrunk
uniformly toward the identity. Clip count, shrinkage fraction, iteration count,
raw matrix, and effective matrix are retained in
`CorrelationRegularizationEvidence`. No regularization is hidden.

```python
calibration = calibrate_hot_fire_multivariate(
    paired_measurements,
    source="qualification campaign Q2",
    rationale="paired thrust, Isp, and duration residuals",
)

corrected_thrust = model_thrust * calibration.marginals[0].consensus_scale
parameters, correlation = calibration.residual_model(
    scope=CalibrationScope.POPULATION,
)
```

`rocket_propulsion_hot_fire_multivariate_calibration_v1` persistence stores the
complete measurements, covariance matrices, marginal fits, numerical evidence,
references, warnings, and SHA-256. Reopening reruns the calibration and rejects
both hash changes and derived-result tampering. See
`examples/hot_fire_multivariate_calibration.py` for a three-parameter campaign.

## Credibility boundary

This is a variance-component calibration, not a complete Bayesian engine
digital twin. The sampling uncertainty of the variance components enters predictions through the degrees of
freedom and is not itself a distribution. The fit does not model time drift, censoring, outliers,
autocorrelation, operating-condition response surfaces, nonlinear/tail
dependence beyond a Gaussian copula, or manufacturing sub-hierarchies. The
paired method also assumes measurement errors from different runs are
independent after each run's declared covariance is applied.

Model-form and qualification-to-flight effects must not be hidden inside these
aleatory variances. The implemented independent evidence and layered-composition
workflow is documented in
[`MODEL_DISCREPANCY_TRANSFER.md`](MODEL_DISCREPANCY_TRANSFER.md).

These omissions are reported in warnings and must not be hidden by interpreting
the fitted residual distribution as total uncertainty. NASA/SP-2009-569 and
NASA-STD-7009B support keeping data evidence, parameter uncertainty, model
knowledge, and intended use explicit.

## Primary references

- NIST TN 1297, *Guidelines for Evaluating and Expressing the Uncertainty of
  NIST Measurement Results*:
  <https://www.nist.gov/pml/nist-technical-note-1297>
- NIST/SEMATECH e-Handbook §7.4.4, *Variance Components*:
  <https://www.itl.nist.gov/div898/handbook/prc/section4/prc44.htm>
- NIST Dataplot, *Consensus Mean*:
  <https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/consmean.htm>
- JCGM 100:2008, *Guide to the Expression of Uncertainty in Measurement*:
  <https://www.bipm.org/documents/20126/2071204/JCGM_100_2008_E.pdf>
- J. P. T. Higgins, S. G. Thompson and D. J. Spiegelhalter, *A re-evaluation of random-effects meta-analysis*,
  J. Royal Statistical Society A 172(1), 137-159, 2009 (sections 5.2, 5.4 and 8.3) [HIGGINS-2009]:
  <https://doi.org/10.1111/j.1467-985X.2008.00552.x>
- W. Viechtbauer, *Confidence intervals for the amount of heterogeneity in meta-analysis*, Statistics in Medicine 26(1), 37-52,
  2007 [VIECHTBAUER-2007]: <https://doi.org/10.1002/sim.2514>
- K. Nagashima, H. Noma and T. A. Furukawa, *Prediction intervals for random-effects meta-analysis: a confidence distribution
  approach*, Statistical Methods in Medical Research 28(6), 1689-1702, 2019 [NAGASHIMA-2019]:
  <https://doi.org/10.1177/0962280218773520>
- H. Noma and G. Schwarzer, *Frequentist prediction intervals for random-effects meta-analysis via confidence-distribution
  propagation*, 2026 [NOMA-SCHWARZER-2026]: <https://arxiv.org/abs/2608.26527>
- NASA/SP-2009-569, *Bayesian Inference for NASA Probabilistic Risk and
  Reliability Analysis*:
  <https://ntrs.nasa.gov/citations/20090023159>
- NASA-STD-7009B, *Standard for Models and Simulations*:
  <https://standards.nasa.gov/standard/NASA/NASA-STD-7009>

