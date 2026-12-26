# How many firings does a cooled wall survive?

The wall between hot gas and coolant is a thin strip between two ribs. In every firing it wants to grow more than the cold jacket allows, and yields; on cooling down it yields the other way. The coolant
pushes it a little inwards each time it is plastic. The strip bulges, thins in the middle, and finally tears open.

```python
from rocket_propulsion.heat_transfer.wall_life import WallStrip, chamber_metal, wall_life

strip = WallStrip(channel_width_m=1.69e-3, rib_width_m=1.27e-3, thickness_m=0.89e-3, pressure_difference_pa=3.8e6)
for key in ("ofhc_copper", "narloy_z", "amzirc_half_hard"):
    life = wall_life(strip, chamber_metal(key), hot_side_temperature_k=800.0, temperature_drop_k=130.0, jacket_temperature_k=330.0)
    print(f"{key}: {life.cycles:.0f} firings, {life.mode}; necking after {life.cycles_to_necking:.0f}, fatigue after {life.cycles_if_thinning_stops:.0f}")
```

```
ofhc_copper: 78 firings, necking; necking after 78, fatigue after 114
narloy_z: 73 firings, necking; necking after 73, fatigue after 664
amzirc_half_hard: 1720 firings, fatigue; necking after 62, fatigue after 1720
```

The form **Nozzle → Regenerative cooling → Wall life** and the route `/api/v1/wall-life` draw the life of three metals over the temperature. **Chamber and channels** hands them the hottest place of a cooled wall. For creep they take the hot
time of a firing, a creep rate and a table of rupture times; no such law comes with the library.

## Model

The equations are those that O'Donnell and Associates derived for NASA ([NASA-CR-165585](REFERENCES.md)) and extended by creep ([NASA-CR-168261](REFERENCES.md)).

1. **Strain of a cycle.** The jacket stays elastic and sets the strain of the strip: the difference of both thermal expansions between the hot and the cold moment. What exceeds the elastic range is plastic, in both halves of the
   cycle. The temperature drop through the strip adds a little.
2. **Bulge.** While the strip flows along its width it offers little resistance to bending and shear. On the yield surface for tension, bending and shear the strip follows the pressure of the coolant by a fixed amount in every cycle. Creep
   adds to it if the wall stays hot for long.
3. **Thinning.** The volume stays the same, so a bulged strip is thinner in the middle.
4. **Failure.** The strip necks when its thinnest place has used up the uniform strain of the metal. Or it fails by fatigue: the strain gathers in the thinnest place and grows from cycle to cycle. Fatigue and creep rupture add up.

Alloys that harden under cyclic strain stop thinning after a while. The report puts the end at `750 q^1.25` cycles, an empirical rule from few finite-element results. **This rule makes the life jump:** for NARloy-Z one cycle
decides between 90 and 800. The answer therefore carries `cycles_to_necking` and `cycles_if_thinning_stops` side by side, and the warning `rule_jumps_here`.

The metal tables of [NASA-CR-134806](REFERENCES.md) cover OFHC copper, NARloy-Z and half-hard Amzirc from 33 to 811 K. They were read from its figures. For another metal pass your own `ChamberMetal`.

## Checked against

- The three worked examples of the two reports: every printed number within its digits. The report adds the cycles after the end of thinning to those before and leaves out the damage of the latter; here it counts, which gives
  784 instead of 835 cycles.
- The bulge against the yield surface integrated along the strip with moment and shear left in: within 3 %.
- The strain of the thinnest place against the force balance integrated along the strip.

## Against fired chambers

NASA fired 17 cylinders with thermocouples until they failed. The comparison was [declared](../validation/cooled_cylinder_life/declaration.json) before the calculation, with a limit of a factor of three for 80 % of the
cylinders. **It is missed: 7 of 16.** The [report](../validation/cooled_cylinder_life/REPORT.md) shows every cylinder.

- Copper lives three to four times longer than calculated, NARloy-Z ten times and more, because the rule for the end of thinning takes the wrong side.
- The order of the cylinders is mostly right (rank correlation 0.70), and none lived shorter than half the calculated life.
- So use the model to compare two designs of the same metal, or as a cautious lower bound. It does not say how often an engine can fly.

The combined life of a cooled wall stays a research problem. What is missing is not the sum of the damages but the ratcheting of a hardening metal, and fatigue data at the temperatures of the wall.

## What is not in the model

- Hardening of the metal by the strain itself, softening of cold-worked alloys during the first firings, and blanching or oxidation of the hot side.
- The strain along the axis of the chamber counts as equal to that around it.
- Rib and jacket do not yield. The temperature of a cycle is an input, from [the cooling calculation](REGENERATIVE_COOLING.md) for example.

## References

- **NASA-CR-165585**: J. S. Porowski and others, *Development of a Simplified Procedure for Thrust Chamber Life Prediction*, 1981. <https://ntrs.nasa.gov/citations/19820013379>
- **NASA-CR-168261**: M. Badlani and others, *Development of a Simplified Procedure for Rocket Engine Thrust Chamber Life Prediction with Creep*, 1983. <https://ntrs.nasa.gov/citations/19840011404>
- **NASA-CR-134806**: J. J. Esposito and R. F. Zabora, *Thrust Chamber Life Prediction, Volume I*, 1975. <https://ntrs.nasa.gov/citations/19750021165>
