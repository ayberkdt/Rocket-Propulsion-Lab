"""HTTP routes for chamber acoustics: modes and damping, neutral curves, nozzle admittance, limit cycles.

Handlers translate JSON to the calls of :mod:`rocket_propulsion.acoustics` and
:mod:`rocket_propulsion.injection`; the physics, its checks and its sources are
documented there and in ``docs/ACOUSTIC_STABILITY.md``. Responses are strict
JSON.

References
----------
.. [1] NASA-SP-194-1972. Harrje and Reardon (eds.), NASA SP-194, 1972,
       https://ntrs.nasa.gov/citations/19720026079
.. [2] NASA-CR-121129-BELL-ZINN-1973. Bell and Zinn, NASA CR-121129, 1973,
       https://ntrs.nasa.gov/citations/19730009080
"""

from __future__ import annotations

from math import pi, sqrt
from typing import Any

from rocket_propulsion.acoustics import (
    absorbers,
    chamber_modes,
    combustion_response,
    limit_cycle,
    nozzle_admittance,
)
from rocket_propulsion.api.aero_routes import _clean, _integer, _linspace, _number, _positive, _text
from rocket_propulsion.api.combustion_dynamics_routes import _chamber_state
from rocket_propulsion.core.errors import InputError
from rocket_propulsion.core.metadata import ModelMetadata
from rocket_propulsion.core.validation import numeric_range_guard
from rocket_propulsion.injection import element_dynamics, spray
from rocket_propulsion.thermochemistry import get_propellant_pair
from rocket_propulsion.thermochemistry.combustion_instability import transverse_eigenvalue

#: Work limit of one request; a chamber that needs more is refused with ``contour_budget``.
_EVALUATIONS = 6000


def _gas_state(payload: dict[str, Any]) -> dict[str, float]:
    """Uniform chamber gas from the equilibrium state and a sound-speed factor."""
    pair_key = _text(payload, "propellant_pair", "LOX_CH4")
    pair = get_propellant_pair(pair_key)
    ratio = _positive(payload, "oxidizer_fuel_ratio", pair.reference_oxidizer_fuel_ratio)
    pressure = _positive(payload, "chamber_pressure_pa", 7.0e6)
    factor = _positive(payload, "sound_speed_factor", 1.0)
    if not 0.3 <= factor <= 1.2:
        raise InputError("sound_speed_factor must be from 0.3 to 1.2.", field="sound_speed_factor")
    state = _chamber_state(pair_key, pressure, ratio)
    speed = factor * state["sound_speed_m_s"]
    return {"temperature_k": state["temperature_k"], "gamma": state["gamma"], "pressure_pa": pressure,
            "sound_speed_m_s": speed, "density_kg_m3": state["gamma"] * pressure / speed ** 2,
            "equilibrium_sound_speed_m_s": state["sound_speed_m_s"], "oxidizer_fuel_ratio": ratio}


def _combustion(payload: dict[str, Any], length: float) -> tuple[chamber_modes.CombustionPlane, ...]:
    kind = _text(payload, "combustion_distribution", "face")
    count = _integer(payload, "combustion_planes", 8, 1, 30)
    extent = _number(payload, "combustion_length_m", 0.5 * length)
    generalized = _number(payload, "generalized_length_m", 0.3)
    if kind == "face":
        return (chamber_modes.CombustionPlane(0.0, 1.0),)
    if kind == "uniform":
        if not 0.0 < extent <= length:
            raise InputError("combustion_length_m must lie inside the chamber.", field="combustion_length_m")
        return tuple(chamber_modes.CombustionPlane(extent * (k + 0.5) / count, 1.0 / count) for k in range(count))
    if kind == "vaporization":
        return spray.vaporization_planes(chamber_length_m=length, generalized_length_m=generalized,
                                         planes=count).planes
    raise InputError("combustion_distribution must be face, uniform or vaporization.", field="combustion_distribution")


def _bare_chamber(payload: dict[str, Any]) -> tuple[chamber_modes.AcousticChamber, dict[str, float]]:
    """Chamber without absorbers, and its gas state."""
    gas = _gas_state(payload)
    radius = _positive(payload, "chamber_radius_m", 0.10)
    length = _positive(payload, "chamber_length_m", 0.30)
    if not 0.05 <= length / radius <= 30.0:
        raise InputError("chamber_length_m must be from 0.05 to 30 chamber radii.", field="chamber_length_m")
    contraction = _positive(payload, "contraction_ratio", 3.0)
    contour = nozzle_admittance.conical_convergent(
        throat_radius_m=radius / sqrt(contraction), contraction_ratio=contraction,
        half_angle_deg=_number(payload, "convergent_half_angle_deg", 30.0),
        throat_curvature_ratio=_number(payload, "throat_curvature_ratio", 1.0),
        entrance_curvature_ratio=_number(payload, "entrance_curvature_ratio", 0.8))
    chamber = chamber_modes.AcousticChamber(
        radius_m=radius, length_m=length, sound_speed_m_s=gas["sound_speed_m_s"], density_kg_m3=gas["density_kg_m3"],
        gamma=gas["gamma"], nozzle=contour, combustion=_combustion(payload, length))
    return chamber, gas


def _absorber_ring(payload: dict[str, Any], chamber: chamber_modes.AcousticChamber,
                   pressure: float) -> absorbers.AbsorberRing | None:
    """Absorbers around the chamber; their volume or depth follows from the tuning frequency."""
    kind = _text(payload, "absorber_type", "none")
    diameter = _positive(payload, "absorber_diameter_m", 0.006)
    orifice = _number(payload, "absorber_orifice_length_m", 0.010)
    end = _number(payload, "absorber_end_correction_m", 0.003)
    loss = _number(payload, "absorber_loss_coefficient", 1.5)
    count = _integer(payload, "absorber_count", 24, 1, 2000)
    width = _positive(payload, "absorber_slot_width_m", 0.010)
    position = _number(payload, "absorber_position_m", 0.5 * width)
    speed = _positive(payload, "absorber_sound_speed_m_s", 0.7 * chamber.sound_speed_m_s)
    tuning = _number(payload, "absorber_tuning_frequency_hz", chamber.rigid_frequency_hz(1, 1, 0))
    viscosity = _positive(payload, "absorber_viscosity_pa_s", 8.0e-5)
    prandtl = _positive(payload, "absorber_prandtl_number", 0.7)
    if kind == "none":
        return None
    if tuning <= 0.0:
        raise InputError("absorber_tuning_frequency_hz must be positive.", field="absorber_tuning_frequency_hz")
    gas = absorbers.CavityGas(chamber.gamma * pressure / speed ** 2, speed, chamber.gamma, viscosity, prandtl)
    absorber: absorbers.HelmholtzResonator | absorbers.QuarterWaveTube
    if kind == "helmholtz":
        area, neck = 0.25 * pi * diameter ** 2, orifice + end
        if neck <= 0.0:
            raise InputError("The orifice needs a length or an end correction.", field="absorber_orifice_length_m")
        volume = area / (neck * (2.0 * pi * tuning / speed) ** 2)
        absorber = absorbers.HelmholtzResonator(diameter, orifice, volume, end, loss, gas)
    elif kind == "quarter_wave":
        depth = 0.25 * speed / tuning - end
        if depth <= 0.0:
            raise InputError("The end correction is longer than a quarter wave.", field="absorber_end_correction_m")
        absorber = absorbers.QuarterWaveTube(diameter, depth, end, loss, gas)
    else:
        raise InputError("absorber_type must be none, helmholtz or quarter_wave.", field="absorber_type")
    return absorbers.AbsorberRing(absorber, count, position, width)


def _outside_slot(planes: tuple[chamber_modes.CombustionPlane, ...],
                  ring: absorbers.AbsorberRing) -> tuple[chamber_modes.CombustionPlane, ...]:
    """Combustion planes with those inside the slot moved to its nearer edge.

    The acoustic model has no combustion inside a slot. Planes that meet are merged.
    """
    start = max(ring.axial_position_m - 0.5 * ring.slot_width_m, 0.0)
    end = ring.axial_position_m + 0.5 * ring.slot_width_m
    moved: dict[float, float] = {}
    for plane in planes:
        position = plane.position_m
        if start < position < end:
            position = start if position < ring.axial_position_m else end
        moved[position] = moved.get(position, 0.0) + plane.fraction
    return tuple(chamber_modes.CombustionPlane(position, moved[position]) for position in sorted(moved))


def _with_absorbers(payload: dict[str, Any], bare: chamber_modes.AcousticChamber,
                    pressure: float) -> chamber_modes.AcousticChamber | None:
    ring = _absorber_ring(payload, bare, pressure)
    amplitude = _number(payload, "absorber_amplitude_fraction", 0.05)
    if ring is None:
        return None
    return chamber_modes.AcousticChamber(
        radius_m=bare.radius_m, length_m=bare.length_m, sound_speed_m_s=bare.sound_speed_m_s,
        density_kg_m3=bare.density_kg_m3, gamma=bare.gamma, nozzle=bare.nozzle,
        combustion=_outside_slot(bare.combustion, ring), absorbers=(ring,),
        absorber_pressure_amplitude_pa=amplitude * pressure)


def _response(payload: dict[str, Any], mass_flow: float, pressure: float) -> tuple[Any, dict[str, Any] | None]:
    """Burning-rate response and, for injection coupling, the passage data."""
    kind = _text(payload, "response_model", "constant")
    index = _number(payload, "interaction_index", 0.6)
    lag = _number(payload, "sensitive_time_lag_s", 1.5e-4)
    share = _number(payload, "passage_flow_share", 0.75)
    passage = element_dynamics.InjectorPassage(
        count=_integer(payload, "element_count", 90, 1, 20000),
        length_m=_positive(payload, "passage_length_m", 0.070),
        area_m2=0.25 * pi * _positive(payload, "passage_diameter_m", 0.0040) ** 2,
        end_correction_m=_number(payload, "passage_end_correction_m", 0.0),
        density_kg_m3=_positive(payload, "passage_density_kg_m3", 1100.0),
        sound_speed_m_s=_positive(payload, "passage_sound_speed_m_s", 850.0),
        mass_flow_kg_s=share * mass_flow, inlet_pressure_drop_pa=_number(
            payload, "passage_drop_fraction", 0.15) * pressure)
    injection_lag = _number(payload, "injection_time_lag_s", 1.0e-4)
    velocity = _number(payload, "injection_axial_velocity_m_s", 0.0)
    if kind == "constant":
        return None, None
    if kind == "time_lag":
        return combustion_response.SensitiveTimeLag(index, lag), None
    if kind != "injection":
        raise InputError("response_model must be constant, time_lag or injection.", field="response_model")
    if share > 1.0:
        raise InputError("passage_flow_share must be at most 1.", field="passage_flow_share")
    stream = passage.stream(total_mass_flow_kg_s=mass_flow, chamber_pressure_pa=pressure, time_lag_s=injection_lag,
                            axial_velocity_m_s=None if velocity == 0.0 else velocity)
    ratio = passage.inlet_impedance_ratio
    resonances = [] if abs(ratio - 1.0) < 1e-6 else list(element_dynamics.passage_modes(passage, 4))
    return combustion_response.InjectionCoupledResponse((stream,)), {
        "velocity_m_s": passage.velocity_m_s, "inlet_impedance_ratio": ratio,
        "matched_pressure_drop_pa": element_dynamics.matched_pressure_drop(passage), "resonances": resonances}


def _mode_rows(modes: list[chamber_modes.ChamberMode]) -> list[dict[str, Any]]:
    return [{"name": mode.name, "tangential_order": mode.tangential_order, "frequency_hz": mode.frequency_hz,
             "growth_rate_s": mode.growth_rate_s, "logarithmic_decrement": mode.logarithmic_decrement,
             "rigid_frequency_hz": mode.rigid_frequency_hz, "multiplicity": mode.multiplicity,
             "stable": mode.stable, "budget": mode.budget} for mode in modes]


@numeric_range_guard("chamber_radius_m")
def chamber_modes_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Frequencies, growth rates and energy budgets of the chamber modes [1]_ [2]_.

    The gas state is the equilibrium chamber of the propellant pair, as in
    ``/api/v1/combustion-stability``. The absorbers are given a volume
    (Helmholtz) or depth (quarter wave) that puts their lossless resonance at
    the tuning frequency.

    Parameters
    ----------
    payload : dict
        propellant_pair : str, default "LOX_CH4"
        oxidizer_fuel_ratio, chamber_pressure_pa : float, defaults of the pair, 7e6
        sound_speed_factor : float, default 1
            Effective over equilibrium sound speed; a cold injection zone lowers it.
        chamber_radius_m, chamber_length_m, contraction_ratio : float, default 0.10, 0.30, 3
        convergent_half_angle_deg, throat_curvature_ratio, entrance_curvature_ratio : float, default 30, 1, 0.8
        combustion_distribution : {"face", "uniform", "vaporization"}, default "face"
        combustion_planes : int, default 8
        combustion_length_m : float, default half the chamber length ("uniform")
        generalized_length_m : float, default 0.3 ("vaporization")
        maximum_tangential_order : int, default 1
        maximum_frequency_hz : float, default 1.3 times the highest first transverse mode
        response_model : {"constant", "time_lag", "injection"}, default "constant"
        interaction_index, sensitive_time_lag_s : float, default 0.6, 1.5e-4
        element_count, passage_* , injection_time_lag_s
            Liquid passages for "injection": 90 of 70 mm x 4 mm, 1100 kg/m^3,
            850 m/s, 75 % of the flow, inlet drop 15 % of p_c, lag 1e-4 s.
        injection_axial_velocity_m_s : float, optional
            Velocity of the propellant from the face to where it burns; its
            travel time is added to the lag. Left out, all planes share one lag.
        absorber_type : {"none", "helmholtz", "quarter_wave"}, default "none"
        absorber_* : float
            Count, diameter, orifice length, end correction, loss coefficient,
            position, slot width, sound speed, tuning frequency, viscosity,
            Prandtl number and wall pressure amplitude over p_c. Combustion
            planes inside the slot are moved to its nearer edge.

    Returns
    -------
    dict
        ``chamber``, ``modes``, ``modes_without_absorbers`` (or null), the least
        stable mode, the passage data and warnings.

    References
    ----------
    .. [1] NASA-SP-194-1972. NASA SP-194, 1972, Sects. 3.5, 4.2 and 8.3,
           https://ntrs.nasa.gov/citations/19720026079
    .. [2] NASA-CR-121129-BELL-ZINN-1973. NASA CR-121129, 1973,
           https://ntrs.nasa.gov/citations/19730009080
    """
    bare, gas = _bare_chamber(payload)
    pressure = gas["pressure_pa"]
    mass_flow = gas["density_kg_m3"] * bare.mean_mach_number * bare.sound_speed_m_s * pi * bare.radius_m ** 2
    damped = _with_absorbers(payload, bare, pressure)
    response, passage = _response(payload, mass_flow, pressure)
    highest_order = _integer(payload, "maximum_tangential_order", 1, 0, 4)
    first = bare.rigid_frequency_hz(1, 1, 0)
    default_top = 1.3 * (bare.rigid_frequency_hz(highest_order, 1, 0) if highest_order else first)
    top = _positive(payload, "maximum_frequency_hz", default_top)
    if top > 8.0 * first:
        raise InputError("maximum_frequency_hz must be at most eight times the first tangential frequency.",
                         field="maximum_frequency_hz", details={"maximum_hz": 8.0 * first})

    def solve(chamber: chamber_modes.AcousticChamber) -> list[chamber_modes.ChamberMode]:
        found: list[chamber_modes.ChamberMode] = []
        for order in range(highest_order + 1):
            found.extend(chamber_modes.chamber_modes(
                chamber, tangential_order=order, maximum_frequency_hz=top, response=response,
                maximum_evaluations=_EVALUATIONS))
        return sorted(found, key=lambda mode: mode.frequency_hz)

    plain = solve(bare)
    modes = plain if damped is None else solve(damped)
    worst = max(modes, key=lambda mode: mode.growth_rate_s, default=None)
    warnings = [{"code": "uniform_gas", "severity": "info", "message": (
        "The gas is uniform. A cold injection zone lowers measured transverse frequencies; "
        "the effective sound speed represents it.")}]
    if response is None:
        warnings.append({"code": "constant_burning_rate", "severity": "info", "message": (
            "The burning rate does not respond to the pressure: the growth rates are pure damping.")})
    if any(mode.name.endswith("-inj") for mode in modes):
        warnings.append({"code": "injector_patterns", "severity": "info", "message": (
            "-inj marks a resonance of the injector elements with the pattern of a higher radial order "
            "that does not propagate in the chamber.")})
    if damped is not None and damped.combustion != bare.combustion:
        warnings.append({"code": "combustion_moved_out_of_slot", "severity": "info", "message": (
            "Combustion inside the absorber slot was moved to the nearer edge of the slot.")})
    return _clean({
        "chamber": {**gas, "mean_mach_number": bare.mean_mach_number, "mass_flow_kg_s": mass_flow,
                    "nozzle_length_m": bare.nozzle.length_m if bare.nozzle is not None else 0.0},
        "modes": _mode_rows(modes),
        "modes_without_absorbers": None if damped is None else _mode_rows(plain),
        "absorber": None if damped is None else damped.absorbers[0],
        "passage": passage,
        "least_stable": None if worst is None else {"name": worst.name, "frequency_hz": worst.frequency_hz,
                                                    "growth_rate_s": worst.growth_rate_s, "stable": worst.stable},
        "warnings": warnings})


@numeric_range_guard("chamber_radius_m")
def neutral_curve_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Interaction index and time lag that just sustain the first modes of one tangential order [1]_.

    Parameters
    ----------
    payload : dict
        Chamber and absorber fields of ``/api/v1/acoustics/chamber-modes``, and
        tangential_order : int, default 1
        relative_span : float, default 0.06
            Half-width of the frequency range over the mode frequency.
        points : int, default 41

    Returns
    -------
    dict
        ``curves``: one record per mode with its smallest interaction index and
        the points ``(time_lag_s, interaction_index, frequency_hz)``; with
        absorbers also those of the bare chamber.

    References
    ----------
    .. [1] NASA-SP-194-1972. NASA SP-194, 1972, Sect. 4.2.2,
           https://ntrs.nasa.gov/citations/19720026079
    """
    bare, gas = _bare_chamber(payload)
    damped = _with_absorbers(payload, bare, gas["pressure_pa"])
    order = _integer(payload, "tangential_order", 1, 0, 4)
    span = _positive(payload, "relative_span", 0.06)
    points = _integer(payload, "points", 41, 5, 201)
    curves = []
    for label, chamber in (("bare", bare), ("absorbers", damped)):
        if chamber is None:
            continue
        reference = chamber.rigid_frequency_hz(order, 1, 0 if order else 1)
        modes = chamber_modes.chamber_modes(chamber, tangential_order=order, maximum_frequency_hz=1.12 * reference,
                                            maximum_evaluations=_EVALUATIONS)
        for mode in modes[:2]:
            curve = chamber_modes.neutral_curve(chamber, mode, relative_span=span, points=points)
            curves.append({
                "chamber": label, "mode": mode.name, "frequency_hz": mode.frequency_hz,
                "growth_rate_s": mode.growth_rate_s,
                "minimum_interaction_index": curve.minimum_interaction_index,
                "critical_time_lag_s": curve.critical_time_lag_s,
                "points": [{"frequency_hz": point.frequency_hz, "time_lag_s": point.time_lag.time_lag_s,
                            "interaction_index": point.time_lag.interaction_index}
                           for point in curve.points if point.time_lag is not None]})
    return _clean({"chamber": {**gas, "mean_mach_number": bare.mean_mach_number}, "curves": curves})


@numeric_range_guard("throat_radius_m")
def nozzle_admittance_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Specific admittance of a conical converging nozzle over frequency [1]_.

    Parameters
    ----------
    payload : dict
        throat_radius_m : float, default 0.05
        contraction_ratio : float, default 3
        convergent_half_angle_deg, throat_curvature_ratio, entrance_curvature_ratio : float, default 30, 1, 0.8
        gamma, sound_speed_m_s : float, default 1.2, 1200
        tangential_order, radial_index : int, default 1, 1
        maximum_frequency_hz : float, default 2.2 times the cut-on frequency, or
            ``c/r_t`` over 4 for a longitudinal mode

    Returns
    -------
    dict
        Nozzle data, the compact limit and the curve of ``y = rho c u'/p'``.

    References
    ----------
    .. [1] NASA-CR-121129-BELL-ZINN-1973. NASA CR-121129, 1973,
           https://ntrs.nasa.gov/citations/19730009080
    """
    contour = nozzle_admittance.conical_convergent(
        throat_radius_m=_positive(payload, "throat_radius_m", 0.05),
        contraction_ratio=_number(payload, "contraction_ratio", 3.0),
        half_angle_deg=_number(payload, "convergent_half_angle_deg", 30.0),
        throat_curvature_ratio=_number(payload, "throat_curvature_ratio", 1.0),
        entrance_curvature_ratio=_number(payload, "entrance_curvature_ratio", 0.8))
    gamma = _number(payload, "gamma", 1.2)
    speed = _positive(payload, "sound_speed_m_s", 1200.0)
    nozzle = nozzle_admittance.SupercriticalNozzle(contour, gamma, speed)
    order = _integer(payload, "tangential_order", 1, 0, 6)
    eigenvalue = transverse_eigenvalue(order, _integer(payload, "radial_index", 1, 1, 6))
    cut_on = eigenvalue * speed / (2.0 * pi * contour.entrance_radius_m)
    top = _positive(payload, "maximum_frequency_hz",
                    2.2 * cut_on if cut_on > 0.0 else 0.25 * speed / contour.throat_radius_m)
    if top > 200.0 * speed / (2.0 * pi * contour.length_m):
        raise InputError("maximum_frequency_hz is too high for the resolution of the nozzle solution.",
                         field="maximum_frequency_hz")
    curve = []
    for frequency in _linspace(0.3 * cut_on if cut_on > 0.0 else 0.005 * top, top, 90):
        result = nozzle.evaluate(2j * pi * frequency, eigenvalue)
        curve.append({"frequency_hz": frequency, "real": result.specific_admittance.real,
                      "imaginary": result.specific_admittance.imag, "net_energy_flux": result.net_energy_flux})
    return _clean({
        "mach_number": nozzle.mach_number, "length_m": contour.length_m, "cut_on_frequency_hz": cut_on,
        "compact_admittance": 0.5 * (gamma - 1.0) * nozzle.mach_number,
        "refinement_error": nozzle.refinement_error(2j * pi * top, eigenvalue), "curve": curve})


def _rates(value: Any, field: str) -> list[float]:
    if not isinstance(value, list) or not value:
        raise InputError(f"Field {field} must be a non-empty list of numbers.", field=field)
    numbers = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise InputError(f"Field {field} must contain numbers.", field=field)
        numbers.append(float(item))
    return numbers


@numeric_range_guard("growth_rates_s")
def limit_cycle_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Amplitude of an unstable longitudinal oscillation from second-order gas dynamics [1]_.

    Parameters
    ----------
    payload : dict
        growth_rates_s : list of float, default [60, -250, -450, -700, -1000, -1350]
            ``alpha`` of 1L, 2L, ..., 2 to 40 values.
        frequency_offsets_hz : list of float, optional
            ``f_n - n f_1`` of each mode.
        fundamental_frequency_hz : float, default 1600
        gamma : float, default 1.2

    Returns
    -------
    dict
        Amplitudes over the mean pressure, phases, peak-to-peak value, one
        period of the waveform and warnings.

    References
    ----------
    .. [1] NASA-SP-194-1972. NASA SP-194, 1972,
           https://ntrs.nasa.gov/citations/19720026079
    """
    rates = _rates(payload.get("growth_rates_s", [60.0, -250.0, -450.0, -700.0, -1000.0, -1350.0]), "growth_rates_s")
    raw = payload.get("frequency_offsets_hz")
    offsets = None if raw is None else _rates(raw, "frequency_offsets_hz")
    result = limit_cycle.longitudinal_limit_cycle(
        growth_rates_s=rates, frequency_offsets_hz=offsets, gamma=_number(payload, "gamma", 1.2),
        fundamental_frequency_hz=_positive(payload, "fundamental_frequency_hz", 1600.0), maximum_steps=40000)
    return _clean({
        "amplitudes": result.amplitudes, "phases_rad": result.phases_rad, "peak_to_peak": result.peak_to_peak,
        "frequency_shift_hz": result.frequency_shift_hz,
        "waveform": [{"phase": phase, "pressure": result.pressure(2.0 * pi * phase)}
                     for phase in _linspace(0.0, 1.0, 201)],
        "warnings": list(result.warnings)})


ACOUSTICS_ROUTES = {
    "/api/v1/acoustics/chamber-modes": chamber_modes_route,
    "/api/v1/acoustics/limit-cycle": limit_cycle_route,
    "/api/v1/acoustics/neutral-curve": neutral_curve_route,
    "/api/v1/acoustics/nozzle-admittance": nozzle_admittance_route,
}

ACOUSTICS_ROUTE_METADATA: dict[str, ModelMetadata] = {
    "/api/v1/acoustics/chamber-modes": chamber_modes.CHAMBER_MODES_METADATA,
    "/api/v1/acoustics/limit-cycle": limit_cycle.LIMIT_CYCLE_METADATA,
    "/api/v1/acoustics/neutral-curve": chamber_modes.CHAMBER_MODES_METADATA,
    "/api/v1/acoustics/nozzle-admittance": nozzle_admittance.NOZZLE_ADMITTANCE_METADATA,
}
