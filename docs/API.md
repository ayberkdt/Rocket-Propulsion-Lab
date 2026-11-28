# JSON API guide

All calculations use `POST /api/v1/...` with a JSON object. Success returns:

```json
{
  "data": {"mach": 2.0},
  "meta": {
    "model": "perfect-gas isentropic relations",
    "version": "1.0",
    "assumptions": ["calorically perfect gas"],
    "units": {"mach": "1"}
  }
}
```

Failures use a stable `error` object. Input/domain errors are HTTP 400,
optional feature errors HTTP 501, and convergence failures HTTP 422.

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

