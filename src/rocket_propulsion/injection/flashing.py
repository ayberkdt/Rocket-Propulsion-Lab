"""Injection of a liquid that boils in the orifice, such as self-pressurised nitrous oxide.

When the chamber pressure is below the vapor pressure of the propellant,
``Cd A sqrt(2 rho dp)`` overestimates the flow and misses that the orifice
chokes. Three mass fluxes are computed from the real-fluid equation of state,
for a liquid at ``(p_1, T_1)`` discharging to ``p_2``:

* single-phase incompressible, ``G_SPI = sqrt(2 rho_1 (p_1 - p_2))``: no
  vapor forms in the short residence time;
* homogeneous equilibrium, ``G_HEM = rho(s_1, p) sqrt(2 (h_1 - h(s_1, p)))``:
  liquid and vapor share velocity and temperature. Its maximum over ``p``
  is the critical flux; below that pressure the flux is constant;
* nonhomogeneous nonequilibrium of Dyer et al. [1]_ in Solomon's corrected
  form [2]_, a weighting by the ratio of bubble growth and residence times::

      G = (kappa G_SPI + G_HEM)/(1 + kappa),
      kappa = sqrt((p_1 - p_2)/(p_v - p_2))

One experiment bounds the use: saturated nitrous oxide at about 45 bar through
a hole of 1.5 mm and ``L/d = 2.7`` [3]_. The measured critical flow is 45.4 +- 5.0
g/s; with the discharge coefficient of 0.9 found with water the equilibrium
model gives 43.4 g/s. It chokes too early, at a pressure drop of 12.2 bar against
the measured 17.0 bar. The authors report errors of 12.5 % for the equilibrium
model and mostly below 10 % for the nonequilibrium one. Here the nonequilibrium
flow passes the measured critical flow at a drop of 6.3 bar and is 40 % above it at
17 bar. For a saturated liquid the equilibrium flow is therefore the better
estimate, and the nonequilibrium flow an upper one.

Limits: liquid at the inlet; one-dimensional isentropic expansion with all
losses in one discharge coefficient; no dependence on ``L/d``, surface
finish or dissolved gas, which shift the onset of boiling; the
nonequilibrium flux has no maximum of its own, so it keeps rising after the
real flow has choked.

References
----------
.. [1] DYER-2007. J. Dyer, G. Zilliac, A. Sadhwani, A. Karabeyoglu and B.
       Cantwell, "Modeling Feed System Flow Physics for Self Pressurizing
       Propellants", AIAA 2007-5702, 2007 (bibliographic citation).
.. [2] MIT-ROCKET-TEAM-INJECTOR. MIT Rocket Team, "Modeling" (states both
       forms and Solomon's correction),
       https://wikis.mit.edu/confluence/display/RocketTeam/Modeling
.. [3] AEROSPACE-2021-N2O. Aerospace 8(11), 317, 2021,
       https://www.mdpi.com/2226-4310/8/11/317
"""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.metadata import ModelMetadata, ValidityRange, WarningMessage
from rocket_propulsion.core.validation import numeric_range_guard
from rocket_propulsion.thermodynamics.real_fluids import RealFluid

from ._checks import at_most, counting, positive

__all__ = ["FLASHING_METADATA", "CriticalFlow", "FlashingFlow", "FlashingInjector", "FluxPoint"]

FLASHING_METADATA = ModelMetadata(
    model="flashing orifice flow: incompressible, equilibrium and nonequilibrium", version="1.0",
    assumptions=(
        "Liquid inlet, one-dimensional isentropic expansion",
        "Homogeneous equilibrium: equal phase velocities and temperatures",
        "Dyer weighting of the incompressible and the equilibrium flux",
        "One discharge coefficient for all losses; no influence of L/d or surface finish",
    ),
    units={"mass_flux": "kg/(m^2 s)", "pressure": "Pa", "temperature": "K"},
    validity=(ValidityRange("discharge_coefficient", 0.0, 1.0, "1", inclusive_minimum=False),),
    references=("DYER-2007", "AEROSPACE-2021-N2O"),
)


@dataclass(frozen=True, slots=True)
class CriticalFlow:
    """Choking point of the homogeneous equilibrium expansion.

    Attributes
    ----------
    mass_flux_kg_m2_s : float
        Largest flux of the isentrope.
    pressure_pa, temperature_k, vapor_quality : float
        State at that point.
    flash_pressure_pa : float
        Pressure at which the isentrope reaches the saturated liquid.
    """

    mass_flux_kg_m2_s: float
    pressure_pa: float
    temperature_k: float
    vapor_quality: float
    flash_pressure_pa: float


@dataclass(frozen=True, slots=True)
class FlashingFlow:
    """Mass fluxes and flows at one downstream pressure.

    Attributes
    ----------
    incompressible_flux_kg_m2_s, equilibrium_flux_kg_m2_s, nonequilibrium_flux_kg_m2_s : float
        Ideal fluxes, before the discharge coefficient.
    nonequilibrium_parameter : float or None
        ``kappa``; None when the liquid does not flash (``p_2 >= p_v``).
    choked : bool
        True when ``p_2`` is below the equilibrium critical pressure.
    exit_quality : float
        Equilibrium vapor mass fraction at the exit or critical section.
    incompressible_flow_kg_s, equilibrium_flow_kg_s, nonequilibrium_flow_kg_s : float
        ``Cd A G`` of each model.
    chamber_pressure_sensitivity : float
        ``-(p_2/mdot) d mdot/d p_2`` of the nonequilibrium flow.
    equilibrium_pressure_sensitivity : float
        The same of the equilibrium flow: 0 when it is choked, because a choked
        hole does not feel the chamber.
    warnings : tuple of WarningMessage
    """

    incompressible_flux_kg_m2_s: float
    equilibrium_flux_kg_m2_s: float
    nonequilibrium_flux_kg_m2_s: float
    nonequilibrium_parameter: float | None
    choked: bool
    exit_quality: float
    incompressible_flow_kg_s: float
    equilibrium_flow_kg_s: float
    nonequilibrium_flow_kg_s: float
    chamber_pressure_sensitivity: float
    equilibrium_pressure_sensitivity: float
    warnings: tuple[WarningMessage, ...]


@dataclass(frozen=True, slots=True)
class FluxPoint:
    """Ideal fluxes of the three models at one downstream pressure.

    Attributes
    ----------
    chamber_pressure_pa : float
    incompressible_flux_kg_m2_s, equilibrium_flux_kg_m2_s, nonequilibrium_flux_kg_m2_s : float
    """

    chamber_pressure_pa: float
    incompressible_flux_kg_m2_s: float
    equilibrium_flux_kg_m2_s: float
    nonequilibrium_flux_kg_m2_s: float


class FlashingInjector:
    """Orifice fed with a liquid close to its boiling point.

    Parameters
    ----------
    fluid : RealFluid
        For example :func:`rocket_propulsion.injection.nitrous_oxide.nitrous_oxide` or
        ``reference_fluid("oxygen")``.
    upstream_pressure_pa : float
        ``p_1``, above the pressure at the triple point and below critical.
    upstream_temperature_k : float, optional
        ``T_1`` of a subcooled liquid; the saturated liquid at ``p_1`` when
        omitted.
    area_m2 : float
        Total hole area.
    discharge_coefficient : float
        ``Cd`` in (0, 1], for example measured with water.

    Attributes
    ----------
    density_kg_m3, vapor_pressure_pa, temperature_k : float
        Inlet state.
    critical : CriticalFlow

    References
    ----------
    .. [1] DYER-2007. AIAA 2007-5702, 2007 (bibliographic citation).
    """

    @numeric_range_guard("upstream_pressure_pa")
    def __init__(self, fluid: RealFluid, *, upstream_pressure_pa: float, area_m2: float,
                 discharge_coefficient: float, upstream_temperature_k: float | None = None) -> None:
        if not isinstance(fluid, RealFluid):
            raise DomainError("fluid must be a RealFluid.", field="fluid")
        self.fluid = fluid
        self.upstream_pressure_pa = positive(upstream_pressure_pa, "upstream_pressure_pa")
        self.area_m2 = positive(area_m2, "area_m2")
        self.discharge_coefficient = at_most(discharge_coefficient, "discharge_coefficient", 1.0)
        model = fluid.model
        if upstream_temperature_k is None:
            if self.upstream_pressure_pa >= 0.995 * model.p_crit_pa:
                raise DomainError("A saturated inlet needs a pressure below the critical point.",
                                  field="upstream_pressure_pa")
            state = fluid.saturation_p(self.upstream_pressure_pa).liquid
            self.vapor_pressure_pa = self.upstream_pressure_pa
        else:
            temperature = positive(upstream_temperature_k, "upstream_temperature_k")
            if temperature >= 0.995 * model.t_crit_k:
                raise DomainError("The inlet temperature must be below the critical point.",
                                  field="upstream_temperature_k")
            self.vapor_pressure_pa = fluid.saturation_t(temperature).pressure_pa
            if self.upstream_pressure_pa <= self.vapor_pressure_pa * (1.0 + 1e-9):
                raise DomainError("The inlet is not a subcooled liquid; omit the temperature for a saturated one.",
                                  code="vapor_inlet", field="upstream_temperature_k",
                                  details={"vapor_pressure_pa": self.vapor_pressure_pa})
            state = fluid.state_tp(temperature, self.upstream_pressure_pa)
        self.temperature_k = state.temperature_k
        self.density_kg_m3 = state.density_kg_m3
        self._enthalpy = state.enthalpy_j_kg
        self._entropy = state.entropy_j_kg_k
        self._flash_temperature = self._flash_onset()
        self.critical = self._critical()

    # -- isentrope --------------------------------------------------------------

    def _flash_onset(self) -> float:
        """Temperature at which the saturated liquid has the inlet entropy."""
        lower = self.fluid.model.t_min_k * (1.0 + 1e-9)
        upper = self.temperature_k
        if self.vapor_pressure_pa == self.upstream_pressure_pa:
            return upper
        for _ in range(60):
            middle = 0.5 * (lower + upper)
            if self.fluid.saturation_t(middle).liquid.entropy_j_kg_k < self._entropy:
                lower = middle
            else:
                upper = middle
            if upper - lower <= 1e-11 * upper:
                break
        return 0.5 * (lower + upper)

    def _two_phase(self, temperature: float) -> tuple[float, float, float]:
        """``(flux, quality, pressure)`` on the isentrope at a saturation temperature."""
        saturation = self.fluid.saturation_t(temperature)
        liquid, vapor = saturation.liquid, saturation.vapor
        quality = (self._entropy - liquid.entropy_j_kg_k) / (vapor.entropy_j_kg_k - liquid.entropy_j_kg_k)
        quality = min(max(quality, 0.0), 1.0)
        enthalpy = liquid.enthalpy_j_kg + quality * (vapor.enthalpy_j_kg - liquid.enthalpy_j_kg)
        volume = (1.0 - quality) / liquid.density_kg_m3 + quality / vapor.density_kg_m3
        return sqrt(max(2.0 * (self._enthalpy - enthalpy), 0.0)) / volume, quality, saturation.pressure_pa

    def _liquid_flux(self, pressure: float) -> float:
        """Flux of the compressed liquid on the isentrope, above the flash pressure."""
        temperature = self._flash_temperature  # liquid at every pressure above the flash pressure
        for _ in range(50):
            state = self.fluid.state_tp(temperature, pressure)
            step = (state.entropy_j_kg_k - self._entropy) * temperature / state.cp_j_kg_k
            temperature -= step
            if abs(step) < 1e-11 * temperature:
                break
        else:
            raise ConvergenceError("The liquid isentrope did not converge.", field="chamber_pressure_pa")
        state = self.fluid.state_tp(temperature, pressure)
        return state.density_kg_m3 * sqrt(max(2.0 * (self._enthalpy - state.enthalpy_j_kg), 0.0))

    def _critical(self) -> CriticalFlow:
        lowest = self.fluid.model.t_min_k * (1.0 + 1e-9)
        highest = self._flash_temperature
        flash_flux, _, flash_pressure = self._two_phase(highest)
        ratio = 0.5 * (sqrt(5.0) - 1.0)
        a, b = lowest, highest
        c, d = b - ratio * (b - a), a + ratio * (b - a)
        value_c, value_d = self._two_phase(c)[0], self._two_phase(d)[0]
        while b - a > 1e-8 * b:
            if value_c > value_d:
                b, d, value_d = d, c, value_c
                c = b - ratio * (b - a)
                value_c = self._two_phase(c)[0]
            else:
                a, c, value_c = c, d, value_d
                d = a + ratio * (b - a)
                value_d = self._two_phase(d)[0]
        temperature = 0.5 * (a + b)
        flux, quality, pressure = self._two_phase(temperature)
        if flash_flux >= flux:
            # A strongly subcooled liquid chokes where the first vapor appears.
            return CriticalFlow(flash_flux, flash_pressure, highest, 0.0, flash_pressure)
        if temperature - lowest < 1e-6 * highest:
            raise DomainError("The flow does not choke above the triple point.", code="no_critical_point",
                              field="upstream_pressure_pa")
        return CriticalFlow(flux, pressure, temperature, quality, flash_pressure)

    def _equilibrium(self, pressure: float) -> tuple[float, float]:
        """Equilibrium flux and quality at a downstream pressure."""
        if pressure <= self.critical.pressure_pa:
            return self.critical.mass_flux_kg_m2_s, self.critical.vapor_quality
        distance = pressure / self.critical.flash_pressure_pa - 1.0
        if distance > 1e-9:
            return self._liquid_flux(pressure), 0.0
        temperature = self._flash_temperature if distance > -1e-9 else self.fluid.saturation_p(pressure).temperature_k
        flux, quality, _ = self._two_phase(temperature)
        return flux, quality

    def _weighted(self, pressure: float, equilibrium: float) -> tuple[float, float, float | None]:
        """Incompressible flux, nonequilibrium flux and ``kappa``."""
        drop = self.upstream_pressure_pa - pressure
        incompressible = sqrt(2.0 * self.density_kg_m3 * drop)
        if pressure >= self.vapor_pressure_pa:
            return incompressible, incompressible, None
        kappa = sqrt(drop / (self.vapor_pressure_pa - pressure))
        return incompressible, (kappa * incompressible + equilibrium) / (1.0 + kappa), kappa

    @numeric_range_guard("points")
    def curve(self, *, minimum_pressure_pa: float, points: int) -> tuple[FluxPoint, ...]:
        """Fluxes from just below the supply pressure down to a stated pressure.

        Between flashing and choking the points are equally spaced in saturation
        temperature, which avoids solving for the temperature of each pressure.

        Parameters
        ----------
        minimum_pressure_pa : float
            Lowest downstream pressure.
        points : int
            Points in each of the three parts of the curve: liquid, flashing
            and choked. Parts that do not occur are left out.

        Returns
        -------
        tuple of FluxPoint
            Ordered by falling pressure.
        """
        lowest = positive(minimum_pressure_pa, "minimum_pressure_pa")
        if lowest >= self.upstream_pressure_pa:
            raise DomainError("The curve needs a pressure below the supply pressure.", field="minimum_pressure_pa")
        count = counting(points, "points", 2, 500)
        critical = self.critical
        values: list[tuple[float, float]] = []
        flash = critical.flash_pressure_pa
        if self.vapor_pressure_pa < self.upstream_pressure_pa:
            for k in range(1, count + 1):
                pressure = self.upstream_pressure_pa + (flash - self.upstream_pressure_pa) * k / count
                if pressure > critical.pressure_pa:
                    values.append((pressure, self._equilibrium(pressure)[0]))
        if critical.vapor_quality > 0.0:
            for k in range(1, count + 1):
                temperature = self._flash_temperature + (critical.temperature_k - self._flash_temperature) * k / count
                flux, _, pressure = self._two_phase(temperature)
                values.append((pressure, flux))
        for k in range(1, count + 1):
            pressure = critical.pressure_pa + (min(lowest, critical.pressure_pa) - critical.pressure_pa) * k / count
            values.append((pressure, critical.mass_flux_kg_m2_s))
        result = []
        for pressure, equilibrium in values:
            if pressure < lowest * (1.0 - 1e-12):
                break
            incompressible, flux, _ = self._weighted(pressure, equilibrium)
            result.append(FluxPoint(pressure, incompressible, equilibrium, flux))
        return tuple(result)

    @numeric_range_guard("chamber_pressure_pa")
    def flow(self, chamber_pressure_pa: float) -> FlashingFlow:
        """Flow of the three models at one downstream pressure [1]_.

        Parameters
        ----------
        chamber_pressure_pa : float
            ``p_2``, below ``p_1``.

        Returns
        -------
        FlashingFlow

        References
        ----------
        .. [1] DYER-2007. AIAA 2007-5702, 2007 (bibliographic citation).
        """
        p1, pv = self.upstream_pressure_pa, self.vapor_pressure_pa
        p2 = positive(chamber_pressure_pa, "chamber_pressure_pa")
        if p2 >= p1:
            raise DomainError("The chamber pressure must be below the supply pressure.", field="chamber_pressure_pa")
        drop = p1 - p2
        equilibrium, quality = self._equilibrium(p2)
        incompressible, flux, kappa = self._weighted(p2, equilibrium)
        choked = p2 <= self.critical.pressure_pa
        slope = -0.5 * incompressible / drop
        warnings = []
        equilibrium_slope = 0.0
        if not choked:
            step = 1e-4 * min(drop, p2 - self.critical.pressure_pa, p2)
            equilibrium_slope = (self._equilibrium(p2 + step)[0] - self._equilibrium(p2 - step)[0]) / (2.0 * step)
        if kappa is not None:
            kappa_slope = 0.5 * kappa * (1.0 / (pv - p2) - 1.0 / drop)
            slope = ((incompressible - flux) * kappa_slope + kappa * slope + equilibrium_slope) / (1.0 + kappa)
        if choked:
            warnings.append(WarningMessage(
                "choked_equilibrium", "The equilibrium flow is choked: a lower chamber pressure no longer raises "
                "it. The nonequilibrium flow still rises, which a real orifice does only up to its own critical "
                "pressure drop.", "warning", "chamber_pressure_pa"))
        scale = self.discharge_coefficient * self.area_m2
        return FlashingFlow(
            incompressible_flux_kg_m2_s=incompressible, equilibrium_flux_kg_m2_s=equilibrium,
            nonequilibrium_flux_kg_m2_s=flux, nonequilibrium_parameter=kappa, choked=choked, exit_quality=quality,
            incompressible_flow_kg_s=scale * incompressible, equilibrium_flow_kg_s=scale * equilibrium,
            nonequilibrium_flow_kg_s=scale * flux, chamber_pressure_sensitivity=-p2 * slope / flux,
            equilibrium_pressure_sensitivity=0.0 if choked else -p2 * equilibrium_slope / equilibrium,
            warnings=tuple(warnings))
