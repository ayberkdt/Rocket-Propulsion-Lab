# Boundary layer of a nozzle from an independent program

The library solves the boundary layer in a stretched distance from the wall, with backward differences along the wall and finite volumes across it. The program
in this folder solves the same equations in another way. Its coordinates are the distance along the wall and the mass flow between the wall and a streamline.
Convection disappears in them, and SciPy integrates the ordinary differential equations of 240 streamlines with steps of its own choice. The turbulence models
are coded again from the reports. Nothing of the library is imported by [`solver.py`](solver.py).

## Result

<!-- evidence:nozzle-layer-agreement -->
| Nozzle | Heat flux | Shear | Momentum thickness |
|---|---|---|---|
| combustion gas, 7 MPa | 0.08 / 0.2 | 0.14 / 0.3 | 0.10 / 0.2 |
| laminar | 0.04 / 0.4 | 0.02 / 1.5 | 0.02 / 0.1 |
| two layers | 0.41 / 0.7 | 0.12 / 0.3 | 0.16 / 0.3 |
| two layers, sublayer with the values of the wall | 0.60 / 0.9 | 0.23 / 0.6 | 0.30 / 0.5 |
| cold wall, 20 MPa | 0.14 / 0.2 | 0.24 / 0.3 | 0.17 / 0.2 |
| hot wall | 0.03 / 0.8 | 0.03 / 0.7 | 0.02 / 0.3 |
| throat of 5 mm, 4 MPa | 0.13 / 0.8 | 0.16 / 1.1 | 0.11 / 0.2 |
| air | 0.03 / 0.9 | 0.05 / 0.8 | 0.03 / 0.2 |
<!-- /evidence -->

Each cell gives the median and the largest difference along the nozzle in per cent. What remains belongs mostly to this program and its 240 streamlines: with twice the cells and
half the steps the heat flux of the library changes by 0.03 %, also for the two closures with the largest differences.

**Both programs share the physical model, and once they shared a mistake.** The two-layer closure had the density at the wall in the friction velocity of its sublayer in both, where the source takes the
local one. The programs agreed within 0.3 %. The mistake was found when the heat flux at a very cold wall was compared with the theory of Van Driest.

Nothing here says anything about a real nozzle. That is the subject of
[`validation/jpl_nozzle_layer`](../../validation/jpl_nozzle_layer/REPORT.md).

## What limits the comparison

The turbulence models tie every streamline to the shear at the wall, to the distance from it and to the thickness of the layer. The integrator therefore solves
all streamlines together, with a full Jacobian. An earlier version left these ties out of the Jacobian. It gave the same numbers with a hundred times as many
steps, and with 240 streamlines it did not reach the throat within an hour.

## What it found

- A cancellation in this program itself: the distance from the wall as a difference of two radii lost ten digits next to the wall. The integrator followed the
  rounding with steps a thousand times too small.
- The mixing length of STAN5 jumps where its outer law begins if the layer is thin. A discrete layer then has no solution when that place crosses a cell. Both programs
  now give the cell a share of both laws.

## Repeat it

```powershell
$env:PYTHONPATH = "src"
python -m verification.nozzle_layer.compare --write
```

It needs NumPy and SciPy and takes some minutes. `tests/test_nozzle_layer.py` compares the library with the stored numbers and solves the laminar case anew.
