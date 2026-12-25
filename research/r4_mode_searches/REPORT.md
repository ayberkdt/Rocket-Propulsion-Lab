# R-4 How often do common searches miss modes of acoustic networks?

**The hypothesis is supported. A contour-integral search with its default settings misses <!-- evidence:r4-decision -->1429 of 2250 modes, 63.5 % (60.3 to 66.6 %)<!-- /evidence --> of networks that were chosen to be hard.** With the settings of
its own tutorials it misses almost none, except where modes come in close pairs. A search from a grid of starting points loses one of two close modes. A search that counts the modes first misses
nothing here, and says so before it starts.

The [declaration](declaration.json) with the problems, the methods and the rule was committed before the first run.

## Why this can be measured at all

How many modes a method misses can only be said if all modes are known. For these networks they are proven: the winding number of the characteristic function in ball arithmetic gives their number, and a
square around each one holds exactly one.

<!-- evidence:r4-proofs -->
| Family | Networks | Proven | Modes | The same with 320 bits | Time of a proof over that of the counted search |
|---|---|---|---|---|---|
| long delays | 300 | 300 | 1650 | 300 | 22 |
| absorbers | 300 | 300 | 600 | 300 | 15 |
| two cans | 300 | 300 | 1721 | 300 | 23 |
<!-- /evidence -->

`long delays`: ducts and one flame with a lag of up to fifteen periods. `absorbers`: a resonator near an exceptional point, where two modes become one. `two cans`: two equal combustors with a small gap between
them, so that every mode has a partner close by.

## Missed modes

<!-- evidence:r4-searches -->
| Missed modes, % (95 % interval) | long delays, 1650 modes | absorbers, 600 modes | two cans, 1721 modes |
|---|---|---|---|
| contour integral, defaults | 86.6 (84.3 … 88.7) | 0 (0 … 0) | 53.7 (50.7 … 57.0) |
| contour integral, tutorials | 0.06 (0 … 0.2) | 0 (0 … 0) | 5.2 (3.0 … 7.9) |
| contour integral, known count | 53.0 (47.8 … 58.2) | 0 (0 … 0) | 40.3 (37.0 … 43.6) |
| start grid | 0 (0 … 0) | 27.7 (24.8 … 30.7) | 47.6 (46.7 … 48.5) |
| counted search | 0 (0 … 0) | 0 (0 … 0) | 0 (0 … 0) |
<!-- /evidence -->

A mode is found if a value lies within 0.1 % of it. The intervals come from draws of whole networks.

<!-- evidence:r4-details -->
| Family | Method | Networks with a missed mode | Missed although alone | Fastest growing mode missed | Values without a mode | Refused |
|---|---|---|---|---|---|---|
| long delays | contour integral, defaults | 274 of 300 | 1429 of 1650 | 223 | 1075 | 0 |
| long delays | contour integral, tutorials | 1 of 300 | 1 of 1650 | 0 | 22 | 0 |
| long delays | contour integral, known count | 200 of 300 | 874 of 1650 | 153 | 747 | 0 |
| long delays | start grid | 0 of 300 | 0 of 1650 | 0 | 0 | 0 |
| long delays | counted search | 0 of 300 | 0 of 1650 | 0 | 0 | 0 |
| absorbers | contour integral, defaults | 0 of 300 | 0 of 130 | 0 | 18 | 0 |
| absorbers | contour integral, tutorials | 0 of 300 | 0 of 130 | 0 | 85 | 0 |
| absorbers | contour integral, known count | 0 of 300 | 0 of 130 | 0 | 0 | 0 |
| absorbers | start grid | 166 of 300 | 0 of 130 | 119 | 5 | 0 |
| absorbers | counted search | 0 of 300 | 0 of 130 | 0 | 0 | 0 |
| two cans | contour integral, defaults | 247 of 300 | 9 of 9 | 131 | 336 | 0 |
| two cans | contour integral, tutorials | 17 of 300 | 0 of 9 | 9 | 102 | 0 |
| two cans | contour integral, known count | 237 of 300 | 9 of 9 | 135 | 374 | 0 |
| two cans | start grid | 298 of 300 | 0 of 9 | 153 | 1 | 0 |
| two cans | counted search | 0 of 300 | 0 of 9 | 0 | 0 | 0 |
<!-- /evidence -->

*Missed although alone* counts modes with no neighbour within 1 % of their size, so that lost partners do not hide other failures.

## Where the misses come from

- **Contour integral, defaults: five columns and 16 points per edge.** Five columns cannot return more than five modes, and many windows hold more. That was known before the run. But the right number of columns repairs only
  a part: with 16 points on an edge the integral of a function with long delays is too coarse, and the values it returns are not modes. With ten columns and 64 points one mode of 1650 is missed.
- **Close pairs.** With ten columns and 64 points the contour integral still loses 5 % of the modes of two cans.
- **Start grid.** It never loses a mode that stands alone. The step that removes duplicates also removes one of two modes that are closer than its cell of 10 1/s. For the growth rate this hardly matters; for a statement about
  the number of modes it does.
- **Counted search, the method of this library.** It misses none and refuses none. It is not a proof: the count uses samples of the function.

## What to do with this

1. Compare the number of values with the winding number along the edge of the window.
2. Do not take the defaults of a contour-integral program for a window whose number of modes is not known. Raise columns and points until the number stops changing.
3. For a result that others build on, prove the number. Here that cost 14 to 23 times the counted search.

## Fault of the first run

The first run used MINPACK without the rule by which `fsolve` accepts a solution. The start grid then returned 5134 values that are no modes. The rule was added and everything was run again. No number of another method
changed. Both runs are in the history of this folder.

## Limits

- The methods were written again in Python with the settings of `WavesAndEigenvalues.jl` 0.2.4 and `OSCILOS_lite`. The two programs were not run.
- The networks are random and made to be hard. The shares say how a method fails, not how often it fails in practice.
- No mean flow, one dimension, windows with up to about ten modes.
- The study was written by the author of the library whose method comes out best. The set of problems with its proofs is there so that others can check it: `problems.py` and `proof.py` use nothing of the library.

Repeat with `PYTHONPATH=src python -m research.r4_mode_searches.study run` (about ten minutes on two cores, needs `python-flint`). `… study check` compares the stored result with declaration and code.
