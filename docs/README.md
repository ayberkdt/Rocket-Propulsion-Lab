# Documentation

- [Capabilities](CAPABILITIES.md): what the library can do and how well that is shown, for every capability.
- [Registry of the models](MODEL_REGISTRY.md): equations, ranges, evidence and revision of every model in one
  machine-readable form.
- [Records of results](RESULT_RECORDS.md): what identifies a result and what is known about its error.
- [When two results are equal](NUMERICAL_POLICY.md): the classes of equality for tests, stored results and
  different machines.
- [Acoustic stability of the chamber](ACOUSTIC_STABILITY.md): modes with nozzle admittance, cold propellant
  near the injector, combustion responses and absorbers, their energy budgets, neutral curves and limit
  cycles, compared with combustors that were fired.
- [Injector elements](INJECTOR_ELEMENTS.md): orifice regimes, flashing flow, swirl and impinging elements,
  sprays and the acoustics of liquid passages and gas posts.
- [Steady design chain](DESIGN_CHAIN.md): flows, throat and chamber for a thrust, injector orifices, tanks,
  propellant budget and feed line.
- [Flow and thrust of a nozzle contour](NOZZLE_CONTOUR_FLOW.md): the axisymmetric flow through a contour, its
  efficiency, and the bell angles with the most thrust.
- [Boundary layer along a cooled nozzle](NOZZLE_BOUNDARY_LAYER.md): heat flux, shear and loss of thrust from the
  equations of the layer, compared with a nozzle for heated air and two rocket chambers.
- [Regenerative cooling](REGENERATIVE_COOLING.md): wall and coolant along a chamber, with the heat flux from a formula or
  from the boundary layer.
- [Designs that hold when the model is wrong](OPTIMISATION.md): optimisation whose limits hold in several scenarios, and
  cooling channels for a band of the heat flux.
- [Flame of a coaxial element](COAXIAL_FLAME.md): its length from the entrainment of the fuel, and what measurements say.
- [Pogo](POGO.md): modes of structure, feed lines, pumps, accumulators and chamber together.
- [Nozzles and cooled walls for other programs](EXPORTS.md): STEP solids and tables for a structural model.
- [Balance of an expander engine](ENGINE_BALANCE.md): speed, pressures and bypass flow from the characteristics of pumps,
  turbine and lines, compared with five firings of an RL10A-3-3A.
- [Error of a model in an experiment nobody has made](MODEL_ERRORS.md): from the experiments it was compared with, worked out
  for the critical flow of cryogens and the heat flux of the boundary layer.
- [Critical flow of cryogens](CRYOGENIC_CRITICAL_FLOW.md): choked flow of a liquid that boils late, compared with 289 runs.
- [Mixtures of cryogenic fluids](FLUID_MIXTURES.md): density, boiling and sound speed of natural gas and of blends with nitrogen
  and oxygen.
- [Life of a cooled wall](WALL_LIFE.md): necking, fatigue and creep together, compared with fired cylinders.
- [Hydrogen flames in a fluctuating mixture](TURBULENT_COMBUSTION.md): equilibrium, flamelets and extinction, compared with a
  supersonic flame.
- [When an oscillation is no longer small](NONLINEAR_OSCILLATIONS.md): triggered oscillations, sprays at finite amplitude and
  limit cycles.
- [Screech of coaxial injectors](SCREECH.md): the response of the gas dome, and why no rule for a new injector is offered.
- [Paraffin and HTPB](HYBRID_FUELS.md): their thermochemistry, and how far the published values lie apart.
- [Measurements from public reports, in one form](../data/README.md): the digitised values of all comparisons as open data.
- [Research questions](../research/README.md): six studies whose question and rule were fixed before the calculation,
  with their outcomes.

- [KIT heated-water rig](KIT_WATER_RIG.md), a worked example, covers the drawn geometry, conjugate wall conduction,
  sensor readings and the 185-run experimental comparison.
- [KIT telemetry replay](KIT_WATER_REPLAY.md) defines input files and channel-by-channel error reporting.

- [Variable-property wall transport](WALL_TRANSPORT.md) covers the NIST viscosity catalogue,
  resolved laminar wall layers and turbulent tube heat-transfer verification.

- [Tabulated relative and epoch clocks](TABULATED_TIME_CONTRACT_REVIEW.md):
  exact ownership, explicit snap windows, canonical event dates and actual clock collisions.

- [Free-space and tabulated numerics](FREE_SPACE_TABULATED_NUMERICS_REVIEW.md):
  exact integral ledgers, mass partitions, directed numerical bounds and output-range classification.

- [Burn record and artifact contracts](BURN_RECORD_CONTRACT_REVIEW.md):
  strict raw types, immutable snapshots, reproducible output and complete explicit AST inventory.

- [Native Lunaris impulse numerics](NATIVE_LUNARIS_IMPULSE_REVIEW.md):
  controlled external patch, independent mass-law series and native source binding.

- [Adapter direction and serialized coordinates](ADAPTER_DIRECTION_NUMERICS_REVIEW.md):
  Sidera unit vectors, Lunaris final-vector projection and native boundary checks.

- [Profile exposure and cutoff numerics](PROFILE_BURN_NUMERICS_REVIEW.md):
  earliest command-time inversion, independent moments and protected ledgers.

- [Constant burn target and cutoff numerics](CONSTANT_BURN_NUMERICS_REVIEW.md):
  stable inversion, protected limits and direct tank-consumption ledgers.

- [Tank inventory closure decisions](INVENTORY_CLOSURE_NUMERICS_REVIEW.md):
  exact residual arithmetic, portable decision ratios and tolerance boundaries.

- [Multilinear maps and channel numerics](MULTILINEAR_NUMERICS_REVIEW.md):
  exact cell geometry, independent gradient ledgers and downstream bridge checks.

- [PCHIP and cubic tensor numerics](PCHIP_NUMERICS_REVIEW.md): scale/sign,
  cancellation and mixed-derivative attacks with independent Bezier references.

- [Throttle flow and inventory numerics](THROTTLE_FLOW_NUMERICS_REVIEW.md):
  independent flow-path/closure checks and recognized numerical-policy integrity.

- [Diagnostic evidence review](DIAGNOSTIC_EVIDENCE_REVIEW.md): reproduced
  interpreter diagnostic failure, unchanged hard deadlines and failing current reports.

- [Interval validation review](INTERVAL_VALIDATION_REVIEW.md): outward error
  enclosures, exact-corner soundness checks and explicit numerical/physical scope.

- [Decision numerics review](DECISION_NUMERICS_REVIEW.md): exact affine ties,
  summed contributions, scenario input preservation and unassessed ranking uncertainty.

- [HTTP capability probe](HTTP_CAPABILITY_PROBE.md): nonblocking optional
  inspection, explicit unknown states and concurrency/failure checks.

- [Storage numerics review](STORAGE_NUMERICS_REVIEW.md): intermediate scaling
  defects, positive-output representation limits and independent inventory roots.

- [Phase energy review](POWER_LEDGER_REVIEW.md): duty-boundary cancellation,
  summed-energy underflow and exact rational phase accounting.

- [Mission mass closure review](MASS_CLOSURE_REVIEW.md): feasibility-boundary
  defects, precision-controlled closure and independent forward root checks.

- [Feed physics review](FEED_PHYSICS_REVIEW.md): regulator/thermal/line defects,
  independent conservation oracles and source-bound verification records.

- [Motor and feed-system assurance review](PROPULSION_ASSURANCE.md): actual defects,
  adversarial verification, independent-data research and unclosed hardware TRL5 gates.

- `SASS_PROJECT_PREPARATION.md` records verified UZM 508E course identity,
  inferred propulsion project branches, field-level references, preliminary
  sizing/trade tools, strict JSON/HTML workflow and the no-extrapolation policy.

- [Sentinel-1C and Sentinel-2C mission study](missions/sentinel/README.md) (Turkish):
  propulsion-focused A–D checklist review with source-level verification status.

- `ARCHITECTURE.md` explains dependency direction and extension points.
- `ROADMAP.md` records the staged engineering scope.
- `DEVELOPMENT_PLAN.md` records the phases from version 0.3 to 1.0 with their acceptance criteria.
- `REFERENCES.md` records primary equation and screening-data sources.
- `GAP_ANALYSIS.md` lists what is missing, the limits of the models and the next steps.
- `USER_GUIDE.md` describes the end-to-end browser workflow and fidelity labels.
- `API.md` documents the JSON envelope and Python/PowerShell examples.
- `TOLERANCES.md` centralizes numerical acceptance thresholds.
- `VALIDATION_REPORT.md` records bounded software evidence and open external validation gates.
- `RELEASE_NOTES.md` summarizes packaged engineering-preview changes.
- `HOT_FIRE_CALIBRATION.md` documents scalar and paired test-data calibration.
- `MODEL_DISCREPANCY_TRANSFER.md` separates model-form and
  qualification-to-flight epistemic effects from hot-fire variability.
- `PROPAGATOR_PROPULSION_BRIDGE.md` defines the event-safe force, total/tank
  mass derivative, estimator-driver, and analytic-Jacobian boundary for Sidera.
- `OPERATING_CONDITION_SURFACES.md` documents bounded multidimensional
  supply-pressure/ambient/throttle/power performance maps and their gradients.
- `REGULATED_FEED_DYNAMICS.md` defines the pressurant bottle, dynamic
  regulator, thermal ullage, line-loss ODE and implicit feed/engine closure.
- `ASTRODYNAMICS_INTEGRATION.md` is the entry point for propagator, orbit-
  determination and trajectory-optimization developers: module map, state
  layout, event protocol and partials.
- `EXECUTION_ERRORS.md` defines driver priors (including the hot-fire
  calibration mapping), the Gates execution-error model and Gauss-Markov
  thrust process noise.
- `VEHICLE_GEOMETRY.md` defines thruster force/torque geometry and
  propellant-dependent centre of mass and inertia with analytic derivatives.
- `TRAJECTORY_OPTIMIZATION.md` covers the throttle-commanded engine, smooth
  monotone throttle curves, impulsive equivalents of finite burns and the
  verified variational-equation recipe with saltation at burn events.
- `LUNARIS_INTEGRATION.md` connects timelines to the Lunaris lunar-orbit
  propagator: exact-mass impulsive equivalents, finite burns inside Lunaris,
  bias-shifted segmentation, exact dry-mass cuts and the end-to-end
  verification.
- `ADVERSARIAL_TESTING.md` explains the attack suites, their independent
  oracles, the mutation checks and the defects they found.
- `PULSE_MODE.md` defines pulse-mode thrusters: measured impulse bits, the
  minimum impulse bit, fewest-pulse plans with reported quantization and
  pulse-train artifacts.
- `PROPULSION_TIMELINE.md` defines multi-burn schedules, jettison events,
  concurrent-burn summation and verified timeline documents.
- `ELECTRIC_PROPULSION.md` defines the power-limited electric thruster model:
  hash-verified throttle tables, throttle paths with hysteresis, the
  fixed-efficiency law, power-switching roots and power/direction partials.
- `DYNAMIC_FEED_LINE.md` defines the propagated liquid-flow/manifold-pressure
  states, conservation law, cutoff roots and composed Jacobians used to add a
  calibrated first feed-line mode to an orbit propagator.
- `STREAM_RESOLVED_PERFORMANCE.md` defines bounded engine maps with independent
  force and named propellant-stream response and gradients.
- `BIPROPELLANT_DYNAMIC_FEED.md` defines the dual-tank, dual-line O/F and
  component-depletion coupling intended for a future native Sidera wrapper.

Implementation docstrings also describe the equations. That proximity does not
automatically guarantee agreement between the implementation and documentation.

`DIRECT_INVENTORY_HELPERS_REVIEW.md` covers direct constant-flow tank helpers,
their safe binary64 duration horizon, exact reserve decisions and attack scope.

