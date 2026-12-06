# CFD cavity benchmark

Open **CFD cavity benchmark** from the workbench overview. The `cavity-cfd`
package extra installs NumPy and SciPy. SciPy is used by Steady Newton.

```console
python -m pip install -e ".[cavity-cfd]"
python -m rocket_propulsion.api.server
```

The reference problem is a closed square with a moving upper wall and three
stationary walls. The solver computes 2D steady, incompressible, isothermal
laminar flow at constant density and viscosity. It supports Reynolds numbers
from 25 to 400 and 33, 65 or 129 nodes on each side. Positions and velocities
in the solver are normalized by side length `L` and lid speed `U`.

## Numerical verification

Both methods solve the steady residual defined by centered differences and
Thom wall vorticity. **Steady Newton**, the workbench default, eliminates
interior vorticity through the discrete streamfunction equation and solves
the resulting system with a sparse analytic Jacobian and damped Newton
iterations. The finer grids can start from an interpolated 33-node
streamfunction. **Pseudo-time** uses a sine-transform Poisson solve and
three-stage SSP Runge–Kutta stepping. The 129-node pseudo-time grid can
start from interpolated 33-node vorticity.

Each method counts any coarse initialization in its iteration budget and
checks the final local vorticity residual before returning a field. Diagnostics
also include the Poisson residual and interior divergence. The Poisson identity
holds by construction in the steady formulation. The two lid corner velocities
are set to zero in the output. Corner vorticity is outside the stencil and
flagged in VTK.

At Re 100 the response compares five interior samples from each centerline with
Tables I and II of [Ghia, Ghia and Shin](https://doi.org/10.1016/0021-9991(82)90058-4).
The tests check the discrete identities and the published samples on two grids.
This is numerical verification against a published reference computation.

| Nodes per side | RMS error in u/U | RMS error in v/U |
|---:|---:|---:|
| 33 | 0.00584 | 0.00579 |
| 65 | 0.00162 | 0.00333 |
| 129 | 0.00233 | 0.00520 |

The 65-node grid matched these reference samples most closely. The final
discrete residual measures convergence on the selected grid.

### Matched 129-node run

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

The importer accepts one ASCII DXF model-space LWPOLYLINE with four perimeter
vertices, a closed flag, no curvature and an axis-aligned square in the XY
plane. It accepts declared inches, feet, millimeters, centimeters and meters.
Relative side differences up to `1e-8` are treated as drawing roundoff. Drawings
may be translated, and the origin is preserved. The 64 KiB input limit applies
to the drawing text. The normalized solution can be studied without any DXF by
entering the square side in meters.

- **DXF** exports the closed 2D outline in meters for a CAD application. [LWPOLYLINE reference](https://help.autodesk.com/cloudhelp/2024/ENU/AutoCAD-DXF/files/GUID-748FC305-F3F2-4F74-825A-61F04D757A50.htm)
- **VTK ImageData** (`.vti`) exports coordinates in meters, normalized velocity,
  streamfunction, vorticity and a corner mask for ParaView or another VTK reader. [VTK XML format](https://docs.vtk.org/en/latest/vtk_file_formats/vtkxml_file_format.html)

## HTTP API

Send a JSON object to `POST /api/v1/verification/cavity`. Optional controls
are `reynolds`, `nodes`, `tolerance`, `max_steps`, and `method`. Requests
with no `method` use `pseudo-time` with a 60,000-step default budget. Set
`method` to `steady-newton` for a 50-iteration default budget. The
`diagnostics.method` field identifies the solver. `pseudo_time` records
the final grid's pseudo-time for that method and is null for Steady Newton.
Supply either
`side_m` or an ASCII `dxf` string. The response always includes centerlines,
diagnostics, the recognized outline and an exported DXF string. Set
`include_field` for normalized velocity arrays and `include_vti` for VTK text.
A solve that exhausts its iteration budget returns HTTP 422 with the final
residual and tolerance. A missing dependency for the chosen solver returns
HTTP 501.
