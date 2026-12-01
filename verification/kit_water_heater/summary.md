# KIT electrical heater verification

The machined aluminum body estimate uses the bored 60-degree sector in Fig. E.7, subtracts six longitudinal grooves, and applies the alloy manufacturer's density and heat capacity. The estimated capacity is 3276.6 J/K per sector across the two axial pieces. The total is 30.1 times the modelled nickel capacity.

All runs use the same commands, water inlet and flow. Upper-half heating starts at 2 s and stops at 32 s. The fluid film is angularly uniform in this comparison. Contact scenarios use published TEL-Z-SI sheet resistance values from different thicknesses and loads. They are sensitivity inputs because the installed contact was not measured in the KIT archive.

| Run | Water outlet at 30 s | Upper PM9 at 30 s | Nickel contact power at 30 s | Contact power 8 s after shutoff |
| --- | ---: | ---: | ---: | ---: |
| direct | 296.251 K | 318.071 K | 2636.4 W | 0.0 W |
| low contact resistance | 291.980 K | 297.405 K | 566.6 W | 509.7 W |
| reference contact | 291.943 K | 297.144 K | 545.7 W | 494.4 W |
| high contact resistance | 291.856 K | 296.535 K | 496.7 W | 457.4 W |
| fine time step | 291.943 K | 297.147 K | 545.9 W | 494.6 W |

Halving the timestep in the reference-contact case changed the predicted upper PM9 junction by at most 0.0038 K at the sampled seconds. The maximum total energy residual among the runs was 9.88e-08 J at the integration steps.

## Directional buoyancy during an electrical pulse

The inlet temperature and flow use bottom-heated archive row 54. Turning on the three lower electrical channels at time zero and switching them off at 280 s defines a synthetic history. The model calculates contact heat from the aluminum temperatures. The screen uses the uniform-film reference and the actual coupled solver recalculates the physical contact powers.

| Run | First sampled supercritical PM9 time | Last sampled supercritical time | Lower junction at 270 s | Nickel contact power at 300 s | Maximum energy residual |
| --- | ---: | ---: | ---: | ---: | ---: |
| uniform film | — | — | 351.387 K | 2210.8 W | 1.64e-07 J |
| directional | 115 s | 335 s | 346.345 K | 2211.8 W | 1.43e-07 J |
| directional remap | 115 s | 335 s | 346.695 K | 2196.1 W | 1.46e-07 J |
| directional refined | 115 s | 335 s | 346.374 K | 2213.2 W | 2.59e-07 J |

The reported start and end times are sampled model results. The electrical heating and cooling phases need synchronized measurements from the installed assembly.

## Unequal sector contact at equal electrical power

Each upper sector receives 850 W. Contact resistance varies between the 0–60° and 120–180° sectors in the synthetic cases, using datasheet values at different sheet thicknesses and compression pressures. The reported differences are first sector minus third sector and 30° minus 150° at PM9. [TEL-Z-SI datasheet](https://www.hala-tec.com/wp-content/uploads/E_HALA_TEL-Z-SI.pdf)

| Contact case | Time | Contact power difference | Aluminum temperature difference | PM9 junction difference | Largest separator outlet flow | Stored PEEK energy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| shared no loss | 30 s | 0.000 W | 0.000 K | 0.0000 K | 0.00 W | 0.0 J |
| shared no loss | 750 s | 0.000 W | 0.000 K | 0.0000 K | 0.00 W | 0.0 J |
| individual no loss | 30 s | 110.070 W | -0.718 K | 0.8856 K | 0.00 W | 0.0 J |
| individual no loss | 750 s | 0.033 W | -4.865 K | 0.0004 K | 0.00 W | 0.0 J |
| individual with loss | 30 s | 109.738 W | -0.714 K | 0.8828 K | 0.00 W | 0.0 J |
| individual with loss | 750 s | 4.741 W | -4.714 K | 0.0410 K | 0.00 W | 0.0 J |
| individual with separator conduction | 30 s | 108.458 W | -0.661 K | 0.8655 K | 40.75 W | 0.0 J |
| individual with separator conduction | 750 s | 58.561 W | -3.882 K | 0.4256 K | 86.29 W | 0.0 J |
| individual with separator storage | 30 s | 105.573 W | -0.610 K | 0.8427 K | 48.53 W | 4918.3 J |
| individual with separator storage | 750 s | 58.576 W | -3.882 K | 0.4258 K | 86.28 W | 20244.3 J |

With zero ambient heat loss, the aluminum energy balance approaches equality between electrical input and net heat delivered by each isolated sector as storage stops changing. The contact resistance can still maintain a temperature difference in the aluminum. With a trial 1 W/K loss per sector, unequal temperatures produce unequal ambient losses and a small remaining difference in contact power.

The full aluminum side face and 2 mm PEEK thickness give 7.66 W/K per neighbor interface using a representative unfilled-grade conductivity of 0.29 W/(m·K). This trial uses perfect contact across the entire face. Intersector conduction can redistribute electrical input even when the exterior is adiabatic. The installed grade, overlap and joint conductances require measurements. [PEEK material data](https://www.victrex.com/en/downloads/datasheets/victrex-peek-450g)

The same reference geometry has 302.3 J/K of storage per interface with a density of 1,300 kg/m³ and specific heat of 2,200 J/(kg·K). This scenario uses eight finite volumes through the plate thickness and includes separator storage in the total energy balance. Separate input and outlet flow vectors are available in the evidence. [PEEK heat capacity source](https://www.victrex.com/-/media/downloads/literature/en/victrex-aerospace-brochure_final2014_lowres.pdf?rev=097772fede27417bbadbe6a9003686ce#page=8)

[Run histories](evidence.json) · [Power and outlet plot](power-and-outlet.png) · [Drawing and apparatus](https://publikationen.bibliothek.kit.edu/1000171445/153051136) · [Aluminum properties](https://www.hydro.com/globalassets/08-about-hydro/hydro-worldwide/austria/nenzing/alloy-data-sheets/hydro-en-aw-6082.pdf) · [Contact material data](https://www.hala-tec.com/wp-content/uploads/E_HALA_TEL-Z-SI.pdf)
