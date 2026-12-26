"""Response of evaporating drops to a pressure oscillation.

Where the burning rate is limited by vaporization, the interaction index and the
time lag need not be guessed: the drop itself decides how it answers the
pressure. Heidmann and Wieber [1]_ reduced that to a drop of mean mass that is
fed at a constant rate and evaporates at the rate ``w``.

Model. ``w`` varies with the drop mass as ``M^(1/2)`` (heat and mass transfer of a
drop in a fast gas), with the gas density through the Reynolds number as
``p^(1/2)``, and with the vapour pressure ``p_v`` at the drop surface through the
transfer potential ``ln(p/(p - p_v))``. In relative perturbations::

    w' = M'/2 + p'/2 + beta (p_v' - p'),      beta = x/((1 - x) ln(1/(1 - x))),  x = p_v/p
    t_v dM'/dt = -w'                          mean lifetime t_v = M/w
    t_p dp_v'/dt = q' - w',   q' = M'/2 + p'/2      heat stored in the drop

The last line is the heat balance of the drop with the vapour pressure curve,
``t_p/t_v = c R_v T^2/h^2`` for a liquid of heat capacity ``c`` and latent heat ``h``
whose vapour has the gas constant ``R_v``. Eliminating the drop gives::

    R(s) = w'/p' = (2 t_v s)/(1 + 2 t_v s) * (beta + (1 - 2 beta) t_p s)/(2 (beta + t_p s))

* Slow changes: ``R = 0``. All that is injected burns, whatever the pressure.
* Fast changes: ``R = 1/2 - beta < 0``. The drop has no time to warm up, and a higher
  pressure hinders the vapour.
* In between the drop follows the pressure and drives it; the largest real part
  is 0.4 to 0.6.

The equations were set up here from the statements of [1]_, because the formula
is not legible in the scanned report. With the properties of heptane at
2 MPa they give a largest in-phase response of 0.415; the report states 0.42 for
its linear analysis.

Limits: a pressure below the critical pressure of the liquid, one drop size, a
uniform drop temperature, constant gas temperature, no response to the
velocity. Drops that are injected cold drive more strongly: the report finds 0.8
for them numerically, and :mod:`~rocket_propulsion.acoustics.spray_response`
follows them. Liquid oxygen above 5 MPa has no surface in this sense, and
the model does not describe it.

References
----------
.. [1] NASA-TN-D-3749-HEIDMANN-WIEBER-1966. M. F. Heidmann and P. R. Wieber,
       NASA TN D-3749, 1966, https://ntrs.nasa.gov/citations/19670003840
"""

from __future__ import annotations

from dataclasses import dataclass
from math import log1p

from rocket_propulsion.core.errors import DomainError

from ._checks import positive

__all__ = ["HALF_LIFE_OVER_MEAN_LIFETIME", "VaporizationResponse", "heat_storage_ratio"]

#: Time in which half of a spray evaporates over the mean lifetime of the single drop [1]_.
HALF_LIFE_OVER_MEAN_LIFETIME = 4.5


def heat_storage_ratio(*, liquid_heat_capacity_j_kg_k: float, latent_heat_j_kg: float, temperature_k: float,
                       vapor_gas_constant_j_kg_k: float) -> float:
    """``t_p/t_v = c R_v T^2/h^2``: heat to warm the drop over heat to evaporate it.

    It follows from the drop heat balance ``M c dT/dt = q - w h`` and the vapour
    pressure curve ``d ln(p_v)/d ln(T) = h/(R_v T)``.

    Parameters
    ----------
    liquid_heat_capacity_j_kg_k, latent_heat_j_kg : float
        Liquid at the drop temperature.
    temperature_k : float
        Drop temperature.
    vapor_gas_constant_j_kg_k : float
        Gas constant of the vapour.
    """
    heat = positive(latent_heat_j_kg, "latent_heat_j_kg")
    return (positive(liquid_heat_capacity_j_kg_k, "liquid_heat_capacity_j_kg_k")
            * positive(vapor_gas_constant_j_kg_k, "vapor_gas_constant_j_kg_k")
            * positive(temperature_k, "temperature_k") ** 2 / heat ** 2)


@dataclass(frozen=True, slots=True)
class VaporizationResponse:
    """``R(s)`` of evaporating drops, driven by the pressure where they are [1]_.

    It has no pole at a frequency above zero, so chamber modes can be counted
    with it directly.

    Attributes
    ----------
    mean_lifetime_s : float
        ``t_v``. The time in which half of the spray evaporates is about 4.5
        times as long; :meth:`from_half_life` converts it.
    vapor_pressure_ratio : float
        Vapour pressure at the drop over the chamber pressure, between 0 and 1.
    heat_storage_ratio : float
        ``t_p/t_v``, see :func:`heat_storage_ratio`.

    References
    ----------
    .. [1] NASA-TN-D-3749-HEIDMANN-WIEBER-1966. NASA TN D-3749, 1966,
           https://ntrs.nasa.gov/citations/19670003840
    """

    mean_lifetime_s: float
    vapor_pressure_ratio: float
    heat_storage_ratio: float

    def __post_init__(self) -> None:
        for name in ("mean_lifetime_s", "vapor_pressure_ratio", "heat_storage_ratio"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        if self.vapor_pressure_ratio >= 1.0:
            raise DomainError("The vapour pressure must stay below the chamber pressure; a supercritical drop "
                              "has no vapour pressure.", field="vapor_pressure_ratio")

    @classmethod
    def from_half_life(cls, half_life_s: float, vapor_pressure_ratio: float,
                       storage_ratio: float) -> VaporizationResponse:
        """Response for the time in which half of the spray evaporates."""
        return cls(positive(half_life_s, "half_life_s") / HALF_LIFE_OVER_MEAN_LIFETIME, vapor_pressure_ratio,
                   storage_ratio)

    @property
    def transfer_exponent(self) -> float:
        """``beta``: relative change of the transfer potential per relative change of the vapour pressure."""
        ratio = self.vapor_pressure_ratio
        return ratio / ((1.0 - ratio) * -log1p(-ratio))

    def __call__(self, s: complex) -> complex:
        beta = self.transfer_exponent
        mass = 2.0 * self.mean_lifetime_s * s
        heat = self.heat_storage_ratio * self.mean_lifetime_s * s
        return mass / (1.0 + mass) * (beta + (1.0 - 2.0 * beta) * heat) / (2.0 * (beta + heat))
