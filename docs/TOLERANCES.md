# Numerical tolerance matrix

| Model / evidence | Quantity | Acceptance | Rationale |
|---|---|---:|---|
| Perfect-gas isentropic | tabulated ratios | `1e-12` relative | closed-form double precision |
| Normal shock | tabulated ratios | `1e-12` relative | closed-form double precision |
| NACA 1135 isentropic and normal-shock tables | printed ratios | per field, `5.5e-5` or `5.5e-4` absolute | published rounding intervals |
| COESA 1976 standard atmosphere | pressure at tabulated geopotential heights | `60 ppm` relative | tabulation resolution and layer constants |
| NASA TP-3447 thermally perfect nitrogen | expansion and normal-shock quantities | `0.15%` relative | published table precision and current NASA polynomial fits |
| Perfect-gas sonic area inverse | Mach at the first representable area ratio above 1 | `5e-16` absolute | 80-digit reference root on each branch |
| Prandtl–Meyer sonic limit | expansion angle and inverse Mach | `2e-13` relative angle, `5e-16` absolute Mach | 80-digit arctangent series |
| Weak normal shock | stagnation pressure loss fraction | `5e-12` relative | 110-digit Rankine–Hugoniot reference |
| Attached oblique shock | wave angle and conserved tangential velocity | `2e-13` relative | prescribed geometry and jump balances |
| Fanno and Rayleigh | choking margins and entropy differences | `2e-13` relative | 85-digit reference formulas |
| NASA species | published 298 K properties | per fixture | rounded source coefficients |
| Thermochemical inverse | `h→T→h`, `s→T→s` | `1e-8` relative | bracketed numerical inverse |
| Local equilibrium | element residual | `1e-8` relative | experimental Gibbs solve |
| Multi-inlet combustion, matched Cantera species | temperature, pressure, individual mole fraction | `2.5 K`, `0.1%` relative, `8e-4` absolute | independent fits and equilibrium solver |
| Live CEA against Cantera, matched species | temperature, pressure, heat, mole fraction | `2.5 K`, `0.1%` relative, `0.0003 J + 0.03%` of reference heat magnitude, `8e-4` absolute | independent gas-phase fits and four equilibrium modes |
| Multi-inlet combustion, NIST methane | gas-product heat per mole of methane | `0.50 kJ/mol` absolute | calorimetry with product-water phase correction |
| Low-pressure NIST CO and CO₂ acoustics | measured speed of sound | `0.5%` CO, `2%` CO₂ relative | engineering allowance for ideal-gas model discrepancy |
| Finite-rate reactor | nominal-to-refined sampled temperature | `2e-4 K` absolute | two Cantera integrator tolerance settings on the tested methane/air cases |
| Finite-rate reactor | adiabatic energy and element closure | `5e-9` relative energy, `1e-10` absolute elemental mass fraction | reacting constant-pressure and constant-volume regression |
| External CEA release gate | `Tc`, `c*`, Isp | declared per fixture; pending | must be measured against installed CEA |
| Internal-shock nozzle | mass-flow residual | `1e-8` relative | quasi-1D conservation |
| MOC | exit Mach | `1e-8` absolute | characteristic compatibility |
| MOC | refined contour length | `1%` relative | 2× characteristic count |
| STL round trip | throat/exit area | `1e-9` absolute in tests | generated vertices retain radii |
| Loss budget | thrust/Isp residual | `1e-10` absolute | exact sequential accounting |
| Cooling | bulk energy residual | `1e-8` W | same heat load on both sides |
| Cycle | pump/turbine power residual | `1e-8` W | solved turbine flow |
| Workspace | save/open | exact object and JSON equality | sorted finite serialization |

Tests use the stricter of the tabulated value and the physical invariant. A
tolerance is never interpreted as permission to extrapolate a model outside its
declared validity range.

The machine-readable limits, units, rationale and exact reference ranges live
in `tests/reference_data/vv/`. The catalog evaluates absolute error against
`absolute_tolerance + relative_tolerance × abs(reference)` and records the
source's measurement uncertainty as a separate quantity. The high-pressure
nitrogen and selected cross-database thermochemistry rows use the observation
status and report their discrepancy without an acceptance limit.

