# A whole engine: the RL10A-3-3A at five operating points

Everything else in this directory tests a part: a flame, a wall, a pump line. Here all parts work together. Engine P2087 was fired on the ground on 4 October 1991, and NASA published ten measured values at each of five operating points
[NASA-CR-190786-BINDER-1993]. The engine is calculated from its parts: maps of the pumps and of the turbine, resistances of the lines, shape of the wall and of the tubes, all as NASA reports them [NASA-TM-107318-BINDER],
[TOMSIK-1994-RECOP]. The heat comes from this library, once with [the boundary layer](../../docs/NOZZLE_BOUNDARY_LAYER.md) and once with Bartz's formula. Given are thrust, mixture ratio and the state in the tanks. **Nothing is fitted to the ten
measured values.**

## Outcome

**The engine misses the declared limit.** It would hold if all ten quantities were within 5 % at all five points, 10 % for the temperature in front of the turbine. That was [declared](declaration.json) before the calculation. Seven hold, three do
not.

<!-- evidence:engine-points -->
| Measured quantity | Unit | Limit | Calculated with the boundary layer | Holds | Calculated with Bartz's formula | Holds |
|---|---|---|---|---|---|---|
| fuel pump discharge pressure | psia | 5% | -11.0 to -9.7 % | **no** | -8.3 to -7.9 % | **no** |
| fuel pump inlet volume flow | gal/min | 5% | +0.4 to +1.2 % | yes | +0.2 to +1.1 % | yes |
| venturi inlet pressure | psia | 5% | -4.6 to -3.2 % | yes | -3.6 to -2.8 % | yes |
| turbine inlet temperature | deg R | 10% | -4.2 to -2.6 % | yes | +0.3 to +8.2 % | yes |
| fuel injector manifold pressure | psia | 5% | -0.4 to -0.0 % | yes | +0.3 to +0.9 % | yes |
| oxygen pump discharge pressure | psia | 5% | -15.0 to -13.7 % | **no** | -13.5 to -11.0 % | **no** |
| oxygen pump speed | rev/min | 5% | -6.8 to -6.5 % | **no** | -5.9 to -5.3 % | **no** |
| oxygen pump inlet volume flow | gal/min | 5% | +0.2 to +1.0 % | yes | -0.0 to +0.9 % | yes |
| oxygen injector plenum pressure | psia | 5% | -0.2 to -0.1 % | yes | -0.2 to -0.1 % | yes |
| chamber pressure | psia | 5% | +0.3 to +0.4 % | yes | +0.3 to +0.4 % | yes |
<!-- /evidence -->

Flows, chamber pressure and the pressures around the injector are right within 1.2 %. They follow mainly from thrust and mixture ratio, through the impulse of the chamber with its losses, so they test the chamber and hardly the pumps. The speed
is 5 to 7 % too low, and with it the pressure behind both pumps.

## Which part is wrong

The measurements can say that themselves. Every part has a declared range for its error: the heat from the earlier comparisons of this library, the turbine from NASA's own analysis, the others by judgement. All fifty values lie inside the
range that follows from them with Bartz's formula, 46 with the boundary layer. But a range for each value alone is a weak test. The stronger question is whether one set of errors, the same at all points, gives all fifty values
within 1 %. **With the boundary layer the errors would have to be 1.6 times as large as their ranges.** The proof names what decides it: the pressure behind the hydrogen pump is not lower than measured, the pressure at the venturi behind the
jacket is not higher, and the loss in the tubes is at most 30 % above the calculated one.

So the tubes lose more pressure than calculated. The tests contain that loss, as the difference between pump and venturi. With it in place of the calculated one:

<!-- evidence:engine-jacket -->
| Heat from | Measured over calculated loss | Fuel pump discharge pressure | Venturi inlet pressure | Turbine inlet temperature | Oxygen pump speed | Oxygen pump discharge pressure |
|---|---|---|---|---|---|---|
| boundary layer | 1.52 to 1.59 | -1.8 to -1.0 % | -2.4 to -1.4 % | -3.6 to -2.2 % | -2.8 to -2.5 % | -7.4 to -5.6 % |
| Bartz's formula | 1.35 to 1.42 | -1.7 to -0.9 % | -2.2 to -1.2 % | +0.7 to +8.6 % | -2.7 to -2.4 % | -7.3 to -5.4 % |
<!-- /evidence -->

The loss is too low by nearly the same factor at every point, and with the measured one the speed is right within 3 %. Only the pressure behind the oxygen pump stays outside its limit. This table was made after the first result; it explains the
miss and does not undo it.

Why the calculated loss is too low is open. The tubes are treated as straight channels. At the throat they are bent, behind it around a radius of only 13 mm (RECOP Fig. 4), and that raises the friction. Height and width of the tubes were read from
a figure, and a few per cent in both change the loss by ten. NASA's program, which has the maker's friction and a heat load from tests, also loses less than the engine did: 247 psi from pump to venturi at the third point, where the test has 273.

## Heat

<!-- evidence:engine-heat -->
| Point | Mixture ratio | Measured temperature, K | Boundary layer, K | its heat, MW | Bartz's formula, K | its heat, MW |
|---|---|---|---|---|---|---|
| 1 | 5.63 | 244 | 236 | 8.46 | 245 | 8.79 |
| 2 | 5.55 | 241 | 233 | 8.41 | 243 | 8.81 |
| 3 | 4.99 | 217 | 210 | 8.02 | 231 | 8.92 |
| 4 | 4.67 | 205 | 196 | 7.78 | 222 | 8.94 |
| 5 | 5.42 | 234 | 228 | 8.32 | 241 | 8.84 |
<!-- /evidence -->

The boundary layer follows the change of the mixture ratio: less oxygen, less heat, a colder turbine. Bartz's formula goes the other way. No constant factor on its heat can explain both the first and the third point, and the calculation of
the smallest share finds no answer for it at any size. In heat tests of the maker the tubes took up 7,800 Btu/s at a mixture ratio of 4.73 and 8,310 Btu/s at 5.71 (TM Fig. D8), which is 8.2 and 8.8 MW. The boundary layer
gives 3 to 6 % less.

## What this shows and what not

- One engine of one kind, at five points between 99 and 101 % of its thrust. It says nothing about start, throttling or another cycle.
- The maps and resistances of the maker belong to this type of engine and were partly found in engine tests. This is a test of the balance, of the chamber and of the cooling, not of pump design.
- The report gives no error of the measurements. One per cent was assumed for the question of the ranges.
- NASA's own simulation, with a heat load from tests, lies within 4 % of the same values.

Values were typed from the page images, and the percentages that the report prints beside them follow from them. Curves were read by eye. Nobody else has checked either. They are in [`data/rl10_engine.csv`](../../data/rl10_engine.csv).

## References

- NASA-CR-190786-BINDER-1993: M. Binder, *An RL10A-3-3A Rocket Engine Model Using the Rocket Engine Transient Simulator (ROCETS) Software*, 1993, <https://ntrs.nasa.gov/citations/19950017370>
- NASA-TM-107318-BINDER: M. Binder, T. Tomsik and J. P. Veres, *RL10A-3-3A Rocket Engine Modeling Project*, 1997, <https://ntrs.nasa.gov/citations/19970010379>
- TOMSIK-1994-RECOP: T. M. Tomsik, *A Hydrogen-Oxygen Rocket Engine Coolant Passage Design Program (RECOP)*, 1994, <https://ntrs.nasa.gov/citations/19950002773>
