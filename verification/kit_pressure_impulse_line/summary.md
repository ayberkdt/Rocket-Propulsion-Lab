# KIT impulse-line dynamics

The conservative pressure-and-flow cells use liquid inertia, laminar flow resistance and compressibility. The continuous reference includes terminal compliance and uses the exact harmonic pipe impedance for each viscous closure. The modal implementation also has a separate radial convergence test against the closed-form Bessel impedance at fixed axial resolution. The reported error is the largest complex gain difference between 2 and 30 Hz.

| Axial cells | Viscous radial modes | Maximum complex gain error |
| ---: | ---: | ---: |
| 8 | 0 | 0.0435 |
| 16 | 0 | 0.0109 |
| 32 | 0 | 0.00271 |
| 8 | 16 | 0.0185 |
| 16 | 16 | 0.00464 |
| 32 | 16 | 0.00117 |

The silicone comparison uses Fig. 7 step records to estimate the propagation speed from the reference-to-line delay at 10% of the normalized pressure step. The 0.5 ms digitized sample interval limits that estimate. Each model uses the same viscosity and wave speed and a closed end without added terminal compliance. The comparison uses the Fig. 8 amplitude curves without adjusting the viscous parameters.

| Tube | Inferred speed | Viscous radial modes | Measured peak | Modeled peak | Measured gain | Modeled gain | Step RMSE |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 150 mm | 47.7 m/s | 0 | 58.5 Hz | 80.5 Hz | 3.43 | 18.32 | 0.288 |
| 150 mm | 47.7 m/s | 16 | 58.5 Hz | 74.3 Hz | 3.43 | 9.09 | 0.197 |
| 300 mm | 45.9 m/s | 0 | 30.9 Hz | 37.7 Hz | 3.08 | 9.41 | 0.304 |
| 300 mm | 45.9 m/s | 16 | 30.9 Hz | 34.8 Hz | 3.08 | 6.01 | 0.190 |

Frequency-dependent shear moves both resonance peaks toward the measured frequencies and gains. The remaining mismatch can also reflect viscoelastic silicone, the 13 mm inlet needle, the flexible sensor adapter and the cavity. Installed KIT line dimensions and dynamic measurements remain necessary for validation on the KIT rig.

[Water-filled transducer experiment](https://link.springer.com/article/10.1007/s00348-024-03854-5) · [Womersley harmonic pipe solution](https://pmc.ncbi.nlm.nih.gov/articles/PMC1365740/) · [Bessel product expansion](https://dlmf.nist.gov/10.21.E15) · [Tube and cavity response](https://resolver.tudelft.nl/uuid:e88af84e-120f-4c27-8123-3225c2acd4ad) · [Run data](evidence.json)
