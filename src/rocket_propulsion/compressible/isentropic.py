"""Isentropic relations for a calorically perfect gas."""

from __future__ import annotations

from dataclasses import dataclass
from math import (
    atan,
    atan2,
    degrees,
    exp,
    expm1,
    hypot,
    isfinite,
    log,
    log1p,
    pi,
    radians,
    sin,
    sqrt,
)

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.numerics import positive_log_ratio, solve_bracketed_newton

from ._perfect_gas import LOG_MAX_FLOAT, sonic_excess, sonic_log_ratio

_TOTAL_POWER = {
    "pressure": lambda gamma: (gamma - 1.0) / gamma,
    "density": lambda gamma: gamma - 1.0,
    "temperature": lambda gamma: 1.0,
}


@dataclass(frozen=True, slots=True)
class IsentropicResult:
    """Dimensionless isentropic properties associated with a Mach number."""

    mach: float
    mach_angle_deg: float | None
    prandtl_meyer_deg: float | None
    pressure_total_ratio: float
    density_total_ratio: float
    temperature_total_ratio: float
    pressure_critical_ratio: float
    density_critical_ratio: float
    temperature_critical_ratio: float
    area_critical_ratio: float


def _validate_gamma(gamma: float) -> None:
    if not isfinite(gamma) or gamma <= 1.0:
        raise DomainError("Gamma must be finite and greater than 1.")


def _validate_mach(mach: float) -> None:
    if not isfinite(mach) or mach <= 0.0:
        raise DomainError("Mach number must be finite and greater than 0.")


def _log_area_and_slope(log_mach: float, weight: float, complement: float) -> tuple[float, float]:
    """Evaluate ln(A/A*) and its derivative with respect to ln(M)."""
    if log_mach >= 300.0:
        # Dividing the sonic temperature factor by M² keeps the slope finite.
        return (
            (complement * log_mach + 0.5 * log(weight)) / weight,
            complement / weight,
        )
    excess = expm1(2.0 * log_mach)
    if log_mach > 0.01 and weight > 0.5:
        scaled_excess = complement * expm1(-2.0 * log_mach)
        log_area = (complement * log_mach + 0.5 * log1p(scaled_excess)) / weight
    elif excess < -0.5 and weight > 0.5:
        factor = complement + weight * exp(2.0 * log_mach)
        return 0.5 * log(factor) / weight - log_mach, complement * excess / factor
    elif abs(excess) <= 0.01:
        log_area = 0.5 * sonic_log_ratio(excess, weight)
    else:
        log_area = 0.5 * log1p(weight * excess) / weight - log_mach
    slope = complement * excess / (1.0 + weight * excess)
    return log_area, slope


def _prandtl_meyer(root: float, root_weight: float, complement: float) -> float:
    """Prandtl-Meyer angle in radians as a function of sqrt(M² - 1)."""
    if root > 0.1:
        return atan(root_weight * root) / root_weight - atan(root)
    squared = root * root
    weight = root_weight * root_weight
    if squared <= 1.0e-6:
        series = 1.0 / 3.0 - squared * (
            (1.0 + weight) / 5.0 - squared * (1.0 + weight * (1.0 + weight)) / 7.0
        )
        return complement * squared * root * series
    series = 1.0 / 3.0
    coefficient = 1.0
    power = 1.0
    # Integrate (1-k)r² / ((1+r²)(1+kr²)) from zero to root.
    for order in range(1, 8):
        coefficient = 1.0 + weight * coefficient
        power *= -squared
        series += coefficient * power / (2 * order + 3)
    return complement * squared * root * series


def _mach_from_prandtl_meyer(value: float, weight: float, complement: float) -> float:
    root_weight = sqrt(weight)
    maximum = degrees(0.5 * pi * complement / (root_weight * (1.0 + root_weight)))
    if not 0.0 <= value < maximum:
        raise DomainError(f"Prandtl-Meyer angle must be in [0, {maximum:g}).")
    target = radians(value)
    if target == 0.0:
        return 1.0
    log_scale = (log(target) + log(3.0 / complement)) / 3.0
    if log_scale < log(0.001):
        # Reversion of the cubic sonic expansion through its first correction.
        scale = exp(log_scale)
        return hypot(1.0, scale * (1.0 + (1.0 + weight) * scale * scale / 5.0))
    log_lower = log_scale - 1.0e-8
    tail = radians(maximum - value)
    if log_lower < log(0.25):
        log_upper = log_lower + log(2.0)
    else:
        log_upper = log(complement) - log(weight) - log(tail) + 1.0e-8
    use_tail = value > maximum * 0.5

    def evaluate(log_root: float) -> tuple[float, float]:
        root = exp(log_root)
        if use_tail:
            inverse_root = 1.0 / root
            residual = tail - (atan(inverse_root / root_weight) / root_weight - atan(inverse_root))
        else:
            residual = _prandtl_meyer(root, root_weight, complement) - target
        slope = complement * (root / hypot(1.0, root)) ** 2 * root / (1.0 + weight * root * root)
        return residual, slope

    result = solve_bracketed_newton(
        evaluate,
        log_lower,
        log_upper,
        residual_tolerance=1.0e-14 * min(1.0, target),
        relative_position_tolerance=2.0e-15,
    )
    return hypot(1.0, exp(result.value))


def _mach_from_area(value: float, weight: float, complement: float, subsonic: bool) -> float:
    if value < 1.0:
        raise DomainError("A/A* must be greater than or equal to 1.")
    if value == 1.0:
        return 1.0
    target = log(value)

    def evaluate(log_mach: float) -> tuple[float, float]:
        log_area, slope = _log_area_and_slope(log_mach, weight, complement)
        return log_area - target, slope

    sonic_scale = 2.0 * sqrt(target / complement)
    if sonic_scale < 0.1:
        limit = -sonic_scale if subsonic else sonic_scale
    elif subsonic:
        limit = -1.0 - target + 0.5 * log(complement) / weight
    else:
        limit = min(LOG_MAX_FLOAT, max(1.0, target * weight / complement))
        while limit < LOG_MAX_FLOAT and evaluate(limit)[0] < 0.0:
            limit = min(LOG_MAX_FLOAT, 2.0 * limit)
    lower, upper = (limit, 0.0) if subsonic else (0.0, limit)
    return exp(
        solve_bracketed_newton(
            evaluate,
            lower,
            upper,
            residual_tolerance=8.0e-15 * max(1.0, target),
            relative_position_tolerance=9.0e-16,
        ).value
    )


def _mach_from_thermal_ratio(kind: str, value: float, gamma: float) -> float:
    property_name, reference, _ = kind.split("_")
    inverse_power = _TOTAL_POWER[property_name](gamma)
    energy_weight = 0.5 * (gamma - 1.0)
    log_sonic_energy = log1p(energy_weight)
    if value <= 0.0:
        raise DomainError("Flow ratios must be greater than zero.")
    log_energy = -inverse_power * log(value)
    if reference == "critical":
        # Use the sonic reference directly when M² is close to one.
        sonic_weight = (gamma - 1.0) / (gamma + 1.0)
        if log_energy >= log1p(-0.5 * sonic_weight) and log_energy < 1.0:
            return sqrt(1.0 + expm1(log_energy) / sonic_weight)
        upper_ratio = exp(log_sonic_energy / inverse_power)
        log_energy = -inverse_power * positive_log_ratio(value, upper_ratio)
    if log_energy <= 0.0:
        raise DomainError("The ratio must be below its zero-Mach limit.")
    if log_energy < 700.0:
        mach = sqrt(expm1(log_energy)) / sqrt(energy_weight)
    else:
        log_mach = 0.5 * (log_energy - log(energy_weight))
        if log_mach > LOG_MAX_FLOAT:
            raise DomainError("Mach number exceeds the floating-point range.")
        mach = exp(log_mach)
    _validate_mach(mach)
    return mach


def calculate_isentropic(mach: float, gamma: float = 1.4) -> IsentropicResult:
    """Calculate perfect-gas isentropic flow relations.

    Uses ``T/T0 = 1 / (1 + (gamma-1) M²/2)`` and its pressure and density
    power laws. Starred properties are referenced to the sonic state at the
    same stagnation condition. Mach and Prandtl-Meyer angles are defined only
    for ``M >= 1`` and are returned as ``None`` below sonic speed.

    Args:
        mach: Local Mach number, strictly positive.
        gamma: Ratio of specific heats, strictly greater than one.

    Returns:
        An immutable set of flow ratios and angles in degrees.
    """

    _validate_gamma(gamma)
    _validate_mach(mach)

    gamma_excess = gamma - 1.0
    gamma_sum = gamma + 1.0
    weight = gamma_excess / gamma_sum
    complement = 2.0 / gamma_sum
    log_mach = log(mach)
    if log_mach < 300.0:
        energy_excess = (0.5 * gamma_excess * mach) * mach
        log_energy = (
            log1p(energy_excess)
            if isfinite(energy_excess)
            else log(0.5 * gamma_excess) + 2.0 * log_mach
        )
        excess = sonic_excess(mach)
        if weight > 0.5 and excess < -0.5:
            log_critical_energy = log(complement + weight * mach * mach)
        else:
            log_critical_energy = log1p(weight * excess)
        if abs(excess) <= 0.01:
            log_area = 0.5 * sonic_log_ratio(excess, weight)
        elif weight > 0.5 and mach > 1.0:
            log_area, _ = _log_area_and_slope(log_mach, weight, complement)
        else:
            log_area = 0.5 * log_critical_energy / weight - log_mach
    else:
        log_energy = log(0.5 * gamma_excess) + 2.0 * log_mach
        log_critical_energy = log(weight) + 2.0 * log_mach
        log_area = (complement * log_mach + 0.5 * log(weight)) / weight
        excess = float("inf")
    if not log_area <= LOG_MAX_FLOAT:
        raise DomainError("A/A* exceeds the floating-point range.")
    temperature_total = exp(-log_energy)
    density_total = exp(-log_energy / gamma_excess)
    temperature_critical = exp(-log_critical_energy)
    density_critical = exp(-log_critical_energy / gamma_excess)

    if mach >= 1.0:
        root = sqrt(excess) if isfinite(excess) else mach
        mach_angle = degrees(atan2(1.0, root))
        prandtl_meyer = degrees(_prandtl_meyer(root, sqrt(weight), complement)) if root else 0.0
    else:
        mach_angle = None
        prandtl_meyer = None

    return IsentropicResult(
        mach=mach,
        mach_angle_deg=mach_angle,
        prandtl_meyer_deg=prandtl_meyer,
        pressure_total_ratio=temperature_total * density_total,
        density_total_ratio=density_total,
        temperature_total_ratio=temperature_total,
        pressure_critical_ratio=temperature_critical * density_critical,
        density_critical_ratio=density_critical,
        temperature_critical_ratio=temperature_critical,
        area_critical_ratio=exp(log_area),
    )


def mach_from_isentropic(
    input_kind: str,
    value: float,
    gamma: float = 1.4,
) -> float:
    """Recover Mach number from an isentropic property.

    Supported inputs are ``mach``, ``mach_angle_deg``, ``prandtl_meyer_deg``,
    ``pressure_total_ratio``, ``density_total_ratio``,
    ``temperature_total_ratio``, ``pressure_critical_ratio``,
    ``density_critical_ratio``, ``temperature_critical_ratio``,
    ``area_ratio_subsonic``, and ``area_ratio_supersonic``.

    Area ratio is double-valued and therefore requires an explicit branch.
    Thermal ratios have analytic inverses. Area and angle inversions use
    safeguarded Newton iteration with analytic derivatives.
    """

    _validate_gamma(gamma)
    if not isfinite(value):
        raise DomainError("Input value must be finite.")
    if input_kind == "mach":
        _validate_mach(value)
        return value
    if input_kind == "mach_angle_deg":
        if not 0.0 < value <= 90.0:
            raise DomainError("Mach angle must be in the interval (0, 90].")
        sine = sin(radians(value))
        if sine == 0.0:
            raise DomainError("Mach number exceeds the floating-point range.")
        mach = 1.0 / sine
        _validate_mach(mach)
        return mach
    if input_kind == "prandtl_meyer_deg":
        return _mach_from_prandtl_meyer(value, (gamma - 1.0) / (gamma + 1.0), 2.0 / (gamma + 1.0))
    if input_kind in {
        "pressure_total_ratio",
        "density_total_ratio",
        "temperature_total_ratio",
        "pressure_critical_ratio",
        "density_critical_ratio",
        "temperature_critical_ratio",
    }:
        return _mach_from_thermal_ratio(input_kind, value, gamma)
    if input_kind in {"area_ratio_subsonic", "area_ratio_supersonic"}:
        return _mach_from_area(
            value,
            (gamma - 1.0) / (gamma + 1.0),
            2.0 / (gamma + 1.0),
            input_kind.endswith("subsonic"),
        )

    raise DomainError(f"Unsupported isentropic input kind: {input_kind!r}.")
