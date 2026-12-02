# KIT Superbee water remap verification

Both variants integrate a bounded linear enthalpy reconstruction over displaced water mass. The Superbee variant selects a steeper slope on monotone data and caps it against neighboring averages in each nonuniform cell. The advection stages, wall solver and energy budget are shared.

The passive plug-flow tests advect a step, a linear ramp and a smooth half-cosine rise. Each input has a 5 K excursion. The ramps take 1 s. The exact curves use the geometric water-inventory delay. The table scores the nickel outlet's last-cell observation against that reference.

| Input | Nominal cells | Centered RMSE | Superbee RMSE | Centered 10–90% width | Superbee 10–90% width |
| --- | ---: | ---: | ---: | ---: | ---: |
| step | 24 | 0.366 K | 0.324 K | 0.613 s | 0.466 s |
| step | 64 | 0.240 K | 0.203 K | 0.283 s | 0.203 s |
| ramp | 24 | 0.065 K | 0.052 K | 0.869 s | 0.795 s |
| ramp | 64 | 0.026 K | 0.023 K | 0.793 s | 0.795 s |
| smooth | 24 | 0.078 K | 0.053 K | 0.717 s | 0.615 s |
| smooth | 64 | 0.026 K | 0.032 K | 0.603 s | 0.582 s |

The coupled KIT 5 K inlet step compares 24 × 4 cells at 0.125 s and 64 × 8 cells at 0.0625 s. Heaters are off. The table compares the largest outlet difference over identical output times.

| Mesh and time step sensitivity | Centered | Superbee |
| --- | ---: | ---: |
| cell average | 0.426 K | 0.313 K |
| advected face | 0.516 K | 0.592 K |

The coupled runs close the energy balance to 1.66e-07 J.

The independent Liège runs use all 2,471 archived water outlet samples, 64 axial cells and a 2 s maximum step. Both variants share the same boundary data and wall model.

| Experiment | Centered cell RMSE | Superbee cell RMSE | Centered advected face RMSE | Superbee advected face RMSE |
| --- | ---: | ---: | ---: | ---: |
| A | 0.337 K | 0.343 K | 0.458 K | 0.464 K |
| B | 0.587 K | 0.587 K | 0.529 K | 0.529 K |
| C | 0.567 K | 0.567 K | 0.441 K | 0.441 K |
| D | 0.107 K | 0.107 K | 0.110 K | 0.110 K |

Both workloads run in the same process with one warm-up per variant and three timed calls in alternating order. The timings include API argument parsing and response construction.

| Workload | Centered median | Superbee median |
| --- | ---: | ---: |
| Direct heating | 0.985 s | 0.889 s |
| Instrumented electrical replay | 3.246 s | 3.384 s |

Superbee is available for sharp driven changes. The independent measurements show small, mixed differences, and either limiter can remain sensitive to the outlet observation and mesh.

[Sweby, high-resolution limiters](https://doi.org/10.1137/0721062) · [Measured steel-pipe experiments](https://orbi.uliege.be/handle/2268/222961) · [Recorded metrics](evidence.json)
