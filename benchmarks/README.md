# Benchmarks

Four questions about speed, each with its own answer.

| Question | Command | Stored in |
|---|---|---|
| Does a change make a calculation do more work? | `python -m benchmarks check` | [`work.json`](work.json) |
| How long do the calculations take on one machine? | `python -m benchmarks time --write` | [`timing.json`](timing.json) |
| Does the faster evaluation of species properties give the same bits? | `python -m benchmarks bounded 1000000` | [`bounded_properties.json`](bounded_properties.json) |
| What do the start, HTTP, a series of calculations, finer grids, the caches and two more ideas cost or bring? | `python -m benchmarks overview --write` | [`overview.json`](overview.json) |

**Work is counted, not timed.** On a shared machine the time of one calculation varies by tens of per cent, the number of function
calls does not vary at all. The check counts the calls of named functions of the package with empty caches. The
pipeline runs it for every pull request and refuses a growth of more than 3 %. A growth that is wanted is stored with
`python -m benchmarks count --write`; the file then shows it in the difference.

The count says nothing about how expensive a call is. After a change that makes single calls slower, look at the times.

## Faster paths and why they give the same numbers

**Species properties.** A record holds nine numbers, each rounded once from its exact value. The coefficients of the polynomials are binary numbers, so
each is a whole multiple of a power of two. The sums are formed with these whole numbers and with powers of the temperature that are rounded to whole numbers, and
the largest error of that rounding is known. If both ends of the interval round to the same number, that is the number of the exact evaluation. Otherwise the exact
evaluation runs. The stored comparison:

<!-- evidence:bounded-states -->
no difference in 1,000,000 states of 36 species; 0 of them needed the exact evaluation. On that machine a record took 50 µs in place of 295 µs.
<!-- /evidence -->

`tests/test_bounded_properties.py` repeats a small part.

**Stations of a nozzle.** Throat and exits are states on the isentrope of the chamber. An equilibrium solver knows its derivatives with respect to temperature and
pressure, so Newton's method settles the entropy and the mass flux together ([`isentrope.py`](../src/rocket_propulsion/thermochemistry/isentrope.py)). A state takes
three to six equilibria. The search for a pressure around a search for a temperature took sixty to a hundred. The search is still there. It takes over where Newton's
method does not settle, and the tests hold both against each other: they agree within 4e-11. The throat is now known to 1e-10 instead of 1e-6, because it is found as the
place where the gas moves at its speed of sound and no longer as the place of a maximum.

**Balances of an equilibrium.** The balance of the moles and its derivatives are the same operations for every mixture of the same species. A set of species that is used
often is written out once as straight lines of Python ([`moment_program.py`](../src/rocket_propulsion/thermochemistry/moment_program.py)). They take a fourth of the time of the
loops and give the same bits. Reaction rates are treated in the same way.

**Where an equilibrium begins.** The iteration begins with a mixture of as few species as there are elements. With four elements and 36 species there are
59,000 of them, and the solver looked at all for every new mixture ratio, which took half a second. The simplex method finds the one of least energy in a few
steps ([`starting_mixtures.py`](../src/rocket_propulsion/thermochemistry/starting_mixtures.py)). Of 900 random equilibria, 815 kept every bit, and the others moved by less than 1e-11.

**Conduction in the wall.** The cells under the channel form a strip that ends at the land. Eliminated along that strip, the matrix fills a fourth of the places that it filled
across the whole pitch.

**Two parts that depend on each other.** Wall and boundary layer are solved in turn, and so are the wall section and its film coefficients. The rounds now begin with a combination of the
last ones, after Anderson ([`fixed_point.py`](../src/rocket_propulsion/core/fixed_point.py)). In the chamber of the RL10 the wall settles within 0.2 K after 7 rounds instead of 11.

**States of the coolant.** The cooling march asks for about a thousand states that lie close together. Each density now starts from
the one before, through `StatePath`. A root counts only if it is known to be the stable one; otherwise the ordinary solution runs.
Below the critical temperature that is a density 1 % above the ancillary equation of the saturated liquid, which is less than 0.8 % wrong
up to 0.995 of that temperature. A march with cold methane then needs no point of the saturation curve and half the time.
The results agree with the ordinary ones within 1e-14 of the density. The last density belongs to one march, so the answer of a
calculation does not depend on what ran before (`tests/test_state_path.py`).

**Liquids above their critical pressure.** Below the critical temperature the liquid is the only stable state there, so the saturation line need not be solved for every new temperature. Newton's steps come down
from a density of three times the critical one. The pressure rises ever faster with the density in that region, so they cannot pass the root of the liquid. Where they do not settle, close to the critical point, the
ordinary solution runs. 18,000 random states of six fluids, half of them close to the critical point, agree with it within 1.2e-12 of the density and take a tenth to a third of the time. Pumps ask for such states
all the time.

**Balance of an engine.** Temperature and pressure behind a pump stage come from one Newton step for entropy and enthalpy together, instead of a search for the temperature inside a search for the pressure. The
example of the route takes 1 s instead of 5.

**Many cases with CEA.** `solve_cea_rocket_batch` runs a list of mixture ratios and pressures with one solver of NASA CEA. It needs about two
milliseconds for a case, the solver of this library twenty to fifty. The sweep over the mixture ratio offers it as well: `/api/v1/of-sweep` with
`provider = "cea-library"`.

## Measured before deciding

<!-- evidence:benchmark-ideas -->
| Calculation | Change | Before | After | Bits | Decision |
|---|---|---|---|---|---|
| pressure and slope of methane, one density | powers that terms share, and what belongs to the temperature, once | 19.0 µs | 9.2 µs | the same | done |
| blowdown of a tank | no check of the operating points that the calculation makes itself | 0.42 s | 0.23 s | the same | not done |
<!-- /evidence -->

**Equation of state.** A search for a density asks for pressure and slope many times at one temperature. `ResidualHelmholtz.along_density` calculates once what
belongs to the temperature, and each power that several terms share. The operations are those of the full derivatives in the same order, and so are the bits
(`tests/test_state_path.py`). The stored design of cooling channels makes <!-- evidence:benchmark-densities -->128,220<!-- /evidence --> of these evaluations.

**Tried and left out.** Loops of the boundary layer rewritten with iterators in place of indices gave the same bits and no time. Three rounds instead of one in the combination
that a step of the layer uses saved 16 % of the iterations and as much time as the combination cost. The admittance of a nozzle takes almost half the time of a search for modes with
absorbers; it is an analytic function of the frequency, and an interpolation could replace most of its integrations. That is not done yet.

**Records of a blowdown.** Every step makes a record of the operating point and checks that its flows add up. Without these checks the calculation
would be much faster. They stay, because they would also show a mistake of the library itself.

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
48 mixtures of oxygen and methane take 1.0 s one after the other and 0.5 s on two processes, with the same bits. NASA CEA takes 0.10 s; the impulses differ by at most 5e-08.
<!-- /evidence -->

## Times

<!-- evidence:benchmark-times -->
| Calculation | Function calls | Release 0.12.0, s | Now, s | Times faster |
|---|---|---|---|---|
| equilibrium of three mixtures | 17,710 | 0.114 | 0.0387 | 2.9 |
| equilibrium of five storable mixtures | 32,999 | 2.79 | 0.132 | 21.1 |
| rocket performance | 18,264 | 0.446 | 0.0509 | 8.8 |
| combustion losses | 143,495 | 3.15 | 0.417 | 7.6 |
| cooling march | 68,305 | 0.697 | 0.182 | 3.8 |
| cooling march, two-dimensional wall | 92,706 | 4.01 | 0.859 | 4.7 |
| contour with marched flow | 16,221 | 0.108 | 0.109 | 1.0 |
| chamber modes, uniform gas | 23,396 | 0.135 | 0.0941 | 1.4 |
| chamber modes, layered gas | 167,134 | 0.357 | 0.315 | 1.1 |
| chamber modes with absorbers | 2,263,951 | 3.01 | 2.97 | 1.0 |
| neutral curve | 23,670 | 0.119 | 0.069 | 1.7 |
| vaporising spray | 32,332 | 1.13 | 0.0872 | 13.0 |
| sweep of the mixture ratio | 36,440 | 0.442 | 0.0985 | 4.5 |
| nozzle with finite reaction rates | 62,453 | 0.931 | 0.192 | 4.8 |
| states of real fluids | 1,813 | 0.0427 | 0.0053 | 8.1 |
| saturation curve | 637 | 0.0268 | 0.0031 | 8.6 |
| blowdown of a tank | 444,783 | 0.418 | 0.412 | 1.0 |
| entry into an atmosphere | 86,942 | 0.0409 | 0.0433 | 0.9 |
| limit cycle | 10,346 | 0.0745 | 0.0759 | 1.0 |
| boundary layer of a nozzle | 277,515 | 1.88 | 1.57 | 1.2 |
| cooling channels for a band of the heat flux | 1,871,382 | 2.59 | 2.11 | 1.2 |
| modes of Pogo | 96,310 | 0.565 | 0.572 | 1.0 |

Median times of five runs. Python 3.12.3 on Linux (x86_64), one processor of a virtual machine, empty caches. The runs of both versions took turns.
<!-- /evidence -->

## Start, memory and HTTP

<!-- evidence:benchmark-start -->
| A new process | Time, s | Largest memory, MB |
|---|---|---|
| empty process | 0.02 | 10 |
| import of the package | 0.02 | 10 |
| import of all calculators | 0.97 | 58 |
| first simple answer | 0.95 | 58 |
| first rocket performance | 1.07 | 75 |
| all calculators, each with its example | 23.44 | 219 |

A small calculation takes 0.10 ms as a function, 0.22 ms with its record and 1.2 ms over HTTP.
<!-- /evidence -->

## Time against error

A finer grid costs time and brings digits. The last row of each result is the reference of the rows above it. Between two models the distance is no error: it
shows what the simpler model leaves out.

<!-- evidence:benchmark-levels -->
| Result | Setting | Time, s | Distance from the last row |
|---|---|---|---|
| frequency of the first transverse mode | combustion planes 5 | 0.36 | 8.0e-04 |
| frequency of the first transverse mode | combustion planes 10 | 0.27 | 5.6e-05 |
| frequency of the first transverse mode | combustion planes 20 | 0.31 | 4.1e-05 |
| frequency of the first transverse mode | combustion planes 40 | 0.41 | 2.5e-05 |
| frequency of the first transverse mode | combustion planes 80 | 0.60 | - |
| the same with another gas | gas profile uniform | 0.10 | 1.5e-01 |
| the same with another gas | gas profile layered | 0.31 | - |
| highest wall temperature of a cooled chamber | station count 41 | 0.18 | 5.9e-03 |
| highest wall temperature of a cooled chamber | station count 81 | 0.28 | 1.8e-03 |
| highest wall temperature of a cooled chamber | station count 161 | 0.46 | 6.8e-04 |
| highest wall temperature of a cooled chamber | station count 401 | 1.01 | - |
| the same with another wall | wall model fin | 0.18 | 2.0e-02 |
| the same with another wall | wall model 2d | 0.86 | - |
| vacuum impulse with finite reaction rates | tolerance 1e-04 | 0.08 | 4.9e-09 |
| vacuum impulse with finite reaction rates | tolerance 1e-06 | 0.19 | 5.5e-10 |
| vacuum impulse with finite reaction rates | tolerance 1e-08 | 0.84 | - |
<!-- /evidence -->

## Caches

A cache keeps answers of pure functions, so it changes the time and never a number (`RepeatedCalls` in `tests/test_benchmarks.py`). The table shows every calculator with
its example once, from empty caches. Every limit is a number of entries; only descriptions and data files have none.

<!-- evidence:benchmark-caches -->
| Cache | Limit | Entries held | Looks | Found |
|---|---|---|---|---|
| `thermochemistry.species:_species_properties` | 4096 | 4096 | 23,594 | 54 % |
| `core.validation:_scalar_fields` | none | 49 | 18,691 | 100 % |
| `thermodynamics.real_fluids.reference_fluids:reference_fluid_model` | none | 4 | 11,875 | 100 % |
| `thermochemistry.species:_species_catalog` | 1 | 1 | 11,816 | 100 % |
| `thermochemistry.nasa_polynomials:_whole_coefficients` | 4096 | 54 | 10,841 | 100 % |
| `thermochemistry.nasa_polynomials:_whole_powers` | 4096 | 1165 | 10,841 | 89 % |
| `thermochemistry.nasa_polynomials:_whole_mass` | 4096 | 25 | 10,841 | 100 % |
| `thermochemistry.gibbs:_usage` | 1024 | 32 | 8,246 | 100 % |
| `thermodynamics.real_fluids.transport:_fluid` | none | 3 | 7,952 | 100 % |
| `compressible.sonic_numerics:_ln_table` | 8 | 1 | 6,798 | 100 % |
| `thermochemistry.transport:_load` | 1 | 1 | 5,274 | 100 % |
| `thermochemistry.species:_condensed_reactant_catalog` | 1 | 1 | 3,405 | 100 % |
| `thermochemistry.kinetics_mechanisms:gri30_h2o2_mechanism` | 2 | 2 | 3,307 | 100 % |
| `thermochemistry.gibbs:_balances` | 256 | 256 | 2,481 | 84 % |
| `thermochemistry.nasa_polynomials:_whole_log` | 256 | 127 | 2,330 | 94 % |
| `compressible.sonic_numerics:_decimal_pi` | 32 | 2 | 2,241 | 100 % |
| `propulsion.burns.tabulated:_segment_ledger` | 1024 | 1024 | 1,986 | 7 % |
| `propulsion.performance_numerics:_exp_interval` | 2048 | 188 | 1,410 | 87 % |
| `thermochemistry.kinetics:_compiled` | 16 | 2 | 1,098 | 100 % |
| `thermodynamics.real_fluids.wall_transport:_tables` | none | 1 | 1,084 | 100 % |
| `thermochemistry.gibbs:_formulas` | 256 | 8 | 803 | 99 % |
| `thermochemistry.gibbs:_mixtures` | 64 | 64 | 803 | 75 % |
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
| `thermochemistry.mixture_numerics:_composition` | 1024 | 18 | 238 | 92 % |
| `core.model_registry:model` | none | 122 | 227 | 46 % |
| `propulsion.burns.isentropic_restriction:_critical_ratio_bounds` | 128 | 1 | 217 | 100 % |
| `thermochemistry.combustion_instability:_eigenvalue` | 1024 | 25 | 152 | 84 % |
| `propulsion.burns.marginal_numerics:_student_primitive` | 2048 | 45 | 137 | 67 % |
| `core.model_registry:model_ids` | none | 1 | 123 | 99 % |
| `core.model_registry:_routes` | none | 1 | 105 | 99 % |

90 caches in all; 22 of them are not used by the examples of the calculators, and the others are asked fewer than 100 times.
<!-- /evidence -->
