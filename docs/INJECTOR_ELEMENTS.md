# Injector elements

`rocket_propulsion.injection` describes a single injector element: in which
regime the liquid leaves it, what jet, film or spray it makes, and how its flow
answers an oscillation of the chamber pressure.

[`design.injector_orifice`](DESIGN_CHAIN.md) gives the total area and the hole
count for a stated discharge coefficient. Here the discharge coefficient is a
result, and so is the warning that the hole will cavitate, flip or choke at the
chosen pressures.

| Module | Content |
|---|---|
| `injected_state` | phase, density and sound speed of a propellant at the injector, and the cold vapour of one that boils |
| `orifice_regimes` | attached, cavitating and hydraulically flipped flow of a plain hole, and the holes that pass a stated flow |
| `flashing` | liquids that boil in the hole: critical flow and three flow models from a real-fluid equation of state |
| `nitrous_oxide` | equation of state of nitrous oxide |
| `swirl` | pressure-swirl injectors: sizing, film, spray angle and dynamic response |
| `impinging` | sheet, breakup length and drop size of a like doublet; direction and momentum balance of an unlike one |
| `spray` | drop-size distributions, and the combustion planes that follow from vaporization |
| `element_dynamics` | acoustics of the liquid passage behind the face, and the admittances handed to the stability analysis |
| `gas_post` | the same for a tube that carries gas at high speed |

HTTP routes: `POST /api/v1/injection/plain-orifice`, `flashing`, `swirl`,
`impinging`, `passage` and `gas-post` (fields in [API.md](API.md)). Workbench:
**Combustion → Injector elements**. Its panes take flows, pressures and propellant
states from **Thrust chamber** and hand their results on to **Chamber acoustics**.

## State of the propellant

An element needs to know whether its propellant arrives as a liquid or as a gas.
`injected_state(fluid, temperature_k=..., pressure_pa=...)` takes density, sound speed and
viscosity from the equations of [REAL_FLUIDS.md](REAL_FLUIDS.md) for oxygen, methane,
hydrogen and nitrous oxide. Fluid below its critical temperature and above its vapour
pressure is a liquid; everything else is a gas, also the dense fluid just above the critical
temperature. The equation for oxygen ends at 300 K. Hotter oxygen, such as the product of an
oxygen-rich preburner, is an ideal gas; at 300 K its density is then off by 4 % at 7 MPa and
6 % at 15 MPa.

## Plain orifice

At the inlet corner the flow separates. The pressure in the vena contracta is
below that of the chamber, and three things can happen:

| Regime | Condition | Discharge coefficient |
|---|---|---|
| attached | `K >= K_i` | `1/Cd = 1/(0.827 - 0.0085 L/d) + 20 (1 + 2.25 L/d)/Re_h` |
| cavitating | `K_f <= K < K_i` | `Cd = Cc sqrt(K)`, `Cc = (1/0.611^2 - 11.4 r/d)^(-1/2)` |
| flipped | `K < K_f`, sharp inlet (`r/d <= 0.05`) | `Cd = 0.611` |

with `K = (p_1 - p_v)/(p_1 - p_2)`, `Re_h = (d rho/mu) sqrt(2 dp/rho)`,
`K_i = 1.9 (1 - r/d)^2 - 1000/Re_h` and
`K_f = 1 + 1/[(1 + L/(4 d))(1 + 2000/Re_h) exp(70 r/d)]`. The equations are those
of the plain-orifice model of the ANSYS Fluent theory guide, after Nurick and
Lichtarowicz et al.

A cavitating hole passes a flow that depends only on the supply pressure, so it
does not feel the chamber. When the cavity reaches the exit, chamber gas enters
and the jet leaves the wall: the hole flips. A sharp 1 mm hole of 5 mm length
that takes water from 6 bar to 1 bar is flipped. Sized with the attached
coefficient of 0.78 it delivers 22 % less than intended, as a jet that is
narrower than the hole.

At inception the two coefficients of the source do not meet; the smaller one is
used, so that the flow is continuous. `K_f` marks where flip is expected. It
depends on the history of the flow and on vibration, and does not have to happen
there.

Because a larger hole has a larger Reynolds number, it can cavitate or flip where
a smaller one does not, and then pass less. One flow can therefore belong to
several diameters. `orifice_diameters_for_mass_flow` returns all of them.

## Liquids that boil in the orifice

Nitrous oxide from a self-pressurised tank is close to saturation. When the
chamber pressure is below its vapor pressure it boils in the hole,
`Cd A sqrt(2 rho dp)` overestimates the flow, and the hole chokes. For a liquid at
`(p_1, T_1)`:

```
single phase:          G_SPI  = sqrt(2 rho_1 (p_1 - p_2))
homogeneous equilib.:  G_HEM  = rho(s_1, p) sqrt(2 (h_1 - h(s_1, p))), constant below the pressure of its maximum
nonequilibrium:        G_NHNE = (kappa G_SPI + G_HEM)/(1 + kappa),   kappa = sqrt((p_1 - p_2)/(p_v - p_2))
```

The third is the model of Dyer et al. in Solomon's corrected form. The states
come from the Helmholtz equations of state of
[REAL_FLUIDS.md](REAL_FLUIDS.md) and, for nitrous oxide, from the short equation of
Lemmon and Span. Its coefficients were taken from the CoolProp fluid file, because
the paper was not available. The saturation line needs the liquid-density
ancillary of that file as a starting value: below about 205 K the equation has an
artificial second loop, and a plain iteration ends on it.

The nonequilibrium flux has no maximum of its own. In the experiment below it passes
the measured critical flow at little more than a third of the critical pressure drop.
For a saturated liquid the equilibrium flow is the better estimate and the
nonequilibrium flow an upper one; for a strongly subcooled liquid the two meet. Once
the equilibrium flow is choked the result carries the warning `choked_equilibrium`.

## Pressure-swirl injectors

### Steady flow

Tangential channels turn the liquid around a gas core. Angular momentum, the
Bernoulli equation at the core and Abramovich's principle, that the nozzle passes
the largest flow it can, leave one parameter, `A = R_in R_n/(n r_in^2)`:

```
A = sqrt(2) (1 - phi)/phi^(3/2),   mu = sqrt(phi^3/(2 - phi)),   sin(alpha) = 2 mu A/(1 + sqrt(1 - phi))
```

`phi` is the liquid share of the nozzle section, `mu` the discharge coefficient
and `alpha` the half-angle of the cone. Friction in the vortex chamber takes
angular momentum: `1/A_eq = 1/A + (lambda/2)(R_in/R_n - 1)`. It narrows the cone and
*raises* the flow. The channels lose `xi rho u_in^2/2`. The source gives Blasius's
friction law; above its range, which cryogenic liquids exceed, the smooth-pipe
Colebrook law replaces it. `design_swirl_injector` finds the geometry for a stated
flow, pressure drop and spray angle.

### Dynamic response

`swirl_injector_response` gives `Pi(s) = (m'/m)/(dp'/dp)`. It was derived for this
package, because the published transfer functions of Bazarov and Yang were not
available. The film in the vortex chamber (radius `R`, core radius `r`, section
`S = pi (R^2 - r^2)`) carries uniform axial velocity `w` and circulation `Gamma`.
Averaging the axial momentum equation over the film gives long-wave equations:

```
S_t + (S w)_x = 0
w_t + w w_x + (Gamma^2/(2 pi r^4)) S_x + Gamma B Gamma_x = 0,   B = 1/r^2 - ln(R^2/r^2)/(R^2 - r^2)
Gamma_t + w Gamma_x = 0
```

They have three waves. Two surface waves run at `w +- c` with
`c^2 = (R^2 - r^2) Gamma^2/(2 r^4)` and `dw = +-c dS/S`. A swirl wave is carried at `w`
and changes the section by `dS/S = -(Gamma^2 B/c^2) dGamma/Gamma`. The conditions are

```
channels:   (S w)' = A_in W',   Gamma'/Gamma = W'/W,
            dp'/rho = w w' + c^2 S'/S + (Gamma^2/r^2) Gamma'/Gamma + (xi W + s L_in) W'
nozzle:     (Q'/Q) u_n^2 = w w' + c^2 S'/S + Gamma^2 (1/r^2 - 1/r_n^2) Gamma'/Gamma
```

The nozzle condition is Abramovich's principle again: at the largest flow the
section does not change to first order, so only the head and the circulation
count. In the nozzle the film moves at its own wave speed. The surface part of the
disturbance crosses it at `2 u_n`, the swirl part at `u_n`.

For slow oscillations `Pi = 1/2`, as for every injector with
`m ~ sqrt(dp)`. At higher frequency the swirl wave arrives late and interferes with
the surface waves. In a uniform film it arrives as a sharp front and `Pi` has narrow
peaks that a real injector will not show, because its liquid does not all move at
one velocity. `transit_spread` states the relative standard deviation `sigma` of the
transit time `T`; the swirl wave is multiplied by `exp((s sigma T)^2/2)`, the
transfer function of normally distributed delays. No measured value was found. The
HTTP route uses 0.1 as an assumption.

**The dynamic response has not been compared with an experiment.** What is verified
is the algebra.

## Impinging jets

Two equal jets that meet at the half-angle `theta` spread into a sheet of thickness
`h r = (d^2/4) sin^3(theta)/(1 - cos(phi) cos(theta))^2` (Hasson and Peck). Waves
excited by the gas grow on it at `rho_g U^2/sqrt(2 rho_l sigma h)`. The sheet breaks
where they have grown by `exp(12)` and sheds ligaments of half a wavelength. On the
centre line, with `We = rho_l U^2 d/sigma` and `f = (1 - cos theta)^2/sin^3 theta`:

```
x_b/d = 5.451 (rho_g/rho_l)^(-2/3) (We f)^(-1/3)
d_L/d = 0.606 (rho_g/rho_l)^(-1/6) (We f)^(-1/3),   D = (3 pi/sqrt 2)^(1/3) d_L
```

Ryan et al. compared this model with measured sheets: the trends agree, the
magnitudes of the drop size do not. Jets with turbulent flow or high velocity
atomise by impact waves instead. The drop size is good for comparing designs, not
as a spray specification.

For an unlike doublet the module gives the direction of the resultant and Rupe's
criterion `rho_1 U_1^2 d_1 = rho_2 U_2^2 d_2` for the most uniform mixing.

## Sprays and where the propellant burns

`RosinRammlerSpray` and `LogNormalSpray` convert one mean diameter into another,
usually the Sauter mean of a correlation into the mass median that the
vaporization model of [PROPELLANT_VAPORIZATION.md](PROPELLANT_VAPORIZATION.md)
needs. `vaporization_planes` turns the vaporization curve into the combustion
planes of the acoustic model, under the assumption that the propellant burns where
it vaporizes. `vaporization_station` gives the place where a stated share has
vaporized, which is what the layered gas of
[ACOUSTIC_STABILITY.md](ACOUSTIC_STABILITY.md#cold-propellant-in-the-chamber) asks for.

## The passage behind the injector face

The liquid column of a coaxial post is a resonator. What its inlet does to a wave
depends on one number, the resistance of the metering hole over the impedance of
the line:

```
r = 2 dp/(rho u c)
r < 1:  open end,    f_n = n c/(2 L)
r > 1:  closed end,  f_n = (2 n - 1) c/(4 L)
decay of the free oscillation:  (c/L) artanh(min(r, 1/r))
```

At `r = 1` nothing is reflected and the passage has no resonance.
`matched_pressure_drop` returns that drop, `rho u c/2`. In the example engine it is
12.3 MPa for oxygen at 26 m/s, more than the chamber pressure: the resonance cannot
be damped at the inlet, it has to be moved by the length of the post.

## Gas posts

The oxidizer post of a staged-combustion engine carries hot gas at a Mach number of 0.2 to
0.5. It differs from a liquid passage in three ways: the flow carries the waves, the jet
gives its momentum back to the pressure where it spreads over the chamber, and the gas pushes
the chamber gas aside before it burns. With plane waves in a tube of length `L`, posts that
take the share `sigma` of the chamber section, and the admittance `y = -rho c u'/p'` of the
inlet:

```
choked inlet:  y = (1 + g) M/(1 + g M^2)                plenum:  y = 1/(M (1 + K))
E(s) = (1 - y)/(1 + y) exp(-2 s L/(c (1 - M^2)))
W(s) = 2 g (1 - M y)/(1 + y) exp(-s L/(c - u) - s L/u)
D(s) = (1 + E)(1 + k M^2) - 2 k M (1 - E) + k M^2 W,    k = sigma (1 - sigma)
G(s) = (m_i/m) [(1 - E) - M (1 + E) - M W]/(gamma M D)
```

`W` belongs to the entropy wave that leaves the inlet and drifts with the flow. `gamma` is
`rho c^2/p`, and `g = beta c^2/c_p` the Grüneisen parameter, `gamma - 1` in an ideal gas. Cold
gases under pressure are not ideal: methane at 200 K and 10 MPa has `gamma - 1 = 7.6` and
`g = 0.75`. For a listed fluid both come from its equation of state. A choked
inlet makes the post a quarter-wave resonator, a plenum a half-wave one. The free
oscillation decays fast, because either inlet reflects only part of a wave that arrives
against the flow. Nineteen posts of 100 mm
that carry 8 kg/s of oxygen at 700 K and 7 MPa run at `M = 0.20`; behind a choked inlet
they resonate at 1185, 3556 … Hz and lose 1256 1/s, behind a plenum at 2371, 4742 … Hz and
942 1/s.

`gas_post_stream` hands the post to the stability analysis with an interaction index and a
lag for its flame. In the variable-length combustor of Purdue University this chain, set on
two post lengths, tells which of the other three oscillate strongly:
[comparison with firings](ACOUSTIC_STABILITY.md#combustors-that-were-fired).

## Handing an element to the stability analysis

| Element | Stream for `InjectionCoupledResponse` |
|---|---|
| plain orifice, attached | `orifice_stream(chamber_pressure_sensitivity=flow.chamber_pressure_sensitivity, ...)` |
| cavitating orifice | the same; the sensitivity is 0 |
| boiling liquid | `orifice_stream` with `equilibrium_pressure_sensitivity` of `FlashingFlow`; 0 when choked |
| swirl injector | `swirl_stream(...)` |
| passage with metering hole | `InjectorPassage(...).stream(...)` |
| gas post | `gas_post_stream(GasPost(...), ...)` |

Each carries the resonances of the element, which the mode count needs. The
complete chain is in
[`examples/injector_to_stability.py`](../examples/injector_to_stability.py):

```
chamber: c = 1277 m/s, M = 0.202, 41.6 kg/s, rigid 1T 3742 Hz
inlet hole: 3.77 mm, attached, Cd = 0.81
post: 25.6 m/s, r = 0.057; a non-resonant inlet would need 12.3 MPa
post length  resonance   worst mode without absorbers   with absorbers
      70 mm    6179 Hz     3753 Hz    -463 1/s             3854 Hz    -286 1/s
      90 mm    4806 Hz     4853 Hz     -80 1/s             4858 Hz    -106 1/s
     118 mm    3666 Hz     3673 Hz    +560 1/s             3665 Hz     -57 1/s
     140 mm    3090 Hz     3124 Hz     +95 1/s             3104 Hz    +258 1/s
```

The post that resonates at 1T makes the chamber unstable for the least favourable
of the four delays; 70 mm keeps it stable. The absorbers were tuned to 1T. They
rescue the 118 mm post and make the 140 mm post worse.

## Verification

Tests: `tests/test_orifice_regimes.py`, `test_flashing_injection.py`,
`test_swirl_injector.py`, `test_impinging_jets.py`, `test_spray.py`,
`test_element_dynamics.py`, `test_gas_post.py`, `test_injected_state.py`,
`test_api_injection.py`.

| Check | Result |
|---|---|
| Orifice: relations as printed, momentum balance of the cavitating jet, continuity at inception | 1e-12 |
| Orifice inverse against sign changes on a fine diameter grid | no hole missed |
| Nitrous oxide against CoolProp 8.1.0 (states, saturation line from 182.33 K) | 1e-9 |
| Critical flow: velocity equals the equilibrium sound speed of the mixture | 1e-4 |
| Swirl: largest flow found by direct search; angular momentum, Bernoulli and flow in chamber and nozzle | 1e-10 |
| Swirl sizing reproduces flow and angle | 1e-11 |
| Swirl response, slow limit for six geometries | 1/2 within 1e-4 |
| Swirl response against a numerical linearisation of the film equations with a matrix exponential | 1e-7 |
| Sheet: mass and momentum of both jets | conserved |
| Wave growth along the sheet by quadrature | exp(12) |
| Spray moments against quadrature | closed forms reproduced |
| Passage: resonances are poles of the admittance; matched inlet equals an endless passage; `Re G >= 0` | 1e-12 |
| Gas post: mass and volume admittance against the linearised Euler equations marched from the inlet, three inlets | 1e-7 |
| Gas post: slow limit behind a choked inlet, and Bernoulli's limit behind a plenum | 1e-6, 2e-3 |
| Gas posts on random chambers without a flame response | no mode grows |
| Inlet of a gas post with cold methane, hydrogen and oxygen against their equations of state | 3e-4 |

### Comparison with experiments

**Nitrous oxide through a 1.5 mm hole** (Aerospace 8(11), 317, 2021; about 45 bar,
discharge coefficient 0.9 from water). The authors measured a critical flow of
45.4 ± 5.0 g/s. The equilibrium model gives 43.4 g/s. It chokes too early: at a
pressure drop of 12.2 bar instead of 17.0 ± 0.9 bar. The
nonequilibrium model reaches 45.4 g/s at a drop of 6.3 bar and 64 g/s, 40 % too much, at
the measured critical drop.

![Mass flow of saturated nitrous oxide through a 1.5 mm hole over the pressure drop from 45 bar. The single-phase curve rises to 90 g/s at 20 bar, the nonequilibrium curve to 82 g/s at 35 bar, and the homogeneous equilibrium curve levels off at 43 g/s from 12 bar on. The measured critical point, 45.4 plus or minus 5.0 g/s at 17.0 plus or minus 0.9 bar, lies on the equilibrium curve](media/validation-nitrous-oxide-flow.png)

*Computed with `python -m scripts.plot_acoustics_evidence`.*

**LOX posts of the BKD chamber** (Armbruster et al. 2021; 68 mm long, 3.6 mm bore,
115 K, 77.6 bar). The measured resonances are near 5000 and 10200 Hz. An open post
of the drawn length gives 5508 and 11015 Hz, 10 and 8 % too high; with the usual end
correction of 0.85 radii at both ends 5270 and 10541 Hz, 5 and 3 % too high.

## What was left out

These were not implemented because their sources could not be read, and formulas
quoted from memory do not belong in a library:

- drop-size correlations for swirl injectors and for shear-coaxial elements;
- pintle injectors and mixing correlations beyond Rupe's criterion;
- Hewitt's stability correlation for impinging elements;
- the design equations of NASA SP-8089.

## Limits

- Steady flow without cross velocity in the manifold. The attached coefficient is a
  fit for sharp holes with `2 <= L/d <= 10`.
- Boiling: liquid at the inlet, one-dimensional isentropic expansion, one discharge
  coefficient for all losses, no effect of `L/d`, surface finish or dissolved gas.
- Swirl: inviscid long waves, a friction formula instead of a boundary layer, no
  acoustics of the gas core, no waves on the free sheet.
- Passages: linear plane waves at low Mach number, no wall friction, a manifold that
  holds its pressure, and elements that all answer the pressure at their own exit.
- Gas posts: linear plane waves at Mach numbers up to 0.7, no friction or heat transfer, an
  entropy wave that keeps its shape, jets that spread over a short distance.
- Chemistry, ignition and flame anchoring are not part of this package.

## References

- **FLUENT-PLAIN-ORIFICE**: <https://ansyshelp.ansys.com/public/Views/Secured/corp/v242/en/flu_th/flu_th_atomizer_plain_orifice.html>
- **AEROSPACE-2021-N2O**: <https://www.mdpi.com/2226-4310/8/11/317>
- **MIT-ROCKET-TEAM-INJECTOR**: <https://wikis.mit.edu/confluence/display/RocketTeam/Modeling>
- **SWIRL-THESIS-CORE-304993753**: <https://core.ac.uk/download/304993753.pdf>
- **ARMBRUSTER-2021-BKD**: <https://core.ac.uk/download/355872142.pdf>
- **YU-2011-CVRC**: <https://www.eucass-proceedings.eu/articles/eucass/pdf/2012/01/eucass2p297.pdf>
- **NASA-SP-194-1972**: <https://ntrs.nasa.gov/citations/19720026079>
- **NASA-CR-168066-AEROJET-1983**: <https://ntrs.nasa.gov/citations/19830023615>
- **COOLPROP-8.1.0**: <https://github.com/CoolProp/CoolProp>
- **NURICK-1976**, **LICHTAROWICZ-1965**, **DYER-2007**, **LEMMON-SPAN-2006**,
  **BAZAROV-YANG-1998**, **KOMAREK-POLIFKE-2010**, **HASSON-PECK-1964**,
  **RYAN-1995**, **RUPE-1953**, **ROSIN-RAMMLER-1933** (bibliographic citations)

Full records, with what was read of each source, are in
[REFERENCES.md](REFERENCES.md).
