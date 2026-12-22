# Acoustic stability of the chamber

`rocket_propulsion.acoustics` finds the frequencies at which a combustion
chamber can oscillate, says for each one whether it dies out or grows and how
fast, and splits that rate into what the combustion feeds in and what the
nozzle, the gas generation and the absorbers take out. For an unstable
longitudinal mode it also gives the amplitude at which the growth stops.

The closed-form relations of NASA SP-194 in
[COMBUSTION_INSTABILITY.md](COMBUSTION_INSTABILITY.md) treat the chamber as a
rigid closed cylinder and need the damping as an input. Here the nozzle, the
mean flow, the place where the propellant burns, the injector and the absorbers
are part of one eigenvalue problem, and the damping is a result.

| Module | Content |
|---|---|
| `nozzle_admittance` | the choked nozzle as a boundary of longitudinal, tangential and radial modes |
| `combustion_response` | how the burning rate follows the pressure: sensitive time lag, injection coupling |
| `absorbers` | impedance of Helmholtz and quarter-wave absorbers with viscous and jet losses |
| `chamber_modes` | all modes of a chamber in a frequency window, their energy budget and neutral curves |
| `contour_roots` | counting and locating the zeros of an analytic function |
| `limit_cycle` | amplitude of an unstable longitudinal mode |

HTTP routes: `POST /api/v1/acoustics/chamber-modes`, `neutral-curve`,
`nozzle-admittance` and `limit-cycle` (fields in [API.md](API.md)).
Workbench: **Combustion → Chamber acoustics**. The injector side is in
[INJECTOR_ELEMENTS.md](INJECTOR_ELEMENTS.md).

## A first calculation

```python
from rocket_propulsion.acoustics.chamber_modes import AcousticChamber, CombustionPlane, chamber_modes, neutral_curve
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent

nozzle = conical_convergent(throat_radius_m=0.10 / 3**0.5, contraction_ratio=3.0, half_angle_deg=30.0,
                            throat_curvature_ratio=1.0, entrance_curvature_ratio=0.8)
chamber = AcousticChamber(radius_m=0.10, length_m=0.30, sound_speed_m_s=1277.0, density_kg_m3=5.14, gamma=1.197,
                          nozzle=nozzle, combustion=(CombustionPlane(0.0, 1.0),))
modes = chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=4900.0)
for mode in modes:
    b = mode.budget
    print(f"{mode.name:5s} {mode.frequency_hz:7.1f} Hz  {mode.growth_rate_s:7.1f} 1/s"
          f"  gas generation {b.gas_generation:7.1f}  nozzle {b.nozzle:6.1f}")
curve = neutral_curve(chamber, modes[0])
print(f"1T needs n > {curve.minimum_interaction_index:.3f} at a lag of {1e3 * curve.critical_time_lag_s:.3f} ms")
```

```
1T     3748.9 Hz   -509.7 1/s  gas generation  -507.7  nozzle   -2.0
1T1L   4218.1 Hz   -713.4 1/s  gas generation  -661.6  nozzle  -51.8
1T needs n > 0.430 at a lag of 0.135 ms
```

The nozzle hardly damps the pure tangential mode: its fluid sloshes from side
to side below the cut-on frequency of the convergent and carries almost no
energy out. The damping of 1T comes from accelerating the new gas, and the
combustion needs an interaction index above 0.43 to overcome it.

[`examples/injector_to_stability.py`](../examples/injector_to_stability.py)
starts from a LOX post and ends with a verdict for the chamber.

## Conventions

Every perturbation is `Re[q(z) J_nu(s_nu,eta r/R) cos(nu theta) exp(s t)]` with
`s = alpha + i omega`: `omega/(2 pi)` is the frequency, `alpha` the growth rate,
and a mode is unstable when `alpha > 0`. `kappa = s_nu,eta/R` is the transverse
wave number, `eta = 1` the first radial index of SP-194. The velocity is the
gradient of `phi`, and `p' = -rho (s phi + U phi')`.

## The nozzle

Between its entrance and the throat the nozzle flow is steady,
one-dimensional and homentropic. With the relative mass-flow perturbation
`F = m'/m`, continuity and momentum give

```
phi_x = U (F + s phi/c^2)/(1 - M^2)
F_x   = [s (s phi + U phi_x)/c^2 + kappa^2 phi]/U,    kappa = s_nu,eta/r_w(x)
y     = rho c u'/p' = -c phi_x/(s phi + U phi_x)      at the entrance
```

This is the problem of Crocco and Sirignano that Bell and Zinn programmed for
growing and decaying oscillations. At the throat `1 - M^2 = 0`, so `phi_x` is
finite only when `F = -s phi/c^2`: that condition selects the solution, and
nothing travels upstream through the throat. The other solution behaves like
`xi^(-2 s/((gamma + 1) U_t'))` at the distance `xi` from the throat, with
`U_t' = c_t sqrt(2/((gamma + 1) r_t r_curv))`. It is excluded as long as
`Re s > -(gamma + 1) U_t'/2`; a faster decay is refused
(`nozzle_decay_limit`).

The integration runs from the throat to the entrance with three-stage Gauss
collocation (order six), whose nodes never fall on the throat. Steps are graded
where a long cone follows a short throat arc.

Two limits help to read `y`. A nozzle that is short against the wavelength has
`y = M (gamma - 1)/2`. And the acoustic energy that leaves is proportional to
`Re[conj(1 + M y)(y + M)]`, not to `Re y`: below the cut-on frequency `Re y` of a
transverse mode is negative although energy still leaves with the mean flow.

## The chamber

The chamber is a cylinder with uniform sound speed and density. The propellant
turns into gas at *combustion planes*, each with a stated share, so the mean
Mach number rises in steps up to its value at the nozzle entrance. Between the
planes

```
(1 - M^2) phi'' - 2 (s/c) M phi' - (s^2/c^2 + kappa^2) phi = 0
```

At a plane mass and both components of momentum are conserved. With
`gas_injection="normal"` the new gas brings no momentum of its own. The
transverse balance `U_1 v_1 = U_2 v_2` cannot be met by a potential alone: the
plane sheds a vorticity wave whose axial velocity is
`u_v = (kappa^2/s)(U_2 phi_2 - U_1 phi_1)`. Then

```
mass:   (1 - M_2^2) phi_2' - (s/c^2) U_2 phi_2 + u_v
            = (1 - M_1^2) phi_1' - (s/c^2) U_1 phi_1 + (U_2 - U_1) gamma R(s) p'/(rho c^2)
axial:  (1 + M_2^2) s phi_2 - U_2 (1 - M_2^2) phi_2' - 2 U_2 u_v
            = (1 + M_1^2) s phi_1 - U_1 (1 - M_1^2) phi_1'
```

`gas_injection="irrotational"` keeps `phi` continuous and drops `u_v`, which is
the classical homentropic theory. It leaves out the momentum the new gas has to
gain and underestimates the damping of transverse modes.

To first order in the Mach number, for combustion at the injector face:

| Mode | Growth rate |
|---|---|
| longitudinal, short nozzle | `alpha = (c/L) M [gamma Re R - (gamma + 1)/2]` |
| pure transverse | `alpha = (c/(2 L)) [gamma M Re R - Re y - 2 M]` |

The first contains Crocco's classical result: `R = n (1 - exp(-s tau))`
reaches `2 n` at half a period of lag, so 1L is sustained from
`n = (gamma + 1)/(4 gamma)` on.

## How the burning rate follows the pressure

`R(s)` is the relative oscillation of the burning rate over that of the
pressure. The two mechanisms differ in *which* pressure they follow:

| Mechanism | `R(s)` | Pressure |
|---|---|---|
| sensitive time lag, `SensitiveTimeLag(n, tau)` | `n (1 - exp(-s tau))` | where the propellant burns |
| injection coupling, `InjectionCoupledResponse(streams)` | `-sum_i G_i(s) exp(-s tau_i)` | at the injector face, wherever it burns |

`G_i = -(p_c/m)(m_i'/p')` is the injection admittance of one propellant. An
injector feels only the pressure at its own exit. For combustion at the face
this makes no difference. For combustion spread over the chamber it does: with
the same `R`, taking the local pressure instead changed the growth rate of 1L in
the test case by a fifth. A stream may state the velocity at which its
propellant moves to the flame; the travel time is then added to the lag of each
plane.

`CombinedResponse` adds mechanisms, and any function `R(s)` can be passed; a
plain function follows the local pressure.

## Absorbers

An absorber answers the wall pressure with the aperture velocity `u' = p'/Z`.
`Z` holds the inertia and the viscous and thermal losses of the opening (low
reduced frequency solution of Zwikker and Kosten), the stiffness of the cavity
and the jet loss `4 K rho u/(3 pi)` of a finite oscillation. The jet loss grows
with the amplitude, so the wall pressure amplitude at which the absorbers are
judged is an input.

`N` absorbers in a slot of width `w` give the wall a radial velocity. The slot
couples all radial orders. Three are solved exactly; the sum over the others is
an added mass that does not depend on frequency and is known in closed form,
including the image of the slot in the injector face. It must not be added
again as an end correction: `end_correction_m` covers only the flow on the scale
of one aperture. A few discrete absorbers also couple the azimuthal orders
`|nu + j N|`; those that propagate are included, which is how a single tube
splits the 1T pair into three modes.

At finite amplitude the jet loss belongs to the frequency of each mode, and the
dispersion function is no longer analytic. The window is cut into bands over
which the loss hardly changes. In each band the modes are counted with the
velocities of its centre and then moved to their own.

## Finding every mode

An iteration finds the mode its starting value leads to. In a stability analysis
the one it missed may be the unstable one. The modes are therefore counted
first, from the turns of the dispersion function around the edge of the window
(argument principle), then located from the contour moments (Delves and
Lyness) and polished. If the modes found do not add up to the count, no list is
returned.

Three things could spoil such a count, and each is dealt with:

- *Delays.* A term `exp(-s tau)` can turn by whole turns between two samples and
  look as if it had not moved. An interval is accepted only when the slope at its
  midpoint predicts the change across it. In 5500 random functions with up to
  five delays the count was right every time; without the slope check up to a
  third were wrong.
- *Resonant injectors.* An element that resonates puts poles into `R(s)`, and a
  pole hides one mode from the count. The poles are located first and divided
  out, with the degree the dispersion function has in that part of `R`.
- *Modes on the edge.* The window is moved slightly and the extra modes are
  dropped.

The count is a floating-point result, not an interval-arithmetic proof. Modes
that decay faster than the damping window (10 % of `omega_max` by default) are
not listed.

**Names.** `1T1L` is the first tangential, first longitudinal mode. When an
absorber or injector adds modes, those nearest to the same mode carry letters
(`1T-a`, `1T-b`). `-inj` marks a resonance of the injector elements with the
radial pattern of an order that does not propagate in the chamber.

## The energy budget

For every mode the acoustic energy balance of Cantrell and Hart is evaluated on
the computed mode shape. Each entry of `mode.budget` is an energy flux over twice
the stored energy, in 1/s, and they add up to `alpha`:

| Entry | Meaning |
|---|---|
| `combustion_response` | work of `R(s)`: positive drives the mode |
| `gas_generation` | momentum given to the new gas |
| `nozzle` | energy leaving through the nozzle entrance |
| `absorbers` | energy lost in the absorbers |
| `closure` | what is left over |

`closure` is an independent check. It is zero to rounding without absorbers.
With absorbers the slot model leaves a residue, below 1 % of the largest entry in
the tests.

## Neutral curves

At a real frequency the dispersion relation is linear or polynomial in `R` and
can be solved for it. `neutral_curve` does this around a mode and writes the
result as the `n` and `tau` that just sustain the oscillation. SP-194
Eq. (4.2.2-23) gives the same curve once a damping factor is supplied; here the
chamber supplies it. For a LOX/CH4 chamber (the defaults of the HTTP route) 1T
needs `n > 0.431`; with 24 resonators tuned to it, `n > 0.712` at an amplitude of
5 % of the chamber pressure.

## Limit cycles

Two waves run up and down a closed chamber, and to second order they do not
interact on average; each steepens like a simple wave. For
`p'/p = sum_n Re[z_n exp(-i n omega_1 t)] cos(n pi x/L)`

```
dz_n/dt = (alpha_n + i theta_n) z_n - i n beta [sum_(m<n) z_m z_(n-m)/2 + sum_m z_(n+m) conj(z_m)]
beta    = (gamma + 1) omega_1/(8 gamma)
```

which are Culick's amplitude equations in complex form. The unstable first
mode feeds its harmonics, which are damped, and the growth stops. With two modes
`|z_1| = sqrt(-alpha_1 alpha_2)/beta` and `|z_2| = alpha_1/beta`. The equations
have no other nonlinearity: if every mode is damped the oscillation dies out,
however strong it starts. Triggered instability needs a nonlinear response and
is not covered.

## Verification

Tests: `tests/test_nozzle_admittance.py`, `test_combustion_response.py`,
`test_absorbers.py`, `test_contour_roots.py`, `test_chamber_modes.py`,
`test_element_dynamics.py`, `test_limit_cycle.py`, `test_api_acoustics.py`.

| Check | Result |
|---|---|
| Nozzle: compact limit `M (gamma - 1)/2` | 1e-10 |
| Nozzle with linear steady velocity (hypergeometric solution; Tsien, Marble and Candel), 15 cases | 4e-9 |
| Three-dimensional nozzle modes against an independent integration in mass flow, total enthalpy and transverse velocity | 1e-9 |
| Nozzle step count, 400 random nozzles at 10 steps per piece | error of `y` over `1 + abs(y)`: median 7e-8, largest 1e-4 |
| Closed cylinder: all modes of three tangential orders | none missing, none added, 1e-11 |
| Two-wave closed form with constant nozzle admittance | 1e-10 |
| Crocco's minimum index as `M -> 0` | 2e-4 |
| Linearised Euler equations with combustion spread over the chamber (Chebyshev collocation, own code) | differences fall with `M^2`; at `M = 0.1`: 0.1 % (1L), 1.2 % (1T), 0.2 % (1T1L) of `alpha`; at `M = 0.2`: 0.2 %, 4.5 %, 0.8 % |
| The same, driven from the injector face, with and without travel to the flame | differences fall with `M^2`; at `M = 0.1` up to 2.7 % of `alpha` |
| Slot with absorbers against a finite-volume solution in `(r, z)` | 1.5e-5 and 1.7e-4 of `abs(s)` for two slot positions |
| Chambers without a response, with spread combustion, absorbers and two amplitudes | no mode grows |
| A vanishing absorber (coupled orders) against the chamber without one (orders one by one), next to an injector resonance | the same five modes within 0.05 Hz and 0.05 1/s |
| Modes at finite absorber amplitude against Newton's method from 56 starting points | none missed |
| A neutral point inserted as `n` and `tau` | `alpha = 0` within 1e-5 1/s |
| Limit cycle of two modes, closed form | 1e-8 |
| Limit cycle of twenty equally growing modes: sawtooth with first harmonic `8 gamma alpha L/((gamma + 1) c pi)` | 2 % |

### Comparison with experiments

**An absorber on a cylinder** (Oschwald et al. 2008; cold air, chamber 100 mm in
radius and 40 mm long, one tube of 12.4 mm bore on the wall). Near 1T the authors
report three resonances for a tube of 0.85 chamber radii. The model gives three:
931, 1005 and 1067 Hz at 0.8532 R, the middle one with its pressure node at the
tube and therefore unchanged. The other two exchange their damping at 0.850 R;
the paper calls 0.8532 R, a quarter wave of 1T, the tuned length. That is a check
of the tuning rule, not a comparison with a measured optimum; the measured line
widths are not compared here.

![Two stacked charts over the tube length divided by the chamber radius, from 0.72 to 1. Top: frequencies near 1T; the upper coupled mode falls from 1200 to 1027 Hz, the lower from 978 to 827 Hz, and the mode with a pressure node at the tube stays at 1005 Hz. Bottom: decay rates of the coupled modes, which cross at 25 per second near 0.85, where a dashed line marks the quarter-wave length 0.8532 R](media/absorber-tuning.png)

*Computed with `scripts/plot_acoustics_evidence.py`; the dashed line is the tuned
length stated by Oschwald et al.*

**The BKD chamber of DLR Lampoldshausen** (Armbruster et al. 2021; LOX/H2,
77.6 bar, mixture ratio 5.3, bore 80 mm). The measured 1T frequency is about
10400 Hz. With the equilibrium sound speed of the propellants the closed cylinder
gives 12086 Hz and the full model 11928 Hz. The hot gas does not fill the chamber
near the injector, and a uniform gas cannot show that. `sound_speed_factor` in
the HTTP route scales the sound speed to a measured or estimated effective value:
0.87 here. A 1T frequency computed without such a value is probably too high. The
LOX posts of the same chamber are compared in
[INJECTOR_ELEMENTS.md](INJECTOR_ELEMENTS.md#comparison-with-experiments).

No comparison with a measured growth or decay rate of a firing chamber has been
made.

## Using the results

- The frequencies and the damping without a response are the most reliable part.
  They need the sound speed, the geometry and the place where the propellant
  burns.
- `R(s)` is not predicted. A design is judged by scanning the lag, or by the
  neutral curve: a larger minimum index is a larger margin.
- Combustion spread over the chamber lowers the driving of longitudinal modes
  and moves the damping. Compare `face` with a distribution before trusting a
  margin.
- Absorbers act near their tuning frequency. In the example, tubes tuned to 1T
  turn a growth of +560 1/s at 3673 Hz (118 mm posts) into a decay of 95 1/s, but
  make the oscillation at 3124 Hz of 140 mm posts worse: +265 instead of +95 1/s.

## Limits

- Linear waves in a circular cylinder of uniform gas. Sound speed and density do
  not vary along or across the chamber.
- Terms of order `M^2` are incomplete, and the vorticity shed at the combustion
  planes is not carried on to the next plane or the nozzle. The metadata limit
  the nozzle-entrance Mach number to 0.4.
- No entropy waves, no drag of droplets, no wall friction, no baffles, no liner
  along the whole wall, no annular chamber.
- At most four absorber slots, and no combustion inside a slot.
- The burning-rate response is an input. Nothing here says which `n` and `tau` an
  injector has.
- The limit cycle covers longitudinal modes with quadratic gas dynamics only.

## References

- **CROCCO-SIRIGNANO-1967**: AGARDograph 117 (bibliographic citation)
- **NASA-CR-121129-BELL-ZINN-1973**: <https://ntrs.nasa.gov/citations/19730009080>
- **NASA-TECH-BRIEF-B73-10233**: <https://ntrs.nasa.gov/citations/19730000233>
- **NASA-SP-194-1972**: <https://ntrs.nasa.gov/citations/19720026079>
- **OSCHWALD-2008-ABSORBER**: <https://core.ac.uk/download/11136316.pdf>
- **ARMBRUSTER-2021-BKD**: <https://core.ac.uk/download/355872142.pdf>
- **TSIEN-1952**, **MARBLE-CANDEL-1977**, **CANTRELL-HART-1964**,
  **ZWIKKER-KOSTEN-1949**, **TIJDEMAN-1975**, **INGARD-ISING-1967**,
  **ZINN-1970**, **DELVES-LYNESS-1967**, **CULICK-1976**, **AWAD-CULICK-1986**
  (bibliographic citations; not read)

Full records, with what was read of each source, are in
[REFERENCES.md](REFERENCES.md).
