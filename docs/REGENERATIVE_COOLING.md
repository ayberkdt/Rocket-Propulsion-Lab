# Regenerative cooling: coupled gas, wall and coolant

`rocket_propulsion.heat_transfer.regen_chamber` solves the thermal state of a
regeneratively cooled thrust chamber station by station. It follows the
marching scheme of NASA's Rocket Thermal Evaluation (RTE) code as documented by
Wadel [WADEL]: the coolant is marched along its flow direction and, at each wall
station, the gas-side film coefficient, conduction through the hot wall and the
coolant-side film coefficient are solved together for the hot-wall
temperature. Each part reuses a module that is verified on its own.

Tests: `tests/test_regen_chamber.py` (10 tests). HTTP route:
`POST /api/v1/regen-chamber`; workbench view: **Nozzle → Regenerative cooling**.

## Public API

Frozen gas inputs and station queries have explicit ownership/domain checks;
balanced extreme arithmetic is evaluated before float export. The scope,
counterexamples and adversarial controls are recorded in
[HOT_GAS_CONTRACT_REVIEW.md](HOT_GAS_CONTRACT_REVIEW.md). Arithmetic range does not
extend the correlation's physical validation envelope.

Solver option admission and material applicability are documented in
[REGEN_SOLVER_ADMISSION_REVIEW.md](REGEN_SOLVER_ADMISSION_REVIEW.md).
`result.wall_property_use` records the conductivity actually selected and the
source/condition of its material temperature comparison. User overrides carry
their own basis; positive temperature differences alone do not assess liner
stress, creep, fatigue or life.

The consumed contour is copied and checked before fluid work or axial dispatch;
the prescribed and coupled Bartz paths share `snapshot_thermal_contour`.
See [REGEN_CONTOUR_CONTRACT_REVIEW.md](REGEN_CONTOUR_CONTRACT_REVIEW.md) for station
ordering, representation coherence, ownership attacks and the limits of this
check. Unused contour metadata and prescribed flow-field accuracy remain outside
its scope.

```python
from rocket_propulsion.heat_transfer.regen_chamber import (
    ChannelProfile, Coolant, CoolingChannels, HotGas, bartz_coefficient,
    hot_gas_from_propellant, solve_regen_chamber,
)
```

- `CoolingChannels(count, width_m, height_m, hot_wall_thickness_m,
  roughness_m=0, helix_angle_deg=0)` describes constant channels;
  `ChannelProfile(x_m, width_m, height_m, hot_wall_thickness_m, count,
  roughness_m=0, helix_angle_deg=0)` tabulates width, depth and hot-wall
  thickness along the chamber (linear in x; the contour must lie inside the
  table), for example channels narrowed at the throat; `count` may be one
  value per row, so the channel count can change along the chamber
  (bifurcation or merge). Helix angles satisfy 0 ≤ β < 75°.
- `solve_regen_chamber(..., wall_model="2d")` replaces the land-fin model by a
  two-dimensional finite-volume solution of the half-pitch wall cross-section
  at every station (`heat_transfer.channel_wall.solve_channel_wall_section`):
  hot face with Bartz film and gas radiation, coolant film on the channel
  floor and side, adiabatic symmetry planes and land top, elimination within
  the profile of the matrix, Bartz and coolant coefficients iterated on the
  field's mean wall temperatures. Stations then report the peak hot-wall temperature (above
  the channel centre) and its mean. For the methane example the peak is
  912.6 K against 894.2 K from the fin model, and the heat load 1 % lower.
  `closeout_thickness_m` (and `closeout_conductivity_w_m_k`) adds the
  closeout bonded to the lands: its underside is cooled by the coolant and
  its outer face is adiabatic, so heat reaching the land top returns to the
  channel ceiling.
- `axial_conduction=True` couples the stations through conduction along the
  wall (metal section `k (t + land share · h) + k_c c` per unit
  circumference, mid-wall temperatures). Each station's response to an
  imposed flux is linearised from its gas- and coolant-side resistances and
  the network is solved implicitly (tridiagonal) between marches, until the
  axial fluxes change by less than 1e-6 of the peak gas flux; a plain
  fixed-point iteration diverged on the methane example. The fluxes sum to
  zero. In the example the throat peak falls from 894.2 to 890.5 K and the
  largest axial flux is 1.2 % of the peak gas flux (4 outer iterations).

- `hot_gas_from_propellant(propellant_pair, chamber_pressure_pa,
  oxidizer_fuel_ratio=None, throat_radius_of_curvature_m)` builds the frozen
  chamber state (T₀, c*, cₚ, μ, Pr, γ and the H₂O and CO₂ mole fractions) from
  the CEA-gated equilibrium solver and its transport properties.
- `solve_regen_chamber(contour, gas, channels, coolant, wall_material="grcop-84",
  wall_thermal_conductivity_w_m_k=None, coolant_correlation="auto",
  gas_radiation="none")` returns `RegenChamberResult` with one
  `ThermalStation` per contour station and the totals: heat load, coolant
  outlet temperature and pressure, pressure drop, peak hot-wall temperature,
  material limit and energy-balance residual.
- `bartz_coefficient(gas, throat_radius_m, area_ratio, mach,
  wall_temperature_k)` returns the gas-side coefficient and the recovery
  temperature at one station.

- `cooling_sensitivity.cooling_derivatives(build, inputs)` returns the change of the peak wall temperature, the
  heat load, the outlet temperature and the pressure drop per unit of each input. The balances of the wall and of the
  coolant hold for every value of an input, so their partial derivatives at the solution are enough: the changes march once
  along the channel, without an equation of state for each input. For twelve inputs and two coolants they agree with
  differences of complete solutions within 1.5e-6. They exist for the fin model without axial conduction; the
  route returns them with `derivatives=true`. `station_derivatives` gives the changes of the wall, the coolant and its Mach
  number at every station. The [channel design](OPTIMISATION.md#cooling-channels) takes its slopes from there.

## Equations at a station

1. **Gas side.** Bartz's correlation, SP-125 eqs. 4-13 and 4-14 [BARTZ], with
   the local hot-wall temperature in the σ correction, and the recovery
   temperature with recovery factor Pr^(1/3) [HOPPER]. With
   `gas_radiation="wsgg"`, H₂O–CO₂ gas radiation from the WSGG model
   [BORDBAR] is added through the optically thin mean beam length L₀ = D of an
   infinite cylinder (Lienhard Table 10.4).
2. **Wall.** One-dimensional conduction `q = k (T_wg − T_wc)/t` through the hot
   wall; the lands between channels are straight fins with an adiabatic tip
   [LIENHARD, Ch. 2 and 4].
3. **Coolant side.** Gnielinski with the Chen friction factor, or Taylor's
   hydrogen correlation [TAYLOR] with the coolant-side wall temperature
   `T_wc` in its `(T_w/T_b)` term. `"auto"` picks Taylor for para- and normal
   hydrogen and Gnielinski otherwise. Density, cₚ, μ and k come from the
   reference equations of state and transport correlations in
   `thermodynamics.real_fluids`.
4. **Closure.** The series resistance
   `t/k + s/(h_c (w + 2 η_f h))` per channel-normal pitch
   `s = 2π (r + t) cos β / N` (β the helix angle; w, h, t the local channel
   values) is equated with the gas
   heat flux; the hot-wall temperature is found between the coolant and
   recovery temperatures by interpolation and bisection to 1e-12 relative.
5. **March.** The coolant enthalpy rises by `q dA/ṁ` over each meridional
   segment and the coolant travels `ds/cos β` along its channel. Its static
   pressure falls by the Darcy loss of RTE (Wadel, NASA/TM-1998-206313,
   eq. (14)) with the two stations' mean density, velocity `G/ρ` and
   hydraulic diameter, plus the momentum change from Euler's
   `ρ v dv = −dp` with `ρ v A` constant (NASA Glenn, CD-nozzle page),
   integrated as `(G₁ + G₂)/2 · (v₂ − v₁)`. For a constant channel area this
   is RTE's `G²/ρ₂ − G²/ρ₁`; with a varying area it keeps the reversible
   pressure change of the area out of the loss (the first version used
   `G₂²/ρ₂ − G₁²/ρ₁` there, which is wrong when the area changes). Where the
   channel count changes, the sudden change of total flow area adds
   `K₁ ρ₁ v₁²/2` with `K₁` from GFSSP v6 eqs. (38)-(41) (square reduction or
   expansion; the area ratio replaces `(D₁/D₂)²`). The downstream state is found by fixed-point
   iteration on the pressure to 1e-12 (`coolant_pressure_not_converged` if it
   does not contract, which happens only near choking). Temperature is
   recovered from enthalpy by Newton iteration on cₚ with a bisection
   fallback. Each station reports the coolant velocity and Mach number and
   the local channel geometry; a Mach number above 0.5 gives a critical
   `coolant_high_mach` warning.

   The momentum term matters: in the methane example (5 mm channels,
   G = 11 528 kg/m²s, density falling from 424 to 77 kg/m³, peak coolant Mach
   0.31) it is 1.42 MPa, half of the 2.86 MPa drop, and the earlier friction-only march accepted a 3 mm channel
   design that in fact chokes. The route default channel depth is therefore
   5 mm.

## Heat flux of the gas: formula, layer, and their error

Bartz's formula is the default. `solve_layer_cooling` takes the heat flux from the [boundary layer](NOZZLE_BOUNDARY_LAYER.md) instead and solves layer and wall
in turn, because each shapes the other. `film_factors` puts a factor on the film coefficient, one for the whole wall or one per station.

```python
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.heat_transfer.layer_cooling import solve_layer_cooling
from rocket_propulsion.heat_transfer.layer_gas import equilibrium_layer_gas
from rocket_propulsion.heat_transfer.nozzle_layer import thickness_behind_cylinder
from rocket_propulsion.heat_transfer.regen_chamber import (Coolant, CoolingChannels, hot_gas_from_reactants,
                                                           solve_regen_chamber)

burned = {"H2": 1.0, "O2": 0.35}
gas = hot_gas_from_reactants(reactants=burned, chamber_pressure_pa=4e6, throat_radius_of_curvature_m=0.05)
contour = generate_nozzle_contour(contour="conical", throat_area_m2=0.01, area_ratio=8.0, gamma=gas.gamma,
                                  chamber_radius_ratio=2.0, station_count=41)
chamber = {"contour": contour, "gas": gas, "wall_material": "grcop-84",
           "channels": CoolingChannels(count=120, width_m=2e-3, height_m=5e-3, hot_wall_thickness_m=0.8e-3, roughness_m=1e-6),
           "coolant": Coolant(fluid="parahydrogen", inlet_temperature_k=60.0, inlet_pressure_pa=1.2e7, mass_flow_kg_s=4.0)}

layer_gas = equilibrium_layer_gas(burned, chamber_pressure_pa=4e6, lowest_pressure_pa=1e4)
begun = thickness_behind_cylinder(layer_gas, 4e6, length_m=0.15, radius_m=contour.stations[0].radius_m,  # chamber in front of the contour
                                  throat_radius_m=contour.throat_radius_m, wall_temperature_k=800.0)

def show(name, result):
    print(f"{name}: {result.total_heat_load_w / 1e6:.1f} MW, wall {result.maximum_hot_wall_temperature_k:.0f} K")

for factor in (1.0, 1.2):
    show(f"Bartz, {factor} times", solve_regen_chamber(**chamber, film_factors=factor))
for factor in (1.0, 1.35):
    found = solve_layer_cooling(layer_gas, chamber, inlet_momentum_thickness_m=begun, heat_flux_factor=factor)
    show(f"layer, {factor} times", found.cooling)
```

```
Bartz, 1.0 times: 5.8 MW, wall 901 K
Bartz, 1.2 times: 6.7 MW, wall 1009 K
layer, 1.0 times: 5.3 MW, wall 867 K
layer, 1.35 times: 6.8 MW, wall 1036 K
```

The higher heat fluxes are the upper ends of what the comparisons with measurements gave: the true heat flux was 0.6 to 1.2 times that of Bartz's formula
(`BARTZ_MEASURED_OVER_COMPUTED`) and, in front of and at the throat of two chambers, 0.7 to 1.35 times that of the layer (`MEASURED_OVER_COMPUTED`). The layer is not
better known than the formula. It knows more: the length of the chamber, the acceleration, the chemistry at the wall and the loss of thrust.
[OPTIMISATION.md](OPTIMISATION.md#cooling-channels) looks for channels that hold at the upper end.

The route and the form **Nozzle → Regenerative cooling → Chamber and channels** offer the same with `gas_side`, `closure`, `chamber_length_m` and `heat_flux_factor`. `include_table` adds film
coefficients and temperatures of both sides for a structural model ([EXPORTS.md](EXPORTS.md)).

## Verification

All checks are in `tests/test_regen_chamber.py`. The reference design is
LOX/CH₄ at 7 MPa, A* = 0.01 m², ε = 10, 100 channels of 1.5 × 3 mm, a 1 mm
GRCop-84 hot wall and methane at 120 K and 15 MPa.

| Check | Result |
|---|---|
| Station Bartz against `calculate_bartz_heat_transfer` at uniform wall T | equal to 1e-12 |
| Coolant enthalpy rise against absorbed heat | residual below 1e-9 of the load |
| Conduction through the wall against the station heat flux | equal to 1e-9 at every station |
| T_wg > T_wc > T_b and T_wg < T_aw | at every station |
| Counterflow coolant temperature and pressure | monotone toward the injector |
| Peak heat flux | within 0.15 Mach of the throat |
| 1.5 × coolant flow; Inconel 718 wall | cooler wall; hotter wall |
| Wall margin | equals the GRCop-84 limit minus the peak wall temperature |
| Heat load at 41, 81, 161 stations | change shrinks; finest step below 2 % |
| LH₂ with parahydrogen at 40 K | Taylor runs hotter than Gnielinski; T_wc/T_b stays below Taylor's 27.6 limit; out-of-range parameters reported once each |
| Impossible inputs | Taylor for methane and channels that do not fit are refused |

For the LOX/CH₄ reference design with 8.6 kg/s of methane the solver gives a
7.37 MW heat load and a 912 K peak hot wall against the 973 K GRCop-84 limit,
with an energy residual of 9.3e-10 W (README example, run on 2026-10-25).

## Comparison with heated air: JPL TR 32-415

The film coefficient was compared with 44 tests of a cooled nozzle with heated air, by rules that were committed before the
calculation. Bartz's formula gives 1.19 to 1.75 times the measured heat load in the 27 turbulent tests, with a median of 1.36, and
about twice the measurement where the boundary layer loses its turbulence. The excess is largest just behind the throat. It is stated in
the record of every result and not corrected. [Report](../validation/jpl_nozzle/REPORT.md)

## Hot-fire comparison: NASA TN D-6396

The gas side was compared with measured coefficients from a firing.
Schacht and Quentmeyer (NASA TN D-6396, 1971, Table I) measured the hot-gas
coefficient of NASA Lewis's 12.70 cm throat LOX/GH₂ chamber at about
2.09 MPa, with six copper heat-sink plugs around the circumference in the
cylinder (A/A* = 4.64) and at the throat. The comparison is
[declared](../validation/nasa_heat_sink/REPORT.md); it
evaluates `bartz_coefficient` at each station, with the chamber state from
`hot_gas_from_reactants` (GH₂ at 298.15 K, LOX) at the measured O/F and
pressure and the measured mean wall temperature. Measured combustion
efficiency was 0.9885 to 1.00.

| Reading | O/F | Bartz / measured, chamber | Bartz / measured, throat |
|---|---|---|---|
| 24 | 5.39 | 1.18 | 1.39 |
| 27 | 5.50 | 1.07 | 1.19 |
| 30 | 5.49 | 1.08 | 1.13 |
| 34 | 5.41 | 1.21 | 1.51 |
| 37 | 3.90 | 1.30 | 1.61 |
| Mean | | 1.17 | 1.37 |

Recovery temperatures agree with the authors' computed values within 3.3 %.
Bartz over-predicts both stations, the throat most. The authors' companion
report, TN D-2832, found the same thing with its own property basis: a
fitted throat constant of 0.0151 against Bartz's 0.026, while the chamber
constant, 0.0257, matched it. The over-prediction belongs to the
correlation, not to this implementation, and errs toward a hotter predicted
wall. Reading 24's printed O/F (5.934) contradicts its 15.64 % fuel; 5.394 is
used.

![Measured hot-gas-side heat-transfer coefficients of NASA TN D-6396 (six plugs per station, five firings) against the Bartz prediction of this package: in the chamber Bartz is 7 to 30 percent high, at the throat 13 to 61 percent high](media/validation-hotfire-bartz.png)

*TN D-6396 Table I, five readings at about 2.09 MPa. Grey: the six plugs;
black bar: their mean; orange diamond: `bartz_coefficient`. The two panels
have separate y-axes because the throat coefficient is about three times the
chamber one.*

## Hot-fire heat load: NASA TN D-3532

Pavli et al. (NASA TN D-3532, 1966) fired a 500-lbf LOX/GH₂ engine at
100 psig cooled by liquid hydrogen and tabulated the coolant temperature and
pressure at its inlet and outlet manifolds (Table II). Their engine's helical,
variable-width passages cannot be represented by `CoolingChannels`, so
`tests/test_hotfire_heat_load.py` compares totals instead:

- measured heat load `W_c [h(T_out, p_out) − h(T_in, p_in)]` with the
  parahydrogen equation of state (normal hydrogen gives 13 % less);
- predicted heat load `∫ h_Bartz (T_aw − T_w) dA` over the Fig. 3 wall (20°
  convergence; 15-24.7° changes it by under 1 %), with
  the gas state scaled to the authors' calculated chamber temperature
  (η_c* = 0.962-0.963).

| Firing | Measured (kW) | Bartz, T_w = 1100 K | Bartz, T_w = 1500 K | Ideal gas state, T_w = 1000 K |
|---|---|---|---|---|
| 8 | 252 | 1.28 × | 0.93 × | 1.52 × |
| 9 | 239 | 1.35 × | 0.99 × | 1.60 × |
| 10 | 254 | 1.27 × | 0.93 × | 1.51 × |

The wall temperature, given only as Fig. 15 curves (about 900-1600 K along
the engine), decides the answer. Over this whole range the computed load is 1.56 to
0.84 times the measured one ([report](../validation/nasa_dump_cooled/REPORT.md)). The
range brackets the measurement and is too wide to test the model. The authors also
measured a depressed heat flux over the first 3 in., where combustion is
still developing, which Bartz does not model.

The 2-D hot-face boundary eliminates the gas film and the half-cell
conduction resistance together. For an imposed flux `q_s` (radiation plus
the axial share), `R = dz/(2k)` and `G = A/(R + 1/h_g)`, heat into a cell is
`G*(T_aw + q_s/h_g - T_cell)` and its physical surface temperature is
`T_cell + R*q`. Adding `q_s*A` directly to a cell would bypass `R`.
The regression oracle instead keeps the hot-surface temperatures as
separate unknowns, and also checks Fourier's law against the local surface
energy balance for positive and negative sources. A small global energy
residual alone does not verify this boundary condition.

## Limits

- The coolant march is quasi-one-dimensional. The fin wall approximates
  variation across the pitch; the optional 2-D section resolves land/channel
  variation and an optional axial network couples the sections. These are
  reduced wall models, not a resolved three-dimensional conjugate flow
  solution. Curvature and entrance enhancement are absent, with frozen
  chamber gas properties.
- The 2-D solver refuses grids above its geometric, band-storage or
  factorization work budgets. Finite input scalars do not guarantee a
  representable solve; range errors and nonpositive/nonfinite absolute wall
  temperatures are refused.
- At a bifurcation the sudden-area-change loss is modelled; the splitter's
  own loss is not, because no verified loss data for milled-channel
  splitters was found (a pipe-tee coefficient would be an unsupported
  substitute). The last station in coolant order is left out of the axial
  network (an adiabatic end one segment early).
- Coolant boiling is refused (`coolant_boiling`); two-phase flow is not
  modelled. A coolant state outside a transport correlation's range stops the
  march with `DomainError`.
- WSGG gas radiation is a 1 atm fit: it is applied at chamber pressure only
  with a `wsgg_pressure_extrapolated` warning, and stations above 2400 K get
  none (critical warning with the count).
- Bartz's formula is too high by an amount that depends on place and Reynolds number; see the comparison with heated air above.
- Two hot-fire comparisons (above): local gas-side coefficients (TN D-6396:
  Bartz 7-30 % high in the chamber, 13-61 % at the throat) and the total heat
  load taken up by the coolant (TN D-3532: 0.84 to 1.56 times the measured one
  for wall temperatures of 1600 to 900 K). The station-by-station coupled march, with
  its coolant-side correlation and computed wall temperature, has not been
  compared with a firing: no NASA report found tabulates the measured
  coolant-side coefficient per station (TN D-7207 gives only ratios to
  correlations, 0.69-3.92).

## References

- **NASA-TM-1998-206313-WADEL** [WADEL] — M. F. Wadel, NASA/TM-1998-206313, 1998. <https://ntrs.nasa.gov/citations/19980017619>
- **NASA-SP125-BARTZ-PAGES** [BARTZ] — NASA SP-125, printed pp. 100–101, eqs. 4-10, 4-13, 4-14. <https://ntrs.nasa.gov/api/citations/19710019929/downloads/19710019929.pdf>
- **BACK-MASSIER-GIER-1965** — L. H. Back, P. F. Massier and H. L. Gier, JPL Technical Report 32-415, Revision 1, 1965. <https://ntrs.nasa.gov/citations/19650010083>
- **NASA-HOPPER-2012-THERMAL** [HOPPER] — Linne et al., AIAA 2012-0806, printed p. 8. <https://ntrs.nasa.gov/api/citations/20120004103/downloads/20120004103.pdf>
- **NASA-TN-D-4332-TAYLOR-1968** [TAYLOR] — M. F. Taylor, NASA TN D-4332, 1968. <https://ntrs.nasa.gov/citations/19680004771>
- **LIENHARD-AHTT-6.00** [LIENHARD] — J. H. Lienhard V and IV, *A Heat Transfer Textbook*, v6.00, 2024. <https://ahtt.mit.edu/>
- **BORDBAR-FRAGA-HOSTIKKA-2020** [BORDBAR] — H. Bordbar, G. C. Fraga and S. Hostikka, 2020. <https://doi.org/10.1016/j.icheatmasstransfer.2019.104400>

Full records are in [REFERENCES.md](REFERENCES.md).
