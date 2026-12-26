"""Gas injected from a dome through short annuli: how its flow follows the pressure in the chamber.

The hydrogen of a coaxial injector leaves a dome behind the face plate, enters a short annulus and is metered at its end. The passage is much shorter than a wavelength, so it acts by its inertia, and the dome is
small enough that its pressure moves. Feiler and Heidmann [1]_ put these pieces together to explain why engines with hydrogen and oxygen become unstable when the hydrogen gets cold: a dense gas needs little
pressure drop, and the smaller the drop, the stronger the flow follows the chamber. For small changes ``~ exp(s t)`` of a real gas with density ``rho`` and sound speed ``a``::

    dome             V s p_1'/a^2 = -m'                                    constant supply
    entrance         m'/m = p_1'/(2 rho a^2) + (p_1' - p_b')/(2 dp_1)
    annulus          p_b' - p_2' = s (L/A) m'
    metering end     m'/m = p_2'/(2 rho a^2) + (p_2' - p_c')/(2 dp_2)

    m'/p_c' = -m/Z(s),   Z = 2 dp_2 + e_2 (2 dp_1 + s (L/A) m) + e_1 e_2 m a^2/(V s),   e_k = 1 + dp_k/(rho a^2)

``Z`` vanishes at the resonance of dome and annulus, a Helmholtz resonator: below it the dome holds the flow, above it the inertia does.

A flow in step with the pressure damps when it burns at once, because less is injected when the pressure is high. Burning later by about half a period turns the damping into driving.

Limits: all elements see the same pressure and the dome has one pressure, which a transverse mode of the chamber does not guarantee; small Mach number in the annulus; a constant supply to the dome.

References
----------
.. [1] NASA-TN-D-4040-FEILER-HEIDMANN-1967. C. E. Feiler and M. F. Heidmann, "Dynamic Response of Gaseous-Hydrogen Flow System and Its Application to High-Frequency Combustion Instability", NASA TN D-4040, 1967,
       Eqs. (5)-(19), https://ntrs.nasa.gov/citations/19670019411
"""

from __future__ import annotations

import cmath
from dataclasses import dataclass

from rocket_propulsion.acoustics.combustion_response import InjectionStream
from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.validation import numeric_range_guard

from ._checks import positive

__all__ = ["GasDome"]


@dataclass(frozen=True, slots=True)
class GasDome:
    """Equal gas elements fed from one dome [1]_.

    Attributes
    ----------
    volume_m3 : float
        Dome of all elements.
    entrance_area_m2, exit_area_m2 : float
        Sections of all annuli at their entrance and of all metering ends.
    inertia_per_m : float
        ``L/A`` of all annuli in parallel: the sum of length over section along the passage.
    density_kg_m3, sound_speed_m_s : float
        Gas in the injector.
    mass_flow_kg_s : float
    entrance_drop_pa, exit_drop_pa : float, optional
        Pressure drops; ``(m/A)^2/(2 rho)`` unless stated.

    References
    ----------
    .. [1] NASA-TN-D-4040-FEILER-HEIDMANN-1967. NASA TN D-4040, 1967, https://ntrs.nasa.gov/citations/19670019411
    """

    volume_m3: float
    entrance_area_m2: float
    exit_area_m2: float
    inertia_per_m: float
    density_kg_m3: float
    sound_speed_m_s: float
    mass_flow_kg_s: float
    entrance_drop_pa: float | None = None
    exit_drop_pa: float | None = None

    def __post_init__(self) -> None:
        for name in ("volume_m3", "entrance_area_m2", "exit_area_m2", "inertia_per_m", "density_kg_m3", "sound_speed_m_s", "mass_flow_kg_s"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        for name, area in (("entrance_drop_pa", self.entrance_area_m2), ("exit_drop_pa", self.exit_area_m2)):
            given = getattr(self, name)
            object.__setattr__(self, name, (self.mass_flow_kg_s / area) ** 2 / (2.0 * self.density_kg_m3) if given is None else positive(given, name))

    def impedance(self, s: complex) -> complex:
        """``Z(s)`` in Pa: relative flow over the chamber pressure is ``-1/Z``."""
        value = complex(s)
        if not cmath.isfinite(value) or value == 0:
            raise DomainError("s must be finite and nonzero.", field="s")
        first, second = self.entrance_drop_pa or 0.0, self.exit_drop_pa or 0.0
        stiffness = self.density_kg_m3 * self.sound_speed_m_s ** 2
        one, two = 1.0 + first / stiffness, 1.0 + second / stiffness
        return (2.0 * second + two * (2.0 * first + value * self.inertia_per_m * self.mass_flow_kg_s)
                + one * two * self.mass_flow_kg_s * self.sound_speed_m_s ** 2 / (self.volume_m3 * value))

    @property
    def resonance_hz(self) -> float:
        """Frequency at which the mass of the annulus swings on the gas of the dome, without losses."""
        return self.sound_speed_m_s / (2.0 * cmath.pi * (self.volume_m3 * self.inertia_per_m) ** 0.5)

    @numeric_range_guard("s")
    def admittance(self, s: complex, *, total_mass_flow_kg_s: float, chamber_pressure_pa: float) -> complex:
        """Injection admittance ``G(s) = -(p_c/m)(m_i'/p')``, positive real when the flow falls as the chamber pressure rises."""
        impedance = self.impedance(s)
        if impedance == 0:
            raise DomainError("The injector is at its resonance; its admittance is infinite.", code="resonance", field="s")
        return self.mass_flow_kg_s / positive(total_mass_flow_kg_s, "total_mass_flow_kg_s") * positive(chamber_pressure_pa, "chamber_pressure_pa") / impedance

    def stream(self, *, total_mass_flow_kg_s: float, chamber_pressure_pa: float, time_lag_s: float, axial_velocity_m_s: float | None = None) -> InjectionStream:
        """The injector as a stream of the chamber model, with the time from injection to burning."""
        total, pressure = positive(total_mass_flow_kg_s, "total_mass_flow_kg_s"), positive(chamber_pressure_pa, "chamber_pressure_pa")
        return InjectionStream(lambda s: self.admittance(s, total_mass_flow_kg_s=total, chamber_pressure_pa=pressure), time_lag_s, lambda s: s * self.impedance(s), axial_velocity_m_s)
