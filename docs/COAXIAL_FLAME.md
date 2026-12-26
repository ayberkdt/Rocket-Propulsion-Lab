# Flame of a coaxial element

A coaxial element sends slow oxidizer through a fast annular stream of fuel. The flame between them ends where the oxidizer is used up. Its length
decides where the heat is released, and with it the acoustic modes of the chamber and the load of the wall near the injector.
`rocket_propulsion.injection.coaxial_flame` estimates it before a firing.

```python
from rocket_propulsion.injection.coaxial_flame import CoaxialElement, coaxial_flame, injected_stream
from rocket_propulsion.injection.injected_state import injected_state

oxygen = injected_stream(injected_state("oxygen", temperature_k=112.0, pressure_pa=7e6))
hydrogen = injected_stream(injected_state("parahydrogen", temperature_k=94.0, pressure_pa=7e6))
flame = coaxial_flame(CoaxialElement(3.6e-3, 4.0e-3, 4.5e-3), oxygen, hydrogen,
                      inner_mass_flow_kg_s=0.106, outer_mass_flow_kg_s=0.0264, pressure_pa=7e6)
print(f"{1e3 * flame.length_m:.0f} mm, with the extremes of the constant {1e3 * flame.shortest_m:.0f} to {1e3 * flame.longest_m:.0f} mm")
```

```
106 mm, with the extremes of the constant 90 to 127 mm
```

The form **Combustion → Injector elements → Coaxial flame** and the route `/api/v1/injection/coaxial-flame` also draw the length over the width of the fuel gap, and hand the length on to the
chamber modes.

## Model

The oxidizer draws the fuel in. It has drawn in enough where the mixture is stoichiometric [SCHUMAKER-2008-COAX]:

`L/d = C / (X M^(1/2))`

- `X` is the share of the oxidizer in the volume of the stoichiometric mixture, with the densities at injection.
- `M` is the ratio of the momentum fluxes. The density of the fuel stream is replaced by that of a stream that does not react and mixes to the same
  temperature and molar mass as the flame.
- `C = 5.4` is the only constant. It comes from twelve laboratory flames of oxygen or air in hydrogen, all gases, at 4 to 8 atm. The extremes are 4.6 and 6.5.

The entrainment does not change along the flame, so the oxidizer burns evenly between injector and tip. The chamber modes know this distribution as `uniform`.

## What measurements say

<!-- evidence:flame-lengths -->
| Flame | Measured | Computed | Band | Difference, % | Remark |
|---|---|---|---|---|---|
| BKN, LNG 1 | 102 mm | 858 | 731 … 1033 | +746 | shortened by a limit cycle |
| BKN, LNG 2 | 102 mm | 749 | 638 … 901 | +638 | shortened by a limit cycle |
| BKN, LNG 3 | 143 mm | 995 | 848 … 1198 | +598 | shortened by a limit cycle |
| BKN, LNG 4 | longer than 254 mm | 657 | – | – | longer than the window |
| BKN, H2 1, light of OH | 201 mm | 217 | 180 … 267 | +7.7 | – |
| BKN, H2 1, blue light | 223 mm | 217 | 180 … 267 | -2.9 | – |
| BKN, H2 2, light of OH | 195 mm | 307 | 255 … 378 | +57 | – |
| BKN, H2 2, blue light | 211 mm | 307 | 255 … 378 | +45 | – |
| BKN, H2 3, light of OH | 219 mm | 220 | 182 … 271 | +0.4 | – |
| BKN, H2 3, blue light | 238 mm | 220 | 182 … 271 | -7.6 | – |
| BKD, 1T, LP1 | 10800 Hz | 10781 | 10486 … 11027 | -0.2 | – |
| BKD, 1T, LP4 | 10260 Hz | 10071 | 9830 … 10272 | -1.8 | – |
<!-- /evidence -->

- **Hydrogen:** two of three flames within 8 %, the third half too long.
- **Natural gas:** not confirmed. Three flames that violent oscillations tear apart are seven to eight times shorter than computed. The one quiet flame is longer than the window of the test.
- **Chamber with 42 elements:** the first tangential mode lies within 2 % of the measurement with the computed flame, without a fit.

The lengths for natural gas and the third point were predicted before the results were read, the lengths with hydrogen were not ([report](../validation/coaxial_flame/REPORT.md)). How the flame answers a sound wave does not follow from this picture:
[study R-6](../research/r6_coaxial_response/REPORT.md) tried it, and measured phases refute it.

## Limits

- One element: no neighbours, no wall, no recess, no swirl.
- The outer stream must be the faster one and must be able to burn the whole inner one. The model refuses other elements, among them that of the combustor CVRC.
- Flames of the same laboratory at 1 atm, with a tenth of the Reynolds number, are 1.3 to 2.1 times shorter than computed. The model has no Reynolds number.
- Drops that leave the oxidizer at pressures below the critical one are not part of the picture.

## References

- **SCHUMAKER-2008-COAX**: S. A. Schumaker and J. F. Driscoll, *Mixing Lengths of Reacting and Nonreacting Coaxial Injectors in a Laboratory Rocket Combustor*. <https://deepblue.lib.umich.edu>
- **MARTIN-2022-BKN**: J. Martin, W. Armbruster, R. Stützer, D. Suslov, J. Hardi and M. Oschwald, *Flame dynamics of an injection element operated with LOX/H2 and LOX/CNG in a high-pressure rocket combustor with large optical access*. <https://elib.dlr.de/191591/1/MartinEUCASS2022-4688.pdf>
- **MARTIN-2025-BKN-FTF**: J. Martin, W. Armbruster, M. Börner, J. Hardi and M. Oschwald, *Flame response of a sub- and supercritical LOX/H2 and LOX/LNG rocket combustor with large optical access*. <https://elib.dlr.de/215204/1/Martin2025_JESA-BKN_FTF.pdf>
