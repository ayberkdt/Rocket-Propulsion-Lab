"""HTTP route for the balance of a closed expander engine.

The handler translates JSON to :mod:`rocket_propulsion.design.expander_engine`, which documents the equations; ``docs/ENGINE_BALANCE.md`` shows the comparison with a
fired engine. The answer is strict JSON.
"""

from __future__ import annotations

from math import pi
from typing import Any

from rocket_propulsion.api.acoustics_routes import _table
from rocket_propulsion.api.aero_routes import _clean, _integer, _number, _positive
from rocket_propulsion.core.errors import RocketPropulsionError, fields_named
from rocket_propulsion.core.validation import numeric_range_guard
from rocket_propulsion.design.expander_engine import (
    EngineBalance,
    ExpanderEngine,
    FlowLine,
    PumpMap,
    TurbineMap,
    balance_expander_engine,
)
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

#: Characteristics of the invented engine of the guide: flow coefficient or velocity ratio, and value.
_MAPS: dict[str, list[list[float]]] = {
    "fuel_pump_head": [[0.02, 0.60], [0.06, 0.54]], "fuel_pump_efficiency": [[0.02, 0.50], [0.04, 0.60], [0.06, 0.58]],
    "oxidizer_pump_head": [[0.04, 0.52], [0.10, 0.44]], "oxidizer_pump_efficiency": [[0.04, 0.52], [0.07, 0.64], [0.10, 0.60]],
    "turbine_efficiency": [[0.2, 0.52], [0.45, 0.73], [0.6, 0.72]],
}


@numeric_range_guard("chamber_pressure_pa")
def expander_engine_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Speed, pressures and bypass flow of a closed expander engine with one shaft from the characteristics of its parts [1]_.

    Parameters
    ----------
    payload : dict
        chamber_pressure_pa, fuel_flow_kg_s, oxidizer_flow_kg_s : float, default 3.28e6, 2.76, 13.9
        fuel_tank_temperature_k, fuel_tank_pressure_pa, oxidizer_tank_temperature_k, oxidizer_tank_pressure_pa : float, default 21.4, 1.9e5, 97, 2.9e5
        jacket_heat_w, jacket_pressure_drop_pa : float, default 8.142e6, 1.5e6
        fuel_stages : int, default 2; oxidizer_speed_ratio : float, default 0.4
        fuel_tip_radius_m, fuel_exit_width_m, oxidizer_tip_radius_m, oxidizer_exit_width_m : float, default 0.09, 5.9e-3, 0.064, 5.8e-3
        fuel_pump_head, fuel_pump_efficiency, oxidizer_pump_head, oxidizer_pump_efficiency : list of [flow coefficient, value]
        turbine_mean_radius_m, turbine_area_m2 : float, default 0.075, 7.4e-4; turbine_stages : int, default 2
        turbine_efficiency : list of [velocity ratio, value]
        fuel_line_drop_pa, turbine_exit_drop_pa, fuel_injector_drop_pa, oxidizer_injector_drop_pa : float, default 2.8e5, 2.9e5, 4.3e5, 4.4e5
            At the given flows and the usual densities of 68, 4.6, 4.4 and 1090 kg/m^3.

    Returns
    -------
    dict
        ``balance`` with speed, powers, turbine and bypass, ``stations`` along both propellants, and ``curve`` over the heat of the jacket.

    References
    ----------
    .. [1] NASA-TM-107318-BINDER. NASA TM-107318, 1997. https://ntrs.nasa.gov/citations/19970010379
    """
    maps = {name: list(zip(*_table(payload if name in payload else _MAPS, name, ("place", "value")), strict=True)) for name in _MAPS}
    fuel_flow, oxidizer_flow = _positive(payload, "fuel_flow_kg_s", 2.76), _positive(payload, "oxidizer_flow_kg_s", 13.9)
    fuel_radius, oxidizer_radius = _positive(payload, "fuel_tip_radius_m", 0.09), _positive(payload, "oxidizer_tip_radius_m", 0.064)
    with fields_named({"head": "fuel_pump_head", "efficiency": "fuel_pump_efficiency"}):
        fuel = PumpMap(fuel_radius, 2.0 * pi * _positive(payload, "fuel_exit_width_m", 5.9e-3) * fuel_radius**2, maps["fuel_pump_head"], maps["fuel_pump_efficiency"])
    with fields_named({"head": "oxidizer_pump_head", "efficiency": "oxidizer_pump_efficiency"}):
        oxidizer = PumpMap(oxidizer_radius, 2.0 * pi * _positive(payload, "oxidizer_exit_width_m", 5.8e-3) * oxidizer_radius**2, maps["oxidizer_pump_head"],
                           maps["oxidizer_pump_efficiency"])
    area = _positive(payload, "turbine_area_m2", 7.4e-4)
    with fields_named({"efficiency": "turbine_efficiency"}):
        turbine = TurbineMap(_positive(payload, "turbine_mean_radius_m", 0.075), maps["turbine_efficiency"], [(1.0, [(0.0, area), (2.0, area)])],
                             _integer(payload, "turbine_stages", 2, 1, 6))

    def line(drop: float, flow: float, density: float) -> FlowLine:
        return FlowLine.from_point(drop, flow, density) if drop else FlowLine()

    engine = ExpanderEngine(
        (fuel,) * _integer(payload, "fuel_stages", 2, 1, 6), (oxidizer,), turbine, oxidizer_speed_ratio=_positive(payload, "oxidizer_speed_ratio", 0.4),
        pump_to_jacket=line(_number(payload, "fuel_line_drop_pa", 2.8e5), fuel_flow, 68.0),
        turbine_to_injector=line(_number(payload, "turbine_exit_drop_pa", 2.9e5), fuel_flow, 4.6),
        fuel_injector=line(_number(payload, "fuel_injector_drop_pa", 4.3e5), fuel_flow, 4.4),
        oxidizer_injector=line(_number(payload, "oxidizer_injector_drop_pa", 4.4e5), oxidizer_flow, 1090.0))
    heat, drop = _positive(payload, "jacket_heat_w", 8.142e6), _positive(payload, "jacket_pressure_drop_pa", 1.5e6)
    chamber = _positive(payload, "chamber_pressure_pa", 3.28e6)
    tanks = {"fuel_tank": (_positive(payload, "fuel_tank_temperature_k", 21.4), _positive(payload, "fuel_tank_pressure_pa", 1.9e5)),
             "oxidizer_tank": (_positive(payload, "oxidizer_tank_temperature_k", 97.0), _positive(payload, "oxidizer_tank_pressure_pa", 2.9e5))}
    for role, fluid in (("fuel", engine.fuel), ("oxidizer", engine.oxidizer)):
        with fields_named({"temperature_k": f"{role}_tank_temperature_k", "pressure_pa": f"{role}_tank_pressure_pa"}):
            reference_fluid(fluid).state_tp(*tanks[f"{role}_tank"])

    def balanced(share: float) -> EngineBalance:
        return balance_expander_engine(engine, chamber_pressure_pa=chamber, fuel_flow_kg_s=fuel_flow, oxidizer_flow_kg_s=oxidizer_flow, **tanks,
                                       jacket=lambda flow, *_: (share * heat / flow, drop))

    found = balanced(1.0)
    curve = []
    for share in (0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3):
        try:
            other = found if share == 1.0 else balanced(share)
        except RocketPropulsionError:
            continue
        curve.append({"heat_w": share * heat, "speed_rpm": other.shaft_speed_rad_s * 30.0 / pi, "bypass_share": other.bypass_flow_kg_s / fuel_flow,
                      "fuel_pump_pressure_pa": other.stations["fuel pump discharge"].pressure_pa})
    balance = {name: getattr(found, name) for name in (
        "shaft_speed_rad_s", "oxidizer_speed_rad_s", "fuel_pump_power_w", "oxidizer_pump_power_w", "turbine_power_w", "turbine_pressure_ratio", "turbine_velocity_ratio",
        "turbine_efficiency", "turbine_flow_kg_s", "bypass_flow_kg_s", "control_valve_drop_pa")}
    return _clean({"balance": {**balance, "speed_rpm": found.shaft_speed_rad_s * 30.0 / pi, "bypass_share": found.bypass_flow_kg_s / fuel_flow},
                   "stations": [{"name": name, "mass_flow_kg_s": item.mass_flow_kg_s, "pressure_pa": item.pressure_pa, "temperature_k": item.temperature_k}
                                for name, item in found.stations.items()],
                   "curve": curve, "warnings": list(found.warnings)})


ENGINE_ROUTES = {"/api/v1/expander-engine": expander_engine_route}
