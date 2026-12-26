# JSON API guide

All calculations use `POST /api/v1/...` with a JSON object. There are
<!-- evidence:routes -->105<!-- /evidence --> routes. Success returns:

```json
{
  "data": {"mach": 2.0},
  "meta": {
    "model": "perfect-gas isentropic relations",
    "version": "1",
    "assumptions": ["calorically perfect gas"],
    "units": {"mach": "1"}
  },
  "record": {"record_key": "5c1f…", "model": {"id": "isentropic", "revision": 1}}
}
```

`meta.version` is the revision of the model. The [record](RESULT_RECORDS.md) identifies the calculation, and
[the registry](MODEL_REGISTRY.md) describes every model. An input outside an enforced range of its model is refused with the code
`outside_declared_range`; the message names the limit and its basis. A name the model does not know is ignored and gives the
warning `unknown_input` in the record.

Two things are the same on many routes:

- `thermodynamic_data` is `nasa-glenn` (default) or `nasa-tm-4513` on every route that computes burned gas. The second value
  repeats the calculation with the species data that NASA published in 1993 ([uncertainty of the results](UNCERTAINTY_OF_RESULTS.md)).
- Results that come from a grid carry their [numerical error](NUMERICAL_ERRORS.md), as a field of its own or in `numerical_error`.

Failures use a stable `error` object. Input/domain errors are HTTP 400,
optional feature errors HTTP 501, and convergence failures HTTP 422.

For registered paths, supplied declared top-level scalar numbers are checked
before the adapter executes, including controls unused by the selected model.
Malformed numbers produce an input error naming the field. This can change
error ordering relative to missing fields or invalid selectors. Numeric form
strings remain supported; optional null/empty handling and physical range
checks belong to the adapter. Exact-integer uncertainty controls retain large
integer values without float conversion, within a 4300-decimal-digit API budget
(or a lower configured host integer/string limit). Over-budget values fail
before expansion with `integer_budget_exceeded` and the offending field.
See [API_INTEGER_RESOURCE_REVIEW.md](API_INTEGER_RESOURCE_REVIEW.md).
Nested schemas and nonnumeric fields
retain their own validators. See [API_NUMERIC_ADMISSION_REVIEW.md](API_NUMERIC_ADMISSION_REVIEW.md).

## Examples

```powershell
$body = @{ input_kind = "mach"; value = 2; gamma = 1.4 } | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:8765/api/v1/isentropic `
  -Method Post -ContentType application/json -Body $body
```

```python
from rocket_propulsion.api.routes import dispatch_calculation

result = dispatch_calculation(
    "/api/v1/nozzle-off-design",
    {
        "chamber_pressure_pa": 5_000_000,
        "chamber_temperature_k": 3500,
        "throat_area_m2": 0.01,
        "area_ratio": 25,
        "ambient_pressure_pa": 101_325,
    },
)
print(result["regime"], result["thrust_n"])
```

The authoritative endpoint inventory and per-route metadata live in
`rocket_propulsion.api.routes.ROUTES` and `ROUTE_METADATA`. Nested arrays are
accepted directly in JSON; form-friendly staging and uncertainty aliases are
also supported by the browser interface.

## Ideal rocket equation and steady thrust

`/api/v1/rocket-equation` and `/api/v1/thrust` use model metadata version 2.0.
Rocket results add `solve_mode`, `performance_input` and `numerical_policy`;
thrust results add `burn_time_s` and `numerical_policy`. These retain the source
quantities needed to reproduce each output. In inverse solves rounded final and
initial masses can coincide while positive propellant consumption remains.
Preserve the original mode/input tags when reconstructing a record. An impulse
record also requires its duration. Named DomainError denotes an invalid input or
unrepresentable mandatory output; ConvergenceError denotes unresolved rounding,
not proof of unrepresentability. See `PERFORMANCE_ARITHMETIC_REVIEW.md`.

## Engine-cycle component sizing

`POST /api/v1/engine-cycle` has model metadata version 2.0. Its default
`pump_feed_policy=shared-pump` includes generator flow in GG pump duty and solves
the feedback balance jointly. `external-gg-feed` applies only to GG and explicitly
excludes its separate supply energy. Staged turbine flow returns to the chamber.
Turbine input temperature and pressure ratio use total quantities; the ratio is
inlet/outlet. Pumped modes require their component inputs; pressure-fed sizing
can omit them and reports whether inlet pressure meets the declared requirement.

Results add retained `inputs`, `pump_mass_flow_kg_s`, `energy_balance_scope`,
`numerical_policy`, `inlet_pressure_margin_pa`, its representability flag and
nullable `pressure_fed_supply_sufficient`. An unrepresentable optional margin is
null, while the exact sign still decides supply sufficiency. Warnings and scope
must be retained: algebraic zero residual does not validate integrated hardware
or hot-gas pressure closure. See `CYCLE_COMPONENT_REVIEW.md`.

## Regenerative cooling admission

`/api/v1/regen-chamber` checks fixed-channel dimensions, channel-normal throat
pitch, coolant catalog bounds, material availability and wall/closeout options
before running gas chemistry. The coolant flow still defaults to the fuel
flow computed from the real gas solution. Passing these inexpensive checks
does not establish a single-phase coolant state or a converged thermal design;
the solver retains its EOS, boiling, choking and energy checks. Direct library
records own their physical scalars and require an actual boolean flow direction.
See [REGEN_ADMISSION_REVIEW.md](REGEN_ADMISSION_REVIEW.md).

## Generic delta-v uncertainty

`POST /api/v1/uncertainty` has model metadata version 2.0. It accepts unique
`specific_impulse_s` and `mass_ratio` uniform ranges, sample count 2..100000,
an integer seed, and `latin-hypercube` or `monte-carlo`. Form aliases remain
supported. Isp must be positive and mass ratio at least one over each full range.
JSON integer seeds and integral form text retain their exact integer value.

Results add retained `parameters`, `sampling_numerics`, `summary_numerics` and
inference `warnings`. A constant input/output makes Pearson `correlation`,
`absolute_correlation` and `rank` null, with `undefined_reason` set to
`constant_input_or_output`. Clients must handle that null value. P05/P50/P95
are empirical linear sample percentiles, not confidence intervals. See
`STUDY_SAMPLING_REVIEW.md` for arithmetic and validation limits.

## Loss-factor budget

`POST /api/v1/loss-budget` has model metadata version 2.0. Existing calls default
to `operating_basis="fixed-mass-flow-lumped"`; its discharge input is a legacy
performance multiplier, explicitly warned as not physical throat Cd.
`operating_basis="fixed-pressure-area"` selects separate intrinsic cstar,
mass-flow Cd and net Cf factors. It exports distinct thrust, Isp and flow ratios;
signed Isp changes can be negative under independently varied coefficients.
The model does not close actual gas/nozzle compatibility or validate coefficients.

Optional `correlation_matrix` is a numeric 4x4 JSON array, ordered combustion,
discharge, boundary_layer, divergence. Default identity declares zero correlation.
The matrix must be exactly symmetric, unit diagonal and positive semidefinite;
singular cases are allowed. `relative_uncertainty` is the same relative standard
input uncertainty per enabled factor; ideal reference uncertainty is excluded.
Disabled factors supply zero sensitivity. Distinct first-order relative proxies
are returned for thrust, Isp and flow. Bands carry `coverage_qualified=false`
and `uncertainty_kind="first_order_relative_factor_covariance_proxy"`.

Inputs, ordered terms, basis and numerical policy are retained and replayed.
Directly constructing old result/term records without retained inputs is a typed
migration error. Ordinary calculation calls retain their signature and defaults.
See [the loss-factor review](LOSS_FACTOR_REVIEW.md) for equations and limits.

## Two-phase exit-state scenarios

`POST /api/v1/two-phase-band` has metadata version 2.0. Optional
`reference_pressure_thrust_n` defaults to zero, a warned assumption, and is kept
separate from momentum thrust. `coupling_definition` defaults to
`exit-velocity-ratio`; `specific-kinetic-energy-ratio` means particle/gas kinetic
energy **per unit mass**, whose square root supplies the velocity ratio. Existing
coupling-efficiency field names remain aliases for the selected ratio in [0,1].

Reference total thrust/Isp and reference momentum
`ideal_thrust_n-reference_pressure_thrust_n` must be positive. Signed pressure
and nonpositive conditional endpoint thrust are retained with warnings; actual
gas/nozzle compatibility is unsolved. Separate particle velocity, momentum and
total-thrust-ratio ranges are returned. The legacy `performance_efficiency_range`
is a signed total-thrust-ratio alias. Results retain typed inputs and replayed
fields, with `band_kind="conditional_exit_state_scenario_range"`,
`physical_bound_qualified=false` and `statistical_coverage_qualified=false`.
See [the two-phase review](TWO_PHASE_REVIEW.md) for scope and validation gaps.

## Prescribed signed nozzle heat transfer

`POST /api/v1/nozzle-thermal` metadata version 2.0 retains consumed `inputs`
and replayed station records. Heat flux is signed positive into the wall;
`contains_negative_heat_flux` reports reversed local heat flow. The signed
surface integral uses a piecewise linear flux/radius reconstruction.
`physical_model_qualified=false` and `quadrature_error_bound_w=null` describe
its qualification. Zero `energy_balance_residual_w` is labelled by `residual_kind`
as an integral ledger identity, not measured energy closure.

If optional cooling is requested with a nonpositive net gas-side load, the
current positive-absorption bulk model fails with `unsupported_nonpositive_bulk_heat`.
Gas/wall properties remain prescribed; neither the wall temperature nor a
conjugate wall/coolant solution is predicted here. See [the Bartz review](BARTZ_REVIEW.md);
the coupled solve is `/api/v1/regen-chamber` ([REGENERATIVE_COOLING.md](REGENERATIVE_COOLING.md)).

The nested `cooling` result has `model_version="2.0"`, owned inputs and replayed
outputs. `laminar_darcy_poiseuille_number` defaults to 64 (a circular-equivalent
assumption) and sets Darcy f*Re in the laminar branch. Exact Re determines the
reported `flow_regime`; transition retains a labelled unqualified extension.
`physical_model_qualified` and `friction_correlation_domain_qualified` are false.

`temperature_limit_exceeded` and its critical warning use the exact energy
ledger, even if the exported outlet equals the limit. The optional
`temperature_limit_margin_k` and `displayed_temperature_energy_residual_w` may
be null with their corresponding `*_unrepresentable` flags. Zero
`energy_balance_residual_w` is a labelled bulk-ledger identity. These are not
boiling, coupled-cooling or hardware qualification claims. See
[the regenerative review](REGENERATIVE_REVIEW.md).

## Conditional finite-grid staging

`POST /api/v1/staging` metadata version 2.0 retains validated `inputs`, exact
integer `allocation_units`, `refined_allocation_units`, and `refined_resolution`.
The optimizer minimizes the constant-Isp/structural-fraction initial mass on the
requested exact delta-v grid. `infeasible_staging_grid` concerns this grid and
does not alone prove continuous-model infeasibility. Stage names require text.

`refinement_performed` and `refinement_grid_nested` qualify the legacy
`convergence_delta_initial_mass_relative` diagnostic. Its value is `null` at
resolution 800, where no different comparison grid exists. The difference
between grids is not a continuous-optimum error bound, and
`continuous_optimum_qualified=false`. Stage values and complete results replay
from owned inputs; rounded displayed stage delta-v values can sum differently
from the exact target ledger. See [the staging review](STAGING_REVIEW.md).

## Standalone constant and profiled burns

`POST /api/v1/engine-operating-point` builds a validated L0 operating point.
Set `kind` to `bipropellant` with delivered thrust, system Isp and total O/F,
or to `monopropellant` with delivered thrust and system Isp. Bipropellant
requests may declare an explicit dumped fuel or oxidizer stream; the response
keeps chamber flow and total tank drain distinct.

`POST /api/v1/burn/simulate` accepts a `definition` and an explicit
`operating_point`. The operating point contains named tank streams; its system
specific impulse must close against delivered thrust and total tank drain.
Without `schedule`, the response is a canonical `rocket_propulsion_burn_v1`
L0 artifact. An optional `schedule.segments` array selects L1; every segment
contains `duration_s`, `start_throttle`, `end_throttle`, and `phase`, and the
response is `rocket_propulsion_burn_v2`. Both include conservation residuals,
deterministic hashes and enough inputs for physical reproduction.

`POST /api/v1/burn/report` accepts `{ "burn_result": <canonical artifact> }` and
returns a printable, self-contained HTML engineering report. It validates the
artifact and its hashes before rendering it. `POST /api/v1/burn/export/sidera`
maps eligible constant results to the Sidera contract. Its default
`mode="exact"` rejects varying profiles. Explicit
`mode="equivalent_constant"` preserves duration, total impulse and total
propellant while recording variation, centroid offset and approximation
warnings in the manifest. Frame, direction and start time are export-only
inputs and never enter propulsion physics.

`GET /api/v1/integrations/sidera/capabilities` reports whether native Sidera
is installed and whether its public constant-burn contract is compatible.
Standalone analysis, JSON/workspace persistence and reports do not require it.
Metadata version 1.1 returns `status="checking"`, `probe_complete=false`
while inspection runs in the background; capability flags are omitted until
known. Poll again for a terminal `supported`, `incompatible` or `unavailable`
record with `probe_complete=true`. The completed snapshot lasts for this
server process; restart after installation/path changes. See
[capability inspection behavior](HTTP_CAPABILITY_PROBE.md).

The complete request shape is available in
[`examples/constant_burn_input.json`](../examples/constant_burn_input.json) and
[`examples/profiled_burn_input.json`](../examples/profiled_burn_input.json).
The same file works through the CLI:

```powershell
rocket-propulsion burn simulate examples/constant_burn_input.json `
  --output burn-result.json --report burn-report.html
rocket-propulsion burn validate burn-result.json
rocket-propulsion burn export burn-result.json --target sidera `
  --output sidera-plan.json --start 100 --direction 1 0 0 --frame inertial
```

## Transient propulsion core and SASS sizing

Ten `POST` routes in `rocket_propulsion.api.transient_routes` expose the
isolated transient core and the SASS spacecraft sizing study. Every field is
optional: `{}` runs the case of the named example script with the same
numbers. Unknown fields are refused with `InputError` code `unknown_field`
(HTTP 400); so are values above a work limit (code `work_limit`). Library
domain errors, including non-converged blowdown meshes and feed coupling
iterations (the library raises `DomainError` for these), are HTTP 400; a
`ConvergenceError` (for example from the pulse-train burn metrics) is HTTP 422.
All units are SI.

Every response `data` has the same frame:

| Key | Content |
| --- | --- |
| `model` | Label of the library model that produced the result. |
| `inputs` | Every resolved input, defaults included, for reproduction. |
| `summary` | Scalar results. |
| `series` | Plot groups `{x, source_point_count, point_count, columns}`. Every column has `point_count` entries (at most `max_points`, default and ceiling 400). Longer histories keep evenly spaced indices including the first and last point. |
| `reference_ids`, `warnings` | Source identifiers and model warnings from the library. |

The routes return library results only. The regulated-feed, feed-line and
timeline routes evaluate state right-hand sides; the library integrates no
feed or vehicle time history, so these routes return state evaluations and
sweeps, not integrated feed or Δv histories.

### `/api/v1/transient/blowdown`

Example: `examples/pressure_fed_blowdown.py`. Calls
`simulate_pressure_fed_blowdown`.

| Field | Default | Unit |
| --- | --- | --- |
| `delivered_thrust_n`, `system_specific_impulse_s`, `chamber_pressure_pa` | 100, 220, 1.5e6 | N, s, Pa |
| `initial_pressure_pa`, `initial_ullage_volume_m3`, `initial_propellant_mass_kg` | 2.0e6, 0.01, 10 | Pa, m3, kg |
| `propellant_density_kg_m3`, `polytropic_exponent` | 1000, 1.2 | kg/m3, 1 |
| `reference_supply_pressure_pa`, `minimum_supply_pressure_pa` | 2.0e6, 1.0e6 | Pa |
| `maximum_supply_pressure_pa` | null (reference pressure) | Pa |
| `thrust_pressure_exponent`, `specific_impulse_pressure_exponent`, `chamber_pressure_exponent` | 1.0, 0.02, 1.0 | 1 |
| `reserve_mass_kg`, `cant_efficiency` | 0, 1 | kg, 1 |
| `maximum_mass_step_kg`, `relative_tolerance` | 0.5, 1e-6 | kg, 1 |
| `maximum_refinements`, `max_points` | 12 (0-12), 400 (2-400) | - |

The mesh defaults are the integration controls of
`examples/blowdown_uncertainty.py`. The library defaults (0.1 kg, 1e-7) take
about 3 s. `relative_tolerance` must be at least 1e-9, and
`initial_propellant_mass_kg / maximum_mass_step_kg` at most 2000.
Response: `summary` (duration, delivered and axial impulse, consumed
propellant, thrust centroid, equivalent Isp, cutoff reason, initial and final
supply pressure and thrust, artifact hash), `evidence` (mesh convergence
record), `series.history` (x `time_s`; `remaining_propellant_mass_kg`,
`ullage_volume_m3`, `supply_pressure_pa`, `delivered_thrust_n`,
`axial_thrust_n`, `system_specific_impulse_s`, `total_mass_flow_kg_s`).

### `/api/v1/transient/regulated-feed`

Example: `examples/coupled_feed_propagator.py`. Calls
`evaluate_coupled_feed_propulsion` and `RegulatedFeedSystem.evaluate`.

| Field | Default | Unit |
| --- | --- | --- |
| `pressurant_gas_constant_j_kg_k`, `pressurant_gamma`, `pressurant_name` | 2077.1, 1.667, `"helium"` | J/kg/K, 1 |
| `tank_internal_volume_m3`, `propellant_density_kg_m3`, `bottle_volume_m3` | 0.02, 1000, 0.01 | m3, kg/m3, m3 |
| `regulator_set_pressure_pa`, `regulator_full_open_error_pa` | 2.1e6, 0.2e6 | Pa |
| `regulator_maximum_area_m2`, `regulator_discharge_coefficient`, `valve_time_constant_s` | 1e-7, 0.8, 0.05 | m2, 1, s |
| `feed_line_resistance_pa_s2_kg2` | 1000 | Pa s2/kg2 |
| `tank_heat_transfer_w_k`, `tank_wall_temperature_k`, `bottle_heat_transfer_w_k`, `bottle_wall_temperature_k` | 0, 300, 0, 300 | W/K, K |
| `minimum_propellant_mass_kg`, `minimum_injector_pressure_pa`, `minimum_bottle_pressure_margin_pa`, `maximum_tank_pressure_pa` | 1, 1.0e6, 0.1e6, 2.3e6 | kg, Pa |
| `propellant_mass_kg`, `tank_pressure_pa`, `tank_gas_temperature_k` | 10, 2.0e6, 300 | kg, Pa, K |
| `bottle_pressure_pa`, `bottle_gas_temperature_k`, `regulator_opening` | 20e6, 300, 0.5 | Pa, K, 1 |
| `relative_time_s`, `vehicle_mass_kg`, `ambient_pressure_pa` | 2, 100, 50000 | s, kg, Pa |
| `initial_mass_flow_kg_s`, `relaxation` | 0.2, 0.8 | kg/s, 1 |
| `demand_sweep_maximum_flow_kg_s`, `sweep_points` | 0.5, 101 (2-400) | kg/s, - |

The 500 N pressure-dependent profile and its supply/ambient-pressure grid are
the fixed synthetic data of the example. The 0.5 kg/s sweep bound is the line
flow bound of `examples/dynamic_feed_line_propagator.py`.
Response: `summary.propulsion` (axial thrust, force vector, engine mass flow,
performance scales, operating conditions), `summary.feed` (tank, bottle and
injector pressure, line drop, regulator command, flow and choking, heat
flows, six-state `derivative`), `evidence` (coupling iterations and
residuals), `series.demand_sweep` (x `propellant_mass_flow_kg_s`;
`injector_pressure_pa`, `feed_line_pressure_drop_pa`,
`tank_pressurant_mass_rate_kg_s`) and `series.regulator_sweep` (x
`tank_pressure_pa` across `[set - full_open_error, set]`; `regulator_command`,
`regulator_mass_flow_kg_s`, `regulator_choked`).

### `/api/v1/transient/feed-line`

Example: `examples/dynamic_feed_line_propagator.py`. Calls
`evaluate_dynamic_feed_propulsion` and `DynamicFeedLine.evaluate`. It
accepts every regulated-feed model field above, with the same defaults except
`feed_line_resistance_pa_s2_kg2 = 0` (the dynamic line owns the resistance).
The coupling and demand-sweep fields are not accepted.

| Field | Default | Unit |
| --- | --- | --- |
| `line_inertance_pa_s2_kg`, `line_compliance_kg_pa` | 1e6, 1e-8 | Pa s2/kg, kg/Pa |
| `line_resistance_pa_s2_kg2` | (2.0e6 - 1.8e6) / 0.217^2 | Pa s2/kg2 |
| `minimum_manifold_pressure_pa`, `maximum_manifold_pressure_pa` | 1.0e6, 2.3e6 | Pa |
| `maximum_absolute_flow_kg_s` | 0.5 | kg/s |
| `line_mass_flow_kg_s`, `manifold_pressure_pa` | 0.217, 1.8e6 | kg/s, Pa |
| `sweep_points` | 101 (2-400) | - |

Response: `summary.propulsion`, `summary.feed`, `summary.line` (upstream
pressure, engine demand, friction drop, line storage rate, mass closure
error, natural angular frequency, damping ratio, `derivative`), model hashes,
and `series.line_flow_sweep` (x `line_mass_flow_kg_s` from 0 to the flow
bound; `line_flow_rate_kg_s2`, `manifold_pressure_rate_pa_s`,
`friction_pressure_drop_pa`, `damping_ratio` at the evaluated upstream
pressure and engine demand).

### `/api/v1/transient/electric`

Example: `examples/electric_propulsion.py`. Calls
`PowerLimitedPropulsionModel.select_level` and `evaluate`.

| Field | Default | Unit |
| --- | --- | --- |
| `levels` | low/mid/high: 1000/2000/3000 W, 0.040/0.080/0.110 N, 1.5e-6/2.6e-6/3.2e-6 kg/s | objects `{level_id, input_power_w, thrust_n, mass_flow_kg_s}` |
| `source_id`, `source_sha256` | `"example-synthetic-throttle-table"`, 64 zeros | - |
| `objective` | `"thrust"` (or `"specific_impulse"`) | - |
| `up_switch_hysteresis_w`, `power_margin_w` | 50, 100 | W |
| `propellant_reserve_kg`, `duty_cycle` | 2, 1 | kg, 1 |
| `available_power_w`, `vehicle_mass_kg`, `propellant_mass_kg` | 2400, 500, 20 | W, kg, kg |
| `sweep_minimum_power_w`, `sweep_maximum_power_w` | 0, 2 x `available_power_w` | W |
| `sweep_points` | 101 (2-400) | - |

The sweep range is a display choice; the example has no sweep. Response:
`summary` (selected level, thrust, Isp, effective and consumed power, power
deficit, propellant rate, acceleration, model and table hashes), `levels`
(with Isp and total efficiency), `switching_surfaces` of the selected level,
and `series.power_sweep` (x `available_power_w`; `level_index`, `thrust_n`,
`specific_impulse_s` (null when off), `consumed_power_w`, `mass_flow_kg_s`,
and the hysteresis-aware `level_index_increasing`/`level_index_decreasing`).

### `/api/v1/transient/pulse-mode`

Example: `examples/pulse_mode_trim.py`. Calls `PulseModeThruster` and
`free_space_burn_metrics`.

| Field | Default | Unit |
| --- | --- | --- |
| `on_times_s` | 0.010, 0.020, 0.050, 0.100, 0.200 | s |
| `impulse_bits_n_s`, `propellant_per_pulse_kg` | example tables `t - 0.004` and `(t + 0.003) / (g0 220)` | N s, kg |
| `steady_thrust_n`, `steady_mass_flow_kg_s` | 1, 1 / (g0 220) | N, kg/s |
| `minimum_off_time_s`, `maximum_on_time_s` | 0.02, 2 | s |
| `source_id`, `source_sha256` | `"synthetic-1N"`, 64 `c` | - |
| `initial_mass_kg`, `propellant_budget_kg`, `delta_v_m_s` | 12, 2, 0.05 | kg, kg, m/s |
| `quantization` | `"nearest"` (or `"no_overshoot"`) | - |
| `pulse_off_time_s` | 0.05 (period = on-time + off-time) | s |
| `quantization_requests_m_s` | 0.0002, 0.0004, 0.05, 1.0 (at most 16) | m/s |
| `sweep_points`, `max_points` | 101, 400 | - |

Response: `summary` (minimum impulse bit, minimum and longest on-time, Isp at
the minimum bit, `plan` and `pulse_train` with free-space Δv), `quantization`
(one plan per request: delivered, residual, quantized flag, pulse count,
on-time, propellant), `series.impulse_bit_curve` (x `on_time_s` geometrically
spaced; `impulse_n_s`, `propellant_kg`, `specific_impulse_s`) and
`series.pulse_train` (x `time_s`; thrust and mass flow at segment ends).

### `/api/v1/transient/uncertainty`

Example: `examples/blowdown_uncertainty.py`. Calls
`simulate_blowdown_uncertainty`. Accepts every blowdown model field (same
defaults, except `maximum_supply_pressure_pa = 2.2e6`) and:

| Field | Default | Unit |
| --- | --- | --- |
| `parameters` | initial pressure 1.9e6-2.1e6 truncated normal, sigma 40000, aleatory; rated thrust 97-103 triangular, epistemic | objects `{name, lower, upper, distribution, uncertainty_class, standard_deviation?, degrees_of_freedom?, source, rationale, nominal?}` |
| `sample_count` | 16 (4-256) | - |
| `seed` | 42 | - |
| `method` | `"latin-hypercube"` (or `"monte-carlo"`) | - |
| `convergence_tolerance` | 0.05 | 1 |
| `maximum_mass_step_kg` | 0.5 | kg |
| `integration_relative_tolerance` | 1e-3 (at least 1e-6) | 1 |
| `histogram_bins` | 10 (1-50) | - |

A parameter's `nominal` defaults to the resolved model input of that name.
The example runs 32 samples at a 1e-6 mesh tolerance, about 45 s. The route
defaults (16 samples, 1e-3) answer in about 1 s, and the realizations are
still reproducible for a given seed. Response: `summary` (method, seed,
sample count, aleatory/epistemic counts, `sampling_stable`), `statistics`
(per metric: mean, standard deviation, mean interval, minimum, P05, P50, P95,
maximum), `sensitivity` (Pearson screening), `convergence`, `histograms`
(`edges`, `counts` per metric) and `series.realizations` (x `index`; sampled
`input_<name>` columns, `duration_s`, `delivered_impulse_n_s`,
`consumed_propellant_kg`, `thrust_centroid_time_s`,
`final_supply_pressure_pa`, `cutoff_reason`).

### `/api/v1/transient/scenarios`

Example: `examples/propulsion_scenarios.py`. Calls
`build_propulsion_scenario_ensemble`.

| Field | Default | Unit |
| --- | --- | --- |
| `delivered_thrust_n`, `system_specific_impulse_s`, `chamber_pressure_pa` | 100, 220, 1.0e6 | N, s, Pa |
| `engine_ids` | `["engine-a", "engine-b"]` | - |
| `burn_duration_s`, `throttle` | 10, 1 | s, 1 |
| `scenarios` | nominal 0.90; engine-a out 0.08; common-cause loss of both 0.02 | objects `{scenario_id, probability, events, source, rationale}` |
| `objective` | `"illustrate propulsion consequence weighting"` | - |
| `maximum_step_s`, `max_points` | 0.25, 400 | s, - |

Each event is `{event_type, engine_ids, value, source, rationale}` with
`event_type` one of `engine-disabled` (value null), `ignition-delay`,
`early-cutoff` (s), `thrust-scale`, `specific-impulse-scale`,
`response-time-scale` (factor). Scenarios and events must state `source` and
`rationale`. The example probabilities are illustrations, not failure rates.
Response: `summary` (zero-thrust probability), `statistics` (probability
weighted expected value, P05/P50/P95, extremes per metric), `scenarios`
(probability, duration, impulse, propellant, centroid, artifact hash),
`series.consequences` (x `scenario_id`; `probability`,
`delivered_impulse_n_s`, `consumed_propellant_kg`, `duration_s`) and
`scenario_histories` (one thrust/mass-flow series per scenario).

### `/api/v1/transient/timeline`

Example: `examples/propulsion_timeline.py`. Calls `PropulsionTimeline`.

| Field | Default | Unit |
| --- | --- | --- |
| `burns` | perigee at 10 s for 120 s, apogee at 400 s for 40 s; each 30000 N, 7.8 kg/s oxidizer, 2.2 kg/s fuel | objects `{burn_id, ignition_time_s, duration_s, thrust_n, oxidizer_mass_flow_kg_s, fuel_mass_flow_kg_s}` |
| `jettisons` | 150 kg payload adapter at 200 s (`[]` allowed) | objects `{event_id, time_s, mass_kg, label}` |
| `initial_vehicle_mass_kg`, `oxidizer_mass_kg`, `fuel_mass_kg` | 6000, 2400, 700 | kg |
| `end_time_s` | 500 | s |
| `allow_overlapping_burns`, `max_points` | false, 400 | - |

Response: `summary` (total impulse, propellant, jettisoned mass, ledger final
mass, timeline hash), `burns` (per-burn ignition, cutoff and artifact
integrals), `events` (burn start/stop and jettison roots) and
`series.history` (x `time_s`, with left and right limits at every timed
event; `axial_thrust_n`, `mass_flow_kg_s`, `active_burn_count`,
`jettisoned_mass_kg`). The timeline computes no orbit, so no acceleration or
Δv history is returned.

### `/api/v1/transient/calibration`

Example: `examples/hot_fire_calibration.py`. Calls
`calibrate_hot_fire_scale`.

| Field | Default | Unit |
| --- | --- | --- |
| `parameter_name` | `"thrust_scale"` (or `specific_impulse_scale`, `time_scale`, `axial_efficiency_scale`) | - |
| `measurements` | six synthetic engines x three runs: 1.008 + engine offset + run deviation, u = 0.001 | objects `{engine_id, run_id, condition_id, value, standard_uncertainty, source}` |
| `source`, `rationale` | example strings | - |
| `relative_tolerance`, `maximum_iterations` | 1e-10, 200 (1-1000) | 1, - |
| `coverage` | 0.95 (0.5-0.999) | 1 |
| `coverage_factor` | none | 1 |

Response: `summary` (consensus scale and standard uncertainty, observed and
process variance components, within/between fractions, calibration hash),
`evidence` (Mandel-Paule solver record), `prediction` (`new_engine` and, by engine,
`another_burn`: centre, lower and upper end with probability `coverage`; `new_engine` is null after two
engines and `new_engine_refused` gives the reason), `residual_parameters` (`population`
and `same-engine` factors with Student's distribution and bounds), `engines`,
`series.engines` (x `engine_id`; mean, minimum, maximum scale) and
`series.measurements` (x `engine_index`; `value`, `standard_uncertainty`).

### `/api/v1/sass/mission`

Example: `examples/sass_mission.json`. Calls
`rocket_propulsion.studies.sass.project_from_dict`.

| Field | Default | Unit |
| --- | --- | --- |
| `study` | the complete `rocket_propulsion_sass_study_v1` request of the example | object |
| `bus_dry_mass_kg`, `residual_fraction`, `fixed_reserve_kg` | none (50, 0.02, 0.2 in the example) | kg, 1, kg |
| `include_document` | false | - |

The three overrides replace the value of the corresponding cited scalar. Its
analyst-assumption citation is kept and its note records the override.
Response: `summary` (title, nominal and allocated Δv, eligible count, study
hash, assurance block), `candidates` (sized `metrics` with units,
eligibility, score, requirement `checks`, missing metrics, unresolved items),
`series.trade` (x `identifier`; `wet_mass_kg`, `consumed_propellant_kg`,
`elapsed_time_s`, `score`; null for unsized candidates) and, with
`include_document`, the complete hash-bearing study `document`
(about 650 kB).

## Heat transfer, regenerative cooling and combustion products

An empty request returns a worked model case or the wall-transport catalogue.

| Route | Main inputs (defaults) | Returns |
|---|---|---|
| `/api/v1/heat-conduction` | `hot_wall_thickness_m` (1e-3), `hot_wall_conductivity_w_m_k` (305), `hot_wall_heat_capacity_j_m3_k` (3.5e6), gas and coolant `*_heat_transfer_coefficient_w_m2_k` and `*_temperature_k`, `initial_temperature_k`, `duration_s` (0.2) | Crank–Nicolson wall history, four through-wall profiles, stored energy and the energy residual |
| `/api/v1/heat-convection` | `fluid` (methane), `temperature_k`, `pressure_pa`, `hydraulic_diameter_m` | Real-fluid transport state and h against mass flux for Gnielinski, Dittus–Boelter and Colburn |
| `/api/v1/wall-transport` | Empty object or `fluid`, `temperature_k`, `pressure_pa` | NIST catalogue and source ranges, or one complete single-phase transport state |
| `/api/v1/variable-wall-layer` | `fluid`, `pressure_pa`, `distance_along_wall_m`, `edge_velocity_m_s`, `edge_temperature_k`, `wall_temperature_k`, optional `viscous_dissipation` and `samples` | Resolved wall-normal velocity, temperature and transport, wall shear, heat flux and layer thicknesses. Requires the `wall-layers` extra. |
| `/api/v1/variable-wall-tube` | `fluid`, `inlet_temperature_k`, `inlet_pressure_pa`, `mass_flow_kg_s`, `inner_diameter_m`, `length_m`, `boundary`, optional `cells` and `sample_positions_m` | Axial bulk and wall states, heat flux, pressure losses, exact-position observations and conservation residuals |
| `/api/v1/heat-radiation` | `inlet_radius_m`, `exit_radius_m`, `length_m`, `recovery_temperature_k`, `emissivity` | Frustum view-factor matrix, radiation-cooled wall temperature and its sweep over emissivity |
| `/api/v1/regen-chamber` | `propellant_pair` (LOX_CH4), `chamber_pressure_pa`, `area_ratio`, `coolant`, `coolant_inlet_temperature_k`, `coolant_inlet_pressure_pa`, `coolant_mass_flow_kg_s`, `channel_count`, `channel_width_m`, `channel_height_m`, `hot_wall_thickness_m`, `roughness_m`, `wall_material`, `station_count` (41, up to 401), `gas_side` (`bartz`, `boundary_layer`), `closure`, `chamber_length_m` (0.15), `heat_flux_factor` (1), `include_table` | Station table (gas, wall and coolant temperatures, heat flux, coolant pressure), totals with the energy-balance residual, and their numerical errors; `hottest_station` with what the life of the wall depends on; `layer` with the boundary layer, `table` as comma-separated text for a structural model |
| `/api/v1/nozzle-layer` | `propellant_pair` (LOX_LH2), `oxidizer_fuel_ratio`, `chamber_pressure_pa` (7e6), `throat_area_m2` (0.01), `area_ratio` (10), `contour` (`conical`, `preliminary`), `chamber_radius_ratio` (2.5), `chamber_length_m` (0.15), `wall` (`temperature`, `adiabatic`), `wall_temperature_k` (800), `closure` (`two_layer_wall`, `two_layer`, `mixing_length`, `laminar`), `chemistry` (`equilibrium`, `frozen`) | Heat flux, shear and thicknesses along the wall beside Bartz's heat flux; heat load with the range that measurements suggest; `loss` with the lost specific impulse and `efficiency` |
| `/api/v1/cooling-channels` | the chamber, coolant and wall of `regen-chamber`; ranges `minimum_channel_width_m` to `maximum_channel_height_m`, `channel_shape` (`tapered`, `constant`), `wall_temperature_limit_k` (that of the material), `smallest_land_m`, `largest_aspect_ratio`, `highest_heat_flux_factor` (1.2 with Bartz, 1.35 with the layer) | Channels with the smallest loss of pressure that survive the highest heat flux, those designed for the calculated heat flux alone, the price of the certainty, and the limits that decide |
| `/api/v1/combustion-products` | `propellant_pair` (LOX_LH2), `oxidizer_fuel_ratio` (pair reference), `chamber_pressure_pa`, `area_ratio` | Composition, radicals and residuals at chamber, throat and exit; dissociation energy split; stoichiometry |
| `/api/v1/combustion-losses` | the same plus `contraction_ratio` (2.5), `compute_kinetics` (LOX_LH2 only), `throat_radius_m`, `divergence_efficiency`, `boundary_layer_decrement_s`, `characteristic_velocity_efficiency` | Frozen/equilibrium limits, finite-area combustor, finite-rate nozzle (H, O, OH, H₂O at 41 fixed A/A*) and the ODE → delivered Isp chain |

Model details and verification: [HEAT_CONDUCTION.md](HEAT_CONDUCTION.md),
[HEAT_CONVECTION.md](HEAT_CONVECTION.md), [HEAT_RADIATION.md](HEAT_RADIATION.md),
[REGENERATIVE_COOLING.md](REGENERATIVE_COOLING.md),
[NOZZLE_BOUNDARY_LAYER.md](NOZZLE_BOUNDARY_LAYER.md),
[OPTIMISATION.md](OPTIMISATION.md),
[COMBUSTION_EFFICIENCY.md](COMBUSTION_EFFICIENCY.md) and
[FINITE_RATE_KINETICS.md](FINITE_RATE_KINETICS.md).

The `variable-wall-tube` boundary is one object containing
`heat_flux_into_fluid_w_m2`, `wall_temperature_k`, or both
`external_temperature_k` and `resistance_k_m2_w`. The `sample_positions_m`
array gives axial coordinates measured from the inlet. [Wall transport models and verification](WALL_TRANSPORT.md)

Three more routes cover transpiration cooling, combustion stability and
propellant vaporization (`api/combustion_dynamics_routes.py`); `{}` again
returns a worked case.

| Route | Main inputs (defaults) | Returns |
|---|---|---|
| `/api/v1/transpiration-cooling` | `unblown_heat_transfer_coefficient_w_m2_k` (2e4), `recovery_temperature_k` (3300), `target_wall_temperature_k` (900), `coolant_temperature_k` (100), `coolant_specific_heat_j_kg_k` (14300), `wall_efficiency` (1), `radiative_heat_flux_w_m2` (0) | Required coolant flux and wall state; wall temperature and h/h* over 0-2.5 × that flux |
| `/api/v1/combustion-stability` | `propellant_pair` (LOX_CH4), `oxidizer_fuel_ratio`, `chamber_pressure_pa` (7e6), `chamber_radius_m` (0.10), `chamber_length_m` (0.30), `contraction_ratio` (3), `oxidizer_drop_fraction`, `fuel_drop_fraction` (0.2), `combustion_time_lag_s` (8e-4) | Chamber state, acoustic modes, chugging gain and limit, Nyquist verdict and the f(iω) curve |
| `/api/v1/propellant-vaporization` | `propellant_pair` (LOX_CH4 or LOX_LH2), `chamber_pressure_pa`, `chamber_length_m` (0.25), `contraction_ratio` (3), `drop_radius_m` (7.62e-5), `injection_velocity_m_s` (30.48) | Liquid properties, generalized lengths, percent vaporized, c* efficiency and a chamber-length sweep |

Details: [TRANSPIRATION_COOLING.md](TRANSPIRATION_COOLING.md),
[COMBUSTION_INSTABILITY.md](COMBUSTION_INSTABILITY.md) and
[PROPELLANT_VAPORIZATION.md](PROPELLANT_VAPORIZATION.md).

### Worked example: the water rig of KIT

Three routes in `api/example_routes.py` rebuild one test rig and replay its records. They hold the drawing and fitted constants of
that rig, so their results say nothing about another tube. [Final report](../validation/kit_water/REPORT.md)

| Route | Main inputs (defaults) | Returns |
|---|---|---|
| `/api/v1/kit-water-rig` | `inlet_temperature_k`, `inlet_pressure_pa`, `mass_flow_kg_s`, heater control, optional ambient loss, `pressure_taps`, `pressure_friction_model`, `nickel_absolute_roughness_m`, `angular_mixing_model` and `angular_fluid_mixing_ratio` | Drawn nickel geometry, physical and virtual reduced pressure spans, heat balance, and the local heat flux, mixing coefficient and sensor temperatures at ten planes. The [KIT rig guide](KIT_WATER_RIG.md) documents the settings. |
| `/api/v1/kit-water-transient` | `duration_s`, either a `stages` array or a preset heater step. Optional `advection_scheme`, `angular_mixing_model`, `angular_fluid_mixing_ratio`, `mass_flow_interpolation` and `pressure_taps`. Electrical input adds `heater_input_mode="electrical"` and one contact setting. | Time histories for the water outlet, pressure spans, heat budget, 70 virtual thermocouples and optional aluminum heater states. Linear flow adds the separate inertial pressure terms. Requires the `wall-layers` extra. See the [transient replay guide](KIT_WATER_RIG.md#transient-replay). |
| `/api/v1/kit-water-replay` | `duration_s`, one contact setting, either `samples` or `telemetry_csv`, optional `mass_flow_interpolation`, `pressure_observation_model`, `pressure_sensor_response`, `angular_mixing_model`, `angular_fluid_mixing_ratio`, `include_diagnostics`, `prehistory_duration_s`, `outlet_hold_up_volume_m3`, `maximum_calorimetry_gap_s`, clock, hold-age, solver, `temperature_sensor_response` and `pressure_taps` settings | Exact-time electrical replay, per-channel residuals, nickel and post-mixer temperatures, and optional aligned diagnostics and calorimetry. See the [telemetry contract](KIT_WATER_REPLAY.md). |

The KIT rig accepts either `heater_layout` (`all`, `top` or `bottom`) with
`heater_flux_w_m2`, six `heater_fluxes_w_m2`, or six `heater_powers_w`. Optional
`pressure_taps` contains `upstream_adapter` and `downstream_adapter`. Each
adapter has `tap_bore_diameter_m`, `straight_length_m` and optional
`absolute_roughness_m` and `local_loss_coefficient`. [KIT geometry and validation](KIT_WATER_RIG.md)

KIT replay accepts an optional `outlet_mixer` object with metal heat
capacity and water-side conductance. Use it with `outlet_hold_up_volume_m3`
to predict the temperature and energy balance at the post-mixer probes.
[Mixer thermal storage](KIT_WATER_REPLAY.md#mixer-thermal-storage)

KIT replay accepts `pressure_impulse_line` keyed by raw or reduced tap
channel. The shared length and inner diameter configure the matched
water-filled lines. Optional wall and terminal properties characterize
pressure transmission to the detector. `viscous_radial_modes` resolves
frequency-dependent laminar wall shear. Optional `upstream_sections` and
`downstream_sections` describe serial changes in bore and wall stiffness.
`wall_creep_terms` adds independently measured retarded wall compliance.
For unequal legs, provide `upstream` and `downstream` line objects and
record `pressure.upstream_tap_absolute_pa` as a replay input.
Use `elevation_change_m` and optional section temperatures to account
for the hydrostatic head at each sensor port.
Set `terminal_gas_model="polytropic"` on a pressure-line pair to evolve
trapped gas compliance with each port's absolute pressure.
[Matched impulse-line geometry](KIT_WATER_REPLAY.md#matched-impulse-line-geometry)

For KIT electrical heating, supply either `heater_contact_resistance_m2_k_w`
as a shared value or `heater_contact_resistances_by_sector_m2_k_w` as six
values in sector order. Resistance units are m²·K/W. In both electrical
routes, optional `heater_separator_conductance_w_k` is the conductance of
each neighbor interface over the full heated length. Supply
`heater_separator_heat_capacity_j_k` and a positive conductance to model
transient storage in the separator.
Set `heater_axial_conductance_w_k` for direct heat exchange between the two
axial pieces in each sector. It defaults to zero and uses W/K per sector.
Transient frames report `axial_heat_flow_by_sector_w` when the link is active.
Replay diagnostics report the corresponding `modeled_axial_heat_flow_by_sector_w`.
Positive values are heat transfer toward the downstream piece.

Set `heater_axial_cells_per_piece` to 2–8 to resolve axial conduction within
each heater piece. One cell is the default. The optional
`heater_aluminum_conductivity_w_m_k` is used in resolved runs and defaults to
172 W/(m·K). Transient responses add `heater_axial_cell_centers_m`,
`axial_cell_temperatures_k` and `contact_power_by_axial_cell_w` when resolved.
[Heater geometry and conduction](KIT_WATER_RIG.md#electrical-heater-input)

Use `heater_radial_model: "quasi_steady"` to include the aluminum radial
resistances from the electrical groove region to the heater bore and outer
surface. The run reports `heater_radial_resistance` and
`aluminum_bore_temperatures_k`. Use `"two_layer"` to add independent
inner and outer aluminum heat storage. This mode also reports
`heater_radial_storage` and `radial_layer_temperatures_k`, in inner-then-outer order.
The default is `"lumped"`.
[Radial heater conduction](KIT_WATER_RIG.md#heater-radial-conduction)

Pass `heater_thermocouple_datum_edges` in electrical mode to locate the
drawing's B–B and E–E heater bores. Supply two values, each `upstream` or
`downstream`, in physical piece order. Direct results report the positions
and six predicted sector temperatures for each bore. Replay also compares
`heater.<sector>.piece.<1|2>.bore.<b|e>.temperature_k` channels.
With the two-layer heater, supply `heater_thermocouple_radii_m` as two rows
of measured radial tip positions from the pipe axis, in B–B and E–E order
within each piece.
[Heater thermocouple geometry](KIT_WATER_RIG.md#heater-thermocouples)

Both electrical routes accept `heater_exterior` with a film coefficient
`heat_transfer_coefficient_w_m2_k`, surface `emissivity`, optional
`surroundings_temperature_k`, and optional
`insulation_thickness_m` paired with `insulation_conductivity_w_m_k`.
Add positive `insulation_volumetric_heat_capacity_j_m3_k` to resolve
transient heat storage in the installed insulation. This is density
times specific heat. Set `insulation_radial_cells` from 1 to 32
to control the mesh. It defaults to 4 when heat capacity is supplied.
Set `convection_model` to `still_air_horizontal_cylinder` to calculate
convection from the drawn outside diameter and the current mean surface
temperature of each axial ring. This model accepts an optional absolute
`ambient_air_pressure_pa` and uses 101325 Pa by default. Choose either
this model or a prescribed `heat_transfer_coefficient_w_m2_k`.
The exterior closure replaces the lumped
`heater_ambient_conductance_per_sector_w_k`. Use `ambient_temperature_k`
for the air temperature. [Exterior heat balance](KIT_WATER_RIG.md#heater-exterior-heat-transfer)

An electrical transient stage can override the exterior air and radiating
temperatures with `heater_air_temperature_k` and
`heater_radiating_temperature_k`. Replay accepts the corresponding recorded
channels `heater.exterior.air_temperature_k` and
`heater.exterior.radiating_temperature_k`.
[Heater surroundings and timestamps](KIT_WATER_REPLAY.md#recorded-heater-surroundings)

Replay also accepts `heater_exterior_probes`, an object keyed by probe
identifier. Each location defines `piece` (1–2), `sector` (1–6) and
`from_piece_upstream_face_m`. The corresponding temperature channel is
`heater.exterior.<id>.temperature_k`.
[Exterior probe and logging contract](KIT_WATER_REPLAY.md#exterior-surface-probes)

An electrical transient stage accepts six `heater_powers_w` or
`heater_powers_by_piece_w`, which contains two rows of six watt values.
The first row addresses the upstream half. Replay accepts the corresponding
twelve `heater.<sector>.piece.<1|2>.power_w` channels.
[Axial heater geometry and allocation](KIT_WATER_RIG.md#electrical-heater-input) · [Replay channel contract](KIT_WATER_REPLAY.md#input-and-channel-names)

The transient and replay routes accept `initial_temperature_profiles` with
optional `water_axial`, `nickel_axial`, and `heater_by_piece_k` entries.
Axial profiles contain increasing `[metres_from_nickel_inlet, kelvin]` pairs.
Heater temperatures use two rows of six in electrical mode. See the
[initial temperatures and energy reference](KIT_WATER_RIG.md#initial-temperatures).

The three KIT routes accept optional `nickel_dimensions` with `inner_diameter_m`
and optional `outer_diameter_m`. The nominal diameters are 0.0171 m and 0.0196 m.
Heater power inputs remain in watts at the specified diameter. Heat flux inputs
use the specified inner area. The archived nickel pressure subtraction retains
the nominal bore. [Measured dimensions and geometry](KIT_WATER_RIG.md#geometry-and-observations)

The transient and replay routes accept `nickel_wall_profile` with `drawn`
as the default and `uniform` as a comparison option. The returned geometry's
`drawn_outer_diameter_spans_m` lists axial start, axial end and outer diameter
in metres for the cylindrical envelope. The bore stays constant.
[Drawn wall geometry and thermal storage](KIT_WATER_RIG.md#geometry-and-observations)

All three KIT routes accept `unheated_ambient_heat_transfer_coefficients_w_m2_k`
as upstream and downstream values, in that order. Each defaults to zero.
The steady result reports `unheated_ambient_heat_loss_w` for those spans and
`nickel_span_heat_to_water_w` for the complete tube. The transient energy-loss
history includes the selected exterior exchange. [Unheated exterior boundary](KIT_WATER_RIG.md#unheated-exterior-heat-exchange)

For the steady KIT route, `outlet_calorimetry_temperature_k` supplies the
measured nickel-exit temperature. The solver infers one gain for the nominal
sector heating and reports it under `outlet_calorimetry`. Supply
`heater_input_gain` by itself to apply a previously characterized gain in a
predictive solve. Both controls preserve the nominal sector proportions and
the nominal angular calibration. [Outlet calorimetry](KIT_WATER_RIG.md#outlet-calorimetry)

The transient and replay routes accept `outlet_temperature_model`. The default
`cell_average` samples the last bulk cell. With `limited_remap` or
`superbee_remap` as the `advection_scheme`, `advected_face` samples the
enthalpy parcel crossing the nickel outlet and passes
conservative parcels into any configured post-mixer transport.
[Outlet observations](KIT_WATER_REPLAY.md#post-mixer-outlet)

For axial water heat dispersion, supply a measured
`axial_thermal_diffusivity_m2_s` with `axial_dispersion_model="constant"`,
or select `axial_dispersion_model="taylor"` with the numeric field omitted.
The default constant value is zero. Each transient or replay diagnostic frame
reports `applied_axial_diffusivity_m2_s`.
[Axial dispersion closure and V&V](KIT_WATER_RIG.md#axial-water-heat-dispersion)

The KIT transient and replay accept `film_flow_time_constant_s` in seconds.
Positive values relax the Reynolds driver of the convection film toward the
prescribed flow. Zero selects the instantaneous model. Transient frames
expose the equivalent film flow when the relaxation is enabled.
[Flow-ramp physics and experiment](KIT_WATER_RIG.md#flow-ramps-and-inertial-pressure)

Both routes accept `pressure_friction_model` and `nickel_absolute_roughness_m`
as in the steady KIT route. Transient frames include the pressure reduction
breakdown. Replay accepts `pressure.reduced_nickel_span_pa` and
`pressure.reduced_taps_pa` as measurement channels.
[Replay pressure channels](KIT_WATER_REPLAY.md#input-and-channel-names)

### Injector elements and chamber acoustics

Fourteen routes in `api/injection_routes.py`, `api/acoustics_routes.py`, `api/oscillation_routes.py` and `api/pogo_routes.py`. `{}`
returns a worked case for each. Unknown options, inconsistent geometry and
unresolved mode counts are refused with a code.

| Route | Main inputs (defaults) | Returns |
|---|---|---|
| `/api/v1/injection/plain-orifice` | `diameter_m` (1e-3), `length_m` (5e-3), `inlet_radius_m` (0), `density_kg_m3`, `viscosity_pa_s`, `vapor_pressure_pa` (water), `upstream_pressure_pa` (6e5), `chamber_pressure_pa` (1e5) | Regime, flow and jet; flow over the chamber pressure |
| `/api/v1/injection/flashing` | `fluid` (nitrous_oxide), `upstream_pressure_pa` (4.5e6), `chamber_pressure_pa` (2e6), `upstream_temperature_k` (saturated), `hole_diameter_m` (1.5e-3), `hole_count` (1), `discharge_coefficient` (0.9) | Critical point, three flow models, flow over the pressure drop |
| `/api/v1/injection/swirl` | `mass_flow_kg_s` (0.1), `pressure_drop_pa` (1e6), `density_kg_m3`, `viscosity_pa_s` (LOX), `spray_half_angle_deg` (40), channel and length ratios, `transit_spread` (0.1, an assumption) | Geometry, steady flow, dynamic response over frequency |
| `/api/v1/injection/impinging` | `jet_diameter_m`, `jet_velocity_m_s`, `half_angle_deg`, liquid and gas properties; `second_jet_*` for an unlike doublet | Sheet, breakup, drop sizes; resultant and Rupe number |
| `/api/v1/injection/passage` | `fluid` (stated values), `passage_length_m` (0.068), `passage_diameter_m` (3.6e-3), `element_count` (42), flows, `inlet_pressure_drop_pa` (1e6) | Resonances, admittance over frequency, drop that removes the resonance |
| `/api/v1/injection/gas-post` | `fluid` (oxygen, or `stated`), `fluid_temperature_k` (700), `post_count` (19), `post_length_m` (0.10), `post_diameter_m` (0.012), `post_inlet` (`choked`, `plenum`), flows (8 of 10 kg/s), `chamber_radius_m` (0.10) | Mach number, resonances, admittance over frequency |
| `/api/v1/injection/gas-dome` | `fluid` (parahydrogen, or `stated`), `fluid_temperature_k` (60), `dome_volume_m3` (7.54e-4), `entrance_area_m2` (5.88e-3), `exit_area_m2` (2.98e-3), `passage_inertia_per_m` (2.66), flows (4.67 of 28.1 kg/s), `chamber_pressure_pa` (2.07e6) | Resonance of dome and annuli, admittance over frequency, largest response over the temperature of the gas |
| `/api/v1/injection/coaxial-flame` | `propellant_pair` (LOX_LH2 or LOX_CH4), `chamber_pressure_pa` (7e6), `mass_flow_kg_s` (5.56), `oxidizer_fuel_ratio` (4, methane 3.4), `element_count` (42), `oxidizer_temperature_k` (112), `fuel_temperature_k` (94, methane 250), `post_inner_diameter_m` (3.6e-3), `post_outer_diameter_m` (4.0e-3), `annulus_outer_diameter_m` (4.5e-3) | Length of the flame with the range of its constant, share of the oxygen burned over the distance, length over the width of the fuel gap |
| `/api/v1/acoustics/chamber-modes` | chamber as in `combustion-stability`; `gas_profile` (`uniform`, `layered`, `table`), `fuel_state` and `oxidizer_state` (`liquid`, `vapor`, `gas`, `stated`), `propellant_enthalpy` (`injected`, or `storage` with uniform gas), `sound_speed_factor` (1), `combustion_distribution` (`face`, `uniform`, `vaporization`), `combustion_length_m` (half the chamber), `response_model` (`constant`, `time_lag`, `vaporization`, `spray`, `table`, `injection`, `gas_post`), `flame_temperature` (`follows_pressure`, `fixed`), `absorber_type` (`none`, `helmholtz`, `quarter_wave`), `maximum_tangential_order` (1) | Every mode with frequency, growth rate and energy budget; the same without absorbers; the gas along the chamber; least stable mode |
| `/api/v1/acoustics/neutral-curve` | the chamber and absorber fields above, `tangential_order` (1), `relative_span` (0.06), `points` (41) | Smallest interaction index, its lag, and the neutral curve |
| `/api/v1/acoustics/nozzle-admittance` | `throat_radius_m` (0.05), `contraction_ratio` (3), wall angles and curvatures, `gamma`, `sound_speed_m_s`, `tangential_order`, `radial_index` | `rho c u'/p'` and the energy flux over frequency |
| `/api/v1/acoustics/limit-cycle` | `growth_rates_s` of 1L, 2L, … (2 to 40 values), `frequency_offsets_hz`, `fundamental_frequency_hz` (1600), `gamma` (1.2) | Amplitudes over the mean pressure, one period of the waveform |
| `/api/v1/acoustics/oscillation-branch` | `growth_rates_s` of 1L, 2L, … (2 to 16 values, harmonics damped), `fundamental_frequency_hz` (1050), `gamma` (1.2), `gain_table` | Every steady oscillation at this growth rate, the push that starts one, the growth rate below which none exists, the whole branch |
| `/api/v1/acoustics/pogo` | `structural_frequency_hz` (12.7), `modal_mass_kg` (4e4), `structural_damping_ratio` (0.01), `thrust_per_pressure_m2` (0.45), `chamber_time_constant_s` (0.002); for each of `oxidizer_` and `fuel_`: line, pump, resistance, inertance, bubbles, shapes of the mode, `accumulator_volume_m3` (0) and `accumulator_pressure_pa` (4e5) | Modes near the frequency of the structure with growth rate and damping, the damping that the structure needs, growth over the volume of an accumulator and over the frequency |

All fields, with units and defaults, are in the docstrings of the route
modules. Models, checks and limits: [INJECTOR_ELEMENTS.md](INJECTOR_ELEMENTS.md),
[COAXIAL_FLAME.md](COAXIAL_FLAME.md), [SCREECH.md](SCREECH.md), [ACOUSTIC_STABILITY.md](ACOUSTIC_STABILITY.md),
[NONLINEAR_OSCILLATIONS.md](NONLINEAR_OSCILLATIONS.md) and [POGO.md](POGO.md).

`gas_profile` is `uniform` unless stated, which keeps the answers of earlier versions. When a
propellant enters as a gas the response then carries the warning `uniform_gas`: transverse
modes come out too high in frequency and too stable. Three inputs are tables:

- `gas_table`: rows `[position_m, burned_fraction, density_kg_m3, sound_speed_m_s, velocity_m_s]`
  from the injector face to the end of combustion. Only ratios to the last row count.
- `response_table`: rows `[frequency_hz, gain, phase_deg]` of a flame transfer function; a delay
  has a negative phase. Every mode then carries `growth_rate_error_s`, the standard error that the
  scatter of the rows leaves. An error that all rows share is not in it. State it with `table_common_gain_error` (relative),
  `table_common_phase_error_deg` and `table_common_delay_error_s`, all standard uncertainties; the mode then carries
  their parts in `growth_rate_common_errors_s` and the sum in `growth_rate_total_error_s`. `growth_rate_error_basis` says
  which ones were stated. `table_accepted_error` (0.1) is the error of the fitted response that
  is accepted, over the largest gain; modes that decay so fast that it would be larger are not sought.
- `gain_table`: rows `[amplitude, growth_change_s]` from zero, the pressure amplitude of 1L over the chamber pressure and what its
  growth rate gains there.

`propellant_enthalpy="injected"` computes the burned gas from the propellants as they enter,
`"storage"` from the liquids in the tank. The answer names the choice and the enthalpy
(`propellant_enthalpy_rise_j_kg`). A gas with stated density and sound speed has no known enthalpy
and counts as stored.

```powershell
$body = @{ gas_profile = "layered"; absorber_type = "helmholtz" } | ConvertTo-Json
$reply = Invoke-RestMethod -Method Post -ContentType "application/json" -Body $body `
  -Uri http://127.0.0.1:8765/api/v1/acoustics/chamber-modes
$reply.data.modes | Format-Table name, frequency_hz, growth_rate_s
```

The aerodynamics and real-fluid routes are `/api/v1/real-fluid`,
`/api/v1/airfoil`, `/api/v1/wing`, `/api/v1/supersonic-body`,
`/api/v1/flat-plate`, `/api/v1/entry` and `/api/v1/launch-vehicle-aero`; their
models are described in [REAL_FLUIDS.md](REAL_FLUIDS.md),
[AERODYNAMICS_SUBSONIC.md](AERODYNAMICS_SUBSONIC.md),
[COMPRESSIBLE_ADVANCED.md](COMPRESSIBLE_ADVANCED.md),
[AEROTHERMODYNAMICS.md](AEROTHERMODYNAMICS.md) and
[LAUNCH_VEHICLE_AERODYNAMICS.md](LAUNCH_VEHICLE_AERODYNAMICS.md).

### Whole engine, propellants at their limits, walls and model errors

Six routes, one module each in `api/`. `{}` returns a worked case.

| Route | Main inputs (defaults) | Returns |
|---|---|---|
| `/api/v1/expander-engine` | `chamber_pressure_pa` (3.28e6), `fuel_flow_kg_s` (2.76), `oxidizer_flow_kg_s` (13.9), `jacket_heat_w` (8.142e6), `jacket_pressure_drop_pa` (1.5e6), both tanks, radii and widths of the impellers, `turbine_area_m2` (7.4e-4), drops of lines and injectors; characteristics as rows `[place, value]`: `fuel_pump_head`, `fuel_pump_efficiency`, `oxidizer_pump_head`, `oxidizer_pump_efficiency`, `turbine_efficiency` | Speed, powers, turbine and bypass flow, states along both propellants, the same over the heat of the jacket |
| `/api/v1/propellant-critical-flow` | `fluid` (oxygen), `temperature_k` (110), `pressure_pa` (2.5e6), `throat_diameter_m` (3e-3) | Largest flow with delayed boiling and in equilibrium, the state of the throat, the range that measured flows give, flow over the inlet pressure |
| `/api/v1/fluid-mixture` | mole fractions `methane` (0.92), `ethane` (0.05), `propane` (0.02), `nitrogen` (0.01), `oxygen` (0), `temperature_k` (112), `pressure_pa` (5e5) | State of one phase or the split into two, bubble and dew pressure over the temperature |
| `/api/v1/fluctuating-flame` | `oxidizer` (`oxygen`, `air`, `vitiated_air`), `fuel_temperature_k`, `oxidizer_temperature_k` (300), `pressure_pa` (7e6), `dissipation_1_s` (1000, 0 for equilibrium alone), `mixture_ratio` (6), `standard_deviation` of the hydrogen mass fraction (0.03), `find_extinction` (`false`) | Temperature and water over the mixture fraction, their means for the fluctuating mixture, the dissipation at which the flame goes out |
| `/api/v1/wall-life` | `wall_metal` (`narloy_z`, `ofhc_copper`, `amzirc_half_hard`), `channel_width_m` (1.69e-3), `rib_width_m` (1.27e-3), `strip_thickness_m` (0.89e-3), `pressure_difference_pa` (3.8e6), `hot_side_temperature_k` (800), `temperature_drop_k` (130), `jacket_temperature_k` (330), temperatures at the coldest moment (33), and for creep `hot_time_s` (0), `creep_rate_at_100_mpa_1_h` (0), `creep_exponent` (6.65), `rupture_table`: rows `[hours, stress_pa]` | Firings until the wall necks or cracks, share of creep in the damage, strain and thinning of one firing, the life of three metals over the temperature without creep |
| `/api/v1/model-error` | `comparison_table`: rows `[experiment, computed, measured, place]`, at most 400 and 150 if the error varies, `varying` (`false`), `computed_value` (12), `new_place` (0.5), `coverage` (0.95) | Range of the measured value in a new experiment, the share of values inside when each experiment is left out, scatter between and inside experiments |

Models, comparisons with measurements and limits: [ENGINE_BALANCE.md](ENGINE_BALANCE.md), [CRYOGENIC_CRITICAL_FLOW.md](CRYOGENIC_CRITICAL_FLOW.md),
[FLUID_MIXTURES.md](FLUID_MIXTURES.md), [TURBULENT_COMBUSTION.md](TURBULENT_COMBUSTION.md), [WALL_LIFE.md](WALL_LIFE.md) and [MODEL_ERRORS.md](MODEL_ERRORS.md).

## Near-throat Hall approximation (Python only)

`HallThroatModel(throat_radius_m=..., throat_curvature_radius_m=..., gamma=...,
axisymmetric=...)` supplies geometry/gas assumptions for
`evaluate_hall_throat(model=..., axial_parameter=..., radius_fraction=...,
radial_basis='throat', order=2)`.
`locate_hall_sonic_point(model=..., wall_fraction=..., order=2)` returns the
retained polynomial's sonic root with outward parameter, function, x and
radius bounds. Results retain nonlinear PDE/slip defects and explicit display
loss. This is an approximation with no physical error bound or complete
sonic-to-MOC startup; see [Hall review](HALL_THROAT_REVIEW.md).

## Interior characteristic intersection (Python only)

`solve_moc_field(axis_result=..., inlet_points=..., wall_segment=...,
marching_steps=...)` now assembles the local kernels across a vertical
supersonic inlet from axis to finite straight wall. `MocFieldInputs` and
`MocFieldResult` retain both staggered fronts, complete cell audits, relative
mass flux, cell imbalance and separate solved/unenforced residual diagnostics.
It needs existing supersonic axis history; it supplies no sonic initialization
or nozzle optimization and is not wired to the HTTP designer. See the
[field review](MOC_FIELD_REVIEW.md).

`solve_moc_axis_departure(axis_result=..., minus_parent=...)` carries an owned
axis-boundary result into the first off-axis point. Gamma and geometry mode
are inherited from the axis result. Cylindrical flow uses a second-order
radial Taylor relation and C- compatibility; the separately exposed
`averaged_plus_compatibility_defect` is not an enforced equation. Planar
flow retains the two-family interior process. Inputs/results are
`MocAxisDepartureInputs` and `MocAxisDepartureResult`. This local process is
not connected to the HTTP designer; see the [departure review](MOC_AXIS_DEPARTURE_REVIEW.md).

`solve_moc_axis_point` additionally takes `incoming` and exactly two
`axis_history` states. `solve_moc_wall_point` takes `incoming` and a
`MocWallSegment`; its accepted x is in `(x0,x1]`. Their owned
`MocBoundaryResult` includes signed normalized source diagnostics and always
retains false full-nozzle/physical qualification flags. These local boundary
processes are not yet connected to the HTTP nozzle designer; see the
[boundary review](MOC_BOUNDARY_REVIEW.md).

Python geometry also exposes `MocFlowPoint`, `MocUnitInputs`, `MocUnitResult`
and `solve_moc_interior_point` for a separately verified interior C+/C-
intersection. It accepts planar or axisymmetric equations with explicit
positive-radius restrictions for the latter. Owned results expose raw versus
coordinate-rounding-adjusted equation residuals and never claim full nozzle
or physical qualification. This kernel is not connected to the current HTTP
MOC nozzle generator; its construction findings remain open. See the
[unit-process review](MOC_UNIT_PROCESS_REVIEW.md).

## Flow through a nozzle contour

`POST /api/v1/nozzle-contour` returns `exit_flow`, the inviscid axisymmetric flow
through the contour: its vacuum specific impulse over that of one-dimensional flow
(`divergence_efficiency`), the mass-averaged exit Mach number (`mean_exit_mach`), the
values at 10, 50 and 90 % of the exit radius (`exit_samples`), the exit Mach number at the
wall, the mean exit angle, the exit profile and the total pressure lost in shocks. The fields
that end in `_error` bound the error of the grid and nothing else. Version 0.12 removed the exit
Mach number on the axis, `exit_mach_axis`, which did not converge with the grid.
`estimated_divergence_efficiency` repeats the efficiency. If the flow behind an internal
shock becomes subsonic, both are null and `exit_flow_note` says why. With
`contour="rao"` and `optimize_angles="true"` the two wall angles are those with the
most thrust for the length, returned as `throat_angle_deg` and `exit_angle_deg`.
Model and checks: [NOZZLE_CONTOUR_FLOW.md](NOZZLE_CONTOUR_FLOW.md).

## Sampled geometry exports (contour model metadata 2.1)

With `include_exports=true`, `/api/v1/nozzle-contour` returns CSV/SVG/DXF/STL
text and `exports.step`, a solid with smooth surfaces for CAD programs ([EXPORTS.md](EXPORTS.md)).
`step_wall_thickness_m` gives this solid a wall of this thickness at right angles to its inside;
without it the solid is the gas inside. A wall whose outside would fold at a bend is refused
with the code `wall_folds`.
The answer also has owned consumed `inputs`, `coordinate_unit="m"`,
`mesh_role="closed_fluid_domain_visualization"`, `serialization_policy`, and
actual false `manufacturing_qualified`/`physical_model_qualified` flags. CSV,
DXF and STL preserve binary64 numbers with 17 significant digits. Reopening a
Python `ContourExportBundle` requires retained inputs and replays every file.
Legacy four-text-only construction cannot establish this replay contract.
STL carries no standardized units: select metres in the receiving application.
It represents the closed sampled fluid domain, with no nozzle wall thickness.
SVG independently scales axes; it is not a manufacturing drawing. Contour
construction and MOC flow findings remain open; see [geometry review](GEOMETRY_REVIEW.md).

## Perfect-gas duct and shock calculations

`POST /api/v1/duct-flow` accepts a local `mach` for either `model="fanno"`
or `model="rayleigh"`. To recover Mach from a choking margin, supply
`input_kind`, `value`, and `branch="subsonic"` or `branch="supersonic"`.

| Model | Inverse `input_kind` | Dimensionless input |
|---|---|---|
| Fanno | `friction_parameter_to_sonic` | Remaining Darcy friction parameter `f_D L*/D` |
| Rayleigh | `stagnation_temperature_deficit_fraction` | Remaining stagnation temperature rise `(T₀* − T₀) / T₀*` |

Both branches give Mach 1 at a zero margin. A margin at or above the
finite branch asymptote returns HTTP 400. The Rayleigh result includes the
temperature margin for forward and inverse inputs.

Both shock endpoints return `stagnation_pressure_loss_fraction` in addition
to `stagnation_pressure_ratio`. Use the loss fraction to resolve weak-shock
losses when the pressure ratio rounds to one.

## Gas-phase combustion

`POST /api/v1/combustion` accepts one or more gas streams with individual
temperatures. For each stream, specify either `moles` by species or
`mass_kg` with a normalized `composition` and a `basis` of `mole` or
`mass`. Use exactly one pressure or volume constraint.

| Constraint | Prescribe heat to find temperature | Prescribe temperature to find heat |
|---|---|---|
| `pressure_pa` | HP using total enthalpy | TP using total enthalpy |
| `volume_m3` | UV using total internal energy | TV using total internal energy |

Use `heat_transfer_j` for net heat into the system or use
`outlet_temperature_k` to calculate the required heat transfer.
Omit both fields for an adiabatic calculation. Positive heat enters the
system and negative heat leaves it.

```json
{
  "pressure_pa": 101325,
  "streams": [
    {"temperature_k": 320, "moles": {"CH4": 1.0}},
    {"temperature_k": 500, "moles": {"O2": 2.0, "N2": 7.52}}
  ]
}
```

The default `product_set="standard"` includes atomic nitrogen and NO.
`core` uses the original ten species. `extended` adds NO₂, N₂O, HO₂ and
H₂O₂ and has a common local fit range of 300–6000 K for inventories that
support these species. An explicit `candidate_species` list can define
another product set. `POST /api/v1/species` with `{"extended": true}`
lists the available gases and their source ranges.

The result includes each inlet's molar inventory and both energy totals,
the equilibrium product state, signed heat, and mass, element, state and
energy closure evidence. For prescribed outlet temperature, the energy
balance determines heat and the reported independent residual is the
temperature error. Select `provider="cea"` to use a configured NASA CEA
installation with the same inlet energy balance.

### Finite-rate reactor

`POST /api/v1/combustion/finite-rate` integrates the packaged GRI-Mech 3.0
gas-phase mechanism through Cantera 3.2. Install the optional backend with
`python -m pip install ".[kinetics]"`. The chemistry capabilities
endpoint reports its availability.

Supply normalized `composition`, `temperature_k`, `pressure_pa` and
strictly increasing positive `sample_times_s`. The response also
includes the state at zero. Set `constraint` to `constant_volume`
(default) or `constant_pressure`, and `thermal_mode` to `adiabatic`
(default) or `isothermal`. The optional `basis` defaults to `mole`.

The reactor is homogeneous and closed. Its state and energies are
reported per kilogram. Isothermal heat is cumulative from the initial
state. Each result records the mechanism digest, Cantera version,
requested solver tolerances, integrator step count, and maximum
conservation residuals across the samples. The packaged mechanism's
shared thermodynamic temperature range is 300–3000 K.

## Steady design chain

Six routes size one engine branch in steady state (model metadata version 1.0;
equations, refusal codes and limits in `DESIGN_CHAIN.md`). All inputs are SI.
No field has a default: a missing required field is an `InputError` naming it,
and an out-of-domain value is refused, never clamped. The thrust-chamber, injector
and chamber responses also carry a top-level `warnings` list.

- `POST /api/v1/design/thrust-chamber`: `propellant_pair`, `chamber_pressure_pa`,
  `oxidizer_fuel_ratio`, `area_ratio`, exactly one of `vacuum_thrust_n` or
  `mass_flow_kg_s`, `characteristic_velocity_efficiency`,
  `thrust_coefficient_efficiency`, `contraction_ratio`, `characteristic_length_m`,
  `convergent_half_angle_deg`, `element_count` (whole number); optional
  `oxidizer_temperature_k` and `fuel_temperature_k`. Returns `chamber` (flows and
  geometry), `ideal` performance, the combustion `gas` and the `propellants` at the
  injector, whose `state` is null without a temperature or an equation of state.
- `POST /api/v1/design/injector-orifice`: `mass_flow_kg_s`, `density_kg_m3`,
  `pressure_drop_pa`, `discharge_coefficient` (0 < Cd <= 1); optionally one of
  `hole_count` (whole number) or `hole_diameter_m`. Returns `sizing` and
  `holes` (null without a split), including the whole-hole pressure drop.
- `POST /api/v1/design/chamber-geometry`: `throat_area_m2`,
  `characteristic_length_m`, `contraction_ratio`, `convergent_half_angle_deg`.
  Returns `geometry`; a convergent larger than `L* At` is refused with
  `convergent_exceeds_chamber_volume` and the smallest admissible `L*`.
- `POST /api/v1/design/tank-geometry`: `shape` (`sphere` or `cylinder`),
  `liquid_mass_kg`, `density_kg_m3`, exactly one of `ullage_fraction` or
  `ullage_volume_m3`; a cylinder also needs `dome_height_ratio` and exactly one
  of `diameter_m` or `total_length_m`; optional `envelope_diameter_m` and
  `envelope_length_m`. Returns `volumes` and `geometry`.
- `POST /api/v1/design/propellant-budget`: `mass_flow_kg_s`, `burn_time_s`,
  `reserve` and `boiloff` terms, an `allowances` list (may be empty) and a
  `residual` statement (`mode` = `expulsion_efficiency`, `residual_mass` or
  `unresolved`). A term is `{"key", "status", "value"?, "reason"?}` with
  `status` `resolved`, `not_applicable` or `unresolved`; only a resolved term
  has a value, and the others need a reason. Totals that depend on an
  unresolved term are null; the known lower bounds are returned beside them.
- `POST /api/v1/design/feed-network`: `mass_flow_kg_s`, `density_kg_m3`,
  optional `viscosity_pa_s` (absent means unknown, and pipes are unresolved),
  `components` (each with `kind` and exactly that kind's inputs),
  `chamber_pressure_pa`, `injector_pressure_drop_pa`, a `ledger` of terms keyed
  `cooling_jacket`, `dynamic_head`, `margin` or `other`, and optional
  `tank_pressure_pa`. Returns `feed` and `closure`; a ledger `dynamic_head` next
  to a final `velocity_head` component is refused as `double_counted`.
