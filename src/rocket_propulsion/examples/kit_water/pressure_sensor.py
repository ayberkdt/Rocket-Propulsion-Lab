"""Calibrated differential pressure measurement response for the KIT water rig."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from itertools import accumulate
from math import fsum, isfinite, pi, sqrt
from typing import Any

from rocket_propulsion.core.constants import STANDARD_GRAVITY_M_S2
from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.core.validation import integer, real
from rocket_propulsion.thermodynamics.real_fluids import WallFluidProperties


@dataclass(frozen=True, slots=True)
class KITPressureSensorResponse:
    natural_frequency_hz: float
    damping_ratio: float
    initial_pressure_pa: float | None = None
    initial_pressure_rate_pa_s: float = 0.0
    transport_delay_s: float = 0.0

    def __post_init__(self) -> None:
        for name in ("natural_frequency_hz", "damping_ratio", "initial_pressure_rate_pa_s", "transport_delay_s"):
            object.__setattr__(self, name, real(getattr(self, name), "pressure_sensor_response"))
        if self.initial_pressure_pa is not None:
            object.__setattr__(self, "initial_pressure_pa", real(self.initial_pressure_pa, "pressure_sensor_response"))
        if min(self.natural_frequency_hz, self.damping_ratio) <= 0.0 or not isfinite(2 * pi * self.natural_frequency_hz):
            raise InputError("Pressure response requires positive frequency and damping.", field="pressure_sensor_response")
        if self.transport_delay_s < 0.0:
            raise InputError("Pressure response delay must be nonnegative.", field="pressure_sensor_response")


@dataclass(frozen=True, slots=True)
class KITPressureWallCreepTerm:
    """Retarded increase in tube area compliance from an independent wall test."""

    area_compliance_m2_pa: float
    retardation_time_s: float

    def __post_init__(self) -> None:
        for name in ("area_compliance_m2_pa", "retardation_time_s"):
            field = f"pressure_impulse_line.wall_creep_terms.{name}"
            value = real(getattr(self, name), field)
            if value <= 0.0:
                raise InputError("Wall creep compliance and retardation time must be positive.", field=field)
            object.__setattr__(self, name, value)


@dataclass(frozen=True, slots=True)
class KITPressureLineSection:
    """A straight circular section between the process tap and detector."""

    length_m: float
    inner_diameter_m: float
    axial_cells: int = 2
    effective_wave_speed_m_s: float | None = None
    wall_thickness_m: float | None = None
    wall_youngs_modulus_pa: float | None = None
    instantaneous_wall_area_compliance_m2_pa: float | None = None
    wall_creep_terms: tuple[KITPressureWallCreepTerm, ...] = ()
    elevation_change_m: float = 0.0
    liquid_temperature_k: float | None = None

    def __post_init__(self) -> None:
        _validate_section(self, "pressure_impulse_line.section")


@dataclass(frozen=True, slots=True)
class KITPressureImpulseLine:
    """Geometry and compliance of a water-filled leg or two matched legs."""

    length_m: float
    inner_diameter_m: float
    liquid_temperature_k: float | None = None
    effective_wave_speed_m_s: float | None = None
    terminal_liquid_volume_m3: float = 0.0
    diaphragm_compliance_m3_pa: float = 0.0
    trapped_gas_volume_m3: float = 0.0
    gas_compression_exponent: float = 1.0
    axial_cells: int = 8
    wall_thickness_m: float | None = None
    wall_youngs_modulus_pa: float | None = None
    viscous_radial_modes: int = 0
    upstream_sections: tuple[KITPressureLineSection, ...] = ()
    downstream_sections: tuple[KITPressureLineSection, ...] = ()
    instantaneous_wall_area_compliance_m2_pa: float | None = None
    wall_creep_terms: tuple[KITPressureWallCreepTerm, ...] = ()
    elevation_change_m: float = 0.0

    def __post_init__(self) -> None:
        _validate_section(self, "pressure_impulse_line")
        modes = integer(self.viscous_radial_modes, "pressure_impulse_line.viscous_radial_modes")
        if not 0 <= modes <= 16:
            raise InputError("Use 0 to 16 impulse-line viscous radial modes.", field="pressure_impulse_line.viscous_radial_modes")
        object.__setattr__(self, "viscous_radial_modes", modes)
        nonnegative = ("terminal_liquid_volume_m3", "diaphragm_compliance_m3_pa", "trapped_gas_volume_m3")
        for name in ("gas_compression_exponent", *nonnegative):
            value = real(getattr(self, name), f"pressure_impulse_line.{name}")
            if value < 0.0 or (value == 0.0 and name not in nonnegative):
                raise InputError("Use a positive gas exponent with nonnegative terminal loads.",
                                 field=f"pressure_impulse_line.{name}")
            object.__setattr__(self, name, value)
        for name in ("upstream_sections", "downstream_sections"):
            sections = getattr(self, name)
            if not isinstance(sections, (tuple, list)) or not all(isinstance(s, KITPressureLineSection) for s in sections):
                raise InputError("Supply an ordered sequence of impulse-line sections.", field=f"pressure_impulse_line.{name}")
            object.__setattr__(self, name, tuple(sections))
        if self.axial_cells + sum(s.axial_cells for s in (*self.upstream_sections, *self.downstream_sections)) > 40:
            raise InputError("Use no more than 40 axial cells across the whole impulse line.", field="pressure_impulse_line")


def _validate_section(section: KITPressureLineSection | KITPressureImpulseLine, field: str) -> None:
    cells = integer(section.axial_cells, f"{field}.axial_cells")
    if not 1 <= cells <= 32:
        raise InputError("Use 1 to 32 axial cells per impulse-line section.", field=f"{field}.axial_cells")
    object.__setattr__(section, "axial_cells", cells)
    optional = ("effective_wave_speed_m_s", "wall_thickness_m", "wall_youngs_modulus_pa", "liquid_temperature_k")
    for name in ("length_m", "inner_diameter_m", *optional):
        value = getattr(section, name)
        if value is None and name in optional:
            continue
        value = real(value, f"{field}.{name}")
        if value <= 0.0:
            raise InputError("Impulse-line geometry and wall properties must be positive.", field=f"{field}.{name}")
        object.__setattr__(section, name, value)
    elevation = real(section.elevation_change_m, f"{field}.elevation_change_m")
    if abs(elevation) > section.length_m:
        raise InputError("The absolute elevation change must not exceed the section length.", field=f"{field}.elevation_change_m")
    object.__setattr__(section, "elevation_change_m", elevation)
    if (section.wall_thickness_m is None) != (section.wall_youngs_modulus_pa is None):
        raise InputError("Supply both tube wall thickness and Young's modulus for elastic-wave calculations.", field=field)
    area_compliance = section.instantaneous_wall_area_compliance_m2_pa
    if area_compliance is not None:
        name = "instantaneous_wall_area_compliance_m2_pa"
        area_compliance = real(area_compliance, f"{field}.{name}")
        if area_compliance < 0.0:
            raise InputError("Instantaneous wall area compliance must be nonnegative.", field=f"{field}.{name}")
        object.__setattr__(section, name, area_compliance)
    if sum(value is not None for value in (area_compliance, section.wall_thickness_m, section.effective_wave_speed_m_s)) > 1:
        raise InputError("Choose measured wave speed, tube wall properties or instantaneous wall area compliance.", field=field)
    terms = section.wall_creep_terms
    if (not isinstance(terms, (tuple, list)) or len(terms) > 4
            or not all(isinstance(term, KITPressureWallCreepTerm) for term in terms)):
        raise InputError("Supply up to four wall creep terms per section.", field=f"{field}.wall_creep_terms")
    object.__setattr__(section, "wall_creep_terms", tuple(terms))


@dataclass(frozen=True, slots=True)
class KITPressureImpulseLineProperties:
    liquid_temperature_k: float
    effective_wave_speed_m_s: float
    transit_time_s: float
    line_inertance_pa_s2_m3: float
    line_flow_resistance_pa_s_m3: float
    line_compliance_m3_pa: float
    added_terminal_compliance_m3_pa: float
    retarded_wall_compliance_m3_pa: float = 0.0
    hydrostatic_pressure_change_pa: float = 0.0
    initial_terminal_absolute_pressure_pa: float | None = None


@dataclass(frozen=True, slots=True)
class KITPressureImpulseLinePair:
    """Two instrument legs connected by a differential diaphragm."""

    upstream: KITPressureImpulseLine
    downstream: KITPressureImpulseLine
    diaphragm_compliance_m3_pa: float = 0.0
    terminal_gas_model: str = "linearized"

    def __post_init__(self) -> None:
        field = "pressure_impulse_line"
        for leg in (self.upstream, self.downstream):
            if not isinstance(leg, KITPressureImpulseLine) or leg.diaphragm_compliance_m3_pa:
                raise InputError("Place the diaphragm compliance on the pair, with separate upstream and downstream legs.", field=field)
        compliance = real(self.diaphragm_compliance_m3_pa, f"{field}.diaphragm_compliance_m3_pa")
        if compliance < 0.0:
            raise InputError("Diaphragm compliance must be nonnegative.", field=f"{field}.diaphragm_compliance_m3_pa")
        object.__setattr__(self, "diaphragm_compliance_m3_pa", compliance)
        if self.terminal_gas_model not in ("linearized", "polytropic"):
            raise InputError("Use linearized or polytropic terminal gas.", field=f"{field}.terminal_gas_model")


@dataclass(frozen=True, slots=True)
class KITPressureImpulseLinePairProperties:
    upstream: KITPressureImpulseLineProperties
    downstream: KITPressureImpulseLineProperties
    hydrostatic_differential_pa: float = 0.0


@dataclass(frozen=True, slots=True)
class _TerminalGasPocket:
    volume_m3: float
    reference_pa: float
    exponent: float

    @property
    def reference_compliance(self) -> float:
        return self.volume_m3 / self.reference_pa / self.exponent

    def compliance(self, pressure_pa: float) -> tuple[float, float]:
        if not isfinite(pressure_pa) or pressure_pa <= 0.0:
            raise DomainError("Terminal gas requires positive absolute pressure.", field="pressure_impulse_line")
        # The storage coefficient is -dV/dp for p * V**k = constant.
        power = 1.0 + 1.0 / self.exponent
        try:
            storage = self.reference_compliance * (self.reference_pa / pressure_pa)**power
        except OverflowError as exc:
            raise DomainError("Terminal gas compliance must be representable.", field="pressure_impulse_line") from exc
        derivative = -power * storage / pressure_pa
        if not isfinite(storage) or not isfinite(derivative):
            raise DomainError("Terminal gas compliance must be representable.", field="pressure_impulse_line")
        return storage, derivative


@dataclass(frozen=True, slots=True)
class _HydraulicSection:
    cells: int
    transit_time: float
    inertance: float
    resistance: float
    compliance: float
    creep: tuple[tuple[float, float], ...]
    hydrostatic_pressure_change_pa: float


def _hydraulic_section(section: KITPressureLineSection | KITPressureImpulseLine, fluid: WallFluidProperties) -> _HydraulicSection:
    radius = section.inner_diameter_m / 2.0
    area = pi * radius * radius
    length = section.length_m
    density = fluid.density_kg_m3
    if area <= 0.0 or not isfinite(area):
        raise DomainError("The impulse-line flow area must be representable.", field="pressure_impulse_line")
    wave_speed = section.effective_wave_speed_m_s or fluid.sound_speed_m_s
    if section.wall_thickness_m is not None and section.wall_youngs_modulus_pa is not None:
        reciprocal_speed_squared = (1.0 / fluid.sound_speed_m_s**2
                                    + density * section.inner_diameter_m / section.wall_youngs_modulus_pa / section.wall_thickness_m)
        wave_speed = 1.0 / sqrt(reciprocal_speed_squared)
    if section.instantaneous_wall_area_compliance_m2_pa:
        reciprocal_speed_squared = 1.0 / fluid.sound_speed_m_s**2 + density * section.instantaneous_wall_area_compliance_m2_pa / area
        wave_speed = 1.0 / sqrt(reciprocal_speed_squared)
    if wave_speed <= 0.0 or not isfinite(wave_speed):
        raise DomainError("The impulse-line wave speed must be representable.", field="pressure_impulse_line")
    transit = length / wave_speed
    inertance = density * length / area
    resistance = 8.0 * pi * fluid.viscosity_pa_s * length / area / area
    compliance = area * length / density / wave_speed / wave_speed
    if any(not isfinite(value) or value <= 0.0 for value in (transit, inertance, resistance, compliance)):
        raise DomainError("The impulse-line section hydraulic properties must be representable.", field="pressure_impulse_line")
    creep = tuple((term.retardation_time_s, term.area_compliance_m2_pa * length) for term in section.wall_creep_terms)
    if any(not isfinite(value) or value <= 0.0 for _, value in creep):
        raise DomainError("The impulse-line creep compliance must be representable.", field="pressure_impulse_line")
    head = -STANDARD_GRAVITY_M_S2 * (density * section.elevation_change_m)
    return _HydraulicSection(section.axial_cells, transit, inertance, resistance, compliance, creep, head)


def _wall_creep_rates(sections: list[_HydraulicSection], node_compliances: Any) -> list[tuple[int, float, float]]:
    half_cell_terms = [tuple((time, total / (2 * section.cells)) for time, total in section.creep)
                       for section in sections for _ in range(section.cells)]
    rates = []
    # The prescribed inlet node has no flow balance. The terminal node
    # receives only its upstream half-cell's retarded wall compliance.
    for node, (left, right) in enumerate(zip(half_cell_terms, half_cell_terms[1:] + [()], strict=True)):
        by_time: dict[float, float] = {}
        for time, compliance in (*left, *right):
            by_time[time] = by_time.get(time, 0.0) + compliance
        for time, compliance in by_time.items():
            decay = 1.0 / time
            pressure_rate = compliance / float(node_compliances[node]) * decay
            if not isfinite(decay) or not isfinite(pressure_rate) or pressure_rate <= 0.0:
                raise DomainError("The impulse-line wall creep rates must be representable.", field="pressure_impulse_line")
            rates.append((node, decay, pressure_rate))
    return rates


def _impulse_transition(np: Any, expm: Any, matrix: Any, inputs: Any, dt: float) -> Any:
    size, channels = inputs.shape
    generator = np.zeros((size + 2 * channels, size + 2 * channels))
    with np.errstate(over="ignore", invalid="ignore"):
        generator[:size, :size] = dt * matrix
        generator[:size, size:size + channels] = dt * inputs
    if not np.all(np.isfinite(generator)):
        raise DomainError("The impulse-line time-step rates must be representable.", field="pressure_impulse_line")
    generator[size:size + channels, size + channels:] = np.eye(channels)
    return expm(generator)[:size]


class _ImpulseLinePressure:
    """Advance pressure perturbations in one hydraulic leg."""

    def __init__(self, configuration: KITPressureImpulseLine, fluid: WallFluidProperties, liquid_temperature_k: float,
                 reference_pressure_pa: float, physical_pressure_pa: float, np: Any, expm: Any, *,
                 fluid_at_temperature: Callable[[float], WallFluidProperties] | None = None) -> None:
        self._np = np
        self._expm = expm
        self._steps: dict[float, Any] = {}
        geometry: tuple[KITPressureLineSection | KITPressureImpulseLine, ...] = (
            *configuration.upstream_sections, configuration, *configuration.downstream_sections,
        )
        fluids = []
        for section in geometry:
            temperature = section.liquid_temperature_k
            if temperature is None or temperature == liquid_temperature_k:
                fluids.append(fluid)
            elif fluid_at_temperature is not None:
                fluids.append(fluid_at_temperature(temperature))
            else:
                raise InputError("Section temperatures require a water property lookup.", field="pressure_impulse_line")
        sections = [_hydraulic_section(section, water) for section, water in zip(geometry, fluids, strict=True)]
        heads = tuple(accumulate((section.hydrostatic_pressure_change_pa for section in sections), initial=0.0))
        self._minimum_hydrostatic_head_pa = min(heads)
        terminal_absolute_pa = reference_pressure_pa + heads[-1]
        if not all(isfinite(reference_pressure_pa + head) and reference_pressure_pa + head > 0.0 for head in heads):
            raise DomainError("Impulse-line hydrostatic pressures must stay positive in absolute units.", field="pressure_impulse_line")
        main_section = sections[len(configuration.upstream_sections)]
        impedance = sqrt(main_section.inertance) / sqrt(main_section.compliance)
        counts = [section.cells for section in sections]
        n = sum(counts)
        terminal_fluid = fluids[-1]
        bulk_modulus = terminal_fluid.density_kg_m3 * terminal_fluid.sound_speed_m_s**2
        self._gas_pocket = (_TerminalGasPocket(configuration.trapped_gas_volume_m3, terminal_absolute_pa,
                                              configuration.gas_compression_exponent) if configuration.trapped_gas_volume_m3 else None)
        terminal_liquid_compliance = configuration.terminal_liquid_volume_m3 / bulk_modulus + 2.0 * configuration.diaphragm_compliance_m3_pa
        terminal_compliance = terminal_liquid_compliance + (0.0 if self._gas_pocket is None else self._gas_pocket.reference_compliance)
        inertances = np.repeat([section.inertance / section.cells for section in sections], counts)
        resistances = np.repeat([section.resistance / section.cells for section in sections], counts)
        half_compliances = np.repeat([0.5 * section.compliance / section.cells for section in sections], counts)
        # Each pressure node receives storage from its adjacent half-cells.
        # A section boundary shares one pressure and carries the same flow.
        node_compliances = half_compliances + np.r_[half_compliances[1:], terminal_compliance]
        self._terminal_storage = float(node_compliances[-1])
        self._terminal_storage_without_gas = float(half_compliances[-1]) + terminal_liquid_compliance
        with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
            q_to_pressure = 1.0 / impedance / node_compliances
            p_to_flow = impedance / inertances
            damping = resistances / inertances
        if not all(np.all(np.isfinite(rate) & (rate > 0.0)) for rate in (q_to_pressure, p_to_flow, damping)):
            raise DomainError("The impulse-line state rates must be representable.", field="pressure_impulse_line")
        modes = configuration.viscous_radial_modes
        if modes:
            roots_squared = import_module("scipy.special").jn_zeros(2, modes) ** 2
            diffusion_rate = damping / 8.0
            inverse_squares = 1.0 / roots_squared
            # The J2 inverse-square and inverse-fourth-power sums are exact.
            # Combine the unresolved modes in one passive relaxation that
            # preserves both low-frequency moments of their impedance.
            tail_first = 1.0 / 12.0 - float(np.sum(inverse_squares))
            tail_second = 1.0 / 576.0 - float(np.sum(inverse_squares**2))
            with np.errstate(over="ignore", invalid="ignore"):
                decay_rates = np.r_[roots_squared, tail_first / tail_second][:, None] * diffusion_rate
                viscous_rates = 4.0 * np.r_[np.ones(modes), tail_first**2 / tail_second][:, None] * diffusion_rate
                damping += np.sum(viscous_rates, axis=0)
            if not np.all(np.isfinite(decay_rates)) or not np.all(np.isfinite(damping)):
                raise DomainError("The impulse-line viscous mode rates must be representable.", field="pressure_impulse_line")
        else:
            decay_rates = ()
            viscous_rates = ()

        flow_size = n * (1 + len(decay_rates))
        creep_rates = _wall_creep_rates(sections, node_compliances)
        pressure_start = flow_size + len(creep_rates)
        size = pressure_start + n
        self._cached_steps = 16
        if creep_rates:
            self._cached_steps = min(16, max(1, (32 * 1024**2) // (8 * (size + 2)**2)))
        self._matrix = np.zeros((size, size))
        self._tap_input = np.zeros(size)
        self._tap_input[0] = p_to_flow[0]
        flow_indices = np.arange(n)
        # Each memory state follows the local flow with its diffusion rate.
        # The lag between the flow and memory state contributes to wall drag.
        for mode, (decay_rate, viscous_rate) in enumerate(zip(decay_rates, viscous_rates, strict=True), start=1):
            mode_indices = n * mode + flow_indices
            self._matrix[flow_indices, mode_indices] = viscous_rate
            self._matrix[mode_indices, flow_indices] = decay_rate
            self._matrix[mode_indices, mode_indices] = -decay_rate
        for i in range(n):
            pressure = pressure_start + i
            self._matrix[i, i] = -damping[i]
            self._matrix[i, pressure] = -p_to_flow[i]
            self._matrix[pressure, i] = q_to_pressure[i]
            if i > 0:
                self._matrix[i, pressure - 1] = p_to_flow[i]
                self._matrix[pressure - 1, i] = -q_to_pressure[i - 1]
        # A creep state follows pressure. Its changing volume is subtracted
        # from the net flow available for instantaneous pressure storage.
        for creep_state, (node, decay, pressure_rate) in enumerate(creep_rates, start=flow_size):
            pressure = pressure_start + node
            self._matrix[creep_state, pressure] = decay
            self._matrix[creep_state, creep_state] = -decay
            self._matrix[pressure, creep_state] = pressure_rate
            self._matrix[pressure, pressure] -= pressure_rate
        if not np.all(np.isfinite(self._matrix)):
            raise DomainError("The combined impulse-line state rates must be representable.", field="pressure_impulse_line")
        self._flow_size = flow_size
        self._state = np.r_[np.zeros(flow_size), np.full(size - flow_size, physical_pressure_pa)]
        self.value = physical_pressure_pa
        transit = fsum(section.transit_time for section in sections)
        wave_speed = fsum(section.length_m for section in geometry) / transit
        totals = (fsum(section.inertance for section in sections), fsum(section.resistance for section in sections),
                  fsum(section.compliance for section in sections))
        if any(not isfinite(value) or value <= 0.0 for value in (transit, wave_speed, *totals)):
            raise DomainError("The total impulse-line properties must be representable.", field="pressure_impulse_line")
        wall_compliance = fsum(compliance for section in sections for _, compliance in section.creep)
        if not isfinite(totals[-1] + wall_compliance):
            raise DomainError("The relaxed impulse-line compliance must be representable.", field="pressure_impulse_line")
        self.properties = KITPressureImpulseLineProperties(
            liquid_temperature_k, wave_speed, transit, *totals, terminal_compliance, wall_compliance, heads[-1], terminal_absolute_pa,
        )

    def advance(self, initial: float, final: float, dt: float) -> None:
        flow_size = self._flow_size
        if dt not in self._steps:
            if len(self._steps) >= self._cached_steps:
                self._steps.pop(next(iter(self._steps)))
            self._steps[dt] = _impulse_transition(self._np, self._expm, self._matrix, self._tap_input[:, None], dt)
        relative = self._np.r_[self._state[:flow_size], self._state[flow_size:] - initial, 0.0, final - initial]
        self._state = self._steps[dt] @ relative
        self._state[flow_size:] += initial
        self.value = real(float(self._state[-1]), "pressure_impulse_line")

    def transfer(self, frequency_hz: float) -> complex:
        """Return harmonic differential pressure gain for independent line checks."""
        operator = 2j * pi * frequency_hz * self._np.eye(len(self._state)) - self._matrix
        return complex(self._np.linalg.solve(operator, self._tap_input)[-1])


class _ImpulseLinePairPressure:
    """Advance two pressure lines with a volume-conserving diaphragm coupling."""

    def __init__(self, upstream: _ImpulseLinePressure, downstream: _ImpulseLinePressure, diaphragm_compliance: float,
                 upstream_pa: float, differential_pa: float, np: Any, expm: Any, *, terminal_gas_model: str = "linearized") -> None:
        self._np = np
        self._expm = expm
        split = len(upstream._state)
        size = split + len(downstream._state)
        self._terminals = [split - 1, size - 1]
        self._upstream_storage = slice(upstream._flow_size, split)
        self._downstream_storage = slice(split + downstream._flow_size, size)
        self._matrix = np.zeros((size, size))
        self._matrix[:split, :split] = upstream._matrix
        self._matrix[split:, split:] = downstream._matrix
        self._tap_inputs = np.zeros((size, 2))
        self._tap_inputs[:split, 0] = upstream._tap_input
        self._tap_inputs[split:, 1] = downstream._tap_input
        # The diaphragm volume added to one cavity leaves the other one.
        # Scale the two terminal continuity equations before inverting them.
        a = diaphragm_compliance / upstream._terminal_storage
        b = diaphragm_compliance / downstream._terminal_storage
        denominator = 1.0 + a + b
        if not isfinite(denominator):
            raise DomainError("The impulse-line diaphragm coupling must be representable.", field="pressure_impulse_line")
        self._diaphragm_ratios = a, b
        self._terminal_rows = self._matrix[self._terminals].copy()
        self._terminal_reference_storage = upstream._terminal_storage, downstream._terminal_storage
        self._terminal_base_storage = upstream._terminal_storage_without_gas, downstream._terminal_storage_without_gas
        self._gas_pockets = upstream._gas_pocket, downstream._gas_pocket
        self._solve_ivp = (import_module("scipy.integrate").solve_ivp
                           if terminal_gas_model == "polytropic" and any(self._gas_pockets) else None)
        coupling = np.array([[1.0 + b, a], [b, 1.0 + a]]) / denominator
        self._matrix[self._terminals] = coupling @ self._matrix[self._terminals]
        self._state = np.zeros(size)
        self._reference_pa = upstream_pa
        self._minimum_upstream_boundary_pa = -upstream._minimum_hydrostatic_head_pa
        self._minimum_downstream_boundary_pa = -downstream._minimum_hydrostatic_head_pa
        self._state[self._downstream_storage] = -differential_pa
        self._steps: dict[float, Any] = {}
        self._cached_steps = min(16, max(1, (32 * 1024**2) // (8 * (size + 4)**2)))
        # Each leg state stores pressure after removing its fixed hydrostatic
        # profile. The diaphragm responds to changes in terminal pressure.
        hydrostatic_dp = upstream.properties.hydrostatic_pressure_change_pa - downstream.properties.hydrostatic_pressure_change_pa
        self.properties = KITPressureImpulseLinePairProperties(upstream.properties, downstream.properties, hydrostatic_dp)
        self.value = real(differential_pa + hydrostatic_dp, "pressure_impulse_line")

    def advance(self, initial_dp: float, final_dp: float, dt: float, upstream_pa: float) -> None:
        if (upstream_pa <= self._minimum_upstream_boundary_pa
                or upstream_pa - max(initial_dp, final_dp) <= self._minimum_downstream_boundary_pa):
            raise DomainError("Impulse-line hydrostatic pressures must stay positive in absolute units.", field="pressure_impulse_line")
        upstream = upstream_pa - self._reference_pa
        downstream = upstream - initial_dp
        relative = self._np.r_[self._state, 0.0, 0.0, 0.0, initial_dp - final_dp]
        relative[self._upstream_storage] -= upstream
        relative[self._downstream_storage] -= downstream
        if self._solve_ivp is None:
            if dt not in self._steps:
                if len(self._steps) >= self._cached_steps:
                    self._steps.pop(next(iter(self._steps)))
                self._steps[dt] = _impulse_transition(self._np, self._expm, self._matrix, self._tap_inputs, dt)
            next_state = self._steps[dt] @ relative
        else:
            absolute_offsets = self._np.array([
                upstream_pa + self.properties.upstream.hydrostatic_pressure_change_pa,
                upstream_pa - initial_dp + self.properties.downstream.hydrostatic_pressure_change_pa,
            ])
            next_state = self._advance_polytropic(relative[:-4], dt, initial_dp - final_dp, absolute_offsets)
        next_state[self._upstream_storage] += upstream
        next_state[self._downstream_storage] += downstream
        high, low = next_state[self._terminals]
        self.value = real(float(high - low) + self.properties.hydrostatic_differential_pa, "pressure_impulse_line")
        self._state = next_state

    def _gas_coupling(self, absolute_pressures: Any) -> tuple[Any, tuple[float, float]]:
        fractions = []
        derivatives = []
        for pocket, pressure, base, reference in zip(
            self._gas_pockets, absolute_pressures, self._terminal_base_storage, self._terminal_reference_storage, strict=True,
        ):
            compliance, derivative = (0.0, 0.0) if pocket is None else pocket.compliance(float(pressure))
            fractions.append((base + compliance) / reference)
            derivatives.append(derivative / reference)
        high, low = fractions
        a, b = self._diaphragm_ratios
        determinant = high * low + a * low + b * high
        if not isfinite(determinant) or determinant <= 0.0:
            raise DomainError("Terminal gas and diaphragm storage must be representable.", field="pressure_impulse_line")
        matrix = self._np.array([[low + b, a], [b, high + a]]) / determinant
        return matrix, (derivatives[0], derivatives[1])

    def _advance_polytropic(self, initial: Any, dt: float, downstream_increment: float, absolute_offsets: Any) -> Any:
        solve = self._solve_ivp
        assert solve is not None
        forcing = self._tap_inputs[:, 1] * downstream_increment

        def rates(fraction: float, state: Any) -> Any:
            coupling, _ = self._gas_coupling(absolute_offsets + state[self._terminals])
            derivative = self._matrix @ state + fraction * forcing
            derivative[self._terminals] = coupling @ (self._terminal_rows @ state)
            return dt * derivative

        def jacobian(_fraction: float, state: Any) -> Any:
            coupling, compliance_derivatives = self._gas_coupling(absolute_offsets + state[self._terminals])
            terminal_rates = coupling @ (self._terminal_rows @ state)
            terminal_rows = self._terminal_rows.copy()
            # Differentiate M(p) p' = net volume flow at the two terminals.
            terminal_rows[self._np.arange(2), self._terminals] -= self._np.asarray(compliance_derivatives) * terminal_rates
            matrix = self._matrix.copy()
            matrix[self._terminals] = coupling @ terminal_rows
            return dt * matrix

        solution = solve(rates, (0.0, 1.0), initial, method="Radau", jac=jacobian, rtol=1e-8, atol=1e-7, t_eval=(1.0,))
        if not solution.success:
            raise ConvergenceError("Polytropic terminal gas integration did not converge.", field="pressure_impulse_line")
        return solution.y[:, -1]

    def transfer(self, frequency_hz: float) -> tuple[complex, complex]:
        """Differential pressure gains from the upstream and downstream taps."""
        operator = 2j * pi * frequency_hz * self._np.eye(len(self._state)) - self._matrix
        high, low = self._np.linalg.solve(operator, self._tap_inputs)[self._terminals]
        upstream, downstream = high - low
        return complex(upstream), complex(downstream)


@dataclass(frozen=True, slots=True)
class _PressureInterval:
    start: float
    end: float
    first: float
    last: float

    def pressure(self, time: float) -> float:
        return self.first + (time - self.start) / (self.end - self.start) * (self.last - self.first)


class _FilteredPressure:
    def __init__(self, configuration: KITPressureSensorResponse, physical_pressure_pa: float,
                 np: Any, expm: Any) -> None:
        self._np = np
        self._expm = expm
        self._angular_frequency = 2 * pi * configuration.natural_frequency_hz
        self._damping_ratio = configuration.damping_ratio
        self.value = physical_pressure_pa if configuration.initial_pressure_pa is None else configuration.initial_pressure_pa
        self._scaled_slope = real(configuration.initial_pressure_rate_pa_s / self._angular_frequency, "pressure_sensor_response")
        self._updates: dict[float, Any] = {}
        self._delay = configuration.transport_delay_s
        self._initial_input = physical_pressure_pa
        self._time = 0.0
        self._delayed: deque[_PressureInterval] = deque()

    def advance(self, initial: float, final: float, dt: float) -> None:
        if self._delay == 0.0:
            self._advance_linear(initial, final, dt)
            return
        start = self._time
        self._time += dt
        self._delayed.append(_PressureInterval(start + self._delay, self._time + self._delay, initial, final))
        if start < self._delay:
            before_arrival = min(self._time, self._delay)
            self._advance_linear(self._initial_input, self._initial_input, before_arrival - start)
            start = before_arrival
        while start < self._time:
            interval = self._delayed[0]
            if interval.end <= start:
                self._delayed.popleft()
                continue
            end = min(self._time, interval.end)
            self._advance_linear(interval.pressure(start), interval.pressure(end), end - start)
            start = end

    def _advance_linear(self, initial: float, final: float, dt: float) -> None:
        if dt not in self._updates:
            frequency = real(self._angular_frequency * dt, "pressure_sensor_response")
            damping = real(2.0 * (self._damping_ratio * frequency), "pressure_sensor_response")
            # Normalize the time coordinate to one step, so the fourth state
            # is the finite pressure increment, including for very short steps.
            generator = self._np.array([
                [0.0, frequency, 0.0, 0.0],
                [-frequency, -damping, frequency, 0.0],
                [0.0, 0.0, 0.0, 1.0],
                [0.0, 0.0, 0.0, 0.0],
            ])
            self._updates[dt] = self._expm(generator)[:2]
        # Shifting the equilibrium to the initial signal preserves a constant
        # pressure exactly and limits cancellation for small pressure changes.
        difference, slope = self._updates[dt] @ self._np.array([self.value - initial, self._scaled_slope, 0.0, final - initial])
        self.value = real(initial + float(difference), "pressure_sensor_response")
        self._scaled_slope = real(float(slope), "pressure_sensor_response")
