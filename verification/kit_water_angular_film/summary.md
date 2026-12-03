# Forced-convection transfer of angular water temperatures

The comparison tests the unheated midpoint, where the sign of
`T_wall − T_bulk` distinguishes the wall temperature from the
velocity-weighted water temperature. The Schmidt–Sparrow test uses
a 30.7 mm water bore, electrically heated stainless steel and
epoxy joints between its two wall sections. Their Fig. 7 shows
the unheated wall below bulk in forced-flow cases and above bulk
when low-flow bottom heating drives secondary flow. The KIT
workbook places the unheated midpoint above bulk outside
its reported expanded band in all 126 half-heated runs. Its
smallest lower bound is +0.0385 in the workbook's normalization.
[Schmidt–Sparrow experiment, Fig. 7](https://doi.org/10.1115/1.3450822) · [Experiment abstract](https://experts.umn.edu/en/publications/turbulent-flow-of-water-in-a-tube-with-circumferentially-nonunifo/) · [KIT workbook](https://doi.org/10.35097/1421)

The candidate computes the mean transfer from a velocity-weighted
radial energy balance and each angular film coefficient from the
radial diffusion equation of its Fourier harmonic. It uses
van Driest wall damping, the Kays turbulent Prandtl relation,
and circular-pipe wall shear. It assumes a scalar turbulent
diffusivity and thermally developed forced flow. The same solver
recovers the exact molecular harmonic response and the
Poiseuille limit of `Nu = 48/11` under refinement. The published
KIT PM9 temperatures are reserved for comparison.
[Wall damping](https://doi.org/10.2514/8.3713) · [Turbulent Prandtl number](https://doi.org/10.1115/1.2911398)

For the Schmidt–Sparrow forced-flow sign check, prescribe uniform
inner heat flux on the heated half and zero on the opposite half.
At Pr = 3.6 and Re = 10,300, 20,600 and 43,000 the respective
predicted ratios of unheated midpoint temperature rise to heated
arc mean temperature rise are −0.107, −0.099 and −0.095. The
denominator uses the experiment's heated arc from −80° to +80°.
This compares the sign with Fig. 7. The idealized inner heat flux
and the published figure support a sign check for the forced case.

## Transfer to the KIT geometry

The KIT comparison covers the 84 half-heated runs for which the
model's local Reynolds number at PM9 is at least 10,000. It uses
the drawn nickel wall and heater seams with the existing nominal
heat flux, bulk state and evaluated nickel conductivity. All
errors are dimensionless in the workbook's normalization.

| Wall and fluid calculation | Full profile MAE | Unheated midpoint MAE | Midpoints below bulk | Midpoints in reported bands |
| --- | ---: | ---: | ---: | ---: |
| Existing KIT angular closure | 0.093 | 0.065 | 0/84 | 12/84 |
| Radial diffusion for mean and harmonics | 0.185 | 0.230 | 60/84 | 0/84 |
| Radial diffusion harmonics with existing mean film | 0.213 | 0.269 | 72/84 | 0/84 |

With these same inputs, applying the prescribed heat flux directly
to the fluid wall gives 84 of 84 below-bulk midpoint predictions.
Including the nickel conduction layer moves 24 across the bulk
temperature. Retaining the existing mean film still leaves 72
below bulk, which identifies a discrepancy in the angular field.
Doubling the radial mesh to 256 layers changes any normalized
KIT sample by at most 0.00036. Doubling the harmonic count from 64
to 128 changes it by less than 0.000001.

The radial model is used here as a forced-flow comparison.
Measurements in an air tube
show distinct radial and tangential turbulent diffusivities near
the wall, so the scalar assumption warrants a separate test.
Those experiments establish the direction of the anisotropy in
air. Quantitative transport of the result to water remains open.
[Directional diffusivity measurements](https://doi.org/10.1016/0017-9310(72)90049-X)

Reproduce the calculation with `python scripts/kit_water_angular_film_vv.py`
from the repository root with `src` and the root on `PYTHONPATH`.
[Per-run evidence](evidence.json) · [Archived KIT baseline](../kit_water_rig/evidence.json)
