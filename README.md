# Rocket Propulsion Lab

**A browser workbench and Python library for preliminary propulsion analysis.**

Calculate combustion equilibrium, nozzle flow, injectors, combustion stability, heat
transfer and finite burns.
The workbench, JSON API and Python library use the same models and report inputs
and results in SI units.

[Quick start](#quick-start) · [See the flow](#see-the-flow) · [Calculations](#calculations) · [Verification](#verification) · [Documentation](#documentation)

## Quick start

On Windows, double-click [app.cmd](app.cmd) to launch the workbench.

On any platform with **Python 3.11 or later**, run these commands from the repository
root. The base installation has no third-party runtime dependencies.

```sh
python -m pip install -e .
rocket-propulsion --open
```

The workbench opens at [127.0.0.1:8765](http://127.0.0.1:8765) by default.
Use `--port` to choose a specific port.

<p align="center">
  <img src="docs/media/workbench-overview.png" width="800" alt="Workbench overview: a 3D Rao nozzle in vacuum with its plume, vacuum thrust and Isp, and calculators grouped by discipline">
</p>

### Try it in Python

```python
from rocket_propulsion.compressible import calculate_isentropic

state = calculate_isentropic(mach=2.0, gamma=1.4)
print(f"Static / stagnation pressure = {state.pressure_total_ratio:.5f}")
```

This prints `Static / stagnation pressure = 0.12780`. The JSON API exposes the
same calculation at `POST /api/v1/isentropic`. [API reference](docs/API.md)

## See the flow

The nozzle calculators draw the case in 3D while you type. Mach number, pressure and
temperature along the nozzle, the throat and exit state, the pressure regime and the
separation point come from the same quasi-1D isentropic model as the API; the tests check
that both agree. Jet angle, shock-cell length and the Mach disk come from plume models.
Walls and particle speed are schematic. The Model button in each view lists which layer
is which.

<p align="center">
  <img src="docs/media/anim-nozzle-flow.webp" width="800" alt="Animated 3D cutaway of an area-ratio-20 nozzle at sea level: tracers coloured by local Mach number accelerate through the throat; the overexpanded jet separates from the wall">
</p>

In the C-D nozzle calculator the view sits next to the inputs. Labels on the nozzle show the
chamber, throat and exit values, and the card above names what forms at this back pressure:

<p align="center">
  <img src="docs/media/workbench-nozzle-3d.png" width="800" alt="C-D nozzle calculator: chamber and geometry inputs beside the 3D flow view, which labels the chamber, throat (M = 1, 3.92 MPa, 41.0 kg/s) and exit (Mach 3.84) and reports that the flow separates at area ratio 17.2; below it, total thrust 106,030 N and Isp 263.9 s">
</p>

The off-design pane shows the plume at the back pressure you set. Below, the same nozzle
(Aₑ/A* = 20, p₀ = 7 MPa) at sea level, at 26.5 kPa (about 10 km) and in vacuum:

<p align="center">
  <img src="docs/media/scene-plume-altitudes.png" width="800" alt="Three 3D plume views of one nozzle: at sea level the overexpanded jet separates and shows shock diamonds (pe/pa 0.33); at 26.5 kPa it is slightly underexpanded (pe/pa 1.25); in vacuum the plume fans out wide">
</p>

| Off-design and altitude | About this model |
| --- | --- |
| <img src="docs/media/workbench-off-design.png" width="390" alt="Off-design nozzle pane: back-pressure inputs beside the 3D plume of the same nozzle, with the regime card and the plume results"> | <img src="docs/media/workbench-sources.png" width="390" alt="Off-design nozzle form with the About this model panel open: the method note, assumptions, the validity range and linked references"> |
| The plume at the back pressure you set: separation and shock cells at sea level, an expansion fan in near-vacuum. | Every form keeps its method note, assumptions, validity range and sources in one panel. References link to their entry in [docs/REFERENCES.md](docs/REFERENCES.md). |

3D views need WebGL 2. Without it the workbench keeps the 2D charts and says why.

## Calculations

| Area | Capabilities |
| --- | --- |
| **Flow and nozzles** | Isentropic flow, shocks, Fanno and Rayleigh lines, variable-heat-capacity nozzle profiles, back-pressure effects, and nozzle contours with the axisymmetric flow through them, the bell angles with the most thrust and export as STEP solids. [Compressible flow](docs/COMPRESSIBLE_ADVANCED.md) · [Contour flow](docs/NOZZLE_CONTOUR_FLOW.md) · [Exports](docs/EXPORTS.md) |
| **Injectors and stability** | Flows, throat and chamber for a thrust; plain, flashing, swirl and impinging elements, liquid passages and gas posts; the length of a coaxial flame; chamber acoustic modes with the cold propellant near the injector, nozzle damping, combustion response and absorbers; oscillations that only a push starts; Pogo of the vehicle. [Injector elements](docs/INJECTOR_ELEMENTS.md) · [Acoustic stability](docs/ACOUSTIC_STABILITY.md) · [Strong oscillations](docs/NONLINEAR_OSCILLATIONS.md) · [Coaxial flame](docs/COAXIAL_FLAME.md) · [Pogo](docs/POGO.md) |
| **Thermochemistry** | NASA9 species properties, gas equilibrium with six state constraints, multi-inlet combustion, optional NASA CEA, finite-rate reactors with Cantera, and hydrogen flames in an uneven mixture. [Thermochemistry guide](src/rocket_propulsion/thermochemistry/README.md) · [Flames](docs/TURBULENT_COMBUSTION.md) |
| **Heat transfer and fluids** | Chamber and nozzle heat loads from a formula or a solved boundary layer, regenerative and transpiration cooling, cooling channels that hold although the heat flux is uncertain, the life of a cooled wall, wall conduction, real fluids, blends of natural gas and choked flow of boiling propellants. [Boundary layer](docs/NOZZLE_BOUNDARY_LAYER.md) · [Regenerative cooling](docs/REGENERATIVE_COOLING.md) · [Channel design](docs/OPTIMISATION.md) · [Wall life](docs/WALL_LIFE.md) · [Real fluids](docs/REAL_FLUIDS.md) · [Blends](docs/FLUID_MIXTURES.md) · [Choked flow](docs/CRYOGENIC_CRITICAL_FLOW.md) |
| **Aerodynamics** | Airfoil and wing calculations, supersonic bodies, launch-vehicle aerodynamics, and entry heating. [Aerothermodynamics](docs/AEROTHERMODYNAMICS.md) |
| **Systems and finite burns** | Balance of an expander engine, feed dynamics, blowdown, electric and pulse propulsion, staging, uncertainty, the error of a model in the next experiment, and force and mass-flow models for orbit propagators. [Engine balance](docs/ENGINE_BALANCE.md) · [Model errors](docs/MODEL_ERRORS.md) · [Integration guide](docs/ASTRODYNAMICS_INTEGRATION.md) · [Regulated feed](docs/REGULATED_FEED_DYNAMICS.md) |

### Optional solvers

Install the NASA CEA Python package for rocket reference calculations and
Cantera for finite-rate gas reactors.

```sh
python -m pip install -e ".[cea,kinetics]"
```

The separate NASA CEA command-line adapter also accepts individual reactant
states and case-defined gas species. [CEA setup and input formats](docs/API.md#gas-phase-combustion)

## Verification

The last stored run of the reference catalogue holds
<!-- evidence:catalogue-rows -->542<!-- /evidence --> rows with
<!-- evidence:catalogue-comparisons -->1,553<!-- /evidence --> numerical comparisons.
<!-- evidence:catalogue-accepted -->342<!-- /evidence --> of the rows have an acceptance limit and
<!-- evidence:catalogue-failed -->0<!-- /evidence --> of these miss it. The other
<!-- evidence:catalogue-observed -->200<!-- /evidence --> are observations that show how large a known
difference is. [Reference run](docs/VALIDATION_REPORT.md#reference-verification-catalog)

Each of the <!-- evidence:capability-count -->90<!-- /evidence --> capabilities stands in one class. The
[table of capabilities](docs/CAPABILITIES.md) gives evidence, comparison with measurement and limit
for every one.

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

| Evidence | What it checks |
| --- | --- |
| **Reference tables** | Compressible flow, atmospheric pressure, NASA9 heat capacity, and thermally perfect nitrogen flow. |
| **Independent solvers** | NASA CEA and Cantera comparisons assess numerical agreement for the stated inputs and assumptions. |
| **Laboratory measurements** | Acoustic measurements, the KIT water-loop replay, and heat-transfer observations from published firings. Each comparison applies to its reported observable and configuration. |

### Comparisons with measurements

<!-- evidence:validation-count -->21<!-- /evidence --> comparisons follow [one protocol](validation/README.md). A declaration fixes which values are fitted, which are
predicted and how large the errors of the source are, before anything is calculated. An input that nobody knows, such as the
length of a flame before a firing, is varied over a range, and the range of the result is the prediction.

<!-- evidence:validation-summary -->
| Measured quantity | Values | Varied because nobody knows it | Computed against measured, %, median (range) | Error of the source stated | Outcome |
|---|---|---|---|---|---|
| First tangential mode of a combustor with LOX and hydrogen, three firings [↗](validation/bkd/REPORT.md) | 3 | length of the flame | +2.9 (-4.4 … +8.5) | no | not decidable |
| The same with natural gas, two firings [↗](validation/bkd/REPORT.md) | 2 | length of the flame | +11 (+0.3 … +29) | no | not decidable |
| The same five firings, length of the flame from one other firing [↗](validation/bkd/REPORT.md) | 5 | – | +0.0 (-3.3 … +2.8) | no | not decidable |
| Ratios of its higher tangential modes [↗](validation/bkd/REPORT.md) | 3 | length of the flame | -4.2 (-5.7 … -2.4) | no | not decidable |
| Frequency of a combustor with one element, at lengths of the post that were not fitted [↗](validation/cvrc/REPORT.md) | 8 | ten choices of the fitted lengths | -1.5 (-4.0 … +5.2) | no | not decidable |
| Growth rate of its oscillation there, related to 250 1/s [↗](validation/cvrc/REPORT.md) | 7 | ten choices of the fitted lengths | -7.1 (-75 … +56) | no | not decidable |
| Amplitude of its oscillation in the end, gas dynamics alone [↗](validation/cvrc_limit_cycle/REPORT.md) | 6 | – | +236 (+79 … +915) | no | not decidable |
| The same, burning rate that cannot become negative, chosen after the first result [↗](validation/cvrc_limit_cycle/REPORT.md) | 7 | – | +64 (+45 … +526) | no | not decidable |
| Hydrogen temperature at which an engine with 421 coaxial elements begins to screech, chamber model with the constants of one injector [↗](validation/nasa_screech/REPORT.md) | 63 | – | +68 (-30 … +184) | no | not decidable |
| Hydrogen velocity there for injectors with 157 to 992 elements, rule from that engine [↗](validation/nasa_screech_elements/REPORT.md) | 15 | injector that is not among those of the rule | +213 (-60 … +664) | no | not decidable |
| Mean temperature in a supersonic flame of hydrogen in hot air, steady flamelets with a presumed distribution of the mixture [↗](validation/supersonic_hydrogen_flame/REPORT.md) | 18 | scalar dissipation rate | +15 (-6.9 … +37) | yes | 2 consistent, 10 model error, 6 not decidable |
| The same, flamelets in time from the measured state in front of the flame, chosen after the first result [↗](validation/supersonic_hydrogen_flame/REPORT.md) | 18 | cause of the hydroxyl in the air | +1.8 (-37 … +18) | yes | 11 consistent, 7 not decidable |
| A whole expander engine, RL10A-3-3A, at five operating points, from the characteristics of its parts: chamber pressure [↗](validation/rl10_engine/REPORT.md) | 5 | – | +0.4 (-3.1 … +2.6) | no | not decidable |
| Its temperature in front of the turbine [↗](validation/rl10_engine/REPORT.md) | 5 | – | -3.2 (-30 … +28) | no | not decidable |
| Its speed [↗](validation/rl10_engine/REPORT.md) | 5 | – | -6.6 (-13 … +0.4) | no | not decidable |
| Pressure behind its fuel pump [↗](validation/rl10_engine/REPORT.md) | 5 | – | -10 (-22 … +2.5) | no | not decidable |
| Modes of a cold cylinder with 42 tubes, without a flame [↗](validation/cold_absorber/REPORT.md) | 76 | end correction of the tubes | +0.2 (-4.9 … +7.5) | no | not decidable |
| Resistance of a liner of narrow tubes [↗](validation/ct57/REPORT.md) | 12 | temperature of the air | +13 (-55 … +137) | no | not decidable |
| Heat load of a nozzle with heated air, turbulent flow, formula of Bartz [↗](validation/jpl_nozzle/REPORT.md) | 27 | – | +36 (+19 … +75) | yes | 26 model error, 1 not decidable |
| The same, boundary layer with the declared closure [↗](validation/jpl_nozzle_layer/REPORT.md) | 27 | – | +1.5 (-5.1 … +19) | yes | 15 consistent, 12 not decidable |
| The same, boundary layer with the default closure, chosen later [↗](validation/jpl_nozzle_layer/REPORT.md) | 27 | – | +5.6 (-12 … +44) | yes | 7 consistent, 7 model error, 13 not decidable |
| Pressure on its wall behind the throat, marched flow [↗](validation/jpl_nozzle/REPORT.md) | 55 | – | -1.2 (-7.0 … +4.4) | no | not decidable |
| Film coefficient in a chamber with LOX and hydrogen, cylinder, formula of Bartz [↗](validation/nasa_heat_sink/REPORT.md) | 5 | wall between the plugs | +18 (+6.5 … +31) | no | not decidable |
| The same at the throat [↗](validation/nasa_heat_sink/REPORT.md) | 5 | wall between the plugs | +39 (+11 … +63) | no | not decidable |
| Boundary layer with the declared closure, cylinder [↗](validation/nasa_heat_sink_layer/REPORT.md) | 5 | – | -35 (-39 … -27) | no | not decidable |
| The same at the throat [↗](validation/nasa_heat_sink_layer/REPORT.md) | 5 | – | +2.0 (-13 … +9.3) | no | not decidable |
| Boundary layer with the default closure, chosen later, cylinder [↗](validation/nasa_heat_sink_layer/REPORT.md) | 5 | – | +26 (+19 … +32) | no | not decidable |
| The same at the throat [↗](validation/nasa_heat_sink_layer/REPORT.md) | 5 | – | +18 (-2.6 … +32) | no | not decidable |
| Heat flux in a second such chamber with a very cold wall, better one of two declared closures [↗](validation/nasa_plug_chamber/REPORT.md) | 32 | – | -31 (-41 … -20) | no | not decidable |
| The same, default closure, chosen after this result [↗](validation/nasa_plug_chamber/REPORT.md) | 32 | – | -9.0 (-26 … +6.6) | no | not decidable |
| Length of the flame of one element with LOX and hydrogen [↗](validation/coaxial_flame/REPORT.md) | 6 | constant of the length | +4.1 (-23 … +94) | no | not decidable |
| The same with natural gas, shortened by oscillations [↗](validation/coaxial_flame/REPORT.md) | 3 | constant of the length | +638 (+495 … +918) | no | not decidable |
| First tangential mode of BKD with the computed flame [↗](validation/coaxial_flame/REPORT.md) | 2 | constant of the length | -1.0 (-4.2 … +2.1) | no | not decidable |
| Heat load of a dump-cooled engine with LOX and hydrogen [↗](validation/nasa_dump_cooled/REPORT.md) | 3 | wall temperature | +14 (-16 … +56) | no | not decidable |
| Pressure drop of a heated water tube [↗](validation/kit_water/REPORT.md) | 59 | heating power | +1.3 (-17 … +25) | yes | 26 consistent, 33 model error |
| Its wall temperature, related to the excess over the water [↗](validation/kit_water/REPORT.md) | 59 | heating power | +3.6 (-6.0 … +14) | no | not decidable |
| Critical flow of nitrogen, methane, hydrogen and oxygen through venturis, recommended model [↗](validation/cryogenic_choked_flow/REPORT.md) | 289 | nozzle coefficient and inlet state | +2.1 (-26 … +11) | yes | 146 consistent, 24 model error, 119 not decidable |
| Its throat pressure [↗](validation/cryogenic_choked_flow/REPORT.md) | 289 | inlet state | +2.6 (-91 … +72) | yes | 29 consistent, 88 model error, 172 not decidable |
| Density of liquid blends of methane, ethane, propane and nitrogen, 95 to 140 K [↗](validation/lng_density/REPORT.md) | 101 | – | -0.0 (-0.6 … +0.2) | yes | 85 consistent, 16 model error |
| Blends with at least 60 % methane, taken for pure methane [↗](validation/lng_density/REPORT.md) | 47 | – | -16 (-23 … -2.6) | yes | model error |
| Firings that a cooled cylinder survives, copper, NARloy-Z and Amzirc [↗](validation/cooled_cylinder_life/REPORT.md) | 17 | temperature drop, pressure difference and back side | -73 (-95 … +111) | no | not decidable |
| Critical flow of nitrous oxide, equilibrium model [↗](validation/nitrous_oxide/REPORT.md) | 1 | supply and discharge coefficient | -4.3 (-11 … +2.2) | yes | consistent |
| Its critical pressure drop [↗](validation/nitrous_oxide/REPORT.md) | 1 | supply and discharge coefficient | -28 (-30 … -26) | yes | model error |
<!-- /evidence -->

*Not decidable* means that the source states no error, so a difference cannot be called an error of the model. Six
weaknesses are visible all the same. The film coefficient of Bartz is too high in every experiment. The boundary layer takes a third too little heat into the
cold wall of a rocket chamber with either closure that was declared; the present default came after that and has not been tested blind. The flame of natural gas
is much shorter than computed. The higher tangential modes lie too close together. The growth rate of the oscillation cannot be right at both of the shortest posts. And the flow of flashing
nitrous oxide chokes later than computed.

<p align="center">
  <img src="docs/media/validation-first-tangential.png" width="700" alt="First tangential mode in five firings of the BKD: layered gas with flames of 0.3 to 0.7 chamber lengths lies between 4 percent below and 8 percent above the measured frequency with LOX and hydrogen and 0 to 29 percent above with LOX and natural gas; uniform hot gas lies 13 to 16 and 84 to 87 percent above">
</p>

The intended use is preliminary engineering analysis. Model confidence is
reported by observable, configuration and operating range.
[Evidence and limits](docs/VALIDATION_REPORT.md#what-the-evidence-establishes) · [Tolerance matrix](docs/TOLERANCES.md)

```sh
python -m scripts.vv --json verification/evidence.json --markdown verification/summary.md
```

Add `--require-external` to require an active NASA CEA command-line installation.
[Verification summary](verification/summary.md) · [GitHub Actions](https://github.com/ayberkdt/Rocket-Propulsion-Lab/actions/workflows/ci.yml)

## Documentation

| If you want to… | Read |
| --- | --- |
| Use the workbench or call the models | [User guide](docs/USER_GUIDE.md) · [API reference](docs/API.md) · [Python examples](examples/) |
| Trace equations or review model limits | [Capabilities](docs/CAPABILITIES.md) · [References](docs/REFERENCES.md) · [Gap analysis](docs/GAP_ANALYSIS.md) · [Verification evidence](docs/VALIDATION_REPORT.md) · [When two results are equal](docs/NUMERICAL_POLICY.md) |
| Connect a trajectory or estimation tool | [Propagator bridge](docs/PROPAGATOR_PROPULSION_BRIDGE.md) · [Sidera provider](docs/SIDERA_PROPULSION_PROVIDER.md) |
| Use the measurements themselves | [Digitised measurements as open data](data/README.md) |
| Contribute, cite a version or repeat its numbers | [Contributing](CONTRIBUTING.md) · [Citation file](CITATION.cff) · [Comparisons with measurements](validation/README.md) · [Benchmarks](benchmarks/README.md) |
| Explore the code or technical studies | [Architecture](docs/ARCHITECTURE.md) · [Documentation index](docs/README.md) · [Research questions](research/README.md) · [Sentinel mission study (Turkish)](docs/missions/sentinel/README.md) |

## Licence

Copyright © 2026 Ayberk Demirkanat. All rights reserved. See [LICENSE](LICENSE)
for terms and third-party notices.
