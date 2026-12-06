"""Steady liquid feed line in series, closed against the injector pressure ledger.

Feed line
---------
Steady, single-phase, incompressible liquid at one density and viscosity, and
one mass flow through every component (a series network conserves it). Each
component's static-pressure drop in the flow direction is:

* ``pipe``: Darcy-Weisbach distributed friction, ``dp = f (L/D) rho v^2 / 2``
  with ``v = mdot / (rho pi D^2 / 4)`` and ``Re = rho v D / mu``. The Darcy
  factor is ``64 / Re`` up to ``Re = 2300`` [3]_ and the implicit Colebrook
  relation for ``3000 <= Re <= 1e8`` and ``eps/D <= 0.05`` [4]_, both taken
  from :mod:`rocket_propulsion.heat_transfer.convection`. Between 2300 and
  3000, and above ``1e8``, no correlation is applied and the drop is
  unresolved;
* ``local_loss``, ``valve``, ``check_valve``: ``dp = K rho v^2 / 2`` with a
  stated resistance coefficient ``K`` referred to the velocity at the stated
  diameter. Flow coefficients (Cv, Kv) are not accepted;
* ``filter``, ``explicit_loss``: a stated pressure drop;
* ``static_head``: ``dp = rho a dz``, the rise ``dz`` along the flow against
  the stated acceleration ``a`` (a negative rise is a gain);
* ``velocity_head``: ``dp = rho v^2 / 2`` at the injector-inlet diameter,
  the liquid accelerated from rest in the tank; only as the last component;
* ``unresolved``: a component known to exist without data. Its drop is
  unresolved, never zero.

The line total is returned only when no component is unresolved; the sum of
the resolved drops is always returned. Nothing is defaulted: no roughness,
coefficient, diameter, length or viscosity.

Closure against the injector ledger, without double counting
------------------------------------------------------------
The pressure a branch must supply equals the chamber pressure plus the drops
between the supply point and the chamber [1]_. The closure splits them at the
injector inlet:

* downstream of the inlet: the chamber pressure, the injector drop (for a
  built injector, the whole-hole drop of
  :func:`rocket_propulsion.design.injector_orifice.split_by_hole_diameter`)
  and the stated ledger terms ``cooling_jacket``, ``dynamic_head``,
  ``margin`` and ``other``;
* upstream of it, from tank outlet to injector inlet: the feed line above.

Feed-line and valve losses therefore exist only in the network and cannot
enter the ledger. A ledger ``dynamic_head`` term that is not declared not
applicable is refused when the line also ends in a ``velocity_head``
component, because ``rho v^2 / 2`` would then be counted twice.

Not modelled: two-phase flow, cavitation and NPSH, water hammer and other
transients, valve dynamics, flexible lines, heat transfer, pumps,
cooling-channel hydraulics, parallel branches.

SI units: kg/s, kg/m^3, Pa s, m, Pa, m/s^2.

References
----------
.. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
       Elements", 9th ed., Wiley, 2017, Sec. 10.4, Eq. 10-7, and Sec. 11.5,
       Eqs. 11-6 and 11-7. The equation numbers are those of [2]_; the book
       was not available when this module was written.
.. [2] ROCKETFORGE-2026. C. Eray, RocketForge,
       ``rocketforge/engineering/propulsion_system/feed_network.py`` and
       ``rocketforge/application/analysis/feed_network_service.py``, MIT
       licence, commit 5e769dc. https://github.com/halici21/rocketforge
.. [3] LIENHARD-AHTT-6.00. J. H. Lienhard V and J. H. Lienhard IV, A Heat
       Transfer Textbook, 6th ed., 2024, Fig. 7.6. https://ahtt.mit.edu/
.. [4] C. F. Colebrook, "Turbulent flow in pipes", J. ICE 11 (1939),
       https://doi.org/10.1680/ijoti.1939.13150, as printed in Laube's
       Eq. (2.24) (see :func:`~rocket_propulsion.heat_transfer.convection.colebrook_friction_factor`).
"""

from __future__ import annotations

from dataclasses import dataclass
from math import fsum, pi
from typing import Literal

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.metadata import ModelMetadata, ValidityRange
from rocket_propulsion.core.validation import real
from rocket_propulsion.heat_transfer.convection import (
    PIPE_TRANSITION_REYNOLDS,
    colebrook_friction_factor,
    laminar_darcy_friction_factor,
)

from ._checks import StatedTerm, as_terms, known_sum, nonnegative, positive, unique_keys

ComponentKind = Literal["pipe", "local_loss", "valve", "check_valve", "filter",
                        "explicit_loss", "static_head", "velocity_head", "unresolved"]
"""Admissible feed component kinds."""

COMPONENT_FIELDS: dict[str, tuple[str, ...]] = {
    "pipe": ("length_m", "diameter_m", "roughness_m"),
    "local_loss": ("loss_coefficient", "diameter_m"),
    "valve": ("loss_coefficient", "diameter_m"),
    "check_valve": ("loss_coefficient", "diameter_m"),
    "filter": ("pressure_drop_pa",),
    "explicit_loss": ("pressure_drop_pa",),
    "static_head": ("rise_m", "acceleration_m_s2"),
    "velocity_head": ("diameter_m",),
    "unresolved": (),
}
"""The inputs each component kind states; every other input must be absent."""

_ALL_FIELDS = ("length_m", "diameter_m", "roughness_m", "loss_coefficient", "pressure_drop_pa",
               "rise_m", "acceleration_m_s2")
_COEFFICIENT_KINDS = frozenset({"local_loss", "valve", "check_valve"})

COLEBROOK_MINIMUM_REYNOLDS = 3000.0
"""Lower end of the Colebrook range enforced by the convection library."""
COLEBROOK_MAXIMUM_REYNOLDS = 1.0e8
"""Upper end of the Colebrook range enforced by the convection library."""
COLEBROOK_MAXIMUM_RELATIVE_ROUGHNESS = 0.05
"""Largest ``eps / D`` of the Colebrook range enforced by the convection library."""

LEDGER_KEYS: tuple[str, ...] = ("cooling_jacket", "dynamic_head", "margin", "other")
"""Ledger terms admitted downstream of the injector inlet."""

FEED_NETWORK_METADATA = ModelMetadata(
    model="steady series liquid feed line closed against the injector pressure ledger",
    version="1.0",
    assumptions=(
        "Steady incompressible single-phase liquid; one mass flow through every component",
        "Darcy factor 64/Re to Re 2300; Colebrook for 3000 <= Re <= 1e8; none in between",
        "Local losses K rho v^2 / 2 with K at the stated diameter; no Cv or Kv",
        "Feed-line losses only in the network; a dynamic-head term and a velocity-head component are never both counted",
        "An unresolved component or ledger term leaves the totals unresolved, never zero",
    ),
    units={"mass_flow": "kg/s", "density": "kg/m^3", "viscosity": "Pa s", "pressure": "Pa",
           "length": "m", "velocity": "m/s", "acceleration": "m/s^2"},
    validity=(
        ValidityRange("relative_roughness", 0.0, COLEBROOK_MAXIMUM_RELATIVE_ROUGHNESS, "1"),
        ValidityRange("loss_coefficient", 0.0, None, "1"),
    ),
    references=("SUTTON-BIBLARZ-2017", "ROCKETFORGE-2026", "LIENHARD-AHTT-6.00"),
)


@dataclass(frozen=True, slots=True)
class FeedComponent:
    """One series component with exactly the inputs its kind states [1]_.

    Attributes
    ----------
    kind : str
        One of :data:`COMPONENT_FIELDS`.
    label : str
        Caller's name for the component.
    length_m, diameter_m, roughness_m : float or None
        Pipe length, flow diameter and absolute roughness.
    loss_coefficient : float or None
        Resistance coefficient ``K``.
    pressure_drop_pa : float or None
        Stated drop of a filter or explicit loss.
    rise_m, acceleration_m_s2 : float or None
        Static head: rise along the flow and the acceleration it climbs
        against.
    reason : str
        Why an ``unresolved`` component has no data; required for that kind.

    Raises
    ------
    InputError
        If the kind is unknown, an input is present that the kind does not
        state or missing that it does, or an unresolved component gives no
        reason.
    DomainError
        If a stated input is outside its domain.

    References
    ----------
    .. [1] ROCKETFORGE-2026. C. Eray, RocketForge, MIT licence, commit
           5e769dc. https://github.com/halici21/rocketforge
    """

    kind: str
    label: str = ""
    length_m: float | None = None
    diameter_m: float | None = None
    roughness_m: float | None = None
    loss_coefficient: float | None = None
    pressure_drop_pa: float | None = None
    rise_m: float | None = None
    acceleration_m_s2: float | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if self.kind not in COMPONENT_FIELDS:
            raise InputError(f"Unknown feed component kind {self.kind!r}.", field="kind",
                             details={"supported": sorted(COMPONENT_FIELDS)})
        if not isinstance(self.label, str) or not isinstance(self.reason, str):
            raise InputError("Component label and reason must be text.", field="label")
        wanted = COMPONENT_FIELDS[self.kind]
        for name in _ALL_FIELDS:
            present = getattr(self, name) is not None
            if present != (name in wanted):
                verb = "states" if name in wanted else "does not state"
                raise InputError(f"A {self.kind} component {verb} {name}.", field=name)
        checks = {"length_m": positive, "diameter_m": positive, "roughness_m": nonnegative,
                  "loss_coefficient": nonnegative, "pressure_drop_pa": nonnegative,
                  "rise_m": real, "acceleration_m_s2": positive}
        for name in wanted:
            object.__setattr__(self, name, checks[name](getattr(self, name), name))
        if self.kind == "pipe":
            assert self.roughness_m is not None and self.diameter_m is not None
            if self.roughness_m / self.diameter_m > COLEBROOK_MAXIMUM_RELATIVE_ROUGHNESS:
                raise DomainError(
                    f"Relative roughness {self.roughness_m / self.diameter_m:.6g} exceeds "
                    f"{COLEBROOK_MAXIMUM_RELATIVE_ROUGHNESS}, the range of the pipe friction model.",
                    field="roughness_m")
        if self.kind == "unresolved" and not self.reason.strip():
            raise InputError("An unresolved component must say why it has no data.",
                             field="reason")


@dataclass(frozen=True, slots=True)
class ComponentDrop:
    """Pressure drop of one component.

    Attributes
    ----------
    index : int
        Position in the line, from zero at the tank outlet.
    kind, label : str
        From the component.
    pressure_drop_pa : float or None
        Static-pressure drop in the flow direction (negative: a gain);
        ``None`` when unresolved.
    velocity_m_s, reynolds, friction_factor : float or None
        Where they apply.
    regime : str
        ``laminar``, ``turbulent``, ``transitional`` or ``above_range`` for a
        pipe; empty otherwise.
    continuity_closure : float or None
        ``rho v A / mdot - 1`` where a velocity is computed.
    reason : str
        Why the drop is unresolved, when it is.
    """

    index: int
    kind: str
    label: str
    pressure_drop_pa: float | None
    velocity_m_s: float | None
    reynolds: float | None
    friction_factor: float | None
    regime: str
    continuity_closure: float | None
    reason: str


@dataclass(frozen=True, slots=True)
class FeedLine:
    """Series feed line from tank outlet to injector inlet [1]_.

    Attributes
    ----------
    mass_flow_kg_s, density_kg_m3 : float
        The inputs.
    viscosity_pa_s : float or None
        Dynamic viscosity; ``None`` when not stated (pipes are then
        unresolved).
    components : tuple of ComponentDrop
        Per-component results in flow order.
    resolved_sum_pa : float
        Sum of the resolved drops. It is a lower bound of the total only when
        every unresolved drop is a loss.
    total_drop_pa : float or None
        Line total, only when no component is unresolved.
    unresolved : tuple of int
        Indices of the unresolved components.
    ends_with_velocity_head : bool
        Whether the last component is a ``velocity_head``.
    max_continuity_closure : float
        Largest absolute continuity closure.

    References
    ----------
    .. [1] ROCKETFORGE-2026. C. Eray, RocketForge, MIT licence, commit
           5e769dc. https://github.com/halici21/rocketforge
    """

    mass_flow_kg_s: float
    density_kg_m3: float
    viscosity_pa_s: float | None
    components: tuple[ComponentDrop, ...]
    resolved_sum_pa: float
    total_drop_pa: float | None
    unresolved: tuple[int, ...]
    ends_with_velocity_head: bool
    max_continuity_closure: float


def _area(diameter: float) -> float:
    return pi * diameter * diameter / 4.0


def _drop(index: int, component: FeedComponent, mdot: float, rho: float,
          mu: float | None) -> ComponentDrop:
    def done(dp: float | None, velocity: float | None = None, reynolds: float | None = None,
             factor: float | None = None, regime: str = "", reason: str = "") -> ComponentDrop:
        closure = None
        if velocity is not None and component.diameter_m is not None:
            closure = rho * velocity * _area(component.diameter_m) / mdot - 1.0
        return ComponentDrop(index, component.kind, component.label, dp, velocity, reynolds,
                             factor, regime, closure, reason)

    kind = component.kind
    if kind == "unresolved":
        return done(None, reason=component.reason.strip())
    if kind in ("filter", "explicit_loss"):
        return done(component.pressure_drop_pa)
    if kind == "static_head":
        assert component.rise_m is not None and component.acceleration_m_s2 is not None
        return done(rho * component.acceleration_m_s2 * component.rise_m)
    assert component.diameter_m is not None
    diameter = component.diameter_m
    velocity = mdot / (rho * _area(diameter))
    dynamic = 0.5 * rho * velocity * velocity
    if kind in _COEFFICIENT_KINDS:
        assert component.loss_coefficient is not None
        return done(component.loss_coefficient * dynamic, velocity)
    if kind == "velocity_head":
        return done(dynamic, velocity)
    # Pipe.
    assert component.length_m is not None and component.roughness_m is not None
    if mu is None:
        return done(None, velocity, reason="No viscosity is stated, so the Reynolds number and "
                    "the friction factor are unknown.")
    reynolds = rho * velocity * diameter / mu
    if reynolds <= PIPE_TRANSITION_REYNOLDS:
        factor = laminar_darcy_friction_factor(reynolds).value
        regime = "laminar"
    elif reynolds < COLEBROOK_MINIMUM_REYNOLDS:
        return done(None, velocity, reynolds, regime="transitional",
                    reason=f"Re = {reynolds:.6g} lies between {PIPE_TRANSITION_REYNOLDS:g} and "
                    f"{COLEBROOK_MINIMUM_REYNOLDS:g}, where no friction correlation is applied.")
    elif reynolds > COLEBROOK_MAXIMUM_REYNOLDS:
        return done(None, velocity, reynolds, regime="above_range",
                    reason=f"Re = {reynolds:.6g} exceeds {COLEBROOK_MAXIMUM_REYNOLDS:g}, the "
                    "upper end of the Colebrook range.")
    else:
        factor = colebrook_friction_factor(reynolds, component.roughness_m / diameter).value
        regime = "turbulent"
    return done(factor * component.length_m / diameter * dynamic, velocity, reynolds, factor,
                regime)


def solve_feed_line(
    *,
    mass_flow_kg_s: float,
    density_kg_m3: float,
    viscosity_pa_s: float | None,
    components: tuple[FeedComponent, ...] | list[FeedComponent],
) -> FeedLine:
    """Return every component's pressure drop and the series total [1]_.

    Parameters
    ----------
    mass_flow_kg_s : float
        Branch mass flow, above zero.
    density_kg_m3 : float
        Liquid density, above zero.
    viscosity_pa_s : float or None
        Dynamic viscosity, above zero; ``None`` states that it is unknown,
        which leaves every pipe unresolved.
    components : sequence of FeedComponent
        At least one, from tank outlet to injector inlet.

    Returns
    -------
    FeedLine

    Raises
    ------
    InputError
        If the line is empty, a record has the wrong type, or a
        ``velocity_head`` is anywhere but last (code ``topology_invalid``).
    DomainError
        If a scalar input is outside its domain.

    References
    ----------
    .. [1] ROCKETFORGE-2026. C. Eray, RocketForge, MIT licence, commit
           5e769dc. https://github.com/halici21/rocketforge
    """

    mdot = positive(mass_flow_kg_s, "mass_flow_kg_s")
    rho = positive(density_kg_m3, "density_kg_m3")
    mu = None if viscosity_pa_s is None else positive(viscosity_pa_s, "viscosity_pa_s")
    if not isinstance(components, (list, tuple)) or not components:
        raise InputError("The feed line needs at least one component (an unknown one may be "
                         "stated as unresolved).", code="network_empty", field="components")
    if not all(isinstance(item, FeedComponent) for item in components):
        raise InputError("Every component must be a FeedComponent.", field="components")
    line = tuple(components)
    heads = [i for i, item in enumerate(line) if item.kind == "velocity_head"]
    if heads and heads != [len(line) - 1]:
        raise InputError("The velocity head is the injector-inlet boundary: at most one, and "
                         "only as the last component.", code="topology_invalid", field="components")
    drops = tuple(_drop(i, item, mdot, rho, mu) for i, item in enumerate(line))
    unresolved = tuple(d.index for d in drops if d.pressure_drop_pa is None)
    resolved = fsum(d.pressure_drop_pa for d in drops if d.pressure_drop_pa is not None)
    closures = [abs(d.continuity_closure) for d in drops if d.continuity_closure is not None]
    return FeedLine(
        mass_flow_kg_s=mdot, density_kg_m3=rho, viscosity_pa_s=mu, components=drops,
        resolved_sum_pa=resolved, total_drop_pa=None if unresolved else resolved,
        unresolved=unresolved, ends_with_velocity_head=bool(heads),
        max_continuity_closure=max(closures, default=0.0),
    )


@dataclass(frozen=True, slots=True)
class FeedPressureClosure:
    """Required injector-inlet and tank-outlet pressure of one branch [1]_.

    Attributes
    ----------
    chamber_pressure_pa, injector_pressure_drop_pa : float
        The inputs.
    ledger : tuple of StatedTerm
        Stated terms downstream of the injector inlet, Pa.
    injector_inlet_known_pa : float
        ``p_c + dp_inj +`` the resolved ledger terms; a lower bound, since
        every ledger term is at or above zero.
    injector_inlet_required_pa : float or None
        The same sum, only when no ledger term is unresolved.
    feed_resolved_sum_pa : float
        :attr:`FeedLine.resolved_sum_pa`.
    feed_total_drop_pa : float or None
        :attr:`FeedLine.total_drop_pa`.
    tank_outlet_resolved_sum_pa : float
        ``injector_inlet_known_pa + feed_resolved_sum_pa``.
    tank_outlet_required_pa : float or None
        Required tank-outlet static pressure, only when nothing is
        unresolved.
    tank_pressure_pa : float or None
        Stated available tank-outlet pressure, if any.
    tank_margin_pa : float or None
        ``tank_pressure_pa - tank_outlet_required_pa`` when both are known;
        negative means the stated pressure is short.
    unresolved : tuple of str
        Unresolved ledger keys and ``feed[i]`` for unresolved components.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Sec. 11.5.
    """

    chamber_pressure_pa: float
    injector_pressure_drop_pa: float
    ledger: tuple[StatedTerm, ...]
    injector_inlet_known_pa: float
    injector_inlet_required_pa: float | None
    feed_resolved_sum_pa: float
    feed_total_drop_pa: float | None
    tank_outlet_resolved_sum_pa: float
    tank_outlet_required_pa: float | None
    tank_pressure_pa: float | None
    tank_margin_pa: float | None
    unresolved: tuple[str, ...]


def close_feed_pressure(
    *,
    feed: FeedLine,
    chamber_pressure_pa: float,
    injector_pressure_drop_pa: float,
    ledger: tuple[StatedTerm, ...] | list[StatedTerm],
    tank_pressure_pa: float | None = None,
) -> FeedPressureClosure:
    """Close the injector ledger with the feed line, counting each drop once [1]_.

    Parameters
    ----------
    feed : FeedLine
        Result of :func:`solve_feed_line`, tank outlet to injector inlet.
    chamber_pressure_pa : float
        Chamber pressure, above zero.
    injector_pressure_drop_pa : float
        Injector drop, above zero; for a built injector the whole-hole drop.
    ledger : sequence of StatedTerm
        Terms downstream of the injector inlet, Pa, keyed from
        :data:`LEDGER_KEYS`, each at most once; may be empty.
    tank_pressure_pa : float, optional
        Available tank-outlet pressure to compare, above zero.

    Returns
    -------
    FeedPressureClosure

    Raises
    ------
    InputError
        If a ledger key is not admitted (code ``ledger_key``; feed-line and
        valve losses belong to the network), repeats, or a ``dynamic_head``
        term not declared not applicable meets a line ending in a
        ``velocity_head`` component (code ``double_counted``).
    DomainError
        If a pressure is outside its domain.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Sec. 10.4, Eq. 10-7,
           and Sec. 11.5, Eqs. 11-6 and 11-7.
    """

    if not isinstance(feed, FeedLine):
        raise InputError("feed must be a FeedLine.", field="feed")
    pc = positive(chamber_pressure_pa, "chamber_pressure_pa")
    dp_inj = positive(injector_pressure_drop_pa, "injector_pressure_drop_pa")
    tank = None if tank_pressure_pa is None else positive(tank_pressure_pa, "tank_pressure_pa")
    terms = as_terms(ledger, "ledger")
    unique_keys(terms, "ledger")
    for term in terms:
        if term.key not in LEDGER_KEYS:
            raise InputError(
                f"Ledger term {term.key!r} is not admitted downstream of the injector inlet; "
                f"admitted keys are {', '.join(LEDGER_KEYS)}. Feed-line and valve losses are "
                "the network's and are not counted from the ledger.",
                code="ledger_key", field="ledger")
        if term.key == "dynamic_head" and term.status != "not_applicable" \
                and feed.ends_with_velocity_head:
            raise InputError(
                "The dynamic head is both a ledger term and the line's velocity-head component; "
                "rho v^2 / 2 would be counted twice. Declare the ledger term not applicable or "
                "remove the component.", code="double_counted", field="ledger")
    unresolved = [term.key for term in terms if term.status == "unresolved"]
    inlet_known = fsum([pc, dp_inj, known_sum(terms)])
    inlet_required = None if unresolved else inlet_known
    unresolved += [f"feed[{index}]" for index in feed.unresolved]
    outlet_resolved = inlet_known + feed.resolved_sum_pa
    outlet_required = None
    if inlet_required is not None and feed.total_drop_pa is not None:
        outlet_required = inlet_required + feed.total_drop_pa
    margin = None if tank is None or outlet_required is None else tank - outlet_required
    return FeedPressureClosure(
        chamber_pressure_pa=pc, injector_pressure_drop_pa=dp_inj, ledger=terms,
        injector_inlet_known_pa=inlet_known, injector_inlet_required_pa=inlet_required,
        feed_resolved_sum_pa=feed.resolved_sum_pa, feed_total_drop_pa=feed.total_drop_pa,
        tank_outlet_resolved_sum_pa=outlet_resolved, tank_outlet_required_pa=outlet_required,
        tank_pressure_pa=tank, tank_margin_pa=margin, unresolved=tuple(unresolved),
    )
