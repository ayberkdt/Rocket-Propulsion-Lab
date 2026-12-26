"""HTTP route for hydrogen flames in a fluctuating mixture: equilibrium, a flamelet with finite reaction rates, and their averages.

The handler translates JSON to :mod:`rocket_propulsion.thermochemistry.flamelets` and :mod:`rocket_propulsion.thermochemistry.presumed_pdf`, which document
the equations and their sources; ``docs/TURBULENT_COMBUSTION.md`` shows what they were compared with. The answer is strict JSON.
"""

from __future__ import annotations

from typing import Any

from rocket_propulsion.api.aero_routes import _clean, _linspace, _number, _positive, _text
from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.validation import numeric_range_guard
from rocket_propulsion.thermochemistry.flamelets import (
    GasStreams,
    equilibrium_profile,
    extinction,
    flamelet,
    mixed_profile,
)
from rocket_propulsion.thermochemistry.presumed_pdf import MixtureDistribution

#: Mole fractions of the oxidizers that a request can name.
OXIDIZERS = {"oxygen": {"O2": 1.0}, "air": {"O2": 0.21, "N2": 0.79}, "vitiated_air": {"O2": 0.201, "N2": 0.544, "H2O": 0.255}}


@numeric_range_guard("pressure_pa")
def fluctuating_flame_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Temperature and composition of a hydrogen flame over the mixture fraction, and their means for a fluctuating mixture [1]_.

    Parameters
    ----------
    payload : dict
        oxidizer : {"oxygen", "air", "vitiated_air"}, default "oxygen"
        fuel_temperature_k, oxidizer_temperature_k : float, default 300, 300
        pressure_pa : float, default 7e6
        dissipation_1_s : float, default 1000
            Scalar dissipation rate at the stoichiometric mixture; zero leaves the flamelet out.
        mixture_ratio : float, default 6
            Oxidizer over hydrogen by mass, the mean of the mixture.
        standard_deviation : float, default 0.03
            Of the mixture fraction, the mass of hydrogen over all.
        find_extinction : {"true", "false"}, default "false"
            Look for the largest dissipation rate of a burning flamelet; takes about ten seconds.

    Returns
    -------
    dict
        ``profile`` over the mixture fraction, ``mean`` with averages over the fluctuation beside the values ``at_the_mean`` mixture, ``distribution``,
        ``stoichiometric_mixture_fraction`` and ``extinction``.

    References
    ----------
    .. [1] PETERS-1984-FLAMELETS. N. Peters, Progress in Energy and Combustion Science 10, 319-339, 1984.
    """
    name = _text(payload, "oxidizer", "oxygen")
    if name not in OXIDIZERS:
        raise InputError(f"oxidizer must be one of {', '.join(OXIDIZERS)}.", field="oxidizer", details={"supported": list(OXIDIZERS)})
    asked = _text(payload, "find_extinction", "false").lower()
    if asked not in ("true", "false"):
        raise InputError("find_extinction must be true or false.", field="find_extinction")
    streams = GasStreams({"H2": 1.0}, _positive(payload, "fuel_temperature_k", 300.0), OXIDIZERS[name], _positive(payload, "oxidizer_temperature_k", 300.0),
                         _positive(payload, "pressure_pa", 7.0e6))
    dissipation = _number(payload, "dissipation_1_s", 1000.0)
    if dissipation < 0.0:
        raise DomainError("The dissipation rate must not be negative.", field="dissipation_1_s")
    mean = 1.0 / (1.0 + _positive(payload, "mixture_ratio", 6.0))
    deviation = _number(payload, "standard_deviation", 0.03)
    if deviation < 0.0:
        raise DomainError("The standard deviation must not be negative.", field="standard_deviation")
    distribution = MixtureDistribution(mean, deviation**2)
    warnings: list[WarningMessage] = []
    burning = None
    if dissipation > 0.0:
        try:
            burning = flamelet(streams, dissipation)
            warnings.extend(burning.warnings)
        except ConvergenceError as problem:
            if problem.code != "flame_out":
                raise
            warnings.append(WarningMessage("flame_out", f"No steady flame burns at {dissipation:g} 1/s; the averages are those of equilibrium.", "warning", "dissipation_1_s"))
    places = list(burning.mixture_fractions) if burning is not None else None
    settled, cold = equilibrium_profile(streams, places), mixed_profile(streams, places)
    profiles = {"unreacted": cold, "equilibrium": settled} | ({} if burning is None else {"flamelet": burning})
    rows = [{"mixture_fraction": z, **{f"{kind}_k": profile.temperatures_k[k] for kind, profile in profiles.items()},
             **{f"{kind}_water": profile.mole_fractions("H2O")[k] for kind, profile in profiles.items()}} for k, z in enumerate(settled.mixture_fractions)]
    still = MixtureDistribution(mean, 0.0)
    means = {kind: {"temperature_k": profile.average(distribution)["temperature_k"], "water": profile.average(distribution)["H2O"],
                    "temperature_at_the_mean_k": profile.average(still)["temperature_k"]} for kind, profile in profiles.items()}
    end = None
    if asked == "true":
        try:
            found = extinction(streams)
            end = {"dissipation_1_s": found.stoichiometric_dissipation_1_s, "temperature_k": found.temperature_k,
                   "states": [{"dissipation_1_s": value, "temperature_k": temperature} for value, temperature in found.states]}
        except ConvergenceError as problem:
            if problem.code != "no_extinction":
                raise
            warnings.append(WarningMessage(problem.code, problem.message, "info", "oxidizer_temperature_k"))
    grid = _linspace(0.0, min(1.0, mean + 6.0 * max(deviation, 0.005)), 61)
    shares = [distribution.probability_below(z) for z in grid]
    density = [{"mixture_fraction": 0.5 * (a + b), "probability_density": (q - p) / (b - a)} for a, b, p, q in zip(grid, grid[1:], shares, shares[1:], strict=False)]
    return _clean({
        "stoichiometric_mixture_fraction": streams.stoichiometric_mixture_fraction, "mean_mixture_fraction": mean, "segregation": distribution.segregation,
        "profile": rows, "mean": means, "highest": {kind: profile.highest_temperature_k for kind, profile in profiles.items()}, "distribution": density,
        "extinction": end, "warnings": warnings})


FLAME_ROUTES = {"/api/v1/fluctuating-flame": fluctuating_flame_route}
