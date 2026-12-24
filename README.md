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
| **Flow and nozzles** | Isentropic flow, shocks, Fanno and Rayleigh lines, variable-heat-capacity nozzle profiles, back-pressure effects, and nozzle contours with the axisymmetric flow through them and the bell angles with the most thrust. [Compressible flow](docs/COMPRESSIBLE_ADVANCED.md) · [Contour flow](docs/NOZZLE_CONTOUR_FLOW.md) |
| **Injectors and stability** | Flows, throat and chamber for a thrust; plain, flashing, swirl and impinging elements, liquid passages and gas posts; chamber acoustic modes with the cold propellant near the injector, nozzle damping, combustion response and absorbers. [Injector elements](docs/INJECTOR_ELEMENTS.md) · [Acoustic stability](docs/ACOUSTIC_STABILITY.md) |
| **Thermochemistry** | NASA9 species properties, gas equilibrium with six state constraints, multi-inlet combustion, optional NASA CEA, and finite-rate reactors with Cantera. [Thermochemistry guide](src/rocket_propulsion/thermochemistry/README.md) |
| **Heat transfer and fluids** | Chamber and nozzle heat loads, regenerative and transpiration cooling, wall conduction, and real-fluid properties. [Regenerative cooling](docs/REGENERATIVE_COOLING.md) · [Real fluids](docs/REAL_FLUIDS.md) |
| **Aerodynamics** | Airfoil and wing calculations, supersonic bodies, launch-vehicle aerodynamics, and entry heating. [Aerothermodynamics](docs/AEROTHERMODYNAMICS.md) |
| **Systems and finite burns** | Feed dynamics, blowdown, electric and pulse propulsion, staging, uncertainty, and force and mass-flow models for orbit propagators. [Integration guide](docs/ASTRODYNAMICS_INTEGRATION.md) · [Regulated feed](docs/REGULATED_FEED_DYNAMICS.md) |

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

Each of the <!-- evidence:capability-count -->72<!-- /evidence --> capabilities stands in one class. The
[table of capabilities](docs/CAPABILITIES.md) gives evidence, comparison with measurement and limit
for every one.

<!-- evidence:capability-classes -->
| Class | Meaning | Capabilities |
|---|---|---|
| 1 | implemented and independently verified | 40 |
| 2 | implemented and experimentally validated within a declared domain | 1 |
| 3 | implemented with only internal consistency checks | 19 |
| 4 | partially implemented | 5 |
| 5 | theoretically documented but not implemented | 0 |
| 6 | missing | 6 |
| 7 | outside the intended scope | 1 |
<!-- /evidence -->

| Evidence | What it checks |
| --- | --- |
| **Reference tables** | Compressible flow, atmospheric pressure, NASA9 heat capacity, and thermally perfect nitrogen flow. |
| **Independent solvers** | NASA CEA and Cantera comparisons assess numerical agreement for the stated inputs and assumptions. |
| **Laboratory measurements** | Acoustic measurements, the KIT water-loop replay, and heat-transfer observations from published firings. Each comparison applies to its reported observable and configuration. |

### Combustion stability against firings

The chamber acoustics are compared with two research combustors that were fired and
oscillated: the BKD of DLR Lampoldshausen and the CVRC of Purdue University. For the BKD every
setting is the default of the workbench. For the CVRC three numbers were set on two post
lengths, and the other three lengths are predicted.

<!-- evidence:firing-summary -->
| Fired combustor | Quantity | Measured | Computed | Difference | With flames of 0.3 to 0.7 chamber lengths |
|---|---|---|---|---|---|
| BKD, LOX/H₂ | first tangential mode, three load points | 10.80, 10.26, 10.40 kHz | 10.86, 10.55, 10.73 kHz | +1, +3, +3 % | -4 to +8 % |
| BKD, LOX/natural gas | first tangential mode, two tests | 4.70, 5.00 kHz | 5.23, 5.55 kHz | +11, +11 % | +0 to +29 % |
| BKD, LOX/H₂ | frequency ratios 2T/1T, 3T/2T, 4T/3T | 1.618, 1.362, 1.249 | 1.534, 1.304, 1.216 | -5, -4, -3 % | -6 to -2 % |
| BKD, LOX/H₂ | decay rate of the first tangential mode, load point like LP1 | 2124–2287 1/s | 1830 1/s | -17 % | -40 to +16 % |
| BKD, LOX/H₂ | the same at LP1, where the mode is not isolated | 200 1/s | 1830 1/s | +815 % | +567 to +1178 % |
| CVRC, H₂O₂/CH₄ | growth rate, 190.5 mm post (predicted) | none seen | 36 1/s | +36 1/s | – |
| CVRC, H₂O₂/CH₄ | growth rate, 101.6 mm post (predicted) | 179–318 1/s | 133 1/s | -115 1/s | – |
| CVRC, H₂O₂/CH₄ | growth rate, 95.3 mm post (predicted) | 37 1/s | 23 1/s | -14 1/s | – |
<!-- /evidence -->

*Computed* holds for a flame of half the chamber length, the default. The length of a flame is not
known before a firing, so the last column is what the model predicts. With uniform hot gas instead
of cold fuel near the injector, the first row is 13 to 16 % too high and the second 84 to 87 %.

Not everything agrees. The higher tangential modes lie too close together, the growth rate at
101.6 mm is half the measured one, and the two measured decay rates of the first tangential mode
contradict each other, so they do not confirm the computed damping.
[Full table, sources and limits](docs/ACOUSTIC_STABILITY.md#combustors-that-were-fired)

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
| Contribute, cite a version or repeat its numbers | [Contributing](CONTRIBUTING.md) · [Citation file](CITATION.cff) · [Comparisons with measurements](validation/README.md) · [Benchmarks](benchmarks/README.md) |
| Explore the code or technical studies | [Architecture](docs/ARCHITECTURE.md) · [Documentation index](docs/README.md) · [Sentinel mission study (Turkish)](docs/missions/sentinel/README.md) |

## Licence

Copyright © 2026 Ayberk Demirkanat. All rights reserved. See [LICENSE](LICENSE)
for terms and third-party notices.
