# KIT water pressure transfer

The archived heated differential is already reduced to the heated span. The thesis describes a length-based correction for unheated nickel and stainless pipe. The raw sensor differential, meter calibration, and as-built bore survey were unavailable. The water tests use the 17.1 mm drawing diameter and an assumed 150 kPa inlet pressure.

The 4 isothermal points in this range give a mean observed-to-Filonenko Darcy-factor ratio of 0.9747. 4 of their plotted Darcy-factor intervals contain the original Filonenko prediction. Only the friction component is scaled when transferring this ratio to the heated runs. Measured inlet and outlet temperatures condition the heat input in every heated comparison.

| Uniform heated group | Runs | Nominal bias | Nickel-only reduction bias | Isothermal-ratio bias | Within pressure uncertainty after transfer |
| --- | ---: | ---: | ---: | ---: | ---: |
| Within isothermal Reynolds range | 11 | +119.4 Pa | +119.6 Pa | +32.9 Pa | 2/11 |
| Above isothermal Reynolds range | 6 | +174.2 Pa | +164.9 Pa | +70.8 Pa | 0/6 |
| All heated runs with Re >= 30,000 | 17 | +138.8 Pa | +135.6 Pa | +46.3 Pa | 2/17 |

The pressure-equivalent flow shift averages -2.10%. In 15/17 runs its magnitude is inside the run's expanded flow uncertainty. Each shift was rerun through the steady model at the measured thermal endpoints, with a maximum pressure residual of 2.2 Pa. Maintaining those endpoints requires a mean change of -111.1 W in inferred water heating. At fixed flow, smooth-tube diameter scaling gives a mean equivalent bore change of +0.136 mm. This is a sensitivity estimate from Darcy scaling.

The data support a shared hydraulic residual across operating conditions on this rig. The isothermal estimate inherits the plotted flow coordinate and instrument uncertainties. Flow, diameter, the reduction model, and friction remain confounded. The transfer is an evidence check and carries no runtime calibration.

Source: [KIT thesis, Fig. 3.10 and pressure reduction in §3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136).

## Can one instrument correction explain the high-flow residual?

For each run, solve the flow interval that reaches the published pressure band while staying within the published flow band. The inlet and outlet temperatures stay at the recorded nominal values. Separately, take the pressure-zero interval implied by the nominal prediction and published pressure band. Dividing that interval by the heated-inlet dynamic pressure yields the range for a velocity-head correction subtracted from the nominal prediction. For each hypothesis, find the largest set of runs that shares one value. These are sensitivity checks at fixed conditions.

| Hypothesis | Individually compatible | Largest shared subset | Representative value |
| :--- | ---: | ---: | ---: |
| One multiplicative flow change | 16/17 | 9/17 | -2.23% |
| One pressure offset subtracted from the nominal prediction | 17/17 | 6/17 | +106.6 Pa |
| One multiplier of heated-inlet dynamic pressure | 17/17 | 11/17 | +0.0712 |

A velocity-head term represents a geometry or pressure-reduction effect proportional to local dynamic pressure. Actual tap dimensions and raw differential are needed to relate this sensitivity to the rig. The run-level data record the compatible conditions and their intervals.
