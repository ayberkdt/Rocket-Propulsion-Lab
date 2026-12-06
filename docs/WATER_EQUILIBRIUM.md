# Pure-water liquid–vapor equilibrium

Open **Real fluids → Water phase equilibrium** to find the two saturation
endpoints of ordinary water from temperature or pressure. You can also specify
a vapor mass fraction or a mixture enthalpy. The optional EOS backend can be
installed from the checkout with `python -m pip install -e ".[water-equilibrium]"`.

The CoolProp HEOS backend uses the IAPWS-95 Helmholtz-energy formulation. The
model checks that the two returned phases share temperature, pressure and
specific Gibbs energy and have distinct volumes and enthalpies. The domain begins
at the triple point, 273.16 K and about 611.655 Pa, and extends up to the
critical point, 647.096 K and 22.064 MPa, where the two phases merge. The
solver reports a convergence error if the backend cannot resolve two distinct
phases near that boundary. The result describes thermodynamic equilibrium
without a time scale or mixture transport properties.

## API

Send `POST /api/v1/water-equilibrium` with exactly one of `temperature_k`
and `pressure_pa`. The saturation response contains the properties of each
phase, latent heat and the signed vapor-minus-liquid Gibbs energy difference.
To return a mixture, add either `vapor_mass_fraction` in [0, 1] or
`specific_enthalpy_j_kg` between the two endpoint enthalpies. All properties
use SI units. For example, at 101325 Pa, a mixture enthalpy of 1.5 MJ/kg gives
a vapor mass fraction of about 0.479.

For specified enthalpy, the vapor mass fraction is
`x = (h − h_liquid) / (h_vapor − h_liquid)`. Mixture specific volume, enthalpy,
entropy and internal energy follow the mass-weighted lever rule. Density is the
reciprocal of mixture specific volume.

## Verification

Tests compare saturation pressure and the density, enthalpy and entropy of
each phase at 275, 450 and 625 K with Table 8 of the IAPWS-95 release. They also
check pressure-to-temperature inversion, the Clapeyron relation and the
mixture's mass and energy balances.

- [IAPWS-95 release, R6-95(2018)](https://iapws.org/technical-guidance/release/IAPWS-95)
- [CoolProp documentation for the water backends](https://coolprop.org/fluid_properties/IF97.html)
