# KIT instrumented heated-water rig

> A worked example, not a general model: the drawing, the instruments and some constants belong to one test rig. The code is in
> `rocket_propulsion.examples.kit_water`. The comparison is closed; its [final report](../validation/kit_water/REPORT.md) says where
> the model agrees with the measurement and where it does not.

The model reconstructs the KIT Alloy 201 nickel test section from the drawing
and compares its outputs with published steady water experiments. It is
available from the workbench under **Heat transfer → Example: KIT water rig**, the
Python function `solve_kit_water_rig`, and `POST /api/v1/kit-water-rig`.
[Drawings, Figs. 3.1 and E.2–E.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136) · [Experiment and workbook](https://doi.org/10.35097/1421)

## Geometry and observations

The drawing specifies a 2.233 m nickel tube with 17.1 mm inner diameter and a
1.25 mm nominal wall in the instrumented sections. The fluid traverses 0.640 m
of unheated nickel, 1.510 m of effective heating, and 0.083 m of unheated
outlet. The mechanical heater seat is 1.513 m in Fig. E.2. The effective length
is used in the heat and pressure comparisons. The ten axial measurement planes
contain 70 nominal thermocouple positions. PM9 is at 1.760 m from the nickel
inlet, 1.120 m from the heating start. The embedded junction depth is nominally
0.8 mm from the inner surface. Angles 90° and 270° are the upper and lower crowns.
[Test geometry, Figs. 3.1–3.2 and E.2–E.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136)

The steady and transient workbench panels accept measured inner and outer
diameters in millimetres. For the three KIT APIs, set
`"nickel_dimensions": {"inner_diameter_m": 0.01715, "outer_diameter_m": 0.0196}`
using the instrumented portion of the tube. The outer diameter is optional
and defaults to 19.6 mm. Python callers can pass a `KITNickelDimensions`
instance as `nickel_dimensions` to the steady, transient, and replay solvers.
The geometry change updates fluid area, nickel wall thickness and storage,
heater contact area and the thermocouple junction, assuming the drawing's
0.45 mm machining depth from the exterior. Explicit heater powers and
recorded wattage keep their physical values. Flux inputs use the updated
inner area. For Python power-to-flux conversion, pass
`geometry=kit_water_geometry(nickel_dimensions)` to `kit_heater_fluxes_from_power`.
The electrical assembly retains the 20 mm heater bore from the drawing.

The transient model uses the stepped axial outer diameter from Fig. E.2.
The two 50 mm end stubs are 20 mm across. The shoulders are 21.3 mm across,
and the instrumented seat spans 0.640–2.153 m with a nominal 19.6 mm outer
diameter. The last 3 mm of the seat is outside the effective heater input.
A supplied outer diameter applies to the seat. Each step is an axial cell
boundary. Radial shells preserve local annular mass and conductance, and axial
links add the two adjacent half-cell thermal resistances. The geometry profile
represents the cylindrical envelope, with the individual sensor grooves
and end chamfers omitted. Set `nickel_wall_profile="uniform"` in the transient
or replay solver to compare with a constant wall thickness.
[Drawing, Fig. E.2](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=247) · [Volume and transient checks](../verification/kit_water_axial_wall/summary.md)

The model reports the embedded temperatures and the temperatures at the same
angles on the inner surface. The archived PM9 wall reference has already been
reduced to the inner surface by the experimenters. The published pressure
reference also undergoes a reduction. The physical taps span a longer assembly,
and the authors subtract losses attributed to unheated nickel and stainless
parts using an assumed length-normalized loss and Colebrook roughness values.
The simulator exposes heated-span and full nickel-span pressure separately.
It predicts the raw differential when the caller supplies both external adapter
geometries and effective loss coefficients. Adapter pressure changes use the
adjacent nickel-face density and viscosity, Darcy and local losses, and the
static velocity-head change. The static mixer downstream of the taps lies
outside these pressure balances. [Thesis §3.4, p. 47](https://publikationen.bibliothek.kit.edu/1000171445/153051136)

The API also applies the documented straight-length reduction to the virtual
pressure measurement. It uses the mean heated-span bulk state, the drawing's
17.1 mm nickel bore, 1.5 µm roughness in nickel, and 40 µm in the stainless lengths.
The input adapter roughness and
local-loss coefficients control the forward raw prediction. The published-style
subtraction uses the thesis roughness values and straight friction only. The
result always reports the nickel-only reduction. The virtual full tap reduction
is available when both external adapters are provided. [Thesis Eqs. (2.20)–(2.24) and §3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136)

The forward nickel momentum equation supports `pressure_friction_model` values
`filonenko`, `blasius`, and `colebrook`. `nickel_absolute_roughness_m` is measured
in metres and is used with Colebrook. Filonenko remains the default based on
the isothermal comparison. The underlying smooth-pipe heat-transfer correlation
is held fixed across these hydraulic options. The pressure-law controls and
nickel-only reduction are available in the workbench.

An effective bore fitted only to four high-flow isothermal points cuts the
held-out heated pressure MAE from 136 to 54 Pa with Filonenko. Only two of the
17 heated points enter the reported pressure intervals and the lower-Reynolds
isothermal MAE rises. The fit reinforces the need for independently measured
dimensions, raw tap pressure, and flow calibration. The drawing diameter
remains the default. [Bore sensitivity and holdout results](../verification/kit_water_bore/summary.md)

## Coupled calculation

Six independently driven 60° sectors apply heat at the wall. Their powers may
be supplied in watts, as six inner-area-reference fluxes, or through the full,
upper-half and lower-half presets. Each 2 mm PEEK separator is represented as a
12° inactive seam, using the 6° edge offsets in Appendix B.4. Sector flux rises
over the remaining contact arc to preserve commanded power. The seams and
effective heat flux are a prescribed boundary approximation. A periodic annulus
solution resolves radial and angular conduction. Its mean heat transfer feeds the axial energy and
momentum calculation and includes a user-supplied ambient loss coefficient.
The coolant solver evaluates local temperature- and pressure-dependent properties,
wall-temperature viscosity corrections, and the thermal entrance correction
in Eq. (2.10). The Alloy 201 conductivity uses the measured linear relation in
Eq. (B.12) at the mean solid temperature of each cross section. Outside its
measured 283.15–333.15 K range, the nearest measured-boundary value is used and
flagged. Absolute and signed energy and pressure diagnostics remain available
for the individual sections. [Thesis thermal and material methods](https://publikationen.bibliothek.kit.edu/1000171445/153051136)

The solid temperature field is resolved over radius and angle at each station.
The fluid calculation is steady and one-dimensional in the axial direction.
Its thermal boundary adds effective angular diffusion to the mean film in the
half-heated calibration range. For harmonic number `n`, the wall-fluid flux
amplitude is the temperature amplitude times `h (1 + β n²)`. This corresponds to
subtracting `h β` times the second angular derivative of the excess wall temperature
from the local flux. The integrated heat flux is unchanged because the derivative term
integrates to zero around the circumference. The fitted `β = 0.38` uses the
126 KIT half-heated experiments at PM9. Hold-outs by inlet temperature, nominal
Reynolds number, heat input and heater orientation each select the coefficient
without their evaluation group. All groups use the same apparatus.

The solver selects this calibration for upper- or lower-half heating at
46–92 kW/m² active-sector flux, 290.0–298.3 K inlet temperature, 0.046–0.493 kg/s,
the measured conductivity curve and zero prescribed ambient loss. Outside those
conditions the mean film is used alone. `angular_mixing_model="uniform_film"`
explicitly selects that baseline. `angular_fluid_mixing_ratio` in the result shows
the baseline coefficient. Each plane reports its applied coefficient. Published angular profiles in the workbook cover PM9.
The accuracy of the same boundary closure at the other planes remains unverified.
The API reports a nominal buoyancy-to-inertia ratio for each observation plane.
The steady equations resolve the nickel cross section. The transient solver adds
axial nickel conduction, heater body heat storage and an effective contact resistance.
[Laboratory evidence for secondary circulation](https://repository.up.ac.za/items/797429d7-489f-4891-96dc-449734e71acb)

An out-of-calibration check on the earlier 16 mm copper water tube applies the
nickel coefficient unchanged to four upper-half heating profiles. The
normalized temperature MAE falls from 0.054 to 0.034 over 40 points. The
published profiles are asymmetric even within each half. Equal sector heating
and a symmetric film have a mean error floor of 0.020 for those points. The
experiment reports heater inequalities. A net power redistribution between the
two outer active sectors, inferred from the other three heated profiles,
improves each held-out unheated profile. Individual power and contact
measurements are needed to identify what produces this imbalance.
[Copper comparison](../verification/kit_copper_water/summary.md) ·
[Source experiment](https://doi.org/10.1016/j.ijheatmasstransfer.2022.122734)

Use **Sektör güçleri** in the steady workbench to enter six net powers
delivered to the nickel. The values follow the listed 60° sectors, starting at
0°. The same inputs are available as `heater_powers_w` in the API. To apply an
independently chosen angular mixing coefficient to those powers, select
**Özel β** or set `angular_mixing_model="specified_ratio"` and
`angular_fluid_mixing_ratio` between 0 and 1. The coefficient acts on the
nonzero angular modes. Zero reproduces the uniform film. The default
automatic calibration still applies to the published equal half-heating
settings. The four copper profiles support testing an asymmetric net heat
input. The nickel rig requires its own sector and contact measurements.

Select **Buoyancy correction** or set
`angular_mixing_model="kit_buoyancy"` to enable a reduced-order directional
correction for bottom-half heating in the existing calibrated water envelope.
The local flux Rayleigh number uses the mean inner heat flux over the heated
half from the baseline annular field and the local bulk water properties.
The onset curve is linearly interpolated from the Schmidt and Sparrow curve
shown in Fig. 4.17 over local Reynolds numbers 3,100–11,700. The correction
increases the local angular mixing coefficient continuously above the onset.
It preserves the circumferential mean heat transfer by acting on the nonzero
Fourier modes. The per-plane `buoyancy_rayleigh_to_threshold_ratio` is null
when the applicable orientation or the plotted Reynolds range excludes a
screening calculation.
[Thesis Eq. (4.2) and Fig. 4.17](https://publikationen.bibliothek.kit.edu/1000171445/153051136)

## Experimental comparison and residuals

The replay covers all 185 available water runs in the uniform, upper-half and
lower-half fixture sheets. At PM9 it compares 2,220 inner-surface temperatures
reconstructed from the workbook's angular distributions. The forward angular
variants share the same bulk and mean wall temperatures. The report also passes
the virtual embedded-junction readings through the fifth-order Fourier reduction
described in Appendix B.4. It applies the author's nominal half-heated boundary
with two edge gaps for that reduction. This shows the effect of the observation
procedure separately from the six-seam forward geometry. [Thesis Appendix B.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136)

The nominal replay assumes 150 kPa inlet absolute pressure and zero effective
ambient heat loss because independent per-run measurements of those boundaries
are absent from the archive. [Run-by-run results](../verification/kit_water_rig/evidence.json) · [Summary](../verification/kit_water_rig/summary.md)

The workbook's reduced film coefficient at the directly heated crown is
typically higher than its circumferential mean. The median crown-to-mean ratio
is 1.09 for upper heating and 1.12 for lower heating. These coefficients share
temperature and wall heat-flux inputs with the reduced wall reference. They
motivate an angular thermal boundary model. The PM9 comparison quantifies the
remaining temperature error with the calibrated boundary.
[Paired PM9 profiles](../verification/kit_water_rig/pm9-profiles.png)

The high-flow pressure discrepancy persists when the worksheet PM9 heat flux
is applied over the heated length. For the 17 uniform cases at published
Re ≥ 30,000, apparent pressure bias is +135 Pa. The known unheated nickel span
alone carries approximately 1,815 Pa of modeled loss in these same runs. That
scale establishes sensitivity to pressure-reduction assumptions. It does not
identify the bias as a particular adapter or instrumentation error. Perturbing
the measured mass flow by its published expanded uncertainty spans the corrected
pressure observation in 15 of those 17 cases. This is an input-sensitivity
interval and does not combine potentially correlated model and measurement
uncertainties. [Pressure diagnostics](../verification/kit_water_rig/summary.md)

The joint sensitivity replay varies inlet temperature and mass flow within
their published expanded uncertainties at nominal heater power. It checks
whether the same input pair can explain both outlet temperature and pressure.
A candidate from local interpolation counts only after a fresh nonlinear
solve meets both measurement bands. The report also shows the remaining
distance to the sampled PM9 mean-wall range, for which the workbook gives no
absolute expanded band. The worksheet sensitivity extrapolates the local
circumferential mean PM9 heat flux over the heated length.
[Joint sensitivity results](../verification/kit_water_rig/summary.md#published-input-ranges-and-joint-output-agreement) · [JCGM covariance guidance](https://doi.org/10.59161/JCGM100-2008E)

The pressure report also imposes the archived water outlet temperature through
the steady total-enthalpy balance. It infers net water heating with variable
properties and the modeled outlet absolute pressure. Neither the reported
pressure drop nor PM9 is a fitting target. For the high-flow uniform cases the
replay tests the three-point expanded bands of inlet temperature, outlet
temperature and mass flow together. The published PM9 reduction shares
information with the experimental heat balance.
[Outlet-conditioned prediction](../verification/kit_water_pressure/summary.md#pressure-and-pm9-after-matching-the-measured-outlet) · [KIT thesis, §3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136)

The heat-boundary V&V fits a common heater setting multiplier and a
nonnegative exterior loss coefficient using the inlet-to-outlet water
enthalpy change. Each comparison holds out an entire nominal inlet
temperature, heating level or heater layout. With heating levels held
out, the outlet MAE falls from 0.229 K to 0.046 K and the PM9 mean-wall MAE
falls from 0.402 K to 0.350 K. The high-flow uniform pressure bias changes
from 134.9 Pa to 138.8 Pa. Doubling the nominal axial cells from 24 to
48 changes the corrected high-flow pressure bias by 0.12 Pa or less.
The fitted loss coefficient depends on the assumed room temperature.
Apply a measured power calibration through
the existing heater inputs and set the corresponding exterior boundary
with `ambient_temperature_k` and `ambient_heat_transfer_coefficient_w_m2_k`.
[Grouped experimental checks and coefficients](../verification/kit_water_heat_budget/summary.md)

### Unheated exterior heat exchange

Set `unheated_ambient_heat_transfer_coefficients_w_m2_k` to two effective
exterior coefficients in upstream, downstream order. The coefficients use
the shared `ambient_temperature_k`. By default both are zero. The steady
solver uses the drawing's area-equivalent outer diameter for each span.
The transient solver uses the actual outer area of each mesh cell and permits
axial heat conduction through the span boundaries. The heated-span
`ambient_heat_transfer_coefficient_w_m2_k` remains a separate boundary.
The steady outputs include signed end losses and net heat into water over
the full nickel tube. A negative loss denotes heat entering from the environment.

The 48 low-flow top and bottom water records compare the nominal heater
setting, a trial end exchange and heater input inferred from outlet calorimetry.
The PM9 angular residual remains sensitive to the heat distribution, water-side
mixing and experimental wall reduction. The archived outlet is measured after
the mixer, and the installed end coefficients and ambient temperatures were
unavailable for the comparison.
[End exchange and PM9 comparison](../verification/kit_water_unheated_exterior/summary.md) · [KIT sensor layout and calorimetry, §3.1 and §3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136)

### Outlet calorimetry

In the steady model, enter `outlet_calorimetry_temperature_k` to estimate a
common heater gain from measured inlet temperature, mass flow and nickel-exit
temperature. Start with a positive nominal heater allocation. The inverse
solve retains the six sector proportions and the angular calibration selected
at the nominal setting. It includes configured heated and unheated ambient
exchange in the forward thermal balance. PM9 and pressure readings stay outside
the inference. The fitted heater power is the effective boundary input for
this model and includes the assumed thermal boundaries.

The result's `outlet_calorimetry` reports the measured target, the numerical
temperature residual, nominal heater power, inferred gain, and number of
heated and downstream evaluations. Set `heater_input_gain` on a later steady
request to apply a previously fitted gain without supplying an outlet
temperature. Both options are on the **Su kalorimetrisi** panel in the workbench.
The V&V includes predictions for withheld nominal inlet groups that share
the same apparatus.
[Workbook inversion and inlet holdouts](../verification/kit_water_outlet_calorimetry/summary.md)

The pressure comparison also uses 17 isothermal water points recovered from the
vector markers and error bars in thesis Fig. 3.10. The Reynolds numbers come
from the plotted Blasius abscissa. The 185 heated points provide a complementary
check at finite heat flux. The verification report carries the relative errors
for four candidate momentum closures and the effect of applying the virtual
nickel-only reduction. [Hydraulic V&V](../verification/kit_water_pressure/summary.md)

The isothermal-to-heated pressure comparison estimates a high-flow friction
ratio of 0.9747 using four isothermal observations. Applied to the 11 uniform
heated runs in the same Reynolds range, it reduces mean pressure bias from
+119.4 Pa to +32.9 Pa. Two runs fall within their reported pressure uncertainty.
Across all 17 high-flow uniform runs, matching the pressure at measured
thermal endpoints takes a mean equivalent flow shift of −2.10% and a mean
change of −111 W in inferred net water heat. The archive lacks direct flow
calibration, raw tap pressure and as-built bore measurements. The transfer
check does not set a runtime friction calibration.
[Pressure transfer V&V](../verification/kit_water_pressure_transfer/summary.md)

The axial validation adds 24 water Nusselt ratios from eight nickel measurement
planes in thesis Fig. 4.4. The current entrance correction reduces normalized
MAE from 0.0565 to 0.0349. Inside ten bore diameters, MAE falls from 0.1545
to 0.0563 and the two published planes still show underprediction across all
three tested flows. Doubling the nominal axial cells from 24 to 48 changes
the largest normalized prediction by less than 2 × 10⁻¹¹.
The authors report soldering defects at two omitted
planes, PM6 and PM8. No new entrance coefficients are inferred from the
coarsely spaced profiles.
[Axial Nusselt V&V](../verification/kit_water_axial_nusselt/summary.md)

The published dataset supports steady offline validation. Configuration-specific
validation of the raw pressure, absolute junction temperatures and heater
losses requires the synchronized raw tap differential, temperature and electrical
power records, and the adapter dimensions or calibrated loss coefficients. The
published 59 uniform runs and the 126 asymmetric runs provide evidence for the
test-section model at the conditions in the workbook.

### What the residuals identify

For each nominal top/bottom pair, the steady report measures the ratio of the
maximum sampled normalized wall temperature in the top-heated run to that in
the bottom-heated run. Laube §4.2.1 uses a nickel-specific screening threshold
of 1.03. Six of the 58 measured pairs exceed it. All six are at mean Reynolds
numbers below 6,000. The simulation's orientation-independent angular
diffusion gives zero exceedances. The selectable correction detects four of the
six pairs. The ratio MAE falls from 0.0332 to 0.0191 across 19 pairs below
mean Reynolds 10,000, with 0.0225 MAE when the directional gain is refitted
with one nominal Reynolds group held out at a time. The most pronounced pair
has a measured ratio of 1.215 and a corrected prediction of 1.082, compared
with the baseline prediction of 1.0005. These checks share the KIT apparatus
and PM9. Resolving the fluid cross-sectional velocity and validating transient
buoyancy require separate evidence. The thesis identifies a small systematic offset between
the upper and lower nickel thermocouples at higher flow. A comparison of raw
junction readings with separate calibrations would help distinguish that
offset from local heat redistribution.
[Thesis §4.2.1, Figs. 4.15–4.17](https://publikationen.bibliothek.kit.edu/1000171445/153051136) · [Independent water experiment](https://experts.umn.edu/en/publications/turbulent-flow-of-water-in-a-tube-with-circumferentially-nonunifo/) · [KIT V&V](../verification/kit_water_rig/summary.md#directional-buoyancy-sensitivity)

The independent forced-flow experiment shows unheated wall temperatures
below the velocity-weighted bulk temperature. The KIT workbook's
unheated midpoint exceeds bulk outside its reported temperature band
in all 126 half-heated runs. A radial fluid diffusion model recovers
the independent experiment's below-bulk sign under its prescribed
inner heat-flux idealization. Coupling the model to the drawn KIT
nickel wall and heater seams reduces the number of below-bulk
predictions from 84 to 60 among the 84 runs with local Reynolds
number at least 10,000. Using the existing mean film still gives 72
below-bulk predictions. The physical wall alone therefore resolves
some of the difference. The angular fluid closure remains a separate
source of error for the radial model.
[Independent and KIT forced-flow comparison](../verification/kit_water_angular_film/summary.md)

A separate directional-transport check uses published radial and
circumferential eddy diffusivities from fully developed pipe flow. Both
fields improve reconstruction of the source DNS wall-temperature profile.
Transferring their ratio in wall units to KIT only reduces the radial
model's normalized angular MAE from 0.1854 to 0.1815, and 60 of 84
unheated midpoints still fall below bulk. The comparison uses KIT's drawn
nickel wall and prescribed heater geometry. The directional model is
available in the verification solver.
[Directional transport comparison](../verification/kit_water_angular_film/summary.md#directional-turbulent-heat-transport)

The wall-layer radial diffusivity is also compared against four smooth-pipe
DNS cases at friction Reynolds numbers of about 500 and 1,140, with Prandtl
numbers of 4 and 16. It reduces local radial diffusivity errors in all four
cases. Applying it with the directional ratio to the 84 KIT runs gives a
normalized angular MAE of 0.2236. The directional profile remains sensitive
to the thermal boundary condition and the distributed fluid transport.
[Radial and nonuniform-heating comparisons](../verification/kit_water_angular_film/summary.md#radial-transport-near-the-kit-reynolds-range)

In a separate Pr = 0.71 half-heated pipe benchmark at bulk Reynolds numbers
5,300–37,700, the published radial and circumferential diffusivities
together reduce the centered wall-temperature error from 1.180 to 0.306
friction-temperature units. Using the published radial field in both
directions gives 2.564. Both heating shapes use prescribed wall heat
flux. Transfer to the conducting nickel wall with water requires an
additional conjugate heat-transfer check.
[Straub pipe benchmark](../verification/kit_water_angular_film/summary.md#half-heated-pipe-across-reynolds-numbers)

For a prescribed sinusoidal bore-temperature disturbance, the Python
`KITGeometry.thermocouple_wall_response` method returns the complex heat
flux into nickel per unit bore-temperature amplitude and the corresponding
transfer to the embedded junction. It uses the same nickel heat capacity
as the transient solver. Pass an angular order, axial wavenumber and
outside coefficient to specify the mode and its outer boundary. An
outside coefficient of zero represents a fixed exterior heat flux.
The response describes conduction through nickel to the junction depth.
[Frequency response and PM9 comparisons](../verification/kit_water_angular_film/summary.md#nickel-wall-and-thermocouple-response)

The same cylindrical wall response reproduces independently simulated
conducting-wall temperature modes to within 0.7% mean absolute relative
error when supplied with the reference fluid response at Pr = 0.025
and 0.71. The fluid solver also accepts a directional eddy diffusivity
law for each Fourier order. At Pr = 0.71, using independently reported
momentum and directional thermal profiles gives a 0.65% interface
error for the two tested modes. The water-side momentum and thermal
profiles need their own comparison before transfer to KIT.
[Conducting-wall benchmark](../verification/kit_water_angular_film/summary.md#separating-wall-conduction-from-the-fluid-response)

The smooth-pipe solver supports `momentum_model="cess"` for an
independent reconstruction of the radial velocity and eddy viscosity.
The three fixed-wall-shear DNS comparisons place its bulk Reynolds
error within 2.5%. Its uniform-heating Nusselt accuracy depends on the
paired thermal closure. The KIT PM9 replay evaluates the option with
two directional closures and reports the remaining angular error.
[Momentum and thermal closure comparison](../verification/kit_water_angular_film/summary.md#smooth-pipe-momentum-near-the-kit-range)

The `tube_thermal_entry_step` solver advances the mean and angular
temperature modes from the start of heating. The independent entrance
benchmark and the KIT PM9 replay quantify how much axial development
changes the angular profile and where the model still misses the
unheated-side measurements.
[Thermal entrance and KIT comparison](../verification/kit_water_angular_film/summary.md#axial-development-of-the-angular-temperature-field)

Set `wall_probe_depth_m` in the entrance solver to sample the solid
temperature at a specified depth from the bore. In the PM9 replay, the
same five-mode reduction as the experiment is applied to the 0.80 mm
virtual junctions. The two tested contact layouts and calorimetric heat
still give below-bulk temperatures at the unheated midpoint in 72 of
84 runs. [Observation and applied heat comparison](../verification/kit_water_angular_film/summary.md#pm9-observation-and-applied-heat-flux)

The Python function `tube_transverse_variance_ratio` prepares a
circumferential-to-radial diffusivity ratio from an independent pipe
velocity profile. The copper and nickel replays compare this closure
through their respective thermocouple reductions. The nickel midpoint
results and the first angular mode remain outside the replacement
criteria. [Cross-rig directional transport comparison](../verification/kit_water_angular_film/summary.md#directional-heat-transport-from-transverse-velocity-variance)

The radial diffusivity comparison tests a constant-wall-flux core
balance and profiles reconstructed from colocated turbulent and
molecular fluxes. The DNS holdout reports Nusselt accuracy independently
of the angular wall-temperature scores in the water rigs.
[Radial flux validation](../verification/kit_water_angular_film/summary.md#radial-transport-with-tabulated-heat-flux-and-wall-heating)

The secondary-flow comparison takes the optional bore field from
`tube_thermal_entry_step` and applies `tube_secondary_stokes_flow`
and `tube_local_secondary_temperature_shift`. It tests the effect of
weak buoyancy and radial molecular viscosity variation on the PM9
virtual observations.
[Secondary-flow validation](../verification/kit_water_angular_film/summary.md#weak-secondary-circulation-from-buoyancy)

The `tube_axial_momentum` function resolves circumferential wall shear
from a prescribed viscosity field at fixed bulk speed or pressure
gradient. The KIT comparison uses the thermal entrance field to
evaluate molecular viscosity and quantify the local momentum effect.
[Variable-viscosity momentum comparison](../verification/kit_water_angular_film/summary.md#axial-momentum-with-temperature-dependent-molecular-viscosity)

The `tube_developed_energy` function uses the local velocity to
distribute the mixed-mean axial heat transport around the bore.
The PM9 replay compares this energy balance with changing only the
velocity weights used to compute the mixed-mean temperature.
[Axial energy comparison](../verification/kit_water_angular_film/summary.md#axial-energy-balance-with-the-resolved-velocity-field)

In the independent Liège pipe benchmark the report measures both the arrival
of the rising front and its 10%–90% width. This distinguishes an early
temperature arrival from a transition that is too sharp. Both appear at the
highest flow for limited remapping. A published-range flow perturbation tests
one source of timing uncertainty. The independent benchmark now also compares
the last cell average with a reconstructed pipe-outlet value and tests a
Taylor-based axial mixing scale. At the highest flow, the reconstructed outlet
reduces early arrival by about 0.37 s on the nominal mesh. Axial mixing reduces
the remaining error by about 0.03 s. The published KIT outlet measurements are
taken downstream of a static mixer. Its installed liquid hold-up and the
actual transient probe histories are needed to validate that measurement
location. Telemetry replay includes a post-mixer temperature channel that uses
the measured liquid hold-up and recorded flow.
[Liège measurement and comparison, §3](https://doi.org/10.1016/j.enconman.2017.08.072) · [Outlet and dispersion evidence](../verification/water_pipe_ulg/summary.md#outlet-location-and-axial-thermal-dispersion) · [KIT thesis, §3.1](https://publikationen.bibliothek.kit.edu/1000171445/153051136) · [Post-mixer replay](KIT_WATER_REPLAY.md#post-mixer-outlet)

## Validation priorities

The KIT workbook supplies steady operating points and reduced heated-span
pressure. Keep this archive as the starting point for model changes. Compare
the same physical quantity or apply the published reduction explicitly. Track
signed residuals, reported uncertainty coverage, energy balance and resolution
error by operating group. Keep steady KIT observations, independent transient
experiments and synthetic verification in separate evidence records.

The public water sheets publish `Dpop,ts`, `U(Dpop,ts)` and `xop,ts`.
The pressure drop and Darcy factor imply a span of 1.50997–1.51008 m
across all 185 water points using the drawing bore and water density at the
mean inlet/outlet temperature and assumed 150 kPa absolute. The archive
supplies steady reduced results. It supplies no raw pressure series paired
with these water runs.
[Measurement package and method](https://doi.org/10.35097/1421)

| Order | Question | Evidence and decision |
| :--- | :--- | :--- |
| 1 | Why is the steady high-flow pressure too high? | Start with the 17 uniformly heated runs at Re ≥ 30,000. Compare single flow-scale and pressure-zero hypotheses against their run-level bands. Obtain an independent flow calibration, stationary zero check, raw differential and bore and tap dimensions to separate the effects. |
| 2 | Which hydraulic model transfers to other conditions? | Use the surveyed geometry and reproduce the published subtraction. Compare the residual across the isothermal points, other heated layouts and the held-out high-flow conditions. Change the momentum closure when the remaining pattern supports it. |
| 3 | Which physical term controls the transient heating response? | Compare independently measured heater power, water enthalpy rise and PM9 timing on the same clock. Use changes in energy and lag to distinguish contact, heat capacity and fluid film dynamics. |
| 4 | How much of a transient residual comes from the instrument? | Compare synchronized tap and sensor signals with installed line geometry and independently characterized sensor response. Use the diagnostic line models where those measurements identify their parameters. |

The first comparison conditions heat input on measured inlet and outlet
temperatures and still leaves a mean high-flow pressure bias of +138.8 Pa.
The solver already accounts for how the wall-to-bulk water viscosity ratio
changes shear. The pressure report attributes this effect on the converged
temperature and density fields. It also verifies individual input settings
inside the reported flow and temperature bands by rerunning the model.
At those settings, 16 of 17 heated-span predictions and 17 of 17 virtual
nickel-only reduced predictions can reach the pressure band. These are per-run
matches. The flow, temperatures and pressure can share measurement errors.
The bore sensitivity study changes individual fitted pressures by at most
0.315 Pa under axial refinement. The hydraulic evidence therefore takes
priority over further mesh refinement or a new transient instrument term.
[Pressure baseline](../verification/kit_water_pressure/summary.md) · [Instrument sensitivity](../verification/kit_water_pressure_transfer/summary.md) · [Bore refinement](../verification/kit_water_bore/summary.md)

At fixed inlet and outlet temperatures, one flow scale reaches the reported
pressure bands of at most 9 of the 17 runs. A single pressure zero offset
reaches at most 6. A single correction proportional to the heated-inlet
dynamic pressure reaches at most 11. This tests whether a shared
velocity-head term in the pressure measurement or reduction could account
for the residual. Workbook rows 60 and 63 have nearly the same inlet
temperature and the same nominal heat command at about 0.345 and 0.489 kg/s.
Their admissible intervals are disjoint for each hypothesis. Use these two
conditions for the first repeat with independently checked flow, simultaneous
raw differential and a documented pre-run and post-run zero. Use the same
bore and tap survey for both conditions. This pair separates operating-point
dependence from a shared offset under the recorded thermal conditions.
Include workbook row 44 in the raw-tap comparison. Its sampled heated-span
pressure stays at least 2.48 Pa above the measurement band on the 24-cell
mesh and 2.55 Pa above on the 48-cell mesh. The virtual nickel-only reduction
at an admissible input reaches the band on both meshes.
[Run-level intervals](../verification/kit_water_pressure_transfer/evidence.json) · [Pressure witnesses](../verification/kit_water_pressure/evidence.json)

At nominal inputs, the model reaches the summed pressure bands for 55 of the
58 matched top-minus-bottom pressure contrasts. The strongest miss is the
top row 45 and bottom row 39 pair at nominal Re 40,000, 25 °C and 46 kW/m².
The measured contrast is +78.6 Pa and the model predicts −18.8 Pa.
Opposite changes of about 0.67% in the two input flows can reproduce the
central contrast at the recorded temperatures. Refining from 24 to 48 axial
cells changes the nominal contrast by less than 0.001 Pa. The reported flow half-width
is approximately 2.4% in both runs. Add this pair to the
repeatability check with independently measured flow and raw differential
before assigning the contrast to heater orientation.
[Orientation pressure comparison](../verification/kit_water_pressure_orientation/summary.md)

Haine's independent heated-water runs use a 15.9 mm copper bore and a 2.25 m
pressure span that matches the heated length. With the same water momentum
closure, Filonenko underpredicts pressure in 10 of 11 scored runs. This series
checks transfer through about Re 14,900. It supports keeping the KIT high-flow
excess as an apparatus-specific validation question until a comparison covers
that Reynolds range with independently measured thermal and pressure inputs.
[Independent heated-water pressure verification](../verification/haine_water_pressure/summary.md)

Coetzee's water tests add an independent check of the bulk friction closure
in the KIT high-flow interval. Two cooled copper bores contribute four
observations between Re 30,080 and 42,343. Filonenko falls within all four
plotted uncertainty bands. The measured differential spans 4.10 m and the
cooled section spans 3.75 m. The figures supply reduced Darcy factors for the
four overlapping points. An independent high-Reynolds heated-span check still
requires run-level heating and pressure measurements.
[Independent cooled-water friction comparison](../verification/coetzee_water_pressure/summary.md)

## Reproduce

```sh
python -m unittest discover -s tests -p 'test_kit_water*.py'
python -m scripts.kit_water_rig_vv
python -m scripts.kit_water_pressure_vv
python -m scripts.kit_water_pressure_transfer_vv
python -m scripts.kit_water_pressure_orientation_vv
python -m scripts.haine_water_pressure_vv
python -m scripts.coetzee_water_pressure_vv
python -m scripts.kit_water_pressure_transient_vv
python -m scripts.kit_water_axial_nusselt_vv
python -m scripts.kit_water_transient_vv
python -m scripts.jackson_water_ramp_vv --refine --plot
python -m scripts.kit_water_heater_vv
python -m scripts.water_pipe_ulg_vv
python -m scripts.water_pipe_ulg_insulation_vv
```

`scripts.sync_coetzee_water_pressure` regenerates the reduced Darcy
observations from a SHA-256-verified copy of Coetzee's thesis using PyMuPDF.
[University of Pretoria thesis](https://hdl.handle.net/2263/50858)

`scripts.sync_kit_water_rig_reference` regenerates the half-heated comparison
fixture from the SHA-256-verified original workbook using `openpyxl`. Units of
heat flux were converted from kW/m² to W/m². The fixture is derived from Laube,
Dietrich, Marocco and Wetzel's dataset under CC BY-NC 4.0.
[Dataset](https://doi.org/10.35097/1421) · [Data licence](https://creativecommons.org/licenses/by-nc/4.0/)

`scripts.sync_kit_isothermal_friction` regenerates the plotted isothermal fixture
from the SHA-256-verified thesis PDF using PyMuPDF. [Thesis Fig. 3.10](https://publikationen.bibliothek.kit.edu/1000171445/153051136)

`scripts.sync_kit_axial_nusselt` regenerates the nickel water vector markers
and error bars from the same thesis PDF using PyMuPDF.
[Thesis Fig. 4.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=89)

The KIT performance benchmark exercises the direct transient route, an electrical
replay with a pressure sensor, and an electrical transient with PEEK heat
storage. It measures warmed calls and checks the complete serialized response
for repeatability. The published performance result uses the uniform wall
revision. Run both benchmark variants with the same axial geometry.
[Benchmark commands and comparison](../verification/kit_water_performance/summary.md)

## Transient replay

**Heat transfer → Example: KIT transient** runs a heater step and displays the predicted
water outlet and the two PM9 crown thermocouples over time. The Python function
`solve_kit_water_transient` and `POST /api/v1/kit-water-transient` additionally
accept a stage array. Each stage starts at `time_s` and supplies an inlet water
temperature, mass flow, and the six heater powers. Select the boundary as direct
nickel heat or electrical power. A stage is held until the next stage. The run
starts with an initially uniform fluid and wall temperature. The API returns predictions at all 70
nominal junction locations with inner-surface temperatures, pressure spans and
the integrated heat budget. Install the `wall-layers` extra for the banded solver.

The thermal model integrates axial water enthalpy advection and coupled nickel
heat storage. Axial and radial wall transport use conservative finite volumes.
At heating onset the solver integrates the local Gnielinski multiplier over
each heated cell. On nominal meshes coarser than the bore, it uses cells at
most one bore diameter wide from two diameters upstream to ten downstream,
within the available pipe and heated lengths. The sensor planes retain their
drawn positions. The added cells increase local resolution for both direct and
electrical heating and are also used for telemetry replay.
[KIT thesis, Eq. (2.10) and Fig. 4.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136)
· [Entrance mesh study](../verification/kit_water_transient/summary.md#axial-resolution-at-the-heating-entrance)

Angular heat transport uses the same heater seam geometry as the steady
solution. The calibrated steady fluid-side correction is available for direct
nickel flux. The electrical model uses a uniform mean fluid film because the
evolving contact powers differ from the calibrated flux profiles. The water
inventory is set from the initial density, with temperature-dependent water enthalpy and transport properties at
the specified inlet pressure. Nickel storage uses 8,890 kg/m³ and 456 J/(kg·K),
with the measured conductivity curve for heat conduction. Pressure is a
quasi-steady diagnostic at the evolving temperature and applied flow. The
water-side film responds to the current flow and temperatures by default.
The default maximum integration step is 0.125 s.
[Nickel 201 properties, Table 29](https://www.specialmetals.com/documents/technical-bulletins/nickel-200.pdf)
· [Jackson, Büyükalaca and He, measured water-flow ramps](https://doi.org/10.1016/S0142-727X(98)10056-5)

The water transport selector offers implicit upwind, centered limited remapping
and Superbee remapping. The default is `implicit_upwind`.
`limited_remap` and `superbee_remap` translate bounded piecewise-linear
enthalpy profiles in water mass coordinates before and after the implicit wall
heat step. Superbee reconstructs sharper monotone fronts. Both schemes integrate
the translated energy and net energy leaving the pipe for each half step.
[Limiter comparison and measured water cases](../verification/kit_water_transport_limiter/summary.md)

With either remap scheme, set `outlet_temperature_model="advected_face"` to sample
the temperature of the water crossing the exit at the final advective half-step.
The default `cell_average` samples the last bulk cell. Both observations use the
same resolved thermal and pressure states. [Outlet transport V&V](../verification/kit_water_outlet_observation/summary.md)

The shared transport and wall kernel was compared with 2,471 measured outlet
water temperatures and 4,763 pipe temperatures from four University of Liège
steel-pipe tests. The report includes separate error results for each flow
regime, a mesh check and sensitivity to the measured initial steel temperature
and the published external heat transfer coefficient. The pipe-temperature
measurements also test the observation response with whole-experiment holdouts.
The high-flow sensitivity runs vary the published steel heat capacities,
water-side heat transfer and bore implied by the wall-thickness scenarios.
The report separates the shift in midpoint from the change in front width.
[ULg verification](../verification/water_pipe_ulg/summary.md) · [Experimental study](https://doi.org/10.1016/j.enconman.2017.08.072)

The V&V compares time and mesh refinement, energy balance at every integration
step and six archived steady limits. A synchronized KIT run is required to
validate the predicted transient time histories. [Transient V&V](../verification/kit_water_transient/summary.md)

### Axial water heat dispersion

The transient solver can exchange specific enthalpy between neighboring water
cells. It computes the face flux with the fixed water mass per metre,
diffusivity and distance between cell centers. The flux enters both cells
with opposite signs in the same implicit solve as water and wall energy.
The inlet and outlet have zero dispersive flux. Each advective method still
accounts for the energy carried through the open ends.

The default constant diffusivity is zero. Set
`axial_thermal_diffusivity_m2_s` for a measured constant coefficient, or
choose `axial_dispersion_model="taylor"` for a sensitivity calculation. The
Taylor trial uses `10.1 × radius × friction velocity`, with smooth-pipe
Filonenko friction and a mass-weighted bulk temperature before the implicit
step. This scale was derived for asymptotic tracer dispersion. The KIT water
residence time in the V&V case is shorter than the experimental development
scale, and the installed thermal dispersion coefficient is unavailable.
[Taylor's tracer study](https://doi.org/10.1098/rspa.1954.0130) · [Development-time measurements](https://doi.org/10.1017/S0022112077001682) · [Closed diffusion and Liège V&V](../verification/kit_water_axial_dispersion/summary.md)

### Flow ramps and inertial pressure

The transient solver and telemetry replay accept the steady model's
`pressure_friction_model` and `nickel_absolute_roughness_m` settings.
Select `filonenko` (default), `blasius` or `colebrook`. Colebrook uses
the supplied absolute nickel roughness in metres. The choice alters the
nickel friction term. The water-side convection closure continues to use
the smooth-pipe thermal correlation. The frame's `pressure_reduction`
reports the virtual workbook-style subtractands and reduced differentials,
using the mean of the predicted heated-span end temperatures on the
transient water isobar. With both tap adapters it also accounts for the
stainless straight lengths. The thesis reduction uses 1.5 µm for the
nickel and 40 µm for the stainless lengths.
[Transient pressure V&V](../verification/kit_water_pressure_transient/summary.md)
· [KIT thesis, §3.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136)

With `mass_flow_interpolation="linear"` the flow interpolates between the
declared stage values and holds after the final knot. The thermal update
uses the substep-average flow. Limited remapping uses the exact transported
mass over each half step. Heater commands and inlet temperature keep their
held semantics.

Set `film_flow_time_constant_s` to a positive value to give the water-side
film a first-order response to changes in the prescribed flow. The
equivalent flow starts at the initial flow and relaxes toward the current
flow. Its response is integrated exactly over held or linear commands and
sets the Reynolds number used by the convection closure. Advection, pressure
loss and inertia use the prescribed flow. When enabled, every transient
frame reports `film_equivalent_flow_kg_s`. Zero seconds applies the
instantaneous film. The option covers direct heat flux, electrical heating
and telemetry replay.

The independent stainless water-pipe comparison tests the thermal response
with a separately measured wall-temperature curve. It uses an interpreted
flow scale from the printed source and a representative steel grade. The
tested relaxation times express a sensitivity to turbulence propagation.
The KIT apparatus needs its own synchronized thermal and flow histories
to identify the time constant.
[Flow-ramp V&V](../verification/jackson_water_ramp/summary.md)

The `flow_inertia` frame field contains the mass-flow derivative and its
pressure contribution. For a straight segment of area `A` and length `L`,
the lumped momentum term is `(L / A) × d(mass_flow)/dt`. The raw tap term sums
the nickel tube and the explicit straight adapter spans when both taps are
supplied. The derivative at a knot uses the following segment and becomes
zero after the final knot. Add the signed contribution to the pressure loss
for the corresponding span. The lumped model assumes nearly simultaneous
flow through those spans. Rapid pressure waves and transducer dynamics
require their own model and measurements.
[Modelica lumped momentum balance](https://doc.modelica.org/Modelica%204.1.0/Resources/helpDymola/Modelica_Fluid_Interfaces.html#Modelica.Fluid.Interfaces.PartialLumpedFlow)

### Directional buoyancy during nickel heating

For prescribed nickel-side heat flux, `angular_mixing_model` selects the
default `kit_calibrated` closure, `uniform_film` or the optional
`kit_buoyancy` model. The latter reuses the bottom-heating Rayleigh screen
from the steady reconstruction. An angular reference solve estimates the
bottom-half heat flux into the water as the wall warms. Each heated axial
cell applies additional angular mixing when its reference Rayleigh number
exceeds the experimental threshold. This is a quasi-steady closure for
secondary circulation during wall heat-up. The mean energy equation stays coupled
to the original film coefficient. Only the nonzero circumferential modes
receive the directional correction.

The same `specified_ratio` mode accepts a caller-supplied coefficient with
either prescribed nickel heat or electrical heating. It stays active during
switch-off as the stored temperature gradients relax. The report records the
configured ratio and the ratio applied at the individual planes.
[Late-time solver comparison](../verification/kit_water_transient/summary.md#unequal-sector-power-with-a-supplied-mixing-ratio)

The screen uses the existing calibration envelope for specified equal
lower-half fluxes and the published Reynolds threshold range. Output planes
report the Rayleigh-to-threshold ratio and the applied mixing ratio when the
screen was evaluated for that plane. A change to another heating layout
leaves the stored wall modes to evolve under that layout. The late-time comparisons use
published steady data. The evolution during heat-up is a model prediction.
[KIT thesis, §4.2.1](https://publikationen.bibliothek.kit.edu/1000171445/153051136) · [Transient V&V](../verification/kit_water_transient/summary.md)

### Initial temperatures

Both transient endpoints accept `initial_temperature_profiles`. Set
`water_axial` or `nickel_axial` to a list of `[x_m, temperature_k]` pairs
with strictly increasing positions measured from the nickel inlet. The
solver interpolates linearly at cell centres and extends the nearest
temperature to each end. Water values initialize the bulk. Nickel values
initialize all radial cells at the same temperature at each axial position.
In electrical mode, `heater_by_piece_k` supplies two rows of six aluminum
temperatures in sector order, upstream first. When the model includes PEEK
storage, the plates start with a linear temperature profile between their
adjacent initialized aluminum bodies.

Components omitted from the profiles start at `initial_temperature_k`
or the first inlet temperature. The scalar also sets the reference water
density for the fixed-mass mesh and optional outlet transport. At the start,
the nickel outlet and downstream transport use the last water-cell temperature.
Storage diagnostics report energy changes from each component's own initial
state. Heater-to-nickel contact power is reported over the integration steps
and the first frame has no preceding step. Replay profiles apply at the
start of any prehistory.

### Electrical heater input

Choose **Heater electric power** in the same workbench panel or set
`heater_input_mode="electrical"` and supply the area-specific contact resistance
`heater_contact_resistance_m2_k_w`. With a stage array, `heater_powers_w` then
contains electrical watts. The preset still accepts `heater_flux_w_m2` and
converts it to watts over the nominal inner area of each energized sector.
`heater_ambient_conductance_per_sector_w_k` and `heater_capacity_per_sector_j_k`
can carry separately measured values. The ambient conductance defaults to zero.

Select **By sector** under **Contact resistance input** when contact resistance
has been measured by sector. The API accepts six values in
`heater_contact_resistances_by_sector_m2_k_w` in place of the shared
`heater_contact_resistance_m2_k_w`. Values use m²·K/W, starting at 0–60°.
Each value applies to both axial pieces in that sector. Use
`heater_contact_conductance_by_sector_w_k` for the geometry-based
conductances and `contact_power_by_sector_w` for the signed heat rates into
the nickel at a given output time. The shared conductance result is available
when all six values agree. [Equal-power contact sensitivity](../verification/kit_water_heater/summary.md#unequal-sector-contact-at-equal-electrical-power)

Set **Neighbor sector conductance** or `heater_separator_conductance_w_k` to
include heat crossing the 2 mm PEEK separators. The value in W/K applies to
one interface over both axial pieces. Each piece exchanges heat with the two
neighbors in its own ring. Positive `separator_heat_flow_by_interface_w`
means heat leaves the listed sector for the next one, including 6→1. This
exchange redistributes energy within the aluminum assembly. The default
conductance is zero. Using the full side face of each aluminum sector,
perfect separator contact and 0.29 W/(m·K) gives 7.66 W/K per interface as
a sensitivity case. Use a measured effective value to represent the installed
overlap, material and contact. [KIT thesis, Figs. 3.2 and E.7](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=57) ·
[PEEK material data](https://www.victrex.com/en/downloads/datasheets/victrex-peek-450g)

For transient storage, enter **PEEK heat capacity** or set
`heater_separator_heat_capacity_j_k` with positive separator conductance.
The input is J/K per interface over both axial pieces. Each piece solves
eight finite volumes through the plate thickness. At positive capacity,
`separator_heat_input_by_interface_w` reports heat entering at the
originating sector, and `separator_heat_flow_by_interface_w` reports heat
received by the next sector. Their difference adds to the PEEK heat inventory.
`stored_separator_energy_j` reports that inventory relative to the initial
temperature. For the same full-face geometry, 1,300 kg/m³ and 2,200 J/(kg·K)
give 302.3 J/K per interface as a sensitivity case.
[PEEK heat capacity source](https://www.victrex.com/-/media/downloads/literature/en/victrex-aerospace-brochure_final2014_lowres.pdf?rev=097772fede27417bbadbe6a9003686ce#page=8)

The model gives each sector two 755 mm aluminum bodies, using Fig. E.7 and the
1.510 m effective heated length. It computes the cross section from the 60°
annular profile, 20 mm bore, 90 mm outer diameter and six rounded longitudinal
slots. Applying 2,710 kg/m³ and 897 J/(kg·K) gives an estimated capacity of about
3,277 J/K per two-piece sector. Small machining details, resistive elements,
and their covers are omitted from this estimate. A sector's total electrical
command splits evenly between its two axial pieces. An electrical stage can
also supply `heater_powers_by_piece_w` as two rows of six nonnegative watts,
ordered upstream then downstream. The procedure in the thesis describes
sector-level control. Use piece commands when suitable measurements are
available or to test axial power sensitivity.
[Dimensions, Fig. E.7](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=250) · [Alloy data](https://www.hydro.com/globalassets/08-about-hydro/hydro-worldwide/austria/nenzing/alloy-data-sheets/hydro-en-aw-6082.pdf) · [Power-allocation V&V](../verification/kit_water_heater_pieces/summary.md)

Each aluminum body has one temperature by default. Its bidirectional heat
exchange uses the circumferential and axial average of the corresponding
nickel contact surface. The implicit step solves all contact powers together. The
result includes individual body temperatures, commanded and signed contact
power by axial piece, contact power by sector, and separate stored and lost
energy for the aluminum. The total energy residual
includes water enthalpy, nickel storage, aluminum storage and both ambient losses.

**Axial segment conductance** or `heater_axial_conductance_w_k` adds an
effective thermal link, in W/K, between the two bodies of each sector. The
implicit step solves it together with the nickel contact and PEEK exchange.
Positive `axial_heat_flow_by_sector_w` means heat moves from the upstream
body to the downstream body. The link redistributes heat inside the assembly.
It defaults to zero because the archived drawing does not quantify the
installed joint conductance.

Set **Axial cells per heater section** or
`heater_axial_cells_per_piece` to 2–8 to resolve aluminum temperature along
each piece. Finite volumes divide the power, heat capacity, nickel contact
area and PEEK interfaces by their axial length. Adjacent cells in one piece
exchange heat with conductance `k A / Δx`, using the machined aluminum cross
section and the center spacing. The conductivity setting uses
`heater_aluminum_conductivity_w_m_k` and defaults to 172 W/(m·K), the
room-temperature EN AW-6082 T6 reference. In resolved runs, heat crossing the
joint sees the specified joint resistance in series with the two adjacent
aluminum half-cell resistances. A zero joint conductance leaves the two
end faces thermally separate. Nickel and water still exchange energy with
both bodies.

Resolved frames include each axial cell's six temperatures and signed powers
into the nickel. The two-piece output still reports mean temperatures and
summed contact powers by piece. Commands and initial body temperatures remain
on the two-piece layout and are distributed uniformly within each piece.
[Alloy conductivity](https://www.hydro.com/globalassets/08-about-hydro/hydro-worldwide/austria/nenzing/alloy-data-sheets/hydro-en-aw-6082.pdf#page=2) · [Axial mesh V&V](../verification/kit_water_heater_resolution/summary.md)

#### Heater thermocouples

Figure E.7 places the B–B and E–E bore sections 320 mm and 640 mm from
the same datum end of the 755 mm heater. Set
`heater_thermocouple_datum_edges` to identify that end of each installed
piece, in upstream-then-downstream piece order. The response lists
`heater_thermocouples` in order 1-B, 1-E, 2-B, 2-E with distances from the
nickel inlet. `thermocouple_temperatures_k` uses the same row order and
contains six sectors per row. A position is interpolated between adjacent
heater cell centers inside its own piece. The closest cell supplies
positions beyond the outer cell centers. With one axial cell, both bores
use that cell's axial temperature.

With the two-layer model, measured tip radii can be supplied through
`heater_thermocouple_radii_m`. Use two rows of radius in metres from the
pipe axis, each ordered B–B, E–E and shared by the sectors of that piece.
For radii between the two represented
layer centers, the model interpolates their temperatures by cumulative
cylindrical conduction resistance, including the lower metal fraction
in the grooved band. Beyond a represented center it uses the nearest
layer temperature. Frame predictions and replay sensor response use
the same interpolation.

The optional replay sensor response acts on the predicted bore
temperature. The published drawing describes the hole geometry.
The datum orientations and actual logged bore channels come from the
installation record.
[Heater drawing, Fig. E.7](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=250) · [Measurement sensitivity V&V](../verification/kit_water_measurement_sensitivity/summary.md)

#### Heater radial conduction

The optional `heater_radial_model="quasi_steady"` locates the electrical
source at the radial centroid of the rounded heater grooves in Fig. E.7.
It computes cylindrical aluminum resistances to the 20 mm bore and the
90 mm outer diameter. The slotted outer band uses the mean fraction of
its area occupied by metal. Use `heater_aluminum_conductivity_w_m_k` to
specify the alloy conductivity. The reported resistances apply to one
axial cell and one sector.

The inner path passes through the aluminum and the contact pad in series.
Specify a pad-only contact resistance with this option.
`aluminum_bore_temperatures_k` reports the aluminum side of that pad.
In the explicit `heater_exterior` model, the outer aluminum resistance
acts in series with any insulation. The electrical source temperature
holds the section's thermal storage. The radial resistances have no
independent storage, and the axial thermocouple channels still report
the section's representative temperature at their bore station.
The diffusion scale `L² / α` across the 35 mm radial span is about 17 s
at the reference alloy properties. The quasi-steady closure represents
the radial temperature drop without resolving transients on that scale.
[Heater drawing](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=250) · [Radial sensitivity V&V](../verification/kit_water_heater_exterior/summary.md)

`heater_radial_model="two_layer"` splits each axial sector cell at the
groove roots. The solid inner aluminum and the slotted outer region
store heat in proportion to their drawn metal volumes. Electrical power
enters the outer layer. The inner layer delivers heat to the nickel
through the remaining aluminum and the pad. The solver couples the two
layers with a cylindrical resistance. Axial conductance is split by
metal cross-sectional area. The two radial portions of each PEEK
interface conduct and store heat in proportion to their side-face areas.
The physical exterior boundary acts on the outer layer.

The run reports `heater_radial_storage` with the division radius and
conductance. Each frame's `radial_layer_temperatures_k` contains the
inner and outer arrays in that order, with axial cells followed by
sectors. Supplied initial heater-piece temperatures apply to both layers.
Piece-temperature averages use the outer source-layer temperature.
Axial thermocouple projections also use that layer by default.
[Short-pulse V&V](../verification/kit_water_heater_radial_storage/summary.md)

#### Heater exterior heat transfer

Supply `heater_exterior` in an electrical run to compute exchange across
the curved aluminum exterior or a cylindrical insulation layer. The model
uses the drawn 90 mm heater diameter and the length and angle of each cell.
The specified external convection coefficient acts toward `ambient_temperature_k`.
Gray-surface radiation acts toward `surroundings_temperature_k`, which
defaults to the air temperature. Use a measured or independently estimated
film coefficient and the emissivity of the actual exterior surface.

An electrical stage can set `heater_air_temperature_k` and
`heater_radiating_temperature_k`. Each optional value applies until the
next stage, where an omitted value uses the run's exterior default.
The default radiating temperature follows the current heater air unless
the exterior specifies a fixed radiating temperature. At an abrupt
boundary change the zero-capacity skin and its heat flux can change
immediately. Stored energy and lagged probe temperatures are continuous.
The frame at the change reports the new boundary and surface values.
The integrated heat through that time uses the preceding boundary.
[Recorded heater surroundings](KIT_WATER_REPLAY.md#recorded-heater-surroundings)

For a horizontal heater in still air, `convection_model: "still_air_horizontal_cylinder"`
uses the Churchill–Chu circumference average for each axial heater cell.
The characteristic diameter is 90 mm for bare aluminum and includes the
full insulation thickness on both sides when a jacket is present. Dry-air
transport properties and ideal-gas density are evaluated at the film
temperature, halfway between the ring's mean outer-surface temperature and
the air temperature. Absolute air pressure is set independently of the
water pressure. The model solves for the film coefficient at the actual
surface temperature and uses the common coefficient with each sector's
own temperature difference. It represents the mean convection of an
isolated cylinder in still air. Local airflow, wall proximity and
circumferential differences in the external plume require their own evidence.
[Cylinder correlation](https://doi.org/10.1016/0017-9310(75)90222-7) · [Dry-air transport](https://ntrs.nasa.gov/citations/19770009539) · [Still-air comparison](../verification/kit_water_heater_exterior/summary.md#still-air-convection)

Positive insulation thickness and conductivity define a radial conduction
resistance for each sector. The outer surface temperature follows from
conduction balancing convection and radiation. The implicit time step
couples that loss with aluminum storage and the other heat paths.
To resolve insulation storage, supply `insulation_volumetric_heat_capacity_j_m3_k`
alongside the thickness and conductivity. Each axial heater cell and sector
then has a radial series of cylindrical insulation volumes with constant
material properties and a convection–radiation balance at the outer surface.
The initial insulation temperatures follow the steady radial heat flux for
the specified initial heater temperatures and room conditions. Replay can
advance that initial field through recorded prehistory before comparison.
When heat capacity is omitted, the layer uses its steady radial resistance.
The layer covers the curved exterior and represents radial conduction only.
The published calibration procedure documents insulation during sensor
calibration. The installed thermal insulation and emissivity for the water
heat-transfer series require separate measurements.
The Liège pipe benchmark evaluates radial storage in its documented
insulation with independently sourced foam properties. It compares the
effect on transient water temperature with the resistance-only boundary.
The 4-cell insulation calculation changes the predicted water outlet by up
to 0.304 K across the four runs. It reduces outlet RMSE in B and C and
increases it in A and D. In A, halving the time step from 2 s to 1 s changes
the calculated insulation contribution by at most 0.0052 K.
[Insulation storage comparison](../verification/water_pipe_ulg_insulation/summary.md)

Direct responses give `exterior_surface_temperatures_k` and
`exterior_heat_loss_by_axial_cell_w`, with positive watts entering the room,
and one `exterior_convection_coefficients_w_m2_k` value per axial heater cell.
With storage active, `heat_into_insulation_by_axial_cell_w` separately
reports positive watts leaving the aluminum, `insulation_temperatures_k`
lists the solid temperatures from the innermost shell to the outermost in
axial cell and sector order, and `stored_insulation_energy_j` reports
the change from the initial insulation state. The integrated room exchange
passes into `heater_ambient_loss_j`. The overall balance includes insulation
storage. This exterior formulation is exclusive with the lumped heater
ambient conductance.

In a controlled 80 s KIT solver check, the two-layer aluminum receives
250 W per sector for 30 s and cools for 50 s. Initial, inlet and air
temperatures are 293.15 K and water flow is 0.12 kg/s. The illustrative
20 mm jacket uses 0.04 W/(m·K), 56,725 J/(m³·K), a 5 W/(m²·K) outside
film coefficient and 0.8 emissivity. Use 12 axial nickel cells, 4 radial
nickel cells, 8 angular harmonics, one heater cell per piece and a
contact resistance of 3.2258 × 10⁻⁵ m²·K/W. At a 0.5 s step with four
insulation cells, the final jacket energy gain is 330.1 J and the
integrated heat to the room is 11.6 J, compared with 113.9 J for the
resistance-only layer. The outlet temperatures differ by at most
0.00244 K. Halving the step from 1 to 0.5 s changes that contribution
by at most 0.000010 K. Doubling the jacket mesh to eight cells changes
the outlet trace by at most 0.00035 K and the final jacket energy gain
to 337.3 J. The absolute energy balance residual stays below 0.000001 J
in these calculations. A measured heater pulse with power, inlet and
outlet temperatures, PM9 and an insulation surface temperature on the
same clock would test this effect on the installed apparatus.
[Heater drawing](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=250) · [Thermocouple calibration](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=221) · [Exterior sensitivity V&V](../verification/kit_water_heater_exterior/summary.md)

Replaying this controlled pulse with a virtual probe halfway along
piece 1 in sector 2 gives a largest outside-surface difference of
0.353 K at 30 s between the radial-storage and resistance-only
models. The corresponding water outlet difference peaks at 0.00244 K
at 56 s. A 2 s first-order probe would indicate a largest difference
of 0.336 K. Halving the solver step from 0.5 to 0.25 s changes the
calculated surface contribution by at most 0.0017 K across the 2 s
observation cadence. This controlled calculation compares observation
locations for the same inputs and assumed jacket. It gives the scale of
the temperature difference to resolve in a physical surface measurement.
[Replay surface probes](KIT_WATER_REPLAY.md#exterior-surface-probes)

For the same 80 s pulse with insulation storage active, changing one
exterior driver from 293.15 K to 295.15 K at 30 s changes the
predicted skin trace by up to 0.703 K for the air and 0.649 K for the
radiating surroundings. The other driver stays at 293.15 K. The outlet
changes by at most 0.000021 K in either trial. With a 0.5 s solver step,
the integrated heater exchange with the room changes from +11.6 J
to −122.1 J and −111.9 J, respectively. Positive values refer to heat
leaving the heater. This controlled sensitivity exceeds the 0.353 K
insulation contribution at the surface, so recording the boundary
temperatures helps distinguish the effects in a physical pulse test.

Electrical input defaults to `uniform_film`. Select `kit_buoyancy` in the
transient workbench or the telemetry replay settings to apply the directional
experiment to a lower-half electrical pulse. The last nonzero layout must
heat the lower three sectors equally. The local lower-half contact heat,
less any positive upper-half contact heat, is mapped from the two axial
heater pieces to the nickel mesh. Cells with contrast equivalent to 46–92
kW/m² on the lower half and within the published fluid conditions can enter
the Rayleigh screen. The uniform-film reference estimates the water-side
heat flux. The coupled electrical solve then applies the supercritical
angular increment and recomputes contact powers with the corrected nickel
temperatures. During zero command the retained lower-half layout can
continue to meet the screen as the aluminum releases stored heat. These
conditions transfer the steady calibration envelope to modelled contact
heat. The electrical onset and cooling history require independent
experimental validation. [Electrical heater V&V](../verification/kit_water_heater/summary.md)

The workbench pre-fills 0.000032258 m²·K/W from the HALA TEL-Z-SI value of 0.050
°C·in²/W for a 0.2 mm sheet at 10 psi. Installed filler thickness and clamp
pressure are unavailable, so this value defines a sensitivity scenario. The
aluminum temperatures represent effective body temperatures. Contact-layer
thermal storage, individual electrical element lag and rapid hydraulic transients
need additional measurements and modeling. Telemetry replay supports an effective
sensor response with an independently measured time constant.
[Contact material data](https://www.hala-tec.com/wp-content/uploads/E_HALA_TEL-Z-SI.pdf) · [Electrical heater V&V](../verification/kit_water_heater/summary.md)

Use the [telemetry replay](KIT_WATER_REPLAY.md) to run the electrical model with
recorded inputs and compare the predicted channel values at measured timestamps.

## References

- [Laube, apparatus, measurement reduction and water experiments](https://publikationen.bibliothek.kit.edu/1000171445/153051136)
- [Laube, Dietrich, Marocco and Wetzel, published measurement archive](https://doi.org/10.35097/1421)
- [Schmidt and Sparrow, water experiments with circumferential heating](https://experts.umn.edu/en/publications/turbulent-flow-of-water-in-a-tube-with-circumferentially-nonunifo/)
- [Van der Heijde et al., Liège transient water-pipe experiment](https://doi.org/10.1016/j.enconman.2017.08.072)
