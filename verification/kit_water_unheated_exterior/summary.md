# KIT unheated end exchange and low-flow wall residuals

The 48 water runs use measured inlet temperature and flow at Reynolds numbers below 10,000. The first solve uses nominal heater flux. The second adds a trial exterior coefficient of 40 W/(m²·K) on each unheated end and assumes 293.15 K ambient. The third infers heating from measured inlet and outlet temperatures and flow with the otherwise standard adiabatic ends. A fourth solve keeps the angular mixing coefficient applied at nominal heater power while inferring the heat.

PM9 inner-wall temperatures are reconstructed from the archived normalized profiles. Each angular shape error removes its own cross-sectional mean residual before computing RMSE. Published PM9 reduction and the inferred heat both use water calorimetry. PM9 wall measurements are kept out of the heat inference.

| Heating | Runs | Boundary | Outlet MAE | PM9 mean MAE | Average PM9 shape RMSE |
| --- | ---: | --- | ---: | ---: | ---: |
| top | 29 | nominal | 0.360 K | 0.684 K | 0.746 K |
| top | 29 | end exchange | 0.342 K | 0.674 K | 0.747 K |
| top | 29 | outlet conditioned | 0.000 K | 0.461 K | 0.961 K |
| top | 29 | conditioned fixed mixing | 0.000 K | 0.461 K | 0.570 K |
| bottom | 19 | nominal | 0.379 K | 0.497 K | 1.149 K |
| bottom | 19 | end exchange | 0.357 K | 0.484 K | 1.149 K |
| bottom | 19 | outlet conditioned | 0.000 K | 0.480 K | 1.341 K |
| bottom | 19 | conditioned fixed mixing | 0.000 K | 0.480 K | 0.992 K |

For the strongest initial PM9 mean error (top worksheet row 60), conditioning changes the residual from +3.16 K to +0.51 K. The inferred heater power changes by -249.7 W. The end-exchange trial for that run gives +13.0 W of net exterior loss.

The automatic angular calibration changes coefficient in 18 of 48 runs as the inferred heating crosses the nominal calibration envelope. Holding the nominal coefficient isolates the change in heat input when comparing the PM9 shape.

The end trial shifts outlet temperature by up to 0.066 K. The steady nickel heat budget closes to 1.62e-07 W. The installed end coefficients and run-by-run ambient temperatures are unavailable. The inferred heating can absorb errors in nominal electrical input, heat losses elsewhere and the outlet measurement boundary. The residual angular shape also depends on power distribution, water-side mixing and the wall-temperature reduction.

[KIT thesis, apparatus and sections E.2 and 3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136) · [Published water workbook](https://doi.org/10.35097/1421) · [Run-level metrics](evidence.json)
