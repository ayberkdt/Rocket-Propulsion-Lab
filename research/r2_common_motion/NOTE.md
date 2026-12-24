# R-2 Do cold streams and hot gas move together in a transverse sound wave?

**Decision: the closure with one time constant is dropped. It meets the frequencies of the combustor BKD only with a damping that
is at least 1.8 times the measured one.** The library keeps the streams locked and says so. This is a note about a model, not a
measurement: no new data were taken.

## Why the question came up

The library lets dense propellant and light burned gas move with one velocity. That explains the first tangential mode of the BKD,
and it fails for the ratios of the higher modes: no flame length meets both ([validation](../../validation/bkd/REPORT.md)). If the gas flowed around
the streams freely, the ratios would come out right and the first mode 11 to 13 % too high.

## The closure

Streams and gas exchange momentum with one time constant `tau`. The equations and both limits stand in [`slip.py`](slip.py), the numbers in
[`result.json`](result.json). `tau = 0` is the library, `tau` without limit is free flow. Neither loses energy. Everything between does.

## What it gives

Flame length and `tau` are fitted to 1T of the load point LP1 and to the ratio 2T/1T: 0.73 chamber lengths and 12.8 µs.

| | Measured | Locked | One time constant | Free |
|---|---|---|---|---|
| 1T at LP1 | 10 800 Hz | 10 230 Hz | fitted | 11 940 Hz |
| 2T/1T | 1.618 | 1.523 | fitted | 1.595 |
| 3T/2T | 1.362 | 1.303 | 1.362 | 1.333 |
| 4T/3T | 1.249 | 1.218 | 1.253 | 1.233 |
| 1T at LP4 | 10 260 Hz | – | 10 510 Hz | 11 250 Hz |
| 1T at 77.6 bar | 10 400 Hz | – | 10 680 Hz | 11 480 Hz |
| 1T with natural gas, tests C and A | 4700, 5000 Hz | – | 4710, 4970 Hz | 7810, 8540 Hz |
| Damping of 1T by the slip alone | – | 0 | **5640 1/s** | 0 |
| Damping of 1T in all, near LP1 | 2120 to 2290 1/s | | | |

The frequencies agree well, which is why the idea looked good: two fitted numbers give six others within 3 %. The damping refutes it. The fit does not decide
this: of 608 pairs of flame length and time constant, 26 meet 1T within 5 % and all three ratios within 1 %. The one with the least damping still
gives 4120 1/s, without the nozzle and the mean flow, which add about 2000 1/s.

With free streams the damping is no obstacle, but the burned gas would need a sound speed that is 10 % below equilibrium. The locked
streams need the same kind of correction, so nothing is gained.

## What would open the question again

**Line widths of 1T to 4T at one load point.** With one time constant the slip alone would damp the modes by 5600, 12 300, 16 900
and 19 900 1/s. If the measured widths rise far more slowly, no relaxation of this kind takes part. If they rise like this
from a smaller first value, only the size of the effect is wrong. The widths have not been found in print; DLR would have to be asked.

Other causes of the wrong ratios are as likely: fuel and burned gas mix in the shear layers, and the flame has not one length but a distribution. Neither has been tested.

## Limits

- The effective density holds for a dilute array of round streams of equal size. The streams of the BKD are thick and coaxial.
- Closed injector face, no mean flow; the frequencies are scaled by 0.995, the difference from the library at LP1.
- The two measured dampings come from one spectrum near LP1 with two methods. A third value of the same source, 200 1/s at LP1 itself, contradicts both
  and would refute the closure more clearly.
- The acoustics of suspensions knows relaxation between particles and gas since the 1960s. That literature was not read for this note.

Repeat with `PYTHONPATH=src python -m research.r2_common_motion.slip --write` (two minutes). `tests/test_research_common_motion.py` checks both limits
and the numbers above.
