# Release notes

## 0.13.0 — engineering preview

Seven questions that the library could not answer stand in this version, each with a calculation and, where measurements can be read freely, with a comparison whose limits were committed first. **Most of these limits were missed.** A missed
limit says how far a model can be trusted; it does not come out better by more programming.

**What the measurements say.**

| Question | Compared with | Outcome |
|---|---|---|
| Density of natural gas and its blends | 47 densities with at least 60 % methane | **limit met**: all within 0.27 %, 0.5 % were allowed |
| Largest flow of a cryogenic liquid that boils on the way | 289 runs with four fluids | 266 within 10 %. The limit, 95 % of the runs of every fluid, is met for methane and hydrogen and missed for nitrogen and oxygen |
| Error of a model in an experiment that nobody has made | the same runs, each fluid predicted from the other three | 212 of 218 values inside ranges for 90 % |
| Firings until a cooled wall fails | 17 fired cylinders | **missed**: 7 of 16 within a factor of three |
| Amplitude at which an oscillation stops growing | seven tests of one combustor | **missed**: gas dynamics alone 0 of 7 within a factor of 1.5; with a burning rate that cannot become negative 3 of 7 |
| When an injector begins to screech | 144 transitions of 17 injectors | **no rule carries over to another injector series**, neither three published ones nor one of our own. None is in the library |
| Hydrogen flame in a fluctuating mixture | a supersonic flame in hot air | **missed**: temperature within 10 % at 7 of 18 places |
| A whole engine from its parts | five operating points of an RL10A-3-3A | **missed**: seven of ten quantities within 5 %. The speed is 5 to 7 % and the pressure behind both pumps 8 to 15 % too low |

**A whole engine.** `balance_expander_engine` finds the speed at which the turbine gives what pumps and drag need, from the characteristics of all parts and real fluids. The heat comes from the boundary layer of this library, and nothing was fitted.
Which part is wrong can be asked of the measurements: `explain` looks for the smallest errors of the parts that give all fifty values, with a proof that smaller ones cannot. It points to the pressure loss of the cooling tubes, which is
35 to 60 % larger than calculated. Form **System analysis → Expander engine**, route `/api/v1/expander-engine`, [ENGINE_BALANCE.md](ENGINE_BALANCE.md)

**The error of a model in the next experiment.** A hundred readings of one chamber are one piece of evidence. `fit_model_error` separates what all experiments share from what belongs to one, and gives a range for a new one. For the heat flux of the
boundary layer three chambers leave a factor of 0.5 to 1.7. Form **System analysis → Model error**, route `/api/v1/model-error`, [MODEL_ERRORS.md](MODEL_ERRORS.md)

**Propellants that boil or are blends.** Critical flow with delayed boiling and in equilibrium, and mixtures of methane, ethane, propane, nitrogen and oxygen after GERG-2008. The same blends taken for pure methane came out 3 to 23 % too light.
Forms **Real fluids → Choked flow** and **Blend**, routes `/api/v1/propellant-critical-flow` and `/api/v1/fluid-mixture`, [CRYOGENIC_CRITICAL_FLOW.md](CRYOGENIC_CRITICAL_FLOW.md), [FLUID_MIXTURES.md](FLUID_MIXTURES.md)

**Life of a cooled wall.** Thermal strain, bulging, thinning, necking, fatigue and creep of the strip between channel and gas. The cooled wall hands its hottest place over. Form **Regenerative cooling → Wall life**, route `/api/v1/wall-life`,
[WALL_LIFE.md](WALL_LIFE.md)

**Oscillations that only a push starts.** Steady oscillations are followed by the length of their curve, so that the unstable ones between silence and noise are found too. A spray is
followed drop by drop: drops that enter cold answer the pressure about twice as strongly as drops at their wet-bulb temperature. The chamber modes offer this as `response_model="spray"`. Form **Chamber acoustics → Triggering**, route `/api/v1/acoustics/oscillation-branch`, [NONLINEAR_OSCILLATIONS.md](NONLINEAR_OSCILLATIONS.md)

**Hydrogen from a dome.** Why cold hydrogen follows the chamber more strongly, and why that does not yet say when an engine screeches. Form **Injector elements → Gas dome**, route `/api/v1/injection/gas-dome`, [SCREECH.md](SCREECH.md)

**Flames in an uneven mixture.** Hydrogen flamelets with 28 reactions, steady or in time, their extinction, and averages over a fluctuating mixture. Form **Products and efficiency → Fluctuating flame**, route `/api/v1/fluctuating-flame`,
[TURBULENT_COMBUSTION.md](TURBULENT_COMBUSTION.md)

**Faster.** Equilibrium of mixtures with four elements 22 times, vaporising spray 15 times, rocket performance 10 times, saturation curve and states of fluids 8 to 9 times, losses of combustion 7 times, march over a two-dimensional wall, sweep
of the mixture ratio and nozzle with finite reaction rates 5 times, cooling march 4 times. Contours, blowdown, Pogo and chamber modes with absorbers take as long as before. Both versions ran in turn on one machine. The results stay the same
within 1e-11, except where a search had stopped earlier, see below. What was done, and what was tried and left out: [benchmarks](../benchmarks/README.md)

**Blocks from two other packages.** Eight parts come from [Uncertis](https://github.com/ayberkdt/Uncertis) and [YKN](https://github.com/ayberkdt/YKN), packages of the same author under the BSD licence: distributions, kernels and scores for the error
of models, a curve follower with eigenvalues, and linear inequalities whose answers carry a proof. Each is recorded with its file and commit, and a test compares it with the original where that is present
([record](../verification/borrowed_blocks.json)).

**Open data.** Nine new tables hold the measurements of these comparisons. [data/README.md](../data/README.md)

**Changed results.**

| Output | 0.12.0 | Now | Reason |
|---|---|---|---|
| Pressure in the throat of a nozzle in chemical equilibrium | place of the largest mass flux, known to 2e-6 | place where the gas moves at its speed of sound, known to 1e-10 | Results that rest on it move by up to 3e-6 of their value |
| Nozzle of a very fuel-rich mixture whose exit stays above 200 K, such as oxygen and hydrogen at a mixture ratio of 0.6 | refused, because the search left the range of the species data | answered | Newton's method stays near the answer. An exit below 200 K is refused as before |
| `dissociation.exit_recovered_fraction` of `/api/v1/combustion-products` | the ratio of two rounding errors where nothing is dissociated | null there | |
| Largest flow of a flashing liquid, `/api/v1/injection/flashing` | | its pressure drop moves by 4e-7 | The flow has a flat maximum there, and the saturation curve is calculated in another way |
| State of a fluid within 1e-4 of its critical temperature | sometimes refused as not converged | found | The liquid above the critical pressure no longer asks for the vapor pressure |
| `/api/v1/acoustics/limit-cycle` | warnings on the gas dynamics | also `flame_saturation_left_out` | In the seven tests compared the flame ended the growth, not the steepening wave |

## 0.12.0 — engineering preview

This version adds physics where the library was weakest: the heat that reaches the wall, the flame of an injector element and the vehicle around the engine. Every addition was
compared with measurements or with a second program, and the rules were committed before the calculation. **Several comparisons did not meet their criteria.** They are listed first.

**What the measurements say.**

| Model | Compared with | Outcome |
|---|---|---|
| Boundary layer in a nozzle, closure declared before | 27 turbulent tests with heated air | heat load right within 2 % in the median (5 % below to 19 % above). The formula of Bartz gives 36 % too much |
| the same | heat-sink chamber with oxygen and hydrogen, 20 bar | right at the throat, **a third too low in the cylinder** |
| the same and a second closure | water-cooled chamber with oxygen and hydrogen, 41 bar | **criterion not met:** 43 % and 31 % too low in the median |
| Closure that is the default now, chosen after these results | the same two chambers, in front of and at the throat | 24 % below to 38 % above. **Not a blind test**; a third chamber has to confirm it |
| Length of a coaxial flame | three flames of oxygen and hydrogen | two within 8 %, one half too long |
| the same | four flames of oxygen and natural gas | **not confirmed:** three are torn by oscillations and seven to eight times shorter than computed, and the quiet one is longer than the window |
| Answer of this flame to a sound wave | phase of its light at six operating points | **refuted:** of the four phases that can be read one lies within 45 degrees. It is not in the library ([study R-6](../research/r6_coaxial_response/REPORT.md)) |
| Pogo | worked example of NASA | within 2 %, except five printed numbers that contradict the inputs of the report. No flight or test stand |

**Boundary layer along a cooled nozzle.** `solve_nozzle_layer` solves momentum and enthalpy of the layer from the injector to the exit, with constant properties, frozen gas or chemical equilibrium. It gives heat flux, shear, thicknesses
and the loss of specific impulse. A second program in other coordinates finds the same heat flux within 0.7 % in the median. Form **Nozzle → Regenerative cooling → Boundary layer**, route `/api/v1/nozzle-layer`,
[NOZZLE_BOUNDARY_LAYER.md](NOZZLE_BOUNDARY_LAYER.md)

**The cooled wall under this layer.** The cooling calculation takes the heat flux from Bartz's formula, as before, or from the layer, solved together with the wall. A factor shows what an error of the heat flux does. For both models the
library states the range of measured over calculated heat flux. [REGENERATIVE_COOLING.md](REGENERATIVE_COOLING.md#heat-flux-of-the-gas-formula-layer-and-their-error)

**Channels that hold although the heat flux is uncertain.** `optimise` finds the best design whose limits hold in several scenarios at once, and says what each limit costs. It reaches the published optima of four test problems within 2e-6.
`design_cooling_channels` applies it to the channels of a cooled wall. In the example of the guide the channels designed for the calculated heat flux alone reach 1008 K where 900 K are allowed; the certainty costs 1.6 bar.
The slopes come from the equations of the cooling march, which can now be differentiated at every station, so that a design takes seconds.
Form **Channel design**, route `/api/v1/cooling-channels`, [OPTIMISATION.md](OPTIMISATION.md)

**Flame of a coaxial element.** Its length follows from the entrainment of the fuel, with one constant from laboratory flames, and goes on to the chamber modes. With it the first tangential mode of a chamber with 42 elements lies within 2 % of the measurement
without a fit. Form **Combustion → Injector elements → Coaxial flame**, route `/api/v1/injection/coaxial-flame`, [COAXIAL_FLAME.md](COAXIAL_FLAME.md)

**Pogo.** Structure, tanks, lines, pumps with cavitation, accumulators and chamber in one linear system, whose modes are all found and counted. The simple rule of the report is not always on the safe side: at one moment of its example it asks for
2.1 % damping where the modes need 3.0 %. Form **Combustion → Chamber acoustics → Pogo**, route `/api/v1/acoustics/pogo`, [POGO.md](POGO.md)

**Nozzles and walls for other programs.** A nozzle can be written as a STEP solid with smooth surfaces, with or without a wall. The wall is as thick as asked at right angles to the inside, within a thousandth. The kernel of FreeCAD reads ten such
bodies as valid solids, with the volume of the library within <!-- evidence:step-export-largest -->4e-8<!-- /evidence -->. The heat on both sides of a cooled wall comes as a table for a structural model. [EXPORTS.md](EXPORTS.md)

**Paraffin and HTPB** are reactants of the equilibrium solver. Performance agrees with NASA CEA within 3e-5. The published enthalpies of HTPB differ by 1.4 MJ/kg, which moves the impulse by about 1 % to either side near the best mixture; the guide shows how to try both ends.
How fast such a grain burns away is not modelled. [HYBRID_FUELS.md](HYBRID_FUELS.md)

**Digitised measurements as open data.** The values that were typed or read from figures of public reports for the comparisons stand in one form, with units, sources and what is known about their errors. [data/README.md](../data/README.md)

**Changed results.**

| Output | 0.11.0 | Now | Reason |
|---|---|---|---|
| `exit_flow.exit_mach_axis` of `/api/v1/nozzle-contour`, `ContourFlow.exit_mach_axis` | listed in `deprecated_fields` | gone, with that list | The value of the innermost cell does not converge. Use `exit_samples` and `mean_exit_mach` |
| Regenerative cooling | wall temperature found by bisection to 1e-9; a cold coolant asked for the saturation curve again and again | found to 1e-12 with a quarter of the evaluations; a density well above that of the saturated liquid is known to be the liquid | Results move by less than 4e-9 of their value |

## 0.11.0 — engineering preview

This version adds no physical model. It repairs outputs that could mislead and makes every
result say what it is, what it rests on and how large its known errors are.

**Changed results.**

| Output | 0.10.0 | Now | Reason |
|---|---|---|---|
| First tangential mode of the BKD with layered gas, LP1 / LP4 / 77.6 bar | 10798 / 10517 / 10687 Hz | 10861 / 10555 / 10735 Hz | The burned gas started from the propellants in the tank, the unburned fuel from its state at the injector. Both now start from the injector. |
| The same, natural gas, test C / test A | 5155 / 5497 Hz | 5228 / 5552 Hz | the same |
| Decay rate of the first tangential mode at LP1 | 1816 1/s | 1990 1/s | the same, and an error in the balance of two gases that differ in `rho c^2` (below) |
| Growth rates with absorbers in a flow | – | up to 2 % different in the default chamber, up to a third of the damping in random ones | The flow over the slot was taken at its centre only and left out of its near field (below). |
| Exit Mach number of a nozzle contour on the axis | one value | `exit_samples` at 10, 50 and 90 % of the radius and `mean_exit_mach`, each with its grid error | The value of the innermost cell did not converge where an internal shock meets the axis. `exit_mach_axis` stays for one release and is listed in `deprecated_fields`. |
| Nozzle admittance and chamber modes for short waves, `abs(s) L_nozzle/c` above 10 | about 30 steps at every frequency | steps in proportion to the frequency | Between 30 and 100 the error of the admittance had reached 7 %. The first three tangential modes of an ordinary chamber stay below 8 and keep their numbers. |
| Stations of the finite-rate nozzle | wherever the integrator stopped | 41 fixed area ratios | The positions moved by up to 7e-4 between Python versions. |
| Sensitivities of an output that varies by rounding only, such as the end pressure of a tank that every sample empties to its limit | correlations, ranks and a histogram of the last digits | undefined, with the reason, and one bin | Another machine gave other correlations for the same samples. |

The first change moves all five frequencies away from the measured values. It is a correction, not
an improvement of the fit. `propellant_enthalpy="storage"` returns to the old starting point, and requests
with uniform gas use it by default.

**Two errors of the chamber acoustics, found by a second program.** The folder [`verification/euler_modes`](../verification/euler_modes/REPORT.md) solves the complete linearised
Euler equations from the injector face to the throat, with no code of the library. In layered gas one term of the balance at a combustion plane was wrong, and at an absorber slot
the flow over the slot was not averaged. Growth rates were off by up to 17 % and 31 % of the damping, frequencies hardly at all. After the correction both programs find the same number of
modes in 50 random chambers, and the energy budget closes to rounding with absorbers too. What still differs is stated: gas that is more than seven times as dense as the
burned gas, and terms with the squared Mach number.

**Lists of modes that are proven.** `certify_modes` shows in ball arithmetic that a window holds exactly the listed modes, and encloses each one in a disc. The lists of 200 random chambers
and of five firings are proven, most of them in about a second. `certify_interaction_index` proves that no time lag with a smaller interaction index than that of a neutral curve sustains an oscillation
in its range. Both need the optional package `python-flint` (extra `certificates`).
[ACOUSTIC_STABILITY.md](ACOUSTIC_STABILITY.md#proving-the-list)

**A pole that hides a mode is noticed.** The search for modes counts zeros less poles, so a pole that nobody thought of would leave one mode out without a trace.
The same contour also gives the sum of the modes, and it is now compared with the modes found. A list that does not fit is refused (`contour_pole`), unless the pole is closer to the hidden mode than 1 % of
the window. In 4500 functions with known zeros this never refused a right answer. From Python each mode also states its distance from the exact zero (`root_error_s`), which is at the level of rounding.

**One chain for the workbench and Python.** What **Carry on with** hands from one calculator to the next is declared once, in `api/chain.py`. The browser evaluates a copy, and `run_chain` runs an engine
from a thrust to its limit cycle in one call. Units are checked, unknown values are asked for by name, and assumptions that do not fit together are reported. On 51 recorded inputs
the old and the new hand-over fill the same fields. One case is corrected: a passage for kerosene kept the oxygen of the engine before it.
[DESIGN_CHAIN.md](DESIGN_CHAIN.md#the-same-chain-from-python)

**Repeat a result.** `python -m scripts.replay` takes the record of an earlier answer, finds the commit with the same source files, and calculates again. [RESULT_RECORDS.md](RESULT_RECORDS.md#repeating-a-calculation)

**Where a number comes from.** The records of an answer or a workspace can be written as one document in the terms of W3C PROV, which other programs read:
`python -m scripts.replay answer.json --provenance origin.jsonld`. A release holds this document for the examples of all routes. YKN receives every model of the registry as a method
in its own format, with ranges, limits and what was read of the sources. [RESULT_RECORDS.md](RESULT_RECORDS.md#where-a-number-comes-from)

**Tests that say what they prove.** 37 claims about results name the tests that show them. `python -m scripts.knowledge ask MODEL` answers seven questions about a model, among them which evidence contradicts
it, and `affected` lists what to look at when an equation changes. [TRACEABILITY.md](TRACEABILITY.md)

**Five questions with an open outcome.** The folder [`research/`](../research/README.md) holds studies whose question and rule were fixed before the calculation. No feature comes from them.

| Question | Outcome |
|---|---|
| [Does a calibrated stability model carry to another length of the post?](../research/r1_transfer/REPORT.md) | The hypothesis is refuted, by a test that turned out to be nearly blind. The model beats rules without physics. The published firings do not determine the time lag. |
| [Do cold streams and hot gas move together?](../research/r2_common_motion/NOTE.md) | A slip with one time constant is dropped: it needs twice the measured damping. |
| [How should absorbers be tuned?](../research/r3_absorber_tuning/REPORT.md) | The hypothesis is refuted by two engines of a hundred. With cold gas at the injector, tubes 14 % above the first tangential mode are better than tubes at the mode in every engine. |
| [How often do searches miss modes?](../research/r4_mode_searches/REPORT.md) | A contour integral with its default settings misses <!-- evidence:r4-decision -->1429 of 2250 modes, 63.5 % (60.3 to 66.6 %)<!-- /evidence --> of networks that are hard to search. The search of this library misses none. |
| [How fast do printed numbers age?](../research/r5_ageing/REPORT.md) | Pilot: <!-- evidence:r5-hold -->131 of 252 printed numbers<!-- /evidence --> in the documentation of ten packages still come out. |

**One rig, one place.** The code for the water rig of KIT left `heat_transfer` for `rocket_propulsion.examples.kit_water`, and its three calculators are marked as a worked example.
Addresses and answers of the routes are the same bit for bit. Python imports change: `heat_transfer.kit_water_rig`, `kit_water_transient`, `kit_water_replay`, `kit_heater`, `kit_outlet_mixer`,
`kit_pressure_sensor` are now `examples.kit_water.rig`, `transient`, `replay`, `heater`, `outlet_mixer`, `pressure_sensor`; the five modules `tube_*` keep their names. The comparison with this rig is
[closed](../validation/kit_water/REPORT.md).

**Neutral curves end without a refusal.** In 13 of 1156 random cases the search stopped with an
error. A complete search now takes over where the secant method fails.

**Some modes need less than the neutral curve said.** A flame over several planes has several solutions at each frequency, and only one was followed. For 3 of 777 modes of random chambers another
one sustains the same mode with 10 to 50 % less. All three need an interaction index above two, because they are strongly damped or have a pressure node in the flame. The certificates found this. The curve now
looks for the other solutions and takes the one that needs least.

**Error labels.** `growth_rate_error_s` contains the scatter of a flame table and nothing else; the
answer and the workbench say so.

**The same numbers on every machine.** Sums of floating-point numbers use `math.fsum`. The builtin
`sum` adds in another way from Python 3.12 on and changed last digits, and with them the digest of a
hot-fire calibration. All 93 routes now give the same bits on Python 3.11 to 3.14, except one zero
that carries a minus sign on 3.14. Python 3.13 and 3.14 are supported. The pipeline tests Linux, Windows and
macOS every night and compares the answers of all routes. [NUMERICAL_POLICY.md](NUMERICAL_POLICY.md)
defines four classes of equality, and `core.equality` contains them as code. It also says what two machines
with different mathematical libraries share, and how to try another machine without having one: the folder
`scripts/other_machine` moves two of five results of `exp`, `sin` and the others to the neighbouring number.
This showed that the heat-transfer calculators could refuse a contour whose area ratios came from another
library, for a difference in the last digit. They now allow four units in the last place.

**Results that identify themselves.** Every answer now carries a [record](RESULT_RECORDS.md): model and revision, digests of the source
files and data sets, inputs with all defaults that were used, warnings, and for each output what is known about five sources of
error. A misspelt input name gives a warning; until now the model silently used its default. Workspace files (schema version 3) keep the
record of every case, and the workbench can save every solved form in place of four. Files of versions 1 and 2 still open.

**One description for each model.** The 93 routes and the models without a route are described in 106 JSON files: equations with
sources, boundary conditions, ranges with their basis, failure modes and evidence. `meta.version` is now the revision of the model, a whole
number that continues the old one: version 2.0 became 2 and version 1.3, the fourth state of its model, became 4. And `meta.references` holds the keys of [REFERENCES.md](REFERENCES.md). Values outside an enforced range are refused with the
code `outside_declared_range` before the calculation starts. See [MODEL_REGISTRY.md](MODEL_REGISTRY.md).

**A comparison whose rules were fixed first.** The folder [`validation/`](../validation/README.md) holds comparisons with measurements. Each one has a
declaration that is committed before the calculation, and a test finds a declaration, a measured value or a result that was changed afterwards.
The first case are 44 tests of a cooled nozzle with heated air. The film coefficient of the cooling model is too high: the heat load is
19 to 75 % above the measurement in turbulent flow, 36 % in the median, and about twice the measurement at low Reynolds numbers. The cooling model and the
nozzle profile state this with every result. The marched flow gives the wall pressure behind the throat within 7 %; one-dimensional flow is up
to 36 % off. [Report](../validation/jpl_nozzle/REPORT.md)

**Absorbers without a flame.** Two cold experiments follow the same rules. For a ring of 42 tubes on a cylinder the frequencies of 1T and 2T are
right within about 1 %, and the decay that the tubes add is 0.9 to 1.5 times the computed one in the median, up to twice where the mode sits in the
tubes. For a liner of tubes of 0.6 mm the computed resonance lies 13 % below the measured one with the printed depth. One fitted depth explains
all other values, and the reason for the difference is open.
Reports: [ring](../validation/cold_absorber/REPORT.md), [liner](../validation/ct57/REPORT.md)

**Six earlier comparisons under the same rules.** Two combustors that oscillated, two chambers with hydrogen, a heated water tube and the flow of nitrous
oxide are now declared cases with ranges in place of single values. The length of a flame is not known before a firing, so the layered model
predicts the first tangential mode of the combustor BKD from 4 % below to 8 % above the measurement with hydrogen and 0 to 29 % above with natural gas. One firing
that sets the length predicts the others within about 3 %. For the combustor CVRC every choice of the fitted lengths is run: ten of eleven determine the three
parameters, and none gives the growth at both of the shortest posts. No table shows the default of the workbench as a prediction any more.
[All cases](../validation/README.md)

**Faster, with the same numbers.** Species records are computed with 50-digit numbers and an error radius before the exact evaluation is needed; a
million random states gave the same bits. The cooling march starts each density of the coolant from the last one and takes a quarter of the
time; its results move by less than 1e-14 of the density. A search for a density in a real fluid now needs half the time for each step, with the same bits. `solve_cea_rocket_batch` runs many cases with one solver of NASA CEA. The pipeline now counts the function calls
of eighteen calculations and refuses a growth of more than 3 %. [Benchmarks](../benchmarks/README.md)

**One numerical kernel.** Seven separate eliminations are one, in `core.linalg`, with an estimate of the condition number; the answers of all routes kept
their bits. The derivatives of an equilibrium composition now state how well their system was conditioned (`system_condition`). Exact arithmetic and Bessel
functions moved into `core`, no package imports a private name of another one any more, and the packages stand in one order with a single
named exception. Two modules were hidden by functions of the same name and are called `design.propellant_masses` and
`thermochemistry.composition_derivatives` now. The burn command line lives in `api.burn_cli`. [ARCHITECTURE.md](ARCHITECTURE.md)

**A numerical error with every result from a grid.** Two of six kinds of results had one. Now the two-dimensional wall section, the cooling march, the
modes and neutral curves of a long flame, the finite-rate nozzle and the transient wall state it as well, each from a second, coarser
solution. The factors were set with random cases against grids four times finer, and the stated error holds in at least 95 % of 200 cases for each kind. Four
solvers were checked with chosen solutions; thirteen faults of one line were put into them, and every one was found. The smallest interaction index of
a neutral curve is now sought between its points. [NUMERICAL_ERRORS.md](NUMERICAL_ERRORS.md)

**Honest intervals for a new engine.** The interval of the hot-fire calibration was meant to hold 95 % of new engines and held 72 to 95 % of them, fewest for few engines.
It is now averaged over all variances that the measurements allow, and holds 94.5 to 99.8 % of the new engines of invented campaigns, also where the measurements are more uncertain than the engines
differ. After three engines it is two to four times as wide as with known variances. Two engines give a reason in place of an interval. The factor that the ensemble layer receives, and the one for the
discrepancy of a model (93.4 to 98.5 % of new cases), have the same distribution (`truncated-student-t`). [HOT_FIRE_CALIBRATION.md](HOT_FIRE_CALIBRATION.md)

**Errors that a whole flame table shares.** A wrong gain, phase or delay of the instrument shifts all rows. State its standard uncertainty, and every growth rate carries
its share. With invented tables of known error 63 to 72 % of the true growth rates lie within one and 94 to 96 % within two standard errors; without the statement it was
19 to 39 % and 36 to 62 %. [ACOUSTIC_STABILITY.md](ACOUSTIC_STABILITY.md)

**A second set of species data.** `thermodynamic_data = "nasa-tm-4513"` repeats any calculation with burned gas with the coefficients that NASA published in 1993. The flame
temperature rises by 2 to 6 K, the vacuum impulse changes by up to 0.05 %. [UNCERTAINTY_OF_RESULTS.md](UNCERTAINTY_OF_RESULTS.md) shows for the six main results what is known
about numerical, parameter, measurement, data and model error, and how dependent inputs are handled with the package Uncertis.

**What an input does.** `derivatives=true` returns the change of a chamber mode, of the smallest interaction index or of the main results of a cooling calculation per unit of
each numerical input. The derivatives come from the equations at the solution, so nothing is searched again: with ten to thirteen inputs a request takes two to three times as long
in place of twenty times. They agree with differences of complete solutions within 1e-6 (modes) and 1.5e-6 (cooling). The answer names a second mode that lies close, and an input at whose
value the mode jumps. The workbench shows them as a table of what 1 % more of each input does.

**What an input does to the chamber gas.** `cea_chamber_derivatives` gives temperature and molecular mass of the chamber with their derivatives with respect to mixture ratio, pressure and
enthalpy of the propellants, from one solution of NASA CEA. Differences of the local solver, another program, agree within 1e-5. [TRANSPORT_AND_DERIVATIVES.md](TRANSPORT_AND_DERIVATIVES.md#derivatives-of-the-chamber-gas)

**Releases that can be repeated.** `python -m scripts.release` checks a version, builds it with an archive of its evidence, and lets anyone compare the
answers of all routes with the archived ones. `CITATION.cff` states how to cite a version, and [CONTRIBUTING.md](../CONTRIBUTING.md) what a change needs.

**Tests with inputs that nobody chose.** Three kinds of tests are new. Hypothesis draws inputs for statements that hold for every input, such as conservation and round trips, and
reduces a failing one to its simplest form. Pairs of similar problems must have similar answers in every number: 35 relations over 32 calculators hold within 1e-9. And two inputs at a time take extreme
values; eight of about 31,000 such requests had ended in a bare error or an infinite number and are now refused by name. The nightly run draws new inputs, and a weekly run repeats the
random comparisons with new cases. [ADVERSARIAL_TESTING.md](ADVERSARIAL_TESTING.md)

**Faults in the code for sound and cooling.** Small faults were put into the code to see whether the tests notice them. Many went unnoticed at first, most of them in the correlations of convection, where the
examples of a textbook test one point of a formula. Every gap has a test now, and every correlation is held against a second transcription. No correlation was wrong.
[ADVERSARIAL_TESTING.md](ADVERSARIAL_TESTING.md#faults-in-the-code-for-sound-and-for-cooling) The same was then done with everything that changed in this release, and the pipeline does
it every night with what is new. [ADVERSARIAL_TESTING.md](ADVERSARIAL_TESTING.md#faults-in-what-changed)

**The error of a flame table, tested with measured flames.** Five tables that other projects published were cut into halves that share no point, with rules that were fixed first. The chamber modes of
two halves agree within the errors that the library states for them. [ACOUSTIC_STABILITY.md](ACOUSTIC_STABILITY.md)

**NASA CEA for a sweep of the mixture ratio.** The calculator offers it as a second solver, with a flow of finite speed in the chamber and a shifting or frozen expansion. Five points take
milliseconds instead of up to four seconds.

**Two models, one quantity.** `compare_answers` puts the values of several models side by side with their stated errors, ranges, evidence and assumptions. If they differ by more than those errors, it reports the
spread as an error of the models. It names no winner. [MODEL_REGISTRY.md](MODEL_REGISTRY.md)

**The finite-rate nozzle solved twice.** The same flow with other unknowns, the rates and the equilibrium of Cantera and another integrator gives the same vacuum impulse within 1e-7 and the same traces of
radicals within 1.2e-5. [FINITE_RATE_KINETICS.md](FINITE_RATE_KINETICS.md)

**The lifting line and a figure that disagrees.** A second solution of Prandtl's equation gives the induced drag of this library within 1e-4. The curves in Anderson's textbook lie 22 to 47 % higher; all of them come out with a
section slope of 5.0 per rad in place of 2 pi. [AERODYNAMICS_SUBSONIC.md](AERODYNAMICS_SUBSONIC.md)

**Pressure on the wall of a contour.** The marched flow behind the throat now also gives the wall pressure with its grid error, in the
answer of the contour route, in the chart of the workbench and through `contour_wall_pressure`. See
[NOZZLE_CONTOUR_FLOW.md](NOZZLE_CONTOUR_FLOW.md#pressure-on-the-wall).

**Repaired on the way.** The area of a tank dome flatter than 1e-8 of its radius ended in a raw math error. On Python 3.14 a workspace
file with thousands of nested levels did as well. Without SciPy, three calculators called the request wrong (HTTP 400); they now
name the missing package (HTTP 501), as all others do. The search for the temperature of the largest heat capacity refused pressures up to 3 %
above the critical one and now answers there. The function `bessel_jn` was wrong for orders above 28 at small arguments; no calculator uses it there.

**Evidence that is checked.** `scripts/evidence.py` writes the numbers about evidence in `README.md` and the
guides from the files in `verification/`, and a test fails when one of them is out of date. The state of every
capability stands in [CAPABILITIES.md](CAPABILITIES.md) in place of three tables that disagreed in places. The
reference catalogue was run again (542 rows; the run of 2026-11-28 is kept), and all forms of the workbench were
solved in a browser by `scripts/verify_web_forms.mjs`. The assurance page and the development plan are in English.

## 0.10.0 — engineering preview

**Transverse modes were too fast and looked too stable.** The chamber acoustics filled the
whole chamber with hot gas. Cold hydrogen or methane that has not burned yet lies near the
injector, and a transverse mode collects there. `gas_profile="layered"` computes the gas along
the chamber from the progress of combustion; `"table"` takes it from a flow simulation. For the
LOX/H₂ firings of the DLR combustor BKD the first tangential mode is now 0 to 3 % off instead of
13 to 16 %, for LOX with natural gas 10 % instead of 84 to 87 %. The interaction index that
sustains it falls to about four fifths. The workbench uses layered gas by default. The HTTP route
keeps `uniform` as its default, so earlier requests give the same numbers, and warns when a
propellant enters as a gas.

**Compared with combustors that were fired.** `scripts/firing_comparison.py` compares 19 measured
quantities of the BKD and of the variable-length combustor CVRC of Purdue University with the
model, misses included: the ratios of the higher tangential modes come out 3 to 5 % low, and one
of three predicted growth rates is half the measured one. See
[ACOUSTIC_STABILITY.md](ACOUSTIC_STABILITY.md#combustors-that-were-fired).

**Combustion responses.** New are the response of evaporating drops, a flame transfer function
from a table of gain and phase, posts of gas with their mean flow and entropy wave, and the
damping of gas that burns at a fixed flame temperature. The scatter of a table gives every growth
rate a standard error, so that a mode whose sign the table leaves open is named.

**The efficiency of a nozzle contour comes from its flow.** Every contour took its divergence
efficiency from the cone formula. That ranked an 80 % bell below the cone it replaces (97.3 %; the
axisymmetric flow gives 99.2 %) and gave the planar characteristic contour 100 % (99.3 %, with an
internal shock). `geometry.contour_flow` computes the flow through any contour, and
`optimize_bell_angles` finds the wall angles with the most thrust. The thrust calculation does not
use these efficiencies and is unchanged. See [NOZZLE_CONTOUR_FLOW.md](NOZZLE_CONTOUR_FLOW.md).

**One engine from a thrust to a stability verdict.** The view **Thrust chamber** sizes flows, throat
and chamber. **Carry on with** hands its results to the injector elements, the chamber acoustics,
the nozzle contour and the feed-coupled stability; linked fields follow their source until they are
edited. New routes: `/api/v1/design/thrust-chamber` and `/api/v1/injection/gas-post`. New examples:
`thrust_to_stability.py` and `flame_table_to_modes.py`.

**Two defects of the chamber acoustics are fixed.** In a long chamber with absorbers (from about eight
radii for 1T, five for 2T) the higher modes were computed with a rigid end in place of the nozzle, which
changed their growth rates by about a factor of two; frequencies moved by less than 1 %. Without
absorbers the growth rates were right, but the energy budget of injector resonances with a pattern that
does not propagate (`-inj`) could be wrong by rounding errors that grow along the chamber.

**Faster.** The first equilibrium of NTO/MMH in a session took 50 s and now takes 2 s, with the same bits
in the result. Chambers with injector elements and absorbers are solved three to five times faster.

**Changed results.** `estimated_divergence_efficiency` of `/api/v1/nozzle-contour` and the contour
comparison are those of the flow solution. The same mode of a chamber differs between the workbench
of 0.9 and this one because the workbench now starts with layered gas.

Two packages are new. `rocket_propulsion.injection` describes injector elements:
attached, cavitating and flipped orifices, liquids that boil in the hole, swirl
injectors with their dynamic response, impinging jets, sprays and the acoustics of
the passages behind the injector face. `rocket_propulsion.acoustics` computes the
growth rates of the chamber modes with the nozzle admittance, the mean flow,
combustion spread over the chamber, a sensitive time lag or injection coupling, and
Helmholtz or quarter-wave absorbers. The modes are counted before they are located,
and an energy budget says where each growth rate comes from. Nine HTTP routes, the
views **Injector elements** and **Chamber acoustics**, and
`examples/injector_to_stability.py` use them. See
[INJECTOR_ELEMENTS.md](INJECTOR_ELEMENTS.md) and
[ACOUSTIC_STABILITY.md](ACOUSTIC_STABILITY.md) for the derivations, the comparisons
with published measurements and the limits.

`transverse_eigenvalue` returned false, much smaller values for azimuthal orders of
ten and above, for example 0.175 instead of 11.77 for order 10. Below the first
root `J_nu'` of a high order is smaller than its rounding error, and the changes of
sign were taken for roots. The scan now starts at `nu`, below which there is no root.
Lower orders are unchanged.

The type check runs again with the `cea` package installed; its stub file has a
syntax that mypy rejects and is now skipped.

The area-inverse first stage uses a cached 256-point logarithm table with a
short series and reuses one full evaluation for nearby boundary points. Results
are unchanged bit for bit; an area inverse drops from about 530 us to 160 us
and an off-design nozzle call from 74 ms to 30 ms. See
[SONIC_FIRST_STAGE_REVIEW.md](SONIC_FIRST_STAGE_REVIEW.md).

Normal-shock relations first evaluate their unchanged expressions at 28 digits
and keep an output only when its bounded interval rounds to one binary64
value; otherwise the 80-digit stage runs as before. Results are unchanged bit
for bit and a typical call is about 3.5 times faster. See
[SONIC_FIRST_STAGE_REVIEW.md](SONIC_FIRST_STAGE_REVIEW.md).

Prandtl-Meyer angles and area and Prandtl-Meyer inverses first try a bounded
lower-precision stage that proves the same binary64 result, and fall back to
the unchanged complete Decimal stage otherwise. MOC meshes reuse repeated
inversions within one build. Outputs are unchanged bit for bit; a 20-line MOC
nozzle drops from 5.42 s to 0.16 s and Rao and bell contours from about 0.7 s
to 0.1 s. See [SONIC_FIRST_STAGE_REVIEW.md](SONIC_FIRST_STAGE_REVIEW.md).

Variable cooling-channel profiles now capture single-pass columns once,
normalize physical values and own channel counts and helix inputs. Direct
queries refuse malformed coordinates; interpolation preserves finite geometry
through unrepresentable spans or tiny barycentric weights. Caller-side mutation
cannot change a constructed profile's coupled cooling result. See
[REGEN_ADMISSION_REVIEW.md](REGEN_ADMISSION_REVIEW.md).

NASA9 species properties are now formed from exact rational terms of the
binary inputs, with a bounded Decimal enclosure of every logarithm, and each
exported field is rounded once. A positive cv is decided before display
rounding, and intermediate overflow can cancel before export. Both packaged
catalogues are read under the strict JSON rules and their model metadata,
including the 2002 fit's defining R, is checked. Raw polynomial primitives
still evaluate outside their interval for reference checks; species states
still refuse it. Frozen mixtures retain their raw fractions and basis,
normalize them exactly once, combine aliases exactly, enclose mixing and
pressure logarithms after coprime log-basis reduction, and return result
records that own and replay their mixture. API state output omits the nested
mixture. Iterative solvers keep a separate binary64 path that
reproduces the previous floating results bit-for-bit, so equilibrium and
rocket-performance outputs and run times are unchanged. Independent 180-digit oracles and 150 frozen Cantera 3.2.0 states
check the retained ideal-gas model; this is not physical validation. See
[NASA9_CATALOGUE_REVIEW.md](NASA9_CATALOGUE_REVIEW.md) and
[MIXTURE_FORWARD_REVIEW.md](MIXTURE_FORWARD_REVIEW.md).

Direct blowdown mass/cutoff and pressure-map queries now normalize their real
arguments. Volume exports use checked complete rational expressions, while
pressure evaluation retains relative growth and can remain finite when its
intermediate volume is unrepresentable. Small volume changes are preserved
before large polytropic exponents. Independent high-precision oracles and
real final-range refusals cover these paths.

Pressure-fed tank, correlation and table records normalize physical scalars
and capture the sample sequence, preventing caller-owned numeric arithmetic
or list mutation from changing an already constructed model. Fixed cooling
channels and coolant inputs also own their scalars and require a boolean
library flow direction. Regenerative route controls are rejected before gas
chemistry when their geometry, fluid range or options are already invalid;
the real fuel-flow default and solver physics remain unchanged. See
[REGEN_ADMISSION_REVIEW.md](REGEN_ADMISSION_REVIEW.md) and
[PRESSURE_RANGE_NUMERICS_REVIEW.md](PRESSURE_RANGE_NUMERICS_REVIEW.md).

Exact-integer uncertainty controls now check a 4300-decimal-digit resource
budget, or a lower configured host limit, before expanding exponent text.
Oversized values return a named `integer_budget_exceeded` input error.
Existing large seeds such as `1e309` retain exact precision within the budget.
See [API_INTEGER_RESOURCE_REVIEW.md](API_INTEGER_RESOURCE_REVIEW.md).

Pressure-fed calculations preserve finite scaled powers and stream flows even
when an intermediate power or scale is outside binary64. The polytropic inverse
handles unreachable cutoffs before exponentiation and resolves small expelled
volumes. Feed ideal-gas pressures and Jacobians avoid intermediate product and
ullage-square overflow. Genuinely unrepresentable positive outputs raise domain
errors; an explicit zero maximum pressure no longer selects a default. These
are numerical repairs, not a larger hardware validity domain. See
[PRESSURE_RANGE_NUMERICS_REVIEW.md](PRESSURE_RANGE_NUMERICS_REVIEW.md).

Repeated built-in pressure-law operating points are reused within a simulation
through a bounded cache. Custom providers and subclasses retain their previous
evaluation behavior. Analytic time/pressure/impulse histories check reuse across
different rated points and pressure exponents.

The API dispatcher now refuses malformed declared top-level numeric fields
before executing a model, including controls unused by the selected branch.
Errors name the offending field; this can change validation ordering. Numeric
form strings and exact large integer uncertainty seeds retain their precision
within the documented integer resource budget. Refusal tests now fail on injected finite success or an unrelated
field error. Scalar-helper inventory guards supplement direct getter discovery;
nested documents and complete semantic-branch coverage remain separate work.
See [API_NUMERIC_ADMISSION_REVIEW.md](API_NUMERIC_ADMISSION_REVIEW.md).

NASA thermochemistry now retains its source model's gas constant throughout
polynomials, ideal-mixture/EOS identities, equilibrium derivatives, reaction
transport, CEA input decks and kinetic detailed balance/concentrations. The
general SI constant and Arrhenius activation-energy convention retain their
SI values. Two atomic-hydrogen coefficients are corrected from the original
printed table and pinned CEA records. Real-fluid fit constants are registered
under their own sources with their existing values. Numerical results from
older thermochemical runs need their basis recorded when comparing revisions.
See [NASA_THERMOCHEMICAL_BASIS_REVIEW.md](NASA_THERMOCHEMICAL_BASIS_REVIEW.md).

Thermodynamic records now own their coefficient, formula, interval and
component inputs and reject malformed/nonfinite or inconsistent values at
construction. Gas, assigned-enthalpy and extended condensed catalogues
expose independent dictionary snapshots backed by private immutable cached
tables. Lookup identity is case-insensitive while NASA's printed phase and
isomer names are retained. Mixture aliases coalesce before mixing entropy;
accepted composition roundoff is normalized and conflicting mass/mole
fractions are refused. Pressure entropy uses a stable logarithmic ratio.
See [THERMODYNAMIC_RECORD_REVIEW.md](THERMODYNAMIC_RECORD_REVIEW.md) for
contracts, independent checks and the remaining data/fit/inverse scope.

Repair two numerical defects found on `bd449cb`: imposed radiation/axial
surface heat is now eliminated through the 2-D wall's half-cell resistance,
and Nyquist winding starts at zero with interval slope bounds and a global
tail envelope. Unresolved contours raise errors rather than a stability
verdict; custom admittance callbacks now require explicit
`AdmittanceBounds`. New regressions use explicit surface unknowns,
local Fourier/Robin balances, Lambert W roots, analytic delay crossings
and finite-tank polynomial roots. Wall solves also refuse malformed scalars,
unrepresentable temperatures and excessive banded-grid work/storage.
The optional CEA 3.3.4 boundary is excluded from following malformed vendor
stubs while the project's adapter remains type checked. Scope and remaining
issues: [NYQUIST_AND_WALL_BOUNDARY_REVIEW.md](NYQUIST_AND_WALL_BOUNDARY_REVIEW.md).

The 2-D channel wall gains a closeout layer bonded to the lands (cooled
underside, adiabatic or convective outer face), and the march can couple
its stations through axial wall conduction, solved implicitly from each
station's linearised response (a plain fixed-point iteration diverged).
Both are verified against independent recomputations and mutation-checked;
the regen route exposes `closeout_thickness_m` and `axial_conduction`.

Closed the remaining simplifications named in the previous entry. The
regenerative solver gains an optional two-dimensional wall cross-section at
every station (`wall_model="2d"`, peak hot-wall temperature above the
channel centre, verified against an independent sparse solve), channel-count
changes along the chamber with GFSSP sudden-area-change losses, and a
corrected momentum term: Euler's `ρ v dv = −dp` replaces `Δ(G²/ρ)`, which is
only right for a constant channel area and mis-counted the reversible
pressure change of channels narrowed at the throat. The blowdown uncertainty
route returns Spearman, PRCC and SRRC per metric; PRCC is reported as
undefined (with a warning) when the other inputs already fix the output
ranks, instead of returning round-off.

Raised three simplified parts to engineering models. The regenerative-cooling
solver accepts channels that vary along the chamber (`ChannelProfile`) and
helical channels, and its coolant pressure drop now carries the RTE momentum
term next to friction (Wadel, NASA/TM-1998-206313, eqs. (14)-(16)); for the
methane example the momentum term is half of the 2.86 MPa drop, and the
earlier 3 mm default channel was found to choke, so the default depth is now
5 mm. Stations report coolant velocity and Mach number, with a warning above
Mach 0.5. A new `studies.global_sensitivity` module adds rank-based measures
(Spearman, PRCC, SRRC, rank R²; Helton and Davis, SAND2001-0417) and Sobol
first-order and total indices with bootstrap intervals (Saltelli et al. 2010),
returned by the Δv uncertainty route; the persisted burn-uncertainty documents
keep their Pearson records. Rocket performance finds the throat with a bounded
Brent search and warm-starts each isentrope, cutting equilibrium solves per
call from 481 to 268 with c* and Isp unchanged to 3e-9; a non-finite mass
flux now fails closed instead of returning a point.

Hardened the existing systems against independent oracles and hostile input.
Eight new oracle suites check compressible flow, conduction, real-fluid
equations of state, Gibbs equilibrium, finite-rate kinetics, radiation,
rocket performance and incompressible aerodynamics against SciPy/mpmath
solutions, Monte Carlo ray tracing, KKT certificates and conservation laws
written in the test files; an AST-driven fuzzer sends type garbage and
extreme values to every field of every HTTP route. Defects they found and
fixed: the vortex-panel influence integrals used an unsigned distance, so
cambered sections were wrong (NACA 4412 zero-lift cl 1.44 instead of 0.517);
isentropic inverses are now closed-form or bracketed Newton (0.017 ms instead
of 2.6 ms, to a few ulp); ideal-gas equilibrium refuses pressures above 1 GPa
instead of hanging; 41 overflow, division and time-out failures under extreme
inputs now fail closed with named codes (`numeric_range`,
`sample_budget_exceeded`); the propagator kept thrust exact when no nozzle
exit area is set; a bare 101 325 Pa literal now uses the registered
constant; the SP-8120 docstring link pointed at SP-8041. Nozzle separation
gained Schmucker's Mach-number criterion (NASA TM-77396), which locates the
incipient separation point next to the Summerfield screen. `mypy` now runs in
CI with `check_untyped_defs` and `warn_unused_ignores`.

Added heat-transfer and combustion depth. A new `heat_transfer` package covers
conduction (multilayer k(T) walls, fins, analytic and energy-audited
finite-volume transients), convection (pipe, entry, external, natural,
boiling and condensation correlations, Taylor and Hess–Kunz hydrogen,
Hatch–Papell film cooling) and radiation (Planck, view factors, gray
enclosures, radiation-cooled extensions, H₂O–CO₂–soot WSGG), each checked
against the worked examples of Lienhard's *A Heat Transfer Textbook* v6.00. A
coupled regenerative-cooling solver marches the Bartz gas side, wall
conduction with fin lands and the real-fluid coolant (new NIST-verified
viscosity and conductivity for H₂, O₂, N₂, CH₄ and He) with an energy residual
below 1e-9 of the load. Thermochemistry gained a finite-area combustor,
product composition with radicals and dissociation energy, combustion
efficiency models and the TP-1999-208522 Isp loss chain (all against NASA CEA
3.3.4), condensed-phase equilibrium (graphite, water, alumina) and finite-rate
H₂–O₂ nozzle kinetics with a RODAS integrator. The Stefan–Boltzmann, Planck,
Boltzmann and light-speed constants are registered. Six HTTP routes and three
browser views expose the new models; `tests/test_cross_validation.py` checks
that independent models agree where their physics overlap. The README was
rewritten around a capability map and the verification evidence.

Added a literature-verified thermodynamics and aerodynamics layer. Real-fluid
reference equations of state for hydrogen, oxygen, nitrogen, methane and
helium match NIST WebBook within 11 ppm; NASA CEA transport properties and
equilibrium derivatives reproduce CEA 3.3.4. New compressible modules cover
thermally perfect gas flow, Taylor–Maccoll cones (NASA SP-3004), shock-expansion
and Busemann airfoils, compressibility corrections and Newtonian hypersonics. A
new `aerodynamics` package adds potential flow, NACA sections, thin airfoil,
lifting panels and lifting line, boundary layers (Blasius, reference
temperature, Van Driest II), Couette flow, Tauber/Sutton–Graves heating,
Allen–Eggers and point-mass entry, and launch-vehicle methods (Barrowman,
Allen–Perkins crossflow, NACA TR 1307 interference, SP-8035 loads, an
SLS-style aerodynamic database). Seven HTTP routes and six browser modules
expose them. Source misprints found while verifying (Anderson, Barrowman,
SP-8035) are recorded beside the tests. `TRL_ASSESSMENT.md` states what TRL 5
still needs from hardware.

Closed the Phase 2 NASA CEA release gate. Nine points (LOX/LH2, LOX/CH4,
LOX/RP-1 × three O/F, 6.895 MPa, area ratio 40) were produced by NASA CEA
3.3.4 and recorded with its version and database hash; the new
infinite-area-combustor solver (`thermochemistry.rocket_performance`) matches
them within 2e-5 against a declared 1 % tolerance, reproduces RP-1311 example 8
at its published station, and agrees at 0.5 and 25 MPa for every pair. The
local equilibrium solver gained 26 gas species and six condensed reactants
from NASA CEA `thermo.inp` (pinned commit, `scripts/sync_nasa_thermo.py`), a
warm-started Newton that no longer falls back to a zero-trace composition for
carbon systems, and NTO/MMH and local LOX/RP-1 pairs; liquid reactants now
enter at their storage-state enthalpy, which changes local sweep values
relative to 0.9.0's 298 K gas reactants. NASA's `cea` package is an optional
provider (`pip install ".[cea]"`). Off-design nozzle regimes can now be driven
by a perfect gas calibrated to the equilibrium design point. The propellant
catalogue links each family to its computable pair or states why it cannot be
computed, with page-cited NASA values. Added cited coolant and wall-material
catalogues, wall conduction with a material-limit check, centrifugal pump
affinity, suction and map relations, HTTP routes and browser modules for the
transient core (feed, blowdown, electric, pulse mode, uncertainty, scenarios,
calibration, timeline, SASS), distributed water hammer, regulator hysteresis,
layered ullage stratification, hot-fire calibration fields over the
operating-condition surface, a native Sidera wrapper for the propagation
bridge, and a clean-environment package smoke test
(`scripts/package_smoke_test.py`). See `VALIDATION_REPORT.md`.

Added transpiration cooling (`heat_transfer.transpiration`: Mickley film
theory, the wall energy balance with efficiency and radiation,
Eckert–Livingood and Rannie relations, the two-temperature porous wall), the
first hot-fire comparison (Bartz against NASA TN D-6396: 7–30 % high in the
chamber, 13–61 % at the throat), the Priem–Heidmann vaporization length
(`thermochemistry.vaporization`) and NASA SP-194 combustion-instability
relations (`thermochemistry.combustion_instability`). `hot_gas_from_reactants`
builds the chamber gas for any reactant mixture. Also added ethanol and MMH
flow-boiling burnout correlations, feed-coupled chugging with SP-194 feed
admittances and a Nyquist count, a total heat-load comparison with the NASA
TN D-3532 firings, and the `/api/v1/transpiration-cooling`,
`/api/v1/combustion-stability` and `/api/v1/propellant-vaporization` routes
with workbench panes.

Repaired relative-time boundary ownership, early bridge cutoff, shifted-time
rounding and native event merging. Exact origins/endpoints and zero implicit
snap windows preserve arbitrarily short representable relative profiles.
Epoch events are rounded once from complete sums; actual collisions fail
explicitly while distinct one-ULP events remain valid. Added 26 independent
adversarial methods and 16 selected faults, including time-translation invariance
and a shared epoch saltation path. Artifact/bridge/timeline documents
require a new hashed time policy; regenerate older documents. Full raw-document
and native reserve/consumption arithmetic reviews remain separate.
See `TABULATED_TIME_CONTRACT_REVIEW.md`.

Repaired free-space Δv/centroid erasure and tabulated integral/moment range loss.
Exact ledgers and mass partitions precede normalized quadrature; independent
directed Bernstein enclosures include final output rounding, with exact identity
and boundary-refinement paths. Added centroid/exhaust numerical bound metadata,
38 adversarial methods and 21 selected faults. Tabulated artifacts and bridge
documents require new hashed numerical-policy fields; regenerate older documents
from their source samples. See `FREE_SPACE_TABULATED_NUMERICS_REVIEW.md`.

Burn v1/v2 records now normalize valid physical scalars and recognized enums,
snapshot nested collections and reject malformed flags, counts, inventories
and UTF-8 identities. Artifact readers reject unknown/duplicate fields and
type-changing coercions; writers also verify solver reproduction. Range-safe
closure/budget comparisons preserve the existing declared thresholds. Added
25 record/artifact methods, two explicit AST inventory methods and 15 selected
faults. See `BURN_RECORD_CONTRACT_REVIEW.md` for compatibility and scope.

Direct constant-flow inventory helpers now reject missing/ambiguous tank
coverage, malformed time inputs and actual reserve crossings. Exact grouped
stream ledgers preserve small paths before decisions; the duration helper
returns the greatest safe binary64 horizon with an unrounded binding decision.
Added 16 adversarial methods and eight selected faults. See
`DIRECT_INVENTORY_HELPERS_REVIEW.md` for sentinel and output-range semantics.

## Unreleased — motor/feed assurance review

- Applied a byte-bound native Lunaris impulse correction: norm and mass-law
  factors stay in Decimal96 through final export, recoverable exponential range
  loss is preserved, and true norm/mass/velocity output range errors fail clearly.
  Added 15 native adversarial methods, six native fault injections and a stale
  dependency-evidence attack. Candidate/live application status and scope are in
  `NATIVE_LUNARIS_IMPULSE_REVIEW.md` and its patch manifest.

- Repaired raw-norm overflow/underflow in Sidera constant/ensemble directions and
  Lunaris impulse projections. Shared checked final-vector arithmetic retains
  signed components and recoverable small delta-v components. Ensemble reopening
  validates and preserves serialized coordinates instead of normalizing them
  again; its hashed numerical-policy field changes the handoff identity. Added
  14 adversarial methods and five selected faults, including pinned native
  constant-burn/impulse boundary checks. See `ADAPTER_DIRECTION_NUMERICS_REVIEW.md`.

- Repaired L1 positive-target zero-output success, dimensional slope clipping,
  near-boundary cutoff overrides and erased consumption. Exact command integrals
  and exposure decisions precede Decimal1100 nonlinear roots and checked exports.
  Impulse closure includes rounded output-time error; exact constant export now
  requires genuinely equal command values. Added 25 adversarial methods and nine
  selected faults. See `PROFILE_BURN_NUMERICS_REVIEW.md` for scope and limits.

- Repaired L0 small-delta-v inversion/forward errors, target-tolerance cutoff
  overrides and erased tank consumption. Rational ledgers and Decimal1100
  transcendentals precede checked exports; zero inventory is a finite cutoff.
  Added 16 adversarial methods and six selected faults with independent series
  references. Method/result identities change; the L1 profile path remains a
  separate review. See `CONSTANT_BURN_NUMERICS_REVIEW.md`.

- Repaired bridge/electric inventory residual cancellation and rounded-residual
  false closure decisions across all three models. Shared exact ledgers retain
  a JSON-portable residual ratio; public records validate finite fields and
  relative consistency. Added 13 adversarial methods and five selected faults;
  two existing inventory faults now target the shared helper. Model policies
  and identities change. See `INVENTORY_CLOSURE_NUMERICS_REVIEW.md`.

- Repaired width/fraction range loss, erased corner contributions and
  non-finite/cancelled gradients in both multilinear surface classes. Shared
  rational weights and per-channel ledgers precede checked output conversion.
  Added 14 adversarial methods and six selected faults, with downstream bridge
  conservation checks; changed surface identities bind numerical policies.
  See `MULTILINEAR_NUMERICS_REVIEW.md`.

- Repaired small-secant flattening, intermediate range loss and cancellation
  in the shared PCHIP kernel, throttle curves and cubic tensor performance
  surfaces. Rational nodal/mixed derivatives and polynomial sums precede
  checked field exports. Added 19 adversarial methods and seven selected faults;
  numerical policy fields bind changed identities. See `PCHIP_NUMERICS_REVIEW.md`.
  Exact power coefficients are compiled once for repeated curve queries;
  pulse searches skip unused derivatives and retain final PulseBit slopes.

- Repaired throttle flow/tank ledgers, command/driver derivatives, subnormal
  Isp errors and inventory residual cancellation. Accepted stream fractions
  normalize by their exact binary sum; final outputs fail explicitly when
  genuinely unrepresentable. Added 14 methods and seven curated faults.
  Bridge/throttle/electric readers now verify known numerical policy fields;
  see `THROTTLE_FLOW_NUMERICS_REVIEW.md` for verification limits.

- Repaired scale-dependent direction normalization in the bridge, throttleable
  and electric models. Scaled norm estimation and checked rational projections
  preserve representable force and signed direction tangents; near-axis
  diagonal cancellation no longer erases sensitivity. Added nine adversarial
  methods and five curated faults; the integrated transverse-speed oracle now
  uses a cross product with its original tolerance. See `DIRECTION_NUMERICS_REVIEW.md`.

- Repaired upstream bridge flow/tangent erasure, order-dependent grouped
  cancellation and recoverable intermediate overflow. Mass profiles, stream
  scaling and tank/total ledgers now remain exact through grouping and export
  once with explicit range failures. Added seven public-bridge oracle methods
  and five curated faults; force/direction arithmetic has a separate scoped review.

- Repaired lost/undefined mixture-ratio pressure derivatives at small common
  flow scales and cancellation in correlated tangents. Exact arithmetic on
  supplied binary values precedes one finite output conversion. Composed
  sensitivity records now reject non-finite/malformed values and copy mutable
  vectors. Added analytical scaled-map and independent Decimal path oracles
  with four curated fault injections; physical uncertainty remains unassessed.
- Overall software-check status now requires the complete declared mutation
  registries as well as pytest success. Survivors, invalid experiments and
  inconsistent/omitted outcomes cannot produce a successful overall report;
  the pytest result remains separately visible. Archived the prior green run
  with repository input bytes and JUnit/log evidence before this review.
- Test-collection timeouts/errors now retain partial output and replace old
  successful manifests with current failing state. Collection/module deadlines
  remain 30/120 seconds with four workers; startup latency variability and
  startup latency variability remains open. The later bridge-flow review
  addresses the previously observed component-gradient loss.

- Repaired signed tank/line conservation through zero-flow event-location
  trials in single and bipropellant couplings. Negative trial results are
  explicitly marked; physical propagation must stop at zero. The vehicle
  closure now uses the actual returned tank derivatives. Added independent
  mass/energy ledgers, an integrated cutoff-root check and three targeted faults.
- Hardened bipropellant configuration, state and event boundaries. Boolean
  physical limits and malformed records now fail with typed domain errors;
  known string event kinds retain the correct minimum/maximum semantics and
  unknown kinds are rejected. Added four hostile methods and two targeted faults.
- Reduced redundant pulse width-search interpolation with mass-only sampling,
  a bounded per-model mass inverse cache and per-call pulse reuse. The random
  enumeration workload, tolerances and regression deadline are retained.

- Reproduced a native diagnostic crash in a propulsion-free control process;
  replaced the C watchdog snapshot with a GIL-held Python callback while
  retaining fatal handlers, test cases and the 120-second process deadline.
- Incomplete/crashed evidence can no longer leave an earlier green summary;
  current incomplete/failed reports exit nonzero and module exit codes are recorded.

- Repaired inward-rounded residual bounds in measurement/model comparisons.
  Exact intervals now publish outward endpoints and a conservative numerical
  review guard. Independent corner checks exercise 256 fixed-seed cases plus
  extreme output limits; numerical agreement still makes no physical/TRL claim.

- Repaired spurious ordering of equal affine decision scores and lost summed
  contributions using exact weighted arithmetic. Positive scenario scaling
  can no longer silently erase a mission allocation. Ranking robustness under
  physical input/model uncertainty remains explicitly unassessed.

- Repaired the HTTP capability timeout at its cause: optional Sidera imports
  now run once in a background inspection. API metadata v1.1 exposes checking
  with unknown flags omitted, then a cached terminal record. Added actual HTTP
  gated-import/concurrency/failure tests and restored the fully parallel run.

- Repaired cold-gas and regulated-pressurant intermediate overflow/underflow
  and silent positive ullage loss. Storage and power ledgers share exact
  rational arithmetic/final conversion; independent endpoint-inventory roots
  and two additional curated semantic mutations exercise the repaired limits.

- Repaired doubled/lost standby energy near continuous duty and lost summed
  subnormal phase energy using exact rational evaluation before final output
  rounding. Both reproduced defects are included in curated mutations.

- Repaired residual-boundary propellant errors, overflowing intermediate mass
  ratios and silent positive-burn underflow. Mass sizing now records isolated
  Decimal precision agreement, conditioning and separate binary/working
  closure residuals. Added independent forward-root boundary checks.
- Curated mutation reports now reject stale source/test/tool snapshots.

- Hardened regulator flow near equilibrium and gamma=1, gas heat capacities,
  thermal energy evaluation, dynamic-line frequencies, finite ODE/Jacobian
  outputs and rounded-zero ullage handling. Added independent Decimal and
  conservation oracles with eight additional curated physics mutations.
- Verification summaries now derive results from collected test identities,
  JUnit and current source/data/dependency digests; stale or omitted evidence
  cannot silently preserve an earlier passing summary.

- Reproduced and repaired nine numerical/input integrity defect classes in
  the SASS addition. Added a 75-digit independent mass/orbit oracle and eight
  curated semantic mutation experiments with recorded assertion failures.
- Added reviewed holdout/uncertainty comparisons, source byte digests,
  staged artifact writes and a per-symbol audit inventory. Experimental
  measurements remain distinct from simulations and corrected estimates.
- Reassessed five catalogue entries; none provides validated joint operating
  data for qualification. JSON/HTML now carry explicit hardware/uncertainty
  limitations. Hardware design is unselected and TRL5 evidence gates are open.
- See `PROPULSION_ASSURANCE.md` and generated `output/assurance/` records for
  scope, unresolved checks and independent-data research.

## Unreleased — cited UZM 508E propulsion project preparation

- Researched the official UZM 508E course record and separated verified
  course identity from inferred project scope. The public course description
  does not provide an assignment brief.
- Added evidence-bearing quantities, field-level thruster specifications,
  ordered mission/residual propellant closure, impulsive/low-thrust analytic
  budgets, storage/pressurant inventories and phase-based bus energy budgets.
- Added explicit requirement screens, fixed-anchor weighted trades and
  deterministic mission-input sensitivity studies; missing data stays unknown.
- Added a strict citation-bearing JSON request, printable offline HTML/JSON
  report, synthetic example and source/function audit tests. Catalogue ranges
  and maxima cannot create nominal points, and extrapolation is disabled.

## Unreleased — standalone burn vertical slice

- Consolidated the advanced propulsion work on one Sidera-first branch while
  retaining Lunaris only as a tested legacy compatibility adapter.
- Added the hash-bound `rocket_propulsion_sidera_provider_handoff_v1` contract:
  absolute/relative time mapping, explicit named-state order, event inventory,
  operating inputs, estimable drivers, nested bridge integrity, and optional
  body-frame force/moment closure.
- Added non-extrapolating N-D engine maps with independent named propellant-
  stream scales and analytic force, total-flow, and component-flow gradients.
- Added dual regulated bipropellant feed/line coupling with engine and line O/F,
  first-component depletion, positive-safe O/F events, mass/storage closure,
  and a composed four-state Jacobian.
- Added ordered two-axis gimballed engine clusters with body-frame force and
  moment about a moving centre of mass, vector-cancellation loss, analytic
  thrust/gimbal partials, and integrity-checked persistence.
- Added immutable burn, tank, explicit propellant-stream, operating-point,
  profile, summary, and integration-evidence contracts.
- Added exact constant-burn solutions for duration, propellant, impulse, and
  ideal one-dimensional delta-v targets with protective inventory cutoffs.
- Added deterministic `rocket_propulsion_burn_v1` persistence with hash and
  physical reproduction validation.
- Added Python, HTTP, CLI, and standalone HTML-report surfaces.
- Added closed bipropellant/monopropellant operating-point providers, including
  explicit open-cycle dump streams and chamber-versus-system Isp accounting.
- Added a browser Burn workbench with inventory/mass history, canonical JSON,
  printable report, `.rplab.json` workspace and Sidera export flows.
- Added optional exact constant-burn Sidera artifact/native export and a public
  capability probe; Sidera remains outside base dependencies.
- Added L1 piecewise-linear ignition, throttle and shutdown schedules with
  analytic exposure, impulse, tank drain, delta-v and force-centroid integrals.
- Added reproducible `rocket_propulsion_burn_v2` artifacts, CLI/API/browser
  profile flows and mass/thrust charts.
- Added fail-closed transient Sidera export plus an explicit
  `equivalent_constant` mode that preserves duration, impulse and propellant
  while carrying approximation metrics and warnings.
- Added an isolated first-order engine-response solver with analytic exposure
  and force-centroid integrals, including ignition delay and shutdown settling.
- Added minimum pulse, restart-count, overlap and cooldown validation for
  independently commanded engines.
- Added engine-cluster transient composition with cant efficiency, staggered
  starts, explicit tank drains and convergence evidence against exact response
  integrals.
- Added the target-neutral `rocket_propulsion_tabulated_burn_v1` contract. It
  preserves discontinuities through independent segment endpoints and carries
  deterministic source/artifact hashes without importing or modifying Sidera.
- Added unsmoothed CSV thrust/flow replay with explicit linear or hold
  interpolation for solid-motor and qualification-test histories.
- Added a preliminary pressure-fed blowdown solver with polytropic ullage
  expansion, pressure/reserve cutoff, variable thrust/Isp/tank flow and
  convergence-qualified tabulation.
- Added interchangeable pressure-performance power laws and measured maps;
  both refuse extrapolation and preserve explicit stream/system-Isp closure.
- Added a reviewed primary-source registry, citation identifiers inside
  tabulated artifact hashes, and an automated public-docstring reference gate.
- Added propulsion-specific uncertainty propagation with bounded uniform,
  triangular, truncated-normal and log-uniform marginals; explicit
  aleatory/epistemic labels; and optional sourced Gaussian-copula correlation.
- Added deterministic LHS/Monte Carlo ensembles in which every draw reruns the
  blowdown convergence gate and retains a complete thrust/mass-flow artifact.
- Added mean/standard-error intervals, empirical P05/P50/P95 ranges,
  half/full-sample stability evidence and per-output Pearson sensitivity ranks.
- Added a discrete propulsion scenario layer for ignition/engine-out,
  common-cause loss, delay, early cutoff, response change and thrust/Isp
  degradation without implicit independence assumptions.
- Added exhaustive probability validation, exact all-engine-out artifacts and
  probability-weighted propulsion consequence percentiles for later Sidera
  trajectory ensembles.
- Added hierarchical composition of discrete outcomes and scenario-conditional
  continuous uncertainty. Each realization carries an exact joint weight and
  complete tabulated artifact; zero-thrust mass is preserved and probabilities
  are checked against double application.
- Added physical thrust/Isp/time/axial scaling, per-scenario expected-value
  contributions, deterministic provenance including uncertainty evidence, and
  independently seeded impulse-stability replicates.
- Added the hashed `rocket_propulsion_hierarchical_ensemble_v1` exchange
  document with full JSON round trip, nested artifact integrity checks and
  semantic reproduction of probabilities, metrics and evidence.
- Added law-of-total-variance attribution so continuous within-scenario scatter
  and discrete between-scenario risk are reported separately with a closure
  residual.
- Added `rocket_propulsion_sidera_ensemble_handoff_v1`, binding every weighted
  artifact to Sidera start time, normalized direction and frame without
  modifying or importing Sidera.
- Fixed constant Sidera export for canted propulsion: the adapter now sends net
  axial thrust with rocket-equivalent Isp, preserving both trajectory force and
  total tank drain. Previous delivered-thrust export overstated net force when
  cant efficiency was below one.
- Added capability gates for tabulated burns, independent mass flow and weighted
  maneuver ensembles; current Sidera correctly fails closed for this future
  native path.
- Added hot-fire scale calibration using a heteroscedastic Mandel-Paule
  random-effects model. Repeated runs now separate engine-to-engine,
  within-engine and declared measurement uncertainty instead of collapsing them
  into an unsupported percentage.
- Added deterministic calibration hashes, solver convergence evidence,
  operating-condition pooling refusal, NIST reference reproduction, and
  population/same-engine residual distributions for conditional ensembles.
- Added paired multivariate hot-fire calibration. Full per-run measurement
  covariance is removed from process cross-covariance; marginal Mandel-Paule
  fits and ordered Gaussian-copula correlation now come from the same campaign.
- Added explicit correlation clipping/shrinkage evidence and the semantically
  recomputed `rocket_propulsion_hot_fire_multivariate_calibration_v1` schema.
- Added model-form and qualification-to-flight discrepancy calibration from
  independent validation ratios, including consensus correction, predictive
  epistemic variance and a semantically recomputed v1 artifact.
- Added qualified scale components so aleatory hot-fire and epistemic
  discrepancy factors can act on the same thrust/Isp/time channel without
  losing classification. Evidence reuse and uncorrelated shared evidence now
  fail closed.
- Centralized deterministic and sampled artifact scaling so thrust, Isp, time,
  axial force, total tank drain and named stream-flow identities use one path.
- Added `rocket_propulsion_propagator_bridge_v1`: a framework-neutral transient
  force model returning acceleration, total and named tank mass derivatives,
  exact event surfaces, bounded estimation drivers, and analytic Jacobians.
- Added dry-mass/tank-reserve inhibition and explicit left/right evaluation at
  every profile discontinuity; no force or flow is extrapolated outside a burn.
- Added hash-verified N-dimensional operating-condition performance surfaces
  for supply pressure, ambient pressure, throttle, mixture ratio, power or
  other named coordinates, with a complete-grid gate and no extrapolation.
- Coupled surface force/flow scales into the propagator bridge and added exact
  condition Jacobians plus lower/upper validation-domain event surfaces.
- Added `rocket_propulsion_regulated_feed_system_v1`: finite pressurant bottle,
  growing thermal ullage, choked/unchoked regulator, valve lag, wall heat
  transfer, propellant inventory and quadratic feed-line loss ODEs.
- Added positive-safe feed cutoff roots, conservation/energy evidence, analytic
  inlet-pressure derivatives and a fail-closed iterative engine/feed closure.
- Added implicit coupled Jacobians through the pressureâ†”mass-flow algebraic
  loop, including an exposed singularity denominator for estimator safety.
- Added `rocket_propulsion_dynamic_feed_line_v1`, a propagated two-state
  inertance/compliance liquid-line model with quadratic damping, compliant
  storage-mass closure, reverse-flow/pressure/flow roots, modal diagnostics,
  deterministic model identity and analytic local Jacobians.
- Composed the dynamic line with regulated pressurization, bounded
  pressure-dependent engine performance and the propagator bridge. Engine
  demand enters the manifold-pressure ODE, line flow drains the tank, and
  analytic feed-state/line-state/acceleration derivatives are returned without
  a hidden algebraic loop.
- Added central-finite-difference checks of the fully composed dynamic-line
  Jacobian, inactive-engine relaxation behavior, double-resistance refusal,
  reference/docstring audit coverage, documentation and a runnable example.
- Added `rocket_propulsion_stream_performance_surface_v1`, a hash-verified
  complete rectilinear engine map with independent force and named-stream flow
  scales, analytic per-stream condition gradients, strict no-extrapolation and
  validity event roots.
- Extended the propagator bridge to rebuild total mass flow from independently
  scaled streams while preserving total/component mass derivatives, parameter
  derivatives, condition Jacobians, discontinuity timing, and backward
  compatibility with the original total-flow surface.
- Added `rocket_propulsion_bipropellant_dynamic_feed_v1`, composing two
  regulated tanks, two liquid-line states per leg, stream-resolved engine
  demand, active O/F cutoff roots, first-component depletion prediction,
  two independent mass-closure residuals, and a four-state analytic Jacobian.
- Added fully composed central-finite-difference tests for all four line-state
  columns, both feed-state blocks, acceleration, individual component drains,
  total vehicle mass and mixture-ratio derivatives.

### Propagator bridge hardening

- Segment lookup in `TabulatedBurnArtifact` and `PropagatorPropulsionBridge`
  is now a bisection (`segment_index_at`, `is_boundary_time`) instead of a
  linear scan, and the performance surface builds its node index once instead
  of on every call. Measured on one machine: 2000-segment profile 427 -> 44
  us per evaluation; with a 20^3 surface 1104 -> 91 us. Left-side queries
  within boundary tolerance no longer raise when the previous segment ends a
  round-off earlier.
- Added `PerformanceGridLineSurface`, `grid_line_surfaces()` and
  `operating_condition_grid_surfaces()`: non-stopping roots at every interior
  grid coordinate, where the multilinear gradient jumps.
- Added `PropulsionPartials.acceleration_wrt_direction`, the 3x3 Jacobian with
  respect to the supplied direction vector.
- Added `PropagatorPropulsionBridge.mass_closure()` and `PropellantMassClosure`.
- Added `evaluate(..., apply_inventory_limits=False)` (also forwarded by both
  feed couplings) for consumers that locate dry-mass and reserve roots
  themselves; the default internal clamp biases RK root location.
- Added `tests/test_burn_propagator_integration.py`: an event-aware RK4 loop
  that checks the rocket equation, mass and tank closure, a closed-form steady
  position, the analytic reserve cut time, ignition-bias invariance, the
  direction Jacobian, the grid-line events and lookup equivalence with the
  previous linear scan.

### Power-limited electric propulsion

- Added `ElectricThrottleTable` (hash-verified, provenance-bound throttle
  levels with Isp and total-efficiency consistency checks),
  `DiscreteThrottlePath` (maximum-thrust or maximum-Isp path, up-switch
  hysteresis) and `FixedEfficiencyThrottle` (`T = 2 eta P / (g0 Isp)` between
  start and saturation power).
- Added `PowerLimitedPropulsionModel` with propagator-owned mode state,
  `PowerSwitchSurface` roots carrying a deterministic target level, saturation
  kink roots, power margin, duty cycle, inventory roots, mass closure and
  analytic partials with respect to mass, direction, available power and the
  thrust/flow drivers.
- Added `tests/test_burn_electric.py`, including event-driven RK4 runs under
  decaying power that reproduce analytic switch times, the piecewise rocket
  equation and the energy-to-propellant identity; and
  `examples/electric_propulsion.py`.

### Navigation uncertainty, ambient pressure and vehicle geometry

- `PropagatorPropulsionBridge` accepts `nozzle_exit_area_m2`; evaluations then
  take `ambient_pressure_pa` and return `F = F_vac - p_a A_e`,
  `acceleration_wrt_ambient_pressure`, `pressure_thrust_loss_n` and the
  `net_thrust_margin_n` root. Double counting with a surface axis named
  `ambient_pressure_pa` is refused; vacuum-only manifests are unchanged. Both
  feed couplings forward the pressure.
- Added `execution_errors.py`: `PropulsionParameterPrior` (hash-verified,
  PSD-checked, from sigmas or linearized from a paired hot-fire calibration),
  `GatesExecutionErrorModel` (covariance, sampling, proportional magnitude
  from a prior via `delta_v_log_sensitivities`) and `FirstOrderGaussMarkov`.
- Added `vehicle_geometry.py`: `ThrusterLayout` (resultant force/torque,
  6xN influence matrix, `d tau/d c`, cosine efficiency) and
  `PropellantMassModel` (centre of mass and inertia versus tank masses with
  analytic derivatives).
- Registered NTRS 20180003657 (Navigation Filter Best Practices).
- New documentation: astrodynamics integration guide, execution errors,
  vehicle geometry; rewritten top-level README.
- New tests verify the calibration mapping against a nonlinear Monte Carlo,
  Gates sampling against its covariance, Gauss-Markov autocorrelation, all
  new partials against finite differences, and inertia against an independent
  parallel-axis sum.

### Robustness, persistence, timelines and thrust allocation

- Added `core/validation.py` and applied it at every public boundary of the
  propagation interface: malformed values now raise `DomainError` /
  `InputError` naming the field. A seeded fuzzer found 257 bare
  `TypeError`/`ValueError` crashes before the change and none after.
- Fixed: artifacts built with integer values (tabulated burns, performance
  surfaces, throttle tables, priors) failed their own hash check on reopening.
  Numbers are now normalized to float at construction.
- Fixed: a non-string parameter-override key crashed while formatting its
  error message.
- `PropagatorPropulsionBridge`, `PowerLimitedPropulsionModel`: complete
  `to_dict`/`to_json`/`from_dict`/`from_json` documents that re-verify every
  nested hash and the model hash.
- Added `timeline.py`: `PropulsionTimeline`, `ScheduledBurn`, `MassJettison`
  with overlap checks, namespaced events, jettison mass handling, per-burn
  directions/conditions/drivers, concurrent-burn summation and a verified
  timeline document.
- Added `ThrusterLayout.allocate`: bounded-variable least squares
  (0 â‰¤ T â‰¤ T_max) by an active-set Lawson–Hanson / Stark–Parker method with
  Householder QR, reporting residuals and binding limits.
- New tests: fuzzing, integer round trips, bool rejection, property tests on
  random profiles/tables/geometries, persistence tamper tests, a two-burn
  RK4 timeline against the rocket equation, and bounded allocation against
  brute-force optimality.

### Optimization inputs, verified sensitivities and review fixes

- Added `ThrottleableEngineModel` (throttle as a control, deep-throttle gap
  refused, stream split, ambient pressure, partials with respect to throttle,
  mass, direction, pressure and drivers, verified document) and
  `MonotoneCubicCurve` (PCHIP: C1, no overshoot, no extrapolation).
- Added `free_space_burn_metrics` / `gauss_legendre`: free-space delta-v,
  effective exhaust velocity and acceleration-weighted impulsive-equivalent
  time with a quadrature error estimate.
- Added `PropagatorPropulsionBridge.time_event_jump` for the saltation update.
  `tests/test_burn_variational.py` matches integrated sensitivities to finite
  differences of whole propagations for all bridge drivers and for the
  electric power chain rule.
- Code-review fixes, each with a regression test: non-string identifiers now
  fail closed; nested hash failures keep their diagnosis when a bridge is
  reopened; artifact, surface, throttle-table and prior readers no longer
  coerce text to numbers; timeline event ids cannot collide; the timeline
  validates the timing driver once even for inactive burns; the quadrature
  error estimate can no longer be a fake zero; `net_thrust_margin_n`
  semantics are documented.
- Consolidated duplicated validation into `core.validation` (`records`,
  `strings`, `name_value_pairs`, `real_matrix`) and the content hash into
  `serialization.canonical_sha256`; hash values are unchanged.

### Lunaris adapter, C1 surfaces, balanced allocation, wider validation

- Added `integrations/lunaris.py`: `lunaris_impulsive_equivalents`,
  `to_lunaris_maneuver_plan`, `lunaris_segmentation_plan`/`_times`,
  `LunarisFiniteBurnDynamics`, `velocity_direction`. Verified end-to-end with
  the real Lunaris propagator (test skipped when Lunaris is absent).
- `RectilinearPerformanceSurface(interpolation="cubic_hermite")`: C1
  tensor-product cubic Hermite with PCHIP nodal derivatives and analytic
  gradients; multilinear hashes unchanged.
- `ThrusterLayout.allocate(balance_weight=...)`: exact minimum-effort
  allocation; KKT optimality certified in tests.
- `core.validation.coerce_fields`; regulated feed system, dynamic feed line
  and Sidera adapters now fail closed (a fuzzer found 273 bare errors in the
  feed models; none remain).
- Shared `interpolation.pchip_slopes`.

### Lunaris finite burns: ignition bias and exact dry-mass cuts

- Fixed: `LunarisFiniteBurnDynamics` and `lunaris_segmentation_plan` used
  nominal burn times even when `ignition_time_bias_s` was overridden, so the
  biased discontinuities fell inside integration steps. Segmentation now uses
  the resolved bias; the wrapper exposes `segmentation_times` and
  `segmentation_plan()` so the plan always matches the dynamics.
- Added `lunaris_burn_windows` / `LunarisBurnWindow`: exact dry-mass cut times
  for mass-only burns become segment boundaries (Lunaris events cannot see
  mass). The wrapper checks the state mass against the timeline prediction at
  every segment start and fails closed on a mismatch.
- Impulsive equivalents now refuse burns their protected dry mass would
  truncate.

### Pulse-mode thrusters

- Added `PulseModeThruster` (`pulse_mode.py`): measured impulse-bit and
  propellant-per-pulse tables (PCHIP, exact derivatives), minimum impulse bit,
  `plan_impulse` / `plan_delta_v` with the fewest equal pulses and an explicit
  quantization residual (`nearest` or `no_overshoot`), and
  `pulse_train_artifact` for the propagator bridge, timelines and Lunaris.
  Plans are checked against brute-force enumeration and the exact
  rocket equation.
- Registered NTRS 20070032005 (*The Minimum Impulse Thruster*).

### Adversarial test suites, traceable constants and the defects they exposed

- Added `test_adversarial_epochs.py`, `test_adversarial_lunaris.py`,
  `test_adversarial_pulse_mode.py`, `test_adversarial_json_readers.py` and
  `test_constants_and_references.py`, with independent oracles and mutation
  checks; see `docs/ADVERSARIAL_TESTING.md`.
- Fixed: one-sided limits lost at large absolute epochs
  (`epoch_time_tolerance`, `TabulatedBurnArtifact.snap_to_boundary`, bridge
  `boundary_tolerance_s`); Lunaris boundary tolerance now matches the bridge.
- Fixed: Lunaris dry-mass cut uses the bridge clamp margin
  (`INVENTORY_LIMIT_TOLERANCE`) and treats a cut at the stop as the stop;
  bias-overlapping and reordered burns are validated identically on the
  impulsive and finite paths; `segmentation_plan(start_s, end_s)` for partial
  propagation windows.
- Fixed: cancellation in ln(m0/mf) for small burns (`log1p`) in pulse plans,
  burn metrics, both constant/profiled integrators and execution-error
  sensitivities.
- Pulse mode: `plan_delta_v` requires `propellant_budget_kg` and searches
  budget-limited shorter-pulse trains; the pulse limit applies to the returned
  plan; forged plans are refused; a 1e-9 relative tolerance contract.
- All 14 document readers go through `core.validation.read_json_document`:
  non-text input, oversized integers, NaN/Infinity, deep nesting and broken
  documents fail closed with `InputError`.
- `core.constants` registers every physical constant with its source; the
  U.S. Standard Atmosphere 1976 now uses its own R* = 8.31432 J/(mol K)
  (removes a ~3e-5 pressure jump at layer bases) and documents geopotential
  altitude.

## 0.9.0 — engineering preview

- Added variable-property thermochemistry, external CEA adaptation, and an
  experimental local equilibrium provider.
- Added off-design nozzle regimes, internal shocks, altitude performance, and
  separation screening.
- Added Rao and MOC contours, comparison evidence, and CSV/SVG/DXF/STL export.
- Added traceable performance losses, Bartz heat flux, experimental regenerative
  cooling, and a two-phase performance band.
- Added versioned workspaces, seeded studies, staging optimization, engine-cycle
  balances, and printable reports.
- Expanded the browser workbench, API metadata, CI, validation docs, responsive
  keyboard navigation, and print output.

Known release blocker: the nine-point external NASA CEA comparison matrix is
not closed on this machine. See `VALIDATION_REPORT.md`.

