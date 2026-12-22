"""Helmholtz equation of state of nitrous oxide, for self-pressurised injection.

The twelve-term "short" equation of Lemmon and Span [1]_ in the framework of
:mod:`rocket_propulsion.thermodynamics.real_fluids.helmholtz`.

Provenance. The paper itself was not available. The coefficients were taken
from the CoolProp 8.1.0 fluid file ``NitrousOxide`` [2]_, whose reference is
that paper, and the implementation reproduces CoolProp to 1e-9 over the range
used here (``tests/test_flashing_injection.py``). Nitrous oxide is therefore
kept out of ``REFERENCE_FLUID_KEYS``, whose members are all checked against
NIST WebBook tables. Short equations are less accurate than reference
equations, mainly near the critical point.

Range: 182.33 K (triple point) to 525 K, up to 50 MPa.

References
----------
.. [1] LEMMON-SPAN-2006. E. W. Lemmon and R. Span, "Short Fundamental
       Equations of State for 20 Industrial Fluids", J. Chem. Eng. Data 51(3),
       785-850, 2006 (bibliographic citation; not read).
.. [2] COOLPROP-8.1.0. CoolProp 8.1.0, fluid file ``NitrousOxide``,
       https://github.com/CoolProp/CoolProp
"""

from __future__ import annotations

from functools import cache

from rocket_propulsion.thermodynamics.real_fluids import (
    FluidModel,
    IdealHelmholtz,
    LiquidDensityAncillary,
    RealFluid,
    ResidualHelmholtz,
    ResidualTerm,
    VaporPressureAncillary,
)

__all__ = ["nitrous_oxide", "nitrous_oxide_model"]

_CRITICAL_TEMPERATURE_K = 309.52
_CRITICAL_PRESSURE_PA = 7.245e6
_CRITICAL_DENSITY_MOL_M3 = 10270.0

#: ``(n, t, d, l)`` of the residual part; ``l = 0`` marks a polynomial term.
_TERMS = (
    (0.88045, 0.25, 1, 0), (-2.4235, 1.25, 1, 0), (0.38237, 1.5, 1, 0), (0.068917, 0.25, 3, 0),
    (0.00020367, 0.875, 7, 0), (0.13122, 2.375, 1, 1), (0.46032, 2.0, 2, 1), (-0.0036985, 2.125, 5, 1),
    (-0.23263, 3.5, 1, 2), (-0.00042859, 6.5, 1, 2), (-0.04281, 4.75, 4, 2), (-0.023038, 12.5, 2, 3),
)


@cache
def nitrous_oxide_model() -> FluidModel:
    """Equation-of-state record of nitrous oxide [1]_ [2]_.

    Returns
    -------
    FluidModel

    References
    ----------
    .. [1] LEMMON-SPAN-2006. J. Chem. Eng. Data 51(3), 785-850, 2006
           (bibliographic citation; not read).
    .. [2] COOLPROP-8.1.0. https://github.com/CoolProp/CoolProp
    """
    residual = ResidualHelmholtz(tuple(
        ResidualTerm("exponential", n, t, d, l=el) if el else ResidualTerm("power", n, t, d)
        for n, t, d, el in _TERMS))
    return FluidModel(
        name="nitrous oxide", key="nitrous_oxide", model_kind="reference",
        molar_mass_kg_mol=44.0128e-3, gas_constant_j_mol_k=8.314472,
        t_reduce_k=_CRITICAL_TEMPERATURE_K, rho_reduce_mol_m3=_CRITICAL_DENSITY_MOL_M3,
        t_crit_k=_CRITICAL_TEMPERATURE_K, p_crit_pa=_CRITICAL_PRESSURE_PA,
        t_min_k=182.33, t_max_k=525.0, p_max_pa=50.0e6,
        ideal=IdealHelmholtz(
            a1=-4.4262736272, a2=4.3120475243, log_tau=2.5,
            planck_einstein=((2.1769, 2.839881106229), (1.6145, 7.663478935125356),
                             (0.48393, 17.598216593435))),
        residual=residual,
        ancillary=VaporPressureAncillary(
            _CRITICAL_TEMPERATURE_K, _CRITICAL_PRESSURE_PA,
            ((-24.198485663914695, 1.06), (18.980157921169518, 1.105), (-0.9915637584760082, 1.754),
             (-3.6052256452535647, 4.415), (52.20126113055801, 9.887), (-340.2395463889685, 12.55)),
            "COOLPROP-8.1.0 NitrousOxide pS"),
        # Needed, not only faster: below about 205 K the equation has a second,
        # artificial pressure loop between the phases, and a density scan from
        # the vapor side would stop on it.
        liquid_ancillary=LiquidDensityAncillary(
            _CRITICAL_TEMPERATURE_K, _CRITICAL_DENSITY_MOL_M3,
            ((2.248014962727216, 0.374), (1354.8814407985476, 6.796), (-227009237.43183637, 13.027),
             (312935961.0720787, 13.205), (-139155040.7743576, 14.362), (295107831.0429585, 18.638)),
            "linear", "COOLPROP-8.1.0 NitrousOxide rhoL"),
        references=("LEMMON-SPAN-2006", "COOLPROP-8.1.0"),
        notes=(("Short equation of state; coefficients from the CoolProp fluid file, the paper "
                "was not read."),))


def nitrous_oxide() -> RealFluid:
    """New calculator for nitrous oxide.

    Returns
    -------
    RealFluid
        With its own saturation cache.

    References
    ----------
    .. [1] LEMMON-SPAN-2006. J. Chem. Eng. Data 51(3), 785-850, 2006
           (bibliographic citation; not read).
    """
    return RealFluid(nitrous_oxide_model())
