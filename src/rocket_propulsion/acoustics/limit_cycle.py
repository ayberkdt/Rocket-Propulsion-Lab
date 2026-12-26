"""Amplitude reached by an unstable longitudinal oscillation.

Linear theory says whether a mode grows, not where it stops. For longitudinal
modes the nonlinearity of the gas motion itself transfers energy from the
unstable mode to its harmonics, which are damped, and a limit cycle results
(Culick [1]_, Awad and Culick [2]_).

To second order the two waves running up and down a closed chamber do not
interact on average; each steepens like a simple wave. The pressure is
``p'/p = f(x - c t) + f(-x - c t)`` with ``f`` of period ``2 L`` and::

    f_t + (gamma + 1)/(2 gamma) c f f_xi = (linear growth of each harmonic)

With ``p'/p = sum_n Re[z_n exp(-i n omega_1 t)] cos(n pi x/L)`` the Fourier
coefficients obey::

    dz_n/dt = (alpha_n + i theta_n) z_n
              - i n beta [ sum_{m<n} z_m z_{n-m}/2 + sum_m z_{n+m} conj(z_m) ],
    beta = (gamma + 1) omega_1 / (8 gamma)

which are Culick's time-averaged amplitude equations in complex form; the
derivation is in ``docs/ACOUSTIC_STABILITY.md``. Two modes give the closed
form ``|z_1| = sqrt(-alpha_1 alpha_2)/beta``, ``|z_2| = alpha_1/beta``.

Limits: longitudinal modes whose frequencies are multiples of the first (small
``theta_n``); quadratic gas dynamics only. With nothing else nonlinear the
oscillation cannot be triggered: if every ``alpha_n`` is negative the result is
zero. Nonlinear combustion and absorber losses change the amplitude: in the
combustor CVRC the measured one was 1.8 to 10 times smaller
(``validation/cvrc_limit_cycle``). :mod:`~rocket_propulsion.acoustics.triggering`
takes a response that depends on the amplitude.

References
----------
.. [1] CULICK-1976. F. E. C. Culick, "Nonlinear Behavior of Acoustic Waves in
       Combustion Chambers", Acta Astronautica 3, 715-757, 1976
       (bibliographic citation).
.. [2] AWAD-CULICK-1986. E. Awad and F. E. C. Culick, "On the Existence and
       Stability of Limit Cycles for Longitudinal Acoustic Modes in a
       Combustion Chamber", Combustion Science and Technology 46, 195-222,
       1986 (bibliographic citation).
"""

from __future__ import annotations

import cmath
from collections.abc import Sequence
from dataclasses import dataclass
from math import cos, fsum, isfinite, pi, sin

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.model_registry import model_metadata
from rocket_propulsion.core.validation import numeric_range_guard, real_tuple

from ._checks import counting, positive

__all__ = ["LIMIT_CYCLE_METADATA", "LimitCycle", "longitudinal_limit_cycle", "wave_steepening_rate"]

LIMIT_CYCLE_METADATA = model_metadata("acoustics-limit-cycle")


@dataclass(frozen=True, slots=True)
class LimitCycle:
    """Steady oscillation of coupled longitudinal modes.

    Attributes
    ----------
    amplitudes : tuple of float
        ``|z_n|``: pressure amplitude of each mode at the injector face over the
        mean pressure.
    phases_rad : tuple of float
        Phase of each mode, relative to the first.
    frequency_shift_hz : float
        Change of the fundamental frequency caused by the harmonics.
    peak_to_peak : float
        Peak-to-peak pressure at the injector face over the mean pressure.
    warnings : tuple of WarningMessage
        ``flame_saturation_left_out`` with every oscillation;
        ``truncated_spectrum`` when the highest mode still carries more than a
        tenth of the first; ``outside_weakly_nonlinear_range`` above 0.3.

    References
    ----------
    .. [1] CULICK-1976. F. E. C. Culick, Acta Astronautica 3, 1976
           (bibliographic citation).
    """

    amplitudes: tuple[float, ...]
    phases_rad: tuple[float, ...]
    frequency_shift_hz: float
    peak_to_peak: float
    warnings: tuple[WarningMessage, ...]

    def pressure(self, phase_rad: float) -> float:
        """``p'/p_mean`` at the injector face at a phase of the fundamental period."""
        return fsum(a * cos((n + 1) * phase_rad - p)
                   for n, (a, p) in enumerate(zip(self.amplitudes, self.phases_rad)))


def wave_steepening_rate(gamma: float, fundamental_frequency_hz: float) -> float:
    """``beta = (gamma + 1) omega_1/(8 gamma)`` in 1/s [1]_.

    References
    ----------
    .. [1] CULICK-1976. F. E. C. Culick, Acta Astronautica 3, 1976
           (bibliographic citation).
    """
    exponent = positive(gamma, "gamma")
    if exponent <= 1.0:
        raise DomainError("gamma must exceed 1.", field="gamma")
    return (exponent + 1.0) * 2.0 * pi * positive(
        fundamental_frequency_hz, "fundamental_frequency_hz") / (8.0 * exponent)


def _rates(z: list[complex], linear: list[complex], beta: float) -> list[complex]:
    count = len(z)
    result = []
    for n in range(1, count + 1):
        total = 0j
        for m in range(1, n):
            total += z[m - 1] * z[n - m - 1]
        total *= 0.5
        for m in range(1, count - n + 1):
            total += z[n + m - 1] * z[m - 1].conjugate()
        result.append(linear[n - 1] * z[n - 1] - 1j * n * beta * total)
    return result


@numeric_range_guard("growth_rates_s")
def longitudinal_limit_cycle(*, growth_rates_s: Sequence[float], fundamental_frequency_hz: float,
                             gamma: float, frequency_offsets_hz: Sequence[float] | None = None,
                             maximum_steps: int = 200000) -> LimitCycle:
    """Limit cycle of coupled longitudinal modes [1]_.

    The amplitude equations are integrated from a small disturbance with the
    classical fourth-order Runge-Kutta method until every amplitude is steady
    to 1e-9.

    Parameters
    ----------
    growth_rates_s : sequence of float
        ``alpha_n`` of modes 1L, 2L, ..., 2 to 40 of them, for example from
        :func:`rocket_propulsion.acoustics.chamber_modes.chamber_modes`.
    fundamental_frequency_hz : float
        Frequency of the first mode.
    gamma : float
        Isentropic exponent.
    frequency_offsets_hz : sequence of float, optional
        ``f_n - n f_1`` of each mode; zero when omitted.
    maximum_steps : int, optional
        Step budget.

    Returns
    -------
    LimitCycle
        All zeros when no mode is unstable.

    Raises
    ------
    ConvergenceError
        ``no_limit_cycle`` when the amplitude keeps growing or drifting: the
        modes supplied do not damp the energy that steepening passes to them.

    References
    ----------
    .. [1] AWAD-CULICK-1986. E. Awad and F. E. C. Culick, Combustion Science
           and Technology 46, 1986 (bibliographic citation).
    """
    alphas = real_tuple(growth_rates_s, "growth_rates_s")
    count = counting(len(alphas), "growth_rates_s", 2, 40)
    offsets = (0.0,) * count if frequency_offsets_hz is None else real_tuple(
        frequency_offsets_hz, "frequency_offsets_hz")
    if len(offsets) != count:
        raise DomainError("One frequency offset per mode is needed.", field="frequency_offsets_hz")
    beta = wave_steepening_rate(gamma, fundamental_frequency_hz)
    budget = counting(maximum_steps, "maximum_steps", 1000, 10_000_000)
    if max(alphas) <= 0.0:
        return LimitCycle((0.0,) * count, (0.0,) * count, 0.0, 0.0, ())
    # In p'/p ~ exp(-i n omega_1 t) a higher frequency is a negative rotation.
    linear = [complex(alpha, -2.0 * pi * offset) for alpha, offset in zip(alphas, offsets)]
    fastest = max(abs(value) for value in linear)
    scale = max(alphas) / beta
    z = [1e-3 * scale * (1.0 + 0.0j) / (n + 1) ** 2 for n in range(count)]
    span = 0.0
    reference = [abs(value) for value in z]
    window = 2.0 / max(alphas)
    for _ in range(budget):
        size = fsum(abs(value) for value in z)
        if not isfinite(size) or size > 1e3 * scale + 1e3:
            break
        step = min(0.25 / fastest, 0.25 / (count * beta * size + 1e-300))
        k1 = _rates(z, linear, beta)
        k2 = _rates([a + 0.5 * step * b for a, b in zip(z, k1)], linear, beta)
        k3 = _rates([a + 0.5 * step * b for a, b in zip(z, k2)], linear, beta)
        k4 = _rates([a + step * b for a, b in zip(z, k3)], linear, beta)
        z = [a + step / 6.0 * (b + 2.0 * c + 2.0 * d + e) for a, b, c, d, e in zip(z, k1, k2, k3, k4)]
        span += step
        if span >= window:
            now = [abs(value) for value in z]
            largest = max(now)
            if largest > 1e-2 * scale and max(abs(a - b) for a, b in zip(now, reference)) < 1e-9 * largest:
                return _finish(z, linear, beta)
            reference, span = now, 0.0
    raise ConvergenceError(
        "The amplitudes do not settle; add the damped higher modes or check their growth rates.",
        code="no_limit_cycle", field="growth_rates_s", details={"modes": count})


def _finish(z: list[complex], linear: list[complex], beta: float) -> LimitCycle:
    rotation = (_rates(z, linear, beta)[0] / z[0]).imag
    first = cmath.phase(z[0])
    amplitudes = tuple(abs(value) for value in z)
    phases = tuple((cmath.phase(value) - (n + 1) * first + pi) % (2.0 * pi) - pi for n, value in enumerate(z))
    samples = [fsum(a * (cos(n * t) * cos(p) + sin(n * t) * sin(p))
                   for n, (a, p) in enumerate(zip(amplitudes, phases), 1))
               for t in (2.0 * pi * k / 2048.0 for k in range(2048))]
    swing = max(samples) - min(samples)
    warnings = [WarningMessage(
        "flame_saturation_left_out", "The flame is taken to answer a strong wave like a weak one. In the one combustor "
        "compared the measured amplitude was 1.8 to 10 times smaller, so read this as an upper bound.", "warning",
        "growth_rates_s")]
    if amplitudes[-1] > 0.1 * amplitudes[0]:
        warnings.append(WarningMessage(
            "truncated_spectrum", "The highest mode still carries more than a tenth of the first; the "
            "waveform needs more modes.", "warning", "growth_rates_s"))
    if swing > 0.3:
        warnings.append(WarningMessage(
            "outside_weakly_nonlinear_range", "The oscillation exceeds 30 % of the mean pressure peak to "
            "peak; second-order gas dynamics is no longer accurate.", "warning"))
    # The amplitudes are steady to 1e-9; a rotation below that is not resolved.
    shift = 0.0 if abs(rotation) < 1e-9 * max(abs(value) for value in linear) else -rotation / (2.0 * pi)
    return LimitCycle(amplitudes, phases, shift, swing, tuple(warnings))
