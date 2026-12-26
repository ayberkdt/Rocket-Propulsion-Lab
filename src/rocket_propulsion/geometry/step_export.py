"""Nozzle wall or flow as a solid of revolution in a STEP file.

CAD and mesh programs read STEP files (ISO 10303-21) as exact bodies, where a triangle mesh is only an approximation. The solid is written as an advanced
boundary representation of application protocol 214. Between its edges the wall is one smooth surface: a cubic spline through all stations, turned around the axis.
Straight pieces become cylinders and cones. An edge stands where the contour has a corner.

Two bodies can be written: the space that the gas fills, or a wall of a given thickness around it. Neither is a design. Cooling channels, flanges and
tolerances are missing; the thickness is an input.

Checks: every edge belongs to two faces that run along it in opposite directions, and the volume follows from the splines. ``verification/step_export`` holds the
volumes that OpenCASCADE finds in the files.

References
----------
.. [1] ISO-10303-21. ISO 10303-21:2016, clear text encoding of the exchange structure (bibliographic citation).
.. [2] ISO-10303-214. ISO 10303-214, core data for automotive mechanical design processes (bibliographic citation).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import atan2, cos, fsum, hypot, pi, radians, sqrt

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.validation import real, real_tuple, text

from .nozzle_contour import NozzleContour

__all__ = ["StepSolid", "export_nozzle_step", "solid_of_revolution"]

#: Nodes and weights of Gauss's rule with five points on (0, 1); exact for polynomials of degree nine.
_GAUSS = tuple((0.5 + 0.5 * s * node, 0.5 * weight) for node, weight in (
    (0.0, 128.0 / 225.0), (sqrt(5.0 - 2.0 * sqrt(10.0 / 7.0)) / 3.0, (322.0 + 13.0 * sqrt(70.0)) / 900.0),
    (sqrt(5.0 + 2.0 * sqrt(10.0 / 7.0)) / 3.0, (322.0 - 13.0 * sqrt(70.0)) / 900.0)) for s in ((1.0,) if node == 0.0 else (-1.0, 1.0)))


@dataclass(frozen=True, slots=True)
class StepSolid:
    """A solid of revolution and its STEP file.

    Attributes
    ----------
    text : str
        The file, with coordinates in millimetres. The axis of revolution is the x axis.
    volume_m3 : float
        Of the solid, from its splines.
    faces : int
    corners_x_m : tuple of float
        Places where the wall has an edge, besides both ends.
    largest_bulge_m : float
        Largest distance between the smooth wall and the straight line between two stations. Between the stations the contour says nothing, so this
        is what the smoothing adds.
    """

    text: str
    volume_m3: float
    faces: int
    corners_x_m: tuple[float, ...]
    largest_bulge_m: float


@dataclass(frozen=True, slots=True)
class _Piece:
    """Part of a contour between two edges: a cubic spline ``(x(t), r(t))`` over the length of its chords."""

    knots: tuple[float, ...]
    x: tuple[tuple[float, float, float, float], ...]  #: coefficients of every span in powers of t - t_k
    r: tuple[tuple[float, float, float, float], ...]
    straight: bool

    def at(self, span: int, s: float) -> tuple[float, float, float]:
        """``x``, ``r`` and ``dx/dt``."""
        a, b = self.x[span], self.r[span]
        return (a[0] + s * (a[1] + s * (a[2] + s * a[3])), b[0] + s * (b[1] + s * (b[2] + s * b[3])), a[1] + s * (2.0 * a[2] + 3.0 * s * a[3]))

    def control_points(self) -> list[tuple[float, float]]:
        """Points of the B-spline with the knots of the pieces, from the polar form of the cubic polynomials."""
        knots, count = self.knots, len(self.knots) - 1
        full = [knots[0]] * 3 + list(knots) + [knots[-1]] * 3
        points = []
        for i in range(count + 3):
            triple = full[i + 1:i + 4]
            span = min(max(i - 2, 0), count - 1)  # any span on which the basis function lives
            a, b, c = (value - knots[span] for value in triple)
            points.append(tuple(k[0] + k[1] * (a + b + c) / 3.0 + k[2] * (a * b + b * c + c * a) / 3.0 + k[3] * a * b * c
                                for k in (self.x[span], self.r[span])))
        return points  # type: ignore[return-value]


def _spline(t: Sequence[float], y: Sequence[float]) -> tuple[tuple[float, float, float, float], ...]:
    """Cubic spline through the points; the slopes at the ends are those of the parabola through three points."""
    count = len(t) - 1
    if count == 1:
        return ((y[0], (y[1] - y[0]) / (t[1] - t[0]), 0.0, 0.0),)
    h = [b - a for a, b in pairwise(t)]
    rise = [(b - a) / step for (a, b), step in zip(pairwise(y), h, strict=True)]
    first = rise[0] - (rise[1] - rise[0]) * h[0] / (h[0] + h[1])
    last = rise[-1] + (rise[-1] - rise[-2]) * h[-1] / (h[-1] + h[-2])
    slopes = [first, *([0.0] * (count - 1)), last]
    # Continuity of the second derivative at the inner points, eliminated from the first to the last.
    upper, right = [0.0] * (count + 1), [0.0] * (count + 1)
    right[0] = first
    for k in range(1, count):
        low, high = h[k], h[k - 1]
        pivot = 2.0 * (low + high) - low * upper[k - 1]
        upper[k] = high / pivot
        right[k] = (3.0 * (low * rise[k - 1] + high * rise[k]) - low * right[k - 1]) / pivot
    for k in range(count - 1, 0, -1):
        slopes[k] = right[k] - upper[k] * slopes[k + 1]
    return tuple((y[k], slopes[k], (3.0 * rise[k] - 2.0 * slopes[k] - slopes[k + 1]) / h[k], (slopes[k] + slopes[k + 1] - 2.0 * rise[k]) / h[k] ** 2)
                 for k in range(count))


def _corners(x: Sequence[float], r: Sequence[float], angle: float) -> list[int]:
    """Stations at which the direction turns twice as much as at both neighbours, and by ``angle`` more."""
    way = [atan2(rb - ra, xb - xa) for (xa, ra), (xb, rb) in pairwise(zip(x, r, strict=True))]
    turn = [0.0] + [abs(b - a) for a, b in pairwise(way)] + [0.0]
    beside = [max(turn[k - 1], turn[k + 1]) for k in range(1, len(x) - 1)]
    return [k for k, usual in enumerate(beside, 1) if turn[k] > max(2.0 * usual, usual + angle)]


def _pieces(x: Sequence[float], r: Sequence[float], corners: Sequence[int]) -> list[_Piece]:
    found = []
    for a, b in pairwise([0, *corners, len(x) - 1]):
        xs, rs = x[a:b + 1], r[a:b + 1]
        length = hypot(xs[-1] - xs[0], rs[-1] - rs[0])
        away = max(abs((xs[-1] - xs[0]) * (rk - rs[0]) - (rs[-1] - rs[0]) * (xk - xs[0])) / length for xk, rk in zip(xs, rs, strict=True))
        straight = away <= 1e-9 * length
        if straight:
            xs, rs = [xs[0], xs[-1]], [rs[0], rs[-1]]
        t = [0.0]
        for (xa, ra), (xb, rb) in pairwise(zip(xs, rs, strict=True)):
            t.append(t[-1] + hypot(xb - xa, rb - ra))
        found.append(_Piece(tuple(t), _spline(t, xs), _spline(t, rs), straight))
    return found


def _swept(pieces: Sequence[_Piece]) -> float:
    """``pi int r^2 dx``."""
    parts = []
    for piece in pieces:
        for span, (a, b) in enumerate(pairwise(piece.knots)):
            for share, weight in _GAUSS:
                _, radius, rate = piece.at(span, share * (b - a))
                parts.append(weight * (b - a) * radius * radius * rate)
    return pi * fsum(parts)


def _bulge(pieces: Sequence[_Piece]) -> float:
    """Largest distance of the spline from its chords, at nine places of every span."""
    largest = 0.0
    for piece in pieces:
        for span, (a, b) in enumerate(pairwise(piece.knots)):
            (xa, ra, _), (xb, rb, _) = piece.at(span, 0.0), piece.at(span, b - a)
            for k in range(1, 10):
                x, r, _ = piece.at(span, 0.1 * k * (b - a))
                largest = max(largest, abs((xb - xa) * (r - ra) - (rb - ra) * (x - xa)) / hypot(xb - xa, rb - ra))
    return largest


class _Writer:
    """Numbered records of a STEP file."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.known: dict[str, int] = {}
        self.faces = 0

    def add(self, record: str) -> int:
        """Number of the record; a record that exists already is used again."""
        if record not in self.known:
            self.lines.append(f"#{len(self.lines) + 1}={record};")
            self.known[record] = len(self.lines)
        return self.known[record]

    def point(self, x: float, y: float, z: float) -> int:
        return self.add(f"CARTESIAN_POINT('',({_number(1e3 * x)},{_number(1e3 * y)},{_number(1e3 * z)}))")

    def direction(self, x: float, y: float, z: float) -> int:
        return self.add(f"DIRECTION('',({_number(x)},{_number(y)},{_number(z)}))")

    def frame(self, x: float, forward: bool = True) -> int:
        """Axes at a place of the axis of revolution; angles count from +y."""
        return self.add(f"AXIS2_PLACEMENT_3D('',#{self.point(x, 0.0, 0.0)},#{self.direction(1.0 if forward else -1.0, 0.0, 0.0)},#{self.direction(0.0, 1.0, 0.0)})")


def _number(value: float) -> str:
    """Shortest decimal that gives the same binary number, with the point that the format asks for."""
    shown = repr(value + 0.0).upper()
    if "." not in shown:
        shown = shown.replace("E", ".E") if "E" in shown else shown + "."
    return shown


def _references(numbers: Sequence[int]) -> str:
    return "(" + ",".join(f"#{number}" for number in numbers) + ")"


class _Skin:
    """One contour turned around the axis: rings, lines along the wall and faces in two halves."""

    def __init__(self, out: _Writer, pieces: Sequence[_Piece]) -> None:
        self.out = out
        ends = [piece.at(0, 0.0)[:2] for piece in pieces]
        last = pieces[-1]
        ends.append(last.at(len(last.knots) - 2, last.knots[-1] - last.knots[-2])[:2])
        self.corners = [x for x, _ in ends]
        self.rings = []
        vertices = []
        for x, r in ends:
            start, across = (out.add(f"VERTEX_POINT('',#{out.point(x, sign * r, 0.0)})") for sign in (1.0, -1.0))
            circle = out.add(f"CIRCLE('',#{out.frame(x)},{_number(1e3 * r)})")
            self.rings.append((out.add(f"EDGE_CURVE('',#{start},#{across},#{circle},.T.)"), out.add(f"EDGE_CURVE('',#{across},#{start},#{circle},.T.)")))
            vertices.append((start, across))
        self.sides, self.surfaces = [], []
        for k, piece in enumerate(pieces):
            curves = [self._curve(piece, sign) for sign in (1.0, -1.0)]
            self.sides.append(tuple(out.add(f"EDGE_CURVE('',#{vertices[k][i]},#{vertices[k + 1][i]},#{curves[i]},.T.)") for i in (0, 1)))
            self.surfaces.append(self._surface(piece, ends[k], ends[k + 1], curves[0]))

    def _curve(self, piece: _Piece, sign: float) -> int:
        """Line or spline along the wall at the angle zero or half a turn."""
        out = self.out
        if piece.straight:
            (xa, ra, _), (xb, rb, _) = piece.at(0, 0.0), piece.at(0, piece.knots[-1])
            length = hypot(xb - xa, rb - ra)
            vector = out.add(f"VECTOR('',#{out.direction((xb - xa) / length, sign * (rb - ra) / length, 0.0)},1.)")
            return out.add(f"LINE('',#{out.point(xa, sign * ra, 0.0)},#{vector})")
        points = _references([out.point(x, sign * r, 0.0) for x, r in piece.control_points()])
        inner = len(piece.knots) - 2
        multiplicities = ",".join(["4", *(["1"] * inner), "4"])
        knots = ",".join(_number(1e3 * value) for value in piece.knots)
        return out.add(f"B_SPLINE_CURVE_WITH_KNOTS('',3,{points},.UNSPECIFIED.,.F.,.F.,({multiplicities}),({knots}),.UNSPECIFIED.)")

    def _surface(self, piece: _Piece, first: Sequence[float], last: Sequence[float], curve: int) -> int:
        out = self.out
        if not piece.straight:
            axis = out.add(f"AXIS1_PLACEMENT('',#{out.point(0.0, 0.0, 0.0)},#{out.direction(1.0, 0.0, 0.0)})")
            return out.add(f"SURFACE_OF_REVOLUTION('',#{curve},#{axis})")
        (xa, ra), (xb, rb) = first, last
        if ra == rb:
            return out.add(f"CYLINDRICAL_SURFACE('',#{out.frame(xa)},{_number(1e3 * ra)})")
        # The half angle of a cone is positive, so its axis points to the wider end.
        angle = atan2(abs(rb - ra), xb - xa)
        return out.add(f"CONICAL_SURFACE('',#{out.frame(xa, rb > ra)},{_number(1e3 * ra)},{_number(angle)})")

    def faces(self, outward: bool) -> list[int]:
        """Both halves of every piece. ``outward`` says whether the material lies between wall and axis."""
        found = []
        for k, surface in enumerate(self.surfaces):
            for half in (0, 1):
                loop = [(self.rings[k][half], True), (self.sides[k][1 - half], True), (self.rings[k + 1][half], False), (self.sides[k][half], False)]
                if not outward:
                    loop = [(edge, not forward) for edge, forward in reversed(loop)]
                found.append(self.face(surface, [loop], outward))
        return found

    def ends(self, inner: _Skin | None) -> list[int]:
        """Flat faces at the inlet and the exit, with a hole if there is an inner contour."""
        out, found = self.out, []
        for index, forward in ((0, False), (-1, True)):
            x = self.corners[index]
            plane = out.add(f"PLANE('',#{out.frame(x, forward)})")
            loops = [self._round(self.rings[index], forward)]
            if inner is not None:
                loops.append(self._round(inner.rings[index], not forward))
            found.append(self.face(plane, loops, True))
        return found

    @staticmethod
    def _round(ring: tuple[int, int], forward: bool) -> list[tuple[int, bool]]:
        return [(ring[0], True), (ring[1], True)] if forward else [(ring[1], False), (ring[0], False)]

    def face(self, surface: int, loops: Sequence[Sequence[tuple[int, bool]]], same: bool) -> int:
        out, bounds = self.out, []
        for k, loop in enumerate(loops):
            edges = [out.add(f"ORIENTED_EDGE('',*,*,#{edge},{'.T.' if forward else '.F.'})") for edge, forward in loop]
            ring = out.add(f"EDGE_LOOP('',{_references(edges)})")
            bounds.append(out.add(f"{'FACE_OUTER_BOUND' if k == 0 else 'FACE_BOUND'}('',#{ring},.T.)"))
        out.faces += 1
        return out.add(f"ADVANCED_FACE('',{_references(bounds)},#{surface},{'.T.' if same else '.F.'})")


def _file(out: _Writer, solid: int, name: str) -> str:
    """Product, units and header around the solid."""
    context = out.add("APPLICATION_CONTEXT('core data for automotive mechanical design processes')")
    out.add(f"APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,#{context})")
    discipline = out.add(f"PRODUCT_CONTEXT('',#{context},'mechanical')")
    product = out.add(f"PRODUCT('{name}','{name}','',(#{discipline}))")
    out.add(f"PRODUCT_RELATED_PRODUCT_CATEGORY('part','',(#{product}))")
    version = out.add(f"PRODUCT_DEFINITION_FORMATION('','',#{product})")
    stage = out.add(f"PRODUCT_DEFINITION_CONTEXT('part definition',#{context},'design')")
    definition = out.add(f"PRODUCT_DEFINITION('design','',#{version},#{stage})")
    shape = out.add(f"PRODUCT_DEFINITION_SHAPE('','',#{definition})")
    metre = out.add("(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))")
    angle = out.add("(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.))")
    solid_angle = out.add("(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT())")
    accuracy = out.add(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-5),#{metre},'distance_accuracy_value','')")
    space = out.add(f"(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#{accuracy}))"
                    f"GLOBAL_UNIT_ASSIGNED_CONTEXT((#{metre},#{angle},#{solid_angle}))REPRESENTATION_CONTEXT('',''))")
    world = out.add(f"AXIS2_PLACEMENT_3D('',#{out.point(0.0, 0.0, 0.0)},#{out.direction(0.0, 0.0, 1.0)},#{out.direction(1.0, 0.0, 0.0)})")
    body = out.add(f"ADVANCED_BREP_SHAPE_REPRESENTATION('{name}',(#{world},#{solid}),#{space})")
    out.add(f"SHAPE_DEFINITION_REPRESENTATION(#{shape},#{body})")
    head = ["ISO-10303-21;", "HEADER;", "FILE_DESCRIPTION(('solid of revolution, not a design'),'2;1');",
            f"FILE_NAME('{name}.step','',(''),(''),'Rocket Propulsion Lab','','');",
            "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));", "ENDSEC;", "DATA;"]
    return "\n".join([*head, *out.lines, "ENDSEC;", "END-ISO-10303-21;"]) + "\n"


def solid_of_revolution(x_m: Sequence[float], radius_m: Sequence[float], *, wall_thickness_m: float | Sequence[float] | None = None,
                        name: str = "nozzle", corner_angle_deg: float = 3.0) -> StepSolid:
    """STEP file of the body that a contour encloses, or of a wall around it.

    Parameters
    ----------
    x_m, radius_m : sequence of float
        Contour with rising ``x_m``.
    wall_thickness_m : float or sequence of float, optional
        Thickness of a wall outside the contour, measured at right angles to it. Without it the solid is the space inside the contour.
    name : str, default "nozzle"
        Of the part; letters, digits, spaces and ``_ - .``.
    corner_angle_deg : float, default 3
        An edge is made where the contour turns by this much more, and twice as much, as at the stations beside.

    Returns
    -------
    StepSolid

    Raises
    ------
    DomainError
        If the contour or the thickness does not make a solid.
    """
    x, r = list(real_tuple(x_m, "x_m")), list(real_tuple(radius_m, "radius_m"))
    if len(x) != len(r) or len(x) < 2:
        raise DomainError("The contour needs two points or more with a radius each.", field="x_m")
    if any(b <= a for a, b in pairwise(x)) or min(r) <= 0.0:
        raise DomainError("The axial positions must rise and the radii must be positive.", field="x_m")
    label, limit = text(name, "name"), real(corner_angle_deg, "corner_angle_deg")
    if not all(sign.isascii() and (sign.isalnum() or sign in " _-.") for sign in label):
        raise InputError("The name of the part may have letters, digits, spaces, dots, hyphens and underscores.", field="name")
    if not 0.0 < limit < 90.0:
        raise DomainError("The angle of a corner must lie between 0 and 90 degrees.", field="corner_angle_deg")
    corners = _corners(x, r, radians(limit))
    inside, out = _pieces(x, r, corners), _Writer()
    volume, largest = _swept(inside), _bulge(inside)
    skin = _Skin(out, inside)
    if wall_thickness_m is None:
        faces = [*skin.faces(True), *skin.ends(None)]
    else:
        given = [real(wall_thickness_m, "wall_thickness_m")] * len(x) if isinstance(wall_thickness_m, (int, float)) \
            else list(real_tuple(wall_thickness_m, "wall_thickness_m"))
        if len(given) != len(x) or min(given) <= 0.0:
            raise DomainError("The wall needs a positive thickness at every point of the contour.", field="wall_thickness_m")
        outer = [radius + thick / cos(way) for radius, thick, way in zip(r, given, _slopes(x, r, corners), strict=True)]
        outside = _pieces(x, outer, corners)
        shell = _Skin(out, outside)
        volume, largest = _swept(outside) - volume, max(largest, _bulge(outside))
        faces = [*shell.faces(True), *skin.faces(False), *shell.ends(skin)]
    hull = out.add(f"CLOSED_SHELL('',{_references(faces)})")
    solid = out.add(f"MANIFOLD_SOLID_BREP('{label}',#{hull})")
    return StepSolid(_file(out, solid, label), volume, out.faces, tuple(x[k] for k in corners), largest)


def _slopes(x: Sequence[float], r: Sequence[float], corners: Sequence[int]) -> list[float]:
    """Angle of the wall at every station; at a corner the mean of both sides."""
    way = [atan2(rb - ra, xb - xa) for (xa, ra), (xb, rb) in pairwise(zip(x, r, strict=True))]
    step = [xb - xa for xa, xb in pairwise(x)]
    inner = [0.5 * (a + b) if k in corners else (a * hb + b * ha) / (ha + hb)
             for k, ((a, b), (ha, hb)) in enumerate(zip(pairwise(way), pairwise(step), strict=True), 1)]
    return [way[0], *inner, way[-1]]


def export_nozzle_step(contour: NozzleContour, *, wall_thickness_m: float | Sequence[float] | None = None, corner_angle_deg: float = 3.0) -> StepSolid:
    """:func:`solid_of_revolution` of a contour of :func:`~rocket_propulsion.geometry.generate_nozzle_contour`."""
    if not isinstance(contour, NozzleContour):
        raise InputError("A NozzleContour is required.", field="contour")
    return solid_of_revolution([item.x_m for item in contour.stations], [item.radius_m for item in contour.stations],
                               wall_thickness_m=wall_thickness_m, name=f"nozzle {contour.contour}", corner_angle_deg=corner_angle_deg)

