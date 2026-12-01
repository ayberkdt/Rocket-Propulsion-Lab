# KIT transient pressure verification

The comparison evaluates the transient solver on 17 isothermal figure points and 17 uniform heated workbook runs at Reynolds numbers above 30,000. It also compares isothermal pressure with a separate steady solve using each matching Darcy law. The steady solver updates properties with local pressure, and the transient solver uses its fixed inlet isobar.

Each heated run starts cold and receives constant heat for 60 s. The inferred heat input conditions the outlet temperature using measured inlet and outlet temperatures and flow. The pressure data do not enter the energy balance. The archive already applies a steady pressure reduction. Nickel-only reduction is reported because the raw pressure and installed stainless adapter geometries are unavailable.

| Darcy law | Isothermal Darcy MAPE | Maximum steady/transient difference | Heated physical bias | Nickel-only reduced bias | Reduced within measurement band |
| --- | ---: | ---: | ---: | ---: | ---: |
| filonenko | 2.60% | 0.004 Pa | +138.0 Pa | +134.7 Pa | 0/17 |
| blasius | 3.27% | 0.005 Pa | +197.4 Pa | +224.2 Pa | 0/17 |
| colebrook smooth | 3.35% | 0.003 Pa | +123.7 Pa | +112.9 Pa | 0/17 |
| colebrook 1p5 um | 3.43% | 0.002 Pa | +166.3 Pa | +176.4 Pa | 0/17 |

The maximum outlet mismatch is 0.0015 K. During the final 30 s, heated pressure changes by at most 1.62e-08 Pa. Changing the Darcy law changes the outlet by at most 0 K. The maximum energy residual is 1.43e-07 J. These checks exercise the transient implementation at measured steady water endpoints. Synchronized transient measurements remain necessary for testing pressure and sensor dynamics on the installed rig.

[Isothermal and reduction method in the thesis](https://publikationen.bibliothek.kit.edu/1000171445/153051136) · [Heated water workbook](https://doi.org/10.35097/1421)
