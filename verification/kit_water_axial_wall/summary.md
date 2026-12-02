# KIT nickel outer diameter profile

The drawing specifies 50 mm end stubs with 20 mm outer diameter and 21.3 mm shoulders before and after the 19.6 mm instrumented seat. The seat starts at 0.640 m and ends at 2.153 m, 3 mm beyond effective heating. The computed cylindrical envelope omits end chamfers and individual thermocouple grooves. The 17.1 mm fluid bore is constant.

Direct integration of the drawn annular volumes gives 794.60 J/K of nickel heat capacity. The mesh gives 794.60 J/K compared with 652.31 J/K for the uniform model. The eight simulations close the energy balance to 2.02e-07 J.

The inlet trial steps water temperature by 5 K at 2 s with zero heater power. The electrical trial drives three upper sectors at 800 W each from 2 to 10 s with inlet temperature held fixed. Both use 0.12 kg/s water, zero exterior losses and limited remap. The mesh changes jointly from 24 nominal axial cells, 4 radial cells and 0.125 s to 64 axial cells, 8 radial cells and 0.0625 s.

| Trial | Mesh | Largest outlet change | Largest PM1 change | Largest PM9 change | Largest nickel energy change |
| --- | --- | ---: | ---: | ---: | ---: |
| inlet step | base | 0.139 K | 0.124 K | 0.115 K | 641.3 J |
| inlet step | refined | 0.140 K | 0.128 K | 0.118 K | 643.5 J |
| electrical pulse | base | 0.002 K | 0.000 K | 0.001 K | 2.5 J |
| electrical pulse | refined | 0.001 K | 0.000 K | 0.001 K | 2.5 J |

The drawn-profile inlet step changes by up to 0.426 K at the outlet and 0.035 K at PM1 under joint refinement.

The drawn-profile electrical pulse changes by up to 0.002 K at the outlet and 0.006 K at PM1 under joint refinement.

Both inputs are prescribed sensitivity cases. Validation of the installed thermal response requires synchronized measurements.

[KIT drawing, Fig. E.2](https://publikationen.bibliothek.kit.edu/1000171445/153051136#page=247) · [Run histories](evidence.json)
