"""Pogo: longitudinal oscillation of a vehicle, its feed lines, pumps and thrust.

The structure shakes the liquid in tanks and lines, the pumps pass the pressure on to the engine, and the thrust answers
the structure. If the answer is in phase with the velocity of the structure and exceeds its damping, the oscillation grows.
The model is that of [1]_, solved without its last simplifications: both propellants act on each other through the chamber
pressure, and frequencies and growth rates are complex roots instead of a first-order estimate.

Equations
---------
Laplace transforms of small perturbations, ``s = alpha + i omega``. ``v_n`` is the velocity of the gimbal point in mode
``n``, ``phi`` the mode shapes with the gimbal point equal to one. For every feed system with a line of area ``S`` and
length ``l`` below a tank with the liquid level ``h``:

* line, a lossless tube between tank and pump: ``p_t = p_s cosh(z) + (rho a/S) sinh(z) Q_b``,
  ``Q_t = Q_b cosh(z) + p_s sinh(z) S/(rho a)``, ``z = s l/a``;
* tank: ``p_t = s rho h sum(phi_q v)``, the liquid moving as one mass ([1]_, Eq. (9));
* pump inlet: ``Q_p = (1 - s M_b)(Q_b + S sum(phi_p v) - Q_a) - s C_b p_s`` with the cavitation compliance ``C_b``
  ([1]_, Eqs. (12)-(14)) and the mass flow gain factor ``M_b`` ([2]_, Eqs. (2)-(3));
* accumulator branches: ``Q_a = p_s s C / (1 + s R C + s^2 L C)``;
* pump, discharge line and injector: ``(m + 1) p_s = [R + s L] Q_p + p_c`` ([1]_, Eqs. (24)-(27));
* chamber: ``p_c (1 + s tau) = sum(H Q_p)`` ([1]_, Eq. (28)).

Each mode of the structure obeys ``M (s^2 + 2 zeta w s + w^2) v / s = S_E p_c - sum(S phi_p p_s - s rho h phi_q Q_t)``.
The last term is the change of the tank pressure by the liquid that flows out ([1]_, Eqs. (8) and (19)); the modal mass must
be that of closed tanks.

All roots in a window are found with :mod:`.contour_roots`, so the list of modes is complete. The equations are multiplied
such that their determinant has no poles.

References
----------
.. [1] NASA-TN-D-5394. W. Lewis, "Simplified Analytical Model for Use in Design of Pump-Inlet Accumulators for the
       Prevention of Liquid-Rocket Longitudinal Oscillation (Pogo)", NASA TN D-5394, 1969, pp. 3-34.
       https://ntrs.nasa.gov/citations/19690023941
.. [2] BRENNEN-2013-PUMPS. C. E. Brennen, "A Review of the Dynamics of Cavitating Pumps", J. Fluids Engineering 135,
       061301, 2013, Eqs. (1)-(3). https://authors.library.caltech.edu/records/pay03-6qt22
"""

from __future__ import annotations

import cmath
from collections.abc import Sequence
from dataclasses import dataclass, replace
from math import atan2, cos, degrees, isfinite, pi, sin, sqrt

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.numerics import complex_sum
from rocket_propulsion.core.validation import numeric_range_guard, real, text

from ._checks import nonnegative, positive
from .chamber_modes import _determinant, _null_vector
from .contour_roots import Rectangle, zeros_in_rectangle

__all__ = ["Accumulator", "FeedFeedback", "FeedSystem", "PogoMode", "PogoSystem", "StructuralMode", "circle_of_feedback",
           "critical_damping", "duct_area_for_flow", "feed_feedback", "gas_accumulator", "neutral_damping_factor",
           "pogo_modes", "pogo_notes", "structural_area", "thrust_response"]

#: Most half waves that a feed line may hold at the highest frequency of a search. Real lines hold a few. Above forty the exponentials of a line
#: lose the digits that the search needs.
MOST_HALF_WAVES = 30


@dataclass(frozen=True, slots=True)
class StructuralMode:
    """One longitudinal mode of the vehicle with closed feed lines.

    Attributes
    ----------
    angular_frequency_rad_s : float
        Natural frequency.
    modal_mass_kg : float
        Generalized mass for a gimbal point amplitude of one.
    damping_ratio : float
        Share of the critical damping.
    pump_shapes, liquid_shapes : tuple of float
        For every feed system: amplitude of the pump, and of the center of mass of the liquid in the tank, over that of the
        gimbal point.
    """

    angular_frequency_rad_s: float
    modal_mass_kg: float
    damping_ratio: float
    pump_shapes: tuple[float, ...]
    liquid_shapes: tuple[float, ...]

    def __post_init__(self) -> None:
        for name in ("angular_frequency_rad_s", "modal_mass_kg"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        object.__setattr__(self, "damping_ratio", nonnegative(self.damping_ratio, "damping_ratio"))
        for name in ("pump_shapes", "liquid_shapes"):
            object.__setattr__(self, name, tuple(real(value, name) for value in getattr(self, name)))
        if len(self.pump_shapes) != len(self.liquid_shapes) or not all(
                map(isfinite, (*self.pump_shapes, *self.liquid_shapes))):
            raise DomainError("A mode needs one finite shape of pump and liquid for every feed system.", field="pump_shapes")


@dataclass(frozen=True, slots=True)
class Accumulator:
    """A compliant branch at the pump inlet: gas volume, bellows or both behind a duct.

    Attributes
    ----------
    compliance_m3_pa : float
        Volume taken in per pressure: ``V/(gamma p)`` for a gas, ``S^2/k`` for a bellows of area ``S`` and stiffness ``k``.
    inertance_kg_m4 : float, default 0
        ``rho l/S`` of the liquid in the duct, ``M/S^2`` of moving parts.
    resistance_pa_s_m3 : float, default 0
        Linear resistance of the duct.
    """

    compliance_m3_pa: float
    inertance_kg_m4: float = 0.0
    resistance_pa_s_m3: float = 0.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "compliance_m3_pa", positive(self.compliance_m3_pa, "compliance_m3_pa"))
        for name in ("inertance_kg_m4", "resistance_pa_s_m3"):
            object.__setattr__(self, name, nonnegative(getattr(self, name), name))

    def denominator(self, s: complex) -> complex:
        """``1 + s R C + s^2 L C``; the admittance is ``s C`` over it."""
        return 1.0 + s * self.compliance_m3_pa * (self.resistance_pa_s_m3 + s * self.inertance_kg_m4)


def gas_accumulator(volume_m3: float, pressure_pa: float, *, heat_capacity_ratio: float = 1.4, duct_area_m2: float | None = None,
                    duct_length_m: float = 0.0, liquid_density_kg_m3: float = 0.0, resistance_pa_s_m3: float = 0.0) -> Accumulator:
    """Accumulator of an adiabatic gas volume behind a duct filled with liquid [1]_ (appendix B).

    Parameters
    ----------
    volume_m3, pressure_pa : float
        Volume and pressure of the gas.
    heat_capacity_ratio : float, default 1.4
        1 for a gas that keeps its temperature.
    duct_area_m2, duct_length_m, liquid_density_kg_m3 : float, optional
        Duct between line and gas; its length includes the end correction. No duct without an area.
    resistance_pa_s_m3 : float, default 0
        Linear resistance.

    References
    ----------
    .. [1] NASA-TN-D-5394. Lewis, NASA TN D-5394, 1969, pp. 23-27. https://ntrs.nasa.gov/citations/19690023941
    """
    ratio = positive(heat_capacity_ratio, "heat_capacity_ratio")
    if ratio < 1.0:
        raise DomainError("The heat capacity ratio must be at least one.", field="heat_capacity_ratio")
    compliance = positive(volume_m3, "volume_m3") / (ratio * positive(pressure_pa, "pressure_pa"))
    inertance = 0.0
    if duct_area_m2 is not None:
        inertance = (nonnegative(liquid_density_kg_m3, "liquid_density_kg_m3") * nonnegative(duct_length_m, "duct_length_m")
                     / positive(duct_area_m2, "duct_area_m2"))
    return Accumulator(compliance, inertance, resistance_pa_s_m3)


@dataclass(frozen=True, slots=True)
class FeedSystem:
    """Tank, suction line, pump and discharge line of one propellant.

    Attributes
    ----------
    name : str
        For the messages.
    density_kg_m3, line_area_m2, line_length_m : float
        Liquid and suction line.
    sound_speed_m_s : float or None
        Of the liquid in the line with its elastic wall; None for a short line that moves as one mass.
    liquid_level_m : float
        Height of the liquid above the line.
    pump_gain : float
        ``m + 1``: change of discharge pressure per change of suction pressure at constant flow.
    resistance_pa_s_m3, inertance_kg_m4 : float
        Pump, discharge line and injector together: ``R_p + R_d`` and ``L_p + L_d``.
    cavitation_compliance_m3_pa : float
        Decrease of the bubble volume at the pump inlet per increase of the suction pressure.
    chamber_resistance_pa_s_m3 : float
        Change of the steady chamber pressure per volume flow of this propellant alone.
    mass_flow_gain_s : float, default 0
        Decrease of the bubble volume per increase of the volume flow.
    accumulators : tuple of Accumulator, default ()
        Branches at the pump inlet.
    """

    name: str
    density_kg_m3: float
    line_area_m2: float
    line_length_m: float
    sound_speed_m_s: float | None
    liquid_level_m: float
    pump_gain: float
    resistance_pa_s_m3: float
    inertance_kg_m4: float
    cavitation_compliance_m3_pa: float
    chamber_resistance_pa_s_m3: float
    mass_flow_gain_s: float = 0.0
    accumulators: tuple[Accumulator, ...] = ()

    def __post_init__(self) -> None:
        text(self.name, "name")
        for name in ("density_kg_m3", "line_area_m2", "line_length_m", "pump_gain"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        for name in ("liquid_level_m", "resistance_pa_s_m3", "inertance_kg_m4", "cavitation_compliance_m3_pa",
                     "chamber_resistance_pa_s_m3"):
            object.__setattr__(self, name, nonnegative(getattr(self, name), name))
        if self.sound_speed_m_s is not None:
            object.__setattr__(self, "sound_speed_m_s", positive(self.sound_speed_m_s, "sound_speed_m_s"))
        object.__setattr__(self, "mass_flow_gain_s", real(self.mass_flow_gain_s, "mass_flow_gain_s"))
        object.__setattr__(self, "accumulators", tuple(self.accumulators))
        if not all(isinstance(item, Accumulator) for item in self.accumulators):
            raise InputError("accumulators must hold Accumulator objects.", field="accumulators")

    def line(self, s: complex) -> tuple[complex, complex]:
        """``cosh(z)`` and ``sinh(z)/z`` with ``z = s l/a``; one for an incompressible liquid."""
        if self.sound_speed_m_s is None:
            return 1.0 + 0.0j, 1.0 + 0.0j
        z = s * self.line_length_m / self.sound_speed_m_s
        if abs(z) < 1.0e-3:
            return 1.0 + 0.5 * z * z, 1.0 + z * z / 6.0
        return cmath.cosh(z), cmath.sinh(z) / z

    def discharge(self, s: complex) -> complex:
        return self.resistance_pa_s_m3 + s * self.inertance_kg_m4


@dataclass(frozen=True, slots=True)
class PogoSystem:
    """Structure, feed systems and engine.

    Attributes
    ----------
    modes : tuple of StructuralMode
    feeds : tuple of FeedSystem
        In the order of the shapes of the modes.
    thrust_per_pressure_m2 : float
        Change of thrust per change of chamber pressure, close to thrust over chamber pressure.
    chamber_time_constant_s : float
        First-order lag of the chamber, with the mean combustion delay added.
    """

    modes: tuple[StructuralMode, ...]
    feeds: tuple[FeedSystem, ...]
    thrust_per_pressure_m2: float
    chamber_time_constant_s: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "modes", tuple(self.modes))
        object.__setattr__(self, "feeds", tuple(self.feeds))
        for name in ("thrust_per_pressure_m2", "chamber_time_constant_s"):
            object.__setattr__(self, name, nonnegative(getattr(self, name), name))
        if not self.modes or not self.feeds:
            raise InputError("The system needs at least one mode and one feed system.", field="modes")
        if any(len(mode.pump_shapes) != len(self.feeds) for mode in self.modes):
            raise InputError("Every mode needs the shapes at every feed system.", field="pump_shapes")

    def with_feed(self, index: int, **changes: object) -> PogoSystem:
        """The same system with other values of one feed system."""
        feeds = list(self.feeds)
        feeds[index] = replace(feeds[index], **changes)  # type: ignore[arg-type]
        return replace(self, feeds=tuple(feeds))


@dataclass(frozen=True, slots=True)
class PogoMode:
    """One root of the coupled system.

    Attributes
    ----------
    root_1_s : complex
        ``alpha + i omega``.
    frequency_hz, growth_rate_1_s : float
        ``omega / (2 pi)`` and ``alpha``; the oscillation grows if ``alpha`` is positive.
    damping_ratio : float
        ``-alpha / |root|``.
    structural_share : float
        Kinetic and elastic energy of the structure over that sum and the energy stored in the feed systems, between 0 and 1.
        It tells modes of the vehicle from modes of the lines.
    """

    root_1_s: complex
    frequency_hz: float
    growth_rate_1_s: float
    damping_ratio: float
    structural_share: float


# Equations -------------------------------------------------------------------------------------------------------------


def _matrix(system: PogoSystem, s: complex) -> list[list[complex]]:
    """Coefficients of ``v_n``, then ``p_s, Q_b, Q_p`` of every feed system, then ``p_c``; every entry is entire."""
    count = len(system.modes)
    size = count + 3 * len(system.feeds) + 1
    last = size - 1
    rows = [[0.0 + 0.0j] * size for _ in range(size)]
    for n, mode in enumerate(system.modes):
        natural = mode.angular_frequency_rad_s
        rows[n][n] = mode.modal_mass_kg * (s * s + 2.0 * mode.damping_ratio * natural * s + natural * natural)
        rows[n][last] = -s * system.thrust_per_pressure_m2
    chamber = rows[last]
    chamber[last] = 1.0 + s * system.chamber_time_constant_s
    for j, feed in enumerate(system.feeds):
        pressure, below, through = (count + 3 * j + k for k in range(3))
        cosh, sinhc = feed.line(s)
        rho, area, length = feed.density_kg_m3, feed.line_area_m2, feed.line_length_m
        head = s * rho * feed.liquid_level_m
        # Flow out of the tank per suction pressure: s S l/(rho a^2) sinh(z)/z.
        storage = 0.0 if feed.sound_speed_m_s is None else s * area * length / (rho * feed.sound_speed_m_s**2) * sinhc
        for n, mode in enumerate(system.modes):
            pump, liquid = mode.pump_shapes[j], mode.liquid_shapes[j]
            rows[n][pressure] = s * (area * pump - head * liquid * storage)
            rows[n][below] = -s * head * liquid * cosh
        tank, inlet, engine = rows[pressure], rows[below], rows[through]
        tank[pressure], tank[below] = cosh, s * rho * length / area * sinhc
        parts = [item.denominator(s) for item in feed.accumulators]
        whole = 1.0 + 0.0j
        for part in parts:
            whole *= part
        taken = 0.0 + 0.0j
        for k, item in enumerate(feed.accumulators):
            others = 1.0 + 0.0j
            for i, part in enumerate(parts):
                if i != k:
                    others *= part
            taken += s * item.compliance_m3_pa * others
        passing = 1.0 - s * feed.mass_flow_gain_s
        inlet[through], inlet[below] = whole, -passing * whole
        inlet[pressure] = passing * taken + s * feed.cavitation_compliance_m3_pa * whole
        for n, mode in enumerate(system.modes):
            tank[n] = -head * mode.liquid_shapes[j]
            inlet[n] = -passing * whole * area * mode.pump_shapes[j]
        engine[pressure], engine[through], engine[last] = feed.pump_gain + 0.0j, -feed.discharge(s), -1.0 + 0.0j
        chamber[through] = -feed.chamber_resistance_pa_s_m3 + 0.0j
    return rows


def _scales(system: PogoSystem) -> tuple[list[float], list[float]]:
    """Positive factors of rows and columns that bring the entries near one at the frequency of the first mode."""
    s = 1.0j * system.modes[0].angular_frequency_rad_s * 1.05
    rows = [[abs(value) for value in row] for row in _matrix(system, s)]
    size = len(rows)
    left, right = [1.0] * size, [1.0] * size
    for _ in range(6):
        for i in range(size):
            largest = max(rows[i][k] * right[k] for k in range(size))
            left[i] = 1.0 / largest if largest > 0.0 else 1.0
        for k in range(size):
            largest = max(rows[i][k] * left[i] for i in range(size))
            right[k] = 1.0 / largest if largest > 0.0 else 1.0
    return left, right


def _structural_share(system: PogoSystem, s: complex) -> float:
    """Energy of the structure over that of the whole oscillation, both averaged over a period."""
    left, right = _scales(system)
    count = len(system.modes)
    vector = _null_vector([[value * left[i] * right[k] for k, value in enumerate(row)]
                           for i, row in enumerate(_matrix(system, s))])
    amplitudes = [value * right[k] for k, value in enumerate(vector)]
    structure = 0.0
    for mode, velocity in zip(system.modes, amplitudes[:count], strict=True):
        structure += 0.5 * mode.modal_mass_kg * abs(velocity) ** 2 * (1.0 + mode.angular_frequency_rad_s**2 / abs(s) ** 2)
    feeds = 0.0
    for j, feed in enumerate(system.feeds):
        pressure, below, through = (amplitudes[count + 3 * j + k] for k in range(3))
        inertance = feed.density_kg_m3 * feed.line_length_m / feed.line_area_m2
        feeds += 0.5 * (inertance * abs(below) ** 2 + feed.inertance_kg_m4 * abs(through) ** 2
                        + feed.cavitation_compliance_m3_pa * abs(pressure) ** 2)
        if feed.sound_speed_m_s is not None:
            volume = feed.line_area_m2 * feed.line_length_m
            feeds += 0.5 * volume / (feed.density_kg_m3 * feed.sound_speed_m_s**2) * abs(pressure) ** 2
        for item in feed.accumulators:
            bottom = item.denominator(s)
            if bottom != 0.0:
                stored = pressure / bottom
                feeds += 0.5 * item.compliance_m3_pa * abs(stored) ** 2 * (1.0 + abs(s) ** 2 * item.compliance_m3_pa * item.inertance_kg_m4)
    whole = structure + feeds
    return structure / whole if whole > 0.0 else 0.0


# Results ---------------------------------------------------------------------------------------------------------------


@numeric_range_guard("system")
def pogo_modes(system: PogoSystem, *, lowest_hz: float | None = None, highest_hz: float | None = None,
               largest_growth_1_s: float | None = None, largest_decay_1_s: float | None = None,
               maximum_evaluations: int = 40000) -> tuple[PogoMode, ...]:
    """All modes of the coupled system in a window of frequency and growth rate.

    Parameters
    ----------
    system : PogoSystem
    lowest_hz, highest_hz : float, optional
        Window of the frequency, by default from half the lowest to twice the highest frequency of the structure.
    largest_growth_1_s, largest_decay_1_s : float, optional
        Window of the growth rate, both positive; by default a quarter of the highest angular frequency.
    maximum_evaluations : int, default 40000
        Budget of the root finder.

    Returns
    -------
    tuple of PogoMode
        In the order of their frequencies. Decaying modes outside the window are not listed.

    Raises
    ------
    DomainError
        ``many_line_waves`` for a line with more than 30 half waves at the highest frequency.
    ConvergenceError
        If the root finder cannot confirm that the list is complete.
    """
    naturals = [mode.angular_frequency_rad_s for mode in system.modes]
    low = 0.5 * min(naturals) if lowest_hz is None else 2.0 * pi * positive(lowest_hz, "lowest_hz")
    high = 2.0 * max(naturals) if highest_hz is None else 2.0 * pi * positive(highest_hz, "highest_hz")
    if low >= high:
        raise DomainError("The lowest frequency must be below the highest one.", field="lowest_hz")
    for feed in system.feeds:
        waves = 0.0 if feed.sound_speed_m_s is None else high / pi * feed.line_length_m / feed.sound_speed_m_s
        if waves > MOST_HALF_WAVES:
            raise DomainError(f"The line of {feed.name} holds {waves:.3g} half waves at {high / (2.0 * pi):.3g} Hz; the search allows {MOST_HALF_WAVES}.",
                              field=f"{feed.name}_line_length_m", code="many_line_waves")
    growth = 0.25 * high if largest_growth_1_s is None else positive(largest_growth_1_s, "largest_growth_1_s")
    decay = 0.25 * high if largest_decay_1_s is None else positive(largest_decay_1_s, "largest_decay_1_s")
    left, right = _scales(system)

    def characteristic(s: complex) -> complex:
        return _determinant([[value * left[i] * right[k] for k, value in enumerate(row)]
                             for i, row in enumerate(_matrix(system, s))])

    found = zeros_in_rectangle(characteristic, Rectangle(-decay, growth, low, high), maximum_evaluations=maximum_evaluations)
    return tuple(PogoMode(zero.value, zero.value.imag / (2.0 * pi), zero.value.real, -zero.value.real / abs(zero.value),
                          _structural_share(system, zero.value)) for zero in found for _ in range(zero.multiplicity))


@numeric_range_guard("system")
def thrust_response(system: PogoSystem, s: complex, mode: int = 0) -> complex:
    """Force of feed systems and engine on a mode over the velocity of the gimbal point in this mode, N s/m.

    Its real part at ``s = i omega`` adds energy to the oscillation if it is positive. The other modes are held.
    """
    point = complex(s)
    if point == 0.0:
        raise DomainError("The response is wanted at a frequency other than zero.", field="s")
    rows, count = _matrix(system, point), len(system.modes)
    if not 0 <= mode < count:
        raise DomainError("There is no such mode.", field="mode")
    inner = [row[count:] + [-row[mode]] for row in rows[count:]]
    size = len(inner)
    for k in range(size):
        best = max(range(k, size), key=lambda i: abs(inner[i][k]))
        if inner[best][k] == 0.0:
            raise DomainError("The feed system resonates undamped at this frequency.", field="s", code="undamped_resonance")
        inner[k], inner[best] = inner[best], inner[k]
        for i in range(size):
            if i != k:
                factor = inner[i][k] / inner[k][k]
                inner[i] = [a - factor * b for a, b in zip(inner[i], inner[k], strict=True)]
    values = [inner[k][-1] / inner[k][k] for k in range(size)]
    answer = -complex_sum(a * b for a, b in zip(rows[mode][count:], values, strict=True)) / point
    if not cmath.isfinite(answer):
        raise DomainError("The response lies outside the floating-point range.", field="system", code="numeric_range")
    return answer


@numeric_range_guard("system")
def critical_damping(system: PogoSystem, mode: int = 0) -> float:
    """Damping ratio of the structure at which a mode neither grows nor decays, to first order [1]_ (Eq. (5)).

    ``Re(T/v) / (2 omega M)`` at the natural frequency of the mode, with the exact coupling of all feed systems. A negative
    value says that the feed systems damp the mode.

    References
    ----------
    .. [1] NASA-TN-D-5394. Lewis, NASA TN D-5394, 1969, pp. 5-6. https://ntrs.nasa.gov/citations/19690023941
    """
    chosen = system.modes[mode]
    natural = chosen.angular_frequency_rad_s
    return thrust_response(system, 1.0j * natural, mode).real / (2.0 * natural * chosen.modal_mass_kg)


@numeric_range_guard("system")
def neutral_damping_factor(system: PogoSystem, *, largest: float = 100.0, relative_tolerance: float = 1e-6,
                           **window: float) -> float | None:
    """Factor on all damping ratios of the structure at which the first oscillation neither grows nor decays.

    ``-20 log10`` of the factor is the damping margin in dB. Unlike :func:`critical_damping` it uses the roots of the whole
    system, with every mode, feed system and line in the window.

    Parameters
    ----------
    system : PogoSystem
    largest : float, default 100
        Largest factor that is tried.
    relative_tolerance : float, default 1e-6
        Of the factor.
    **window : float
        Window of :func:`pogo_modes`.

    Returns
    -------
    float or None
        0 if the system is stable without any damping of the structure; None if the largest factor does not make it stable.

    Raises
    ------
    DomainError
        ``no_mode_in_window`` if the coupling moves all modes out of the window, so that nothing is known about them.
    """
    biggest = positive(largest, "largest")
    if not any(mode.damping_ratio > 0.0 for mode in system.modes):
        raise DomainError("A factor needs a damping ratio above zero.", field="damping_ratio")

    def modes_with(factor: float) -> tuple[PogoMode, ...]:
        changed = tuple(replace(mode, damping_ratio=factor * mode.damping_ratio) for mode in system.modes)
        return pogo_modes(replace(system, modes=changed), **window)  # type: ignore[arg-type]

    def growth(factor: float) -> float:
        return max((mode.growth_rate_1_s for mode in modes_with(factor)), default=float("-inf"))  # those that decay too fast are not listed

    bare = modes_with(0.0)
    if not bare:
        raise DomainError("Feed systems and engine move every mode out of the window, so its damping is not known.", field="system", code="no_mode_in_window")
    if max(mode.growth_rate_1_s for mode in bare) <= 0.0:
        return 0.0
    if growth(biggest) > 0.0:
        return None
    low, high = 0.0, biggest
    trial = 1.0 if biggest > 1.0 else 0.5 * biggest
    while high - low > relative_tolerance * high:
        if growth(trial) > 0.0:
            low = trial
        else:
            high = trial
        # Halving in the logarithm as long as the bounds are far apart.
        trial = 0.1 * high if low == 0.0 else sqrt(low * high) if high > 2.0 * low else 0.5 * (low + high)
        if high < 1e-9:
            break
    return 0.5 * (low + high)


@dataclass(frozen=True, slots=True)
class FeedFeedback:
    """Feedback of one feed system in the terms of [1]_ (Table II), without the other one.

    Attributes
    ----------
    structural_area_m2 : float
        ``A``: flow at the pump inlet per velocity of the gimbal point.
    effective_resistance_pa_s_m3, effective_reactance_pa_s_m3 : float
        ``R'`` and ``X'``, the pump inlet seen from the line.
    scale : float
        ``K``.
    amplitude, phase_deg : float
        ``Omega`` and ``theta`` at resonance of the inlet.
    susceptance_m3_pa_s, conductance_m3_pa_s : float
        ``B_a + B_u`` and ``G_a`` of line, cavitation and accumulators.
    detuning_deg : float
        ``psi``; zero where the inlet resonates with the structure.
    reduction : float
        ``lambda``, 1 without a loss in the accumulator.
    feedback : float
        ``xi``: critical damping ratio that this feed system asks for.
    largest_feedback, smallest_feedback : float
        ``xi`` for the worst and the best detuning.
    """

    structural_area_m2: float
    effective_resistance_pa_s_m3: float
    effective_reactance_pa_s_m3: float
    scale: float
    amplitude: float
    phase_deg: float
    susceptance_m3_pa_s: float
    conductance_m3_pa_s: float
    detuning_deg: float
    reduction: float
    feedback: float
    largest_feedback: float
    smallest_feedback: float


@numeric_range_guard("system")
def feed_feedback(system: PogoSystem, feed: int, mode: int = 0, *, structural_area_m2: float | None = None) -> FeedFeedback:
    """Design numbers of one feed system at the natural frequency of a mode [1]_ (Eqs. (16)-(42)).

    They show why a system is unstable and how an accumulator must be chosen. The other feed system and ``(omega tau)^2`` are
    neglected, as in the source; :func:`critical_damping` neglects neither.

    Parameters
    ----------
    system : PogoSystem
        The mass flow gain factor is not part of this theory and must be zero.
    feed, mode : int
        Which feed system and mode.
    structural_area_m2 : float, optional
        ``A`` for a line that does not lie along the axis. By default Eq. (16).

    References
    ----------
    .. [1] NASA-TN-D-5394. Lewis, NASA TN D-5394, 1969, pp. 9-20. https://ntrs.nasa.gov/citations/19690023941
    """
    part, chosen = system.feeds[feed], system.modes[mode]
    if part.mass_flow_gain_s:
        raise DomainError("These design numbers do not know a mass flow gain factor.", field="mass_flow_gain_s")
    omega, gain, thrust = chosen.angular_frequency_rad_s, part.pump_gain, system.thrust_per_pressure_m2
    s = 1.0j * omega
    cosh, sinhc = part.line(s)
    area = structural_area_m2 if structural_area_m2 is not None else part.line_area_m2 * (
        chosen.pump_shapes[feed] + chosen.liquid_shapes[feed] * part.liquid_level_m / part.line_length_m / sinhc.real)
    own = part.chamber_resistance_pa_s_m3
    resistance = (part.resistance_pa_s_m3 + own) / gain
    reactance = omega * (part.inertance_kg_m4 - own * system.chamber_time_constant_s) / gain
    square = resistance**2 + reactance**2
    if not (resistance > 0.0 and thrust > 0.0 and own > 0.0 and area != 0.0):
        raise DomainError("The feedback needs a positive resistance, chamber resistance and thrust.", field="resistance_pa_s_m3")
    admittance = part.line_area_m2 / (s * part.density_kg_m3 * part.line_length_m) * cosh / sinhc
    admittance += s * part.cavitation_compliance_m3_pa
    for item in part.accumulators:
        admittance += s * item.compliance_m3_pa / item.denominator(s)
    driving = (1.0 - 1.0j * reactance / resistance) / (1.0 + s * system.chamber_time_constant_s)
    turned = driving - area * square / (thrust * own * resistance)
    scale = thrust * area * own / (2.0 * omega * chosen.modal_mass_kg)
    amplitude, phase = abs(turned), atan2(turned.imag, turned.real)
    loss = resistance + admittance.real * square
    detuning = atan2(reactance - admittance.imag * square, loss)
    reduction = resistance / loss
    return FeedFeedback(
        area, resistance, reactance, scale, amplitude, degrees(phase), admittance.imag, admittance.real, degrees(detuning),
        reduction, scale * reduction * amplitude * cos(phase + detuning) * cos(detuning),
        0.5 * scale * amplitude * (cos(phase) + 1.0), 0.5 * scale * amplitude * (cos(phase) - 1.0))


@numeric_range_guard("system")
def pogo_notes(system: PogoSystem, modes: Sequence[PogoMode]) -> tuple[WarningMessage, ...]:
    """What a reader of the result should know."""
    notes = [WarningMessage("linear_model", "Small oscillations of a linear system: the amplitude that a growing mode reaches "
                            "is not computed.", severity="info", field="modes")]
    growing = [mode for mode in modes if mode.growth_rate_1_s > 0.0]
    if growing:
        worst = max(growing, key=lambda item: item.growth_rate_1_s)
        notes.append(WarningMessage("pogo_unstable", f"The mode at {worst.frequency_hz:.3g} Hz grows with "
                                    f"{worst.growth_rate_1_s:.3g} 1/s.", severity="warning", field="modes"))
    highest = max((abs(mode.root_1_s) for mode in modes), default=0.0)
    for feed in system.feeds:
        if feed.sound_speed_m_s is None and highest > 0.0:
            needed = highest * feed.line_length_m / (0.1 * pi)
            notes.append(WarningMessage(
                "line_as_one_mass", f"The suction line of {feed.name} moves as one mass. This holds as long as the sound speed "
                f"in it, lowered by its elastic wall and by bubbles, exceeds {needed:.0f} m/s (omega l/a below 0.1 pi).",
                severity="info", field="sound_speed_m_s"))
    return tuple(notes)


def circle_of_feedback(result: FeedFeedback, points: int = 73) -> list[tuple[float, float]]:
    """Real and imaginary part of the feedback over the detuning: the circle in Fig. 4 of [1]_.

    References
    ----------
    .. [1] NASA-TN-D-5394. Lewis, NASA TN D-5394, 1969. https://ntrs.nasa.gov/citations/19690023941
    """
    if not isinstance(points, int) or points < 3:
        raise DomainError("The circle needs three points.", field="points")
    phase, radius = result.phase_deg * pi / 180.0, result.scale * result.reduction * result.amplitude
    found = []
    for k in range(points):
        psi = pi * (k / (points - 1) - 0.5)
        found.append((radius * cos(phase + psi) * cos(psi), radius * sin(phase + psi) * cos(psi)))
    return found


@numeric_range_guard("system")
def structural_area(system: PogoSystem, feed: int, mode: int = 0) -> float:
    """``A`` of Eq. (16) for a line along the axis, m2."""
    part, chosen = system.feeds[feed], system.modes[mode]
    _, sinhc = part.line(1.0j * chosen.angular_frequency_rad_s)
    return part.line_area_m2 * (chosen.pump_shapes[feed]
                                + chosen.liquid_shapes[feed] * part.liquid_level_m / part.line_length_m / sinhc.real)


def duct_area_for_flow(*, loss_coefficient: float, density_kg_m3: float, structural_area_m2: float,
                       gimbal_acceleration_m_s2: float, effective_impedance_pa_s_m3: float,
                       angular_frequency_rad_s: float) -> float:
    """Smallest area of the duct of an accumulator whose jet loss stays below a quarter of ``|Z'|`` [1]_ (Eqs. (B5), (B6)).

    ``R_nl = 4 sigma rho Q / (3 pi S^2)`` with ``Q = A x''/omega``. The report rounds ``16/(3 pi)`` to 1.7.

    References
    ----------
    .. [1] NASA-TN-D-5394. Lewis, NASA TN D-5394, 1969, p. 27. https://ntrs.nasa.gov/citations/19690023941
    """
    values = [positive(value, name) for value, name in (
        (loss_coefficient, "loss_coefficient"), (density_kg_m3, "density_kg_m3"), (structural_area_m2, "structural_area_m2"),
        (gimbal_acceleration_m_s2, "gimbal_acceleration_m_s2"), (effective_impedance_pa_s_m3, "effective_impedance_pa_s_m3"),
        (angular_frequency_rad_s, "angular_frequency_rad_s"))]
    sigma, rho, area, acceleration, impedance, omega = values
    return sqrt(16.0 / (3.0 * pi) * sigma * rho * area * acceleration / (impedance * omega))
