# Water-filled pressure transducer response

The 150 and 300 mm silicone lines have 1 mm inner diameter and 1 mm wall thickness. The reference sensor was flush-mounted in the calibration vessel. The numerical input is digitized from the vector paths in published Figs. 7 and 8. The source publishes normalized pressure and frequency curves. The extraction reproduces those plotted curves at fixed sampling points.

Natural frequency and damping come from a unity-DC-gain fit to the log amplitude through 1.45 times the observed resonance. The optional delay comes from phase up to the observed resonance. Phase above that frequency through 120 Hz and the plotted time history are excluded from the fitting. The two figures describe the same experimental configurations.

| Tube | Fitted natural frequency | Damping | Fitted delay | Phase holdout RMSE, without → with delay | Step RMSE, without → with delay |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 150 mm | 60.12 Hz | 0.145 | 0.46 ms | 4.2 → 15.9° | 0.0229 → 0.0144 |
| 300 mm | 31.68 Hz | 0.161 | 1.40 ms | 63.9 → 40.0° | 0.0539 → 0.0338 |

The step RMSE is in normalized pressure units. The frequency-domain fit is an effective approximation near the first resonance. The measurements include higher-frequency features that a single second-order response and constant delay cannot represent. The fitted values apply to the two published silicone lines. KIT requires its own installed sensor calibration.

[Digitized numeric evidence](evidence.json) · [Source experiment, Figs. 7 and 8](https://doi.org/10.1007/s00348-024-03854-5)
