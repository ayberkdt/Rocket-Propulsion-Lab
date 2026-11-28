"""Attached oblique-shock relations for a calorically perfect gas.

The wave angle follows from the theta-beta-M relation and the jump from the
normal-shock relations applied to the normal Mach component [1]_.

References
----------
.. [1] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
       Compressible Flow", NACA Report 1135, 1953.
"""

from dataclasses import dataclass
from math import atan, atan2, degrees, hypot, isfinite, radians, sqrt, tan

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.numerics import solve_bracketed_newton
from rocket_propulsion.core.validation import numeric_range_guard

from .normal_shock import _normal_shock_from_excess


@dataclass(frozen=True, slots=True)
class ObliqueShockResult:
    """Flow state across an attached weak or strong oblique shock [1]_.

    Attributes
    ----------
    branch : str
        Selected attached solution, ``"weak"`` or ``"strong"``.
    upstream_mach, downstream_mach : float
        Mach numbers before and after the wave.
    turning_angle_deg, wave_angle_deg : float
        Flow-deflection angle ``theta`` and shock-wave angle ``beta`` in
        degrees.
    maximum_turning_angle_deg : float
        Largest deflection for which an attached shock exists at this Mach
        number.
    upstream_normal_mach, downstream_normal_mach : float
        Mach-number components normal to the wave.
    pressure_ratio, density_ratio, temperature_ratio : float
        Static ratios across the wave, from the normal-shock relations
        evaluated with the upstream normal Mach number.
    stagnation_pressure_ratio : float
        Total-pressure recovery across the wave.

    References
    ----------
    .. [1] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
           Compressible Flow", NACA Report 1135, 1953.
    """

    branch: str
    upstream_mach: float
    downstream_mach: float
    turning_angle_deg: float
    wave_angle_deg: float
    maximum_turning_angle_deg: float
    upstream_normal_mach: float
    downstream_normal_mach: float
    pressure_ratio: float
    density_ratio: float
    temperature_ratio: float
    stagnation_pressure_ratio: float
    stagnation_pressure_loss_fraction: float = 0.0


@numeric_range_guard("upstream_mach")
def calculate_oblique_shock(
    *,
    upstream_mach: float,
    turning_angle_deg: float,
    gamma: float = 1.4,
    branch: str = "weak",
) -> ObliqueShockResult:
    """Solve an attached oblique shock using the theta-beta-M relation.

    Parameters
    ----------
    upstream_mach : float
        Mach number before the wave, finite and greater than one.
    turning_angle_deg : float
        Flow-deflection angle in degrees, finite and positive.
    gamma : float, default 1.4
        Ratio of specific heats, finite and strictly greater than one.
    branch : str, default "weak"
        ``"weak"`` or ``"strong"`` attached solution (case-insensitive;
        surrounding whitespace is ignored).

    Returns
    -------
    ObliqueShockResult
        Wave angle, downstream Mach number and property ratios.

    Raises
    ------
    DomainError
        If an input is outside its domain, the branch name is unknown, or no
        attached solution exists at the requested deflection (detached shock).

    Notes
    -----
    A normalized branch coordinate resolves the normal Mach excess near
    the Mach-wave limit. An analytic maximum-turn condition anchors the weak
    and strong brackets. Safeguarded Newton solves the theta-beta-M relation
    within the selected bracket [1]_.

    References
    ----------
    .. [1] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
           Compressible Flow", NACA Report 1135, 1953.
    """

    if not isfinite(upstream_mach) or upstream_mach <= 1.0:
        raise DomainError("Upstream Mach number must be greater than one.")
    if not isfinite(gamma) or gamma <= 1.0:
        raise DomainError("Gamma must be finite and greater than one.")
    if not isfinite(turning_angle_deg) or turning_angle_deg <= 0.0:
        raise DomainError("Turning angle must be finite and greater than zero.")
    normalized_branch = branch.strip().lower()
    if normalized_branch not in {"weak", "strong"}:
        raise DomainError("Oblique-shock branch must be weak or strong.")

    inverse_mach = 1.0 / upstream_mach
    inverse_mach_squared = inverse_mach * inverse_mach
    if inverse_mach_squared == 0.0:
        raise DomainError("Upstream Mach exceeds the oblique-shock floating-point range.")
    excess_fraction = ((upstream_mach - 1.0) * inverse_mach) * (1.0 + inverse_mach)
    cosine_mach_angle = sqrt(excess_fraction)
    base = (gamma - 1.0) + 2.0 * inverse_mach_squared
    # At the maximum turn, z = (cos(beta)/cos(mu))² satisfies a quadratic.
    ratio = 2.0 * excess_fraction / base
    linear = 3.0 + ratio
    quadratic = gamma * ratio
    peak_z = 2.0 / (linear + sqrt(linear * linear - 4.0 * quadratic))
    peak_compression = 1.0 - peak_z
    peak_cosine = sqrt(peak_z)
    coefficient = 2.0 * excess_fraction * cosine_mach_angle

    def weak_turn(compression: float) -> tuple[float, float]:
        cosine_squared = max(peak_z, 1.0 - compression)
        sine_squared = inverse_mach_squared + excess_fraction * compression
        denominator = base + 2.0 * excess_fraction * cosine_squared
        scale = coefficient * sqrt(cosine_squared) / (sqrt(sine_squared) * denominator)
        turn = compression * scale
        slope = scale + turn * (
            2.0 * excess_fraction / denominator
            - 0.5 / cosine_squared
            - 0.5 * excess_fraction / sine_squared
        )
        return turn, slope

    def strong_turn(cosine: float) -> tuple[float, float]:
        cosine_squared = cosine * cosine
        compression = 1.0 - cosine_squared
        sine_squared = inverse_mach_squared + excess_fraction * compression
        denominator = base + 2.0 * excess_fraction * cosine_squared
        scale = coefficient * compression / (sqrt(sine_squared) * denominator)
        turn = cosine * scale
        slope = scale + turn * cosine * (
            excess_fraction / sine_squared - 4.0 * excess_fraction / denominator - 2.0 / compression
        )
        return turn, slope

    peak_tangent, _ = strong_turn(peak_cosine)
    maximum_turning_angle_deg = degrees(atan(peak_tangent))
    if turning_angle_deg > maximum_turning_angle_deg:
        raise DomainError(
            f"Detached shock: maximum attached turn is {maximum_turning_angle_deg:.6g} degrees."
        )

    if turning_angle_deg == maximum_turning_angle_deg:
        compression, cosine = peak_compression, peak_cosine
    else:
        weak_branch = normalized_branch == "weak"
        upper = peak_compression if weak_branch else peak_cosine
        turn_function = weak_turn if weak_branch else strong_turn
        branch_peak, _ = turn_function(upper)
        target = min(branch_peak, tan(radians(turning_angle_deg)))
        target_fraction = target / branch_peak

        def evaluate(coordinate: float) -> tuple[float, float]:
            turn, slope = turn_function(coordinate)
            return (turn - target) / branch_peak, slope / branch_peak

        if target == 0.0:
            coordinate = 0.0
        else:
            coordinate = solve_bracketed_newton(
                evaluate,
                0.0,
                upper,
                residual_tolerance=max(5.0e-324, 8.0e-15 * target_fraction),
                relative_position_tolerance=9.0e-16,
            ).value
        if weak_branch:
            compression, cosine = coordinate, sqrt(max(peak_z, 1.0 - coordinate))
        else:
            compression, cosine = 1.0 - coordinate * coordinate, coordinate

    normal_excess = (upstream_mach * excess_fraction * compression) * upstream_mach
    upstream_normal = sqrt(1.0 + normal_excess)
    normal = _normal_shock_from_excess(upstream_normal, normal_excess, gamma)
    wave_cosine = cosine_mach_angle * cosine
    wave_angle = atan2(upstream_normal / upstream_mach, wave_cosine)
    downstream_mach = hypot(
        upstream_mach * wave_cosine, upstream_normal / normal.density_ratio
    ) / sqrt(normal.temperature_ratio)

    return ObliqueShockResult(
        branch=normalized_branch,
        upstream_mach=upstream_mach,
        downstream_mach=downstream_mach,
        turning_angle_deg=turning_angle_deg,
        wave_angle_deg=degrees(wave_angle),
        maximum_turning_angle_deg=maximum_turning_angle_deg,
        upstream_normal_mach=upstream_normal,
        downstream_normal_mach=normal.downstream_mach,
        pressure_ratio=normal.pressure_ratio,
        density_ratio=normal.density_ratio,
        temperature_ratio=normal.temperature_ratio,
        stagnation_pressure_ratio=normal.stagnation_pressure_ratio,
        stagnation_pressure_loss_fraction=normal.stagnation_pressure_loss_fraction,
    )
