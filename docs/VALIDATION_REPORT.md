# Validation report — 0.9.0

| Capability | Evidence | Status |
|---|---|---|
| Ideal gas, isentropic, shocks | source-labelled fixtures, high-precision sonic limits and analytic conservation checks | verified for the declared perfect-gas scope |
| Fanno and Rayleigh | high-precision choking margins and entropy, branch inverse, flow invariants, and HTTP contract | verified for steady constant-area single-effect flow |
| NASA Glenn species and mixtures | published coefficients, 298 K checks, fit-knot continuity, range and inverse tests | verified for the bundled polynomial implementation and the declared cross-database scope |
| Frozen thermodynamic states and processes | seven state pairs, Gibbs/Helmholtz identities, species potentials, Maxwell derivatives, acoustic derivatives, adiabatic and polytropic balances | verified for the bundled frozen ideal gases |
| Local equilibrium provider | TP/TV/HP/UV/SP/SV closure, exact feasible face, trace limits, closed-form dissociation, stationarity and equilibrium response derivatives | verified for the bundled gas-phase species and declared comparisons |
| Multi-inlet combustion | four energy-control modes, three product sets, 12 independent Cantera cases, NIST gas-phase methane heat and live NASA CEA cross-check | verified for the stated gas-phase equilibrium scope |
| Finite-rate combustion | inert limit, independent first-law slope, integration refinement, equilibrium endpoint, isothermal heat and HTTP | numerical verification for the closed homogeneous GRI-Mech 3.0 model |
| NASA CEA gas-phase equilibrium | TP/TV/HP/UV analytic and CLI cases, plus parser, cache, subprocess and API regression tests and 12 matched-species Cantera comparisons | verified with NASA CEA 3.3.4 and Cantera 3.2.0 on Windows for the declared cases |
| NASA CEA case-defined inputs | inline formula and molar energy in TP/TV/HP/UV, independent inlet temperatures, nonbundled argon and inconsistent molar-mass refusal | verified against NASA CEA 3.3.4 on Windows |
| NASA CEA rocket comparison | RP-1311 Example 8 reference recorded | **external nine-point gate open** |
| Off-design nozzle | analytical regime order, internal-shock mass conservation, atmosphere sweep | closed for perfect gas |
| Thermally perfect nozzle | closed-form limit, manufactured variable heat capacity, published nitrogen/air tables, shock conservation, axial refinement and HTTP profile | verified for frozen, adiabatic, inviscid quasi-1D flow |
| Separation | NASA SP-8041/Summerfield screen and validity warning | screening only |
| Rao/MOC geometry | common contract, wall/centerline residuals, 2× mesh refinement | closed for documented approximation |
| CAD exchange | CSV/SVG and parsed DXF/STL dimension tests | closed for preliminary exchange |
| Loss and thermal models | switch-off tests, budget/energy residuals, domain warnings | closed for preliminary scope |
| Workspaces and uncertainty | exact round trip, v1 migration, seeded reproducibility | closed |
| Staging and cycles | target/constraint tests and component power balance | closed for constant-property scope |
| Constant propulsion burn | analytic inverse cases, stream/tank conservation, cutoff, provider construction, persistence and Python/API/CLI/workspace parity tests | closed for L0 preliminary scope |
| Profiled propulsion burn | analytic ramp/step integrals, exact cutoff inversion, open-cycle scaling, v2 reproduction and Python/API/HTTP/CLI parity | closed for proportional-throttle L1 scope |
| Transient engine response | analytic first-order step exposure, first moment, zero-lag limit and convergence-qualified sampling | closed for declared first-order model |
| Engine sequence and cluster | minimum-pulse/cooldown/restart refusal, staggered ignition, cant, disabled-engine and force/mass composition tests | closed for isolated propulsion scope |
| Tabulated burn contract | discontinuity-side semantics, stream closure, source/artifact hashes, tamper refusal, CSV linear/hold replay and CLI round trip | closed for `rocket_propulsion_tabulated_burn_v1` prototype |
| Pressure-fed blowdown | analytic polytropic endpoints/inverse cutoff, monotonic pressure/thrust/mass history, system-Isp flow identity, pressure-map interpolation/refusal, Simpson-to-artifact residuals | closed for declared preliminary L2 assumptions |
| Burn source/docstring traceability | unique primary-source registry, official-domain URL checks, citation-bearing artifact hashes and public transient API `References` audit | closed for isolated transient modules |
| Propulsion uncertainty | seeded reproducibility, bounded marginal transforms, singular-correlation refusal, empirical copula correlation, nominal/model consistency, pressure-envelope refusal and per-realization artifact closure | closed for preliminary continuous-parameter UQ scope |
| Discrete propulsion scenarios | probability completeness, single-engine-out, common-cause all-engine loss, exact zero-thrust history, early cutoff, delay, performance degradation and conflicting-event refusal | closed for propulsion-consequence scope; trajectory risk remains in Sidera |
| Hierarchical propulsion ensemble | exact scenario/conditional/joint weight closure, deterministic artifact reproduction, evidence-sensitive hashes, thrust/Isp/time physical identities, axial-force refusal, zero-thrust retention, scenario-contribution closure and independent audit seeds | closed for conditional scale-based propulsion scope; trajectory ensemble remains in Sidera |
| Hierarchical ensemble persistence | complete JSON round trip, outer SHA-256, nested burn hash refusal, recomputed probability/statistic/contribution/evidence checks, and within/between/total variance identity | closed for `rocket_propulsion_hierarchical_ensemble_v1`; Sidera consumer remains open |
| Hot-fire scale calibration | NIST §7.4.4 variance-component reproduction, unbalanced engine groups, heteroscedastic measurement uncertainty removal, nonnegative boundary behavior, condition/identity refusal, deterministic hashes and population/same-engine residual mapping | closed for the declared one-factor random-effects model; variance-component sampling distributions remain open |
| Paired hot-fire covariance calibration | full positive-semidefinite measurement covariance validation, analytic cross-covariance removal, scalar/component diagonal identity, bounded correlated ensemble draws, recorded positive-definite regularization, complete JSON round trip and derived-result tamper refusal | closed for paired method-of-moments covariance with Mandel-Paule marginals; multivariate REML/Bayesian inference remains open |
| Model/flight discrepancy calibration | independent ratio evidence, application-domain pooling refusal, consensus-plus-predictive epistemic variance, hash and semantic round trip, evidence-reuse refusal, aleatory/epistemic component retention, and thrust/Isp/flow identities through a complete hierarchical ensemble | closed for constant in-domain random-effects discrepancy; response surfaces and extrapolation remain open |
| Propagator propulsion bridge | verified source-artifact reopening, force/total-mass/tank-state closure, explicit left/right jump limits, time/dry-mass/reserve roots, zero outside/inhibited behavior, bounded named drivers, analytic mass/parameter Jacobians checked by central finite differences, and configuration-sensitive manifest hash | closed for the framework-neutral bridge; native Sidera force-model wrapper remains intentionally isolated |
| Operating-condition performance surface | complete Cartesian-grid validation, arbitrary-dimensional multilinear interpolation, analytic force/flow condition gradients checked against central differences, strict no-extrapolation refusal, lower/upper domain event roots, hash-verified JSON round trip, and exact bridge composition | closed for deterministic rectilinear maps; node covariance and condition-dependent discrepancy remain open |
| Regulated feed dynamics | ideal-gas pressure reproduction, bottle-to-ullage pressurant mass closure, independent open-system energy residuals, choked-flow branch, valve command/lag, feed-line loss, positive-safe inventory/pressure events, analytic pressure partials, converged feed/engine algebraic closure, and implicit coupled derivatives checked against fully re-solved finite differences | closed for preliminary single-node ideal-gas scope; multi-node priming dynamics, real fluids and stratification remain open |
| Dynamic liquid feed line | steady operating-point reproduction, compliant storage/tank/engine mass closure, natural-frequency and damping diagnostics, positive-safe reverse-flow/pressure/flow roots, configuration hash, inactive-engine relaxation, double-loss refusal, and local/composed/feed-state/acceleration Jacobians checked against central finite differences | closed for a calibrated first-mode lumped surrogate; distributed water hammer, priming, cavitation, two-phase flow and structural coupling remain open |
| Stream-resolved performance surface | complete-grid/channel identity checks, independent oxidizer/fuel scale interpolation, analytic force/component/total-flow gradients checked against fully evaluated bridge finite differences, no-extrapolation roots, hash round trip and semantic-tamper refusal | closed for deterministic rectilinear maps; applicable engine data and condition-dependent covariance remain external |
| Bipropellant dynamic feed | independent two-tank/two-line drain, component-to-total and tank/storage/vehicle mass closure, engine-versus-line O/F, active-only O/F roots, first-component reserve prediction/cutoff, configuration hash and full four-state/feed-state/acceleration/O/F Jacobian checks | closed for preliminary dual pressure-fed legs; chamber/valve controller states, ignition chemistry, cavitation and real-fluid effects remain open |
| Sidera weighted ensemble hand-off | parent/nested/outer hash chain, normalized frame direction, exact joint closure, zero-thrust retention, axial-force/total-flow semantics, semantic-tamper refusal and explicit missing-capability report | producer contract closed; native Sidera consumer remains intentionally absent |
| Sidera hand-off | artifact force/mass identity and native public-contract test against local Sidera environment | closed for exact constant burns |
| Canted constant Sidera hand-off | axial impulse maps to native force while rocket-equivalent Isp reproduces total tank drain | closed for constant cant efficiency |
| Equivalent Sidera reduction | duration/impulse/propellant identities, variation and centroid evidence, explicit opt-in requirement | closed as declared approximation |
| Browser UI | desktop visual QA, Burn target/inventory rendering, clean console, keyboard focus/skip link, responsive and print CSS | closed locally |
| Python packaging | 3.11/3.12 CI matrix, wheel/sdist job | configured; local wheel verified at release |

## Perfect-gas compressible flow V&V

The regression set covers pressure, density, temperature, area and
Prandtl–Meyer inversions across Mach and specific-heat ratio. It checks
normal-shock mass, momentum and energy conservation, and oblique-shock
branch coincidence at detachment and tangential-velocity continuity.
Fanno checks mass and stagnation-temperature conservation. Rayleigh
checks mass and momentum conservation. The duct HTTP test checks branch
selection and a complete forward-to-inverse round trip.

An 80-digit reference for the first representable area ratio above unity
gave a supersonic Mach of `1.0000000163234044` at gamma 1.4. The former
solver's absolute Mach error was `9.14e-7`. The current result matches
the rounded reference. At upstream Mach `1.0000000001`, the former
normal-shock loss obtained by subtraction was zero. The new loss fraction
resolves `1.2962966178e-30`, in agreement with the 110-digit reference.
For the same Mach the Fanno friction margin agrees with the 85-digit
reference `1.1904763873e-20`. Inverse results near high-Mach
asymptotes are limited by the resolution of the input ratios.

Seven alternating timing batches on Windows with Python 3.12.1 compared
the previous and current Python functions on identical inputs. These
medians exclude HTTP overhead. The isentropic and duct samples span Mach
0.1–10 and gamma 1.15–1.67. The shock samples include both attached branches.

| Calculation | Cases | Previous (µs/call) | Current (µs/call) |
|---|---:|---:|---:|
| Isentropic pressure, density or temperature inverse | 216 | 245.07 | 1.86 |
| Isentropic area inverse | 36 | 196.65 | 13.34 |
| Prandtl–Meyer inverse | 20 | 242.82 | 14.07 |
| Attached oblique shock | 30 | 249.42 | 23.79 |
| Isentropic forward | 36 | 3.94 | 3.45 |
| Normal shock | 20 | 2.50 | 2.75 |
| Fanno forward | 36 | 2.97 | 2.80 |
| Rayleigh forward | 36 | 3.06 | 2.69 |

Sources include [NASA Glenn isentropic relations](https://www.grc.nasa.gov/www/k-12/airplane/isentrop.html),
the [Prandtl–Meyer relation](https://www.grc.nasa.gov/www/k-12/airplane/pranmyer.html),
[normal-shock relations](https://www.grc.nasa.gov/www/k-12/airplane/normal.html),
[oblique-shock relations](https://www.grc.nasa.gov/www/k-12/airplane/oblique.html),
and the [NASA GFSSP duct-flow verification study](https://ntrs.nasa.gov/citations/20070036728).

## Combustion V&V

The equilibrium matrix covers lean, stoichiometric, rich, preheated,
cooled, humidified and rigid-vessel cases with methane, hydrogen or
syngas. The twelve cases are evaluated with each of the core, standard
and extended product sets. Cantera 3.2.0 independently solves the same
constraints using GRI-Mech thermodynamic fits. The fixture records the
mechanism digest, solver settings, inputs and product species. The
generator at `scripts/generate_combustion_reference.py` uses Cantera
directly. [Cantera adiabatic equilibrium example](https://cantera.org/3.2/userguide/flame-temperature.html)

| Comparison | Maximum observed difference |
|---|---:|
| Matched species, all 36 cases, temperature | 2.11 K |
| Matched species, all 36 cases, pressure | 0.079% |
| Matched species, all 36 cases, individual mole fraction | 0.000653 |
| Matched species, both prescribed-temperature cases, required heat | 95.7 J on the fixture inlet amounts |
| Core products against full GRI-Mech, temperature | 17.60 K |
| Standard products against full GRI-Mech, temperature | 1.81 K |
| Extended products against full GRI-Mech, temperature | 1.85 K |

The standard set adds atomic nitrogen and NO using two NASA9 fit
intervals per species from the NASA CEA 3.3.4 database. The extended set
adds NO₂, N₂O, HO₂ and H₂O₂ for further composition coverage. Their
reported abundances are equilibrium values. [NASA CEA source data](https://github.com/nasa/cea/blob/v3.3.4/data/thermo.inp)

At 298.15 K the methane test compares gas-product heat release with
calorimetry corrected from liquid to gaseous product water. The
reference is −802.342 kJ/mol and the test tolerance is 0.500 kJ/mol.
The installed-wheel result is −802.557 kJ/mol, an absolute difference
of 0.215 kJ/mol.
[NIST methane calorimetry](https://webbook.nist.gov/cgi/cbook.cgi?ID=C74828&Mask=1)
[NIST water phase thermochemistry](https://webbook.nist.gov/cgi/cbook.cgi?ID=C7732185&Mask=3)

Live NASA CEA 3.3.4 checks run HP, UV, TP and TV through the new
multi-inlet balance with the extended product set. The same cases
retain rounding-aware pressure, energy, composition and state closure
criteria. The CI combustion job installs the pinned CEA release
with its published asset digests and runs the Cantera-backed tests.
[NASA CEA 3.3.4 release](https://github.com/nasa/cea/releases/tag/v3.3.4)

The finite-rate checks exercise inert and reacting states at constant
pressure and volume. They compare the initial temperature derivative
with the energy equation evaluated from species rates, use two
integrator tolerance settings, compare adiabatic endpoints with separate
HP/UV equilibrium solves, and verify isothermal heat on the correct
energy basis. Mass and element closure are checked on the evolving
composition. This evidence verifies the numerical homogeneous reactor
model. Laboratory rates and spatial flame structure require separate
validation data. [Cantera constant-pressure energy equation](https://cantera.org/3.2/reference/reactors/ideal-gas-constant-pressure-reactor.html)
[Cantera constant-volume energy equation](https://cantera.org/3.2/reference/reactors/ideal-gas-reactor.html)

The Windows run with Cantera 3.2.0 and NASA CEA 3.3.4 passed 371 tests.
The native Sidera check was skipped because its optional installation
was unavailable. A wheel smoke test verified the extended species
data and the equilibrium API without Cantera, then exercised the
finite-rate reactor with Cantera installed.

## CEA gas-phase equilibrium V&V

The adapter checks requested temperature, pressure, volume or energy where
applicable, plus the ideal-gas equation of state, the enthalpy identity, element
and mass balance, and the reported mole-fraction sum. The relative acceptance
limit is `1e-3`, which accommodates rounded CEA report values. Near-zero energy
targets are scaled by the thermal energy `nRT`. HP/UV use the explicit energy
target or the bundled reactant polynomial reference when its temperature range
covers the input. The result carries a warning when that reference is unavailable.
The adapter derives equilibrium `cv` from the reported volume derivatives
and verifies the isentropic exponent. Reports without both derivatives
retain an explicitly labelled `cp - R` estimate.

The Windows NASA CEA 3.3.4 CLI comparison exercises TP and TV, HP and UV with
explicit, zero and reactant-derived energies, a TV request through HTTP, and
two gas-phase TP states from
[RP-1311 Example 14](https://nasa.github.io/cea/examples/equilibrium/example14.html).
The test suite runs these checks when `RPLAB_CEA_EXECUTABLE` is configured.
The remaining checks in `tests/test_cea.py` run without a CEA installation.

The case-defined-input tests also exercise the original CEA executable with
an inline nitrogen-equivalent gas in every mode, independently heated inlet
streams, and argon outside the bundled catalog. The gas composition and mass
checks reject an inconsistent case-defined molecular mass. The test module is
`tests/test_cea_custom_inputs.py`. [CEA reactant syntax](https://ntrs.nasa.gov/citations/19960044559)

## Thermodynamic foundations V&V

- Frozen NASA9 inversions are checked for all seven input pairs across
  200–6000 K, including the fit knot. Independent central differences check
  `dh/dT`, `du/dT`, `dcp/dT`, Maxwell's relation, isentropic sound speed
  and the fundamental derivative. Polytropic work agrees with a separate
  numerical integration of `p dv` and approaches the isothermal limit from
  either side. [NASA Glenn coefficients](https://ntrs.nasa.gov/citations/20020085330)
- Local Gibbs and Helmholtz equilibrium reproduce closed-form diatomic
  dissociation at fixed pressure and volume. Tests check a free-energy
  minimum against feasible perturbations, chemical potentials, structural
  zeros, conserved trace inventories, and extensive scaling from
  `1e-22` to `1e22`. The solver accepts normalized closure up to `5e-10`.
  A separate seeded numerical stress run executed 3,200 TP and TV solves.
  The largest normalized closure residual was `4.91e-12`.
  [NASA RP-1311, Part I](https://ntrs.nasa.gov/citations/19950013764)
- Fixed-entropy and fixed-energy round trips verify the local temperature
  closure at the 200 K and 6000 K endpoints. Central differences
  with independent state solves verify
  equilibrium heat capacities, compressibility, expansion, sound speed
  and Joule–Thomson response. The Windows NASA CEA 3.3.4 comparison covers
  two dissociating oxygen conditions, each solved at fixed pressure and fixed
  volume. The heat capacities and isentropic exponent agree within `0.2%`.
- Direct fixed-volume closure eliminated the 1,183 pressure iterations in
  the existing UV regression case. The final result with aligned NASA9 fit
  reference constants was within `0.0013 K` of the former temperature.

## Thermally perfect nozzle V&V

- The calorically perfect limit reproduces Mach 2, choked mass flux, and the
  normal-shock jumps. A manufactured linear `cp(T)` case independently
  reproduces the sonic temperature and isentropic outlet state.
- The 3000 K nitrogen reservoir rows at `A/A* = 1.994` and `4.774` reproduce
  the published isentropic and normal-shock values within `0.1%` relative.
  The 400 K air benchmark accounts for the rounded table and newer species
  fits with a `0.5%` relative pressure and shock tolerance.
  [NASA TP-3447, Table 15](https://ntrs.nasa.gov/citations/19950005582)
  [NASA Langley air benchmark, Table 3](https://ntrs.nasa.gov/citations/20040110856)
- The profile and shock acceptance threshold is `2e-9` for normalized
  conservation and applicable back-pressure residuals. Tests cover the
  entropy inequality, weak-shock and near-stagnant limits, unavailable
  temperature branches, and refinement of the interpolated shock coordinate.
- At the internal-shock benchmark in `tests/test_thermal_nozzle.py`, the
  analytic Newton solver required 170 thermodynamic evaluations and 4
  shock-position iterations. The same brackets and tolerances with bisection
  required 5,568 evaluations and 40 shock-position iterations. A centered
  finite difference independently verifies the analytic pressure slope.
  In a local Windows run with Python 3.12, median solve time across ten runs
  after one warm-up was 1.45 ms with Newton and 42.14 ms with bisection. The
  exit temperature differed by `6.9e-11 K` and the shock position by `1.3e-12 m`.

## Reference verification catalog

Run from the repository root after an editable install.

```sh
python -m scripts.vv --json verification/evidence.json --markdown verification/summary.md
```

Use `--require-external` with the configured CEA installation to require live
solver evidence. The offline run permits skips for an unavailable optional
provider. The strict run fails on an external skip or a catalog without external
acceptance cases. Calculation errors and acceptance failures fail both runs.
CI publishes offline reports for each Python version and a strict CEA report.

The strict run on Windows with CEA 3.3.4 evaluated **538 reference rows and
1,533 numeric comparisons**. It recorded 342 accepted rows and 196 observations.
The complete pytest run with CEA and Cantera enabled had 918 passing tests,
951 passing subtests and one unavailable optional Sidera integration test.

| Evidence | Accepted | Observed | Declared scope and result |
|---|---:|---:|---|
| NACA Report 1135 Tables I and II | 66 | 0 | Perfect-gas isentropic and normal-shock ratios at the printed precision. [Report 1135](https://www.nasa.gov/wp-content/uploads/2023/03/equations-tables-charts-compressibleflow-report-1135.pdf) |
| NASA TP-3447 Table 15 | 18 | 0 | Thermally perfect nitrogen at 3000 K stagnation temperature. Maximum relative deviation 0.074%. [NASA TP-3447](https://ntrs.nasa.gov/citations/19950005582) |
| U.S. Standard Atmosphere 1976 Table I | 39 | 0 | Pressure through 84,852 m geopotential height. Using the original gas constant improved the worst deviation from 82.7 to 56.8 ppm. [COESA 1976](https://ntrs.nasa.gov/citations/19770009539) |
| NASA CEA 3.3.4 `thermo.inp` | 64 | 0 | Independent 60-digit evaluation of published NASA9 records for 16 species. [Versioned coefficient data](https://github.com/nasa/cea/blob/v3.3.4/data/thermo.inp) |
| NIST-JANAF ideal-gas tables | 109 | 125 | Accepted heat capacity, entropy and sensible enthalpy for ten gases through 2000 K and water through 1500 K, from 300 K. The characterization data include methane, whose NASA polynomial heat capacity differs by 37.54% at 6000 K. [NIST-JANAF](https://janaf.nist.gov/) [Methane table](https://janaf.nist.gov/tables/C-067.html) |
| NIST laboratory acoustics | 34 | 71 | Low-pressure CO and CO₂ had maximum deviations of 0.321% and 1.430%, respectively. Compressed nitrogen observations reached 60.70% near 100 MPa and quantify the ideal-gas model limitation. [CO and CO₂ measurements](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=830994) [Nitrogen measurements](https://trc.nist.gov/ThermoML/10.1021/acs.jced.6b00720.html) |
| NASA CEA against Cantera 3.2.0 | 12 | 0 | Live TP, TV, HP and UV gas equilibrium with matched candidate species. Maximum differences were 1.85 K, 0.068% pressure and 0.000606 absolute mole fraction. [Cantera thermochemical data](https://github.com/Cantera/cantera/blob/v3.2.0/data/gri30.yaml) |

The JSON report includes a source revision, source SHA-256, exact table or case
locator, fixture and implementation digests, and actual value, reference value,
unit, signed error, acceptance limit and measurement uncertainty for each
applicable metric. For experimental evidence, the reported standard or expanded
uncertainty is recorded in the measured unit. The engineering acceptance limit
is defined separately in the fixture. Observations quantify discrepancies and
carry no acceptance verdict. These practices follow the project-level evidence
and acceptance-criteria approach described in [NASA-STD-7009B](https://standards.nasa.gov/standard/NASA/NASA-STD-7009).

## Release decision

Version `0.9.0` is a feature-complete local preview. It is not labelled
`1.0.0` because the plan requires nine independent CEA reference points across
LOX/LH2, LOX/RP-1, and LOX/CH4. The adapter deliberately requires a
user-supplied CEA installation, so that gate cannot be replaced by self-generated
local-solver values.

