# Registry of the models

Each of the <!-- evidence:model-count -->122<!-- /evidence --> models of the library has one JSON file in [`src/rocket_propulsion/models`](../src/rocket_propulsion/models). The file
is the only place where a statement about the model is written down. The metadata of the HTTP routes, the check of the
ranges, the [records](RESULT_RECORDS.md) and the table below read it.

```python
from rocket_propulsion.api.answers import answer
from rocket_propulsion.core.model_registry import compare_answers, compare_models, model

model("regen-chamber").ranges
compare_models(["nozzle", "nozzle-off-design", "nozzle-contour"])

case = {"area_ratio": 10, "gamma": 1.2, "chamber_pressure_pa": 7e6, "chamber_temperature_k": 3400,
        "throat_area_m2": 0.01, "ambient_pressure_pa": 1.1e6}
compare_answers([answer(f"/api/v1/{name}", case) for name in ("nozzle", "nozzle-off-design")], "thrust_n")
```

`compare_models` puts what the models resolve, their assumptions, ranges and evidence side by side. It gives no ranking: whether a
one-dimensional nozzle or a computed flow field is the better choice depends on the question.

`compare_answers` does the same with calculated values. For each model it gives the value, the errors that the model
states, the inputs outside its range, the evidence for this output and the assumptions that the other models do not share. Two
values that differ by more than the stated errors are reported as a `model_spread`. That is evidence of an error in at
least one of the models, not of uncertain inputs. In the example above a shock stands inside the nozzle, which only the second
model knows. Again there is no winner.

## A description

| Field | Content |
|---|---|
| `id`, `title`, `level` | Name for programs, name for people, and what the model resolves. The levels are no order of quality. |
| `revision`, `history` | A number that rises when equal inputs give other results, with the reason. It continues the version numbers used before 0.11: version 2.0 became revision 2, and version 1.3, the fourth state of its model, revision 4. |
| `equations` | Statement, source and place in the source. |
| `boundary_conditions`, `initial_conditions`, `constitutive_relations` | What closes the equations. |
| `assumptions` | Code and sentence. |
| `range` | Limits of inputs and derived quantities with unit and basis. An enforced limit refuses the request with the code `outside_declared_range`; the others give a warning. |
| `failure_modes` | What happens when something goes wrong. |
| `inputs`, `outputs`, `units` | Names, units and meaning. |
| `evidence` | Output, kind of evidence, statement, outcome and the file that shows it. |
| `uncertainty` | What is known about each source of error. |
| `references`, `depends_on`, `implementation`, `routes`, `guide`, `reviews`, `capability` | Links to [sources](REFERENCES.md), other models, code, pages and the [table of capabilities](CAPABILITIES.md). |

The schema is [`model.schema.json`](../src/rocket_propulsion/models/model.schema.json). `tests/test_model_registry.py` follows every link, compares
every enforced limit with the behaviour of the route, and checks that every route has a description.

## When a source file changes

[`sources.lock.json`](../src/rocket_propulsion/models/sources.lock.json) holds the files behind each model with their digest. They are found by
following the imports from the functions of the model. After a change the test fails until somebody decides:

```powershell
python -m scripts.model_revisions                                     # which models rest on changed files
python -m scripts.model_revisions --keep "clearer error message"      # the results stay
python -m scripts.model_revisions --raise regen-chamber "second-order march"
```

`--keep` runs the example request of every affected route and compares the numbers with
[`route_answers.json`](../verification/route_answers.json) by the [classes of equality](NUMERICAL_POLICY.md). It refuses when a number moved. Every decision is
stored in [`revisions.json`](../verification/revisions.json).

## All models

<!-- evidence:models -->
| Model | What it is | Resolves | Revision | Capability |
|---|---|---|---|---|
| [`acoustics-chamber-modes`](../src/rocket_propulsion/models/acoustics-chamber-modes.json) | [linear chamber modes with mean flow, layered gas, combustion, nozzle and absorbers](ACOUSTIC_STABILITY.md) | reduced order | 6 | C-40 |
| [`acoustics-limit-cycle`](../src/rocket_propulsion/models/acoustics-limit-cycle.json) | [longitudinal limit cycle from second-order gas dynamics](ACOUSTIC_STABILITY.md) | reduced order | 2 | C-45 |
| [`acoustics-neutral-curve`](../src/rocket_propulsion/models/acoustics-neutral-curve.json) | [linear chamber modes with mean flow, layered gas, combustion, nozzle and absorbers](ACOUSTIC_STABILITY.md) | reduced order | 8 | C-41 |
| [`acoustics-nozzle-admittance`](../src/rocket_propulsion/models/acoustics-nozzle-admittance.json) | [irrotational admittance of a choked converging nozzle](ACOUSTIC_STABILITY.md) | quasi 1d | 2 | C-39 |
| [`acoustics-spray-response`](../src/rocket_propulsion/models/acoustics-spray-response.json) | [response of an evaporating spray to a pressure oscillation, linear and at finite amplitude, from drops of every age](NONLINEAR_OSCILLATIONS.md) | reduced order | 1 | C-83 |
| [`acoustics-triggering`](../src/rocket_propulsion/models/acoustics-triggering.json) | [steady longitudinal oscillations with an amplitude-dependent response: branch, stability, turning point and the pulse that starts them](NONLINEAR_OSCILLATIONS.md) | reduced order | 1 | C-84 |
| [`airfoil`](../src/rocket_propulsion/models/airfoil.json) | [thin airfoil theory and lifting panel method](AERODYNAMICS_SUBSONIC.md) | reduced order | 1 | C-61 |
| [`burn-export-sidera`](../src/rocket_propulsion/models/burn-export-sidera.json) | [exact or explicitly reduced constant-burn Sidera adapter](SIDERA_PROPULSION_PROVIDER.md) | service | 2 | C-48 |
| [`burn-report`](../src/rocket_propulsion/models/burn-report.json) | [standalone propulsion-burn HTML report](PROPAGATOR_PROPULSION_BRIDGE.md) | service | 1 | C-48 |
| [`burn-simulate`](../src/rocket_propulsion/models/burn-simulate.json) | [standalone analytic constant/profiled propulsion burn](PROPAGATOR_PROPULSION_BRIDGE.md) | analytical | 1 | C-48 |
| [`case-comparison`](../src/rocket_propulsion/models/case-comparison.json) | [workspace scalar result comparison](USER_GUIDE.md) | service | 1 | C-69 |
| [`channel-wall-section`](../src/rocket_propulsion/models/channel-wall-section.json) | [two-dimensional conduction in the wall section of a cooled channel](REGENERATIVE_COOLING.md) | multidimensional | 1 | C-23 |
| [`characteristic-field`](../src/rocket_propulsion/models/characteristic-field.json) | [supersonic field between an axis and one wall by characteristics](MOC_FIELD_REVIEW.md) | multidimensional | 1 | C-08 |
| [`chemistry-capabilities`](../src/rocket_propulsion/models/chemistry-capabilities.json) | [chemistry provider capability registry](API.md) | service | 1 | C-66 |
| [`coaxial-flame`](../src/rocket_propulsion/models/coaxial-flame.json) | [length of the flame of a coaxial element from the entrainment of the outer stream](COAXIAL_FLAME.md) | reduced order | 1 | C-76 |
| [`combustion`](../src/rocket_propulsion/models/combustion.json) | [multi-inlet gas-phase equilibrium combustion](TOLERANCES.md) | lumped | 1 | C-12 |
| [`combustion-finite-rate`](../src/rocket_propulsion/models/combustion-finite-rate.json) | [homogeneous closed finite-rate ideal-gas reactor](FINITE_RATE_KINETICS.md) | lumped | 1 | C-16 |
| [`combustion-losses`](../src/rocket_propulsion/models/combustion-losses.json) | [JANNAF-style impulse loss chain with FAC and finite-rate kinetics](COMBUSTION_EFFICIENCY.md) | quasi 1d | 2 | C-16 |
| [`combustion-products`](../src/rocket_propulsion/models/combustion-products.json) | [equilibrium product composition and dissociation](COMBUSTION_EFFICIENCY.md) | quasi 1d | 2 | C-14 |
| [`combustion-stability`](../src/rocket_propulsion/models/combustion-stability.json) | [chamber acoustics and single-time-lag chugging (SP-194)](COMBUSTION_INSTABILITY.md) | analytical | 1 | C-38 |
| [`condensed-equilibrium`](../src/rocket_propulsion/models/condensed-equilibrium.json) | [equilibrium with pure condensed products](CONDENSED_EQUILIBRIUM.md) | lumped | 1 | C-13 |
| [`consistency-of-parts`](../src/rocket_propulsion/models/consistency-of-parts.json) | [whether bounded errors of the parts explain the measurements of the whole, with a proof](ENGINE_BALANCE.md) | statistical | 1 | C-90 |
| [`constrained-optimisation`](../src/rocket_propulsion/models/constrained-optimisation.json) | [constrained optimisation whose limits hold in several scenarios](OPTIMISATION.md) | service | 1 | C-78 |
| [`design-chamber-geometry`](../src/rocket_propulsion/models/design-chamber-geometry.json) | [cylindrical chamber with conical convergent from L*, contraction ratio and half-angle](DESIGN_CHAIN.md) | analytical | 1 | C-47 |
| [`design-feed-network`](../src/rocket_propulsion/models/design-feed-network.json) | [steady series liquid feed line closed against the injector pressure ledger](DESIGN_CHAIN.md) | quasi 1d | 1 | C-47 |
| [`design-injector-orifice`](../src/rocket_propulsion/models/design-injector-orifice.json) | [incompressible injector orifice hydraulics with whole-hole rounding](DESIGN_CHAIN.md) | analytical | 1 | C-47 |
| [`design-propellant-budget`](../src/rocket_propulsion/models/design-propellant-budget.json) | [propellant budget of one branch with explicit unresolved terms](DESIGN_CHAIN.md) | lumped | 1 | C-47 |
| [`design-tank-geometry`](../src/rocket_propulsion/models/design-tank-geometry.json) | [propellant tank volume and internal geometry (sphere, cylinder with spheroidal domes)](DESIGN_CHAIN.md) | analytical | 1 | C-47 |
| [`design-thrust-chamber`](../src/rocket_propulsion/models/design-thrust-chamber.json) | [thrust chamber from thrust, mixture and ideal performance](DESIGN_CHAIN.md) | lumped | 1 | C-47 |
| [`duct-flow`](../src/rocket_propulsion/models/duct-flow.json) | [perfect-gas Fanno or Rayleigh line](COMPRESSIBLE_ADVANCED.md) | analytical | 1 | C-01 |
| [`engine-cycle`](../src/rocket_propulsion/models/engine-cycle.json) | [preliminary engine-cycle component energy balance](CYCLE_COMPONENT_REVIEW.md) | lumped | 2 | C-51 |
| [`engine-operating-point`](../src/rocket_propulsion/models/engine-operating-point.json) | [constant propulsion operating-point provider](PROPAGATOR_PROPULSION_BRIDGE.md) | analytical | 1 | C-48 |
| [`entry`](../src/rocket_propulsion/models/entry.json) | [planar point-mass entry with Tauber stagnation heating](AEROTHERMODYNAMICS.md) | lumped | 1 | C-62 |
| [`equilibrium`](../src/rocket_propulsion/models/equilibrium.json) | [provider-neutral ideal-gas chemical equilibrium](TOLERANCES.md) | lumped | 2 | C-12 |
| [`equilibrium-transport`](../src/rocket_propulsion/models/equilibrium-transport.json) | [transport properties and thermodynamic derivatives of an equilibrium gas](TRANSPORT_AND_DERIVATIVES.md) | correlation | 1 | C-15 |
| [`expander-engine-balance`](../src/rocket_propulsion/models/expander-engine-balance.json) | [steady state of a closed expander engine from the maps of its pumps, turbine and lines](ENGINE_BALANCE.md) | lumped | 1 | C-89 |
| [`feed-coupled-stability`](../src/rocket_propulsion/models/feed-coupled-stability.json) | [chugging coupled to the feed system](COMBUSTION_INSTABILITY.md) | lumped | 1 | C-38 |
| [`flame-transfer-function`](../src/rocket_propulsion/models/flame-transfer-function.json) | [combustion response from a table of gain and phase](ACOUSTIC_STABILITY.md) | reduced order | 1 | C-43 |
| [`flat-plate`](../src/rocket_propulsion/models/flat-plate.json) | [reference-temperature and Van Driest II flat plate](AEROTHERMODYNAMICS.md) | correlation | 1 | C-62 |
| [`flow-boiling-burnout`](../src/rocket_propulsion/models/flow-boiling-burnout.json) | [burnout heat flux of ethanol and MMH in heated tubes](HEAT_CONVECTION.md) | correlation | 1 | C-29 |
| [`fluid-mixture`](../src/rocket_propulsion/models/fluid-mixture.json) | [mixtures of real fluids: one-phase states, bubble and dew points, and the split into two phases](FLUID_MIXTURES.md) | lumped | 1 | C-21 |
| [`frozen-gas-process`](../src/rocket_propulsion/models/frozen-gas-process.json) | [variable-cp adiabatic frozen ideal-gas process](NASA9_CATALOGUE_REVIEW.md) | lumped | 1 | C-11 |
| [`frozen-gas-state`](../src/rocket_propulsion/models/frozen-gas-state.json) | [NASA9 frozen ideal-gas state and response](NASA9_CATALOGUE_REVIEW.md) | analytical | 1 | C-11 |
| [`gas-radiation`](../src/rocket_propulsion/models/gas-radiation.json) | [gas radiation of water, carbon dioxide and soot by weighted grey gases](HEAT_RADIATION.md) | correlation | 1 | C-31 |
| [`heat-conduction`](../src/rocket_propulsion/models/heat-conduction.json) | [finite-volume transient conduction (theta method)](HEAT_CONDUCTION.md) | quasi 1d | 1 | C-22 |
| [`heat-convection`](../src/rocket_propulsion/models/heat-convection.json) | [internal forced-convection correlations with real-fluid properties](HEAT_CONVECTION.md) | correlation | 1 | C-24 |
| [`heat-radiation`](../src/rocket_propulsion/models/heat-radiation.json) | [gray diffuse enclosure and radiative equilibrium](HEAT_RADIATION.md) | lumped | 1 | C-30 |
| [`hydrogen-flamelet`](../src/rocket_propulsion/models/hydrogen-flamelet.json) | [flames of hydrogen over the mixture fraction with finite reaction rates, steady or from an unreacted mixture, and their extinction](TURBULENT_COMBUSTION.md) | reduced order | 1 | C-88 |
| [`ideal-gas`](../src/rocket_propulsion/models/ideal-gas.json) | [calorically perfect ideal gas](COMPRESSIBLE_ADVANCED.md) | analytical | 1 | C-01 |
| [`injection-flashing`](../src/rocket_propulsion/models/injection-flashing.json) | [flashing orifice flow: incompressible, equilibrium and nonequilibrium](INJECTOR_ELEMENTS.md) | lumped | 1 | C-33 |
| [`injection-gas-dome`](../src/rocket_propulsion/models/injection-gas-dome.json) | [flow of a gas injected from a dome through short annuli while the chamber pressure oscillates](SCREECH.md) | lumped | 1 | C-85 |
| [`injection-gas-post`](../src/rocket_propulsion/models/injection-gas-post.json) | [acoustics of gas posts with mean flow](INJECTOR_ELEMENTS.md) | quasi 1d | 1 | C-36 |
| [`injection-impinging`](../src/rocket_propulsion/models/injection-impinging.json) | [impinging jets: inviscid sheet, linear breakup, momentum balance](INJECTOR_ELEMENTS.md) | analytical | 1 | C-35 |
| [`injection-passage`](../src/rocket_propulsion/models/injection-passage.json) | [acoustics of injector passages](INJECTOR_ELEMENTS.md) | quasi 1d | 1 | C-36 |
| [`injection-plain-orifice`](../src/rocket_propulsion/models/injection-plain-orifice.json) | [plain orifice with cavitation and hydraulic flip](INJECTOR_ELEMENTS.md) | correlation | 1 | C-32 |
| [`injection-swirl`](../src/rocket_propulsion/models/injection-swirl.json) | [pressure-swirl injector: Abramovich flow and linear film dynamics](INJECTOR_ELEMENTS.md) | lumped | 1 | C-34 |
| [`integrations-sidera-capabilities`](../src/rocket_propulsion/models/integrations-sidera-capabilities.json) | [Sidera public finite-burn capability probe](HTTP_CAPABILITY_PROBE.md) | service | 2 | C-66 |
| [`isentropic`](../src/rocket_propulsion/models/isentropic.json) | [perfect-gas isentropic relations](COMPRESSIBLE_ADVANCED.md) | analytical | 1 | C-01 |
| [`isentropic-sweep`](../src/rocket_propulsion/models/isentropic-sweep.json) | [perfect-gas isentropic sweep](COMPRESSIBLE_ADVANCED.md) | analytical | 1 | C-01 |
| [`kit-water-replay`](../src/rocket_propulsion/models/kit-water-replay.json) | [Worked example: replay of KIT water and electrical heater records, aligned by timestamp](KIT_WATER_REPLAY.md) | quasi 1d | 16 | C-27 |
| [`kit-water-rig`](../src/rocket_propulsion/models/kit-water-rig.json) | [Worked example: KIT water tube with sector heating, radial and angular conduction](KIT_WATER_RIG.md) | quasi 1d | 2 | C-27 |
| [`kit-water-transient`](../src/rocket_propulsion/models/kit-water-transient.json) | [Worked example: KIT water tube, water advection and modal finite-volume nickel wall in time](KIT_WATER_RIG.md) | quasi 1d | 8 | C-27 |
| [`launch-vehicle-aero`](../src/rocket_propulsion/models/launch-vehicle-aero.json) | [slender-body, viscous crossflow and Barrowman drag build-up](LAUNCH_VEHICLE_AERODYNAMICS.md) | correlation | 1 | C-63 |
| [`loss-budget`](../src/rocket_propulsion/models/loss-budget.json) | [declared operating-basis factor ratios and first-order covariance proxy](COMBUSTION_EFFICIENCY.md) | lumped | 2 | C-51 |
| [`model-discrepancy`](../src/rocket_propulsion/models/model-discrepancy.json) | [model and flight discrepancy as a constant factor](MODEL_DISCREPANCY_TRANSFER.md) | statistical | 2 | C-57 |
| [`model-error`](../src/rocket_propulsion/models/model-error.json) | [error of a model in an experiment that nobody has made, from the experiments compared with it](MODEL_ERRORS.md) | statistical | 1 | C-58 |
| [`normal-shock`](../src/rocket_propulsion/models/normal-shock.json) | [perfect-gas normal shock](COMPRESSIBLE_ADVANCED.md) | analytical | 1 | C-01 |
| [`nozzle`](../src/rocket_propulsion/models/nozzle.json) | [ideal choked converging-diverging nozzle](COMPRESSIBLE_ADVANCED.md) | analytical | 1 | C-01 |
| [`nozzle-chemistry`](../src/rocket_propulsion/models/nozzle-chemistry.json) | [chemistry-calibrated off-design nozzle](COMPRESSIBLE_ADVANCED.md) | quasi 1d | 2 | C-04 |
| [`nozzle-contour`](../src/rocket_propulsion/models/nozzle-contour.json) | [multi-fidelity axisymmetric nozzle contour](NOZZLE_CONTOUR_FLOW.md) | multidimensional | 5 | C-06 |
| [`nozzle-flow`](../src/rocket_propulsion/models/nozzle-flow.json) | [thermally perfect quasi-one-dimensional nozzle flow](COMPRESSIBLE_ADVANCED.md) | quasi 1d | 1 | C-02 |
| [`nozzle-layer`](../src/rocket_propulsion/models/nozzle-layer.json) | [turbulent boundary layer along a cooled chamber and nozzle, from its differential equations](NOZZLE_BOUNDARY_LAYER.md) | multidimensional | 2 | C-75 |
| [`nozzle-off-design`](../src/rocket_propulsion/models/nozzle-off-design.json) | [perfect-gas back-pressure-driven C-D nozzle](COMPRESSIBLE_ADVANCED.md) | quasi 1d | 1 | C-04 |
| [`nozzle-separation`](../src/rocket_propulsion/models/nozzle-separation.json) | [criteria for flow separation in an overexpanded nozzle](VALIDATION_REPORT.md) | correlation | 1 | C-05 |
| [`nozzle-thermal`](../src/rocket_propulsion/models/nozzle-thermal.json) | [prescribed signed Bartz profile and optional experimental bulk coolant balance](BARTZ_REVIEW.md) | quasi 1d | 2 | C-25 |
| [`oblique-shock`](../src/rocket_propulsion/models/oblique-shock.json) | [theta-beta-M attached oblique shock](COMPRESSIBLE_ADVANCED.md) | analytical | 1 | C-01 |
| [`of-sweep`](../src/rocket_propulsion/models/of-sweep.json) | [experimental equilibrium chamber with frozen/equilibrium nozzle comparison](TOLERANCES.md) | quasi 1d | 2 | C-14 |
| [`pogo`](../src/rocket_propulsion/models/pogo.json) | [longitudinal oscillation of a vehicle with its feed lines, pumps and thrust](POGO.md) | reduced order | 1 | C-77 |
| [`polytropic`](../src/rocket_propulsion/models/polytropic.json) | [closed-system polytropic process](COMPRESSIBLE_ADVANCED.md) | lumped | 1 | C-01 |
| [`presumed-mixture-distribution`](../src/rocket_propulsion/models/presumed-mixture-distribution.json) | [means in a gas whose mixture fluctuates, with a beta distribution of the mixture fraction](TURBULENT_COMBUSTION.md) | statistical | 1 | C-87 |
| [`propagator-bridge`](../src/rocket_propulsion/models/propagator-bridge.json) | [force, mass flow and partial derivatives for orbit propagators](PROPAGATOR_PROPULSION_BRIDGE.md) | analytical | 1 | C-48 |
| [`propellant-critical-flow`](../src/rocket_propulsion/models/propellant-critical-flow.json) | [critical flow of a boiling propellant through a nozzle: equilibrium and delayed boiling](CRYOGENIC_CRITICAL_FLOW.md) | quasi 1d | 1 | C-81 |
| [`propellant-vaporization`](../src/rocket_propulsion/models/propellant-vaporization.json) | [Priem-Heidmann generalized length and TN 4219 c* efficiency](PROPELLANT_VAPORIZATION.md) | correlation | 1 | C-42 |
| [`propellants`](../src/rocket_propulsion/models/propellants.json) | [preliminary propellant screening catalog](USER_GUIDE.md) | service | 1 | C-53 |
| [`real-fluid`](../src/rocket_propulsion/models/real-fluid.json) | [reference Helmholtz equations of state](REAL_FLUIDS.md) | analytical | 1 | C-17 |
| [`regen-chamber`](../src/rocket_propulsion/models/regen-chamber.json) | [RTE-class coupled regenerative cooling march](REGENERATIVE_COOLING.md) | quasi 1d | 2 | C-26 |
| [`robust-cooling-channels`](../src/rocket_propulsion/models/robust-cooling-channels.json) | [cooling channels with the smallest loss of pressure for a band of the heat flux](OPTIMISATION.md) | quasi 1d | 1 | C-79 |
| [`rocket-equation`](../src/rocket_propulsion/models/rocket-equation.json) | [Tsiolkovsky ideal rocket equation](PROPAGATOR_PROPULSION_BRIDGE.md) | analytical | 2 | C-48 |
| [`rocket-performance`](../src/rocket_propulsion/models/rocket-performance.json) | [infinite-area-combustor rocket performance](TOLERANCES.md) | quasi 1d | 2 | C-14 |
| [`sass-mission`](../src/rocket_propulsion/models/sass-mission.json) | [cited preliminary spacecraft propulsion sizing and weighted trade](SASS_PROJECT_PREPARATION.md) | lumped | 1 | C-53 |
| [`species`](../src/rocket_propulsion/models/species.json) | [NASA Glenn thermodynamic species catalog](NASA9_CATALOGUE_REVIEW.md) | service | 1 | C-11 |
| [`staging`](../src/rocket_propulsion/models/staging.json) | [conditional finite-grid multi-stage initial-mass optimizer](CYCLE_COMPONENT_REVIEW.md) | analytical | 2 | C-51 |
| [`stagnation`](../src/rocket_propulsion/models/stagnation.json) | [perfect-gas static-to-stagnation state](COMPRESSIBLE_ADVANCED.md) | analytical | 1 | C-01 |
| [`supersonic-body`](../src/rocket_propulsion/models/supersonic-body.json) | [Taylor-Maccoll cone flow and shock-expansion theory](COMPRESSIBLE_ADVANCED.md) | quasi 1d | 1 | C-03 |
| [`thermal-properties`](../src/rocket_propulsion/models/thermal-properties.json) | [NASA Glenn variable-property ideal gas](NASA9_CATALOGUE_REVIEW.md) | analytical | 1 | C-11 |
| [`thermo-process`](../src/rocket_propulsion/models/thermo-process.json) | [efficiency-corrected compression or expansion](COMPRESSIBLE_ADVANCED.md) | lumped | 1 | C-01 |
| [`thrust`](../src/rocket_propulsion/models/thrust.json) | [steady rocket thrust equation](PROPAGATOR_PROPULSION_BRIDGE.md) | analytical | 2 | C-48 |
| [`transient-blowdown`](../src/rocket_propulsion/models/transient-blowdown.json) | [pressure-fed blowdown with mesh-converged tabulation](BLOWDOWN_MODEL.md) | lumped | 1 | C-49 |
| [`transient-calibration`](../src/rocket_propulsion/models/transient-calibration.json) | [one-way random-effects hot-fire scale calibration](HOT_FIRE_CALIBRATION.md) | statistical | 3 | C-56 |
| [`transient-electric`](../src/rocket_propulsion/models/transient-electric.json) | [power-limited electric propulsion with a discrete throttle path](ELECTRIC_PROPULSION.md) | lumped | 1 | C-52 |
| [`transient-feed-line`](../src/rocket_propulsion/models/transient-feed-line.json) | [lumped inertance/compliance feed line with regulated feed and engine](DYNAMIC_FEED_LINE.md) | lumped | 1 | C-49 |
| [`transient-pulse-mode`](../src/rocket_propulsion/models/transient-pulse-mode.json) | [pulse-mode thruster impulse-bit table with minimum-impulse-bit quantization](PULSE_MODE.md) | lumped | 1 | C-52 |
| [`transient-regulated-feed`](../src/rocket_propulsion/models/transient-regulated-feed.json) | [regulated single-node feed coupled to a pressure-dependent engine](REGULATED_FEED_DYNAMICS.md) | lumped | 1 | C-49 |
| [`transient-scenarios`](../src/rocket_propulsion/models/transient-scenarios.json) | [probability-weighted discrete engine-cluster scenarios](PROPULSION_SCENARIOS.md) | statistical | 1 | C-52 |
| [`transient-timeline`](../src/rocket_propulsion/models/transient-timeline.json) | [multi-burn propulsion timeline with discrete mass jettison](PROPULSION_TIMELINE.md) | analytical | 1 | C-48 |
| [`transient-uncertainty`](../src/rocket_propulsion/models/transient-uncertainty.json) | [seeded pressure-fed blowdown uncertainty ensemble](PROPULSION_UNCERTAINTY.md) | statistical | 2 | C-55 |
| [`transpiration-cooling`](../src/rocket_propulsion/models/transpiration-cooling.json) | [film-theory transpiration cooling with wall energy balance](TRANSPIRATION_COOLING.md) | correlation | 1 | C-28 |
| [`two-phase-band`](../src/rocket_propulsion/models/two-phase-band.json) | [conditional gas/particle exit-state scenarios with separated pressure thrust](COMBUSTION_EFFICIENCY.md) | lumped | 2 | C-51 |
| [`uncertainty`](../src/rocket_propulsion/models/uncertainty.json) | [seeded bounded uncertainty propagation](PROPULSION_UNCERTAINTY.md) | statistical | 3 | C-55 |
| [`variable-wall-layer`](../src/rocket_propulsion/models/variable-wall-layer.json) | [coupled variable-property laminar wall layer](WALL_TRANSPORT.md) | quasi 1d | 1 | C-18 |
| [`variable-wall-tube`](../src/rocket_propulsion/models/variable-wall-tube.json) | [smooth-tube momentum and energy march with local wall properties](WALL_TRANSPORT.md) | quasi 1d | 1 | C-18 |
| [`verification-cavity`](../src/rocket_propulsion/models/verification-cavity.json) | [2D incompressible square lid-driven cavity](CFD_CAVITY_BENCHMARK.md) | multidimensional | 9 | C-64 |
| [`wall-absorbers`](../src/rocket_propulsion/models/wall-absorbers.json) | [Helmholtz and quarter-wave absorber impedance](ACOUSTIC_STABILITY.md) | reduced order | 1 | C-72 |
| [`wall-life`](../src/rocket_propulsion/models/wall-life.json) | [number of firings that a cooled chamber wall survives: thermal strain, thinning, creep and fatigue together](WALL_LIFE.md) | lumped | 1 | C-82 |
| [`wall-transport`](../src/rocket_propulsion/models/wall-transport.json) | [NIST reference transport tables](WALL_TRANSPORT.md) | correlation | 1 | C-18 |
| [`water-equilibrium`](../src/rocket_propulsion/models/water-equilibrium.json) | [IAPWS-95 ordinary-water liquid-vapor equilibrium](WATER_EQUILIBRIUM.md) | analytical | 4 | C-19 |
| [`water-hammer`](../src/rocket_propulsion/models/water-hammer.json) | [water hammer in one pipe](DISTRIBUTED_FEED_DYNAMICS.md) | quasi 1d | 1 | C-50 |
| [`water-pressure-enthalpy`](../src/rocket_propulsion/models/water-pressure-enthalpy.json) | [IAPWS-95 ordinary-water pressure–enthalpy state](WATER_EQUILIBRIUM.md) | analytical | 1 | C-19 |
| [`water-pressure-entropy`](../src/rocket_propulsion/models/water-pressure-entropy.json) | [IAPWS-95 ordinary-water pressure–entropy state](WATER_EQUILIBRIUM.md) | analytical | 1 | C-19 |
| [`water-volume-energy`](../src/rocket_propulsion/models/water-volume-energy.json) | [IAPWS-95 ordinary-water volume–energy state](WATER_EQUILIBRIUM.md) | analytical | 1 | C-19 |
| [`wing`](../src/rocket_propulsion/models/wing.json) | [Prandtl lifting line (Glauert series)](AERODYNAMICS_SUBSONIC.md) | reduced order | 1 | C-61 |
| [`workspace`](../src/rocket_propulsion/models/workspace.json) | [versioned Rocket Propulsion Lab workspace schema](USER_GUIDE.md) | service | 3 | C-69 |
<!-- /evidence -->
