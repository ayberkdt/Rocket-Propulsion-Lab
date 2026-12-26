# STEP files, read by a CAD kernel

`rocket_propulsion.geometry.step_export` writes nozzles as exact solids of revolution. Whether a file is right can only be said by a program that reads such files for a living.
OpenCASCADE, the kernel behind FreeCAD, was given ten bodies: cylinders, cones, nozzles with a smooth wall, chambers with corners, and walls of constant and of varying thickness.

## Result

<!-- evidence:step-export -->
| Body | Valid | Faces | Volume, cm³ | Relative difference of the volumes |
|---|---|---|---|---|
| cylinder | yes | 4 | 785398 | 2e-16 |
| narrowing cone | yes | 4 | 408407 | 2e-16 |
| widening cone | yes | 4 | 408407 | 4e-16 |
| tube with a wall of 10 mm | yes | 6 | 31730.1 | 4e-15 |
| conical nozzle | yes | 6 | 17189.4 | 2e-10 |
| wall of the conical nozzle, 3 mm | yes | 10 | 993.169 | 4e-09 |
| bell nozzle | yes | 6 | 16618.2 | 3e-10 |
| wall of the bell nozzle, 3 mm | yes | 10 | 907.15 | 5e-09 |
| chamber with corners | yes | 8 | 13885.4 | 2e-11 |
| wall of the chamber, thicker at the throat | yes | 14 | 1525.32 | 7e-08 |
<!-- /evidence -->

The kernel calls every body valid. Volume and number of faces agree, and the axis of every body is the x axis.

The first version of the export passed all tests of its text and was still wrong: the kernel found the body turned onto the y axis, because the file named the frame of a circle as its own.

## Repeat it

```powershell
$env:PYTHONPATH = "src"
python -m verification.step_export.check --write
```

It needs `cadquery-ocp`, which is not among the dependencies of this repository. `tests/test_step_export.py` compares the library with the stored numbers and reads the text of the files with a small reader of its own.
