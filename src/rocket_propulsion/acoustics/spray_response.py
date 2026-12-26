"""Response of a whole spray to a pressure oscillation: drops of every age, warmed up from the injection temperature.

:class:`~rocket_propulsion.acoustics.vaporization_response.VaporizationResponse` replaces the spray by one drop of mean mass that is fed at a constant rate. Here every drop has its own history: it is injected
cold at some moment of the oscillation, warms up, evaporates and disappears, and the response is the sum over all of them. That is how Heidmann and Wieber computed their numerical curves [1]_; the equations
of the single drop are the reduced ones of their analysis [2]_, with the blowing of the vapor kept.

One drop, with its mass ``m`` over the injected mass, the temperature ``T`` over the wet-bulb temperature, and the pressure ``P`` over its mean::

    dm/dt = -w,             w = sqrt(m P) g/tau,     g = ln(1 - p_v/p)/ln(1 - x)
    m dT/dt = k/tau sqrt(m P) (H - g),               H = g B/((1 + B)^g - 1)
    p_v = x p_mean exp(b (1 - 1/T)),                 k = 1/(b (t_p/t_v))

``sqrt(m P)`` is the heat and mass transfer of a drop in a fast gas. ``H`` is the heat that reaches the surface: the vapor that streams away carries a part of it back, the more the larger the transfer number
``B = c_vapor (T_gas - T_drop)/h`` is. At the wet-bulb temperature ``g = H = 1``.

What the sum over drops changes
    * Slow oscillations give no response: what is injected burns.
    * Fast ones give ``1/2 - beta < 0``: the drop has no time to warm up.
    * In between the largest in-phase response lies where the half-life is 0.3 to 0.4 periods. Drops that have to warm up answer about twice as strongly as drops injected at their wet-bulb temperature.
    * The blowing is not a detail. Without it the drops of heptane of [1]_ hardly drive an oscillation, because their temperature follows too slowly.

For the reference case of [1]_ the largest response is 0.55 to 0.6 here and 0.74 there, and it changes its sign at 1.2 half-lives per period instead of 1.4. The calculation of [1]_ also has the
acceleration of the drops and properties that vary with temperature.

Limits: one temperature inside a drop; relative velocity and properties constant during its life; a pressure below the critical pressure; no breakup; the response to the velocity of the wave is left out,
which [1]_ found nearly cancelling for travelling transverse modes and which matters for longitudinal ones.

References
----------
.. [1] NASA-TN-D-3424-HEIDMANN-WIEBER-1966. M. F. Heidmann and P. R. Wieber, "Analysis of n-Heptane Vaporization in Unstable Combustor with Traveling Transverse Oscillations", NASA TN D-3424, 1966,
       Eqs. (5)-(8) and pp. 13-21, https://ntrs.nasa.gov/citations/19660015099
.. [2] NASA-TN-D-3749-HEIDMANN-WIEBER-1966. M. F. Heidmann and P. R. Wieber, "Analysis of Frequency Response Characteristics of Propellant Vaporization", NASA TN D-3749, 1966,
       https://ntrs.nasa.gov/citations/19670003840
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from math import ceil, cos, exp, expm1, fsum, isfinite, log, log1p, pi, sin, sqrt

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.validation import numeric_range_guard, real

from ._checks import positive

__all__ = ["SprayOscillation", "SprayResponse", "spray_oscillation"]

#: ``sqrt(m)`` at which the history of a drop is cut off; the rest, one millionth of its mass, is added in closed form.
_END = 1e-3
#: ``|s|`` times the half-life beyond which the first two terms in ``1/s`` take the place of the integration.
_FAST = 400.0


@dataclass(frozen=True, slots=True)
class SprayResponse:
    """``R(s)`` of an evaporating spray, the sum over drops of every age [1]_.

    It has no poles, so chamber modes can be counted with it directly.

    Attributes
    ----------
    half_life_s : float
        Time from injection until half of a drop (of median size) has evaporated in steady gas, with its heating.
    vapor_pressure_ratio : float
        ``x``: vapor pressure at the wet-bulb temperature over the chamber pressure, between 0 and 1.
    heat_storage_ratio : float
        ``c T/(b h)``: heat to warm the drop over heat to evaporate it, see :func:`~rocket_propulsion.acoustics.vaporization_response.heat_storage_ratio`.
    vapor_pressure_exponent : float
        ``b = d ln(p_v)/d ln(T)`` at the wet-bulb temperature.
    transfer_number : float
        ``B = c_vapor (T_gas - T_drop)/h``; zero leaves the blowing out.
    injection_temperature_ratio : float
        Injection temperature over the wet-bulb temperature, 0.2 to 1.
    gas_temperature_exponent : float
        Relative change of ``T_gas - T_drop`` per relative change of the pressure: ``(gamma - 1)/gamma T_gas/(T_gas - T_drop)`` in an adiabatic wave, zero for a steady gas temperature.
    size_deviation : float
        Geometric standard deviation of the drop sizes by mass, 1 for equal drops. The half-life grows with the size to the power 3/2.

    References
    ----------
    .. [1] NASA-TN-D-3424-HEIDMANN-WIEBER-1966. NASA TN D-3424, 1966, https://ntrs.nasa.gov/citations/19660015099
    """

    half_life_s: float
    vapor_pressure_ratio: float
    heat_storage_ratio: float
    vapor_pressure_exponent: float
    transfer_number: float
    injection_temperature_ratio: float = 1.0
    gas_temperature_exponent: float = 0.0
    size_deviation: float = 1.0

    def __post_init__(self) -> None:
        for name in ("half_life_s", "vapor_pressure_ratio", "heat_storage_ratio", "vapor_pressure_exponent"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        for name in ("transfer_number", "injection_temperature_ratio", "gas_temperature_exponent", "size_deviation"):
            object.__setattr__(self, name, real(getattr(self, name), name))
        if self.vapor_pressure_ratio >= 1.0:
            raise DomainError("The vapor pressure must stay below the chamber pressure; a supercritical drop has no vapor pressure.", field="vapor_pressure_ratio")
        if not 0.001 <= self.heat_storage_ratio <= 100.0:
            raise DomainError("The heat storage ratio must lie between 0.001 and 100.", field="heat_storage_ratio")
        if not 1.0 <= self.vapor_pressure_exponent <= 60.0:
            raise DomainError("The exponent of the vapor pressure must lie between 1 and 60.", field="vapor_pressure_exponent")
        if not 0.0 <= self.transfer_number <= 1000.0:
            raise DomainError("The transfer number must lie between 0 and 1000.", field="transfer_number")
        if not 0.2 <= self.injection_temperature_ratio <= 1.0:
            raise DomainError("The injection temperature must lie between 0.2 and 1 times the wet-bulb temperature.", field="injection_temperature_ratio")
        if not 0.0 <= self.gas_temperature_exponent <= 1.0:
            raise DomainError("The exponent of the gas temperature must lie between 0 and 1.", field="gas_temperature_exponent")
        if not 1.0 <= self.size_deviation <= 4.0:
            raise DomainError("The geometric standard deviation of the sizes must lie between 1 and 4.", field="size_deviation")

    @classmethod
    def from_properties(cls, *, half_life_s: float, chamber_pressure_pa: float, wet_bulb_temperature_k: float, vapor_pressure_pa: float, vapor_pressure_exponent: float,
                        liquid_heat_capacity_j_kg_k: float, latent_heat_j_kg: float, vapor_heat_capacity_j_kg_k: float, gas_temperature_k: float, injection_temperature_k: float,
                        gamma: float | None = None, size_deviation: float = 1.0) -> SprayResponse:
        """Response from the properties of the liquid and of the gas; with ``gamma`` the gas temperature oscillates as in an adiabatic wave."""
        drop, gas = positive(wet_bulb_temperature_k, "wet_bulb_temperature_k"), positive(gas_temperature_k, "gas_temperature_k")
        latent, exponent = positive(latent_heat_j_kg, "latent_heat_j_kg"), positive(vapor_pressure_exponent, "vapor_pressure_exponent")
        if gas <= drop:
            raise DomainError("The gas must be hotter than the drop.", field="gas_temperature_k")
        wave = 0.0
        if gamma is not None:
            if not 1.0 < real(gamma, "gamma") < 2.0:
                raise DomainError("gamma must lie between 1 and 2.", field="gamma")
            wave = (gamma - 1.0) / gamma * gas / (gas - drop)
        return cls(half_life_s, positive(vapor_pressure_pa, "vapor_pressure_pa") / positive(chamber_pressure_pa, "chamber_pressure_pa"),
                   positive(liquid_heat_capacity_j_kg_k, "liquid_heat_capacity_j_kg_k") * drop / (exponent * latent), exponent,
                   positive(vapor_heat_capacity_j_kg_k, "vapor_heat_capacity_j_kg_k") * (gas - drop) / latent, positive(injection_temperature_k, "injection_temperature_k") / drop, wave, size_deviation)

    @property
    def lifetime_s(self) -> float:
        """Time from injection until a drop of median size has evaporated, in steady gas."""
        _, half, whole = _history(self._drop, 0)
        return self.half_life_s * whole / half

    @property
    def _drop(self) -> _Drop:
        return _Drop(self.vapor_pressure_ratio, self.heat_storage_ratio, self.vapor_pressure_exponent, self.transfer_number, self.injection_temperature_ratio, self.gas_temperature_exponent)

    @property
    def _sizes(self) -> tuple[tuple[float, float], ...]:
        """Half-lives of the size classes over that of the median size, with their shares of the mass."""
        width = 1.5 * log(self.size_deviation)
        if width == 0.0:
            return ((1.0, 1.0),)
        # The trapezoidal rule converges like an exponential here; the response has structure on a scale of a third in the logarithm of the half-life.
        count = ceil(4.5 / min(0.5, 0.35 / width))
        places = [4.5 * k / count for k in range(-count, count + 1)]
        weights = [exp(-0.5 * place * place) for place in places]
        whole = fsum(weights)
        return tuple((exp(place * width), weight / whole) for place, weight in zip(places, weights, strict=True))

    def __call__(self, s: complex) -> complex:
        drop = self._drop
        parts = [weight * _linear(drop, complex(s) * self.half_life_s * ratio) for ratio, weight in self._sizes]
        return complex(fsum(part.real for part in parts), fsum(part.imag for part in parts))


@dataclass(frozen=True, slots=True)
class _Drop:
    """The dimensionless drop."""

    x: float
    storage: float
    b: float
    blowing: float
    start: float
    gas: float

    def transfer(self, close: float) -> float:
        """``g`` at a ratio of vapor pressure and pressure."""
        return log1p(-close) / log1p(-self.x)

    def heat(self, g: float) -> float:
        """``H(g)``: heat that reaches the surface over that at the wet-bulb temperature without the share of the transfer."""
        width = log1p(self.blowing)
        if width == 0.0:
            return 1.0
        power = g * width
        return self.blowing / width if power < 1e-12 else g * self.blowing / expm1(power)

    def heat_slope(self, g: float) -> float:
        """``dH/dg``."""
        width = log1p(self.blowing)
        if width == 0.0:
            return 0.0
        power = g * width
        if power < 1e-5:
            return -0.5 * self.blowing * (1.0 - power / 3.0)
        rest = expm1(power)
        return self.blowing * (rest - power * (rest + 1.0)) / (rest * rest)


#: One step of the linear equations: its length and, at each of its two Gauss points, the coefficients of the step.
_Step = tuple[float, tuple[float, ...], tuple[float, ...]]


@lru_cache(maxsize=256)
def _history(drop: _Drop, level: int) -> tuple[tuple[_Step, ...], float, float]:
    """Steady history of a drop on a grid for the linear equations, its half-life and its life, both over ``tau``.

    The independent variable ``z`` has ``dt = tau r dz/(1 + n r)`` with ``r = sqrt(m)``: the steps follow the relaxation of the temperature at the end of the life and, for a larger ``n``, a fast oscillation
    at its beginning.
    """
    fast, k = (0.0 if level == 0 else 4.0 ** level), 1.0 / (drop.storage * drop.b)

    def rates(r: float, t: float) -> tuple[float, float, float]:
        g = drop.transfer(drop.x * exp(drop.b * (1.0 - 1.0 / t)))
        share = 1.0 / (1.0 + fast * r)
        return -0.5 * r * g * share, k * (drop.heat(g) - g) * share, r * share

    def moved(r: float, t: float, h: float) -> tuple[float, float, float]:
        """Fourth-order steps, short enough for the temperature."""
        parts = max(1, int(h * k * drop.b * 12.0 * (1.0 + log1p(drop.blowing))) + 1)
        h, age = h / parts, 0.0
        for _ in range(parts):
            a = rates(r, t)
            b = rates(r + 0.5 * h * a[0], t + 0.5 * h * a[1])
            c = rates(r + 0.5 * h * b[0], t + 0.5 * h * b[1])
            d = rates(r + h * c[0], t + h * c[1])
            r, t, age = (value + h * (p + 2.0 * q + 2.0 * u + v) / 6.0 for value, p, q, u, v in zip((r, t, age), a, b, c, d, strict=True))
        return r, t, age

    def coefficients(r: float, t: float) -> tuple[float, ...]:
        """Of ``dS/dz``, ``dT/dz`` and the response, see :func:`_linear`."""
        close, share = drop.x * exp(drop.b * (1.0 - 1.0 / t)), 1.0 / (1.0 + fast * r)
        g, heat = drop.transfer(close), 0.0
        slope = close / ((1.0 - close) * -log1p(-drop.x))
        heat, bend, follow = drop.heat(g), drop.heat_slope(g) - 1.0, slope * drop.b / (t * t)
        return (r * share, -0.5 * r * share * follow, -0.5 * r * share * (0.5 * g - slope),
                -k * share * (heat - g) / r, k * share * bend * follow, k * share * (0.5 * (heat - g) + drop.gas * heat - bend * slope),
                r * share * g, r * r * share * follow, r * r * share * (0.5 * g - slope))

    # Rate at which the temperature returns to the wet-bulb value.
    back = k * drop.b * (1.0 - drop.heat_slope(1.0)) * drop.x / ((1.0 - drop.x) * -log1p(-drop.x))
    r, t, age, half, steps, corner = 1.0, drop.start, 0.0, None, [], 0.5 - sqrt(3.0) / 6.0
    longest = min(0.1, max(3.0 / back, 0.02))
    while r > _END:
        warming = abs(rates(r, t)[1]) * drop.b / (t * t)
        h = min(0.1, longest * (1.0 + fast * r))
        if warming > 0.0:
            h = min(h, 0.15 / warming)
        first = moved(r, t, corner * h)
        second = moved(first[0], first[1], (1.0 - 2.0 * corner) * h)
        last = moved(second[0], second[1], corner * h)
        steps.append((h, coefficients(first[0], first[1]), coefficients(second[0], second[1])))
        after = age + first[2] + second[2] + last[2]
        if half is None and last[0] ** 2 <= 0.5:
            # The mass falls like a square; between two points of the grid its root is a straight line to the third order.
            share = (r - sqrt(0.5)) / (r - last[0])
            half = age + share * (after - age)
        r, t, age = last[0], last[1], after
        if len(steps) > 100_000:
            raise DomainError("The drop warms up too slowly to evaporate.", code="drop_does_not_evaporate", field="injection_temperature_ratio")
    assert half is not None
    return tuple(steps), half, age + 2.0 * r


def _linear(drop: _Drop, s: complex) -> complex:
    """``R`` of equal drops for ``p' ~ exp(s t)``, with ``s`` times the half-life.

    A drop of age ``a`` has seen ``exp(s a)`` since its injection. With ``S`` and ``T`` for the changes of ``sqrt(m)`` and of the temperature over ``exp(s a)``::

        dS/da = -s S - (g/2 + g_1 (b T/T_0^2 - 1))/(2 tau)
        dT/da = -s T + k/(tau r) ((H - g)/2 + e H + (H_1 - 1) g_1 (b T/T_0^2 - 1)) - k (H - g) S/(tau r^2)
        R = 1/tau int (S g + r (g/2 + g_1 (b T/T_0^2 - 1))) da

    The equations are solved by the two-point Gauss method, which stays stable where the temperature follows at once.
    """
    if s == 0.0:
        return 0j
    if not isfinite(abs(s)) or s.real < -20.0 and abs(s) > _FAST:
        raise DomainError("The oscillation decays too fast for the life of the drops.", field="s")
    if abs(s) > _FAST:
        near, limit = s * _FAST / abs(s), _fast_limit(drop)
        return limit + (_linear(drop, near) - limit) * near / s
    level = 0
    while 4.0 ** level < abs(s) and level < 5:
        level += 1
    steps, half, _ = _history(drop, level)
    s = s / half
    a, b, other = 0.25, 0.25 - sqrt(3.0) / 6.0, 0.25 + sqrt(3.0) / 6.0
    size, warm, total = 0j, 0j, 0j
    for h, one, two in steps:
        # Stage values from the pair of equations at both points, by elimination of the rates at the first point.
        p11, p12, p21, p22 = -s * one[0], one[1], one[3], one[4] - s * one[0]
        q11, q12, q21, q22 = -s * two[0], two[1], two[3], two[4] - s * two[0]
        f1, f2 = p11 * size + p12 * warm + one[2], p21 * size + p22 * warm + one[5]
        g1, g2 = q11 * size + q12 * warm + two[2], q21 * size + q22 * warm + two[5]
        # (I - h a P) K = f + h b P L,  (I - h a Q) L = g + h c Q K
        m11, m12, m21, m22 = 1.0 - h * a * p11, -h * a * p12, -h * a * p21, 1.0 - h * a * p22
        determinant = m11 * m22 - m12 * m21
        i11, i12, i21, i22 = m22 / determinant, -m12 / determinant, -m21 / determinant, m11 / determinant
        k1, k2 = i11 * f1 + i12 * f2, i21 * f1 + i22 * f2
        c11, c12, c21, c22 = (h * b * (i11 * p11 + i12 * p21), h * b * (i11 * p12 + i12 * p22), h * b * (i21 * p11 + i22 * p21), h * b * (i21 * p12 + i22 * p22))
        n11 = 1.0 - h * a * q11 - h * other * (q11 * c11 + q12 * c21)
        n12 = -h * a * q12 - h * other * (q11 * c12 + q12 * c22)
        n21 = -h * a * q21 - h * other * (q21 * c11 + q22 * c21)
        n22 = 1.0 - h * a * q22 - h * other * (q21 * c12 + q22 * c22)
        r1, r2 = g1 + h * other * (q11 * k1 + q12 * k2), g2 + h * other * (q21 * k1 + q22 * k2)
        determinant = n11 * n22 - n12 * n21
        l1, l2 = (n22 * r1 - n12 * r2) / determinant, (n11 * r2 - n21 * r1) / determinant
        k1, k2 = k1 + c11 * l1 + c12 * l2, k2 + c21 * l1 + c22 * l2
        first = one[6] * (size + h * (a * k1 + b * l1)) + one[7] * (warm + h * (a * k2 + b * l2)) + one[8]
        second = two[6] * (size + h * (other * k1 + a * l1)) + two[7] * (warm + h * (other * k2 + a * l2)) + two[8]
        total += 0.5 * h * (first + second)
        size, warm = size + 0.5 * h * (k1 + l1), warm + 0.5 * h * (k2 + l2)
    # What is left of the drop evaporates at the wet-bulb temperature with the change of its size at the cut.
    return total + 2.0 * _END * size


def _fast_limit(drop: _Drop) -> complex:
    """``R`` for an infinitely fast oscillation: every drop keeps its size and temperature."""
    steps, _, _ = _history(drop, 0)
    return complex(fsum(0.5 * h * (one[8] + two[8]) for h, one, two in steps))


@dataclass(frozen=True, slots=True)
class SprayOscillation:
    """Evaporation of a spray under a sinusoidal pressure of finite amplitude.

    Attributes
    ----------
    response : complex
        First harmonic of the evaporation rate over that of the pressure, both over their means. The real part is the response factor of [1]_.
    second_harmonic : complex
        Second harmonic of the evaporation rate over the amplitude of the pressure.
    lifetime_s : tuple of float
        Shortest and longest life of a drop, over the moments of its injection.
    vapor_pressure_reached : float
        Largest vapor pressure over the pressure at the same moment.
    """

    response: complex
    second_harmonic: complex
    lifetime_s: tuple[float, float]
    vapor_pressure_reached: float


@numeric_range_guard("amplitude")
def spray_oscillation(spray: SprayResponse, *, frequency_hz: float, amplitude: float, speed: Callable[[float], float] | None = None, injections: int = 16) -> SprayOscillation:
    """Response of a spray to ``p = p_0 (1 + A cos(w t))`` [1]_.

    The nonlinear equations of the drop are integrated from its injection to its end for moments spread over one period, and the harmonics of the sum are formed. For a small amplitude the result is ``spray(i w)``.

    Parameters
    ----------
    spray : SprayResponse
    frequency_hz : float
    amplitude : float
        Amplitude of the pressure over its mean, above 0 and below 1. Drops that live through more than 64 periods answer as to a small one.
    speed : callable, optional
        Relative speed of gas and drop over its steady value, at a phase angle of the pressure. Heat and mass transfer grow with its square root. A longitudinal wave with the velocity amplitude ``v`` over the
        steady relative speed has ``lambda angle: abs(1 + v sin(angle))``. Constant unless stated.
    injections : int, default 16
        Moments of injection in one period, 8 to 256.

    Raises
    ------
    DomainError
        ``drop_flashes`` if the pressure falls to the vapor pressure of a drop, where the equations end.

    References
    ----------
    .. [1] NASA-TN-D-3424-HEIDMANN-WIEBER-1966, https://ntrs.nasa.gov/citations/19660015099
    """
    size = real(amplitude, "amplitude")
    if not 0.0 < size < 1.0:
        raise DomainError("The amplitude must lie between 0 and 1.", field="amplitude")
    if isinstance(injections, bool) or not isinstance(injections, int) or not 8 <= injections <= 256:
        raise DomainError("The number of injections must lie between 8 and 256.", field="injections")
    omega, drop = 2.0 * pi * positive(frequency_hz, "frequency_hz"), spray._drop
    half = _history(drop, 0)[1]
    first: list[complex] = []
    second: list[complex] = []
    lives: list[float] = []
    reached = 0.0
    for ratio, weight in spray._sizes:
        unit = spray.half_life_s * ratio / half
        if omega * unit * half > _FAST:
            # Drops that live through more than 64 periods are taken from the linear response.
            if ratio <= 1.0:
                raise DomainError("The oscillation is too fast for the life of the drops to be followed one by one.", field="frequency_hz")
            first.append(weight * _linear(drop, 1j * omega * spray.half_life_s * ratio))
            continue
        for k in range(injections):
            one, two, life, close = _drop_in_wave(drop, omega * unit, size, 2.0 * pi * k / injections, speed)
            first.append(2.0 * weight * one / (injections * size))
            second.append(2.0 * weight * two / (injections * size))
            lives.append(life * unit)
            reached = max(reached, close)
    return SprayOscillation(complex(fsum(v.real for v in first), fsum(v.imag for v in first)), complex(fsum(v.real for v in second), fsum(v.imag for v in second)), (min(lives), max(lives)), reached)


def _drop_in_wave(drop: _Drop, omega: float, size: float, phase: float, speed: Callable[[float], float] | None) -> tuple[complex, complex, float, float]:
    """First and second harmonic of the evaporation of one drop, its life over ``tau`` and the closest approach to flashing."""
    k, whole = 1.0 / (drop.storage * drop.b), log1p(-drop.x)
    reached = 0.0

    def rates(r: float, t: float, time: float) -> tuple[float, float, float, float, float, float, float]:
        nonlocal reached
        angle = omega * time + phase
        c, sn = cos(angle), sin(angle)
        pressure = 1.0 + size * c
        close = drop.x * exp(drop.b * (1.0 - 1.0 / t)) / pressure
        if close >= 1.0:
            raise DomainError("The pressure falls to the vapor pressure of a drop within the cycle.", code="drop_flashes", field="amplitude")
        reached = max(reached, close)
        g, root = log1p(-close) / whole, sqrt(pressure if speed is None else pressure * real(speed(angle), "speed"))
        lost = r * r * root * g
        return (-0.5 * r * root * g, k * root * (drop.heat(g) * (pressure ** drop.gas if drop.gas else 1.0) - g), r,
                lost * c, -lost * sn, lost * (c * c - sn * sn), -2.0 * lost * sn * c)

    longest = min(0.1, 0.25 / (k * drop.b * (1.0 + log1p(drop.blowing)) * drop.x / ((1.0 - drop.x) * -whole)))
    state = [1.0, drop.start, 0.0, 0.0, 0.0, 0.0, 0.0]
    for _ in range(1_000_000):
        r, t = state[0], state[1]
        if r <= _END:
            break
        a = rates(r, t, state[2])
        warming = abs(a[1]) * drop.b / (t * t)
        h = min(longest, 0.25 / (omega * r), 0.1 / warming if warming > 0.0 else longest)
        b = rates(r + 0.5 * h * a[0], t + 0.5 * h * a[1], state[2] + 0.5 * h * a[2])
        c = rates(r + 0.5 * h * b[0], t + 0.5 * h * b[1], state[2] + 0.5 * h * b[2])
        d = rates(r + h * c[0], t + h * c[1], state[2] + h * c[2])
        state = [value + h * (p + 2.0 * q + 2.0 * u + v) / 6.0 for value, p, q, u, v in zip(state, a, b, c, d, strict=True)]
    else:
        raise DomainError("The drop does not evaporate within a million steps.", code="drop_does_not_evaporate", field="injection_temperature_ratio")
    # The rest of the mass leaves at once on the scale of the oscillation.
    angle, rest = omega * state[2] + phase, state[0] ** 2
    return (complex(state[3] + rest * cos(angle), state[4] - rest * sin(angle)), complex(state[5] + rest * cos(2.0 * angle), state[6] - rest * sin(2.0 * angle)), state[2] + 2.0 * state[0], reached)
