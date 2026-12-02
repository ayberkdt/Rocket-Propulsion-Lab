"""Calibrated differential pressure measurement response for the KIT water rig."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from importlib import import_module
from math import isfinite, pi, sqrt
from typing import Any

from rocket_propulsion.core.errors import DomainError, InputError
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
class KITPressureImpulseLine:
    """Geometry and compliance for two matched water-filled impulse lines."""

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

    def __post_init__(self) -> None:
        cells = integer(self.axial_cells, "pressure_impulse_line.axial_cells")
        if not 1 <= cells <= 32:
            raise InputError("Use 1 to 32 impulse-line axial cells.", field="pressure_impulse_line.axial_cells")
        object.__setattr__(self, "axial_cells", cells)
        modes = integer(self.viscous_radial_modes, "pressure_impulse_line.viscous_radial_modes")
        if not 0 <= modes <= 16:
            raise InputError("Use 0 to 16 impulse-line viscous radial modes.", field="pressure_impulse_line.viscous_radial_modes")
        object.__setattr__(self, "viscous_radial_modes", modes)
        positive = ("length_m", "inner_diameter_m", "gas_compression_exponent")
        nonnegative = ("terminal_liquid_volume_m3", "diaphragm_compliance_m3_pa", "trapped_gas_volume_m3")
        optional_positive = ("liquid_temperature_k", "effective_wave_speed_m_s", "wall_thickness_m", "wall_youngs_modulus_pa")
        for name in (*positive, *nonnegative, *optional_positive):
            value = getattr(self, name)
            if value is None and name in optional_positive:
                continue
            value = real(value, f"pressure_impulse_line.{name}")
            if value < 0.0 or (value == 0.0 and name not in nonnegative):
                raise InputError("Use positive line length, diameter, temperature and wave speed with nonnegative terminal loads.",
                                 field=f"pressure_impulse_line.{name}")
            object.__setattr__(self, name, value)
        if (self.wall_thickness_m is None) != (self.wall_youngs_modulus_pa is None):
            raise InputError("Supply both tube wall thickness and Young's modulus for elastic-wave calculations.",
                             field="pressure_impulse_line")
        if self.wall_thickness_m is not None and self.effective_wave_speed_m_s is not None:
            raise InputError("Choose measured wave speed or tube wall properties.", field="pressure_impulse_line")


@dataclass(frozen=True, slots=True)
class KITPressureImpulseLineProperties:
    liquid_temperature_k: float
    effective_wave_speed_m_s: float
    transit_time_s: float
    line_inertance_pa_s2_m3: float
    line_flow_resistance_pa_s_m3: float
    line_compliance_m3_pa: float
    added_terminal_compliance_m3_pa: float


class _ImpulseLinePressure:
    """Advance the differential mode of the two identical pressure lines."""

    def __init__(self, configuration: KITPressureImpulseLine, fluid: WallFluidProperties, liquid_temperature_k: float,
                 reference_pressure_pa: float, physical_pressure_pa: float, np: Any, expm: Any) -> None:
        self._np = np
        self._expm = expm
        self._steps: dict[float, Any] = {}
        n = configuration.axial_cells
        radius = configuration.inner_diameter_m / 2.0
        area = pi * radius * radius
        length = configuration.length_m
        density = fluid.density_kg_m3
        wave_speed = configuration.effective_wave_speed_m_s or fluid.sound_speed_m_s
        if configuration.wall_thickness_m is not None and configuration.wall_youngs_modulus_pa is not None:
            reciprocal_speed_squared = (1.0 / fluid.sound_speed_m_s**2
                                        + density * configuration.inner_diameter_m
                                        / configuration.wall_youngs_modulus_pa / configuration.wall_thickness_m)
            wave_speed = 1.0 / sqrt(reciprocal_speed_squared)
        if area <= 0.0 or not isfinite(area):
            raise DomainError("The impulse-line flow area must be representable.", field="pressure_impulse_line")
        if wave_speed <= 0.0 or not isfinite(wave_speed):
            raise DomainError("The impulse-line wave speed must be representable.", field="pressure_impulse_line")
        impedance = density * wave_speed / area
        bulk_modulus = density * fluid.sound_speed_m_s**2
        inertance = density * length / area
        resistance = 8.0 * pi * fluid.viscosity_pa_s * length / area / area
        line_compliance = area * length / density / wave_speed / wave_speed
        terminal_compliance = (
            configuration.terminal_liquid_volume_m3 / bulk_modulus
            + 2.0 * configuration.diaphragm_compliance_m3_pa
            + configuration.trapped_gas_volume_m3 / reference_pressure_pa / configuration.gas_compression_exponent
        )
        terminal_cell = 0.5 * line_compliance / n + terminal_compliance
        rates = (
            impedance, inertance / n, resistance / n, line_compliance / n, terminal_cell,
        )
        if any(not isfinite(value) or value <= 0.0 for value in rates):
            raise DomainError("The impulse-line inertance, resistance and compliance must be representable.",
                              field="pressure_impulse_line")
        q_to_pressure = 1.0 / impedance / (line_compliance / n)
        q_to_terminal = 1.0 / impedance / terminal_cell
        p_to_flow = impedance / (inertance / n)
        damping = (resistance / n) / (inertance / n)
        if not all(isfinite(value) for value in (q_to_pressure, q_to_terminal, p_to_flow, damping)):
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
                decay_rates = diffusion_rate * np.r_[roots_squared, tail_first / tail_second]
                viscous_rates = 4.0 * diffusion_rate * np.r_[np.ones(modes), tail_first**2 / tail_second]
            damping += float(np.sum(viscous_rates))
            if not np.all(np.isfinite(decay_rates)) or not isfinite(damping):
                raise DomainError("The impulse-line viscous mode rates must be representable.", field="pressure_impulse_line")
        else:
            decay_rates = ()
            viscous_rates = ()

        flow_size = n * (1 + len(decay_rates))
        size = flow_size + n
        self._matrix = np.zeros((size, size))
        self._tap_input = np.zeros(size)
        self._tap_input[0] = p_to_flow
        flow_indices = np.arange(n)
        # Each memory state follows the local flow with its diffusion rate.
        # The lag between the flow and memory state contributes to wall drag.
        for mode, (decay_rate, viscous_rate) in enumerate(zip(decay_rates, viscous_rates, strict=True), start=1):
            mode_indices = n * mode + flow_indices
            self._matrix[flow_indices, mode_indices] = viscous_rate
            self._matrix[mode_indices, flow_indices] = decay_rate
            self._matrix[mode_indices, mode_indices] = -decay_rate
        for i in range(n):
            pressure = flow_size + i
            self._matrix[i, i] = -damping
            self._matrix[i, pressure] = -p_to_flow
            self._matrix[pressure, i] = q_to_terminal if i == n - 1 else q_to_pressure
            if i > 0:
                self._matrix[i, pressure - 1] = p_to_flow
                self._matrix[pressure - 1, i] = -q_to_pressure
        self._flow_size = flow_size
        self._state = np.r_[np.zeros(flow_size), np.full(n, physical_pressure_pa)]
        self.value = physical_pressure_pa
        self.properties = KITPressureImpulseLineProperties(
            liquid_temperature_k, wave_speed, length / wave_speed, inertance, resistance, line_compliance, terminal_compliance,
        )

    def advance(self, initial: float, final: float, dt: float) -> None:
        flow_size = self._flow_size
        size = len(self._state)
        if dt not in self._steps:
            generator = self._np.zeros((size + 2, size + 2))
            with self._np.errstate(over="ignore", invalid="ignore"):
                generator[:size, :size] = dt * self._matrix
                generator[:size, size] = dt * self._tap_input
            if not self._np.all(self._np.isfinite(generator)):
                raise DomainError("The impulse-line time-step rates must be representable.", field="pressure_impulse_line")
            generator[size, size + 1] = 1.0
            if len(self._steps) >= 16:
                self._steps.pop(next(iter(self._steps)))
            self._steps[dt] = self._expm(generator)[:size]
        relative = self._np.r_[self._state[:flow_size], self._state[flow_size:] - initial, 0.0, final - initial]
        self._state = self._steps[dt] @ relative
        self._state[flow_size:] += initial
        self.value = real(float(self._state[-1]), "pressure_impulse_line")

    def transfer(self, frequency_hz: float) -> complex:
        """Return harmonic differential pressure gain for independent line checks."""
        operator = 2j * pi * frequency_hz * self._np.eye(len(self._state)) - self._matrix
        return complex(self._np.linalg.solve(operator, self._tap_input)[-1])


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
