# Length of a coaxial flame

The combustor BKN of the German Aerospace Center burns one coaxial element behind a window [MARTIN-2022-BKN]. Its flames test the length that
[`injection.coaxial_flame`](../../docs/COAXIAL_FLAME.md) computes from laboratory flames of gases. For the combustor BKD with 42 elements the frequency of the first tangential mode is an indirect test.

The lengths for natural gas and for BKD were [registered](registration.json) before the results of the source had been read; `git log` shows it. The [declaration](declaration.json) with the
measured values followed.

## Outcome

- **Hydrogen: useful.** Two of three flames come out within 8 %, the third 45 to 57 % too long. From a momentum flux ratio of 47 to one of 95 the computed length stays the same, as
  the measured one does, because the hydrogen is thinner at the lower pressure. From 22 to 47 the computed length falls by 30 %, and the measured one does not fall.
- **Natural gas: three of four registered criteria are not met.** The flames LNG 1 to 3 are seven to eight times shorter than computed. The source says that violent oscillations of 10 to 13 % of the
  chamber pressure tear them apart. The one quiet flame is longer than the window. The model is therefore neither confirmed nor refuted for a quiet flame of natural gas, and it is useless for one that oscillates.
- **BKD: met.** With the computed flames 1T lies 0.2 and 1.8 % below the measured frequency at LP1 and LP4.

<!-- evidence:flame-criteria -->
| Criterion, registered before | Wanted | Found | Met |
|---|---|---|---|
| BKN: length inside the band | at least 3 of 4 | 0 of 4 | **no** |
| BKN: median of the difference | below 0.30 | 6.38 | **no** |
| BKN: order of the pairs of load points | at least 5 of 6 | 2 of 6 | **no** |
| BKD: frequency of 1T | within 0.03 at both load points | 0.0184 | yes |
<!-- /evidence -->

## Flames

<!-- evidence:flame-lengths -->
| Flame | Measured | Computed | Band | Difference, % | Remark |
|---|---|---|---|---|---|
| BKN, LNG 1 | 102 mm | 858 | 731 … 1033 | +746 | shortened by a limit cycle |
| BKN, LNG 2 | 102 mm | 749 | 638 … 901 | +638 | shortened by a limit cycle |
| BKN, LNG 3 | 143 mm | 995 | 848 … 1198 | +598 | shortened by a limit cycle |
| BKN, LNG 4 | longer than 254 mm | 657 | – | – | longer than the window |
| BKN, H2 1, light of OH | 201 mm | 217 | 180 … 267 | +7.7 | – |
| BKN, H2 1, blue light | 223 mm | 217 | 180 … 267 | -2.9 | – |
| BKN, H2 2, light of OH | 195 mm | 307 | 255 … 378 | +57 | – |
| BKN, H2 2, blue light | 211 mm | 307 | 255 … 378 | +45 | – |
| BKN, H2 3, light of OH | 219 mm | 220 | 182 … 271 | +0.4 | – |
| BKN, H2 3, blue light | 238 mm | 220 | 182 … 271 | -7.6 | – |
| BKD, 1T, LP1 | 10800 Hz | 10781 | 10486 … 11027 | -0.2 | – |
| BKD, 1T, LP4 | 10260 Hz | 10071 | 9830 … 10272 | -1.8 | – |
<!-- /evidence -->

The band is that of the constant, 4.6 to 6.5, and for hydrogen also of an oxygen temperature of 100 to 120 K. The measured length ends where the light has fallen to 75 % of its peak, so the tip lies further downstream.

## Limits

- Hydrogen was not registered: its conditions stand in the same figure as its lengths. The model had been committed before that page was opened.
- The temperature of the hydrogen is not printed. The momentum flux ratio asks for 160 to 164 K at all three points, which speaks for the assignment of the points.
- The constant comes from flames at 4 to 8 atm with density ratios of 0.06 to 0.07. Here the ratios are 0.006 to 0.09.
- The flame of the combustor CVRC cannot be computed: its fuel is slower than its oxidizer and cannot burn all of it.

## References

[MARTIN-2022-BKN], [MARTIN-2025-BKN-FTF], [SCHUMAKER-2008-COAX], [URBANO-2016-BKD]: full entries in [REFERENCES.md](../../docs/REFERENCES.md), pages in the declaration.
