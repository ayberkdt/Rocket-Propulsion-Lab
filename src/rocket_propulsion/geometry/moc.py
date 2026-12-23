"""Planar minimum-length nozzle method of characteristics.

The characteristic compatibility equations of steady, irrotational,
constant-gamma supersonic flow are solved in the planar field [1]_, with the
Prandtl-Meyer function supplying the Riemann invariants [2]_. The planar wall
is then mapped to the requested throat and exit radii of a round nozzle.

The mapped wall is not a characteristic solution of the round nozzle. The
flow through it, computed by :mod:`.contour_flow`, has an internal shock that
costs about half of the total pressure near the axis at area ratios of 10 to
60 and leaves an uneven exit Mach number. At an area ratio of 25 it gives
0.1 % more thrust than an 80 % bell with 60 % of its length. The contour is
kept as a study of the planar method; it is not a design to build. The NASA
Glenn design-tool page [3]_ is cited as design context only.

References
----------
.. [1] NASA-MOC-CARTESIAN-1993. Aldo and Argrow, Cartesian characteristic and
       compatibility equations (1a,b). https://ntrs.nasa.gov/citations/19940019183
.. [2] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
       Compressible Flow", NACA Report 1135, 1953.
.. [3] NASA Glenn Research Center, "Inlets and Nozzles Design and Analysis
       Software", method-of-characteristics design-tool context.
       https://www.nasa.gov/glenn/research/inlets-and-nozzles/design-analysis-software/
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction as F
from itertools import pairwise
from math import asin, atan2, cos, degrees, pi, radians, tan

from rocket_propulsion.compressible import calculate_isentropic, mach_from_isentropic
from rocket_propulsion.core.errors import ConvergenceError, DomainError
from rocket_propulsion.core.validation import integer, numeric_range_guard

from .dimensional_numerics import (
    dimensional,
    radial_growth,
    radius_exit,
    station_geometry,
    throat_radius,
    wall_area,
)
from .nozzle_contour import NozzleContour, NozzleStation, _checked_contour, _positive


@dataclass(frozen=True, slots=True)
class CharacteristicPoint:
    """One solved node in the planar characteristic mesh.

    Attributes
    ----------
    row, column : int
        Mesh indices: ``row`` is the expansion-fan characteristic and
        ``column`` the position along it from the centreline.
    x_m, radius_m : float
        Mapped node position in m.
    flow_angle_deg, prandtl_meyer_deg, mach_angle_deg : float
        Flow angle ``theta``, Prandtl-Meyer angle ``nu`` and Mach angle ``mu``.
    mach : float
        Mach number.
    k_plus_deg, k_minus_deg : float
        Riemann invariants ``theta - nu`` and ``theta + nu`` in degrees.
    boundary : str
        ``"centerline"``, ``"wall"`` or ``"interior"``.

    Notes
    -----
    ``nu`` and ``mu`` are related to Mach number by the Prandtl-Meyer
    function and ``mu = asin(1/M)`` [1]_; the invariants are constant along
    the characteristic families of planar irrotational flow [2]_.

    References
    ----------
    .. [1] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
           Compressible Flow", NACA Report 1135, 1953.
    .. [2] NASA-MOC-CARTESIAN-1993. Aldo and Argrow, Cartesian characteristic and
           compatibility equations (1a,b). https://ntrs.nasa.gov/citations/19940019183
    """

    row: int
    column: int
    x_m: float
    radius_m: float
    flow_angle_deg: float
    prandtl_meyer_deg: float
    mach: float
    mach_angle_deg: float
    k_plus_deg: float
    k_minus_deg: float
    boundary: str


@dataclass(frozen=True, slots=True)
class MocResiduals:
    """Boundary and target residuals for an MOC design.

    Attributes
    ----------
    wall_tangency_max_deg : float
        Largest difference between a mapped wall-segment angle and the mean
        flow angle of its end nodes.
    centerline_symmetry_max_deg : float
        Largest absolute flow angle on the centreline.
    exit_mach_absolute : float
        ``|M_wall,exit - M_target|`` with ``M_target`` from the isentropic area
        ratio [2]_.

    Notes
    -----
    Wall tangency and centreline symmetry are the boundary conditions of the
    characteristic net [1]_; the residuals measure how well the discrete net
    meets them.

    References
    ----------
    .. [1] NASA-MOC-CARTESIAN-1993. Aldo and Argrow, Cartesian characteristic and
           compatibility equations (1a,b). https://ntrs.nasa.gov/citations/19940019183
    .. [2] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
           Compressible Flow", NACA Report 1135, 1953.
    """

    wall_tangency_max_deg: float
    centerline_symmetry_max_deg: float
    exit_mach_absolute: float


@dataclass(frozen=True, slots=True)
class MocDesign:
    """Common nozzle contour plus the characteristic net and its diagnostics.

    Attributes
    ----------
    contour : NozzleContour
        Mapped contour with isentropic converging stations and characteristic
        wall stations.
    characteristic_lines : tuple of tuple of CharacteristicPoint
        Mesh nodes grouped by expansion-fan characteristic.
    geometry_mode : str
        ``"axisymmetric-area-corrected"`` or ``"planar"``.
    exit_mach_target, exit_mach_computed : float
        Target exit Mach number from the area ratio and the last wall-node
        Mach number.
    characteristic_count : int
        Number of expansion-fan characteristics.
    residuals : MocResiduals
        Wall, centreline and exit-Mach residuals.
    refined_length_change_relative : float
        Relative change in diverging length when the characteristic count is
        doubled, or halved for counts above 40; a mesh-sensitivity indicator,
        not an error bound.
    source, source_url : str
        Design-context reference.

    Notes
    -----
    The net is a planar characteristic solution [1]_ mapped to the requested
    radii; see :func:`generate_moc_nozzle`.

    References
    ----------
    .. [1] NASA-MOC-CARTESIAN-1993. Aldo and Argrow, Cartesian characteristic and
           compatibility equations (1a,b). https://ntrs.nasa.gov/citations/19940019183
    """

    contour: NozzleContour
    characteristic_lines: tuple[tuple[CharacteristicPoint, ...], ...]
    geometry_mode: str
    exit_mach_target: float
    exit_mach_computed: float
    characteristic_count: int
    residuals: MocResiduals
    refined_length_change_relative: float
    source: str
    source_url: str


@dataclass(slots=True)
class _Point:
    """Mutable working node used while the normalized mesh is built."""

    theta: float
    nu: float
    mach: float
    mu: float
    k_plus: float
    k_minus: float
    x: float = 0.0
    y: float = 0.0
    boundary: str = "interior"


def _intersection(
    x1: float,
    y1: float,
    slope1: float,
    x2: float,
    y2: float,
    slope2: float,
) -> tuple[float, float]:
    """Return the intersection of two straight lines given by point and slope.

    Raises
    ------
    ConvergenceError
        If the slopes differ by less than 1e-12 (parallel characteristics).
    """

    denominator = slope1 - slope2
    if abs(denominator) < 1.0e-12:
        raise ConvergenceError(
            "MOC characteristic lines became parallel.",
            code="moc_parallel_characteristics",
        )
    x = (y2 - y1 + slope1 * x1 - slope2 * x2) / denominator
    return x, y1 + slope1 * (x - x1)


def _state_gamma(theta: float, nu: float, gamma: float,
                 memo: dict[tuple[float, float], float] | None = None) -> _Point:
    """Return the node state for flow angle ``theta`` and Prandtl-Meyer angle ``nu``.

    ``memo`` optionally reuses inverted Mach numbers for repeated ``(nu, gamma)``
    within one mesh build; the inverse is a pure function of those floats.

    Mach number is obtained by inverting the Prandtl-Meyer function [1]_;
    ``mu = asin(1/M)`` and the invariants are ``K+ = theta - nu`` and
    ``K- = theta + nu`` (degrees).

    Raises
    ------
    ConvergenceError
        If ``nu`` is negative.

    References
    ----------
    .. [1] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
           Compressible Flow", NACA Report 1135, 1953.
    """
    if nu < 0.0:
        raise ConvergenceError(
            "MOC produced a negative Prandtl-Meyer angle.",
            code="moc_invalid_state",
            details={"theta_deg": theta, "nu_deg": nu},
        )
    key = (max(0.0, nu), gamma)
    mach = memo.get(key) if memo is not None else None
    if mach is None:
        mach = mach_from_isentropic("prandtl_meyer_deg", key[0], gamma)
        if memo is not None:
            memo[key] = mach
    mu = degrees(asin(1.0 / mach))
    return _Point(theta, nu, mach, mu, theta - nu, theta + nu)


def _normalized_mesh(
    *, exit_mach: float, gamma: float, characteristic_count: int,
    wall_offset_coordinates: bool = False,
) -> tuple[list[list[_Point]], list[_Point]]:
    """Build the normalized minimum-length mesh with unit throat half-height.

    Notes
    -----
    A sharp-corner expansion fan at the throat turns the wall to
    ``theta_max = nu(M_exit)/2`` in ``characteristic_count`` equal steps.
    Centreline nodes have ``theta = 0``; interior nodes take ``theta`` and
    ``nu`` from the invariants ``K+`` and ``K-`` carried along the two
    families; wall nodes cancel the incoming wave so the wall turns back to
    axial flow [1]_. Node positions intersect straight characteristic segments
    whose slopes, ``tan(theta + mu)`` for ``C+`` and ``tan(theta - mu)`` for
    ``C-``, use angles averaged over the two end nodes [2]_.

    Returns
    -------
    tuple
        ``(rows, wall)``: mesh rows by fan characteristic, and wall nodes from
        the throat to the exit.

    References
    ----------
    .. [1] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
           Compressible Flow", NACA Report 1135, 1953.
    .. [2] NASA-MOC-CARTESIAN-1993. Aldo and Argrow, Cartesian characteristic and
           compatibility equations (1a,b). https://ntrs.nasa.gov/citations/19940019183
    """
    memo: dict[tuple[float, float], float] = {}
    exit_nu = calculate_isentropic(exit_mach, gamma).prandtl_meyer_deg
    assert exit_nu is not None
    maximum_wall_angle = 0.5 * exit_nu
    throat_y, center_y = (0.0, -1.0) if wall_offset_coordinates else (1.0, 0.0)
    angle_step = maximum_wall_angle / characteristic_count
    rows: list[list[_Point]] = []
    wall: list[_Point] = []
    throat_wall = _state_gamma(maximum_wall_angle, maximum_wall_angle, gamma, memo=memo)
    throat_wall.x = 0.0
    throat_wall.y = throat_y
    throat_wall.boundary = "wall"
    wall.append(throat_wall)

    for row_index in range(characteristic_count):
        fan_index = row_index + 1
        fan_angle = fan_index * angle_step
        length = characteristic_count + 2 - fan_index
        row: list[_Point] = []
        for column in range(length):
            if column == 0:
                point = _state_gamma(0.0, 2.0 * fan_angle, gamma, memo=memo)
                point.boundary = "centerline"
            elif column == length - 1:
                incoming = row[column - 1]
                theta = maximum_wall_angle - fan_angle
                nu = theta - incoming.k_plus
                point = _state_gamma(theta, nu, gamma, memo=memo)
                point.boundary = "wall"
            else:
                lower = row[column - 1]
                initial_angle = (fan_index + column) * angle_step
                k_plus = lower.k_plus
                k_minus = 2.0 * initial_angle
                point = _state_gamma(
                    0.5 * (k_plus + k_minus),
                    0.5 * (k_minus - k_plus),
                    gamma, memo=memo)

            if column == 0:
                if row_index == 0:
                    source = _state_gamma(fan_angle, fan_angle, gamma, memo=memo)
                    source_x, source_y = 0.0, throat_y
                else:
                    source = rows[row_index - 1][1]
                    source_x, source_y = source.x, source.y
                slope = tan(
                    radians(
                        0.5
                        * (
                            source.theta
                            - source.mu
                            + point.theta
                            - point.mu
                        )
                    )
                )
                if abs(slope) < 1.0e-12:
                    raise ConvergenceError("MOC centerline characteristic has zero slope.")
                point.x = source_x + (center_y-source_y) / slope
                point.y = center_y
                point.boundary = "centerline"
            elif column == length - 1:
                lower = row[column - 1]
                previous_wall = wall[-1]
                characteristic_slope = tan(
                    radians(
                        0.5
                        * (
                            lower.theta
                            + lower.mu
                            + point.theta
                            + point.mu
                        )
                    )
                )
                wall_slope = tan(
                    radians(0.5 * (previous_wall.theta + point.theta))
                )
                point.x, point.y = _intersection(
                    previous_wall.x,
                    previous_wall.y,
                    wall_slope,
                    lower.x,
                    lower.y,
                    characteristic_slope,
                )
                wall.append(point)
            else:
                lower = row[column - 1]
                if row_index == 0:
                    initial_angle = (fan_index + column) * angle_step
                    upper_state = _state_gamma(initial_angle, initial_angle, gamma, memo=memo)
                    upper_x, upper_y = 0.0, throat_y
                else:
                    upper_state = rows[row_index - 1][column + 1]
                    upper_x, upper_y = upper_state.x, upper_state.y
                positive_slope = tan(
                    radians(
                        0.5
                        * (
                            lower.theta
                            + lower.mu
                            + point.theta
                            + point.mu
                        )
                    )
                )
                negative_slope = tan(
                    radians(
                        0.5
                        * (
                            upper_state.theta
                            - upper_state.mu
                            + point.theta
                            - point.mu
                        )
                    )
                )
                point.x, point.y = _intersection(
                    lower.x,
                    lower.y,
                    positive_slope,
                    upper_x,
                    upper_y,
                    negative_slope,
                )
            row.append(point)
        rows.append(row)
    return rows, wall


def _build_design(
    *,
    throat_area_m2: float,
    area_ratio: float,
    gamma: float,
    characteristic_count: int,
    axisymmetric_correction: bool,
) -> tuple[NozzleContour, tuple[tuple[CharacteristicPoint, ...], ...], MocResiduals]:
    """Solve the normalized mesh and map it to the requested throat and exit radii.

    The planar wall height ``y`` is mapped linearly from ``[1, y_exit]`` to
    ``[r_t, r_t sqrt(area_ratio)]`` and ``x`` is scaled by the same factor;
    interior nodes are scaled with the local wall height. The mapped wall
    therefore reproduces the requested exit area, but it is not an
    axisymmetric characteristic solution. A cosine converging section of
    length ``1.5 r_t`` from a chamber radius of ``2.5 r_t`` is prepended.
    """
    exit_mach = mach_from_isentropic("area_ratio_supersonic", area_ratio, gamma)
    wall_offset = area_ratio <= 1.001
    rows, wall = _normalized_mesh(
        exit_mach=exit_mach,
        gamma=gamma,
        characteristic_count=characteristic_count,
        wall_offset_coordinates=wall_offset,
    )
    radius_throat = throat_radius(throat_area_m2)
    radius_increment = radial_growth(radius_throat, area_ratio)
    exit_radius = radius_exit(throat_area_m2, area_ratio)
    raw_growth = wall[-1].y if wall_offset else wall[-1].y-1.0
    if raw_growth <= 0.0:
        raise ConvergenceError(
            "MOC wall did not expand beyond the throat.",
            code="moc_invalid_contour",
        )

    def mapped_wall_radius(normalized_radius: float) -> float:
        if normalized_radius == wall[-1].y:
            return exit_radius
        growth = normalized_radius if wall_offset else normalized_radius-1.0
        return dimensional(F(radius_throat)+F(growth)*F(radius_increment)/F(raw_growth), 'radius_m')

    x_scale = dimensional(F(radius_increment)/F(raw_growth), 'x_scale_m')
    wall_x = [point.x for point in wall]

    def wall_height_at(x_position: float) -> float:
        index = min(max(1, bisect_right(wall_x, x_position)), len(wall_x) - 1)
        left = wall[index - 1]
        right = wall[index]
        if right.x == left.x:
            raise ConvergenceError('MOC wall interpolation has duplicate x.', code='moc_invalid_contour')
        fraction = (x_position - left.x) / (right.x - left.x)
        return left.y + fraction * (right.y - left.y)

    def mapped_mesh_radius(point: _Point) -> float:
        if point.boundary == "centerline":
            return 0.0
        local_wall_height = max(wall_height_at(point.x), point.y)
        local_wall_radius = mapped_wall_radius(local_wall_height)
        if wall_offset:
            return local_wall_radius * (1.0+point.y)/(1.0+local_wall_height)
        return local_wall_radius * point.y / local_wall_height
    characteristic_lines: list[tuple[CharacteristicPoint, ...]] = []
    for row_index, row in enumerate(rows):
        points = tuple(
            CharacteristicPoint(
                row=row_index,
                column=column,
                x_m=point.x * x_scale,
                radius_m=mapped_mesh_radius(point),
                flow_angle_deg=point.theta,
                prandtl_meyer_deg=point.nu,
                mach=point.mach,
                mach_angle_deg=point.mu,
                k_plus_deg=point.k_plus,
                k_minus_deg=point.k_minus,
                boundary=point.boundary,
            )
            for column, point in enumerate(row)
        )
        characteristic_lines.append(points)

    chamber_radius = 2.5 * radius_throat
    converging_length = 1.5 * radius_throat
    stations: list[NozzleStation] = []
    converging_count = max(15, characteristic_count)
    for index in range(converging_count):
        fraction = index / (converging_count - 1)
        radius = radius_throat + (chamber_radius-radius_throat) * (
            0.5 + 0.5 * cos(pi * fraction)
        )
        local_area, local_ratio = station_geometry(radius, radius_throat,throat_area_m2)
        mach = (
            1.0
            if index == converging_count - 1
            else mach_from_isentropic("area_ratio_subsonic", local_ratio, gamma)
        )
        flow = calculate_isentropic(mach, gamma)
        stations.append(
            NozzleStation(
                x_m=-converging_length * (1.0 - fraction),
                radius_m=radius,
                area_m2=local_area,
                area_ratio=local_ratio,
                mach=mach,
                pressure_total_ratio=flow.pressure_total_ratio,
                temperature_total_ratio=flow.temperature_total_ratio,
            )
        )
    for index, point in enumerate(wall[1:], start=1):
        radius = mapped_wall_radius(point.y)
        area, local_ratio = station_geometry(radius, radius_throat,throat_area_m2,
                                             area_ratio if index == len(wall)-1 else None)
        mach = point.mach
        flow = calculate_isentropic(mach, gamma)
        stations.append(
            NozzleStation(
                x_m=point.x * x_scale,
                radius_m=radius,
                area_m2=area,
                area_ratio=local_ratio,
                mach=mach,
                pressure_total_ratio=flow.pressure_total_ratio,
                temperature_total_ratio=flow.temperature_total_ratio,
            )
        )
    wall_residuals = []
    mapped_wall = [
        (point.x * x_scale, mapped_wall_radius(point.y), point.theta) for point in wall
    ]
    for left, right in pairwise(mapped_wall):
        segment_angle = degrees(
            atan2(right[1] - left[1], right[0] - left[0])
        )
        wall_residuals.append(abs(segment_angle - 0.5 * (left[2] + right[2])))
    residuals = MocResiduals(
        wall_tangency_max_deg=max(wall_residuals, default=0.0),
        centerline_symmetry_max_deg=max(
            abs(point.theta)
            for row in rows
            for point in row
            if point.boundary == "centerline"
        ),
        exit_mach_absolute=abs(wall[-1].mach - exit_mach),
    )
    surface_area = wall_area(stations)
    diverging_length = stations[-1].x_m
    contour = NozzleContour(
        contour="moc-axisymmetric-corrected" if axisymmetric_correction else "moc-planar",
        throat_radius_m=radius_throat,
        chamber_radius_m=chamber_radius,
        exit_radius_m=exit_radius,
        converging_length_m=converging_length,
        diverging_length_m=diverging_length,
        total_length_m=converging_length + diverging_length,
        throat_area_m2=throat_area_m2,
        exit_area_m2=throat_area_m2 * area_ratio,
        area_ratio=area_ratio,
        half_angle_deg=0.5
        * (calculate_isentropic(exit_mach, gamma).prandtl_meyer_deg or 0.0),
        stations=tuple(stations),
        model_fidelity="planar characteristic net mapped to a round nozzle; not an axisymmetric solution",
        wall_tangency_residual_deg=residuals.wall_tangency_max_deg,
        centerline_symmetry_residual_deg=residuals.centerline_symmetry_max_deg,
        convergence_delta_exit_mach=residuals.exit_mach_absolute,
        surface_area_m2=surface_area,
        source="planar characteristic compatibility; NASA MOC design context",
    )
    return _checked_contour(contour), tuple(characteristic_lines), residuals


@numeric_range_guard('geometry')
def generate_moc_nozzle(
    *,
    throat_area_m2: float,
    area_ratio: float,
    gamma: float = 1.22,
    characteristic_count: int = 20,
    axisymmetric_correction: bool = True,
) -> MocDesign:
    """Generate a planar minimum-length contour, mapped to a round nozzle, and a refinement check.

    Parameters
    ----------
    throat_area_m2 : float
        Throat area in m^2, finite and positive.
    area_ratio : float
        Exit-to-throat area ratio, greater than one.
    gamma : float, default 1.22
        Ratio of specific heats, greater than one.
    characteristic_count : int, default 20
        Number of expansion-fan characteristics, between 5 and 80.
    axisymmetric_correction : bool, default True
        Label the mapped contour ``"moc-axisymmetric-corrected"`` instead of
        ``"moc-planar"``. The geometry is the same: neither is an axisymmetric
        characteristic solution.

    Returns
    -------
    MocDesign
        Contour, characteristic net, residuals and refinement indicator.

    Raises
    ------
    DomainError
        If an input is outside its domain.
    ConvergenceError
        If the characteristic construction degenerates (parallel
        characteristics, negative Prandtl-Meyer angle or a wall that does not
        expand).

    Notes
    -----
    The design exit Mach number comes from the supersonic isentropic area
    ratio [2]_. The planar minimum-length net is built with the compatibility
    relations ``theta -+ nu = const`` along ``C+``/``C-`` [1]_, [2]_ and mapped
    to the requested radii. The design is repeated with twice the
    characteristic count, or half of it above 40, and the relative change in
    diverging length is reported as a mesh-sensitivity indicator. No divergence
    efficiency is stated: the axial exit flow of the planar design is lost in
    the mapping, and :func:`~rocket_propulsion.geometry.contour_flow.solve_contour_flow`
    computes what remains. The NASA Glenn design-tool page [3]_ is design
    context, not validation.

    References
    ----------
    .. [1] NASA-MOC-CARTESIAN-1993. Aldo and Argrow, Cartesian characteristic and
           compatibility equations (1a,b). https://ntrs.nasa.gov/citations/19940019183
    .. [2] NACA-TR-1135. Ames Research Staff, "Equations, Tables, and Charts for
           Compressible Flow", NACA Report 1135, 1953.
    .. [3] NASA Glenn Research Center, "Inlets and Nozzles Design and Analysis
           Software", method-of-characteristics design-tool context.
           https://www.nasa.gov/glenn/research/inlets-and-nozzles/design-analysis-software/
    """

    throat_area_m2 = _positive(throat_area_m2, 'throat_area_m2')
    area_ratio = _positive(area_ratio, 'area_ratio')
    gamma = _positive(gamma, 'gamma')
    characteristic_count = integer(characteristic_count, 'characteristic_count')
    if not isinstance(axisymmetric_correction, bool):
        raise DomainError('axisymmetric_correction must be a boolean.', field='axisymmetric_correction')
    if area_ratio <= 1.0:
        raise DomainError("MOC area ratio must exceed one.", field='area_ratio')
    if gamma <= 1.0:
        raise DomainError("Gamma must exceed one.", field='gamma')
    if not 5 <= characteristic_count <= 80:
        raise DomainError("Characteristic count must be between 5 and 80.", field='characteristic_count')
    contour, lines, residuals = _build_design(
        throat_area_m2=throat_area_m2,
        area_ratio=area_ratio,
        gamma=gamma,
        characteristic_count=characteristic_count,
        axisymmetric_correction=axisymmetric_correction,
    )
    refined, _, _ = _build_design(
        throat_area_m2=throat_area_m2,
        area_ratio=area_ratio,
        gamma=gamma,
        characteristic_count=(characteristic_count * 2 if characteristic_count <= 40
                              else characteristic_count // 2),
        axisymmetric_correction=axisymmetric_correction,
    )
    relative_change = dimensional(abs(F(refined.diverging_length_m)-F(contour.diverging_length_m))
                                  /F(refined.diverging_length_m), 'refined_length_change_relative')
    return MocDesign(
        contour=contour,
        characteristic_lines=lines,
        geometry_mode=(
            "axisymmetric-area-corrected" if axisymmetric_correction else "planar"
        ),
        exit_mach_target=mach_from_isentropic(
            "area_ratio_supersonic", area_ratio, gamma
        ),
        exit_mach_computed=contour.stations[-1].mach,
        characteristic_count=characteristic_count,
        residuals=residuals,
        refined_length_change_relative=relative_change,
        source="Method of Characteristics; NASA nozzle-design literature",
        source_url="https://www.nasa.gov/glenn/research/inlets-and-nozzles/design-analysis-software/",
    )

