"""Linear and weakly nonlinear acoustics of rocket combustion chambers, and pogo.

* :mod:`.nozzle_admittance`: the choked nozzle as a boundary of longitudinal
  and transverse modes.
* :mod:`.absorbers`: Helmholtz and quarter-wave absorbers with viscous,
  thermal and jet losses.
* :mod:`.combustion_response`: sensitive-time-lag and injection-coupled
  response functions ``R(s)``.
* :mod:`.vaporization_response`: response of an evaporating spray.
* :mod:`.transfer_function`: response fitted to a measured or simulated table.
* :mod:`.gas_profile`: density, sound speed and velocity along a chamber in which
  the propellant is still burning.
* :mod:`.chamber_modes`: frequencies, growth rates, energy budgets and neutral
  curves of the complete chamber.
* :mod:`.sensitivity`: derivatives of modes and of the smallest interaction index.
* :mod:`.contour_roots`: counting and locating the zeros of an analytic
  function, so that a list of modes is complete.
* :mod:`.certify`, :mod:`.certify_index`: proof of a list of modes and of the smallest
  interaction index; not imported here, because they need ``python-flint``.
* :mod:`.limit_cycle`: amplitude of an unstable longitudinal mode.
* :mod:`.pogo`: longitudinal oscillation of a vehicle with its feed lines, pumps and thrust.

The derivations, checks and limits are in ``docs/ACOUSTIC_STABILITY.md`` and ``docs/POGO.md``.
"""

from . import (
    absorbers,
    chamber_modes,
    combustion_response,
    contour_roots,
    gas_profile,
    limit_cycle,
    nozzle_admittance,
    pogo,
    sensitivity,
    transfer_function,
    vaporization_response,
)

__all__ = [
    "absorbers",
    "chamber_modes",
    "combustion_response",
    "contour_roots",
    "gas_profile",
    "limit_cycle",
    "nozzle_admittance",
    "pogo",
    "sensitivity",
    "transfer_function",
    "vaporization_response",
]
