"""Frequencies and growth rates of the acoustic modes of a rocket combustion chamber.

SP-194's closed-form mode frequencies [1]_ hold for a rigid closed cylinder.
A firing chamber has a mean flow, a nozzle that lets energy out, combustion
that feeds energy in, gas that must be accelerated as it is generated, and
often absorbers in its wall. This module puts them in one linear eigenvalue
problem and returns the complex frequencies ``s = alpha + i omega``: a mode
grows when ``alpha > 0``.

Model (derivation in ``docs/ACOUSTIC_STABILITY.md``). The chamber is a
circular cylinder. Its mean velocity rises in steps at the *combustion planes*,
where stated fractions of the propellant become gas, and reaches the
nozzle-entrance value. The gas is uniform, or each stretch between two planes
has its own density, sound speed and velocity (``layers``). Layered gas stands
for the cold propellant beside the burned gas near the injector; it lowers the
frequency of transverse modes and brings them close to the flames.
:mod:`.gas_profile` derives the layers. Between planes the velocity potential
obeys the convected wave equation, so each transverse mode
``J_nu(s_nu,eta r/R) cos(nu theta)`` is a pair of axial waves. The conditions are

* at the injector face: no axial velocity;
* at a combustion plane: conservation of mass with the source
  ``w' = w R(s) p'/p_mean`` and of axial and transverse momentum. ``p'`` is the
  pressure at the plane, or for injection coupling the pressure at the
  injector face, which is what an injector element feels. With
  ``gas_injection="normal"`` the new gas carries no acoustic velocity and must
  be accelerated, which damps every mode; ``"irrotational"`` omits that and
  gives the classical homentropic irrotational theory. Where the gas differs on
  the two sides, the plane also carries the change of density and of mean
  momentum;
* at the nozzle entrance: the potential of
  :class:`~rocket_propulsion.acoustics.nozzle_admittance.SupercriticalNozzle`;
* at an absorber slot: the radial velocity of the absorbers, one over the width
  of the slot, driven by the mean pressure there. The slot couples all radial
  orders of one azimuthal order. The first orders are solved exactly and the
  sum over the remaining ones, the near field of the slot, is added in closed
  form, with the vorticity that it sheds at the injector face.

The dispersion function is analytic, so all modes in a frequency window are
counted before they are located (:mod:`.contour_roots`); a list of modes is
complete or refused. Resonances of injector elements, which are poles of
``R(s)``, are located first and divided out.

Verification (``tests/test_chamber_modes.py``): exact two-wave solution for a
constant nozzle admittance, 1e-10; Crocco's minimum interaction index
``(gamma + 1)/(4 gamma)`` as ``M -> 0``; a spectral solution of the
linearised Euler equations with distributed combustion, driven locally and
from the face, difference proportional to ``M^2``, in uniform gas and with a
density that falls to a quarter along the flame; a finite-volume solution of
the slotted chamber, 2e-4, and 4e-4 in layered gas; no growing mode without a
response; the energy balance of every mode. A separate program for the complete
linearised Euler equations from the injector face to the throat finds the same
modes in 50 random chambers (``verification/euler_modes/REPORT.md``).

Limits: linear oscillations (amplitude enters only through the absorber jet
loss); layers are means over the section, without a radial profile; terms of
order ``M^2`` are not complete; the vorticity shed at the combustion planes and
entropy waves are not followed to the nozzle; no droplet drag, wall friction or
baffles.

References
----------
.. [1] NASA-SP-194-1972. D. T. Harrje and F. H. Reardon (eds.), NASA SP-194,
       1972, Sects. 3.5, 4.2 and 8.3, https://ntrs.nasa.gov/citations/19720026079
.. [2] NASA-CR-121129-BELL-ZINN-1973. W. A. Bell and B. T. Zinn, NASA
       CR-121129, 1973, https://ntrs.nasa.gov/citations/19730009080
.. [3] CANTRELL-HART-1964. R. H. Cantrell and R. W. Hart, J. Acoustical
       Society of America 36(4), 697-706, 1964 (bibliographic citation).
"""

from __future__ import annotations

import cmath
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from itertools import pairwise
from math import atan2, cos, exp, fsum, pi, sin, sqrt, tanh
from typing import Literal, NamedTuple

from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.core.model_registry import model_metadata
from rocket_propulsion.core.numerics import complex_sum, minimize_bounded
from rocket_propulsion.core.validation import numeric_range_guard, real, records
from rocket_propulsion.thermochemistry.combustion_instability import transverse_eigenvalue

from ._checks import counting, nonnegative, positive
from .absorbers import AbsorberRing
from .combustion_response import (
    CombustionResponse,
    TimeLagParameters,
    split_response,
    time_lag_parameters,
)
from .contour_roots import ContourZero, Rectangle, refine_zero, zeros_in_rectangle
from .nozzle_admittance import ConvergentContour, SupercriticalNozzle

__all__ = [
    "CHAMBER_MODES_METADATA",
    "AcousticChamber",
    "ChamberMode",
    "CombustionPlane",
    "GasLayer",
    "GrowthBudget",
    "NeutralCurve",
    "NeutralPoint",
    "chamber_modes",
    "follow_mode",
    "neutral_curve",
]

CHAMBER_MODES_METADATA = model_metadata("acoustics-chamber-modes")

GasInjection = Literal["normal", "irrotational"]

#: Radial orders solved exactly when absorbers couple them; the rest is summed in closed form.
_COUPLED_RADIAL_ORDERS = 3
_NEAR_FIELD_TERMS = 1500
#: Change of the jet resistance within one counting band, over the smallest impedance there.
_BAND_LOSS_CHANGE = 0.3
#: Half-widths of the squares searched for a neutral response, and the evaluations spent on each.
_RESPONSE_WINDOWS = (1.0, 2.1, 4.3, 8.9, 20.0)
_RESPONSE_EVALUATIONS = 20000
#: Beyond this magnitude no flame answers, and the curve is followed without a search.
_RESPONSE_LIMIT = 20.0


@dataclass(frozen=True, slots=True)
class CombustionPlane:
    """Axial station where a fraction of the propellant turns into gas.

    Attributes
    ----------
    position_m : float
        Distance from the injector face, at or above 0.
    fraction : float
        Fraction of the total mass flow generated there, above 0.
    """

    position_m: float
    fraction: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "position_m", nonnegative(self.position_m, "position_m"))
        object.__setattr__(self, "fraction", positive(self.fraction, "fraction"))


@dataclass(frozen=True, slots=True)
class GasLayer:
    """Gas between two combustion planes, relative to the gas at the nozzle entrance.

    Attributes
    ----------
    density_ratio, sound_speed_ratio : float
        Above 0.
    velocity_ratio : float
        Mean axial velocity over that at the nozzle entrance, from 0 to 1.
        Above 0 in the first layer it is the velocity of gas injected through
        the face.
    """

    density_ratio: float
    sound_speed_ratio: float
    velocity_ratio: float

    def __post_init__(self) -> None:
        for name in ("density_ratio", "sound_speed_ratio"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        object.__setattr__(self, "velocity_ratio", nonnegative(self.velocity_ratio, "velocity_ratio"))


@dataclass(frozen=True, slots=True)
class AcousticChamber:
    """Cylindrical chamber with its nozzle, combustion distribution and absorbers.

    Attributes
    ----------
    radius_m, length_m : float
        Chamber radius and distance from the injector face to the nozzle
        entrance (the convergent section is not part of it).
    sound_speed_m_s, density_kg_m3, gamma : float
        Gas at the nozzle entrance, and without ``layers`` everywhere.
        ``gamma`` is the isentropic exponent.
    nozzle : ConvergentContour or None
        Converging section; None closes the chamber with a rigid wall and
        leaves no mean flow.
    combustion : tuple of CombustionPlane
        Gas generation along the chamber, ordered by position; the fractions add
        up to 1. Empty exactly when ``nozzle`` is None.
    absorbers : tuple of AbsorberRing
        At most four slots, ordered by position and not overlapping. No
        combustion plane may lie inside a slot.
    absorber_pressure_amplitude_pa : float
        Wall pressure amplitude used for the jet loss of the absorbers; 0 is
        the small-amplitude limit.
    gas_injection : {"normal", "irrotational"}
        Momentum of the generated gas, see the module description.
    layers : tuple of GasLayer
        Gas upstream of the first combustion plane, between the planes and
        downstream of the last one, so one more than there are planes. The last
        layer is the gas at the nozzle entrance. Empty for uniform gas.
        :mod:`.gas_profile` derives them from a flame length.
    nozzle_flow : SupercriticalNozzle or None
        Steady nozzle flow, built from the fields above.

    References
    ----------
    .. [1] NASA-SP-194-1972. NASA SP-194, 1972, Sect. 3.5.1,
           https://ntrs.nasa.gov/citations/19720026079
    """

    radius_m: float
    length_m: float
    sound_speed_m_s: float
    density_kg_m3: float
    gamma: float
    nozzle: ConvergentContour | None
    combustion: tuple[CombustionPlane, ...]
    absorbers: tuple[AbsorberRing, ...] = ()
    absorber_pressure_amplitude_pa: float = 0.0
    gas_injection: GasInjection = "normal"
    layers: tuple[GasLayer, ...] = ()
    nozzle_flow: SupercriticalNozzle | None = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        for name in ("radius_m", "length_m", "sound_speed_m_s", "density_kg_m3", "gamma"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        if self.gamma <= 1.0:
            raise DomainError("gamma must exceed 1.", field="gamma")
        object.__setattr__(self, "absorber_pressure_amplitude_pa", nonnegative(
            self.absorber_pressure_amplitude_pa, "absorber_pressure_amplitude_pa"))
        if self.gas_injection not in ("normal", "irrotational"):
            raise InputError("gas_injection must be 'normal' or 'irrotational'.", field="gas_injection")
        planes = records(self.combustion, CombustionPlane, "combustion")
        rings = records(self.absorbers, AbsorberRing, "absorbers")
        object.__setattr__(self, "combustion", planes)
        object.__setattr__(self, "absorbers", rings)
        self._check_planes(planes)
        self._check_rings(planes, rings)
        object.__setattr__(self, "layers", records(self.layers, GasLayer, "layers"))
        self._check_layers()
        if self.nozzle is None:
            object.__setattr__(self, "nozzle_flow", None)
            return
        if not isinstance(self.nozzle, ConvergentContour):
            raise DomainError("nozzle must be a ConvergentContour or None.", field="nozzle")
        if abs(self.nozzle.entrance_radius_m / self.radius_m - 1.0) > 1e-6:
            raise DomainError("The nozzle entrance radius differs from the chamber radius.",
                              code="geometry_inconsistent", field="nozzle",
                              details={"entrance_radius_m": self.nozzle.entrance_radius_m})
        object.__setattr__(self, "nozzle_flow", SupercriticalNozzle(
            self.nozzle, self.gamma, self.sound_speed_m_s))

    def _check_planes(self, planes: tuple[CombustionPlane, ...]) -> None:
        if self.nozzle is None:
            if planes:
                raise DomainError("A closed chamber has no mean flow, so it cannot have combustion "
                                  "planes.", field="combustion")
            return
        if not planes:
            raise DomainError("State where the propellant burns.", field="combustion")
        positions = [plane.position_m for plane in planes]
        if any(b <= a for a, b in pairwise(positions)) or positions[-1] >= self.length_m:
            raise DomainError("Combustion planes must be ordered and lie in the chamber.",
                              field="combustion")
        total = fsum(plane.fraction for plane in planes)
        if abs(total - 1.0) > 1e-9:
            raise DomainError("The combustion fractions must add up to 1.", field="combustion",
                              details={"sum": total})

    def _check_rings(self, planes: tuple[CombustionPlane, ...], rings: tuple[AbsorberRing, ...]) -> None:
        if len(rings) > 4:
            raise DomainError("At most four absorber slots are supported.", field="absorbers")
        previous = 0.0
        for ring in rings:
            start = ring.axial_position_m - 0.5 * ring.slot_width_m
            end = ring.axial_position_m + 0.5 * ring.slot_width_m
            if start < previous - 1e-9 * self.length_m or end > self.length_m * (1.0 + 1e-9):
                raise DomainError("Absorber slots must be ordered, separate and inside the chamber.",
                                  field="absorbers")
            previous = end
            ring.open_area_fraction(self.radius_m)
            tolerance = 1e-9 * self.length_m
            if any(start + tolerance < plane.position_m < end - tolerance for plane in planes):
                raise DomainError("A combustion plane lies inside an absorber slot; move it to an edge "
                                  "of the slot.", code="plane_in_slot", field="combustion")

    def _check_layers(self) -> None:
        if not self.layers:
            return
        if len(self.layers) != len(self.combustion) + 1:
            raise DomainError("Layered gas needs one layer more than there are combustion planes.", field="layers",
                              details={"layers": len(self.layers), "planes": len(self.combustion)})
        if self.gas_injection != "normal":
            raise DomainError("Irrotational gas injection is defined for uniform gas only.", field="gas_injection")
        if self.combustion and self.combustion[0].position_m == 0.0:
            raise DomainError("In layered gas the first combustion plane lies downstream of the injector face.",
                              field="combustion")
        last = self.layers[-1]
        if max(abs(value - 1.0) for value in (last.density_ratio, last.sound_speed_ratio, last.velocity_ratio)) > 1e-9:
            raise DomainError("The last layer is the gas at the nozzle entrance, so its ratios are 1.", field="layers")
        if any(b.velocity_ratio < a.velocity_ratio for a, b in pairwise(self.layers)):
            raise DomainError("The mean velocity cannot fall where propellant burns.", field="layers")

    @property
    def mean_mach_number(self) -> float:
        """Mach number at the nozzle entrance; 0 for a closed chamber."""
        return 0.0 if self.nozzle_flow is None else self.nozzle_flow.mach_number

    @property
    def mean_pressure_pa(self) -> float:
        """``rho c^2/gamma``."""
        return self.density_kg_m3 * self.sound_speed_m_s ** 2 / self.gamma

    def rigid_frequency_hz(self, tangential_order: int, radial_index: int, longitudinal_order: int) -> float:
        """Mode frequency of the closed chamber without flow.

        SP-194 Eq. (3.5.1-19) in uniform gas. In layered gas it is the
        eigenvalue of ``(p'/rho)' + (omega^2/(rho c^2) - kappa^2/rho) p = 0`` whose
        pressure has ``longitudinal_order`` nodes along the axis.
        """
        kappa = transverse_eigenvalue(tangential_order, radial_index) / self.radius_m
        nodes = counting(longitudinal_order, "longitudinal_order", 0, 100)
        if self.layers:
            stations = (0.0, *(plane.position_m for plane in self.combustion), self.length_m)
            return self.sound_speed_m_s * _layered_wave_number(tuple(
                (end - start, layer.density_ratio, layer.sound_speed_ratio)
                for start, end, layer in zip(stations, stations[1:], self.layers)), kappa, nodes) / (2.0 * pi)
        axial = nodes * pi / self.length_m
        return self.sound_speed_m_s * sqrt(kappa * kappa + axial * axial) / (2.0 * pi)

    @property
    def lowest_sound_speed_m_s(self) -> float:
        """Smallest sound speed along the chamber."""
        return self.sound_speed_m_s * min((layer.sound_speed_ratio for layer in self.layers), default=1.0)


@lru_cache(maxsize=2048)
def _layered_wave_number(layers: tuple[tuple[float, float, float], ...], kappa: float, nodes: int) -> float:
    """``omega/c`` of a closed layered duct from the phase of its axial solution (Pruefer's angle).

    ``layers`` holds length, density ratio and sound speed ratio. The phase ``n pi + delta`` with
    ``tan(delta) = -(p'/rho)/p`` rises with frequency and is ``nodes * pi`` at the eigenvalue.
    """
    if kappa == 0.0 and nodes == 0:
        return 0.0

    def phase(wave: float) -> float:
        turns, delta = 0, 0.0
        for length, density, speed in layers:
            square = (wave / speed) ** 2 - kappa * kappa
            if square > 0.0:
                number = sqrt(square)
                total = atan2(density * sin(delta), number * cos(delta)) + number * length
                shift = round(total / pi)
                rest = total - shift * pi
                turns, delta = turns + shift, atan2(number * sin(rest), density * cos(rest))
            else:
                number = sqrt(-square)
                p, w = cos(delta), -sin(delta)
                grown = tanh(number * length)
                over = density * (grown / number if number * length > 1e-6 else length)
                p, w = p + w * over, w + p * number / density * grown
                if p < 0.0:
                    turns, p, w = turns + 1, -p, -w
                delta = atan2(-w, p)
        return turns * pi + delta

    span = fsum(layer[0] for layer in layers)
    low, high = 0.0, 1.01 * max(layer[2] for layer in layers) * sqrt(kappa ** 2 + ((nodes + 1) * pi / span) ** 2)
    for _ in range(100):
        middle = 0.5 * (low + high)
        if middle in (low, high):
            break
        if phase(middle) < nodes * pi:
            low = middle
        else:
            high = middle
    return 0.5 * (low + high)


@dataclass(frozen=True, slots=True)
class GrowthBudget:
    """Contributions to the growth rate of one mode, in 1/s [1]_.

    Each entry is an acoustic energy flux, evaluated on the computed mode
    shape, over twice the acoustic energy in the chamber and its absorbers.
    Their sum is the growth rate.

    Attributes
    ----------
    combustion_response : float
        Work of the burning-rate response ``R(s)``, local and injection-coupled.
    gas_generation : float
        Energy spent on accelerating the generated gas and convected by it.
    nozzle : float
        Energy leaving through the nozzle entrance, convection included.
    absorbers : float
        Energy lost in the absorbers and, where the slot lies in a mean flow,
        convected with the gas that enters them and with the vorticity that the
        near field of the slot sheds at the injector face.
    closure : float
        Growth rate minus the sum of the entries, zero to rounding. It is an
        independent check of the computed mode.

    References
    ----------
    .. [1] CANTRELL-HART-1964. R. H. Cantrell and R. W. Hart, J. Acoustical
           Society of America 36(4), 1964 (bibliographic citation).
    """

    combustion_response: float
    gas_generation: float
    nozzle: float
    absorbers: float
    closure: float


@dataclass(frozen=True, slots=True)
class ChamberMode:
    """One acoustic mode of the chamber.

    Attributes
    ----------
    name : str
        Label such as ``"1T"`` or ``"1T1L"``. Without absorbers and response it
        is the order of the mode within its transverse family; with a
        response, that of the nearest mode at constant burning rate; with
        absorbers, that of the nearest mode of the rigid chamber. Where an
        absorber or an injector element adds a mode, both carry a letter.
        ``-inj`` marks a resonance of the injector elements with the pattern of
        a higher radial order that does not propagate in the chamber.
    tangential_order : int
    radial_index : int
        ``eta`` in SP-194 numbering, where the first radial mode is 2.
    longitudinal_order : int
    frequency_hz, growth_rate_s : float
        ``omega/(2 pi)`` and ``alpha``; positive ``alpha`` is unstable.
    logarithmic_decrement : float
        ``-alpha/f``: amplitude decay per cycle.
    rigid_frequency_hz : float
        Frequency of that mode in the closed chamber without flow.
    multiplicity : int
        2 for a pair of equal frequencies counted together.
    budget : GrowthBudget
    root_error_s : float
        Distance of ``alpha + i omega`` from the zero of the dispersion function, 1/s, estimated by one more step of
        Newton's method. It says nothing about the planes of heat release or the model.
    """

    name: str
    tangential_order: int
    radial_index: int
    longitudinal_order: int
    frequency_hz: float
    growth_rate_s: float
    logarithmic_decrement: float
    rigid_frequency_hz: float
    multiplicity: int
    budget: GrowthBudget
    root_error_s: float

    @property
    def stable(self) -> bool:
        """True when the oscillation decays."""
        return self.growth_rate_s < 0.0


# ---------------------------------------------------------------------------
# Axial waves of one transverse order
# ---------------------------------------------------------------------------

_State = tuple[complex, complex]
_Rows = tuple[complex, complex, complex, complex]
#: Point source of one transverse order: position, amplitude of ``left`` upstream, of ``right`` downstream.
_Source = tuple[float, complex, complex]


class _Gas(NamedTuple):
    """Uniform gas between two stations."""

    density: float
    speed: float
    velocity: float
    mach: float


class _Plane(NamedTuple):
    """Combustion plane: its place and the gas on both sides."""

    position: float
    before: _Gas
    after: _Gas


def _gases(chamber: AcousticChamber) -> list[_Gas]:
    """Gas upstream of the first combustion plane, between the planes and downstream of the last one."""
    density, speed, mach = chamber.density_kg_m3, chamber.sound_speed_m_s, chamber.mean_mach_number
    if chamber.layers:
        return [_Gas(density * layer.density_ratio, speed * layer.sound_speed_ratio,
                     mach * speed * layer.velocity_ratio, mach * layer.velocity_ratio / layer.sound_speed_ratio)
                for layer in chamber.layers]
    gases, reached = [_Gas(density, speed, 0.0, 0.0)], 0.0
    for plane in chamber.combustion:
        reached += plane.fraction * mach
        gases.append(_Gas(density, speed, reached * speed, reached))
    return gases


class _Drive(NamedTuple):
    """Response of the propellant at one ``s``."""

    local: complex  #: burning rate, to the pressure where the propellant burns
    face: tuple[complex, ...]  #: burning rate per combustion plane, to the pressure at the injector face
    direct: complex = 0j  #: volume of the gas injected at the face, over that of all burned gas


class _Response:
    """A burning-rate response split into its kinds and evaluated at the combustion planes."""

    def __init__(self, response: CombustionResponse | None, positions: Sequence[float]) -> None:
        self.local, self.face = split_response(response)
        self.positions = tuple(positions)
        self.quiet = (0j,) * len(self.positions)

    @property
    def resonant(self) -> bool:
        """True when a part has poles, as an injector element that resonates."""
        return any(getattr(part, "denominators", ()) for part in (*self.local, *self.face))

    def __call__(self, s: complex) -> _Drive:
        local = complex_sum(complex(part(s)) for part in self.local)
        if not self.face:
            return _Drive(local, self.quiet)
        rows = [part.at_stations(s, self.positions) for part in self.face]
        return _Drive(local, tuple(complex_sum(values) for values in zip(*rows)),
                      complex_sum(part.direct_volume(s) for part in self.face))


def _hyperbolic(q: complex, length: float, kappa: float) -> tuple[complex, complex]:
    """``cosh(q l) e^{-kappa |l|}`` and ``sinh(q l)/q e^{-kappa |l|}``; both even in ``q``."""
    argument = q * length
    scale = kappa * abs(length)
    if abs(argument) < 1e-3:
        square = argument * argument
        factor = exp(-scale)
        return ((1.0 + square / 2.0 + square * square / 24.0) * factor,
                length * (1.0 + square / 6.0 + square * square / 120.0) * factor)
    plus, minus = cmath.exp(argument - scale), cmath.exp(-argument - scale)
    return 0.5 * (plus + minus), 0.5 * (plus - minus) / q


class _Family:
    """Dispersion relation of one azimuthal order, or of one transverse mode without absorbers."""

    def __init__(self, chamber: AcousticChamber, tangential_order: int, radial_indices: Sequence[int],
                 highest: float = 0.0) -> None:
        """``highest`` is the largest angular frequency at which a chamber with absorbers is evaluated."""
        self.chamber = chamber
        self.highest = highest
        self.reaching: dict[float, bool] = {}
        self.order = tangential_order
        self.velocities = [0.0] * len(chamber.absorbers)
        self.evaluations = 0
        self.last_slot = chamber.absorbers[-1].axial_position_m if chamber.absorbers else 0.0
        self.potentials: dict[tuple[complex, float], tuple[complex, complex]] = {}
        eigenvalues = [(tangential_order, index) for index in radial_indices]
        if chamber.absorbers:
            eigenvalues += self._alias_orders(
                tangential_order, 1.3 * highest * chamber.radius_m / chamber.lowest_sound_speed_m_s)
        self.azimuthal_orders = tuple(sorted({azimuthal for azimuthal, _ in eigenvalues}))
        self.modes: list[tuple[float, float, float]] = []
        for azimuthal, index in eigenvalues:
            value = transverse_eigenvalue(azimuthal, index)
            weight = 1.0 if value == 0.0 else 1.0 - (azimuthal / value) ** 2
            self.modes.append((value, value / chamber.radius_m, 2.0 / (chamber.radius_m * weight)))
        gases = _gases(chamber)
        #: Gas next to the injector face, upstream of all combustion.
        self.face_gas, self.end = gases[0], gases[-1]
        self.planes = [_Plane(plane.position_m, before, after)
                       for plane, before, after in zip(chamber.combustion, gases, gases[1:])]
        self.stations = [plane.position for plane in self.planes]
        #: Combustion planes at the injector face itself, 0 or 1.
        self.at_face = int(bool(self.stations) and self.stations[0] == 0.0)
        self.pressure = chamber.mean_pressure_pa
        self.quiet = _Drive(0j, (0j,) * len(self.planes))
        #: What the last ``s`` and response gave at the planes; many stations are asked for one of them.
        self.marched: tuple[complex, _Drive] = 0j, self.quiet
        self.states: dict[tuple[bool, float], list[_State]] = {}
        self.rows: dict[tuple[float, int], tuple[_Rows, _Rows]] = {}
        #: Added mass of the slots, and what their near field loses per unit of the mean velocity.
        self.near_field = [
            _near_field(tangential_order, len(radial_indices), chamber.radius_m, ring.slot_width_m,
                        ring.axial_position_m - 0.5 * ring.slot_width_m, chamber.gas_injection == "normal")
            for ring in chamber.absorbers]
        #: Aperture area of a slot over the chamber perimeter and wave number unit.
        self.couplings = [ring.count * ring.absorber.aperture_area_m2 / (2.0 * pi * chamber.radius_m)
                          for ring in chamber.absorbers]
        self.slot_gas = [self.gas_at(ring.axial_position_m) for ring in chamber.absorbers]

    def _alias_orders(self, order: int, limit: float) -> list[tuple[int, int]]:
        """Azimuthal orders ``|m + j N|`` that a ring of ``N`` discrete absorbers also excites.

        Only orders whose eigenvalue is below ``limit`` are kept; the higher
        ones are evanescent and belong to the end correction of the aperture.
        """
        counts = {ring.count for ring in self.chamber.absorbers}
        if len(counts) != 1 and min(counts) <= 2 * order + limit:
            raise DomainError("Slots with different absorber counts need more absorbers per slot.",
                              field="absorbers", code="sparse_absorbers")
        count = min(counts)
        orders: list[tuple[int, int]] = []
        for j in range(1, 40):
            found = False
            for azimuthal in (abs(order + j * count), abs(order - j * count)):
                if azimuthal > 30:
                    continue
                for index in range(1, _COUPLED_RADIAL_ORDERS + 1):
                    if transverse_eigenvalue(azimuthal, index) > limit:
                        break
                    orders.append((azimuthal, index))
                    found = True
            if not found:
                break
        return orders

    # -- nozzle -------------------------------------------------------------

    def feels_nozzle(self, s: complex, kappa: float) -> bool:
        """False where the waves of an order die out by more than ``exp(-15)`` between the last slot and the nozzle.

        Above its cut-on frequency an order travels without loss, whatever its wave number. With
        absorbers the answer belongs to the whole window and is that at its highest frequency:
        a dispersion function that changed its form inside the window could not be counted.
        """
        if kappa * (self.chamber.length_m - self.last_slot) < 15.0:
            return True
        if not self.chamber.absorbers:
            return self._decay(s, kappa) < 15.0
        if kappa not in self.reaching:
            self.reaching[kappa] = self._decay(1.05j * self.highest, kappa) < 15.0
        return self.reaching[kappa]

    def _decay(self, s: complex, kappa: float) -> float:
        """Exponent by which the waves of an order die out between the last slot and the nozzle."""
        end, gas, decay = self.chamber.length_m, self.end, 0.0
        for plane, previous, _ in reversed(self.planes):
            if plane <= self.last_slot:
                break
            decay += self.fading(gas, s, kappa) * (end - plane)
            end, gas = plane, previous
        return decay + self.fading(gas, s, kappa) * (end - self.last_slot)

    @staticmethod
    def fading(gas: _Gas, s: complex, kappa: float) -> float:
        """Rate at which the slower-fading of the two waves of an order dies out along the axis."""
        wave, beta = s / gas.speed, 1.0 - gas.mach * gas.mach
        return max(0.0, (cmath.sqrt(wave * wave + beta * kappa * kappa).real - abs(wave.real) * gas.mach) / beta)

    def nozzle_potential(self, nozzle: SupercriticalNozzle, s: complex, eigenvalue: float) -> tuple[complex, complex]:
        """``(phi, phi')`` at the nozzle entrance; remembered, because a mode shape needs it at many stations."""
        key = (s, eigenvalue)
        if key not in self.potentials:
            if len(self.potentials) >= 256:
                self.potentials.clear()
            self.potentials[key] = nozzle.potential_at_entrance(s, eigenvalue)
        return self.potentials[key]

    # -- transfer relations -------------------------------------------------

    def gas_at(self, z: float) -> _Gas:
        """Gas just downstream of ``z``."""
        gas = self.face_gas
        for plane in self.planes:
            if plane.position <= z:
                gas = plane.after
        return gas

    @staticmethod
    def advance(state: _State, gas: _Gas, s: complex, kappa: float, length: float) -> _State:
        """``(phi, phi')`` after ``length`` (negative: upstream), times ``exp(-kappa |length|)``."""
        wave = s / gas.speed
        beta = 1.0 - gas.mach * gas.mach
        q = cmath.sqrt(wave * wave + beta * kappa * kappa) / beta
        drift = wave * gas.mach / beta
        cosh, sinh = _hyperbolic(q, length, kappa)
        factor = cmath.exp(drift * length)
        phi, slope = state
        odd = slope - drift * phi
        value = phi * cosh + odd * sinh
        return factor * value, factor * (drift * value + phi * q * q * sinh + odd * cosh)

    @staticmethod
    def pressure_of(state: _State, gas: _Gas, s: complex) -> complex:
        """Acoustic pressure of a potential."""
        return -gas.density * (s * state[0] + gas.velocity * state[1])

    def _plane_rows(self, index: int, s: complex, kappa: float, drive: _Drive) -> tuple[_Rows, _Rows]:
        """``(B_2, B_1)`` of ``B_2 (phi, phi')_2 = B_1 (phi, phi')_1`` at a combustion plane.

        First row: volume flux ``u' + U p'/(rho c^2)``, which in uniform gas is
        mass over density. A pressure rise compresses the burned gas that appears
        and the unburned gas that vanishes, each by its own amount, and
        ``U/(rho c^2)`` rises by just the difference: only the response makes this
        flux jump. Second row: axial momentum over ``-rho_2``, or continuity of the
        potential when the flow is taken as irrotational.
        With normal injection the transverse momentum balance sheds a vorticity
        wave of axial velocity ``(kappa^2/s)(U_2 phi_2 - a phi_1)``, which enters both
        rows. It must be kept in the second although it is ``O(M^2)`` for a
        propagating mode: for the evanescent orders coupled by an absorber it is
        not small, and without it ``B_2`` is singular at ``s = +-i U_2 kappa`` instead
        of ``+-U_2 kappa``, where potential and vorticity waves really coincide.

        Where the density changes, a plane is one step of a gradual change over
        a distance much longer than ``U/omega``. The gas that a wave moves to and
        fro through the gradient then carries a density fluctuation of
        ``-(u'/s) d rho/dz`` with it. This adds ``u' int U d rho`` to the momentum
        balance and replaces ``U_1`` by ``a`` in the shed wave. Both vanish in
        uniform gas.

        The local response uses the pressure downstream of the plane at the
        injector face, where there is no flow upstream, and upstream of it
        elsewhere; the two differ by ``O(M^2)``. The response to the face
        pressure is included here only for combustion at the face itself.
        """
        position, one, two = self.planes[index]
        u1, u2 = one.velocity, two.velocity
        beta_1, beta_2 = 1.0 - one.mach * one.mach, 1.0 - two.mach * two.mach
        normal = self.chamber.gas_injection == "normal"
        shed = kappa * kappa / s if normal else 0j
        ratio = one.density / two.density
        carried = u1 if ratio == 1.0 else 0.5 * (ratio * (u1 + u2) - (u2 - u1))
        after = [u2 * (shed - s / two.speed ** 2), beta_2 + 0j]
        before = [carried * shed - u1 * s / one.speed ** 2, beta_1 + 0j]
        if position == 0.0:
            gain = self._gain(index, drive.local + drive.face[index]) / self.pressure * two.density
            after[0] += gain * s
            after[1] += gain * u2
        else:
            gain = self._gain(index, drive.local) / self.pressure * one.density
            before[0] -= gain * s
            before[1] -= gain * u1
        if normal:
            return ((after[0], after[1], (1.0 + two.mach ** 2) * s - 2.0 * u2 * u2 * shed, complex(-u2 * beta_2)),
                    (before[0], before[1], ratio * (1.0 + one.mach ** 2) * s - 2.0 * u2 * carried * shed,
                     complex(-ratio * u1 * beta_1 - 0.5 * (u1 + u2) * (1.0 - ratio))))
        return (after[0], after[1], 1.0 + 0j, 0j), (before[0], before[1], 1.0 + 0j, 0j)

    def _recall(self, s: complex, drive: _Drive) -> None:
        """Forget the planes of another ``s`` or response."""
        if self.marched[0] != s or self.marched[1] != drive:
            self.marched, self.states, self.rows = (s, drive), {}, {}

    def plane_rows(self, index: int, s: complex, kappa: float, drive: _Drive) -> tuple[_Rows, _Rows]:
        """:meth:`_plane_rows`, remembered."""
        self._recall(s, drive)
        key = kappa, index
        if key not in self.rows:
            self.rows[key] = self._plane_rows(index, s, kappa, drive)
        return self.rows[key]

    def _gain(self, index: int, response: complex) -> complex:
        """Volume source of a plane per ``p'/p``: the volume created there times the response."""
        plane = self.planes[index]
        return (plane.after.velocity - plane.before.velocity) * response

    def cross(self, state: _State, index: int, s: complex, kappa: float, drive: _Drive,
              face: complex = 0j, downstream: bool = True) -> _State:
        """State on the other side of combustion plane ``index``.

        ``face`` is ``p'/p`` at the injector face, which the injection-coupled
        part of the source follows.
        """
        after, before = self.plane_rows(index, s, kappa, drive)
        source, target = (before, after) if downstream else (after, before)
        phi, slope = state
        supply = self._gain(index, drive.face[index]) * face
        first = source[0] * phi + source[1] * slope + (supply if downstream else -supply)
        second = source[2] * phi + source[3] * slope
        determinant = target[0] * target[3] - target[1] * target[2]
        return ((first * target[3] - second * target[1]) / determinant,
                (second * target[0] - first * target[2]) / determinant)

    def _face_row(self, s: complex, kappa: float, drive: _Drive) -> _State:
        """Volume condition at the injector face, downstream of combustion and gas injection there."""
        if self.planes and self.planes[0].position == 0.0:
            gas = self.planes[0].after
            after, _ = self._plane_rows(0, s, kappa, drive)
            row = after[0], after[1]
        else:
            gas = self.face_gas
            shed = kappa * kappa / s if self.chamber.gas_injection == "normal" else 0j
            row = gas.velocity * (shed - s / gas.speed ** 2), 1.0 - gas.mach * gas.mach + 0j
        if drive.direct == 0j:
            return row
        gain = self.end.velocity * drive.direct / self.pressure * gas.density
        return row[0] + gain * s, row[1] + gain * gas.velocity

    def front(self, s: complex, kappa: float, drive: _Drive) -> _State:
        """``(phi, phi')`` of ``left`` at the face, downstream of what enters there."""
        # The face condition itself, up to a factor that is dropped.
        row = self._face_row(s, kappa, drive)
        return row[1], -row[0]

    def face_pressure(self, s: complex, kappa: float) -> complex:
        """``p'/p`` of ``left`` at the injector face; it does not depend on the response."""
        return self.pressure_of(self.front(s, kappa, self.quiet), self.gas_at(0.0), s) / self.pressure

    def left(self, z: float, s: complex, kappa: float, drive: _Drive, *, upstream: bool = False) -> _State:
        """Solution that satisfies the injector-face condition, at ``z``, times ``exp(-kappa z)``.

        At a combustion plane the downstream side is returned unless ``upstream`` is set.
        """
        self._recall(s, drive)
        states = self.states.setdefault((True, kappa), [])
        if not states:
            states.append(self.front(s, kappa, drive))
        if z == 0.0 and upstream and self.at_face:
            after, before = self.plane_rows(0, s, kappa, drive)
            return (after[2] * states[0][0] + after[3] * states[0][1]) / before[2], 0j
        # states[k] lies downstream of k planes, not counting one at the face.
        crossed = max(0, (bisect_left if upstream else bisect_right)(self.stations, z) - self.at_face)
        if len(states) <= crossed:
            face = self.face_pressure(s, kappa) if any(drive.face) else 0j
            for index in range(self.at_face + len(states) - 1, self.at_face + crossed):
                plane, before_plane, _ = self.planes[index]
                position = self.stations[index - 1] if index else 0.0
                state = self.advance(states[-1], before_plane, s, kappa, plane - position)
                states.append(self.cross(state, index, s, kappa, drive, face * exp(-kappa * plane)))
        last = self.at_face + crossed - 1
        position, gas = (self.stations[last], self.planes[last].after) if last >= 0 else (0.0, self.face_gas)
        return self.advance(states[crossed], gas, s, kappa, z - position) if z > position else states[crossed]

    def right(self, z: float, s: complex, kappa: float, eigenvalue: float, drive: _Drive, *,
              upstream: bool = False) -> _State:
        """Solution that satisfies the nozzle condition, at ``z``, times ``exp(-kappa (L - z))``.

        The response to the face pressure is left out: it is a source, not a property of the
        flow downstream of ``z``.
        """
        self._recall(s, drive)
        states = self.states.setdefault((False, kappa), [])
        nozzle, end = self.chamber.nozzle_flow, len(self.planes)
        if not states:
            # Where the end condition is not felt, a rigid end replaces it.
            states.append(self.nozzle_potential(nozzle, s, eigenvalue)
                          if nozzle is not None and self.feels_nozzle(s, kappa) else (1.0 + 0j, 0j))
        # states[k] lies upstream of the last k planes.
        crossed = end - (bisect_left if upstream else bisect_right)(self.stations, z)
        for index in range(end - len(states), end - crossed - 1, -1):
            plane, _, behind = self.planes[index]
            position = self.stations[index + 1] if index + 1 < end else self.chamber.length_m
            state = self.advance(states[-1], behind, s, kappa, plane - position)
            states.append(self.cross(state, index, s, kappa, drive, downstream=False))
        position, gas = ((self.stations[end - crossed], self.planes[end - crossed].before) if crossed
                         else (self.chamber.length_m, self.end))
        return self.advance(states[crossed], gas, s, kappa, z - position)

    # -- dispersion function --------------------------------------------------

    def dispersion(self, s: complex, drive: _Drive) -> complex:
        """Analytic function of ``s`` that vanishes at the modes.

        It is a polynomial in the response, of degree one per transverse order in the
        injection-coupled part and one per transverse order and combustion plane in the local part.
        """
        self.evaluations += 1
        if not self.chamber.absorbers:
            eigenvalue, kappa, _ = self.modes[0]
            phi, slope = self.left(self.chamber.length_m, s, kappa, drive)
            nozzle = self.chamber.nozzle_flow
            if nozzle is None:
                return slope * self.chamber.length_m
            phi_n, slope_n = self.nozzle_potential(nozzle, s, eigenvalue)
            return (slope * phi_n - phi * slope_n) * self.chamber.length_m
        matrix, product = self._slot_matrix(s, drive)
        return _determinant(matrix) * product

    def _slot_matrix(self, s: complex, drive: _Drive) -> tuple[list[list[complex]], complex]:
        """Slot equations ``sum_j A_ij u_j = 0`` and the product that clears their poles."""
        rings = self.chamber.absorbers
        count = len(rings)
        total, product = self._slot_answers(s, drive)
        matrix = []
        for i, ring in enumerate(rings):
            (mass, loss), gas = self.near_field[i], self.slot_gas[i]
            total[i][i] -= s * mass + gas.velocity * loss
            numerator, denominator = ring.absorber.impedance_quotient(s, self.velocities[i])
            density = gas.density
            matrix.append([(numerator if i == j else 0j) - denominator * total[i][j] * density * self.couplings[j]
                           for j in range(count)])
        return matrix, product

    def _slot_answers(self, s: complex, drive: _Drive) -> tuple[list[list[complex]], complex]:
        """Mean of ``s phi + U phi'`` over slot ``i`` per unit source at slot ``j``, all solved orders, and their clearing factor."""
        count = len(self.chamber.absorbers)
        total = [[0j] * count for _ in range(count)]
        product = 1.0 + 0j
        for eigenvalue, kappa, weight in self.modes:
            order = _Order(self, s, eigenvalue, kappa, drive)
            greens = order.greens()
            product *= order.clearing()
            for i in range(count):
                for j in range(count):
                    total[i][j] += weight * greens[i][j]
        return total, product

    # -- mode shape and energy --------------------------------------------------

    def shape(self, s: complex, drive: _Drive) -> tuple[list[complex], list[list[_Source]]]:
        """Aperture velocities of the slots at a mode, and the point sources of every transverse order."""
        if not self.chamber.absorbers:
            return [], [self._bare_shape(s, drive)]
        velocities = _null_vector(self._slot_matrix(s, drive)[0])
        return velocities, [
            _Order(self, s, eigenvalue, kappa, drive).sources(
                [-coupling * velocity * weight for coupling, velocity in zip(self.couplings, velocities)])
            for eigenvalue, kappa, weight in self.modes]

    def _bare_shape(self, s: complex, drive: _Drive) -> list[_Source]:
        """Mode shape without absorbers, in the same form.

        At a mode the solutions that satisfy the conditions at the two ends are one. Where waves
        die out along the axis, the rounding error of a march grows as fast as the mode falls:
        the solution from the injector is good near the injector only, and the other one near
        the nozzle. They are joined where they agree best. Flames that follow the pressure at
        the injector face are sources instead.
        """
        eigenvalue, kappa, _ = self.modes[0]
        flames = _Order(self, s, eigenvalue, kappa, drive).flames if any(drive.face) else []
        if flames:
            return [(z, gain * to_left, gain * to_right) for z, gain, to_left, to_right in flames]
        unit = abs(s) / self.end.speed + kappa
        best, joint = 2.0, (0.0, 1.0 + 0j, 1.0 + 0j)
        for z in sorted({0.0, self.chamber.length_m, *(plane.position for plane in self.planes)}):
            a, b = self.left(z, s, kappa, drive), self.right(z, s, kappa, eigenvalue, drive)
            size_a, size_b = (sqrt(unit * unit * abs(state[0]) ** 2 + abs(state[1]) ** 2) for state in (a, b))
            if size_a == 0.0 or size_b == 0.0:
                continue
            apart = unit * abs(a[0] * b[1] - a[1] * b[0]) / size_a / size_b
            if apart < best:
                ratio = (unit * unit * b[0].conjugate() * a[0] + b[1].conjugate() * a[1]) / size_b / size_a
                best, joint = apart, (z, 1.0 / size_a + 0j, ratio / size_b)
        return [joint]

    def potential(self, z: float, s: complex, drive: _Drive, order: tuple[float, float, float],
                  sources: Sequence[_Source], *, upstream: bool = False) -> _State:
        """``(phi, phi')`` of one transverse order at ``z``, referred to the wall.

        At a combustion plane or slot the downstream side is returned unless
        ``upstream`` is set.
        """
        eigenvalue, kappa, _ = order
        at_left = at_right = 0j
        for position, amplitude_left, amplitude_right in sources:
            fade = exp(-kappa * abs(z - position))
            if z < position or (z == position and upstream):
                at_left += amplitude_left * fade
            else:
                at_right += amplitude_right * fade
        phi = slope = 0j
        local = self.without_injection(drive)
        if at_left != 0j:
            state = self.left(z, s, kappa, local, upstream=upstream)
            phi, slope = at_left * state[0], at_left * state[1]
        if at_right != 0j:
            state = self.right(z, s, kappa, eigenvalue, local, upstream=upstream)
            phi, slope = phi + at_right * state[0], slope + at_right * state[1]
        return phi, slope

    def without_injection(self, drive: _Drive) -> _Drive:
        """The response without its injection-coupled part, except for what acts at the face itself."""
        return drive._replace(face=tuple(
            value if plane.position == 0.0 else 0j for value, plane in zip(drive.face, self.planes)))

    @staticmethod
    def flux(state: _State, gas: _Gas, s: complex) -> float:
        """Twice the acoustic energy flux, ``rho Re[conj(-s phi) m'/rho]`` [Cantrell-Hart]."""
        phi, slope = state
        flow = slope * (1.0 - gas.mach * gas.mach) - s / gas.speed * gas.mach * phi
        return gas.density * ((-s * phi).conjugate() * flow).real

    def budget(self, s: complex, drive: _Drive) -> GrowthBudget:
        """Energy balance of the mode at ``s``."""
        chamber = self.chamber
        velocities, shapes = self.shape(s, drive)
        energy = absorbed = nozzle = work = generation = 0.0
        slots = [ring.axial_position_m for ring in chamber.absorbers]
        marks = sorted({0.0, chamber.length_m, *slots, *(plane.position for plane in self.planes)})
        for order, sources in zip(self.modes, shapes, strict=True):
            _, kappa, weight = order
            share = 1.0 / weight
            for start, end in pairwise(marks):
                gas = self.gas_at(start)
                pieces = max(1, round((end - start) * (abs(s) / gas.speed + kappa) / 2.0))
                for piece in range(min(pieces, 40)):
                    width = (end - start) / min(pieces, 40)
                    for node, node_weight in _GAUSS_8:
                        z = start + (piece + node) * width
                        phi, slope = self.potential(z, s, drive, order, sources)
                        pressure = -(s * phi + gas.velocity * slope)
                        energy += share * width * node_weight * 0.5 * gas.density * (
                            abs(pressure) ** 2 / gas.speed ** 2 + abs(slope) ** 2 + kappa * kappa * abs(phi) ** 2
                            + 2.0 * gas.velocity * (pressure.conjugate() * slope).real / gas.speed ** 2)
            nozzle -= share * self.flux(self.potential(chamber.length_m, s, drive, order, sources), self.end, s)
            state, gas = self.potential(0.0, s, drive, order, sources), self.gas_at(0.0)
            face = self.pressure_of(state, gas, s) / self.pressure
            if gas.velocity > 0.0 or drive.direct != 0j:
                # Gas that enters at the face, unless it is that of combustion there.
                injected = share * gas.density * (
                    (-s * state[0]).conjugate() * self.end.velocity * drive.direct * face).real
                work += injected
                if self.planes[0].position > 0.0:
                    generation += share * self.flux(state, gas, s) - injected
                else:
                    generation -= injected
            for index, (plane, one, two) in enumerate(self.planes):
                before = self.potential(plane, s, drive, order, sources, upstream=True)
                after = self.potential(plane, s, drive, order, sources)
                pressure = (self.pressure_of(after, two, s) if plane == 0.0
                            else self.pressure_of(before, one, s)) / self.pressure
                source = self._gain(index, drive.local) * pressure + self._gain(index, drive.face[index]) * face
                driven = share * two.density * ((-s * after[0]).conjugate() * source).real
                work += driven
                generation += share * (self.flux(after, two, s) - self.flux(before, one, s)) - driven
        answers = self._slot_answers(s, drive)[0] if velocities else []
        for index, (ring, velocity) in enumerate(zip(chamber.absorbers, velocities)):
            # Re Z(alpha + i omega) - Re Z(i omega) is alpha times the energy stored in the
            # absorber; only the second term is lost.
            amplitude, gas = self.velocities[index], self.slot_gas[index]
            growth = s.real if abs(s.real) > 1e-6 * abs(s) else 1e-6 * abs(s)
            steady = ring.absorber.impedance(1j * s.imag, amplitude).real
            stored = (ring.absorber.impedance(growth + 1j * s.imag, amplitude).real - steady) / growth
            flow = self.couplings[index] * abs(velocity) ** 2
            absorbed -= flow * steady
            # The mode shape loses rho s phi u at the centre of the slot. The absorber feels the mean of
            # rho (s phi + U phi'), and the fluid that leaves takes its mean-flow enthalpy with it.
            z, coupling, (_, loss) = ring.axial_position_m, self.couplings[index], self.near_field[index]
            centre = s * complex_sum(self.potential(z, s, drive, order, sources)[0] for order, sources in zip(self.modes, shapes))
            mean = -complex_sum(answer * other * u for answer, other, u in zip(answers[index], self.couplings, velocities))
            mass = gas.density * coupling * self._slot_mass(index, s, drive)
            absorbed -= coupling * gas.density * (((mean - centre).conjugate() * velocity).real + coupling * gas.velocity * loss * abs(velocity) ** 2)
            absorbed += flow * s.real * (mass - gas.density * coupling * self.near_field[index][0])  # counted as energy below
            energy += 0.5 * flow * (stored + mass)
        scale = 1.0 / (2.0 * energy)
        work, generation, nozzle, absorbed = work * scale, generation * scale, nozzle * scale, absorbed * scale
        return GrowthBudget(work, generation, nozzle, absorbed,
                            s.real - fsum((work, generation, nozzle, absorbed)))

    def _slot_mass(self, index: int, s: complex, drive: _Drive) -> float:
        """Added mass of slot ``index`` that the line-source mode shape leaves out."""
        total = self.near_field[index][0]
        for eigenvalue, kappa, weight in self.modes:
            order = _Order(self, s, eigenvalue, kappa, drive)
            mean = order.spans[index].double(1.0, 0.0)
            total -= weight * ((mean - order.lefts[index][0] * order.rights[index][0]) / order.wronskians[index]).real
        return total


class _Order:
    """Waves of one transverse order in a chamber with absorbers, driven at the slots.

    ``left`` and ``right`` carry ``exp(-kappa z)`` and ``exp(-kappa (L - z))``; in the
    quotient by their Wronskian only ``exp(-kappa |z - z'|)`` remains. Combustion that
    follows the pressure at the injector face adds one source per plane, all
    proportional to that single pressure.
    """

    def __init__(self, family: _Family, s: complex, eigenvalue: float, kappa: float, drive: _Drive) -> None:
        self.family, self.s, self.kappa = family, s, kappa
        local = family.without_injection(drive)
        self.local = local
        rings = family.chamber.absorbers
        self.slots = [ring.axial_position_m for ring in rings]
        self.lefts = [family.left(z, s, kappa, local) for z in self.slots]
        self.rights = [family.right(z, s, kappa, eigenvalue, local) for z in self.slots]
        self.wronskians = [(1.0 - gas.mach * gas.mach) * (a[0] * b[1] - a[1] * b[0])
                           for a, b, gas in zip(self.lefts, self.rights, family.slot_gas)]
        self.spans = [_Span(a, b, gas, s, kappa, ring.slot_width_m)
                      for a, b, gas, ring in zip(self.lefts, self.rights, family.slot_gas, rings)]
        if any(value == 0 for value in self.wronskians):
            raise ConvergenceError("The slot equations are evaluated at an uncoupled mode.",
                                   code="zero_on_contour")
        # Flames: position, source per p'/p at the face, and the waves of a unit source.
        self.flames: list[tuple[float, complex, complex, complex]] = []
        self.front = family.face_pressure(s, kappa) if any(drive.face) else 0j
        loop = 0j
        for index, plane in enumerate(family.planes):
            gain, z = family._gain(index, drive.face[index]), plane.position
            if z == 0.0 or gain == 0j:
                continue
            after, _ = family.plane_rows(index, s, kappa, local)
            a, b = family.left(z, s, kappa, local), family.right(z, s, kappa, eigenvalue, local)
            # B_2^-1 (1, 0): what a unit volume source at the plane adds to the downstream state.
            determinant = after[0] * after[3] - after[1] * after[2]
            jump = (after[3] / determinant, -after[2] / determinant)
            cross = a[0] * b[1] - a[1] * b[0]
            to_left = -(jump[0] * b[1] - jump[1] * b[0]) / cross
            to_right = -(jump[0] * a[1] - jump[1] * a[0]) / cross
            self.flames.append((z, gain, to_left, to_right))
            loop += gain * to_left * self.front * exp(-kappa * z)
        self.loop = 1.0 - loop

    def _face(self, slot: int) -> complex:
        """``p'/p`` at the injector face per unit source at a slot."""
        return self.front * self.spans[slot].source(1) / self.wronskians[slot] * exp(
            -self.kappa * self.slots[slot]) / self.loop

    def clearing(self) -> complex:
        """Factor that removes the poles of :meth:`greens`: a Wronskian without denominators, and the loop."""
        family, s, kappa = self.family, self.s, self.kappa
        factor = self.wronskians[0] * family.chamber.radius_m * self.loop
        for index, (position, one, _) in enumerate(family.planes):
            if position > self.slots[0]:
                # ``right`` was divided by this determinant when it crossed the plane.
                _, before = family.plane_rows(index, s, kappa, self.local)
                scale = -(1.0 - one.mach * one.mach) * (s if family.chamber.gas_injection == "normal" else 1.0)
                factor *= (before[0] * before[3] - before[1] * before[2]) / scale
        return factor

    def greens(self) -> list[list[complex]]:
        """Mean of ``s phi + U phi'`` over slot ``i`` per unit source spread over slot ``j``."""
        family, s, kappa, spans = self.family, self.s, self.kappa, self.spans
        count = len(spans)
        greens = [[0j] * count for _ in range(count)]
        for i, span in enumerate(spans):
            u = family.slot_gas[i].velocity
            for j in range(count):
                if i == j:
                    value = span.double(s, u)
                else:  # the solution on the side of slot i, and the other one as the source meets it
                    side = 0 if i < j else 1
                    value = span.mean(side, s, u) * spans[j].source(1 - side) * exp(-kappa * abs(self.slots[i] - self.slots[j]))
                greens[i][j] = value / self.wronskians[j]
            if self.flames:
                answer = 0j
                for z, gain, to_left, to_right in self.flames:
                    factor, side = (to_left, 0) if self.slots[i] < z else (to_right, 1)
                    answer += gain * factor * span.mean(side, s, u) * exp(-kappa * abs(self.slots[i] - z))
                for j in range(count):
                    greens[i][j] += answer * self._face(j)
        return greens

    def sources(self, strengths: Sequence[complex]) -> list[_Source]:
        """Point sources of this order for stated slot strengths."""
        found: list[_Source] = [
            (z, strength * right[0] / wronskian, strength * left[0] / wronskian)
            for z, strength, left, right, wronskian in zip(self.slots, strengths, self.lefts, self.rights,
                                                           self.wronskians)]
        if self.flames:
            face = complex_sum(strength * self._face(slot) for slot, strength in enumerate(strengths))
            found.extend((z, face * gain * to_left, face * gain * to_right)
                         for z, gain, to_left, to_right in self.flames)
        return found


#: Eight-point Gauss-Legendre rule on [0, 1] (nodes, weights).
_GAUSS_8 = tuple(
    (0.5 * (1.0 + sign * node), 0.5 * weight)
    for node, weight in ((0.1834346424956498, 0.3626837833783620), (0.5255324099163290, 0.3137066458778873),
                         (0.7966664774136267, 0.2223810344533745), (0.9602898564975363, 0.1012285362903763))
    for sign in (-1.0, 1.0))


def _mean_exponential(z: complex) -> complex:
    """``(e^z - 1)/z`` without cancellation."""
    if abs(z) < 1e-2:
        return 1.0 + z * (0.5 + z * (1.0 / 6.0 + z * (1.0 / 24.0 + z / 120.0)))
    return (cmath.exp(z) - 1.0) / z


def _exponential_difference(x: complex, y: complex) -> complex:
    """``(E(x + y) - E(y))/x`` with ``E(z) = (e^z - 1)/z``, finite at ``x = 0``."""
    if abs(x) > 0.05:
        return (_mean_exponential(x + y) - _mean_exponential(y)) / x
    # E(x + y) - E(y) = int_0^1 e^{y t}(e^{x t} - 1) dt
    return complex_sum(weight * node * cmath.exp(y * node) * _mean_exponential(x * node)
                       for node, weight in _GAUSS_8)


def _mean_over_slot(x: complex) -> complex:
    """Mean of ``exp(x t)`` for ``t`` from -1/2 to 1/2."""
    return cmath.exp(-0.5 * x) * _mean_exponential(x)


class _Span:
    """The two solutions of a transverse order over the width of one slot.

    ``left`` (side 0) and ``right`` (side 1) are given at the centre. Each is a sum of two waves
    ``exp(rate z)``. The Wronskian grows as ``exp(2 drift z)``, so a source that is spread over the
    slot meets a solution with the rates ``rate - 2 drift``.
    """

    __slots__ = ("amplitudes", "even", "rates", "shifted", "width")

    def __init__(self, left: _State, right: _State, gas: _Gas, s: complex, kappa: float, width: float) -> None:
        beta, wave = 1.0 - gas.mach * gas.mach, s / gas.speed
        q, drift = cmath.sqrt(wave * wave + beta * kappa * kappa) / beta, wave * gas.mach / beta
        self.width, self.even = width, abs(q) * width < 1e-6
        self.rates, self.shifted = (drift + q, drift - q), (q - drift, -q - drift)
        if self.even:  # a slope over the slot does not count
            self.amplitudes = [(left[0], 0j), (right[0], 0j)]
            return
        self.amplitudes = []
        for phi, slope in (left, right):
            second = (slope - self.rates[0] * phi) / (self.rates[1] - self.rates[0])
            self.amplitudes.append((phi - second, second))

    def mean(self, side: int, s: complex, velocity: float) -> complex:
        """Mean of ``s phi + U phi'`` of one solution."""
        return complex_sum(a * (s + velocity * rate) * _mean_over_slot(rate * self.width)
                           for a, rate in zip(self.amplitudes[side], self.rates))

    def source(self, side: int) -> complex:
        """Mean of one solution as a spread source meets it."""
        return complex_sum(a * _mean_over_slot(rate * self.width) for a, rate in zip(self.amplitudes[side], self.shifted))

    def double(self, s: complex, velocity: float) -> complex:
        """Mean of ``s phi + U phi'`` over the slot for a source spread over the same slot, times the Wronskian."""
        total, width = 0j, self.width
        for a, rate_a, shifted_a in zip(self.amplitudes[0], self.rates, self.shifted):
            for b, rate_b, shifted_b in zip(self.amplitudes[1], self.rates, self.shifted):
                if a == 0j or b == 0j:
                    continue
                behind = (s + velocity * rate_b) * _exponential_difference(shifted_a * width, rate_b * width)
                in_front = (s + velocity * rate_a) * _exponential_difference(rate_a * width, shifted_b * width)
                total += a * b * cmath.exp(-0.5 * (shifted_a + rate_b) * width) * (behind + in_front)
        return total


def _near_field(order: int, solved: int, radius: float, width: float, start: float, normal: bool) -> tuple[float, float]:
    """Added mass of the slot from the radial orders above ``solved``, and its loss per unit of the mean velocity.

    For an evanescent order ``q = s_nu,eta/R`` the mean of ``exp(-q |z - z'|)/(2 q)``
    over the slot, plus its image in the injector face, does not depend on
    frequency. Eigenvalues beyond the first four are McMahon's expansion; the
    remainder of the sum is its integral.

    In a flow the pressure is ``-rho (s phi + U phi')``. Over the slot ``phi'`` has a mean only
    from the image. Gas that enters with no transverse velocity sheds vorticity at the face, which
    makes the image ``(s + q U)/(s - q U)`` times as strong. Together the image counts with
    ``(s + q U)/(2 q)``, or ``(s - q U)/(2 q)`` in irrotational flow, instead of ``s/(2 q)``.
    """
    total = loss = 0.0
    for index in range(solved + 1, _NEAR_FIELD_TERMS + 1):
        if index <= solved + 4:
            value = transverse_eigenvalue(order, index)
        else:
            base = (index + 0.5 * order - 0.75) * pi if order else (index - 0.75) * pi
            value = base - (4.0 * order * order + 3.0) / (8.0 * base)
        q = value / radius
        x = q * width
        fraction = (1.0 - exp(-x)) / x
        weight = 2.0 / (radius * (1.0 - (order / value) ** 2))
        image = fraction * fraction * exp(-2.0 * q * max(start, 0.0))
        total += weight / (2.0 * q) * (2.0 / x * (1.0 - fraction) + image)
        loss += 0.5 * weight * image
    return (total + 2.0 * radius / (pi * pi * width) / (_NEAR_FIELD_TERMS + 0.5 * order - 0.25),
            loss if normal else -loss)


def _determinant(matrix: list[list[complex]]) -> complex:
    rows = [list(row) for row in matrix]
    size = len(rows)
    value = 1.0 + 0j
    for i in range(size):
        pivot = max(range(i, size), key=lambda r: abs(rows[r][i]))
        if rows[pivot][i] == 0:
            return 0j
        if pivot != i:
            rows[i], rows[pivot] = rows[pivot], rows[i]
            value = -value
        value *= rows[i][i]
        for r in range(i + 1, size):
            factor = rows[r][i] / rows[i][i]
            for c in range(i, size):
                rows[r][c] -= factor * rows[i][c]
    return value


def _null_vector(matrix: list[list[complex]]) -> list[complex]:
    """Vector of a singular matrix by inverse iteration, scaled to a unit maximum."""
    size = len(matrix)
    if size == 1:
        return [1.0 + 0j]
    norm = max(abs(value) for row in matrix for value in row)
    vector = [1.0 + 0.1j * i for i in range(size)]
    for _ in range(6):
        rows = [[*row, vector[i]] for i, row in enumerate(matrix)]
        for i in range(size):
            pivot = max(range(i, size), key=lambda r: abs(rows[r][i]))
            rows[i], rows[pivot] = rows[pivot], rows[i]
            if abs(rows[i][i]) < 1e-15 * norm:
                rows[i][i] = 1e-15 * norm + 0j
            for r in range(i + 1, size):
                factor = rows[r][i] / rows[i][i]
                for c in range(i, size + 1):
                    rows[r][c] -= factor * rows[i][c]
        for i in reversed(range(size)):
            vector[i] = (rows[i][size] - complex_sum(rows[i][c] * vector[c] for c in range(i + 1, size))) / rows[i][i]
        largest = max(vector, key=abs)
        vector = [value / largest for value in vector]
    return vector


# ---------------------------------------------------------------------------
# Public solutions
# ---------------------------------------------------------------------------


def _label(tangential: int, radial_index: int, longitudinal: int) -> str:
    parts = [f"{tangential}T" if tangential else "", f"{radial_index - 1}R" if radial_index > 1 else "",
             f"{longitudinal}L" if longitudinal else ""]
    return "".join(parts) or "bulk"


def _search_rectangle(chamber: AcousticChamber, minimum_hz: float, maximum_hz: float,
                      damping: float, fastest_decay: float | None = None) -> Rectangle:
    top = 2.0 * pi * maximum_hz
    lower = -damping * top if fastest_decay is None else max(-damping * top, fastest_decay)
    if chamber.nozzle_flow is not None:
        lower = max(lower, 0.9 * chamber.nozzle_flow.minimum_growth_rate_s)
    return Rectangle(lower, damping * top, 2.0 * pi * minimum_hz, top)


def _solve_window(family: _Family, response: _Response, rectangle: Rectangle,
                  maximum_evaluations: int) -> tuple[ContourZero, ...]:
    failure: ConvergenceError | None = None
    for shift in (0.0, 0.013, -0.017, 0.031):
        height = rectangle.imag_maximum - rectangle.imag_minimum
        window = Rectangle(rectangle.real_minimum, rectangle.real_maximum,
                           rectangle.imag_minimum, rectangle.imag_maximum + shift * height)
        try:
            return zeros_in_rectangle(_cleared(family, response, window, maximum_evaluations), window,
                                      maximum_evaluations=maximum_evaluations)
        except ConvergenceError as error:
            if error.code != "zero_on_contour":
                raise
            failure = error
    assert failure is not None
    raise failure


def _cleared(family: _Family, response: _Response, window: Rectangle,
             maximum_evaluations: int) -> Callable[[complex], complex]:
    """Dispersion function multiplied by ``(s - p)^m`` for every pole ``p`` of the response in the window.

    ``m`` is the degree of the dispersion function in the part of the response that has the
    pole, so that the product is analytic and has no added zero.
    """
    def function(s: complex) -> complex:
        return family.dispersion(s, response(s))

    poles: list[tuple[complex, int]] = []
    for parts, degree in ((response.face, len(family.modes)), (response.local, len(family.planes) * len(family.modes))):
        for denominator in (item for part in parts for item in getattr(part, "denominators", ())):
            poles.extend((pole.value, pole.multiplicity * degree) for pole in zeros_in_rectangle(
                denominator, window, maximum_evaluations=maximum_evaluations))
    if not poles:
        return function
    scale = window.imag_maximum - window.imag_minimum

    def cleared(s: complex) -> complex:
        value = function(s)
        for pole, power in poles:
            value *= ((s - pole) / scale) ** power
        return value

    return cleared


def _freeze_velocities(family: _Family, frequency_hz: float) -> None:
    """Set the aperture velocities to those at the stated wall pressure and one frequency."""
    amplitude = family.chamber.absorber_pressure_amplitude_pa
    for index, ring in enumerate(family.chamber.absorbers):
        family.velocities[index] = ring.absorber.velocity_amplitude(frequency_hz, amplitude)


def _loss_bands(family: _Family, bottom_hz: float, top_hz: float) -> list[tuple[float, float]]:
    """Frequency bands over which the jet loss of every absorber is nearly constant."""
    amplitude = family.chamber.absorber_pressure_amplitude_pa

    def varies(low: float, high: float) -> bool:
        for ring in family.chamber.absorbers:
            tuned = ring.absorber.lossless_frequency_hz
            stations = [low + (high - low) * k / 8.0 for k in range(9)] + [tuned] * (low < tuned < high)
            velocities = [ring.absorber.velocity_amplitude(frequency, amplitude) for frequency in stations]
            losses = [ring.absorber.jet_resistance(velocity) for velocity in velocities]
            # |Z| u is the pressure amplitude.
            if (max(losses) - min(losses)) * max(velocities) > _BAND_LOSS_CHANGE * amplitude:
                return True
        return False

    bands, pending = [], [(bottom_hz, top_hz)]
    while pending:
        low, high = pending.pop()
        if high - low > (top_hz - bottom_hz) / 500.0 and varies(low, high):
            middle = 0.5 * (low + high)
            pending += [(middle, high), (low, middle)]
        else:
            bands.append((low, high))
    return bands


def _finite_amplitudes(family: _Family, response: _Response, rectangle: Rectangle,
                       maximum_evaluations: int) -> list[tuple[complex, int]]:
    """Every mode whose aperture velocities belong to its own frequency, with its multiplicity.

    The dispersion function is analytic only while the velocities are fixed. The window is
    therefore cut into bands over which the jet loss hardly changes. In each band the modes are
    counted with the velocities of its centre and then moved to their own velocities. The bands
    overlap, so that no mode is lost between them; one that is found twice is listed once.
    """
    start = family.evaluations
    bottom, top = rectangle.imag_minimum, rectangle.imag_maximum
    found: list[tuple[complex, int]] = []
    for low, high in _loss_bands(family, bottom / (2.0 * pi), top / (2.0 * pi)):
        _freeze_velocities(family, 0.5 * (low + high))
        frozen = list(family.velocities)
        margin = 0.1 * (high - low)
        window = Rectangle(rectangle.real_minimum, rectangle.real_maximum,
                           max(bottom, 2.0 * pi * (low - margin)), min(top, 2.0 * pi * (high + margin)))
        remaining = maximum_evaluations - (family.evaluations - start)
        if remaining < 100:
            raise ConvergenceError("The modes are not resolved within the evaluation budget.", code="contour_budget",
                                   details={"evaluations": maximum_evaluations})
        zeros = _solve_window(family, response, window, remaining)
        for zero, value in zip(zeros, _own_velocities(family, response, zeros, frozen)):
            if all(abs(value - other) > 1e-6 * abs(value) for other, _ in found):
                found.append((value, zero.multiplicity))
    return sorted(found, key=lambda item: item[0].imag)


def _own_velocities(family: _Family, response: _Response, zeros: Sequence[ContourZero],
                    frozen: Sequence[float]) -> list[complex]:
    """The modes of one band after their aperture velocities follow their own frequency.

    Two modes that end in the same solution are followed again in smaller steps.
    """
    found = [_tie_velocities(family, response, zero.value, frozen, 1) for zero in zeros]
    for steps in (6, 30):
        repeated = {k for k in range(len(found)) for m in range(len(found))
                    if k != m and abs(found[k] - found[m]) < 1e-7 * abs(found[k])}
        if not repeated:
            return found
        for k in repeated:
            found[k] = _tie_velocities(family, response, zeros[k].value, frozen, steps)
    raise ConvergenceError("Two modes merge at this absorber amplitude and cannot be told apart.",
                           code="amplitude_unresolved", field="absorber_pressure_amplitude_pa")


def _tie_velocities(family: _Family, response: _Response, start: complex, frozen: Sequence[float],
                    steps: int) -> complex:
    """Mode for aperture velocities that follow its own frequency, reached in ``steps`` stages.

    The dispersion function is then no longer analytic in ``s``, so Newton's method treats the
    real and imaginary parts as two unknowns.
    """
    def function(s: complex, share: float) -> complex:
        _freeze_velocities(family, s.imag / (2.0 * pi))
        family.velocities = [(1.0 - share) * a + share * b for a, b in zip(frozen, family.velocities)]
        return family.dispersion(s, response(s))

    s = start
    for stage in range(1, steps + 1):
        share = stage / steps
        for _ in range(60):
            h = 1e-6 * abs(s)
            value = function(s, share)
            along = (function(s + h, share) - function(s - h, share)) / (2.0 * h)
            across = (function(s + 1j * h, share) - function(s - 1j * h, share)) / (2.0 * h)
            determinant = along.real * across.imag - along.imag * across.real
            if determinant == 0.0:
                break
            step = complex((across.real * value.imag - across.imag * value.real) / determinant,
                           (along.imag * value.real - along.real * value.imag) / determinant)
            if abs(step) > 0.05 * abs(s):
                step *= 0.05 * abs(s) / abs(step)
            s += step
            if abs(step) < 1e-11 * abs(s):
                break
        else:
            raise ConvergenceError("The absorber amplitude iteration did not converge.",
                                   field="absorber_pressure_amplitude_pa")
    return s


@numeric_range_guard("chamber")
def chamber_modes(chamber: AcousticChamber, *, tangential_order: int, maximum_frequency_hz: float,
                  minimum_frequency_hz: float | None = None, response: CombustionResponse | None = None,
                  damping_window: float = 0.1, minimum_growth_rate_s: float | None = None,
                  maximum_evaluations: int = 20000) -> tuple[ChamberMode, ...]:
    """Every mode of one azimuthal order in a frequency window, with its growth rate.

    Parameters
    ----------
    chamber : AcousticChamber
    tangential_order : int
        ``nu``; 0 gives the longitudinal and radial modes. A slot with ``N``
        absorbers couples the orders ``|nu + j N|``; when ``N`` is so small that
        several of them propagate, their modes are returned together.
    maximum_frequency_hz : float
        Upper end of the window.
    minimum_frequency_hz : float, optional
        Lower end. By default a quarter of the first longitudinal frequency of
        the chamber and nozzle for ``nu = 0`` and 0.6 of the cut-on frequency
        of the first transverse mode otherwise.
    response : callable, optional
        Burning-rate response ``R(s)``; None means a constant burning rate. A
        function answers the pressure at the combustion plane; the
        injection-coupled class of :mod:`.combustion_response` answers that at
        the injector face.
    damping_window : float, optional
        Modes are sought for ``|alpha| < damping_window * 2 pi f_max``, 0.005 to
        0.5. A mode that decays faster is not listed.
    minimum_growth_rate_s : float, optional
        A tighter limit, below 0. A response that was fitted to a table is not
        known at fast decay, where it also adds modes of its own; see
        :mod:`.transfer_function`.
    maximum_evaluations : int, optional
        Evaluation budget of each transverse family; with absorbers, of the
        whole azimuthal order.

    Returns
    -------
    tuple of ChamberMode
        Ordered by frequency and complete within the window. A resonance of the
        injector elements exists with the pattern of every radial order; the
        first three are returned, the others approach the resonance itself.

    Raises
    ------
    ConvergenceError
        If the modes found do not add up to the number counted.
    """
    if not isinstance(chamber, AcousticChamber):
        raise DomainError("chamber must be an AcousticChamber.", field="chamber")
    order = counting(tangential_order, "tangential_order", 0, 12)
    top = positive(maximum_frequency_hz, "maximum_frequency_hz")
    damping = positive(damping_window, "damping_window")
    if not 0.005 <= damping <= 0.5:
        raise DomainError("damping_window must be from 0.005 to 0.5.", field="damping_window")
    if response is not None and not callable(response):
        raise DomainError("response must be callable.", field="response")
    fastest = None if minimum_growth_rate_s is None else real(minimum_growth_rate_s, "minimum_growth_rate_s")
    if fastest is not None and fastest >= 0.0:
        raise DomainError("The limit must be below 0.", field="minimum_growth_rate_s")
    if minimum_frequency_hz is not None and positive(minimum_frequency_hz, "minimum_frequency_hz") >= top:
        raise DomainError("The frequency window is empty.", field="minimum_frequency_hz")
    # A mode on the upper edge moves the counting contour outward; what lies beyond is dropped.
    highest = 2.0 * pi * top * (1.0 + 1e-9)
    c, radius = chamber.sound_speed_m_s, chamber.radius_m
    # A transverse mode can live in the slowest gas alone, but no lower than its cut-on there.
    floor = min(0.6, 0.97 * chamber.lowest_sound_speed_m_s / c)
    positions = [plane.position_m for plane in chamber.combustion]
    drive, constant = _Response(response, positions), _Response(None, positions)
    reach = chamber.length_m + (0.0 if chamber.nozzle is None else chamber.nozzle.length_m)
    results: list[ChamberMode] = []
    if chamber.absorbers:
        cut_on = transverse_eigenvalue(order, 1) * c / (2.0 * pi * radius)
        bottom = _window_bottom(minimum_frequency_hz, order, 1, floor * cut_on, c, reach)
        family = _Family(chamber, order, range(1, _COUPLED_RADIAL_ORDERS + 1), 2.0 * pi * top)
        if bottom >= top:
            return ()
        window = _search_rectangle(chamber, bottom, top, damping, fastest)
        if chamber.absorber_pressure_amplitude_pa > 0.0:
            found = _finite_amplitudes(family, drive, window, maximum_evaluations)
        else:
            found = [(zero.value, zero.multiplicity) for zero in _solve_window(
                family, drive, window, maximum_evaluations)]
        for s, multiplicity in found:
            if 2.0 * pi * bottom <= s.imag <= highest:
                _freeze_velocities(family, s.imag / (2.0 * pi))
                results.append(_describe(family, s, multiplicity, drive, None))
        return _name_split_modes(results)
    for index in range(1, 31):
        cut_on = transverse_eigenvalue(order, index) * c / (2.0 * pi * radius)
        bottom = _window_bottom(minimum_frequency_hz, order, index, floor * cut_on, c, reach)
        if max(bottom, floor * cut_on) >= top:
            if index > _COUPLED_RADIAL_ORDERS or not drive.resonant:
                break
            # No wave of this order propagates in the window, but the injector can oscillate with its pattern.
            first_cut_on = transverse_eigenvalue(order, 1) * c / (2.0 * pi * radius)
            bottom = _window_bottom(minimum_frequency_hz, order, 1, floor * first_cut_on, c, reach)
            if bottom < top:
                family = _Family(chamber, order, (index,))
                results.extend(
                    replace(_describe(family, zero.value, zero.multiplicity, drive, (order, index, 0)),
                            name=f"{_label(order, index, 0)}-inj")
                    for zero in _solve_window(family, drive, _search_rectangle(chamber, bottom, top, damping, fastest),
                                              maximum_evaluations) if zero.value.imag <= highest)
            continue
        family = _Family(chamber, order, (index,))
        # The family is always counted from its first mode, so that the labels do
        # not depend on where the requested window starts.
        first = min(bottom, _window_bottom(None, order, index, floor * cut_on, c, reach))
        rectangle = _search_rectangle(chamber, first, top, damping, fastest)
        # Names come from the modes at constant burning rate, also from those just above the window.
        passive = [zero.value for zero in _solve_window(
            family, constant, _search_rectangle(chamber, first, 1.3 * top, damping), maximum_evaluations)
            for _ in range(zero.multiplicity)] if response is not None else []
        zeros = _solve_window(family, drive, rectangle, maximum_evaluations)
        for position, zero in enumerate(zeros):
            if passive:
                position = min(range(len(passive)), key=lambda k: abs(passive[k] - zero.value))
            longitudinal = position if cut_on > 0.0 else position + 1
            if 2.0 * pi * bottom <= zero.value.imag <= highest:
                results.append(_describe(family, zero.value, zero.multiplicity, drive,
                                         (order, index, longitudinal)))
    return _name_split_modes(results)


def _window_bottom(requested: float | None, order: int, index: int, lowest: float, c: float,
                   reach: float) -> float:
    if requested is not None:
        return positive(requested, "minimum_frequency_hz")
    return lowest if order or index > 1 else 0.125 * c / reach


def _describe(family: _Family, s: complex, multiplicity: int, response: _Response,
              label: tuple[int, int, int] | None) -> ChamberMode:
    chamber = family.chamber
    frequency = s.imag / (2.0 * pi)
    if label is None:
        label = _nearest_rigid(chamber, family.azimuthal_orders, frequency)
    if multiplicity == 1:
        budget = family.budget(s, response(s))
    else:
        budget = GrowthBudget(0.0, 0.0, 0.0, 0.0, s.real)
    return ChamberMode(_label(*label), *label, frequency, s.real, -s.real / frequency,
                       chamber.rigid_frequency_hz(*label), multiplicity, budget, _newton_step(family, s, response))


def _newton_step(family: _Family, s: complex, response: _Response) -> float:
    """Size of one more step of Newton's method from ``s``."""
    h = 1e-6 * abs(s)
    value = family.dispersion(s, response(s))
    slope = (family.dispersion(s + h, response(s + h)) - family.dispersion(s - h, response(s - h))) / (2.0 * h)
    if value == 0:
        return 0.0
    return abs(value / slope) if slope else float("inf")


def _nearest_rigid(chamber: AcousticChamber, orders: Sequence[int], frequency_hz: float) -> tuple[int, int, int]:
    labels = [(order, index, longitudinal) for order in orders for index in range(1, 6)
              for longitudinal in range(12) if order or index > 1 or longitudinal]
    return min(labels, key=lambda label: abs(chamber.rigid_frequency_hz(*label) - frequency_hz))


def _name_split_modes(modes: list[ChamberMode]) -> tuple[ChamberMode, ...]:
    ordered = sorted(modes, key=lambda mode: mode.frequency_hz)
    groups: dict[str, int] = {}
    for mode in ordered:
        groups[mode.name] = groups.get(mode.name, 0) + 1
    seen: dict[str, int] = {}
    named = []
    for mode in ordered:
        if groups[mode.name] > 1:
            position = seen.get(mode.name, 0)
            seen[mode.name] = position + 1
            suffix = chr(ord("a") + position) if position < 26 else str(position + 1)
            named.append(replace(mode, name=f"{mode.name}-{suffix}"))
        else:
            named.append(mode)
    return tuple(named)


@dataclass(frozen=True, slots=True)
class NeutralPoint:
    """One point of the neutral stability curve.

    Attributes
    ----------
    frequency_hz : float
        Oscillation frequency.
    response : complex
        Burning-rate response ``R(i omega)`` that keeps the amplitude constant.
    time_lag : TimeLagParameters or None
        The ``n`` and ``tau`` giving that response; None when no ``n > 0`` does.
    """

    frequency_hz: float
    response: complex
    time_lag: TimeLagParameters | None


@dataclass(frozen=True, slots=True)
class NeutralCurve:
    """Neutral curve of one mode in the plane of interaction index and time lag.

    Attributes
    ----------
    mode : ChamberMode
        The mode with a constant burning rate.
    points : tuple of NeutralPoint
        Ordered by frequency. One solution of the equations, followed from one to the next.
    minimum_interaction_index, critical_time_lag_s : float or None
        Smallest ``n`` that can sustain the mode and its lag, sought between the
        points as well and among the other solutions. None when the mode is
        already unstable without a response, or no point has one.
    minimum_inside_range : bool or None
        False when the smallest ``n`` lies at an end of the curve, so that a
        wider range of frequencies may hold a smaller one.
    critical_frequency_hz : float or None
        Frequency at which the mode oscillates with that ``n``.
    """

    mode: ChamberMode
    points: tuple[NeutralPoint, ...]
    minimum_interaction_index: float | None
    critical_time_lag_s: float | None
    minimum_inside_range: bool | None = None
    critical_frequency_hz: float | None = None


@numeric_range_guard("chamber")
def neutral_curve(chamber: AcousticChamber, mode: ChamberMode, *, relative_span: float = 0.05,
                  points: int = 81) -> NeutralCurve:
    """Response needed to sustain one mode at each frequency around it [1]_.

    At a real frequency the dispersion relation is solved for ``R`` instead of
    ``s``. The result holds for every mechanism that follows the pressure at the
    flame; written as ``n (1 - exp(-i omega tau))`` it is the neutral curve of the
    sensitive time lag, which SP-194 Eq. (4.2.2-23) gives with a supplied damping
    factor.

    A flame over several planes has as many solutions at each frequency. The one that
    needs least at the frequency of the mode is followed. If another one needs less
    somewhere in the range, its ``n`` is lowered to zero with the lag held. It replaces
    the first one if the oscillation then becomes this mode, and is left to the curve of
    another mode otherwise. It happens to modes that need ``n`` above 2, because they are
    strongly damped or have a pressure node in the flame.

    Parameters
    ----------
    chamber : AcousticChamber
        With a nozzle.
    mode : ChamberMode
        A mode returned by :func:`chamber_modes` for this chamber with
        ``response=None``.
    relative_span : float, optional
        Half-width of the frequency range over the mode frequency, up to 0.3.
    points : int, optional
        Number of frequencies, 5 to 2001. Fewer are returned when the needed
        response grows without limit, as near a pressure node at the flame: the
        curve ends there.

    Returns
    -------
    NeutralCurve

    Raises
    ------
    ConvergenceError
        ``neutral_response_not_found`` when no response sustains the mode at its
        own frequency.

    References
    ----------
    .. [1] NASA-SP-194-1972. NASA SP-194, 1972, Sect. 4.2.2, pp. 178-182,
           https://ntrs.nasa.gov/citations/19720026079
    """
    if not isinstance(chamber, AcousticChamber) or chamber.nozzle_flow is None:
        raise DomainError("A neutral curve needs a chamber with combustion and a nozzle.", field="chamber")
    if not isinstance(mode, ChamberMode):
        raise DomainError("mode must be a ChamberMode.", field="mode")
    span = positive(relative_span, "relative_span")
    if span > 0.3:
        raise DomainError("relative_span must be at most 0.3.", field="relative_span")
    number = counting(points, "points", 5, 2001)
    family = _family_of(chamber, mode, 1.0 + span)
    frequencies = [mode.frequency_hz * (1.0 + span * (2.0 * index / (number - 1) - 1.0)) for index in range(number)]
    results = _follow_response(family, frequencies, number // 2, None)
    if not results:
        raise ConvergenceError("No response of the flame sustains this mode.", code="neutral_response_not_found",
                               field="mode", details={"name": mode.name, "frequency_hz": mode.frequency_hz})
    if mode.growth_rate_s >= 0.0 or all(point.time_lag is None for point in results):
        return NeutralCurve(mode, tuple(results), None, None)
    frequency, lowest, inside = _lowest_point(family, results)
    for _ in range(4):
        better = _other_solution(family, mode, frequencies, lowest.interaction_index)
        if better is None:
            break
        results = _follow_response(family, frequencies, *better)
        frequency, lowest, inside = _lowest_point(family, results, frequencies[better[0]])
        if not _belongs_to(family, mode, frequency, lowest):
            point = next(item for item in results if item.frequency_hz == frequencies[better[0]])
            assert point.time_lag is not None
            frequency, lowest, inside = point.frequency_hz, point.time_lag, False
    return NeutralCurve(mode, tuple(results), lowest.interaction_index, lowest.time_lag_s, inside, frequency)


def _follow_response(family: _Family, frequencies: Sequence[float], start: int, guess: complex | None) -> list[NeutralPoint]:
    """Response needed at each frequency, followed from one of them in both directions until it is lost."""
    found: dict[int, complex] = {}
    for direction in (range(start, len(frequencies)), range(start - 1, -1, -1)):
        response = found.get(start, guess)
        for index in direction:
            _freeze_velocities(family, frequencies[index])
            response = _required_response(family, 2j * pi * frequencies[index], response)
            if response is None:
                break
            found[index] = response
    return [NeutralPoint(frequencies[index], found[index], time_lag_parameters(found[index], frequencies[index])) for index in sorted(found)]


def _other_solution(family: _Family, mode: ChamberMode, frequencies: Sequence[float], largest: float) -> tuple[int, complex] | None:
    """Place and response of the solution that sustains this mode with the smallest interaction index, None if none needs less than ``largest``.

    The distance between the places that are tried doubles from the middle to both ends, because a weakly damped mode has all its solutions near its frequency.
    """
    middle, found = len(frequencies) // 2, []
    places, distance = {0, middle, len(frequencies) - 1}, 1
    while distance < middle:
        places |= {middle - distance, middle + distance}
        distance *= 2
    for place in sorted(places):
        for response in _responses_below(family, frequencies[place], (1.0 - 1.0e-6) * largest):
            lag = time_lag_parameters(response, frequencies[place])
            if lag is not None:
                found.append((lag.interaction_index, place, response, lag))
    for _, place, response, lag in sorted(found, key=lambda item: item[0]):
        if _belongs_to(family, mode, frequencies[place], lag):
            return place, response
    return None


def _responses_below(family: _Family, frequency_hz: float, largest: float) -> list[complex]:
    """Responses that sustain an oscillation at a frequency with an interaction index below ``largest``.

    They lie in the disc ``|R - n| < n`` around the largest index ``n``. The values of the dispersion function on its edge
    give the coefficients of its polynomial in ``z = 1 - R/n``. Eight values are enough where the terms of high order are
    negligible, as they are for a small index; otherwise more are taken.
    """
    _freeze_velocities(family, frequency_hz)
    s, count = 2j * pi * frequency_hz, 8
    while True:
        roots = [cmath.exp(2j * pi * k / count) for k in range(count)]
        values = [family.dispersion(s, family.quiet._replace(local=largest * (1.0 - root))) for root in roots]
        terms = [complex_sum(value * roots[-j * k % count] for k, value in enumerate(values)) / count for j in range(count)]
        size = max(map(abs, terms))
        if max(abs(terms[-1]), abs(terms[-2])) <= 1e-9 * size or count >= 256:
            break
        count *= 2
    while len(terms) > 1 and abs(terms[-1]) <= 1e-13 * size:
        terms.pop()
    left = list(terms)
    while len(left) > 1 and abs(left[0]) > abs(left[-1]):  # the same number of zeros in the disc, with a lower degree each time
        share = left[-1] / left[0].conjugate()
        left = [one - share * two.conjugate() for one, two in zip(left[:-1], left[:0:-1])]
    if len(left) <= 1:
        return []

    def polynomial(z: complex) -> complex:
        value = 0j
        for term in reversed(terms):
            value = value * z + term
        return value

    try:
        zeros = zeros_in_rectangle(polynomial, Rectangle(-1.001, 1.0013, -1.0007, 1.0009), maximum_evaluations=_RESPONSE_EVALUATIONS)
    except ConvergenceError:
        return []
    return [largest * (1.0 - zero.value) for zero in zeros if abs(zero.value) < 1.0]


def _belongs_to(family: _Family, mode: ChamberMode, frequency_hz: float, lag: TimeLagParameters) -> bool:
    """Whether the oscillation that a time lag sustains becomes this mode when the interaction index falls to zero."""
    own = complex(mode.growth_rate_s, 2.0 * pi * mode.frequency_hz)
    origin = _without_response(family, frequency_hz, lag, mode.frequency_hz)
    return origin is not None and abs(origin - own) < 1e-6 * abs(own)


def _without_response(family: _Family, frequency_hz: float, lag: TimeLagParameters, passive_hz: float) -> complex | None:
    """What the oscillation that a time lag sustains becomes when the interaction index falls to zero, None if it is lost on the way.

    ``passive_hz`` is the frequency at which the jet loss of absorbers is taken in the end.
    """
    s, index, step = 2j * pi * frequency_hz, lag.interaction_index, 0.05 * lag.interaction_index
    _freeze_velocities(family, frequency_hz)

    def moved_to(lower: float, start: complex) -> complex | None:
        def function(z: complex) -> complex:
            return family.dispersion(z, family.quiet._replace(local=lower * (1.0 - cmath.exp(-z * lag.time_lag_s))))

        found = refine_zero(function, start, 0.02 * abs(start))
        return found if found is not None and abs(found - start) <= 0.02 * abs(start) else None

    while index > 0.0:
        lower = max(index - step, 0.0)
        following = moved_to(lower, s)
        if following is None:
            step *= 0.5
            if step < 1e-4 * lag.interaction_index:
                return None
            continue
        s, index = following, lower
    _freeze_velocities(family, passive_hz)
    return moved_to(0.0, s)


def _lowest_point(family: _Family, points: Sequence[NeutralPoint], start_hz: float | None = None) -> tuple[float, TimeLagParameters, bool]:
    """Frequency and lag of the smallest interaction index, and whether the curve has points on both sides of it.

    With ``start_hz`` the curve is followed downward from there. The lowest point is improved between its neighbours, so that the
    result does not depend on their distance.
    """
    lags = {index: point.time_lag for index, point in enumerate(points) if point.time_lag is not None}
    lowest = min(lags, key=lambda index: lags[index].interaction_index)
    if start_hz is not None:
        here = next(index for index in lags if points[index].frequency_hz == start_hz)
        while (lowest := min((index for index in (here - 1, here, here + 1) if index in lags),
                             key=lambda index: lags[index].interaction_index)) != here:
            here = lowest
    if lowest - 1 not in lags or lowest + 1 not in lags:
        return points[lowest].frequency_hz, lags[lowest], False
    tried: dict[float, TimeLagParameters] = {}

    def needed(frequency: float) -> float:
        _freeze_velocities(family, frequency)
        response = _required_response(family, 2j * pi * frequency, points[lowest].response)
        lag = None if response is None else time_lag_parameters(response, frequency)
        if lag is None:
            return max(lags[lowest - 1].interaction_index, lags[lowest + 1].interaction_index)
        tried[frequency] = lag
        return lag.interaction_index

    low, high = points[lowest - 1].frequency_hz, points[lowest + 1].frequency_hz
    minimize_bounded(needed, low, high, 1.0e-3 * (high - low))
    tried[points[lowest].frequency_hz] = lags[lowest]
    frequency = min(tried, key=lambda place: tried[place].interaction_index)
    return frequency, tried[frequency], True


def _family_of(chamber: AcousticChamber, mode: ChamberMode, reach: float) -> _Family:
    """Dispersion relation that a mode belongs to, up to ``reach`` times its frequency."""
    if chamber.absorbers:
        return _Family(chamber, mode.tangential_order, range(1, _COUPLED_RADIAL_ORDERS + 1),
                       2.0 * pi * mode.frequency_hz * reach)
    return _Family(chamber, mode.tangential_order, (mode.radial_index,))


@numeric_range_guard("chamber")
def follow_mode(chamber: AcousticChamber, mode: ChamberMode, *,
                response: CombustionResponse | None = None) -> complex:
    """``s = alpha + i omega`` of a known mode after a small change of the chamber or the response.

    Newton's method starts at the mode and nothing is counted. It serves for
    sensitivities; after a change that moves modes past each other use
    :func:`chamber_modes`.

    Parameters
    ----------
    chamber : AcousticChamber
        The changed chamber.
    mode : ChamberMode
        A mode of multiplicity 1 from before the change.
    response : callable, optional
        The changed response, as for :func:`chamber_modes`.

    Returns
    -------
    complex

    Raises
    ------
    ConvergenceError
        If the mode moves by more than 2 % of its angular frequency, or not to
        one solution.
    """
    if not isinstance(chamber, AcousticChamber):
        raise DomainError("chamber must be an AcousticChamber.", field="chamber")
    if not isinstance(mode, ChamberMode) or mode.multiplicity != 1:
        raise DomainError("mode must be a ChamberMode of multiplicity 1.", field="mode")
    if response is not None and not callable(response):
        raise DomainError("response must be callable.", field="response")
    family = _family_of(chamber, mode, 1.02)
    drive = _Response(response, [plane.position_m for plane in chamber.combustion])
    start = complex(mode.growth_rate_s, 2.0 * pi * mode.frequency_hz)
    reach = 0.02 * start.imag
    if chamber.absorber_pressure_amplitude_pa > 0.0:
        _freeze_velocities(family, mode.frequency_hz)
        found: complex | None = _tie_velocities(family, drive, start, list(family.velocities), 1)
    else:
        found = refine_zero(lambda s: family.dispersion(s, drive(s)), start, reach)
    if found is None or abs(found - start) > reach:
        raise ConvergenceError("The mode was lost.", code="mode_lost", field="mode",
                               details={"name": mode.name, "frequency_hz": mode.frequency_hz})
    return found


def _required_response(family: _Family, s: complex, guess: complex | None) -> complex | None:
    """Root ``R`` of the dispersion function at fixed ``s``; None when none lies near the starting point.

    The secant method follows the root from the neighbouring frequency. The
    function is a polynomial in ``R`` whose degree grows with the number of
    combustion planes and transverse patterns, so the iteration can settle at a
    minimum of its magnitude, far from any physical value. In that case all
    roots of a square around the starting point are found and the nearest one
    is taken: the smallest response at the first frequency, the continuation of
    the curve at the others. A root far from the starting point is kept only if
    no other lies between.
    """
    def function(value: complex) -> complex:
        return family.dispersion(s, family.quiet._replace(local=value))

    centre = 0j if guess is None else guess
    found = _secant(function, centre, 1.0 if guess is None else 0.01)
    windows: tuple[float, ...] = _RESPONSE_WINDOWS
    if abs(centre) > _RESPONSE_LIMIT:
        return found
    if found is not None:
        nearer = [width for width in _RESPONSE_WINDOWS if width < abs(found - centre)]
        if len(nearer) < 3:
            return found
        windows = (nearer[-1],)
    for half_width in windows:
        square = Rectangle(centre.real - half_width, centre.real + half_width,
                           centre.imag - half_width, centre.imag + half_width)
        try:
            zeros = zeros_in_rectangle(function, square, maximum_evaluations=_RESPONSE_EVALUATIONS)
        except ConvergenceError:
            continue  # a root on the edge of this square, or more of them than the budget separates
        if zeros:
            return min((zero.value for zero in zeros), key=lambda value: abs(value - centre))
    return found


def _secant(function: Callable[[complex], complex], start: complex, step: float) -> complex | None:
    """Root that the secant method reaches from ``start``; None when it does not settle."""
    first, second = start, start + step
    value_1, value_2 = function(first), function(second)
    for _ in range(60):
        if value_2 == 0:
            return second
        if value_2 == value_1:
            return None
        following = second - value_2 * (second - first) / (value_2 - value_1)
        first, value_1 = second, value_2
        second, value_2 = following, function(following)
        if abs(second - first) < 1e-11 * (1.0 + abs(second)):
            return second
    return None
