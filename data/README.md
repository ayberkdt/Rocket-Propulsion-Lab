# Measurements from public reports, in one form

<!-- evidence:measurement-count -->29 tables with 3,215 rows<!-- /evidence --> about heat transfer, flames, choked flow, liquid fuels, wall life and oscillations in rocket chambers and nozzles. Each number was typed or read from a figure of a public report to
compare it with this library. They are collected here because a report of 1965 is hard to compute with, and nobody should have to type the same table twice.

**The numbers belong to the reports that measured them. Cite those**; every table names its source with the page.

<!-- evidence:measurement-tables -->
| Table | What was measured | Rows | Source | How the numbers got here | Error stated by the source |
|---|---|---|---|---|---|
| [`jpl_nozzle_tests`](jpl_nozzle_tests.csv) | Cooled nozzle with heated air: conditions of 44 tests | 44 | [BACK-MASSIER-GIER-1965](https://ntrs.nasa.gov/citations/19650010083) | typed from a printed table | no |
| [`jpl_nozzle_plugs`](jpl_nozzle_plugs.csv) | Cooled nozzle with heated air: places of the 22 calorimeter plugs | 22 | [BACK-MASSIER-GIER-1965](https://ntrs.nasa.gov/citations/19650010083) | typed from a printed table | no |
| [`jpl_nozzle_heat_transfer`](jpl_nozzle_heat_transfer.csv) | Cooled nozzle with heated air: heat flux, wall temperature and film coefficient at the plugs | 968 | [BACK-MASSIER-GIER-1965](https://ntrs.nasa.gov/citations/19650010083) | typed from a printed table | yes |
| [`jpl_nozzle_wall_pressure`](jpl_nozzle_wall_pressure.csv) | Cooled nozzle with heated air: pressure on the wall | 942 | [BACK-MASSIER-GIER-1965](https://ntrs.nasa.gov/citations/19650010083) | typed from a printed table | no |
| [`jpl_nozzle_inlet_layer`](jpl_nozzle_inlet_layer.csv) | Cooled nozzle with heated air: friction in front of the nozzle | 4 | [BACK-MASSIER-GIER-1965](https://ntrs.nasa.gov/citations/19650010083) | typed from a printed table | no |
| [`nasa_heat_sink_plugs`](nasa_heat_sink_plugs.csv) | Heat-sink chamber with oxygen and hydrogen: film coefficient at six plugs around the circumference, in the cylinder and at the throat | 60 | [NASA-TN-D-6396-SCHACHT-QUENTMEYER-1971](https://ntrs.nasa.gov/citations/19710021262) | typed from a printed table | no |
| [`nasa_heat_sink_axial`](nasa_heat_sink_axial.csv) | The same chamber: heat transfer along the wall, as the constant of a correlation | 12 | [NASA-TN-D-6396-SCHACHT-QUENTMEYER-1971](https://ntrs.nasa.gov/citations/19710021262) | read from a figure | no |
| [`nasa_plug_chamber_heat_flux`](nasa_plug_chamber_heat_flux.csv) | Water-cooled chamber with oxygen and hydrogen and a centre body: heat flux at 22 stations | 44 | [NASA-TP-3380-QUENTMEYER-RONCACE-1993](https://ntrs.nasa.gov/citations/19940008097) | read from a figure | no |
| [`nasa_plug_chamber_wall_temperature`](nasa_plug_chamber_wall_temperature.csv) | The same chamber: temperature of the hot wall | 22 | [NASA-TP-3380-QUENTMEYER-RONCACE-1993](https://ntrs.nasa.gov/citations/19940008097) | read from a figure | no |
| [`nasa_dump_cooled_engine`](nasa_dump_cooled_engine.csv) | Engine with liquid oxygen and hydrogen, cooled by hydrogen that is then thrown away: state of the coolant in three firings | 6 | [NASA-TN-D-3532-PAVLI-1966](https://ntrs.nasa.gov/citations/19660022898) | typed from a printed table | no |
| [`ethanol_burnout`](ethanol_burnout.csv) | Flow boiling of ethanol in electrically heated tubes: heat flux at burnout | 38 | [NASA-TM-1998-206612-MEYER](https://ntrs.nasa.gov/citations/19980017166) | typed from a printed table | no |
| [`laboratory_coaxial_flames`](laboratory_coaxial_flames.csv) | Jets of oxygen, air or another gas inside a faster annular stream, with and without a flame: distance at which they are mixed | 42 | [SCHUMAKER-2008-COAX](https://deepblue.lib.umich.edu) | read from a figure | no |
| [`bkn_flame_lengths`](bkn_flame_lengths.csv) | Combustor with one coaxial element behind a window: length of the flame | 10 | [MARTIN-2022-BKN](https://elib.dlr.de/191591/1/MartinEUCASS2022-4688.pdf) | read from a figure | no |
| [`bkn_flame_response`](bkn_flame_response.csv) | The same combustor: blue light of the flame against the pressure at the first longitudinal mode | 6 | [MARTIN-2025-BKN-FTF](https://elib.dlr.de/215204/1/Martin2025_JESA-BKN_FTF.pdf) | read from a figure, the time lag typed from a printed table | partly |
| [`bkd_modes`](bkd_modes.csv) | Combustor with 42 coaxial elements: first tangential mode | 8 | [URBANO-2016-BKD](https://cerfacs.fr/wp-content/uploads/2017/01/CFD_Urbano_15677.pdf), [ARMBRUSTER-2021-BKD](https://core.ac.uk/download/355872142.pdf), [MARTIN-2021-BKD-LNG](https://elib.dlr.de/145843/1/1.b38289.pdf), [CHEMNITZ-2017-BKD](https://www.epc.ed.tum.de/fileadmin/w00cgc/aer/Forschung/SFB_SS2017/05_Chemnitz.pdf) | typed from tables and text | no |
| [`bkd_frequency_ratios`](bkd_frequency_ratios.csv) | The same combustor: ratios of the frequencies of the tangential modes, mean of 92 load points | 3 | [GROENING-2013-BKD](https://www.eucass.eu/component/docindexer/?task=download&id=4282) | typed from a printed table | no |
| [`cvrc_longitudinal_mode`](cvrc_longitudinal_mode.csv) | Combustor with one element and an oxidizer post of variable length: first longitudinal mode in eight tests | 8 | [YU-2011-CVRC](https://www.eucass-proceedings.eu/articles/eucass/pdf/2012/01/eucass2p297.pdf) | typed from a printed table | no |
| [`cold_cylinder_with_tubes`](cold_cylinder_with_tubes.csv) | Cylinder of cold air with a ring of 42 quarter-wave tubes: frequencies and decay rates over the length of the tubes | 129 | [OSCHWALD-MARPERT-2011](https://www.eucass-proceedings.eu/articles/eucass/pdf/2012/01/eucass2p339.pdf) | read from a figure | no |
| [`supersonic_hydrogen_flame`](supersonic_hydrogen_flame.csv) | Supersonic flame of a hydrogen jet in hot, wet air: means and fluctuations of mixture fraction, temperature and five species across the jet at seven distances | 68 | [NASA-CR-189544-CHENG-1991](https://ntrs.nasa.gov/citations/19920006781) | typed from a printed table | partly |
| [`coaxial_injector_screech`](coaxial_injector_screech.csv) | Engine of 89 kN with oxygen and hydrogen from coaxial elements, hydrogen cooled until the chamber screeched: state at the transition | 197 | [NASA-TN-D-3373-WANHAINEN-1966](https://ntrs.nasa.gov/citations/19660011747), [NASA-TN-D-4733-WANHAINEN-1968](https://ntrs.nasa.gov/citations/19680021046), [NASA-TM-X-2982-HANNUM-1974](https://ntrs.nasa.gov/citations/19740009393), [NASA-TN-D-4851-SALMI-1968](https://ntrs.nasa.gov/citations/19680027043) | typed from a printed table | no |
| [`ct57_liner_impedance`](ct57_liner_impedance.csv) | Ceramic liner of narrow tubes without mean flow: impedance | 12 | [JONES-WATSON-PARROTT-2005](https://ntrs.nasa.gov/citations/20050214753) | typed from a printed table | no |
| [`cryogenic_choked_flow`](cryogenic_choked_flow.csv) | Subcooled and supercritical nitrogen, methane, hydrogen and oxygen in smooth venturis: critical mass flux and throat pressure | 289 | [NASA-TP-1484](https://ntrs.nasa.gov/citations/19790021297), [NASA-TN-D-8169](https://ntrs.nasa.gov/citations/19760011288) | typed from a printed table | yes |
| [`liquid_blend_densities`](liquid_blend_densities.csv) | Liquid blends of methane, ethane, propane and nitrogen at their boiling point: density and pressure | 101 | [NBS-MONOGRAPH-172](https://nvlpubs.nist.gov/nistpubs/Legacy/MONO/nbsmonograph172.pdf) | typed from a printed table | partly |
| [`cooled_cylinder_life`](cooled_cylinder_life.csv) | Cylinders with cooled walls of copper alloys, fired with oxygen and hydrogen until they failed: cycles and wall temperatures | 17 | [NASA-TM-X-73665](https://ntrs.nasa.gov/citations/19770024295) | cycles typed from a printed table, temperatures read from figures | no |
| [`rl10_engine`](rl10_engine.csv) | Engine RL10A-3-3A on a ground test stand: ten measured values at five operating points | 5 | [NASA-CR-190786-BINDER-1993](https://ntrs.nasa.gov/citations/19950017370), [NASA-TM-107318-BINDER](https://ntrs.nasa.gov/citations/19970010379) | typed from a printed table | no |
| [`rl10_wall_and_tubes`](rl10_wall_and_tubes.csv) | The same engine: radius of the wall and outside dimensions of the cooling tubes | 66 | [TOMSIK-1994-RECOP](https://ntrs.nasa.gov/citations/19950002773), [NASA-TM-107318-BINDER](https://ntrs.nasa.gov/citations/19970010379) | read from a figure | no |
| [`rl10_pumps_and_turbine`](rl10_pumps_and_turbine.csv) | The same engine: characteristics of pumps and turbine as its maker gave them to NASA | 84 | [NASA-TM-107318-BINDER](https://ntrs.nasa.gov/citations/19970010379) | points read from figures, polynomials typed from the text beside them | no |
| [`rl10_lines`](rl10_lines.csv) | The same engine: loss of total pressure in lines and injectors | 7 | [NASA-TM-107318-BINDER](https://ntrs.nasa.gov/citations/19970010379) | typed from a printed table | no |
| [`nitrous_oxide_critical_flow`](nitrous_oxide_critical_flow.csv) | Saturated nitrous oxide through one hole: critical flow | 1 | [AEROSPACE-2021-N2O](https://www.mdpi.com/2226-4310/8/11/317) | typed from tables and text | yes |
<!-- /evidence -->

## Form

- One table for each kind of measurement, as comma-separated text in UTF-8. The first line names the columns. An empty cell means that the source gives no value.
- Units are SI, and the name of a column ends with its unit.
- [`datapackage.json`](datapackage.json) describes every column in words, with its unit, and names the source of every table with the pages. It follows the form of a
  [Data Package](https://datapackage.org), so programs that know this form can read it. Added are:

| Entry | Meaning |
|---|---|
| `how`, `readingError` | typed or read from a figure, and the error of the reading |
| `measurementError` | what the source says about its own error |
| `remarks` | misprints, contradictions and what a value stands for |
| `fixed` | dimensions and conditions that hold for the whole table |
| `originals`, `usedBy` | the file with the numbers as printed, and the comparisons that use them |

```python
import csv
import json
from pathlib import Path

folder = Path("data")
package = json.loads((folder / "datapackage.json").read_text("utf-8"))
table = next(item for item in package["resources"] if item["name"] == "nasa-plug-chamber-heat-flux")
with open(folder / table["path"], encoding="utf-8", newline="") as file:
    rows = list(csv.DictReader(file))

hottest = max(rows, key=lambda row: float(row["heat_flux_w_m2"]))
print(f"{len(rows)} rows, largest heat flux {float(hottest['heat_flux_w_m2']) / 1e6:.1f} MW/m2 at x = {float(hottest['axial_distance_m']) * 1e3:.1f} mm")
print("error of the source:", table["measurementError"][0]["status"])
print("error of the reading:", table["readingError"])
```

```
44 rows, largest heat flux 53.6 MW/m2 at x = 1.6 mm
error of the source: not_stated
error of the reading: 0.1 MW/m2, 0.8 K and 0.02 cm for one pixel of the page image; a symbol of the figure is 25 pixels wide
```

## Before you use them

- **Most sources state no error of their measurements.** The descriptor says so and gives no number in its place. What it calls the error of the reading is only what was added here.
- **They were typed and read once.** Where a source prints a quantity twice or allows a balance, the numbers were tested with it; for the nozzle with heated air, for example, heat flux, film coefficient and temperatures have to fit
  together. Misprints that this brought to light are among the remarks. No second reader has checked the tables yet. If you find an error, please open an issue with the page.
- What the numbers mean for a model, and which of them a model misses, stands in the reports of the [comparisons](../validation/README.md).

## What is not here

Data that their authors publish as files, such as the heated water tube of KIT, stay with their authors. Tables of properties and results of calculations are no measurements.

## Changing something

The originals lie beside the comparisons, in the units of the reports. Correct a number there, then write the tables anew; a test fails while both differ:

```
python -m scripts.measurement_data
python -m scripts.measurement_data --check
```
