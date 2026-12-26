"""HTTP route for Pogo: structure, feed lines, pumps and engine of a launch vehicle in one loop.

The handler translates JSON to :mod:`rocket_propulsion.acoustics.pogo`, which documents the equations and their source;
``docs/POGO.md`` shows what they were compared with. The answer is strict JSON.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import replace
from math import log10, pi
from typing import Any

from rocket_propulsion.acoustics import pogo
from rocket_propulsion.api.aero_routes import _clean, _linspace, _number
from rocket_propulsion.core.errors import DomainError, fields_named
from rocket_propulsion.core.metadata import WarningMessage

#: Fields of the request with their defaults. The vehicle is invented, as in the guide.
_NUMBERS = {
    "structural_frequency_hz": 12.7, "modal_mass_kg": 4.0e4, "structural_damping_ratio": 0.01, "thrust_per_pressure_m2": 0.45,
    "chamber_time_constant_s": 0.002, "accumulator_heat_capacity_ratio": 1.4,
    "oxidizer_density_kg_m3": 1140.0, "oxidizer_line_area_m2": 0.12, "oxidizer_line_length_m": 6.0, "oxidizer_line_sound_speed_m_s": 650.0,
    "oxidizer_liquid_level_m": 3.0, "oxidizer_pump_gain": 2.0, "oxidizer_resistance_pa_s_m3": 2.0e6, "oxidizer_inertance_kg_m4": 2.0e4,
    "oxidizer_cavitation_compliance_m3_pa": 2.0e-9, "oxidizer_chamber_resistance_pa_s_m3": 2.0e6, "oxidizer_mass_flow_gain_s": 0.0,
    "oxidizer_pump_shape": 1.0, "oxidizer_liquid_shape": 0.8, "oxidizer_accumulator_volume_m3": 0.0, "oxidizer_accumulator_pressure_pa": 4.0e5,
    "fuel_density_kg_m3": 810.0, "fuel_line_area_m2": 0.08, "fuel_line_length_m": 2.0, "fuel_line_sound_speed_m_s": 900.0,
    "fuel_liquid_level_m": 4.0, "fuel_pump_gain": 1.3, "fuel_resistance_pa_s_m3": 6.0e6, "fuel_inertance_kg_m4": 9.0e4,
    "fuel_cavitation_compliance_m3_pa": 1.0e-9, "fuel_chamber_resistance_pa_s_m3": 1.5e6, "fuel_mass_flow_gain_s": 0.0,
    "fuel_pump_shape": 0.9, "fuel_liquid_shape": -0.3, "fuel_accumulator_volume_m3": 0.0, "fuel_accumulator_pressure_pa": 4.0e5,
}
_ROLES = ("oxidizer", "fuel")
#: Fields of a feed system that the library knows by the same name.
_LINE = ("density_kg_m3", "line_area_m2", "line_length_m", "liquid_level_m", "pump_gain", "resistance_pa_s_m3", "inertance_kg_m4",
         "cavitation_compliance_m3_pa", "chamber_resistance_pa_s_m3", "mass_flow_gain_s")


def _of(role: str) -> AbstractContextManager[None]:
    """Errors of the library with the field names of this request."""
    names = {name: f"{role}_{name}" for name in _LINE}
    names |= {"sound_speed_m_s": f"{role}_line_sound_speed_m_s", "volume_m3": f"{role}_accumulator_volume_m3",
              "pressure_pa": f"{role}_accumulator_pressure_pa", "heat_capacity_ratio": "accumulator_heat_capacity_ratio"}
    return fields_named(names, prefix=f"{role.capitalize()}: ")


def _feed(role: str, values: dict[str, float]) -> pogo.FeedSystem:
    """Tank, line and pump of one propellant."""
    speed = values[f"{role}_line_sound_speed_m_s"]
    with _of(role):
        return pogo.FeedSystem(name=role, sound_speed_m_s=speed if speed != 0.0 else None,
                               **{name: values[f"{role}_{name}"] for name in _LINE})  # type: ignore[arg-type]


def pogo_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Growth of the oscillations of a vehicle with two feed systems, and what an accumulator does to it [1]_.

    Parameters
    ----------
    payload : dict
        structural_frequency_hz, modal_mass_kg, structural_damping_ratio : float, default 12.7, 4e4, 0.01
        thrust_per_pressure_m2, chamber_time_constant_s : float, default 0.45, 0.002
        accumulator_heat_capacity_ratio : float, default 1.4
        and for each of ``oxidizer_`` and ``fuel_``:
            density_kg_m3, line_area_m2, line_length_m, line_sound_speed_m_s, liquid_level_m, pump_gain, resistance_pa_s_m3,
            inertance_kg_m4, cavitation_compliance_m3_pa, chamber_resistance_pa_s_m3 : float
                A sound speed of zero lets the liquid of the line move as one mass.
            mass_flow_gain_s : float, default 0
            pump_shape, liquid_shape : float
                Amplitude of the pump and of the liquid in the tank over that of the gimbal point.
            accumulator_volume_m3, accumulator_pressure_pa : float, default 0, 4e5
                Gas at the pump inlet; none with a volume of zero.

    Returns
    -------
    dict
        ``modes`` in a window from half to twice the frequency of the structure, ``worst``, ``margin`` with the damping that the roots
        ask for and that of the first-order rule, ``accumulator_curves`` and ``frequency_curve`` with the growth rate of the worst mode.

    References
    ----------
    .. [1] NASA-TN-D-5394. Lewis, NASA TN D-5394, 1969. https://ntrs.nasa.gov/citations/19690023941
    """
    values = {key: _number(payload, key, default) for key, default in _NUMBERS.items()}
    ratio, natural, damping = (values[name] for name in ("accumulator_heat_capacity_ratio", "structural_frequency_hz", "structural_damping_ratio"))
    for name in ("structural_frequency_hz", "structural_damping_ratio"):
        if values[name] <= 0.0:
            raise DomainError(f"Field {name} must be positive.", field=name)
    volumes = {role: values[f"{role}_accumulator_volume_m3"] for role in _ROLES}
    pressures = {role: values[f"{role}_accumulator_pressure_pa"] for role in _ROLES}
    mode = pogo.StructuralMode(2.0 * pi * natural, values["modal_mass_kg"], damping, *(
        tuple(values[f"{role}_{shape}"] for role in _ROLES) for shape in ("pump_shape", "liquid_shape")))
    bare = pogo.PogoSystem((mode,), tuple(_feed(role, values) for role in _ROLES), values["thrust_per_pressure_m2"], values["chamber_time_constant_s"])

    def fitted(changes: dict[str, float]) -> pogo.PogoSystem:
        """The vehicle with its accumulators, some of them with another volume."""
        system = bare
        for index, role in enumerate(_ROLES):
            volume = changes.get(role, volumes[role])
            if volume != 0.0:
                with _of(role):
                    accumulator = pogo.gas_accumulator(volume, pressures[role], heat_capacity_ratio=ratio)
                system = system.with_feed(index, accumulators=(accumulator,))
        return system

    def growth(system: pogo.PogoSystem) -> float:
        return max((item.growth_rate_1_s for item in pogo.pogo_modes(system)), default=float("nan"))

    system = fitted({})
    modes = pogo.pogo_modes(system)
    notes = list(pogo.pogo_notes(system, modes))
    try:
        factor = pogo.neutral_damping_factor(system, relative_tolerance=1.0e-4)
    except DomainError as error:
        if error.code != "no_mode_in_window":
            raise
        factor = None
        notes.append(WarningMessage(error.code, error.message, severity="warning", field="modes"))
    needed = None if factor is None else factor * mode.damping_ratio
    curves = {}
    for role in _ROLES:
        largest = 2.0 * volumes[role] or 0.01
        curves[role] = [{"volume_m3": volume, "growth_rate_1_s": growth(fitted({role: volume}))} for volume in _linspace(0.0, largest, 21)]
    frequencies = [{"structural_frequency_hz": frequency, "growth_rate_1_s": growth(
        replace(system, modes=(replace(mode, angular_frequency_rad_s=2.0 * pi * frequency),)))}
        for frequency in _linspace(0.5 * natural, 2.0 * natural, 41)]
    rows = [{name: getattr(item, name) for name in ("frequency_hz", "growth_rate_1_s", "damping_ratio", "structural_share")} for item in modes]
    return _clean({
        "modes": rows, "worst": max(rows, key=lambda item: item["growth_rate_1_s"], default=None),
        "margin": {"needed_damping_ratio": needed, "needed_damping_over_given": factor,
                   "damping_margin_db": -20.0 * log10(factor) if factor else None,
                   "first_order_damping_ratio": pogo.critical_damping(system)},
        "accumulator_curves": curves, "frequency_curve": frequencies, "warnings": notes})


POGO_ROUTES = {"/api/v1/acoustics/pogo": pogo_route}
