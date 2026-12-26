# Adversarial testing

The `tests/test_adversarial_*.py` suites and `tests/test_constants_and_references.py`
are written to break the astrodynamics-facing code. They do not just confirm
that it works. Four rules apply:

1. **Independent oracles.** Every expected value is computed by code in the
   test file, not by the library: closed forms, exhaustive enumeration,
   independent integration with SciPy, or plain bisection. Each test module's
   docstring names the source of every equation it uses.
2. **Hostile inputs on purpose.** Large absolute epochs, boundaries hit from
   both sides, requests one ulp outside an achievable range, zero-flow
   plateaus, values of the wrong type, integers beyond the double range,
   NaN/Infinity tokens, and documents nested 50 000 levels deep.
3. **Seeded randomness.** Generators are seeded, so every failure reproduces.
4. **Mutation checks.** Each fix is checked by re-introducing the old
   behaviour (monkeypatching it back) and confirming that the suite fails. A
   test that cannot fail on the bug it targets was strengthened until it did.

## Suites

| Suite | What it attacks | Oracle |
| --- | --- | --- |
| `test_api_integer_budget.py` | Compact exponent expansion, allocated oversized integers, host-limit configuration and HTTP serialization | An independent Decimal conversion tripwire stops unsafe allocation; exact boundary controls and real HTTP requests verify refusal and preserved large seeds. |
| `test_blowdown_record_ownership.py`, `test_blowdown_evaluation_reuse.py` | Mutable numeric aliases, caller-owned sample lists and repeated pressure queries | Before/after caller mutation, owned scalar/type checks, single-pass rows and independent analytic pressure/time/impulse histories; custom-provider controls remain uncached. |
| `test_blowdown_direct_queries.py` | Direct-query malformed reals, false-zero/nonfinite volume export, volume overflow masking finite pressure, small growth erased before a large exponent | Independent 100-digit polytropic and log1p-series witnesses, forward/inverse closure and true final-range refusal. |
| `test_api_regen_admission_order.py`, `test_regen_input_records.py` | Invalid controls reaching chemistry, mutable dimensions, truthy nonboolean flow direction, false rejection at EOS/pitch bounds | Chemistry sentinels establish ordering only; exact EOS endpoints and positive land remain admitted; real thermal/geometry/conjugate suites retain physics and energy checks. |
| `test_free_space_numerics.py`, `test_tabulated_ledger_numerics.py` | Intermediate range loss, false-zero diagnostics, directed tails, output rounding/range ties, scale/group order, HOLD and producer authority | Independent rational and paired-precision closed-form integrals/moments; direct enclosure inequalities; selected fault injections |
| `test_adversarial_epochs.py` | Left/right limits at every boundary of random jump profiles at epochs 1–3·10⁸ s; snapping; resolution limits; RK4 integration across biased burns at random epochs | Segment values set by the test; written-out linear interpolation; Δv = c ln(m0/mf) with exact trapezoid propellant |
| `test_adversarial_lunaris.py` | Coincident and back-to-back burns, bias that reorders burns, partial propagation windows, 400 random dry-mass cases (ramps up/down, plateaus, cuts on boundaries and at the stop), mass-check tolerance, predicted mass | Exact piecewise-quadratic mass and bisection; a two-burn lunar case integrated by SciPy DOP853 with a right-hand side written in the test |
| `test_adversarial_pulse_mode.py` | 120 random thrusters with thousands of requests, including interval end points ± 1 ulp; budget-limited trains; pulse limits; forged plans; tampered and hostile documents | Exhaustive enumeration of achievable Δv/impulse intervals per pulse count |
| `test_adversarial_json_readers.py` | All 14 persisted-document readers: more than 1 500 generated mutants plus raw hostile texts | Rule: refuse with `DomainError`/`InputError`, or return a model identical to the original |
| `test_constants_and_references.py` | Bare copies of physical constants, the 1976 standard atmosphere, docs without sources | Registered constants; independent RK4 integration of the hydrostatic equation |
| `test_api_adversarial_fuzz.py`, `test_api_numeric_admission.py` | Declared top-level scalar readers, shared API helpers and direct getters, one field at a time; nested schemas are not comprehensively covered | Malformed declared numbers must be refused before model execution with the correct field; other fields and semantic extremes receive typed-error/strict-JSON smoke checks. Fault controls reject injected finite success and unrelated-field errors. See `API_NUMERIC_ADMISSION_REVIEW.md`. |
| `test_oracle_compressible.py` | Normal and oblique shocks, Prandtl–Meyer, Fanno and Rayleigh, every inverse of the isentropic relations, Taylor–Maccoll cones | Rankine–Hugoniot residuals and entropy rise; quadrature of the differential relations; the area-ratio mass-flux identity; SciPy `solve_ivp` on the Taylor–Maccoll equation |
| `test_oracle_conduction.py` | Bessel functions, erfc solutions, slab/cylinder/sphere eigenvalues and series, fins | SciPy Bessel, mpmath erfc, `brentq` eigenvalues to 1e−15, a BDF method-of-lines solution with a sparse Jacobian, `solve_bvp` fins |
| `test_oracle_real_fluids.py` | Every Helmholtz-energy derivative property, state round trips, saturation | Richardson-extrapolated finite differences of the EOS itself; Mayer, sound-speed, Gibbs, Joule–Thomson and Z identities; equal Gibbs energy and Clausius–Clapeyron on the saturation line |
| `test_oracle_equilibrium.py` | Gibbs-minimum composition | KKT element-potential certificate; SciPy SLSQP never finds a lower G; extensive scaling; Le Chatelier; HP/TP consistency |
| `test_oracle_kinetics.py` | Finite-rate H₂–O₂ reactor and Jacobian | SciPy Radau; atom conservation; Kc from species data; fourth-order finite-difference Jacobian; detailed balance at the Gibbs equilibrium (slow, `RPL_SLOW_TESTS=1`) |
| `test_oracle_aerodynamics.py` | Lifting line and the vortex-panel method | Elliptic-wing closed forms; `e ≤ 1`; Kutta–Joukowski against integrated pressure; d'Alembert; Kutta condition; refinement; thin-airfoil limit; an independent Hess–Smith code |
| `test_api_extreme_pairs.py` | Two numeric fields of a valid request at once, with absolute extremes or the valid value times a power of ten | Coded refusal or finite JSON. The nightly run draws new pairs |
| `test_properties.py` | Number handling, records, units, linear systems, perfect gas, fluid states, equilibrium, thrust-chamber sizing and the whole chain of calculators, for inputs that Hypothesis draws and reduces | Statements that hold for every input: conservation, identities, round trips, refusal by name. The nightly run draws new inputs |
| `test_metamorphic.py` | 37 pairs of similar problems over the whole answer of 34 calculators; problems cut into parts, turned round or named in another order | Exact relations: twice the size has twice the flows and the same pressures, a longer chamber has lower frequencies, an interrupted burn ends with the same mass |
| `test_helmholtz_precision.py` | Ten properties of six fluids in 120 random states | One free energy as a function of temperature and density, differentiated by `mpmath` with fifty digits |
| `test_convection_formulas.py` | Every correlation of convection at random points, and both ends of every range | The formula written a second time |
| `test_reported_numbers.py` | Numbers that an answer gives beside its main result | Definitions, balances, sums over the listed parts |
| `test_exact.py` | Exact arithmetic with one rounding at the end | Rational numbers, sixty digits |
| `test_acoustic_parts.py`, `test_cooling_parts.py` | Parts of the models for sound and cooling that random faults showed to be untested | Series, quadrature, forty-digit arithmetic, analytic functions |
| `test_openturns.py` | Rank measures with ties and correlated inputs, total indices | OpenTURNS on the same samples (weekly run) |

## Defects these tests found

All of the following were fixed, and each has a regression test.

- **Clock ownership and event identity.** Earlier epoch-window repairs were
  superseded by exact relative ownership and once-rounded canonical epoch dates.
  Tiny interiors and distinct native markers are retained. Actual canonical-date
  collisions fail explicitly; ambiguous addition-order aliases do not override
  canonical events. See [the clock review](TABULATED_TIME_CONTRACT_REVIEW.md).
- **Dry-mass cut pushed past a zero-flow plateau.** A rounding difference in
  the sum moved the cut from 26.4 s to 48.5 s. The cut now uses the bridge
  clamp's margin (`INVENTORY_LIMIT_TOLERANCE`).
- **Near-stop cut handling.** Profile boundaries now use exact coordinates;
  distinct dates are retained. Reserve-root arithmetic remains a separate review.
- **Catastrophic cancellation in Δv for small burns.** `log(m0/(m0-u))` loses
  about 7 digits when u/m0 ≈ 10⁻⁷; pulse plans missed their target by
  1.3·10⁻⁹ relative. All five sites now use `-log1p(-u/m0)`.
- **Unphysical pulse plans.** Pulse plans could use the whole vehicle mass as
  propellant; `plan_delta_v` now requires a propellant budget.
- **Reader crashes.** In the first run, 58 sampled mutants or inputs broke the
  "refuse or unchanged" rule in 12 of the 14 readers, among them `OverflowError` from 10⁴⁰⁰,
  `ValueError`/`RecursionError` from NaN tokens and deep nesting, and
  `TypeError` on non-text input; bytes were silently accepted. All readers now
  go through `core.validation.read_json_document`.
- **U.S. Standard Atmosphere 1976 used the 2019 SI gas constant.** This put a
  pressure jump of about 3·10⁻⁵ at every layer base. It now uses the model's
  own R\* = 8.31432 J/(mol K).
- **Vortex-panel lift wrong on cambered sections.** The closed-form source and
  vortex influence integrals used the unsigned control-point distance, which
  is valid only on convex contours. On the concave lower surface of a NACA
  4412 the zero-incidence lift came out as 1.44; an independent Hess–Smith
  code gives 0.5172. The integrals are now evaluated in each panel's own
  frame with signed coordinates (`atan2` and `log` of end-point distances).
  Convex sections are unchanged to 4e−15.
- **Isentropic inverses slow.** Bisection inverted the area ratio to 2e−11
  (worst of 300 random cases) in 2.6 ms per call. Stagnation and critical ratios are now inverted
  in closed form with `expm1`/`log`; area ratio and Prandtl–Meyer angle use a
  bracketed Newton iteration with analytic slopes. The round trip is within
  a few ulp of M plus the input ratio's own conditioning (8.3e−13 worst for
  M ≥ 0.05 over 2 000 random cases), and an area-ratio inversion takes
  0.017 ms.
- **Equilibrium hang at absurd pressure.** A 1e300 Pa chamber pressure ran
  the ideal-gas Gibbs solver without end. Pressures above 1e9 Pa are now
  refused (`pressure_outside_ideal_gas_range`).
- **41 contract breaks under extreme values.** The first extreme-value pass
  over 2 856 route/field/value probes found 33 bare exceptions (21 `OverflowError`, 10
  `ZeroDivisionError`, 2 `ValueError` from the square root of a negative
  throat area) and 8 runs over 20 s. Fixes: `core.validation.numeric_range_guard` converts
  `OverflowError`/`ZeroDivisionError` into `DomainError(code="numeric_range")`
  on the 22 functions where they escaped; positivity checks on route lengths
  and areas; a one-million-sample budget on response grids
  (`sample_budget_exceeded`); loss-chain efficiencies checked before the
  chemistry runs.
- **Thrust rounded twice.** With no nozzle exit area the propagator subtracted
  a float zero from an exact `Fraction`, turning the thrust into a float before
  it was projected onto the force and acceleration axes. The zero is now a
  `Fraction`.
- **Two extremes at a time.** 31,000 random pairs of extreme inputs found eight requests in six calculators that ended in a bare
  `ZeroDivisionError` or `OverflowError`, or in an infinite result without a name. Results are now checked in one place:
  the refusal has the code `numeric_range` and names the first result that is not finite.
- **A chain that only missed a mass flow.** Random engines with warm oxygen ended with "Missing required field: mass_flow_kg_s",
  because holes are sized for liquids and the step from the thrust chamber did not apply. The refusal now names the step and the
  condition.
- **Bessel functions of high order.** The number of points in the sum for `J_n(x)` did not depend on the order, so `bessel_jn(45, 1.0)` was 0.77 in
  place of 2·10⁻⁷⁰. No calculator uses orders above 28 at such small arguments.

## Known limits (deliberate)

- A relative profile has no minimum duration. Absolute epoch placement requires
  distinct canonical dates for distinct boundaries; actual collisions are refused.
- The study workspace has no content hash, so an edited file gives an edited
  workspace. It is checked for stability, not for immutability.

## Reproducing selected numeric fault checks

`scripts/run_numeric_mutations.py` and
`tests/fixtures/numeric_admission_mutations.json` keep the selected faults and
their test selectors in version control. Run the preflight without executing
tests, or execute the faults in a new output directory:

```text
python scripts/run_numeric_mutations.py --list
python scripts/run_numeric_mutations.py --output-dir output/assurance/numeric_mutations
```

`--case NAME` selects a particular fault and can be repeated. The case
file contains selected admission, integer-budget, ownership, range, profile, reuse and
test-oracle faults. It is an inventory, not a passing result or an
exhaustive mutation score. Each case loads a fresh source/test copy, runs its
original control, applies one compilable change, restores the exact original
bytes and runs the restored control. A kill requires an assertion failure;
timeouts, collection errors, unrelated crashes, skips and surviving faults
remain open. The before/after controls must pass the same test count. Results
include source origins, repository fingerprints, JUnit logs, restoration hashes
and a verified baseline source/test archive. The checkout itself is never
mutated. Only verified temporary source/test copies inside the output tree
are removed after a successful case.

A previous local run exposed two verification defects. Text-based restoration
changed LF bytes to CRLF on Windows, so restoration now uses original bytes.
After the tank's direct pressure implementation changed, a fault in the shared
pressure-scaling helper was still paired with a tank test that no longer called
it. The helper fault now targets the performance-law oracle, and a separate
fault targets the tank's new pressure fallback. The incomplete earlier run is
not evidence that all selected faults were killed. Any surviving fault must be
examined as a test gap, an invalid selector or a genuine equivalent change;
changing its label does not turn it into a pass.

The first rebinding trial reached the correct helper but its zero-output fault
triggered an unhandled `DomainError` before the numerical assertion. The strict
runner kept that result open instead of counting a crash as a kill. The two
valid pressure-scaling rescue cases now establish a finite positive independent
expected value before evaluation and explicitly fail on a false domain refusal.
Other exception types remain unexpected failures, not accepted assertion kills.

These checks establish sensitivity to particular equation and refusal defects.
They do not provide calibration data, relevant-environment hardware evidence or
TRL certification.

## Faults in the code for sound and for cooling

`scripts/physics_faults.py` puts one small fault into a module and runs the tests that ought to find it. A fault exchanges an
operator or two functions, drops a sign, or changes a constant by 2 %. The places are drawn at random, so the share
of faults that are found says something about the tests. The first draw showed gaps, for which tests were written. The second draw was
made after that, so it measures the improved tests. Its gaps were closed too.

<!-- evidence:physics-faults -->
| Place of the faults | Faults | Found by the tests that existed | Found by tests written for them | Change nothing that matters |
|---|---|---|---|---|
| Acoustics, first draw | 60 | 46 | 10 | 4 |
| Acoustics, second draw | 60 | 45 | 7 | 8 |
| Cooling, first draw | 50 | 33 | 15 | 2 |
| Cooling, second draw | 50 | 41 | 7 | 2 |
| Correlations of convection, every place | 628 | 434 | 191 | 3 |
<!-- /evidence -->

What the missing tests had in common:

- **Correlations.** Examples of a textbook use one or two points of a formula and allow for the rounding of printed numbers.
  `test_convection_formulas.py` now holds every formula a second time and tries both ends of every range. No formula was wrong.
- **Branches for special cases:** small arguments, nearly singular equations, a chamber 1.6 m across, the gas radiation of the
  cooling march, arithmetic beyond the range of floating-point numbers.
- **Numbers that are only reported,** in warnings or beside the main result.

The search also led to two corrections. The integration through a nozzle now takes more steps for short waves; for
`|s| L/c` between 30 and 100 its error had reached 7 %, without a notice. And the temperature at which the heat capacity peaks is now
found just above the critical pressure, where the search had refused.

```text
python -m scripts.physics_faults draw 60 --group acoustics --seed 3
python -m scripts.physics_faults run --group acoustics --seed 3
python -m scripts.physics_faults formulas
```

## Faults in what changed

The same script takes the whole package with `changed`. It draws places among the lines that changed since a commit and tries each fault with
up to eight test files: those that name the function or its route, those that the registry names for the model, and those that import the
module. A test that a mere comment makes fail watches the text of the source and does not count.

```text
python -m scripts.physics_faults changed COMMIT --count 80 --seed 1 --write
python -m scripts.physics_faults changed COMMIT --again
```

The pipeline tries 20 faults every night in what the last two days brought. Before a release they are tried in everything since the last one.
For 0.13.0 these were <!-- evidence:changed-faults -->
160 faults at random places among the 3,728 in 41 modules:

| Draw | Faults | Found by the tests that existed | Found by tests written for them | Change nothing that matters | Found at once, of those that matter |
|---|---|---|---|---|---|
| first | 60 | 43 | 4 | 13 | 91% |
| second | 60 | 42 | 5 | 13 | 89% |
| third | 40 | 27 | 5 | 8 | 84% |
<!-- /evidence -->

Four kinds of gaps came back. A default stands in the route and in its form, and nothing held one against the other. Numbers beside the main result had no test. A series for small arguments was
never reached. And the factor one half of the mixing in a flamelet had only been used in comparisons that allow several per cent. [`test_api_engines.py`](../tests/test_api_engines.py) now holds the eight new
forms against their routes, and every number in the answers of these routes against a balance, a definition or a second state. One of 159 was slightly off: the growth rate below which nothing can start an oscillation
was that of the nearest calculated point and not of the turning point, 0.01 1/s apart.

A fault in the wall of the cooling channels showed that all its independent solutions used cells of one width. They now take a width for each zone, and a second metal.

The rest of the test suite found more in the new code than these draws. Requests with numbers like 1e300 ended four routes with a bare `OverflowError`. The vapor quality at the first bubble was 0 or 1e-15 and the word
stable at a turning point true or false, depending on the last digit of the machine. A very fuel-rich mixture, which the new solver answers and the old one refused, divided one rounding error by another.

For 0.12.0 three draws with 160 faults had been tried in 21 modules. The existing tests found 121, tests written for them 29, and 10 change nothing that matters.
The solver of the boundary layer itself left few gaps. Most were numbers that are only reported or steps with a small share in the result: the energy of
a Pogo mode that sits in the structure, the heat of the first step along the wall, the ends of a property table, the counters of the optimiser. Two
conditions turned out to be needless and are gone. Of the 198 numbers in the answers of the four new routes 12 had no test that named them; they have one now.

After these draws every place in six of the new modules and a part of the places in the others were tried against the tests of their module. Writing tests for
what was left brought five errors to light before the release, all of them for inputs that no earlier test had used:

- The outside of a thin wall in a STEP file could cross its inside between stations far apart. The CAD kernel called such a body valid.
- The gas of the boundary layer made methane out of fuel-rich gas next to a cold wall. That raised the heat flux of methane engines and kept the tables from cool walls.
- The wall of the boundary layer bulged in front of a sharp edge between two distant points of the contour.
- The optimiser did not mention worse local optima if the objective was zero or negative.
- The largest and smallest feedback of a Pogo loop left out the loss in an accumulator.

For 0.11.0 three draws of 80 faults had been tried in 114 modules. The existing tests found 188, tests written for them 22, and 30 change nothing that
matters. Again most gaps were numbers that are only reported: the scatter of a fitted line, a position, the centre of a burn in time, the enthalpy of hot
oxygen, the error of a flame table that all its lines share. New tests also hold what other tests had only used: exact arithmetic with one rounding
([`test_exact.py`](../tests/test_exact.py)), the search for a minimum step by step against SciPy, the Bessel functions over their whole range, and
the defaults of the HTTP routes against those of the library.

Because every draw found such numbers, a list was made of all numbers in the answers of the routes whose name no test used: about 230 of 2,170.
[`test_reported_numbers.py`](../tests/test_reported_numbers.py) holds about 170 of them against a definition, a balance or a sum written for this
purpose. All of them were right. The others are counters, limits and settings that an answer repeats.

A fault that changed nothing led to an error of the library. The number of points in the sum for `bessel_jn` did not grow with the order, so
`bessel_jn(45, 1.0)` returned 0.77 in place of a number next to zero. Orders up to 28 were right, and no calculator uses higher ones at such
arguments; every route gives the same bits as before. The absolute error is now below 1e-13 for orders and arguments up to 10,000.

## References

- D. Goldberg, *What Every Computer Scientist Should Know About
  Floating-Point Arithmetic*, ACM Computing Surveys 23(1), 1991 — rounding of
  sums, the cancellation-free quadratic root and `log1p` (bibliographic
  citation).
- NIST DLMF §4.6.1, the series of ln(1+z) used to reason about `log1p`:
  <https://dlmf.nist.gov/4.6#E1>
- RFC 8259, *The JavaScript Object Notation (JSON) Data Interchange Format*:
  <https://www.rfc-editor.org/rfc/rfc8259>
- NASA Glenn, *Ideal Rocket Equation*:
  <https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/ideal-rocket-equation/>
- U.S. Standard Atmosphere, 1976: <https://ntrs.nasa.gov/citations/19770009539>
- Orekit 13.1.5 `EventDetector` API (one-sided limits at events):
  <https://www.orekit.org/static/apidocs/org/orekit/propagation/events/EventDetector.html>
