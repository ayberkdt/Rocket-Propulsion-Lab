# Independent heated-water pipe pressure verification

Haine (1984) measured water pressure drop in a smooth copper tube. Table 1 gives a 15.9 mm bore, and the smooth-tube discussion in §4.1.1 gives a 2.25 m pressure span, matching the heated length in Figure 3.2(a). Appendix C provides the run headers used in the fixture.

The benchmark scores 11 of the 26 appendix runs. It applies the source's 8% heat-balance screen and a Reynolds range of 4,800–15,000 based on the series drawn in Figure 4.1 and the heat-balance note in Table 2. Several lower-Reynolds appendix runs report about 559 Pa at 125.1 kg/h and have no corresponding points in Figure 4.1. The header values and all exclusion reasons remain in the evidence.

The solver receives recorded flow, inlet temperature and calorimetric heating as uniform wall flux. It assumes 101.325 kPa absolute at the inlet and compares the predicted static differential with the measured differential. The reported outlet temperature shares information with the calorimetric input. This is a transfer check across apparatus geometries and the published smooth-tube data contain no pointwise pressure uncertainty bands.

| Momentum law | Mean signed error | MAE | MAPE | Underpredictions |
| --- | ---: | ---: | ---: | ---: |
| filonenko | -14.7 Pa | 30.7 Pa | 5.74% | 10/11 |
| blasius | -14.3 Pa | 34.6 Pa | 6.83% | 10/11 |
| colebrook | -23.4 Pa | 36.1 Pa | 7.77% | 10/11 |

The largest Filonenko outlet temperature discrepancy is 0.198 K. At the highest scored mean Reynolds number, 14,865, it predicts a pressure residual of +88.1 Pa and an absolute outlet pressure of 99.828 kPa. The Reynolds range is below the KIT high-flow group. Its pressure comparison shows how the error behaves on a longer, narrower copper tube with its own directly measured heated-span pressure.

[Haine, Chapter 3](https://mspace.lib.umanitoba.ca/server/api/core/bitstreams/a88e79a5-c29f-4c04-9c34-6ef905eec75b/content#page=32) · [Pressure series](https://mspace.lib.umanitoba.ca/server/api/core/bitstreams/a88e79a5-c29f-4c04-9c34-6ef905eec75b/content#page=53) · [Appendix C](https://mspace.lib.umanitoba.ca/server/api/core/bitstreams/a88e79a5-c29f-4c04-9c34-6ef905eec75b/content#page=131) · [Run-level results](evidence.json)
