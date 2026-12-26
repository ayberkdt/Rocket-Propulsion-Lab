# Acoustic stability of the chamber

`rocket_propulsion.acoustics` finds the frequencies at which a combustion
chamber can oscillate, says for each one whether it dies out or grows and how
fast, and splits that rate into what the combustion feeds in and what the
nozzle, the gas generation and the absorbers take out. For an unstable
longitudinal mode it also gives the amplitude at which the growth stops.

The closed-form relations of NASA SP-194 in
[COMBUSTION_INSTABILITY.md](COMBUSTION_INSTABILITY.md) treat the chamber as a
rigid closed cylinder and need the damping as an input. Here the nozzle, the
mean flow, the place where the propellant burns, the cold propellant that has not
burned yet, the injector and the absorbers are part of one eigenvalue problem, and
the damping is a result. Its results are compared
[with combustors that were fired](#combustors-that-were-fired).

| Module | Content |
|---|---|
| `nozzle_admittance` | the choked nozzle as a boundary of longitudinal, tangential and radial modes |
| `gas_profile` | density, sound speed and velocity of the gas while the propellant burns, from a model or from a table |
| `combustion_response` | how the burning rate follows the pressure: sensitive time lag, injection coupling |
| `vaporization_response` | the response of evaporating drops |
| `transfer_function` | a response from a table of gain and phase, measured or simulated |
| `absorbers` | impedance of Helmholtz and quarter-wave absorbers with viscous and jet losses |
| `chamber_modes` | all modes of a chamber in a frequency window, their energy budget and neutral curves |
| `certify`, `certify_index` | proof that a list of modes is complete and that no smaller interaction index sustains a mode; needs `python-flint` |
| `contour_roots` | counting and locating the zeros of an analytic function |
| `limit_cycle` | amplitude of an unstable longitudinal mode from gas dynamics alone |
| `spray_response`, `triggering` | response of a spray at any amplitude, triggered oscillations: [guide](NONLINEAR_OSCILLATIONS.md) |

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
1T needs n > 0.430 at a lag of 0.136 ms
```

The nozzle hardly damps the pure tangential mode: its fluid sloshes from side
to side below the cut-on frequency of the convergent and carries almost no
energy out. The damping of 1T comes from accelerating the new gas, and the
combustion needs an interaction index above 0.43 to overcome it.

That chamber is full of hot gas from the injector on. Methane injected at 250 K
that burns over the first 150 mm changes the answer:

```python
from dataclasses import replace

from rocket_propulsion.acoustics.gas_profile import UnburnedGas, stratified_flame
from rocket_propulsion.injection.injected_state import injected_state

methane = injected_state("methane", temperature_k=250.0, pressure_pa=7.0e6)
flame = stratified_flame(burned_density_kg_m3=5.14, burned_sound_speed_m_s=1277.0, position_of=lambda b: 0.15 * b,
                         unburned=[UnburnedGas(1.0 / 4.4, methane.density_kg_m3, methane.sound_speed_m_s)])
layered = replace(chamber, combustion=flame.combustion, layers=flame.layers)
mode = chamber_modes(layered, tangential_order=1, maximum_frequency_hz=3900.0)[0]
curve = neutral_curve(layered, mode)
print(f"{mode.name} {mode.frequency_hz:.0f} Hz  {mode.growth_rate_s:.0f} 1/s  n > {curve.minimum_interaction_index:.3f}")
```

```
1T 3248 Hz  -741 1/s  n > 0.384
```

The mode is 13 % slower. It is damped more strongly and still easier to drive,
because it now sits where the flames are. An absorber tuned to 3749 Hz would miss it.

Three examples go further:

| Example | Question |
|---|---|
| [`injector_to_stability.py`](../examples/injector_to_stability.py) | which length of a LOX post excites the chamber |
| [`thrust_to_stability.py`](../examples/thrust_to_stability.py) | how to tune wall tubes when the flame length is not known |
| [`flame_table_to_modes.py`](../examples/flame_table_to_modes.py) | which modes a flame transfer function from CFD or a rig drives |

In the workbench the same chain starts at **Combustion → Thrust chamber** and goes on
with **Carry on with**.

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
collocation, whose nodes never fall on the throat. Steps are graded where a long
cone follows a short throat arc. The method has order six for a smooth
coefficient. Here the singular throat and the joints of the contour lower it: the
observed order is 3.6 to 4.6, with an error of 1e-7 at the default steps.

Two limits help to read `y`. A nozzle that is short against the wavelength has
`y = M (gamma - 1)/2`. And the acoustic energy that leaves is proportional to
`Re[conj(1 + M y)(y + M)]`, not to `Re y`: below the cut-on frequency `Re y` of a
transverse mode is negative although energy still leaves with the mean flow.

## The chamber

The chamber is a cylinder. The propellant turns into gas at *combustion planes*,
each with a stated share, so the mean Mach number rises in steps up to its value at
the nozzle entrance. Between the planes, in uniform gas,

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

## Cold propellant in the chamber

Hydrogen or methane enters a coaxial injector as a cold, dense gas in which sound is
slow. Until it has burned it lies beside the flames. A transverse mode collects in
that zone: at its frequency a wave can travel along the axis in the cold gas, and dies
out in the hot gas behind it. The frequency of the mode drops, little of it reaches the
nozzle, and most of it is where the propellant burns.

### The mean gas

Let `b` be the burned share of the propellant at a station, `Y_i` the mass share of the
gaseous propellant `i` in the total flow and `v` a specific volume. The burned gas and
what is left of the propellant flow side by side, unmixed, at one pressure and one
velocity. One kilogram of total flow has brought

```
mass             m = b + (1 - b) sum Y_i
volume           V = b v_b + (1 - b) sum Y_i v_i
compressibility  K = [b v_b^2/c_b^2 + (1 - b) sum Y_i v_i^2/c_i^2]/V

density m/V,   velocity ratio V/v_b,   sound speed (V/(m K))^(1/2)
```

The burned gas and the unburned propellant start from the same state. A propellant that
was warmed or evaporated on its way from the tank brings that enthalpy with it, and the
flame temperature rises: by 22 to 32 K for methane at 250 to 350 K, by 19 to 49 K for
hydrogen at 95 to 200 K. `injected_state.enthalpy_above_storage` gives the enthalpy,
`warmed_reactant_enthalpy` the target of the equilibrium calculation. The HTTP route does this
unless `propellant_enthalpy` is `storage`. Where the heat came from the wall of the same
chamber, the gas near the wall has lost it, and the mean over the section lies between the
two choices.

Liquid that has not burned is left out. A drop or a dense jet hardly follows a wave of
some kilohertz and takes little room. A chamber fed with liquids only is therefore
uniform in this model. A liquid that boils before it burns is not: liquid methane fills
the space around the oxygen jets with its cold vapour.
`injection.injected_state.vapor_state` gives that gas, and the HTTP route takes it with
`fuel_state="vapor"`.

Where the propellant burns has to be stated, and with it how much of the chamber is
cold. The route takes half the chamber when nothing is given. `tabulated_flame` replaces
the model by a table, for example the section means of a flow simulation.

These assumptions give the strongest layering. Where hot gas mixes with the remaining
fuel, it heats all of it at once; where a wave moves the light and the dense stream at
different velocities, the mixture answers faster. Both bring the chamber closer to
uniform hot gas. A real chamber lies between the two models; the
[comparison](#combustors-that-were-fired) shows where.

### Conditions at a plane

The gas between two planes is uniform, with its own `rho`, `c` and `U`. Across a plane,
with `Um = (U_1 + U_2)/2`:

```
volume: [u' + U p'/(rho c^2)]_2 - [u' + U p'/(rho c^2)]_1 = (U_2 - U_1) R(s) p'/p
axial:  (1 + M_2^2) s phi_2 - U_2 (1 - M_2^2) phi_2' - 2 U_2 u_v
            = (rho_1/rho_2) [(1 + M_1^2) s phi_1 - U_1 (1 - M_1^2) phi_1'] - Um (1 - rho_1/rho_2) phi_1'
u_v = (kappa^2/s)(U_2 phi_2 - a phi_1),   a = [(rho_1/rho_2)(U_1 + U_2) - (U_2 - U_1)]/2
```

`u'` contains `u_v` downstream. The first line is the balance of two gases: a pressure rise
compresses the burned gas that appears at the plane and the unburned gas that vanishes there, each
by its own amount, and `U/(rho c^2)` rises by just the difference. The planes stand for a gradual change over a distance much
longer than `U/omega`. A wave moves the gas to and fro through that gradient, and the
density it carries along gives the last term of the second line and `a` in place of `U_1`.
In uniform gas both lines are those of the last section.

New gas is given the temperature of the gas around it, as in the classical theory. Gas
that burns at constant enthalpy always has the flame temperature; in this balance it acts
like a response of `-(gamma - 1)/gamma`, about -0.16, and damps every mode.
`FixedFlameTemperature` adds it. The default leaves it out, which is the cautious choice.

The planes are placed so that burned share and specific volume advance in even steps. The
observed order of a frequency is between 1.2 and 2.0. With 24 planes the error was at most
0.08 % of the frequency and 0.4 % of the interaction index that sustains a mode.

## How the burning rate follows the pressure

`R(s)` is the relative oscillation of the burning rate over that of the
pressure. The mechanisms differ in *which* pressure they follow:

| Mechanism | `R(s)` | Pressure |
|---|---|---|
| sensitive time lag, `SensitiveTimeLag(n, tau)` | `n (1 - exp(-s tau))` | where the propellant burns |
| evaporating drops, `VaporizationResponse(t_v, x, t_p/t_v)` | see below | where the propellant burns |
| table, `fit_transfer_function(f, gain, phase)` | `sum_k a_k exp(-s k d)` | as the table was made |
| injection coupling, `InjectionCoupledResponse(streams)` | `-sum_i G_i(s) exp(-s tau_i)` | at the injector face, wherever it burns |

`CombinedResponse` adds mechanisms, and any function `R(s)` can be passed; a
plain function follows the local pressure.

### Injection coupling

`G_i = -(p_c/m)(m_i'/p')` is the injection admittance of one propellant. An
injector feels only the pressure at its own exit. For combustion at the face
this makes no difference. For combustion spread over the chamber it does: with
the same `R`, taking the local pressure instead changed the growth rate of 1L in
the test case by a fifth. A stream may state the velocity at which its
propellant moves to the flame; the travel time is then added to the lag of each
plane.

A gas pushes the chamber gas aside before it burns. A stream of a gas states the
density ratio to the burned gas, and the volume that enters at the face then follows
the pressure at once, the rest when it burns. A stream also carries an interaction index,
the relative change of the burning rate per relative change of its flow. At 1, the
default, what is injected burns; other values stand for a flame that the other propellant
or the mixing limits. [INJECTOR_ELEMENTS.md](INJECTOR_ELEMENTS.md#gas-posts) has the element for a
post of hot gas.

### Evaporating drops

Where vaporization limits the burning rate, `n` and `tau` need not be guessed. The mass
`M` of a drop fed at a constant rate and its vapour pressure `p_v` obey, in relative
perturbations,

```
w' = M'/2 + p'/2 + beta (p_v' - p'),   beta = x/((1 - x) ln(1/(1 - x))),   x = p_v/p
t_v dM'/dt = -w'
t_p dp_v'/dt = M'/2 + p'/2 - w'

R(s) = (2 t_v s)/(1 + 2 t_v s) * (beta + (1 - 2 beta) t_p s)/(2 (beta + t_p s))
```

with the lifetime `t_v` and `t_p/t_v = c R_v T^2/h^2` from the heat balance of the drop.
Slow changes give `R = 0`: what is injected burns, whatever the pressure. Fast ones give
`1/2 - beta < 0`. In between the drop drives the oscillation, with a real part of at most
0.4 to 0.6. The idea and the numbers are those of Heidmann and Wieber (NASA TN D-3749);
their formula is not legible in the scanned report, so the equations were set up again
from its statements. They hold below the critical pressure of the liquid. Oxygen at
5 MPa and more has no surface that evaporates in this sense.

### A flame from a simulation or a rig

A flame computed with CFD comes as gain and phase at a number of real frequencies. The
mode count needs a function of the complex `s`. A flame remembers the past for a finite
time, so its response is a sum of delayed answers, `sum_k a_k exp(-s k d)`. It has no poles,
which would upset the count. The lag can be at most half the inverse of the widest frequency
gap in the table, because a longer one turns the phase too far from one row to the next.

The weights minimize the misfit plus `lambda sum_k (a_k exp(D k d))^2`, the mean square of the
response to a pressure that decays at the rate `D`. The table itself chooses `lambda` and `D`,
by generalized cross-validation. Its scatter gives a standard error of the response at every
`s`, and that one of every growth rate: `-20 ± 25 1/s` means that the table does not
tell whether the mode grows. The error rises with the decay rate. Where it reaches a tenth of the
largest gain the search ends, because a mode that decays faster multiplies late answers that the
table cannot show, and the fitted function adds modes of its own there.

In 240 random chambers with noisy tables of known flames, 14 to 80 rows and 1 to 6 % scatter, two
thirds of 1083 growth rates were within one standard error of the exact value and 95 of 100
within 2.3. With fewer than 14 rows the scatter cannot be told from the flame, and the error is
too small. It does not contain what the scatter does not show: a wrong flame model, or the range
outside the table. The HTTP route warns when a mode lies there.

Averaging over the rows does not remove an error that all rows share: a wrong calibration of the pressure
sensors, a phase shift of an amplifier, a delay between two signals. Three optional inputs of the route state such
errors as standard uncertainties, `table_common_gain_error`, `table_common_phase_error_deg` and
`table_common_delay_error_s`. Each changes the response in a known way, by `R g`, `i R phi` and `-s R dt`, and the
derivative `ds/dR` carries the change to the growth rate. The answer keeps the parts apart:
`growth_rate_error_s` holds the scatter, `growth_rate_common_errors_s` the three common errors, and
`growth_rate_total_error_s` the root of the sum of the squares. A field that is left empty is not zero: the answer then
says which common errors are missing. `scripts/flame_table_coverage.py` turns known flames into tables with
4 % scatter and one common error each:

<!-- evidence:flame-table-coverage -->
| Error common to all rows | Scatter alone: within 1 | within 2 | With the common error: within 1 | within 2 |
|---|---|---|---|---|
| scatter only | 69 % | 95 % | 69 % | 95 % |
| gain 5 % | 39 % | 62 % | 72 % | 94 % |
| phase 5 degrees | 34 % | 58 % | 63 % | 94 % |
| delay 5 microseconds | 34 % | 57 % | 66 % | 94 % |
| all three | 19 % | 36 % | 63 % | 96 % |
<!-- /evidence -->

With a normal spread 68 % should lie within one and 95 % within two standard errors. The derivative is of first order. Where
two modes lie close together, as with a tuned absorber, larger changes are not proportional any more.

**Measured flames.** Nobody knows the true response of a measured flame, but two halves of one table that share no point have to
agree within their stated errors. `scripts/measured_flame_tables.py` divides five measured tables fifty times: a swirling flame of methane and
air at four amplitudes [PALIES-2011-FDF], as read from the figure by the authors of OSCILOS [OSCILOS-LONG], and a burner of the ring
combustor MICCA, as distributed with helmholtz-x [HELMHOLTZ-X]. The rules were committed before the calculation:

<!-- evidence:measured-flame-tables -->
| Table | Halves that are refused | Root mean square | Below 1 | Below 2 | All halves accepted: root mean square | Below 2 |
|---|---|---|---|---|---|---|
| flame B, amplitude 0.269 | 90 of 100 | 1.338 | 29 % | 96 % | 1.055 | 96 % |
| flame B, amplitude 0.509 | 45 of 100 | 0.825 | 75 % | 100 % | 0.873 | 99 % |
| flame B, amplitude 0.679 | 27 of 100 | 1.108 | 59 % | 95 % | 1.027 | 96 % |
| flame B, amplitude 0.848 | 34 of 100 | 0.912 | 75 % | 98 % | 1.044 | 96 % |
| burner of the ring combustor MICCA | 0 of 100 | 0.915 | 78 % | 97 % | 0.915 | 97 % |
<!-- /evidence -->

The stated error therefore holds for the scatter of these tables too. The division cannot show an error that both halves share. A half has 13 to 16
rows, and many halves of the swirling flame are refused because the fit misses them by more than a tenth of the largest gain; the whole
tables with 29 and 30 rows are accepted. The last two columns were added after this was known: they accept every half, also the worst.

## Absorbers

An absorber answers the wall pressure with the aperture velocity `u' = p'/Z`.
`Z` holds the inertia and the viscous and thermal losses of the opening (low
reduced frequency solution of Zwikker and Kosten), the stiffness of the cavity
and the jet loss `4 K rho u/(3 pi)` of a finite oscillation. The jet loss grows
with the amplitude, so the wall pressure amplitude at which the absorbers are
judged is an input.

`N` absorbers in a slot of width `w` give the wall one radial velocity, which
follows the mean of the pressure `-rho (s phi + U dphi/dz)` over the slot. The slot
couples all radial orders. Three are solved exactly; the sum over the others, the near
field, is known in closed form and has two parts:

- an added mass that does not depend on frequency, including the image of the
  slot in the injector face. It must not be added again as an end correction:
  `end_correction_m` covers only the flow on the scale of one aperture.
- a resistance `rho U` times a number that depends on the shape of the slot. A slot next to the
  face moves the gas along the face. Gas that enters there without transverse velocity
  then sheds a vorticity wave, which the flow carries away with its energy.

A few discrete absorbers also couple the azimuthal orders `|nu + j N|`; those
that propagate are included, which is how a single tube splits the 1T pair into
three modes. One set of orders serves the whole window: those that propagate below 1.3 times its
upper end. With up to eight absorbers a mode therefore depends a little on where
the window ends. In a chamber 0.2 m wide with three absorbers the second 1T mode decays with 250 1/s if
the window ends at 3.9 kHz and with 280 1/s if it ends at 14 kHz; with twelve absorbers
nothing changes.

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
  out, with the degree the dispersion function has in that part of `R`. The contour
  also gives the sum of the modes, and a pole that was not thought of would shift it.
  If the modes found have another sum, the list is refused (`contour_pole`). Only a pole
  closer to the mode it hides than 1 % of the window would stay unseen.
- *Modes on the edge.* The window is moved slightly and the extra modes are
  dropped.

Modes that decay faster than the damping window (10 % of `omega_max` by default) are
not listed. The count is a floating-point result. It missed none of the <!-- evidence:r4-modes -->3971<!-- /evidence --> proven modes of
900 acoustic networks on which other common searches fail ([study R-4](../research/r4_mode_searches/REPORT.md)). For a
chamber without absorbers it can be [proven](#proving-the-list) itself.

From Python every mode also says how far it is from the exact zero of these equations, estimated by one more step of Newton's method
(`root_error_s`). That is at the level of rounding. The error of the planes of heat release is far larger, and that of the
model larger still.

**Names.** `1T1L` is the first tangential, first longitudinal mode. When an
absorber or injector adds modes, those nearest to the same mode carry letters
(`1T-a`, `1T-b`). `-inj` marks a resonance of the injector elements with the
radial pattern of an order that does not propagate in the chamber.

### Proving the list

`certify_modes` repeats the count in ball arithmetic, in which every number carries a bound of
its error, and bounds the function between the points at which it is evaluated. The certificate
says that the window holds exactly the listed modes, and gives a disc around each one
that holds no other. It needs the package `python-flint`.

```python
from rocket_propulsion.acoustics.certify import certify_modes
from rocket_propulsion.acoustics.chamber_modes import AcousticChamber, CombustionPlane
from rocket_propulsion.acoustics.combustion_response import SensitiveTimeLag
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent

nozzle = conical_convergent(throat_radius_m=0.05, contraction_ratio=4.0, half_angle_deg=30.0,
                            throat_curvature_ratio=1.0, entrance_curvature_ratio=1.0)
chamber = AcousticChamber(0.1, 0.3, 1200.0, 6.0, 1.2, nozzle, (CombustionPlane(0.0, 1.0),))
proof = certify_modes(chamber, tangential_order=1, maximum_frequency_hz=4000.0,
                      response=SensitiveTimeLag(0.8, 1.5e-4))
for item in proof.modes:
    print(f"{item.mode.name}: {item.mode.frequency_hz:.1f} Hz, {item.mode.growth_rate_s:+.1f} 1/s")
print(f"nothing else between {proof.window.imag_minimum / 6.283185:.0f} and {proof.window.imag_maximum / 6.283185:.0f} Hz")
```

```
1T: 3535.8 Hz, +357.5 1/s
1T1L: 3986.9 Hz, +349.6 1/s
nothing else between 2829 and 4040 Hz
```

The proof is about the equations that the library solves, not about the chamber. The nozzle enters in the
discrete form in which it is marched, with an error of about 1e-7; `proof.nozzle_margin` is the relative error
of its answer that could change the count. Absorbers are not covered, and neither is a response that is a plain function
or an injector element. Such a request is refused, and so is one whose bounds are too wide.

Between the points the function is bounded by following the wave in two solutions of the equations at the middle of each piece. On
<!-- evidence:certified-discs -->1098<!-- /evidence --> random discs this bound was compared with the function at six points and was never below it.

<!-- evidence:certified-modes -->
| Chambers | Lists proven | Modes | Smallest `nozzle_margin` | Processor time of a chamber, median / largest (s) |
|---|---|---|---|---|
| random, 200, layered gas | 200 | 970 | 4e-05 | 0.9 / 3.2 |
| firings of the BKD, 5 | 5 | 27 | 1e-04 | 0.3 / 1.8 |
<!-- /evidence -->

## The energy budget

For every mode the acoustic energy balance of Cantrell and Hart is evaluated on
the computed mode shape. Each entry of `mode.budget` is an energy flux over twice
the stored energy, in 1/s, and they add up to `alpha`:

| Entry | Meaning |
|---|---|
| `combustion_response` | work of `R(s)`: positive drives the mode |
| `gas_generation` | momentum given to the new gas |
| `nozzle` | energy leaving through the nozzle entrance |
| `absorbers` | energy lost in the absorbers and in the flow over their slot |
| `closure` | what is left over |

`closure` is an independent check: it is zero to rounding, with absorbers too.

## Neutral curves

At a real frequency the dispersion relation is linear or polynomial in `R` and
can be solved for it. `neutral_curve` does this around a mode and writes the
result as the `n` and `tau` that just sustain the oscillation. It starts with the
secant method from the first-order estimate. Where that fails, which happens near an
absorber, it finds every root of the polynomial inside a square with the argument
principle and takes the smallest. The lowest point of the curve is sought between its frequencies as
well, so it does not depend on their number. A mode whose pressure node lies in the flame needs a
response without limit; there the curve ends.

A flame over several planes has as many solutions at each frequency. The one that needs least at the frequency of the mode is
followed. If another one needs less somewhere in the range, its index is lowered to zero with the lag held. The solution replaces
the first one if the oscillation then becomes this mode; otherwise it belongs to the curve of another mode. This concerns modes that need
an index above two, because they are strongly damped or have a pressure node in the flame: 3 of 777 curves in random chambers, whose smallest
index had been 11 to 99 % too high. SP-194
Eq. (4.2.2-23) gives the same curve once a damping factor is supplied; here the
chamber supplies it. For a LOX/CH4 chamber (the defaults of the HTTP route) 1T
needs `n > 0.429` in uniform hot gas and `n > 0.384` with cold methane near the
injector. In the hydrogen chamber BKD the needed index falls by 9 to 14 %.
Uniform gas therefore overstates the margin of a transverse mode. With 24 resonators
tuned to 1T, the uniform chamber needs `n > 0.705` at an amplitude of 5 % of the
chamber pressure.

### Proving the smallest index

`neutral_curve` looks for other solutions at some frequencies only. `certify_interaction_index` proves in ball arithmetic that none
needs less: up to 0.999 times the smallest index of the curve no time lag sustains an oscillation of the transverse pattern in the range of the
curve. It also proves that the smallest index itself does. Absorbers are not covered.

```python
from rocket_propulsion.acoustics.certify_index import certify_interaction_index
from rocket_propulsion.acoustics.chamber_modes import AcousticChamber, CombustionPlane, chamber_modes, neutral_curve
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent

nozzle = conical_convergent(throat_radius_m=0.05, contraction_ratio=4.0, half_angle_deg=30.0,
                            throat_curvature_ratio=1.0, entrance_curvature_ratio=1.0)
chamber = AcousticChamber(0.1, 0.3, 1200.0, 6.0, 1.2, nozzle, (CombustionPlane(0.0, 0.5), CombustionPlane(0.05, 0.5)))
curve = neutral_curve(chamber, chamber_modes(chamber, tangential_order=1, maximum_frequency_hz=4500.0)[0])
proof = certify_interaction_index(chamber, curve)
print(f"{curve.mode.name}: the smallest index is between {proof.insufficient_index:.5f} and {proof.sufficient_index:.5f}")
```

```
1T: the smallest index is between 0.40973 and 0.41014
```

The range of a curve can hold a part of the curve of the next mode. If that mode needs less there, the proof stops with the code
`smaller_index` and names the frequency; a smaller `relative_span` of the curve then separates the two. In the table such cases were
traced back to the mode they belong to. It holds the first four modes of the random chambers above and of the five firings:

<!-- evidence:certified-indices -->
| Chambers | Curves | Index proven | Next mode needs less at the end of the range | Undecided | Processor time of a curve, median / largest (s) |
|---|---|---|---|---|---|
| random, 200 | 777 | 768 | 9 | 0 | 1.4 / 9.1 |
| firings of the BKD, 5 | 15 | 13 | 2 | 0 | 2.8 / 8.4 |
<!-- /evidence -->

## Derivatives

At a mode `D(s, p) = 0` holds for every value of an input `p`, so its change follows from the dispersion
function alone: `ds/dp = -(dD/dp)/(dD/ds)`. `sensitivity.mode_derivatives` takes a function that builds the chamber
from named inputs, evaluates `D` at the known mode for a slightly larger and a slightly smaller value of
each, and searches nothing. What lies between the inputs and the chamber, such as the burned gas of a pressure and a
mixture ratio, is differentiated with it. With `derivatives=true` the route returns the change of growth rate and
frequency for each of its numerical inputs, the others held.

`sensitivity.index_derivatives` does the same for the smallest interaction index. At the lowest point of the neutral
curve a small change of the frequency does not change `n`, so the change of the response at that frequency is enough.

In random chambers with twelve inputs, with and without absorbers, the derivatives agree with differences of
complete solutions within 1e-6 (`tests/test_sensitivity.py`). They rank inputs and carry small uncertainties. They do not replace a
scan. `scripts/linear_range.py` lets flames grow and shrink by 10 % and compares the change of the growth rate with the straight
line:

<!-- evidence:linear-range -->
| Chamber | Changes | Missed in the median | 90 % of cases below | Largest |
|---|---|---|---|---|
| Without absorbers | 120 | 1 % | 9 % | 20 % |
| Tubes tuned to the mode | 120 | 2 % | 22 % | 58 % |
<!-- /evidence -->

Three limits are part of the answer. `nearest_mode_distance` gives the distance to the next mode, and the warning `modes_close`
appears below 1 %: the closer a second mode, the shorter the line, and where two modes merge there is no
derivative. `absorbers_present` recalls the second row of the table. `no_derivative` names an input at whose value the mode
jumps, for example the position of a slot at which a plane of the flame changes from one edge of the slot to the other.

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
however strong it starts.

**Read the amplitude as an upper bound.** In the combustor CVRC, the only one with
measured limit cycles that was compared, it comes out 1.8 to 10 times too large, and in
one test the calculation finds no end of the growth at all
([report](../validation/cvrc_limit_cycle/REPORT.md)). There the flame ends the growth,
not the steepening wave. A response that depends on the amplitude, and oscillations that
only a pulse starts, are in [NONLINEAR_OSCILLATIONS.md](NONLINEAR_OSCILLATIONS.md).

## Verification

Tests: `tests/test_nozzle_admittance.py`, `test_combustion_response.py`,
`test_absorbers.py`, `test_contour_roots.py`, `test_chamber_modes.py`,
`test_layered_gas.py`, `test_gas_profile.py`, `test_vaporization_response.py`,
`test_transfer_function.py`, `test_element_dynamics.py`, `test_gas_post.py`,
`test_limit_cycle.py`, `test_firing_comparison.py`, `test_api_acoustics.py`,
`test_euler_modes.py`, `test_certify.py`, `test_certify_index.py`.

| Check | Result |
|---|---|
| Nozzle: compact limit `M (gamma - 1)/2` | 1e-10 |
| Nozzle with linear steady velocity (hypergeometric solution; Tsien, Marble and Candel), 15 cases | 4e-9 |
| Three-dimensional nozzle modes against an independent integration in mass flow, total enthalpy and transverse velocity | 1e-9 |
| Nozzle step count, 400 random nozzles at 10 steps per piece | error of `y` over `1 + abs(y)`: median 7e-8, largest 1e-4 |
| The same for short waves, `abs(s) L_nozzle/c` from 10 to 100, where the number of steps grows with the frequency | largest 1.3e-5 in 167 random nozzles; with a fixed number, as in 0.10.0, up to 7e-2 |
| Closed cylinder: all modes of three tangential orders | none missing, none added, 1e-11 |
| Two-wave closed form with constant nozzle admittance | 1e-10 |
| Crocco's minimum index as `M -> 0` | 2e-4 |
| Linearised Euler equations with combustion spread over the chamber (Chebyshev collocation, own code) | differences fall with `M^2`; at `M = 0.1`: 0.1 % (1L), 1.2 % (1T), 0.2 % (1T1L) of `alpha`; at `M = 0.2`: 0.2 %, 4.5 %, 0.8 % |
| The same, driven from the injector face, with and without travel to the flame | differences fall with `M^2`; at `M = 0.1` up to 2.7 % of `alpha` |
| Slot with absorbers against a finite-volume solution in `(r, z)` | 1.5e-5 and 1.7e-4 of `abs(s)` for two slot positions |
| Chambers without a response, with spread combustion, absorbers and two amplitudes | no mode grows |
| A vanishing absorber (coupled orders) against the chamber without one (orders one by one), next to an injector resonance | the same five modes within 0.05 Hz and 0.05 1/s |
| The same in a campaign of 880 random chambers with uniform or layered gas, time lags, liquid passages and gas posts | 3000 modes within 2e-5 of `abs(s)`; injector patterns closer together than 2e-4 are listed once, with multiplicity two |
| Energy budget without absorbers, 2200 modes of random chambers | closes to 1e-13 of the frequency |
| Energy budget with absorbers in a flow, two amplitudes | closes to 1e-9 of its largest entry |
| Modes at finite absorber amplitude against Newton's method from 56 starting points | none missed |
| A neutral point inserted as `n` and `tau` | `alpha = 0` within 1e-5 1/s |
| Layers of equal gas against the uniform chamber | 371 modes, 4e-14 |
| Complete linearised Euler equations, with entropy and vorticity, for a density that falls to a quarter or to 15 % along the flame | below 0.2 % of `abs(s)` at `M = 0.1`, falling with `M^2`; driven locally and from the face |
| Complete linearised Euler equations from the face to the throat in a separate program: 50 random chambers with layered gas, absorbers and answering flames ([report](../verification/euler_modes/REPORT.md)) | the same number of modes in all 50. Growth rates, over the damping of the mode: within 4 % at `M` of 0.12 to 0.24 and 1.3 % at a quarter of it, in one chamber with very dense unburned gas 14 % and 3 %. Frequencies: 0.3 % and 0.08 % |
| Closed chamber with varying density against finite volumes | 0.05 Hz (0.2 Hz for 1L) |
| Absorber slot in layered gas against finite volumes in `(r, z)` | 4e-4 of `abs(s)` |
| Means over a slot in a flow against quadrature | 1e-4 |
| Three solved radial orders and the closed near field against twelve solved ones, slot at the face in a flow | 1 % of the growth rate |
| Random chambers with layered gas, without a response and with gas posts | 1400 modes, none grows |
| Evaporating heptane drops: largest in-phase response | 0.415; the report states 0.42 |
| The same drop equations integrated in time | 2e-3 |
| Table of a time lag, read back as a response, against its formula | the same modes, 1 1/s |
| Limit cycle of two modes, closed form | 1e-8 |
| Limit cycle of twenty equally growing modes: sawtooth with first harmonic `8 gamma alpha L/((gamma + 1) c pi)` | 2 % |

## Comparison with experiments

### An absorber on a cylinder

Oschwald et al. (2008) measured in cold air, in a chamber of 100 mm radius and 40 mm
length with one tube of 12.4 mm bore on the wall. Near 1T they report three
resonances for a tube of 0.85 chamber radii. The model gives three:
931, 1005 and 1067 Hz at 0.8532 R, the middle one with its pressure node at the
tube and therefore unchanged. The other two exchange their damping at 0.850 R;
the paper calls 0.8532 R, a quarter wave of 1T, the tuned length. That is a check
of the tuning rule, not a comparison with a measured optimum; the measured line
widths are not compared here.

![Two stacked charts over the tube length divided by the chamber radius, from 0.72 to 1. Top: frequencies near 1T; the upper coupled mode falls from 1200 to 1027 Hz, the lower from 978 to 827 Hz, and the mode with a pressure node at the tube stays at 1005 Hz. Bottom: decay rates of the coupled modes, which cross at 25 per second near 0.85, where a dashed line marks the quarter-wave length 0.8532 R](media/absorber-tuning.png)

*Computed with `python -m scripts.plot_acoustics_evidence`; the dashed line is the tuned
length stated by Oschwald et al.*

### Damping without a flame

Two cold experiments were compared under the [rules](../validation/README.md) that fix every choice before the calculation.
Neither source states an error of its measurement.

- **A ring of 42 tubes on a cylinder of cold air** [OSCHWALD-MARPERT-2011]. The frequencies of 1T and 2T are right within
  about 1 % for tubes from zero to one chamber radius, 1R− is 2 % high. The decay that the tubes add is 0.9 to 1.5 times the
  computed one in the median, and up to twice where the mode sits in the tubes. The bare chamber has losses of its own, 21 1/s for
  1T, which the model does not contain. [Report](../validation/cold_absorber/REPORT.md)
- **A liner of tubes of 0.6 mm** [JONES-WATSON-PARROTT-2005]. With the printed depth the computed resonance lies 13 % too low.
  One fitted depth brings resistance and reactance at all other frequencies within −8 to +22 % and 7 %. The loss of narrow
  tubes is right; the printed dimensions and the measured resonance do not fit together, and the published data do not say
  why. [Report](../validation/ct57/REPORT.md)

### Combustors that were fired

The BKD of DLR Lampoldshausen has 42 coaxial elements and a bore of 80 mm
([report](../validation/bkd/REPORT.md)). The CVRC of Purdue University has one element and an
oxidizer post of variable length ([report](../validation/cvrc/REPORT.md)). Neither source states an
error of its measurement, so the tables show differences and no verdict.

**Without a fit.** Nobody knows the length of the flame before the first firing. The layered model
therefore predicts a range, here for flames of 0.3 to 0.7 chamber lengths. The ends are a
judgement. `python -m scripts.firing_comparison` prints this table.

<!-- evidence:firing-table -->
| Combustor | Quantity | Measured | Uniform hot gas | Layered, flame of 0.3 to 0.7 chamber lengths |
|---|---|---|---|---|
| BKD, LOX/H2 | 1T at LP1 | 10800 Hz | 12487 (+15.6 %) | 10324 to 11575 (-4.4 % to +7.2 %) |
| BKD, LOX/H2 | 1T at LP4 | 10260 Hz | 11612 (+13.2 %) | 10157 to 11045 (-1.0 % to +7.7 %) |
| BKD, LOX/H2 | 1T at 77.6 bar | 10400 Hz | 11928 (+14.7 %) | 10300 to 11282 (-1.0 % to +8.5 %) |
| BKD, LOX/H2 | frequency ratio 2T/1T | 1.618 | 1.650 (+1.9 %) | 1.526 to 1.558 (-5.7 % to -3.7 %) |
| BKD, LOX/H2 | frequency ratio 3T/2T | 1.362 | 1.371 (+0.6 %) | 1.304 to 1.311 (-4.3 % to -3.7 %) |
| BKD, LOX/H2 | frequency ratio 4T/3T | 1.249 | 1.263 (+1.1 %) | 1.216 to 1.218 (-2.6 % to -2.4 %) |
| BKD, LOX/H2 | growth rate of 1T near LP1 | -2124, -2287 1/s | -1100 (+1106) | -2724 to -1479 (-518 to +726) |
| BKD, LOX/H2 | growth rate of 1T at LP1, not isolated | -200 1/s | -1100 (-900) | -2724 to -1479 (-2524 to -1279) |
| BKD, LOX/LNG | 1T in test C | 4700 Hz | 8778 (+86.8 %) | 4736 to 6078 (+0.8 % to +29.3 %) |
| BKD, LOX/LNG | 1T in test A | 5000 Hz | 9196 (+83.9 %) | 5015 to 6459 (+0.3 % to +29.2 %) |
<!-- /evidence -->

![Dot chart of the first tangential mode in five firings. LOX and hydrogen at 70, 77.6 and 80 bar: measured 10.8, 10.4 and 10.3 kHz; layered gas with flames of 0.3 to 0.7 chamber lengths from 4 percent below to 8 percent above; uniform hot gas 16, 15 and 13 percent above. LOX and natural gas at 60 and 50 bar: measured 5.0 and 4.7 kHz; layered gas 0 to 29 percent above; uniform hot gas 84 and 87 percent above](media/validation-first-tangential.png)

*Computed with `python -m scripts.plot_acoustics_evidence`.*

- The cold fuel explains the frequency of 1T. With uniform gas it comes out 13 to 16 % too high
  with hydrogen and 84 to 87 % with natural gas. The range of the layered model contains the
  measured value in the three firings with hydrogen and begins 0.3 and 0.8 % above it in the two
  with natural gas.
- The ratios of the higher tangential modes are 2 to 6 % too low for every flame length, worse
  than with uniform gas. The model collects these modes too strongly at the injector.
- The damping is not confirmed. Two measured values contradict each other: 2124 and
  2287 1/s for a load point like LP1, and 200 1/s for LP1 itself. The model agrees with the first
  and is wrong by a factor of seven or more for the second. The source leaves the difference open.

**With one fitted firing.** Each line sets the length of the flame from one frequency and predicts
the rest.

<!-- evidence:bkd-fits -->
| Fit | Flame over chamber length | Its error for 1 % in the fitted values, % | Factor on the sound speed | Condition number | 1T of the other firings, % | Ratios that were not fitted, % |
|---|---|---|---|---|---|---|
| flame from LP1 | 0.52 | ± 6.9 | 1.000 | 1 | +2.5 … +2.8 | -5.3 … -2.6 |
| flame from LP4 | 0.64 | ± 8.4 | 1.000 | 1 | -3.1 … +0.1 | -5.6 … -2.5 |
| flame from 77.6 bar | 0.65 | ± 7.8 | 1.000 | 1 | -3.3 … -0.1 | -5.6 … -2.5 |
| flame from test C | 0.72 | ± 3.5 | 1.000 | 1 | -0.5 | – |
| flame from test A | 0.71 | ± 3.3 | 1.000 | 1 | +0.5 | – |
| flame and sound speed from LP1 | 0.13 | ± 27 | 0.877 | 26 | -1.6 … -0.4 | -1.5 … -1.0 |
<!-- /evidence -->

A flame length from one firing carries over to the others with the same propellants. The ratios stay too low.
The last line sets two numbers and repairs them, with a flame of 27 mm and a sound speed lowered to 88 %. These
are effective numbers, not properties of the flame. In a large-eddy simulation of the same chamber (Urbano
et al. 2016) the gas still heats up 100 mm behind the injector, and it leaves the chamber at
91 to 97 % of the equilibrium temperature, not at the 77 % that such a sound speed would mean.

**The growth rates of the CVRC** come from linear fits to the first cycles of the
instability. The model needs three numbers that nobody measured: how strongly the flame answers the oxidizer
flow, after which time, and the temperature of the burned gas. They are fitted to every choice of two or more
of the four lengths at which the mode grows. Ten of the eleven choices determine them, with similar
results: 2.1 to 2.3, 0.25 to 0.28 ms and 2040 to 2220 K.

<!-- evidence:cvrc-predictions -->
| Quantity | Measured | Predicted over all fits that did not use it | Fits |
|---|---|---|---|
| frequency of 1L, 190.5 mm | 1280 Hz | 1229 … 1270 Hz | 10 |
| frequency of 1L, 165.1 mm | 1260, 1290 Hz | 1252 … 1286 Hz | 3 |
| frequency of 1L, 139.7 mm | 1300, 1330 Hz | 1279 … 1305 Hz | 3 |
| frequency of 1L, 101.6 mm | 1370, 1410 Hz | 1362 … 1411 Hz | 4 |
| frequency of 1L, 95.3 mm | 1360 Hz | 1406 … 1431 Hz | 4 |
| growth rate of 1L, 165.1 mm | 148, 165 1/s | 127 … 157 1/s | 3 |
| growth rate of 1L, 139.7 mm | 247, 270 1/s | 246 … 283 1/s | 3 |
| growth rate of 1L, 101.6 mm | 179, 318 1/s | 130 … 143 1/s | 4 |
| growth rate of 1L, 95.3 mm | 37 1/s | 18 … 178 1/s | 4 |
<!-- /evidence -->

The computed growth is strongest for posts of 118 to 126 mm and small at both ends, as measured. Two things do not fit.
No choice gives the rates at 95.3 and 101.6 mm together, because the measured rate falls faster towards short posts. And at 190.5 mm
the sign is open where no growth was seen.

![Two stacked charts over the length of the oxidizer post, 92 to 198 mm. Each shows eight measured values and the range of ten fits. Top: the computed frequency falls from about 1410 to 1245 Hz; 1360 Hz at 95.3 mm lies 18 Hz below the range, 1330 Hz at 139.7 mm and 1280 Hz at 190.5 mm lie up to 20 Hz above it, the others in it or at its edge. Bottom: the computed growth rate rises to 268 to 330 per second near 122 mm and falls to between minus 11 and plus 37 at 190.5 mm, where no growth was seen; at 101.6 mm one test lies in the range and one far above](media/validation-post-length.png)

*Computed with `python -m scripts.plot_acoustics_evidence`. The range contains the lengths to which a fit was set.*

**What the comparison rests on.**

- Both measured decay rates come from Chemnitz et al. (2017). The mode of LP1 itself is not
  isolated in the spectrum. Armbruster et al. (2020) find that at LP1 the flame takes about as
  much energy out of 1T as it feeds in, which is why a rate can be compared with a passive
  model at all.
- The gas of a layer comes from the state of the propellants at the injector, for the burned gas and for the unburned fuel.
- The ratios of the tangential modes are means over 92 load points from 50 to 80 bar.
- The bore of the CVRC, its throat and its post come from a later paper about the same rig
  (Xu and Duraisamy 2018), and flows and temperatures from Garby et al. (2013);
  the flame length of 70 mm is the one of a published quasi-one-dimensional model. With 50 to
  150 mm and a new fit to 139.7 and 165.1 mm for each length, the predicted rates are 119 to 181 1/s at
  101.6 mm, 3 to 94 1/s at 95.3 mm and 32 to 35 1/s at 190.5 mm.

**Published computations.** `python -m scripts.firing_comparison --computed` prints this table.
These are other models, not measurements.

<!-- evidence:firing-computed -->
| Combustor | Quantity | Published result | Uniform hot gas | Layered, flame of 0.3 to 0.7 chamber lengths |
|---|---|---|---|---|
| BKD, linearised Euler equations | growth rate of 1T, 113 K hydrogen | -1480 1/s | -1027 (+453) | -2308 to -1373 (-828 to +107) |
| BKD, linearised Euler equations | growth rate of 1T, 80 K hydrogen | -1995 1/s | -1026 (+969) | -2376 to -1359 (-381 to +636) |
| Seven elements, LOX/methane, large-eddy simulation | 1T | 8000 Hz | 12550 (+56.9 %) | 9189 to 10985 (+14.9 % to +37.3 %) |
| Seven elements, LOX/methane, large-eddy simulation | 1L | 4000 Hz | 4073 (+1.8 %) | 3879 to 4060 (-3.0 % to +1.5 %) |
<!-- /evidence -->

The linearised Euler equations contain no flame response (Chemnitz et al. 2017). The size of the
damping agrees; the influence of the hydrogen temperature does not appear in this model. In the
large-eddy simulation 1T is slower than in any flame of the range. Flames of 100 and 135 mm in
this chamber of 138 mm give 9.1 and 8.4 kHz.

## Using the results

- With a gaseous or boiling fuel use layered gas. Uniform gas overstates the frequency and the
  margin of every transverse mode, and the HTTP route warns about it.
- When a measured frequency exists, set `combustion_length_m` to it. In the BKD this predicts 1T
  of the other load points within about 3 %. It does not confirm the damping, and an error of 1 % in the
  frequency moves the length by 3 to 8 %.
- An absorber is tuned to the frequency of the layered chamber, and tested over the range that
  the unknown flame length leaves open. In `examples/thrust_to_stability.py` 1T lies between
  3180 and 3650 Hz, depending on the flame, and at 4450 Hz with uniform gas. Tubes for 3400 Hz
  do not help with the shortest flame. Tubes for 3900 Hz raise the needed interaction index in
  the worst case from 0.50 to 0.67.
- `R(s)` is the weakest link. Without measured or simulated data a design is judged by
  scanning the lag, or by the neutral curve: a larger minimum index is a larger margin.
- Combustion spread over the chamber lowers the driving of longitudinal modes
  and moves the damping. Compare `face` with a distribution before trusting a
  margin.
- Absorbers act near their tuning frequency. In the example, tubes tuned to 1T
  turn a growth of +560 1/s at 3673 Hz (118 mm posts) into a decay of 57 1/s, but
  make the oscillation at 3124 Hz of 140 mm posts worse: +258 instead of +95 1/s.

## Limits

- Linear waves in a circular cylinder. The gas may change along the axis; each layer is a mean
  over the section, without a hot core or a cold wall film.
- Burned and unburned gas share one velocity and do not mix. That is the strong limit of the
  layering (see above). A drag between them with one time constant was tried and dropped: it would damp the first
  tangential mode of the BKD twice as much as measured ([R-2](../research/r2_common_motion/NOTE.md)).
- Terms of order `M^2` are incomplete. The metadata limit the nozzle-entrance Mach number to 0.4.
- The vorticity and entropy shed at the combustion planes are not carried on to the nozzle, where they would make
  sound. If they reached it unmixed, the growth rates of tangential modes would change by 1 % of the
  damping in the median and up to 11 % with combustion spread along the chamber, and by 29 % and up to the whole damping with all
  combustion at the face ([report](../verification/euler_modes/REPORT.md#what-the-echo-would-do)).
- The density of layered gas is taken to change slowly against the way that the gas drifts in one oscillation. With
  unburned gas more than about seven times as dense as the burned gas this costs up to 14 % of the damping.
- No entropy waves in the chamber, no drag of droplets, no wall friction, no baffles, no liner
  along the whole wall, no annular chamber.
- At most four absorber slots, and no combustion inside a slot.
- No loss at the chamber wall. In a cold test without a nozzle that loss dominates.
- The burning-rate response is an input, except for drops that evaporate below the critical
  pressure. Nothing here says which `n` and `tau` a coaxial injector has.
- The limit cycle covers longitudinal modes with quadratic gas dynamics only; the flame's own saturation is left out and matters more.

## References

- **CROCCO-SIRIGNANO-1967**: AGARDograph 117 (bibliographic citation)
- **NASA-CR-121129-BELL-ZINN-1973**: <https://ntrs.nasa.gov/citations/19730009080>
- **NASA-TECH-BRIEF-B73-10233**: <https://ntrs.nasa.gov/citations/19730000233>
- **NASA-SP-194-1972**: <https://ntrs.nasa.gov/citations/19720026079>
- **NASA-TN-D-3749-HEIDMANN-WIEBER-1966**: <https://ntrs.nasa.gov/citations/19670003840>
- **OSCHWALD-MARPERT-2011**: <https://www.eucass-proceedings.eu/articles/eucass/pdf/2012/01/eucass2p339.pdf>
- **JONES-WATSON-PARROTT-2005**: <https://ntrs.nasa.gov/citations/20050214753>
- **OSCHWALD-2008-ABSORBER**: <https://core.ac.uk/download/11136316.pdf>
- **ARMBRUSTER-2021-BKD**: <https://core.ac.uk/download/355872142.pdf>
- **URBANO-2016-BKD**: <https://cerfacs.fr/wp-content/uploads/2017/01/CFD_Urbano_15677.pdf>
- **GROENING-2013-BKD**: <https://www.eucass.eu/component/docindexer/?task=download&id=4282>
- **CHEMNITZ-2017-BKD**: <https://www.epc.ed.tum.de/fileadmin/w00cgc/aer/Forschung/SFB_SS2017/05_Chemnitz.pdf>
- **URBANO-2013-BKD**: <https://www.epc.ed.tum.de/fileadmin/w00cgc/aer/Forschung/SFB_SS2013/12-SP2013.pdf>
- **ARMBRUSTER-2020-BKD**: <https://elib.dlr.de/137686/1/Armbruster2020_PROCI_BKD_RI.pdf>
- **WAXENEGGER-WILFING-2020-BKD**: <https://arxiv.org/abs/2011.14985>
- **MARTIN-2021-BKD-LNG**: <https://elib.dlr.de/145843/1/1.b38289.pdf>
- **YU-2011-CVRC**: <https://www.eucass-proceedings.eu/articles/eucass/pdf/2012/01/eucass2p297.pdf>
- **GARBY-2013-CVRC**: <https://doi.org/10.1016/j.crme.2012.10.020>
- **XU-DURAISAMY-2018-CVRC**: <https://arxiv.org/abs/1809.08684>
- **FREZZOTTI-2015-CVRC**: <https://core.ac.uk/download/54527228.pdf>
- **SHARMA-2023-METHANE-LES**: <https://arxiv.org/abs/2311.15034>
- **GOLUB-HEATH-WAHBA-1979**: <https://doi.org/10.1080/00401706.1979.10489751>
- **WAHBA-1983-INTERVALS**: <https://pages.stat.wisc.edu/~wahba/stat860public/lect/lect13/lect13.pdf>
- **TSIEN-1952**, **MARBLE-CANDEL-1977**, **CANTRELL-HART-1964**,
  **ZWIKKER-KOSTEN-1949**, **TIJDEMAN-1975**, **INGARD-ISING-1967**,
  **ZINN-1970**, **DELVES-LYNESS-1967**, **CULICK-1976**, **AWAD-CULICK-1986**
  (bibliographic citations; not read)

Full records, with what was read of each source, are in
[REFERENCES.md](REFERENCES.md).
