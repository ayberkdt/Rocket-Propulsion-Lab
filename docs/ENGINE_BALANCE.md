# A whole engine from its parts, and what the errors of the parts explain

A chamber model can be right and a cooling model can be right, and the engine they form can still be wrong. This guide has two tools for that question. The first balances a closed expander engine: at which speed does the turbine deliver
the power that the pumps take, and what are the pressures then? The second asks whether the known errors of the parts are large enough to explain what was measured on the whole.

## The balance

Hydrogen is pumped, takes up heat in the cooling jacket, drives the turbine and burns in the chamber. The oxygen pump runs over a gear on the same shaft. Thrust and mixture ratio decide the chamber pressure and both flows; the balance
finds the speed.

```python
from rocket_propulsion.design.expander_engine import ExpanderEngine, FlowLine, PumpMap, TurbineMap, balance_expander_engine

# An invented engine of about 70 kN with two hydrogen stages.
hydrogen = PumpMap(tip_radius_m=0.09, flow_scale_m3=3.0e-4, head=[(0.02, 0.60), (0.06, 0.54)], efficiency=[(0.02, 0.50), (0.04, 0.60), (0.06, 0.58)])
oxygen = PumpMap(tip_radius_m=0.064, flow_scale_m3=1.5e-4, head=[(0.04, 0.52), (0.10, 0.44)], efficiency=[(0.04, 0.52), (0.07, 0.64), (0.10, 0.60)])
turbine = TurbineMap(mean_radius_m=0.075, efficiency=[(0.2, 0.52), (0.45, 0.73), (0.6, 0.72)], area_m2=[(1.0, [(0.2, 7.4e-4), (0.6, 7.4e-4)])], stages=2)
engine = ExpanderEngine((hydrogen, hydrogen), (oxygen,), turbine, oxidizer_speed_ratio=0.4,
                        pump_to_jacket=FlowLine.from_point(2.8e5, 2.76, 68.0), turbine_to_injector=FlowLine.from_point(2.9e5, 2.76, 4.6),
                        fuel_injector=FlowLine.from_point(4.3e5, 2.76, 4.4), oxidizer_injector=FlowLine.from_point(4.4e5, 13.9, 1090.0))
found = balance_expander_engine(engine, chamber_pressure_pa=3.28e6, fuel_flow_kg_s=2.76, oxidizer_flow_kg_s=13.9, fuel_tank=(21.4, 1.9e5),
                                oxidizer_tank=(97.0, 2.9e5), jacket=lambda flow, temperature, pressure: (2.95e6, 1.5e6), speed_range_rad_s=(1500.0, 5000.0))
print(f"{found.shaft_speed_rad_s * 9.5493:.0f} rev/min, turbine {found.turbine_power_w / 1e3:.0f} kW at an efficiency of {found.turbine_efficiency:.2f}")
print(f"{found.bypass_flow_kg_s / 2.76:.1%} of the hydrogen goes around the turbine")
for name in ("fuel pump discharge", "jacket outlet", "turbine inlet", "turbine exit", "fuel plenum", "oxidizer pump discharge"):
    place = found.stations[name]
    print(f"{name:24s}{place.pressure_pa / 1e5:6.1f} bar {place.temperature_k:6.1f} K")
```

```
31531 rev/min, turbine 542 kW at an efficiency of 0.73
3.5% of the hydrogen goes around the turbine
fuel pump discharge       72.9 bar   31.2 K
jacket outlet             55.1 bar  212.8 K
turbine inlet             55.1 bar  212.8 K
turbine exit              40.0 bar  200.9 K
fuel plenum               37.1 bar  200.9 K
oxidizer pump discharge   41.7 bar   99.2 K
```

`jacket` is any function of flow, inlet temperature and inlet pressure that gives the rise of the enthalpy and the pressure loss, so [the cooling march](REGENERATIVE_COOLING.md) or [the boundary layer](NOZZLE_BOUNDARY_LAYER.md) fits
in directly.

- **Pumps** are described by head over the square of the tip speed and by efficiency, both over the flow coefficient. The head is the work along the isentrope of the real fluid.
- **The turbine** has an efficiency over `u/c0` and an effective area. What it does not swallow goes around it. A negative bypass flow, with the warning `turbine_starved`, says that the engine cannot hold this chamber pressure.
- **Lines** lose pressure with the square of the flow over the density.
- Every map ends where its data end. A part that would leave its map makes a speed impossible, and `no_power_balance` says that no speed is left.

Start and shutdown, cavitation and heat from the lines are not part of it. The maps have to come from tests of the parts.

The form **Mission & system → System analysis → Expander engine** and the route `/api/v1/expander-engine` start with an engine like this one. **Regenerative cooling** hands them the heat and the pressure loss of a jacket with hydrogen.

## Do the known errors explain the whole?

Every part has an error that is known within bounds. With the slopes of the results over these errors, two questions have exact answers ([method](REFERENCES.md): FEELEY-2004-CONSISTENCY). How far can each result move? And which share of the
bounds is needed so that one set of errors gives all measured values?

```python
from rocket_propulsion.studies.consistency import PartError, WholeResult, explain, reach

parts = [PartError("heat", -0.30, 0.35), PartError("friction", -0.30, 0.30), PartError("pump efficiency", -0.04, 0.04)]
results = [WholeResult("speed", 11900.0, {"heat": 0.05, "friction": 0.09, "pump efficiency": -0.25}, measured=12700.0, tolerance=0.01),
           WholeResult("turbine temperature", 236.0, {"heat": 0.90, "friction": 0.01, "pump efficiency": -0.02}, measured=244.0, tolerance=0.01)]
for name, (low, high) in reach(parts, results).items():
    print(f"{name}: {low:.0f} to {high:.0f}")
answer = explain(parts, results)
print(f"smallest share of the bounds: {answer.share:.2f}")
print({name: round(value, 3) for name, value in answer.errors.items()})
print([name for name, _ in answer.decisive])
```

```
speed: 11281 to 12549
turbine temperature: 171 to 311
smallest share of the bounds: 1.47
{'heat': 0.043, 'friction': 0.441, 'pump efficiency': -0.059}
['speed not below the measured value', 'pump efficiency at least -4 %', 'friction at most +30 %', 'turbine temperature not above the measured value']
```

A share above one means that some bound is too narrow or that something is missing. The rows that decide it are named, with a proof in rational numbers behind them
([`linear_bounds.py`](../src/rocket_propulsion/core/linear_bounds.py)). The slopes are straight lines, so put the errors that come out into the full calculation once more. And errors that explain the measurements need not be the true ones.

## Checked against

- The state of the RL10A-3-3A that NASA calculated with its program ROCETS from the same maps ([NASA-TM-107318-BINDER](REFERENCES.md)): speed 0.9 % lower, pressures behind the pumps 0.5 and 1.5 % lower. That checks the arithmetic; it is
  no measurement.
- Energy and flow are conserved, and a balance with constant maps is solved by hand (`tests/test_expander_engine.py`).
- The range and the share against a linear program of SciPy on random cases (`tests/test_consistency.py`).

## Against a fired engine

Five operating points of one ground test of an RL10A-3-3A were calculated from the characteristics of its parts, with the heat from this library. Nothing was fitted. The limits were
[declared](../validation/rl10_engine/declaration.json) first: 5 % for every quantity and 10 % for the temperature in front of the turbine. **Seven of ten quantities hold at all points, and three do not:** the pressure behind both pumps
and the speed.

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

The cause is one part. The cooling tubes lose 35 to 60 % more pressure than calculated. With the measured loss the speed is within 3 % and the hydrogen pump within 2 %. The [report](../validation/rl10_engine/REPORT.md) shows how the
measurements themselves point to it.

## References

- **NASA-TM-107318-BINDER**: M. Binder, T. Tomsik and J. P. Veres, *RL10A-3-3A Rocket Engine Modeling Project*, NASA TM-107318, 1997. <https://ntrs.nasa.gov/citations/19970010379>
- **NASA-CR-190786-BINDER-1993**: M. Binder, *An RL10A-3-3A Rocket Engine Model Using the Rocket Engine Transient Simulator (ROCETS) Software*, NASA CR-190786, 1993. <https://ntrs.nasa.gov/citations/19950017370>
- **FEELEY-2004-CONSISTENCY** (bibliographic): R. Feeley and others, "Consistency of a Reaction Dataset", J. Phys. Chem. A 108, 2004. Not opened; the measure is derived in the module.
