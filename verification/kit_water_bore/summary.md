# KIT water bore sensitivity

The Appendix E.2 drawing gives a nominal 17.1 mm inner diameter and a 19.6 mm outer diameter for the instrumented wall. Figure 3.1 locates both tap chambers. The installed tap-adapter lengths and bore dimensions, raw tap signal, and a nickel bore survey were unavailable. Both models use the same nominal 17.1 mm bore in the archival nickel pressure subtraction.

The four isothermal points above Reynolds number 30,000 set one effective bore per friction law by zeroing the mean relative nickel-only reduced pressure residual. Plot-derived pressure uses the reported Darcy factor and Reynolds number with nominal geometry. The outer diameter stays at 19.6 mm. The 13 lower-Reynolds isothermal points and 17 high-flow heated workbook runs are held out. The heated model uses each measured flow and inlet and outlet temperature, with heat input inferred independently of pressure.

| Pressure law | Effective bore | Group | Nominal MAE | Fitted MAE | Within band, nominal → fitted |
| --- | ---: | --- | ---: | ---: | ---: |
| filonenko | 17.154 mm | High-flow isothermal fit | 90.9 Pa | 15.1 Pa | 4/4 → 4/4 |
| filonenko | 17.154 mm | Other isothermal | 18.9 Pa | 39.3 Pa | 13/13 → 13/13 |
| filonenko | 17.154 mm | Heated high-flow | 135.6 Pa | 53.5 Pa | 0/17 → 2/17 |
| colebrook smooth | 17.138 mm | High-flow isothermal fit | 65.2 Pa | 17.4 Pa | 4/4 → 4/4 |
| colebrook smooth | 17.138 mm | Other isothermal | 28.8 Pa | 48.1 Pa | 13/13 → 13/13 |
| colebrook smooth | 17.138 mm | Heated high-flow | 113.7 Pa | 55.5 Pa | 0/17 → 2/17 |

The isothermal bands use digitized plot intervals. Heated bands use the reported expanded uncertainty.

The fitted filonenko heated bias is +53.5 Pa. The largest associated shift in PM9 mean inner-wall temperature is 0.031 K.
The fitted colebrook smooth heated bias is +55.5 Pa. The largest associated shift in PM9 mean inner-wall temperature is 0.022 K.

Refinement from 24 to 48, 96 nominal axial cells changes individual fitted heated pressures by at most 0.315 Pa across both laws. The largest absolute fitted-bore change is 0.000000 µm.

The fitted bore represents an equivalent pressure correction. Its transfer depends on the friction law and confounds geometry, flow calibration, and tap reduction. Use surveyed dimensions for apparatus predictions. Resolving those effects requires the installed bore and tap survey plus raw tap pressure and synchronized flow measurements.

[KIT thesis, Fig. 3.1, §3.4 and E.2](https://publikationen.bibliothek.kit.edu/1000171445/153051136) · [Heated workbook](https://doi.org/10.35097/1421) · [Run-level results](evidence.json)
