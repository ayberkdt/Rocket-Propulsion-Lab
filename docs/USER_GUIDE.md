# User guide

## Start and navigate

Run `rocket-propulsion` after an installation, or `scripts/run.ps1` in a checkout on Windows, then open
<http://127.0.0.1:8765>. The server is local;
no analysis input is sent to an external service. Each of the
<!-- evidence:forms -->78<!-- /evidence --> forms uses SI units and shows its unit beside the field
or result. The modules stand in the navigation on the left; a skip link leads past it with the keyboard.

## Recommended analysis chain

1. Use **Temperature-dependent gas properties** to inspect temperature-dependent species or frozen
   mixture properties.
2. Use **Combustion equilibrium and O/F sweep** for a local experimental O/F sweep. Configure
   `RPLAB_CEA_EXECUTABLE` when an independently installed NASA CEA executable is
   available; the repository intentionally does not distribute it.
3. Size the ideal nozzle, then inspect **Off-design and altitude** over ambient
   pressure or altitude. Treat the Summerfield and Schmucker results as
   empirical warnings, not a viscous separation solution; the Schmucker point
   uses the one-dimensional wall pressure and is not assessed beyond M = 5.
4. Compare conical, preliminary, Rao, and MOC geometry. MOC results include
   boundary residuals and mesh-refinement evidence. Export geometry only after
   reviewing the stated model fidelity.
5. Apply the loss budget and Bartz thermal model. Gas/coolant properties are
   explicit; missing thermal data stops the calculation.
6. Optimize staging, close a preliminary cycle balance, and run seeded
   uncertainty. Save the cases as `.rplab.json` or a printable HTML report.

## Workspaces

The current schema is version 3. Opening a document of version 1 or 2 migrates it in
memory; saving writes version 3. A workspace stores inputs, scalar results,
warnings, and the [record](RESULT_RECORDS.md) of each result: model, revision, source files and data sets. It does not
embed large thermochemical tables. A save/open round trip is deterministic.

## Temperature-dependent gas states and equilibrium

Use `POST /api/v1/frozen-gas-state` with a `composition` map, a `basis`
of `mole` or `mass`, and one of the following input pairs.

| `input_pair` | Required fields |
|---|---|
| TP | `temperature_k`, `pressure_pa` |
| TD | `temperature_k`, `density_kg_m3` |
| PH | `pressure_pa`, `enthalpy_j_kg` |
| PS | `pressure_pa`, `entropy_j_kg_k` |
| DU | `density_kg_m3`, `internal_energy_j_kg` |
| DS | `density_kg_m3`, `entropy_j_kg_k` |
| HS | `enthalpy_j_kg`, `entropy_j_kg_k` |

Use `POST /api/v1/frozen-gas-process` with the same composition fields,
`inlet_temperature_k`, `inlet_pressure_pa`, `outlet_pressure_pa`, and
optional `efficiency` for a frozen, adiabatic pressure change. The existing
`/api/v1/stagnation`, `/api/v1/thermo-process`, and `/api/v1/polytropic`
routes apply temperature-dependent heat capacities when supplied a composition.

The local provider at `POST /api/v1/equilibrium` accepts TP, TV, HP, UV, SP
and SV with `reactants` in moles. SP and SV accept `target_entropy_j_k` for
the total batch and either `pressure_pa` or the total `volume_m3`.
The fields `optimality` and `residuals` report chemical stationarity and
state closure. `thermal_response` gives heat capacities, sound speed and
other derivatives for composition free to equilibrate. The local top-level
heat capacities and gamma are for frozen composition.

## NASA CEA equilibrium

Use `provider: "cea"` with `POST /api/v1/equilibrium` for TP, TV, HP and UV
gas-phase equilibrium. TV accepts `reactants` in moles, `temperature_k` in
kelvin and `volume_m3` as the total reactant-batch volume in cubic metres.
`POST /api/v1/chemistry-capabilities` with an empty JSON object reports the
provider's supported calculations and installation availability.

Set these environment variables before launching the server or running its tests.

| Variable | Value |
|---|---|
| `RPLAB_CEA_EXECUTABLE` | Path to an installed NASA CEA CLI executable |
| `RPLAB_CEA_INVOCATION` | `stdin-prefix` by default for legacy CEA, or `input-argument` for the NASA CEA 3.3.4 CLI |
| `RPLAB_CEA_LIBRARY_DIRECTORY` | Optional directory with `thermo.lib` and, when available, `trans.lib`. The executable directory is checked by default |
| `RPLAB_CEA_VERSION` | Optional installation version label included in results |
| `RPLAB_CEA_TIMEOUT_SECONDS` | Positive timeout in seconds, default 60 |
| `RPLAB_CEA_CACHE` | Optional directory for raw output and replayable parsed results |

The adapter prefers the numeric plot. If the CLI produces only a complete
single-state SI report, it reads the rounded values and attaches a warning.
For reproducible cached results, keep the data libraries next to the executable
or set their explicit directory so the cache can fingerprint them.
For UV, omit `target_internal_energy_j` to derive it from the bundled
reactant polynomials at `reactant_temperature_k`. Supply a target explicitly
when the input is outside that reference range and the CLI requires `u/r`.

### Case-defined species and reactant states

`reactants` accepts a list of records with `species`, `moles`, and an optional
`temperature_k`. Separate records for the same species model independently
conditioned inlet streams. A record with `enthalpy_molar_j_mol` supplies the
enthalpy at its inlet temperature on the same reference basis as CEA. For ideal
gas UV cases the adapter computes the corresponding molar internal energy
`u = h - Rᵤ T`. The total-batch energy target, when provided, takes precedence.
When the inlet record count exceeds the selected product count, the adapter
provides CEA with an equivalent batch that preserves the element totals and
the assigned energy.

`species_definitions` maps each name outside the bundled catalog to an
elemental `formula` and a `molecular_mass_kg_mol`. Use `inline_formula: true`
to send a custom reactant's formula to CEA. Inline HP and UV reactants require
molar enthalpy. To select a nonbundled product, include its exact library name
in `candidate_species` and provide its definition. CEA reads that product's
thermochemistry from the configured `thermo.lib`. A UV case whose library
reactant lacks a bundled enthalpy reference can use a supplied molar enthalpy
or total internal energy. [NASA CEA input](https://ntrs.nasa.gov/citations/19960044559)

This HP request supplies a nitrogen-equivalent inlet label and its energy
directly in the case.

```json
{
  "provider": "cea",
  "problem_type": "HP",
  "pressure_pa": 200000,
  "reactants": [
    {"species": "BatchN2", "moles": 1, "temperature_k": 750,
     "inline_formula": true, "enthalpy_molar_j_mol": 13500}
  ],
  "species_definitions": {
    "BatchN2": {"formula": {"N": 2}, "molecular_mass_kg_mol": 0.0280134}
  },
  "candidate_species": ["N2"]
}
```

## Temperature-dependent nozzle flow

Use `POST /api/v1/nozzle-flow` or Python's `solve_thermally_perfect_nozzle` with
a frozen ideal-gas mixture. Send `composition` as mole or mass fractions and
set `basis` to `mole` or `mass`. Provide `stagnation_temperature_k`,
`stagnation_pressure_pa`, `back_pressure_pa`, and `stations` with `x_m` and
`area_m2`. The area must converge to one interior throat and then diverge.
The station records returned by `POST /api/v1/nozzle-contour` can be used
directly in a flow request.

The result includes Mach number, static temperature, density, pressure,
velocity and heat capacity at each station. An internal normal shock produces
two states at the same axial position. Back-pressure limits outside the common
species temperature domain appear as `null`. Any requested state outside
that domain raises `nozzle_temperature_domain`.

The flow is steady, adiabatic and inviscid with a fixed composition. The
cross-sectional area changes along the axis, with linear interpolation in
area used to locate the shock between supplied stations. [NASA TP-3447](https://ntrs.nasa.gov/citations/19950005582)

## Heat flux, cooled walls and losses

**Nozzle → Regenerative cooling** holds three questions about one chamber.

1. **Boundary layer:** how much heat goes into a wall of known temperature, and how much specific impulse does the layer cost?
   The loss goes on to the loss budget with **Carry on with**.
2. **Chamber and channels:** how hot does the wall become with given channels? *Heat flux of the gas* is Bartz's formula or the
   boundary layer solved on this wall.
3. **Channel design:** which channels lose the least pressure and still hold when the true heat flux is higher than the calculated one?

No heat flux of the gas is known better than within some tens of per cent. Look at the wall with *True / calculated heat flux* at 1.2 (Bartz) or 1.35 (layer) before you
trust a margin. [Where these numbers come from](REGENERATIVE_COOLING.md#heat-flux-of-the-gas-formula-layer-and-their-error) ·
[Boundary layer](NOZZLE_BOUNDARY_LAYER.md) · [Channel design](OPTIMISATION.md#cooling-channels)

## Injector elements and chamber acoustics

**Combustion → Thrust chamber** is the start of a chain. Enter thrust, chamber
pressure, propellant and the element count. The results panel offers **Carry on
with**: the flows, pressures, propellant states and dimensions go to the hole
sizing, the elements and the chamber acoustics. A field that was filled this way
carries the mark ↳ and names its source. It follows the source when you change the
thrust, and stays as it is once you edit it. **Unlink** cuts the connection.

**Combustion → Injector elements** answers whether an element does what it was
sized for. Check the regime of a plain orifice at the lowest chamber pressure of
the engine, not only at the design point: a hole that is attached at full
pressure can cavitate or flip during start. For a propellant near saturation use
the flashing pane, and read the critical flow instead of `Cd A sqrt(2 rho dp)`.
**Coaxial flame** estimates how long the flame of a coaxial element is. For hydrogen it is right within 8 % in two of
three measured flames; for natural gas the measurements do not confirm it. [Comparison](COAXIAL_FLAME.md#what-measurements-say)

**Combustion → Chamber acoustics** answers whether the chamber will oscillate.

1. Leave **Gas** at *Layered* when the fuel enters as a gas or boils in the
   chamber. The cold fuel near the injector lowers the transverse modes: with
   uniform hot gas, 1T of the DLR chamber BKD comes out 13 to 16 % too high with
   hydrogen and 84 to 87 % too high with natural gas.
2. Solve the modes with **Burning-rate response** at *None: pure damping*. The result is
   the damping of the chamber, and the bar chart shows where it comes from.
3. Read the smallest interaction index that sustains 1T. A larger value is a
   larger margin. Vary the length of the flame; it is the least known input. The pane for the
   coaxial flame hands its estimate over with **Carry on with**.
4. Choose a response. Injection through liquid passages or gas posts needs your
   element and a lag, an evaporating spray the lifetime of its drops. The table takes
   gain and phase of a flame from CFD or a rig. A resonance of the injector near a
   chamber mode is the case to avoid.
5. Add absorbers and look at all modes again. They help near their tuning
   frequency and can make another mode worse.

With a measured frequency, change the flame length until 1T agrees. This predicts 1T of other load points, not the
damping: the measured values contradict each other. See the
[comparison with firings](ACOUSTIC_STABILITY.md#combustors-that-were-fired).

**Pogo**, in the same place, asks about the whole vehicle: does the structure, shaken by the thrust, shake the propellant lines so that the
thrust grows? It needs the mass, frequency and damping of a structural mode and the lines and pumps of both propellants. It shows the damping that the structure must have and what an
accumulator at a pump inlet does. [Pogo](POGO.md)

A mode that decays is a statement about small oscillations with the stated
response. It is not proof that an engine is stable: the lag is not known in
advance, and strong disturbances can trigger oscillations that linear theory
does not see. **Triggering** shows them: with a table of what the growth rate gains at an amplitude it finds
the push that starts an oscillation and the damping that would rule it out. [Acoustic stability](ACOUSTIC_STABILITY.md) ·
[Strong oscillations](NONLINEAR_OSCILLATIONS.md) · [Injector elements](INJECTOR_ELEMENTS.md)

## A whole engine and how far to trust it

**System analysis → Expander engine** closes the balance of an engine whose turbine is driven by the hydrogen that cooled the chamber.
Enter the heat and the pressure loss of the cooling jacket and the characteristics of pumps and turbine. Read first
whether fuel is left for the bypass: an engine that needs all of its hydrogen in the turbine cannot be controlled. The heat of the jacket is the
least certain input, so the chart shows the bypass over it. [Comparison with a fired engine](ENGINE_BALANCE.md)

**System analysis → Model error** answers how far a calculated value can lie from the next measurement. It needs values from at least three experiments. Ten readings of
one test stand are one piece of evidence, not ten. [Method](MODEL_ERRORS.md)

Four panes give inputs that such an engine depends on:

| Pane | Question | Trust it |
|---|---|---|
| **Real fluids → Choked flow** | How much propellant passes a cavitating venturi or a short orifice? | Within 10 % for most measured flows; the pane shows the range |
| **Real fluids → Blend** | How dense is a natural gas with ethane, propane and nitrogen, and when does it boil? | Densities within 0.3 % of measurements |
| **Regenerative cooling → Wall life** | How many firings does the wall of a cooling channel survive? | For comparing two designs. Absolute numbers missed a factor of three for 9 of 16 cylinders |
| **Products and efficiency → Fluctuating flame** | How much temperature does uneven mixing cost, and when does the flame go out? | For hydrogen only; missed its limit in the one flame compared |

## Fidelity labels

- **Perfect gas / frozen:** constant composition and, where stated, constant
  `gamma`.
- **Local Gibbs experimental:** element-balanced ideal-gas equilibrium with a
  limited species database. It is not a replacement for CEA validation.
- **Empirical screen / preliminary:** a correlation or lumped efficiency with a
  declared application band.
- **Experimental cooling:** bulk single-phase energy balance without wall
  conduction, boiling, cavitation, or turbomachinery maps.

The tool is for education and preliminary design, not flight certification,
hazardous-material procedures, manufacturing release, or human-rated decisions.

