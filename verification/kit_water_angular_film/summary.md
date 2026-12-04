# Forced-convection transfer of angular water temperatures

The comparison tests the unheated midpoint, where the sign of
`T_wall − T_bulk` distinguishes the wall temperature from the
velocity-weighted water temperature. The Schmidt–Sparrow test uses
a 30.7 mm water bore, electrically heated stainless steel and
epoxy joints between its two wall sections. Their Fig. 7 shows
the unheated wall below bulk in forced-flow cases and above bulk
when low-flow bottom heating drives secondary flow. The KIT
workbook places the unheated midpoint above bulk outside
its reported expanded band in all 126 half-heated runs. Its
smallest lower bound is +0.0385 in the workbook's normalization.
[Schmidt–Sparrow experiment, Fig. 7](https://doi.org/10.1115/1.3450822) · [Experiment abstract](https://experts.umn.edu/en/publications/turbulent-flow-of-water-in-a-tube-with-circumferentially-nonunifo/) · [KIT workbook](https://doi.org/10.35097/1421)

The scalar candidate computes the mean transfer from a velocity-weighted
radial energy balance and each angular film coefficient from the
radial diffusion equation of its Fourier harmonic. It uses
van Driest wall damping, the Kays turbulent Prandtl relation,
and circular-pipe wall shear. It assumes a scalar turbulent
diffusivity and thermally developed forced flow. The same solver
recovers the exact molecular harmonic response and the
Poiseuille limit of `Nu = 48/11` under refinement. The published
KIT PM9 temperatures are reserved for comparison.
[Wall damping](https://doi.org/10.2514/8.3713) · [Turbulent Prandtl number](https://doi.org/10.1115/1.2911398)

For the Schmidt–Sparrow forced-flow sign check, prescribe uniform
inner heat flux on the heated half and zero on the opposite half.
At Pr = 3.6 and Re = 10,300, 20,600 and 43,000 the respective
predicted ratios of unheated midpoint temperature rise to heated
arc mean temperature rise are −0.107, −0.099 and −0.095. The
denominator uses the experiment's heated arc from −80° to +80°.
This compares the sign with Fig. 7. The idealized inner heat flux
and the published figure support a sign check for the forced case.

## Transfer to the KIT geometry

The KIT comparison covers the 84 half-heated runs for which the
model's local Reynolds number at PM9 is at least 10,000. It uses
the drawn nickel wall and heater seams with the existing nominal
heat flux, bulk state and evaluated nickel conductivity. All
errors are dimensionless in the workbook's normalization.

| Wall and fluid calculation | Full profile MAE | Unheated midpoint MAE | Midpoints below bulk | Midpoints in reported bands |
| --- | ---: | ---: | ---: | ---: |
| Existing KIT angular closure | 0.093 | 0.065 | 0/84 | 12/84 |
| Radial diffusion for mean and harmonics | 0.185 | 0.230 | 60/84 | 0/84 |
| Radial diffusion harmonics with existing mean film | 0.213 | 0.269 | 72/84 | 0/84 |

With these same inputs, applying the prescribed heat flux directly
to the fluid wall gives 84 of 84 below-bulk midpoint predictions.
Including the nickel conduction layer moves 24 across the bulk
temperature. Retaining the existing mean film still leaves 72
below bulk, which identifies a discrepancy in the angular field.
Doubling the radial mesh to 256 layers changes any normalized
KIT sample by at most 0.00036. Doubling the harmonic count from 64
to 128 changes it by less than 0.000001.

## Directional turbulent heat transport

Separate radial and circumferential eddy diffusivities change the harmonic
response. Radial diffusivity sets the mean film. Molecular diffusion contributes
the same amount in both directions. Directional measurements in an air tube
show a larger circumferential turbulent contribution near the wall.
[Directional diffusivity measurements](https://doi.org/10.1016/0017-9310(72)90049-X)

Antoranz et al. report both diffusivities for a constant-property pipe DNS at
Pr = 4, bulk Re = 5,260 and friction Re = 180. The reference fixture samples
the vector curves in their Fig. 8 for the two fields and in Fig. 9 for their
ratio. At a wall distance of 2.7 wall units, the two figures give ratios of
82.0 and 82.6. The ratio is interpolated in log coordinates and continued as
the inverse wall distance below the first sample. For the absolute fields,
the last resolved point is at r/R = 0.985. The radial field falls quadratically
from there to the wall, and the circumferential field falls linearly. The
fields share a common value at the axis.
[Antoranz et al.](https://doi.org/10.1016/j.ijheatfluidflow.2015.05.007) · [Public preprint](https://e-archivo.uc3m.es/bitstreams/b4c1b8ee-f3c3-4831-8b08-e67c01ff6687/download) · [Reference samples](../../tests/reference_data/thermal_experiment/antoranz_pipe_dns.json)

All four variants use the paper's half-sine wall flux. The wall temperatures
at 16 angles in Fig. 5 of the same DNS case are a separate comparison output.
Errors are in friction-temperature units. Centered MAE removes the mean
temperature bias to isolate the angular shape. The largest temperature
change between 128 and 256 radial layers is 0.025.

| Fluid transport | Wall profile MAE | Centered MAE | Mean bias |
| --- | ---: | ---: | ---: |
| Scalar Kays | 2.879 | 2.813 | −0.529 |
| Fig. 9 ratio applied to Kays | 5.162 | 5.222 | −0.485 |
| Fig. 8 radial field in both directions | 3.549 | 3.753 | +1.632 |
| Both Fig. 8 directional fields | 2.005 | 0.953 | +1.733 |

The two published fields together reproduce the angular shape more closely
and retain a mean temperature bias. At 2.7 wall units, the published radial
eddy diffusivity is about 21 times the Kays value. Applying the large
directional ratio to the smaller Kays eddy field yields a total
circumferential-to-radial diffusivity ratio of only 1.24 at that location.

The KIT runs have local Pr from 5.30 to 7.48 and friction Re from 317 to
1,105. For this extrapolation only the Fig. 9 ratio is transferred in wall
units, with an isotropic ratio at and beyond the DNS axis distance of 180.
The absolute Fig. 8 fields are evaluated only at their source conditions.

| KIT wall and fluid calculation | Full profile MAE | Unheated midpoint MAE | Midpoints below bulk | Midpoints in reported bands |
| --- | ---: | ---: | ---: | ---: |
| Directional ratio on the Kays mean and harmonics | 0.1815 | 0.2244 | 60/84 | 0/84 |
| Directional ratio on the harmonics with existing KIT mean | 0.2085 | 0.2635 | 72/84 | 0/84 |

The ratio changes the Kays full-profile MAE from 0.1854 to 0.1815. The
existing KIT closure gives 0.0926. Radial refinement changes any normalized
sample of the directional comparison by at most 0.00035. The independent
Schmidt–Sparrow forced-flow sign check remains below bulk at the unheated
midpoint for all three tested Reynolds numbers. The KIT replay retains the
directional option as a verification model.

## Radial transport near the KIT Reynolds range

The wall-layer candidate evaluates the published Pirozzoli radial eddy
diffusivity directly. It is cubic in wall distance near the wall and linear
in the logarithmic layer. The implementation caps the inner law where it
reaches the approximately constant core diffusivity. The cap uses the
published uniform-source core curvature of 6 and the large-Péclet balance
for that source. The pipe solver retains its own velocity-weighted heat balance
for uniform wall heating. No KIT temperatures determine the wall law or the
cap. [Pirozzoli and Modesti](https://doi.org/10.1016/j.ijheatfluidflow.2024.109544)

Four constant-mean-flux DNS cases by Pirozzoli and Wei test the radial field.
Their Prandtl numbers bracket the KIT range of 5.30–7.48. Friction Reynolds
numbers are about 500 and 1,140. The reference radial eddy diffusivity is
the ratio of turbulent to molecular outward heat flux divided by Pr.
The fixture stores the two fluxes at the nearest available radial faces to
the stated wall distances. The near-wall comparison uses selected faces
at or below 25 wall units. The core comparison uses selected faces at
or beyond 0.2 radii from the wall. Both use the mean absolute natural
logarithm of the predicted-to-reference diffusivity ratio.
[Pirozzoli and Wei](https://doi.org/10.1017/jfm.2026.12214) · [Sapienza DNS archive](https://newton.dma.uniroma1.it/pipe_prandtl/) · [Reference samples](../../tests/reference_data/thermal_experiment/pirozzoli_wei_pipe_chf.json)

| Friction Re | Pr | DNS Nu | Kays Nu | Wall-layer Nu | Near-wall log MAE, Kays → wall layer | Core log MAE, Kays → wall layer |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 495 | 4 | 103.30 | 103.04 | 107.61 | 1.96 → 0.28 | 0.50 → 0.12 |
| 498 | 16 | 182.10 | 174.39 | 187.74 | 1.55 → 0.33 | 0.56 → 0.10 |
| 1,133 | 4 | 229.70 | 226.74 | 235.32 | 2.10 → 0.22 | 0.67 → 0.03 |
| 1,141 | 16 | 419.30 | 394.01 | 422.36 | 1.75 → 0.26 | 0.64 → 0.03 |

The wall-layer law improves local diffusivity in both regions of all four
cases. The mean absolute relative Nusselt error falls from 3.0% to 2.6%
across the set and increases in the two Pr = 4 cases. Doubling radial
resolution from 128 to 256 changes the wall-layer Nusselt values by at
most 0.69.

## Transfer under nonuniform heating

The Pirozzoli–Wei cases use a fixed wall value for the scalar fluctuations.
Antoranz et al. prescribe a circumferentially varying wall heat flux. Their
directional fields have different near-wall scaling. Combining the wall-layer
law with the Antoranz ratio therefore tests sensitivity to a transferred
ratio. At the original Antoranz conditions the centered temperature MAE
is 1.76 with the wall-layer law and 6.41 with the ratio applied. The two
absolute fields from the same Antoranz case gave 0.95.

| KIT wall and fluid calculation | Full profile MAE | Centered MAE | Midpoints below bulk |
| --- | ---: | ---: | ---: |
| Existing calibrated closure | 0.0926 | 0.0924 | 0/84 |
| Kays with directional ratio | 0.1815 | 0.1795 | 60/84 |
| Wall-layer law with scalar diffusivity | 0.2314 | 0.2296 | 72/84 |
| Wall-layer law with directional ratio | 0.2236 | 0.2218 | 72/84 |
| Wall-layer law and directional ratio with existing KIT mean film | 0.2161 | 0.2143 | 72/84 |

Radial refinement changes any normalized sample of the combined KIT
model by at most 0.00041. The same KIT mean film with the Kays and
directional ratio gives a full-profile MAE of 0.2085. The residual therefore
persists with fixed mean transfer and with the mean bias removed from the
profile error. The wall-layer candidate remains a verification model.

## Half-heated pipe across Reynolds numbers

The Straub archive combines a DNS at bulk Re = 5,300 and LES at 11,700,
19,000 and 37,700. Each case has Pr = 0.71, an adiabatic half and either
a constant or a sinusoidal heat flux over the heated half. Both fluxes
have the same circumferential mean. With that mean set to one, the
heated half receives either a constant flux of 2 or a half-sine with a
peak of π. The friction Reynolds number is read from the centerline
distance in the archived radial profiles.
[Straub et al. study](https://doi.org/10.1016/j.ijheatfluidflow.2019.05.003) · [RADAR data](https://doi.org/10.35097/1167)

The solver integrates each case's published azimuthally averaged
diffusivity fields and compares its wall-temperature predictions with
the archived samples. The opposite-heating cases transfer both fields
at fixed Reynolds and Prandtl numbers before applying the target heat
flux. The scalar control uses the published radial field in both
directions. The temperature error is integrated over the symmetric
half of the wall after removing the mean bias and is reported in
friction-temperature units.

| Bulk Re | Friction Re | Kays | Published radial field in both directions | Both fields, same heating | Both fields, opposite heating |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 5,300 | 181 | 0.873 | 2.804 | 0.323 | 0.334 |
| 11,700 | 361 | 0.932 | 2.506 | 0.214 | 0.234 |
| 19,000 | 550 | 1.218 | 2.441 | 0.252 | 0.274 |
| 37,700 | 1,000 | 1.696 | 2.507 | 0.437 | 0.433 |
| Mean over the eight cases | | 1.180 | 2.564 | 0.306 | 0.319 |

The mean unheated-midpoint error drops from 1.64 with Kays to 0.40
with the published directional fields. All eight source cases put the
unheated midpoint below bulk. For the two published fields, the mean
absolute relative Nusselt error is 1.82%, compared with 2.58% for Kays.
Transferring the Antoranz ratio onto Kays increases centered MAE to
1.639. The ratio alone leaves the radial mean film unchanged.

At Re = 37,700 and one wall unit from the wall, the radial fields
from constant and sinusoidal heating differ by 0.3%. The tangential
diffusivity for constant heating is 1.85 times the sinusoidal value.
The small change in the reconstructed angular error when the two fields
are swapped shows that changing local near-wall diffusivity by this amount
has limited influence on the resulting wall temperature in these cases.
Including the separately resolved circumferential transport matters
more than choosing the case-matched field within this paired benchmark.

The comparison uses 256 radial layers and 2,048 harmonics. The largest
pointwise changes from doubling radial and angular resolution are 0.017
and 0.016, respectively. The maximum angular-refinement MAE is 0.0010.
The full wall average implied by the archived global Nusselt value and
the quadrature of the archived temperatures differ by at most 0.081.
[Per-case comparison and provenance](straub_pipe_evidence.json)

To reproduce the comparison, download the original TAR from RADAR and run
`python scripts/straub_pipe_angular_film_vv.py <archive.tar> --output <evidence.json>`
with `src` and the repository root on `PYTHONPATH`.

## Nickel wall and thermocouple response

The cylindrical conduction solver relates an imposed bore-temperature
mode to the heat flux entering the nickel and the temperature at the
drawn junction depth. It uses the 17.1 mm bore, the 1.25 mm nickel wall,
temperature-dependent conductivity evaluated at the local mean, and
the nickel heat capacity used in the transient solver. Radial transfer
preserves heat flux at ring interfaces in logarithmic radius. The
steady radial and circumferential limits and the complex transient
solution were checked against closed-form solutions.

The table uses the 84 higher-Reynolds PM9 cases, a fixed outer heat flux
and prescribed sinusoidal temperature modes. Junction amplitude is
relative to the bore amplitude. The short circumferential wave has an
illustrative wavelength of approximately 100 viscous wall units. It is
resolved as the nearest full circumferential mode of the drawn bore.

| Frequency [Hz] | Uniform around the bore | Short circumferential wave |
| ---: | ---: | ---: |
| 0.1 | 0.9997–0.9998 | 0.0021–0.192 |
| 1 | 0.974–0.976 | 0.0021–0.192 |
| 10 | 0.400–0.408 | 0.0021–0.167 |
| 100 | 0.0338–0.0351 | 0.0016–0.0271 |

Changing the outer boundary from fixed flux to a specified coefficient
of 30,000 W/(m²·K) changes the uniform-mode junction amplitude by up to
0.231 at 0.1 Hz and 0.0014 at 10 Hz. This coefficient tests sensitivity
to the outer boundary. Doubling the radial resolution from 128 to 256
changes the calculated admittance by at most 0.000008 relatively.

The water-to-nickel effusivity ratio ranges from 0.090 to 0.093. The
wall thickness adjusted for diffusivity using the conjugate channel
DNS convention ranges from 4.13 to 14.37. For specified uniform modes
at 10 and 100 Hz, a molecular water half-space coupled to this wall
gives bore temperature amplitudes of roughly 8% of its wall-free
conductive response to the same source. This is a single-mode
comparison. Tiselj et al. show that RMS wall-temperature fluctuations
depend on the turbulent spectrum as well as thickness and effusivity.
The KIT replay does not supply that spectrum.
[Tiselj et al., Pr = 5 and 7 conjugate channel DNS](https://doi.org/10.1115/1.1389060) · [Per-mode results](wall_frequency_evidence.json)

Run `python scripts/kit_water_wall_frequency_vv.py` from the repository
root with `src` and the root on `PYTHONPATH`.

## Separating wall conduction from the fluid response

Neuhauser et al. report isoflux and conducting-wall simulations at the
same bulk Re = 5,300. The ratio of outer to inner radius is 1.2.
The plotted centerline distance gives friction Re = 181.22 in wall units.
Figure 5 supplies the temperature amplitude at the interface and five
viscous wall units into the solid for Fourier orders 1, 2 and 6. The
fixture contains selected points from the published vector curves.
[Neuhauser et al., Figs. 5 and 7](https://arxiv.org/abs/2610.12709) · [Source dataset](https://doi.org/10.35097/26za20q32xsz43yk)

Using the isoflux temperature amplitude to determine the fluid
admittance, the cylindrical wall calculation predicts the separate
conducting-wall cases. The mean absolute relative error across
15 interface amplitudes is 0.56% at Pr = 0.025 and 0.65% at Pr = 0.71.
At five wall units inside the solid the corresponding errors are 0.50%
and 0.46%. At Pr = 0.71 for equal solid and fluid conductivities, roughly
96% of the order-one outer flux amplitude reaches the fluid. For order
six the fraction is 44%. The comparison checks mean temperature modes.

Figure 7 provides separate radial and circumferential turbulent
Prandtl numbers for orders 1 and 2 at Pr = 0.71. The solver can now
use these two coefficients for each angular order while retaining a
separate radial law for the mean. At distances below the first sampled
point the Prandtl curves continue as linear and quadratic functions of
wall distance, respectively. Beyond the plotted region they approach
a common value at the pipe axis. Eddy diffusivity in each direction
is calculated as eddy viscosity divided by the corresponding
turbulent Prandtl number. Varying the eddy viscosity independently
separates momentum closure from thermal closure. The published
viscosity comes from the Straub smooth-pipe DNS at the same bulk Re.
[Straub et al. DNS](https://doi.org/10.35097/1167)

| Mode closure, Pr = 0.71, orders 1 and 2 | Interface mean absolute relative error | Solid mean absolute relative error |
| --- | ---: | ---: |
| Isoflux reference admittance and conducting wall | 0.42% | 0.33% |
| Kays and modeled viscosity | 4.46% | 3.63% |
| Kays and DNS viscosity | 21.11% | 17.29% |
| Mode-specific Prandtl profiles and modeled viscosity | 14.64% | 12.05% |
| Shared order-one Prandtl profiles and DNS viscosity | 1.02% | 0.81% |
| Mode-specific Prandtl profiles and DNS viscosity | 0.65% | 0.54% |

At a distance of 90 wall units, the modeled eddy viscosity is
24.86 times molecular viscosity. The DNS gives 14.10. The gain of
the mode-specific model here depends on the momentum profile as
well as the directional thermal data. Validation at Pr = 0.71 and
one Reynolds number supports the independent wall calculation and
the mode-resolved representation. The high-Pr water closure still
requires its own momentum and thermal comparisons.
[Per-mode comparison](neuhauser_conjugate_evidence.json)

To reproduce the result, use the same Straub RADAR TAR as in the half-heated
benchmark. Run `python scripts/neuhauser_conjugate_pipe_vv.py <archive.tar>`
with `src` and the repository root on `PYTHONPATH`.

## Smooth-pipe momentum near the KIT range

The Cess option replaces the mixing-length profile's outer scaling with
the circular-pipe expression. The solver obtains axial velocity from the
linear total shear balance and no slip. Both the enclosed mass flow and
the eddy viscosity supplied to the thermal law use the selected momentum
closure. The Cess coefficients are fixed at 0.387 for the Kármán constant
and 25.71 for wall damping. The constants come from published pipe-flow
studies. No KIT wall temperatures or experimental pressure drops set
the closure. [Cess expression and damping](https://arxiv.org/abs/2604.09454) · [Pipe Kármán constant](https://doi.org/10.1017/jfm.2021.727)

| DNS friction Re | Axial velocity RMSE in wall units, mixing length → Cess | Bulk Re error at equal wall shear, mixing length → Cess | Outer total-viscosity log MAE, mixing length → Cess |
| ---: | ---: | ---: | ---: |
| 179.57 | 1.90 → 0.49 | −12.37% → −2.42% | 0.505 → 0.115 |
| 495.26 | 1.40 → 0.37 | −6.96% → +2.39% | 0.724 → 0.119 |
| 1,133.25 | 1.52 → 0.37 | −6.35% → +2.45% | 0.855 → 0.170 |

The velocity comparison uses cell-centre coordinates. Total viscosity is
inferred from the colocated turbulent and viscous shear at radial faces.
The outer metric covers the selected faces between 0.20 and 0.85 radii
from the wall. The tabulated stresses sum to the circular-pipe total
shear within 0.00084 in wall units. A 256-to-512 layer refinement changes
the Cess bulk velocity by at most 0.0022 friction velocity units.
[Pirozzoli and Wei DNS](https://doi.org/10.1017/jfm.2026.12214) · [Momentum and heat-transfer results](pipe_momentum_evidence.json)

Across the four uniform-heating DNS cases at Pr = 4 and 16, replacing
the momentum closure raises the Kays Nusselt error from 2.97% to 8.42%.
Using the independently specified wall-layer thermal diffusivity makes
the same momentum replacement reduce the Nusselt error from 2.59% to
2.23%. For the two modes in the Pr = 0.71 conducting-wall check,
combining Cess and the same mode-specific turbulent Prandtl laws reduces
the interface error from 14.64% to 2.03%. The independent DNS momentum
profile with those thermal laws gives 0.65%.

The 84 KIT PM9 comparisons keep the same flow, nickel geometry, heater
power and wall shear estimate. With the directional ratio on the Kays
eddy field, switching to Cess increases the normalized profile MAE
from 0.1815 to 0.2023. With the independently specified wall-layer
diffusivity and the same directional ratio, MAE moves from 0.2236 to
0.2206. In that pair, the mean film changes by at most 0.53% and each
angular film coefficient is identical. Both wall-layer variants put
72 of 84 unheated midpoints below bulk. The present calibrated KIT
closure gives 0.0926. The Cess option is available in the smooth-pipe
solver for evaluating candidate fluid models.

Run `python scripts/pipe_momentum_profile_vv.py` with `src` and the
repository root on `PYTHONPATH`.

## Axial development of the angular temperature field

The thermal entry solver advances each Fourier mode from a uniform fluid
temperature at the start of heating. The radial finite-volume balance
includes convection by the smooth-pipe velocity profile, radial and
circumferential diffusion, and heat spreading in the annular solid wall.
The mean mode conserves applied heat in the fluid enthalpy rise. The model
uses fixed properties, a developed velocity profile and local solid
conduction in each cross-section. Axial diffusion and buoyancy fall
outside this formulation. Tests recover the exact fully developed laminar
Nusselt numbers through order three and check the conjugate wall flux
balance through order four.

Figure 4 of the independent developing-flow simulation supplies local
Nusselt curves and the distance to within 1% of the developed value.
The archived fixture records the digitized vector curves and the 1%
markers for both Reynolds numbers and Prandtl numbers. Each mode uses the
wall-to-velocity-weighted temperature difference in the same angular slice.
The table shows entrance lengths in bore radii. The Cess velocity profile
is paired with Kays scalar diffusivity, separately published fully
developed half-sine diffusivities, or published mode-specific thermal
Prandtl profiles at Re = 5,300.
[Developing-flow reference](https://doi.org/10.1088/1742-6596/3173/1/012040) · [Straub diffusivities](https://doi.org/10.35097/1167) · [Mode-specific thermal profiles](https://arxiv.org/abs/2610.12709)

| Bulk Re at Pr = 0.71 | Mode | Reference | Kays | Straub | Mode-specific |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 5,300 | 0 | 33.5 | 49.6 | 40.9 | 49.6 |
| 5,300 | 1 | 117.9 | 191.8 | 113.8 | 131.9 |
| 5,300 | 2 | 36.8 | 80.4 | 41.4 | 50.2 |
| 19,000 | 1 | 76.8 | 192.6 | 135.4 | |

At Re = 5,300 the Straub field reduces the sampled local Nusselt
mean absolute relative error for mode one from 8.86% to 0.92%. At
Re = 19,000 the same transfer procedure still overpredicts the 1%
entrance length for mode one by 76%. Local Nusselt errors and the entry
length test different properties of the developing field.

In the 84-run KIT replay, PM9 is 131 bore radii downstream of the heating
start. Geometry, heater powers and bulk properties stay fixed between the
PM9 and developed comparisons, using Cess, wall-layer radial diffusivity
and the published directional ratio. The first wall harmonic reaches
97.5–99.1% of its developed amplitude at PM9. The normalized profile MAE
falls from 0.2206 in the developed calculation to 0.2074 at PM9. Both
calculations put the unheated midpoint below bulk in 72 runs and place
zero midpoint predictions inside the reported bands. The maximum relative
enthalpy balance residual is 1.9 × 10⁻¹³. Doubling the radial and angular
resolutions changes the normalized profile by at most 0.00034 at the four
checked flow extremes. [Entrance and KIT evidence](thermal_entry_evidence.json)

Run `python scripts/kit_water_thermal_entry_vv.py <straub_archive.tar>`
from the repository root with `src` and the root on `PYTHONPATH`.

## PM9 observation and applied heat flux

The thermal entrance solver samples the steady annulus solution at the
0.80 mm junction depth. The virtual ring has the same 12 angular positions
as PM9. Appendix B.4 uses a fifth-order fit to that ring and a prescribed
outer flux to reconstruct the bore. The published archive contains a
workbook and its methods document. The two half-heated workbook sheets
give the reduced bore distribution and its expanded uncertainty. A
comparison to measured junction temperatures or local delivered heater
powers requires additional channels.
[Published archive and workbook](https://doi.org/10.35097/1421) · [Reduction, Appendix B.4](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=216)

The 84-run comparison holds fluid properties, the directional diffusivity
and the nominal sector powers fixed. The alternate forward boundary
uses two edge gaps instead of six seams at equal total power. The
reduction variants all use the same virtual junction temperatures from
the six-seam run. This isolates the Fourier truncation, the assumed
contact layout, and the replacement of nominal power by the sheet's
calorimetric heat in the inverse problem.

| PM9 prediction | Normalized profile MAE | Unheated midpoint MAE | Midpoint below bulk | Inside the midpoint band |
| --- | ---: | ---: | ---: | ---: |
| Direct bore, six seams | 0.2074 | 0.2642 | 72 | 0 |
| Direct bore, two edge gaps | 0.2545 | 0.2736 | 72 | 0 |
| Reduced junctions, six seams and nominal heat | 0.2024 | 0.3295 | 72 | 0 |
| Reduced junctions, two edge gaps and nominal heat | 0.1991 | 0.3418 | 72 | 0 |
| Reduced junctions, two edge gaps and calorimetric heat | 0.1987 | 0.3419 | 72 | 0 |

The five-mode reduction increases the unheated-midpoint error even as
the full-profile score falls. Within that reduction the change from
six seams to two edge gaps moves the normalized midpoint by up to
0.0188. Substituting calorimetric flux in the inverse step moves it by
at most 0.00050 at fixed junction temperatures. Calorimetric heat
ranges from 1.0% below to 6.9% above nominal. The normalized shape is
invariant under a common heat scaling in the forward and inverse steps
of this fixed-property linear model. At a common local bulk
temperature, scaling the forward heat increases the mean bore
temperature-rise MAE from 0.132 K to 0.324 K.
[PM9 observation evidence](thermal_entry_observation_evidence.json)

Run `python scripts/kit_water_thermal_entry_vv.py --kit-observation`
with `src` and the repository root on `PYTHONPATH`.

## Directional heat transport from transverse velocity variance

The Baughn–Launder closure uses the circumferential-to-radial velocity
variance ratio as the turbulent diffusivity ratio. It assumes a common
transport time scale for the two directions. The pipe implementation
enforces the no-slip scaling of the fluctuations at the wall and
equality of the transverse variances at the axis. The Pirozzoli–Wei
samples at friction Re of 180, 495 and 1,133 supply the velocity fields.
Radial RMS is interpolated to the circumferential RMS location before
squaring. The calculation interpolates the logarithm of the ratio in
logarithmic wall distance and friction Re at fixed geometric position.
The turbulent radial diffusivity and smooth-pipe momentum model are
fixed across the three water-rig variants.
[Baughn et al.](https://doi.org/10.1115/1.3246661) · [Velocity statistics](https://newton.dma.uniroma1.it/pipe_prandtl/) · [Reference samples](../../tests/reference_data/thermal_experiment/pirozzoli_wei_pipe_transverse_variance.json)

In the Antoranz half-sine DNS at Pr = 4, the velocity-variance model
gives a diffusivity ratio of 592 at one wall unit and 8.93 at ten
wall units. The scalar-flux DNS gives 267 and 17.15 at those locations.
With the same published local radial field, the velocity-variance
closure gives a centered wall-temperature MAE of 0.976 friction
temperature units. Both published thermal fields give 0.959.
Pairing the velocity-variance ratio with the wall-layer radial law
raises the centered MAE to 5.211. Testing the directional ratio needs
an independent constraint on the absolute radial transport.
[Half-sine thermal DNS](https://doi.org/10.1016/j.ijheatfluidflow.2015.05.007)

The earlier copper tube provides four angular temperature profiles at
Pr = 7.31–7.59 in a different conducting wall. Its comparison uses the
drawn 16 mm bore, 1.8 mm copper wall, 0.75 mm junction depth and
station at 60 diameters. The virtual copper sensor ring is reduced to
four Fourier modes. The 84 nickel cases use the same PM9 observation as
above with two edge gaps and nominal power for the inverse step. Neither
set of wall temperatures supplies transport coefficients.
[Copper tube experiment](https://doi.org/10.1016/j.ijheatmasstransfer.2022.122734)

| Circumferential turbulent closure | Copper reduced profile MAE | Nickel reduced profile MAE | Nickel unheated midpoint MAE | Nickel midpoint below bulk |
| --- | ---: | ---: | ---: | ---: |
| Equal to radial diffusivity | 0.0875 | 0.2051 | 0.3504 | 80/84 |
| Transferred temperature-based ratio | 0.0858 | 0.1991 | 0.3418 | 72/84 |
| Transverse velocity-variance ratio | 0.0835 | 0.1918 | 0.3299 | 72/84 |

All four copper unheated midpoints have the measured positive sign.
The velocity-variance calculation still underpredicts those dimensionless
temperatures by 0.075–0.113. At PM9, no unheated-midpoint prediction is
within the reported band. The first cosine coefficient measured from the
heated crown averages 1.186 in the velocity-variance prediction and
0.913 in the nickel experiment. The modeled heated-to-unheated contrast
is therefore already too large at the lowest angular order. Doubling
radial and angular resolution changes the normalized temperature by at
most 0.00041 at the copper stations and 0.00137 at the two nickel flow
extremes. [Directional transport results](directional_water_transfer_evidence.json)

Run `python scripts/kit_water_directional_transfer_vv.py` from the
repository root with `src` and the root on `PYTHONPATH`.

## Radial transport with tabulated heat flux and wall heating

The constant-wall-flux core law retains the Pirozzoli inner scaling
and uses the core curvature of 7 for wall heating with the
centreline-to-bulk velocity ratio from the selected momentum model.
The cylindrical heat balance gives total core diffusivity in viscosity
units as `Re_tau * (U_center / U_bulk) / (2 * C_w)`. The molecular
part is then removed to obtain the turbulent contribution.
[Pirozzoli and Wei, Table 2 and Eq. 4.16](https://www.cambridge.org/core/journals/journal-of-fluid-mechanics/article/effects-of-thermal-forcing-on-turbulent-heat-transfer-in-pipe-flow/53E5427CB7DEFFAABF39C6F5222DCB59)

The second calculation derives the radial eddy diffusivity directly from
the DNS. With `q_t` and `q_m` the colocated turbulent and molecular
radial fluxes, `alpha_t / nu = q_t / (Pr * q_m)`. The six profiles
span nominal friction Re of 180, 500 and 1,140 at Pr of 4 and 16.
The samples stop near `y/R = 0.85`, where the molecular gradient
still resolves the flux ratio. The analytic wall limit has cubic
scaling and the core approaches constant diffusivity. The
first interpolation uses log Pr and log friction Re at fixed `y/R`.
The second transfers the inner profile at equal `y+` and the core
at equal `y/R`. The blend spans the inner damping scale
`y+ = 10 / 0.459` and the start of the measured core `y/R = 0.20`.
Both friction Re = 500 cases are omitted when testing the
interpolations against their radial fluxes and Nusselt numbers.
[DNS archive](https://newton.dma.uniroma1.it/pipe_prandtl/) · [Checksummed flux samples](../../tests/reference_data/thermal_experiment/pirozzoli_wei_pipe_chf_transfer.json)

| Radial transport | Held-out Nu at Pr = 4 | Held-out Nu at Pr = 16 | Copper reduced profile MAE | Nickel reduced profile MAE |
| --- | ---: | ---: | ---: | ---: |
| Published reference Nu | 103.30 | 182.10 | | |
| Uniform-source core law | 107.04 | 187.28 | 0.0835 | 0.1918 |
| Constant-wall-flux core law | 107.36 | 187.54 | 0.0834 | 0.1901 |
| Geometric flux interpolation | 85.08 | 150.71 | 0.0605 | 0.1717 |
| Inner and outer flux interpolation | 93.02 | 165.57 | 0.0640 | 0.1746 |

As a separate source check, integrating the archived velocity and
temperature profiles recovers the six published Nusselt numbers within
0.03%. Using the radial flux ratio from the matching run in the
reduced solver gives Nusselt numbers 5.1–5.3% low. The archived
temperature profiles and the model reconstructed from archived fluxes
provide two distinct references for judging the interpolation.

At the held-out Reynolds number the two-scale interpolation reduces the
near-wall log diffusivity MAE from 0.260 to 0.111 at Pr = 4 and from
0.292 to 0.110 at Pr = 16 compared with geometric interpolation. Its
Nusselt errors are still −10.0% and −9.1%, respectively.

The copper and nickel replays use the same velocity-variance ratio
for circumferential transport, wall geometry, total heat and sensor
reduction in all four variants. Measured angular temperatures enter
only the error assessment. The two-scale interpolation brings the
first nickel cosine coefficient from 1.186 to 1.161, against 0.913
measured. It computes 72 of 84 reduced unheated midpoints below bulk
and places zero inside the measured bands. The maximum profile change
under joint radial and angular refinement at the two nickel flow
extremes is 0.00133. Both flux interpolations remain candidates for
verification because of their independent heat-transfer errors and
the unheated-side mismatch.

Evaluating water properties at the reduced bore temperature extremes
gives wall spans of 4.1–21.2 K. At the hot wall the kinematic viscosity
is 8.4–31.9% lower and molecular thermal diffusivity is 1.2–5.2% higher
than at the cool wall. These ranges quantify the input to a variable-
property test. They give no direct estimate of a secondary-flow speed.

Run `python scripts/kit_water_radial_flux_vv.py` from the repository
root with `src` and the root on `PYTHONPATH`.
[Radial transport and water-rig evidence](radial_flux_transfer_evidence.json)

## Weak secondary circulation from buoyancy

The local cross-sectional calculation uses the thermal entrance solution
to evaluate water density in the bore. The upward body force is
`g (rho_bulk - rho(T)) / rho_bulk`. A clamped Fourier–Jacobi streamfunction
solves the incompressible Stokes balance with Cess turbulent viscosity.
The wall has zero normal and tangential velocity. The comparison
evaluates molecular viscosity at the bulk temperature or at the local
radial mean temperature, with the same turbulent viscosity in both.
This separates changes in molecular stress from the density variation
that drives buoyancy.

The volume fluxes from the streamfunction carry the baseline temperature
through the radial and circumferential cell faces. Each internal face
has one heat flux shared by its two cells. The first-order temperature
response solves the same radial conduction operator and conducting
annulus as the baseline while fixing the outer heat flux and the
velocity-weighted bulk temperature. The virtual thermocouples use the
same five-mode observation as the preceding nickel comparisons.
There is no feedback of the perturbation on the crossflow in this
local response. The model omits axial development of the secondary flow
and the transverse force from anisotropic Reynolds stress gradients.
Variable-property simulations show that these stresses can drive
secondary circulation even without buoyancy.
[Variable-property pipe DNS](https://doi.org/10.1016/j.ijheatfluidflow.2025.109791)

The analytical check uses a linear horizontal variation in the upward
body force on a disk and recovers the clamped polynomial streamfunction.
A force depending only on height produces the hydrostatic solution.
With the polynomial circulation and a harmonic bore temperature,
the temperature solver recovers the analytical orthogonal Fourier
response while conserving the section's heat.

| Hydrothermal model at PM9 | Reduced profile MAE | Unheated midpoint MAE | Midpoints below bulk | Midpoints in band |
| --- | ---: | ---: | ---: | ---: |
| Forced flow | 0.19010 | 0.32703 | 72/84 | 0/84 |
| Buoyancy at bulk molecular viscosity | 0.19018 | 0.32703 | 72/84 | 0/84 |
| Buoyancy with radial-mean molecular viscosity | 0.19019 | 0.32703 | 72/84 | 0/84 |

The peak transverse speed in the last variant is 1.84 mm/s and the
largest speed relative to bulk axial velocity is 0.39%. The largest
wall harmonic correction is 1.18% of the mean bore-to-bulk temperature
difference. The largest change in the normalized unheated midpoint is
0.012. The ratio of net cross-sectional heat source to the sum of
absolute sources stays below 1.2 × 10⁻¹⁶. Refining the radial and angular
meshes and the Stokes basis changes any normalized temperature correction
in the two checked flow extremes by at most 0.00053.

Across 42 nominally matched upper and lower heating pairs, the mean
lower-minus-upper difference in the first heated-aligned cosine
coefficient is +0.0675 in the experiment. The calculation with density
and radial viscosity variation gives −0.0039. Weak buoyancy of this
form is too small to account for the residual in the tested turbulent
range. The local calculation remains a verification option.

Run `python scripts/kit_water_secondary_flow_vv.py` from the repository
root with `src` and the root on `PYTHONPATH`.
[Secondary-flow evidence](secondary_flow_evidence.json)

## Axial momentum with temperature-dependent molecular viscosity

The parallel-flow section solver balances an imposed axial pressure
gradient with the divergence of radial and circumferential shear
stress. It integrates positive dynamic viscosity over the half-cell
resistances on both sides of each face. The bore wall enforces no slip.
The pressure gradient can be prescribed directly or found from the
specified bulk velocity. The wall shear integrated around the bore
closes against the section pressure force.

Verification recovers the constant-viscosity Poiseuille profile and
the logarithmic radial profile for `mu / mu_0 = 1 + b (r/R)^2`. A
rotation of the viscosity distribution rotates the local wall shear
and gives the same pressure gradient at fixed bulk velocity. A
nonuniform viscosity field gives the same velocity and shear when
driven by a pressure gradient or by its corresponding bulk speed.

The independent DNS comparison uses the prescribed sinusoidal heat
flux and the molecular viscosity exponent of −3. The unperturbed
temperature is solved with the constant-property thermal model and
its wall amplitude is 85.3 friction-temperature units. The DNS
reports about 65. The test therefore compares shear response with a
known difference in the driving temperature field. Cess eddy viscosity
is held at the reference state. The DNS values below are the approximate
changes given in the discussion of Fig. 4(a).
[Antoranz et al., Table 1 and Fig. 4](https://doi.org/10.1016/j.ijheatfluidflow.2025.109791)

| Reference temperature / friction temperature | DNS hot / cool friction velocity change | Computed hot / cool change |
| ---: | ---: | ---: |
| 1,000 | −2.5% / +2.5% | −3.3% / +3.4% |
| 500 | −6.0% / +6.0% | −6.6% / +6.7% |
| 250 | −12% / +14% | −13.0% / +13.4% |

The KIT replay uses the previous thermal entrance field and evaluates
water viscosity at the predicted temperature. It fixes the bulk speed
and Cess eddy viscosity. The three profiles use bulk molecular
viscosity, its circumferential average at each radius, and the full
radial and angular viscosity field. The results represent a local
PM9 pressure gradient. An axial integral with the complete temperature
and geometry history is required before comparing it to the measured
pressure drop between the test taps.

At fixed bulk speed, the full viscosity field reduces the predicted
local pressure gradient by 1.25–8.41% relative to bulk viscosity.
The radial average alone gives a 1.23–7.81% reduction. Resolving the
angular viscosity variation adds a 0.03–0.69% reduction relative to
the radial-average calculation, while the hot and unheated crowns
differ in wall shear by 2.0–10.6% of the circumferential mean.
The relative pressure-force residual is below 2.6 × 10⁻¹³.
Doubling both mesh dimensions at the two flow extremes changes
the pressure-gradient ratio by at most 0.000061 and the shear span
by at most 0.00021.

At fixed thermal field the changed velocity weighting raises the mixed
water temperature by 0.002–0.079 K. The reduced normalized wall-profile
MAE moves from 0.1901 to 0.1915. The first harmonic moves from 1.1835
to 1.1857, against 0.9134 measured. The 72 below-bulk midpoint
predictions persist. This comparison isolates the change in the
temperature averaging. A coupled temperature solve is still needed to
predict changes in the wall temperature and the turbulent heat flux.

Run `python scripts/kit_water_viscosity_momentum_vv.py` from the
repository root with `src` and the root on `PYTHONPATH`.
[Axial momentum and reweighting evidence](viscosity_momentum_evidence.json)

## Axial energy balance with the resolved velocity field

The reported pressure-gradient reduction is relative to the
constant-viscosity prediction at the same flow. Warmer water near the
wall has lower molecular viscosity, so less pressure gradient is
required to maintain the prescribed flow rate. PM9 supplies a local
comparison. The experimental pressure taps integrate over a test span.

The earlier temperature calculation held the wall temperatures fixed
while recomputing the mixed mean using the new velocity weights. The
weighted mixed temperature rises. For a fixed wall, the normalized
deviation from one is `(T_wall - mean(T_wall)) / (mean(T_wall) - T_bulk)`.
Raising the mixed temperature shrinks the denominator and amplifies the
angular contrast. The first cosine amplitude was already too large,
so this reweighting increases the profile error.

The developed section energy solver uses the resolved velocity inside
the energy equation. The imposed total heat flux fixes the axial
gradient of mixed-mean temperature. Each cell receives its own share
of this axial heat transport from the local velocity. The same
radial and circumferential thermal diffusivities, nickel geometry,
heating boundary and thermocouple reduction are used throughout.
An analytical comparison checks the colder wall harmonic produced
by faster flow on one side under uniform heating.
[Constant-wall-flux energy balance](https://www.cambridge.org/core/journals/journal-of-fluid-mechanics/article/effects-of-thermal-forcing-on-turbulent-heat-transfer-in-pipe-flow/53E5427CB7DEFFAABF39C6F5222DCB59)

The comparison includes two fully developed calculations and a
finite-entry estimate formed by adding their matched difference to
the original PM9 prediction. The latter estimates the developed
velocity effect on the PM9 field. The closure keeps turbulent heat
transport fixed and does not develop the changed velocity from the
heating entrance.

| KIT calculation | Normalized profile MAE | Mean first cosine amplitude | Unheated midpoint below bulk |
| --- | ---: | ---: | ---: |
| Existing finite entrance field | 0.19010 | 1.18346 | 72/84 |
| Fixed wall with reweighted mixed temperature | 0.19150 | 1.18569 | 72/84 |
| Fully developed with constant-viscosity velocity | 0.19751 | 1.19610 | 72/84 |
| Fully developed with variable-viscosity velocity | 0.19789 | 1.19660 | 72/84 |
| Finite entrance with developed velocity correction | 0.19046 | 1.18394 | 72/84 |

The observed mean first amplitude is 0.91345. Resolving the axial
energy balance cuts roughly three quarters of the earlier score
increase, while the first amplitude remains 30% too high. The
developed mean bore-to-bulk excess falls by 0.002–0.106 K after
changing the velocity field. No unheated midpoint enters its reported
band. The net heat balance closes to 3.6 × 10⁻¹⁶ relative to the
imposed input. Mesh refinement at the two flow extremes changes the
corrected normalized midpoint by up to 0.00027.

Run `python scripts/kit_water_viscosity_momentum_vv.py --energy-check`
from the repository root with `src` and the root on `PYTHONPATH`.
[Energy coupling and PM9 evidence](viscosity_energy_evidence.json)

## Criteria for the next comparison

Use the conservative axial energy balance while testing the first
angular mode. The matched flows leave a first-mode discrepancy of
about 0.27, which is much larger than the local effect of updating
axial velocity. Turbulent radial and circumferential heat fluxes at
the relevant Prandtl numbers remain an independent validation target.
A variable-property crossflow test should include the transverse
Reynolds-stress force and check it separately from gravity. Direct
junction and per-heater temperature and power measurements would allow
an independent check of local contact and heat loss.
[Variable-property pipe DNS](https://doi.org/10.1016/j.ijheatfluidflow.2025.109791)

For a KIT replacement, require lower full-profile MAE than the existing
closure and agreement with the measured sign and expanded bands at the
unheated midpoint. Replay the same 84 runs with fixed geometry, power
and bulk state. Keep lower-Reynolds orientation pairs separate because
they also test buoyancy-driven circulation.

Reproduce the calculation with `python scripts/kit_water_angular_film_vv.py`
from the repository root with `src` and the root on `PYTHONPATH`.
[Per-run evidence](evidence.json) · [Archived KIT baseline](../kit_water_rig/evidence.json)
