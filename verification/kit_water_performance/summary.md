# KIT water solver performance

Both variants run in the same Windows process with Python 3.12.1, NumPy 2.2.6 and SciPy 1.14.1. Each API scenario uses one warm-up per variant and five timed calls per variant. The starting variant alternates on successive pairs. OpenBLAS and OpenMP are configured for one thread. Times include request parsing and response construction.

| Case | Integrated steps | Before, median | After, median | Runtime reduction | Response |
| --- | ---: | ---: | ---: | ---: | --- |
| Direct heating, implicit upwind | 112 | 1.268 s | 1.015 s | 20.0% | Identical SHA-256 |
| Electrical replay, remap and pressure sensor | 224 | 4.755 s | 3.689 s | 22.4% | Identical SHA-256 |
| Electrical heating and PEEK storage | 64 | 1.291 s | 0.963 s | 25.4% | Identical SHA-256 |

The direct case switches heated sectors and changes inlet temperature and flow. The replay includes prehistory, linear flow, a delayed thermal film, rough-pipe friction, lumped inertia and an instrument response. The separator case uses individual sector contact resistances and PEEK heat storage.

Thermal iterations evaluate only the needed property and heat-transfer terms. Pressure evaluations calculate their own friction terms. Fourier modes share the same axial and radial matrix bands and electrical response loads within each property iteration. Each mode assembles its original diagonal terms in the original order. The reference and optimized band matrices and boundary arrays were exactly equal in 45 grid and mode combinations.

All compared responses use the same mesh, integration settings and convergence tolerances. Each sorted-key JSON digest covers the full response, including temperatures, energy balances, sensor predictions and available pressure components. The timings apply to this machine and these workloads. The replay input is synthetic.

The water-ramp and transient-pressure experimental verification scripts were rerun. Both reproduced their previous evidence files byte for byte.
[Water-ramp V&V](../jackson_water_ramp/summary.md) · [Transient-pressure V&V](../kit_water_pressure_transient/summary.md)

To measure each checkout with the same scenarios, run `python -m scripts.kit_water_performance --repeats 5 --output kit-performance.json`. The optional `--profile` flag prints the cumulative profile for one named case. Set the same native-thread environment in each run. [Individual timings and result fingerprints](evidence.json)
