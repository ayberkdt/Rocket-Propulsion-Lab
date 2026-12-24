# KIT telemetry replay

> A worked example, not a general model: the drawing, the instruments and some constants belong to one test rig. The code is in
> `rocket_propulsion.examples.kit_water`. The comparison is closed; its [final report](../validation/kit_water/REPORT.md) says where
> the model agrees with the measurement and where it does not.

Use **Heat transfer → Example: KIT measurement replay** to compare a recorded run with the
electrically driven KIT model. The panel accepts a JSON request with the data
embedded or a JSON settings file paired with a normalized CSV. The application
uses the local `POST /api/v1/kit-water-replay` route. Python callers can use
`replay_kit_water`. Install the `wall-layers` extra before using the solver.

The [synthetic example](../verification/kit_water_replay/synthetic-input.json)
opens directly in the workbench. It contains known simulated measurement offsets
and is identified as synthetic in the report. The example exercises the channel
mapping and statistics. Apparatus validation requires a measured KIT run.

## Input and channel names

Provide `duration_s`, a `source` label and a contact resistance setting.
Use `heater_contact_resistance_m2_k_w` for a shared value or
`heater_contact_resistances_by_sector_m2_k_w` for six values in the same
order as the power channels. Each value applies to both pieces of the sector.
The replay records the supplied resistance setting under `settings`.
An optional `heater_separator_conductance_w_k` adds heat exchange between
adjacent aluminum sectors. Diagnostic frames include signed flows in
`modeled_separator_heat_flow_by_interface_w`, in order 1→2 through 6→1.
Set `heater_separator_heat_capacity_j_k` to include separator storage. Its
energy appears at comparison start and in diagnostic frames and contributes
to the model energy balance over calorimetry intervals. With storage active,
diagnostics also separate the input to each plate from the flow received by
its next sector.
Set `heater_axial_conductance_w_k` to model direct heat exchange between the
two bodies in each sector. It defaults to zero. Diagnostic frames then include
`modeled_axial_heat_flow_by_sector_w` in sector order, with positive values
indicating heat transfer downstream.

`heater_axial_cells_per_piece` and `heater_aluminum_conductivity_w_m_k`
enable the same axial aluminum mesh as in direct runs. When resolved,
`settings.heater_axial_cell_centers_m` gives axial positions from the nickel
inlet. Diagnostic frames provide `modeled_heater_axial_cell_temperatures_k` and
`modeled_contact_power_by_axial_cell_w` in that order, with six sectors per
cell. A heater piece temperature channel continues to compare against the
mean over that piece.
[Electrical heater geometry and separator model](KIT_WATER_RIG.md#electrical-heater-input)

For the bores shown in Fig. E.7, enter both piece orientations, for example
`"heater_thermocouple_datum_edges": ["upstream", "downstream"]`.
`settings.heater_thermocouples` reports the four axial positions and
`modeled_heater_thermocouple_temperatures_k` reports their temperatures in
diagnostic frames. The configured first-order response works with bore
channels as well as piece-average channels.
In two-layer runs `heater_thermocouple_radii_m` optionally supplies each
installed bore tip radius. The reported bore locations then include
`radius_from_axis_m` and replay predicts the radial and axial observation
before applying the sensor response.
[Heater thermocouple geometry](KIT_WATER_RIG.md#heater-thermocouples)

Use `heater_exterior` to account for geometry-based convection, radiation
and optional radial insulation. Diagnostic frames then report
`modeled_heater_exterior_surface_temperatures_k` and
`modeled_heater_exterior_heat_loss_by_axial_cell_w` from inlet to outlet,
with six sectors per cell. With insulation storage enabled, diagnostic
frames also report `modeled_insulation_temperatures_k`,
`modeled_heat_into_insulation_by_axial_cell_w`, and
`modeled_stored_insulation_energy_j`. Modeled calorimetry includes the
outward exchange in ambient energy and the change in jacket energy
in modeled storage. Diagnostic frames provide one
`modeled_exterior_convection_coefficients_w_m2_k` value per axial heater
cell. [Exterior heat balance](KIT_WATER_RIG.md#heater-exterior-heat-transfer)

With a resolved heater radial model, replay settings include
`heater_radial_resistance`. Diagnostics report
`modeled_aluminum_bore_temperatures_k` on the aluminum side of the nickel
contact pad, in axial cell and sector order. `heater_radial_model: "two_layer"`
additionally reports `heater_radial_storage` and
`modeled_heater_radial_layer_temperatures_k`.
[Radial heater conduction](KIT_WATER_RIG.md#heater-radial-conduction)
Additional settings include `inlet_pressure_pa`, `initial_temperature_k`,
`heater_capacity_per_sector_j_k`, `heater_ambient_conductance_per_sector_w_k`,
`ambient_temperature_k`, `ambient_heat_transfer_coefficient_w_m2_k`, and the
transient mesh and time settings. By default the simulation starts with a
uniform temperature equal to the first active inlet sample. Use the measured
uniform initial temperature if it differs. The replay initializes both the
water inventory and solid temperatures from this uniform value.

Send `initial_temperature_profiles` to initialize the bulk water, nickel or
heater bodies from supplied temperatures. With prehistory, the profiles apply
at the beginning of that prehistory. Temperature-indication models default to
their corresponding initialized physical temperature, including any configured
mount contribution. The sensor indication can still be initialized separately.
[Temperature profile format](KIT_WATER_RIG.md#initial-temperatures)

The optional `unheated_ambient_heat_transfer_coefficients_w_m2_k` pair gives
the effective upstream and downstream exterior coefficients. Replay applies
both against the shared ambient temperature and includes the resulting exchange
in the modeled energy loss. [Unheated exterior boundary](KIT_WATER_RIG.md#unheated-exterior-heat-exchange)

Use optional `nickel_dimensions` to replay the instrumented tube with measured
diameters. The telemetry power channels retain their recorded values in watts.
The default `nickel_wall_profile="drawn"` uses the end stubs and shoulders for
the nickel energy balance. Use `"uniform"` to replay with a constant wall thickness.
[Dimensions and thermocouple geometry](KIT_WATER_RIG.md#geometry-and-observations)

Set `angular_mixing_model` to `kit_buoyancy` to use the optional directional
screen for lower-half electrical heating. The replay follows contact heat
through switch-off and reports the selected model in `settings`. Its default
is `uniform_film`.
[Electrical heater model and calibration conditions](KIT_WATER_RIG.md#electrical-heater-input)

Set `angular_mixing_model="specified_ratio"` and supply
`angular_fluid_mixing_ratio` between 0 and 1 to apply a fixed coefficient to
the replay of the recorded power channels. Choose the coefficient from
calibration or for a sensitivity comparison. The replay reports it under
`settings` and reports the applied value by plane when diagnostics are enabled.

### Recorded operating history

Set `prehistory_duration_s` to replay the recorded inlet temperature, mass flow
and electrical power channels before the comparison starts. The default of
zero starts the physical solve at comparison time zero. With a setting of 32 s,
the solve starts at aligned time −32 s and advances continuously through time zero.
Each driver requires one aligned sample at or before that earlier start.
`initial_temperature_k` refers to that earlier state. Its default comes from the
inlet sample active at that time.

Only measurements at aligned times 0 through `duration_s` contribute to residuals.
Earlier measurements are counted outside the comparison window. The report records
the calculated outlet temperature and the stored energies of the water, nickel and
aluminum at comparison time zero in `comparison_start_state`. Stored energy is
relative to the uniform state used to start the physical solve. The synthetic
example demonstrates a heater pulse that ends before the comparison.
[Replay V&V](../verification/kit_water_replay/summary.md)

The request takes `samples`, an array of objects containing `time_s`, `channel`,
`value` and optional positive `expanded_uncertainty`. An equivalent `telemetry_csv`
string or a CSV file uses the header `time_s,channel,value,expanded_uncertainty`.
Omit the last column or leave individual cells empty if no expanded uncertainty
is available. Values and uncertainty use the units in the channel name.

| Channel | Unit | Use |
| --- | --- | --- |
| `water.inlet_temperature_k` | K | Required input |
| `water.mass_flow_kg_s` | kg/s | Required input |
| `heater.1.power_w` through `heater.6.power_w` | W | Six sector totals, including idle channels |
| `heater.2.piece.1.power_w` | W | One of twelve axial piece inputs. Use all six sectors and both pieces, including idle channels. |
| `heater.exterior.air_temperature_k` | K | Optional air temperature at the exterior heater boundary. |
| `heater.exterior.radiating_temperature_k` | K | Optional effective radiating temperature at the exterior heater boundary. |
| `water.outlet_temperature_k` | K | Bulk temperature at the modeled nickel outlet |
| `water.mixed_outlet_temperature_k` | K | Bulk temperature at the probe after the static mixer. Requires `outlet_hold_up_volume_m3`. |
| `pm.9.90.junction_temperature_k` | K | Embedded thermocouple at PM9, 90°. Use any documented plane and a listed angle. |
| `heater.2.piece.1.temperature_k` | K | Sector 2, upstream aluminum piece. Pieces 1 and 2 refer to upstream and downstream halves. |
| `heater.2.piece.1.bore.b.temperature_k` | K | Sector 2, upstream piece, drawn heater bore B–B. Bores `b` and `e` require `heater_thermocouple_datum_edges`. |
| `heater.exterior.skin_mid.temperature_k` | K | Exposed heater surface at the installed probe named `skin_mid`. Requires `heater_exterior` and a location in `heater_exterior_probes`. |
| `pressure.heated_span_pa` | Pa | Physical heated-span pressure drop |
| `pressure.nickel_span_pa` | Pa | Physical full nickel-span pressure drop |
| `pressure.raw_taps_pa` | Pa | Tap differential before experimental correction. Requires both pressure adapters. |
| `pressure.reduced_nickel_span_pa` | Pa | Virtual nickel differential with the reference unheated nickel straight loss removed. |
| `pressure.reduced_taps_pa` | Pa | Virtual workbook-style tap differential with the reference nickel and stainless straight losses removed. Requires both pressure adapters. |

PM4, PM6, PM8, PM9 and PM10 accept angles 0° through 330° in 30° increments.
PM1, PM2, PM3, PM5 and PM7 accept 90° and 270°.
[Rig geometry](KIT_WATER_RIG.md#geometry-and-observations)

### Recorded heater surroundings

Use either or both exterior temperature input channels with
`heater_exterior`. Each channel used needs a sample at or before the
solver start, including prehistory. The channels use the same clock
offsets and `maximum_input_hold_s` check as the recorded power. Each
measurement applies from its aligned timestamp until the next sample
on that channel. The settings list the channels used and diagnostics
report the air and radiating temperatures applied at each sampled frame.

The air channel drives the exterior's convection and its air properties
in still-air mode. The radiating channel drives gray-surface radiation.
Use the equivalent radiating temperature of the surfaces seen by the
heater. When a channel is omitted, the air uses `ambient_temperature_k`
and radiation uses `heater_exterior.surroundings_temperature_k` if supplied.
With no radiating input or fixed radiating temperature, radiation
uses the current heater air temperature. The nickel tube and the outlet
mixer use the run-wide ambient setting.
[Heater exterior balance](KIT_WATER_RIG.md#heater-exterior-heat-transfer)

### Exterior surface probes

Register contact temperature sensors at their measured locations in
`heater_exterior_probes`. The identifier in the settings must match the
identifier in the recorded channel `heater.exterior.<id>.temperature_k`.
Use a lowercase letter followed by lowercase letters, digits or underscores.
For example, this location is 0.38 m from the upstream face of the second
piece in sector 2.

```json
{
  "heater_exterior_probes": {
    "skin_mid": {"piece": 2, "sector": 2, "from_piece_upstream_face_m": 0.38}
  }
}
```

Replay reads the outermost surface, either bare aluminum or the outside
of the insulation. The probe location stays in metres when the heater
mesh changes. The model interpolates between cell centres within the
specified piece and uses the nearest cell centre at a piece edge.
Probes on either side of a piece joint therefore retain their own piece
identity. Record the timestamp and temperature in kelvin with the same
clock alignment rules as PM9 and heater power. The standard sensor
response settings apply to these channels at every integration step,
including prehistory.
[Exterior heat balance](KIT_WATER_RIG.md#heater-exterior-heat-transfer)

Use one heater power format for each recording. Sector totals split evenly.
Piece channels drive the corresponding aluminum body. Each required power
channel needs a value at or before replay start, including prehistory. The
settings report the selected format. Replay diagnostics preserve a change
in allocation at constant total watts and include piece command and contact
powers at each sampled time. [Axial power-allocation V&V](../verification/kit_water_heater_pieces/summary.md)

Pressure uses positive upstream
minus downstream sign. A pressure observation must refer to the same span as
its channel. For either tap channel supply `pressure_taps.upstream_adapter` and
`pressure_taps.downstream_adapter`. Each adapter requires
`tap_bore_diameter_m` and `straight_length_m` and can also include
`absolute_roughness_m` and `local_loss_coefficient`. The raw tap model adds these
losses and area-change static heads to the instantaneous nickel pressure drop.
This pressure calculation is quasi-steady and has no pressure-sensor dynamics.

Set `pressure_friction_model` and, for Colebrook, `nickel_absolute_roughness_m`
to choose the nickel friction closure. Replay records both settings. For
a reduced pressure channel with a configured sensor response, replay filters
the underlying differential first, then removes the reference straight
losses at the observation time. The inertia option uses the physical span
that feeds the channel.
[Pressure calculation and reduction](KIT_WATER_RIG.md#flow-ramps-and-inertial-pressure)

## Post-mixer outlet

The KIT apparatus uses a static mixer followed by three outlet thermocouples.
For an observation made there, use `water.mixed_outlet_temperature_k` and
specify `outlet_hold_up_volume_m3` in the JSON settings. The volume is the actual
liquid space from the modeled nickel outlet to the measurement plane, including
any connecting fittings and the space around the mixer insert. The archive does
not provide the installed liquid volume. The 250 mL in the synthetic fixture is
an illustration. [KIT thesis, §3.1](https://publikationen.bibliothek.kit.edu/1000171445/153051136) · [NOV mixer documentation](https://www.nov.com/products/km-mixers)

The reduced-order observation model treats that volume as adiabatic plug
transport of the mixed bulk enthalpy. It uses the reference water density to
calculate the inventory. Each internal integration step advances the displaced
mass using the recorded flow, and interpolates the nickel outlet history in
that mass coordinate. The path begins at the initialized nickel outlet temperature
and carries through any prehistory. The model omits heat exchange and residence
time spread within the installed path.

With `limited_remap` or `superbee_remap` as the `advection_scheme` and
`outlet_temperature_model="advected_face"`, both remap half-steps deliver
the same ordered enthalpy parcels used by the nickel energy balance. The
post-mixer path displaces those parcels by their mass, preserving each parcel's
enthalpy integral and any jumps across parcel boundaries. At sample times, the
nickel channel reports the trailing parcel at the exit. The sensor response
still integrates the indicated temperature using the internal time steps.
[Outlet transport V&V](../verification/kit_water_outlet_observation/summary.md)

The optional axial dispersion model applies inside the nickel tube. Set
`axial_thermal_diffusivity_m2_s` for a constant coefficient or
`axial_dispersion_model="taylor"` for the long-pipe tracer sensitivity.
Diagnostic frames report the diffusivity used for the preceding solver step,
with the initial value at the start. [Water heat dispersion](KIT_WATER_RIG.md#axial-water-heat-dispersion)

The output `outlet_transport` records the supplied liquid volume, the calculated
inventory, its residence time at the first recorded flow, and the physical
post-mixer temperature at comparison time zero. Apply the optional sensor
response to the new channel to compare the indicated temperature. The original
nickel outlet channel and its energy balance remain separate.

#### Mixer thermal storage

Supply `outlet_mixer` together with the installed liquid volume to model
heat storage and exchange between the nickel outlet and the measurement
plane. Required entries are `metal_heat_capacity_j_k` and
`water_to_metal_conductance_w_k`, both for the whole path. Optional entries
are `metal_to_ambient_conductance_w_k`, `axial_cells` (1–24, default 6),
`initial_water_temperature_k`, and `initial_metal_temperature_k`. The
initial water defaults to the nickel outlet at simulation start and the
initial metal defaults to the mixer water. Prehistory advances both states.
The room uses `ambient_temperature_k`.

Each axial cell stores water enthalpy and metal sensible heat. The solver
uses the actual mass and enthalpy transferred by the nickel time step and
solves advection, water–metal exchange and metal–ambient exchange together.
The cell count controls the amount of residence-time spread represented by
the model. The installed liquid volume, thermal capacity and exchange
conductances require independent measurements or estimates. The catalogue's
mixer identifier gives the hardware family and element count, while the
model cells represent a reduced axial balance.

`outlet_transport` reports mixer states at comparison start and finish.
Mixing-path enthalpy terms are relative to its initial water enthalpy.
`include_diagnostics` adds `outlet_mixer_state` at aligned observations.
With calorimetry enabled, a matched `post_mixer_model` balance includes
the tube and mixer over the accepted post-mixer observation intervals.
[Outlet pulse V&V](../verification/kit_water_outlet_mixer/summary.md)

## Temperature sensor response

Add `temperature_sensor_response` to the JSON settings for any recorded outlet,
embedded junction, heater body, heater bore or exterior temperature channel.
Supply a positive, independently
characterized time constant for the installed sensor. The synthetic fixture illustrates
an effective 2 s time constant.

```json
{
  "temperature_sensor_response": {
    "pm.9.90.junction_temperature_k": { "time_constant_s": 2.0 }
  }
}
```

An optional `initial_temperature_k` initializes the indicated temperature for the
selected sensor at the start of the physical solve, including any prehistory.
Otherwise the indicated temperature starts at the sensor equilibrium for
the modeled temperature at its observation location.
The first-order model advances on each internal solver step using
the linear equilibrium temperature trace between the endpoints. A clock offset aligns
timestamps before comparison. The sensor response models the rise and decay of the
indicated temperature. Channels without a response setting use the physical output.
Embedded junctions can show more complex responses, so the first-order approximation
needs an independent calibration in the installed configuration.
[Contact sensor experiment, Eq. (1)](https://doi.org/10.3390/s24061741) · [Embedded thermocouple analysis](https://www.andrew.cmu.edu/user/yr25/RabinPublications/Rabin_Pub222.pdf)

For a sensor with a characterized thermal connection to its mount, supply
`mount_conductance_fraction` in `[0, 1)` and a constant positive
`mount_temperature_k`. The fraction is the mount conductance divided by the
sum of the mount and measured-object conductances. The balance sets the
equilibrium to `(1 - fraction) × physical_temperature + fraction × mount_temperature`.
The time constant describes the installed sensor with both paths active.
The fraction defaults to zero. The mount terms affect the indicated
temperature only. The values inferred in the Liège comparison apply to
that data analysis and require independent characterization for KIT.
[Contact thermal-resistance model](https://doi.org/10.1299/transjsme.18-00216) · [Liège holdouts](../verification/water_pipe_ulg/summary.md#pipe-temperature-sensor-response-on-held-out-experiments)

## Differential-pressure sensor response

Set `pressure_sensor_response` on a measured pressure channel to apply an
independently characterized second-order differential response. For example,
`{"pressure.nickel_span_pa": {"natural_frequency_hz": 1.25, "damping_ratio": 0.25}}`
defines the settings used in the synthetic step verification. An optional
`initial_pressure_pa` supplies the initial indication. The default is the
physical pressure difference at the simulation start. An optional
`initial_pressure_rate_pa_s` supplies the initial indicated derivative,
which defaults to zero. The response carries through the replay prehistory.

An optional `transport_delay_s` uses the independently measured delay of
the installed pressure line. Its default is zero. The delay acts on the
physical pressure after the acquisition clocks have been aligned. Until
the first signal arrives, the instrument sees the initial physical input.
Pressure steps retain their discontinuity when they arrive between solver
substeps.

The equilibrium indication follows the physical pressure difference selected
by `pressure_observation_model`. The indicated value `y` obeys
`y″ + 2 ζ ω y′ + ω² y = ω² Δp`, with `ω = 2π × natural_frequency_hz`.
The solver advances the instrument states
on every integration substep with a linear input between its endpoints.
At a flow or inertia step the physical pressure can change instantaneously
and the instrument states remain continuous. The report includes both
traces and their residual statistics. A differential response assumes a
single effective instrument transfer from physical pressure difference to
indication. Differing impulse-line responses to common-mode pressure require
separate pressure inputs and instrument characterization.
[Water-filled transducer dynamics experiment](https://doi.org/10.1007/s00348-024-03854-5)

### Matched impulse-line geometry

Set `pressure_impulse_line` on a measured `pressure.raw_taps_pa` or
`pressure.reduced_taps_pa` channel to model two matching water-filled
lines between the taps and detector. Supply `length_m` and
`inner_diameter_m` for each matching leg through one shared configuration.
Optional inputs include `liquid_temperature_k`, `axial_cells` (1–32),
`viscous_radial_modes` (0–16),
`terminal_liquid_volume_m3` and `trapped_gas_volume_m3` per leg, and the
shared differential `diaphragm_compliance_m3_pa`. The trapped gas uses
`gas_compression_exponent` (default 1) and the run's absolute reference
pressure to compute small-signal compliance.

The finite volumes carry water inertia, laminar flow resistance and
compressibility. Use a measured `effective_wave_speed_m_s` or provide both
`wall_thickness_m` and `wall_youngs_modulus_pa` to apply the elastic-tube
wave-speed approximation. The rigid default uses the water sound speed.
With matching lines, common-mode pressure cancels and the differential
terminal load includes both sides of the diaphragm. The dynamic solver
advances the pressure and flow states during every replay substep. For
a reduced tap channel the current adapter reduction is applied after
the predicted transmission.

`upstream_sections` and `downstream_sections` are ordered from the tap
toward the detector and describe the straight round segments before and
after the main tube. Each object requires `length_m` and
`inner_diameter_m`. It accepts `axial_cells` (default 2) and the same wave
speed or wall-property options as the main tube. Use up to 40 axial cells
across the full path. Each interface shares one pressure node and
conserves volume flow. The reported travel time is the sum of each
segment's length divided by its wave speed. The effective speed is the
total length divided by this travel time.

For each section, `instantaneous_wall_area_compliance_m2_pa` specifies
the immediate change in internal cross-sectional area per pascal of
transmural pressure. It is an alternative to the section's elastic
wave-speed or Young's modulus inputs. Supply up to four `wall_creep_terms`
with `area_compliance_m2_pa` and `retardation_time_s` to describe the
additional delayed area change. For a pressure step each contribution
approaches its relaxed area change exponentially. The fluid continuity
equation accounts for the corresponding changing wall volume during
each replay step. Use the high-frequency wave speed if retardation is
enabled with `effective_wave_speed_m_s`.

`line_compliance_m3_pa` describes instantaneous fluid and wall storage.
Add `retarded_wall_compliance_m3_pa` for the relaxed line compliance.
Both values describe the line before adding terminal loads. Use
pressure–area creep measurements taken at the installed tube's operating
temperature and pressure to determine the wall terms.

Use one response description per channel. With `viscous_radial_modes`
equal to zero (default), the model applies steady Poiseuille resistance.
With a positive value, the model resolves transient laminar wall shear
using the circular-tube Womersley impedance. Each mode relaxes at a rate
set by kinematic viscosity, radius and a Bessel root. One relaxation
represents the omitted fast modes using their two exact low-frequency
impedance moments. The zero-frequency resistance remains Poiseuille.
Increase axial resolution and the modal count to check convergence over
the measurement bandwidth.

The geometric model assumes uniform sections and linearized compliance.
Abrupt transitions impose pressure and volume-flow continuity. Local
three-dimensional losses and transmitter electronics need independent data. Replay reports
the derived line properties and both the tap and indicated pressures.
[Impulse-line V&V](../verification/kit_pressure_impulse_line/summary.md) · [Transmitter impulse-piping manual](https://www.emerson.com/is/content/emerson/en/measurement-instrumentation/technical/products/pressure/documents/doc-rosemount-3051s-00809-0100-4801.pdf#page=60)

### Separate upstream and downstream lines

To model unequal pressure legs, use a pair object in the selected
`pressure_impulse_line` channel with `upstream` and `downstream` line
geometries and optional shared `diaphragm_compliance_m3_pa`. Each leg
has its own tube geometry, fill liquid temperature and terminal liquid
or gas volume. The diaphragm transfers equal and opposite volume
between the terminals. The reported line properties are keyed by leg.

Include `pressure.upstream_tap_absolute_pa` in the replay telemetry,
with a positive absolute value at or before the simulation start. Replay
aligns this channel with its clock offset and holds its values between
samples. The downstream absolute boundary is the upstream sample minus
the modeled raw tap differential. This pressure input drives the
measurement chain at the taps. The process flow and heat transfer keep
their specified inlet reference pressure. Trapped gas compliance is
linearized at each sensor port's initial absolute pressure.

The pair also accepts `terminal_gas_model="polytropic"`. Supply each
pocket's `trapped_gas_volume_m3` at its initial port pressure and its
`gas_compression_exponent`. Replay imposes `p * V**k = constant` and
updates the cavity's volume balance at the instantaneous absolute
pressure. The two cavities still exchange equal and opposite diaphragm
volume. The model assumes a trapped gas pocket of fixed mass. The
default `linearized` mode uses a cached matrix step. The polytropic
mode uses adaptive integration when a pocket is present.

Set `elevation_change_m` on the main tube or an added section to describe
its signed vertical change from tap toward sensor. Positive elevation
raises the conduit and decreases the pressure. Each section may have an
independent constant `liquid_temperature_k`. By default, sections use
the main tube's liquid temperature. Replay sums `-rho * g * elevation`
over each leg and reports both the per-leg pressure change and the pair's
`hydrostatic_differential_pa`. This contribution enters the virtual
indication. The physical comparison continues to use the process tap
differential, with the published pipe-friction subtraction on reduced
channels. Matching water columns cancel in the differential. The shared
matched-line configuration uses `inlet_pressure_pa` as its nominal tap
pressure for the terminal load. The
linearized model assumes liquid-filled pipes with fixed fill temperatures
and treats any specified trapped gas as a terminal load.
[Transmitter installation guidance](https://www.emerson.com/is/content/emerson/en/measurement-instrumentation/technical/products/pressure/documents/doc-rosemount-3051s-00809-0200-4802.pdf#page=35)

The pressure pair advances at each change in the held absolute input and
reports at every paired pressure observation timestamp. The instrument
uses its own time grid. Other observations still define thermal frames
and diagnostics. Within each thermal step, replay interpolates the
modeled tap differential and the straight-pipe subtraction between the
two physical predictions. At a process stage change the reported values
use the new physical conditions and the continuous instrument state.
Use `time_step_s` to refine the physical prediction during rapid flow or
temperature changes.

The [pressure transducer V&V](../verification/kit_pressure_sensor/summary.md)
compares the delay and second-order options to digitized time and frequency
curves for two published silicone lines. It records the calibration range
and the phase error outside it.

## Timestamp rules

Set `mass_flow_interpolation="linear"` to interpolate between aligned mass-flow
measurements through the comparison end. Temperature and power retain their
zero-order holds. Flow holds after the final included sample. Heater and
temperature update times do not introduce additional flow knots. The initial
flow uses the last sample at or before the simulation start and the next
sample within the interval. The default `hold` uses the most recent sample.

A positive `film_flow_time_constant_s` adds lag to the water-side convection
response. It uses the aligned flow driver throughout prehistory and comparison,
and the report records the setting under `settings`. The default is zero.
[Film response and independent V&V](KIT_WATER_RIG.md#flow-ramps-and-inertial-pressure)

Use `pressure_observation_model="lumped_inertial"` with linear flow to
match recorded pressure against the quasi-steady loss plus the signed
inertia term for each channel. The default `quasi_steady` uses the pressure
loss alone, and the optional diagnostics show the inertia term separately.
The rate uses adjacent aligned flow readings, so flow and timing errors
propagate to the pressure term.
[Pressure model and applicability](KIT_WATER_RIG.md#flow-ramps-and-inertial-pressure)

The comparison uses `recorded time − time_origin_s + clock_offsets_s[channel]`.
Named clock offsets are user-provided corrections in seconds. Each of the
eight input streams requires a sample at or before the simulation start. The model
holds each command until that channel updates. Repeated identical driver
samples refresh the hold age without creating new thermal stages. Optional
`maximum_input_hold_s` rejects stale drivers across the whole simulation,
including prehistory. The report always shows the largest hold age for each input.

Sources can arrive in any row order. A duplicate timestamp within one channel
is rejected. The solver lands on each included measurement timestamp and uses
the current command at that time. Measurements outside the requested duration
are counted. The solver limit is 480 distinct output timestamps including the
simulation endpoints and comparison start. The entire simulation has a 3,600-step
limit. The HTTP server applies its 1 MB request limit. The CLI accepts the same
fields without the HTTP request limit.

## Calorimetry from recorded channels

Set a positive `maximum_calorimetry_gap_s` to request a recorded energy summary.
The replay integrates only between pairs of in-window outlet samples at most
that far apart. It reports the included intervals and the durations excluded
for measurement gaps or outlet temperatures outside the water-property table.
The existing `maximum_input_hold_s` can limit the age of all driver inputs.

The electrical input is the integral of the recorded power values, held
between updates. If those channels contain controller setpoints, this term
represents commanded electrical energy. The net water energy is the integral of mass flow times the
difference between outlet and inlet specific enthalpy. The calculation uses
the configured inlet-pressure isobar for both temperatures, holds inlet
temperature and flow between updates, and interpolates measured outlet
enthalpy between accepted samples. It splits the integration at every driver
timestamp, including updates to the reported uncertainty at the same driver
value. Measured temperatures retain the response of the installed sensor.

With linear flow the calorimetry uses the product of the interpolated flow
and the interpolated enthalpy difference. Two-point quadrature integrates
that product on each subinterval and propagates the input bands.
[KIT thesis §3.4, integral water energy balance](https://publikationen.bibliothek.kit.edu/1000171445/153051136)

Each recorded outlet channel receives its own energy summary. The electrical
input minus the water enthalpy gain includes energy stored during the interval
and heat exchanged with the surroundings. The nickel-outlet summary also
reports the model's water enthalpy gain, storage change, ambient loss and
balance residual over the same accepted intervals. The post-mixer summary
reports the recorded quantities at that measurement plane.

For accepted intervals, `measurement_ranges` returns lower and upper bounds
in joules for the electrical input, water enthalpy gain and their difference.
It propagates the reported `expanded_uncertainty` as an interval around each
reading. The flow and power intervals respect the rig's nonnegative input
convention. The water calculation converts the temperature endpoints to
enthalpy, takes the extrema of the flow and enthalpy-difference product on
each segment, and sums the segment bounds. A missing uncertainty or a
temperature band outside the property table suppresses the affected energy
range and identifies the channel. The recorded nominal energies remain
available. The ranges enclose the input bands under the replay's integration
assumptions. They carry no assigned coverage probability and do not account
for clock, interpolation, sensor dynamics or model errors. A probabilistic
uncertainty calculation requires information about correlations.
[JCGM 100:2008 §5.2](https://doi.org/10.59161/JCGM100-2008E)

## Reports and reproducibility

Set `include_diagnostics` to `true` to return electrical commands and
physical diagnostics on the comparison clock. The workbench requests them
by default and honours `false` in the settings file. The API and Python
defaults leave the diagnostic payload empty.

`diagnostics.power_commands` gives the held total electrical input at every
change, including changes between measurements. The value at a change
belongs to the following interval. `diagnostics.frames` contains the net
and signed per-sector modelled contact powers, heater storage and the local
Rayleigh and mixing ratios at the union of aligned measurement times and
comparison endpoints. A null Rayleigh ratio indicates that the directional
criterion was unavailable at that plane. The workbench plots modelled
contact heat as discrete points. Selecting a timestamp highlights the planes
above the threshold on the pipe drawing and shows the selected channel residual if
an observation exists at that timestamp. Requesting diagnostics uses the
same solver event grid and the same measurement comparisons.

Residuals are model minus measured. The report groups bias, mean absolute and
root-mean-square error, maximum absolute error, and measurement uncertainty-band
coverage in each channel's own unit. Coverage uses samples with a declared
positive measurement uncertainty.
The report records the applied initialization, mesh, heater and pressure settings
alongside the timestamp corrections.
For a configured temperature channel, `predicted` is the indicated temperature
used for the residual. The same rows carry `physical_prediction`, and the channel
reports `sensor_response` and `physical_rmse` for direct comparison. The workbench
plots the physical temperature, indicated temperature and measured series together.
Set `advection_scheme="limited_remap"` to use the conservative water-transport
option. The report records the selected scheme. [Independent pipe benchmark](../verification/water_pipe_ulg/summary.md)

```sh
python -m scripts.replay_kit_water verification/kit_water_replay/synthetic-input.json --output replay-report.json
python -m scripts.replay_kit_water settings.json --csv recorded-run.csv --output replay-report.json
python -m scripts.kit_water_replay_vv
```

The numerical verification includes exact-time sampling of two shifted clocks,
an analytical unheated Darcy pressure check, temperature residuals with known
biases, an independently integrated synthetic sensor response, and explicit
rejection of missing raw tap geometry. The Liège sensitivity study compares the
same illustrative time constants across all four recorded runs.
[Replay V&V](../verification/kit_water_replay/summary.md) · [Liège response sensitivity](../verification/water_pipe_ulg/summary.md#outlet-sensor-response-sensitivity)

## References

- [Laube, KIT apparatus, instrumentation and data reduction](https://publikationen.bibliothek.kit.edu/1000171445/153051136)
- [Van der Heijde et al., independent transient pipe experiments](https://doi.org/10.1016/j.enconman.2017.08.072)
