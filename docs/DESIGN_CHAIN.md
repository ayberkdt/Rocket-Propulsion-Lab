# Steady design chain

`rocket_propulsion.design` sizes one engine branch in steady state from stated
inputs only: injector orifices, a cylindrical chamber with a conical
convergent, propellant tanks, the propellant budget and the series feed line
closed against the injector pressure ledger. The relations are adapted from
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
| `injector_orifice` | `A = mdot / (Cd sqrt(2 rho dp))`, `v = Cd sqrt(2 dp / rho)`; whole-hole split by count or diameter, with the built drop `dp (A / A_whole)^2` | `Cd` outside (0, 1]; a hole count below 1 or not whole; both split forms at once |
| `chamber_geometry` | `Vc = L* At`, `Ac = eps_c At`, conical frustum `V_conv = (L_conv / 3)(Ac + sqrt(Ac At) + At)`, `L_cyl = (Vc - V_conv) / Ac` | `convergent_exceeds_chamber_volume`, with the smallest admissible `L*` in `details` |
| `tank_geometry` | liquid volume plus exactly one ullage form; sphere, or cylinder with oblate half-spheroid domes, diameter- or length-fixed (length mode solves `1.5 x^2 - 0.5 x^3 = V / V_max` on [0, 1]) | `ullage_statement`, `sizing_mode`, `diameter_too_large`, `length_too_short`, `envelope_exceeded` |
| `propellant_budget` | usable `mdot t_b`, reserve, allowances, residual by expulsion efficiency or stated masses, boil-off, loaded mass | non-resolved term without reason; value on a non-resolved term; negative mass; `duplicate_term` |
| `feed_network` | Darcy-Weisbach pipes (laminar `64 / Re` to `Re = 2300`, Colebrook for `3000 <= Re <= 1e8`), `K rho v^2 / 2` losses, stated drops, static head, final velocity head; closure against chamber pressure, injector drop and ledger | `topology_invalid`, `network_empty`, `ledger_key`, `double_counted`, `eps/D > 0.05` |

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

The five routes are listed in `API.md` under "Steady design chain". Their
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
