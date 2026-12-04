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

Including the inlet needle reduces peak frequency, gain and step error for both lengths. Jentzsch et al. report unknown silicone modulus. The bore transition, the flexible sensor adapter, the wall and the sensor cavity may contribute to the remaining difference.

## Retarded wall compliance

The closed-end comparison uses a separate published silicone tube, 2.04 m long with a 9 mm bore. Its independently measured quasi-static area compliance is approximately 0.1804 mm²/kPa and the reported Voigt time is 2.5 ms. The same relaxed area compliance is used in the elastic and retarded cases. The closed-end boundary differs from the paper's resistive outlet. The material inputs belong to this tube. Installed KIT line dimensions, wall properties and pressure traces remain necessary for rig validation.

The continuous closed-end calculation gives an elastic peak gain of 14.4 at 2.20 Hz and a retarded peak gain of 10.3 at 2.20 Hz over 0.5–5.5 Hz.

| Axial cells | Maximum complex gain error with wall creep |
| ---: | ---: |
| 8 | 0.27 |
| 16 | 0.0686 |
| 32 | 0.0182 |

## Separate pressure legs

A synthetic 500 Pa step is applied to both taps with zero tap differential. The unequal lines are 0.05 m and 0.25 m long. The matched pair uses the shorter length on both sides. The peak indicated differential is 2.5e-12 Pa for the matched pair and 890.0 Pa for the unequal pair. These are modeled signals for the stated geometry and input. The analytical comparison couples the continuous lines through diaphragm volume balance at 5–60 Hz.

| Axial cells per leg | Maximum complex gain error |
| ---: | ---: |
| 8 | 0.212 |
| 16 | 0.0532 |
| 32 | 0.0133 |

## High-rate tap input and output replay

A synthetic isothermal replay with constant flow supplies 4,001 upstream pressure samples at 100 kHz. The instrument reports 4,002 comparisons, including one asynchronous observation. The physical solver takes 10 thermal steps. Against a direct instrument reference stepped at every pressure sample and observation timestamp, the largest indicated pressure difference is 1.93e-12 Pa. The comparison uses the same physical tap differential throughout the isothermal run.

A second replay uses the same absolute pressure input and adds a piecewise-linear flow ramp from 0.12 to 0.18 and then 0.14 kg/s, with the process inertia term enabled. The 0.25 ms numerical reference takes 160 thermal steps.

| Maximum thermal step | Thermal steps | Maximum indicated difference |
| ---: | ---: | ---: |
| 4 ms | 11 | 2.38 Pa |
| 2 ms | 21 | 0.565 Pa |
| 1 ms | 40 | 0.152 Pa |

## Hydrostatic pressure head

The water columns use 20 °C water. The warm descent uses 50 °C water on a 250 mm vertical return. The tap pressures start equal and receive the same 500 Pa step. The analytical indication sums the signed density-weighted heights.

| Geometry | Analytical head | Initial indication | Indication after 3 s |
| :--- | ---: | ---: | ---: |
| Two equal drops | 0.000 Pa | 0.000 Pa | 0.000 Pa |
| Upstream port 50 mm lower | 489.462 Pa | 489.462 Pa | 489.462 Pa |
| Cold ascent and warm descent to the same elevation | -24.936 Pa | -24.936 Pa | -24.936 Pa |

KIT Fig. 3.1 documents the pressure chambers. The installed impulse-line elevations and fill-liquid temperatures are required to apply this calculation on the rig.

## Pressure-dependent terminal gas

The upstream port starts with 5 µL of trapped gas at 150 kPa absolute and uses a polytropic exponent of 1.2. The synthetic runs share the same tap input on both sides and compare the peak absolute indication over 30 ms. An independent regression solves the same cavity using stored liquid volume and a scalar volume balance. Actual pocket volume and compression behaviour are needed for rig validation.

| Common tap step | Linearized peak | Polytropic peak | Maximum trace difference | Equilibrium gas volume |
| ---: | ---: | ---: | ---: | ---: |
| 5 Pa | 7.9505 Pa | 7.9504 Pa | 0.00038231 Pa | 99.997% |
| 40000 Pa | 63604 Pa | 54996 Pa | 18140 Pa | 82.120% |

[Water-filled transducer experiment](https://link.springer.com/article/10.1007/s00348-024-03854-5) · [KIT pressure chamber drawing](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=54) · [Polytropic air pocket in a water pipe](https://www.mdpi.com/2073-4441/10/11/1698) · [Transmitter installation guidance](https://www.emerson.com/is/content/emerson/en/measurement-instrumentation/technical/products/pressure/documents/doc-rosemount-3051s-00809-0200-4802.pdf#page=35) · [Common-mode pressure in impulse lines](https://www.emerson.com/content/dam/emerson/en/measurement-instrumentation/technical/products/pressure/documents/dl-rmt-3051-pressure-transmitter-76002.pdf#page=132) · [Silicone material measurements](https://doi.org/10.1299/jfst.4.234) · [Womersley harmonic pipe solution](https://pmc.ncbi.nlm.nih.gov/articles/PMC1365740/) · [Bessel product expansion](https://dlmf.nist.gov/10.21.E15) · [Tube and cavity response](https://resolver.tudelft.nl/uuid:e88af84e-120f-4c27-8123-3225c2acd4ad) · [Run data](evidence.json)
