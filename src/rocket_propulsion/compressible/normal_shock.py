"""Normal-shock relations for a calorically perfect gas.

Steady, adiabatic, inviscid Rankine-Hugoniot jump relations [1]_.

The same Decimal expressions run first at a lower precision. Each output is
accepted there only when its relative allowance interval rounds to one
positive binary64 value, which is then also the value of the 80-digit stage.
Any unproved output reruns everything at 80 digits, where refusals are made.
The first stage is limited to the gamma and Mach range of its error bound.

References
----------
.. [1] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
       Compressible Flow", NACA Report 1135, 1953.
"""

from contextvars import ContextVar
from dataclasses import dataclass
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    getcontext,
    localcontext,
)
from math import exp, expm1, isfinite, log1p, sqrt

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.validation import real

from ._perfect_gas import sonic_excess

# Bounded first stage. Outputs carry at most a few correctly rounded Decimal
# operations; recovery adds two logarithms scaled by gamma/(gamma-1). Within
# the admitted ranges their error stays far below 10**(_ALLOWANCE_DIGITS - prec).
_FAST_PATH = True
_FIRST_STAGE_DIGITS = 28
_ALLOWANCE_DIGITS = 8
_FIRST_STAGE_GAMMA = (1.05, 100.0)
_FIRST_STAGE_MAXIMUM_MACH = 1e6
_FIRST_STAGE: ContextVar[bool] = ContextVar('normal_shock_first_stage', default=False)


# Gauss-Legendre nodes and weights on [0, 1].
_WEAK_SHOCK_QUADRATURE = (
    (0.0469100770306680, 0.1184634425280945),
    (0.2307653449471585, 0.2393143352496832),
    (0.5, 0.2844444444444444),
    (0.7692346550528415, 0.2393143352496832),
    (0.9530899229693320, 0.1184634425280945),
)



class _Unproved(Exception):
    """A first-stage output did not round to one positive binary64 value."""


@dataclass(frozen=True, slots=True)
class NormalShockResult:
    """Flow-property ratios across a stationary normal shock [1]_.

    Attributes
    ----------
    upstream_mach, downstream_mach : float
        Mach numbers immediately before and after the shock.
    pressure_ratio, density_ratio, temperature_ratio : float
        Downstream-to-upstream static ratios ``p2/p1``, ``rho2/rho1`` and
        ``T2/T1``.
    stagnation_pressure_ratio : float
        Total-pressure recovery ``p02/p01``.

    References
    ----------
    .. [1] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
           Compressible Flow", NACA Report 1135, 1953.
    """

    upstream_mach: float
    downstream_mach: float
    pressure_ratio: float
    density_ratio: float
    temperature_ratio: float
    stagnation_pressure_ratio: float
    stagnation_pressure_loss_fraction: float = 0.0


def _positive_export(value: Decimal, field: str) -> float:
    if _FIRST_STAGE.get():
        allowance = abs(value)*Decimal(10)**(_ALLOWANCE_DIGITS-getcontext().prec)
        low, high = float(value-allowance), float(value+allowance)
        if low != high or not isfinite(low) or low <= 0.0:
            raise _Unproved(field)
        return low
    result = float(value)
    if not isfinite(result) or result <= 0.0:
        raise DomainError("Normal shock result is outside the positive float range.",
                          code="numeric_range", field=field)
    return result


def calculate_normal_shock(upstream_mach: float, gamma: float = 1.4) -> NormalShockResult:
    """Calculate Rankine-Hugoniot relations across a normal shock.

    Parameters
    ----------
    upstream_mach : float
        Mach number immediately before the shock, finite and greater than one.
    gamma : float, default 1.4
        Ratio of specific heats, finite and strictly greater than one.

    Returns
    -------
    NormalShockResult
        Downstream Mach number plus static and stagnation property ratios.

    Raises
    ------
    DomainError
        If the inputs are invalid, the upstream flow is not supersonic, or
        an output has no positive finite binary64 representation.

    Notes
    -----
    For a calorically perfect gas in steady, adiabatic, inviscid flow [1]_:

    * ``M2^2 = (1 + (gamma-1) M1^2/2) / (gamma M1^2 - (gamma-1)/2)``
    * ``p2/p1 = (2 gamma M1^2 - (gamma-1)) / (gamma+1)``
    * ``rho2/rho1 = (gamma+1) M1^2 / ((gamma-1) M1^2 + 2)``
    * ``T2/T1 = (p2/p1) / (rho2/rho1)``
    * ``p02/p01 = (rho2/rho1)^(gamma/(gamma-1)) (p1/p2)^(1/(gamma-1))``

    References
    ----------
    .. [1] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
           Compressible Flow", NACA Report 1135, 1953.
    """

    mach = real(upstream_mach, "upstream_mach")
    specific_heat_ratio = real(gamma, "gamma")
    if specific_heat_ratio <= 1.0:
        raise DomainError("Gamma must be greater than 1.", field="gamma")
    if mach <= 1.0:
        raise DomainError("Upstream Mach number must be greater than 1.", field="upstream_mach")

    first = (_FAST_PATH and _FIRST_STAGE_GAMMA[0] <= specific_heat_ratio <= _FIRST_STAGE_GAMMA[1]
             and mach <= _FIRST_STAGE_MAXIMUM_MACH)
    if first:
        token = _FIRST_STAGE.set(True)
        try:
            return _evaluate(mach, specific_heat_ratio, _FIRST_STAGE_DIGITS)
        except (_Unproved, ArithmeticError):
            pass
        finally:
            _FIRST_STAGE.reset(token)
    return _evaluate(mach, specific_heat_ratio, 80)


def _evaluate(mach: float, specific_heat_ratio: float, precision: int) -> NormalShockResult:
    """Evaluate every output at one Decimal precision; see calculate_normal_shock."""
    # Evaluate complete ratios before export. In particular, the two individual
    # recovery powers may overflow and underflow while their product is finite.
    context = Context(prec=precision, rounding=ROUND_HALF_EVEN,
                      Emin=-999999, Emax=999999, capitals=1, clamp=0, flags=[],
                      traps=[InvalidOperation, DivisionByZero, Overflow])
    with localcontext(context):
        g = Decimal.from_float(specific_heat_ratio)
        gm = g - 1
        m = Decimal.from_float(mach)
        mach_squared = m * m
        pressure_numerator = 2 * g * mach_squared - gm
        density_denominator = gm * mach_squared + 2
        pressure = pressure_numerator / (g + 1)
        density = (g + 1) * mach_squared / density_denominator
        downstream = (density_denominator / pressure_numerator).sqrt()
        pressure_ratio = _positive_export(pressure, "pressure_ratio")
        density_ratio = _positive_export(density, "density_ratio")
        temperature_ratio = _positive_export(pressure / density, "temperature_ratio")
        log_recovery = (g * density.ln() - pressure.ln()) / gm
        # Below this log the exact result rounds to zero even as a subnormal.
        recovery = log_recovery.exp() if log_recovery > -800 else Decimal(0)
        if mach <= 1.04:
            loss = _normal_shock_from_excess(
                mach, sonic_excess(mach), specific_heat_ratio
            ).stagnation_pressure_loss_fraction
        else:
            loss = -expm1(float(log_recovery))
        return NormalShockResult(
            upstream_mach=mach,
            downstream_mach=_positive_export(downstream, "downstream_mach"),
            pressure_ratio=pressure_ratio,
            density_ratio=density_ratio,
            temperature_ratio=temperature_ratio,
            stagnation_pressure_ratio=_positive_export(recovery, "stagnation_pressure_ratio"),
            stagnation_pressure_loss_fraction=loss,
        )


def _normal_shock_from_excess(
    upstream_mach: float, excess: float, gamma: float
) -> NormalShockResult:
    """Evaluate the jump from a resolved M₁² - 1 even at the Mach-wave limit."""
    gamma_sum = gamma + 1.0
    gamma_excess = gamma - 1.0
    weight = gamma_excess / gamma_sum
    complement = 2.0 / gamma_sum
    pressure_weight = 1.0 + weight
    density_denominator = 1.0 + weight * excess
    pressure_ratio = 1.0 + pressure_weight * excess
    if not isfinite(pressure_ratio):
        raise DomainError("The shock pressure ratio exceeds the floating-point range.")
    density_jump = complement * (excess / density_denominator)
    density_ratio = 1.0 + density_jump

    if excess <= 0.08:
        # The linear and quadratic loss terms vanish. Integrate the factored
        # derivative of ln(p₀₂/p₀₁) to preserve the remaining cubic term.
        integral = 0.0
        for node, quadrature_weight in _WEAK_SHOCK_QUADRATURE:
            sample = excess * node
            integral += (
                quadrature_weight
                * node
                * node
                / ((1.0 + sample) * (1.0 + weight * sample) * (1.0 + pressure_weight * sample))
            )
        log_total_pressure = -pressure_weight / gamma_sum * excess**3 * integral
    elif gamma_excess < 0.125:
        log_total_pressure = (
            log1p(excess)
            - (gamma * log1p(weight * excess) + log1p(weight * (excess / (1.0 + excess))))
            / gamma_excess
        )
    else:
        log_total_pressure = (
            gamma * log1p(density_jump) - log1p(pressure_weight * excess)
        ) / gamma_excess

    return NormalShockResult(
        upstream_mach=upstream_mach,
        downstream_mach=sqrt(density_denominator / pressure_ratio),
        pressure_ratio=pressure_ratio,
        density_ratio=density_ratio,
        temperature_ratio=pressure_ratio / density_ratio,
        stagnation_pressure_ratio=exp(log_total_pressure),
        stagnation_pressure_loss_fraction=-expm1(log_total_pressure),
    )
