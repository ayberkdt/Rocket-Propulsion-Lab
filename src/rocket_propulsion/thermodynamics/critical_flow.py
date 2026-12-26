"""Critical flow of a propellant through a nozzle, from a cold liquid to a dense supercritical fluid.

A liquid that expands in a venturi, a rounded orifice or a leak starts to boil on the way, and the flow chokes at a
velocity far below the speed of sound of the liquid. How early depends on how fast the vapor forms. Two limits are
calculated, both on the isentrope of the inlet and with the equation of state of the fluid:

* **Equilibrium.** Liquid and vapor share velocity and temperature at every pressure. The flow is critical where its
  velocity reaches the speed of sound of the mixture, ``G^2 = -1/(dv/dp)_s`` [1]_. The speed of sound drops by an order
  of magnitude where the first bubble appears, so a strongly subcooled liquid chokes exactly there.
* **Delayed boiling**, the model of Henry and Fauske as Simoneau and Hendricks changed it for subcooled cryogens [1]_.
  The liquid reaches the throat without having boiled. What limits the flow is the rate at which vapor would form
  there, a fraction ``N`` of the rate in equilibrium::

      G^2 = (s_g - s_l)/(N (v_g - v_l) ds_l/dp),    N = min(x_e/0.14, 1)

  with ``x_e`` the quality in equilibrium at the throat pressure. ``v_l``, ``s_g`` and ``s_l`` belong to the pressure
  at which the isentrope meets the saturated liquid, ``v_g`` and the slope to the throat pressure. Together with the
  momentum of the liquid this gives flow and throat pressure. The report prints a minus sign in front of the bracket,
  which would make ``G^2`` negative.

The authors compared both with 545 runs in four nozzles and recommend delayed boiling below the critical temperature
and equilibrium above it [1]_. :func:`critical_flow` returns both and marks the recommended one. ``validation/cryogenic_choked_flow`` compares
this implementation with 289 measured flows, and shows where it fails: for liquids close to saturation.

Limits: single-phase inlet; one-dimensional flow without friction, all losses in one discharge coefficient; nothing depends
on the size or the roughness of the nozzle or on dissolved gas. The throat pressure is far less certain than the flow.

References
----------
.. [1] NASA-TP-1484. R. J. Simoneau and R. C. Hendricks, "Two-Phase Choked Flow of Cryogenic Fluids in
       Converging-Diverging Nozzles", NASA TP-1484, 1979, Appendix,
       https://ntrs.nasa.gov/citations/19790021297
"""

from __future__ import annotations

import json
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from math import inf, sqrt
from typing import Literal

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.model_registry import model_metadata
from rocket_propulsion.core.numerics import bracketed_zero
from rocket_propulsion.core.validation import numeric_range_guard, real

from .real_fluids import FluidState, RealFluid

__all__ = ["CRITICAL_FLOW_METADATA", "CriticalFlowResult", "CriticalPoint", "FluxRange", "critical_flow"]

CRITICAL_FLOW_METADATA = model_metadata("propellant-critical-flow")

#: Equilibrium quality above which vapor forms as fast as in equilibrium [1]_, from the steam tests of Henry and Fauske.
QUALITY_OF_FULL_RATE = 0.14
#: The saturation line is used up to this fraction of the critical temperature.
_TOP = 0.9999
#: Above this fraction of the critical temperature a first bubble can be followed by a second, larger maximum of the flux.
_GRAZING = 0.98

#: Above this ratio of the saturation pressure on the isentrope to the inlet pressure the measured flows leave the model. Read off the comparison in
#: ``validation/cryogenic_choked_flow`` after it had been made, so no measurement confirms it yet.
CLOSE_TO_SATURATION = 0.6

Place = Literal["single_phase", "first_bubble", "two_phase"]
Model = Literal["equilibrium", "delayed_boiling"]


@dataclass(frozen=True, slots=True)
class CriticalPoint:
    """Flow of one model at its critical section.

    Attributes
    ----------
    model : {"equilibrium", "delayed_boiling"}
    mass_flux_kg_m2_s : float
        Without losses.
    pressure_pa, temperature_k, velocity_m_s : float
        At the critical section. For delayed boiling the temperature is that of saturation at the throat pressure.
    vapor_quality : float
        Mass fraction of vapor in equilibrium at that pressure.
    place : {"single_phase", "first_bubble", "two_phase"}
        Where the flow becomes critical.
    """

    model: Model
    mass_flux_kg_m2_s: float
    pressure_pa: float
    temperature_k: float
    velocity_m_s: float
    vapor_quality: float
    place: Place


@dataclass(frozen=True, slots=True)
class FluxRange:
    """What a smooth venturi with a throat of 3 to 4 mm would show for this inlet, from the errors that 227 measured flows of four liquids showed.

    The error changes with the closeness to saturation. It was tested on fluids that were left out: the interval for 90 % held 97 % of their values.

    Attributes
    ----------
    median, lower, upper : float
        Mass flux in kg/(m^2 s), losses of the nozzle included.
    coverage : float
        Probability that the interval claims for a fluid that was not measured.
    """

    median: float
    lower: float
    upper: float
    coverage: float


@lru_cache(maxsize=1)
def _error_table() -> tuple[float, tuple[tuple[float, float, float, float], ...]]:
    stored = json.loads(files(__package__).joinpath("real_fluids", "data", "critical_flow_error.json").read_text("utf-8"))
    return stored["coverage"], tuple(tuple(row) for row in stored["rows"])


def _flux_range(flux: float, place: float) -> FluxRange | None:
    """Range of the measured flux for a saturation pressure over the inlet pressure, or None where nothing was measured."""
    coverage, rows = _error_table()
    if not rows[0][0] <= place <= rows[-1][0]:
        return None
    k = min(max(bisect_right([row[0] for row in rows], place), 1), len(rows) - 1)
    share = (place - rows[k - 1][0]) / (rows[k][0] - rows[k - 1][0])
    median, lower, upper = (flux * ((1.0 - share) * rows[k - 1][i] + share * rows[k][i]) for i in (1, 2, 3))
    return FluxRange(median, lower, upper, coverage)


@dataclass(frozen=True, slots=True)
class CriticalFlowResult:
    """Critical flow of a single-phase inlet state.

    Attributes
    ----------
    fluid : str
    density_kg_m3, enthalpy_j_kg, entropy_j_kg_k : float
        Inlet state.
    saturation_pressure_pa : float or None
        Pressure at which the isentrope meets the saturation line; None if it does not above the lowest temperature
        of the equation of state.
    saturation_side : {"liquid", "vapor"} or None
    equilibrium : CriticalPoint
    delayed_boiling : CriticalPoint or None
        None for an inlet above the critical temperature or on the side of the vapor.
    recommended : {"equilibrium", "delayed_boiling"}
    measured_range : FluxRange or None
        What a smooth venturi would show, from measured flows. None for an inlet without delayed boiling, or outside the measured closeness to saturation.
    warnings : tuple of WarningMessage
    """

    fluid: str
    density_kg_m3: float
    enthalpy_j_kg: float
    entropy_j_kg_k: float
    saturation_pressure_pa: float | None
    saturation_side: Literal["liquid", "vapor"] | None
    equilibrium: CriticalPoint
    delayed_boiling: CriticalPoint | None
    recommended: Model
    measured_range: FluxRange | None
    warnings: tuple[WarningMessage, ...]

    @property
    def best(self) -> CriticalPoint:
        """The critical point of the recommended model."""
        if self.recommended == "delayed_boiling" and self.delayed_boiling is not None:
            return self.delayed_boiling
        return self.equilibrium


@dataclass(frozen=True, slots=True)
class _Mixture:
    """Liquid and vapor in equilibrium on the isentrope, with the slopes along the saturation line."""

    temperature: float
    pressure: float
    liquid: FluidState
    vapor: FluidState
    quality: float
    volume: float
    enthalpy: float
    liquid_entropy_slope: float
    #: ``-(dv/dp)_s`` of the mixture.
    compressibility: float


def _mixture(fluid: RealFluid, temperature: float, entropy: float) -> _Mixture:
    """State of the mixture with the entropy of the inlet at one saturation temperature."""
    found = fluid.saturation_t(temperature)
    liquid, vapor = found.liquid, found.vapor
    volumes = 1.0 / liquid.density_kg_m3, 1.0 / vapor.density_kg_m3
    between = vapor.entropy_j_kg_k - liquid.entropy_j_kg_k
    quality = (entropy - liquid.entropy_j_kg_k) / between
    # Where the first bubble or drop forms, the share of the other phase is rounding.
    quality = 0.0 if quality < 1.0e-12 else 1.0 if quality > 1.0 - 1.0e-12 else quality
    rise = temperature * (volumes[1] - volumes[0]) / (vapor.enthalpy_j_kg - liquid.enthalpy_j_kg)  # dT/dp on the line
    entropy_slopes, volume_slopes = [], []
    for state, volume in zip((liquid, vapor), volumes, strict=True):
        expansion = volume * volume * state.dp_dt_rho_pa_k / state.dp_drho_t_pa_m3_kg          # (dv/dT)_p
        entropy_slopes.append(state.cp_j_kg_k / temperature * rise - expansion)
        volume_slopes.append(expansion * rise - volume * volume / state.dp_drho_t_pa_m3_kg)
    forming = -((1.0 - quality) * entropy_slopes[0] + quality * entropy_slopes[1]) / between     # (dx/dp)_s
    slope = (1.0 - quality) * volume_slopes[0] + quality * volume_slopes[1] + (volumes[1] - volumes[0]) * forming
    return _Mixture(temperature, found.pressure_pa, liquid, vapor, quality,
                    (1.0 - quality) * volumes[0] + quality * volumes[1],
                    liquid.enthalpy_j_kg + quality * (vapor.enthalpy_j_kg - liquid.enthalpy_j_kg),
                    entropy_slopes[0], -slope)


class _Expansion:
    """Isentrope of an inlet state: where it meets the saturation line and where the flow becomes critical."""

    def __init__(self, fluid: RealFluid, inlet: FluidState) -> None:
        self.fluid, self.inlet = fluid, inlet
        self.entropy, self.enthalpy = inlet.entropy_j_kg_k, inlet.enthalpy_j_kg
        #: The isentrope meets the saturation line above the temperature up to which that line is used.
        self.through_critical_region = False
        #: Last state of one phase before that place.
        self.last: FluidState | None = None
        self.side, self.first = self._meeting()

    def _meeting(self) -> tuple[Literal["liquid", "vapor"] | None, _Mixture | None]:
        """Side and state where the isentrope meets the saturation line."""
        model = self.fluid.model
        lowest, highest = model.t_min_k * (1.0 + 1e-9), _TOP * model.t_crit_k
        top = self.fluid.saturation_t(highest)
        if top.liquid.entropy_j_kg_k <= self.entropy <= top.vapor.entropy_j_kg_k:
            self.through_critical_region = True
            return "liquid" if self.entropy < 0.5 * (top.liquid.entropy_j_kg_k + top.vapor.entropy_j_kg_k) else "vapor", \
                _mixture(self.fluid, highest, self.entropy)
        side: Literal["liquid", "vapor"] = "liquid" if self.entropy < top.liquid.entropy_j_kg_k else "vapor"

        def distance(temperature: float) -> float:
            found = self.fluid.saturation_t(temperature)
            return (found.liquid if side == "liquid" else found.vapor).entropy_j_kg_k - self.entropy

        low, high = distance(lowest), distance(highest)
        if low * high > 0.0:
            if side == "liquid":
                raise DomainError("The expansion reaches the lowest temperature of the equation of state before it boils.",
                                  code="below_triple_point", field="temperature_k")
            return None, None
        temperature = bracketed_zero(distance, lowest, highest, low, high, relative_tolerance=1e-13)
        if temperature > self.inlet.temperature_k * (1.0 + 1e-6):
            raise DomainError("The inlet is not a single phase that expands towards saturation.", code="two_phase_inlet",
                              field="pressure_pa")
        return side, _mixture(self.fluid, temperature, self.entropy)

    # -- one phase ------------------------------------------------------------------------------------------------------

    def _dense(self, density: float, near: FluidState) -> FluidState:
        """State with the entropy of the inlet at one density, from a state nearby on the same isentrope.

        Newton's method with ``ds = cv dT/T``. The entropy rises with the temperature, so every place tried closes the interval of the zero from
        one side; a step that would leave it, or that shrinks too slowly near the critical point, is replaced by its middle.
        """
        slope = near.temperature_k * near.dp_dt_rho_pa_k / (near.density_kg_m3 ** 2 * near.cv_j_kg_k)               # dT/drho at constant s
        temperature = near.temperature_k + slope * (density - near.density_kg_m3)
        low, high, last = 0.0, inf, inf
        for _ in range(200):
            try:
                state = self.fluid.state_metastable(density, temperature)
            except DomainError:
                # Below the stable states of this density.
                low = temperature
                temperature = 0.5 * (low + (high if high < inf else near.temperature_k))
                continue
            step = (state.entropy_j_kg_k - self.entropy) * temperature / state.cv_j_kg_k
            # Steps that no longer shrink below 1e-10 are the rounding of the entropy.
            if abs(step) <= 1e-14 * temperature or abs(step) <= 1e-10 * temperature and abs(step) >= 0.5 * last:
                return state
            low, high = (low, temperature) if step > 0.0 else (temperature, high)
            following = temperature - step
            if high < inf and (not low < following < high or abs(step) >= 0.5 * last):
                following = 0.5 * (low + high) if low > 0.0 else 0.5 * (temperature + max(following, 0.5 * temperature))
            last, temperature = abs(step), following
        raise ConvergenceError("The isentrope of a single phase did not converge.", field="pressure_pa")

    def _excess(self, state: FluidState) -> float:
        """Velocity over speed of sound of a single phase, squared, minus one."""
        return 2.0 * (self.enthalpy - state.enthalpy_j_kg) / state.speed_of_sound_m_s ** 2 - 1.0

    def _one_phase(self, lowest_density: float) -> CriticalPoint | None:
        """Critical point before saturation, or None if the flow is still subsonic at the lowest density."""
        near, previous, cut = self.inlet, -1.0, 0.07
        while True:
            smaller = max((1.0 - cut) * near.density_kg_m3, lowest_density)
            try:
                state = self._dense(smaller, near)
            except ConvergenceError:
                # Through the critical region the isentrope meets the saturation line above _TOP, at a density that nobody calculated.
                if not self.through_critical_region:
                    raise
                if cut < 1e-6:
                    self.last = near
                    return None
                cut *= 0.25
                continue
            found = self._excess(state)
            if found >= 0.0:
                break
            if smaller <= lowest_density:
                return None
            near, previous = state, found
        start = near
        root = bracketed_zero(lambda value: self._excess(self._dense(value, start)), smaller, start.density_kg_m3, found, previous,
                              relative_tolerance=1e-12)
        state = self._dense(root, start)
        velocity = sqrt(2.0 * (self.enthalpy - state.enthalpy_j_kg))
        return CriticalPoint("equilibrium", velocity * state.density_kg_m3, state.pressure_pa, state.temperature_k, velocity,
                             0.0 if self.side == "liquid" else 1.0, "single_phase")

    # -- equilibrium ----------------------------------------------------------------------------------------------------

    def _mixture_excess(self, state: _Mixture) -> float:
        """``(u/c)^2 - 1`` of the mixture."""
        return 2.0 * (self.enthalpy - state.enthalpy) * state.compressibility / state.volume ** 2 - 1.0

    def equilibrium(self) -> CriticalPoint:
        """Critical point of the homogeneous equilibrium flow [1]_."""
        first = self.first
        if first is None:
            point = self._one_phase(1e-3 * self.inlet.density_kg_m3)
            if point is None:
                raise ConvergenceError("The expansion does not become critical.", field="pressure_pa")
            return point
        edge = 1.0 / first.volume
        if edge < self.inlet.density_kg_m3:
            point = self._one_phase(edge * (1.0 + 1e-9))
            if point is not None:
                return point
        place: Place = "first_bubble"
        state = first
        if self._mixture_excess(first) < 0.0:
            place, state = "two_phase", self._search(self._mixture_excess, first.temperature)
        elif first.temperature > _GRAZING * self.fluid.model.t_crit_k:
            # Next to the critical point the flux falls by less than half a per cent behind the first bubble and rises again.
            for step in range(1, 25):
                temperature = first.temperature * (1.0 - 0.0025 * step)
                if self._mixture_excess(_mixture(self.fluid, temperature, self.entropy)) < 0.0:
                    later = self._search(self._mixture_excess, temperature)
                    if (self.enthalpy - later.enthalpy) / later.volume ** 2 > (self.enthalpy - first.enthalpy) / first.volume ** 2:
                        place, state = "two_phase", later
                    break
        velocity = sqrt(2.0 * (self.enthalpy - state.enthalpy))
        point = CriticalPoint("equilibrium", velocity / state.volume, state.pressure, state.temperature, velocity, state.quality, place)
        if self.last is not None:
            before = sqrt(2.0 * (self.enthalpy - self.last.enthalpy_j_kg))
            if before * self.last.density_kg_m3 > point.mass_flux_kg_m2_s:
                return CriticalPoint("equilibrium", before * self.last.density_kg_m3, self.last.pressure_pa, self.last.temperature_k, before,
                                     0.0 if self.side == "liquid" else 1.0, "first_bubble")
        return point

    def _search(self, excess: Callable[[_Mixture], float], start: float) -> _Mixture:
        """First temperature below ``start`` at which ``excess`` changes its sign."""
        lowest = self.fluid.model.t_min_k * (1.0 + 1e-9)
        reach = 0.002
        upper, upper_value = start, -1.0
        while True:
            lower = max(start * (1.0 - reach), lowest)
            value = excess(_mixture(self.fluid, lower, self.entropy))
            if value >= 0.0:
                break
            if lower <= lowest:
                raise DomainError("The flow does not become critical above the triple point.", code="no_critical_point",
                                  field="pressure_pa")
            upper, upper_value, reach = lower, value, 1.8 * reach
        root = bracketed_zero(lambda value: excess(_mixture(self.fluid, value, self.entropy)), lower, upper, value,
                              upper_value, relative_tolerance=1e-12)
        return _mixture(self.fluid, root, self.entropy)

    # -- delayed boiling --------------------------------------------------------------------------------------------------

    def delayed_boiling(self) -> CriticalPoint:
        """Critical point with the vapor formation of Henry and Fauske, changed for subcooled liquids [1]_ (Eq. A22)."""
        first = self.first
        assert first is not None
        volume = 1.0 / first.liquid.density_kg_m3
        between = first.vapor.entropy_j_kg_k - first.liquid.entropy_j_kg_k
        reached = max(self.enthalpy - first.liquid.enthalpy_j_kg, 0.0)

        def squares(state: _Mixture) -> tuple[float, float]:
            """Square of the velocity from the momentum of the liquid, and the largest rate of vapor formation times it."""
            velocity = 2.0 * (reached + volume * (first.pressure - state.pressure))
            rate = min(state.quality / QUALITY_OF_FULL_RATE, 1.0) * (1.0 / state.vapor.density_kg_m3 - volume) \
                * state.liquid_entropy_slope / between
            return velocity, rate

        def excess(state: _Mixture) -> float:
            velocity, rate = squares(state)
            return velocity * rate / volume ** 2 - 1.0

        state = self._search(excess, first.temperature)
        velocity = sqrt(squares(state)[0])
        return CriticalPoint("delayed_boiling", velocity / volume, state.pressure, state.temperature, velocity, state.quality,
                             "two_phase")


@numeric_range_guard("pressure_pa")
def critical_flow(fluid: RealFluid, *, temperature_k: float, pressure_pa: float) -> CriticalFlowResult:
    """Critical mass flux and throat state for a stagnation state of one phase [1]_.

    Parameters
    ----------
    fluid : RealFluid
        For example ``reference_fluid("oxygen")``.
    temperature_k, pressure_pa : float
        Stagnation state: subcooled liquid, vapor or supercritical fluid. For a saturated liquid take a pressure
        slightly above the vapor pressure.

    Returns
    -------
    CriticalFlowResult
        Both models without losses; ``best`` is the recommended one.

    Raises
    ------
    DomainError
        For a state outside the equation of state, or an expansion that ends below its lowest temperature.

    References
    ----------
    .. [1] NASA-TP-1484. NASA TP-1484, 1979, Eqs. (A11)-(A22), https://ntrs.nasa.gov/citations/19790021297
    """
    if not isinstance(fluid, RealFluid):
        raise DomainError("fluid must be a RealFluid.", field="fluid")
    inlet = fluid.state_tp(real(temperature_k, "temperature_k"), real(pressure_pa, "pressure_pa"))
    expansion = _Expansion(fluid, inlet)
    equilibrium = expansion.equilibrium()
    delayed: CriticalPoint | None = None
    warnings: list[WarningMessage] = list(inlet.warnings)
    if inlet.temperature_k < fluid.model.t_crit_k and expansion.side == "liquid" and equilibrium.place != "single_phase":
        delayed = expansion.delayed_boiling()
    first = expansion.first
    if delayed is not None and first is not None and first.pressure > CLOSE_TO_SATURATION * inlet.pressure_pa:
        warnings.append(WarningMessage(
            "close_to_saturation", "The liquid is little subcooled, and the flow depends on how fast it boils. In smooth venturis of 3 to 4 mm the measured flow "
            "was up to 20 % larger than with delayed boiling and the throat pressure up to 40 % lower. A long passage or a rough wall moves the flow the other "
            "way, towards equilibrium.", "warning", "pressure_pa"))
    return CriticalFlowResult(
        fluid=fluid.model.name, density_kg_m3=inlet.density_kg_m3, enthalpy_j_kg=inlet.enthalpy_j_kg,
        entropy_j_kg_k=inlet.entropy_j_kg_k, saturation_pressure_pa=None if first is None else first.pressure,
        saturation_side=expansion.side, equilibrium=equilibrium, delayed_boiling=delayed,
        recommended="equilibrium" if delayed is None else "delayed_boiling",
        measured_range=None if delayed is None or first is None else _flux_range(delayed.mass_flux_kg_m2_s, first.pressure / inlet.pressure_pa),
        warnings=tuple(warnings))
