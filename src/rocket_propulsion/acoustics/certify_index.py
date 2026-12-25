"""Proof that a time lag needs at least a certain interaction index to sustain an oscillation.

:func:`.chamber_modes.neutral_curve` follows the response that a mode needs from one frequency to the next, looks for others
at some of them, and returns the smallest interaction index that it meets. This module proves in the ball arithmetic of
:mod:`.certify` that no smaller one sustains an oscillation in the range.

For all time lags and all interaction indices up to ``n_0`` the responses ``n (1 - exp(-i omega tau))`` fill the disc
``|R - n_0| <= n_0``. At a given frequency the dispersion function is a polynomial in ``R``. With ``R = n_0 (1 - z)`` the
question is whether ``p(z) = c_0 + c_1 z + ... + c_m z^m`` has a zero with ``|z| <= 1``.

*Coefficients.* For ``m + 1`` fixed responses, whose ``z`` are roots of unity, the function is followed along the imaginary axis. On each piece it is a
polynomial in the frequency, with a bound of what this leaves out. The coefficients are linear in these ``m + 1`` functions.

*Zeros.* On the circle ``p`` is as large as ``p*(z) = z^m conj(p(1/conj(z)))``. If ``|c_0| > |c_m|``, Rouché's theorem gives
``p`` and ``p - (c_m/conj(c_0)) p*`` equally many zeros in the disc, and the second has a lower degree. A constant that is left at the end
proves that there is none. If ``|c_0| < |c_m|`` at some step there is one, because the product of all zeros is then below one.

As in :mod:`.certify` the statement is about the equations that the library solves, without absorbers, and the package
``python-flint`` is needed.

References
----------
.. [1] ARB-JOHANSSON-2017. F. Johansson, IEEE Trans. Computers 66(8), 1281-1292, 2017.
"""

from __future__ import annotations

import cmath
from collections.abc import Sequence
from copy import copy
from dataclasses import dataclass
from math import inf, pi
from typing import Any

from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.validation import numeric_range_guard, real
from rocket_propulsion.thermochemistry.combustion_instability import transverse_eigenvalue

from ._checks import counting
from .certify import Ball, _BallChamber, _Enclosure, _flint, _precision, _refuse_short_waves
from .chamber_modes import AcousticChamber, NeutralCurve, _Family

__all__ = ["IndexCertificate", "certify_interaction_index"]

#: What the polynomials in the frequency may leave out, as a share of the function in the middle of the piece.
_LEFT_OUT = 1e-6


@dataclass(frozen=True, slots=True)
class IndexCertificate:
    """Proven bounds of the smallest interaction index for one transverse pattern in a range of frequencies.

    Attributes
    ----------
    tangential_order, radial_index : int
        The pattern.
    minimum_frequency_hz, maximum_frequency_hz : float
    insufficient_index : float
        With this interaction index or a smaller one no time lag sustains an oscillation of the pattern in the range.
    sufficient_index : float
        With this one a time lag does, at ``frequency_hz``.
    frequency_hz : float
    pieces : int
        Pieces into which the range was cut.
    evaluations : int
        Values of the dispersion function, each a ball.
    """

    tangential_order: int
    radial_index: int
    minimum_frequency_hz: float
    maximum_frequency_hz: float
    insufficient_index: float
    sufficient_index: float
    frequency_hz: float
    pieces: int
    evaluations: int


def _zero_in_disc(coefficients: Sequence[Ball]) -> bool | None:
    """Whether a polynomial has a zero with ``|z| <= 1``; None if its coefficients are not known well enough."""
    left = list(coefficients)
    while len(left) > 1:
        first, last = left[0], left[-1]
        if abs(first) < abs(last):
            return True
        if not abs(first) > abs(last):
            return None
        share = last / first.conjugate()
        left = [one - share * two.conjugate() for one, two in zip(left[:-1], left[:0:-1], strict=True)]
    return False


class _Responses:
    """The polynomial ``p(z)`` of a chamber for one ``n_0``, at one frequency and on a piece of the imaginary axis."""

    def __init__(self, family: _Family, eigenvalue: float, largest: float, flint: Any, budget: int) -> None:
        self.flint, self.largest = flint, largest
        count = len(family.planes) + 1
        chamber = _BallChamber(family, eigenvalue, eigenvalue / family.chamber.radius_m, [1.0 + 0j])
        self.bits, self.functions = chamber.bits, []
        with _precision(flint, self.bits):
            responses = [largest * (1.0 - cmath.exp(-2j * pi * k / count)) for k in range(count)]
            places = [1 - flint.acb(response) / largest for response in responses]
            self.weights = flint.acb_mat([[place ** k for k in range(count)] for place in places]).inv()
            for response in responses:
                function = copy(chamber)
                function.delays = [(response, 0.0)]
                self.functions.append(_Enclosure(function, flint, budget, _LEFT_OUT))

    @property
    def evaluations(self) -> int:
        return sum(function.evaluations for function in self.functions)

    def at(self, s: complex) -> list[Ball]:
        """Coefficients at one frequency."""
        values = self.flint.acb_mat([[function(self.flint.acb(s))[0]] for function in self.functions])
        found: list[Ball] = (self.weights * values).entries()
        return found

    def along(self, start: complex, stop: complex, guess: float) -> tuple[tuple[list[Ball], list[Ball]] | None, float, float]:
        """Coefficients on a piece as polynomials of ``-1 <= x <= 1``, with what they leave out. The rest is as for :meth:`_Enclosure.polynomial`."""
        acb, arb, longest, radius, parts = self.flint.acb, self.flint.arb, inf, guess, []
        for function in self.functions:
            part, most, radius = function.polynomial(start, stop, radius)
            longest = min(longest, most)
            if part is None:
                return None, longest, radius
            parts.append(part)
        rows = self.weights.tolist()
        tails = [sum((weight.abs_upper() * part[1] for weight, part in zip(row, parts, strict=True)), arb(0)).upper() for row in rows]
        return ([sum((weight * part[0] for weight, part in zip(row, parts, strict=True)), self.flint.acb_poly([0])) for row in rows],
                [acb(arb(0, tail), arb(0, tail)) for tail in tails]), longest, radius

    def clear(self, polynomials: list[Ball], tails: list[Ball]) -> tuple[bool | None, float]:
        """Whether no zero lies in the disc on the whole piece, and a place ``x`` where one does."""
        arb, stack = self.flint.arb, [(-1.0, 1.0)]
        while stack:
            low, high = stack.pop()
            middle, half = 0.5 * (low + high), 0.5 * (high - low)
            found = _zero_in_disc([item(arb(middle, half)) + tail for item, tail in zip(polynomials, tails, strict=True)])
            if found is False:
                continue
            if found or _zero_in_disc([item(arb(middle)) + tail for item, tail in zip(polynomials, tails, strict=True)]):
                return False, middle
            if half < 1e-7:
                return None, middle
            stack += [(low, middle), (middle, high)]
        return True, 0.0

    def smallest_index(self, s: complex) -> float | None:
        """Smallest interaction index at one frequency, for a message: from all zeros of the polynomial, but without a bound of its error."""
        try:
            zeros = self.flint.acb_poly([item.mid() for item in self.at(s)]).roots()
        except ValueError:  # two zeros that cannot be told apart
            return None
        responses = [complex(self.largest * (1 - zero)) for zero in zeros]
        return min((abs(response) ** 2 / (2.0 * response.real) for response in responses if response.real > 0.0), default=None)

    def sufficient(self, s: complex, response: complex) -> float | None:
        """Upper bound of the interaction index of a zero that is proven to lie next to ``response``."""
        arb, acb, poly = self.flint.arb, self.flint.acb, self.flint.acb_poly
        polynomial, place = poly(self.at(s)), 1 - acb(response) / self.largest
        slope = polynomial.derivative()
        for _ in range(4):
            place = (place - polynomial(place) / slope(place)).mid()
        value, first, *others = polynomial(poly([place, 1])).coeffs()
        radius = (2 * abs(value) / abs(first)).upper()
        if not first.abs_lower() * radius > value.abs_upper() + sum((item.abs_upper() * radius ** (k + 2) for k, item in enumerate(others)), arb(0)):
            return None
        around = self.largest * (1 - place - acb(arb(0, radius), arb(0, radius)))
        index = (around.real ** 2 + around.imag ** 2) / (2 * around.real)
        return float(index.upper()) * (1.0 + 1e-15) if around.real > 0 else None


@numeric_range_guard("chamber")
def certify_interaction_index(chamber: AcousticChamber, curve: NeutralCurve, *, gap: float = 1.0e-3,
                              maximum_evaluations: int = 100000) -> IndexCertificate:
    """Prove the smallest interaction index of a neutral curve [1]_.

    The proof covers every oscillation of the transverse pattern in the frequency range of the curve, whatever its time lag,
    also those of a neighbouring mode whose own curve enters the range.

    Parameters
    ----------
    chamber : AcousticChamber
        Without absorbers.
    curve : NeutralCurve
        From :func:`~.chamber_modes.neutral_curve` for this chamber. A smaller ``relative_span`` keeps the curve of the next
        mode out of the range.
    gap : float, optional
        Share by which the proven bound may lie below the smallest index of the curve, 1e-6 to 0.5.
    maximum_evaluations : int, optional
        For each of the responses, one more than the chamber has combustion planes.

    Returns
    -------
    IndexCertificate

    Raises
    ------
    FeatureUnavailableError
        Without ``python-flint``.
    DomainError
        With the code ``no_ball_arithmetic`` for absorbers, and with ``nozzle_frequency_limit`` as for
        :func:`~.certify.certify_modes`.
    ConvergenceError
        With the code ``smaller_index`` when a time lag with a smaller interaction index is proven to sustain an oscillation in the
        range. The details name a frequency at which it does and the smallest index there. With the code
        ``undecided`` when the bounds are too wide.

    References
    ----------
    .. [1] ARB-JOHANSSON-2017. IEEE Trans. Computers 66(8), 1281-1292, 2017.
    """
    if not isinstance(chamber, AcousticChamber) or chamber.nozzle_flow is None:
        raise DomainError("chamber must be an AcousticChamber with combustion and a nozzle.", field="chamber")
    if chamber.absorbers:
        raise DomainError("Absorbers have no version in ball arithmetic.", field="chamber", code="no_ball_arithmetic")
    if (not isinstance(curve, NeutralCurve) or curve.minimum_interaction_index is None or curve.critical_time_lag_s is None
            or curve.critical_frequency_hz is None):
        raise DomainError("curve must be a NeutralCurve with a smallest interaction index.", field="curve")
    share = real(gap, "gap")
    if not 1.0e-6 <= share <= 0.5:
        raise DomainError("gap must be from 1e-6 to 0.5.", field="gap")
    budget = counting(maximum_evaluations, "maximum_evaluations", 100, 10 ** 8)
    flint, mode = _flint(), curve.mode
    largest = (1.0 - share) * curve.minimum_interaction_index
    low, high = 2.0 * pi * curve.points[0].frequency_hz, 2.0 * pi * curve.points[-1].frequency_hz
    _refuse_short_waves(chamber, high, "curve")
    work = _Responses(_Family(chamber, mode.tangential_order, (mode.radial_index,)),
                      transverse_eigenvalue(mode.tangential_order, mode.radial_index), largest, flint, budget)
    with _precision(flint, work.bits):
        place, pieces = low, 0
        step = radius = 0.125 * (high - low)
        while place < high:
            end = high if high - place <= 1.0001 * step else place + step
            found, longest, radius = work.along(1j * place, 1j * end, radius)
            if found is None:
                step = min(0.9 * longest, 0.9 * (end - place))
            else:
                clear, where = work.clear(*found)
                if clear is False:
                    s = 1j * (place + 0.5 * (1.0 + where) * (end - place))
                    raise ConvergenceError(
                        "A time lag with a smaller interaction index sustains an oscillation in this range of frequencies.", code="smaller_index",
                        field="curve", details={"frequency_hz": s.imag / (2.0 * pi), "interaction_index": work.smallest_index(s), "proven_below": largest})
                if clear:
                    pieces += 1
                    place, step = end, 0.9 * longest
                    continue
                step = 0.5 * (end - place)
            if step < 1e-9 * high:
                raise ConvergenceError("The bounds are too wide for a proof.", code="undecided", details={"frequency_hz": place / (2.0 * pi)})
        omega = 2.0 * pi * curve.critical_frequency_hz
        sufficient = work.sufficient(1j * omega, curve.minimum_interaction_index * (1.0 - cmath.exp(-1j * omega * curve.critical_time_lag_s)))
        if sufficient is None:
            raise ConvergenceError("No response next to that of the curve is proven to sustain the mode.", code="undecided",
                                   details={"frequency_hz": curve.critical_frequency_hz})
        return IndexCertificate(mode.tangential_order, mode.radial_index, curve.points[0].frequency_hz, curve.points[-1].frequency_hz,
                                largest, sufficient, curve.critical_frequency_hz, pieces, work.evaluations)
