# Pure-water liquid–vapor equilibrium

Open **Real fluids → Water phase equilibrium** to find the two saturation
endpoints of ordinary water from temperature or pressure. You can also specify
a vapor mass fraction, specific enthalpy, entropy, volume or internal energy.
Choose **Specific volume and internal energy** to solve for both temperature
and pressure. **Pressure and specific enthalpy** and **Pressure and specific
entropy** recover the temperature and phase at a known pressure. Install the optional
EOS backend from the checkout with `python -m pip install -e ".[water-equilibrium]"`.
All three input pairs cover stable single-phase fluid states and liquid–vapor mixtures.

The CoolProp HEOS backend uses the IAPWS-95 Helmholtz-energy formulation. The
model checks that the two returned phases share temperature, pressure and
specific Gibbs energy and have distinct volumes, enthalpies and entropies.
The coexistence domain begins at the triple point, 273.16 K and about 611.655 Pa, and extends up to the
critical point, 647.096 K and 22.064 MPa, where the two phases merge. The
solver reports a convergence error if the backend cannot resolve two distinct
phases near that boundary. The result describes thermodynamic equilibrium
without a time scale or mixture transport properties.

## API

Send `POST /api/v1/water-equilibrium` with one of `temperature_k`
and `pressure_pa`, or with the volume–energy pair described below.
The saturation response contains the properties of each
phase, latent heat and the signed vapor-minus-liquid Gibbs energy difference.
To return a mixture, add one of `vapor_mass_fraction` in [0, 1],
`specific_enthalpy_j_kg`, `specific_entropy_j_kg_k`, `specific_volume_m3_kg`
or `specific_internal_energy_j_kg`
between the respective saturated phase values. All properties use SI units.
At 101325 Pa, a mixture enthalpy of 1.5 MJ/kg gives a vapor mass
fraction of about 0.479. An entropy of 4000 J/(kg·K) at that pressure gives a
vapor mass fraction of about 0.44532 and an enthalpy of 1.42391 MJ/kg.
A specific volume of 0.5 m³/kg at the same pressure gives a vapor mass
fraction of about 0.29839 and a mixture density of 2 kg/m³.

For specified enthalpy, the vapor mass fraction is
`x = (h − h_liquid) / (h_vapor − h_liquid)`. For specified entropy, it is
`x = (s − s_liquid) / (s_vapor − s_liquid)`. The specific-volume input uses
`x = (v − v_liquid) / (v_vapor − v_liquid)`. Specific internal energy
uses the same interpolation between its saturated endpoints.
Mixture specific volume, enthalpy,
entropy and internal energy follow the mass-weighted lever rule. Density is the
reciprocal of mixture specific volume. At either endpoint the mixture returns
the saturated phase properties directly.

### Specific volume and internal energy

Send only `specific_volume_m3_kg` and `specific_internal_energy_j_kg`.
The solver brackets temperature from the triple to the critical point and
solves the internal-energy balance at density `1 / v` using IAPWS-95. It
then recovers the saturated phases and computes vapor mass fraction from
the specified volume. It checks that the result reproduces internal energy
and falls in the liquid–vapor coexistence interval, including saturated
endpoints. A single-phase state raises a domain error.

For example, `0.5 m³/kg` and `1.2 MJ/kg` give approximately `379.277 K`,
`125.695 kPa` and a vapor mass fraction of `0.365079`.

The form uses `POST /api/v1/water-volume-energy` for this input pair. This
endpoint also covers stable single-phase states from 273.16 to 1273 K at
positive pressures up to 1000 MPa. It brackets the internal-energy solve at
fixed density, then checks the recovered pressure and relevant melting
boundary. A single-phase calculation also checks positive isochoric heat
capacity and isothermal pressure slope away from the critical point. Its
response stores temperature, pressure, phase and properties in `single_phase`,
with null `saturation` and `mixture` fields. At coexistence those two fields
carry the saturation and mixture result and `single_phase` is null.
[IAPWS-95 validity](https://iapws.org/technical-guidance/release/IAPWS-95) ·
[IAPWS melting curves](https://iapws.org/technical-guidance/release/MeltSub)

### Pressure and specific enthalpy

Send `POST /api/v1/water-pressure-enthalpy` with `pressure_pa` and
`specific_enthalpy_j_kg`. At subcritical pressure, the solver checks the
specified enthalpy against the saturated liquid and vapor endpoints and uses
the mass-weighted lever rule in the coexistence interval. For example, at
`100000 Pa`, `84010 J/kg` gives liquid at about `293.151 K`, and `2875500 J/kg`
gives vapor at about `473.175 K`.

For single-phase water, CoolProp first solves the pressure–enthalpy pair.
The module checks both inputs against the recovered state. When the native
solve misses those targets near the critical point, it refines temperature and
density together using the IAPWS-95 pressure and enthalpy derivatives. This
endpoint shares the volume–energy endpoint's stable fluid range and result
format.
[CoolProp input pairs](https://coolprop.org/_static/doxygen/html/namespace_cool_prop.html) ·
[NISTIR 5078 Table 3](https://www.nist.gov/system/files/documents/srd/NISTIR5078-Tab3.pdf#page=7)

### Pressure and specific entropy

Send `POST /api/v1/water-pressure-entropy` with `pressure_pa` and
`specific_entropy_j_kg_k`. At coexistence the solver finds vapor mass fraction
from the saturated entropy endpoints. For single-phase water, it checks the
recovered pressure and entropy and refines both together when needed using
IAPWS-95 derivatives. It shares the stable fluid range and response format of
the pressure–enthalpy endpoint.

At `100000 Pa`, `296.46 J/(kg·K)` gives liquid at about `293.150 K` and
`7835.6 J/(kg·K)` gives vapor at about `473.159 K`.
[NISTIR 5078 Table 3](https://www.nist.gov/system/files/documents/srd/NISTIR5078-Tab3.pdf#page=7)

## Verification

Tests compare saturation pressure and the density, enthalpy and entropy of
each phase at 275, 450 and 625 K with Table 8 of the IAPWS-95 release. They also
check pressure-to-temperature inversion, the Clapeyron relation and the
mixture's mass and energy balances. The entropy-input tests use the 450 K
Table 8 endpoints to verify the inferred vapor mass fraction at the tabulated
temperature and pressure, and check both entropy endpoints near the critical point.
With CoolProp 8.0.0, eight API cases at 4000 and 4500 J/(kg·K) and pressures
from 0.1 to 10 MPa agreed with the backend's direct pressure–entropy solve
to within `5e-10` relative difference in vapor mass fraction, temperature,
enthalpy and density.
The volume-input tests use the reciprocals of the 450 K Table 8 densities to
check the vapor mass fraction at the tabulated temperature and pressure. They
also check both endpoints and out-of-range inputs near the critical point.
Twelve API cases at 0.1, 1, 10 and 20 MPa agreed with CoolProp 8.0.0's direct
pressure–density solve to within `1.7e-15` relative discrepancy for vapor mass
fraction, enthalpy, entropy and temperature.

The volume–energy test constructs a mixture with vapor mass fraction
`0.37` from the 450 K IAPWS-95 Table 8 row using `u = h − pv`. It recovers
the tabulated temperature and pressure from the two resulting inputs.
For the fluid endpoint the tests use published Table 7 pressure and entropy
at five tabulated temperature and density pairs. They also cover the upper
temperature endpoint, the critical point, and states beyond the pressure,
temperature and melting limits.
The water test suite passed with CoolProp 8.0.0 and 8.1.0.
An additional 55-case round trip on each of CoolProp 8.0.0 and 8.1.0
covered 273.16 through 647.09599 K and both saturated endpoints. The largest
temperature discrepancy was `2.7e-10 K` and the largest vapor mass fraction
discrepancy was `9.8e-8` near the critical point.

Pressure–enthalpy and pressure–entropy tests recover the 0.10 MPa compressed
liquid and superheated vapor rows of NISTIR 5078 Table 3. They also cover saturated
endpoints through 647.09599 K, the critical point, nearby single-phase states,
vapor below the triple-point pressure, and the upper temperature and pressure limits.

## References

- [IAPWS-95 release, R6-95(2018)](https://iapws.org/technical-guidance/release/IAPWS-95)
- [CoolProp documentation for the water backends](https://coolprop.org/fluid_properties/IF97.html)
