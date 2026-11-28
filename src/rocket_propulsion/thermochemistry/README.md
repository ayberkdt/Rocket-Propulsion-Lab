# Thermochemistry

Temperature-dependent ideal-gas properties based on the seven-term heat-capacity
representation documented in NASA/TP-2002-211556.

- `nasa_polynomials.py` implements the published `cp/R`, `h/RT`, and `s/R`
  equations.
- `species.py` loads source-labelled species data and prevents silent
  extrapolation. Enthalpy and entropy integration constants are aligned
  across the bundled fit intervals with the first interval as the reference.
- `mixtures.py` converts mass/mole fractions and evaluates ideal-mixture
  properties, including entropy of mixing and pressure dependence.
- `data/nasa_glenn_2002.json` is a machine-readable subset of the published NASA
  Glenn database for rocket-combustion species.
- `equilibrium.py` defines the equilibrium problem and result contracts. The
  local gas-phase provider supports TP, TV, HP, UV, SP and SV.
- `gibbs.py` identifies the feasible stoichiometric face using rational
  arithmetic. Its analytic element-potential Jacobian solves signed balances
  in log space to retain physical trace species.
- `cea.py` adapts an installed NASA CEA CLI to TP, TV, HP and UV gas-phase
  problems using the common equilibrium contract.
- `cea_inputs.py` adds case-local species metadata and individual inlet
  temperatures and molar enthalpies.
- `combustion.py` balances separately heated gas inlets against
  equilibrium products at assigned pressure or volume. It supports
  prescribed heat and prescribed outlet temperature and audits product
  composition and the first law.
- `data/nasa_cea_combustion_334.json` adds six source-labelled nitrogen
  and peroxide-related products from the NASA CEA 3.3.4 database.
- `finite_rate.py` integrates closed homogeneous ideal-gas reactor
  histories with the optional Cantera backend and packaged GRI-Mech 3.0
  data. The output identifies the mechanism and reports the solver
  tolerances, heat and conservation residuals.

All dimensional results use SI units. These fits use their defining
R=8.314510 J/(mol K), from NASA/TP-2002-211556 Appendix A, rather than the
2019 SI constant used by other models. Polynomial enthalpy includes the
species' formation reference. The first two gas intervals of all ten bundled
species have been checked against the pinned official NASA/CEA database;
this subset remains limited to 200--6000 K.

Catalogue calls return a fresh dictionary over owned immutable records.
Both packaged catalogues are read under the strict JSON rules. Species
properties refuse extrapolation; raw polynomial primitives remain available
outside their interval for reference checks. Every exported property is
formed from exact rational terms with enclosed logarithms. See
`docs/NASA9_CATALOGUE_REVIEW.md` for numerical scope and retained failures.
Frozen mixtures and the experimental local equilibrium provider are separate
layers. Their existence does not establish independent equilibrium validation,
hardware operating limits or TRL5 readiness.

Frozen-mixture forward contracts are now reviewed separately in
`docs/MIXTURE_FORWARD_REVIEW.md`: aliases combined into one species identity,
retained raw composition and basis, explicit exact normalization of accepted fraction sums,
bounded logarithm exports and owned replay-checked property records. Inverse
root accuracy, equilibrium composition and physical applicability remain open.

All dimensional results use SI units. Polynomial enthalpy includes the species'
heat of formation. The default CEA product candidates come from the bundled
gas species. An explicit candidate list can also use gas species defined by
the case and present in the selected CEA thermodynamic library.

At fixed pressure the local solver minimizes Gibbs energy with
`μᵢ = μᵢ° + RᵤT ln(yᵢp/p°)`. At fixed volume it minimizes Helmholtz energy
with the partial pressure `pᵢ = nᵢRᵤT/V`. The equation of state gives the
total pressure. Stationarity is checked on the feasible face along
with mass, element and assigned-state closure.

Implicit derivatives of the element-potential solution give equilibrium
`cp`, `cv`, the logged volume derivatives, the isentropic sound speed and the
Joule–Thomson coefficient. The response checks
`cp − cv = T v α² / κT`. The local top-level heat capacities and gamma
describe frozen composition. The `thermal_response` object describes
chemical re-equilibration. The CEA adapter derives these responses when its
report includes both logged volume derivatives.
[NASA RP-1311, Part I](https://ntrs.nasa.gov/citations/19950013764)
