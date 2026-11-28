# Bipropellant dynamic-feed coupling

`rocket_propulsion_bipropellant_dynamic_feed_v1` combines two regulated
pressurization systems, two inertance/compliance liquid lines, a
stream-resolved engine map, and the framework-neutral propulsion bridge. It is
the trajectory-facing layer for independent oxidizer and fuel dynamics; it
does not contain orbital equations or modify Sidera.

## Propagated state

A consuming propagator carries the following propulsion states alongside
position, velocity, and total spacecraft mass:

- six oxidizer regulated-feed states;
- oxidizer line flow and manifold pressure;
- six fuel regulated-feed states;
- fuel line flow and manifold pressure.

The four line-state Jacobian order is fixed:

1. oxidizer line flow;
2. oxidizer manifold pressure;
3. fuel line flow;
4. fuel manifold pressure.

Each feed leg follows the equations in `DYNAMIC_FEED_LINE.md`. The two manifold
pressures are independent coordinates of a
`RectilinearStreamPerformanceSurface`. Consequently force, oxidizer demand,
and fuel demand may have different partial derivatives with respect to either
pressure.

## Stream and mass closure

Every artifact stream must be bound to exactly one of the configured oxidizer
or fuel mass states. Multiple streams may drain one state, so fuel used for
cooling or an oxidizer-rich turbine stream can remain assigned to the physical
tank.

At each evaluation,

```text
Q_engine = Q_oxidizer + Q_fuel

dm_ox_tank/dt   = -q_ox,line
dm_fuel_tank/dt = -q_fuel,line

dm_stored/dt = (q_ox,line - Q_oxidizer)
             + (q_fuel,line - Q_fuel).
```

The model reports and enforces both component-to-total engine-flow closure and
tank-plus-line-storage-to-vehicle mass closure. A mismatch larger than the
configured absolute tolerance fails rather than being hidden in an effective
Isp.

## Mixture ratio and cutoff

Engine mixture ratio is

```text
MR_engine = Q_oxidizer / Q_fuel.
```

Line mixture ratio is reported separately. During a transient they need not be
equal because compliant line storage can temporarily absorb the lead/lag.

Minimum and maximum active-engine mixture-ratio roots are positive inside the
declared range. They are inactive-safe outside firing segments. A future Sidera
wrapper should register these roots together with:

- both liquid-line reverse-flow/pressure/maximum-flow roots;
- both propellant-reserve roots;
- both bottle-pressure-margin and tank-overpressure roots;
- bridge start/boundary/stop/dry-mass/tank-reserve roots;
- all performance-map validation-domain roots.

The static regulated-feed injector-pressure roots are replaced by the dynamic
line minimum-manifold-pressure roots.

The evaluation also returns an instantaneous time-to-reserve prediction for
each component and names the limiting component. This is diagnostic only; the
authoritative cutoff is the first accurately located tank-reserve event.

## Analytic Jacobian

The 4×4 line Jacobian contains:

- each line's local inertance, compliance, and nonlinear damping terms;
- oxidizer demand derivatives with respect to both manifold pressures;
- fuel demand derivatives with respect to both manifold pressures.

The result additionally includes:

- both feed-state-to-line derivative blocks;
- force/acceleration partials with respect to both manifold pressures;
- each engine component-flow derivative by operating condition;
- analytic mixture-ratio derivatives.

Tests perturb all four line states, both representative feed states, total and
component mass rates, acceleration, and mixture ratio through the fully
composed model.

## Fidelity limits

This is a mission-level, calibration-dependent model. It does not yet include:

- chamber-pressure or valve actuator states;
- a closed-loop mixture-ratio controller;
- ignition sequencing chemistry or hypergolic delay;
- cavitation, vapor ingestion, priming fronts, or distributed water hammer;
- combustion-instability or injector-acoustic coupling;
- real-fluid cryogenic phase change;
- slosh, center-of-mass, or inertia-tensor evolution.

The engine surface must come from applicable hot-fire data or a separately
validated cycle/system model. Feed coefficients must be correlated to the
actual hardware. Passing conservation and derivative tests does not constitute
flight qualification.

## Primary references

- NASA, *Simulation Analysis of Computer-Controlled Pressurization for Mixture
  Ratio Control*: <https://ntrs.nasa.gov/citations/20050206420>
- NASA, *Space Simulation Experiments on Reaction Control System Thruster
  Plumes*: <https://ntrs.nasa.gov/citations/19730002016>
- NASA, *Nodal Modeling of Liquid Propellant Feed and Pressurization System*:
  <https://ntrs.nasa.gov/citations/20240003493>
- NASA, *Liquid Rocket Propellant Feedline Dynamics*:
  <https://ntrs.nasa.gov/citations/19740028545>
- Orekit 13.1.5 `PropulsionModel`:
  <https://www.orekit.org/static/apidocs/org/orekit/forces/maneuvers/propulsion/PropulsionModel.html>
