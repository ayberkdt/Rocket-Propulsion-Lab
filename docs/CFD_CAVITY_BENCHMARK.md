# CFD cavity benchmark

Open **CFD cavity benchmark** from the workbench overview. The `cavity-cfd`
package extra installs NumPy and SciPy. Steady Newton uses SciPy for sparse
linear solves. Pseudo-time also uses SciPy's transform when available.

```console
python -m pip install -e ".[cavity-cfd]"
python -m rocket_propulsion.api.server
```

The reference problem is a closed square with a moving upper wall and three
stationary walls. The solver computes 2D steady, incompressible, isothermal
laminar flow at constant density and viscosity. It supports Reynolds numbers
from 25 to 1000 and 33, 65 or 129 nodes on each side with either solver.
Steady Newton also supports 257 nodes per side. Positions and velocities in
the solver are normalized by side length `L` and lid speed `U`.

## Numerical verification

Both methods solve the steady residual defined by centered differences and
the selected wall-vorticity closure. **Steady Newton**, the workbench default, eliminates
interior vorticity through the discrete streamfunction equation and solves
the resulting system with a sparse analytic Jacobian and damped Newton
iterations. The finer grids can start from an interpolated 33-node
streamfunction. The 257-node grid can start from a 65-node solution. The 129-
and 257-node Steady Newton solves interpolate the coarse streamfunction with
a tensor-product cubic spline. The coarse samples include the walls. The fine
solve transfers interior values and imposes its wall conditions on the target
grid. [SciPy bivariate spline interpolation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.RectBivariateSpline.html)

Above Re 400, with a budget of at least 16 iterations, Steady Newton first
solves the 33-node grid at Re 400 and increases Reynolds number to the target
in increments of at most 200.
The 257-node solve transfers this result through a 65-node grid. All
continuation and grid iterations count toward the same iteration budget.

**Pseudo-time** uses a sine-transform Poisson solve and
three-stage SSP Runge–Kutta stepping. The 129-node pseudo-time grid can
start from interpolated 33-node vorticity.

Each method counts any coarse initialization in its iteration budget and
checks the final local vorticity residual before returning a field. Diagnostics
also include the Poisson residual and interior divergence. The Poisson identity
holds by construction in the steady formulation. The two lid corner velocities
are set to zero in the output. Corner vorticity is outside the stencil and
flagged in VTK.

At Re 100, 400 and 1000 the response compares five interior samples from each
centerline with Tables I and II of Ghia, Ghia and Shin. The solver interpolates
to the published coordinates. The Re 400 sample set excludes the disputed Table
II entry at `x/L = 0.9063`. The RMS scores summarize the errors at the sampled
positions. [Ghia, Ghia and Shin](https://doi.org/10.1016/0021-9991(82)90058-4) ·
[Note on the disputed Table II entry](https://www.flow-deck.com/validation/benchmarks/lid-driven-cavity.html)

At Re 400 with Thom wall vorticity and a residual limit of `1e-8`, the
centerline RMS errors were as follows in lid-speed units.

| Nodes per side | Horizontal velocity on vertical centerline | Vertical velocity on horizontal centerline |
|---:|---:|---:|
| 65 | 0.013015 | 0.017758 |
| 129 | 0.002785 | 0.002855 |
| 257 | 0.000590 | 0.001347 |

At Re 1000, the same refinement with Thom and a residual limit of `1e-8`
gave these centerline RMS errors in lid-speed units. The 257-node run took
28 Newton iterations, including 20 for continuation and initialization.
The 33-node result at Re 1000 had larger errors of 0.139 and 0.206, so use
the finer grids for quantitative comparison.

| Nodes per side | Horizontal velocity on vertical centerline | Vertical velocity on horizontal centerline |
|---:|---:|---:|
| 65 | 0.034146 | 0.042372 |
| 129 | 0.007029 | 0.006523 |
| 257 | 0.001164 | 0.003693 |

With Jensen, the 257-node RMS errors were 0.001186 and 0.004032. The
vorticity residual was `1.50e-9` in 27 iterations.

An independent comparison used the same five velocity stations per centerline
from Botella and Peyret's spectral solution at their exact grid coordinates.
Their lid moves to the left, so the comparison reverses horizontal position
and horizontal velocity.
At 257 nodes the RMS errors were 0.002398 and 0.003025 for Thom, and
0.002025 and 0.002650 for Jensen. Between `y/L = 36/128` and `94/128` on
the vertical centerline, the recovered pressure change in units of `ρU²` was
`-0.028112` for Thom and `-0.028106` for Jensen against `-0.028255` from
the spectral reference. [Botella and Peyret, Tables 9 and 10](https://cats2d.com/documentation/botellapeyret98.pdf#page=7)

### Vortex centers

The velocity map marks the primary vortex and the dominant lower-left and
lower-right secondary vortices. The estimator selects strict interior
streamfunction extrema against their eight neighboring nodes. It uses the
deepest negative minimum for the primary vortex and the largest positive
maximum in each of the two lower quadrants. A local quadratic fit refines
the center within its 3 × 3 stencil when the fitted curvature is definite.
The reported method gives the grid node when the fit cannot locate a
stationary point within the stencil.

At Re 1000, the API reports position and streamfunction errors against the
`N = 160` spectral solution. The comparison reflects the published horizontal
coordinates and reverses the streamfunction sign to match the right-moving lid.
The table gives the largest position error across the three detected centers,
divided by cavity side length. The solves used a residual limit of `1e-8`.
[Botella and Peyret, Tables 6, 12 and 13](https://doi.org/10.1016/S0045-7930(98)00002-4)

| Nodes per side | Thom | Jensen |
|---:|---:|---:|
| 33 | 0.064503 | 0.023187 |
| 65 | 0.007678 | 0.006275 |
| 129 | 0.001845 | 0.001580 |
| 257 | 0.000477 | 0.000407 |

### Coarse-grid interpolation

With a residual limit of `1e-8`, the table reports the median of three paired
API runs per case on one OpenBLAS thread. The bilinear runs used `851e4f9`.
Wall time includes the coarse solve and building the API response. The counts
are factorizations on the requested grid.

| Reynolds and wall closure | Nodes per side | Bilinear | Cubic | Bilinear factors | Cubic factors |
|---|---:|---:|---:|---:|---:|
| Re 100, Thom | 129 | 0.665 s | 0.515 s | 2 | 1 |
| Re 25, Jensen | 257 | 6.574 s | 4.567 s | 3 | 2 |

Four additional paired 257-node API solves at Re 100 and 400 used limits
from `1e-5` to `1e-8`. They reached the requested residuals. Across all
comparisons the largest absolute change in either velocity component was
below `1.7e-11` in lid-speed units.

### Pseudo-time Poisson solve

The Poisson solver uses a two-dimensional discrete sine transform (DST-I)
through `scipy.fft.dstn` with one worker. It uses the same spectral multiplier
and zero wall streamfunction as the NumPy transform. With NumPy alone, the
solver builds the odd extensions and transforms them with NumPy's real FFT.
[SciPy discrete sine transform](https://docs.scipy.org/doc/scipy/reference/generated/scipy.fft.dstn.html)

On the tested inputs at 33, 65 and 129 nodes, both implementations agreed
within `2.2e-18` in normalized streamfunction units. Tests recover a
known discrete sine field on all three grids and exercise convergence on
the NumPy path with SciPy absent.

For the complete pseudo-time solve at Re 100 on the 65-node grid, a local
Python 3.12 run with NumPy 2.2.6 and SciPy 1.14.1 gave median times of
26.26 s with NumPy and 18.16 s with SciPy over three runs per backend.
Both took 4,557 updates at a residual limit of `1e-5`. The maximum
velocity difference was about `2.7e-15` in lid-speed units.

### Stencil arithmetic and pseudo-time stepping

The solver scales its centered differences and assembles the momentum
transport terms in arrays already allocated for the stencil. The pseudo-time
integrator measures the maximum advective speed once per step and uses the
resulting step size for all three Runge–Kutta stages. The stage test checks
every update against the explicit three-stage formula with the diffusive
and advective step limits.

In three paired local runs with NumPy 2.2.6 and SciPy 1.14.1, the full Re 100
Thom solve at 65 nodes took a median of 12.17 s before this change and
12.06 s after it. Both versions converged in 4,557 steps with identical fields
and diagnostics. At Re 1000 with Jensen and 129 nodes, a fixed 400-step
run took 2.77 s before and 2.53 s after, with an identical final residual.

### Wall vorticity

The **Wall vorticity** control selects Thom or Jensen. Thom uses the first
interior streamfunction value. Jensen uses the first two interior values and
cancels the cubic term in the inward-normal Taylor expansion. This gives a
second-order wall-vorticity approximation where the wall solution is smooth.
The moving lid enters with inward normal derivative `-1` in normalized
coordinates. The discontinuous lid corners are excluded from the wall stencil.
[NASA report, equation (5.6)](https://ntrs.nasa.gov/citations/20000045686)

A polynomial test checks wall error independently of the cavity solution.
Halving the mesh spacing reduces Jensen's error by a factor of four for the
test profile. The sparse Newton Jacobian and pseudo-time residual use the
same closure.

| Re 100 nodes per side | Thom RMS u/U | Jensen RMS u/U | Thom RMS v/U | Jensen RMS v/U |
|---:|---:|---:|---:|---:|
| 33 | 0.00583 | 0.00440 | 0.00579 | 0.00427 |
| 65 | 0.00162 | 0.00178 | 0.00333 | 0.00351 |
| 129 | 0.00233 | 0.00237 | 0.00520 | 0.00522 |

The comparison uses the same ten Ghia samples and a steady residual limit
of `1e-8`. Jensen gives the closest match on the 33-node grid. Thom gives
the closest match on the two finer grids and is the default.

### Relative pressure

Select **Reconstruct relative pressure** to recover pressure on the interior
nodes of the solved square. The reference is the mean over those nodes. Values
are scaled by density times lid speed squared, `ρ U²`. The map uses a
symmetric color scale about zero.

The recovery uses steady momentum in rotational form. With `K = (u²+v²)/2`
and `ω = ∂v/∂x − ∂u/∂y`, the gradients of `p + K` are
`vω − (∂ω/∂y)/Re` and `−uω + (∂ω/∂x)/Re`. The vorticity derivatives use
centered differences of the solved vorticity, including the selected wall
closure on the first interior row. Each pressure increment is the
trapezoidal integral of the corresponding `p + K` gradient minus the nodal
kinetic energy difference. Fitting those increments gives the grid graph
Laplacian. A discrete cosine transform solves it with the constant mode
set to zero. Its read-only spectrum is reused on the same grid size.
The gradient fit RMS measures agreement with the discrete edge increments.
A different momentum discretization can change it independently of the
error against the spectral reference.
[Least-squares pressure reconstruction](https://meetings-archive.aps.org/dfd/2016/g31/3/)

The analytical solid-body rotation test recovers its known quadratic
pressure field to roundoff. The parabolic shear test recovers the axial
pressure gradient to roundoff and shows second-order convergence of the
full pressure field. The reconstruction covers interior nodes.
The cavity's discontinuous lid corners affect nearby pressure values.

At Re 1000 the pressure panel compares the vertical and horizontal centerlines
with the `N = 160` spectral solution. The comparison sets pressure to zero at
the cavity center and mirrors the horizontal reference positions to match the
right-moving lid. It uses the 129-grid positions underlying the published
rounded coordinates, linearly interpolating pressure between interior nodes.
The wall values and any sample outside the interior pressure grid are excluded.
The near-lid row uses the vertical-centerline subset at `y/L ≥ 0.95` and
reports the sample count, RMS and maximum error.
The map and field export use the existing interior-mean pressure reference.
[Botella and Peyret, Tables 9 and 10](https://cats2d.com/documentation/botellapeyret98.pdf#page=6)

Table 9 gives pressure `−0.000827` at the printed position `y/L = 0.6172`
(`79/128` on the sampling grid). An earlier positive transcription inflated
the reported full vertical RMS. The comparisons below use the signed
reference for every map. [Signed Table 9](https://www.ljll.fr/~frey/papers/Navier-Stokes/Lid%20driven%20cavity/Botella%20O.%2C%20Benchmark%20spectral%20results%20on%20the%20lid-driven%20cavity%20flow.pdf#page=6) ·
[Independent reproduction, Table 5.4](https://pure.manchester.ac.uk/ws/portalfiles/portal/188966073/FULL_TEXT.PDF#page=161)

The fine-grid study uses 15 samples on each centerline. RMS errors in units of
`ρU²` are shown below for the steady Newton fine-grid study driven by a
257-node solve at residual tolerance `1e-8`.

| Nodes per side | Thom vertical | Thom horizontal | Jensen vertical | Jensen horizontal |
|---:|---:|---:|---:|---:|
| 65 | 0.01262 | 0.01323 | 0.01047 | 0.01110 |
| 129 | 0.003269 | 0.003456 | 0.002837 | 0.003010 |
| 257 | 0.0008176 | 0.0008703 | 0.0007314 | 0.0007797 |

The following 257-node comparison uses the same converged velocities and
vorticity for each method. The previous result uses `ef3332d`. The four
near-lid samples are at `y/L = 122/128` through `125/128`. Pressure at the
closest point is `0.052009` in Table 9.

| Wall closure | Previous near-lid RMS | Rotational near-lid RMS | Previous error at closest point | Rotational error at closest point |
|---|---:|---:|---:|---:|
| Thom | 6.959e-4 | 4.472e-4 | 7.017e-4 | 3.078e-4 |
| Jensen | 5.837e-4 | 3.722e-4 | 5.838e-4 | 2.344e-4 |

The largest 257-node sample error across both closures is `1.48e-3`.
The 257-node Jensen horizontal RMS increased from
`7.753e-4` to `7.797e-4`. [Botella and Peyret, Tables 9 and 10](https://cats2d.com/documentation/botellapeyret98.pdf#page=6)

### Richardson velocity map

With **Compare three grids** enabled, open **Extrapolated velocity** to view
the estimate `f_fine + (f_fine − f_medium) / 3` for each velocity component at
the nodes shared by those two grids. The denominator assumes second-order
error and a grid-spacing ratio of two. The prescribed velocities on the
four walls are retained. The estimate is then projected onto the kernel of
the same centered interior divergence used for the solved fields. For the
unscaled divergence operator `D` and velocity field `w = (u, v)`, the
least-squares correction subtracts `Dᵀq` with `D Dᵀq = D w`. The stencil
splits into four interleaved Dirichlet Poisson problems, solved by the
existing discrete sine transform.
The correction acts on interior velocities, preserving every wall value.
The display reports the maximum absolute interior divergence before and
after the projection.
[NASA grid convergence guidance](https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html)

At Re 1000, the program compares the estimate and the solved fine field at
the same published interior stations that fall on the shared grid. It
reflects the horizontal coordinate and reverses the horizontal velocity to
match the benchmark's right-moving lid. On the 129/257 pair, all 15 stations
on each centerline were available. The RMS errors are in lid-speed units.
[Botella and Peyret, Tables 9 and 10](https://cats2d.com/documentation/botellapeyret98.pdf#page=6)

| Wall closure | Solved `u/U` | Extrapolated `u/U` | Solved `v/U` | Extrapolated `v/U` |
|---|---:|---:|---:|---:|
| Thom | 0.002966 | 0.000182 | 0.003340 | 0.000169 |
| Jensen | 0.002494 | 0.000276 | 0.002791 | 0.000198 |

On this pair the projection reduced the maximum centered interior divergence
from 3.12 to `1.42e-14 U/L` with Thom and from 3.42 to `1.42e-14 U/L` with
Jensen. Projected centerline RMS errors were about 9–20 times lower than the
fine solution. Projection increased them by about 6–15% relative to the raw
Richardson estimate and took about 4–5 ms in the local comparison.

**Extrapolated velocity (VTS)** writes these vectors in drawing axes at the
explicit medium-grid points in meters. The export identifies both source
grid sizes, their residuals, the assumed order and the two divergence values.
The browser downloads
the result in losslessly compressed form.
VTK 9.5.2 read all 16,641 points from the compressed 129/257 Thom estimate
for a translated, rotated square. Its coordinates matched the shared
solved VTS points exactly. After rotating the exported vectors back to local
axes, the recomputed maximum interior divergence was `2.84e-14 U/L`.

### Richardson pressure map

With pressure recovery and grid refinement enabled, the **Pressure map**
selector uses all three pressure fields from the study. It first computes
two second-order Richardson estimates, `R_cm` from the coarse and medium
grids and `R_mf` from the medium and fine grids. At common coarse nodes
it estimates the correction as `(R_mf − R_cm) / 15`, assuming the remaining
smooth interior error scales as the fourth power of the grid spacing.
It transfers that correction to the medium grid with a bicubic spline.
The correction tapers smoothly between 1.5 and 2.5 coarse grid intervals
from each wall to limit the effect of under-resolved wall gradients.
The 257-node pressure study also solves the 33-node grid and uses it to
initialize the 65-node level. For this map only, the pressure recovery
builds pressure estimates from the same velocity and vorticity fields. The
compact estimate integrates parallel to the lid with a four-point cubic
rule and normal to it with the trapezoid rule. The refined estimate uses a
six-point rule parallel to the lid for both closures, with one-sided
stencils on the first and last two edges. It retains trapezoidal integration
normal to the lid for Thom's first-order wall vorticity. With Jensen's
second-order wall closure it uses the six-point rule in both directions
and a five-point centered horizontal derivative of vorticity for wall-normal
momentum. The first and last interior columns retain the three-point
derivative. Three nested first-pass estimates eliminate the modeled `h²` error.
Two second-pass estimates
eliminate the modeled `h⁴` remainder, and their difference supplies a final
`h⁵` correction on the 33-node grid. Both corrections use bicubic
interpolation back to the output grid, with coordinates clamped to their
interior support. Near either moving-lid corner, the compact estimate
blends back to the three-grid result over one 33-node grid interval
starting at a distance of 1.5 intervals from the corner. The final four-grid
map retains the compact pressure within two 33-node intervals of any wall
and tapers to the refined pressure over one additional interval.
If the extra grid fails to converge, the pressure map uses the three
converged levels.

For the horizontal pressure differences, an additional recovery integrates
the eight-point interpolating polynomial and uses the centered vorticity
derivatives. After removing the modeled `h²` term, its tangential Richardson
correction uses `h⁴` and `h⁵` for Thom and `h³` and `h⁴` for Jensen. For each
row the map transfers these horizontal pressure differences using the
existing center-column pressure as the integration datum. The same wall
taper applies to this correction. The vertical centerline and wall-band
values are preserved.

The off-axis pressure also uses a recovery with eight-point horizontal and
trapezoidal vertical quadrature. Its nested correction models the `h³` and
`h⁴` terms after the first Richardson pass. In each of the four interior
quadrants, a Dirichlet least-squares solve fits the resulting edge
differences with the two centerlines and the wall band held at their
previous values. The fit uses the same rule for Thom and Jensen and
derives its edge differences from momentum on the solved grids.

The output uses a center-zero pressure reference. The solved field
download carries the requested grid's interior-mean pressure reference.
[NASA grid convergence guidance](https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html) ·
[Bicubic interpolation](https://docs.scipy.org/doc/scipy-1.14.1/reference/generated/scipy.interpolate.RectBivariateSpline.html)

**Extrapolated pressure (VTS)** writes the shared interior grid in the CAD
drawing's axes in meters. The active scalar is the estimated center-zero
pressure in `ρU²` units. Its structured extent uses medium-grid indices
`1` through `medium_nodes - 2` along both axes. Field metadata records the
Reynolds number, wall closure, each source grid size and vorticity residual,
the extrapolation orders and the pressure reference. Four-grid exports also
record `pressure_interior_quadrature` as `quintic` and identify the wall-normal
rule in `pressure_normal_quadrature`. They also record the tangential
quadrature and its two correction orders, and identify the constrained
edge fit in `pressure_interior_reconciliation`. The browser downloads
the compressed dataset from the current result. [VTK StructuredGrid format](https://docs.vtk.org/en/v9.6.0/vtk_file_formats/vtkxml_file_format.html#structuredgrid)

VTK 9.5.2 read all 3,969 values from the 33/65/129 study and all 16,129
values from the 33/65/129/257 study of a translated, rotated square. For both
wall closures, the compressed VTS matched the API values and recorded all
source grid sizes, correction orders and the quadrature rules. The
outer eight rows and columns of the fine study matched the compact map
exactly.

At Re 1000, each full centerline has 15 stations. Errors below are in
`10⁻⁶ ρU²`. The baseline from `7b696ca` uses the same solved velocity
and vorticity fields and the corrected reference sign.

| Wall closure | Vertical RMS, unchanged | Previous → new horizontal RMS | Previous → new horizontal maximum |
|---|---:|---:|---:|
| Thom | 10.1067 | 9.9578 → 9.8909 | 15.8797 → 15.8797 |
| Jensen | 11.9728 | 15.3954 → 15.0378 | 28.9238 → 28.2014 |

The four near-lid pressures are unchanged, with RMS `4.320e-6` for Thom and
`1.036e-5` for Jensen. On 33/65/129, the horizontal
RMS decreased from `2.642e-4` to `1.889e-4` for Thom and from `3.692e-4`
to `2.759e-4` for Jensen. The three near-lid samples shared by those grids
were outside the support of the correction and retained their two-grid values.
[Botella and Peyret, Tables 9 and 10](https://cats2d.com/documentation/botellapeyret98.pdf#page=6)

The two interior Table 16 points use reflected horizontal coordinates for
the right-moving lid. The baseline from `d61b191` and the revised map use
the same bilinear interpolation. The reference pressures at `(0.9, 0.1)`
and `(0.2, 0.5)` are `0.1067353` and `0.055743` in `ρU²`. Independent
bicubic sampling also shows a decrease at `(0.9, 0.1)` for both closures.
The table reports bilinear absolute errors in `10⁻⁶ ρU²`.

| Wall closure | `(0.9, 0.1)` previous → new | `(0.2, 0.5)` previous → new |
|---|---:|---:|
| Thom | 11.0939 → 9.6268 | 6.1038 → 6.1038 |
| Jensen | 6.4103 → 4.1879 | 0.5992 → 0.5992 |

[Botella and Peyret, Table 16](https://cats2d.com/documentation/botellapeyret98.pdf#page=10)

### Three-grid refinement study

Select **Compare three grids** to solve the same cavity at 33, 65 and 129
nodes per axis with Steady Newton and a vorticity residual limit of `1e-8`.
Selecting 257 nodes compares 65, 129 and 257 at a common residual limit of
`1e-7`. The finest stencil subtracts the central value from each neighbor
before summing. This reduces cancellation when evaluating the residual
at small spacing. All levels use the selected wall-vorticity closure. Successive spacings
are halved. The study reports each grid's spacing and
residual, the two center velocity components and center streamfunction, and
the largest changes on the shared interior nodes of each centerline.

Each level can initialize from the preceding converged streamfunction at the
same Reynolds number and wall closure. The receiving grid applies its own wall
conditions and must meet the study's residual tolerance. If that start does not
converge, the level retries using the stand-alone initialization path.
In a local Re 1000 Thom run on the 65/129/257 study, with the requested 257-node
field already available, the sparse LU factorizations on the 129-node level
fell from four to one. Its maximum horizontal velocity change relative to the
stand-alone initialization was `1.74e-9` in lid-speed units.

At Re 100, 400 and 1000, **Ghia centerline RMS errors** shows how the sampled
velocity errors against the published reference change across the same three
grids. The errors use each converged field already available to the study.
The GCI below estimates discretization uncertainty from differences between
the computed grids. The Ghia scores compare the computed and published velocities.
At Re 100 with Thom, the `u/U` RMS difference to Ghia was about 0.001620 on
65 nodes and 0.002334 on 129 nodes, while the center `u/U` samples had a
monotone refinement trend.

With **Reconstruct relative pressure** also enabled, the study reports
`Δp / (ρ U²)` at the same two interior nodes on every grid. It subtracts the
pressure at `(x/L, y/L) = (0.5, 0.25)` from that at `(0.5, 0.75)` in local
coordinates. Both locations align exactly on the supported grids and the
arbitrary pressure reference cancels in the subtraction.

For a sampled quantity with same-sign changes that decrease under refinement,
the study calculates the observed order `p = log2(|Δcoarse / Δfine|)` and
the Richardson estimate `f_ext = f_fine + Δfine / (2^p − 1)`. The
fine-grid convergence index (GCI) is `1.25 × |f_ext − f_fine|`. The
percentage uses the magnitude of the fine-grid value as its reference.
If that magnitude is at or below the absolute GCI, only the absolute
estimate is reported. When the changes are oscillatory, non-decreasing
or within numerical roundoff, the study reports the samples and trend.
[NASA Glenn grid convergence guide](https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html)

The reported uncertainty applies to the sampled quantities. It
describes mesh sensitivity of this discrete model and assumes that the
resolved refinement trend continues. At Re 100 with Thom, the observed fine-grid GCI
is about 0.276% for the horizontal center velocity and 0.314% for the vertical
center velocity. The centerline changes provide a separate check away from
the center. For the pressure difference in the same Re 100 case, the
fine-grid GCI is about 0.714% on the 33/65/129 set and 0.192% on 65/129/257.

At Re 400 with Thom, the vertical center velocity's fine-grid GCI was
1.77% on the 33/65/129 set and 0.314% on 65/129/257. For the sampled pressure
difference, it was 1.237% and 0.307% on the same sets. Before factor reuse, a
local Python 3.12 run using NumPy 2.2.6 and SciPy 1.14.1 solved the 257-node
grid at Re 25, 100 and 400 for both wall closures below the `1e-7` limit. The six wall
times were about 5–9 seconds and the process peaked at about 278 MB of
working memory.

### Reusing sparse LU factors

On the 129- and 257-node grids, Steady Newton can retain the most recent
SuperLU factors after an undamped update. A step using those factors is
accepted if it meets the requested infinity-norm residual tolerance or
reduces the discrete residual's Euclidean norm by at least a factor of four.
Near the 257-node roundoff limit, a rejected reused update also gets the
residual refinement check below before the solver assembles the current
Jacobian. Each accepted update counts against the iteration budget. Budgets
below 16 updates and the last available update use a fresh factorization.
[SciPy sparse LU documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.sparse.linalg.splu.html)

At Re 100 with Thom wall vorticity, local Python 3.12 timings with NumPy
2.2.6, SciPy 1.14.1, and one OpenBLAS thread were the medians of three paired
runs against `d40173c`. Wall time includes coarse initialization. The table
counts factorizations on the requested grid.

| Nodes per side | Residual limit | Previous wall time | Wall time with reuse | Previous factors | Factors with reuse |
|---:|---:|---:|---:|---:|---:|
| 129 | `1e-8` | 1.201 s | 0.666 s | 4 | 2 |
| 257 | `1e-7` | 6.101 s | 4.531 s | 3 | 2 |

Across the 257-node comparisons at Re 25, 100 and 400 for Thom and Jensen,
each solve met `1e-7`. The largest change in a normalized velocity component
was below `7e-13`. The change in the sampled normalized pressure difference
was below `1e-15`. A separate 257-node Re 100 Thom solve requested `1e-8`
and stalled near `1.5e-8` before the refinement below.

### GMRES with a reused factorization

If a direct reused correction fails the acceptance check, the solver can
apply one cycle of at most eight GMRES iterations to the current analytic
Jacobian. It applies the Jacobian to each vector by differentiating the local
vorticity transport stencil, including the selected wall closure. The prescribed
lid speed is constant, so the perturbation uses zero lid forcing. The existing
LU factors form the right preconditioner. GMRES
targets a relative linear residual of `0.05`. The same nonlinear residual
check decides whether to accept the trial, including when GMRES reaches its
iteration limit. It only assembles the sparse Jacobian when it needs a fresh
LU factorization. The solver keeps the direct path for the
fine-grid roundoff check and when fewer than eight updates remain.
[SciPy GMRES documentation](https://docs.scipy.org/doc/scipy-1.14.1/reference/generated/scipy.sparse.linalg.gmres.html)
· [SciPy matrix-free linear operator](https://docs.scipy.org/doc/scipy-1.14.1/reference/generated/scipy.sparse.linalg.LinearOperator.html)

With a residual limit of `1e-8` and 50 updates, the matrix-free GMRES
path assembled fewer Jacobians on the requested grid at Re 1000. Against
`76aa24a`, both solvers converged in the same number of updates for each
case. The maximum difference was `8.0e-15` for either velocity component
and `8.7e-16` for relative pressure in benchmark units.

| Nodes per side | Wall vorticity | Previous assemblies | Assemblies with matrix-free GMRES |
|---:|:---|---:|---:|
| 129 | Jensen | 11 | 1 |
| 257 | Thom | 6 | 1 |
| 257 | Jensen | 6 | 1 |

At Re 1000 with 257 nodes per side, both wall closures used one fine-grid
factorization instead of two at a residual limit of `1e-8` and a budget of
50 updates. The maximum difference in an output velocity component was
`1.99e-13` in lid-speed units. The 28-update Thom and 27-update Jensen
budgets also reached the requested tolerance.

### Fine-grid residual refinement

On the 257-node grid, rounding a small Newton increment when it is added to
the streamfunction can erase part of that increment before the two Laplacians
in the transport residual are evaluated. Near convergence, the solver now
applies the linear vorticity stencil separately to the current streamfunction
and the Newton increment. The increment uses homogeneous wall forcing. This
preserves the small vorticity update through the first Laplacian.
[Finite-difference roundoff](https://fncbook.github.io/v1.0/localapprox/fd-converge.html#roundoff-error)

On the finest grid this check is available when the current maximum residual
is at most `2e-7`. At Re 100 with Thom and a `1e-8` tolerance, using it at
that threshold saved one of two fine-grid LU factorizations. Across three
interleaved runs, the median full solve time was `2.27 s` versus `4.57 s`
at `0a9dd8d`. The maximum velocity difference was `4.56e-15` in lid-speed
units.

The solver recomputes the transport residual from the updated vorticity and
velocity derived from the rounded streamfunction. It accepts this refinement
only if the recomputed infinity norm satisfies the requested tolerance. The
update counts against the same Newton iteration budget. The Poisson residual
measures the consistency of the rounded streamfunction and updated vorticity.

In a paired local comparison against `4b8a638` at a `1e-8` tolerance, applying
this check to reused corrections reduced 257-node LU factorizations from
three to two at Re 100 and 1,000 with Thom. At Re 1,000 with Jensen, both runs
used two factorizations. All three pairs took the same number of updates and
met the tolerance. The largest velocity change was `1.78e-15` in lid-speed
units.

At `1e-8`, all ten 257-node solves at Re 25, 100, 200, 300 and 400 with Thom
and Jensen met the requested tolerance. Recomputing the transport residual
from their velocity and vorticity fields gave a maximum of `7.33e-9` across
the cases. The largest Poisson residual was `3.28e-12`. At Re 100 with Thom,
VTK read the compressed VTS output, and the residual recomputed from its
66,049 points was `2.55e-11`.

### Sparse ordering

The steady solver uses SuperLU's minimum-degree column ordering on the
structure of `A.T + A` (`MMD_AT_PLUS_A`). The ordering uses the sparsity of the
cavity stencil and leaves the discrete residual and convergence tolerance intact.
[SuperLU column ordering](https://portal.nersc.gov/project/sparse/superlu/ug.pdf#page=27)

In a separate local Python 3.12 run with NumPy 2.2.6, SciPy 1.14.1 and one
OpenBLAS thread, each timing below is the median of five interleaved runs.
Both orderings used the existing coarse initialization and the same final
residual tolerance of `1e-8`.

| Reynolds number | Nodes per side | COLAMD | MMD_AT_PLUS_A |
|---:|---:|---:|---:|
| 25 | 129 | 2.27 s | 1.13 s |
| 100 | 129 | 2.87 s | 1.51 s |
| 400 | 129 | 3.21 s | 1.64 s |

Across 33, 65 and 129 nodes at those three Reynolds numbers, the orderings
took the same number of Newton steps. The maximum absolute velocity difference
was below `1e-14` in lid-speed units. On the 129-node Re 100 Jacobian evaluated
at zero interior streamfunction, the combined nonzero count in the L and U
factors fell from 3,670,398 to 2,203,668.

### Jacobian assembly

The steady solver scales the transport derivatives within compressed sparse row
(CSR) storage and converts the assembled Jacobian to compressed sparse column
(CSC) storage for SuperLU. This avoids the intermediate coordinate-format
matrices produced by sparse column broadcasting.

At Re 1,000, seven interleaved assemblies per case used smooth interior
streamfunctions with amplitudes from `0` through `0.48` multiplying
`x(1-x)y(1-y)`. In a local Python 3.12 run with NumPy 2.2.6, SciPy 1.14.1
and one OpenBLAS thread, the assembled coefficients and CSC indices matched
exactly in every comparison. These are median Jacobian assembly times and
exclude factorization.

| Nodes per side | Wall closure | Sparse broadcasting | CSR row scaling |
|---:|---|---:|---:|
| 129 | Thom | 62.3 ms | 42.8 ms |
| 129 | Jensen | 42.5 ms | 31.7 ms |
| 257 | Thom | 167.4 ms | 102.5 ms |
| 257 | Jensen | 182.0 ms | 124.3 ms |

Three interleaved full solves per case returned identical streamfunctions
and diagnostics. The median at Re 1,000 went from `4.48 s` to `3.50 s` for
129 nodes with Jensen, and from `12.14 s` to `12.98 s` for 257 nodes with
Thom. Full-solve timings varied across cases.

### Matched 129-node run before the ordering change

At Re 100 and a residual tolerance of `1e-5`, the same local Python 3.12
process produced the following results using NumPy 2.2.6 and SciPy 1.14.1.

| Method | Wall time | Updates including initialization | Final residual |
|---|---:|---:|---:|
| Pseudo-time | 93.49 s | 14,551 | 1.00e-5 |
| Steady Newton | 1.26 s | 7 | 1.06e-7 |

The largest difference across both velocity fields was `1.61e-6` in lid-speed
units. These timings describe one local run. The sparse corrections use
[SciPy's sparse solve](https://docs.scipy.org/doc/scipy-1.14.1/reference/generated/scipy.sparse.linalg.spsolve.html).

## CAD and field exchange

To import STEP outlines, install the optional Open CASCADE reader.

```console
python -m pip install -e ".[cavity-cfd,cavity-cad]"
```

The STEP importer reads one ASCII `.step` or `.stp` model up to 64 KiB.
Supply a declared length unit and one square in drawing XY. It can be a
closed wire, four separate connected line edges, or a single planar face
bounded by four straight edges and one wire. A shell containing that single
face is also accepted. The importer applies the declared unit and reports
the outline in meters. [Open CASCADE STEP reader](https://dev.opencascade.org/doc/refman/html/class_s_t_e_p_control___reader.html)

The importer accepts a closed LWPOLYLINE, a closed legacy 2D POLYLINE with
four VERTEX records and a SEQEND record, or four connected LINE entities. All
three representations describe one square of four straight sides in
model-space XY. LINE entities can appear in any order and face either
direction. The geometric tests allow relative roundoff of `1e-8`. The
ASCII DXF input limit is 64 KiB.
[Autodesk R12 DXF reference](https://damassets.autodesk.net/content/dam/autodesk/www/developer-network/platform-technologies/autocad-dxf-archive/acad_r12_dxf.pdf#page=51) ·
[DXF LINE group codes](https://help.autodesk.com/cloudhelp/2025/ENU/AutoCAD-DXF/files/GUID-FCEF5726-53AE-4C43-B4EA-C84EB8686A66.htm)

For a DXF with several layers, enter the layer name in **DXF drawing layer**.
The importer matches the name without regard to case and checks the model-space
entities of that layer for one square outline. A legacy polyline belongs to the
layer of its parent record. Leave the field blank to check the whole drawing.
[DXF common entity group codes](https://help.autodesk.com/cloudhelp/2024/ENU/AutoCAD-DXF/files/GUID-3610039E-27D1-4E23-B6D3-7E60B22BB5BD.htm)

For a DXF with a unit declaration, **DXF drawing units** defaults to the
file's units. When the declaration is absent or set to unitless, select the
original units explicitly. The choices are inches, feet, millimeters,
centimeters and meters. A conflicting selection is rejected. A side entered
directly in meters creates a square at the drawing origin.

Translated and rotated squares retain their position in the drawing. The
local positive x axis follows the square side closest to drawing positive x.
The canonical angle is in `[-45°, 45°)` and a diagonal tie maps to `-45°`.
Vertex winding and starting corner have no effect on this convention. The lid
at the high local y boundary moves along local positive x. The browser field
and JSON centerlines use local axes, and the VTK points and velocity vectors
use drawing axes.

- **DXF** exports the closed 2D outline in meters for a CAD application. [LWPOLYLINE reference](https://help.autodesk.com/cloudhelp/2024/ENU/AutoCAD-DXF/files/GUID-748FC305-F3F2-4F74-825A-61F04D757A50.htm)
- **CAD outline (STEP)** exports the same square in millimeters as a closed
  AP214 wire with four straight edges in the drawing's XY plane. [STEP wireframe schema](https://www.steptools.com/docs/stp_aim/html/t_edge_based_wireframe_shape_representation.html)
- **CAD surface (STEP)** exports one bounded planar AP214 face in the same
  drawing coordinates and units. CAD software can use the face as the square
  domain for surface meshing. [STEP surface representation](https://www.steptools.com/docs/stp_aim/html/t_manifold_surface_shape_representation.html)
- **VTK ImageData** (`.vti`) exports coordinates in meters, normalized velocity,
  streamfunction, vorticity and a corner mask. Rotated grids use the ImageData
  direction matrix supported by VTK 9 and later. [VTK ImageData direction matrix](https://vtk.org/doc/nightly/release/9.5/html/classvtkImageData.html) ·
  [VTK binary XML writer](https://vtk.org/doc/nightly/release/9.5/html/classvtkXMLWriterBase.html)
- **VTK StructuredGrid** (`.vts`) writes the same point data with explicit
  XYZ coordinates in meters. This carries the drawing rotation directly in
  the points for readers that use explicit geometry. The workbench downloads
  VTI and VTS with lossless zlib compression. [VTK XML formats](https://docs.vtk.org/en/v9.6.0/vtk_file_formats/vtkxml_file_format.html#structuredgrid)
- **Gmsh mesh and fields** (`.msh`) exports the solved grid as MSH 4.1 ASCII.
  Coordinates are in meters in drawing XY. The file records `coordinate_unit m`
  in its comments. The `cavity` physical surface has
  one counterclockwise four-node quadrilateral per grid cell. Physical curves
  `bottom`, `right`, `moving_lid` and `left` label the corresponding edges.
  Node tags equal the corresponding VTK point index plus one. The file carries
  the same normalized nodal fields and masks as VTS, including pressure when
  selected. [Gmsh MSH 4.1 file format](https://www.gmsh.info/doc/texinfo/gmsh.pdf#page=365)
- **VTK PolyData** (`.vtp`) exports the **Vortex centers** as vertices in the
  same drawing coordinates in meters. Open it alongside the VTI or VTS field
  from the same run to overlay the resolved centers without a coordinate
  transform. Its point arrays give the vortex name, ID (`1` primary, `2` lower
  left, `3` lower right), local normalized position, signed streamfunction and
  whether a quadratic fit was used. At Re 1000 the file also carries the
  spectral source and normalized position error. [VTK PolyData format](https://docs.vtk.org/en/v9.6.0/vtk_file_formats/vtkxml_file_format.html#polydata)
- **Wall conditions (VTP)** exports one line segment per boundary grid
  interval. Use the cell array `boundary_id` to select the bottom (`1`),
  right (`2`), moving lid (`3`) or left wall (`4`) in local cavity axes.
  `wall_velocity_over_lid_speed` stores the prescribed wall velocity in
  drawing axes on each segment. `field_point_id` maps each boundary point to
  the corresponding zero-based point index in that result's VTI or VTS.
  The four walls share the corner vertices, and the velocity belongs to
  segments so adjacent walls can prescribe different velocities at a corner.
  The dataset array `boundary_name_by_id` lists the four names in ID order.

All three VTK formats store the solve context as dataset `FieldData`. This includes
the Reynolds number, nodes per side, side length in meters, drawing rotation,
wall closure, solver method, iteration counts and residual diagnostics. The
`moving_lid_m` array contains the two drawing coordinates in the direction of
lid motion. Pseudo-time solves record their final grid's dimensionless
`pseudo_time`. Pressure exports record the pressure reference and gradient fit
RMS. Metadata uses inline ASCII. Compressed field downloads still
store the point data in lossless zlib blocks.
[VTK XML writer](https://github.com/Kitware/VTK/blob/v9.5.2/IO/XML/vtkXMLWriter.cxx)

VTK 9.5.2 read all the metadata and recovered identical point-data arrays
from both formats for a 33-node pseudo-time case in ASCII and a 257-node
Steady Newton case with pressure and compressed point data. The respective
`FieldData` blocks were 1,722 and 1,882 bytes.
For a translated, rotated 65-node square, `vtkXMLPolyDataReader` in the same
VTK version read three vertices at both Re 100 and 1000. Their coordinates
agreed with the placement derived independently from each VTI and VTS field
to within `3e-16 m`. The reader also recovered the vortex names and the
Re 1000 reference tables and errors.
VTK 9.5.2 also read the compressed wall exports for rotated 33- and 257-node
cases. Their 128 and 1,024 boundary points matched the corresponding VTI
and VTS coordinates exactly. The 257-node file occupied 18,715 bytes and
preserved the four wall IDs and the moving-lid velocity vector.

The exchange was checked with ezdxf 1.4.5 using R12 LINE and POLYLINE files,
an R2000 POLYLINE and an R2018 file containing four shuffled LINE entities.
The exported closed LWPOLYLINE retained the original corners in meters and
passed the ezdxf audit. The selected-layer API was also checked with ezdxf
1.4.5 using R2018 LWPOLYLINE and LINE files and an R12 POLYLINE file. Each
included construction geometry and a paper-space line on the outline layer.
All three returned the same 0.125 m square at a rotation of 36.87 degrees.
Open CASCADE 7.9 read the exported STEP as one closed wire with four line
edges. The translated 36.87-degree case retained its four XYZ corner
coordinates and its 125 mm side length.
The same reader recognized the surface export as one valid face with four
straight edges for sides of 1 mm, 125 mm and 100 m. The measured face areas
agreed with the squared side lengths within `1e-12` relative error. Reimported
corner coordinates agreed within `1.5e-14 m` across these three cases.
The importer also recovered the same four corners from Open CASCADE's own
AP214 files in millimeters and meters and its AP242 file in inches.
For a translated and rotated planar square face written as a STEP surface
model by Open CASCADE 7.9, the solver exported the outline and both compressed
VTK grids. VTK 9.5.2 read 4,225 points from each grid. The maximum difference
between VTI and VTS coordinates was approximately `2.22e-16 m`. The velocity arrays
matched exactly.
VTK 9.5.2 read all 1,089 points and velocity vectors of
the translated, rotated 33-by-33 case in the expected drawing coordinates.

VTK 9.5.2 also read identical point coordinates and all four point-data
arrays from the ASCII and compressed exports at 33, 65 and 129 nodes per
side. In a local test on a rotated 129-by-129 Re 100 field, compression
reduced the VTI from 1,452,431 to 664,726 bytes. The median serialization
time over ten runs per format fell from 266 ms to 43 ms.

VTK 9.5.2 read the same point coordinates and all six point-data arrays
from VTI and VTS with pressure enabled. This covered a rotated 33-node
ASCII case, an aligned 65-node compressed case and a rotated 257-node
compressed case. In the last case, the VTS stored 66,049 explicit points
with a `−36.87°` drawing rotation and used 3,805,526 bytes. Its VTI used
3,290,605 bytes.

For a translated 0.125 m square rotated by −36.87°, Gmsh 4.15.2 read the 33-
and 257-node MSH files and recovered all four named boundary curves. Every
point coordinate and all six nodal fields matched the compressed VTS from
the same solve. The mesh corners matched the STEP face read by Open CASCADE
7.9 to within `1e-14 m`. The larger MSH file contained 66,049 nodes, 65,536 quads and
1,024 line elements and was about 14.7 MB with pressure.

## HTTP API

Send a JSON object to `POST /api/v1/verification/cavity`. Optional controls
are `reynolds`, `nodes`, `tolerance`, `max_steps`, `method` and
`wall_closure`. The wall closure accepts `thom` (default) or `jensen`.
Requests with no `method` use `pseudo-time` with a 60,000-step default budget. Set
`method` to `steady-newton` for a 50-iteration default budget. The
`diagnostics.method` field identifies the solver. `pseudo_time` records
the final grid's pseudo-time for that method and is null for Steady Newton.
Requests for 257 nodes require `method: "steady-newton"`.
`ghia_centerline_comparison` contains RMS and maximum absolute errors and
individual computed and reference samples for Re 100, 400 and 1000. It is null
at other Reynolds numbers. `ghia_re100_comparison` retains the earlier
summary of errors for Re 100.
The `vortices` object contains `primary`, `lower_left` and `lower_right`.
Each center reports its coordinates divided by side length, its streamfunction
divided by side length times lid speed, and the method used to locate it.
A center is null when its strict extremum is unresolved. At Re 1000,
`comparison` includes the source DOI and table, reference values and errors.
Supply one of `side_m`, an ASCII `step` string, or an ASCII `dxf` string.
For a DXF without declared drawing units,
also supply `dxf_units` as `in`, `ft`, `mm`, `cm` or `m`. The optional
`dxf_layer` string selects one model-space layer of the supplied drawing. The response
always includes centerlines,
diagnostics, the recognized outline and an exported DXF string. Set
`include_step` for the STEP outline under `step` and `include_step_face` for
the planar STEP surface under `step_face`. Set `include_field` for normalized
velocity arrays and `include_vti` for VTK text.
With `include_vti`, set `compress_vti` to `true` for a zlib-compressed
VTK XML string. Set `include_vts` for the explicit-coordinate StructuredGrid
string under `vts` and `compress_vts` for its zlib-compressed form. The flags
may be used together. Set `include_vtp` for an ASCII PolyData string under
`vtp` with the centers resolved for that result. The VTI and VTS formats
default to ASCII.
Set `include_msh` for the MSH 4.1 ASCII string under `msh`. This uses the
same pressure option as the VTK fields.
Set `include_boundary_vtp` for the wall-condition PolyData under `boundary_vtp`.
Set `compress_boundary_vtp` for inline zlib compression. The workbench uses
the compressed wall export.
Set `include_pressure` to `true` for the SciPy pressure reconstruction.
The response includes the `pressure.interior` grid, the reference and the
gradient fit RMS. At Re 1000, `pressure.spectral_comparison` includes the DOI,
the comparison's center-zero reference, table numbers, sample positions and
values, and RMS and maximum absolute errors. Its `near_lid` object gives the
same errors and a sample count for the vertical-centerline subset at
`y/L ≥ 0.95`. It is null at other Reynolds
numbers. With `include_grid_study`, `grid_study.spectral_pressure_errors`
also gives the per-level errors and sample count for each centerline at Re 1000.
The study
uses one set of points across all levels, so the 33/65/129 study omits the
lid-nearest vertical point and compares 14 vertical and 15 horizontal samples.
When both features are enabled, `grid_study.pressure_extrapolation` contains
the three source grid node counts, assumed order, correction order,
center-zero reference, and an
interior pressure array of size `(medium_nodes - 2) × (medium_nodes - 2)`.
The four-grid result also includes `additional_level` with the 33-node
solve diagnostics, `higher_correction_order` with value `5`, and
`tangential_correction_orders` for the horizontal pressure differences.
Its `spectral_comparison` is available at Re 1000.
With both `include_pressure` and `include_grid_study`, set
`include_extrapolated_vts` to return `extrapolated_vts`. Set
`compress_extrapolated_vts` for inline zlib compression. The default export
encoding is ASCII.
With `include_grid_study`, `grid_study.velocity_extrapolation` contains the
projected dimensionless `u` and `v` arrays on the shared grid, the interior
divergence before and after projection, and the spectral comparison at Re 1000.
Set `include_extrapolated_velocity_vts`
to return `extrapolated_velocity_vts` and `compress_extrapolated_velocity_vts`
for inline zlib compression.
The requested VTK formats contain
`relative_pressure_over_density_lid_speed_squared` and `pressure_defined`.
The mask identifies the interior nodes and marks zero-filled wall
placeholders.
VTK file metadata describes the returned field at the requested grid resolution.
Set `include_grid_study` to `true` to return the independent refinement study
in `grid_study`. The optional study uses SciPy and can reuse the selected
Steady Newton result when it already meets the study tolerance. The returned
field and downloads use the requested grid. With both `include_grid_study`
and `include_pressure`, `grid_study.pressure_difference` gives the two local
coordinates in `from_point_over_side` and `to_point_over_side` and the
three-grid samples and convergence statistics in `estimate`.
At Re 100, 400 and 1000, `grid_study.ghia_centerline_errors` contains the RMS and
maximum absolute errors for each velocity component. Its arrays follow the
node counts in `grid_study.levels` from coarse to fine.
Within `outline_m`, `x_min_m` and `y_min_m` are drawing bounds. `rotation_deg`
is the grid angle and `grid_origin_m` gives its first node in drawing
coordinates. `moving_lid_m` lists the two lid endpoints in the direction of
motion.
A solve that exhausts its iteration budget returns HTTP 422 with the final
residual and tolerance. A missing dependency for the chosen solver returns
HTTP 501.

## References

Sources are linked where they are used. The comparisons rest on two:

- **GHIA-GHIA-SHIN-1982**: <https://doi.org/10.1016/0021-9991(82)90058-4>
- Botella and Peyret, spectral results on the lid-driven cavity flow: <https://doi.org/10.1016/S0045-7930(98)00002-4>

All links are indexed in [REFERENCES.md](REFERENCES.md).
