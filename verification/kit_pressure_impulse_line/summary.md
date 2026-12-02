# KIT impulse-line dynamics

The conservative pressure-and-flow cells use liquid inertia, laminar flow resistance and compressibility. The continuous reference solves the same line equations analytically with terminal compliance. The reported error is the largest complex gain difference between 2 and 30 Hz.

| Axial cells | Maximum complex gain error |
| ---: | ---: |
| 8 | 0.0435 |
| 16 | 0.0109 |
| 32 | 0.00271 |

The silicone comparison uses Fig. 7 step records to estimate the propagation speed from the reference-to-line delay at 10% of the normalized pressure step. The 0.5 ms digitized sample interval limits that estimate. The pressure model assumes constant viscosity, a uniform effective speed and a closed end with no added terminal compliance. The Fig. 8 amplitude curves are used for comparison.

| Tube | Inferred speed | Measured peak | Modeled peak | Measured peak gain | Modeled peak gain | Step RMSE |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 150 mm | 47.7 m/s | 58.5 Hz | 80.5 Hz | 3.43 | 18.32 | 0.288 |
| 300 mm | 45.9 m/s | 30.9 Hz | 37.7 Hz | 3.08 | 9.41 | 0.304 |

The analytical check verifies spatial discretization of this line model. The silicone comparison also reflects wall and connector dynamics, frequency-dependent drag and cavity properties. Installed KIT line dimensions and dynamic measurement evidence are needed for rig validation.

[Water-filled transducer experiment](https://link.springer.com/article/10.1007/s00348-024-03854-5) · [Tube and cavity response](https://resolver.tudelft.nl/uuid:e88af84e-120f-4c27-8123-3225c2acd4ad) · [Run data](evidence.json)
