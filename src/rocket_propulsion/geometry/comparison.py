"""Common comparison metrics for nozzle contour alternatives.

With the ratio of specific heats, the comparison solves the axisymmetric flow
through every contour (:mod:`.contour_flow`) and ranks them by the thrust they
give. Without it only a cone has an efficiency, the divergence factor
``(1 + cos(alpha))/2`` [1]_.

References
----------
.. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
       Elements", 9th ed., Wiley, 2017.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import cos, radians

from rocket_propulsion.core.errors import ConvergenceError

from .contour_flow import ContourFlow, ExitFlowSample, solve_contour_flow
from .nozzle_contour import NozzleContour


@dataclass(frozen=True, slots=True)
class ContourComparison:
    """Decision metrics derived from the common :class:`NozzleContour` contract.

    Attributes
    ----------
    contour, model_fidelity : str
        Contour family and fidelity label copied from the source contour.
    total_length_m, diverging_length_m : float
        Overall and diverging-section lengths in m.
    surface_area_m2 : float or None
        Wetted wall area from the sampled stations, if available.
    estimated_divergence_efficiency : float or None
        Vacuum specific impulse of the computed flow over that of
        one-dimensional flow when ``gamma`` was given, otherwise the divergence
        factor of a cone; None when neither exists.
    estimated_divergence_loss_fraction : float or None
        ``1 - estimated_divergence_efficiency``.
    exit_flow_angle_deg : float
        Mass-averaged exit flow angle of the computed flow, otherwise the
        nominal wall angle at the exit.
    exit_uniformity_estimate : float
        ``(1 + cos(exit_flow_angle))/2`` [1]_, a screening metric.
    convergence_delta_exit_mach : float or None
        Exit-Mach discrepancy reported by the contour generator, if any.
    estimated_divergence_efficiency_error : float or None
        Numerical error of the computed efficiency; None without a flow solution.
    mean_exit_mach, mean_exit_mach_error : float or None
        Mass-averaged exit Mach number of the computed flow and its numerical error.
    exit_samples : tuple of ExitFlowSample
        Local values at 10, 50 and 90 % of the exit radius with their numerical errors.
    exit_mach_axis, exit_mach_wall : float or None
        Innermost and outermost cells of the grid. The value on the axis is not
        converged and is kept for one release only; use ``exit_samples``.
    minimum_total_pressure_ratio : float or None
        Smallest share of the chamber total pressure left at the exit; an
        internal shock lowers it by tens of per cent.
    flow_note : str or None
        Why no flow solution exists, when ``gamma`` was given and none does.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
           Elements", 9th ed., Wiley, 2017.
    """

    contour: str
    model_fidelity: str
    total_length_m: float
    diverging_length_m: float
    surface_area_m2: float | None
    estimated_divergence_efficiency: float | None
    estimated_divergence_loss_fraction: float | None
    exit_flow_angle_deg: float
    exit_uniformity_estimate: float
    convergence_delta_exit_mach: float | None
    estimated_divergence_efficiency_error: float | None = None
    mean_exit_mach: float | None = None
    mean_exit_mach_error: float | None = None
    exit_samples: tuple[ExitFlowSample, ...] = ()
    exit_mach_axis: float | None = None
    exit_mach_wall: float | None = None
    minimum_total_pressure_ratio: float | None = None
    flow_note: str | None = None


def _exit_angle(contour: NozzleContour) -> float:
    """Return the nominal wall angle at the exit in degrees for a contour family.

    A converging-only sonic exit has no divergence angle. Conical contours
    with a diverging span use their half-angle. The preliminary Hermite and Rao
    parabola contours are assigned a nominal 8 degree exit angle (the default
    exit slope of both constructions), independent of a non-default Rao exit
    angle. Planar characteristic contours end parallel to the axis. Unknown
    families fall back to the reported half-angle.
    """
    if contour.diverging_length_m == 0.0:
        return 0.0
    if contour.contour == "conical":
        return contour.half_angle_deg
    if contour.contour == "preliminary":
        return 8.0
    if contour.contour == "rao":
        return 8.0
    if contour.contour.startswith("moc"):
        return 0.0
    return contour.half_angle_deg


def compare_nozzle_contours(
    contours: tuple[NozzleContour, ...] | list[NozzleContour],
    gamma: float | None = None,
) -> tuple[ContourComparison, ...]:
    """Normalize geometry, divergence, and one-dimensional exit metrics.

    Parameters
    ----------
    contours : sequence of NozzleContour
        Contours to compare, in the order the records are returned.
    gamma : float, optional
        Ratio of specific heats. When given, the flow through every contour
        with an area ratio of at least 1.05 is computed.

    Returns
    -------
    tuple of ContourComparison
        One record per input contour.

    References
    ----------
    .. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
           Elements", 9th ed., Wiley, 2017.
    """

    records: list[ContourComparison] = []
    for contour in contours:
        angle = _exit_angle(contour)
        efficiency = contour.estimated_divergence_efficiency
        flow: ContourFlow | None = None
        note: str | None = None
        if gamma is not None and contour.area_ratio >= 1.05:
            try:
                flow = solve_contour_flow(contour, gamma)
            except ConvergenceError as error:
                efficiency, note = None, str(error)
            else:
                efficiency, angle = flow.divergence_efficiency, flow.mean_exit_angle_deg
        records.append(ContourComparison(
            contour=contour.contour,
            model_fidelity=contour.model_fidelity,
            total_length_m=contour.total_length_m,
            diverging_length_m=contour.diverging_length_m,
            surface_area_m2=contour.surface_area_m2,
            estimated_divergence_efficiency=efficiency,
            estimated_divergence_loss_fraction=None if efficiency is None else 1.0 - efficiency,
            exit_flow_angle_deg=angle,
            exit_uniformity_estimate=0.5 * (1.0 + cos(radians(angle))),
            convergence_delta_exit_mach=contour.convergence_delta_exit_mach,
            estimated_divergence_efficiency_error=None if flow is None else flow.divergence_efficiency_error,
            mean_exit_mach=None if flow is None else flow.mean_exit_mach,
            mean_exit_mach_error=None if flow is None else flow.mean_exit_mach_error,
            exit_samples=() if flow is None else flow.exit_samples,
            exit_mach_axis=None if flow is None else flow.exit_mach_axis,
            exit_mach_wall=None if flow is None else flow.exit_mach_wall,
            minimum_total_pressure_ratio=None if flow is None else flow.minimum_total_pressure_ratio,
            flow_note=note,
        ))
    return tuple(records)
