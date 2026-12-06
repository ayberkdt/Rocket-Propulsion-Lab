# CFD cavity benchmark

Open **CFD cavity benchmark** from the workbench overview. The runtime solver
requires NumPy through the `cavity-cfd` package extra.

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

The vorticity and streamfunction equations use centered differences, Thom wall
vorticity, a sine-transform Poisson inversion and three-stage SSP Runge–Kutta
pseudo-time stepping. The 129-node grid can start from interpolated 33-node
vorticity. The total step budget includes that initialization. The reported
pseudo-time covers the final grid. The solver checks the final discrete
vorticity residual before returning a field. It reports the Poisson residual and
interior divergence independently. The two lid corner velocities are set to
zero in the output. Corner vorticity is outside the stencil and flagged in VTK.

At Re 100 the response compares five interior samples from each centerline with
Tables I and II of [Ghia, Ghia and Shin](https://doi.org/10.1016/0021-9991(82)90058-4).
The tests check the discrete identities and the published samples on two grids.
This is numerical verification against a published reference computation.

| Nodes per side | RMS error in u/U | RMS error in v/U |
|---:|---:|---:|
| 33 | 0.00584 | 0.00579 |
| 65 | 0.00162 | 0.00333 |
| 129 | 0.00233 | 0.00520 |

In the local Re 100 run, initialization reduced the 129-node step count from
18,300 to 14,551, including 797 coarse steps. The initialized solve took about
six minutes in that run. The 65-node grid matched these reference samples most
closely. The final discrete residual measures convergence on the selected grid.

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
are `reynolds`, `nodes`, `tolerance`, and `max_steps`. Supply either
`side_m` or an ASCII `dxf` string. The response always includes centerlines,
diagnostics, the recognized outline and an exported DXF string. Set
`include_field` for normalized velocity arrays and `include_vti` for VTK text.
A solve that exhausts its step budget returns HTTP 422 with the final
residual and tolerance. An unavailable NumPy installation returns HTTP 501.
