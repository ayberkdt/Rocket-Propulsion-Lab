"""Calibrated differential pressure measurement response for the KIT water rig."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from math import isfinite, pi
from typing import Any

from rocket_propulsion.core.errors import InputError
from rocket_propulsion.core.validation import real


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
