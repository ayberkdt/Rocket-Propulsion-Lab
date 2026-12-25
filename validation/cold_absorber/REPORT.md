# Ring of quarter-wave tubes on a cylinder of cold air

Comparison with a cold experiment of the German Aerospace Center [OSCHWALD-MARPERT-2011]: a cylinder of 220 mm diameter
between two plates, with 42 tubes of 8 mm diameter around its wall. The length of the tubes was varied from zero to one chamber
radius, and frequencies and decay rates were measured without a flame. The rules were committed before the calculation
([`declaration.json`](declaration.json)); the numbers are in [`result.json`](result.json).

## Outcome

- **The frequencies are right within about 1 % for 1T and 2T**, over the whole range of tube lengths and on both sides of the
  resonance. The mode 1R− comes out 2 % high, at most 4 %.
- **The losses of the tubes have the right size.** Measured over computed decay is 0.9 to 1.2 in the median for 1T−, 2T− and
  2T+, and 1.5 for 1T+.
- **Where a mode lives mostly in the tubes it decays faster than computed**, up to twice as fast. These are the points
  where 1T+ and 2T+ lie next to the resonance of the tubes.
- **The chamber itself has losses that the model does not contain.** Without tubes 1T decays with 21 1/s and 2T with 35 1/s. For
  short tubes this is nearly everything that was measured.

The source states no error of the measurement. By the rules of this folder no point can then show an error of the
model, and every outcome is *not decidable*. The differences are reported as they are.

## What was fitted

The source gives neither the temperature of the air nor the distance between the two plates. The sound speed, 344.3 m/s, follows
from 1T without tubes and belongs to air at 294 K. The distance follows from the frequency of 1T− at one tube length:
48.5, 51.3 or 51.8 mm for lengths of 0.5, 0.7 or 0.9 radii. The 19 points of 1T− from 0.4 radii on give 46 to 57 mm, 50 mm in the
median, so the distance is identified within about 10 %. Everything else is predicted, and the three choices give the same picture.

The end correction of the tubes is not known either. The band covers none at all up to that of a single hole in a wall, and the
distance of the plates is fitted again for each. The band also contains a ring that touches the face plate.

## Frequencies

![Measured and computed frequencies over the length of the tubes](frequencies.png)

<!-- evidence:ring-frequencies -->
| Mode | Points | Computed against measured, %, median (range) | Range over all three fits, % | Largest distance from the band, % |
|---|---|---|---|---|
| 1T− | 23 | +0.2 (-0.4 … +0.9) | -0.6 … +1.0 | 0.7 |
| 2T− | 24 | +0.0 (-3.7 … +1.3) | -3.9 … +1.4 | 2.1 |
| 1R− | 19 | +2.4 (-0.1 … +4.4) | -0.1 … +4.4 | 2.4 |
| peaks of the spectra | 10 | -0.1 (-1.9 … +0.7) | -2.0 … +0.8 | 0.4 |
<!-- /evidence -->

The peaks of the two published spectra include the upper branches 1T+, 2T+, 1R+ and 3T+.

## Decay rates

![Measured and computed decay rates over the length of the tubes](decay.png)

The band reaches from the tubes alone to the tubes plus the decay of the bare chamber, which grows with the root of the
frequency. To see the tubes by themselves, that decay was subtracted from the measurement:

<!-- evidence:ring-decay-summary -->
| Mode | Points | Measured over computed decay of the tubes, median | Range |
|---|---|---|---|
| 1T− | 4 | 0.92 | 0.70 … 1.66 |
| 1T−, thin end plates | 17 | 1.10 | 0.41 … 2.99 |
| 1T+ | 4 | 1.51 | 1.21 … 2.00 |
| 2T− | 5 | 1.19 | 1.03 … 1.19 |
| 2T+ | 5 | 0.92 | 0.52 … 1.75 |
<!-- /evidence -->

Every point with thick end plates and a computed decay of at least 5 1/s:

<!-- evidence:ring-decay -->
| Mode | Tube length / R | Measured decay rate, 1/s | of it from the tubes | Computed for the tubes, 1/s | Measured over computed | Band |
|---|---|---|---|---|---|---|
| 1T− | 0.5 | 25 | 5 | 6 | 0.7 | in |
| 1T− | 0.6 | 30 | 10 | 12 | 0.8 | in |
| 1T− | 0.7 | 40 | 20 | 20 | 1.0 | in |
| 1T− | 0.8 | 71 | 52 | 31 | 1.7 | 27 % outside |
| 1T+ | 0.5 | 195 | 168 | 84 | 2.0 | 42 % outside |
| 1T+ | 0.6 | 114 | 88 | 73 | 1.2 | 12 % outside |
| 1T+ | 0.7 | 108 | 84 | 60 | 1.4 | 20 % outside |
| 1T+ | 0.8 | 94 | 71 | 45 | 1.6 | 25 % outside |
| 2T− | 0.3 | 42 | 8 | 7 | 1.0 | in |
| 2T− | 0.4 | 60 | 27 | 22 | 1.2 | 2.8 % outside |
| 2T− | 0.5 | 90 | 58 | 48 | 1.2 | 6.6 % outside |
| 2T− | 0.6 | 96 | 66 | 64 | 1.0 | 0.4 % outside |
| 2T− | 0.7 | 109 | 81 | 67 | 1.2 | 12 % outside |
| 2T+ | 0.4 | 175 | 136 | 78 | 1.8 | 30 % outside |
| 2T+ | 0.5 | 97 | 60 | 44 | 1.3 | 8.5 % outside |
| 2T+ | 0.6 | 57 | 21 | 23 | 0.9 | in |
| 2T+ | 0.7 | 44 | 8 | 14 | 0.6 | in |
| 2T+ | 0.8 | 41 | 5 | 11 | 0.5 | in |
<!-- /evidence -->

With thin end plates the bare chamber alone decayed four times as fast. The authors attribute that to the bending and the
sealing of the plates (pp. 347-349). The tubes add the same decay in both series, but the points of the thin plates scatter by more
than the tubes contribute.

## What was known before

The authors have a model of their own and compare it with the same data. The measured values were known when the code was tried
with invented numbers, among them a distance of 50 mm, which is close to the fitted one. This comparison is not blind.

## What it means for the library

- The impedance of a tube and its coupling to the chamber are supported by a measurement with 42 tubes, and the size of the loss
  is right without a fitted number.
- The decay of a mode that sits in the absorber is the least certain: the measurement is up to a factor of two above the
  computation. Unequal tubes, losses at the mouth and the ports of the sensors could cause it; the data cannot tell them apart.
- A decay rate of the library contains the tubes, the nozzle and the flame, and no loss at the chamber wall. In a cold
  test that share dominates. In a hot chamber with a nozzle it is small.

## Limits

- The values were read from the drawings, with an error of about 1.5 Hz and 0.3 1/s. The owner of the repository has
  not confirmed them yet.
- Cold air, no mean flow and weak sound. Nothing here says how an absorber behaves with hot gas or at high amplitude.

## References

- [OSCHWALD-MARPERT-2011] M. Oschwald and M. Marpert, *On the Acoustics of Rocket Combustors Equipped with Quarter Wave
  Absorbers*, Progress in Propulsion Physics 2, 339-350, 2011.
  <https://www.eucass-proceedings.eu/articles/eucass/pdf/2012/01/eucass2p339.pdf>
