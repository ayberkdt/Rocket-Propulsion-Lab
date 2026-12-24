# Steady design chain

`rocket_propulsion.design` sizes one engine branch in steady state from stated
inputs only: flows, throat and chamber for a thrust, injector orifices, a
cylindrical chamber with a conical convergent, propellant tanks, the propellant
budget and the series feed line closed against the injector pressure ledger. All
relations except those of `thrust_chamber` are adapted from
RocketForge (MIT licence; notice in `LICENSE`), commit
`5e769dca4fd09a5ae708e0874583974982d9686c`, and rewritten to the conventions of
this package.

Three rules hold in every module:

1. **No hidden defaults.** Every coefficient, roughness, diameter, ullage
   statement and term is an input. A missing input is an error, not a typical
   value.
2. **Refuse, do not clamp.** A value outside its domain raises a
   `DomainError`/`InputError` that names the field and a code; nothing is
   silently moved to the nearest admissible value.
3. **Unresolved stays unresolved.** A term known to exist without data is
   stated as `unresolved` with a reason. It is listed, and every total that
   would need it is withheld (`None`), while the sum of the resolved terms is
   still returned as a known lower bound. An unresolved term is never zero.

## Modules

| Module | Relation | Refusals (codes) |
|---|---|---|
| `thrust_chamber` | `mdot = F/(g0 eta_c eta_n I)`, `A_t = mdot eta_c c*/p_c`, split by mixture ratio, chamber as below | both or neither of thrust and mass flow (`sizing_mode`); an efficiency outside (0, 1] |
| `injector_orifice` | `A = mdot / (Cd sqrt(2 rho dp))`, `v = Cd sqrt(2 dp / rho)`; whole-hole split by count or diameter, with the built drop `dp (A / A_whole)^2` | `Cd` outside (0, 1]; a hole count below 1 or not whole; both split forms at once |
| `chamber_geometry` | `Vc = L* At`, `Ac = eps_c At`, conical frustum `V_conv = (L_conv / 3)(Ac + sqrt(Ac At) + At)`, `L_cyl = (Vc - V_conv) / Ac` | `convergent_exceeds_chamber_volume`, with the smallest admissible `L*` in `details` |
| `tank_geometry` | liquid volume plus exactly one ullage form; sphere, or cylinder with oblate half-spheroid domes, diameter- or length-fixed (length mode solves `1.5 x^2 - 0.5 x^3 = V / V_max` on [0, 1]) | `ullage_statement`, `sizing_mode`, `diameter_too_large`, `length_too_short`, `envelope_exceeded` |
| `propellant_budget` | usable `mdot t_b`, reserve, allowances, residual by expulsion efficiency or stated masses, boil-off, loaded mass | non-resolved term without reason; value on a non-resolved term; negative mass; `duplicate_term` |
| `feed_network` | Darcy-Weisbach pipes (laminar `64 / Re` to `Re = 2300`, Colebrook for `3000 <= Re <= 1e8`), `K rho v^2 / 2` losses, stated drops, static head, final velocity head; closure against chamber pressure, injector drop and ledger | `topology_invalid`, `network_empty`, `ledger_key`, `double_counted`, `eps/D > 0.05` |

### From a thrust to a chamber

`thrust_chamber` starts from a vacuum thrust or a mass flow. The ideal characteristic
velocity `c*` and the ideal vacuum specific impulse `I` come from outside; the HTTP route
takes them from the shifting-equilibrium solution. `eta_c` compares `c*` with its ideal
value and `eta_n` the thrust coefficient with that of the ideal nozzle. For LOX and methane
at 7 MPa, mixture ratio 3.4 and area ratio 40, `I` = 368.6 s and `c*` = 1840 m/s. With
`eta_c` = 0.96 and `eta_n` = 0.97, 100 kN in vacuum need 29.7 kg/s and a throat of
48.9 mm radius.

The route also returns the state of both propellants at the injector and the flow of one
element. In the workbench this is the start of a chain. **Combustion → Thrust chamber**
hands flows, pressures, states and geometry to the injector panes, to **Chamber acoustics**,
to the nozzle contour and to the feed-coupled stability. A handed-on field is marked, follows
its source when that changes, and stays as it is once it was edited by hand. From a thrust to
the stability verdict no value has to be entered twice.

### The same chain from Python

`api/chain.py` declares which result fills which input. The browser evaluates a copy of that declaration
(`web/chain.js`, written by `scripts/build_handover.py`), and `run_chain` runs it in Python. A model takes part when it is
named. Its inputs are what the chain fills and what is stated for it.

```python
from rocket_propulsion.api.chain import run_chain

engine = {
    "design-thrust-chamber": {
        "propellant_pair": "LOX_CH4", "vacuum_thrust_n": 100e3, "chamber_pressure_pa": 7e6, "oxidizer_fuel_ratio": 3.3,
        "area_ratio": 40, "characteristic_velocity_efficiency": 0.97, "thrust_coefficient_efficiency": 0.98,
        "characteristic_length_m": 1.0, "contraction_ratio": 3, "convergent_half_angle_deg": 30, "element_count": 90,
        "fuel_temperature_k": 250, "oxidizer_temperature_k": 95},
    "design-injector-orifice": {"pressure_drop_pa": 1.4e6, "discharge_coefficient": 0.75},
    "injection-passage": {"passage_length_m": 0.07},
    "acoustics-chamber-modes": {"gas_profile": "layered", "combustion_length_m": 0.15},
}
found = run_chain(engine)
modes = found["acoustics-chamber-modes"]
print(f"{1e3 * modes.inputs['chamber_radius_m']:.1f} mm radius, {1e3 * modes.inputs['passage_diameter_m']:.2f} mm passages")
print(", ".join(f"{mode['name']} {mode['frequency_hz']:.0f} Hz" for mode in modes.outputs["modes"]))
print(modes.conflicts)
```

```
84.4 mm radius, 2.74 mm passages
1L 1726 Hz, 2L 3343 Hz, 1T 3666 Hz, 1T1L 4571 Hz
('propellant_enthalpy: injected at acoustics-chamber-modes, storage at design-thrust-chamber',)
```

- `role="fuel"` follows the fuel side of the injector instead of the oxidizer side.
- A value that no model of the chain knows, such as the surface tension of a propellant, is asked for by name
  (`missing_input`). Kerosene has no equation of state here, so its density and sound speed have to be stated; the liquid of
  another engine is never taken in its place.
- `warnings` holds those of the whole path, each with the model where it arose. `conflicts` names assumptions that do not fit
  together. In the example the chamber is sized for propellants that bring the enthalpy of the tank, and the layered acoustics
  count from the methane as it enters, 160 kJ/kg richer. `propellant_enthalpy="storage"` for the acoustics removes the conflict.
- Every result carries its [record](RESULT_RECORDS.md) with the keys of the results in front of it.

### Why the frustum volume carries the factor 1/3

A straight cone of half-angle `theta` has `r(z) = Rt + z tan(theta)` and
`V = integral_0^L pi r(z)^2 dz = (pi/3) L (Rc^2 + Rc Rt + Rt^2)`, which in areas
is `(L/3)(Ac + sqrt(Ac At) + At)`. In the limit `At -> Ac` the frustum is a
cylinder of volume `Ac L` and the bracket tends to `3 Ac`, so the 1/3 is
required. RocketForge reports that Sutton's Eq. 8-8 is printed without the
1/3; that printing was not checked here because the book was not available.
The module rests on the integral, which `tests/test_design_chain.py` checks by
Simpson quadrature and in the cylinder limit.

### Closing the feed line without double counting

The pressure a branch must supply is the chamber pressure plus every drop
between the supply point and the chamber. The closure splits them at the
injector inlet. Downstream of it are the chamber pressure, the injector drop
and the ledger terms `cooling_jacket`, `dynamic_head`, `margin` and `other`.
Upstream of it, from tank outlet to injector inlet, is the feed line. Line
and valve losses can therefore exist only in the network: any other ledger
key is refused (`ledger_key`). A ledger `dynamic_head` that is not declared
`not_applicable` is refused when the line also ends in a `velocity_head`
component (`double_counted`), because `rho v^2 / 2` would be counted twice.

In the transitional band `2300 < Re < 3000`, above `Re = 1e8`, or when the
viscosity is not stated, no friction correlation is applied and the pipe drop
is unresolved.

## Not modelled

Two-phase flow, cavitation and NPSH, water hammer and other transients, valve
dynamics, parallel branches, pumps, cooling-channel hydraulics, chamber
corner radii, wall thickness and structural sizing of tanks. Sutton's
advisory rules of thumb (typical `L*`, contraction ratios or orifice
coefficients) are not built in: they would be hidden defaults. `L*` fixes a
volume only; it does not establish combustion completeness or stability.

## API

The six routes are listed in `API.md` under "Steady design chain". Their
inputs are SI and every required field must be present.

## Verification

`tests/test_design_chain.py` checks each relation against a hand calculation
with round inputs (for example `A = 1e-4 m^2` and `v = 10 m/s` for the
orifice, `V = 10 pi / 3 m^3` for the sphere), the frustum and dome area against
numerical quadrature, the Colebrook root by its residual, and every refusal
path, through the Python functions and through the routes.

## References

- SUTTON-BIBLARZ-2017: G. P. Sutton and O. Biblarz, *Rocket Propulsion
  Elements*, 9th ed., Wiley, 2017 (bibliographic citation). The section and
  equation numbers in the module docstrings (Secs. 6.2, 8.1, 8.2, 10.4, 11.1,
  11.5) are those RocketForge cites; they were not checked against the book.
- LIENHARD-AHTT-6.00: J. H. Lienhard V and J. H. Lienhard IV, *A Heat Transfer
  Textbook*, 6th ed., version 6.00, used through
  `heat_transfer.convection` for the laminar and Colebrook friction factors.
  <https://ahtt.mit.edu/>
- ROCKETFORGE-2026: C. Eray, RocketForge, MIT licence, commit
  `5e769dca4fd09a5ae708e0874583974982d9686c`.
  <https://github.com/halici21/rocketforge>
