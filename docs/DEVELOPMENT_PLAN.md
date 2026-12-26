# Development plan

This plan gave the order, the dependencies and the acceptance criteria for the way from version `0.3.0`
to a verifiable `1.0.0`. The phases below are done except for the last step of phase 7. What is missing
today is listed in [`GAP_ANALYSIS.md`](GAP_ANALYSIS.md), the state of each capability in
[`CAPABILITIES.md`](CAPABILITIES.md) and the architecture rules in [`ARCHITECTURE.md`](ARCHITECTURE.md).

## 1. Aim and scope

`1.0.0` shall carry the following chain for the preliminary sizing of a rocket propulsion system in one
workspace file:

```text
Fluid or mixture
        ↓
Thermochemical state of the chamber
        ↓
Throat and off-design nozzle flow
        ↓
Nozzle geometry and losses
        ↓
Injector element and chamber acoustics
        ↓
Thrust, Isp, mass flow and comparison of missions
        ↓
Charts, tables, uncertainty and export
```

The library serves preliminary design and teaching. Three-dimensional flow simulation, structural finite
elements and flight certification are outside `1.0.0`. This limit is stated so that "complete" has a meaning.

Injector design and combustion instability were outside the first plan and came in with phase 6b in
December 2026. The scope is the flow and the dynamics of a single injector element and the linear
stability of the chamber. A model that predicts the response of a coaxial flame and chambers with baffles are
still outside. An instability that only a large disturbance starts can be followed since phase 6e, but only with a
given gain of the growth rate over the amplitude.

## 2. Principles

1. The solvers with constant `gamma` stay. Models of higher fidelity do not replace them silently; the
   user chooses them.
2. Physics code consists of pure Python functions with immutable `dataclass` results. The API and the
   browser contain no equations.
3. Every result carries model name, assumptions, units, warnings and data source.
4. The models work in SI units. Conversions for display happen at input and output.
5. A physical feature is finished only with a reference test, a limit test, a test of the inverse relation
   and at least one test through the API.
6. Heavy thermochemistry packages stay optional. The ideal-gas core works without installation.
7. Workspace files have a version, and old files are migrated.

## 3. Priorities

| Priority | Work package | Why it comes first |
|---|---|---|
| P0 | Numerical and data contract | All later models use the same units, errors and results. |
| P0 | Temperature-dependent species and mixtures | Constant `cp` and `gamma` limit the accuracy at chamber temperature. |
| P0 | Equilibrium chemistry and CEA comparison | Needed for realistic `Tc`, molar mass, `gamma`, `c*` and Isp. |
| P0 | Off-design nozzle regimes | Sea-level behaviour and internal shocks were the largest gap of the nozzle model. |
| P1 | MOC and Rao geometry | Turns a drawn contour into a computed one. |
| P1 | Losses, heat transfer and two phases | Brings ideal performance closer to an engine. |
| P1 | Workspaces and uncertainty | Makes engineering decisions repeatable and comparable. |
| P2 | Engine cycle and mission optimisation | Meaningful once chamber and nozzle are sound. |

## 4. Phases

Efforts are estimates in working days of one developer, not commitments. A phase starts after the previous
one has met its acceptance criteria.

### Phase 0, `0.3.1`: foundation (4–6 days)

**State:** done. Shared contracts for units, metadata and errors, convergence evidence, source-labelled
reference cases and a CI matrix.

**Deliverables**

- `core.units`: name of the quantity, SI conversion and display precision.
- Shared types `ModelMetadata`, `WarningMessage` and `ValidityRange`.
- JSON error contract: code, field, message for the user and technical detail.
- Convergence report, iteration limit and explicit error types in the solvers.
- `tests/reference_data/`, which separates reference values from code.
- CI gate: unit and API tests, Ruff and a trial installation.

**Acceptance criteria**

- All existing calculations give the same results within tolerance.
- Every API answer carries model, assumptions and units.
- Range errors give HTTP 400, convergence errors HTTP 422.
- Tests and installation pass in clean environments of every supported Python version.

### Phase 1, `0.4.0`: variable-property thermodynamics (8–12 days)

**State:** done. Species with NASA Glenn data, frozen ideal mixtures, inverse solvers for enthalpy and
entropy, API and three charts against constant properties.

**Deliverables**

- `thermochemistry/species.py`: identity, molar mass and temperature range of a species.
- `thermochemistry/nasa_polynomials.py`: `cp(T)`, `h(T)` and `s(T)` from NASA polynomials with nine
  coefficients.
- First data set: H2, O2, H2O, OH, H, O, N2, CO, CO2, CH4 and basic hydrocarbon species, each with source and
  range.
- `Mixture`: mole and mass fractions, molar mass, `R`, `cp`, `cv`, `gamma`, enthalpy and entropy.
- Robust inverse solvers for temperature from enthalpy and entropy.
- A browser view that compares a calorically and a thermally perfect gas, with charts of `cp(T)`, `h(T)` and
  `gamma(T)`.

**Acceptance criteria**

- Pure species reproduce published NASA values at selected temperatures within a declared tolerance.
- Sum of fractions, negative fractions and temperatures outside the range give an error or a warning. There is
  no silent extrapolation.
- `h -> T -> h` and `s -> T -> s` hold over all data ranges.
- The earlier API with constant properties stays compatible.

### Phase 2, `0.5.0`: combustion equilibrium and CEA (12–18 days)

**State:** done; the external CEA gate closed on 2026-10-25. The NASA package CEA 3.3.4 (Apache-2.0) is an
optional provider (`pip install ".[cea]"`). Nine points (LOX/LH2, LOX/CH4, LOX/RP-1 × three O/F; 6.895 MPa;
Aₑ/A* = 40) were computed with CEA and stored with version and database digest. The local solver agrees within
2×10⁻⁵ against a tolerance of 1 % declared before, also at 0.5 and 25 MPa for four pairs. It takes liquid
reactants with their enthalpy at storage and carries 36 product species, NTO/MMH included.

**Deliverables**

- `thermochemistry/equilibrium.py`: provider interface for the minimisation of the Gibbs energy with element
  balance.
- First an adapter to NASA CEA by file and subprocess, then an experimental local solver behind the same
  interface.
- Equilibrium at constant pressure and enthalpy, constant internal energy and volume, and given `T` and `p`.
- Comparison of frozen and shifting expansion.
- O/F sweep: flame temperature, `c*`, molar mass, `gamma`, thrust coefficient and vacuum Isp.
- Parser, cache and provenance for CEA files.

**Acceptance criteria**

- Chamber temperature, `c*` and Isp agree with CEA within tolerances declared before, at nine or more points for
  LOX/LH2, LOX/RP-1 and LOX/CH4.
- Residuals of element and mass balance are reported and stay below tolerance.
- Without CEA the ideal core works, and the user is told what can be installed.
- The adapter returns versioned Python objects and no raw text.

### Phase 3, `0.6.0`: off-design compressible nozzle flow (10–15 days)

**State:** done. Regime limits, internal normal shock, altitude sweep, Summerfield screen, residuals, API and
charts. `thermochemistry.chemistry_nozzle` connects equilibrium to the regime solver: an equivalent perfect gas,
calibrated on the shifting solution at the design area ratio, repeats mass flow and design exit pressure within
10⁻⁹; the remaining difference in vacuum Isp (0.4 to 1.3 %) is reported.

**Deliverables**

- Regimes by back pressure: unchoked, just choked, normal shock inside, shock at the exit, overexpanded, design
  point and underexpanded.
- Position of the internal shock and the subsonic exit behind it for a given back pressure.
- Altitude sweep with charts of thrust, Isp and pressure ratio.
- Empirical warning for the start of separation, with name and range of the correlation.
- One nozzle interface for variable properties and for frozen or shifting expansion.
- A chart with shock, separation warning and regime on the contour.

**Acceptance criteria**

- Regime limits are continuous at the analytical limits, and each regime has a reference test.
- Mass flow is conserved across the internal shock; loss of total pressure and exit pressure come with residuals.
- The order of the regimes holds while the back pressure falls (property-based test).
- The browser says that separation is estimated and not computed.

### Phase 4, `0.7.0`: computed nozzle geometry (12–18 days)

**State:** done. Rao/TOP and a method-of-characteristics contour with planar compatibility and an area mapping
join the conical and the `preliminary` Hermite contours. Refinement, boundary residuals, comparison, a chart of the
characteristic net and export to CSV, SVG, DXF and STL are tested.

**Deliverables**

- `geometry/moc.py`: characteristic net, planar and with an axisymmetric correction.
- Minimum-length nozzle, checks for crossing characteristics and a convergence report.
- Parabolic bell after Rao, with throat and exit angle and length in percent.
- The earlier Hermite bell renamed `preliminary`.
- Comparison of the contours by length, surface, estimated divergence loss and exit uniformity.
- Export to CSV and SVG, then DXF, then STL.

**Acceptance criteria**

- Residuals of tangency at the wall and symmetry on the axis are reported.
- Exit Mach number and length converge under refinement.
- Throat and exit area survive export and import of DXF and STL.
- All contour types return the same `NozzleContour`.

### Phase 5, `0.8.0`: losses and heat loads (15–25 days)

**State:** done within the limits of preliminary design. Loss budget with switches, uncertainty band, Bartz wall
profile, single-phase regenerative channel and a band for condensed phases are in the API and the browser. Missing
coolant data are not assumed.

**Deliverables**

- Budget of discharge, divergence, boundary layer and combustion efficiency.
- Gas-side heat flux after Bartz, with a visible choice of correlation and properties.
- Adiabatic wall temperature, heat flux and total heat load along the wall.
- A separate experimental module for the energy balance and pressure loss of a cooling channel.
- For condensed phases first a warning and a band, and a two-phase provider as validation data appear.
- Ideal performance, performance with losses and the uncertainty band side by side.

**Acceptance criteria**

- Every loss can be switched, and the total difference is traceable to its terms.
- Correlations carry source, units, validity range and a warning outside it.
- Residuals confirm the energy balance and the loss budget.
- A thermal calculation does not go on with assumed data for a material or a coolant.

### Phase 6, `0.9.0`: workspace and system analysis (12–20 days)

**State:** done. Versioned workspace with migration from version 1, comparison of cases, seeded Latin hypercube and
Monte Carlo sampling, ranking of sensitivities, constrained staging, three cycle energy balances and a report in
JSON, CSV, SVG and HTML.

**Deliverables**

- Versioned `.rplab.json` file: save, open, duplicate and migrate.
- Several cases in one chart and a table of differences.
- Parameter sweeps, uncertainty propagation and ranking of sensitivities.
- Delta-v of several stages, structural ratio, payload ratio and staging optimisation.
- Component energy balance of pressure-fed, gas-generator and staged-combustion cycles. Pump and turbine maps
  follow in a later minor version.
- Report as CSV, JSON and SVG and a printable HTML summary with all inputs and assumptions.

**Acceptance criteria**

- A saved case gives the same numbers when it is opened in the same version.
- An uncertainty analysis with a fixed seed can be repeated and states its sampling.
- The optimiser does not return a point that violates a constraint, and it reports convergence and active constraints.
- The exported report holds model versions, data sources and all warnings.

### Phase 6b, `0.10.0`: injector, chamber acoustics and one chain

**State:** done (2026-12-23). The packages `injection` and `acoustics`, the chain from a thrust to a stability verdict
and the comparison with two fired combustors. The nozzle efficiency comes from the axisymmetric flow and no longer from
the formula for a cone.

**Deliverables**

- Injector elements: plain orifice, flashing liquid, swirl and impinging element, spray, liquid passage and a post that
  carries hot gas.
- Chamber modes: nozzle admittance, mean flow, cold propellant near the injector, wall absorbers; frequency, growth rate
  and energy budget.
- Combustion response: sensitive time lag, injection coupling, evaporating drops and a table of a transfer function from
  a simulation or a test.
- Contour flow and the bell angles with the most thrust.
- The chain thrust → injector → acoustics in the browser; values move between the modules.

**Acceptance criteria and result**

| Criterion | Result |
|---|---|
| Cone efficiency within 0.3 % of the known formula, bell better than cone | cone 98.32 % (formula 98.30 %), 80 % bell 99.19 % |
| A flat profile gives the earlier results | relative difference 4·10⁻¹⁴ over 371 modes |
| 1T frequency of the DLR chamber within 5 % with a profile chosen without the measurement | met for a flame of half the chamber length, at most 3.2 % at three load points; not met for every length: −4 to +8 % for 0.3 to 0.7 chamber lengths |
| Table of measured and computed values, misses included | [`ACOUSTIC_STABILITY.md`](ACOUSTIC_STABILITY.md#combustors-that-were-fired) |
| Published evaporation response | largest response 0.415 (report: 0.42) |
| n–τ response as a table gives the modes of the formula | growth rate within 1 1/s |
| No value is typed twice in the chain | browser test `scripts/verify_web_ux.mjs` |

Misses: the assumed cold layer is too strong near the injector, and the frequency ratios of the higher tangential modes
are 2 to 6 % low. For the 101.6 mm post of the Purdue chamber the computed growth rate is about half the measured one.

### Phase 6c, `0.11.0`: results that can be checked

**State:** done (2026-12-25), except for what needs data, a text or a person from outside (below). No physical model was added. The
packages correct outputs, state errors, and let others repeat and question a result.

| Package | Result |
|---|---|
| A1 Outputs that could mislead | exit Mach number at several radii, neutral curves without a refusal, enthalpy of the injected propellants, labels of errors: [release notes](RELEASE_NOTES.md) |
| A2 Evidence that cannot go stale | numbers about evidence are generated from stored results and checked: `scripts/evidence.py` |
| A3 Platforms and equality of numbers | four classes of equality: [NUMERICAL_POLICY.md](NUMERICAL_POLICY.md). Windows and macOS run in the pipeline only |
| A4 Results that identify themselves | a record with every answer, from the model registry and one central function in place of a decorator: [RESULT_RECORDS.md](RESULT_RECORDS.md) |
| A5 Nozzle heat transfer | 44 tests with stated uncertainty: [report](../validation/jpl_nozzle/REPORT.md) |
| A6 Absorbers without a flame | a ring of tubes and a liner: [ring](../validation/cold_absorber/REPORT.md), [liner](../validation/ct57/REPORT.md) |
| B1 Certified mode counts | lists of modes and smallest interaction indices, without absorbers and with the nozzle in its discrete form: [ACOUSTIC_STABILITY.md](ACOUSTIC_STABILITY.md#proving-the-list) |
| B2 Numerical error of grid-based results | six kinds of results: [NUMERICAL_ERRORS.md](NUMERICAL_ERRORS.md) |
| B3 Uncertainty record and honest intervals | [UNCERTAINTY_OF_RESULTS.md](UNCERTAINTY_OF_RESULTS.md), [HOT_FIRE_CALIBRATION.md](HOT_FIRE_CALIBRATION.md) |
| B4 Protocol for calibration and prediction | rules before the calculation. Six earlier comparisons follow it, but their outcome was known: [validation](../validation/README.md) |
| B5 Derivatives and dependent inputs | derivatives of cooling agree with differences within 1.5e-6 in place of the planned 1e-6; those of the chamber gas come from NASA CEA; dependent inputs through the package Uncertis. The comparison with the CVRC uses the derivatives, no study of phase D does |
| B6 One numerical kernel | `core.linalg`; three special solvers stay next to their equations, and one import goes against the order of the packages: [ARCHITECTURE.md](ARCHITECTURE.md) |
| B7 Independent solver for chamber modes | two errors of the library found and corrected: [report](../verification/euler_modes/REPORT.md) |
| C1 Model registry | 106 models: [MODEL_REGISTRY.md](MODEL_REGISTRY.md) |
| C2 Computation graph | one declared chain for browser and Python, and a command that repeats a result: [DESIGN_CHAIN.md](DESIGN_CHAIN.md) |
| C3 Knowledge that can be queried | 37 claims with the tests that show them: [TRACEABILITY.md](TRACEABILITY.md) |
| C4 Performance | counted work in the pipeline, three accelerations with the same numbers: [benchmarks](../benchmarks/README.md). With its example every calculator takes less than the planned 4 s; the cooling march takes about 0.7 s in place of 0.6 s |
| C5 Releases that can be cited | check, build and verification are ready: `scripts/release.py`. There is no tag yet |
| C6 Code of one rig | moved to `rocket_propulsion.examples.kit_water` |
| D1 to D5 Research studies | two hypotheses refuted, one closure dropped, one hypothesis supported, one pilot: [research](../research/README.md) |

**Open, and what it needs**

- The first run of the pipeline on Windows and macOS, then the first tag and upload, by the owner.
- Line widths of the modes 1T to 4T at one load point of the BKD, and the scatter of repeated firings of the CVRC, from the two laboratories.
- Data that could not be opened: a single tube on a cold chamber, repeated measurements of a flame response, the error statement of NASA TN D-3532, the original report
  behind the evaporation response, and firing series with absorbers and stated uncertainty.
- Measurements for what has none: burnout of ethanol from another laboratory, the discharge of plain orifices with cavitation, the dynamic response of a swirl
  element, a blowdown in cold flow, a firing with transpiration or film cooling and stated uncertainty.
- A second person: a check of the transcribed tables of the nozzle tests, a review of the independent solver and of the certificates, and a second reader for the
  main study on the ageing of documentation.
- Reading of the sources that [REFERENCES.md](REFERENCES.md) marks as not read or not recorded, and of the closest earlier work to each study
  ([list](../research/README.md#before-a-publication)), before a publication.

### Phase 6d, `0.12.0`: heat flux, flame, Pogo and designs that survive an error

**State:** done (2026-12-26). The rules of every comparison were committed before its calculation. Where they were not met, the table says so.

| Package | Result |
|---|---|
| Boundary layer along a nozzle, with heat flux and loss of thrust | heated air: criteria met. First rocket chamber: one of two met. Second rocket chamber: not met. The default closure was chosen afterwards and waits for a blind test: [NOZZLE_BOUNDARY_LAYER.md](NOZZLE_BOUNDARY_LAYER.md) |
| Wall and coolant under this layer | one calculation, with the formula of Bartz as the alternative: [REGENERATIVE_COOLING.md](REGENERATIVE_COOLING.md#heat-flux-of-the-gas-formula-layer-and-their-error) |
| Length of a coaxial flame | hydrogen: two of three flames within 8 %. Natural gas: criteria not met: [COAXIAL_FLAME.md](COAXIAL_FLAME.md) |
| Its answer to a sound wave | refuted by measured phases, not in the library: [study R-6](../research/r6_coaxial_response/REPORT.md) |
| Pogo | worked example of NASA and eigenvalues of a second method; no flight: [POGO.md](POGO.md) |
| Optimisation whose limits hold in several scenarios, cooling channels first | published problems within 2e-6: [OPTIMISATION.md](OPTIMISATION.md) |
| Nozzles and cooled walls for other programs | STEP and tables, no CAD tool of our own: [EXPORTS.md](EXPORTS.md) |
| Paraffin and HTPB | thermochemistry only: [HYBRID_FUELS.md](HYBRID_FUELS.md) |
| Digitised measurements as open data | one form with units, sources and errors: [data](../data/README.md) |

The equilibrium solver was left alone. It agrees with NASA CEA within 2e-5, and the models that use its gas are off by some to some tens of per cent.

### Phase 6e, `0.13.0`: seven open questions, and faster solvers

**State:** done (2026-12-26). Each question was asked to measurements that can be read freely, with the limits committed before the calculation. **Most limits were missed.** What remains open is research, not software.

| Question | Result |
|---|---|
| How wrong is a model in an experiment that nobody has made? | answered for the critical flow of cryogens, where each fluid was predicted from the others: 212 of 218 values inside ranges for 90 %. For heat flux only stated: three experiments do not allow a test. [MODEL_ERRORS.md](MODEL_ERRORS.md) |
| Real fluids that are blends, or boil on the way | densities of natural gas: limit met. Critical flow: met for two of four fluids. [FLUID_MIXTURES.md](FLUID_MIXTURES.md), [CRYOGENIC_CRITICAL_FLOW.md](CRYOGENIC_CRITICAL_FLOW.md) |
| Life of a cooled wall by strain, thinning, creep and fatigue together | missed: 7 of 16 cylinders within a factor of three. [WALL_LIFE.md](WALL_LIFE.md) |
| Oscillations that are no longer small | methods checked. Limit cycles of a combustor missed. No pulse test was compared. [NONLINEAR_OSCILLATIONS.md](NONLINEAR_OSCILLATIONS.md) |
| When does an injector screech that was never fired? | no rule carries over from one injector series to the next, neither three published ones nor one of our own. None is offered. [SCREECH.md](SCREECH.md) |
| Flames in a fluctuating mixture, with finite reaction rates | missed in a supersonic hydrogen flame. [TURBULENT_COMBUSTION.md](TURBULENT_COMBUSTION.md) |
| A whole engine from its parts | seven of ten quantities at five firings, so missed; the measurements point to the pressure loss of the cooling tubes. [ENGINE_BALANCE.md](ENGINE_BALANCE.md) |

Eight blocks came from two packages of the same author, Uncertis and YKN, each with its origin and a test against it ([record](../verification/borrowed_blocks.json)). Solvers were measured and rebuilt
where the time went ([benchmarks](../benchmarks/README.md)).

### Phase 7, `1.0.0`: verification and a stable release (8–12 days)

**State:** the local gates and the CEA gate with nine points are closed. Tolerance matrix, user and API guide, example
workspace, keyboard, print and small-screen styles, a Windows packaging script and the CI matrix exist. One gate is left
for the `1.0.0` tag: an installation test on a machine where nothing else is installed.

**Deliverables**

- Reference cases: ideal gas, CEA comparison, off-design nozzle, MOC contour and performance with losses.
- Matrix of numerical tolerances and a verification report by model.
- API schema, Python examples and user guide.
- Check of accessibility, keyboard use, small screens and printing.
- Windows packaging, example workspaces and release notes.

**Acceptance criteria**

- Every P0 and P1 capability has a source and a tolerance in the table of capabilities.
- Reference or limit tests cover the branches of the critical physics modules.
- Installation, first calculation, saving and opening a file, and export pass on a clean machine.
- Browser and guides state the known limits in the same words.

### Burn analysis and Sidera

The burn layer is done: Python, API, command line and browser, propellant inventory, total impulse, variable profiles,
engine clusters and propulsion providers that depend on the state. The library does not contain orbital mechanics. Sidera
is an optional adapter, and the burn core works without it. Ownership, data models, equations, numerical methods, the
compatibility matrix, phases and acceptance gates are in
[`SIDERA_BURN_INTEGRATION_PLAN.md`](SIDERA_BURN_INTEGRATION_PLAN.md).

## 5. Architecture

```text
src/rocket_propulsion/
├── acoustics/           chamber modes, nozzle admittance, combustion response, absorbers
├── aerodynamics/        sections, wings, bodies, launch vehicles and entry
├── api/                 HTTP contract and schema conversion
├── compressible/        one-dimensional flow, shocks, ducts and nozzle regimes
├── core/                units, metadata, warnings and numerical solvers
├── design/              from thrust to chamber, injector orifices, tanks and feed line
├── flow_benchmarks/     reference flows for external solvers
├── geometry/            cone, preliminary bell, Rao, MOC, contour flow and export
├── heat_transfer/       conduction, convection, radiation and cooling
├── injection/           injector elements, sprays and passage acoustics
├── integrations/        optional adapters to other programs
├── propulsion/          thrust, burns, feed systems and engine cycles
├── studies/             cases, sweeps, uncertainty and optimisation
├── thermochemistry/     species data, mixtures, equilibrium and CEA adapter
├── thermodynamics/      processes, energy balances and real fluids
└── web/                 presentation, input checks and charts
```

Dependencies go one way: `web -> api -> domain -> core`. `thermochemistry` offers a provider protocol; `compressible` and
`propulsion` do not import a particular CEA installation. Python produces sampled series and metadata for the charts, and
JavaScript only draws and handles input.

## 6. Tests

Every work package supplies five kinds of evidence:

| Evidence | Purpose | Example |
|---|---|---|
| Equation test | one relation is right | `cp(T)` of a NASA polynomial |
| Limit test | physical limits | `M -> 1`, `p_b -> p_e` |
| Inverse or property test | consistency over a wide range | `A/A* -> M -> A/A*` |
| Reference case | agreement with an external program or data | CEA case for LOX/LH2 |
| End-to-end test | browser, API and model together | open, compute and export a workspace |

Tolerances stand in the data file with source and reason, not in the test. Random tests have a fixed seed, so that a failure
can be repeated. [`NUMERICAL_POLICY.md`](NUMERICAL_POLICY.md) says when two results count as equal.

## 7. Data and sources

- Coefficients of species are kept in machine-readable files with licence, publication, version and temperature range.
- A CEA comparison stores input, raw output, parsed result and the CEA version.
- A propellant pair carries a name, a default O/F range, phase, pressure range and source. Since 2026-10-25 the pairs hold the
  storage state of the reactants, the range of 0.5 to 25 MPa that was checked against CEA, and the source.
- A data source is changed only together with an automatic comparison of the reference results.
- A workspace stores the identity and version of a data set and not the table itself.

## 8. Browser and charts

1. **Inputs:** fluid, chamber, nozzle, ambient and model.
2. **Summary:** thrust, Isp, `c*`, mass flow, regime and critical warnings.
3. **Detail:** thermochemistry, station table, loss budget and convergence.
4. **Charts:** shared zoom, cursor values, series on and off, units, download as SVG and CSV.
5. **Comparison:** selected cases on the same axes and in a table of differences.

Every chart names its axes and units. Model, warnings and validity range stand next to it. A change of regime is marked by a
label, not only by colour.

## 9. First three sprints (done)

1. **Contract and infrastructure:** result metadata and warnings, unit conversion, API error schema, CI and reference data.
   Result: `0.3.1`.
2. **Pure species:** NASA polynomials, first data set, `cp`, `h`, `s` and `gamma` curves, range warnings and inverse solvers.
   Result: pure gases with variable properties from model to chart.
3. **Mixtures and nozzle:** `Mixture`, adiabatic processes, choice of constant or variable properties in the nozzle solver and
   a comparison view. Result: `0.4.0`.

## 10. Decisions and risks

| Decision or risk | Gate | Approach |
|---|---|---|
| Distribution and licence of CEA | before phase 2 | The user installs the program; the repository holds an adapter. |
| Scope of the local equilibrium solver | after the CEA adapter is checked | First the provider contract; the local solver is labelled experimental. |
| Source and version of species data | before data enter phase 1 | Finish the provenance schema first. |
| Choice of the separation correlation | before the warning of phase 3 | Keep several correlations as providers and show their ranges. |
| Accuracy of the axisymmetric MOC correction | before DXF and STL | CAD export is not stable without grid convergence and a published contour. |
| Drift of the scope towards CFD | review of each phase | Keep the `1.0` limit and send higher fidelity to external solvers. |

## 11. When something is finished

A work item is finished when code, guide and browser are updated together; all new inputs are validated; source and limits of
the model are shown; unit, reference, limit and API tests pass; and earlier workspaces and API calls work or have a documented
migration.

`1.0.0` is finished when every P0 and P1 capability can be traced to an external reference, a tolerance and a known limit, and
not when all features exist.
