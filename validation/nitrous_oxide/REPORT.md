# Critical flow of nitrous oxide through one hole

Comparison with the critical point of the flow of saturated nitrous oxide at about 45 bar through a hole of 1.5 mm [AEROSPACE-2021-N2O]. The rules stand in
[`declaration.json`](declaration.json), the numbers in [`result.json`](result.json).

## Outcome

- **The homogeneous equilibrium model gives the critical flow** within the stated error of 11 %.
- **It gives the critical pressure drop at least 21 % too small.** The flow chokes later than the model says.
- **The weighted mean of Dyer gives at least 21 % too much flow** at the measured pressure drop. It is an upper estimate and not a prediction of the critical flow.

<!-- evidence:flashing-flow -->
| Quantity and model | Measured | Computed | Band | Outcome |
|---|---|---|---|---|
| critical mass flow, homogeneous equilibrium | 45.4 ± 5.0 g/s | 43.4 | 40.5 … 46.4 | consistent |
| critical mass flow, weighted mean of Dyer at the measured drop | 45.4 ± 5.0 g/s | 63.7 | 60.1 … 67.4 | model error of at least 21 % |
| critical pressure drop, homogeneous equilibrium | 17.0 ± 0.9 bar | 12.2 | 11.9 … 12.6 | model error of at least 21 % |
<!-- /evidence -->

The band covers a supply of 44 to 46 bar and a discharge coefficient of 0.85 to 0.95. The discharge coefficient is the authors' own and was measured with water. One hole and one
state are compared, so the result holds for these.

## References

[AEROSPACE-2021-N2O], [DYER-2007]: full entries in [REFERENCES.md](../../docs/REFERENCES.md).
