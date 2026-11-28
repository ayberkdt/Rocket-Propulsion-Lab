# Stream-resolved propulsion performance surfaces

`rocket_propulsion_stream_performance_surface_v1` extends the bounded
operating-condition map from one total mass-flow scale to independent named
stream scales. It is intended for bipropellant engines, open cycles, coolant
bleeds, or other systems in which one equivalent `Isp` would hide physically
different tank drains.

## Contract

Every complete Cartesian grid node contains:

- one net axial-force scale;
- one positive flow scale for every named artifact stream;
- coordinates in the declared axis order.

All nodes must expose the same stream identifiers. Missing grid corners,
duplicate coordinates, inconsistent channels, non-positive scales, and values
outside the validation domain fail closed. The complete grid, units, source
identity, source SHA-256, and references are included in `surface_hash`.

Typical axes include oxidizer inlet pressure, fuel inlet pressure, chamber
pressure, ambient pressure, throttle, valve position, power level, and thermal
state. The implementation only interpolates applicable source data; it does
not infer or extrapolate an engine map.

## Bridge composition

For base artifact stream flow `q_i`, engine mass-flow driver `s_m`, and the
interpolated stream scale `S_i(x)`,

```text
q_i,delivered = s_m q_i S_i(x)
Q_total       = sum_i q_i,delivered
dm_vehicle/dt = -Q_total.
```

The force scale is independent:

```text
a = s_F F_base S_F(x) u_hat / m.
```

This means effective specific impulse and oxidizer/fuel ratio may both change
with the operating state. The bridge rebuilds total mass flow from the scaled
streams instead of applying a second total-flow scale.

For every operating coordinate `x_j`, it returns

```text
dQ_total/dx_j = sum_i q_i dS_i/dx_j
d(dm_i/dt)/dx_j = -s_m q_i dS_i/dx_j.
```

These derivatives are evaluated analytically from multilinear cell weights and
are checked against central finite differences of the complete bridge.

`performance_surface` and `stream_performance_surface` are mutually exclusive
on one `PropagatorPropulsionBridge`. Existing single-flow maps remain fully
backward compatible.

## Mixture-ratio significance

For oxidizer and fuel streams,

```text
O/F = q_oxidizer / q_fuel.
```

Independent stream scales allow O/F to respond to the two inlet pressures.
This matters during ignition, short pulses, regulator/feed mismatch, deep
throttling, and near component depletion. The surface does not itself implement
a controller; it exposes the plant response needed by a controller or
propagator-coupled feed model.

## Primary references

- NASA, *Simulation Analysis of Computer-Controlled Pressurization for Mixture
  Ratio Control*: <https://ntrs.nasa.gov/citations/20050206420>
- NASA, *Parametric Model of an Aerospike Rocket Engine*:
  <https://ntrs.nasa.gov/citations/20000031654>
- NASA, *Transient Mathematical Modeling for Liquid Rocket Engine Systems*:
  <https://ntrs.nasa.gov/citations/20040000363>
- NASA-STD-7009B: <https://standards.nasa.gov/standard/NASA/NASA-STD-7009>
