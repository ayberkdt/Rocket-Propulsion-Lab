# Benchmarks

Four questions about speed, each with its own answer.

| Question | Command | Stored in |
|---|---|---|
| Does a change make a calculation do more work? | `python -m benchmarks check` | [`work.json`](work.json) |
| How long do the calculations take on one machine? | `python -m benchmarks time --write` | [`timing.json`](timing.json) |
| Does the faster evaluation of species properties give the same bits? | `python -m benchmarks bounded 1000000` | [`bounded_properties.json`](bounded_properties.json) |
| What do the start, HTTP, a series of calculations, finer grids and the caches cost or bring? | `python -m benchmarks overview --write` | [`overview.json`](overview.json) |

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
milliseconds for a case, the solver of this library two to three hundred. The sweep over the mixture ratio offers it as well: `/api/v1/of-sweep` with
`provider = "cea-library"`.

## Many calculations at once

No model of the library uses several processors itself. A series of calculations is divided from outside, with the standard library:

```python
from concurrent.futures import ProcessPoolExecutor

from rocket_propulsion.api.routes import dispatch_calculation


def impulse(ratio: float) -> float:
    found = dispatch_calculation("/api/v1/rocket-performance", {"propellant_pair": "LOX_CH4", "oxidizer_fuel_ratio": ratio})
    return found["result"]["exits"][0]["vacuum_specific_impulse_s"]


if __name__ == "__main__":                      # needed on Windows and macOS
    with ProcessPoolExecutor() as pool:
        print(list(pool.map(impulse, [2.8, 3.0, 3.2, 3.4, 3.6], chunksize=2)))   # in the order of the inputs
```

An answer depends on its request alone, so the bits are those of one process (`tests/test_benchmarks.py`). Threads bring nothing, because the library
is written in Python. The function has to belong to a module, or other processes cannot find it.

<!-- evidence:benchmark-many -->
48 mixtures of oxygen and methane take 24.2 s one after the other and 14.9 s on two processes, with the same bits. NASA CEA takes 0.10 s; the impulses differ by at most 5e-08.
<!-- /evidence -->

## Times

<!-- evidence:benchmark-times -->
| Calculation | Function calls | Median time, s |
|---|---|---|
| equilibrium of three mixtures | 33,541 | 0.09 |
| rocket performance | 165,684 | 0.38 |
| combustion losses | 1,269,885 | 2.65 |
| cooling march | 344,681 | 0.80 |
| cooling march, two-dimensional wall | 636,695 | 3.43 |
| contour with marched flow | 16,192 | 0.08 |
| chamber modes, uniform gas | 31,005 | 0.10 |
| chamber modes, layered gas | 176,764 | 0.27 |
| chamber modes with absorbers | 2,255,811 | 2.34 |
| neutral curve | 31,423 | 0.09 |
| vaporising spray | 395,548 | 0.92 |

Library 0.11.0, Python 3.12.3 on Linux (x86_64), one processor of a virtual machine, empty caches.
<!-- /evidence -->

## Start, memory and HTTP

<!-- evidence:benchmark-start -->
| A new process | Time, s | Largest memory, MB |
|---|---|---|
| empty process | 0.02 | 10 |
| import of the package | 0.02 | 10 |
| import of all calculators | 0.78 | 55 |
| first simple answer | 0.79 | 55 |
| first rocket performance | 1.38 | 75 |

A small calculation takes 0.09 ms as a function, 0.18 ms with its record and 2.0 ms over HTTP.
<!-- /evidence -->

## Time against error

A finer grid costs time and brings digits. The last row of each result is the reference of the rows above it. Between two models the distance is no error: it
shows what the simpler model leaves out.

<!-- evidence:benchmark-levels -->
| Result | Setting | Time, s | Distance from the last row |
|---|---|---|---|
| frequency of the first transverse mode | combustion planes 5 | 0.58 | 8.0e-04 |
| frequency of the first transverse mode | combustion planes 10 | 0.45 | 5.6e-05 |
| frequency of the first transverse mode | combustion planes 20 | 0.49 | 4.1e-05 |
| frequency of the first transverse mode | combustion planes 40 | 0.63 | 2.5e-05 |
| frequency of the first transverse mode | combustion planes 80 | 0.91 | - |
| the same with another gas | gas profile uniform | 0.20 | 1.5e-01 |
| the same with another gas | gas profile layered | 0.52 | - |
| highest wall temperature of a cooled chamber | station count 41 | 1.35 | 5.9e-03 |
| highest wall temperature of a cooled chamber | station count 81 | 1.70 | 1.8e-03 |
| highest wall temperature of a cooled chamber | station count 161 | 1.81 | 6.8e-04 |
| highest wall temperature of a cooled chamber | station count 401 | 2.50 | - |
| the same with another wall | wall model fin | 0.93 | 2.0e-02 |
| the same with another wall | wall model 2d | 5.16 | - |
<!-- /evidence -->

## Caches

A cache keeps answers of pure functions, so it changes the time and never a number (`RepeatedCalls` in `tests/test_benchmarks.py`). The table shows every calculator with
its example once, from empty caches. Every limit is a number of entries; only descriptions and data files have none.

<!-- evidence:benchmark-caches -->
| Cache | Limit | Entries held | Looks | Found |
|---|---|---|---|---|
| `thermochemistry.species:_species_properties` | 4096 | 4096 | 45,769 | 16 % |
| `thermochemistry.nasa_polynomials:_decimal_coefficients` | 4096 | 54 | 38,691 | 100 % |
| `thermochemistry.nasa_polynomials:_decimal_powers` | 4096 | 2596 | 38,691 | 93 % |
| `thermochemistry.species:_condensed_reactant_catalog` | 1 | 1 | 13,809 | 100 % |
| `thermochemistry.species:_species_catalog` | 1 | 1 | 9,769 | 100 % |
| `compressible.sonic_numerics:_ln_table` | 8 | 1 | 5,892 | 100 % |
| `thermochemistry.gibbs:_transformed` | 1024 | 17 | 3,644 | 100 % |
| `thermochemistry.gibbs:_feasible_vertices` | 32 | 20 | 3,423 | 99 % |
| `compressible.sonic_numerics:_decimal_pi` | 32 | 2 | 2,126 | 100 % |
| `propulsion.burns.tabulated:_segment_ledger` | 1024 | 1024 | 1,986 | 7 % |
| `propulsion.performance_numerics:_exp_interval` | 2048 | 188 | 1,410 | 87 % |
| `thermodynamics.real_fluids.wall_transport:_tables` | none | 1 | 1,084 | 100 % |
| `propulsion.burns.time_coordinates:profile_boundaries` | 256 | 2 | 802 | 100 % |
| `propulsion.burns.time_coordinates:clock_table` | 128 | 2 | 802 | 100 % |
| `thermochemistry.mixture_numerics:_integer_log` | 512 | 95 | 626 | 85 % |
| `thermochemistry.nasa_polynomials:_exact_terms` | 8192 | 159 | 622 | 74 % |
| `thermodynamics.bartz_numerics:_profile` | 128 | 1 | 604 | 100 % |
| `propulsion.staging_numerics:_feasible` | 16384 | 202 | 600 | 66 % |
| `core.exact:log_interval` | 2048 | 489 | 491 | 0 % |
| `thermodynamics.bartz_numerics:_power` | 4096 | 488 | 490 | 0 % |
| `propulsion.burns.tabulated:_artifact_ledger` | 256 | 45 | 413 | 89 % |
| `thermochemistry.nasa_polynomials:_log_enclosure` | 4096 | 86 | 292 | 70 % |
| `thermochemistry.mixture_numerics:_composition` | 1024 | 17 | 234 | 93 % |
| `propulsion.burns.isentropic_restriction:_critical_ratio_bounds` | 128 | 1 | 217 | 100 % |
| `core.model_registry:model` | none | 106 | 199 | 47 % |
| `thermochemistry.combustion_instability:_eigenvalue` | 1024 | 25 | 152 | 84 % |
| `thermodynamics.real_fluids.transport:_fluid` | none | 2 | 130 | 98 % |
| `core.model_registry:model_ids` | none | 1 | 107 | 99 % |

75 caches in all; 20 of them are not used by the examples of the calculators, and the others are asked fewer than 100 times.
<!-- /evidence -->
