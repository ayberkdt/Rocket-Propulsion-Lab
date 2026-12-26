# What the library can do, and how well that is shown

Every capability stands in one of seven classes. The class says what kind of evidence exists for the
numbers. It says nothing about how well a model describes a real engine.

<!-- evidence:capability-classes -->
| Class | Meaning | Capabilities |
|---|---|---|
| 1 | implemented and independently verified | 58 |
| 2 | implemented and experimentally validated within a declared domain | 2 |
| 3 | implemented with only internal consistency checks | 21 |
| 4 | partially implemented | 3 |
| 5 | theoretically documented but not implemented | 0 |
| 6 | missing | 5 |
| 7 | outside the intended scope | 1 |
<!-- /evidence -->

One rule decides each class:

- **1:** a source outside the implementation confirms the numbers: a closed-form solution, a separately
  written code, or a table or worked example of other authors.
- **2:** as 1, and measurements lie inside a limit that was declared for a declared range, without
  calibration on the same data.
- **3:** only conservation, limits, refinement or the data of the model's own source.
- **4:** an essential part is missing or not reliable.
- **5:** described but not implemented. **6:** missing. **7:** outside the scope.

An interface or a passing test suite does not raise a class. *Compared with measurement* names every
comparison that exists, also where it failed.

This page is written from [`verification/capabilities.json`](../verification/capabilities.json) by
`python -m scripts.evidence`. The checks behind the classes are listed in the
[validation report](VALIDATION_REPORT.md), the open work in the [gap analysis](GAP_ANALYSIS.md).

<!-- evidence:capabilities -->
### Compressible flow and nozzles

| Id | Capability | Class | Strongest evidence | Compared with measurement | Main limit |
|---|---|---|---|---|---|
| C-01 | [Perfect-gas relations, shocks, Fanno and Rayleigh lines](COMPRESSIBLE_ADVANCED.md) | 1 | NACA 1135 Tables I and II (66 rows at the printed precision); Rankine-Hugoniot residuals and separate quadrature | not needed | one-dimensional, constant gamma |
| C-02 | [Thermally perfect nozzle flow](COMPRESSIBLE_ADVANCED.md) | 1 | NASA TP-3447 Table 15 (18 rows, at most 0.074 % off); NACA 1135 imperfect-gas tables | not compared | no dissociation |
| C-03 | [Cones, shock-expansion and linearised supersonic flow](COMPRESSIBLE_ADVANCED.md) | 1 | NASA SP-3004 cone tables | not compared | attached shocks, zero incidence |
| C-04 | [Off-design nozzle with an internal shock, chemistry-calibrated nozzle](VALIDATION_REPORT.md) | 3 | Internal shock from closed-form relations to 1e-8 and from the unsteady Euler equations to one and a half of 300 cells; own equilibrium mass flow reproduced to 1e-9 | not compared | vacuum impulse residual of 0.4-1.3 % away from the design ratio |
| C-05 | [Flow-separation criteria](VALIDATION_REPORT.md) | 3 | Schmucker's equation solved again with SciPy to 1e-10 | not compared | empirical criterion applied to the 1-D wall pressure |
| C-06 | [Thrust efficiency of a nozzle contour from its axisymmetric flow](NOZZLE_CONTOUR_FLOW.md) | 1 | Exact spherical source flow within 0.12 % in Mach number; cones of 6 to 15 degrees within 0.1 %; second order on a chosen flow with sources; the stated grid error holds in 97 % of 200 random contours | thrust not compared; wall pressure behind the throat of a nozzle with heated air within 7 % at 55 taps, one-dimensional flow up to 36 % off | no boundary layer, uniform start at the throat |
| C-07 | [Local exit-plane values of the contour flow](NOZZLE_CONTOUR_FLOW.md) | 3 | Values at fixed radii against a grid four times finer on 200 random contours: the stated error holds in 95 % of 600 cases, for the mean Mach number in all | not compared | next to an internal shock the local error can exceed 10 % |
| C-08 | [Local characteristic processes (interior, axis, wall)](MOC_FIELD_REVIEW.md) | 1 | Radial and spherical flows written separately | not compared | local processes only |
| C-09 | [Full characteristic nozzle contour](GEOMETRY_REVIEW.md) | 4 | Planar solution mapped to a round nozzle; the round flow through it has an internal shock | not compared | a study of the planar method |
| C-10 | [Contour generation and CAD export](GEOMETRY_REVIEW.md) | 1 | Directed-edge, normal and analytic-volume checks, exact coordinate round trips | not applicable | fluid domain only |
| C-80 | [Nozzles as STEP solids and cooled walls as tables for other programs](EXPORTS.md) | 1 | OpenCASCADE reads ten bodies and every random wall that the library writes as valid solids, volumes of the ten within 1e-7; the table gives the wall again without the library | not applicable | bodies of revolution: no channels, flanges or tolerances |

### Thermochemistry and fluid properties

| Id | Capability | Class | Strongest evidence | Compared with measurement | Main limit |
|---|---|---|---|---|---|
| C-11 | [NASA-9 species and frozen mixtures](NASA9_CATALOGUE_REVIEW.md) | 1 | 64 rows evaluated with 60 digits; 109 NIST-JANAF rows accepted; thermodynamic identities hold to 4e-11, joints between intervals jump by at most 4.5e-7 | evaluated tables, not raw measurements | methane heat capacity 38 % from JANAF at 6000 K |
| C-12 | [Gas-phase chemical equilibrium](TOLERANCES.md) | 1 | NASA CEA 3.3.4 within 2e-5; Cantera with the same data within 1e-4 K | not compared; same data on both sides | the choice of thermodynamic data moves the flame temperature by 1.4 to 4.7 K |
| C-13 | [Equilibrium with condensed products](CONDENSED_EQUILIBRIUM.md) | 1 | NASA CEA 3.3.4 with graphite, water and alumina within 9e-6, also with paraffin and HTPB as fuels | not compared | no particle lag; the enthalpy of HTPB is uncertain by -700 to +700 kJ/kg |
| C-14 | [Rocket performance, infinite and finite area](TOLERANCES.md) | 1 | NASA CEA 3.3.4: 2e-5 and 3.9e-6 in impulse | not compared; four TDK sample cases agree within 0.14 % in impulse | ideal nozzle |
| C-15 | [Equilibrium derivatives and gas transport](TRANSPORT_AND_DERIVATIVES.md) | 1 | NASA CEA 3.3.4 output for 17 species, 4 mixtures, 18 states | not compared | refuses 16 of 560 extreme states |
| C-16 | [Finite-rate chemistry in nozzles and reactors](FINITE_RATE_KINETICS.md) | 1 | Hairer's stiff test set; zero-rate limit; second solution of the nozzle with Cantera's rates and equilibrium: impulse within 1e-7, mole fractions within 1.2e-5; the stated error of the integration holds in 99 % of 200 random nozzles | not compared | rate set not validated at rocket conditions; no ODK result compared |
| C-17 | [Real-fluid states of H2, O2, N2, CH4, He, N2O](REAL_FLUIDS.md) | 1 | 106 NIST WebBook rows within 11 ppm; CoolProp at 8325 random states within 3.2e-6 (helium 2.7e-4, caused by the gas constant alone); ten properties of six fluids equal to a calculation with fifty digits within 1e-10 | the equations of state were fitted to measurements by their authors | pure fluids, published ranges |
| C-18 | [Real-fluid transport properties](REAL_FLUID_TRANSPORT.md) | 1 | 76 NIST WebBook rows, viscosity to 8.8e-10 | not compared | methane viscosity 4.4 % from the WebBook |
| C-19 | [Water and steam (IAPWS-95)](WATER_EQUILIBRIUM.md) | 1 | IAPWS check values, Tables 7 and 8 | not compared | needs the optional CoolProp package |
| C-20 | [Sound speed of CO and CO2 at low pressure](VALIDATION_REPORT.md) | 2 | 34 NIST laboratory rows inside the declared limits of 0.5 % (CO) and 2 % (CO2); largest deviations 0.32 and 1.43 % | yes, inside the declared limits, 225-375 K and 0.2-0.75 MPa | ideal gas only: nitrogen near 100 MPa is off by 61 % |
| C-21 | [Mixtures of real fluids: natural gas, and gas dissolved in a propellant](FLUID_MIXTURES.md) | 2 | States, fugacities, bubble and dew points against CoolProp within the difference of the gas constants; every derivative against differences of the Helmholtz energy | yes, inside the declared limit of 0.5 %: 47 liquid densities of blends with at least 60 % methane, 95 to 140 K, within 0.27 %; 54 of other blends within 0.58 % | methane, ethane, propane, nitrogen and oxygen; no transport properties, no critical point of a mixture; high pressure, sound speed and heat capacity only against CoolProp |
| C-87 | [Mean temperature and composition of a mixture that fluctuates](TURBULENT_COMBUSTION.md) | 1 | Numerical integration of the distribution; exact cases with two streams and with a uniform mixture | yes, an unreacted jet of hydrogen in hot air: mean water fraction within 0.05 at 11 of 11 places, mean temperature within 10 % at 6 of 11, so the declared limit of 80 % is missed | two streams; the shape of the distribution is presumed; mean and variance are inputs, and for a rocket chamber nobody has measured them |
| C-88 | [Hydrogen flamelets with finite reaction rates: steady, in time, and their extinction](TURBULENT_COMBUSTION.md) | 1 | Counterflow flame of Cantera in physical space; Cantera's reactors; the turning point from two sides | yes, a supersonic flame in hot air: mean temperature within 10 % at 7 of 18 places, up to 585 K too hot, so the declared limit of 80 % is missed; 13 of 18 with flamelets in time that were chosen after that | hydrogen, oxygen, nitrogen, water; equal diffusion; gases of 300 K or more |

### Heat transfer

| Id | Capability | Class | Strongest evidence | Compared with measurement | Main limit |
|---|---|---|---|---|---|
| C-22 | [One-dimensional conduction, fins, transients](HEAT_CONDUCTION.md) | 1 | Lienhard Tables 5.2 and 5.3; orders 1.98-2.01 in space and 2.000 in time | not needed | no rocket-specific conductivity data bundled |
| C-23 | [Two-dimensional channel wall, axial conduction, closeout](REGENERATIVE_COOLING.md) | 1 | Separate sparse assembly within 1e-9; energy to 1e-11; second order on a chosen temperature field; the stated grid error holds in 98 % of 200 random sections | not compared | constant conductivity in the section. |
| C-24 | [Convection correlations](HEAT_CONVECTION.md) | 1 | Lienhard examples and the Hatch-Papell example to printed digits | not compared as a set | the published scatter (10 % for Gnielinski, 25 % for Dittus-Boelter) stands beside the result and is not carried through a cooling calculation |
| C-25 | [Gas-side heat transfer (Bartz)](REGENERATIVE_COOLING.md) | 1 | Profile equations and surface integral recomputed separately | yes: heat load 1.19-1.75 times the measurement in 27 turbulent tests with heated air (median 1.36), about twice at low Reynolds number; 1.07-1.30 times in a hydrogen chamber, 1.13-1.61 at its throat (TN D-6396) | the excess depends on place, Reynolds number and inlet boundary layer; it is stated with every result and not corrected |
| C-26 | [Coupled regenerative cooling, heat flux from a formula or from the boundary layer](REGENERATIVE_COOLING.md) | 1 | First order on a chosen wall flux, against an elementary integral of the heat and a separate integration of the coolant pressure; the stated grid error holds in 95 to 98 % of 200 random designs; energy to 1e-9; the wall under a solved layer carries the heat flux of this layer at every station | gas-side heat load only: 0.84 to 1.56 times the measurement for walls of 1600 to 900 K (TN D-3532) | wall temperature and coolant side never compared; first-order march |
| C-27 | [Worked example: heated-water tube of KIT](THERMAL_EXPERIMENT_VALIDATION.md) | 3 | Section heat balance to 3.6e-16 | yes: 26 of 59 pressure drops inside the published band after the viscosity correction, 2 of 59 before; unheated wall colder than the water in 72 of 84 cases | one rig |
| C-28 | [Transpiration and film cooling](TRANSPIRATION_COOLING.md) | 1 | NACA TN 3208 theory column within 0.6 %; Kelley's example within 1 % | not compared with a firing | four published methods differ among themselves |
| C-29 | [Flow-boiling burnout of ethanol and MMH](HEAT_CONVECTION.md) | 3 | 22 of 23 low-pressure tests within 20 % | only with the tests of the report that supplies the correlation | electrically heated tubes |
| C-30 | [Gray radiation and view factors](HEAT_RADIATION.md) | 1 | Planck quadrature to 1e-9; Lienhard Examples 10.1-10.10 within 0.22 %; ray tracing | not compared | gray, diffuse |
| C-31 | [Gas radiation at chamber pressure](HEAT_RADIATION.md) | 4 | Fits at 1 atm; other pressures are refused unless the user accepts a critical warning | not compared | no model for the rocket chamber; no alumina |
| C-75 | [Boundary layer along a cooled nozzle: heat flux, shear, loss of thrust](NOZZLE_BOUNDARY_LAYER.md) | 1 | Similar laminar layers within 1e-3; a second program in other coordinates within 0.7 % in the median of eight nozzles; friction of plates against Karman-Schoenherr and Van Driest II | yes. Declared before: heated air within 5 % below to 19 % above 27 heat loads (Bartz 19 to 75 % above); two chambers with hydrogen up to 53 % too low. The default closure was chosen afterwards: 26 % below to 50 % above in the chambers, 12 % below to 44 % above with air | the closure decides at a wall far colder than the gas, and no blind test has confirmed the default one yet; smooth wall, no transition law, nothing of the injector |
| C-79 | [Cooling channels with the smallest loss of pressure for a band of the heat flux](OPTIMISATION.md) | 3 | No neighbouring design is better; the price of a kelvin agrees with a second design; the slopes of all limits agree with differences between designs | not compared | the band is an input; stress, creep and fatigue are not among the limits |
| C-82 | [Life of a cooled chamber wall: thermal strain, thinning, necking, creep and fatigue together](WALL_LIFE.md) | 1 | Every number of three worked examples of two NASA reports; bulge and strain against integrals along the strip | yes, 17 fired cylinders: 7 of 16 within the declared factor of three, so the limit is missed; rank correlation 0.70; none lived shorter than half the calculated life | not predictive: measured over calculated life between 0.5 and 18; the rule for the end of thinning makes the life jump |

### Injection

| Id | Capability | Class | Strongest evidence | Compared with measurement | Main limit |
|---|---|---|---|---|---|
| C-32 | [Plain orifice with cavitation and hydraulic flip](INJECTOR_ELEMENTS.md) | 3 | Relations as printed, regime limits | not compared | relations taken from a secondary source |
| C-33 | [Flashing flow of nitrous oxide](INJECTOR_ELEMENTS.md) | 1 | Equation of state against CoolProp to 1e-9 | yes, one orifice: critical flow 40.5 to 46.4 against 45.4 +/- 5.0 g/s; critical pressure drop 11.9 to 12.6 against 17.0 +/- 0.9 bar, at least 21 % low | one hole, one supply state; the second quantity is missed |
| C-34 | [Swirl injector, steady flow and film dynamics](INJECTOR_ELEMENTS.md) | 3 | Closed forms and separate integration | not compared | dynamic response not validated by experiment |
| C-35 | [Impinging jets and spray distributions](INJECTOR_ELEMENTS.md) | 3 | Mass and momentum of the sheet | not compared | drop size for ranking only |
| C-36 | [Acoustics of liquid passages and gas posts](INJECTOR_ELEMENTS.md) | 1 | Marched linearised Euler equations to 1e-7 | yes, two resonances of the BKD posts: 5 and 3 % high | single elements |
| C-37 | Coaxial, pintle and swirl drop size; element interaction | 6 | – | – | no source that can be read freely was found |
| C-76 | [Length of the flame of a coaxial element](COAXIAL_FLAME.md) | 3 | Recovers the twelve laboratory flames that give its constant within 21 %; every step written out for oxygen and hydrogen | hydrogen: two flames within 8 %, one 45 to 57 % too long; first tangential mode of a chamber with 42 elements within 2 %. Natural gas: not confirmed | one element without neighbours; steady flame, oscillations shorten it to a fraction |
| C-81 | [Critical flow of cryogenic propellants through venturis and leaks](CRYOGENIC_CRITICAL_FLOW.md) | 1 | Largest flux of the isentrope from CoolProp for 1,200 random inlets of four fluids; perfect gas at low pressure | yes, 289 runs with four fluids: 266 within 10 %; the declared limit of 95 % of the runs holds for methane and hydrogen, not for nitrogen and oxygen; the throat pressure is not predicted | liquids close to saturation pass up to 20 % more than calculated; one-dimensional, no influence of size, roughness or dissolved gas; single-phase inlet |

### Combustion stability

| Id | Capability | Class | Strongest evidence | Compared with measurement | Main limit |
|---|---|---|---|---|---|
| C-38 | [SP-194 relations: rigid modes, time lag, chugging](COMBUSTION_INSTABILITY.md) | 1 | SP-194 Table 3.5.1 within 1.5e-4; Example 5.5.1.1 | not compared | linear, uniform gas |
| C-39 | [Nozzle admittance](ACOUSTIC_STABILITY.md) | 1 | Linearised Euler solutions | not compared | irrotational |
| C-40 | [Chamber modes with layered gas, mean flow and absorbers](ACOUSTIC_STABILITY.md) | 1 | The same number of modes as a separate program for the complete linearised Euler equations in 50 random chambers with layered gas, absorbers and answering flames; at small Mach numbers growth rates within 1.3 % of the damping, 3 % in one chamber with very dense unburned gas; second order on an exact mode in layered gas; the stated error of the flame's planes holds for 97 to 98 % of the modes of 200 random chambers | yes, two research combustors. For flames of 0.3 to 0.7 chamber lengths the first tangential mode lies 4 % below to 8 % above (hydrogen) and 0 to 29 % above (natural gas), within 3 % after another firing has set the length; higher ratios 2 to 6 % low; one of two contradictory decay rates inside the range. With three fitted parameters the growth over the post length is right for long posts and never for both short ones | the length of the flame is unknown before a firing; not a validated prediction |
| C-41 | [Neutral curve and stability margin](ACOUSTIC_STABILITY.md) | 1 | Smallest index of 781 of 792 curves proven in ball arithmetic, and in the other 11 the next mode needs less at the end of the range; none of 1194 random calls refused; the smallest index is sought between the points of the curve and carries a numerical error | not compared | as for the chamber modes |
| C-42 | [Vaporisation length and response of evaporating drops](PROPELLANT_VAPORIZATION.md) | 3 | Curve nodes of NASA CR-168066 | not compared | original report not read; curve from a secondary source |
| C-43 | [Flame response from a table, with its error](ACOUSTIC_STABILITY.md) | 3 | 1500 tables with known errors: with stated common errors of gain, phase and delay 63 to 72 % of the true growth rates lie within one and 94 to 96 % within two standard errors; halves of five measured tables agree within two stated errors in 97 % of 2616 comparisons | the scatter of five measured tables; no comparison of a growth rate | the common errors of the table have to be stated by the user; the error of the model is not included |
| C-44 | Response of a coaxial flame | 6 | – | – | the weakest link of the stability chain; an answer from the entrainment of the flame was tried and refuted by measured phases (research R-6) |
| C-45 | [Limit cycle of longitudinal modes](ACOUSTIC_STABILITY.md) | 1 | Two-mode closed form and the sawtooth of Burgers' equation | yes, seven tests of one combustor: gas dynamics alone gives amplitudes 1.8 to 10 times too large, and no end of the growth in one test; the declared limit of a factor of 1.5 is missed by every test | an upper bound where the flame drives strongly; no transverse limit cycle |
| C-46 | Baffles, entropy waves in the chamber, droplet drag | 6 | – | – | sources for a model exist; none is implemented |
| C-72 | [Absorbers: impedance of tubes and cavities, damping without a flame](ACOUSTIC_STABILITY.md) | 1 | Exact limits of narrow and wide tubes; finite volumes of the slotted chamber within 2e-4 | yes, two cold experiments without a stated error. Ring of 42 tubes: 1T and 2T within about 1 %, decay of the tubes 0.9 to 1.5 times the computed one in the median, up to 2 times where the mode sits in the tubes. Liner of 0.6 mm tubes: resonance 13 % too low with the printed depth, resistance within -8 to +22 % after one fit | no comparison with hot gas, grazing flow or high amplitude |
| C-74 | [Proof that a list of chamber modes is complete](ACOUSTIC_STABILITY.md) | 1 | Ball arithmetic: the lists of 200 random layered chambers and of five firings are proven | not applicable | no absorbers and no injector elements; a statement about the equations with the nozzle as it is discretised; needs python-flint |
| C-77 | [Pogo: structure, feed lines, pumps, accumulators and chamber](POGO.md) | 1 | Worked example of NASA TN D-5394; roots of random vehicles within 1e-4 of eigenvalues of the system cut into cells, none missing; passive systems never grow | not compared | linear; one-dimensional lines; the compliance and the mass flow gain of the pump must be known |
| C-83 | [Response of an evaporating spray, linear and at finite amplitude](NONLINEAR_OSCILLATIONS.md) | 1 | Two closed forms; the linear equations against drops followed one by one, within 3e-4 | not compared; against the more detailed calculation of NASA TN D-3424 the peak is a quarter lower and the driving region ends at 1.2 instead of 1.4 half-lives per period | drops below their critical pressure; constant properties and relative speed; the velocity of the wave has to be stated |
| C-84 | [Triggered longitudinal oscillations: branch, turning point, threshold of a pulse](NONLINEAR_OSCILLATIONS.md) | 1 | Closed form of two modes; integration in time; pulses against the unstable oscillation | yes, seven tests of one combustor with a burning rate that cannot become negative: amplitudes 1.45 to 1.9 times too large in six, 6.3 in one; three of seven within the declared factor of 1.5, five were asked; no pulse test compared | longitudinal modes; second-order gas dynamics; the gain of the growth rate over the amplitude is an input or comes from the spray model or from the clipped burning rate |
| C-85 | [Coupling of the chamber with gas injected from a dome](SCREECH.md) | 1 | The four balances of the source solved as linear equations | only inside a stability limit, 118 transitions of one engine: with one fitted time lag 20 of 63 for other injectors within 20 % | one pressure in the dome; the time to burning is an input |
| C-86 | [Onset of screech for an injector that was never fired](SCREECH.md) | 6 | – | – | four models and one rule compared with 144 transitions of 17 injectors; none carries over to another injector series |

### Design chain and propulsion systems

| Id | Capability | Class | Strongest evidence | Compared with measurement | Main limit |
|---|---|---|---|---|---|
| C-47 | [Thrust chamber, orifices, tanks, feed network, budgets](DESIGN_CHAIN.md) | 1 | Every expected value written out by hand, separate quadrature for volumes | not applicable | preliminary sizing; the textbook behind some relations was not checked |
| C-48 | [Burns, tabulated artifacts, mass ledgers, propagator bridge](PROPAGATOR_PROPULSION_BRIDGE.md) | 1 | Closed-form inverse cases, exact ledgers, Sidera propagation within 1e-8 m/s | not applicable | prescribed performance |
| C-49 | [Pressure-fed blowdown, regulated feed, lumped feed line](BLOWDOWN_MODEL.md) | 3 | Polytropic end points, mass closure, derivatives against differences; a tank and an engine of another size have the same pressures at the same times | not compared | ideal gas, lumped |
| C-50 | [Water hammer in one pipe](DISTRIBUTED_FEED_DYNAMICS.md) | 1 | Joukowsky limit; NASA/TM-20210022275 case 8-1 | not compared | no column separation |
| C-51 | [Engine cycles, staging, loss budget, two-phase band](CYCLE_COMPONENT_REVIEW.md) | 3 | Power, thrust and impulse residuals; every number of the answer follows a change of size | not compared | constant properties; the band is a scenario, not a model |
| C-52 | [Electric propulsion, pulse mode, engine-out scenarios](ELECTRIC_PROPULSION.md) | 3 | Closed-form limits, probability completeness; pulse mode and scenarios follow a change of size, a heavier vehicle accelerates less and nothing else changes | not compared | declared performance |
| C-53 | [Propellant catalogue and mission trade](USER_GUIDE.md) | 3 | Screening ranges with sources | not applicable | ranges, not predictions |
| C-54 | Line priming, column separation, two-phase feed | 6 | – | – | no primary source found |
| C-89 | [Whole expander engine from the maps of its parts](ENGINE_BALANCE.md) | 1 | NASA's program ROCETS with the same maps at one operating point; balance of enthalpy | yes, five operating points of a fired RL10A-3-3A: seven of ten quantities within 5 % at every point, speed 5 to 7 % and the pressures behind both pumps 8 to 15 % too low, so the declared limit is missed; the cooling tubes lose 35 to 60 % more pressure than calculated | closed expander with one turbine; steady; maps, resistances and discharge coefficient come from tests of the parts |

### Statistics and uncertainty

| Id | Capability | Class | Strongest evidence | Compared with measurement | Main limit |
|---|---|---|---|---|---|
| C-55 | [Monte Carlo and global sensitivity for independent inputs](PROPULSION_UNCERTAINTY.md) | 1 | Ishigami function and rocket equation inside 99 % bootstrap intervals; 95 % intervals hold the exact index in 93 to 96 % of 1500 analyses with 256 and 1024 rows; rank measures equal to OpenTURNS within 1.3e-15, Sobol totals equal up to the scaling variance | not applicable | independent inputs only |
| C-56 | [Hot-fire scale calibration](HOT_FIRE_CALIBRATION.md) | 1 | NIST 7.4.4 variance components reproduced; variance between engines and consensus equal to statsmodels within 1e-5; in 84,000 invented campaigns the 95 % interval holds 94.5 to 99.8 % of new engines for 3 to 20 engines | no measured campaign | two engines give no interval; with three it is two to four times as wide as the true spread |
| C-57 | [Constant model-discrepancy factor](MODEL_DISCREPANCY_TRANSFER.md) | 3 | Evidence bookkeeping; in 63,000 invented campaigns the 95 % interval holds 93.4 to 98.5 % of new validation cases for 3 to 20 cases | no measured campaign | constant inside a domain; checked with invented data only |
| C-58 | [Error of a model in an experiment that nobody has made, constant or changing over the domain](MODEL_ERRORS.md) | 1 | Equal to the full covariance matrix of all readings; in 1,500 invented campaigns with 3 to 8 experiments intervals for 90 % hold 86 to 99 % of new experiments | yes: critical flow of each of four liquids predicted from the other three, 212 of 218 values inside intervals for 90 %, score 44 % below that of the model alone | at least three experiments that are exchangeable; heat flux in a fourth chamber is uncertain by a factor of 0.5 to 1.7 because only three were compared |
| C-59 | [Sensitivity for dependent inputs](UNCERTAINTY_OF_RESULTS.md) | 1 | Shapley effects against the closed form of a linear model with three dependent normal inputs | not applicable | needs the separate package Uncertis, which has the same author |
| C-60 | [One uncertainty statement per result](UNCERTAINTY_OF_RESULTS.md) | 4 | Every record keeps numerical, parameter, measurement, data and model error apart; the first and the fourth are quantified for the main results | model error only where a comparison exists | many sources are marked unknown, and no total is formed |
| C-73 | [Derivatives of modes, neutral curves and cooling](ACOUSTIC_STABILITY.md) | 1 | Closed chambers exactly; twelve inputs of random chambers within 1e-6 and twelve inputs of cooled chambers within 1.5e-6 of differences of complete solutions | not applicable | a straight line: see the table of the guide for how far it carries; fin model of the wall only |
| C-78 | [Constrained optimisation whose limits hold in several scenarios](OPTIMISATION.md) | 1 | Published problems within 2e-6; conditions of an optimum on 80 random problems with derivatives on paper; same points as SciPy | not applicable | local optima; needs a model with derivatives |
| C-90 | [Do the known errors of the parts explain the measured whole?](ENGINE_BALANCE.md) | 1 | Every answer carries a proof in rational arithmetic; the block of YKN it came from | not applicable | results linear in the errors; the errors found need not be the true ones |

### Aerodynamics and flow benchmarks

| Id | Capability | Class | Strongest evidence | Compared with measurement | Main limit |
|---|---|---|---|---|---|
| C-61 | [Subsonic airfoils and wings](AERODYNAMICS_SUBSONIC.md) | 1 | Cylinder and Joukowski solutions; separate Hess-Smith code; Prandtl's equation solved in a second way | yes: section lift 14 % high (inviscid) | Anderson's figure shows an induced drag factor 22-47 % higher, that of a section slope of 5.0 instead of 2 pi; its source is not opened |
| C-62 | [Boundary layers, heating, entry](AEROTHERMODYNAMICS.md) | 1 | Blasius; NASA TN D-6945; NASA TP-2914 | not compared | no transition, no radiation |
| C-63 | [Launch-vehicle aerodynamics](LAUNCH_VEHICLE_AERODYNAMICS.md) | 1 | Barrowman relations, SP-8035 | yes: crossflow term 22-24 % above TR 1048 | coefficients of a vehicle are user data |
| C-64 | [Lid-driven cavity benchmark](CFD_CAVITY_BENCHMARK.md) | 1 | Ghia et al.; Botella and Peyret | not applicable | a benchmark, not a rocket model |
| C-65 | [Three-dimensional flow simulation, structural analysis, certification, TRL](TRL_ASSESSMENT.md) | 7 | – | – | outside the intended scope |

### Platform

| Id | Capability | Class | Strongest evidence | Compared with measurement | Main limit |
|---|---|---|---|---|---|
| C-66 | [HTTP contract and refusals](API.md) | 1 | Every field of every route attacked with wrong types and extreme numbers; 31,000 random pairs of extreme numbers | not applicable | pairs are sampled, three fields at once are not tried |
| C-67 | [Browser workbench](USER_GUIDE.md) | 3 | HTTP, HTML and script checks; 65 of 66 forms solved in a browser with their default values, the other needs a file | not applicable | other inputs than the defaults are not tried in a browser |
| C-68 | [Hand-over from one calculator to the next](DESIGN_CHAIN.md) | 1 | 22 steps between 11 calculators declared once and evaluated in Python and in the browser; both fill the same fields for 51 recorded inputs; units, unknown names, contradictions and cycles are refused | not applicable | one-way transfer; no iteration between two calculators |
| C-69 | [Workspaces and comparison of cases](USER_GUIDE.md) | 3 | Exact round trip, migration from versions 1 and 2, every case keeps the record of its result | not applicable | results are stored as plain numbers; the browser does not solve a stored case again by itself |
| C-70 | [Machine-readable model metadata](MODEL_REGISTRY.md) | 3 | Every route has a described model with revision, range and basis; enforced limits are tried in the tests; a changed source file needs a decision | not applicable | for most correlations the scatter is unknown and marked as unknown |
| C-71 | [Model registry, result provenance, knowledge graph](RESULT_RECORDS.md) | 3 | Records of all routes follow a schema; a stored answer is calculated again with the commit that has the same source files; claims name the tests that show them, and seven questions about a model are answered by command | not applicable | most tests are not tied to a claim; the program YKN that audits the claims is optional |
<!-- /evidence -->
