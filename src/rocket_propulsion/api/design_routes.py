"""HTTP routes for the steady design chain (thrust chamber, injector, chamber, tank, budget, feed).

Handlers translate JSON to the calls of :mod:`rocket_propulsion.design`; the
relations and their sources are documented there and in
``docs/DESIGN_CHAIN.md``. Every numeric input is required unless it is an
optional statement (an ullage form, a sizing mode, an envelope, a viscosity
that may be unknown, a tank pressure to compare); none has a default value.
Responses are strict JSON.

References
----------
.. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
       Elements", 9th ed., Wiley, 2017.
.. [2] ROCKETFORGE-2026. C. Eray, RocketForge, MIT licence, commit 5e769dc.
       https://github.com/halici21/rocketforge
"""

from __future__ import annotations

from math import isfinite
from typing import Any

from rocket_propulsion.api.aero_routes import _clean
from rocket_propulsion.api.combustion_dynamics_routes import _chamber_state
from rocket_propulsion.core.errors import InputError
from rocket_propulsion.core.validation import numeric_range_guard
from rocket_propulsion.design import (
    CHAMBER_GEOMETRY_METADATA,
    FEED_NETWORK_METADATA,
    INJECTOR_ORIFICE_METADATA,
    PROPELLANT_BUDGET_METADATA,
    TANK_GEOMETRY_METADATA,
    THRUST_CHAMBER_METADATA,
    FeedComponent,
    ResidualStatement,
    StatedTerm,
    close_feed_pressure,
    propellant_budget,
    size_cylindrical_conical_chamber,
    size_cylindrical_tank,
    size_injector_orifice,
    size_spherical_tank,
    size_thrust_chamber,
    solve_feed_line,
    split_by_hole_count,
    split_by_hole_diameter,
    tank_volumes,
)
from rocket_propulsion.design.feed_network import COMPONENT_FIELDS
from rocket_propulsion.injection.injected_state import PROPELLANT_FLUIDS, injected_state
from rocket_propulsion.thermochemistry import (
    get_propellant_pair,
    reactants_for_mass_ratio,
    solve_rocket_performance,
)


def _number(payload: dict[str, Any], key: str) -> float:
    """Read a required finite number; there is no default."""
    raw = payload.get(key)
    if raw is None or raw == "":
        raise InputError(f"Missing required field: {key}.", code="missing_field", field=key)
    if isinstance(raw, bool):
        raise InputError(f"Field {key} must be a number.", field=key)
    try:
        value = float(raw)
    except (TypeError, ValueError, OverflowError) as error:
        raise InputError(f"Field {key} must be a number.", field=key) from error
    if not isfinite(value):
        raise InputError(f"Field {key} must be finite.", field=key)
    return value


def _optional_number(payload: dict[str, Any], key: str) -> float | None:
    """Read an optional statement; ``None`` or an empty string means not stated."""
    if payload.get(key) in (None, ""):
        return None
    return _number(payload, key)


def _text(payload: dict[str, Any], key: str) -> str:
    """Read a required non-empty string."""
    raw = payload.get(key)
    if not isinstance(raw, str) or not raw.strip():
        raise InputError(f"Field {key} must be a non-empty string.", field=key)
    return raw.strip()


def _object(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError(f"Field {field} must be an object.", field=field)
    return value


def _list(value: Any, field: str) -> list[Any]:
    if not isinstance(value, list):
        raise InputError(f"Field {field} must be a list.", field=field)
    return value


def _term(value: Any, field: str) -> StatedTerm:
    """Build a :class:`StatedTerm` from ``{key, status, value?, reason?}``."""
    item = _object(value, field)
    unknown = set(item) - {"key", "status", "value", "reason"}
    if unknown:
        raise InputError(f"Field {field} has unknown keys {sorted(unknown)}.", field=field)
    reason = item.get("reason", "")
    if not isinstance(reason, str):
        raise InputError(f"Field {field}.reason must be text.", field=field)
    return StatedTerm(key=_text(item, "key"), status=_text(item, "status"),  # type: ignore[arg-type]
                      value=_optional_number(item, "value"), reason=reason)


def _terms(value: Any, field: str) -> list[StatedTerm]:
    return [_term(item, f"{field}[{index}]") for index, item in enumerate(_list(value, field))]


@numeric_range_guard("chamber_pressure_pa")
def thrust_chamber_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Flows, throat, chamber and propellant states for a vacuum thrust or a mass flow [1]_.

    The ideal performance is the shifting-equilibrium solution of
    ``/api/v1/rocket-performance``.

    Parameters
    ----------
    payload : dict
        propellant_pair : str
            Preset key.
        chamber_pressure_pa, oxidizer_fuel_ratio, area_ratio : float
        vacuum_thrust_n, mass_flow_kg_s : float
            Exactly one.
        characteristic_velocity_efficiency, thrust_coefficient_efficiency : float
        contraction_ratio, characteristic_length_m, convergent_half_angle_deg : float
        element_count : int
            Injector elements that share both flows equally.
        oxidizer_temperature_k, fuel_temperature_k : float, optional
            Propellants at the injector. Left out, or for a propellant without
            an equation of state, its state is null.

    Returns
    -------
    dict
        ``chamber`` (flows and geometry), ``ideal`` performance, the combustion
        ``gas`` with the combustion efficiency applied to its sound speed,
        ``propellants`` and ``warnings``.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017.
    """
    pair = get_propellant_pair(_text(payload, "propellant_pair"))
    pressure = _number(payload, "chamber_pressure_pa")
    ratio = _number(payload, "oxidizer_fuel_ratio")
    count = _number(payload, "element_count")
    if not count.is_integer() or not 1 <= count <= 100000:
        raise InputError("Field element_count must be a whole number from 1 to 100000.", field="element_count")
    ideal = solve_rocket_performance(reactants=reactants_for_mass_ratio(pair, ratio), chamber_pressure_pa=pressure,
                                     area_ratios=(_number(payload, "area_ratio"),))
    combustion = _number(payload, "characteristic_velocity_efficiency")
    chamber = size_thrust_chamber(
        chamber_pressure_pa=pressure, oxidizer_fuel_ratio=ratio,
        characteristic_velocity_m_s=ideal.characteristic_velocity_m_s,
        vacuum_specific_impulse_s=ideal.exits[0].vacuum_specific_impulse_s,
        characteristic_velocity_efficiency=combustion,
        thrust_coefficient_efficiency=_number(payload, "thrust_coefficient_efficiency"),
        contraction_ratio=_number(payload, "contraction_ratio"),
        characteristic_length_m=_number(payload, "characteristic_length_m"),
        convergent_half_angle_deg=_number(payload, "convergent_half_angle_deg"),
        vacuum_thrust_n=_optional_number(payload, "vacuum_thrust_n"),
        mass_flow_kg_s=_optional_number(payload, "mass_flow_kg_s"))
    gas = _chamber_state(pair.key, pressure, ratio)
    # c* is proportional to the sound speed at a given exponent, so a loss of c* is one of the sound speed.
    speed = combustion * gas["sound_speed_m_s"]
    oxidizer, fuel = PROPELLANT_FLUIDS[pair.key]
    propellants = {}
    for name, fluid, temperature, flow in (
            ("oxidizer", oxidizer, _optional_number(payload, "oxidizer_temperature_k"), chamber.oxidizer_flow_kg_s),
            ("fuel", fuel, _optional_number(payload, "fuel_temperature_k"), chamber.fuel_flow_kg_s)):
        propellants[name] = {
            "fluid": fluid, "mass_flow_kg_s": flow, "element_mass_flow_kg_s": flow / count,
            "state": None if fluid is None or temperature is None else injected_state(
                fluid, temperature_k=temperature, pressure_pa=pressure)}
    return _clean({
        "chamber": chamber, "ideal": {"characteristic_velocity_m_s": ideal.characteristic_velocity_m_s,
                                      "vacuum_specific_impulse_s": ideal.exits[0].vacuum_specific_impulse_s},
        "gas": {"temperature_k": gas["temperature_k"], "gamma": gas["gamma"], "sound_speed_m_s": speed,
                "density_kg_m3": gas["gamma"] * pressure / speed ** 2},
        "propellants": propellants, "warnings": list(chamber.warnings)})


def injector_orifice_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Size one branch's injector orifice and, if asked, split it into holes [1]_.

    Parameters
    ----------
    payload : dict
        mass_flow_kg_s, density_kg_m3, pressure_drop_pa, discharge_coefficient : float
            Required.
        hole_count : int, optional
            Whole number of equal holes.
        hole_diameter_m : float, optional
            Hole diameter; exclusive with ``hole_count``.

    Returns
    -------
    dict
        ``sizing`` and ``holes`` (``None`` when no split is asked).

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Sec. 8.1.
    """

    sizing = size_injector_orifice(
        mass_flow_kg_s=_number(payload, "mass_flow_kg_s"),
        density_kg_m3=_number(payload, "density_kg_m3"),
        pressure_drop_pa=_number(payload, "pressure_drop_pa"),
        discharge_coefficient=_number(payload, "discharge_coefficient"),
    )
    count = _optional_number(payload, "hole_count")
    diameter = _optional_number(payload, "hole_diameter_m")
    if count is not None and diameter is not None:
        raise InputError("State at most one of hole_count and hole_diameter_m.", field="hole_count")
    holes = None
    if count is not None:
        if not count.is_integer():
            raise InputError("Field hole_count must be an integer.", field="hole_count")
        holes = split_by_hole_count(sizing, int(count))
    elif diameter is not None:
        holes = split_by_hole_diameter(sizing, diameter)
    return _clean({"sizing": sizing, "holes": holes,
                   "warnings": list(holes.warnings) if holes is not None else []})


def chamber_geometry_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Size a cylindrical chamber with a conical convergent from L* [1]_.

    Parameters
    ----------
    payload : dict
        throat_area_m2, characteristic_length_m, contraction_ratio,
        convergent_half_angle_deg : float
            Required.

    Returns
    -------
    dict
        ``geometry`` and ``warnings``.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Sec. 8.2.
    """

    geometry = size_cylindrical_conical_chamber(
        throat_area_m2=_number(payload, "throat_area_m2"),
        characteristic_length_m=_number(payload, "characteristic_length_m"),
        contraction_ratio=_number(payload, "contraction_ratio"),
        convergent_half_angle_deg=_number(payload, "convergent_half_angle_deg"),
    )
    return _clean({"geometry": geometry, "warnings": list(geometry.warnings)})


def tank_geometry_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Tank volume from the liquid load and ullage, then its geometry [1]_.

    Parameters
    ----------
    payload : dict
        shape : {"sphere", "cylinder"}
            Required.
        liquid_mass_kg, density_kg_m3 : float
            Required.
        ullage_fraction, ullage_volume_m3 : float
            Exactly one.
        dome_height_ratio : float
            Required for a cylinder (1 for hemispherical domes).
        diameter_m, total_length_m : float
            Exactly one for a cylinder; neither for a sphere.
        envelope_diameter_m, envelope_length_m : float, optional
            Limits checked against the result.

    Returns
    -------
    dict
        ``volumes`` and ``geometry``.

    References
    ----------
    .. [1] ROCKETFORGE-2026. C. Eray, RocketForge, MIT licence, commit
           5e769dc. https://github.com/halici21/rocketforge
    """

    shape = _text(payload, "shape")
    if shape not in ("sphere", "cylinder"):
        raise InputError("Field shape must be sphere or cylinder.", field="shape")
    volumes = tank_volumes(
        liquid_mass_kg=_number(payload, "liquid_mass_kg"),
        density_kg_m3=_number(payload, "density_kg_m3"),
        ullage_fraction=_optional_number(payload, "ullage_fraction"),
        ullage_volume_m3=_optional_number(payload, "ullage_volume_m3"),
    )
    diameter = _optional_number(payload, "diameter_m")
    length = _optional_number(payload, "total_length_m")
    envelope_diameter = _optional_number(payload, "envelope_diameter_m")
    if shape == "sphere":
        for key, value in (("diameter_m", diameter), ("total_length_m", length),
                           ("dome_height_ratio", _optional_number(payload, "dome_height_ratio")),
                           ("envelope_length_m", _optional_number(payload, "envelope_length_m"))):
            if value is not None:
                raise InputError(f"A sphere is fixed by its volume; {key} does not apply.",
                                 field=key)
        geometry = size_spherical_tank(volume_m3=volumes.tank_volume_m3,
                                       envelope_diameter_m=envelope_diameter)
    else:
        geometry = size_cylindrical_tank(
            volume_m3=volumes.tank_volume_m3,
            dome_height_ratio=_number(payload, "dome_height_ratio"),
            diameter_m=diameter, total_length_m=length,
            envelope_diameter_m=envelope_diameter,
            envelope_length_m=_optional_number(payload, "envelope_length_m"))
    return _clean({"volumes": volumes, "geometry": geometry})


def propellant_budget_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Usable, reserve, residual and loaded propellant of one branch [1]_.

    Parameters
    ----------
    payload : dict
        mass_flow_kg_s, burn_time_s : float
            Required.
        reserve, boiloff : object
            ``{"key", "status", "value"?, "reason"?}`` with status
            ``resolved``, ``not_applicable`` or ``unresolved``.
        allowances : list of object
            Same shape; may be empty.
        residual : object
            ``{"mode", "expulsion_efficiency"?, "terms"?, "reason"?}``.

    Returns
    -------
    dict
        ``budget``.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Secs. 6.2 and 11.1.
    """

    mass_flow = _number(payload, "mass_flow_kg_s")
    burn_time = _number(payload, "burn_time_s")
    raw = _object(payload.get("residual"), "residual")
    unknown = set(raw) - {"mode", "expulsion_efficiency", "terms", "reason"}
    if unknown:
        raise InputError(f"Field residual has unknown keys {sorted(unknown)}.", field="residual")
    reason = raw.get("reason", "")
    if not isinstance(reason, str):
        raise InputError("Field residual.reason must be text.", field="residual")
    residual = ResidualStatement(
        mode=_text(raw, "mode"),  # type: ignore[arg-type]
        expulsion_efficiency=_optional_number(raw, "expulsion_efficiency"),
        terms=tuple(_terms(raw.get("terms", []), "residual.terms")), reason=reason)
    budget = propellant_budget(
        mass_flow_kg_s=mass_flow, burn_time_s=burn_time,
        reserve=_term(payload.get("reserve"), "reserve"),
        allowances=_terms(payload.get("allowances"), "allowances"),
        residual=residual,
        boiloff=_term(payload.get("boiloff"), "boiloff"),
    )
    return _clean({"budget": budget})


def _component(value: Any, field: str) -> FeedComponent:
    item = _object(value, field)
    kind = _text(item, "kind")
    if kind not in COMPONENT_FIELDS:
        raise InputError(f"Field {field}.kind is not a known component kind.", field=field,
                         details={"supported": sorted(COMPONENT_FIELDS)})
    allowed = {"kind", "label", "reason", *COMPONENT_FIELDS[kind]}
    unknown = set(item) - allowed
    if unknown:
        raise InputError(f"A {kind} component does not state {sorted(unknown)}.", field=field)
    label, reason = item.get("label", ""), item.get("reason", "")
    if not isinstance(label, str) or not isinstance(reason, str):
        raise InputError(f"Field {field} label and reason must be text.", field=field)
    values = {name: _number(item, name) for name in COMPONENT_FIELDS[kind]}
    return FeedComponent(
        kind=kind, label=label, reason=reason, length_m=values.get("length_m"),
        diameter_m=values.get("diameter_m"), roughness_m=values.get("roughness_m"),
        loss_coefficient=values.get("loss_coefficient"),
        pressure_drop_pa=values.get("pressure_drop_pa"), rise_m=values.get("rise_m"),
        acceleration_m_s2=values.get("acceleration_m_s2"))


def feed_network_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Series feed-line drops closed against the injector pressure ledger [1]_.

    Parameters
    ----------
    payload : dict
        mass_flow_kg_s, density_kg_m3 : float
            Required.
        viscosity_pa_s : float, optional
            Absent or null states that it is unknown; pipes are then
            unresolved.
        components : list of object
            ``{"kind", "label"?, "reason"?, ...}`` with exactly the inputs of
            the kind (see ``design.feed_network.COMPONENT_FIELDS``).
        chamber_pressure_pa, injector_pressure_drop_pa : float
            Required.
        ledger : list of object
            Terms downstream of the injector inlet; may be empty.
        tank_pressure_pa : float, optional
            Available tank-outlet pressure to compare.

    Returns
    -------
    dict
        ``feed`` and ``closure``.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Secs. 10.4 and 11.5.
    """

    mass_flow = _number(payload, "mass_flow_kg_s")
    density = _number(payload, "density_kg_m3")
    viscosity = _optional_number(payload, "viscosity_pa_s")
    chamber = _number(payload, "chamber_pressure_pa")
    injector = _number(payload, "injector_pressure_drop_pa")
    tank = _optional_number(payload, "tank_pressure_pa")
    components = [_component(item, f"components[{index}]")
                  for index, item in enumerate(_list(payload.get("components"), "components"))]
    ledger = _terms(payload.get("ledger"), "ledger")
    feed = solve_feed_line(mass_flow_kg_s=mass_flow, density_kg_m3=density,
                           viscosity_pa_s=viscosity, components=components)
    closure = close_feed_pressure(feed=feed, chamber_pressure_pa=chamber,
                                  injector_pressure_drop_pa=injector, ledger=ledger,
                                  tank_pressure_pa=tank)
    return _clean({"feed": feed, "closure": closure})


DESIGN_ROUTES = {
    "/api/v1/design/thrust-chamber": thrust_chamber_route,
    "/api/v1/design/injector-orifice": injector_orifice_route,
    "/api/v1/design/chamber-geometry": chamber_geometry_route,
    "/api/v1/design/tank-geometry": tank_geometry_route,
    "/api/v1/design/propellant-budget": propellant_budget_route,
    "/api/v1/design/feed-network": feed_network_route,
}

DESIGN_ROUTE_METADATA = {
    "/api/v1/design/thrust-chamber": THRUST_CHAMBER_METADATA,
    "/api/v1/design/injector-orifice": INJECTOR_ORIFICE_METADATA,
    "/api/v1/design/chamber-geometry": CHAMBER_GEOMETRY_METADATA,
    "/api/v1/design/tank-geometry": TANK_GEOMETRY_METADATA,
    "/api/v1/design/propellant-budget": PROPELLANT_BUDGET_METADATA,
    "/api/v1/design/feed-network": FEED_NETWORK_METADATA,
}
