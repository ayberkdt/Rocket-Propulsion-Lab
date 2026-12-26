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

from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import replace
from math import fsum, pi, radians, sqrt
from typing import Any, NamedTuple

from rocket_propulsion.acoustics import (
    absorbers,
    chamber_modes,
    combustion_response,
    gas_profile,
    limit_cycle,
    nozzle_admittance,
    sensitivity,
    spray_response,
    transfer_function,
    vaporization_response,
)
from rocket_propulsion.api.aero_routes import _clean, _integer, _linspace, _number, _positive, _text
from rocket_propulsion.api.combustion_dynamics_routes import _chamber_state
from rocket_propulsion.api.design_routes import _optional_number
from rocket_propulsion.api.request import Request
from rocket_propulsion.api.thermal_routes import _flag
from rocket_propulsion.core.errors import ConvergenceError, InputError, RocketPropulsionError
from rocket_propulsion.core.grid_error import two_grids
from rocket_propulsion.core.validation import numeric_range_guard
from rocket_propulsion.injection import element_dynamics, gas_post, injected_state, spray
from rocket_propulsion.thermochemistry import (
    CondensedReactant,
    PropellantPair,
    get_propellant_pair,
    get_reactant,
)
from rocket_propulsion.thermochemistry.combustion_instability import transverse_eigenvalue

#: Work limit of one request; a chamber that needs more is refused with ``contour_budget``.
_EVALUATIONS = 6000
#: Usual injection temperature of a propellant that enters as gas, K.
_GAS_TEMPERATURE = {"parahydrogen": 100.0, "methane": 250.0, "oxygen": 700.0}


class _InjectedGas(NamedTuple):
    """A propellant that enters as gas."""

    share: float
    density_kg_m3: float
    sound_speed_m_s: float
    #: None for a stated gas, which is taken as ideal.
    gruneisen: float | None = None
    #: Enthalpy above the stored liquid; None for a stated gas, whose temperature is unknown.
    enthalpy_rise_j_kg: float | None = None


class _Flame(NamedTuple):
    """Combustion planes with the gas between them; no layers in uniform gas."""

    planes: tuple[chamber_modes.CombustionPlane, ...]
    layers: tuple[chamber_modes.GasLayer, ...]
    stations: tuple[gas_profile.GasStation, ...]
    injected: dict[str, _InjectedGas]


class _Response(NamedTuple):
    """Response of the propellant, data of the injector element, and the fit of a table.

    ``placed`` turns a table into the response of the propellant.
    """

    propellant: Any
    passage: dict[str, Any] | None = None
    gas_post: dict[str, Any] | None = None
    fitted: transfer_function.TransferFunctionResponse | None = None
    placed: Callable[[transfer_function.TransferFunctionResponse], Any] | None = None


def _enthalpy_basis(payload: dict[str, Any]) -> str:
    """Whether the burned gas starts from the propellants as injected or as stored."""
    basis = _text(payload, "propellant_enthalpy",
                  "storage" if _text(payload, "gas_profile", "uniform") == "uniform" else "injected")
    if basis not in ("storage", "injected"):
        raise InputError("propellant_enthalpy must be storage or injected.", field="propellant_enthalpy")
    return basis


def _gas_state(payload: dict[str, Any], pair: PropellantPair, pressure: float, ratio: float,
               injected: dict[str, _InjectedGas]) -> dict[str, float]:
    """Combustion gas from the equilibrium state, the enthalpy it starts with and a sound-speed factor."""
    factor = _positive(payload, "sound_speed_factor", 1.0)
    if not 0.3 <= factor <= 1.2:
        raise InputError("sound_speed_factor must be from 0.3 to 1.2.", field="sound_speed_factor")
    rise = 0.0 if _enthalpy_basis(payload) == "storage" else fsum(
        item.share * (item.enthalpy_rise_j_kg or 0.0) for item in injected.values())
    state = _chamber_state(pair.key, pressure, ratio, rise)
    speed = factor * state["sound_speed_m_s"]
    return {"temperature_k": state["temperature_k"], "gamma": state["gamma"], "pressure_pa": pressure,
            "sound_speed_m_s": speed, "density_kg_m3": state["gamma"] * pressure / speed ** 2,
            "equilibrium_sound_speed_m_s": state["sound_speed_m_s"], "oxidizer_fuel_ratio": ratio,
            "propellant_enthalpy_rise_j_kg": rise}


def _injected_gases(payload: dict[str, Any], pair: PropellantPair, pressure: float,
                    ratio: float) -> dict[str, _InjectedGas]:
    """Propellants that enter as gas, at the chamber pressure."""
    oxidizer, fuel = injected_state.PROPELLANT_FLUIDS.get(pair.key, (None, None))
    storage = {"fuel": pair.fuel_reactant, "oxidizer": pair.oxidizer_reactant}
    stated = (
        ("fuel", fuel, _text(payload, "fuel_state", "gas" if fuel else "liquid"),
         _positive(payload, "fuel_temperature_k", _GAS_TEMPERATURE.get(fuel or "", 300.0)),
         _number(payload, "fuel_density_kg_m3", 0.0), _number(payload, "fuel_sound_speed_m_s", 0.0), 1.0 / (1.0 + ratio)),
        ("oxidizer", oxidizer, _text(payload, "oxidizer_state", "liquid"),
         _positive(payload, "oxidizer_temperature_k", _GAS_TEMPERATURE.get(oxidizer or "", 300.0)),
         _number(payload, "oxidizer_density_kg_m3", 0.0), _number(payload, "oxidizer_sound_speed_m_s", 0.0),
         ratio / (1.0 + ratio)))
    found = {}
    for name, fluid, state, temperature, density, speed, share in stated:
        if state == "liquid":
            continue
        if state == "stated":
            for value, field in ((density, f"{name}_density_kg_m3"), (speed, f"{name}_sound_speed_m_s")):
                if value <= 0.0:
                    raise InputError(f"A stated gas needs {field}.", field=field)
            found[name] = _InjectedGas(share, density, speed)
            continue
        if state not in ("gas", "vapor"):
            raise InputError(f"{name}_state must be liquid, vapor, gas or stated.", field=f"{name}_state")
        if fluid is None:
            raise InputError(f"No equation of state is available for the {name} of this pair; state its density and "
                             "sound speed.", field=f"{name}_state")
        injected = injected_state.vapor_state(fluid, pressure_pa=pressure) if state == "vapor" else (
            injected_state.injected_state(fluid, temperature_k=temperature, pressure_pa=pressure))
        if injected.phase == "liquid":
            raise InputError(f"The {name} is liquid at this temperature and pressure; choose liquid or vapor.",
                             field=f"{name}_temperature_k", details={"density_kg_m3": injected.density_kg_m3})
        reactant = get_reactant(storage[name])
        rise = injected_state.enthalpy_above_storage(
            injected, storage_temperature_k=reactant.temperature_k) if isinstance(reactant, CondensedReactant) else None
        found[name] = _InjectedGas(share, injected.density_kg_m3, injected.sound_speed_m_s, injected.gruneisen, rise)
    return found


@contextmanager
def _about(field: str) -> Iterator[None]:
    """Name the request field in an error of the library."""
    try:
        yield
    except RocketPropulsionError as error:
        error.field = field
        raise


def _table(payload: dict[str, Any], field: str, columns: tuple[str, ...]) -> list[list[float]]:
    """Columns of a table sent as a list of rows."""
    rows = payload.get(field)
    if not isinstance(rows, list) or len(rows) < 2 or not all(
            isinstance(row, list) and len(row) == len(columns) for row in rows):
        raise InputError(f"{field} must be a list of at least two rows [{', '.join(columns)}].", field=field)
    return [_rates([row[k] for row in rows], field) for k in range(len(columns))]


def _flame_planes(payload: dict[str, Any], length: float, gas: dict[str, float],
                  injected: dict[str, _InjectedGas]) -> _Flame:
    """Combustion planes and, unless the gas is uniform, the gas between them and its profile."""
    profile = _text(payload, "gas_profile", "uniform")
    layered = profile != "uniform"
    kind = _text(payload, "combustion_distribution", "uniform" if layered else "face")
    count = _integer(payload, "combustion_planes", 20 if layered else 8, 4 if layered else 1, MAXIMUM_PLANES)
    extent = _number(payload, "combustion_length_m", 0.5 * length)
    generalized = _number(payload, "generalized_length_m", 0.3)
    if profile not in ("uniform", "layered", "table"):
        raise InputError("gas_profile must be uniform, layered or table.", field="gas_profile")
    if profile == "table":
        columns = _table(payload, "gas_table", ("position_m", "burned_fraction", "density_kg_m3", "sound_speed_m_s",
                                                "velocity_m_s"))
        if columns[0][-1] > length:
            raise InputError("The table reaches beyond the chamber.", field="gas_table")
        with _about("gas_table"):
            flame = gas_profile.tabulated_flame(
                positions_m=columns[0], burned_fractions=columns[1], densities_kg_m3=columns[2],
                sound_speeds_m_s=columns[3], velocities_m_s=columns[4], planes=count)
        # Only ratios to the last row are used; the absolute values are those of the combustion gas.
        return _Flame(flame.combustion, flame.layers, tuple(gas_profile.GasStation(
            station.position_m, station.burned_fraction, layer.density_ratio * gas["density_kg_m3"],
            layer.sound_speed_ratio * gas["sound_speed_m_s"], station.velocity_ratio)
            for station, layer in zip(flame.stations, flame.layers)), injected)
    if kind not in ("face", "uniform", "vaporization"):
        raise InputError("combustion_distribution must be face, uniform or vaporization.", field="combustion_distribution")
    if kind == "uniform" and not 0.0 < extent <= length:
        raise InputError("combustion_length_m must lie inside the chamber.", field="combustion_length_m")
    if layered:
        if kind == "face":
            raise InputError("Layered gas needs a flame of some length: choose uniform or vaporization.",
                             field="combustion_distribution")
        flame = gas_profile.stratified_flame(
            burned_density_kg_m3=gas["density_kg_m3"], burned_sound_speed_m_s=gas["sound_speed_m_s"],
            unburned=[gas_profile.UnburnedGas(item.share, item.density_kg_m3, item.sound_speed_m_s)
                      for item in injected.values()],
            position_of=(lambda burned: extent * burned) if kind == "uniform" else (
                lambda burned: spray.vaporization_station(burned, chamber_length_m=length,
                                                          generalized_length_m=generalized)),
            planes=count)
        return _Flame(flame.combustion, flame.layers, flame.stations, injected)
    if kind == "face":
        planes: tuple[chamber_modes.CombustionPlane, ...] = (chamber_modes.CombustionPlane(0.0, 1.0),)
    elif kind == "uniform":
        planes = tuple(chamber_modes.CombustionPlane(extent * (k + 0.5) / count, 1.0 / count) for k in range(count))
    else:
        planes = spray.vaporization_planes(chamber_length_m=length, generalized_length_m=generalized,
                                           planes=count).planes
    return _Flame(planes, (), (), injected)


def _bare_chamber(payload: dict[str, Any]) -> tuple[chamber_modes.AcousticChamber, dict[str, float], _Flame]:
    """Chamber without absorbers, its combustion gas and its flame."""
    pair = get_propellant_pair(_text(payload, "propellant_pair", "LOX_CH4"))
    ratio = _positive(payload, "oxidizer_fuel_ratio", pair.reference_oxidizer_fuel_ratio)
    pressure = _positive(payload, "chamber_pressure_pa", 7.0e6)
    injected = _injected_gases(payload, pair, pressure, ratio)
    gas = _gas_state(payload, pair, pressure, ratio, injected)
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
    flame = _flame_planes(payload, length, gas, injected)
    chamber = chamber_modes.AcousticChamber(
        radius_m=radius, length_m=length, sound_speed_m_s=gas["sound_speed_m_s"], density_kg_m3=gas["density_kg_m3"],
        gamma=gas["gamma"], nozzle=contour, combustion=flame.planes, layers=flame.layers)
    return chamber, gas, flame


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


def _outside_slot(chamber: chamber_modes.AcousticChamber, ring: absorbers.AbsorberRing) -> tuple[
        tuple[chamber_modes.CombustionPlane, ...], tuple[chamber_modes.GasLayer, ...]]:
    """Combustion planes with those inside the slot moved to its nearer edge, and their gas.

    The acoustic model has no combustion inside a slot. Planes that meet are merged, and the
    gas between them is dropped.
    """
    start = max(ring.axial_position_m - 0.5 * ring.slot_width_m, 0.0)
    end = ring.axial_position_m + 0.5 * ring.slot_width_m
    planes: list[chamber_modes.CombustionPlane] = []
    layers = list(chamber.layers[:1])
    for index, plane in enumerate(chamber.combustion):
        position, fraction = plane.position_m, plane.fraction
        if start < position < end:
            upstream = position < ring.axial_position_m and not (chamber.layers and start == 0.0)
            position = start if upstream else end
        if planes and planes[-1].position_m == position:
            fraction += planes.pop().fraction
            layers = layers[:-1] if chamber.layers else layers
        planes.append(chamber_modes.CombustionPlane(position, fraction))
        if chamber.layers:
            layers.append(chamber.layers[index + 1])
    return tuple(planes), tuple(layers)


def _with_absorbers(payload: dict[str, Any], bare: chamber_modes.AcousticChamber,
                    pressure: float) -> chamber_modes.AcousticChamber | None:
    ring = _absorber_ring(payload, bare, pressure)
    amplitude = _number(payload, "absorber_amplitude_fraction", 0.05)
    if ring is None:
        return None
    combustion, layers = _outside_slot(bare, ring)
    return chamber_modes.AcousticChamber(
        radius_m=bare.radius_m, length_m=bare.length_m, sound_speed_m_s=bare.sound_speed_m_s,
        density_kg_m3=bare.density_kg_m3, gamma=bare.gamma, nozzle=bare.nozzle,
        combustion=combustion, layers=layers, absorbers=(ring,),
        absorber_pressure_amplitude_pa=amplitude * pressure)


def _gas_posts(payload: dict[str, Any], bare: chamber_modes.AcousticChamber, gas: dict[str, float],
               mass_flow: float, injected: dict[str, _InjectedGas]) -> _Response:
    """Injection coupling through gas posts, and their resonances."""
    name = _text(payload, "post_propellant", "oxidizer")
    if name not in ("fuel", "oxidizer"):
        raise InputError("post_propellant must be fuel or oxidizer.", field="post_propellant")
    count = _integer(payload, "post_count", 19, 1, 20000)
    length, diameter = _positive(payload, "post_length_m", 0.10), _positive(payload, "post_diameter_m", 0.012)
    loss, index = _number(payload, "post_inlet_loss", 0.0), _number(payload, "flow_interaction_index", 1.0)
    lag, velocity = _number(payload, "injection_time_lag_s", 1.0e-4), _number(
        payload, "injection_axial_velocity_m_s", 0.0)
    state = injected.get(name)
    if state is None:
        raise InputError(f"The gas posts carry the {name}, so {name}_state must be gas or stated.",
                         field=f"{name}_state")
    inlet = _text(payload, "post_inlet", "choked")
    if inlet not in ("choked", "plenum"):
        raise InputError("post_inlet must be choked or plenum.", field="post_inlet")
    exponent = state.density_kg_m3 * state.sound_speed_m_s ** 2 / gas["pressure_pa"]
    if state.gruneisen is None and exponent <= 1.0:
        raise InputError("The stated density and sound speed are too low for a gas at the chamber pressure: "
                         "rho c^2/p must exceed 1.", field=f"{name}_sound_speed_m_s")
    with _about("post_diameter_m"):
        post = gas_post.GasPost(count, length, 0.25 * pi * diameter ** 2, state.density_kg_m3, state.sound_speed_m_s,
                                exponent, state.share * mass_flow, "choked" if inlet == "choked" else "plenum", loss,
                                state.gruneisen)
    stream = gas_post.gas_post_stream(
        post, flow_share=state.share, chamber_area_m2=pi * bare.radius_m ** 2,
        burned_density_kg_m3=gas["density_kg_m3"], time_lag_s=lag, interaction_index=index,
        axial_velocity_m_s=None if velocity == 0.0 else velocity)
    return _Response(combustion_response.InjectionCoupledResponse((stream,)), gas_post={
        "velocity_m_s": post.velocity_m_s, "mach_number": post.mach_number,
        "inlet_reflection": post.inlet_reflection, "resonances": list(gas_post.gas_post_modes(post, 4))})


def _liquid_passages(payload: dict[str, Any], pressure: float, mass_flow: float) -> _Response:
    """Injection coupling through liquid passages, and their resonances."""
    share = _number(payload, "passage_flow_share", 0.75)
    passage = element_dynamics.InjectorPassage(
        count=_integer(payload, "element_count", 90, 1, 20000),
        length_m=_positive(payload, "passage_length_m", 0.070),
        area_m2=0.25 * pi * _positive(payload, "passage_diameter_m", 0.0040) ** 2,
        end_correction_m=_number(payload, "passage_end_correction_m", 0.0),
        density_kg_m3=_positive(payload, "passage_density_kg_m3", 1100.0),
        sound_speed_m_s=_positive(payload, "passage_sound_speed_m_s", 850.0),
        mass_flow_kg_s=share * mass_flow, inlet_pressure_drop_pa=_number(
            payload, "passage_drop_fraction", 0.15) * pressure,
        exit_pressure_drop_pa=_number(payload, "passage_exit_drop_fraction", 0.0) * pressure)
    lag = _number(payload, "injection_time_lag_s", 1.0e-4)
    velocity = _number(payload, "injection_axial_velocity_m_s", 0.0)
    if share > 1.0:
        raise InputError("passage_flow_share must be at most 1.", field="passage_flow_share")
    stream = passage.stream(total_mass_flow_kg_s=mass_flow, chamber_pressure_pa=pressure, time_lag_s=lag,
                            axial_velocity_m_s=None if velocity == 0.0 else velocity)
    ratio = passage.inlet_impedance_ratio
    return _Response(combustion_response.InjectionCoupledResponse((stream,)), passage={
        "velocity_m_s": passage.velocity_m_s, "inlet_impedance_ratio": ratio,
        "matched_pressure_drop_pa": element_dynamics.matched_pressure_drop(passage),
        "resonances": [] if abs(ratio - 1.0) < 1e-6 else list(element_dynamics.passage_modes(passage, 4))})


def _response(payload: dict[str, Any], bare: chamber_modes.AcousticChamber, gas: dict[str, float],
              mass_flow: float, flame: _Flame) -> _Response:
    """Response of the propellant to the pressure."""
    kind = _text(payload, "response_model", "constant")
    if kind == "constant":
        return _Response(None)
    if kind == "time_lag":
        return _Response(combustion_response.SensitiveTimeLag(
            _number(payload, "interaction_index", 0.6), _number(payload, "sensitive_time_lag_s", 1.5e-4)))
    if kind == "vaporization":
        return _Response(vaporization_response.VaporizationResponse.from_half_life(
            _positive(payload, "vaporization_half_life_s", 1.0e-3), _positive(payload, "vapor_pressure_ratio", 0.4),
            _positive(payload, "heat_storage_ratio", 0.8)))
    if kind == "spray":
        return _Response(spray_response.SprayResponse(
            _positive(payload, "vaporization_half_life_s", 1.0e-3), _positive(payload, "vapor_pressure_ratio", 0.4),
            _positive(payload, "heat_storage_ratio", 0.8), _positive(payload, "vapor_pressure_exponent", 8.0),
            _number(payload, "transfer_number", 10.0), _positive(payload, "injection_temperature_ratio", 0.8),
            size_deviation=_positive(payload, "drop_size_deviation", 1.0)))
    if kind == "table":
        columns = _table(payload, "response_table", ("frequency_hz", "gain", "phase_deg"))
        accepted = _positive(payload, "table_accepted_error", 0.1)
        with _about("response_table"):
            fitted = transfer_function.fit_transfer_function(*columns, accepted_error=accepted)
        place = _text(payload, "response_pressure", "flame")
        if place not in ("flame", "face"):
            raise InputError("response_pressure must be flame or face.", field="response_pressure")

        def placed(table: transfer_function.TransferFunctionResponse) -> Any:
            """The table as it is, or as the answer to the pressure at the injector face."""
            return table if place == "flame" else combustion_response.InjectionCoupledResponse((
                combustion_response.InjectionStream(lambda s: -table(s), 0.0),))

        return _Response(placed(fitted), fitted=fitted, placed=placed)
    if kind == "gas_post":
        return _gas_posts(payload, bare, gas, mass_flow, flame.injected)
    if kind == "injection":
        return _liquid_passages(payload, gas["pressure_pa"], mass_flow)
    raise InputError("response_model must be constant, time_lag, vaporization, spray, table, injection or gas_post.",
                     field="response_model")


class _TableErrors(NamedTuple):
    """Standard uncertainties common to all rows of a flame table; None where none is stated."""

    gain: float | None
    phase_rad: float | None
    delay_s: float | None

    @property
    def stated(self) -> tuple[str, ...]:
        return tuple(name for name, value in zip(("gain", "phase", "delay"), self) if value is not None)


class _GrowthError(NamedTuple):
    """Standard errors of one growth rate in 1/s, by their source."""

    scatter: float
    gain: float | None
    phase: float | None
    delay: float | None

    @property
    def total(self) -> float:
        return sqrt(fsum(part ** 2 for part in self if part is not None))


def _common_errors(payload: dict[str, Any]) -> _TableErrors:
    """Stated common errors of the flame table; an empty field is not a zero."""
    gain = _optional_number(payload, "table_common_gain_error")
    phase = _optional_number(payload, "table_common_phase_error_deg")
    delay = _optional_number(payload, "table_common_delay_error_s")
    for name, value in (("table_common_gain_error", gain), ("table_common_phase_error_deg", phase),
                        ("table_common_delay_error_s", delay)):
        if value is not None and value < 0.0:
            raise InputError(f"Field {name} is a standard uncertainty and must not be negative.", field=name)
    return _TableErrors(gain, None if phase is None else radians(phase), delay)


def _growth_errors(chamber: chamber_modes.AcousticChamber, modes: Sequence[chamber_modes.ChamberMode],
                   table: transfer_function.TransferFunctionResponse,
                   respond: Callable[[transfer_function.TransferFunctionResponse], Any],
                   common: _TableErrors) -> list[_GrowthError | None]:
    """Standard errors of every growth rate that come from the errors of the table.

    ``ds/dR`` is taken from a small constant added to the response. The scatter of the response has
    any phase, so half of its square falls on the growth rate. A common error is a known change of
    the response: ``R g`` for a gain error, ``i R phi`` for a phase error and ``-s R dt`` for a delay.
    None for a pair of equal modes, or where another mode is so near that the two cannot be told apart.
    """
    shift = 1e-3 * fsum(abs(weight) for weight in table.weights)
    changed = [respond(replace(table, weights=(table.weights[0] + sign * shift, *table.weights[1:])))
               for sign in (1.0, -1.0)]
    errors: list[_GrowthError | None] = []
    for mode in modes:
        error = None
        if mode.multiplicity == 1:
            s = complex(mode.growth_rate_s, 2.0 * pi * mode.frequency_hz)
            with suppress(ConvergenceError):
                up, down = (chamber_modes.follow_mode(chamber, mode, response=response) - s for response in changed)
                if abs(up + down) < 0.1 * abs(up - down):
                    slope, value = (up - down) / (2.0 * shift), table(s)
                    error = _GrowthError(
                        abs(slope) * table.standard_error(s) / sqrt(2.0),
                        None if common.gain is None else abs((slope * value).real) * common.gain,
                        None if common.phase_rad is None else abs((slope * 1j * value).real) * common.phase_rad,
                        None if common.delay_s is None else abs((slope * s * value).real) * common.delay_s)
        errors.append(error)
    return errors


def _mode_rows(modes: Sequence[chamber_modes.ChamberMode], chamber: chamber_modes.AcousticChamber,
               errors: Sequence[_GrowthError | None] | None, grid: _ModeErrors) -> list[dict[str, Any]]:
    def uniform(mode: chamber_modes.ChamberMode) -> float:
        across = transverse_eigenvalue(mode.tangential_order, mode.radial_index) / chamber.radius_m
        along = mode.longitudinal_order * pi / chamber.length_m
        return chamber.sound_speed_m_s * sqrt(across ** 2 + along ** 2) / (2.0 * pi)

    return [{"name": mode.name, "tangential_order": mode.tangential_order, "frequency_hz": mode.frequency_hz,
             "growth_rate_s": mode.growth_rate_s, "growth_rate_error_s": None if error is None else error.scatter,
             "growth_rate_common_errors_s": None if error is None else {
                 "gain": error.gain, "phase": error.phase, "delay": error.delay},
             "growth_rate_total_error_s": None if error is None else error.total,
             "frequency_numerical_error_hz": grid.get(mode.name, (None, None))[0],
             "growth_rate_numerical_error_s": grid.get(mode.name, (None, None))[1],
             "logarithmic_decrement": mode.logarithmic_decrement,
             "rigid_frequency_hz": mode.rigid_frequency_hz, "uniform_gas_frequency_hz": uniform(mode),
             "multiplicity": mode.multiplicity, "stable": mode.stable, "budget": mode.budget}
            for mode, error in zip(modes, errors or [None] * len(modes))]


#: Numerical error of the frequency in Hz and of the growth rate in 1/s, by the name of the mode.
_ModeErrors = dict[str, tuple[float, float]]


class _Problem(NamedTuple):
    """Chamber, flame and response of one request."""

    bare: chamber_modes.AcousticChamber
    gas: dict[str, float]
    flame: _Flame
    damped: chamber_modes.AcousticChamber | None
    answer: _Response
    complete: Callable[[Any], combustion_response.CombinedResponse | None]
    mass_flow_kg_s: float
    throat_flow_kg_s: float


class _Solved(NamedTuple):
    """A request with its modes, without and with absorbers."""

    problem: _Problem
    highest_order: int
    plain: list[chamber_modes.ChamberMode]
    modes: list[chamber_modes.ChamberMode]


def _problem(payload: dict[str, Any]) -> _Problem:
    """Chamber and burning-rate response that a request describes."""
    bare, gas, flame = _bare_chamber(payload)
    pressure = gas["pressure_pa"]
    throat_flow = gas["density_kg_m3"] * bare.mean_mach_number * bare.sound_speed_m_s * pi * bare.radius_m ** 2
    mass_flow = _positive(payload, "mass_flow_kg_s", throat_flow)
    damped = _with_absorbers(payload, bare, pressure)
    answer = _response(payload, bare, gas, mass_flow, flame)
    temperature = _text(payload, "flame_temperature", "follows_pressure")
    if temperature not in ("follows_pressure", "fixed"):
        raise InputError("flame_temperature must be follows_pressure or fixed.", field="flame_temperature")

    def complete(propellant: Any) -> combustion_response.CombinedResponse | None:
        parts = ([] if propellant is None else [propellant]) + (
            [combustion_response.FixedFlameTemperature(gas["gamma"])] if temperature == "fixed" else [])
        return combustion_response.CombinedResponse(tuple(parts)) if parts else None

    return _Problem(bare, gas, flame, damped, answer, complete, mass_flow, throat_flow)


def _solve(payload: dict[str, Any]) -> _Solved:
    """Modes of the chamber that a request describes, with and without its absorbers."""
    problem = _problem(payload)
    bare, answer = problem.bare, problem.answer
    response = problem.complete(answer.propellant)
    highest_order = _integer(payload, "maximum_tangential_order", 1, 0, 4)
    first = bare.rigid_frequency_hz(1, 1, 0)
    default_top = 1.3 * (bare.rigid_frequency_hz(highest_order, 1, 0) if highest_order else first)
    top = _positive(payload, "maximum_frequency_hz", default_top)
    if top > 8.0 * first:
        raise InputError("maximum_frequency_hz must be at most eight times the first tangential frequency.",
                         field="maximum_frequency_hz", details={"maximum_hz": 8.0 * first})

    def modes_of(chamber: chamber_modes.AcousticChamber) -> list[chamber_modes.ChamberMode]:
        found: list[chamber_modes.ChamberMode] = []
        for order in range(highest_order + 1):
            found.extend(chamber_modes.chamber_modes(
                chamber, tangential_order=order, maximum_frequency_hz=top, response=response,
                minimum_growth_rate_s=None if answer.fitted is None else answer.fitted.minimum_growth_rate_s,
                maximum_evaluations=_EVALUATIONS))
        return sorted(found, key=lambda mode: mode.frequency_hz)

    plain = modes_of(bare)
    return _Solved(problem, highest_order, plain, plain if problem.damped is None else modes_of(problem.damped))


#: A flame is divided into planes of heat release. The stated error is this multiple of the change from half the planes,
#: at least the second number times the frequency or the interaction index, and the third times the angular frequency for a
#: growth rate. ``verification/grid_error.json`` holds how many of 200 random chambers it covers.
PLANE_FACTOR, _FREQUENCY_FLOOR, _GROWTH_FLOOR = 1.0, 1.0e-4, 3.0e-5
#: Allowance on top for the smallest interaction index, whose change from half the planes is more often an accident.
INDEX_FACTOR = 1.25
#: Most planes of a request: four times the default of layered gas, so that a stated error can be checked by a request.
MAXIMUM_PLANES = 80
#: Planes of the second solution where the first has too few to halve, and the allowance for what is left of their error.
_FINE_PLANES, _FINE_FACTOR = 40, 1.2
#: Fewest planes of the coarser solution; with fewer the error does not yet fall in proportion to a power of their number.
_FEWEST_PLANES = 4


def _other_planes(payload: dict[str, Any], flame: _Flame) -> tuple[dict[str, Any], float] | None:
    """Request for the second solution and the factor on its difference; None for a flame at the face.

    The second solution has half the planes. Where that leaves fewer than ``_FEWEST_PLANES`` it has
    ``_FINE_PLANES``, whose own error is small beside that of the first, so that the change is the error itself.
    """
    planes = len(flame.planes)
    if planes == 1 and flame.planes[0].position_m == 0.0:
        return None
    if planes // 2 >= _FEWEST_PLANES:
        return {**payload, "combustion_planes": planes // 2}, PLANE_FACTOR
    return {**payload, "combustion_planes": _FINE_PLANES}, _FINE_FACTOR


def _plane_errors(payload: dict[str, Any], solved: _Solved) -> tuple[_ModeErrors, _ModeErrors]:
    """Error of frequency and growth rate of every mode, and of every mode without absorbers, by name."""
    second = _other_planes(payload, solved.problem.flame)
    if second is None:
        return {mode.name: (0.0, 0.0) for mode in solved.modes}, {mode.name: (0.0, 0.0) for mode in solved.plain}
    other = _solve(second[0])

    def errors(modes: Sequence[chamber_modes.ChamberMode], others: Sequence[chamber_modes.ChamberMode]) -> _ModeErrors:
        same = {mode.name: mode for mode in others}
        return {mode.name: (two_grids(same[mode.name].frequency_hz, mode.frequency_hz, factor=second[1],
                                      floor=_FREQUENCY_FLOOR),
                            two_grids(same[mode.name].growth_rate_s, mode.growth_rate_s, factor=second[1],
                                      floor=_GROWTH_FLOOR, scale=2.0 * pi * mode.frequency_hz))
                for mode in modes if mode.name in same}

    return errors(solved.modes, other.modes), errors(solved.plain, other.plain)


#: Inputs whose derivatives a request can ask for. One that the request does not use, or that is zero, is left out.
_DERIVATIVE_INPUTS = (
    "chamber_pressure_pa", "oxidizer_fuel_ratio", "chamber_radius_m", "chamber_length_m", "contraction_ratio",
    "convergent_half_angle_deg", "sound_speed_factor", "combustion_length_m", "interaction_index", "sensitive_time_lag_s",
    "absorber_tuning_frequency_hz", "absorber_diameter_m", "absorber_position_m")


def _noted(payload: dict[str, Any]) -> Request:
    """The request with a note of the values that are read from it."""
    return payload if isinstance(payload, Request) else Request(payload)


def _values_used(payload: Request, names: Sequence[str]) -> dict[str, float]:
    """Numbers that a request was solved with, stated or default."""
    values = {**payload.defaults, **{name: value for name, value in payload.items() if value not in (None, "")}}
    unread = payload.unread
    return {name: float(values[name]) for name in names
            if name in values and name not in unread and float(values[name]) != 0.0}


def _mode_derivatives(payload: Request, solved: _Solved, least_stable: chamber_modes.ChamberMode | None
                      ) -> dict[str, Any]:
    """Derivatives of one mode with respect to the inputs of the request, each with the others held."""
    name = _text(payload, "derivative_mode", "" if least_stable is None else least_stable.name)
    mode = next((item for item in solved.modes if item.name == name), None)
    if mode is None:
        raise InputError(f"There is no mode called {name!r}.", field="derivative_mode",
                         details={"modes": [item.name for item in solved.modes]})
    values = _values_used(payload, _DERIVATIVE_INPUTS)

    def build(changed: Mapping[str, float]) -> tuple[chamber_modes.AcousticChamber, Any]:
        problem = _problem({**payload, **changed})
        return problem.damped or problem.bare, problem.complete(problem.answer.propellant)

    found = sensitivity.mode_derivatives(build, values, mode)
    return {"mode": mode.name, "nearest_mode_distance": found.nearest_mode_distance,
            "inputs": [{"input": item.input, "value": item.value, "growth_rate_s_per_unit": item.growth_rate,
                        "frequency_hz_per_unit": item.frequency}
                       for item in found.derivatives if item.growth_rate or item.frequency],
            "warnings": found.warnings}


@numeric_range_guard("chamber_radius_m")
def chamber_modes_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Frequencies, growth rates and energy budgets of the chamber modes [1]_ [2]_.

    The combustion gas is the equilibrium chamber of the propellant pair, as in
    ``/api/v1/combustion-stability``. It fills the whole chamber, or only what
    the unburned gas leaves of it. The absorbers are given a volume
    (Helmholtz) or depth (quarter wave) that puts their lossless resonance at
    the tuning frequency.

    Parameters
    ----------
    payload : dict
        propellant_pair : str, default "LOX_CH4"
        oxidizer_fuel_ratio, chamber_pressure_pa : float, defaults of the pair, 7e6
        sound_speed_factor : float, default 1
            Effective over equilibrium sound speed of the combustion gas.
        propellant_enthalpy : {"injected", "storage"}
            Enthalpy that the burned gas starts with. "injected", the default in
            layered or tabulated gas, is that of the propellants as they enter,
            so that burned and unburned gas belong to one state. It holds where
            the heat of the propellant comes from outside. "storage", the
            default in uniform gas, is that of the liquids in the tank: the mean
            over an engine that warms its propellant with the heat of its own
            chamber wall. A propellant that enters as liquid or as a stated gas
            counts as stored.
        gas_profile : {"uniform", "layered", "table"}, default "uniform"
            "layered" follows density, sound speed and velocity along the
            chamber as the propellant burns. Transverse modes need it.
            "table" takes them from ``gas_table``.
        gas_table : list of [position_m, burned_fraction, density_kg_m3, sound_speed_m_s, velocity_m_s]
            Section means from the injector face (0, 0) to the end of
            combustion (burned fraction 1), for example from a flow simulation.
            Density, sound speed and velocity count relative to the last row.
        fuel_state, oxidizer_state : {"liquid", "vapor", "gas", "stated"}
            How the propellant enters; "gas" by default for hydrogen and methane,
            otherwise "liquid", which leaves it out of the gas. "vapor" is a liquid
            whose cold vapour fills the chamber before it burns, as liquid methane
            does. "stated" is a gas of stated density and sound speed, such as the
            product of a preburner.
        fuel_temperature_k, oxidizer_temperature_k : float
            Injection temperature of a gas, default 100 K (hydrogen), 250 K
            (methane) and 700 K (oxygen).
        fuel_density_kg_m3, fuel_sound_speed_m_s, oxidizer_density_kg_m3, oxidizer_sound_speed_m_s : float
            For "stated".
        chamber_radius_m, chamber_length_m, contraction_ratio : float, default 0.10, 0.30, 3
        mass_flow_kg_s : float, optional
            Propellant flow through the injector elements; by default the one
            that the throat passes.
        convergent_half_angle_deg, throat_curvature_ratio, entrance_curvature_ratio : float, default 30, 1, 0.8
        combustion_distribution : {"face", "uniform", "vaporization"}
            Default "face", in layered gas "uniform"; "face" is refused there.
        combustion_planes : int, default 8, in layered gas 20
        combustion_length_m : float, default half the chamber length ("uniform")
        generalized_length_m : float, default 0.3 ("vaporization")
        maximum_tangential_order : int, default 1
        maximum_frequency_hz : float, default 1.3 times the highest first transverse mode
        response_model : str, default "constant"
            "constant", "time_lag", "vaporization" (one mean drop), "spray" (drops
            of every age), "table", "injection" (liquid passages) or "gas_post".
        flame_temperature : {"follows_pressure", "fixed"}, default "follows_pressure"
            "fixed" gives new gas the flame temperature at any pressure, which
            adds damping to every mode.
        interaction_index, sensitive_time_lag_s : float, default 0.6, 1.5e-4
        vaporization_half_life_s, vapor_pressure_ratio, heat_storage_ratio : float, default 1e-3, 0.4, 0.8
            Time in which half of the spray evaporates, vapour pressure over
            chamber pressure, and heat to warm a drop over heat to evaporate it.
        vapor_pressure_exponent, transfer_number, injection_temperature_ratio, drop_size_deviation : float, default 8, 10, 0.8, 1
            For "spray": rise of the logarithm of the vapour pressure with that of the
            temperature, heat of the hot gas over heat of evaporation, injection over
            wet-bulb temperature, and geometric standard deviation of the drop sizes.
        response_table : list of [frequency_hz, gain, phase_deg]
            Relative heat release over relative pressure; the phase is negative
            for a delay.
        response_pressure : {"flame", "face"}, default "flame"
            Where the pressure of the table was taken.
        table_common_gain_error, table_common_phase_error_deg, table_common_delay_error_s : float, optional
            Standard uncertainties that shift all rows of the table together: relative
            error of the gain, as from the calibration of a pressure sensor, error of
            the phase, and error of the time between the two signals.
        table_accepted_error : float, default 0.1
            Error of the fitted response that is accepted, over the largest
            gain. Modes that decay so fast that it would be larger are not
            sought.
        post_propellant : {"oxidizer", "fuel"}, default "oxidizer"
            Its state must be "gas" or "stated".
        post_count, post_length_m, post_diameter_m : default 19, 0.10, 0.012
        post_inlet : {"choked", "plenum"}, default "choked"
        post_inlet_loss : float, default 0
            Velocity heads lost at a plenum inlet.
        flow_interaction_index : float, default 1
            Relative change of the heat release per relative change of the post flow.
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
        derivatives : bool, default false
            Adds the derivatives of one mode with respect to the numerical inputs that the
            request uses, from the converged mode and without a new search.
        derivative_mode : str, default the least stable mode
            Name of that mode.

    Returns
    -------
    dict
        ``chamber``, ``modes``, ``modes_without_absorbers`` (or null),
        ``gas_profile`` (or null), the least stable mode, ``passage`` or
        ``gas_post`` with the resonances of the injector element, and warnings.
        ``growth_rate_error_s`` is the standard error that the scatter of the
        flame table leaves, null for other responses. ``growth_rate_common_errors_s``
        holds what the stated common errors of gain, phase and delay add, and
        ``growth_rate_total_error_s`` the root of the sum of all squares. The error
        of the model is in none of them; ``growth_rate_error_basis`` says in one
        phrase what the total contains.
        ``frequency_numerical_error_hz`` and ``growth_rate_numerical_error_s``
        come from a second solution with half the planes of heat release; they
        are 0 for a flame in one plane and null where the planes cannot be halved.
        ``derivatives`` (or null) holds the change of growth rate and frequency per
        unit of each input with the other inputs held, defaults included, and the
        distance to the next mode over the frequency (null beyond 2 %).
        ``rigid_frequency_hz`` of a mode is that of the closed chamber with its
        own gas, ``uniform_gas_frequency_hz`` that of one filled with
        combustion gas.

    References
    ----------
    .. [1] NASA-SP-194-1972. NASA SP-194, 1972, Sects. 3.5, 4.2 and 8.3,
           https://ntrs.nasa.gov/citations/19720026079
    .. [2] NASA-CR-121129-BELL-ZINN-1973. NASA CR-121129, 1973,
           https://ntrs.nasa.gov/citations/19730009080
    """
    payload = _noted(payload)
    solved = _solve(payload)
    bare, gas, flame, damped, answer, complete, mass_flow, throat_flow = solved.problem
    plain, modes, highest_order = solved.plain, solved.modes, solved.highest_order
    grid, plain_grid = _plane_errors(payload, solved)
    warnings = []
    if abs(mass_flow / throat_flow - 1.0) > 0.1:
        warnings.append({"code": "flow_mismatch", "severity": "warning", "message": (
            f"The stated propellant flow is {mass_flow / throat_flow:.3g} times the flow that this throat passes at this "
            "pressure. Chamber and injector do not belong together.")})
    errors = plain_errors = None
    common = _common_errors(payload)
    basis = None
    if answer.fitted is not None and answer.placed is not None:
        table, placed = answer.fitted, answer.placed
        errors, plain_errors = (_growth_errors(chamber, group, table, lambda changed: complete(placed(changed)), common)
                                for chamber, group in ((damped or bare, modes), (bare, plain)))
        basis = "scatter of the table only" if not common.stated else (
            f"scatter of the table and its common errors of {', '.join(common.stated)}; model error not included")
        warnings.append({"code": "table_fit", "severity": "warning" if table.maximum_error > 0.1 else "info", "message": (
            f"The fitted response misses the table by {100.0 * table.rms_error:.2g} % of its largest gain on average and "
            f"by {100.0 * table.maximum_error:.2g} % at the worst row.")})
        missing = [name for name in ("gain", "phase", "delay") if name not in common.stated]
        if missing:
            warnings.append({"code": "growth_error_is_scatter", "severity": "info", "message": (
                f"No common error of {' and '.join(missing) if len(missing) < 3 else 'gain, phase or delay'} is stated for "
                "the table. Such an error shifts all rows together, for example a wrong calibration of the pressure "
                "sensors, and the errors of the growth rates do not contain it. The error of the model is not in them "
                "either.")})
        warnings.append({"code": "fast_decay_not_sought", "severity": "info", "message": (
            f"Modes that decay faster than {-table.minimum_growth_rate_s:.0f} 1/s are not sought: there the table no "
            "longer gives the response within the accepted error.")})
        open_signs = [mode.name for mode, error in zip(modes, errors)
                      if error is not None and abs(mode.growth_rate_s) < 2.0 * error.total]
        if open_signs:
            warnings.append({"code": "growth_sign_open", "severity": "warning", "message": (
                f"The errors of the table leave open whether these modes grow: {', '.join(open_signs)}.")})
        if len(payload["response_table"]) < 14:
            warnings.append({"code": "few_table_rows", "severity": "info", "message": (
                "With fewer than 14 rows the scatter of the table cannot be told from the flame; the errors of the "
                "growth rates may be larger than stated.")})
        if any(not table.covers(mode.frequency_hz) for mode in modes):
            warnings.append({"code": "outside_table", "severity": "warning", "message": (
                "Some modes lie outside the frequency range of the table; their growth rates are extrapolated.")})
    worst = max(modes, key=lambda mode: mode.growth_rate_s, default=None)
    slopes = _mode_derivatives(payload, solved, worst) if _flag(payload, "derivatives") else None
    if slopes is not None:
        warnings.extend({"code": item.code, "severity": item.severity, "message": item.message}
                        for item in slopes.pop("warnings"))
    if bare.layers and all(layer.density_ratio == 1.0 for layer in bare.layers):
        warnings.append({"code": "no_unburned_gas", "severity": "info", "message": (
            "Both propellants enter as liquids, so the layered gas is uniform. If the fuel boils before it burns, "
            "choose vapor.")})
    elif not bare.layers and flame.injected:
        warnings.append({"code": "uniform_gas", "severity": "warning" if highest_order else "info", "message": (
            "The chamber is filled with uniform combustion gas, although a propellant enters as gas. Its cold layer near "
            "the injector lowers the frequency of transverse modes and the response they need to grow. Use layered gas "
            "before judging them.")})
    elif not bare.layers:
        warnings.append({"code": "uniform_gas", "severity": "info", "message": (
            "The chamber is filled with uniform combustion gas. Vapor that burns late would lower the frequencies.")})
    unknown = [name for name, item in flame.injected.items() if item.enthalpy_rise_j_kg is None]
    if unknown and _enthalpy_basis(payload) == "injected":
        warnings.append({"code": "stated_gas_enthalpy", "severity": "info", "message": (
            "Density and sound speed of a stated gas do not give its enthalpy. The burned gas starts from the "
            f"{' and '.join(unknown)} as stored, which lowers its sound speed by up to about 1 %.")})
    if answer.propellant is None:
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
        "chamber": {**gas, "propellant_enthalpy": _enthalpy_basis(payload),
                    "mean_mach_number": bare.mean_mach_number, "mass_flow_kg_s": mass_flow,
                    "nozzle_length_m": bare.nozzle.length_m if bare.nozzle is not None else 0.0},
        "modes": _mode_rows(modes, bare, errors, grid),
        "growth_rate_error_basis": basis,
        "modes_without_absorbers": None if damped is None else _mode_rows(plain, bare, plain_errors, plain_grid),
        "gas_profile": list(flame.stations) or None,
        "absorber": None if damped is None else damped.absorbers[0],
        "passage": answer.passage,
        "gas_post": answer.gas_post,
        "least_stable": None if worst is None else {"name": worst.name, "frequency_hz": worst.frequency_hz,
                                                    "growth_rate_s": worst.growth_rate_s, "stable": worst.stable,
                                                    "frequency_numerical_error_hz": grid.get(worst.name, (None, None))[0],
                                                    "growth_rate_numerical_error_s": grid.get(worst.name, (None, None))[1]},
        "derivatives": slopes,
        "warnings": warnings})


def _neutral_curves(payload: Request) -> tuple[chamber_modes.AcousticChamber, dict[str, float], _Flame,
                                                    list[dict[str, Any]]]:
    """Chamber, gas, flame and the neutral curves of the first modes."""
    bare, gas, flame = _bare_chamber(payload)
    damped = _with_absorbers(payload, bare, gas["pressure_pa"])
    order = _integer(payload, "tangential_order", 1, 0, 4)
    span = _positive(payload, "relative_span", 0.06)
    points = _integer(payload, "points", 41, 5, 201)
    curves = []
    values = _values_used(payload, _DERIVATIVE_INPUTS) if _flag(payload, "derivatives") else None

    def slopes(label: str, curve: chamber_modes.NeutralCurve) -> list[dict[str, Any]] | None:
        """Derivatives of the smallest index; None when none are asked for or the curve has no lowest point."""
        if values is None or not curve.minimum_inside_range:
            return None

        def build(changed: Mapping[str, float]) -> tuple[chamber_modes.AcousticChamber, None]:
            request = {**payload, **changed}
            plain, state, _ = _bare_chamber(request)
            chamber = plain if label == "bare" else _with_absorbers(request, plain, state["pressure_pa"])
            assert chamber is not None
            return chamber, None

        names = [name for name in values if label != "bare" or not name.startswith("absorber_")]
        return [{"input": item.input, "value": item.value, "interaction_index_per_unit": item.interaction_index}
                for item in sensitivity.index_derivatives(build, values, curve, names=names) if item.interaction_index]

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
                "minimum_interaction_index_numerical_error": None,
                "critical_time_lag_s": curve.critical_time_lag_s,
                "critical_frequency_hz": curve.critical_frequency_hz,
                "minimum_inside_range": curve.minimum_inside_range,
                "derivatives": slopes(label, curve),
                "points": [{"frequency_hz": point.frequency_hz, "time_lag_s": point.time_lag.time_lag_s,
                            "interaction_index": point.time_lag.interaction_index}
                           for point in curve.points if point.time_lag is not None]})
    return bare, gas, flame, curves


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
        derivatives : bool, default false
            Adds the change of the smallest interaction index per unit of every numerical
            input that the request uses, the others held.

    Returns
    -------
    dict
        ``curves``: one record per mode with its smallest interaction index and
        the points ``(time_lag_s, interaction_index, frequency_hz)``; with
        absorbers also those of the bare chamber. A curve ends where the
        response that the mode needs grows without limit. The smallest index is
        sought between the points as well; ``minimum_inside_range`` is false
        when it lies at an end of the curve, so that a wider ``relative_span``
        may give a smaller one. Its numerical error comes from half the planes
        of heat release.

    References
    ----------
    .. [1] NASA-SP-194-1972. NASA SP-194, 1972, Sect. 4.2.2,
           https://ntrs.nasa.gov/citations/19720026079
    """
    payload = _noted(payload)
    bare, gas, flame, curves = _neutral_curves(payload)
    second = _other_planes(payload, flame)
    others = {} if second is None else {(item["chamber"], item["mode"]): item["minimum_interaction_index"]
                                        for item in _neutral_curves(Request({**second[0], "derivatives": False}))[3]}
    for item in curves:
        value, other = item["minimum_interaction_index"], others.get((item["chamber"], item["mode"]))
        if value is not None and second is None:
            item["minimum_interaction_index_numerical_error"] = 0.0
        elif value is not None and second is not None and other is not None:
            item["minimum_interaction_index_numerical_error"] = two_grids(other, value, factor=INDEX_FACTOR * second[1],
                                                                          floor=_FREQUENCY_FLOOR)
    return _clean({"chamber": {**gas, "propellant_enthalpy": _enthalpy_basis(payload),
                               "mean_mach_number": bare.mean_mach_number}, "curves": curves})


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
