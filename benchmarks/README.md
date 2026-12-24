# Benchmarks

Three questions about speed, each with its own answer.

| Question | Command | Stored in |
|---|---|---|
| Does a change make a calculation do more work? | `python -m benchmarks check` | [`work.json`](work.json) |
| How long do the calculations take on one machine? | `python -m benchmarks time --write` | [`timing.json`](timing.json) |
| Does the faster evaluation of species properties give the same bits? | `python -m benchmarks bounded 1000000` | [`bounded_properties.json`](bounded_properties.json) |

**Work is counted, not timed.** On a shared machine the time of one calculation varies by tens of per cent, the number of function
calls does not vary at all. The check counts the calls of named functions of the package with empty caches. The
pipeline runs it for every pull request and refuses a growth of more than 3 %. A growth that is wanted is stored with
`python -m benchmarks count --write`; the file then shows it in the difference.

The count says nothing about how expensive a call is. After a change that makes single calls slower, look at the times.

## Faster paths and why they give the same numbers

**Species properties.** A record holds nine numbers, each rounded once from its exact value. They are first computed with
50-digit decimal numbers and an error radius. If both ends of the interval round to the same number, that is the number of the exact
evaluation. Otherwise the exact evaluation runs. The stored comparison:

<!-- evidence:bounded-states -->
no difference in 1,000,000 states of 36 species; 0 of them needed the exact evaluation. On that machine a record took 153 µs in place of 346 µs.
<!-- /evidence -->

`tests/test_bounded_properties.py` repeats a small part.

**States of the coolant.** The cooling march asks for about a thousand states that lie close together. Each density now starts from
the one before, through `StatePath`. A root counts only if it is known to be the stable one; otherwise the ordinary solution runs.
The results agree with the ordinary ones within 1e-14 of the density. The last density belongs to one march, so the answer of a
calculation does not depend on what ran before (`tests/test_state_path.py`).

**Many cases with CEA.** `solve_cea_rocket_batch` runs a list of mixture ratios and pressures with one solver of NASA CEA. It needs about two
milliseconds for a case, the solver of this library two to three hundred.

## Times

<!-- evidence:benchmark-times -->
| Calculation | Function calls | Median time, s |
|---|---|---|
| equilibrium of three mixtures | 33,181 | 0.10 |
| rocket performance | 160,563 | 0.54 |
| combustion losses | 1,019,476 | 2.65 |
| cooling march | 278,063 | 0.85 |
| cooling march, two-dimensional wall | 463,317 | 4.27 |
| contour with marched flow | 14,934 | 0.15 |
| chamber modes, uniform gas | 30,114 | 0.20 |
| chamber modes, layered gas | 135,305 | 0.33 |
| chamber modes with absorbers | 1,628,460 | 2.36 |
| neutral curve | 29,216 | 0.13 |
| vaporising spray | 390,054 | 1.27 |

Library 0.11.0, Python 3.12.3 on Linux (x86_64), one processor of a virtual machine, empty caches.
<!-- /evidence -->
