# Insulation storage in the Liège pipe experiment

The Liège pipe uses a 13 mm insulation layer with 0.04 W/(m·K) conductivity. The baseline uses the cylindrical insulation resistance. The dynamic calculations add radial finite volumes and keep the measured inlet history, flow, steel geometry and the existing 5 W/(m²·K) outer air coefficient. The water and steel solve shares its heat flux with the insulation at every implicit step.

The representative polyethylene foam uses 25 kg/m³ and 2269 J/(kg·K), which give 169.8 J/(m·K) of insulation storage and a diffusion scale of 240 s across the layer. The capacity comes from a separate foam sample and the installed Liège insulation's capacity is unavailable. The initial insulation temperatures follow steady radial conduction from the initial steel field.

| Run | Radial insulation cells | Water outlet RMSE | Half-rise timing error | Largest water outlet change |
| --- | ---: | ---: | ---: | ---: |
| A | 0 | 0.501 K | +4.17 s | 0.000 K |
| A | 2 | 0.561 K | +4.59 s | 0.280 K |
| A | 4 | 0.571 K | +4.70 s | 0.304 K |
| A | 8 | 0.574 K | +4.73 s | 0.309 K |
| B | 0 | 0.531 K | -3.16 s | 0.000 K |
| B | 4 | 0.510 K | -3.06 s | 0.083 K |
| C | 0 | 0.485 K | -1.21 s | 0.000 K |
| C | 2 | 0.457 K | -1.08 s | 0.163 K |
| C | 4 | 0.452 K | -1.03 s | 0.184 K |
| C | 8 | 0.450 K | -1.02 s | 0.188 K |
| D | 0 | 0.114 K | +40.62 s | 0.000 K |
| D | 4 | 0.120 K | +43.45 s | 0.017 K |

The largest discrete energy residual is 0.000241 J. The balance includes water, steel, insulation storage and heat delivered to the surrounding air. The changes describe an independently specified sensitivity. KIT's installed insulation needs its own material and geometry measurements.

[Liège apparatus](https://publications.rwth-aachen.de/record/716090) · [Foam density data](https://www.armacell.com/en-US/product/technical-specs/tubolit-tubes) · [Independent foam heat-capacity data](https://materials.fsri.org/materialdetail/polyethylene-pe-foam-pipe-insulation) · [Metrics](evidence.json)
