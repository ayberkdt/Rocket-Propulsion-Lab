# Compressible flow

Pure functions for one-dimensional gas flow.

- `isentropic.py` computes Mach angle, Prandtl-Meyer angle, stagnation ratios,
  critical ratios, area ratio, and inverse conversions.
- `normal_shock.py` computes downstream Mach number and static/stagnation jumps.
- `oblique_shock.py` solves weak and strong attached theta-beta-M branches and
  reports the detachment limit.
- `duct_flow.py` evaluates Fanno (friction) and Rayleigh (heat-transfer) lines
  and inverts the remaining margin to choking on either branch.
- `nozzle.py` couples isentropic area relations to choked mass flow and thrust.
- `thermally_perfect_nozzle.py` solves the frozen variable-`cp` flow in a
  prescribed converging-diverging profile. It handles subsonic flow, choking,
  internal normal shocks, and pressure-regime boundaries.
- `sweeps.py` supplies bounded sampled curves for plots and parameter studies.

All public result objects are immutable dataclasses.

Perfect-gas thermal ratios have analytic inverses. The area, expansion and
attached-shock inversions use derivatives and sign brackets. Near Mach 1,
the logarithmic area, weak-shock losses and duct choking margins preserve
the leading nonzero terms. The shock results expose a loss fraction so
a weak shock remains distinguishable when the stagnation ratio rounds to one.

The thermally perfect solver uses `h(T) + u²/2 = h₀`,
`p/p₀ = exp((s°(T) − s°(T₀))/R)` along an isentrope, and
`ṁ = A p u/(RT)`. The mass-flux derivative is
`d ln(ṁ/A)/dT = cp(T)(1/a² − 1/u²)`, which separates the two branches at
`u = a`. A normal shock also conserves `p + ρu²`. The jump in entropy
sets the downstream stagnation pressure. For shock area `Aₛ`, the
derivative `d ln(p₀₂)/d ln(Aₛ) = u₂ T₁/(u₁ T₂) − 1` supplies the
exit-pressure inversion.

NASA9 coefficients are combined once per frozen mixture. Enthalpy and
reference entropy integration constants are aligned across the common
polynomial intervals. Near stagnation the solver evaluates factored
antiderivative differences in the temperature drop. The temperature and
shock-area roots use safeguarded Newton iteration, and the result reports
mass, energy, entropy, momentum and boundary residuals where applicable.
[NASA TP-3447](https://ntrs.nasa.gov/citations/19950005582)

