# Screech of engines with coaxial hydrogen elements

An engine with liquid oxygen and hydrogen from coaxial elements starts to oscillate in a tangential mode when its hydrogen gets too cold. NASA used this as a scale: the lower the hydrogen temperature at which an
injector begins to screech, the more stable it is. This page says what the library calculates of it, what 197 firings say about the calculation, and why no model here can clear a new injector.

| Module | Answer |
|---|---|
| `injection.gas_dome` | how the flow of a gas from a dome through short annuli follows the chamber pressure |
| `acoustics.spray_response` | how the vapor of the oxygen drops follows it ([guide](NONLINEAR_OSCILLATIONS.md)) |
| `acoustics.chamber_modes` | frequency and growth rate of the mode with such responses ([guide](ACOUSTIC_STABILITY.md)) |

## Gas from a dome

The hydrogen leaves a dome behind the face plate through annuli that are much shorter than a wavelength. The entrance loss, the inertia of the gas in the annulus, the loss at the metering end and the compressibility of the gas in the dome give the
response of the flow in closed form [NASA-TN-D-4040-FEILER-HEIDMANN-1967]:

```
m'/p_c' = -m/Z(s),   Z = 2 dp_2 + e_2 (2 dp_1 + s (L/A) m) + e_1 e_2 m a^2/(V s),   e_k = 1 + dp_k/(rho a^2)
```

NASA's injector with 421 elements at 73 K, a little above its transition, and at 40 K:

```python
from math import pi

from rocket_propulsion.injection.gas_dome import GasDome
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

hydrogen, inch = reference_fluid("parahydrogen"), 0.0254
for temperature in (73.0, 40.0):
    gas = hydrogen.state_tp(temperature, 2.07e6)
    dome = GasDome(volume_m3=46.0 * inch**3, entrance_area_m2=9.12 * inch**2, exit_area_m2=4.617 * inch**2,
                   inertia_per_m=(0.377 / 9.12 + 0.1206 / 4.617) / inch,
                   density_kg_m3=gas.density_kg_m3, sound_speed_m_s=gas.speed_of_sound_m_s, mass_flow_kg_s=4.67)
    follows = dome.admittance(2j * pi * 3400.0, total_mass_flow_kg_s=28.1, chamber_pressure_pa=2.07e6)
    print(f"{temperature:.0f} K: resonance {dome.resonance_hz:.0f} Hz, pressure drop {(dome.entrance_drop_pa + dome.exit_drop_pa) / 1e5:.1f} bar, response {abs(follows):.2f}")
```

```
73 K: resonance 2489 Hz, pressure drop 2.2 bar, response 0.76
40 K: resonance 1732 Hz, pressure drop 0.8 bar, response 1.38
```

The response is the relative change of the whole propellant flow over the relative change of the chamber pressure. Cold hydrogen is dense, needs little pressure drop and follows the chamber more. A flow that follows in step
damps, because less is injected when the pressure is high. It drives when it burns about half a period later. The burning time is therefore part of every stability statement, and nobody has measured it for these elements.

Four balances of the source, solved as linear equations for 50 random injectors, give the same response to nine digits.

The form **Combustion → Injector elements → Gas dome** and the route `/api/v1/injection/gas-dome` draw the response over the frequency and its largest value over the temperature of the hydrogen.

## Can a model foretell an injector it has not seen?

NASA cooled the hydrogen of one engine with 13 injectors of 421 elements, and one of them at seven pairs of pressure and contraction ratio, until it screeched [NASA-TN-D-3373-WANHAINEN-1966] [NASA-TN-D-4733-WANHAINEN-1968]. Four models get
their constants from one injector and must give the transition temperature of all others. The limit was [declared](../validation/nasa_screech/declaration.json) before the calculation: 80 % of the transitions within 20 %, separately for injectors
and for operating points.

<!-- evidence:screech-models -->
| Model | Constants from one injector: other injectors | The same injector at other pressures and contraction ratios | Constants from all injectors but the one asked for | Firings without a transition on the right side |
|---|---|---|---|---|
| velocity ratio | 56 of 63 | 15 of 39 | 70 of 79 | 22 of 34 |
| correlation | 43 of 63 | 36 of 39 | 62 of 79 | 17 of 34 |
| feed coupling | 20 of 63 | 26 of 39 | 14 of 79 | 27 of 34 |
| chamber | 4 of 63 | 15 of 39 | 25 of 79 | 29 of 34 |
<!-- /evidence -->

**No model is general.** A constant ratio of the injection velocities, NASA's first rule, carries over to other injectors and fails at other pressures. NASA's second correlation does the opposite, although its
exponents were fitted to these firings. The models with physics in them, the feed coupling of Feiler and Heidmann and the chamber mode of this library, are worse than both. The [report](../validation/nasa_screech/REPORT.md) has every injector.

## And one from another series?

The same firings show something simpler: the velocity of the hydrogen at the transition depends on the bore of the oxygen tube and hardly on anything else that was varied. That rule was fixed from 113 transitions, with a range that holds
90 % of new injectors, before two other reports of the same program were opened [NASA-TM-X-2982-HANNUM-1974] [NASA-TN-D-4851-SALMI-1968]. They have 157 to 992 elements in the same chamber.

<!-- evidence:screech-series -->
| Injectors | Transitions | Hydrogen velocity, m/s | Measured over rule: bore of the oxygen tube | Measured over rule: area of all oxygen tubes | Measured over rule: velocity ratio | Measured over rule: correlation |
|---|---|---|---|---|---|---|
| 157 elements, NASA TM X-2982 | 3 | 265 to 293 | 1.71 to 1.89 | 0.79 to 0.87 | 0.64 to 0.71 | 1.56 to 1.72 |
| 992 elements, NASA TN D-4851 | 7 | 124 to 220 | 0.24 to 0.42 | 0.46 to 0.82 | 0.38 to 0.77 | 0.26 to 0.54 |
| 397 elements, NASA TN D-4851 | 4 | 36 to 68 | 0.17 to 0.33 | 0.17 to 0.32 | 0.13 to 0.29 | 0.15 to 0.37 |
| 201 elements, NASA TN D-4851 | 1 | 41 | 0.26 | 0.15 | 0.13 | 0.25 |
<!-- /evidence -->

**The rule fails, and so do the three others.** The telling case is the injector with 397 elements: bore, flow per element and hydrogen area are nearly those of the 421 elements that gave the rule, and it screeches only at a third to a sixth
of the hydrogen velocity. The clearest difference is where the elements sit. The 397 fill the face evenly up to the wall. The hexagonal pattern of 421 leaves a ring at the wall empty, to which the authors of the later
report attribute its poor stability. No model of this library knows that ring.

<!-- evidence:screech-new-series -->
| Rule over the | Measured over rule, new injector of the same series | Injector of another series |
|---|---|---|
| bore of the oxygen tube | 0.75 to 1.33 | 0.06 to 4.3 |
| area of all oxygen tubes | 0.75 to 1.33 | 0.06 to 3.2 |
<!-- /evidence -->

Both ranges come from [the same calculation](MODEL_ERRORS.md); they differ only in what counts as one experiment, an injector or a series. The second is seven times as wide on a logarithmic scale. Leaving out single
injectors of one series says next to nothing about the next engine. The [report](../validation/nasa_screech_elements/REPORT.md) also shows what details of the element do.

## What follows for a design

- The library has no function that says whether an injector screeches. The rule above is kept with its comparison, not offered.
- Use these models to see trends at fixed injector: colder hydrogen, a larger annulus and a smaller pressure drop make it less stable. Do not use them to clear an injector.
- The highest hydrogen velocity at which any of the 144 transitions began is 386 m/s, with oxygen tubes that stood 19 mm out of the face. For tubes that end flush with the face it is 293 m/s. That is an observation in one
  chamber of 0.27 m, not a limit for others: the oscillation of a larger chamber is slower.
- What would settle it: firings in which only the pattern of the elements changes, and a chamber of another size with the same elements.

## Limits

- All elements see the same pressure and the dome has one pressure. A tangential mode has neither.
- The hydrogen side has no measured admittance to compare with.
- Transitions were found while the hydrogen cooled down. The gas stored in the lines makes flow and mixture ratio uncertain during that time; the reports state no error.

## References

- NASA-TN-D-4040-FEILER-HEIDMANN-1967: C. E. Feiler and M. F. Heidmann, *Dynamic Response of Gaseous-Hydrogen Flow System and Its Application to High-Frequency Combustion Instability*, NASA TN D-4040, 1967. <https://ntrs.nasa.gov/citations/19670019411>
- NASA-TN-D-3373-WANHAINEN-1966: J. P. Wanhainen, H. C. Parish and E. W. Conrad, *Effect of Propellant Injection Velocity on Screech in 20,000-Pound Hydrogen-Oxygen Rocket Engine*, NASA TN D-3373, 1966. <https://ntrs.nasa.gov/citations/19660011747>
- NASA-TN-D-4733-WANHAINEN-1968: J. P. Wanhainen, C. E. Feiler and C. J. Morgan, *Effect of Chamber Pressure, Flow Per Element, and Contraction Ratio on Acoustic-Mode Instability in Hydrogen-Oxygen Rockets*, NASA TN D-4733, 1968. <https://ntrs.nasa.gov/citations/19680021046>
- NASA-TN-D-4851-SALMI-1968: R. J. Salmi, J. P. Wanhainen and N. P. Hannum, *Effect of Thrust per Element on Combustion Stability Characteristics of Hydrogen-Oxygen Rocket Engines*, NASA TN D-4851, 1968. <https://ntrs.nasa.gov/citations/19680027043>
- NASA-TM-X-2982-HANNUM-1974: N. P. Hannum, L. M. Russell, D. W. Vincent and E. W. Conrad, *Some Injector Element Detail Effects on Screech in Hydrogen-Oxygen Rockets*, NASA TM X-2982, 1974. <https://ntrs.nasa.gov/citations/19740009393>
