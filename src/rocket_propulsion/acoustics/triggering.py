"""Where a longitudinal oscillation settles, which pulse starts it, and when none can.

Linear theory gives a mode one growth rate. When the oscillation is no longer small two things change it: the wave steepens and hands its energy to the harmonics
(:mod:`~rocket_propulsion.acoustics.limit_cycle`, Culick [1]_), and the combustion answers a strong wave differently from a weak one. :class:`LongitudinalModes` puts both into the amplitude equations::

    dz_n/dt = (alpha_n + g_n(|z_n|)) z_n - i theta_n z_n - i n beta [sum_{m<n} z_m z_{n-m}/2 + sum_m z_{n+m} conj(z_m)]

``g_n`` is what the growth rate gains at an amplitude. It comes from a response at finite amplitude, for example :func:`~rocket_propulsion.acoustics.spray_response.spray_oscillation`, or from a measured or
computed describing function; :func:`tabulated_change` makes it from a table.

* :func:`oscillation_branch` follows the steady oscillations over the growth rate of the first mode by arc length [2]_. If ``g`` grows with the amplitude faster than steepening takes the energy away, the branch
  leans backwards: at growth rates that a linear analysis calls stable, a quiet flame and a strong oscillation exist side by side. The turning point is the last growth rate at which that is so.
* :func:`pulse_threshold` finds the smallest pulse of a given shape that starts the oscillation, by following the amplitude equations in time.

Steepening alone never triggers: with ``g = 0`` the branch leans forward and no oscillation exists while every mode is damped.

:func:`clipped_burning_rate` is the one saturation that needs no further number: a burning rate cannot become negative. In the only combustor compared it brought the calculated amplitude from factors of 2 to 10 above
the measured one down to 1.5 to 1.9 (``validation/cvrc_limit_cycle``).

Limits: longitudinal modes with frequencies close to multiples of the first; second-order gas dynamics, which loses its accuracy above about 0.3 of the mean pressure from peak to peak; ``g_n`` of a mode depends on
the amplitude of that mode alone; no transverse modes.

References
----------
.. [1] CULICK-1976. F. E. C. Culick, "Nonlinear Behavior of Acoustic Waves in Combustion Chambers", Acta Astronautica 3, 715-757, 1976 (bibliographic citation).
.. [2] ALLGOWER-GEORG-2003. E. L. Allgower and K. Georg, "Introduction to Numerical Continuation Methods", SIAM, 2003 (bibliographic citation).
.. [3] DOWLING-1997. A. P. Dowling, "Nonlinear self-excited oscillations of a ducted flame", Journal of Fluid Mechanics 346, 271-290, 1997, https://doi.org/10.1017/S0022112097006484
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import asin, fsum, pi, sqrt

from rocket_propulsion.core.continuation import CurvePoint, eigenvalues, trace_curve
from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.linalg import solve
from rocket_propulsion.core.numerics import monotone_slopes
from rocket_propulsion.core.validation import numeric_range_guard, real, real_tuple

from ._checks import counting, positive
from .limit_cycle import _rates, wave_steepening_rate

__all__ = ["LongitudinalModes", "OscillationBranch", "PulseThreshold", "SteadyOscillation", "change_of_burning_rate", "clipped_burning_rate", "oscillation_branch", "pulse_threshold",
           "tabulated_change"]

#: ``change(n, amplitude)``: gain of the growth rate of mode ``n`` in 1/s, plus ``i`` times that of its angular frequency in rad/s.
Change = Callable[[int, float], complex]


def clipped_burning_rate(change: float) -> float:
    """Share of the linear response that is left when the burning rate cannot become negative [3]_.

    ``change`` is the amplitude of the burning rate over its mean without this limit, that is ``|R| A``. The first harmonic of a sinusoid that is cut off at one mean rate on both sides is
    ``2/pi (asin(1/X) + sqrt(1 - 1/X^2)/X)`` for ``X > 1``.

    References
    ----------
    .. [3] DOWLING-1997, for the saturation of the heat release.
    """
    size = real(change, "change")
    if size < 0.0:
        raise DomainError("The change of the burning rate cannot be negative.", field="change")
    return 1.0 if size <= 1.0 else 2.0 / pi * (asin(1.0 / size) + sqrt(1.0 - 1.0 / size ** 2) / size)


def change_of_burning_rate(share: float) -> float:
    """Change of the burning rate at which :func:`clipped_burning_rate` leaves this share, 1 for a share of 1."""
    wanted = real(share, "share")
    if not 1e-6 <= wanted <= 1.0:
        raise DomainError("The share must lie between 1e-6 and 1.", field="share")
    low, high = 1.0, 2.0 / wanted
    for _ in range(80):
        middle = 0.5 * (low + high)
        low, high = (middle, high) if clipped_burning_rate(middle) > wanted else (low, middle)
    return 0.5 * (low + high) if wanted < 1.0 else 1.0


def tabulated_change(amplitudes: Sequence[float], growth_changes_s: Sequence[float], frequency_changes_hz: Sequence[float] = ()) -> Change:
    """Gain of the growth rate of the first mode from a table, by monotone cubic interpolation.

    Parameters
    ----------
    amplitudes : sequence of float
        Pressure amplitude over the mean pressure, increasing from zero, 3 to 200 of them.
    growth_changes_s, frequency_changes_hz : sequence of float
        Growth rate and frequency at the amplitude less those of a small oscillation; both start with zero.

    Raises
    ------
    DomainError
        Also when the change is asked beyond the table.
    """
    x = real_tuple(amplitudes, "amplitudes")
    growth = real_tuple(growth_changes_s, "growth_changes_s")
    turn = real_tuple(frequency_changes_hz, "frequency_changes_hz") if frequency_changes_hz else (0.0,) * len(x)
    counting(len(x), "amplitudes", 3, 200)
    if len(growth) != len(x) or len(turn) != len(x) or x[0] != 0.0 or growth[0] != 0.0 or turn[0] != 0.0 or any(b <= a for a, b in pairwise(x)):
        raise DomainError("The table must start at zero, with increasing amplitudes and one change for each.", field="amplitudes")
    columns = [(values, monotone_slopes(x, values)) for values in (growth, turn)]

    def change(order: int, amplitude: float) -> complex:
        if order != 1:
            return 0j
        if amplitude > x[-1] * (1.0 + 1e-9):
            raise DomainError("The table does not reach this amplitude.", code="beyond_table", field="amplitudes")
        k = min(len(x) - 2, bisect_right(x, amplitude) - 1)
        h = x[k + 1] - x[k]
        t = (amplitude - x[k]) / h
        parts = [(1.0 + 2.0 * t) * (1.0 - t) ** 2 * y[k] + t * (1.0 - t) ** 2 * h * d[k] + t * t * (3.0 - 2.0 * t) * y[k + 1] + t * t * (t - 1.0) * h * d[k + 1] for y, d in columns]
        return complex(parts[0], 2.0 * pi * parts[1])

    return change


@dataclass(frozen=True, slots=True)
class LongitudinalModes:
    """Longitudinal modes of a chamber with a combustion response that depends on the amplitude.

    Attributes
    ----------
    growth_rates_s : tuple of float
        Growth rates of a small oscillation of the modes 1L, 2L, ..., 2 to 16 of them. Those of the harmonics must be negative.
    fundamental_frequency_hz, gamma : float
    frequency_offsets_hz : tuple of float
        Frequency of each mode less the multiple of the first; empty for zero.
    change : callable, optional
        Gain of the growth rate and angular frequency of mode ``n`` at an amplitude, see :func:`tabulated_change`.
    """

    growth_rates_s: tuple[float, ...]
    fundamental_frequency_hz: float
    gamma: float
    frequency_offsets_hz: tuple[float, ...] = ()
    change: Change | None = None

    def __post_init__(self) -> None:
        rates = real_tuple(self.growth_rates_s, "growth_rates_s")
        counting(len(rates), "growth_rates_s", 2, 16)
        offsets = real_tuple(self.frequency_offsets_hz, "frequency_offsets_hz") if self.frequency_offsets_hz else (0.0,) * len(rates)
        if len(offsets) != len(rates):
            raise DomainError("One frequency offset per mode is needed.", field="frequency_offsets_hz")
        if any(rate >= 0.0 for rate in rates[1:]):
            raise DomainError("The harmonics must be damped; a growing harmonic needs its own analysis.", code="growing_harmonic", field="growth_rates_s")
        object.__setattr__(self, "growth_rates_s", rates)
        object.__setattr__(self, "frequency_offsets_hz", offsets)
        wave_steepening_rate(self.gamma, self.fundamental_frequency_hz)

    @property
    def steepening_rate_s(self) -> float:
        """``beta``, see :func:`~rocket_propulsion.acoustics.limit_cycle.wave_steepening_rate`."""
        return wave_steepening_rate(self.gamma, self.fundamental_frequency_hz)

    def rates(self, z: Sequence[complex], growth_rate_s: float | None = None) -> list[complex]:
        """``dz_n/dt``; ``growth_rate_s`` takes the place of the growth rate of the first mode."""
        linear = []
        for k, (rate, offset) in enumerate(zip(self.growth_rates_s, self.frequency_offsets_hz, strict=True)):
            # In p'/p ~ exp(-i n omega_1 t) a higher frequency is a negative rotation.
            gain = self.change(k + 1, abs(z[k])).conjugate() if self.change is not None else 0j
            linear.append(complex(growth_rate_s if k == 0 and growth_rate_s is not None else rate, -2.0 * pi * offset) + gain)
        return _rates(list(z), linear, self.steepening_rate_s)


@dataclass(frozen=True, slots=True)
class SteadyOscillation:
    """One steady oscillation.

    Attributes
    ----------
    growth_rate_s : float
        Growth rate of a small oscillation of the first mode.
    amplitudes : tuple of float
        Pressure amplitude of every mode at the injector face over the mean pressure.
    frequency_shift_hz : float
        Change of the fundamental frequency.
    stable : bool
        Whether the oscillation returns after a small disturbance. At a turning point it is on the edge, and rounding decides.
    waveform : tuple of complex
        The amplitudes with their phases, the first one real.
    """

    growth_rate_s: float
    amplitudes: tuple[float, ...]
    frequency_shift_hz: float
    stable: bool
    waveform: tuple[complex, ...]


@dataclass(frozen=True, slots=True)
class OscillationBranch:
    """Steady oscillations over the growth rate of the first mode.

    Attributes
    ----------
    points : tuple of SteadyOscillation
        In order along the branch, from the smallest amplitude.
    turning_points : tuple of SteadyOscillation
        Where the branch turns back.
    ended : str
        Why the branch ends.
    """

    points: tuple[SteadyOscillation, ...]
    turning_points: tuple[SteadyOscillation, ...]
    ended: str
    _system: LongitudinalModes

    def at(self, growth_rate_s: float) -> tuple[SteadyOscillation, ...]:
        """Every oscillation of the branch at a growth rate, by its amplitude."""
        wanted, found = real(growth_rate_s, "growth_rate_s"), []
        for left, right in pairwise(self.points):
            low, high = left.growth_rate_s - wanted, right.growth_rate_s - wanted
            if low * high < 0.0 or low == 0.0:
                share = low / (low - high) if low != high else 0.0
                guess = [(1.0 - share) * a + share * b for a, b in zip(left.waveform, right.waveform, strict=True)]
                found.append(_settled(self._system, guess, (1.0 - share) * left.frequency_shift_hz + share * right.frequency_shift_hz, wanted))
        return tuple(sorted(found, key=lambda point: point.amplitudes[0]))

    def trigger_amplitude(self, growth_rate_s: float) -> float | None:
        """Amplitude of the first mode in the unstable oscillation that separates the quiet state from the large one.

        Zero where every disturbance grows, None where no oscillation of the branch is unstable. A pulse of another shape has another threshold, see :func:`pulse_threshold`.
        """
        if growth_rate_s >= 0.0:
            return 0.0
        unstable = [point.amplitudes[0] for point in self.at(growth_rate_s) if not point.stable]
        return unstable[0] if unstable else None


class _Steady:
    """The amplitude equations in a frame that turns with the oscillation, over a typical rate."""

    def __init__(self, system: LongitudinalModes) -> None:
        self.system, self.count = system, len(system.growth_rates_s)
        self.unit = max(abs(system.growth_rates_s[1]), 1e-3 * system.steepening_rate_s)

    def flow(self, values: Sequence[float], turning: float, growth: float) -> list[float]:
        z = [complex(values[2 * k], values[2 * k + 1]) for k in range(self.count)]
        found = self.system.rates(z, growth)
        return [part / self.unit for k, value in enumerate(found) for part in ((value + 1j * (k + 1) * turning * z[k]).real, (value + 1j * (k + 1) * turning * z[k]).imag)]

    def unpacked(self, u: Sequence[float]) -> tuple[list[float], float, float]:
        """Parts of the amplitudes, with a real first one, the turning rate and the growth rate."""
        return [u[0], 0.0, *u[1:2 * self.count - 1]], u[2 * self.count - 1] * self.unit, u[2 * self.count] * self.unit

    def problem(self, u: Sequence[float]) -> tuple[list[float], list[list[float]]]:
        return self.flow(*self.unpacked(u)), _slope_matrix(lambda v: self.flow(*self.unpacked(v)), u)

    def described(self, u: Sequence[float]) -> SteadyOscillation:
        values, turning, growth = self.unpacked(u)
        found = sorted(eigenvalues(_slope_matrix(lambda v: self.flow(v, turning, growth), values)), key=abs)
        z = tuple(complex(values[2 * k], values[2 * k + 1]) for k in range(self.count))
        # One eigenvalue is zero: the oscillation may start at any moment.
        return SteadyOscillation(growth, tuple(abs(value) for value in z), turning / (2.0 * pi), all(value.real < 0.0 for value in found[1:]), z)


def _slope_matrix(function: Callable[[Sequence[float]], list[float]], place: Sequence[float]) -> list[list[float]]:
    """Derivatives by central differences, one row for each value of the function."""
    columns = []
    for k in range(len(place)):
        h = 1e-6 * max(abs(place[k]), 1e-3)
        more, less = list(place), list(place)
        more[k] += h
        less[k] -= h
        columns.append([(a - b) / (2.0 * h) for a, b in zip(function(more), function(less), strict=True)])
    return [list(row) for row in zip(*columns, strict=True)]


def _settled(system: LongitudinalModes, waveform: Sequence[complex], shift_hz: float, growth: float) -> SteadyOscillation:
    """Steady oscillation next to a guess, at a growth rate."""
    steady = _Steady(system)
    u = [waveform[0].real, *(part for value in waveform[1:] for part in (value.real, value.imag)), 2.0 * pi * shift_hz / steady.unit, growth / steady.unit]
    for _ in range(30):
        residual, rows = steady.problem(u)
        move = solve([*rows, [0.0] * (len(u) - 1) + [1.0]], [*residual, 0.0], scaled=True)
        u = [a - b for a, b in zip(u, move, strict=True)]
        if max(abs(b) for b in move) <= 1e-11:
            return steady.described(u)
    raise ConvergenceError("The steady oscillation at this growth rate was not found.", field="growth_rate_s")


@numeric_range_guard("growth_rates_s")
def oscillation_branch(system: LongitudinalModes, *, largest_amplitude: float = 0.5, max_points: int = 400) -> OscillationBranch:
    """Follow the steady oscillations over the growth rate of the first mode [1]_ [2]_.

    Parameters
    ----------
    system : LongitudinalModes
        The growth rate of its first mode is not used.
    largest_amplitude : float, default 0.5
        The branch ends at this amplitude of the first mode.
    max_points : int, default 400

    References
    ----------
    .. [1] CULICK-1976.
    .. [2] ALLGOWER-GEORG-2003.
    """
    top, steady, count = positive(largest_amplitude, "largest_amplitude"), _Steady(system), len(system.growth_rates_s)
    if top > 1.0:
        raise DomainError("An amplitude above the mean pressure has no meaning here.", field="largest_amplitude")
    beta, first = system.steepening_rate_s, 1e-3 * min(1.0, top)
    # A small oscillation: the first mode forces the second, and the growth rate balances what that takes.
    turn = 2.0 * pi * system.frequency_offsets_hz[0]
    second = 1j * beta * first ** 2 / (complex(system.growth_rates_s[1], -2.0 * pi * system.frequency_offsets_hz[1]) + 2j * turn)
    gain = system.change(1, first).real if system.change is not None else 0.0
    start = [first, second.real, second.imag, *([0.0] * (2 * count - 4)), turn / steady.unit, (beta * abs(second) - gain) / steady.unit]
    curve = trace_curve(steady.problem, start, direction=[1.0] + [0.0] * (2 * count), step=min(2e-3, 0.1 * top), max_step=0.02, min_step=1e-10, max_points=counting(max_points, "max_points", 10, 5000),
                        tests={"turn": lambda point: point.tangent[-1]}, stop=lambda point: not 0.0 < point.point[0] < top, tolerance=1e-10)
    points = [point for point in curve.points if 0.0 < point.point[0] <= top]

    def described(point: CurvePoint) -> SteadyOscillation:
        return steady.described(point.point)

    return OscillationBranch(tuple(described(point) for point in points), tuple(described(event.location) for event in curve.events if 0.0 < event.location.point[0] <= top), curve.ended, system)


@dataclass(frozen=True, slots=True)
class PulseThreshold:
    """Smallest pulse of one shape that starts an oscillation.

    Attributes
    ----------
    amplitude : float or None
        Factor of the shape; zero if every disturbance grows, None if no pulse up to the largest starts an oscillation.
    settles_at : tuple of float
        Amplitudes of the modes some time after a pulse just above the threshold.
    """

    amplitude: float | None
    settles_at: tuple[float, ...]


@numeric_range_guard("shape")
def pulse_threshold(system: LongitudinalModes, shape: Sequence[complex], *, largest: float = 0.5, relative_error: float = 1e-3) -> PulseThreshold:
    """Smallest factor of a pulse that is followed by an oscillation instead of silence.

    The amplitude equations are integrated from ``factor * shape`` with the classical fourth-order method until the oscillation dies out or settles. The first of 24 equal steps of the factor that is not followed by
    silence is found, and the threshold is bisected below it.

    Parameters
    ----------
    system : LongitudinalModes
        With the growth rates of the operating point.
    shape : sequence of complex
        Amplitude of each mode at the moment of the pulse; missing modes start at zero. ``(1,)`` is a pulse in the first mode alone.
    largest : float, default 0.5
        Largest factor tried.
    relative_error : float, default 1e-3
        Of the threshold, 1e-8 to 0.1.
    """
    count = len(system.growth_rates_s)
    start = [complex(value) for value in shape]
    if not 1 <= len(start) <= count or all(value == 0.0 for value in start):
        raise DomainError("The shape needs one amplitude for each of the first modes, not all zero.", field="shape")
    start += [0j] * (count - len(start))
    top = positive(largest, "largest")
    wanted = real(relative_error, "relative_error")
    if not 1e-8 <= wanted <= 0.1:
        raise DomainError("The relative error must lie between 1e-8 and 0.1.", field="relative_error")
    if system.growth_rates_s[0] >= 0.0:
        return PulseThreshold(0.0, _after(system, [1e-3 * value for value in start])[1])
    # A very large pulse may die out where a smaller one does not, so the first loud one is looked for from below.
    low, high = 0.0, top
    last: tuple[float, ...] = ()
    for k in range(1, 25):
        high = top * k / 24.0
        loud, last = _after(system, [high * value for value in start])
        if loud:
            break
        low = high
    else:
        return PulseThreshold(None, last)
    while high - low > wanted * high:
        middle = 0.5 * (low + high) if low > 0.0 else 0.25 * high
        if middle < 1e-9:
            break
        grows, state = _after(system, [middle * value for value in start])
        if grows:
            high, last = middle, state
        else:
            low = middle
    return PulseThreshold(high, last)


def _after(system: LongitudinalModes, z: list[complex]) -> tuple[bool, tuple[float, ...]]:
    """Whether an oscillation is left when the amplitudes no longer change, and the amplitudes."""
    beta, count = system.steepening_rate_s, len(z)
    fastest = max(abs(complex(rate, 2.0 * pi * offset)) for rate, offset in zip(system.growth_rates_s, system.frequency_offsets_hz, strict=True))
    slowest = min(abs(rate) for rate in system.growth_rates_s if rate) if any(system.growth_rates_s) else fastest
    window, span, before = 1.0 / slowest, 0.0, [abs(value) for value in z]
    size = fsum(before)
    for _ in range(400_000):
        level = fsum(abs(value) for value in z)
        if level < 1e-3 * size and level < 1e-3 or level < 1e-9:
            return False, tuple(abs(value) for value in z)
        if level > 5.0:
            raise ConvergenceError("The oscillation grows without a limit; more damped modes or a table that saturates are needed.", code="no_limit_cycle", field="growth_rates_s")
        step = min(0.25 / (fastest + abs(system.change(1, abs(z[0])) if system.change is not None else 0.0)), 0.25 / (count * beta * level))
        a = system.rates(z)
        b = system.rates([p + 0.5 * step * q for p, q in zip(z, a, strict=True)])
        c = system.rates([p + 0.5 * step * q for p, q in zip(z, b, strict=True)])
        d = system.rates([p + step * q for p, q in zip(z, c, strict=True)])
        z = [p + step / 6.0 * (q + 2.0 * r + 2.0 * s + t) for p, q, r, s, t in zip(z, a, b, c, d, strict=True)]
        span += step
        if span >= window:
            now = [abs(value) for value in z]
            if max(abs(p - q) for p, q in zip(now, before, strict=True)) < 1e-7 * max(now):
                return True, tuple(now)
            before, span = now, 0.0
    raise ConvergenceError("The amplitudes neither die out nor settle.", code="no_limit_cycle", field="growth_rates_s")
