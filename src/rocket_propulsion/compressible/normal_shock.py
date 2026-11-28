"""Normal-shock relations for a calorically perfect gas."""

from dataclasses import dataclass
from math import exp, expm1, isfinite, log1p, sqrt

from rocket_propulsion.core.errors import DomainError

from ._perfect_gas import sonic_excess

# Gauss-Legendre nodes and weights on [0, 1].
_WEAK_SHOCK_QUADRATURE = (
    (0.0469100770306680, 0.1184634425280945),
    (0.2307653449471585, 0.2393143352496832),
    (0.5, 0.2844444444444444),
    (0.7692346550528415, 0.2393143352496832),
    (0.9530899229693320, 0.1184634425280945),
)


@dataclass(frozen=True, slots=True)
class NormalShockResult:
    """Flow-property ratios across a stationary normal shock."""

    upstream_mach: float
    downstream_mach: float
    pressure_ratio: float
    density_ratio: float
    temperature_ratio: float
    stagnation_pressure_ratio: float
    stagnation_pressure_loss_fraction: float


def calculate_normal_shock(upstream_mach: float, gamma: float = 1.4) -> NormalShockResult:
    """Calculate Rankine-Hugoniot relations across a normal shock.

    Args:
        upstream_mach: Supersonic Mach number immediately before the shock.
        gamma: Ratio of specific heats, strictly greater than one.

    Returns:
        Downstream Mach number plus static and stagnation property ratios.

    Raises:
        DomainError: If the state cannot contain a normal shock.
    """

    if not isfinite(gamma) or gamma <= 1.0:
        raise DomainError("Gamma must be finite and greater than 1.")
    if not isfinite(upstream_mach) or upstream_mach <= 1.0:
        raise DomainError("Upstream Mach number must be greater than 1.")

    return _normal_shock_from_excess(upstream_mach, sonic_excess(upstream_mach), gamma)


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
