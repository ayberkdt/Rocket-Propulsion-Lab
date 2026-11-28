# Rocket Propulsion Lab

**A browser workbench and Python library for preliminary propulsion analysis.**

Calculate combustion equilibrium, nozzle flow, heat transfer and finite burns.
The workbench, JSON API and Python library use the same models and report inputs
and results in SI units.

[Quick start](#quick-start) · [Calculations](#calculations) · [Verification](#verification) · [Documentation](#documentation)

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
  <img src="docs/media/workbench-overview-dark.png" width="800" alt="Rocket Propulsion Lab workbench with a Mach-coloured nozzle contour, performance results and calculators grouped by discipline">
</p>

### Try it in Python

```python
from rocket_propulsion.compressible import calculate_isentropic

state = calculate_isentropic(mach=2.0, gamma=1.4)
print(f"Static / stagnation pressure = {state.pressure_total_ratio:.5f}")
```

This prints `Static / stagnation pressure = 0.12780`. The JSON API exposes the
same calculation at `POST /api/v1/isentropic`. [API reference](docs/API.md)

## Calculations

| Area | Capabilities |
| --- | --- |
| **Flow and nozzles** | Isentropic flow, shocks, Fanno and Rayleigh lines, variable-heat-capacity nozzle profiles, back-pressure effects, and Rao or method-of-characteristics contours. [Compressible flow](docs/COMPRESSIBLE_ADVANCED.md) |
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

The reference suite runs **538 cases** and makes **1,533 numerical comparisons**
when the NASA CEA executable is configured. Its sources include published
NASA and NACA tables, NIST laboratory data, and independent Cantera results.

| Evidence | What it checks |
| --- | --- |
| **Reference tables** | Compressible flow, atmospheric pressure, NASA9 heat capacity, and thermally perfect nitrogen flow. |
| **Independent solvers** | NASA CEA rocket performance across nine cases and gas equilibrium against Cantera across 12 matched-species cases. |
| **Laboratory measurements** | Low-pressure CO and CO₂ acoustic tests, compressed nitrogen observations, and published hot-fire heat-transfer comparisons. |

The reports retain units, numerical errors, acceptance limits, and available
measurement uncertainties. The experimental record also identifies model limits.
At about 100 MPa, the ideal-gas sound speed for nitrogen differed from the
measured value by up to 60.7%. The intended use is preliminary engineering
analysis. [Validation report](docs/VALIDATION_REPORT.md) · [Tolerance matrix](docs/TOLERANCES.md)

```sh
python -m scripts.vv --json verification/evidence.json --markdown verification/summary.md
```

Add `--require-external` to require an active NASA CEA command-line installation.
[Verification summary](verification/summary.md) · [GitHub Actions](https://github.com/ayberkdt/Rocket-Propulsion-Lab/actions/workflows/ci.yml)

## Documentation

| If you want to… | Read |
| --- | --- |
| Use the workbench or call the models | [User guide](docs/USER_GUIDE.md) · [API reference](docs/API.md) · [Python examples](examples/) |
| Trace equations or review model limits | [References](docs/REFERENCES.md) · [Gap analysis](docs/GAP_ANALYSIS.md) · [Verification evidence](docs/VALIDATION_REPORT.md) |
| Connect a trajectory or estimation tool | [Propagator bridge](docs/PROPAGATOR_PROPULSION_BRIDGE.md) · [Sidera provider](docs/SIDERA_PROPULSION_PROVIDER.md) |
| Explore the code or technical studies | [Architecture](docs/ARCHITECTURE.md) · [Documentation index](docs/README.md) · [Sentinel mission study (Turkish)](docs/missions/sentinel/README.md) |

## Licence

Copyright © 2026 Ayberk Demirkanat. All rights reserved. See [LICENSE](LICENSE)
for terms and third-party notices.
