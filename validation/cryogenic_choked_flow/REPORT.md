# Critical flow of cryogens through venturis

Subcooled and supercritical nitrogen, methane, hydrogen and oxygen expand through smooth venturis with throats of 3 to 4 mm until the flow chokes: 289 runs of NASA from the
1970s [NASA-TP-1484, NASA-TN-D-8169]. The [model](../../docs/CRYOGENIC_CRITICAL_FLOW.md) gets the stagnation state and one nozzle coefficient of 0.97, which comes from runs with gas. Nothing is fitted.
The [declaration](declaration.json) was committed before any run was calculated.

## Outcome

**The declared limit holds for two of the four fluids.** 266 of 289 runs lie within 10 %, but the limit asked for 95 % of the runs of every fluid.

<!-- evidence:choked-flow-by-fluid -->
| Fluid | Model | Runs | Computed against measured flux, % | Outcome | Within 10 %, at least 95 % of the runs |
|---|---|---|---|---|---|
| nitrogen | delayed boiling, below the critical temperature | 87 | +2.2 (-20 … +3.7) | 55 consistent, 23 model error, 9 not decidable | 106 of 117: **no** |
| nitrogen | equilibrium, above it | 30 | -0.2 (-2.6 … +2.1) | 30 consistent | – |
| methane | delayed boiling, below the critical temperature | 42 | +2.1 (-5.0 … +4.1) | 35 consistent, 7 not decidable | 48 of 48: yes |
| methane | equilibrium, above it | 6 | +0.6 (-1.9 … +2.1) | 6 consistent | – |
| hydrogen | delayed boiling, below the critical temperature | 22 | +1.2 (-15 … +5.0) | 20 consistent, 1 model error, 1 not decidable | 21 of 22: yes |
| oxygen | delayed boiling, below the critical temperature | 76 | +5.3 (-16 … +8.9) | 76 not decidable | 91 of 102: **no** |
| oxygen | equilibrium, above it | 26 | -0.5 (-25 … +4.5) | 26 not decidable | – |
<!-- /evidence -->

The throat pressure is not predicted. Both reports had said so, and no limit was declared for it.

## Where the model fails

The table was made after the result was known.

<!-- evidence:choked-flow-by-saturation -->
| Saturation pressure over inlet pressure | Runs | Flux with delayed boiling, % | Flux with equilibrium, % | Throat pressure, % |
|---|---|---|---|---|
| 0 to 0.2 | 70 | +3.0 (+1.1 … +6.5) | +3.0 (+0.9 … +6.3) | -5.3 (-91 … +7.9) |
| 0.2 to 0.4 | 67 | +2.9 (-1.7 … +6.3) | +2.1 (-3.2 … +5.8) | +0.0 (-10 … +23) |
| 0.4 to 0.5 | 27 | +2.4 (-3.7 … +7.2) | +1.0 (-6.0 … +5.3) | +5.5 (-1.6 … +29) |
| 0.5 to 0.6 | 25 | +0.3 (-5.5 … +8.3) | -2.8 (-9.9 … +4.1) | +18 (+4.1 … +35) |
| 0.6 to 0.7 | 17 | -3.5 (-15 … +8.9) | -8.1 (-23 … -1.8) | +38 (+11 … +55) |
| 0.7 to 0.8 | 9 | -11 (-16 … -0.5) | -21 (-33 … -10) | +40 (+5.5 … +65) |
| 0.8 to 1 | 12 | -14 (-20 … +2.8) | -34 (-46 … -9.8) | +33 (+1.9 … +71) |
<!-- /evidence -->

- **Liquid close to saturation.** The closer the pressure at which boiling can begin comes to the inlet pressure, the more flow passes than the model allows, up to 20 %. The measured throat pressure
  lies 0.1 to 0.25 of the critical pressure below that at which the liquid could boil: it is superheated there and has hardly boiled. The model lets it boil too early.
  Equilibrium is worse in this whole range.
- **Oxygen just above its critical temperature at low pressure.** Eight runs at 159 K and 15 to 36 bar pass 7 to 34 % more than calculated. The oxygen is a gas there, and the measured throat pressure agrees with
  that of a gas. At 15 bar the printed flux is 30 % above the largest flux of the isentrope, more than any adiabatic flow from the printed state can carry. Either the printed state or the printed flow does not
  belong to this gas. The report states no error of the flow. Nitrogen at the same reduced temperature, measured at higher pressures, agrees within 2.6 %.
- **Cold oxygen.** At strong subcooling the calculated flow of oxygen is 5.5 % too large in the median, that of nitrogen and methane 3 %. The authors found the same with their calculation. A nozzle coefficient
  from gas need not hold for a liquid of ten times the density.

## What the errors of the source mean

Table IV of NASA-TP-1484 gives each error twice, in per cent of the average value and as an absolute value. For the smallest flows the second is three times larger. A run counts as a model error only if it lies
outside the larger one. The first version of the declaration had used the per cent alone; the result with it is in the history of `result.json`.

## Consequence for the library

`critical_flow` keeps the rule of the authors: delayed boiling below the critical temperature, equilibrium above it. It adds a warning when the saturation pressure on the isentrope exceeds 0.6 of the inlet
pressure. This number was read off the table above, so these runs do not confirm it.
