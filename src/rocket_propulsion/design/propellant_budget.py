"""Propellant budget of one branch: usable, reserve, residual and loaded mass.

With the expulsion efficiency ``eta`` of the propellant present at the start
of the burn (the expellable fraction of the propellant initially present
[1]_), the bookkeeping is::

    m_usable    = mdot t                                  steady consumption
    m_available = m_usable + allowances + m_reserve       must be expellable
    m_present   = m_available / eta                       (eta stated), or
                = m_available + m_residual                (residual parts stated)
    m_residual  = m_present - m_available                 unavailable
    m_loaded    = m_present + m_boiloff                   lost before the burn

Allowances leave through the outlet without being part of the steady burn
(start and shutdown transients, chill-down through the engine, others the
caller names). The reserve is propellant kept expellable for contingencies.
Boil-off evaporates before the burn: it is loaded but never present for
expulsion, so it is not divided by ``eta``.

Nothing is defaulted. The reserve, every allowance, the residual statement
and the boil-off are each resolved, declared not applicable, or unresolved.
**An unresolved term keeps every total that needs it unresolved; it is never
counted as zero.** The minimum known loaded mass, the sum over the known
terms, is always returned; because every term is at or above zero, the load
is at least that.

SI units: kg, kg/s, s.

References
----------
.. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
       Elements", 9th ed., Wiley, 2017, Sec. 6.2 (expulsion efficiency) and
       Sec. 11.1 (propellant budget). The section numbers are those of [2]_;
       the book was not available when this module was written.
.. [2] ROCKETFORGE-2026. C. Eray, RocketForge,
       ``rocketforge/engineering/propulsion_system/inventory.py``, MIT
       licence, commit 5e769dc. https://github.com/halici21/rocketforge
"""

from __future__ import annotations

from dataclasses import dataclass
from math import fsum
from typing import Literal

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.metadata import ModelMetadata, ValidityRange
from rocket_propulsion.core.validation import real

from ._checks import StatedTerm, as_terms, known_sum, positive, unique_keys

ResidualMode = Literal["expulsion_efficiency", "residual_mass", "unresolved"]
"""How the unavailable propellant is stated."""

RESIDUAL_MODES: tuple[ResidualMode, ...] = ("expulsion_efficiency", "residual_mass", "unresolved")

PROPELLANT_BUDGET_METADATA = ModelMetadata(
    model="propellant budget of one branch with explicit unresolved terms",
    version="1.0",
    assumptions=(
        "Usable mass is the steady flow times the burn time",
        "Expulsion efficiency applies to the propellant present at the start of the burn",
        "Boil-off is loaded but not present for expulsion",
        "An unresolved term leaves every total that needs it unresolved, never zero",
    ),
    units={"mass": "kg", "mass_flow": "kg/s", "time": "s"},
    validity=(ValidityRange("expulsion_efficiency", 0.0, 1.0, "1", inclusive_minimum=False),),
    references=("SUTTON-BIBLARZ-2017", "ROCKETFORGE-2026"),
)


@dataclass(frozen=True, slots=True)
class ResidualStatement:
    """How the unavailable (residual) propellant of a branch is stated [1]_.

    Attributes
    ----------
    mode : {"expulsion_efficiency", "residual_mass", "unresolved"}
        ``expulsion_efficiency``: ``eta`` is stated; ``residual_mass``: the
        parts of the residual (tank residual, trapped line, ...) are stated as
        terms; ``unresolved``: not known.
    expulsion_efficiency : float or None
        ``eta`` in (0, 1]; present exactly in ``expulsion_efficiency`` mode.
    terms : tuple of StatedTerm
        Residual parts, kg; non-empty exactly in ``residual_mass`` mode.
    reason : str
        Why the residual is unknown; required in ``unresolved`` mode.

    Raises
    ------
    InputError
        If the mode is unknown or its companion fields do not match it.
    DomainError
        If ``eta`` is outside (0, 1].

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Sec. 6.2.
    """

    mode: ResidualMode
    expulsion_efficiency: float | None = None
    terms: tuple[StatedTerm, ...] = ()
    reason: str = ""

    def __post_init__(self) -> None:
        if self.mode not in RESIDUAL_MODES:
            raise InputError(f"Residual mode must be one of {', '.join(RESIDUAL_MODES)}.",
                             field="residual.mode")
        terms = as_terms(self.terms, "residual.terms")
        object.__setattr__(self, "terms", terms)
        if (self.expulsion_efficiency is not None) != (self.mode == "expulsion_efficiency"):
            raise InputError("An expulsion efficiency is given exactly in expulsion_efficiency mode.",
                             field="residual.expulsion_efficiency")
        if self.expulsion_efficiency is not None:
            eta = positive(real(self.expulsion_efficiency, "expulsion_efficiency"),
                           "expulsion_efficiency")
            if eta > 1.0:
                raise DomainError("expulsion_efficiency must be at most 1.",
                                  field="expulsion_efficiency")
            object.__setattr__(self, "expulsion_efficiency", eta)
        if bool(terms) != (self.mode == "residual_mass"):
            raise InputError("Residual parts are stated, at least one, exactly in residual_mass mode.",
                             field="residual.terms")
        unique_keys(terms, "residual.terms")
        if not isinstance(self.reason, str):
            raise InputError("The residual reason must be text.", field="residual.reason")
        if self.mode == "unresolved" and not self.reason.strip():
            raise InputError("An unresolved residual must say why.", field="residual.reason")


@dataclass(frozen=True, slots=True)
class PropellantBudget:
    """Propellant budget of one branch [1]_.

    Totals are ``None`` while a term they need is unresolved; the
    ``minimum_known_*`` sums are always set.

    Attributes
    ----------
    usable_kg : float
        ``mdot t``.
    reserve_kg, allowances_kg : float or None
        Reserve and the sum of the allowances; zero when declared not
        applicable.
    available_kg : float or None
        ``usable + allowances + reserve``.
    minimum_known_available_kg : float
        The same sum over the resolved terms.
    residual_kg : float or None
        Unavailable propellant.
    expulsion_efficiency : float or None
        Stated, or ``available / present`` from stated residual parts.
    present_kg : float or None
        Propellant present at the start of the burn.
    boiloff_kg : float or None
        Lost before the burn.
    loaded_kg : float or None
        ``present + boiloff``.
    minimum_known_loaded_kg : float
        The load is at least this.
    unresolved : tuple of str
        Keys of the unresolved terms, in input order.
    balance_closure : float or None
        ``(available + residual + boiloff) / loaded - 1``.
    efficiency_closure : float or None
        ``(present - residual) / present / eta - 1``.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Secs. 6.2 and 11.1.
    """

    usable_kg: float
    reserve_kg: float | None
    allowances_kg: float | None
    available_kg: float | None
    minimum_known_available_kg: float
    residual_kg: float | None
    expulsion_efficiency: float | None
    present_kg: float | None
    boiloff_kg: float | None
    loaded_kg: float | None
    minimum_known_loaded_kg: float
    unresolved: tuple[str, ...]
    balance_closure: float | None
    efficiency_closure: float | None


def _value(term: StatedTerm) -> float | None:
    if term.status == "unresolved":
        return None
    return term.contribution


def propellant_budget(
    *,
    mass_flow_kg_s: float,
    burn_time_s: float,
    reserve: StatedTerm,
    allowances: tuple[StatedTerm, ...] | list[StatedTerm],
    residual: ResidualStatement,
    boiloff: StatedTerm,
) -> PropellantBudget:
    """Return the usable, reserve, residual and loaded mass of one branch [1]_.

    Parameters
    ----------
    mass_flow_kg_s : float
        Steady branch mass flow, above zero.
    burn_time_s : float
        Burn time, above zero.
    reserve : StatedTerm
        Reserve propellant, kg.
    allowances : sequence of StatedTerm
        Other propellant expelled outside the steady burn, kg; may be empty.
    residual : ResidualStatement
        How the unavailable propellant is stated.
    boiloff : StatedTerm
        Propellant lost before the burn, kg.

    Returns
    -------
    PropellantBudget

    Raises
    ------
    InputError
        If a record has the wrong type or two terms share a key.
    DomainError
        If the mass flow or burn time is outside its domain.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket
           Propulsion Elements", 9th ed., Wiley, 2017, Secs. 6.2 and 11.1.
    """

    mdot = positive(mass_flow_kg_s, "mass_flow_kg_s")
    burn = positive(burn_time_s, "burn_time_s")
    for name, term in (("reserve", reserve), ("boiloff", boiloff)):
        if not isinstance(term, StatedTerm):
            raise InputError(f"{name} must be a stated term.", field=name)
    if not isinstance(residual, ResidualStatement):
        raise InputError("residual must be a ResidualStatement.", field="residual")
    extra = as_terms(allowances, "allowances")
    unique_keys((reserve, *extra, *residual.terms, boiloff), "terms")

    usable = mdot * burn
    expelled = (reserve, *extra)
    unresolved = [term.key for term in expelled if term.status == "unresolved"]
    known_available = fsum([usable, known_sum(expelled)])
    available = None if unresolved else known_available

    eta: float | None = None
    residual_mass: float | None = None
    present: float | None = None
    known_residual = 0.0
    if residual.mode == "expulsion_efficiency":
        stated = residual.expulsion_efficiency
        if stated is None:  # excluded by ResidualStatement; kept for the type checker
            raise InputError("The expulsion efficiency is missing.", field="residual")
        eta = stated
        known_residual = known_available / eta - known_available
        if available is not None:
            present = available / eta
            residual_mass = present - available
    elif residual.mode == "residual_mass":
        parts_unresolved = [t.key for t in residual.terms if t.status == "unresolved"]
        unresolved += parts_unresolved
        known_residual = known_sum(residual.terms)
        if not parts_unresolved:
            residual_mass = known_residual
            if available is not None:
                present = available + residual_mass
                eta = available / present
    else:
        unresolved.append("residual")

    boiloff_mass = _value(boiloff)
    if boiloff_mass is None:
        unresolved.append(boiloff.key)
    loaded = None if present is None or boiloff_mass is None else present + boiloff_mass
    extra_sum = None if any(t.status == "unresolved" for t in extra) else known_sum(extra)
    balance = None
    if loaded is not None and available is not None and residual_mass is not None \
            and boiloff_mass is not None:
        balance = fsum([available, residual_mass, boiloff_mass]) / loaded - 1.0
    efficiency = None
    if present is not None and eta is not None and residual_mass is not None:
        efficiency = (present - residual_mass) / present / eta - 1.0
    return PropellantBudget(
        usable_kg=usable, reserve_kg=_value(reserve), allowances_kg=extra_sum,
        available_kg=available, minimum_known_available_kg=known_available,
        residual_kg=residual_mass, expulsion_efficiency=eta, present_kg=present,
        boiloff_kg=boiloff_mass, loaded_kg=loaded,
        minimum_known_loaded_kg=fsum([known_available, known_residual, boiloff.contribution]),
        unresolved=tuple(unresolved), balance_closure=balance, efficiency_closure=efficiency,
    )
