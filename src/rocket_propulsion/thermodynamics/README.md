# Thermodynamics

`complete_ideal_gas_state` solves `p = rho R T` from any two state variables and
derives speed of sound, specific enthalpy, and specific internal energy for
constant heat capacity.

`frozen_gas.py` completes a frozen ideal-gas mixture state from TP, TD, PH,
PS, DU, DS or HS. The letters identify temperature, pressure, mass density,
specific enthalpy, entropy and internal energy. Output includes Gibbs and
Helmholtz energies, species chemical potentials, the sound speed, thermal
expansion, compressibilities and the fundamental derivative of gas dynamics.
The state inversions use the analytic NASA9 slopes `cp`, `cv`, `cp/T`
and `cv/T` over the common species temperature interval.

`flow_state.py` links static and stagnation properties using `h0 = h + u²/2`
and an isentropic deceleration. The pressure-changing process uses enthalpy
differences for isentropic efficiency. Both accept a frozen mixture.

`polytropic.py` evaluates a closed-system `p v^n = constant` path with
`Q - W_by = ΔU`. When given a mixture, it integrates the piecewise NASA9 heat
capacity for temperature-dependent enthalpy and entropy changes. Work uses
the analytic logarithmic limit at `n = 1`.
[NASA Glenn thermochemical coefficients](https://ntrs.nasa.gov/citations/20020085330)

`heat_transfer.py` evaluates a source-labelled Bartz gas-side heat-transfer
correlation over a shared nozzle contour. Gas properties are explicit inputs;
the model does not silently invent viscosity, heat capacity, or Prandtl number.
`regenerative.py` is an experimental constant-property, single-phase bulk
coolant energy balance with Darcy-Weisbach pressure loss. Required coolant and
channel data must all be supplied.

