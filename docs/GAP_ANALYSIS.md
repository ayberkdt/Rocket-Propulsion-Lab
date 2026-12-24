# What is missing

This page names the boundary between what the library computes and what it does not. The state of
every capability, with its evidence, is in [CAPABILITIES.md](CAPABILITIES.md).

## Partly implemented or missing

<!-- evidence:gaps -->
| Id | Capability | State | What is missing |
|---|---|---|---|
| C-09 | Full characteristic nozzle contour | partially implemented | a study of the planar method |
| C-31 | Gas radiation at chamber pressure | partially implemented | no model for the rocket chamber; no alumina |
| C-43 | Flame response from a table, with its error | partially implemented | the stated error holds the scatter of the table and no systematic error of gain, phase or delay |
| C-56 | Hot-fire scale calibration | partially implemented | an interval meant to hold 95 % of new engines holds 73 to 93 % with 2 to 20 engines |
| C-57 | Constant model-discrepancy factor | partially implemented | constant inside a domain; the same small-sample problem as the calibration |
| C-68 | Hand-over from one calculator to the next | partially implemented | exists only in the browser; no Python call can run or check the chain |
| C-69 | Workspaces and comparison of cases | partially implemented | model versions stored for four calculators only |
| C-70 | Machine-readable model metadata | partially implemented | 65 of 93 routes have no validity range; 71 carry the constant version 1.0 |
| C-21 | Mixtures of real fluids | missing | only pure fluids; a blend such as natural gas is treated as methane |
| C-37 | Coaxial, pintle and swirl drop size; element interaction | missing | no source that can be read freely was found |
| C-44 | Response of a coaxial flame | missing | the weakest link of the stability chain |
| C-46 | Baffles, entropy waves in the chamber, droplet drag, triggering | missing | sources for a model exist; none is implemented |
| C-54 | Line priming, column separation, two-phase feed | missing | no primary source found |
| C-58 | Discrepancy that varies over the domain | missing | available in the separate package Uncertis |
| C-59 | Sensitivity for dependent inputs | missing | available in the separate package Uncertis |
| C-60 | One uncertainty statement per result | missing | no result separates numerical, input, measurement and model error |
| C-71 | Model registry, result provenance, knowledge graph | missing | parts exist in the separate packages YKN and Uncertis |
<!-- /evidence -->

## Limits of what is implemented

These limits follow from the models. More code of the same kind does not remove them.

- **Nozzle flow** is one-dimensional, or inviscid and axisymmetric along a contour. There is no
  viscous separation, no shock train and no side load.
- **Regenerative cooling** takes the gas side from a correlation whose error in rocket firings was
  7 to 61 %. The coolant is a single phase. Heat flows along the wall and through its cross-section
  only when these options are chosen.
- **Finite-rate chemistry** covers hydrogen and oxygen with a rate set made for other conditions.
- **Injectors** are single elements. No element predicts how its flame answers the pressure.
- **Chamber acoustics** is linear. The gas changes along the chamber and not over its radius. The
  length of the flame is an input.
- **Uncertainty** of an input can be propagated. The error of the model itself is known only where a
  comparison with a measurement exists.

## Next steps, in order of value

1. A second laboratory for wall heat transfer in a nozzle, and hot-fire data with station values and a
   stated uncertainty. NASA TN D-7207 was planned for this and cannot carry it: its station values are
   plotted only, and it states no uncertainty.
2. A response model for coaxial flames, checked against measured flame transfer functions. It is the
   weakest link of the stability analysis.
3. Damping measured on a chamber with a flame. The two published decay rates of one load point differ
   by a factor of ten.
4. Sourced thermochemistry of HTPB and paraffin for hybrid motors.
5. Line priming, once a primary source for a model is available.
6. A test of the package on a machine where nothing else is installed, for the 1.0 tag.
