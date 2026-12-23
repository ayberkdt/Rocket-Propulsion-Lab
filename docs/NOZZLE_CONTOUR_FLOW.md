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
print(flow.divergence_efficiency, flow.exit_mach_axis, flow.exit_mach_wall)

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
axis. At area ratios of 10 to 60 the internal shock removes about half of the total
pressure near the axis, and the exit Mach number there is 10 to 40 % below the
design value. The contour stays available as a study of the planar method. The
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
