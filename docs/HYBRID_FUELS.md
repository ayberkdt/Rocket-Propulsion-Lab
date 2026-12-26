# Paraffin and HTPB

Two solid fuels are bundled as reactants, for hybrid motors and as the binder
of composite propellants. `rocket_propulsion.thermochemistry.condensed_equilibrium`
computes the chamber, the nozzle and the soot at a mixture ratio that you state.

| Key | Composition | Enthalpy at 298.15 K | Source |
| --- | --- | ---: | --- |
| `Paraffin` | C73H124 | -1857 kJ/kg | NASA CEA, `thermo.inp` [NASA-CEA-THERMO]; the record itself says that composition and values are assumed |
| `HTPB` | C213.8H323.0O4.6N2.3, R-45M cured with IPDI | 114 kJ/kg | [THOMAS-PETERSEN-2021], of which only the abstract was read |

**HTPB is a family of polymers, not a substance.** The same abstract gives -593
to 821 kJ/kg as the range of the literature. `published_enthalpies_j_mol` of the
reactant carries this range, and `reactant_enthalpies_j_mol` puts another
enthalpy in place of the bundled one, for the range or for a batch of your own:

```python
from rocket_propulsion.thermochemistry import get_reactant
from rocket_propulsion.thermochemistry.condensed_equilibrium import solve_condensed_rocket_performance

oxygen, htpb = get_reactant("O2(L)"), get_reactant("HTPB")
for ratio in (0.8, 1.6, 2.4, 3.2):
    moles = {"HTPB": 1.0, "O2(L)": ratio * htpb.molecular_mass_kg_mol / oxygen.molecular_mass_kg_mol}
    low, middle, high = (solve_condensed_rocket_performance(
        reactants=moles, chamber_pressure_pa=4.0e6, area_ratios=(40.0,), reactant_enthalpies_j_mol={"HTPB": enthalpy})
        for enthalpy in (htpb.published_enthalpies_j_mol[0], htpb.enthalpy_j_mol, htpb.published_enthalpies_j_mol[1]))
    impulses = [case.performance.exits[0].vacuum_specific_impulse_s for case in (low, middle, high)]
    print(f"O/F {ratio}: {middle.performance.chamber.temperature_k:.0f} K, soot {middle.stations[0].condensed_mass_fraction:.1%}, "
          f"{impulses[1]:.0f} s ({impulses[0]:.0f} to {impulses[2]:.0f} s)")
```

```
O/F 0.8: 1788 K, soot 12.8%, 275 s (266 to 283 s)
O/F 1.6: 3220 K, soot 0.0%, 332 s (325 to 338 s)
O/F 2.4: 3684 K, soot 0.0%, 356 s (353 to 359 s)
O/F 3.2: 3658 K, soot 0.0%, 344 s (342 to 346 s)
```

The range costs about 1 % of the specific impulse near the best mixture and 3 %
where the fuel is in excess. Anyone who compares HTPB with paraffin has to keep
this in mind.

**Check.** The rocket problem of both fuels with liquid oxygen, on the sooting side
and near the best mixture, and of a composite propellant with HTPB agree with
NASA CEA 3.3.4 within 0.003 % (`tests/reference_data/cea_solid_fuel_points.json`).
CEA does not hold HTPB; it was given the record above as a reactant of its own, so
the check covers the calculation and not the data of HTPB.

**Not modelled.** How fast the fuel burns back is not computed. The port of a hybrid
motor widens during the burn and its mixture ratio shifts, so a stated ratio is one
moment of a burn. Nitrous oxide is bundled as a gas; as an oxidizer stored liquid it
brings more enthalpy into this calculation than it has in the tank.

## References

- **THOMAS-PETERSEN-2021**: J. C. Thomas and E. L. Petersen, *HTPB Heat of Formation: Literature Survey, Group Additive Estimations, and Theoretical Performance Effects*. <https://doi.org/10.2514/6.2021-1971>
- **NASA-CEA-THERMO**: NASA Glenn Research Center, CEA thermodynamic database `data/thermo.inp`. <https://github.com/nasa/cea/blob/2f79a647e85737742fb08a127da00d1ea1d069da/data/thermo.inp>
