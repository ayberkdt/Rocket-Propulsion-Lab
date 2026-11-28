"""Cancellation-resistant functions shared by perfect-gas flow relations."""

from math import log
from sys import float_info

LOG_MAX_FLOAT = log(float_info.max)


def sonic_excess(mach: float) -> float:
    """Return M² - 1 with full precision in the transonic limit."""
    return (mach - 1.0) * (mach + 1.0)


def log1p_minus_x(value: float) -> float:
    """Return log(1 + x) - x by series for |x| at most 0.01."""
    polynomial = 1.0 / 3.0 - value * (
        0.25 - value * (0.2 - value * (1.0 / 6.0 - value * (1.0 / 7.0 - 0.125 * value)))
    )
    return value * value * (-0.5 + value * polynomial)


def sonic_log_ratio(excess: float, weight: float) -> float:
    """Resolve log(1 + w(M² - 1)) / w - 2 log(M) near Mach 1."""
    return log1p_minus_x(weight * excess) / weight - log1p_minus_x(excess)
