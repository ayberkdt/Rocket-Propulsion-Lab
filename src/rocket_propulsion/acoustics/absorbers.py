"""Acoustic impedance of Helmholtz and quarter-wave absorbers, with viscous and jet losses.

An absorber opening in the chamber wall answers the wall pressure ``p'`` with
an orifice velocity ``u'``. Its impedance ``Z = p'/u'`` decides how much a
chamber mode is damped and how far it is shifted. SP-194 gives the resonance
frequency of the lossless resonator [1]_, which is in
:mod:`rocket_propulsion.thermochemistry.combustion_instability`; this module
adds the complete complex impedance, so that
:mod:`rocket_propulsion.acoustics.chamber_modes` can place the absorber in the
chamber eigenvalue problem.

*Viscous and thermal losses.* Plane waves in a circular tube of radius ``a``
that is short against the wavelength in the radial direction obey the low
reduced frequency solution of Zwikker and Kosten [2]_ [3]_::

    z = s rho / (1 - f(k)),            k   = a sqrt(s rho / mu)
    y = s/(rho c^2) [1 + (gamma - 1) f(k sqrt(Pr))],   f(k) = 2 I_1(k)/(k I_0(k))

``z`` is the series impedance and ``y`` the shunt admittance per unit length.
It contains the Poiseuille resistance (small ``k``), the Stokes-layer
resistance and added mass (large ``k``) and everything between. A closed tube
of length ``l`` has ``Z = z / (G tanh(G l))`` with ``G^2 = z y``; an orifice
that is short against the wavelength has ``Z = z l``.

*Jet losses at finite amplitude.* Flow leaving a sharp aperture loses its
dynamic head, ``dp = K rho |u| u / 2``. For ``u = u_hat cos(omega t)`` the
fundamental of ``|cos| cos`` is ``8/(3 pi)``, so the equivalent linear
resistance is ``4 K rho u_hat/(3 pi)`` (the Ingard-Ising and Zinn describing
function [4]_ [5]_). It grows with the oscillation, which is why absorbers are
tuned at a stated pressure amplitude.

*End corrections.* The oscillating mass outside the aperture is stated by the
caller as ``end_correction_m``, for example
:func:`rocket_propulsion.thermochemistry.combustion_instability.orifice_effective_length`
minus the orifice length. It covers the flow on the scale of one aperture;
the wider near field of an absorber slot is computed by the chamber solver and
must not be added here.

References
----------
.. [1] NASA-SP-194-1972. D. T. Harrje and F. H. Reardon (eds.), NASA SP-194,
       1972, Sect. 8.3, https://ntrs.nasa.gov/citations/19720026079
.. [2] ZWIKKER-KOSTEN-1949. C. Zwikker and C. W. Kosten, "Sound Absorbing
       Materials", Elsevier, 1949 (bibliographic citation).
.. [3] TIJDEMAN-1975. H. Tijdeman, "On the Propagation of Sound Waves in
       Cylindrical Tubes", J. Sound and Vibration 39(1), 1-33, 1975
       (bibliographic citation).
.. [4] INGARD-ISING-1967. U. Ingard and H. Ising, "Acoustic Nonlinearity of an
       Orifice", J. Acoustical Society of America 42(1), 6-17, 1967
       (bibliographic citation).
.. [5] ZINN-1970. B. T. Zinn, "A Theoretical Study of Non-Linear Damping by
       Helmholtz Resonators", J. Sound and Vibration 13(3), 347-356, 1970
       (bibliographic citation).
"""

from __future__ import annotations

import cmath
from dataclasses import dataclass
from math import pi, sqrt

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.metadata import ModelMetadata
from rocket_propulsion.core.validation import numeric_range_guard

from ._checks import counting, laplace, nonnegative, positive

__all__ = [
    "ABSORBER_METADATA",
    "AbsorberRing",
    "AbsorberState",
    "CavityGas",
    "HelmholtzResonator",
    "QuarterWaveTube",
    "bessel_ratio",
]

ABSORBER_METADATA = ModelMetadata(
    model="Helmholtz and quarter-wave absorber impedance", version="1.0",
    assumptions=(
        "Circular aperture or tube; plane waves along it (low reduced frequency solution)",
        "Cavity of a Helmholtz resonator compresses isentropically and uniformly",
        "Jet loss K rho |u| u / 2 replaced by its fundamental, 4 K rho u/(3 pi)",
        "No steady flow through the aperture",
    ),
    units={"impedance": "Pa s/m", "frequency": "Hz", "velocity": "m/s"},
    references=("NASA-SP-194-1972", "ZWIKKER-KOSTEN-1949", "ZINN-1970"),
)


def bessel_ratio(z: complex) -> complex:
    """``I_1(z)/I_0(z)`` for complex ``z`` with a non-negative real part.

    The continued fraction ``1/(2/z + 1/(4/z + 1/(6/z + ...)))`` of the
    three-term recurrence [1]_, evaluated backwards from a depth above
    ``|z|``; for ``|z| > 60`` and ``Re z > 12`` the asymptotic quotient [2]_,
    whose first omitted term and omitted ``exp(-2 z)`` are below 1e-10.

    Parameters
    ----------
    z : complex
        Argument, ``Re z >= 0``.

    Returns
    -------
    complex

    References
    ----------
    .. [1] DLMF-10-BESSEL. NIST DLMF Sect. 10.33, https://dlmf.nist.gov/10.33
    .. [2] DLMF-10-BESSEL. NIST DLMF Eq. 10.40.1, https://dlmf.nist.gov/10.40
    """
    value = complex(z)
    if not cmath.isfinite(value) or value.real < 0.0:
        raise DomainError("z must be finite with a non-negative real part.", field="z")
    size = abs(value)
    if size > 60.0 and value.real > 12.0:
        w = 1.0 / value
        return 1.0 - w * (0.5 + w * (0.125 + w * (0.125 + w * (25.0 / 128.0 + w * 13.0 / 32.0))))
    ratio = 0j
    for k in range(int(size) + 40, 0, -1):
        ratio = value / (2.0 * k + value * ratio)
    return ratio


@dataclass(frozen=True, slots=True)
class CavityGas:
    """Gas inside an absorber; it is usually cooler than the chamber gas.

    Attributes
    ----------
    density_kg_m3, sound_speed_m_s, gamma : float
        State of the cavity gas.
    dynamic_viscosity_pa_s, prandtl_number : float
        Transport properties for the wall losses.
    """

    density_kg_m3: float
    sound_speed_m_s: float
    gamma: float
    dynamic_viscosity_pa_s: float
    prandtl_number: float

    def __post_init__(self) -> None:
        for name in ("density_kg_m3", "sound_speed_m_s", "gamma", "dynamic_viscosity_pa_s",
                     "prandtl_number"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        if self.gamma <= 1.0:
            raise DomainError("gamma must exceed 1.", field="gamma")

    def viscous_function(self, radius_m: float, s: complex, prandtl: float = 1.0) -> complex:
        """``f(k) = 2 I_1(k)/(k I_0(k))`` with ``k = a sqrt(s rho Pr/mu)`` [1]_.

        References
        ----------
        .. [1] TIJDEMAN-1975. H. Tijdeman, J. Sound and Vibration 39(1), 1975
               (bibliographic citation).
        """
        k = radius_m * cmath.sqrt(s * self.density_kg_m3 * prandtl / self.dynamic_viscosity_pa_s)
        return 2.0 * bessel_ratio(k) / k


class _Aperture:
    """Amplitude solution shared by both absorber types."""

    __slots__ = ()

    gas: CavityGas
    loss_coefficient: float

    def _linear_quotient(self, s: complex) -> tuple[complex, complex]:
        """Numerator and denominator of the small-amplitude impedance, both free of poles."""
        raise NotImplementedError

    def jet_resistance(self, velocity_amplitude_m_s: float) -> float:
        """Equivalent linear resistance of the jets, ``4 K rho u/(3 pi)``, in Pa s/m."""
        return 4.0 * self.loss_coefficient * self.gas.density_kg_m3 * velocity_amplitude_m_s / (3.0 * pi)

    def impedance_quotient(self, s: complex, velocity_amplitude_m_s: float = 0.0) -> tuple[complex, complex]:
        """``(N, D)`` with ``Z = N/D`` and neither having a pole for ``s != 0``.

        The chamber solver multiplies its dispersion relation by ``D`` so that a
        count of zeros by the argument principle is not disturbed by the
        resonances of the absorber itself.
        """
        value = laplace(s)
        amplitude = nonnegative(velocity_amplitude_m_s, "velocity_amplitude_m_s")
        numerator, denominator = self._linear_quotient(value)
        return numerator + self.jet_resistance(amplitude) * denominator, denominator

    @numeric_range_guard("s")
    def impedance(self, s: complex, velocity_amplitude_m_s: float = 0.0) -> complex:
        """``Z = p'/u'`` at the aperture, in Pa s/m.

        Parameters
        ----------
        s : complex
            ``alpha + i omega`` in 1/s.
        velocity_amplitude_m_s : float, optional
            Amplitude of the aperture velocity for the jet loss; 0 is the
            small-amplitude limit.

        Returns
        -------
        complex
        """
        numerator, denominator = self.impedance_quotient(s, velocity_amplitude_m_s)
        if denominator == 0:
            raise DomainError("The absorber is at an antiresonance; the impedance is infinite.",
                              code="antiresonance", field="s")
        return numerator / denominator

    @numeric_range_guard("pressure_amplitude_pa")
    def velocity_amplitude(self, frequency_hz: float, pressure_amplitude_pa: float) -> float:
        """Aperture velocity amplitude ``u`` with ``|Z(i omega, u)| u = |p'|`` [1]_.

        The steady oscillation of the stated frequency is used also for a
        growing or decaying mode. Its linear resistance is not negative, so
        ``|Z| u`` increases with ``u`` and the root is unique; it is bisected.

        References
        ----------
        .. [1] ZINN-1970. B. T. Zinn, J. Sound and Vibration 13(3), 1970
               (bibliographic citation).
        """
        s = 2j * pi * positive(frequency_hz, "frequency_hz")
        pressure = nonnegative(pressure_amplitude_pa, "pressure_amplitude_pa")
        numerator, denominator = self._linear_quotient(s)
        if pressure == 0.0 or denominator == 0:
            return 0.0
        linear = numerator / denominator
        slope = self.jet_resistance(1.0)
        if slope == 0.0:
            return pressure / abs(linear)
        lower, upper = 0.0, sqrt(pressure / slope)
        for _ in range(200):
            middle = 0.5 * (lower + upper)
            if middle in (lower, upper) or upper - lower <= 1e-14 * upper:
                return middle
            if abs(linear + slope * middle) * middle < pressure:
                lower = middle
            else:
                upper = middle
        raise ConvergenceError("The aperture velocity did not converge.", field="pressure_amplitude_pa")


@dataclass(frozen=True, slots=True)
class HelmholtzResonator(_Aperture):
    """Orifice of circular section in front of a closed cavity [1]_.

    ``Z = z (l + delta) + rho c^2 A_o/(V s)`` plus the jet resistance.

    Attributes
    ----------
    orifice_diameter_m, orifice_length_m : float
        ``d_o`` and ``l_o``.
    cavity_volume_m3 : float
        ``V``.
    end_correction_m : float
        Total added length ``delta`` of both ends on the scale of the orifice.
    loss_coefficient : float
        ``K`` of the steady loss ``K rho u^2/2``; 0 leaves only the wall losses.
    gas : CavityGas
        Gas in the orifice and the cavity.

    References
    ----------
    .. [1] NASA-SP-194-1972. NASA SP-194, 1972, Eqs. (8.3.1-1a)-(8.3.1-2), p.
           401, https://ntrs.nasa.gov/citations/19720026079
    """

    orifice_diameter_m: float
    orifice_length_m: float
    cavity_volume_m3: float
    end_correction_m: float
    loss_coefficient: float
    gas: CavityGas

    def __post_init__(self) -> None:
        for name in ("orifice_diameter_m", "cavity_volume_m3"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        for name in ("orifice_length_m", "end_correction_m", "loss_coefficient"):
            object.__setattr__(self, name, nonnegative(getattr(self, name), name))
        if self.orifice_length_m + self.end_correction_m <= 0.0:
            raise DomainError("The orifice needs a length or an end correction.",
                              field="orifice_length_m")
        if not isinstance(self.gas, CavityGas):
            raise DomainError("gas must be a CavityGas.", field="gas")

    @property
    def aperture_area_m2(self) -> float:
        """``A_o = pi d_o^2/4``."""
        return 0.25 * pi * self.orifice_diameter_m ** 2

    @property
    def lossless_frequency_hz(self) -> float:
        """``c sqrt(A_o/((l_o + delta) V))/(2 pi)``, SP-194 Eq. (8.3.1-2)."""
        length = self.orifice_length_m + self.end_correction_m
        return self.gas.sound_speed_m_s * sqrt(
            self.aperture_area_m2 / (length * self.cavity_volume_m3)) / (2.0 * pi)

    def _linear_quotient(self, s: complex) -> tuple[complex, complex]:
        gas = self.gas
        friction = gas.viscous_function(0.5 * self.orifice_diameter_m, s)
        series = s * gas.density_kg_m3 / (1.0 - friction)
        stiffness = gas.density_kg_m3 * gas.sound_speed_m_s ** 2 * self.aperture_area_m2 / self.cavity_volume_m3
        return s * series * (self.orifice_length_m + self.end_correction_m) + stiffness, s


@dataclass(frozen=True, slots=True)
class QuarterWaveTube(_Aperture):
    """Tube of circular section, closed at the far end.

    ``Z = z/(G tanh(G l)) + z delta`` plus the jet resistance. In the limit
    of no losses the resonance is ``c/(4 (l + delta))`` to first order in
    ``delta/l``.

    Attributes
    ----------
    diameter_m, length_m : float
        Tube bore and depth.
    end_correction_m : float
        Added length at the mouth on the scale of the bore.
    loss_coefficient : float
        ``K`` of the jet loss at the mouth.
    gas : CavityGas
        Gas in the tube.
    """

    diameter_m: float
    length_m: float
    end_correction_m: float
    loss_coefficient: float
    gas: CavityGas

    def __post_init__(self) -> None:
        for name in ("diameter_m", "length_m"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        for name in ("end_correction_m", "loss_coefficient"):
            object.__setattr__(self, name, nonnegative(getattr(self, name), name))
        if not isinstance(self.gas, CavityGas):
            raise DomainError("gas must be a CavityGas.", field="gas")

    @property
    def aperture_area_m2(self) -> float:
        """Cross-section of the tube."""
        return 0.25 * pi * self.diameter_m ** 2

    @property
    def lossless_frequency_hz(self) -> float:
        """``c/(4 (l + delta))``."""
        return self.gas.sound_speed_m_s / (4.0 * (self.length_m + self.end_correction_m))

    def _linear_quotient(self, s: complex) -> tuple[complex, complex]:
        gas = self.gas
        radius = 0.5 * self.diameter_m
        series = s * gas.density_kg_m3 / (1.0 - gas.viscous_function(radius, s))
        shunt = s / (gas.density_kg_m3 * gas.sound_speed_m_s ** 2) * (
            1.0 + (gas.gamma - 1.0) * gas.viscous_function(radius, s, gas.prandtl_number))
        # Z = z cosh(G l)/(G sinh(G l)): even in G, so the branch of the root is irrelevant.
        root = cmath.sqrt(series * shunt)
        argument = root * self.length_m
        denominator = root * cmath.sinh(argument)
        return series * (cmath.cosh(argument) + self.end_correction_m * denominator), denominator


@dataclass(frozen=True, slots=True)
class AbsorberState:
    """An absorber at the wall pressure amplitude it actually sees.

    Attributes
    ----------
    impedance_pa_s_m : complex
        ``Z`` including the jet resistance.
    velocity_amplitude_m_s : float
        Aperture velocity amplitude.
    absorption_coefficient : float
        Fraction ``4 r/((1 + r)^2 + x^2)`` of a plane wave absorbed at normal
        incidence by a wall of these absorbers with the stated open-area
        fraction, where ``r + i x`` is the surface impedance over the
        characteristic impedance of the chamber gas.
    """

    impedance_pa_s_m: complex
    velocity_amplitude_m_s: float
    absorption_coefficient: float


@dataclass(frozen=True, slots=True)
class AbsorberRing:
    """Equal absorbers around the circumference, opening through one annular slot.

    Attributes
    ----------
    absorber : HelmholtzResonator or QuarterWaveTube
        One absorber.
    count : int
        Number ``N`` of absorbers, equally spaced.
    axial_position_m : float
        Distance of the slot centre from the injector face.
    slot_width_m : float
        Axial width over which the apertures open.
    """

    absorber: HelmholtzResonator | QuarterWaveTube
    count: int
    axial_position_m: float
    slot_width_m: float

    def __post_init__(self) -> None:
        if not isinstance(self.absorber, (HelmholtzResonator, QuarterWaveTube)):
            raise DomainError("absorber must be a HelmholtzResonator or a QuarterWaveTube.",
                              field="absorber")
        object.__setattr__(self, "count", counting(self.count, "count", 1, 10000))
        object.__setattr__(self, "slot_width_m", positive(self.slot_width_m, "slot_width_m"))
        object.__setattr__(self, "axial_position_m",
                           positive(self.axial_position_m, "axial_position_m"))
        if self.axial_position_m < 0.5 * self.slot_width_m * (1.0 - 1e-12):
            raise DomainError("The slot starts behind the injector face.", field="axial_position_m")

    def open_area_fraction(self, chamber_radius_m: float) -> float:
        """Aperture area over the slot area ``2 pi R w``; must not exceed 1."""
        fraction = self.count * self.absorber.aperture_area_m2 / (
            2.0 * pi * positive(chamber_radius_m, "chamber_radius_m") * self.slot_width_m)
        if fraction > 1.0 + 1e-9:
            raise DomainError("The apertures do not fit in the slot.", field="count",
                              details={"open_area_fraction": fraction})
        return min(fraction, 1.0)

    @numeric_range_guard("frequency_hz")
    def state(self, *, frequency_hz: float, pressure_amplitude_pa: float, chamber_radius_m: float,
              chamber_impedance_pa_s_m: float) -> AbsorberState:
        """Impedance, velocity and absorption coefficient at one steady amplitude.

        Parameters
        ----------
        frequency_hz : float
        pressure_amplitude_pa : float
            Wall pressure amplitude at the ring.
        chamber_radius_m : float
        chamber_impedance_pa_s_m : float
            ``rho c`` of the chamber gas.

        Returns
        -------
        AbsorberState
        """
        reference = positive(chamber_impedance_pa_s_m, "chamber_impedance_pa_s_m")
        velocity = self.absorber.velocity_amplitude(frequency_hz, pressure_amplitude_pa)
        impedance = self.absorber.impedance(2j * pi * frequency_hz, velocity)
        surface = impedance / (self.open_area_fraction(chamber_radius_m) * reference)
        absorbed = 4.0 * surface.real / ((1.0 + surface.real) ** 2 + surface.imag ** 2)
        return AbsorberState(impedance, velocity, absorbed)
