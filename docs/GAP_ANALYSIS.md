# What is missing

This page names the boundary between what the library computes and what it does not. The state of
every capability, with its evidence, is in [CAPABILITIES.md](CAPABILITIES.md).

## Partly implemented or missing

<!-- evidence:gaps -->
| Id | Capability | State | What is missing |
|---|---|---|---|
| C-09 | Full characteristic nozzle contour | partially implemented | a study of the planar method |
| C-31 | Gas radiation at chamber pressure | partially implemented | no model for the rocket chamber; no alumina |
| C-60 | One uncertainty statement per result | partially implemented | many sources are marked unknown, and no total is formed |
| C-37 | Coaxial, pintle and swirl drop size; element interaction | missing | no source that can be read freely was found |
| C-44 | Response of a coaxial flame | missing | the weakest link of the stability chain; an answer from the entrainment of the flame was tried and refuted by measured phases (research R-6) |
| C-46 | Baffles, entropy waves in the chamber, droplet drag | missing | sources for a model exist; none is implemented |
| C-54 | Line priming, column separation, two-phase feed | missing | no primary source found |
| C-86 | Onset of screech for an injector that was never fired | missing | four models and one rule compared with 144 transitions of 17 injectors; none carries over to another injector series |
<!-- /evidence -->

## Limits of what is implemented

These limits follow from the models. More code of the same kind does not remove them.

- **Nozzle flow** is one-dimensional, or inviscid and axisymmetric along a contour. There is no
  viscous separation, no shock train and no side load.
- **Regenerative cooling** takes the gas side from a correlation or from a solved boundary layer. The
  correlation was 7 to 61 % too high in rocket firings, the layer between 24 % too low and 38 % too high in
  front of and at the throat. The coolant is a single phase. Heat flows along the wall and through its cross-section
  only when these options are chosen.
- **The boundary layer** depends on its closure where the wall is far colder than the gas. The default closure
  was chosen after two chambers were known. It has no transition, no film cooling and no injector.
- **Finite-rate chemistry** covers hydrogen and oxygen with a rate set made for other conditions.
- **Flames in an uneven mixture** need the mean and the fluctuation of that mixture as inputs. For a rocket chamber nobody has measured them. In the one flame compared, a supersonic one in hot air, the
  temperatures were too high ([report](../validation/supersonic_hydrogen_flame/REPORT.md)).
- **Injectors** are single elements. The length of a flame is estimated for one coaxial element with hydrogen; for natural gas
  the measurements do not confirm it. No element predicts how its flame answers the pressure.
- **Boiling propellants** choke in a smooth venturi of 3 to 4 mm. Rough walls, long passages, other sizes and the pressure in the throat are not predicted. There is no two-phase flow along a line.
- **Chamber modes** are linear. The gas changes along the chamber and not over its radius. **Strong oscillations** can be followed for longitudinal modes, once it is known what the growth rate gains at an
  amplitude. The measured limit cycles of one combustor were not predicted ([report](../validation/cvrc_limit_cycle/REPORT.md)).
- **Pogo** is linear, with one line for each propellant. The compliance and the mass flow gain of the pumps are
  inputs, and nothing was compared with a flight.
- **Cooling channels** are designed for temperature, not for stress, creep or fatigue. How many firings the wall lasts can be estimated afterwards. Compared with fired cylinders the number is rough: 7 of 16 within a
  factor of three ([report](../validation/cooled_cylinder_life/REPORT.md)).
- **The engine balance** is steady, for one cycle, and as good as the characteristics of its parts. With the parts of an RL10A-3-3A the pressures behind its pumps came out 8 to 15 % too low, mostly because the calculated
  cooling tubes lose too little pressure ([report](../validation/rl10_engine/REPORT.md)).
- **Contours** turn sharply at the throat. A nozzle that is built has a small radius there, which belongs into the CAD program.
- **Hybrid motors:** the heat of paraffin and HTPB is known to the equilibrium solver. How fast the grain burns away is not modelled.
- **Uncertainty** of an input can be propagated. The error of a model is known only where a
  comparison with a measurement exists. What a comparison says about the *next* experiment can be calculated from three experiments on; so far this was done for the critical flow of cryogens and the heat flux of the
  boundary layer ([MODEL_ERRORS.md](MODEL_ERRORS.md)).

## Next steps, in order of value

1. A third rocket chamber with heat fluxes along the wall and its temperature, declared before the calculation. It would be the first blind test of the default closure
   of the boundary layer, which decides how hot a cooled wall becomes. It would also make the statement about the next chamber testable: with three experiments none can be left out. Best with a stated uncertainty, which neither
   of the two chambers has. NASA TN D-7207 was planned for this and cannot carry it: its station values are plotted only, and it states no uncertainty.
2. The pressure loss of curved cooling passages, compared with a cooled chamber whose loss was measured. The RL10 shows a third to a half more than straight channels give; one engine cannot tell friction in the bend from
   an error in the sections.
3. A response model for coaxial flames, checked against measured flame transfer functions. It is the
   weakest link of the stability analysis, and what ends a limit cycle belongs to the same question.
4. Damping measured on a chamber with a flame. The two published decay rates of one load point differ
   by a factor of ten. Two studies could not go on without more: the scatter of repeated firings, to about
   20 1/s ([R-1](../research/r1_transfer/REPORT.md)), and the line widths of 1T to 4T at one load point
   ([R-2](../research/r2_common_motion/NOTE.md)).
5. Flames of natural gas that do not oscillate, with their whole length in the window. All that were found are torn apart by the oscillation or longer than the window.
6. The onset of screech in at least three more injector series with stated chamber and dome dimensions. Four rules fail between the series that are known, and the temperatures alone do not say why.
7. Transfer matrices of cavitating pumps with the state of the inlet, for Pogo, and a vehicle whose Pogo was measured.
8. How fast the grain of a hybrid motor burns away, now that the thermochemistry of paraffin and HTPB is there.
9. Line priming, once a primary source for a model is available.
10. A test of the package on a machine where nothing else is installed, for the 1.0 tag.
