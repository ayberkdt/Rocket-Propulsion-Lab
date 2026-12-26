# A supersonic flame of hydrogen in hot air

NASA measured a hydrogen jet in hot, wet air at Mach 2 with a laser: 500 or 2000 shots at every place, and each gives the temperature and the mole fractions of O2, N2, H2O, H2 and OH at one instant [NASA-CR-189544-CHENG-1991]. From them follow mean and
fluctuation of the mixture fraction. That makes this flame a test for [averages over a fluctuating mixture and for flames with finite reaction rates](../../docs/TURBULENT_COMBUSTION.md) in which nothing has to be fitted.

The jet leaves a tube of 2.36 mm with 1780 m/s and 545 K, the air a nozzle around it with 1417 m/s and 1250 K. The flame begins about 20 diameters behind the nozzle.

## Outcome

**The flames of the library fail the declared limit.** A state holds for a part of the flame if at 80 % or more of its places the mean temperature is within 10 % and the mean mole fraction of water within 0.05. That was
[declared](declaration.json) before the calculation for the first three states of this table.

<!-- evidence:flame-models -->
| x/D | Part | State | Temperature within 10 % | Water within 0.05 |
|---|---|---|---|---|
| 0.85 and 10.8 | in front of the flame | unreacted mixture | 6 of 11 | 11 of 11 |
| 0.85 and 10.8 | in front of the flame | unreacted mixture, no fluctuation | 6 of 11 | 11 of 11 |
| 21.5 | its base | unreacted mixture | 0 of 7 | 3 of 7 |
| 21.5 | its base | equilibrium | 3 of 7 | 4 of 7 |
| 21.5 | its base | steady flamelet | 3 of 7 | 4 of 7 |
| 21.5 | its base | flamelet in time | 2 of 7 | 6 of 7 |
| 21.5 | its base | the same without hydroxyl in the air | 0 of 7 | 3 of 7 |
| 32.3 and 43.1 | in the flame | equilibrium | 6 of 18 | 13 of 18 |
| 32.3 and 43.1 | in the flame | steady flamelet | 7 of 18 | 14 of 18 |
| 32.3 and 43.1 | in the flame | flamelet in time | 13 of 18 | 13 of 18 |
| 32.3 and 43.1 | in the flame | the same without hydroxyl in the air | 0 of 18 | 2 of 18 |
| 32.3 and 43.1 | in the flame | equilibrium, no fluctuation | 5 of 18 | 11 of 18 |
| 64.7 and 86.1 | ambient air has come in | equilibrium | 8 of 9 | 6 of 9 |
| 64.7 and 86.1 | ambient air has come in | steady flamelet | 8 of 9 | 6 of 9 |
| 64.7 and 86.1 | ambient air has come in | flamelet in time | 7 of 9 | 6 of 9 |
| 64.7 and 86.1 | ambient air has come in | the same without hydroxyl in the air | 5 of 9 | 5 of 9 |
<!-- /evidence -->

- In front of the flame the composition is right at every place, the temperature at six of eleven. Of the other five, two are colder than 800 K, where the report has the temperature from the density with an error of up to 11 %.
- In the flame, equilibrium and steady flamelets are too hot. The fluctuation matters: without it even fewer places hold. The finite mixing rate does not, because it is below 7 1/s everywhere and the flames of this mixture lose only a few per cent there.
- In the last two profiles cold air of the room has come in, which the two streams do not have. Nothing was judged there.

## Why the flame is colder

<!-- evidence:flame-profile -->
| x/D | y/D | Mean mixture fraction | Measured, K | Equilibrium, K | Steady flamelet, K | Flamelet in time, K | The same without hydroxyl in the air, K |
|---|---|---|---|---|---|---|---|
| 32.3 | -1.61 | 0.0082 | 1510 | 1701 | 1670 | 1637 | 1284 |
| 32.3 | -1.08 | 0.0237 | 1543 | 2017 | 1941 | 1740 | 1204 |
| 32.3 | -0.54 | 0.0458 | 1703 | 2301 | 2210 | 1739 | 1101 |
| 32.3 | 0.0 | 0.0597 | 1760 | 2374 | 2345 | 1539 | 1037 |
| 32.3 | 0.54 | 0.0473 | 1954 | 2469 | 2444 | 1747 | 1077 |
| 32.3 | 1.08 | 0.0350 | 2002 | 2490 | 2466 | 1960 | 1128 |
| 32.3 | 1.61 | 0.0234 | 1946 | 2336 | 2314 | 1996 | 1187 |
| 32.3 | 2.15 | 0.0138 | 1798 | 2035 | 2021 | 1865 | 1244 |
| 32.3 | 2.69 | 0.0085 | 1689 | 1807 | 1801 | 1737 | 1278 |
| 32.3 | 3.23 | 0.0063 | 1615 | 1679 | 1675 | 1650 | 1293 |
| 43.1 | -1.94 | 0.0138 | 1683 | 1983 | 1969 | 1901 | 1378 |
| 43.1 | -1.29 | 0.0234 | 1824 | 2271 | 2248 | 2075 | 1292 |
| 43.1 | -0.65 | 0.0392 | 2069 | 2470 | 2444 | 2099 | 1136 |
| 43.1 | 0.0 | 0.0459 | 2214 | 2461 | 2435 | 2013 | 1097 |
| 43.1 | 0.65 | 0.0436 | 2304 | 2500 | 2479 | 2080 | 1097 |
| 43.1 | 1.29 | 0.0192 | 2162 | 2196 | 2177 | 2046 | 1337 |
| 43.1 | 1.94 | 0.0104 | 1892 | 1879 | 1870 | 1838 | 1417 |
| 43.1 | 2.58 | 0.0050 | 1680 | 1583 | 1579 | 1610 | 1394 |
<!-- /evidence -->

The steady states are too hot by up to 614 K on the axis at x/D = 32.3 and by less farther downstream. That is what a flame looks like that has not finished burning. So a third state was added, in revision 2 and with these numbers in
sight: the unreacted mixture of x/D = 10.8, the last profile in front of the flame, reacts for the time that the gas needs from there. In the hot air of that profile the report finds 1326 and 1353 K and hydroxyl fractions of 0.0018 and 0.0015, and the
calculation starts with the means of both.

With them, 13 of 18 temperatures lie within 10 %. Without the hydroxyl nothing would burn yet. This is an explanation, chosen after the fact. It is no test, and it misses the 80 % too: the rich middle of the jet is up to 223 K colder in the calculation than in
the measurement, one side of it up to 251 K hotter.

Where the hydroxyl comes from, the report leaves open. At x/D = 0.85 it finds none, and it holds an ignition by shock waves for the likeliest cause (p. 109). Then the calculation begins with the first products of the ignition that it wants to
explain.

## What this shows and what not

- For this flame the time since the injection matters more than fluctuation and stirring. A steady flamelet has no place for it.
- The dissipation rate follows from the measured fluctuation and the mixing time of the report, which takes the difference of the velocities. A factor of four either way changes little.
- The two sides of the jet differ in the measurement by up to 460 K. A calculation from profiles of the mixture alone cannot do that.
- One flame at 1 bar with gaseous hydrogen says nothing about a chamber at 70 bar with liquid oxygen. There is no open measurement of mixture fluctuations inside one.

Numbers were typed from the scan and compared with the page images on 2026-12-26. Nobody else has checked them. They are in [`data/supersonic_hydrogen_flame.csv`](../../data/supersonic_hydrogen_flame.csv).

## References

- NASA-CR-189544-CHENG-1991: T. S. Cheng, J. A. Wehrmeyer and R. W. Pitz, "Laser Raman Diagnostics in Subsonic and Supersonic Turbulent Jet Diffusion Flames", 1991, <https://ntrs.nasa.gov/citations/19920006781>
