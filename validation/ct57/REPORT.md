# Impedance of a liner of narrow tubes

Comparison with the ceramic liner CT57 of the NASA Langley Research Center [JONES-WATSON-PARROTT-2005]: parallel tubes of
0.6 mm diameter, closed at the back, that open 57 % of the surface. Its impedance was found from the sound field in a duct. Here
only the values without flow are used. The rules were committed before the calculation
([`declaration.json`](declaration.json)); the numbers are in [`result.json`](result.json).

## Outcome

- **With the printed dimensions the computed resonance lies 13 % too low.** The measured reactance passes through zero at
  1000 Hz, the computed one at 867 Hz. At single frequencies the resistance is then twice the measured one, and near the
  antiresonance the reactance has the wrong sign.
- **The dimensions printed in a later paper remove less than a third of that.** The paper gives 0.635 mm and 82.55 mm for the same
  liner [RONCEN-2020], and the computed resonance moves to 906 Hz.
- **With the depth fitted to one value, all the others follow.** A depth of 74.7 mm instead of 85.6 mm gives the reactance within 7 % of
  the impedance and the resistance within −8 to +22 %, for the first of the two codes that the authors used.
- **The loss of the tubes is therefore right within about 10 %** where the wall causes all of it, at 1000 and 3000 Hz.

The source states no error, so every outcome is *not decidable* by the rules of this folder.

## The open contradiction

In a tube of 0.6 mm the friction at the wall slows the sound down, by 14 % at 1000 Hz. A tube of 85.6 mm then resonates near
870 Hz. The measurement shows the resonance where it would be without any friction, although the measured resistance
proves the friction. Both cannot hold for these dimensions.

Three explanations are possible, and the published data do not decide between them: the open depth of the tubes is smaller
than the printed value, the tubes are not smooth and round, or the method that found the impedance shifts the resonance.
Another author who evaluated the same data also found a cavity shorter than the printed one, and proposed warmer air in the
tubes [RICHTER-LINER-TIME-DOMAIN]. That would need air at about 405 K.

The formula itself is not the reason. Its limits for narrow and wide tubes and its Bessel functions are checked against exact solutions
(`tests/test_absorbers.py`), and the slower sound in narrow tubes is classical theory.

## Values

![Measured and computed impedance over frequency](impedance.png)

Computed values at 293.15 K. The measurement was evaluated by two codes of the authors; at 500 Hz they disagree, because the result there reacts
strongly to the end of the duct (p. 9).

<!-- evidence:liner-impedance -->
| Frequency | Measured, first code | Measured, second code | Computed, dimensions of 2005 | Computed, dimensions printed later | Computed, depth from 1000 Hz |
|---|---|---|---|---|---|
| 500 Hz, θ | 0.51 | 1.06 | 0.48 | 0.45 | 0.47 |
| 1000 Hz, θ | 0.46 | 0.49 | 0.64 | 0.56 | 0.51 |
| 1500 Hz, θ | 1.02 | 1.04 | 2.28 | 1.71 | 1.11 |
| 2000 Hz, θ | 4.05 | 4.18 | 2.66 | 3.74 | 4.96 |
| 2500 Hz, θ | 1.54 | 1.50 | 0.87 | 0.92 | 1.49 |
| 3000 Hz, θ | 0.70 | 0.71 | 1.02 | 0.83 | 0.78 |
| 500 Hz, χ | -1.68 | -1.29 | -1.30 | -1.42 | -1.66 |
| 1000 Hz, χ | 0.00 | 0.04 | 0.39 | 0.27 | 0.00 |
| 1500 Hz, χ | 1.30 | 1.24 | 1.96 | 1.90 | 1.38 |
| 2000 Hz, χ | 0.62 | 0.77 | -2.05 | -2.08 | 0.76 |
| 2500 Hz, χ | -1.60 | -1.54 | -0.61 | -0.93 | -1.70 |
| 3000 Hz, χ | -0.29 | -0.29 | 0.61 | 0.33 | -0.34 |
<!-- /evidence -->

The temperature of the air is not stated. Between 285 and 305 K the resonance moves by 3 %, which is far less than the difference.

## What was known before

The first revision of the declaration contained the printed dimensions only. The other two columns were added after its result
was known; the history of the result keeps the first outcome. They explain a difference and predict nothing.

## What it means for the library

- The impedance of a narrow tube can be used with the loss that the library computes.
- The resonance of a real absorber should be measured. Here a printed depth and a measured resonance differ by 13 %, more than any
  absorber may be off its frequency.

## References

- [JONES-WATSON-PARROTT-2005] M. G. Jones, W. R. Watson and T. L. Parrott, *Benchmark Data for Evaluation of Aeroacoustic
  Propagation Codes with Grazing Flow*, AIAA Paper 2005-2853, 2005. <https://ntrs.nasa.gov/citations/20050214753>
- [RONCEN-2020] R. Roncen et al., *Influence of Source Propagation Direction and Shear Flow Profile in Impedance Eduction of
  Acoustic Liners*. <https://ntrs.nasa.gov/citations/20200002603>
- [RICHTER-LINER-TIME-DOMAIN] C. Richter, *Liner Impedance Modeling in the Time Domain with Flow*, dissertation, Technische
  Universität Berlin. <https://scispace.com/pdf/liner-impedance-modeling-in-the-time-domain-with-flow-30db627g17.pdf>
