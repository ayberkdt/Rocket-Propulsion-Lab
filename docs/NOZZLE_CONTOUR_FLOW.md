# Flow and thrust of a nozzle contour

`rocket_propulsion.geometry.contour_flow` computes the inviscid axisymmetric flow
through a contour and compares contours by the thrust they give. Before this
module, every contour got its divergence efficiency from the cone formula
`(1 + cos α)/2` with a mean wall angle. That is right for a cone only. It made an
80 % bell look worse than the 15° cone it replaces, and it gave the planar
characteristic contour 100 %.

| Contour, area ratio 25, `γ` = 1.22 | Length / throat radius | Old value | Flow solution |
| --- | --- | --- | --- |
| Cone, 15° | 14.9 | 98.30 % | 98.32 % |
| Rao parabola, 80 % length, 30°/8° | 11.9 | 97.28 % | 99.19 % |
| Planar characteristics, mapped | 20.0 | 100 % | 99.30 % |

```python
from rocket_propulsion.geometry import generate_rao_contour, optimize_bell_angles, solve_contour_flow

bell = generate_rao_contour(throat_area_m2=0.01, area_ratio=25.0, gamma=1.22)
flow = solve_contour_flow(bell, 1.22)
print(flow.divergence_efficiency, flow.divergence_efficiency_error)
print(flow.mean_exit_mach, flow.mean_exit_mach_error)
for point in flow.exit_samples:  # at 10, 50 and 90 % of the exit radius
    print(point.radius_ratio, point.mach, point.mach_error)

best = optimize_bell_angles(throat_area_m2=0.01, area_ratio=4.0, gamma=1.22)
print(best.throat_angle_deg, best.exit_angle_deg, best.flow.divergence_efficiency)
```

## Model

The steady Euler equations are hyperbolic along the axis wherever the axial
velocity is supersonic. The solver marches them from the throat to the exit on the
grid `(x, r/R(x))`:

- Mass and both momentum fluxes are conserved. The total enthalpy is uniform, so
  it replaces the energy equation.
- Fluxes are the central scheme of Kurganov and Tadmor with minmod slopes; steps
  are Heun's.
- The wall pressure is that of the gas next to the wall after a Prandtl–Meyer turn
  onto the wall. A sharp corner at the throat needs no special treatment.
- Internal shocks are captured. If the axial flow behind one becomes subsonic, the
  march is impossible and the contour is refused with `contour_flow_subsonic`.

The efficiency is the vacuum specific impulse of this flow over that of
one-dimensional flow with the same area ratio. The error of one grid is of first
order in the cell size, so 16 and 32 radial cells are extrapolated. One contour
takes about 0.1 s without any third-party package.

## Values at the exit and their error

Each value is given with the error of the grid. It says how far the number is from
the exact solution of the equations, not how far the equations are from a real
nozzle. For the bell of the first table:

| Cells of the finer grid | Efficiency | Mean exit Mach number | at 10 % of the radius | at 50 % | at 90 % | innermost cell |
| --- | --- | --- | --- | --- | --- | --- |
| 32 (default) | 0.9919 ± 0.0012 | 3.978 ± 0.008 | 4.29 ± 0.02 | 4.20 ± 0.02 | 3.79 ± 0.09 | 4.08 |
| 64 | 0.9919 ± 0.0006 | 3.979 ± 0.004 | 4.31 ± 0.05 | 4.20 ± 0.02 | 3.81 ± 0.04 | 3.80 |
| 128 | 0.9918 ± 0.0003 | 3.978 ± 0.002 | 4.31 ± 0.02 | 4.21 ± 0.02 | 3.81 ± 0.02 | 3.45 |
| 256 | 0.9918 ± 0.0001 | 3.978 ± 0.001 | 4.30 ± 0.02 | 4.21 ± 0.02 | 3.81 ± 0.02 | 3.06 |

The last column has no limit on these grids. Waves meet on the axis, and the
innermost cell moves towards it with every refinement. Until version 0.10 the
library and the workbench showed this number as the exit Mach number on the axis.
The field `exit_mach_axis` stays for one release.

The stated errors come from the change between two grids and were set with 200 random
contours computed on a grid four times finer (`scripts/grid_error_calibration.py`):

<!-- evidence:grid-error-contour -->
| Quantity | Stated error | Largest true error | Held by |
|---|---|---|---|
| Efficiency | the change between the grids | 0.073 % | 97.0 % of 200 |
| Mean exit Mach number, extrapolated | half the change | 0.11 % | 100.0 % of 200 |
| Mach number at a fixed radius | 2.5 times the change, at least 0.5 % | 12 % | 95.2 % of 600 |
| Pressure on the wall | twice the change, at least 0.5 % | 3.7 % | 96.8 % of 2000 |
<!-- /evidence -->

The misses of the last two lines stand next to an internal shock, where the error can
exceed 10 %. The numbers of this run are in
[`verification/grid_error.json`](../verification/grid_error.json), and
[numerical errors](NUMERICAL_ERRORS.md) does the same for the other grids of the package.

## Pressure on the wall

`wall_samples` holds the pressure on the wall at every tenth of the diverging length with its
grid error, beside the value of one-dimensional flow. `contour_wall_pressure` gives it at any
position. The integral of this pressure over the wall is the thrust behind the throat, and it
agrees with the momentum at the exit within 4e-4. Within about a quarter of a throat radius
behind the throat the values belong to the flat starting plane and not to a real throat.

The [comparison with a nozzle with heated air](../validation/jpl_nozzle/REPORT.md) finds the computed wall
pressure within 7 % of the measurement at 55 taps, with a root mean square of 2 to 3 %. One-dimensional flow
is up to 36 % off just behind the throat.

## Wall angles of a bell

`optimize_bell_angles` searches the two angles of the parabola for the largest
thrust at a given length and area ratio. With `γ` = 1.2 and 80 % length:

| Area ratio | Angle behind the throat | Exit angle | Efficiency | With 30°/8° |
| --- | --- | --- | --- | --- |
| 4 | 22.5° | 12.5° | 98.07 % | 97.67 % |
| 10 | 28° | 9° | 98.98 % | 98.94 % |
| 25 | 33° | 8° | 99.26 % | 99.23 % |
| 50 | 37° | 7.5° | 99.33 % | 99.16 % |
| 100 | 40° (upper limit) | 7.5° | 99.34 % | 99.02 % |

The optimum is flat: one degree changes the efficiency by less than 0.05 %. The
parabola starts at a sharp corner; with the usual circular arc behind the throat
the first angle would be somewhat smaller.

## Checks

`tests/test_contour_flow.py`:

| Check | Result |
| --- | --- |
| Spherical source flow in a cone, exact solution; largest Mach number error with 32 cells | 0.12 %, falling by 2.4 per halving of the cells |
| Mass flow along the march | constant to 1e-12 |
| Divergence factor of cones from 6° to 15° | 0.1 % |
| Divergence factor of a 20° cone, where the start of the flow at the throat matters more | 0.3 % |
| Default grids against 48 and 96 cells; cone, bell and planar contour | 3e-4 |
| Bell of 80 % length against the 15° cone at area ratio 25 | 0.9 % more thrust |

An earlier prototype with 400 cells, written separately with NumPy, gave 0.9918 for
the bell of the first table.

## The planar characteristic contour

`generate_moc_nozzle` solves the characteristics of a *planar* nozzle and maps the
wall to a round one. In the round nozzle that wall focuses compression waves on the
axis. At area ratios of 10 to 60 the internal shock removes about 40 % of the total
pressure at a tenth of the exit radius, and the Mach number there is 9 to 15 % below
the one-dimensional value. At area ratio 10 a grid of 128 cells finds the axial flow
behind the shock subsonic and is refused. The contour stays available as a study of the planar method. The
option `axisymmetric_correction` changes its label only.

## Limits

- Calorically perfect gas, no boundary layer, no chemistry, no condensed phase.
- The flow starts at the throat as uniform axial flow at Mach 1.05. The curved
  sonic line of a real throat changes the first part of the expansion and the
  discharge coefficient; neither is included.
- Flow separation in an overexpanded nozzle is not predicted here.
- The efficiency belongs to the loss budget as its divergence term. It contains no
  other loss.

## References

- **KURGANOV-TADMOR-2000**: <https://doi.org/10.1006/jcph.2000.6459>
- **RAO-1958**: doi:10.2514/8.7324
- **SUTTON-BIBLARZ-2017**: divergence factor of a cone (bibliographic citation)
