r"""Derivatives of chamber modes and of the smallest interaction index.

At a mode the dispersion function vanishes, ``D(s, p) = 0``, and it stays zero when an input ``p``
changes. The converged mode is therefore enough for its derivative [1]_:

.. math:: \frac{ds}{dp} = -\frac{\partial D/\partial p}{\partial D/\partial s}

``dD/dp`` takes two evaluations of the dispersion function at the fixed ``s``; nothing is searched
again. The same holds for the response ``R`` that keeps a mode at one amplitude, which gives the
derivative of the smallest interaction index: at the lowest point of a neutral curve a change of the
frequency does not change the index, so only the direct effect of the input remains.

A derivative is a straight line. It ranks inputs and carries small uncertainties. In 100 random chambers
whose flame grew or shrank by 10 % the line missed 1 % of the change of the growth rate in the median
and 18 % at worst, with tubes tuned to the mode 3 % and 57 % (``scripts/linear_range.py``). Where a second
mode is near, the line is shorter still, and where two modes meet there is none [2]_. The distance to the
next mode is part of every result.

References
----------
.. [1] GRIEWANK-WALTHER-2008. A. Griewank and A. Walther, "Evaluating Derivatives", 2nd ed.,
       SIAM, 2008, https://doi.org/10.1137/1.9780898717761 (bibliographic citation).
.. [2] ORCHINI-2020. A. Orchini, L. Magri, C. F. Silva, G. A. Mensah and J. P. Moeck, J. Fluid
       Mechanics 903, A37, 2020, https://doi.org/10.1017/jfm.2020.586 (abstract read).
"""

from __future__ import annotations

import cmath
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from math import pi

from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.numerics import complex_sum, difference_rule
from rocket_propulsion.core.validation import numeric_range_guard

from ._checks import positive
from .chamber_modes import (
    AcousticChamber,
    ChamberMode,
    NeutralCurve,
    _Drive,
    _family_of,
    _freeze_velocities,
    _Response,
    _solve_window,
)
from .combustion_response import CombustionResponse
from .contour_roots import Rectangle

__all__ = ["IndexDerivative", "ModeDerivative", "ModeDerivatives", "index_derivatives", "mode_derivatives"]

#: Chamber and burning-rate response for one set of input values.
ChamberBuilder = Callable[[Mapping[str, float]], tuple[AcousticChamber, CombustionResponse | None]]

#: Two modes closer than this share of the angular frequency give a warning.
NEAR_MODE = 0.01
#: Relative step of the differences. The error of the difference falls with its square; below 1e-6 rounding takes over.
_STEP = 3.0e-5
#: Distance over which a supplied mode may differ from the zero near it and still be the same mode.
_OWN_MODE = 1.0e-3


@dataclass(frozen=True, slots=True)
class ModeDerivative:
    """Change of one mode per unit of one input.

    Attributes
    ----------
    input : str
        Name of the input.
    value : float
        Its value at the mode.
    growth_rate : float
        Change of the growth rate in 1/s per unit of the input.
    frequency : float
        Change of the frequency in Hz per unit of the input.
    """

    input: str
    value: float
    growth_rate: float
    frequency: float


@dataclass(frozen=True, slots=True)
class ModeDerivatives:
    """Derivatives of one mode and how far they can be trusted.

    Attributes
    ----------
    mode : ChamberMode
        The mode as supplied.
    derivatives : tuple of ModeDerivative
        In the order of the names. An input at whose value the mode jumps is missing.
    nearest_mode_distance : float or None
        Distance ``|s - s'|/omega`` to the next mode of the same family; None when there is none within
        twice :data:`NEAR_MODE`.
    warnings : tuple of WarningMessage
        ``no_derivative`` for inputs at which the mode jumps, ``modes_close`` when the distance is below
        :data:`NEAR_MODE`, ``absorbers_present`` when the chamber has absorbers.
    """

    mode: ChamberMode
    derivatives: tuple[ModeDerivative, ...]
    nearest_mode_distance: float | None
    warnings: tuple[WarningMessage, ...]


@dataclass(frozen=True, slots=True)
class IndexDerivative:
    """Change of the smallest interaction index per unit of one input."""

    input: str
    value: float
    interaction_index: float


def _chosen(inputs: Mapping[str, float], names: Sequence[str] | None) -> tuple[str, ...]:
    chosen = tuple(inputs) if names is None else tuple(names)
    for name in chosen:
        if name not in inputs:
            raise InputError(f"There is no input {name!r}.", field="names", details={"inputs": sorted(inputs)})
        if inputs[name] == 0.0:
            raise DomainError(f"{name} is zero, and the step of a derivative is a share of the value.", field=name)
    return chosen


def _difference(build: ChamberBuilder, value: Callable[[AcousticChamber, CombustionResponse | None], complex],
                inputs: Mapping[str, float], name: str, step: float, smallest: float) -> complex | None:
    """Derivative of a complex quantity of the chamber with respect to one input; None where it jumps.

    Over three equally spaced values a smooth quantity bends much less than it changes. A bend of more than
    1 % of the change, and of more than ``smallest``, is a jump: a combustion plane that passes from one edge of
    a slot to the other, for example.
    """
    rule = difference_rule(lambda place: build({**inputs, name: place}), inputs[name], step)
    values = [value(*built) for _, built in rule]
    if len(values) == 2:
        bend = values[0] - 2.0 * value(*build(inputs)) + values[1]
        change = values[0] - values[1]
    else:
        bend = values[0] - 2.0 * values[1] + values[2]
        change = values[2] - values[0]
    if abs(bend) > max(0.01 * abs(change), smallest):
        return None
    return complex_sum(weight * item for (weight, _), item in zip(rule, values))


@numeric_range_guard("inputs")
def mode_derivatives(build: ChamberBuilder, inputs: Mapping[str, float], mode: ChamberMode, *,
                     names: Sequence[str] | None = None, relative_step: float = _STEP) -> ModeDerivatives:
    """Derivatives of the growth rate and the frequency of a mode with respect to inputs [1]_.

    Parameters
    ----------
    build : callable
        Returns the chamber and the response (or None) for a mapping of input values. It may compute
        whatever stands between the inputs and the chamber, such as the gas from pressure and
        mixture ratio.
    inputs : mapping
        Values at which ``mode`` was found.
    mode : ChamberMode
        A mode of multiplicity 1 from :func:`.chamber_modes` for ``build(inputs)``.
    names : sequence of str, optional
        Inputs to differentiate; all of them unless stated. None of them may be zero.
    relative_step : float, optional
        Step of the differences over the value of the input. A larger one is needed when ``build``
        solves something with a loose tolerance.

    Returns
    -------
    ModeDerivatives

    Raises
    ------
    InputError
        ``mode_not_of_chamber`` when the mode does not satisfy the dispersion relation of the chamber.
    ConvergenceError
        ``modes_merged`` when two modes coincide, so that no derivative exists.

    References
    ----------
    .. [1] GRIEWANK-WALTHER-2008. A. Griewank and A. Walther, "Evaluating Derivatives", 2nd ed.,
           SIAM, 2008, https://doi.org/10.1137/1.9780898717761 (bibliographic citation).

    Examples
    --------
    >>> from dataclasses import replace
    >>> from rocket_propulsion.acoustics.chamber_modes import AcousticChamber, chamber_modes
    >>> closed = AcousticChamber(0.1, 0.4, 1200.0, 5.0, 1.2, None, ())
    >>> mode = chamber_modes(closed, tangential_order=0, maximum_frequency_hz=2000.0)[0]
    >>> found = mode_derivatives(lambda x: (replace(closed, length_m=x["length_m"]), None),
    ...                          {"length_m": 0.4}, mode)
    >>> round(found.derivatives[0].frequency)  # f = c/(2 L), so df/dL = -c/(2 L^2)
    -3750
    """
    if not isinstance(mode, ChamberMode) or mode.multiplicity != 1:
        raise DomainError("mode must be a ChamberMode of multiplicity 1.", field="mode")
    width = positive(relative_step, "relative_step")
    if width > 1e-2:
        raise DomainError("relative_step must be at most 0.01.", field="relative_step")
    chosen = _chosen(inputs, names)
    s = complex(mode.growth_rate_s, 2.0 * pi * mode.frequency_hz)

    def dispersion(chamber: AcousticChamber, response: CombustionResponse | None) -> Callable[[complex], complex]:
        family = _family_of(chamber, mode, 1.02)
        drive = _Response(response, [plane.position_m for plane in chamber.combustion])

        def at(place: complex) -> complex:
            _freeze_velocities(family, place.imag / (2.0 * pi))
            return family.dispersion(place, drive(place))

        return at

    chamber, response = build(inputs)
    at = dispersion(chamber, response)

    # The velocities in the apertures follow the frequency, and then D is not analytic: two real unknowns.
    h = 1e-6 * abs(s)
    along, across = (at(s + h) - at(s - h)) / (2.0 * h), (at(s + 1j * h) - at(s - 1j * h)) / (2.0 * h)
    determinant = along.real * across.imag - along.imag * across.real

    def moved(change: complex) -> complex:
        """Change of ``s`` that cancels a change of the dispersion function."""
        return complex(across.real * change.imag - across.imag * change.real,
                       along.imag * change.real - along.real * change.imag) / determinant

    if determinant == 0.0:
        raise ConvergenceError("Two modes merge here, and the mode has no derivative.", code="modes_merged",
                               field="mode", details={"name": mode.name})
    # A search over a wide window carries more transverse patterns between the absorbers than one mode needs, so its
    # result satisfies the relation used here not to the last digit.
    start = s
    for _ in range(8):
        step = moved(at(s))
        s += step
        if abs(step) < 1e-12 * abs(s) or abs(s - start) > _OWN_MODE * abs(start):
            break
    if abs(s - start) > _OWN_MODE * abs(start):
        raise InputError("The mode does not belong to the chamber of these inputs.", code="mode_not_of_chamber",
                         field="mode", details={"name": mode.name, "frequency_hz": mode.frequency_hz})
    results, jumps = [], []
    for name in chosen:
        change = _difference(build, lambda *changed: dispersion(*changed)(s), inputs, name, width,
                             1e-9 * abs(s) * (abs(along) + abs(across)))
        if change is None:
            jumps.append(name)
            continue
        rate = moved(change)
        results.append(ModeDerivative(name, float(inputs[name]), rate.real, rate.imag / (2.0 * pi)))
    distance = _nearest(chamber, mode, response, s)
    return ModeDerivatives(mode, tuple(results), distance, _limits(chamber, mode, distance, jumps))


def _nearest(chamber: AcousticChamber, mode: ChamberMode, response: CombustionResponse | None, s: complex
             ) -> float | None:
    """Distance to the next mode over the angular frequency, sought in a square of twice :data:`NEAR_MODE`."""
    family = _family_of(chamber, mode, 1.02)
    _freeze_velocities(family, mode.frequency_hz)
    half = 2.0 * NEAR_MODE * s.imag
    square = Rectangle(s.real - half, s.real + half, s.imag - half, s.imag + half)
    zeros = _solve_window(family, _Response(response, [plane.position_m for plane in chamber.combustion]), square, 20_000)
    # With a finite amplitude the frozen velocities shift every zero a little, the known mode included.
    own = min(range(len(zeros)), key=lambda index: abs(zeros[index].value - s), default=None)
    if own is None:
        return None
    if zeros[own].multiplicity > 1:
        return 0.0
    others = [abs(zero.value - zeros[own].value) for index, zero in enumerate(zeros) if index != own]
    return min(others) / s.imag if others else None


def _jump(names: Sequence[str], what: str) -> WarningMessage:
    return WarningMessage(
        "no_derivative", f"{what} jumps at the stated value of {', '.join(names)} and has no derivative there.",
        severity="warning", field=names[0])


def _limits(chamber: AcousticChamber, mode: ChamberMode, distance: float | None, jumps: Sequence[str]
            ) -> tuple[WarningMessage, ...]:
    warnings = [_jump(jumps, "The mode")] if jumps else []
    if distance is not None and distance < NEAR_MODE:
        warnings.append(WarningMessage(
            "modes_close",
            f"Another mode lies {100.0 * distance:.2g} % of the frequency away from {mode.name}. Its derivatives hold only "
            "for changes that are small beside that distance.", severity="warning", field="mode"))
    if chamber.absorbers:
        warnings.append(WarningMessage(
            "absorbers_present",
            "With absorbers tuned to a mode the straight line of a derivative ends early: for flames 10 % longer or "
            "shorter it missed a fifth of the change of the growth rate in one of ten random chambers, and 57 % at worst.",
            severity="info", field="mode"))
    return tuple(warnings)


@numeric_range_guard("inputs")
def index_derivatives(build: ChamberBuilder, inputs: Mapping[str, float], curve: NeutralCurve, *,
                      names: Sequence[str] | None = None, relative_step: float = _STEP
                      ) -> tuple[IndexDerivative, ...]:
    """Derivatives of the smallest interaction index of a neutral curve [1]_.

    Parameters
    ----------
    build, inputs, names, relative_step
        As for :func:`mode_derivatives`; the response that ``build`` returns is not used.
    curve : NeutralCurve
        Neutral curve of ``build(inputs)`` with its lowest point inside the range of its points.

    Returns
    -------
    tuple of IndexDerivative
        In the order of the names. An input at whose value the index jumps is missing.

    References
    ----------
    .. [1] GRIEWANK-WALTHER-2008. A. Griewank and A. Walther, "Evaluating Derivatives", 2nd ed.,
           SIAM, 2008, https://doi.org/10.1137/1.9780898717761 (bibliographic citation).
    """
    if not isinstance(curve, NeutralCurve):
        raise DomainError("curve must be a NeutralCurve.", field="curve")
    index, lag, frequency = curve.minimum_interaction_index, curve.critical_time_lag_s, curve.critical_frequency_hz
    if not curve.minimum_inside_range or index is None or lag is None or frequency is None:
        raise DomainError("The curve has no lowest point between its ends.", code="no_lowest_point", field="curve")
    step = positive(relative_step, "relative_step")
    if step > 1e-2:
        raise DomainError("relative_step must be at most 0.01.", field="relative_step")
    chosen = _chosen(inputs, names)

    def dispersion(chamber: AcousticChamber) -> Callable[[float, complex], complex]:
        family = _family_of(chamber, curve.mode, 1.3)

        def at(omega: float, response: complex) -> complex:
            _freeze_velocities(family, omega / (2.0 * pi))
            return family.dispersion(1j * omega, _Drive(response, family.quiet.face))

        return at

    at = dispersion(build(inputs)[0])

    omega = 2.0 * pi * frequency
    needed = index * (1.0 - cmath.exp(-1j * omega * lag))

    def solved(place: float, response: complex) -> tuple[complex, complex]:
        """Response that satisfies ``D = 0`` at an angular frequency, and ``dD/dR`` there."""
        for _ in range(20):
            width = 1e-6 * (1.0 + abs(response))
            rate = (at(place, response + width) - at(place, response - width)) / (2.0 * width)
            change = at(place, response) / rate
            response -= change
            if abs(change) < 1e-13 * (1.0 + abs(response)):
                break
        return response, rate

    def slope(place: float) -> float:
        """``dn/d(omega)`` along the neutral curve."""
        response, rate = solved(place, needed)
        width = 1e-5 * place
        change = -(at(place + width, response) - at(place - width, response)) / (2.0 * width * rate)
        return _index_change(response, change)

    # The search for the lowest point compares values of n, which are flat there; the slope finds it exactly.
    for _ in range(20):
        width = 1e-4 * omega
        shift = -slope(omega) * 2.0 * width / (slope(omega + width) - slope(omega - width))
        omega += max(-width, min(width, shift))
        if abs(shift) < 1e-10 * omega:
            break
    needed, rate = solved(omega, needed)
    results = []
    for name in chosen:
        change = _difference(build, lambda chamber, _: dispersion(chamber)(omega, needed), inputs, name, step,
                             1e-9 * abs(rate))
        if change is not None:
            results.append(IndexDerivative(name, float(inputs[name]), _index_change(needed, -change / rate)))
    return tuple(results)


def _index_change(response: complex, change: complex) -> float:
    """Change of ``n = |R|^2/(2 Re R)`` for a small change of ``R``."""
    return ((response.conjugate() * change).real - 0.5 * abs(response) ** 2 * change.real / response.real) / response.real
