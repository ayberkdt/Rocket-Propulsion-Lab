# Nozzles and cooled walls for other programs

This repository has no CAD tool and no finite-element solver, and it will not get
one. It hands its results to programs that are made for that: the shape as a STEP
file, and the heat on both sides of a cooled wall as a table.

## A nozzle as a STEP file

`export_nozzle_step` writes the body that a contour encloses. With
`wall_thickness_m` it writes the wall around it, of one thickness or of one
thickness per station:

```python
from rocket_propulsion.geometry import export_nozzle_step, generate_rao_contour

contour = generate_rao_contour(throat_area_m2=0.01, area_ratio=8.0, gamma=1.2, chamber_radius_ratio=2.0, station_count=121)
inside, wall = export_nozzle_step(contour), export_nozzle_step(contour, wall_thickness_m=0.003)
print(f"volume {inside.volume_m3 * 1e3:.3f} litres, wall {wall.volume_m3 * 1e6:.1f} cm3")
print("edges in the wall at x =", [round(x * 1e3, 3) + 0.0 for x in inside.corners_x_m], "mm")
print(f"the curved wall leaves the straight lines between the stations by up to {inside.largest_bulge_m * 1e6:.0f} micrometres")
print(inside.text.splitlines()[0], len(inside.text.splitlines()), "lines")
```

```
volume 16.586 litres, wall 906.4 cm3
edges in the wall at x = [0.0] mm
the curved wall leaves the straight lines between the stations by up to 28 micrometres
ISO-10303-21; 357 lines
```

Write `inside.text` to a file ending in `.step`. It is in millimetres, the x axis
is the axis of the nozzle, and the throat lies at x = 0 as in the contour. The wall
is a cubic spline through the stations and not a chain of cones, so a program that
opens the file sees smooth surfaces. A corner of the contour stays an edge. The
contours of this library turn by the whole wall angle at the throat, and the file
shows that edge; a nozzle that is built has a small radius there, to be added in the
CAD program.

The thickness of a wall is measured at right angles to the inside, and the wall has it
within a thousandth everywhere between its ends. At an edge of the contour the outside
has an edge too, where the outsides of both parts meet. The faces at the inlet and the
exit are flat. With one thickness per station the wall goes over from one value to the
next without overshoot, so a step between two stations makes a flange. A wall that is
thicker than the contour allows, because its outside would fold at a tight bend, is
refused, and so are stations that no smooth wall can follow.

What it is not: a drawing with tolerances. Cooling channels and injectors are not in it.

**Check.** OpenCASCADE, the kernel behind FreeCAD, reads ten such bodies as valid
closed solids, and the volumes agree within <!-- evidence:step-export-largest -->4e-8<!-- /evidence -->.
<!-- evidence:step-export-random -->
Of 300 random walls the library writes 267, and the kernel calls every one a valid solid. The volumes differ by 2e-9 in the median and by 2e-5 at most. The other 33 are refused: in 21 the outside would fold, and in 12 no smooth wall passes through the stations.
<!-- /evidence -->
The first version passed every test of its text and the kernel still found the body
turned onto another axis; that is why the check uses a kernel:
[report](../verification/step_export/REPORT.md).

The browser offers the file under **Nozzle geometry**, and `/api/v1/nozzle-contour`
returns it with `include_exports=true` next to CSV, SVG, DXF and STL.

## A cooled wall as a table

`cooled_wall_table` turns a result of `solve_regen_chamber` into comma-separated
text: for every station the section of the channel, and on both sides a film
coefficient with the temperature that belongs to it. A finite-element model of the
wall needs exactly these as boundary conditions.

```python
from rocket_propulsion.heat_transfer.cooling_export import cooled_wall_table
from rocket_propulsion.heat_transfer.regen_chamber import Coolant, CoolingChannels, hot_gas_from_propellant, solve_regen_chamber

gas = hot_gas_from_propellant(propellant_pair="LOX_LH2", oxidizer_fuel_ratio=5.5, chamber_pressure_pa=4.0e6, throat_radius_of_curvature_m=0.05)
channels = CoolingChannels(count=150, width_m=1.0e-3, height_m=4.0e-3, hot_wall_thickness_m=0.8e-3)
result = solve_regen_chamber(contour=contour, gas=gas, channels=channels, wall_material=None, wall_thermal_conductivity_w_m_k=320.0,
                             coolant=Coolant(fluid="parahydrogen", inlet_temperature_k=60.0, inlet_pressure_pa=1.2e7, mass_flow_kg_s=2.0))
table = cooled_wall_table(result, channels)
names, throat = table.splitlines()[0].split(","), min(table.splitlines()[1:], key=lambda line: abs(float(line.split(",")[0]))).split(",")
for name, value in zip(names, throat):
    print(f"{name:34s} {float(value):.5g}")
```

```
x_m                                0
radius_m                           0.056419
hot_wall_thickness_m               0.0008
channel_width_m                    0.001
channel_height_m                   0.004
channel_count                      150
land_width_m                       0.0013968
gas_film_coefficient_w_m2_k        18089
adiabatic_wall_temperature_k       3311.3
radiative_heat_flux_w_m2           0
coolant_film_coefficient_w_m2_k    50621
coolant_temperature_k              163.19
coolant_pressure_pa                1.0937e+07
heat_flux_w_m2                     4.6836e+07
hot_wall_temperature_k             722.05
cold_wall_temperature_k            604.96
```

The last three columns are results, not conditions: with them you can compare your
model with this one. The heat flux on the gas side is
`gas_film_coefficient * (adiabatic_wall_temperature - wall temperature) + radiative_heat_flux`.

**Before you compute a life with it**, read what the heat flux is worth. In the
chambers and nozzles that were compared, the measured heat load was 0.6 to 1.2 times
the one computed with Bartz and 0.7 to 1.35 times the one of the boundary layer. See
[NOZZLE_BOUNDARY_LAYER.md](NOZZLE_BOUNDARY_LAYER.md) and
[REGENERATIVE_COOLING.md](REGENERATIVE_COOLING.md).

## References

- **ISO-10303-21**: ISO 10303-21, *Industrial automation systems and integration - Product data representation and exchange - Part 21: Clear text encoding of the exchange structure*. (bibliographic citation)
- **ISO-10303-214**: ISO 10303-214, *Part 214: Application protocol: Core data for automotive mechanical design processes*. (bibliographic citation)
