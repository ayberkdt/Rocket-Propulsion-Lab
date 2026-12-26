# Turbulent combustion: a mixture that fluctuates, reactions that take time

The equilibrium solver takes one mixture and lets it react to the end. In a chamber the mixture at a place changes all the time, and fresh gas is stirred into the flame while it burns. This page has the two corrections: averages
over a fluctuating mixture, and flames with finite reaction rates that can go out. Both are compared with a measured supersonic flame, and both miss a part of it.

| Module | Answer |
|---|---|
| `thermochemistry.presumed_pdf` | average of any quantity when mean and variance of the mixture are known |
| `thermochemistry.flamelets` | temperature and composition over the mixture: unreacted, in equilibrium, in a steady flame, in a flame that has burned for a given time; the mixing rate at which a flame goes out |

## A mixture that fluctuates

The mixture fraction `Z` is the mass that came from the fuel over all mass. The mean of a quantity `phi(Z)` is its integral over the distribution of `Z`, not its value at the mean. The shape of the distribution is presumed: a beta distribution
with the given mean and variance [PETERS-1984-FLAMELETS] [DLMF-8.17]. Between places where `phi` is known it is taken as linear, and then the integral is exact.

An example without any flame. Streams of different mixture that burn side by side and leave through one throat at one pressure need the areas `y_i m c*_i/p_c` for their shares `y_i` of the mass, so the characteristic velocity
of the whole is the average of the `c*_i` over the mass. For hydrogen and oxygen at 70 bar and a mixture ratio of 6:

```python
from rocket_propulsion.thermochemistry.combustion_efficiency import cea_characteristic_velocity_function
from rocket_propulsion.thermochemistry.presumed_pdf import MixtureDistribution

velocity, _ = cea_characteristic_velocity_function(propellant_pair="LOX_LH2", chamber_pressure_pa=7e6, area_ratio=1.5)
ratios = [40.0, 25.0, 16.0, 12.0, 10.0, 8.5, 7.5, 6.5, 6.0, 5.5, 5.0, 4.5, 4.0, 3.5, 3.0, 2.5, 2.0, 1.5]
places = [0.0, *(1.0 / (1.0 + ratio) for ratio in ratios), 1.0]
values = [400.0, *(velocity(ratio) for ratio in ratios), 1600.0]  # cold oxygen and cold hydrogen at the ends
mean = 1.0 / 7.0
for deviation in (0.0, 0.01, 0.03, 0.05):
    average = MixtureDistribution(mean, deviation**2).average(places, values)
    print(f"standard deviation {deviation:.2f}: c* {average:.0f} m/s, {100 * (average / velocity(6.0) - 1):+.1f} %")
```

```
standard deviation 0.00: c* 2305 m/s, +0.0 %
standard deviation 0.01: c* 2300 m/s, -0.2 %
standard deviation 0.03: c* 2272 m/s, -1.4 %
standard deviation 0.05: c* 2223 m/s, -3.5 %
```

The fluctuation itself has to come from a measurement or a flow calculation. The library has no model for it, and nobody has published one for the inside of a rocket chamber that could be tested here.

## A flame that is stirred

If a flame is thin, temperature and composition across it depend on the mixture fraction and the time alone. Put `Y_k(Z, t)` into the balance of a species, subtract the balance of `Z`, which has no source, and with equal
diffusion of all species and heat this is left [PETERS-1984-FLAMELETS]:

```
dY_k/dt = chi/2 d2Y_k/dZ2 + W_k w_k/rho,   chi = 2 D |grad Z|^2
```

Enthalpy and elements have no source and stay on straight lines between the two streams. `chi`, the scalar dissipation rate in 1/s, is the only thing the flame knows of the flow. Over `Z` it is taken as in a layer between two opposed streams,
`chi = chi_st exp(2 e(Z_st)^2 - 2 e(Z)^2)` with `e(Z) = erfc^-1(2 Z)`, or as the caller gives it. The reactions are those of hydrogen and oxygen in GRI-Mech 3.0 with nitrogen as third body [GRI-MECH-3.0].

How far from equilibrium is a rocket flame of hydrogen? And when does a flame in air go out?

```python
from rocket_propulsion.core.errors import ConvergenceError
from rocket_propulsion.thermochemistry.flamelets import GasStreams, equilibrium_profile, extinction, flamelet

rocket = GasStreams({"H2": 1.0}, 300.0, {"O2": 1.0}, 300.0, 7e6)
air = GasStreams({"H2": 1.0}, 300.0, {"O2": 0.21, "N2": 0.79}, 300.0, 101325.0)
for name, streams, rates in (("oxygen, 70 bar", rocket, (1e3, 1e5)), ("air, 1 atm", air, (1.0, 100.0))):
    print(f"{name}: equilibrium {equilibrium_profile(streams).highest_temperature_k:.0f} K", end="")
    for rate in rates:
        print(f", {rate:g} 1/s {flamelet(streams, rate).highest_temperature_k:.0f} K", end="")
    print()
end = extinction(air)
print(f"in air the flame goes out at {end.stoichiometric_dissipation_1_s:.0f} 1/s and {end.temperature_k:.0f} K")
try:
    flamelet(air, 1.05 * end.stoichiometric_dissipation_1_s)
except ConvergenceError as problem:
    print(problem.code)
```

```
oxygen, 70 bar: equilibrium 3678 K, 1000 1/s 3676 K, 100000 1/s 3563 K
air, 1 atm: equilibrium 2400 K, 1 1/s 2182 K, 100 1/s 1496 K
in air the flame goes out at 153 1/s and 1310 K
flame_out
```

A rate of 1e5 1/s means that the gas mixes within ten microseconds, and even then the flame at 70 bar loses only 3 % of its temperature: in a kilogram of gas, reactions between two molecules run faster in proportion to the pressure. For a hydrogen
engine the fluctuation of the mixture matters more than the rate of the reactions. In air at 1 atm the flame is 200 K below equilibrium at 1 1/s already.

The form **Combustion → Products and efficiency → Fluctuating flame** and the route `/api/v1/fluctuating-flame` show both steps for hydrogen with oxygen or air.

## Gas that has to ignite by itself

Close to an injector less time has passed than the reactions need. `flamelet_history` starts with the unreacted mixture and follows it. Hydrogen in air of 1250 K, with the traces of hydroxyl that hot combustion gas often has and without:

```python
from rocket_propulsion.thermochemistry.flamelets import flamelet_history

times = (1e-5, 3e-5, 1e-4)
for hydroxyl in (0.0, 0.001):
    hot = GasStreams({"H2": 1.0}, 545.0, {"O2": 0.201, "N2": 0.544 - hydroxyl, "H2O": 0.255, "OH": hydroxyl}, 1250.0, 107e3)
    found = flamelet_history(hot, 0.5, times, count=41, tolerance=0.03)
    print(f"hydroxyl {hydroxyl}: " + ", ".join(f"{1e6 * time:.0f} us {profile.highest_temperature_k:.0f} K" for time, profile in zip(times, found, strict=True)))
```

```
hydroxyl 0.0: 10 us 1250 K, 30 us 1250 K, 100 us 1742 K
hydroxyl 0.001: 10 us 1253 K, 30 us 1912 K, 100 us 2441 K
```

One molecule of hydroxyl in a thousand shortens the delay by a factor of several. Whoever calculates ignition with hot gas must know its radicals.

## How the solution was checked

| Check | Result |
|---|---|
| Averages over the distribution against numerical integration, and exact cases with two streams and with a uniform mixture | `tests/test_presumed_pdf.py` |
| Flame in air against Cantera's counterflow flame, which solves momentum and all balances over a length, with the same data | 2170.6 K and 2171.4 K, the latter extrapolated over four grids; peaks of OH, H, O, HO2 and H2O within about 1 % |
| Gas that does not mix against Cantera's reactors, 1250 K with hydroxyl | temperature within 0.1 % at every place |
| Turning point of the steady states, found with a given temperature, against flames that settle in time | 3 % below it burns, 3 % above it goes out |
| Reactions with nitrogen against Cantera's own copy of the mechanism | `tests/test_flamelets_cantera.py` |

These are checks of the solution. Whether the equations describe a flame is another question.

## Against a supersonic flame

NASA measured a jet of hydrogen at the speed of sound in hot, wet air at Mach 2, with single laser shots that give temperature and five species at the same instant [NASA-CR-189544-CHENG-1991]. So mean and fluctuation of the mixture are known at every
place, and nothing has to be fitted. Declared before the calculation: a model holds if the mean temperature lies within 10 % and the mean water fraction within 0.05 at 80 % of the places.

<!-- evidence:flame-models -->
| x/D | Part | State | Temperature within 10 % | Water within 0.05 |
|---|---|---|---|---|
| 0.85 and 10.8 | in front of the flame | unreacted mixture | 6 of 11 | 11 of 11 |
| 0.85 and 10.8 | in front of the flame | unreacted mixture, no fluctuation | 6 of 11 | 11 of 11 |
| 21.5 | its base | unreacted mixture | 0 of 7 | 3 of 7 |
| 21.5 | its base | equilibrium | 3 of 7 | 4 of 7 |
| 21.5 | its base | steady flamelet | 3 of 7 | 4 of 7 |
| 21.5 | its base | flamelet in time | 2 of 7 | 6 of 7 |
| 21.5 | its base | the same without hydroxyl in the air | 0 of 7 | 3 of 7 |
| 32.3 and 43.1 | in the flame | equilibrium | 6 of 18 | 13 of 18 |
| 32.3 and 43.1 | in the flame | steady flamelet | 7 of 18 | 14 of 18 |
| 32.3 and 43.1 | in the flame | flamelet in time | 13 of 18 | 13 of 18 |
| 32.3 and 43.1 | in the flame | the same without hydroxyl in the air | 0 of 18 | 2 of 18 |
| 32.3 and 43.1 | in the flame | equilibrium, no fluctuation | 5 of 18 | 11 of 18 |
| 64.7 and 86.1 | ambient air has come in | equilibrium | 8 of 9 | 6 of 9 |
| 64.7 and 86.1 | ambient air has come in | steady flamelet | 8 of 9 | 6 of 9 |
| 64.7 and 86.1 | ambient air has come in | flamelet in time | 7 of 9 | 6 of 9 |
| 64.7 and 86.1 | ambient air has come in | the same without hydroxyl in the air | 5 of 9 | 5 of 9 |
<!-- /evidence -->

- **Where nothing has reacted yet, the averages give the composition**: water is right at all 11 places. The temperature is within 10 % at six of them.
- **Equilibrium and steady flames are too hot**, by up to 600 K, and fail the limit. The stirring is slow, below 7 1/s everywhere, so it does not explain the difference.
- **The gas has not had the time to burn.** It gets from the nozzle to these places in about 50 to 65 microseconds. A flamelet that starts with the last profile in front of the flame and takes along the hydroxyl measured there has 13 of 18 temperatures within 10 %. Without
  the hydroxyl it has none. This third state was added after the first result had been seen, so it explains the flame and does not test the model. It misses the declared 80 % as well.
- Where the hydroxyl in front of the flame comes from is open. At the nozzle there was none, and the authors hold an ignition by shock waves for its likeliest cause.

The [report](../validation/supersonic_hydrogen_flame/REPORT.md) has every place, the [data](../data/supersonic_hydrogen_flame.csv) are open.

## Limits

- Hydrogen, oxygen, nitrogen and water, gases of 300 K or more. No drops: the oxygen of an engine enters as a liquid, and [spray models](INJECTOR_ELEMENTS.md) give its vapor first.
- Equal diffusion. Hydrogen diffuses several times faster than heat, so laminar and weakly turbulent flames differ near the stoichiometric mixture.
- Mean, variance and mixing rate are inputs. Without them there is no answer, and for a rocket chamber they are not known.
- No measurement in a rocket chamber tests this page. Its validation is one flame at atmospheric pressure, and there the steady flames failed.

## References

- PETERS-1984-FLAMELETS: N. Peters, "Laminar Diffusion Flamelet Models in Non-Premixed Turbulent Combustion", Progress in Energy and Combustion Science 10, 319-339, 1984 (bibliographic; the equation is derived above)
- DLMF-8.17: incomplete beta functions, <https://dlmf.nist.gov/8.17>
- GRI-MECH-3.0: reactions, <http://combustion.berkeley.edu/gri-mech/version30/text30.html>
- NASA-CR-189544-CHENG-1991: supersonic flame, <https://ntrs.nasa.gov/citations/19920006781>
