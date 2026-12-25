# Software verification evidence

This table describes software checks and their intended model scope. It is
not a physical validation or qualification report. No selected motor/feed
hardware has accepted relevant-environment measurement, calibration or
holdout evidence in this review. Hardware readiness is not assessed.
Estimator tests and synthetic hot-fire fixtures do not establish that a
physical engine has been calibrated. Source references/hashes do not establish
measurement authenticity or model validity.

Current test identities, source/dependency digests and results are generated
in `output/assurance/verification_summary.json`. The per-symbol review remains
partial (`objective_audit.json`); a passing suite does not establish the
adequacy of every check or a universal correctness guarantee. The table's
scope labels must be read within these limits. See
[motor/feed assurance gaps](PROPULSION_ASSURANCE.md).

## What the evidence establishes

A validation statement applies to a specified model revision, configuration,
observable and operating range.

| Evidence | Supported conclusion | Where to review it |
| --- | --- | --- |
| Analytical limits, conservation and grid refinement | Numerical behavior for the equations and conditions exercised. | [Tolerance matrix](TOLERANCES.md) and the table of checks below |
| Independent reference solvers | Agreement in the selected cases under the shared physical assumptions and data. | [Release decision](#release-decision) |
| Drawings and geometry export | Drawing references trace nominal dimensions to their source. Export checks cover the software representation. As-built dimensions require inspection evidence. | [KIT drawing and observations](KIT_WATER_RIG.md#geometry-and-observations) |
| Published experimental observations | Comparison for the measured quantity, the test geometry and the reported conditions. Quantities reconstructed from sensors carry the assumptions of the measurement reduction. | [Heated-water experiment](THERMAL_EXPERIMENT_VALIDATION.md#matched-observations) and the hot-fire rows below |

The KIT PM9 replay illustrates the distinction. Its section heat balance
closes to within a relative residual of `3.6e-16`. The model still places
the unheated wall below the mixed water temperature in 72 of 84 cases.
None of the predictions enters the published band for that point. This
result applies to the single-phase water test section.
[PM9 energy and measurement comparison](../verification/kit_water_angular_film/summary.md#axial-energy-balance-with-the-resolved-velocity-field)

The project is an engineering preview. A digital-twin claim requires
evidence tied to the selected physical configuration, its measurement
chain and observations reserved for independent validation. Those
configuration-specific evidence requirements remain open.
[Hardware evidence status](PROPULSION_ASSURANCE.md#basis-of-acceptance-and-open-gates)

The state of each capability is in [CAPABILITIES.md](CAPABILITIES.md), and only there. The next table
lists the checks behind it by subject.

| Subject | Checks | What the checks cover |
|---|---|---|
| Shared bisection | exact-rational residual decisions, owned callback trace, finite extremes, independent nonlinear roots and curated faults; see [shared-root review](SHARED_ROOT_REVIEW.md) | sampled numerical protocol only; model-specific root enclosures, conditioning, thermochemical interval gaps and physical validation remain open; current run status must be read from the source-bound reports |
| Element-potential residual/Jacobian reuse | independent 100-digit residual vectors and finite-difference matrices for three element orderings, targeted faults and retained slow-regression timeouts; see [Jacobian review](EQUILIBRIUM_JACOBIAN_REVIEW.md) | local numerical construction only; original tolerances and full-run deadlines retained; no global solver, catalogue or physical qualification |
| Near-throat Hall approximation | primary Cartesian/speed-angle comparisons, independent PDE differentiation, bracketed sonic roots and explicit approximation defects; see [Hall review](HALL_THROAT_REVIEW.md) | retained polynomial and numerical root only; complete nonlinear sonic initialization, wall matching and physical validation remain open |
| Supersonic MOC field | connected axis/interior/finite-wall marching, complete cell area/edge coverage, independent signed radial refinement and mass quadrature; see [field review](MOC_FIELD_REVIEW.md) | prescribed straight-wall supersonic strip only; sonic initialization, curved/optimized wall, shocks, full nozzle/exit and physical validation remain open |
| Bounded measurement/model comparisons | exact interval corners, outward endpoint containment, guarded decision checks and archived-file integrity | numerical protocol checks only; physical holdout/calibration and model-source authentication unestablished |
| Ideal gas, isentropic, shocks | source-labelled reference fixtures and inverse/limit tests | listed software checks |
| NASA Glenn species and mixtures | published coefficients, 298 K checks, range and inverse tests; 26 added species and six condensed reactants extracted from NASA CEA `thermo.inp` (commit 2f79a64, SHA-256 pinned), parser reproducing the ten TP-2002 records, heat-of-formation and interval-continuity checks (`tests/test_nasa_cea_data.py`) | software checks cover bundled species |
| Equilibrium provider contract | TP/HP/UV element and energy residual tests | software checks cover experimental |
| NASA CEA comparison | nine points (LOX/LH2, LOX/CH4, LOX/RP-1 × three O/F; 6.895 MPa; area ratio 40; IAC shifting equilibrium) recorded from NASA CEA 3.3.4 with tolerances declared before comparison (1 %); local solver agrees within 2e-5 relative on Tc, c* and vacuum Isp; RP-1311 example 8 reproduced at its published area-ratio-75 station; all four pairs also agree within 2e-5 at 0.5 and 25 MPa (`tests/test_cea_gate.py`, `tests/test_nasa_cea_data.py`) | **nine-point gate closed** for the solver-comparison criterion; same thermodynamic data on both sides, so this verifies the solver, not the data |
| Off-design nozzle | analytical regime order, internal-shock mass conservation, atmosphere sweep; position and strength of the shock from closed-form relations and from the unsteady Euler equations (`tests/test_nozzle_shock.py`); chemistry-calibrated perfect gas reproducing equilibrium mass flow and design exit pressure to 1e-9 (`tests/test_chemistry_nozzle.py`) | perfect gas; equilibrium coupling exact at the design area ratio only, vacuum-Isp residual reported (about 0.4–1.3 %) |
| Separation | NASA SP-8120 p.17 exit-pressure-ratio screen and validity warning; Schmucker's Eq. (11) (NASA TM-77396) located on the 1-D wall pressure, re-solved by SciPy `brentq` to 1e-10, first-crossing, back-pressure and chamber-pressure trends, M = 5 data limit (`tests/test_nozzle_separation.py`) | empirical criteria on the 1-D wall Mach number; no bell-contour wall Mach, side loads or viscous separation |
| Rao/MOC geometry | legacy boundary checks plus independent raw/mapped characteristic-chord diagnostic; see [geometry review](GEOMETRY_REVIEW.md) | mapped interior flow, ineffective axisymmetric toggle, maximum-count self-refinement, generic boundaries and construction claims remain open |
| Flow through a nozzle contour | exact spherical source flow within 0.12 % in Mach number with 32 cells; cones from 6° to 15° within 0.1 % of `(1 + cos α)/2`; mass flow constant to 1e-12; default grid within 3e-4 of finer ones (`tests/test_contour_flow.py`) | perfect gas without boundary layer; uniform start at the throat; no comparison with a measured thrust |
| Interior MOC unit process | independent constant/radial/spherical flows, local refinement, Cartesian balances, range/coordinate-cell/hostile replay checks and controlled faults; see [unit-process review](MOC_UNIT_PROCESS_REVIEW.md) | constant-gamma interior intersection only; integration with boundary processes, sonic initialization, complete field/exit validation and physical qualification remain open; legacy mapped solver unchanged |
| MOC axis and prescribed-wall processes | independent signed radial/spherical boundary flows, refinement, chained axis history, containment/topology and controlled faults; see [boundary review](MOC_BOUNDARY_REVIEW.md) | local constant-gamma boundary processes only; sonic initialization, full characteristic-field assembly, optimized wall and physical/hardware validation remain open |
| MOC axis departure | signed radial oracles, retained coupled-stencil instability, regularity repair, perturbation/refinement tests and visible unenforced C+ defect; see [departure review](MOC_AXIS_DEPARTURE_REVIEW.md) | near-axis local process; frozen-mode and sampled coupled checks do not prove full-field stability or physical/hardware qualification; legacy generator unchanged |
| CAD exchange | independent directed-edge/normal/analytic-volume oracles, exact serialized coordinate round trips, extreme-scale/hostile records and controlled faults; see [geometry review](GEOMETRY_REVIEW.md) | sampled closed fluid-domain software exchange only; continuous geometry/flow, third-party CAD conformance, nozzle-wall manufacture and hardware remain unqualified |
| Loss-factor model | declared operating bases, exact ledgers, replay and first-order covariance tests | conditional coefficient model; coupled nozzle physics and statistical coverage remain unqualified |
| Prescribed Bartz profile | independent signed profile equations, Gaussian surface-integration oracle, guarded geometry, retained replay and controlled faults; see [Bartz review](BARTZ_REVIEW.md) | integral ledger identity is not measured energy closure; prescribed wall/gas states, empirical domain, unsampled-profile error and hardware applicability remain unqualified |
| Bulk regenerative cooling | exact energy/laminar ledgers, enclosed turbulent formula, exact limit/regime decisions, explicit cross-section factor, owned replay and controlled faults; see [regenerative review](REGENERATIVE_REVIEW.md) | prescribed single-phase model; transition/cross-section/correlation applicability, wall coupling, changing properties, boiling and hardware validation remain open |
| Workspaces and uncertainty | exact round trip, v1 migration, seeded reproducibility | listed software checks |
| Staging and cycles | target/constraint tests and component power balance | software checks cover constant-property scope |
| Constant propulsion burn | analytic inverse cases, stream/tank conservation, cutoff, provider construction, persistence and Python/API/CLI/workspace parity tests | software checks cover L0 preliminary scope |
| Profiled propulsion burn | analytic ramp/step integrals, exact cutoff inversion, open-cycle scaling, v2 reproduction and Python/API/HTTP/CLI parity | software checks cover proportional-throttle L1 scope |
| Transient engine response | analytic first-order step exposure, first moment, zero-lag limit and convergence-qualified sampling | software checks cover declared first-order model |
| Engine sequence and cluster | minimum-pulse/cooldown/restart refusal, staggered ignition, cant, disabled-engine and force/mass composition tests | software checks cover isolated propulsion scope |
| Tabulated burn contract | discontinuity-side semantics, stream closure, source/artifact hashes, tamper refusal, CSV linear/hold replay and CLI round trip | software checks cover `rocket_propulsion_tabulated_burn_v1` prototype |
| Pressure-fed blowdown | analytic polytropic endpoints/inverse cutoff, monotonic pressure/thrust/mass history, system-Isp flow identity, pressure-map interpolation/refusal, Simpson-to-artifact residuals | software checks cover declared preliminary L2 assumptions |
| Burn source/docstring traceability | unique primary-source registry, official-domain URL checks, citation-bearing artifact hashes and public transient API `References` audit | software checks cover isolated transient modules |
| Propulsion uncertainty | seeded reproducibility, bounded marginal transforms, singular-correlation refusal, empirical copula correlation, nominal/model consistency, pressure-envelope refusal and per-realization artifact closure | software checks cover preliminary continuous-parameter UQ scope |
| Discrete propulsion scenarios | probability completeness, single-engine-out, common-cause all-engine loss, exact zero-thrust history, early cutoff, delay, performance degradation and conflicting-event refusal | software checks cover propulsion-consequence scope; trajectory risk remains in Sidera |
| Hierarchical propulsion ensemble | exact scenario/conditional/joint weight closure, deterministic artifact reproduction, evidence-sensitive hashes, thrust/Isp/time physical identities, axial-force refusal, zero-thrust retention, scenario-contribution closure and independent audit seeds | software checks cover conditional scale-based propulsion scope; trajectory ensemble remains in Sidera |
| Hierarchical ensemble persistence | complete JSON round trip, outer SHA-256, nested burn hash refusal, recomputed probability/statistic/contribution/evidence checks, and within/between/total variance identity | software checks cover `rocket_propulsion_hierarchical_ensemble_v1`; Sidera consumer remains open |
| Hot-fire scale calibration | NIST §7.4.4 variance-component reproduction, unbalanced engine groups, heteroscedastic measurement uncertainty removal, nonnegative boundary behavior, condition/identity refusal, deterministic hashes and population/same-engine residual mapping | software checks cover the declared one-factor random-effects model; variance-component sampling distributions remain open |
| Paired hot-fire covariance calibration | full positive-semidefinite measurement covariance validation, analytic cross-covariance removal, scalar/component diagonal identity, bounded correlated ensemble draws, recorded positive-definite regularization, complete JSON round trip and derived-result tamper refusal | software checks cover paired method-of-moments covariance with Mandel-Paule marginals; multivariate REML/Bayesian inference remains open |
| Model/flight discrepancy calibration | independent ratio evidence, application-domain pooling refusal, consensus-plus-predictive epistemic variance, hash and semantic round trip, evidence-reuse refusal, aleatory/epistemic component retention, and thrust/Isp/flow identities through a complete hierarchical ensemble | software checks cover constant in-domain random-effects discrepancy; response surfaces and extrapolation remain open |
| Propagator propulsion bridge | verified source-artifact reopening, force/total-mass/tank-state closure, explicit left/right jump limits, time/dry-mass/reserve roots, zero outside/inhibited behavior, bounded named drivers, analytic mass/parameter Jacobians checked by central finite differences, and configuration-sensitive manifest hash | software checks cover the framework-neutral bridge; native Sidera force-model wrapper remains intentionally isolated |
| Operating-condition performance surface | complete Cartesian-grid validation, arbitrary-dimensional multilinear interpolation, analytic force/flow condition gradients checked against central differences, strict no-extrapolation refusal, lower/upper domain event roots, hash-verified JSON round trip, and exact bridge composition | software checks cover deterministic rectilinear maps; node covariance and condition-dependent discrepancy remain open |
| Regulated feed dynamics | ideal-gas pressure reproduction, bottle-to-ullage pressurant mass closure, independent open-system energy residuals, choked-flow branch, valve command/lag, feed-line loss, positive-safe inventory/pressure events, analytic pressure partials, converged feed/engine algebraic closure, and implicit coupled derivatives checked against fully re-solved finite differences | software checks cover preliminary single-node ideal-gas scope; a separate layered-ullage model with natural-convection heat transfer and a quasi-static regulator force balance with friction hysteresis and lockup now exist ([distributed feed dynamics](DISTRIBUTED_FEED_DYNAMICS.md)); priming and real fluids remain open |
| Dynamic liquid feed line | steady operating-point reproduction, compliant storage/tank/engine mass closure, natural-frequency and damping diagnostics, positive-safe reverse-flow/pressure/flow roots, configuration hash, inactive-engine relaxation, double-loss refusal, and local/composed/feed-state/acceleration Jacobians checked against central finite differences | software checks cover a first-mode lumped surrogate; calibration for selected hardware is unaccepted; distributed single-pipe water hammer is a separate MOC model checked against the Joukowsky limit and NASA/TM-20210022275 case 8-1; priming, cavitation/column separation, two-phase flow and structural coupling remain open |
| Sidera weighted ensemble hand-off | parent/nested/outer hash chain, normalized frame direction, exact joint closure, zero-thrust retention, axial-force/total-flow semantics, semantic-tamper refusal and explicit missing-capability report | producer contract checks listed; native Sidera consumer remains intentionally absent |
| Sidera hand-off | artifact force/mass identity and native public-contract test against local Sidera environment | software checks cover exact constant burns |
| Native Sidera wrapper | end-to-end Sidera `propagate` of a bridge burn: final mass within 1e-10 kg, Δv within 1e-8 m/s of the bridge metric and rocket equation, start/boundary/stop and dry-mass events (`tests/test_sidera_native.py`, run with `RPLAB_SIDERA_SRC`) | mass-only 7-state; named tanks, operating conditions and analytic partials refused |
| Canted constant Sidera hand-off | axial impulse maps to native force while rocket-equivalent Isp reproduces total tank drain | software checks cover constant cant efficiency |
| Equivalent Sidera reduction | duration/impulse/propellant identities, variation and centroid evidence, explicit opt-in requirement | software checks cover declared approximation |
| Browser UI | contract checks of pages and routes, JavaScript syntax; <!-- evidence:browser-check -->on 2026-12-24, Chrome 159.0.8154.112 solved 65 of the 66 forms with their default values and 0 failed; 1 needs a file from the user<!-- /evidence --> (`scripts/verify_web_forms.mjs`); navigation, keyboard use, error states and the design chain (`scripts/verify_web_ux.mjs`) | default values only; the look of the views was last inspected by eye on 2026-10-25, with 48 forms |
| Real-fluid EOS | H2, O2, N2, CH4, He against 106 NIST WebBook single-phase rows and 36 saturation pairs within 11 ppm; thermodynamic identities (`tests/test_real_fluids.py`) | within the published T/p ranges; mixtures and melting lines not modelled |
| Transport and equilibrium derivatives | NASA CEA 3.3.4 transport and derivative output for 17 species, 4 mixtures and 18 rocket states (`tests/test_transport_and_derivatives.py`) | species omitted when trans.inp has no fit (≤3.3e-4 of the mixture) |
| Advanced compressible flow | NACA 1135 imperfect-gas tables/charts, NASA SP-3004 cone tables, Anderson examples (`tests/test_compressible_advanced.py`) | chart readings carry stated reading tolerances |
| Subsonic aerodynamics | exact cylinder and Joukowski solutions, Anderson examples, NACA TR 824 data (`tests/test_aero_subsonic.py`); vortex-panel influence integrals corrected for concave contours (NACA 4412 cl₀ 0.5172 against an independent Hess–Smith code; `tests/test_oracle_aerodynamics.py`) | inviscid; lifting-line δ is 70–80 % of Anderson Fig. 5.20 (unresolved, recorded) |
| Viscous flow and heating | Blasius, Anderson examples, NASA TN D-6945, TP-2914, USSA 1976 (`tests/test_aero_viscous_aerothermal.py`) | no Fay–Riddell, transition or radiation |
| Launch-vehicle aerodynamics | NACA TR 1048/1307 data, Barrowman closed forms, SP-8035 (`tests/test_launch_vehicle_aero.py`) | Allen–Perkins 22–24 % above the TR 1048 measured point; vehicle databases are user data |
| Python packaging | CI matrix of three operating systems and Python 3.11 to 3.14, wheel and source distribution; `scripts/package_smoke_test.py` builds the wheel, installs it into an empty venv and runs a first calculation, workspace save/open, geometry export and the console-script web shell (passed 2026-10-25) | clean environment, not a clean machine |
| Hot-fire calibration fields | node reproduction, interpolation, extrapolation refusal, tamper-checked persistence and surface composition (`tests/test_burn_calibration_field.py`) | uncertainty envelope per JCGM 100:2008 §5.2.2; between-node model-form error not estimated |
| Heat conduction | Lienhard Table 5.2 (41 rows, 6e-6) and Table 5.3; Chapter 1, 2, 4 and 5 worked examples to printed digits; DLMF Bessel identities (5e-15); observed finite-volume orders 1.98–2.01 in space and 2.000 in time; energy audit below 1e-9 (`tests/test_heat_conduction.py`) | 1-D; no rocket-specific k(T) data bundled |
| Convection | Lienhard Examples 6.5, 7.2–7.8, 8.1, 8.6, 9.2, 9.5–9.6 to printed digits; Taylor Fig. 2 exponent; Hatch–Papell example within 0.5 % (`tests/test_heat_convection.py`) | Hess–Kunz original not opened; no NASA tabulated coolant data digitised |
| Radiation | NIST constants (< 1e-9); Planck quadrature (1e-9); band fractions (1e-10); Lienhard Examples 10.1–10.10 within 0.22 %; enclosure identities to 1e-12 (`tests/test_heat_radiation.py`) | WSGG fits are 1 atm; Example 10.11 is cross-model, not validation |
| Regenerative cooling | component consistency (Bartz 1e-12), energy balance below 1e-9 of the load, resistance network 1e-9, trends, refinement 41/81/161, Taylor at the coolant-side wall within its ratio range (`tests/test_regen_chamber.py`); every segment's pressure drop recomputed from the reported states (Wadel eq. (14) friction, Euler momentum, GFSSP sudden-area-change loss at bifurcations) to 1e-6, Bernoulli and Borda-Carnot limits exact, constant `ChannelProfile` identical to `CoolingChannels`, helix and narrowed-throat trends, near-choking flag (`tests/test_regen_channel_geometry.py`) | quasi-one-dimensional; the number of channels may change at bifurcations, whose sudden-area-change loss is included; axial and two-dimensional wall conduction are options; only the gas side is compared with a firing (next row) |
| Gas-side h against a hot firing | NASA TN D-6396 Table I, LOX/GH₂ at 2.09 MPa, 5 readings × 6 plugs: Bartz/measured 1.07–1.30 in the chamber (mean 1.17) and 1.13–1.61 at the throat (mean 1.37); recovery temperature within 3.3 % of the authors' ([report](../validation/nasa_heat_sink/REPORT.md), `tests/test_hotfire_validation.py`) | one chamber, one pressure, heat-sink transient data without a stated error; agrees in direction with TN D-2832's fitted constants |
| Gas-side heat transfer and wall pressure against 44 tests with heated air | JPL TR 32-415, declared before the calculation: heat load of Bartz's formula 1.19–1.75 times the measurement in 27 turbulent tests (median 1.36) and 1.70–2.29 times at low Reynolds number; wall pressure of the marched flow within 7 % at 55 taps ([report](../validation/jpl_nozzle/REPORT.md), `tests/test_validation.py`) | air up to 1110 K; largest errors of the source 8 to 21 %, none stated for the pressure |
| Total heat load against a hot firing | NASA TN D-3532 firings 8-10: integrated Bartz 0.84-1.56 × the coolant enthalpy rise for walls of 1600 to 900 K, a range too wide to test the model ([report](../validation/nasa_dump_cooled/REPORT.md), `tests/test_hotfire_heat_load.py`) | wall temperature only graphical (Fig. 15); helical passages not representable, so totals only |
| Flow-boiling burnout | NASA/TM-1998-206612 Table III: ethanol Eq. (1) 22 of 23 low-pressure tests within ±20 %, all 38 with the pressure factor σ 13 %; MMH Eq. (A-1) constants (`tests/test_burnout.py`) | electrically heated tubes; ethanol and MMH only |
| Feed-coupled chugging | SP-194 Eq. (5.4.2-1) equals the composed component chain to 1e-12, Eq. (5.4.2-2) and (5.4.2-3) limits, quarter/half-wave resonances, Example 5.5.1.1 by Nyquist count (`tests/test_feed_coupled_instability.py`) | linear; no pumps; no hot-fire stability data |
| Transpiration cooling | TN 3208 Table VII film-theory column within 0.6 %; Kelley Appendix B Rannie example within 1 %; film-theory coolant flow inside the four-method spread of Kelley Table B.1; Eckert–Livingood Eq. (31) → (30) to 1e-14; energy balance 1e-10; porous-wall equations 1e-7 (`tests/test_transpiration.py`) | no rocket-firing comparison; Rannie's original not read |
| Combustion instability | SP-194 Table 3.5.1 within 1.5e-4 (1T2R misprint documented); Example 5.5.1.1 K 0.894/1.372 and 1.779 ms against printed 1.78; characteristic equations at the neutral point to 1e-12; Fig. 4.2.2a minimum (`tests/test_combustion_instability.py`) | linear, rigid cylinder; no hot-fire stability data |
| Absorbers in cold air | ring of 42 tubes on a cylinder: 1T and 2T within about 1 %, 1R− at most 4 % high, decay of the tubes 0.9–1.5 times the computed one in the median ([report](../validation/cold_absorber/REPORT.md)); liner of 0.6 mm tubes: resonance 13 % low with the printed depth, all other values within −8 to +22 % after one fitted depth ([report](../validation/ct57/REPORT.md)); both declared before the calculation (`tests/test_validation.py`) | no error stated by either source; plate distance and sound speed of the ring fitted to two frequencies; no hot gas |
| Injector elements | relations as printed, closed forms and independent integrations; critical flow of nitrous oxide within the stated error, its critical pressure drop at least 21 % low ([report](../validation/nitrous_oxide/REPORT.md)); resonances of the BKD LOX posts 3–5 % high with end corrections; gas posts against the marched linearised Euler equations to 1e-7 (`tests/test_orifice_regimes.py`, `test_flashing_injection.py`, `test_swirl_injector.py`, `test_element_dynamics.py`, `test_gas_post.py`) | single elements; the dynamic response of swirl injectors is not compared with an experiment |
| Chamber acoustics | modes counted before they are located; linearised Euler solutions with varying density, difference below 0.2 % of `abs(s)` at M = 0.1 and falling with M²; finite volumes for absorber slots; the same number of modes as a separate program for the complete linearised Euler equations in 50 random chambers, growth rates within 1.3 % of the damping at small Mach numbers, 3 % in very dense unburned gas ([report](../verification/euler_modes/REPORT.md)); no mode grows without a response in 1400 random cases; energy budgets close (`tests/test_chamber_modes.py`, `test_layered_gas.py`, `test_nozzle_admittance.py`, `test_absorbers.py`) | linear waves; layers are means over the section |
| Flame transfer function from a table | known flames with 0 to 8 % scatter: true error below twice the stated standard error in 98 of 100 tables of 14 rows and more, 81 of 100 with fewer; 1083 growth rates of random chambers within 2.3 standard errors in 95 of 100 (`tests/test_transfer_function.py`, `test_api_acoustics.py`) | synthetic tables; no measured flame transfer function is compared |
| Chamber acoustics against firings | BKD ([report](../validation/bkd/REPORT.md)): 1T for flames of 0.3–0.7 chamber lengths from 4 % below to 8 % above (LOX/H₂) and 0–29 % above (LOX/LNG), against 13–16 % and 84–87 % for uniform gas, and within 3 % after another firing set the length; ratios of the higher tangential modes 2–6 % low; decay rate inside the range for one measured value and at least seven times the other. CVRC ([report](../validation/cvrc/REPORT.md)): three parameters fitted to eleven choices of post lengths, ten determine them; growth of the lengths that were not fitted right at the long posts, never at both short ones (`tests/test_firing_comparison.py`, `test_fitted_comparisons.py`, [`ACOUSTIC_STABILITY.md`](ACOUSTIC_STABILITY.md#combustors-that-were-fired)) | two research combustors without stated errors; the combustion response is fitted, not predicted; the length of the flame is unknown; the two measured decay rates contradict each other |
| Propellant vaporization | CR-168066 curve nodes and interpolation; generalized-length reference point and exponents; TN 4219 c* efficiency to 1e-12 (`tests/test_vaporization.py`) | TR R-67 not read; curve from a secondary source |
| Combustion products and FAC | CEA 3.3.4: FAC Isp 3.9e-6, Mach 1.3e-4; mole fractions ≥ 1e-2 within 4.6e-6, down to 1e-10 within 2.5e-4; O/F optima within 0.03 (`tests/test_combustion_efficiency.py`) | gas phase; JANNAF manual itself not available |
| Condensed-phase equilibrium | CEA 3.3.4 with graphite, ice/water and alumina: c* 5.1e-6, Isp 4.2e-6, condensed mass fraction 5.8e-6 absolute (`tests/test_condensed_equilibrium.py`) | no particle lag; no FAC with condensed phases |
| Finite-rate nozzle kinetics | Hairer stiff test set (ROBER, HIRES); zero-rate limit equals frozen to 2.6e-8; LOX/LH₂ 450.64 s between CEA frozen 430.44 s and shifting 451.67 s; monotone rate multipliers; rtol and start-station convergence (`tests/test_finite_rate_kinetics.py`) | GRI-Mech 3.0 not validated at rocket conditions; LOX/LH₂ only |
| Real-fluid transport | 76 NIST WebBook rows: viscosity 8.8e-10 and conductivity 2.2e-5 for N₂, O₂, H₂, He; the papers' own tables (`tests/test_real_fluid_transport.py`) | methane viscosity 4.4 % from the WebBook's unpublished correlation |
| Cross-model consistency | EOS ideal-gas limit against NASA Glenn cₚ, frozen < shifting Isp, FAC → IAC limit, condensed = gas-only when nothing condenses, Le Chatelier trends, seeded enclosure and wall-energy properties (`tests/test_cross_validation.py`) | consistency, not external validation |
| Thermal HTTP routes | strict JSON, conservation through the HTTP layer, refused inputs (`tests/test_api_thermal.py`) | listed software checks |
| Independent-oracle suites | compressible relations against Rankine–Hugoniot residuals, quadrature and `solve_ivp`; conduction against SciPy Bessel, mpmath erfc, `brentq` and a BDF method of lines; EOS derivatives by Richardson differences; Gibbs minimum by KKT certificate and SLSQP; kinetics against Radau; view factors by Monte Carlo ray tracing (5σ); rocket performance by energy, entropy, continuity, c* and C_F identities; vortex panels against Kutta–Joukowski, d'Alembert and an independent Hess–Smith code (`tests/test_oracle_*.py`) | consistency with mathematics and conservation laws, not external validation; the slow kinetics detailed-balance tests run with `RPL_SLOW_TESTS=1` |
| Global sensitivity | Spearman, PRCC, SRRC and rank R² against numpy least squares and `scipy.stats` (1e-9); invariance to monotone transforms and row order; Sobol first-order and total indices against the Ishigami and rocket-equation closed forms within 99 % bootstrap intervals; the 95 % intervals of two functions, with 64, 256 and 1024 rows and 1500 analyses each, hold the exact index in <!-- evidence:sobol-coverage -->89 % to 96 %<!-- /evidence --> of them (`scripts/sensitivity_coverage.py`); exact zero for a dummy input; mutants of the estimator and of the output centring are detected (`tests/test_global_sensitivity.py`) | independent uniform inputs; pseudo-random design; Sobol error falls as N^(-1/2) |
| 2-D channel wall | lumped limit (k → ∞) to 1e-5; an independent `scipy.sparse` assembly on the same cells agrees to 1e-9 and the library's finer grid within 2e-3; refinement converges; energy conserved to 1e-11 over 40 random designs; slender conductive land within 2 % of the fin model; coupled `wall_model="2d"` march conserves energy and finds a hotter peak than the fin model (`tests/test_channel_wall_2d.py`, `tests/test_regen_channel_geometry.py`) | steady, constant k; axial conduction and the closeout are in the next row |
| Conjugate axial wall conduction and closeout | axial fluxes recomputed from the reported states with an independent network to 2e-5 of the peak gas flux; zero sum to 1e-9 of the load; gas-side heat equal to the coolant's to 1e-8; every segment's enthalpy rise equals (gas + axial flux) x area; peak lowered and profile smoothed; closeout checked against the independent sparse assembly (1e-9) and the thin-closeout limit; mutants of the coolant heat and of the metal section detected (`tests/test_regen_conjugate.py`, `tests/test_channel_wall_2d.py`) | linearised implicit coupling iterated to 1e-6; no splitter loss at bifurcations |
| Rocket-performance numerics | bounded Brent throat search against SciPy `fminbound`; warm-started isentropes equal cold solves to 1e-8; throat is a mass-flux maximum; 481 → 268 equilibrium solves per call with c* and vacuum Isp unchanged to 3e-9 (`tests/test_rocket_performance_numerics.py`) | as the solver it serves |
| Hostile HTTP input | every field of every route (AST-discovered) receives NaN, ±inf, booleans, text, lists and objects, then 0, −0, −1, 1e−300, ±1e300 and 10⁹; only `RocketPropulsionError` may escape and answers must be strict JSON (`tests/test_api_adversarial_fuzz.py`) | single-field perturbations of default payloads; combinations of extremes are not enumerated |

## Release decision

The current version is an engineering preview. The Phase 2 solver
comparison gate is closed: nine reference points across LOX/LH2, LOX/RP-1 and
LOX/CH4 were produced by NASA CEA 3.3.4 (NASA's own implementation, not the
local solver) and recorded with the CEA version and database hash in
`tests/reference_data/cea_gate_points.json`; the local solver matches them
within the tolerance declared beforehand. Both sides use NASA's thermodynamic
data, so this establishes the solver, not the data. Closing this gate does not
establish motor/feed hardware maturity, quantified physical uncertainty or
qualification; the separate hardware evidence gates remain open, and the 1.0
tag additionally requires the clean-machine package smoke test.

## NASA9 data and numerical follow-up

The [NASA9 catalogue review](NASA9_CATALOGUE_REVIEW.md) corrects two atomic-H
coefficient transcriptions and the fit's defining gas constant, owns interval
inputs and cached catalogue records, and checks rational/logarithmic exports.
Twenty-three attack methods and 25 curated faults target these contracts;
original failures and the incomplete first fault trial are retained.
These are source and software checks. Mixture contracts, inverse certification,
equilibrium/CEA agreement and the motor/feed hardware gates remain open.

## Frozen-mixture forward follow-up

The [mixture forward review](MIXTURE_FORWARD_REVIEW.md) repairs composition
identity, explicit normalization, extreme-pressure entropy, exact weighted
properties and owned result replay. Independent high-precision equations and
150 Cantera 3.2.0 states check the retained ideal-gas model. A green suite
that missed a valid shared-endpoint refusal and its failing regression are
preserved. Neither these checks nor inverse input guards qualify physical
applicability, inverse accuracy, equilibrium chemistry or motor/feed hardware.

## References

The evidence rows above cite their sources by name; full entries and URLs are
in [`REFERENCES.md`](REFERENCES.md). The principal ones: NASA Glenn
coefficients, NASA/TP-2002-211556, <https://ntrs.nasa.gov/citations/20020085330>;
NASA RP-1311 (CEA), <https://ntrs.nasa.gov/citations/19950013764>; NASA SP-8120
(nozzle separation, p.17), <https://ntrs.nasa.gov/citations/19770009165>; NIST/SEMATECH
e-Handbook §7.4.4, <https://www.itl.nist.gov/div898/handbook/prc/section4/prc44.htm>. Physical constants and their defining
sources are registered in `rocket_propulsion.core.constants` and listed under
*Physical constants* there.

## Reference verification catalog

Run from the repository root after an editable install.

```sh
python -m scripts.vv --json verification/evidence.json --markdown verification/summary.md
```

Use `--require-external` with the configured CEA installation to require live
solver evidence. The offline run permits skips for an unavailable optional
provider. The strict run fails on an external skip or a catalog without external
acceptance cases. Both runs require at least one evaluated acceptance case
and fail on any calculation error or acceptance failure.
CI publishes offline reports for each Python version and a strict CEA report.

The stored run (<!-- evidence:catalogue-run -->2026-12-24, Linux, Python 3.12.3<!-- /evidence -->, with NASA CEA 3.3.4) evaluated
<!-- evidence:catalogue-rows -->542<!-- /evidence --> rows with
<!-- evidence:catalogue-comparisons -->1,553<!-- /evidence --> comparisons:
<!-- evidence:catalogue-accepted -->342<!-- /evidence --> rows with an acceptance limit, of which
<!-- evidence:catalogue-live -->12<!-- /evidence --> need the CEA program and
<!-- evidence:catalogue-failed -->0<!-- /evidence --> failed, and
<!-- evidence:catalogue-observed -->200<!-- /evidence --> observations.

<!-- evidence:catalogue-history -->
| Date | System | Rows | Comparisons | Accepted | Observations | Failed | File |
|---|---|---|---|---|---|---|---|
| 2026-12-24 | Linux, Python 3.12, CEA 3.3.4 | 542 | 1,553 | 342 | 200 | 0 | [evidence.json](../verification/evidence.json) |
| 2026-11-28 | Windows, Python 3.12, CEA 3.3.4 | 538 | 1,533 | 342 | 196 | 0 | [evidence-2026-11-28.json](../verification/history/evidence-2026-11-28.json) |
<!-- /evidence -->

A test repeats the catalogue without the CEA program and compares every number with the stored one by
[class of equality](NUMERICAL_POLICY.md).

| Evidence | Accepted | Observed | Declared scope and result |
|---|---:|---:|---|
| NACA Report 1135 Tables I and II | 66 | 0 | Perfect-gas isentropic and normal-shock ratios at the printed precision. [Report 1135](https://www.nasa.gov/wp-content/uploads/2023/03/equations-tables-charts-compressibleflow-report-1135.pdf) |
| NASA TP-3447 Table 15 | 18 | 0 | Thermally perfect nitrogen at 3000 K stagnation temperature. Maximum relative deviation 0.074%. [NASA TP-3447](https://ntrs.nasa.gov/citations/19950005582) |
| U.S. Standard Atmosphere 1976 Table I | 39 | 0 | Pressure through 84,852 m geopotential height. Using the original gas constant improved the worst deviation from 82.7 to 56.8 ppm. [COESA 1976](https://ntrs.nasa.gov/citations/19770009539) |
| NASA CEA 3.3.4 `thermo.inp` | 64 | 0 | Independent 60-digit evaluation of dimensionless heat capacity Cp/R from published NASA9 records for 16 species. [Versioned coefficient data](https://github.com/nasa/cea/blob/v3.3.4/data/thermo.inp) |
| NIST-JANAF ideal-gas tables | 109 | 125 | Accepted heat capacity, entropy and sensible enthalpy for ten gases through 2000 K and water through 1500 K, from 300 K. The characterization data include methane, whose NASA polynomial heat capacity differs by 37.54% at 6000 K. [NIST-JANAF](https://janaf.nist.gov/) [Methane table](https://janaf.nist.gov/tables/C-067.html) |
| NIST laboratory acoustics | 34 | 71 | Low-pressure CO and CO₂ had maximum deviations of 0.321% and 1.430%, respectively. Compressed nitrogen observations reached 60.70% near 100 MPa and quantify the ideal-gas model limitation. [CO and CO₂ measurements](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=830994) [Nitrogen measurements](https://trc.nist.gov/ThermoML/10.1021/acs.jced.6b00720.html) |
| NASA CEA against Cantera 3.2.0 | 12 | 0 | Live TP, TV, HP and UV gas equilibrium with matched candidate species. Maximum differences were 1.85 K, 0.068% pressure and 0.000606 absolute mole fraction. [Cantera thermochemical data](https://github.com/Cantera/cantera/blob/v3.2.0/data/gri30.yaml) |

The JSON report includes a source revision, source SHA-256, exact table or case
locator, fixture and implementation digests, and actual value, reference value,
unit, signed error, acceptance limit and measurement uncertainty for each
applicable metric. For experimental evidence, the reported standard or expanded
uncertainty is recorded in the measured unit. The engineering acceptance limit
is defined separately in the fixture. Observations quantify discrepancies and
carry no acceptance verdict. These practices follow the project-level evidence
and acceptance-criteria approach described in [NASA-STD-7009B](https://standards.nasa.gov/standard/NASA/NASA-STD-7009).
