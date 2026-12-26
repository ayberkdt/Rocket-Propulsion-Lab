"""Injector elements: discharge regimes, flashing, swirl, impingement, spray and dynamics.

* :mod:`.orifice_regimes`: attached, cavitating and hydraulically flipped flow
  of a plain orifice.
* :mod:`.flashing`: liquids that boil in the orifice, from a real-fluid
  equation of state; :mod:`.nitrous_oxide` provides nitrous oxide.
* :mod:`.swirl`: flow, spray angle, sizing and dynamic response of
  pressure-swirl injectors.
* :mod:`.impinging`: sheet, breakup and drop size of like doublets, momentum
  balance of unlike doublets.
* :mod:`.spray`: drop-size distributions and the combustion planes that follow
  from vaporization.
* :mod:`.element_dynamics`: acoustics of liquid injector passages and the
  injection admittances used by :mod:`rocket_propulsion.acoustics`.
* :mod:`.gas_post`: the same for posts that carry gas at high speed.
* :mod:`.injected_state`: phase, density and sound speed of a propellant at the
  injector.
* :mod:`.coaxial_flame`: length of the flame on a coaxial element.

Total orifice area and hole count for a stated ``Cd`` are in
:mod:`rocket_propulsion.design.injector_orifice`. Derivations, checks and limits
are in ``docs/INJECTOR_ELEMENTS.md``.
"""

from . import (
    coaxial_flame,
    element_dynamics,
    flashing,
    gas_post,
    impinging,
    injected_state,
    nitrous_oxide,
    orifice_regimes,
    spray,
    swirl,
)

__all__ = [
    "coaxial_flame",
    "element_dynamics",
    "flashing",
    "gas_post",
    "impinging",
    "injected_state",
    "nitrous_oxide",
    "orifice_regimes",
    "spray",
    "swirl",
]
