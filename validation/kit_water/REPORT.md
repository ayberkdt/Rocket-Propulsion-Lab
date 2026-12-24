# Heated water tube at KIT

Comparison with 59 steady runs of an electrically heated tube of 17.1 mm bore with water at the Karlsruhe Institute of Technology
[KIT-WATER-ARCHIVE, KIT-LAUBE-THESIS]. It is the only case with a stated uncertainty for every run. The rules stand in [`declaration.json`](declaration.json), the
numbers in [`result.json`](result.json).

## Outcome

- **The pressure drop is within the stated uncertainty in 26 of 59 runs**; in the others the model is off by up to 9 % beyond it. The median difference is 1 %.
- **The outlet is warmer than measured in every run**, by 2 to 6 % of the temperature rise. This says that 1.5 to 6 % of the nominal heating power does not reach the water or was not
  there. It is a statement about the power and not about the tube, and the archive gives no uncertainty for it.
- **The excess of the wall over the water comes out 4 % high in the median**, between 2 % low and 14 % high. The archive gives no uncertainty of the absolute wall temperature.

<!-- evidence:water-tube -->
| Quantity | Runs | Computed against measured, %, median (range) | Outcome |
|---|---|---|---|
| pressure drop | 59 | +1.3 (-17 … +24) | 26 consistent, 33 model error |
| outlet temperature | 59 | +3.4 (+1.6 … +6.2) | 2 consistent, 57 model error |
| wall temperature | 59 | +3.6 (-1.8 … +14) | 59 not decidable |
<!-- /evidence -->

The band of the first and last quantity runs from the nominal power to the power that the measured outlet temperature implies.

The correlations were made for smooth tubes and developed flow, with a correction for the viscosity of the warm layer at the wall. Without this correction only
2 of 59 pressure drops lie within the uncertainty. More on this rig, also its unsteady runs: [thermal experiments](../../docs/THERMAL_EXPERIMENT_VALIDATION.md).

**This comparison is closed.** The model of the rig is a worked example in `rocket_propulsion.examples.kit_water`. It holds a drawing and fitted
constants of this rig, and no other part of the library uses it.

## References

[KIT-WATER-ARCHIVE], [KIT-LAUBE-THESIS]: full entries in [REFERENCES.md](../../docs/REFERENCES.md).
