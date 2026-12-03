# Variable-property wall transport

The package provides a tabulated single-phase transport catalogue, a resolved
laminar momentum and thermal wall layer, and a variable-property turbulent tube
model. All three use SI units and report their source data or model range.

## Transport data

The installed catalogue contains 1,526 NIST Chemistry WebBook states. Each
includes dynamic viscosity, density, static enthalpy, specific heat, thermal
conductivity and sound speed. It preserves the source pressure slice URLs and
SHA-256 digests. The source data are NIST reference-property outputs. All paths
below use the catalogue's single-phase bounds. [NIST Chemistry WebBook SRD 69](https://webbook.nist.gov/chemistry/fluid/)

| Fluid | Phase | Temperature | Pressure |
| --- | --- | --- | --- |
| Water | Liquid | 280–370 K | 0.095–2 MPa |
| Nitrogen and argon | Vapor | 250–500 K | 0.1–2 MPa |
| Carbon dioxide and ethane | Vapor | 280–500 K | 0.1–2 MPa |

The table interpolates in pressure and temperature with a logarithmic
temperature interpolation for viscosity at fixed pressure. It rejects
out-of-table requests. Enthalpy inversion uses the same interpolated isobar.
The 95 kPa liquid-water isobar lets the tube solver follow small drops below
atmospheric pressure within the stated liquid range.
The existing density-based reference transport solvers remain available for
their own fluids and ranges. [Real-fluid transport guide](REAL_FLUID_TRANSPORT.md)

```python
from rocket_propulsion.thermodynamics.real_fluids import wall_transport_tp

state = wall_transport_tp("water", temperature_k=305, pressure_pa=150_000)
print(state.viscosity_pa_s, state.kinematic_viscosity_m2_s, state.prandtl_number)
```

## Resolved laminar wall layer

The solver couples momentum and energy in a mass-weighted similarity
coordinate. Local density, viscosity, specific heat and thermal conductivity
are evaluated at the solved temperature. Momentum shear and conduction are
solved as flux variables. An optional viscous dissipation term also resolves
the small temperature rise that can occur when the wall and edge temperatures
are equal. The outputs include profiles in physical wall distance, wall shear,
heat flux, skin friction, thicknesses and the collocation residual.
[NACA TM 1275](https://ntrs.nasa.gov/citations/19930093950) · [SciPy collocation solver](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.solve_bvp.html)

The physical model covers a steady, attached, forced laminar layer on an
isothermal flat plate with zero streamwise pressure gradient. It enforces a
local Mach ceiling of 0.2 and reports Reynolds number and a Richardson-number
scale for judging laminar and forced-flow assumptions. Transition, buoyancy,
surface roughness and curvature require a different layer model. The caller
can supply a temperature-property function with explicit bounds or use the
installed data. The optional `wall-layers` extra installs the numerical solver.

```sh
python -m pip install -e ".[wall-layers]"
```

```python
from rocket_propulsion.heat_transfer.wall_layer import catalog_laminar_wall_layer

layer = catalog_laminar_wall_layer(
    "water", 150_000, distance_along_wall_m=0.2, edge_velocity_m_s=0.25,
    edge_temperature_k=300, wall_temperature_k=345,
)
print(layer.wall_shear_pa, layer.heat_flux_into_fluid_w_m2)
```

The plotted case compares local properties with the same problem evaluated
using properties fixed at the edge temperature. [Water wall-normal profiles](../verification/wall_transport/wall-profile.png)

## Turbulent tube with a thermal wall

The straight, horizontal, smooth-tube model marches energy and momentum in
conservative variables. Velocity, pressure and static temperature are recovered
together at each step. The smooth-tube Gnielinski and Filonenko correlations
use local properties, with separate near-wall property corrections for heat
transfer and friction. Liquid corrections use the bulk-to-wall viscosity ratio.
Gas corrections use the bulk-to-wall temperature ratio. The result tracks wall
shear, friction velocity, viscous length, normal temperature gradient, bulk and
wall transport states, friction and acceleration pressure changes, and conservation
residuals. Sensor positions can be inserted into the grid explicitly.
[Lienhard and Lienhard, chapter 7](https://ahtt.mit.edu/)

Select a signed heat flux, an isothermal inner wall, or an external temperature
with thermal resistance referred to the inner area. The closure applies to
developed turbulent single-phase flow, within the property and heat-transfer
correlation ranges. It rejects local Reynolds numbers below 3,000 and Mach
numbers above 0.2. Inlet effects, multiphase flow and turbulence-resolved wall
profiles are outside this model's scope.

```python
from rocket_propulsion.heat_transfer.wall_tube import TubeHeatFlux, solve_wall_tube

tube = solve_wall_tube(
    "water", inlet_temperature_k=290, inlet_pressure_pa=150_000,
    mass_flow_kg_s=0.2, inner_diameter_m=0.0171, length_m=1.51,
    boundary=TubeHeatFlux(46_000), sample_positions_m=(1.12,),
)
print(tube.observations[0].wall_temperature_k, tube.pressure_drop_pa)
```

## Verification

The offline suite checks 81 off-grid NIST states for six properties, with a
maximum viscosity interpolation discrepancy of 0.0873% on those states.
It exercises the analytic Prandtl-one Blasius limit, the variable-property air
cases in NACA TM 1275, the resolved water profile, numerical refinement,
viscous heating and the tube control-volume conservation balances.
[NASA Blasius validation case](https://www.grc.nasa.gov/www/wind/valid/fplam/fplam.html)

The catalogue was also compared with 56 published viscometer observations
from three studies within the catalogue range. The largest viscosity deviation
was 0.6214% across those measurements. The CO₂ and argon records preserve the
published uncertainty for each point. The four water comparisons use the
nominal temperatures and values from Table 3 under CC BY 4.0, with units
converted to Pa s. [CO₂ measurements](https://trc.nist.gov/ThermoML/10.1016/j.jct.2015.04.015.html) · [Argon measurements](https://trc.nist.gov/ThermoML/10.1021/je900279z.html) · [Water measurements](https://doi.org/10.1186/s40517-025-00339-4)

The published KIT replay compares 59 measured outlet temperatures, PM9 reduced
inner-wall temperatures and heated-span pressure losses. With nominal heat
flux, the new tube model has mean absolute errors of 0.328 K, 0.809 K and
46.875 Pa (3.74% mean absolute relative error), respectively. The assumed
absolute inlet pressure is 150 kPa. A sensitivity run at 500 kPa changes the
pressure loss by at most 0.806 Pa. These values describe the matched KIT water
conditions. [Summary](../verification/wall_transport/summary.md) · [Per-state evidence](../verification/wall_transport/evidence.json) · [KIT measurement methodology](THERMAL_EXPERIMENT_VALIDATION.md)

```sh
python -m unittest discover -s tests -p test_wall_transport_models.py
python -m scripts.wall_transport_vv
```

## References

- [NIST Chemistry WebBook fluid properties](https://webbook.nist.gov/chemistry/fluid/)
- [NACA TM 1275, variable-property laminar boundary layer](https://ntrs.nasa.gov/citations/19930093950)
- [NASA, laminar flat plate verification case](https://www.grc.nasa.gov/www/wind/valid/fplam/fplam.html)
