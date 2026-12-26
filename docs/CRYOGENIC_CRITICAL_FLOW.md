# Critical flow of a boiling propellant

A liquid that expands in a venturi, a rounded orifice or a leak starts to boil on the way. The flow then chokes, at a velocity far below the
speed of sound of the liquid, and the back pressure no longer changes it. Feed systems use this to hold a flow constant, and a leak or an
injector that is started with warm propellant meets it without wanting it.

```python
from rocket_propulsion.thermodynamics.critical_flow import critical_flow
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

flow = critical_flow(reference_fluid("oxygen"), temperature_k=110.0, pressure_pa=3.0e6)
print(f"{flow.recommended}: {flow.best.mass_flux_kg_m2_s:.0f} kg/(m2 s), throat at {flow.best.pressure_pa / 1e5:.1f} bar")
print(f"boiling at once: {flow.equilibrium.mass_flux_kg_m2_s:.0f} kg/(m2 s)")
print(f"a venturi would show {flow.measured_range.median:.0f}, with 90 % between {flow.measured_range.lower:.0f} and {flow.measured_range.upper:.0f}")
```

```
delayed_boiling: 71959 kg/(m2 s), throat at 5.1 bar
boiling at once: 71843 kg/(m2 s)
a venturi would show 67953, with 90 % between 62949 and 73378
```

The form **Thermodynamics → Real fluids → Choked flow** and the route `/api/v1/propellant-critical-flow` start with liquid oxygen and draw the flow over the pressure in front of the throat.

## The two limits

Everything happens on the isentrope of the inlet, with the equation of state of the fluid. How fast the vapor forms decides between two limits:

| Limit | Idea | Condition at the throat |
|---|---|---|
| Equilibrium | Liquid and vapor share velocity and temperature at every pressure. | `G² = −1/(∂v/∂p)ₛ`. The speed of sound drops by an order of magnitude where the first bubble appears, so a strongly subcooled liquid chokes exactly there. |
| Delayed boiling | The liquid reaches the throat without having boiled. The rate at which vapor would form there limits the flow. | `G² = (s_g − s_l) / (N (v_g − v_l) ds_l/dp)` with `N = min(x_e/0.14, 1)` |

The second is the model of Henry and Fauske as [NASA-TP-1484](REFERENCES.md) changed it for subcooled liquids: `v_l`, `s_g` and `s_l` belong to the
pressure at which the isentrope meets the saturated liquid, the vapor volume, the slope and the equilibrium quality `x_e` to the throat pressure.
The report prints a minus sign in front of its Eq. (A22), which would make `G²` negative; the text and its results show that none belongs there.

The authors recommend delayed boiling below the critical temperature and equilibrium above it. The library follows them and always returns both.

Next to the critical point the flux of the equilibrium flow can fall by less than half a per cent behind the first bubble and rise again. The
library then takes the larger maximum, as an independent search for the largest flux does.

## Against measurements

NASA measured 289 choked flows of nitrogen, methane, hydrogen and oxygen in smooth venturis. The comparison was [declared](../validation/cryogenic_choked_flow/declaration.json) before the calculation; the
[report](../validation/cryogenic_choked_flow/REPORT.md) has every number.

- **Subcooled liquid and supercritical fluid: good.** While the pressure at which boiling can begin stays below 0.6 of the inlet pressure, all 189 liquid runs lie within 8.3 %.
- **Liquid close to saturation: not good.** There 18 of 38 runs miss by more than 10 %, with up to 20 % more flow than calculated. The liquid passes the throat superheated and boils later than the model
  says. The answer then carries the warning `close_to_saturation`. For a venturi that controls a flow this side is the unsafe one if too much propellant does harm.
- **Throat pressure: not predicted.** It may be wrong by a factor of 1.7. Do not use it to judge cavitation damage or to place a pressure tap.
- **The error can be predicted.** It changes with the closeness to saturation in the same way for all four fluids. `measured_range` applies it: the mass flux that a smooth venturi of this size would show, with an interval
  for 90 %. When a fluid was left out and predicted from the other three, 97 % of its values lay inside ([how](MODEL_ERRORS.md#critical-flow-of-a-fifth-liquid)).
- The declared limit, 95 % of the runs of each fluid within 10 %, holds for methane and hydrogen and fails for nitrogen and oxygen.

## What is not in the model

- Losses: friction and the profile of the velocity belong in one nozzle coefficient. Gas at room temperature gave 0.96 to 0.98 in the nozzles of the reports.
- Size, length and roughness of the passage, dissolved gas and the history of the liquid. Long or rough passages move the flow towards equilibrium.
- A two-phase inlet. It is refused.

## References

- **NASA-TP-1484**: R. J. Simoneau and R. C. Hendricks, *Two-Phase Choked Flow of Cryogenic Fluids in Converging-Diverging Nozzles*, 1979: both models, measurements with
  nitrogen, methane and hydrogen. <https://ntrs.nasa.gov/citations/19790021297>
- **NASA-TN-D-8169**: R. C. Hendricks, R. J. Simoneau and R. F. Barrows, *Two-Phase Choked Flow of Subcooled Oxygen and Nitrogen*, 1976: measurements with oxygen.
  <https://ntrs.nasa.gov/citations/19760011288>
