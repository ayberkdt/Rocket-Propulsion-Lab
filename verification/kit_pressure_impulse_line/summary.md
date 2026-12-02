# KIT impulse-line dynamics

The conservative pressure-and-flow cells use liquid inertia, laminar flow resistance and compressibility. The continuous reference includes terminal compliance and cascades the exact harmonic impedance of each tube section. The modal implementation also has a separate radial convergence test against the closed-form Bessel impedance at fixed axial resolution. The reported error is the largest complex gain difference between 2 and 30 Hz.

| Main tube cells | Viscous radial modes | Inlet needle | Maximum complex gain error |
| ---: | ---: | :--- | ---: |
| 8 | 0 | Omitted | 0.0435 |
| 16 | 0 | Omitted | 0.0109 |
| 32 | 0 | Omitted | 0.00271 |
| 8 | 16 | Omitted | 0.0185 |
| 16 | 16 | Omitted | 0.00464 |
| 32 | 16 | Omitted | 0.00117 |
| 8 | 16 | Included | 0.00263 |
| 16 | 16 | Included | 0.00066 |
| 32 | 16 | Included | 0.000167 |

The silicone comparison uses Fig. 7 step records to estimate the propagation speed from the reference-to-line delay at 10% of the normalized pressure step. The 0.5 ms digitized sample interval limits that estimate. Each model keeps the same viscosity and silicone wave speed and a closed end without added terminal compliance. The needle case uses the published 13 mm length and 0.7 mm bore with the rigid-wall approximation. Figure 8 supplies the amplitude curves used for comparison. Fluid and load parameters are fixed across cases.

| Tube | Inferred speed | Viscous radial modes | Inlet needle | Measured peak | Modeled peak | Measured gain | Modeled gain | Step RMSE |
| ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 150 mm | 47.7 m/s | 0 | Omitted | 58.5 Hz | 80.5 Hz | 3.43 | 18.32 | 0.288 |
| 150 mm | 47.7 m/s | 16 | Omitted | 58.5 Hz | 74.3 Hz | 3.43 | 9.09 | 0.197 |
| 150 mm | 47.7 m/s | 16 | Included | 58.5 Hz | 63.4 Hz | 3.43 | 7.01 | 0.110 |
| 300 mm | 45.9 m/s | 0 | Omitted | 30.9 Hz | 37.7 Hz | 3.08 | 9.41 | 0.304 |
| 300 mm | 45.9 m/s | 16 | Omitted | 30.9 Hz | 34.8 Hz | 3.08 | 6.01 | 0.190 |
| 300 mm | 45.9 m/s | 16 | Included | 30.9 Hz | 32.2 Hz | 3.08 | 5.16 | 0.113 |

Including the inlet needle reduces peak frequency, gain and step error for both lengths. Residual mismatch can reflect viscoelastic silicone, the bore transition, the flexible sensor adapter and the sensor cavity. Installed KIT line dimensions and dynamic measurements remain necessary for rig validation.

[Water-filled transducer experiment](https://link.springer.com/article/10.1007/s00348-024-03854-5) · [Womersley harmonic pipe solution](https://pmc.ncbi.nlm.nih.gov/articles/PMC1365740/) · [Bessel product expansion](https://dlmf.nist.gov/10.21.E15) · [Tube and cavity response](https://resolver.tudelft.nl/uuid:e88af84e-120f-4c27-8123-3225c2acd4ad) · [Run data](evidence.json)
