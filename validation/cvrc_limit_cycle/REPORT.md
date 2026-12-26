# Where the oscillation of the combustor CVRC stops growing

Purdue measured how fast the first longitudinal mode of a combustor with one element grows and at which amplitude the growth ends, for five lengths of the oxidizer post [YU-2011-CVRC]. The case [cvrc](../cvrc/REPORT.md) fits the
frequency and the growth of a small oscillation. This one asks for the end of the growth. The [declaration](declaration.json) was committed before the calculation, and once more before the second one.

## Outcome

**The declared limit is missed, twice.** At least five of seven amplitudes should lie within a factor of 1.5. With gas dynamics alone it is none, with a burning rate that cannot become negative three.

<!-- evidence:limit-cycles -->
| Post, mm | Growth rate, 1/s | Amplitude, kPa | Gas dynamics alone | Growth rate calculated too | Burning rate not below zero | Growth that steepening takes, % | Response of the burning rate |
|---|---|---|---|---|---|---|---|
| 165.1 | 165 | 241 | 1.88 | 1.78 | 1.64 | 42 | 3.7 |
| 165.1 | 148 | 228 | 1.79 | 1.84 | 1.66 | 44 | 3.7 |
| 139.7 | 270 | 221 | 3.72 | 3.52 | 1.48 | 6 | 5.6 |
| 139.7 | 247 | 214 | 3.01 | 3.55 | 1.47 | 7 | 5.6 |
| 101.6 | 318 | 131 | none | 10.65 | 1.90 | 2 | 8.2 |
| 101.6 | 179 | 145 | 8.84 | 9.37 | 1.45 | 4 | 8.2 |
| 95.3 | 37 | 28 | 10.15 | 13.23 | 6.26 | 1 | 8.0 |
<!-- /evidence -->

The columns 4 to 6 are calculated over measured amplitudes.

- **The steepening wave does not stop this oscillation.** At the measured amplitude it takes 1 to 7 % of the growth with the shorter posts and 44 % with the longest. The rest must come
  from the flame: it answers a strong wave less than a weak one.
- The response of the burning rate is large, four to eight times the relative pressure. A pressure amplitude of 12 to 27 % would already make the burning rate negative, which is impossible. Taking only that into account, without a new
  constant, brings six of the seven tests from factors of 1.8 to 9, and one without any end of the growth, down to 1.45 to 1.9. All of them are still too large: the flame saturates before its burning rate falls to zero.
- The seventh test, at 95.3 mm, grows slowly and stays at 2 % of the mean pressure. No saturation of this kind explains so small an amplitude. The linear fit of its growth is poor in the source (R² = 0.63), and noise may keep it alive.

## What this shows and what not

- The limit cycle from gas dynamics alone is an upper bound for a chamber whose flame drives strongly, not an estimate. The library says so in every answer.
- That the heat release saturates is known from ducted flames [DOWLING-1997]. Here it is concluded from one combustor with one element.
- The damping of the harmonics is calculated with the time lag of the first mode. Nobody measured it. If the harmonics were damped much less, steepening would take more.
