# Numerical errors

A result that comes from a grid is not the solution of its equations. The distance between the two is a numerical
error, and every grid-based result of this package states one. It says nothing about the error of the model: a cooling
calculation can be converged within 1 % and be 40 % away from a measured heat load.

## Where the errors stand

| Result | Grid | Field of the answer | Function |
|---|---|---|---|
| Flow through a nozzle contour | cells over the radius | `divergence_efficiency_error`, `mean_exit_mach_error`, `mach_error`, `pressure_total_ratio_error` | `geometry.contour_flow.solve_contour_flow` |
| Two-dimensional channel wall | cells of the section | `wall_section_error_k` of a station | `heat_transfer.channel_wall.wall_grid_error` |
| Cooling march | stations along the wall | `numerical_error` | `heat_transfer.regen_chamber.cooling_grid_error` |
| Chamber modes | planes of heat release | `frequency_numerical_error_hz`, `growth_rate_numerical_error_s` of a mode | route `/api/v1/acoustics/chamber-modes` |
| Neutral curve | planes of heat release | `minimum_interaction_index_numerical_error` | route `/api/v1/acoustics/neutral-curve` |
| Finite-rate nozzle | tolerance of the integrator | `kinetics/numerical_error` | `thermochemistry.nozzle_kinetics.kinetics_error` |
| Transient conduction | cells and steps | `numerical_error` | `heat_transfer.conduction.transient_grid_error` |

The record of a result repeats them under `uncertainty`, source `numerical` ([result records](RESULT_RECORDS.md)). A flame at
the injector face has no grid, and its modes state an error of zero.

## How an error is found

The calculation runs a second time on a coarser grid: half the cells, stations, planes or steps, or ten times the
tolerance. The stated error is a factor times the change between the two results. For a scheme of order *p* the factor
should be 1/(2^p - 1) [1]. Real cases differ: a corner lowers the order, a kink of the wall moves between the grids, and two
parts of an error can cancel. The factors were therefore set with random cases, and where a change can vanish by
accident the error has a floor. A flame with fewer than eight planes is not halved, since the change from three planes to one
follows no power; it is compared with 40 planes instead.

| Result | Stated error |
|---|---|
| Contour flow | the change (efficiency), half of it (mean Mach number), 2.5 times and at least 0.5 % (local Mach number), twice and at least 0.5 % (wall pressure) |
| Channel wall | 0.7 times the change |
| Cooling march | the change; at least 0.5 % for the highest wall temperature |
| Modes and neutral curve | the change, 1.25 times for the interaction index; at least 1e-4 of the frequency or the index, and 3e-5 of the angular frequency for a growth rate |
| Finite-rate nozzle | half the change, at least 1e-8 |
| Transient conduction | the change |

`core.grid_error.three_grids` does more with three grids: it finds the order from the results, extrapolates, and says when
they do not converge [1, 2].

## Do the errors hold?

`scripts/grid_error_calibration.py` draws 200 cases at random for each kind and repeats them on a grid four times finer,
for the kinetics with a tenth of the tolerance. At least 95 % of the values must lie within the stated error. The finer grid
has an error too: a scheme of first order keeps a quarter of it there, one of second order a sixteenth, so the comparison for
the cooling march is the least strict.

<!-- evidence:grid-errors -->
| Result | Quantity | Median error | 95 % of cases below | Largest | Held by the stated error |
|---|---|---|---|---|---|
| Flow through a nozzle contour | efficiency | 0.0077 % | 0.035 % | 0.073 % | 97.0 % |
| – | mean exit Mach number | 0.019 % | 0.077 % | 0.11 % | 100.0 % |
| – | Mach number at a radius | 0.5 % | 2.6 % | 12 % | 95.2 % |
| – | wall pressure | 0.55 % | 1.3 % | 3.7 % | 96.8 % |
| Two-dimensional channel wall | peak temperature | 0.12 % | 0.38 % | 0.51 % | 98.0 % |
| – | mean temperature, gas side | 0.11 % | 0.37 % | 0.5 % | 98.0 % |
| – | mean temperature, coolant side | 0.013 % | 0.085 % | 0.15 % | 98.0 % |
| – | heat flux | 0.038 % | 0.19 % | 0.48 % | 98.0 % |
| Cooling march, 41 stations | highest wall temperature | 0.15 % | 0.52 % | 1 % | 95.5 % |
| – | heat load | 0.85 % | 1.3 % | 1.4 % | 98.5 % |
| – | coolant outlet temperature | 0.61 % | 1.1 % | 1.2 % | 98.5 % |
| – | coolant pressure drop | 0.73 % | 1.6 % | 2.9 % | 98.5 % |
| Chamber modes, 20 planes of heat release | frequency | 0.0033 % | 0.035 % | 0.17 % | 98.0 % |
| – | growth rate over angular frequency | 0.0017 % | 0.032 % | 0.14 % | 97.4 % |
| – | smallest interaction index | 0.072 % | 0.27 % | 0.6 % | 95.7 % |
| Finite-rate nozzle | vacuum impulse | 5e-10 | 9e-09 | 2e-08 | 99.5 % |
| – | exit temperature | 2e-09 | 5e-08 | 2e-07 | 99.0 % |
| – | largest error of a mole fraction | 2e-09 | 2e-07 | 3e-07 | 100.0 % |
| Transient wall, 40 cells and 200 steps | heated surface at the end, over its rise | 0.007 % | 0.051 % | 0.11 % | 97.5 % |
| – | other surface at the end, over that rise | 0.0027 % | 0.017 % | 0.02 % | 100.0 % |
| – | a surface at any time, over that rise | 1.7 % | 3.5 % | 34 % | 99.5 % |
| – | stored energy | 0.0013 % | 0.012 % | 0.048 % | 100.0 % |
<!-- /evidence -->

Errors are relative to the value unless the table says otherwise. The largest ones have known causes: internal shocks near a
radius at which the contour flow is reported, and the first steps after a wall is suddenly heated.

## Do the schemes solve their equations?

A grid study shows that results settle, not that they settle on the right value. For that a solution is chosen first, and the
sources, wall data or gas that belong to it are derived from it [3]. The solver must come closer to the chosen solution at
the rate of its scheme. `scripts/manufactured_solutions.py` does this for the four solvers that have no textbook solution
with all their terms at work:

<!-- evidence:manufactured-solutions -->
| Solver | Quantity | Error on four grids, % | Order of the scheme | Order observed |
|---|---|---|---|---|
| Contour flow | mass flux | 0.47 / 0.12 / 0.03 / 0.0075 | 2 | 1.99 |
| – | axial momentum | 0.53 / 0.13 / 0.034 / 0.0088 | 2 | 1.97 |
| – | radial momentum | 0.15 / 0.045 / 0.013 / 0.0035 | 2 | 1.86 |
| – | wall pressure | 0.24 / 0.064 / 0.018 / 0.0049 | 2 | 1.86 |
| Wall section | root mean square temperature | 2.1 / 0.53 / 0.13 / 0.033 | 2 | 2.00 |
| – | largest temperature error | 3.9 / 1 / 0.3 / 0.082 | 2 | 1.86 |
| Cooling march | heat load | 2.2 / 1.2 / 0.6 / 0.3 | 1 | 0.99 |
| – | enthalpy rise of the coolant | 2.2 / 1.2 / 0.6 / 0.3 | 1 | 0.99 |
| – | pressure drop of the coolant | 0.75 / 0.43 / 0.23 / 0.12 | 1 | 0.95 |
| Layered chamber | frequency | 0.16 / 0.046 / 0.012 / 0.0032 | 2 | 1.92 |
<!-- /evidence -->

* **Contour flow.** Smooth velocities and pressure in a nozzle whose wall slope rises from 11 to 24 degrees, with sources
  of mass and of both momenta. With smooth flow the scheme is of second order. A real contour has kinks and a corner at the
  throat, and there the error falls with the first power only, as [its page](NOZZLE_CONTOUR_FLOW.md) says.
* **Wall section.** A temperature field with gas radiation, a closeout of another metal and all five heated or cooled faces.
* **Cooling march.** A wall flux that depends on the radius only, so that the heat over the cylinder and both cones is an
  elementary integral. The coolant pressure is compared with a separate integration on a fine grid.
* **Layered chamber.** The transverse mode `p = sech(k x)`, trapped in cold gas at the injector face. Its gas has the squared
  sound speed `c0^2 2 ln cosh(k x)/tanh^2(k x)`, and its frequency is `sqrt(2) c0 k/(2 pi)`.

`tests/test_manufactured_solutions.py` changes one line of each solver at a time, thirteen in all: a missing pressure term, a
heat flux at the wrong place, a length along the axis instead of the wall. Every fault lowers the observed order or stops the solver.

The other solvers have exact solutions in their own tests: isentropic nozzles, source flow, steady and transient walls,
closed chambers, integrators for stiff equations.

## References

1. [ROACHE-1998] P. J. Roache, *Verification and Validation in Computational Science and Engineering*, 1998 (bibliographic
   citation).
2. [CELIK-2008] I. B. Celik et al., J. Fluids Engineering 130, 078001, 2008, <https://doi.org/10.1115/1.2960953>.
3. [ROY-2005] C. J. Roy, J. Computational Physics 205, 131-156, 2005, <https://doi.org/10.1016/j.jcp.2004.10.036>.
