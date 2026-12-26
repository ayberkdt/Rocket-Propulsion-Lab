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
```

```
delayed_boiling: 71959 kg/(m2 s), throat at 5.1 bar
boiling at once: 71843 kg/(m2 s)
```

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

## What is not in the model

- Losses: friction and the profile of the velocity belong in one nozzle coefficient. Gas at room temperature gave 0.96 to 0.98 in the nozzles of the reports.
- Size, length and roughness of the passage, dissolved gas and the history of the liquid. Long or rough passages move the flow towards equilibrium.
- A two-phase inlet. It is refused.

## References

- **NASA-TP-1484**: R. J. Simoneau and R. C. Hendricks, *Two-Phase Choked Flow of Cryogenic Fluids in Converging-Diverging Nozzles*, 1979: both models, measurements with
  nitrogen, methane and hydrogen. <https://ntrs.nasa.gov/citations/19790021297>
- **NASA-TN-D-8169**: R. C. Hendricks, R. J. Simoneau and R. F. Barrows, *Two-Phase Choked Flow of Subcooled Oxygen and Nitrogen*, 1976: measurements with oxygen.
  <https://ntrs.nasa.gov/citations/19760011288>
