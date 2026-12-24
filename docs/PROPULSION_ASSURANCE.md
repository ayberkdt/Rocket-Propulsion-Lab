# Motor and feed system: verification and maturity

This file is not a NASA advisory, a NASA approval or a certificate. The test object covers motor and feed
hardware together, and no design has been chosen yet. The TRL of the hardware is therefore **not assessed**,
and TRL 5 is not reached. Software tests do not change that. The course outputs serve preliminary screening
only.

## Basis of acceptance and open gates

NASA ESTO's definition of hardware TRL 5 asks for a brassboard that runs with realistic supporting hardware in
conditions that represent the relevant environment, and for a demonstration of critical performance. The exit
criterion includes documented agreement with analytical predictions and scaling requirements for the next phases.
A Python test suite cannot receive such a certificate. [NASA-TRL]

NASA-STD-7009B is used in revision B, dated 2024-03-05 on the PDF cover. Verification of the code, validation
against the real system, the domains of both and the record of uncertainty have to be kept apart. The project sets
its own acceptance criteria, and nothing below is a decision of compliance in the name of NASA.
[NASA-7009B, 4.1.1.5, 4.2.3–4.2.7, 4.3.8]

| Gate | State | Evidence needed to close it |
|---|---|---|
| Configuration | open | chosen motor and fluids, P&ID, bill of materials, interfaces, revision |
| Relevant environment | open | pressure, temperature, vacuum and pulse profiles from the mission, with simultaneous loads |
| Acceptance criteria | open | approved performance requirements, margins, uncertainty and decision rule |
| Test article | open | motor and feed brassboard with known identity and build records |
| Metrology | open | calibration traces, time alignment of the data acquisition, uncertainty budget of sensors and processing |
| Physical demonstration | open | measured run of the integrated article in the relevant environment, with raw records |
| Model validation | open | comparison with data not used for calibration, within stated limits |
| Scaling | open | agreement of analysis and test, and the argument for transfer to the next design |
| Technical review | open | independent review, closed nonconformities, assessment of maturity |

The table is the project's own list and neither an official requirements matrix nor a full compliance review. Test
pressures, a firing recipe and a universal pass rate are not invented before a design exists.

## Defects found and repaired

Each review page states the defect, the repair and the independent check. None of them closes physical validation.

- **Free-space numerics:** a positive Δv that turned into zero, a misleading zero error and an overflow of tabulated
  integrals and moments: [numerical core](FREE_SPACE_TABULATED_NUMERICS_REVIEW.md). Directed numerical intervals are
  neither measurement uncertainty nor validation.
- **Time:** ownership of short segments, shifted coordinates and canonical epoch events:
  [tabulated clocks](TABULATED_TIME_CONTRACT_REVIEW.md).
- **Burn records:** scalar, enumeration and flag checks, mutable nested lists, raw JSON types, unverified results, and a
  function inventory that skipped inner control flow and lambdas: [record contract](BURN_RECORD_CONTRACT_REVIEW.md).
- **Direct tank helpers:** missing mapping, invalid time, flow summation and reserve decision:
  [direct inventory helpers](DIRECT_INVENTORY_HELPERS_REVIEW.md). L0 and L1 use only the coverage check of this module.
- **Native Lunaris impulse:** range defect in the norm and the mass update: [patch and evidence](NATIVE_LUNARIS_IMPULSE_REVIEW.md).
  The candidate source and the installed program have separate states. Without a file digest, independent references and a
  full run the installed one does not count as repaired.
- **Adapter directions:** zero or undefined vectors from very large or small directions, and drift of coordinates and digest
  after reopening an ensemble: [adapter directions](ADAPTER_DIRECTION_NUMERICS_REVIEW.md). The native checks cover the
  constant burn and the impulse only.
- **L1 profile:** success reported with zero output for a positive target, command inversion, moments and cutoff:
  [profile burns](PROFILE_BURN_NUMERICS_REVIEW.md).
- **L0 constant burn:** inversion for small Δv, a target tolerance beyond the cutoff and consumption lost in rounded tank
  states: [constant burns](CONSTANT_BURN_NUMERICS_REVIEW.md).
- **Tank closure:** cancellation of the residual and false closure when a rounded residual met the tolerance. The shared
  ledger of three models, the exact residual ratio in JSON and the checks: [inventory closure](INVENTORY_CLOSURE_NUMERICS_REVIEW.md).

The first eight regression tests failed on the earlier implementation; the test of neighbouring orbits reported ten failures
with its sub-checks.

| Defect | Effect | Repair and hostile check |
|---|---|---|
| Difference of two large speeds at neighbouring radii | small manoeuvre zero or with the wrong sign | rationalised difference; 75-digit decimal reference and neighbouring floats |
| Propellant subtracted from the initial mass | dry mass zero at a large mass ratio | final mass from the exponential relation; checks of sign and closure |
| Small oxidiser mass subtracted from the total | positive component becomes zero | both components from the ratio |
| Small gas residual subtracted from the total | gas left in the tank disappears | residual from the end pressures |
| Mutable lists in a frozen result | result changes after the calculation | nested records become tuples |
| Assumption relabelled as published | quality of a source is misstated | assumption ancestry and record-only citations are refused for `published` |
| Repeated JSON field | the last field overwrites earlier evidence | repeated fields are refused at every depth |
| Huge number of units | overflow in a later calculation | finite representation is checked first |
| Single pulse tied to the period | finite pulse refused when the period overflows | direct relation for one pulse; decimal reference at an artificial extreme scale |

The ninth defect was reproduced in a later review. This extreme state is not a proposal for a mission.

Later reviews reproduced and repaired further defects:

- a 50 % propellant error at the feasibility limit, an overflow of an intermediate mass ratio with finite results and a positive
  burn reported as zero: [mass closure](MASS_CLOSURE_REVIEW.md);
- standby energy from the difference of close durations and total energy lost to underflow: [phase energy](POWER_LEDGER_REVIEW.md);
- overflow and underflow inside finite volumes and inventories, and a positive ullage reported as zero:
  [storage](STORAGE_NUMERICS_REVIEW.md);
- different scores for equal weighted sums and a positive scaling that became a zero allocation: [decisions](DECISION_NUMERICS_REVIEW.md).
  The robustness of a ranking under physical uncertainty has not been assessed;
- reported error bounds that could shrink the true interval: [intervals](INTERVAL_VALIDATION_REVIEW.md). A numerical pass is neither
  validation nor approval of a calibration.

The report writer checks aliases and hard links, prepares both outputs first and tries to restore the earlier files after an ordinary
write error. An injected error in the second file confirms that the first survives. The pair is not atomic against a power failure
across file systems, and concurrent writers are not supported. A content digest proves neither the author nor the correctness of a file.

## Limits of the function and model review

- [Multilinear maps](MULTILINEAR_NUMERICS_REVIEW.md): weights, gradients and bridge ledger of force, total flow and fluid channels.
- [PCHIP and cubic maps](PCHIP_NUMERICS_REVIEW.md): values and derivatives of the shared kernel and two users.
- [Throttle flow](THROTTLE_FLOW_NUMERICS_REVIEW.md): consumption, derivatives, specific impulse and mass closure on given curves.
- [Direction geometry](DIRECTION_NUMERICS_REVIEW.md): scale, sign and estimator derivatives in three users.

Numerical consistency of a map does not validate its physical operating range, and none of these pages claims correctness of the whole
kernel or of pointing hardware.

`output/assurance/audit.json` holds the SHA-256 digests of the Python sources below `src/rocket_propulsion`, the positions of all explicit
functions, methods, classes, async functions and lambdas, and the review scope of each. Generated callables, scripts outside this tree and
other languages are not in the list. A name in the list is not a review, and a citation is no evidence for a formula or for hardware
compliance. `docs/assurance/nasa7009b_crosswalk.json` maps selected clauses to open and missing evidence. The fields to fill after a design
has been chosen are left empty in `examples/hardware_validation_manifest.template.json`.

| Function or group | Accepted use | Remaining physical or technical limit |
|---|---|---|
| `hohmann_transfer` | two bodies, coplanar circular end orbits, impulsive thrust | no validation for finite burns or perturbations |
| `circular_spiral_delta_v` | budget of a nearly circular spiral with small tangential acceleration | no power, shadow, flight time or optimal control |
| `perigee_lowering_delta_v` | one ideal retrograde impulse | no atmospheric lifetime or disposal compliance |
| `burn_duration_screen` | screening against a ratio of duration to orbit chosen by the user | the ratio is neither an orbit error nor a universal criterion |
| `delta_v_budget`, `DeltaVItem` | allocation with explicit counts and margins | no history of real station keeping |
| `size_mission`, `Maneuver` | sequential mass budget at constant system Isp, thrust and axial efficiency | Isp has to be measured at the operating point; valve, heat and feed transients are not solved |
| `bipropellant_split` | constant ratio of total consumption | no residuals of separate tanks and no varying mixture |
| `power_resources` | energy ledger of discrete operating, idle and heating phases | no validation of power system, power processing, thermal state or battery |
| `liquid_tank_volume` | density at the given state and explicit ullage | no tank structure, propellant management, sloshing or density table |
| `ideal_cold_gas_storage` | inventory at constant temperature with an ideal gas and absolute pressure | real gas at high pressure and heat transfer during blowdown are not validated |
| `ideal_regulated_pressurant` | ideal bottle and ullage inventory at one constant temperature | no initial ullage gas, regulator transient, loss or solution |
| `nominal_operating_point` | constant operation assumed from a manufacturer's nominal thrust and Isp | `require_validated=True` refuses all present records |
| `check_requirements`, `weighted_trade` | deterministic screening and preferences | no evidence for hardware compliance or the choice of an architecture |
| `analyze_project`, JSON readers | traceable assumptions and a repeatable scenario | repeated manoeuvres are summed; pulse and start life are not checked |
| `design_sensitivity` | recalculation of independent explicit scenarios | no probability distribution or confidence interval |
| evidence, catalogue and report helpers | integrity of units, records, inputs and outputs | no authority that confirms the statement of a source |
| `compare_validation_sample`, `assess_validation` | comparison of recorded independent test and prediction intervals | the identity of the file is checked; the reality of a test and its approvals are not |

The mass reference repeats 250 seeded scenarios with 75-digit decimals, backward propagation and a separate root search, and does not copy the
closed formula. Infeasible residual closures are tested as refusals. Tolerances are **numerical** and say nothing about the accuracy of the
physical model or a test. The SASS mutation tool injects sixteen chosen defects in memory and counts a defect as caught only by a failed
assertion. It does not scan all possible mutations.

## Catalogue records

| Record | Result of the check | Open for industrial use |
|---|---|---|
| Moog 058E151 | column and model, N2, thrust and Isp, absolute inlet pressure, component mass, separate opening and holding power checked | common operating conditions, measurement uncertainty and integrated feed evidence |
| Ariane 1 N | the source lists 1 N, 220 s and 0.44 g/s as separate nominal values | F/(g0 Isp) differs from the published flow by about 5.34 %; no uncertainty; not reconciled |
| Ariane S10-13 | mass of the single valve not mixed with the double valve; O/F kept as a range | the small flow inconsistency is not taken as an uncertainty |
| ECAPS 1 N HPGP | separate ranges of the NASA table are not turned into an operating point | thrust, Isp and power measured together, with the manufacturer's revision |
| Busek BIT-3 | contradiction between `/bit3` and the family page is kept | the maxima are not one nominal point; revision and operating map needed |

JSON and HTML outputs state `hardware_readiness=not_assessed`, `experimental_validation=not_performed` and
`qualification_evidence=false`. This data model alone cannot stop somebody from rewriting a citation or an assumption label. That needs external
approval and a controlled source store. `published` does not mean verified.

## Search for independent data

`output/assurance/sources/manifest.json` keeps the digests of the four PDF files, which are not needed at run time. Summaries and reasons for
rejection are in `docs/assurance/research_sources.json`.

- **SAMSON 2019:** p. 10–11, Fig. 12: means of measurements with nitrogen at atmospheric pressure, 22.08 mN at 60 psig and 9.06 mN at 30 psig. The
  value of about 20 mN for krypton in vacuum is a correction and no direct measurement at the same condition. No raw time series and no total
  uncertainty were found, and the equation "43.5 psig (2 bar)" needs an explanation. Not accepted as independent validation data. [SAMSON-2019]
- **GFSSP v6:** NASA/TP-2016-218218, 884 PDF pages. Example 29, printed p. 293–301, compares the pressurisation of the MHTB hydrogen tank with a
  test. The insulation coefficient was adjusted on the same test, so this is no independent holdout. GFSSP was not run here, and our lumped model
  was not verified against it. [NASA-GFSSP6]
- **NASA/JSC 20170000809:** a one-page abstract. It reports that tests took place and gives no usable series. The title shown by the search tool was
  misleading; the identity was taken from the cover. Not accepted.
- **DLR DX2025/LUMEN:** section 4.3 describes the data as output of a simulator that was checked against tests. Trajectories of a second simulator
  under the name of the real system are not raw hot-fire data. A candidate for comparing algorithms and no test evidence for a motor.

## Repeating the checks

PowerShell, in the root of the repository:

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'src') + ';' + (Get-Location)
python -m unittest tests.test_sass_studies tests.test_sass_adversarial tests.test_sass_validation
python scripts/run_sass_mutations.py
python scripts/assurance_audit.py
python scripts/run_bounded_regression.py --include-deferred
python -m ruff check src tests examples scripts --no-cache
python -m rocket_propulsion.studies.sass examples/sass_mission.json --output output/sass/study.json --report output/sass/study.html
```

The JUnit files hold the details of the full regression run. A statement that everything passed also needs the skipped checks. Two real Lunaris tests
and two random tests of the pulse planner ran for a long time and are tracked separately; left out, they do not count as passed. Without the right to
create hard links on Windows the real hard-link test is skipped, and the refusal through `samefile` is tested by an injected error. The HTML report has
structural and escaping checks and was not inspected in a browser in this review.

The regression tool runs every module in its own process for at most 120 s; `--include-deferred` adds the four long checks. The Numba cache lies in
`output/assurance/regression/numba-cache`. If a sandbox blocks local HTTP or hard links, the same checks run locally with permission; a permission error
is neither a model error nor a passed test. With an earlier limit of 60 s the nine tests of the pulse module finished in 58.04 s and the process ended
too late. The current result is in `output/assurance/regression/summary.json`. If sources change during a run, `complete_suite_passed` cannot be true.

A crash of a C-based stack-trace timer, after which a missing JUnit file left an old green summary, was reproduced as well.
[Diagnostic evidence](DIAGNOSTIC_EVIDENCE_REVIEW.md) explains the child processes and the repair: the trace moved into a Python callback, the hard limit
of 120 s and all tests stay, and missing evidence gives a failed report and a nonzero exit code.

In the first full run after the energy repair 466 methods passed and the HTTP capability query exceeded its socket limit of two seconds. The failed output
is kept in `output/assurance/http_parallel_failure.txt` and `verification_parallel_attempt.json`. The six tests of the module passed alone with the same
path and limit (`http_isolated.xml`), and the defect came back later in isolation (`http_isolated_failure.*`), so the first protocol had not solved the
cause. The last repair takes the inspection of optional packages out of the response path and shows the state `checking`.
[The HTTP page](HTTP_CAPABILITY_PROBE.md) explains versions, error states and the observation window. The latency under general load stays `not_assessed`.

The historical run of the first SASS review collected 444 test methods: 443 passed, and one optional Sidera check was skipped. A further run with
`D:\sidera\src` on the test path passed all five Sidera tests. All 444 methods therefore have a passing run, in separate runs. That path is not in the
production code. Current results are generated from JUnit files and source digests in `output/assurance/verification_summary.json`, and historical counts do
not replace them. The Sidera result covers the public adapter for the constant burn only. JUnit totals count sub-tests and must not be mixed with the 444
methods.

Statement coverage of SASS is 889 of 956 (92.99 %) and branch coverage 227 of 288 (78.82 %). Neither a green run nor these percentages set a TRL.

The later review of the motor and feed model with its conservation references is in [feed physics](FEED_PHYSICS_REVIEW.md). Mission requirements are not
defined yet, and the gates for hardware and environment stay open.

In the coupled model, negative event trials clipped the tank derivative and reported a false zero mass closure. That was reproduced and repaired:
[event continuation](COUPLED_FEED_REVIEW.md). The signed mathematical continuation does not remove the condition that the physical solution stops at zero flow.
The random test of the pulse planner exceeded 120 s in an earlier parallel run. A profile showed double evaluation of curves in the width search; the repair
evaluates mass only, uses at most 512 scalar inversions per model and caches pulses for the lifetime of one call. Inputs, references, tolerances, the limit of
120 s and four parallel workers did not change. The time of a single profile guarantees no latency under load.

In the same model, small common flow scales set the derivative of the mixture ratio to zero and gave a raw division error. The repair and the checks for near
cancellation and representable output are in the [coupled model](COUPLED_FEED_REVIEW.md). The general software state now also requires that all defined
mutations are caught; [diagnostic evidence](DIAGNOSTIC_EVIDENCE_REVIEW.md) explains state and identity. This stricter result decides neither physical
validation nor the adequacy of the tests.

The ledger of channel and tank flows in the bridge was [reviewed in detail](BRIDGE_FLOW_NUMERICS_REVIEW.md). Representable small sums and opposing terms
survive, and an exported derivative that cannot be represented gives an error. This does not cover all force and direction calculations or the propagator.

## References

- [NASA-TRL](https://esto.nasa.gov/trl/)
- [NASA-STD-7009B, 2024-03-05](https://standards.nasa.gov/sites/default/files/standards/NASA/B/1/NASA-STD-7009B-Final-3-5-2024.pdf)
- [SAMSON-2019](https://www.mdpi.com/2226-4310/6/8/91)
- [GFSSP v6, NASA/TP-2016-218218](https://ntrs.nasa.gov/citations/20160005401)
- [NASA/JSC abstract](https://ntrs.nasa.gov/citations/20170000809)
- [DLR DX2025, section 4.3](https://elib.dlr.de/219953/1/DX2025benchmark.pdf)
- Formulas, catalogue and units: [references](REFERENCES.md), [first models and assumptions](SASS_PROJECT_PREPARATION.md).
