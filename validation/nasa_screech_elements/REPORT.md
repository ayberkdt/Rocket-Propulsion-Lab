# A rule for screech from 421 elements, tried on injectors with 157, 201, 397 and 992

In the firings of the case [nasa_screech](../nasa_screech/REPORT.md) the hydrogen velocity at which the engine begins to screech depends on the bore of the oxygen tube, `u_H = 204 m/s (D_O/1.32 mm)^-1.57`, and on nothing else that was varied: the
exponents of pressure, contraction ratio, flow and hydrogen area are zero within twice their standard errors, that of the mixture ratio is 0.22. Is this a rule or only a line through one series of injectors?

It was fixed, with its range for new injectors, before any other firing was read ([script](../../scripts/screech_rule.py)). Then two later reports of the same program were opened, one after the other.

## Outcome

**The rule fails, and so do three others.** The declared limit asks that at least 80 % of the transitions of usual elements in a report lie inside the range for new injectors, 0.75 to 1.33 times the rule.

<!-- evidence:screech-series -->
| Injectors | Transitions | Hydrogen velocity, m/s | Measured over rule: bore of the oxygen tube | Measured over rule: area of all oxygen tubes | Measured over rule: velocity ratio | Measured over rule: correlation |
|---|---|---|---|---|---|---|
| 157 elements, NASA TM X-2982 | 3 | 265 to 293 | 1.71 to 1.89 | 0.79 to 0.87 | 0.64 to 0.71 | 1.56 to 1.72 |
| 992 elements, NASA TN D-4851 | 7 | 124 to 220 | 0.24 to 0.42 | 0.46 to 0.82 | 0.38 to 0.77 | 0.26 to 0.54 |
| 397 elements, NASA TN D-4851 | 4 | 36 to 68 | 0.17 to 0.33 | 0.17 to 0.32 | 0.13 to 0.29 | 0.15 to 0.37 |
| 201 elements, NASA TN D-4851 | 1 | 41 | 0.26 | 0.15 | 0.13 | 0.25 |
<!-- /evidence -->

- [NASA-TM-X-2982-HANNUM-1974] has 157 elements. The rule over the bore is too low by a factor of 1.7 to 1.9. Read over the area of all oxygen tubes together, the same line fits. That was seen while the numbers were typed, so this report could no
  longer test it.
- [NASA-TN-D-4851-SALMI-1968] was the test of that second reading. Nobody here had opened it when the [declaration](declaration.json) was committed. One of its twelve transitions lies inside the range.
- The injector with 397 elements differs little from the 421 elements that gave the rule: the same bore, 6 % less hydrogen area, almost the same flow per element. It screeches at 36 to 68 m/s instead of 204.

## What makes the difference

The 397 elements fill the face evenly up to the wall. The authors of NASA TN D-4851 believe that the ring without elements at the wall made the older injectors, which lack them there, so much less stable, and that this is why their correlation takes
another value. Nothing in the four rules knows that ring, and none of the reports used here changes it alone. So the explanation is theirs, not a result of this comparison.

Details of the element matter as much as its size. The injectors of this table have the same areas:

<!-- evidence:screech-details -->
| Injector | Hydrogen temperature, K | Hydrogen velocity, m/s |
|---|---|---|
| parallel hydrogen | 62.8 | 293 |
| hydrogen inclined by 15 degrees | 58.3 | 265 |
| hydrogen inclined by 30 degrees | 51.1 | 218 |
| hydrogen inclined by 45 degrees | 46.1 | 181 |
| with washers that center the tube | 58.3 | 265 |
| thick tube end | 51.7 | 222 |
| thin tube end | 53.9 | 237 |
| tube 0.6 mm in front of the face | 61.1 | 283 |
| tube 6.4 mm in front of the face | 60.0 | 276 |
| tube 12.7 mm in front of the face | 74.4 | 361 |
| tube 19 mm in front of the face | 78.9 | 386 |
| tube 31.8 mm in front of the face | stable at 30.5 | – |
| tube 2.5 mm behind the face | 53.3 | 233 |
| tube 5.1 mm behind the face | 48.3 | 198 |
| tube 8.4 mm behind the face | stable at 31.7 | – |
| 421 elements, tube 7.6 mm behind the face | 38.9 | 69 |
| 421 elements, tube 12.7 mm behind the face | stable at 30.5 | – |
<!-- /evidence -->

## How sure is a rule that was tested only on its own series?

<!-- evidence:screech-new-series -->
| Rule over the | Measured over rule, new injector of the same series | Injector of another series |
|---|---|---|
| bore of the oxygen tube | 0.75 to 1.33 | 0.06 to 4.3 |
| area of all oxygen tubes | 0.75 to 1.33 | 0.06 to 3.2 |
<!-- /evidence -->

Both ranges hold 90 % and come from the same calculation with [`studies.model_error`](../../docs/MODEL_ERRORS.md). In the first, every injector counts as one experiment, in the second every series of injectors: five of them. A test that leaves out
one injector at a time looks strict and says nothing about the next series.

## What this shows and what not

- Data of one program with one pattern of elements cannot give a rule for screech, however many firings it has.
- The library does not offer the rule. It stays here so that the test can be repeated.
- All of these firings were made in one chamber diameter. How the limit moves with the size of the chamber is untouched by this comparison.
- The rows of NASA TM X-2982 are its cross plots at a mixture ratio of 5. Those of NASA TN D-4851 are single firings that scatter: with 992 elements the velocity at the transition lies between 124 and 220 m/s.
