"""HTTP routes for propellants that boil or are blends: critical flow through a venturi, and mixtures of cryogenic fluids.

The handlers translate JSON to :mod:`rocket_propulsion.thermodynamics.critical_flow` and :mod:`rocket_propulsion.thermodynamics.real_fluids.mixtures`,
which document the equations and their sources. The answers are strict JSON.
"""

from __future__ import annotations

from math import fsum, pi
from typing import Any

from rocket_propulsion.api.aero_routes import _clean, _linspace, _number, _positive, _text
from rocket_propulsion.core.errors import (
    ConvergenceError,
    DomainError,
    InputError,
    RocketPropulsionError,
)
from rocket_propulsion.core.validation import numeric_range_guard
from rocket_propulsion.thermodynamics.critical_flow import CriticalPoint, critical_flow
from rocket_propulsion.thermodynamics.real_fluids import REFERENCE_FLUID_KEYS, reference_fluid
from rocket_propulsion.thermodynamics.real_fluids.mixtures import MIXTURE_COMPONENTS, FluidMixture

#: Default blend in mole fractions: a liquefied natural gas.
_BLEND = {"methane": 0.92, "ethane": 0.05, "propane": 0.02, "nitrogen": 0.01, "oxygen": 0.0}


@numeric_range_guard("throat_diameter_m")
def propellant_critical_flow_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Largest flow of a propellant through a venturi or a short orifice, with two models of boiling [1]_.

    Parameters
    ----------
    payload : dict
        fluid : str, default "oxygen"
            A reference fluid of ``/api/v1/real-fluid``.
        temperature_k, pressure_pa : float, default 110, 2.5e6
            In front of the venturi, at rest.
        throat_diameter_m : float, default 3e-3

    Returns
    -------
    dict
        ``inlet``, ``equilibrium`` and ``delayed_boiling`` with the state of the throat, ``recommended``, ``mass_flow_kg_s`` of the recommended model,
        ``measured_flow_kg_s`` with the range that measured flows of smooth venturis give, and ``curve`` over the inlet pressure.

    References
    ----------
    .. [1] NASA-TP-1484. NASA TP-1484, 1979. https://ntrs.nasa.gov/citations/19790021297
    """
    key = _text(payload, "fluid", "oxygen")
    if key not in REFERENCE_FLUID_KEYS:
        raise InputError(f"fluid must be one of {', '.join(REFERENCE_FLUID_KEYS)}.", field="fluid", details={"supported": list(REFERENCE_FLUID_KEYS)})
    fluid = reference_fluid(key)
    temperature, pressure = _positive(payload, "temperature_k", 110.0), _positive(payload, "pressure_pa", 2.5e6)
    area = 0.25 * pi * _positive(payload, "throat_diameter_m", 3.0e-3) ** 2
    found = critical_flow(fluid, temperature_k=temperature, pressure_pa=pressure)

    def flow(point: CriticalPoint | None) -> float | None:
        return None if point is None else point.mass_flux_kg_m2_s * area

    curve = []
    for share in _linspace(0.4, 2.0, 25):
        try:
            other = critical_flow(fluid, temperature_k=temperature, pressure_pa=share * pressure)
        except RocketPropulsionError:
            continue
        curve.append({"pressure_pa": share * pressure, "equilibrium_kg_s": flow(other.equilibrium), "delayed_boiling_kg_s": flow(other.delayed_boiling)})
    measured = found.measured_range
    return _clean({
        "inlet": {"density_kg_m3": found.density_kg_m3, "enthalpy_j_kg": found.enthalpy_j_kg, "entropy_j_kg_k": found.entropy_j_kg_k,
                  "saturation_pressure_pa": found.saturation_pressure_pa, "saturation_side": found.saturation_side},
        "equilibrium": found.equilibrium, "delayed_boiling": found.delayed_boiling, "recommended": found.recommended,
        "mass_flow_kg_s": flow(found.best), "equilibrium_flow_kg_s": flow(found.equilibrium), "throat_pressure_pa": found.best.pressure_pa,
        "measured_flow_kg_s": None if measured is None else {"median": measured.median * area, "lower": measured.lower * area, "upper": measured.upper * area,
                                                             "coverage": measured.coverage},
        "curve": curve, "warnings": list(found.warnings)})


@numeric_range_guard("pressure_pa")
def fluid_mixture_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Density, properties and boiling of a blend of methane, ethane, propane, nitrogen and oxygen [1]_.

    Parameters
    ----------
    payload : dict
        methane, ethane, propane, nitrogen, oxygen : float, default 0.92, 0.05, 0.02, 0.01, 0
            Mole fractions; they add up to one.
        temperature_k, pressure_pa : float, default 112, 5e5

    Returns
    -------
    dict
        ``state`` of a single phase, or ``split`` with both phases; ``bubble`` and ``dew`` point at this temperature, ``boundary`` with both pressures over the
        temperature, and ``largest_component`` with the density of that substance alone.

    References
    ----------
    .. [1] KUNZ-WAGNER-2012. O. Kunz and W. Wagner, J. Chem. Eng. Data 57, 3032-3091, 2012.
    """
    shares = {key: _number(payload, key, _BLEND[key]) for key in MIXTURE_COMPONENTS}
    for name, value in shares.items():
        if value < 0.0:
            raise DomainError(f"The mole fraction of {name} must not be negative.", field=name)
    if abs(fsum(shares.values()) - 1.0) > 1e-6:
        raise DomainError("The mole fractions must add up to one.", field=max(shares, key=lambda name: shares[name]), details={"sum": fsum(shares.values())})
    blend = FluidMixture(shares)
    temperature, pressure = _positive(payload, "temperature_k", 112.0), _positive(payload, "pressure_pa", 5.0e5)
    warnings: list[Any] = []

    def boundary(at: float) -> dict[str, float | None]:
        row: dict[str, float | None] = {"temperature_k": at}
        for name, method in (("bubble_pa", blend.bubble_point), ("dew_pa", blend.dew_point)):
            try:
                row[name] = method(at).pressure_pa
            except (ConvergenceError, DomainError):
                row[name] = None
        return row

    try:
        split = blend.flash(temperature, pressure) if len(blend.names) > 1 else None
    except DomainError as problem:
        if problem.code != "one_phase":
            raise
        split = None
    state = blend.state_tp(temperature, pressure) if split is None else None
    main = max(shares, key=lambda name: shares[name])
    alone = FluidMixture({main: 1.0}).state_tp(temperature, pressure)
    here = boundary(temperature)
    rows = [boundary(at) for at in _linspace(max(0.8 * temperature, blend.models[blend.names.index(main)].t_min_k), 1.25 * temperature, 13)]
    return _clean({
        "molar_mass_kg_mol": blend.molar_mass_kg_mol, "phase": "two phases" if state is None else state.phase, "state": state, "split": split,
        "bubble_pressure_pa": here["bubble_pa"], "dew_pressure_pa": here["dew_pa"], "boundary": rows,
        "largest_component": {"name": main, "density_kg_m3": alone.density_kg_m3,
                              "density_over_blend": None if state is None else alone.density_kg_m3 / state.density_kg_m3},
        "warnings": warnings})


PROPELLANT_ROUTES = {
    "/api/v1/propellant-critical-flow": propellant_critical_flow_route,
    "/api/v1/fluid-mixture": fluid_mixture_route,
}
