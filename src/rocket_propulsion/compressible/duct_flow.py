"""Fanno and Rayleigh one-dimensional perfect-gas relations."""

from dataclasses import dataclass
from math import exp, expm1, isfinite, log, log1p, sqrt
from sys import float_info

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.numerics import solve_bracketed_newton

from ._perfect_gas import LOG_MAX_FLOAT, log1p_minus_x, sonic_excess, sonic_log_ratio


@dataclass(frozen=True, slots=True)
class FannoResult:
    """Local Fanno-flow properties referenced to the sonic state."""

    mach: float
    temperature_critical_ratio: float
    pressure_critical_ratio: float
    density_critical_ratio: float
    velocity_critical_ratio: float
    stagnation_pressure_critical_ratio: float
    friction_parameter_to_sonic: float
    entropy_difference_over_r: float


@dataclass(frozen=True, slots=True)
class RayleighResult:
    """Local Rayleigh-flow properties referenced to the sonic state."""

    mach: float
    stagnation_temperature_critical_ratio: float
    temperature_critical_ratio: float
    pressure_critical_ratio: float
    density_critical_ratio: float
    velocity_critical_ratio: float
    stagnation_pressure_critical_ratio: float
    entropy_difference_over_r: float
    stagnation_temperature_deficit_fraction: float


_SONIC_FANNO = FannoResult(
    mach=1.0,
    temperature_critical_ratio=1.0,
    pressure_critical_ratio=1.0,
    density_critical_ratio=1.0,
    velocity_critical_ratio=1.0,
    stagnation_pressure_critical_ratio=1.0,
    friction_parameter_to_sonic=0.0,
    entropy_difference_over_r=0.0,
)
_SONIC_RAYLEIGH = RayleighResult(
    mach=1.0,
    stagnation_temperature_critical_ratio=1.0,
    temperature_critical_ratio=1.0,
    pressure_critical_ratio=1.0,
    density_critical_ratio=1.0,
    velocity_critical_ratio=1.0,
    stagnation_pressure_critical_ratio=1.0,
    entropy_difference_over_r=0.0,
    stagnation_temperature_deficit_fraction=0.0,
)


def _validate(mach: float, gamma: float) -> None:
    if not isfinite(mach) or mach <= 0.0:
        raise DomainError("Mach number must be finite and greater than zero.")
    if not isfinite(gamma) or gamma <= 1.0:
        raise DomainError("Gamma must be finite and greater than one.")


def _subsonic_branch(branch: str) -> bool:
    branch = branch.strip().lower()
    if branch not in {"subsonic", "supersonic"}:
        raise DomainError("Duct-flow branch must be subsonic or supersonic.")
    return branch == "subsonic"


def _fanno_friction(scaled_excess: float, factor: float, weight: float, gamma: float) -> float:
    if scaled_excess < -0.5:
        return (scaled_excess - log(factor)) / (weight * gamma)
    if abs(scaled_excess) > 0.01:
        return (scaled_excess - log1p(scaled_excess)) / (weight * gamma)
    return -log1p_minus_x(scaled_excess) / (weight * gamma)


def mach_from_fanno_friction(
    friction_parameter_to_sonic: float,
    branch: str,
    gamma: float = 1.4,
) -> float:
    """Recover Mach from the remaining Darcy friction parameter f_D L*/D."""
    _validate(1.0, gamma)
    subsonic = _subsonic_branch(branch)
    target = friction_parameter_to_sonic
    if not isfinite(target) or target < 0.0:
        raise DomainError("Fanno friction parameter must be finite and nonnegative.")
    if target == 0.0:
        return 1.0
    weight = 2.0 / (gamma + 1.0)
    energy_weight = (gamma - 1.0) / (gamma + 1.0)
    limit = _fanno_friction(-weight, energy_weight, weight, gamma)
    if not subsonic and target >= limit:
        raise DomainError(
            "Fanno friction reaches the infinite-Mach limit on the supersonic branch."
        )
    if subsonic and target > 1.0e16:
        # At this scale the logarithmic term is below the resolution of Mach.
        return (1.0 / sqrt(gamma)) / sqrt(target)

    def evaluate(log_mach: float) -> tuple[float, float]:
        inverse_squared = exp(-2.0 * log_mach)
        scaled_excess = weight * expm1(-2.0 * log_mach)
        factor = energy_weight + weight * inverse_squared
        slope = -2.0 * (scaled_excess / factor) * inverse_squared / gamma
        if target > 0.5 * limit and not subsonic:
            # Resolve the gap to the high-Mach asymptote before subtracting.
            shift = weight * inverse_squared
            gap = (log1p(shift / energy_weight) - shift) / (weight * gamma)
            return (limit - target) - gap, slope
        return _fanno_friction(scaled_excess, factor, weight, gamma) - target, slope

    sonic_scale = sqrt((target / weight) * (0.5 * gamma))
    if sonic_scale < 0.25 * float_info.epsilon:
        return 1.0
    if sonic_scale < 0.05:
        bound = 2.0 * sonic_scale
    elif subsonic:
        scaled_target = weight * gamma * target
        bound = 0.5 * log1p((2.0 * sqrt(scaled_target) + 2.0 * scaled_target) / weight)
    else:
        bound = 1.0
        while evaluate(bound)[0] < 0.0:
            bound *= 2.0
    lower, upper = (-bound, 0.0) if subsonic else (0.0, bound)
    result = solve_bracketed_newton(
        evaluate,
        lower,
        upper,
        residual_tolerance=max(float_info.min, 8.0e-15 * target),
        relative_position_tolerance=9.0e-16,
    )
    return exp(result.value)


def mach_from_rayleigh_deficit(
    stagnation_temperature_deficit_fraction: float,
    branch: str,
    gamma: float = 1.4,
) -> float:
    """Recover Mach from the positive heat-to-sonic margin (T₀* - T₀) / T₀*."""
    _validate(1.0, gamma)
    subsonic = _subsonic_branch(branch)
    deficit = stagnation_temperature_deficit_fraction
    if not isfinite(deficit) or deficit < 0.0:
        raise DomainError("Rayleigh temperature deficit must be finite and nonnegative.")
    if deficit == 0.0:
        return 1.0
    limit = 1.0 if subsonic else (1.0 / gamma) ** 2
    if deficit >= limit:
        raise DomainError("Rayleigh temperature deficit must be below the branch limit.")
    root = sqrt(deficit)
    if subsonic:
        return sqrt(((1.0 - deficit) / (1.0 + root)) / (1.0 + gamma * root))
    denominator = (
        (limit - deficit) / limit / (1.0 + gamma * root)
        if deficit > 0.25 * limit
        else 1.0 - gamma * root
    )
    return sqrt((1.0 + root) / denominator)


def calculate_fanno(mach: float, gamma: float = 1.4) -> FannoResult:
    """Calculate adiabatic constant-area flow with wall friction.

    The remaining friction parameter is ``f_D L*/D = 4 f_F L*/D``, where
    the subscripts denote Darcy and Fanning factors. Starred properties share
    the same mass flux and stagnation temperature.
    """

    _validate(mach, gamma)
    if mach == 1.0:
        return _SONIC_FANNO
    excess = sonic_excess(mach)
    gamma_sum = gamma + 1.0
    weight = (gamma - 1.0) / gamma_sum
    friction_weight = 2.0 / gamma_sum
    denominator = 1.0 + weight * excess
    log_mach = log(mach)
    if abs(excess) <= 0.01:
        entropy = 0.5 * sonic_log_ratio(excess, weight)
    elif weight > 0.5 and excess < -0.5:
        denominator = friction_weight + weight * mach * mach
        entropy = 0.5 * log(denominator) / weight - log_mach
    else:
        entropy = 0.5 * log1p(weight * excess) / weight - log_mach
    temperature = 1.0 / denominator
    temperature_root = sqrt(temperature)
    pressure = temperature_root / mach
    velocity = mach * temperature_root
    inverse_mach = 1.0 / mach
    scaled_excess = -friction_weight * ((excess * inverse_mach) * inverse_mach)
    if not isfinite(scaled_excess) or entropy > LOG_MAX_FLOAT:
        raise DomainError("Fanno ratios exceed the floating-point range.")
    friction = _fanno_friction(
        scaled_excess,
        weight + friction_weight * inverse_mach * inverse_mach,
        friction_weight,
        gamma,
    )

    return FannoResult(
        mach=mach,
        temperature_critical_ratio=temperature,
        pressure_critical_ratio=pressure,
        density_critical_ratio=1.0 / velocity,
        velocity_critical_ratio=velocity,
        stagnation_pressure_critical_ratio=exp(entropy),
        friction_parameter_to_sonic=friction,
        entropy_difference_over_r=entropy,
    )


def calculate_rayleigh(mach: float, gamma: float = 1.4) -> RayleighResult:
    """Calculate frictionless constant-area flow with heat transfer.

    Results are referenced to the sonic Rayleigh-line state for the same mass
    and momentum flux. Positive heat addition drives either branch toward
    choking, subject to the maximum stagnation-temperature point.
    """

    _validate(mach, gamma)
    if mach == 1.0:
        return _SONIC_RAYLEIGH
    mach_squared = mach * mach
    if mach_squared == 0.0 or not isfinite(mach_squared):
        raise DomainError("Rayleigh ratios exceed the floating-point range.")
    excess = sonic_excess(mach)
    log_mach = log(mach)
    gamma_ratio = gamma / (gamma - 1.0)
    momentum_weight = gamma / (gamma + 1.0)
    energy_weight = (gamma - 1.0) / (gamma + 1.0)
    if excess < -0.5:
        momentum_factor = 1.0 / (gamma + 1.0) + momentum_weight * mach_squared
        energy_factor = 2.0 / (gamma + 1.0) + energy_weight * mach_squared
        log_energy = log(energy_factor) if energy_weight > 0.5 else log1p(energy_weight * excess)
        log_momentum = log(momentum_factor)
    else:
        momentum_factor = 1.0 + momentum_weight * excess
        energy_factor = 1.0 + energy_weight * excess
        log_energy = log1p(energy_weight * excess)
        log_momentum = log1p(momentum_weight * excess)
    if abs(excess) <= 0.01:
        entropy_difference = gamma_ratio * sonic_log_ratio(excess, momentum_weight)
    else:
        entropy_difference = gamma_ratio * (log_momentum / momentum_weight - 2.0 * log_mach)
    pressure = 1.0 / momentum_factor
    velocity = mach_squared / momentum_factor
    temperature = pressure * velocity
    density = momentum_factor / mach_squared
    if mach > 2.0:
        # Preserve the supersonic asymptote and approach it from below.
        deficit = ((1.0 - pressure) / gamma) ** 2
    elif mach < 0.5:
        deficit = (1.0 - velocity) ** 2
    else:
        deficit = ((excess / (gamma + 1.0)) / momentum_factor) ** 2
    stagnation_temperature = temperature * energy_factor if deficit > 0.5 else 1.0 - deficit
    log_stagnation_pressure = gamma_ratio * log_energy - log_momentum
    if not isfinite(density) or log_stagnation_pressure > LOG_MAX_FLOAT:
        raise DomainError("Rayleigh ratios exceed the floating-point range.")

    return RayleighResult(
        mach=mach,
        stagnation_temperature_critical_ratio=stagnation_temperature,
        temperature_critical_ratio=temperature,
        pressure_critical_ratio=pressure,
        density_critical_ratio=density,
        velocity_critical_ratio=velocity,
        stagnation_pressure_critical_ratio=exp(log_stagnation_pressure),
        entropy_difference_over_r=entropy_difference,
        stagnation_temperature_deficit_fraction=deficit,
    )
