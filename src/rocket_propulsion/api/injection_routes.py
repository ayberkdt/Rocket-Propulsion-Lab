"""HTTP routes for injector elements: orifice regimes, flashing, swirl, impingement, passages, gas posts, gas domes and coaxial flames.

Handlers translate JSON to the calls of :mod:`rocket_propulsion.injection`; the
physics, its checks and its sources are documented there and in
``docs/INJECTOR_ELEMENTS.md``. Responses are strict JSON.

References
----------
.. [1] FLUENT-PLAIN-ORIFICE. ANSYS Fluent theory guide, "The Plain-Orifice
       Atomizer Model",
       https://ansyshelp.ansys.com/public/Views/Secured/corp/v242/en/flu_th/flu_th_atomizer_plain_orifice.html
.. [2] AEROSPACE-2021-N2O. Aerospace 8(11), 317, 2021,
       https://www.mdpi.com/2226-4310/8/11/317
"""

from __future__ import annotations

import cmath
from math import degrees, pi
from typing import Any

from rocket_propulsion.api.aero_routes import _clean, _integer, _linspace, _number, _positive, _text
from rocket_propulsion.core.errors import (
    DomainError,
    InputError,
    RocketPropulsionError,
    fields_named,
)
from rocket_propulsion.core.validation import numeric_range_guard
from rocket_propulsion.injection import (
    coaxial_flame,
    element_dynamics,
    flashing,
    gas_post,
    impinging,
    injected_state,
    nitrous_oxide,
    orifice_regimes,
    spray,
    swirl,
)
from rocket_propulsion.injection.gas_dome import GasDome
from rocket_propulsion.thermodynamics.real_fluids import REFERENCE_FLUID_KEYS, reference_fluid


@numeric_range_guard("upstream_pressure_pa")
def plain_orifice_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Regime, flow and jet of a plain orifice, and its flow over the chamber pressure [1]_.

    Parameters
    ----------
    payload : dict
        diameter_m, length_m, inlet_radius_m : float, default 0.001, 0.005, 0
        density_kg_m3, viscosity_pa_s, vapor_pressure_pa : float, default 998, 1e-3, 2340 (water)
        upstream_pressure_pa, chamber_pressure_pa : float, default 6e5, 1e5

    Returns
    -------
    dict
        ``flow`` and ``curve``: the hole at the same supply pressure over
        chamber pressures from the vapor pressure to 98 % of the supply.

    References
    ----------
    .. [1] FLUENT-PLAIN-ORIFICE. ANSYS Fluent theory guide,
           https://ansyshelp.ansys.com/public/Views/Secured/corp/v242/en/flu_th/flu_th_atomizer_plain_orifice.html
    """
    hole = orifice_regimes.PlainOrifice(
        _positive(payload, "diameter_m", 1.0e-3), _positive(payload, "length_m", 5.0e-3),
        _number(payload, "inlet_radius_m", 0.0))
    liquid = orifice_regimes.OrificeLiquid(
        _positive(payload, "density_kg_m3", 998.0), _positive(payload, "viscosity_pa_s", 1.0e-3),
        _number(payload, "vapor_pressure_pa", 2340.0))
    supply = _positive(payload, "upstream_pressure_pa", 6.0e5)
    flow = orifice_regimes.plain_orifice_flow(
        hole, liquid, upstream_pressure_pa=supply, chamber_pressure_pa=_number(payload, "chamber_pressure_pa", 1.0e5))
    curve = []
    for pressure in _linspace(liquid.vapor_pressure_pa, 0.98 * supply, 121):
        point = orifice_regimes.plain_orifice_flow(hole, liquid, upstream_pressure_pa=supply,
                                                   chamber_pressure_pa=pressure)
        curve.append({"chamber_pressure_pa": pressure, "mass_flow_kg_s": point.mass_flow_kg_s,
                      "discharge_coefficient": point.discharge_coefficient, "regime": point.regime})
    return _clean({"flow": flow, "contraction_coefficient": hole.contraction_coefficient, "curve": curve,
                   "warnings": list(flow.warnings)})


@numeric_range_guard("upstream_pressure_pa")
def flashing_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Flow of a liquid that boils in the orifice, from three models [1]_.

    Parameters
    ----------
    payload : dict
        fluid : str, default "nitrous_oxide"
            ``nitrous_oxide`` or a reference fluid of ``/api/v1/real-fluid``.
        upstream_pressure_pa, chamber_pressure_pa : float, default 4.5e6, 2.0e6
        upstream_temperature_k : float, optional
            Subcooled liquid; left out for the saturated liquid.
        hole_diameter_m : float, default 0.0015
        hole_count : int, default 1
        discharge_coefficient : float, default 0.9

    Returns
    -------
    dict
        Inlet state, critical point, ``flow`` and the curve of flow over the
        chamber pressure.

    References
    ----------
    .. [1] AEROSPACE-2021-N2O. Aerospace 8(11), 317, 2021,
           https://www.mdpi.com/2226-4310/8/11/317
    """
    name = _text(payload, "fluid", "nitrous_oxide")
    if name != "nitrous_oxide" and name not in REFERENCE_FLUID_KEYS:
        raise InputError("Unknown fluid.", field="fluid", details={"supported": ["nitrous_oxide", *REFERENCE_FLUID_KEYS]})
    fluid = nitrous_oxide.nitrous_oxide() if name == "nitrous_oxide" else reference_fluid(name)
    temperature = _number(payload, "upstream_temperature_k", 0.0)
    chamber = _positive(payload, "chamber_pressure_pa", 2.0e6)
    diameter = _positive(payload, "hole_diameter_m", 1.5e-3)
    count = _integer(payload, "hole_count", 1, 1, 100000)
    injector = flashing.FlashingInjector(
        fluid, upstream_pressure_pa=_positive(payload, "upstream_pressure_pa", 4.5e6),
        upstream_temperature_k=None if temperature == 0.0 else temperature, area_m2=count * 0.25 * pi * diameter ** 2,
        discharge_coefficient=_number(payload, "discharge_coefficient", 0.9))
    flow = injector.flow(chamber)
    scale = injector.discharge_coefficient * injector.area_m2
    curve = injector.curve(minimum_pressure_pa=min(chamber, 0.3 * injector.vapor_pressure_pa), points=24)
    return _clean({
        "inlet": {"temperature_k": injector.temperature_k, "density_kg_m3": injector.density_kg_m3,
                  "vapor_pressure_pa": injector.vapor_pressure_pa},
        "critical": injector.critical, "critical_flow_kg_s": scale * injector.critical.mass_flux_kg_m2_s,
        "critical_pressure_drop_pa": injector.upstream_pressure_pa - injector.critical.pressure_pa,
        "flow": flow,
        "curve": [{"pressure_drop_pa": injector.upstream_pressure_pa - point.chamber_pressure_pa,
                   "incompressible_flow_kg_s": scale * point.incompressible_flux_kg_m2_s,
                   "equilibrium_flow_kg_s": scale * point.equilibrium_flux_kg_m2_s,
                   "nonequilibrium_flow_kg_s": scale * point.nonequilibrium_flux_kg_m2_s} for point in curve],
        "warnings": list(flow.warnings)})


@numeric_range_guard("mass_flow_kg_s")
def swirl_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Size a pressure-swirl injector and return its flow and dynamic response [1]_.

    Parameters
    ----------
    payload : dict
        mass_flow_kg_s, pressure_drop_pa : float, default 0.1, 1e6
        density_kg_m3, viscosity_pa_s : float, default 1100, 1.5e-4 (liquid oxygen)
        spray_half_angle_deg : float, default 40
        inlet_count : int, default 4
        inlet_arm_ratio, inlet_loss_coefficient : float, default 2, 0.6
        inlet_length_ratio, chamber_length_ratio, nozzle_length_ratio : float, default 2, 1, 0.5
        transit_spread : float, default 0.1
            Relative spread of the swirl-wave transit time; an assumption, 0 is
            the ideal uniform film.
        maximum_frequency_hz : float, default 5000

    Returns
    -------
    dict
        ``injector``, ``flow`` and ``response``: magnitude and phase of the
        relative flow over the relative pressure-drop oscillation.

    References
    ----------
    .. [1] SWIRL-THESIS-CORE-304993753. Sects. 2.3-2.4,
           https://core.ac.uk/download/304993753.pdf
    """
    density = _positive(payload, "density_kg_m3", 1100.0)
    loss = _number(payload, "inlet_loss_coefficient", 0.6)
    injector, flow = swirl.design_swirl_injector(
        mass_flow_kg_s=_positive(payload, "mass_flow_kg_s", 0.1),
        pressure_drop_pa=_positive(payload, "pressure_drop_pa", 1.0e6), density_kg_m3=density,
        viscosity_pa_s=_number(payload, "viscosity_pa_s", 1.5e-4),
        spray_half_angle_deg=_number(payload, "spray_half_angle_deg", 40.0),
        inlet_count=_integer(payload, "inlet_count", 4, 1, 64), inlet_arm_ratio=_number(payload, "inlet_arm_ratio", 2.0),
        inlet_loss_coefficient=loss, inlet_length_ratio=_number(payload, "inlet_length_ratio", 2.0),
        chamber_length_ratio=_number(payload, "chamber_length_ratio", 1.0),
        nozzle_length_ratio=_number(payload, "nozzle_length_ratio", 0.5))
    spread = _number(payload, "transit_spread", 0.1)
    response = []
    for frequency in _linspace(0.0, _positive(payload, "maximum_frequency_hz", 5000.0), 401):
        value = swirl.swirl_injector_response(injector, flow, 2j * pi * frequency, density_kg_m3=density,
                                              inlet_loss_coefficient=loss, transit_spread=spread).response
        response.append({"frequency_hz": frequency, "magnitude": abs(value), "phase_deg": degrees(cmath.phase(value))})
    return _clean({"injector": injector, "geometric_constant": injector.geometric_constant,
                   "chamber_radius_m": injector.chamber_radius_m, "flow": flow, "response": response,
                   "warnings": list(flow.warnings)})


@numeric_range_guard("jet_velocity_m_s")
def impinging_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Sheet, breakup and drop size of a like doublet and the balance of an unlike one [1]_.

    Parameters
    ----------
    payload : dict
        jet_diameter_m, jet_velocity_m_s, half_angle_deg : float, default 0.001, 20, 30
        liquid_density_kg_m3, liquid_viscosity_pa_s, surface_tension_n_m : float, default 998, 1e-3, 0.0728
        gas_density_kg_m3 : float, default 2
        spray_deviation : float, default 1.6
            Geometric standard deviation of the drop volume distribution whose
            mass median is the predicted drop size.
        second_jet_mass_flow_kg_s, second_jet_density_kg_m3, second_jet_diameter_m, second_jet_angle_deg : float
            Other jet of an unlike doublet, default 0.006 kg/s, 800, 0.0009, 30.

    Returns
    -------
    dict
        ``sheet``, the ideal sheet outline (thickness over azimuth at the
        breakup radius), the drop-size distribution and ``unlike``.

    References
    ----------
    .. [1] RYAN-1995. J. Propulsion and Power 11(1), 135-145, 1995 (abstract
           read).
    """
    diameter = _positive(payload, "jet_diameter_m", 1.0e-3)
    velocity = _positive(payload, "jet_velocity_m_s", 20.0)
    angle = _positive(payload, "half_angle_deg", 30.0)
    density = _positive(payload, "liquid_density_kg_m3", 998.0)
    sheet = impinging.like_doublet(
        jet_diameter_m=diameter, jet_velocity_m_s=velocity, half_angle_deg=angle, liquid_density_kg_m3=density,
        liquid_viscosity_pa_s=_positive(payload, "liquid_viscosity_pa_s", 1.0e-3),
        surface_tension_n_m=_positive(payload, "surface_tension_n_m", 0.0728),
        gas_density_kg_m3=_positive(payload, "gas_density_kg_m3", 2.0))
    outline = [{"azimuth_deg": azimuth, "thickness_m": impinging.sheet_thickness(
        jet_diameter_m=diameter, half_angle_deg=angle, radius_m=sheet.breakup_length_m, azimuth_deg=azimuth)}
        for azimuth in _linspace(-180.0, 180.0, 121)]
    drops = spray.LogNormalSpray(sheet.drop_diameter_m, _number(payload, "spray_deviation", 1.6))
    distribution = [{"diameter_m": drops.diameter_at(fraction), "volume_fraction": fraction}
                    for fraction in _linspace(0.005, 0.995, 100)]
    second = impinging.Jet(
        _positive(payload, "second_jet_mass_flow_kg_s", 0.006), _positive(payload, "second_jet_density_kg_m3", 800.0),
        _positive(payload, "second_jet_diameter_m", 0.9e-3), _number(payload, "second_jet_angle_deg", 30.0))
    first_flow = density * velocity * 0.25 * pi * diameter ** 2
    unlike = None if angle >= 90.0 else impinging.unlike_doublet(
        impinging.Jet(first_flow, density, diameter, angle), second)
    return _clean({"sheet": sheet, "outline": outline, "sauter_mean_diameter_m": drops.mean_diameter(3.0, 2.0),
                   "distribution": distribution, "unlike": unlike, "warnings": list(sheet.warnings)})


@numeric_range_guard("passage_length_m")
def passage_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Resonances and injection admittance of injector passages [1]_.

    Parameters
    ----------
    payload : dict
        fluid : str, default "stated"
            ``stated`` uses the two values below; a reference fluid or
            ``nitrous_oxide`` takes them from its equation of state.
        fluid_temperature_k : float, default 115
        density_kg_m3, sound_speed_m_s : float, default 1100, 850
        element_count : int, default 42
        passage_length_m, passage_diameter_m, end_correction_m : float, default 0.068, 0.0036, 0
        mass_flow_kg_s, total_mass_flow_kg_s : float, default 5.6, 6.7
        chamber_pressure_pa, inlet_pressure_drop_pa, exit_pressure_drop_pa : float, default 7e6, 1e6, 0
        maximum_frequency_hz : float, default 2.6 times the half-wave frequency

    Returns
    -------
    dict
        Fluid, velocity, impedance ratio, matched drop, ``modes`` and the
        curve of ``|G|`` and its phase, with that of a matched inlet.

    References
    ----------
    .. [1] NASA-SP-194-1972. NASA SP-194, 1972, Sect. 5.4.1,
           https://ntrs.nasa.gov/citations/19720026079
    """
    pressure = _positive(payload, "chamber_pressure_pa", 7.0e6)
    drop = _number(payload, "inlet_pressure_drop_pa", 1.0e6)
    density = _positive(payload, "density_kg_m3", 1100.0)
    speed = _positive(payload, "sound_speed_m_s", 850.0)
    temperature = _positive(payload, "fluid_temperature_k", 115.0)
    name = _text(payload, "fluid", "stated")
    if name != "stated":
        if name != "nitrous_oxide" and name not in REFERENCE_FLUID_KEYS:
            raise InputError("Unknown fluid.", field="fluid",
                             details={"supported": ["stated", "nitrous_oxide", *REFERENCE_FLUID_KEYS]})
        fluid = nitrous_oxide.nitrous_oxide() if name == "nitrous_oxide" else reference_fluid(name)
        state = fluid.state_tp(temperature, pressure)
        density, speed = state.density_kg_m3, state.speed_of_sound_m_s
    total = _positive(payload, "total_mass_flow_kg_s", 6.7)
    flow = _positive(payload, "mass_flow_kg_s", 5.6)
    if flow > total:
        raise InputError("mass_flow_kg_s cannot exceed total_mass_flow_kg_s.", field="mass_flow_kg_s")

    def build(inlet_drop: float) -> element_dynamics.InjectorPassage:
        return element_dynamics.InjectorPassage(
            count=_integer(payload, "element_count", 42, 1, 100000),
            length_m=_positive(payload, "passage_length_m", 0.068),
            area_m2=0.25 * pi * _positive(payload, "passage_diameter_m", 0.0036) ** 2,
            end_correction_m=_number(payload, "end_correction_m", 0.0), density_kg_m3=density, sound_speed_m_s=speed,
            mass_flow_kg_s=flow, inlet_pressure_drop_pa=inlet_drop,
            exit_pressure_drop_pa=_number(payload, "exit_pressure_drop_pa", 0.0))

    passage = build(drop)
    matched = build(element_dynamics.matched_pressure_drop(passage))
    half_wave = 0.5 / passage.transit_time_s
    top = _positive(payload, "maximum_frequency_hz", 2.6 * half_wave)
    if top > 100.0 * half_wave:
        raise InputError("maximum_frequency_hz is too high for this passage.", field="maximum_frequency_hz")
    curve = []
    for frequency in _linspace(0.002 * top, top, 400):
        values = []
        for item in (passage, matched):
            try:
                values.append(item.admittance(2j * pi * frequency, total_mass_flow_kg_s=total,
                                              chamber_pressure_pa=pressure))
            except RocketPropulsionError as error:
                if error.code != "resonance":
                    raise
                values.append(complex("inf"))
        curve.append({"frequency_hz": frequency, "magnitude": abs(values[0]), "phase_deg": degrees(
            cmath.phase(values[0])), "matched_magnitude": abs(values[1])})
    modes: list[element_dynamics.PassageMode] = []
    if abs(passage.inlet_impedance_ratio - 1.0) > 1e-6:
        modes = list(element_dynamics.passage_modes(passage, 4))
    return _clean({
        "fluid": {"density_kg_m3": density, "sound_speed_m_s": speed}, "velocity_m_s": passage.velocity_m_s,
        "inlet_impedance_ratio": passage.inlet_impedance_ratio,
        "matched_pressure_drop_pa": matched.inlet_pressure_drop_pa, "modes": modes, "curve": curve})


@numeric_range_guard("post_length_m")
def gas_post_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Resonances and injection admittance of gas posts [1]_.

    Parameters
    ----------
    payload : dict
        fluid : str, default "oxygen"
            A fluid of :data:`rocket_propulsion.injection.injected_state.INJECTED_FLUIDS`,
            or ``stated`` for the two values below.
        fluid_temperature_k : float, default 700
        density_kg_m3, sound_speed_m_s : float, default 40, 500
            For ``stated``.
        post_count : int, default 19
        post_length_m, post_diameter_m : float, default 0.10, 0.012
        post_inlet : {"choked", "plenum"}, default "choked"
        post_inlet_loss : float, default 0
            Velocity heads lost at a plenum inlet.
        mass_flow_kg_s, total_mass_flow_kg_s : float, default 8, 10
            Flow of the posts and of all propellant.
        chamber_pressure_pa, chamber_radius_m : float, default 7e6, 0.10
        maximum_frequency_hz : float, default 2.6 times the half-wave frequency

    Returns
    -------
    dict
        ``fluid``, velocity and Mach number in the posts, inlet reflection,
        ``modes`` and the curve of ``|G|`` and its phase.

    References
    ----------
    .. [1] NASA-SP-194-1972. NASA SP-194, 1972, Sect. 5.4.1,
           https://ntrs.nasa.gov/citations/19720026079
    """
    pressure = _positive(payload, "chamber_pressure_pa", 7.0e6)
    density = _positive(payload, "density_kg_m3", 40.0)
    speed = _positive(payload, "sound_speed_m_s", 500.0)
    temperature = _positive(payload, "fluid_temperature_k", 700.0)
    name, gruneisen = _text(payload, "fluid", "oxygen"), None
    if name != "stated":
        state = injected_state.injected_state(name, temperature_k=temperature, pressure_pa=pressure)
        if state.phase == "liquid":
            raise InputError("This fluid is liquid at the injector; use the liquid passage.", field="fluid_temperature_k")
        density, speed, gruneisen = state.density_kg_m3, state.sound_speed_m_s, state.gruneisen
    elif density * speed ** 2 <= pressure:
        raise InputError("The stated density and sound speed are too low for a gas at the chamber pressure: "
                         "rho c^2/p must exceed 1.", field="sound_speed_m_s")
    total = _positive(payload, "total_mass_flow_kg_s", 10.0)
    flow = _positive(payload, "mass_flow_kg_s", 8.0)
    if flow > total:
        raise InputError("mass_flow_kg_s cannot exceed total_mass_flow_kg_s.", field="mass_flow_kg_s")
    inlet = _text(payload, "post_inlet", "choked")
    if inlet not in ("choked", "plenum"):
        raise InputError("post_inlet must be choked or plenum.", field="post_inlet")
    post = gas_post.GasPost(
        _integer(payload, "post_count", 19, 1, 100000), _positive(payload, "post_length_m", 0.10),
        0.25 * pi * _positive(payload, "post_diameter_m", 0.012) ** 2, density, speed, density * speed ** 2 / pressure,
        flow, "choked" if inlet == "choked" else "plenum", _number(payload, "post_inlet_loss", 0.0), gruneisen)
    # The density of the burned gas only enters the volume of the stream, which is not shown here.
    stream = gas_post.gas_post_stream(
        post, flow_share=flow / total, chamber_area_m2=pi * _positive(payload, "chamber_radius_m", 0.10) ** 2,
        burned_density_kg_m3=density, time_lag_s=0.0)
    half_wave = 0.5 * speed * (1.0 - post.mach_number ** 2) / post.length_m
    top = _positive(payload, "maximum_frequency_hz", 2.6 * half_wave)
    if top > 100.0 * half_wave:
        raise InputError("maximum_frequency_hz is too high for this post.", field="maximum_frequency_hz")
    curve = []
    for frequency in _linspace(0.002 * top, top, 400):
        value = stream.admittance(2j * pi * frequency)
        curve.append({"frequency_hz": frequency, "magnitude": abs(value), "phase_deg": degrees(cmath.phase(value))})
    return _clean({
        "fluid": {"density_kg_m3": density, "sound_speed_m_s": speed}, "velocity_m_s": post.velocity_m_s,
        "mach_number": post.mach_number, "inlet_reflection": post.inlet_reflection,
        "modes": list(gas_post.gas_post_modes(post, 4)), "curve": curve})


@numeric_range_guard("dome_volume_m3")
def gas_dome_route(payload: dict[str, Any]) -> dict[str, Any]:
    """How the flow of a cold gas from a dome through short annuli follows the chamber pressure [1]_.

    Parameters
    ----------
    payload : dict
        fluid : str, default "parahydrogen"
            A fluid of :data:`rocket_propulsion.injection.injected_state.INJECTED_FLUIDS`, or ``stated`` for the two values below.
        fluid_temperature_k : float, default 60
        density_kg_m3, sound_speed_m_s : float, default 8, 700
            For ``stated``.
        dome_volume_m3, entrance_area_m2, exit_area_m2, passage_inertia_per_m : float, default 7.54e-4, 5.88e-3, 2.98e-3, 2.66
            Dome and annuli of all elements together; the last is the sum of length over section along the passage.
        mass_flow_kg_s, total_mass_flow_kg_s : float, default 4.67, 28.1
            Flow of this gas and of all propellant.
        chamber_pressure_pa : float, default 2.07e6
        maximum_frequency_hz : float, default 8000

    Returns
    -------
    dict
        ``fluid``, the pressure drops, the resonance of dome and annulus, ``curve`` with ``|G|`` and its phase over the frequency, and ``temperature_curve`` with
        the largest response and the drop over the temperature of the gas.

    References
    ----------
    .. [1] NASA-TN-D-4040-FEILER-HEIDMANN-1967. NASA TN D-4040, 1967, https://ntrs.nasa.gov/citations/19670019411
    """
    pressure, temperature = _positive(payload, "chamber_pressure_pa", 2.07e6), _positive(payload, "fluid_temperature_k", 60.0)
    stated = _positive(payload, "density_kg_m3", 8.0), _positive(payload, "sound_speed_m_s", 700.0)
    volume, entrance, leaving = _positive(payload, "dome_volume_m3", 7.54e-4), _positive(payload, "entrance_area_m2", 5.88e-3), _positive(payload, "exit_area_m2", 2.98e-3)
    inertia = _positive(payload, "passage_inertia_per_m", 2.66)
    flow, total = _positive(payload, "mass_flow_kg_s", 4.67), _positive(payload, "total_mass_flow_kg_s", 28.1)
    if flow > total:
        raise InputError("mass_flow_kg_s cannot exceed total_mass_flow_kg_s.", field="mass_flow_kg_s")
    name, top = _text(payload, "fluid", "parahydrogen"), _positive(payload, "maximum_frequency_hz", 8000.0)

    def dome_at(at: float) -> GasDome:
        density, speed = stated
        if name != "stated":
            state = injected_state.injected_state(name, temperature_k=at, pressure_pa=pressure)
            if state.phase == "liquid":
                raise InputError("This fluid is liquid at the injector; use the liquid passage.", field="fluid_temperature_k")
            density, speed = state.density_kg_m3, state.sound_speed_m_s
        return GasDome(volume, entrance, leaving, inertia, density, speed, flow)

    def answer(dome: GasDome, frequency: float) -> complex:
        return dome.admittance(2j * pi * frequency, total_mass_flow_kg_s=total, chamber_pressure_pa=pressure)

    dome, places = dome_at(temperature), _linspace(0.005 * top, top, 200)
    found = [(frequency, answer(dome, frequency)) for frequency in places]
    peak = max(found, key=lambda item: abs(item[1]))
    over = []
    if name != "stated":
        for at in _linspace(0.6 * temperature, 2.0 * temperature, 29):
            try:
                other = dome_at(at)
            except (DomainError, InputError):
                continue
            over.append({"temperature_k": at, "largest_response": max(abs(answer(other, frequency)) for frequency in places[::4]),
                         "pressure_drop_pa": (other.entrance_drop_pa or 0.0) + (other.exit_drop_pa or 0.0)})
    drop = (dome.entrance_drop_pa or 0.0) + (dome.exit_drop_pa or 0.0)
    return _clean({
        "fluid": {"density_kg_m3": dome.density_kg_m3, "sound_speed_m_s": dome.sound_speed_m_s}, "entrance_drop_pa": dome.entrance_drop_pa, "exit_drop_pa": dome.exit_drop_pa,
        "drop_over_chamber_pressure": drop / pressure, "resonance_hz": dome.resonance_hz, "peak": {"frequency_hz": peak[0], "magnitude": abs(peak[1])},
        "curve": [{"frequency_hz": frequency, "magnitude": abs(value), "phase_deg": degrees(cmath.phase(value))} for frequency, value in found], "temperature_curve": over,
        "warnings": []})


@numeric_range_guard("annulus_outer_diameter_m")
def coaxial_flame_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Length of the flame of a coaxial element, and what the gap of the fuel does to it [1]_.

    Parameters
    ----------
    payload : dict
        propellant_pair : {"LOX_LH2", "LOX_CH4"}, default "LOX_LH2"
        chamber_pressure_pa : float, default 7e6
        mass_flow_kg_s, oxidizer_fuel_ratio : float, default 5.56, 4 (3.4 for methane)
            Of all elements together.
        element_count : int, default 42
        oxidizer_temperature_k, fuel_temperature_k : float, default 112, 94 (250 for methane)
            At the injector.
        post_inner_diameter_m, post_outer_diameter_m, annulus_outer_diameter_m : float, default 0.0036, 0.004, 0.0045
            The oxidizer flows inside the post, the fuel in the gap around it.

    Returns
    -------
    dict
        ``flame``, ``element`` with the flows and the injected densities, ``burned`` with the share of the oxidizer that has burned
        over the distance, and ``gap_curve`` with the length over the width of the gap at the same flows; its length is null where the
        flame does not close as the model assumes.

    References
    ----------
    .. [1] SCHUMAKER-2008-COAX. Schumaker and Driscoll, AIAA 2008-5022, 2008, Eqs. (3)-(9).
    """
    pair = _text(payload, "propellant_pair", "LOX_LH2")
    if pair not in ("LOX_LH2", "LOX_CH4"):
        raise InputError("The flame needs an equation of state for both propellants.", field="propellant_pair",
                         details={"supported": ["LOX_LH2", "LOX_CH4"]})
    pressure = _positive(payload, "chamber_pressure_pa", 7.0e6)
    temperatures = {"oxidizer": _positive(payload, "oxidizer_temperature_k", 112.0),
                    "fuel": _positive(payload, "fuel_temperature_k", 94.0 if pair == "LOX_LH2" else 250.0)}
    states = {}
    for role, name in zip(("oxidizer", "fuel"), injected_state.PROPELLANT_FLUIDS[pair], strict=True):
        assert name is not None  # both pairs have equations of state
        with fields_named({"temperature_k": f"{role}_temperature_k", "pressure_pa": "chamber_pressure_pa"}):
            states[role] = injected_state.injected_state(name, temperature_k=temperatures[role], pressure_pa=pressure)
    oxidizer, fuel = (coaxial_flame.injected_stream(states[role]) for role in ("oxidizer", "fuel"))
    ratio, count = _positive(payload, "oxidizer_fuel_ratio", 4.0 if pair == "LOX_LH2" else 3.4), _integer(payload, "element_count", 42, 1, 100000)
    each = _positive(payload, "mass_flow_kg_s", 5.56) / count
    flows = {"inner_mass_flow_kg_s": each * ratio / (1.0 + ratio), "outer_mass_flow_kg_s": each / (1.0 + ratio)}
    inner, wall = _positive(payload, "post_inner_diameter_m", 0.0036), _positive(payload, "post_outer_diameter_m", 0.004)

    def burn(outside: float) -> coaxial_flame.CoaxialFlame:
        return coaxial_flame.coaxial_flame(coaxial_flame.CoaxialElement(inner, wall, outside), oxidizer, fuel, pressure_pa=pressure, **flows)

    outside = _positive(payload, "annulus_outer_diameter_m", 0.0045)
    if wall <= inner:
        raise DomainError("The post needs a wall: its outer diameter must exceed the inner one.", field="post_outer_diameter_m")
    if outside <= wall:
        raise DomainError("The fuel needs a gap: its outer diameter must exceed that of the post.", field="annulus_outer_diameter_m")
    with fields_named({"open_flame": "oxidizer_fuel_ratio", "slow_annulus": "annulus_outer_diameter_m"}):
        flame = burn(outside)
    gaps = []
    for width in _linspace(0.4, 2.0, 33):
        gap = 0.5 * width * (outside - wall)
        point: dict[str, Any] = {"gap_m": gap, "length_m": None, "shortest_m": None, "longest_m": None}
        try:
            other = burn(wall + 2.0 * gap)
        except DomainError as error:
            if error.code != "slow_annulus":
                raise
        else:
            point.update(length_m=other.length_m, shortest_m=other.shortest_m, longest_m=other.longest_m)
        gaps.append(point)
    burned = [{"x_m": x, **{name: min(1.0, x / length) for name, length in (
        ("nominal", flame.length_m), ("shortest", flame.shortest_m), ("longest", flame.longest_m))}}
        for x in _linspace(0.0, flame.longest_m, 61)]
    return _clean({
        "flame": {name: getattr(flame, name) for name in (
            "length_m", "shortest_m", "longest_m", "stoichiometric_mole_fraction", "stoichiometric_volume_fraction", "momentum_flux_ratio",
            "effective_momentum_flux_ratio", "effective_density_kg_m3", "flame_temperature_k", "inner_excess")},
        "element": {"oxidizer_mass_flow_kg_s": flows["inner_mass_flow_kg_s"], "fuel_mass_flow_kg_s": flows["outer_mass_flow_kg_s"],
                    "oxidizer_velocity_m_s": flame.inner_velocity_m_s, "fuel_velocity_m_s": flame.outer_velocity_m_s,
                    "velocity_ratio": flame.outer_velocity_m_s / flame.inner_velocity_m_s, "oxidizer_density_kg_m3": oxidizer.density_kg_m3,
                    "fuel_density_kg_m3": fuel.density_kg_m3, "fuel_phase": states["fuel"].phase},
        "burned": burned, "gap_curve": gaps, "warnings": list(flame.warnings)})


INJECTION_ROUTES = {
    "/api/v1/injection/coaxial-flame": coaxial_flame_route,
    "/api/v1/injection/flashing": flashing_route,
    "/api/v1/injection/gas-dome": gas_dome_route,
    "/api/v1/injection/gas-post": gas_post_route,
    "/api/v1/injection/impinging": impinging_route,
    "/api/v1/injection/passage": passage_route,
    "/api/v1/injection/plain-orifice": plain_orifice_route,
    "/api/v1/injection/swirl": swirl_route,
}
