"""Numerical error of a result that comes from a grid.

A calculation on a grid with spacing ``h`` differs from the solution of its equations by about ``C h^p``. The
difference between two grids shows how large that is: with twice the spacing on the coarse one, the finer value is
off by ``(fine - coarse)/(2^p - 1)`` [1]_. Models of this package state such an estimate with their results. The factor in
front of the difference was not chosen by feeling: ``scripts/grid_error_calibration.py`` holds every stated error against a
grid four times finer on 200 random cases, and the factor is one that covers at least 95 % of them. Where two parts of
an error can cancel, two grids may agree by accident; the statement then has a floor, found in the same way.

:func:`three_grids` also finds the order from the results themselves and says when they do not converge.

References
----------
.. [1] ROACHE-1998. P. J. Roache, *Verification and Validation in Computational Science and Engineering*, 1998.
.. [2] CELIK-2008. I. B. Celik et al., "Procedure for Estimation and Reporting of Uncertainty Due to
       Discretization in CFD Applications", J. Fluids Engineering 130, 078001, 2008.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite, log
from typing import Literal

from .errors import DomainError

Behaviour = Literal["converging", "oscillating", "not_converged"]


def two_grids(coarse: float, fine: float, *, factor: float, floor: float = 0.0, scale: float | None = None) -> float:
    """Half-width of the error of ``fine``: ``factor |fine - coarse|``, and at least ``floor`` times ``scale`` or ``|fine|``."""
    return max(factor * abs(fine - coarse), floor * (abs(fine) if scale is None else abs(scale)))


@dataclass(frozen=True, slots=True)
class GridStudy:
    """One quantity on three grids.

    Attributes
    ----------
    values : tuple of float
        From the coarsest to the finest grid.
    behaviour : {"converging", "oscillating", "not_converged"}
        *converging*: the second change is smaller than the first and has its sign. *oscillating*: smaller with the
        other sign. *not_converged*: not smaller.
    order : float or None
        Observed order, for a converging quantity.
    extrapolated : float or None
        Estimate of the value on an infinitely fine grid.
    error : float
        Half-width around the finest value. For a quantity that does not converge it is the range of the three
        values and no statement about the solution.
    """

    values: tuple[float, float, float]
    behaviour: Behaviour
    order: float | None
    extrapolated: float | None
    error: float


def three_grids(values: Sequence[float], *, design_order: float, refinement: float = 2.0) -> GridStudy:
    """Order, extrapolated value and error from three systematically refined grids [1]_ [2]_.

    The error is 1.25 times the distance to the extrapolated value while the observed order lies within a tenth of the
    design order, and three times that distance otherwise. An order above the design order is replaced by it,
    because it only shows that the coarse grid was not yet in the range where errors fall regularly.

    Parameters
    ----------
    values : sequence of float
        Results from the coarsest to the finest grid.
    design_order : float
        Order that the scheme should have.
    refinement : float
        Ratio of the spacings of neighbouring grids.

    References
    ----------
    .. [1] ROACHE-1998. Grid convergence index with the factors 1.25 and 3.
    .. [2] CELIK-2008. Reporting of discretisation errors.
    """
    if len(values) != 3 or not all(isfinite(value) for value in values):
        raise DomainError("Three finite values are needed.", field="values")
    if not (refinement > 1.0 and design_order > 0.0):
        raise DomainError("The grids must be refined and the order positive.", field="refinement")
    coarse, medium, fine = (float(value) for value in values)
    first, second = medium - coarse, fine - medium
    if second == 0.0:
        return GridStudy((coarse, medium, fine), "converging", design_order, fine, 0.0)
    if abs(second) >= abs(first):
        return GridStudy((coarse, medium, fine), "not_converged", None, None, max(values) - min(values))
    if first * second < 0.0:
        return GridStudy((coarse, medium, fine), "oscillating", None, None, max(values) - min(values))
    observed = log(first / second) / log(refinement)
    used = min(max(observed, 0.5), design_order)
    distance = second / (refinement ** used - 1.0)
    factor = 1.25 if abs(observed / design_order - 1.0) <= 0.1 else 3.0
    return GridStudy((coarse, medium, fine), "converging", observed, fine + distance, factor * abs(distance))
